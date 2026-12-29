"""GUI-Tests: Darstellung, Hilfe, Version, Beagle, Fehlerfenster und Protokoll.

Fixtures und Hilfen stehen in gui_hilfen.py (Aufteilung von test_app_gui.py, 11.11.2026)."""

from __future__ import annotations

import os
import sys
import pytest
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt
from PySide6.QtGui import QFont, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel, QMessageBox, QPushButton
from app import HauptFenster, StartDialog
from desktop_dialoge import HilfeDialog, TeilnehmerDialog, VeranstaltungsDialog
from db import (
    NeuerTeilnehmer,
    add_zeitplan_richter,
    list_teilnehmer,
    set_veranstaltung,
    setze_keine_teilnahme,
    update_teilnehmer,
)
from desktop_darstellung import _darstellung_anwenden, _erzeuge_qss
from desktop_dialoge import (
    DIALOG_MAX_BREITE_ANTEIL,
    DIALOG_MAX_HOEHE_ANTEIL,
    _wiederherstellungsziele_planen,
)
import desktop_programm
from desktop_programm import VERSION, VersionDialog
from desktop_verwaltung import DatensicherungTab, Wiederherstellung
from desktop_gemeinsam import symbol
from gui_hilfen import *  # noqa: F401,F403


# --- Erscheinungsbild "Modern/Minimal" (siehe Design-Mockup-Vergleich) --------------
# Der Stylesheet-Text selbst wird nicht pixelgenau geprüft (das könnte nur ein
# Screenshot-Vergleich leisten) - hier nur, dass er tatsächlich gesetzt wird (main(),
# nicht separat testbar ohne den echten Startdialog durchzuklicken) und dass die als
# Haupt-Aktion vorgesehenen Buttons den dafür vorgesehenen objectName tragen, über den
# _erzeuge_qss() sie hervorhebt.


def test_qss_enthaelt_kernselektoren():
    qss = _erzeuge_qss()
    assert "#seitenleiste QPushButton:checked" in qss  # aktuelle Ansicht, siehe desktop_seitenleiste
    assert "QPushButton#primaerButton" in qss
    assert "#2A3035" in qss  # Schiefer, Standard seit Marco 21.11.2026
    assert "#D7DDDA" in _erzeuge_qss("dunkel")  # heller Schiefer als Akzent im dunklen Design


def test_programmsymbol_und_selbsttest_schritt(qtbot, tmp_path, monkeypatch):
    """Programmsymbol (Beagle, Marco 07.10.2026): die PNG wird geladen, .ico und .icns für
    Windows bzw. macOS liegen daneben. Fehlt die PNG (z. B. nicht in build.spec/datas),
    meldet der Selbsttest das als Fehler."""
    from PySide6.QtCore import QSize

    import desktop_gemeinsam
    import selbsttest

    symbol = desktop_gemeinsam.programmsymbol()
    assert not symbol.isNull()
    assert symbol.actualSize(QSize(512, 512)) == QSize(512, 512)
    ordner = os.path.dirname(desktop_gemeinsam.programmsymbol_pfad())
    for endung in ("ico", "icns"):
        assert os.path.getsize(os.path.join(ordner, f"programmsymbol.{endung}")) > 10_000

    monkeypatch.setattr(desktop_gemeinsam, "programmsymbol_pfad", lambda: str(tmp_path / "fehlt.png"))
    protokoll = tmp_path / "symbol.log"
    assert selbsttest.fuehre_selbsttest_aus(str(protokoll)) == 1
    assert "FEHLER  Programmsymbol" in protokoll.read_text(encoding="utf-8")


@pytest.mark.parametrize("knoepfe, speichern, auswahl", [
    ("design_knoepfe", "_design_speichern", "kontrast"),
    ("schrift_knoepfe", "_schriftstufe_speichern", "gross"),
])
def test_darstellung_wechseln_zeigt_wartecursor(qtbot, termin, monkeypatch, knoepfe, speichern, auswahl):
    # Lasttest 16.10.2026: bei 1000 Teilnehmern dauert der Wechsel rund 3 s.
    from PySide6.QtCore import Qt as QtCore_Qt
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    gespeichert = []
    cursor_waehrenddessen = []

    def cursor_merken(*_a, **_k):
        cursor = QApplication.overrideCursor()
        cursor_waehrenddessen.append(cursor.shape() if cursor is not None else None)

    # Speichern abgeklemmt: der Test darf die echte Einstellung (Registry) nicht ändern.
    monkeypatch.setattr(f"desktop_einstellungen.{speichern}", gespeichert.append)
    monkeypatch.setattr("desktop_einstellungen._darstellung_anwenden", cursor_merken)
    monkeypatch.setattr(fenster, "_farben_auffrischen", cursor_merken)

    getattr(fenster.einstellungen_ansicht, knoepfe)[auswahl].click()

    assert gespeichert == [auswahl]
    assert cursor_waehrenddessen == [QtCore_Qt.WaitCursor, QtCore_Qt.WaitCursor]
    assert QApplication.overrideCursor() is None


# --- Hilfe-Button ---------------------------------------------------------------


def test_hilfe_suche_markiert_und_springt_weiter(qtbot):
    """UX-Test 2026-11, T8: Das Suchfeld markiert alle Treffer, Enter springt zum nächsten
    und am Ende wieder an den Anfang; ohne Treffer steht „Nichts gefunden“ unter dem Suchfeld."""
    dialog = HilfeDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.suchfeld.setText("Startnummer")
    treffer = len(dialog.anzeige.extraSelections())
    assert treffer > 2 and dialog.treffer_label.text() == f"{treffer} Treffer"
    erste = dialog.anzeige.textCursor().selectionStart()
    qtbot.keyClick(dialog.suchfeld, Qt.Key_Return)
    zweite = dialog.anzeige.textCursor().selectionStart()
    assert zweite > erste and dialog.isVisible()  # Enter schließt das Fenster nicht
    for _ in range(treffer - 1):
        dialog.weitersuchen()
    assert dialog.anzeige.textCursor().selectionStart() == erste  # wieder von vorn
    dialog.suchfeld.setText("xyzgibtsnicht")
    assert dialog.anzeige.extraSelections() == [] and dialog.treffer_label.text() == ""
    assert dialog.inhalt.kein_treffer.isVisible()
    vorher = dialog.anzeige.textCursor().position()
    dialog.weitersuchen()  # ohne Treffer kein Sprung an den Anfang
    assert dialog.anzeige.textCursor().position() == vorher
    dialog.suchfeld.clear()
    assert dialog.treffer_label.text() == "" and dialog.inhalt.kein_treffer.isHidden()


def test_hilfe_suche_ohne_treffer_bleibt_stehen(qtbot):
    """UX-Test 12/2026, G7: „Kuchenbuffet“ sprang beim Tippen zu einer Stelle mit „ku“ und ließ sie markiert."""
    dialog = HilfeDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    anzeige, balken = dialog.anzeige, dialog.anzeige.verticalScrollBar()
    anzeige.document().size()
    balken.setValue(balken.maximum() // 2)
    stelle = balken.value()
    besucht = set()
    for ende in range(1, len("Kuchenbuffet") + 1):
        dialog.suchfeld.setText("Kuchenbuffet"[:ende])
        besucht.add(balken.value())
    assert len(besucht) > 1  # die ersten Buchstaben führen woanders hin
    assert balken.value() == stelle
    assert not anzeige.textCursor().hasSelection() and anzeige.extraSelections() == []
    hinweis = dialog.inhalt.kein_treffer
    assert hinweis.text() == ("Nichts gefunden zu „Kuchenbuffet“. Versuche ein kürzeres oder anderes Wort, oder schau "
                              "oben in der Hilfe unter „Inhalt“.")
    # mehrere Wörter: das längste, das es gibt, als Vorschlag; Eingaben nie als HTML (S-1)
    dialog.suchfeld.setText("<b>Startnummer</b> xyzgibtsnicht")
    assert hinweis.text() == ("Nichts gefunden zu „<b>Startnummer</b> xyzgibtsnicht“. Suche nur nach einem Wort, "
                              "z. B. „Startnummer“.")
    assert hinweis.textFormat() == Qt.PlainText
    dialog.suchfeld.setText("x" * 200)
    assert len(hinweis.text()) < 170
    # Mit Enter zu einem Treffer geblättert: Das ist jetzt die gelesene Stelle.
    dialog.suchfeld.setText("Startnummer")
    assert hinweis.isHidden()
    dialog.weitersuchen()
    dialog.weitersuchen()
    stelle = balken.value()
    dialog.suchfeld.setText("Startnummerxyz")
    assert balken.value() == stelle and not anzeige.textCursor().hasSelection()


def test_hilfe_erklaert_die_abkuerzungen(qtbot):
    """UX-Test 12/2026, G10: eine kurze Liste, die auch die Suche findet."""
    dialog = HilfeDialog()
    qtbot.addWidget(dialog)
    text = dialog.anzeige.toPlainText()
    for kuerzel, bedeutung in (("PO", "Prüfungsordnung"), ("LK", "Leistungsklasse"), ("DK", "Dreikampf"),
                               ("ED", "Einzeldisziplin"), ("HF", "Hundeführer"), ("OMA", "Online-Meldeannahme"),
                               ("CSV", "eine einfache Tabellendatei"), ("PDF", "eine Datei zum Ansehen")):
        stelle = text.index(f"{kuerzel} – {bedeutung}")
        dialog.suchfeld.setText(kuerzel)
        assert stelle in [a.cursor.selectionStart() for a in dialog.anzeige.extraSelections()], kuerzel


@pytest.mark.parametrize("modulname", ["app", "desktop_darstellung", "desktop_gemeinsam", "desktop_web"])
def test_einstellungen_der_tests_landen_nicht_in_der_registry(qtbot, modulname):
    """Funktionstest 16.12.2026: Die GUI-Tests haben über `QSettings(org, app)` die echten Einstellungen
    des installierten Programms (Windows-Registry) geleert und überschrieben. Jedes Modul, das
    Einstellungen liest oder schreibt, muss in den Testordner schreiben."""
    import importlib

    import conftest
    import desktop_darstellung

    modul = importlib.import_module(modulname)
    einstellungen = modul.QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP)
    assert conftest._im_testordner(einstellungen), einstellungen.fileName()


@pytest.mark.parametrize("neue_po, erwartet, nicht", [
    (True, "Für diesen Termin gilt die VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS), gültig ab 01.01.2027.",
     "01.07.2022"),
    (False, "Für diesen Termin gilt die VDH-Prüfungsordnung Spürhundesport, gültig ab 01.07.2022 bis 31.12.2026.",
     "PO-SHS"),
    (None, "Maßgeblich ist das Prüfungsdatum des Termins.", "Für diesen Termin"),
])
def test_hilfe_po_stand_oben_nach_termin_datum(qtbot, neue_po, erwartet, nicht):
    """Marco 15.12.2026: Abschnitt „PO Stand“ als erster Punkt der Hilfe mit der für den Termin gültigen PO;
    ohne Termin beide Fassungen. Der Sprung zum Abschnitt der Ansicht stimmt trotz des neuen Abschnitts."""
    from desktop_hilfe import _hilfe_anker, _hilfe_mit_po_stand

    dialog = HilfeDialog(abschnitt="teilnehmer", neue_po=neue_po)
    qtbot.addWidget(dialog)
    text = " ".join(dialog.anzeige.toPlainText().split())
    assert erwartet in text and nicht not in text
    assert text.index("Inhalt: PO Stand ·") < text.index("Erste Schritte")
    # UX-Test 2026-12, A10: die Änderungen ab 2027 auch im Abschnitt der Hilfe (findet die Suche „Ummeld“).
    assert "Ummeldung in eine andere Leistungsklasse bis spätestens 6 Tage vor der Prüfung" in text
    html = _hilfe_mit_po_stand(neue_po)
    po_stand = html.index("<h3>PO Stand</h3>")
    assert po_stand < html.index("Was ist ab 01.01.2027 anders?") < html.index("<h3>", po_stand + 1)
    import re
    titel = re.findall(r"<h3[^>]*>(.*?)</h3>", html)
    assert titel[0] == "PO Stand"
    anker = _hilfe_anker("teilnehmer", html)
    assert titel[int(anker.removeprefix("abschnitt"))] == "Teilnehmer"


def test_hilfe_suche_behandelt_pc_computer_rechner_gleich(qtbot):
    """UX-Test 2026-12, B9d: „anderen PC“ fand nichts, die Hilfe sagt „Rechner“. PC, Computer und
    Rechner stehen in der Suche füreinander; der übrige Suchtext bleibt wörtlich."""
    from desktop_hilfe import _such_muster

    dialog = HilfeDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.suchfeld.setText("Rechner")
    anzahl = len(dialog.anzeige.extraSelections())
    assert anzahl > 0
    for wort in ("pc", "Computer", "COMPUTER"):
        dialog.suchfeld.setText(wort)
        assert len(dialog.anzeige.extraSelections()) == anzahl, wort
    dialog.suchfeld.setText("vom PC")
    treffer = [a.cursor.selectedText() for a in dialog.anzeige.extraSelections()]
    assert treffer and all(t == "vom Rechner" for t in treffer)
    assert _such_muster("a.b") == "a\\.b"  # Sonderzeichen weiter wörtlich
    assert _such_muster("PCR") == "PCR"  # nur ganze Wörter


def _hilfe_abschnitt(schluessel: str) -> str:
    """HTML des Hilfe-Abschnitts einer Ansicht (Schlüssel laut desktop_seitenleiste)."""
    from desktop_hilfe import _HILFE_HTML

    return _HILFE_HTML.split(f'<h3 id="{schluessel}">')[1].split("</h3>", 1)[1].split("<h3")[0]


def test_hilfe_uebersicht_nennt_mindestens_noetige_richter():
    """UX-Test 2026-12, B6: Die Hilfe zu „Richter & Behältnisse“ spricht wie die Ansicht von mindestens nötigen
    Richtern und nennt den Hinweis zu weniger als 8 Starts ausdrücklich kein Verbot."""
    abschnitt = " ".join(_hilfe_abschnitt("bedarf").split())
    assert "Anzahl benötigter Richter" not in abschnitt
    assert "mindestens nötigen Richter" in abschnitt and "weniger als 8 Starts" in abschnitt
    assert "kein Verbot, das Programm sperrt nichts" in abschnitt


def test_hilfe_formular_import_ohne_widerspruch_zur_neuen_po():
    """UX-Test 2026-12, B9e: „kreuzen genau eine Prüfung an“ stand im selben Absatz wie die 2027-Regel mit zwei
    Einzeldisziplinen. Jetzt ein eigener Absatz, der beide Fassungen nennt."""
    flach = " ".join(_hilfe_abschnitt("meldungen").split())
    assert "genau eine Prüfung an" not in flach
    assert ("<b>Wie viele Prüfungen je Formular:</b> Bei Prüfungen bis 31.12.2026 genau eine. Ab der "
            "Prüfungsordnung 2027 dürfen auch zwei verschiedene Einzeldisziplinen angekreuzt sein") in flach
    # A5/A6-Nachtrag: Dreikampf + Einzeldisziplin wird mit Warnung angelegt, andere Kombinationen abgelehnt.
    assert ("Sind ein Dreikampf und eine Einzeldisziplin angekreuzt (laut Prüfungsordnung nicht zulässig), legt "
            "der Import beide Meldungen trotzdem an und warnt") in flach
    assert "Andere Kombinationen werden abgelehnt." in flach


def test_hilfe_nennt_gruende_wie_die_auswahllisten():
    """UX-Test 2026-12, A6: Die Hilfe zur Ergebniserfassung nennt die Gründe mit den Listentexten aus shs_core
    statt der alten Kurznamen („Sozialverträglichkeit“, „Fehlverhalten HF“)."""
    from shs_core import ABBRUCH_GRUENDE_2027, DQ_GRUENDE

    abschnitt = " ".join(_hilfe_abschnitt("ergebnisse").split())
    for liste, _eintrag in DQ_GRUENDE.values():
        assert f'"{liste}"' in abschnitt, liste
    assert f'"{ABBRUCH_GRUENDE_2027["fehlverhalten"][0]}"' in abschnitt
    assert "Fehlverhalten HF" not in abschnitt and '"Fehlverhalten" hinzu' not in abschnitt
    assert '"… (Teilbewertung)"' in abschnitt


def test_hilfe_suche_bevorzugt_wortanfaenge_und_kennt_tastenkuerzel(qtbot):
    """Nachtest 2, N6: „USB“ findet „USB-Stick“, nicht „ausbalancierten“; erst ohne solche
    Treffer zählen Wortteile. Abschnitt „Tastenkürzel“ und USB-Stick bei der Sicherung."""
    from desktop_dialoge import _hilfe_anker

    dialog = HilfeDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.suchfeld.setText("usb")
    treffer = [a.cursor.selectedText() for a in dialog.anzeige.extraSelections()]
    assert treffer and all(t == "USB" for t in treffer)
    assert dialog.treffer_label.text() == f"{len(treffer)} Treffer"
    text = dialog.anzeige.toPlainText()
    for auswahl in dialog.anzeige.extraSelections():
        davor = text[auswahl.cursor.selectionStart() - 1]
        assert not davor.isalnum()  # Wortanfang
    assert dialog.anzeige.extraSelections()[0].format.fontWeight() == QFont.Bold

    dialog.suchfeld.setText("alancier")  # nur mitten im Wort vorhanden
    assert dialog.anzeige.extraSelections()
    assert dialog.treffer_label.text().endswith("(in Wörtern)")
    stellen = [a.cursor.selectionStart() for a in dialog.anzeige.extraSelections()]
    assert dialog.anzeige.textCursor().selectionStart() == stellen[0]
    dialog.weitersuchen()
    erwartet = stellen[1] if len(stellen) > 1 else stellen[0]  # sonst wieder von vorn
    assert dialog.anzeige.textCursor().selectionStart() == erwartet
    assert dialog.anzeige.textCursor().selectedText().lower() == "alancier"

    # Umlaut am Wortanfang, Groß/Klein egal
    dialog.suchfeld.setText("ÜBERALL")
    assert dialog.treffer_label.text().endswith("Treffer")
    # Sonderzeichen am Anfang: kein Wortanfang, kein Fehler, kein „(in Wörtern)“
    dialog.suchfeld.setText("(")
    assert dialog.anzeige.extraSelections() and dialog.treffer_label.text().endswith("Treffer")
    dialog.suchfeld.setText("c++")
    assert dialog.inhalt.kein_treffer.text().startswith("Nichts gefunden zu „c++“.")

    assert _hilfe_anker("Tastenkürzel") is not None
    assert "USB-Stick" in _hilfe_abschnitt("sicherung")


def test_hilfe_oeffnet_beim_abschnitt_der_letzten_ansicht(qtbot, termin):
    """Nachtest 2, N6: „Hilfe“ in der Seitenleiste zeigt den Abschnitt der Ansicht, aus der man kommt."""
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.rahmen.oeffnen("zeitplan")
    fenster.rahmen.seitenleiste.knopf("hilfe").click()
    assert fenster.rahmen.aktueller_schluessel() == "hilfe"
    anzeige = fenster.hilfe_ansicht.anzeige
    qtbot.waitUntil(lambda: anzeige.verticalScrollBar().value() > 0, timeout=WARTEZEIT_MS)
    assert anzeige.cursorForPosition(QPoint(10, 10)).block().text() == "Zeitplan"


_PO_NEU = "Für diesen Termin gilt die VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS), gültig ab 01.01.2027."
_PO_ALT = "Für diesen Termin gilt die VDH-Prüfungsordnung Spürhundesport, gültig ab 01.07.2022 bis 31.12.2026."


@pytest.mark.parametrize("datum, neue_po, erwartet, nicht", [
    ("2027-01-01", True, _PO_NEU, _PO_ALT),
    ("2026-12-31", False, _PO_ALT, _PO_NEU),
])
def test_hilfe_knopf_zeigt_po_stand_nach_termin_datum(qtbot, termin, monkeypatch, datum, neue_po, erwartet, nicht):
    """„PO Stand“ (Marco 15.12.2026): „Hilfe“ (Seitenleiste und F1) liest beim Öffnen das Prüfungsdatum des
    offenen Termins; ab 01.01.2027 zeigt die Hilfe die neue PO, am 31.12.2026 noch die bisherige."""
    from db import set_veranstaltung

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    set_veranstaltung(conn, verein="Testverein", datum=datum)  # erst nach dem Öffnen: zählt beim Klick
    gesehen = []
    echt = HilfeDialog.__init__

    def _init(self, parent=None, abschnitt=None, neue_po=None, datum_unlesbar=False):
        echt(self, parent, abschnitt, neue_po, datum_unlesbar)
        gesehen.append((neue_po, " ".join(self.anzeige.toPlainText().split())))

    monkeypatch.setattr(HilfeDialog, "__init__", _init)
    monkeypatch.setattr(HilfeDialog, "exec", lambda self: 0)
    f1 = next(k for k in fenster.findChildren(QShortcut) if k.key() == QKeySequence(QKeySequence.HelpContents))
    f1.activated.emit()
    assert len(gesehen) == 1
    po, text = gesehen[0]
    assert po is neue_po
    assert erwartet in text and nicht not in text

    fenster.rahmen.seitenleiste.knopf("hilfe").click()
    text = " ".join(fenster.hilfe_ansicht.anzeige.toPlainText().split())
    assert erwartet in text and nicht not in text


@pytest.mark.parametrize("datum, erwartet, nicht", [
    ("2027-01-01", _PO_NEU, _PO_ALT),
    ("2026-12-31", _PO_ALT, _PO_NEU),
])
def test_knopf_po_stand_zeigt_po_nach_termin_datum(qtbot, termin, monkeypatch, datum, erwartet, nicht):
    """Marco 16.12.2026: „PO Stand“ steht als Knopf über der Hilfe (der Abschnitt im Text ist nicht zu sehen,
    weil die Hilfe bei der letzten Ansicht öffnet). Das Fenster nennt die PO des offenen Termins, gelesen
    beim Öffnen der Hilfe; im Startbildschirm ohne Termin beide Fassungen."""
    from PySide6.QtWidgets import QMessageBox

    from app import StartDialog
    from db import set_veranstaltung

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    set_veranstaltung(conn, verein="Testverein", datum=datum)  # erst nach dem Öffnen: zählt beim Klick
    gesehen = []
    monkeypatch.setattr(QMessageBox, "exec", lambda meldung: gesehen.append(
        (meldung.windowTitle(), " ".join(meldung.text().replace("<br>", " ").split()))) or 0)
    hilfe_knopf = fenster.rahmen.seitenleiste.knopf("hilfe")
    po_knopf = fenster.hilfe_ansicht.po_stand_btn
    assert po_knopf.text() == "PO Stand"
    hilfe_knopf.click()
    po_knopf.click()
    assert len(gesehen) == 1
    titel, text = gesehen[0]
    assert titel == "PO Stand" and erwartet in text and nicht not in text
    # UX-Test 2026-12, A10: darunter die wichtigsten Änderungen ab 2027 mit Verweis aufs Handbuch.
    for teil in ("Was ist ab 01.01.2027 anders?", "zwei verschiedene Einzeldisziplinen",
                 "Disqualifikation gilt für alle Starts des Hundes an diesem Prüfungstag", "Teilbewertung",
                 "entscheiden die Suchpunkte", "Beginn frühestens 12:00 Uhr", "spätestens 6 Tage vor der Prüfung",
                 "Neue Verleitungen", "Einzelheiten stehen im Handbuch"):
        assert teil in text, teil

    # Funktionstest 16.12.2026 (N1): ein nicht lesbares Datum (alte Versionen) wird genannt.
    conn.execute("UPDATE veranstaltung SET datum = ?", ("Anfang Januar",))
    conn.commit()
    fenster.rahmen.oeffnen("ueberblick")
    hilfe_knopf.click()
    po_knopf.click()
    assert gesehen[-1][1].startswith("<b>Das Prüfungsdatum dieses Termins ist nicht lesbar.</b>")
    assert _PO_ALT in gesehen[-1][1]

    start = StartDialog()
    qtbot.addWidget(start)
    monkeypatch.setattr(HilfeDialog, "exec", lambda dialog: dialog.inhalt.po_stand_btn.click() or 0)
    start.hilfe_btn.click()
    assert len(gesehen) == 3
    assert "Maßgeblich ist das Prüfungsdatum des Termins." in gesehen[-1][1] and "Für diesen Termin" not in gesehen[-1][1]


def test_f1_oeffnet_hilfe_bei_der_aktuellen_ansicht(qtbot, termin, monkeypatch):
    """UX-Test 2026-11, T8: F1 öffnet die Hilfe beim Abschnitt der aktuellen Ansicht; jede Ansicht hat
    einen Abschnitt."""
    from desktop_dialoge import _hilfe_anker

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    assert len(fenster.rahmen.schluessel()) == 15
    for schluessel in fenster.rahmen.schluessel():
        assert _hilfe_anker(schluessel) is not None, schluessel

    gezeigt = []

    def _exec(dialog):
        dialog.show()
        qtbot.waitUntil(lambda: dialog.anzeige.verticalScrollBar().value() > 0, timeout=WARTEZEIT_MS)
        # Oben im sichtbaren Bereich steht der Abschnitt der Ansicht (nicht ein Nachbar).
        oben = dialog.anzeige.cursorForPosition(QPoint(10, 10)).block().text()
        gezeigt.append(oben)
        return 0

    monkeypatch.setattr(HilfeDialog, "exec", _exec)
    fenster.rahmen.oeffnen("zeitplan")
    f1 = [k for k in fenster.findChildren(QShortcut) if k.key() == QKeySequence(QKeySequence.HelpContents)]
    assert len(f1) == 1
    f1[0].activated.emit()
    assert gezeigt == ["Zeitplan"]


def test_hilfe_knopf_ist_sichtbar_und_oeffnet_die_hilfe(qtbot, termin):
    """Der Knopf „Hilfe“ der Seitenleiste ist da, sichtbar und öffnet beim Klick die Ansicht „Hilfe“. (Der
    ursprüngliche Fehler - Knopf unsichtbar auf einer leeren QMenuBar - ist ohne Menüleiste nicht möglich.)"""
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()

    hilfe_buttons = [b for b in fenster.findChildren(QPushButton) if b.text().strip() == "Hilfe"]
    assert len(hilfe_buttons) == 1
    hilfe_btn = hilfe_buttons[0]
    assert hilfe_btn.isVisible()
    assert hilfe_btn.height() > 0

    qtbot.mouseClick(hilfe_btn, Qt.MouseButton.LeftButton)

    assert fenster.rahmen.aktueller_schluessel() == "hilfe"
    assert fenster.hilfe_ansicht.anzeige.isVisible()
    assert "Erste Schritte" in fenster.hilfe_ansicht.anzeige.toPlainText()


# --- Version-Button ---------------------------------------------------------------


def test_version_button_ist_sichtbar_und_oeffnet_versiondialog(qtbot, termin, monkeypatch):
    """Die Einstellungen (früher ein Knopf neben „Hilfe“) nennen die aktuelle Version; der Knopf daneben
    ist sichtbar und öffnet den VersionDialog."""
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.rahmen.oeffnen("einstellungen")

    assert fenster.einstellungen_ansicht.version_label.text() == f"Version {VERSION}"
    assert fenster.einstellungen_ansicht.version_label.isVisible()
    version_btn = fenster.einstellungen_ansicht.version_btn
    assert version_btn.isVisible()
    assert version_btn.height() > 0

    geoeffnet = {}
    monkeypatch.setattr(VersionDialog, "exec", lambda self: geoeffnet.setdefault("ja", True))

    qtbot.mouseClick(version_btn, Qt.MouseButton.LeftButton)

    assert geoeffnet.get("ja") is True


def test_version_tupel_und_neutrale_meldung(qtbot, monkeypatch):
    """Teil 8 Nr. 4: nicht vergleichbare Versionen ergeben eine neutrale Meldung."""

    assert desktop_programm._version_tupel("v1.0.47") == (1, 0, 47)
    for text in ("1.1", "2.0.0-rc1", "dev"):
        assert desktop_programm._version_tupel(text) is None
    monkeypatch.setattr(desktop_programm, "_neueste_version_pruefen", lambda: ("2.0.0-rc1", None))
    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    dialog._updates_pruefen()
    qtbot.waitUntil(lambda: dialog._updates_btn.isEnabled(), timeout=WARTEZEIT_MS)
    assert dialog._ergebnis_zeile.text().startswith("Neueste veröffentlichte Version: 2.0.0-rc1")
    assert not dialog._download_btn.isHidden()


def test_update_pruefung_zeitgrenze_und_fehler_geben_den_knopf_frei(qtbot, monkeypatch):
    """Teil 8 Nr. 1 und 5: hängt die Abfrage, meldet das Fenster nach der Zeitgrenze; eine
    spätere Antwort wird verworfen. Eine Ausnahme gibt den Knopf ebenfalls frei."""

    import threading

    freigabe = threading.Event()
    monkeypatch.setattr(desktop_programm, "_neueste_version_pruefen", lambda: freigabe.wait(5) and ("9.9.9", None))
    monkeypatch.setattr(VersionDialog, "UPDATE_ZEITGRENZE_MS", 100)
    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    dialog._updates_pruefen()
    assert not dialog._updates_btn.isEnabled()
    qtbot.waitUntil(lambda: dialog._updates_btn.isEnabled(), timeout=WARTEZEIT_MS)
    assert "nicht rechtzeitig" in dialog._ergebnis_zeile.text()
    freigabe.set()
    qtbot.wait(200)
    assert "nicht rechtzeitig" in dialog._ergebnis_zeile.text()

    def kaputt():
        raise AttributeError("x")

    monkeypatch.setattr(desktop_programm, "_neueste_version_pruefen", kaputt)
    monkeypatch.setattr(VersionDialog, "UPDATE_ZEITGRENZE_MS", 15000)
    dialog._updates_pruefen()
    qtbot.waitUntil(lambda: dialog._updates_btn.isEnabled(), timeout=WARTEZEIT_MS)
    assert "fehlgeschlagen (AttributeError)" in dialog._ergebnis_zeile.text()

    # Eine Antwort aus einem früheren Lauf wird verworfen, auch wenn gerade wieder geprüft wird.
    monkeypatch.setattr(desktop_programm, "_neueste_version_pruefen", lambda: freigabe.wait(5) and ("9.9.9", None))
    freigabe.clear()
    dialog._updates_pruefen()
    dialog._update_ergebnis(dialog._update_lauf - 1, ("8.8.8", None))
    assert not dialog._updates_btn.isEnabled() and "8.8.8" not in dialog._ergebnis_zeile.text()
    freigabe.set()
    qtbot.waitUntil(lambda: dialog._updates_btn.isEnabled(), timeout=WARTEZEIT_MS)


def test_versiondialog_zeigt_aktuelle_version(qtbot):
    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    dialog.show()

    texte = [w.text() for w in dialog.findChildren(QLabel)]
    assert any(VERSION in t for t in texte)


def test_versiondialog_update_button_zeigt_neuere_version_mit_download_button(qtbot, monkeypatch):
    """Seit das Repository öffentlich ist, prüft der "Nach Updates suchen"-Button per
    GitHub-API automatisch, statt nur die Releases-Seite zu öffnen (siehe
    _neueste_version_pruefen/VersionDialog._updates_pruefen in app.py) - hier mit einer
    gefakten Antwort ("es gibt eine neuere Version"), damit der Test ohne echten
    Netzwerkzugriff läuft."""
    import app

    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    dialog.show()

    neuere_version = ".".join(str(t + 1) for t in desktop_programm._version_tupel(VERSION)[:1]) + ".0.0"
    monkeypatch.setattr(desktop_programm, "_neueste_version_pruefen", lambda: (neuere_version, None))
    assert not dialog._download_btn.isVisible()

    update_buttons = [b for b in dialog.findChildren(QPushButton) if b.text() == "Nach Updates suchen"]
    assert len(update_buttons) == 1
    qtbot.mouseClick(update_buttons[0], Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._updates_btn.isEnabled(), timeout=WARTEZEIT_MS)  # Abfrage läuft im Hintergrund

    assert neuere_version in dialog._ergebnis_zeile.text()
    assert dialog._download_btn.isVisible()

    geoeffnete_urls = []
    monkeypatch.setattr(app.QDesktopServices, "openUrl", lambda url: geoeffnete_urls.append(url.toString()) or True)
    qtbot.mouseClick(dialog._download_btn, Qt.MouseButton.LeftButton)
    assert geoeffnete_urls == [desktop_programm.GITHUB_RELEASES_URL]


def test_versiondialog_update_button_zeigt_hinweis_wenn_aktuell(qtbot, monkeypatch):
    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    monkeypatch.setattr(desktop_programm, "_neueste_version_pruefen", lambda: (VERSION, None))

    update_btn = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Nach Updates suchen")
    qtbot.mouseClick(update_btn, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._updates_btn.isEnabled(), timeout=WARTEZEIT_MS)  # Abfrage läuft im Hintergrund

    assert "bereits die neueste Version" in dialog._ergebnis_zeile.text()
    assert not dialog._download_btn.isVisible()


def test_versiondialog_update_button_zeigt_fehler_ohne_internet(qtbot, monkeypatch):
    """_neueste_version_pruefen() fängt Netzwerkfehler selbst ab und liefert einen
    Fehlertext statt einer Exception (siehe dortiger Docstring) - der Dialog zeigt diesen
    Text dann einfach an, statt abzustürzen."""

    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    monkeypatch.setattr(
        desktop_programm, "_neueste_version_pruefen", lambda: (None, "Keine Verbindung zu GitHub möglich (kein Internetzugang?).")
    )

    update_btn = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Nach Updates suchen")
    qtbot.mouseClick(update_btn, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._updates_btn.isEnabled(), timeout=WARTEZEIT_MS)  # Abfrage läuft im Hintergrund

    assert "Keine Verbindung" in dialog._ergebnis_zeile.text()
    assert not dialog._download_btn.isVisible()


def test_versiondialog_releases_seite_button_oeffnet_browser_ohne_netzwerkzugriff(qtbot, monkeypatch):
    """Der separate Link "Download-Seite im Browser öffnen" bleibt als manueller
    Rückfallweg bestehen (z. B. falls die automatische Prüfung fehlschlägt) und ruft
    dabei NIE die GitHub-API auf, sondern öffnet direkt den Browser."""
    import app

    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    dialog.show()

    aufgerufen = {}
    monkeypatch.setattr(desktop_programm, "_neueste_version_pruefen", lambda: aufgerufen.setdefault("ja", True))
    geoeffnete_urls = []
    monkeypatch.setattr(app.QDesktopServices, "openUrl", lambda url: geoeffnete_urls.append(url.toString()) or True)

    seite_btn = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Download-Seite im Browser öffnen")
    qtbot.mouseClick(seite_btn, Qt.MouseButton.LeftButton)

    assert geoeffnete_urls == [desktop_programm.GITHUB_RELEASES_URL]
    assert "ja" not in aufgerufen


def test_versiondialog_enter_schliesst_nach_dem_zeigen(qtbot):
    """UX-Test 2026-11, T9: Im Nachtest öffnete Enter „Lizenzen“ - nach dem Zeigen liegt der
    Fokus auf „Schließen“, Enter schließt das Fenster."""
    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    schliessen = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Schließen")
    assert dialog.focusWidget() is schliessen
    qtbot.keyClick(dialog.focusWidget(), Qt.Key_Return)
    assert dialog.result() == QDialog.Accepted


def test_versiondialog_enter_nach_updatesuche_kopiert_keine_diagnose(qtbot, monkeypatch):
    """Verifikation B3: Nach einem Klick auf „Nach Updates suchen“ lag der Fokus beim Sperren auf
    „Diagnose kopieren“ - Enter kopierte dann die Diagnose. Jetzt während der Suche auf
    „Schließen“, danach wieder auf dem Suchknopf."""
    import threading

    freigabe = threading.Event()
    monkeypatch.setattr(desktop_programm, "_neueste_version_pruefen",
                        lambda: (freigabe.wait(5), (VERSION, None))[1])
    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    dialog._updates_btn.setFocus()
    qtbot.mouseClick(dialog._updates_btn, Qt.MouseButton.LeftButton)
    assert dialog.focusWidget() is dialog._schliessen_btn
    freigabe.set()
    qtbot.waitUntil(lambda: dialog._updates_btn.isEnabled(), timeout=WARTEZEIT_MS)
    assert dialog.focusWidget() is dialog._updates_btn
    assert dialog._diagnose_status.text() == ""


def test_versiondialog_fehlerknoepfe_in_eigenem_bereich(qtbot):
    """UX-Test 2026-11, T9: Diagnose und Protokoll-Ordner stehen im Bereich „Für Fehlermeldungen“."""
    from desktop_bausteine import Karte

    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    bereich = next(k for k in dialog.findChildren(Karte) if k.titel_label.text() == "Für Fehlermeldungen")
    knoepfe = {b.text() for b in bereich.findChildren(QPushButton)}
    assert knoepfe == {"Diagnose kopieren", "Protokoll-Ordner öffnen"}


def test_einstellungen_nach_updates_suchen_prueft_sofort(qtbot, termin, monkeypatch):
    """UX-Test 2026-11, T9: „Einstellungen → Nach Updates suchen…“ (früher im Menü „Hilfe“) öffnet das
    Versionsfenster und startet die Suche gleich."""
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    monkeypatch.setattr(desktop_programm, "_neueste_version_pruefen", lambda: (VERSION, None))
    geoeffnet = []

    def _exec(dialog):
        geoeffnet.append(dialog)
        qtbot.waitUntil(lambda: "neueste Version" in dialog._ergebnis_zeile.text(), timeout=WARTEZEIT_MS)
        return 0

    monkeypatch.setattr(VersionDialog, "exec", _exec)
    einstellungen = fenster.einstellungen_ansicht
    assert einstellungen.updates_btn.text() == "Nach Updates suchen…"
    einstellungen.updates_btn.click()
    assert len(geoeffnet) == 1

    # Der andere Knopf öffnet dasselbe Fenster ohne Suche.
    monkeypatch.setattr(VersionDialog, "exec", lambda dialog: geoeffnet.append(dialog) or 0)
    einstellungen.version_btn.click()
    assert len(geoeffnet) == 2 and geoeffnet[-1]._updates_btn.isEnabled()


def test_versiondialog_lizenz_zeile_und_button_oeffnet_lizenzdialog(qtbot, monkeypatch):
    """OFFEN B14 (Marco 01.11.2026): das Versionsfenster nennt die MIT-Lizenz, der Button
    "Lizenzen anzeigen" öffnet das Lizenzfenster."""
    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    assert any(l.text() == "Lizenz: MIT (© 2026 Marco)" for l in dialog.findChildren(QLabel))

    geoeffnet = []
    monkeypatch.setattr(desktop_programm.LizenzDialog, "exec", lambda self: geoeffnet.append(self) or QDialog.Accepted)
    lizenz_btn = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Lizenzen anzeigen")
    qtbot.mouseClick(lizenz_btn, Qt.MouseButton.LeftButton)

    assert len(geoeffnet) == 1
    assert isinstance(geoeffnet[0], desktop_programm.LizenzDialog)
    assert geoeffnet[0].windowTitle() == "Lizenzen"


def test_lizenzdialog_zeigt_eigene_lizenz_und_fremdkomponenten(qtbot, tmp_path, monkeypatch):
    """OFFEN B14: oben die echte LICENSE aus dem Repo, darunter THIRD_PARTY_LICENSES.txt;
    fehlt diese (Quellcode-Fassung), steht dort ein Hinweis statt eines Fehlers."""
    monkeypatch.setattr(desktop_programm, "_drittlizenzen_pfad", lambda: str(tmp_path / "fehlt.txt"))
    dialog = desktop_programm.LizenzDialog()
    qtbot.addWidget(dialog)
    text = dialog.text_feld.toPlainText()
    assert dialog.text_feld.isReadOnly()
    assert "MIT License" in text and "Copyright (c) 2026 Marco" in text
    assert "THIRD_PARTY_LICENSES.txt) wird beim Bauen des Programms erzeugt" in text
    assert text.index("MIT License") < text.index("THIRD_PARTY_LICENSES.txt")

    drittlizenzen = tmp_path / "THIRD_PARTY_LICENSES.txt"
    drittlizenzen.write_text("Übersicht / Overview:\n  PySide6 6.9.0 - LGPL-3.0\n<b>kein HTML</b>\n", encoding="utf-8")
    monkeypatch.setattr(desktop_programm, "_drittlizenzen_pfad", lambda: str(drittlizenzen))
    dialog = desktop_programm.LizenzDialog()
    qtbot.addWidget(dialog)
    text = dialog.text_feld.toPlainText()
    assert "Übersicht / Overview:\n  PySide6 6.9.0 - LGPL-3.0" in text
    assert "<b>kein HTML</b>" in text
    assert "wird beim Bauen des Programms erzeugt" not in text

    monkeypatch.setattr(desktop_programm, "_lizenz_pfad", lambda: str(tmp_path))  # Ordner: OSError
    dialog = desktop_programm.LizenzDialog()
    qtbot.addWidget(dialog)
    assert "Der Lizenztext (LICENSE) fehlt" in dialog.text_feld.toPlainText()


def test_klartext_fuer_typische_datenbankfehler():
    import sqlite3 as _sqlite3

    from desktop_gemeinsam import _klartext_fehler

    assert "schreibgeschützt" in _klartext_fehler(_sqlite3.OperationalError("attempt to write a readonly database"))
    assert "gesperrt" in _klartext_fehler(_sqlite3.OperationalError("database is locked"))
    assert "voll" in _klartext_fehler(_sqlite3.OperationalError("database or disk is full"))
    assert "Ordner fehlt" in _klartext_fehler(_sqlite3.OperationalError("unable to open database file"))
    assert "(Technisch: database is locked)" in _klartext_fehler(_sqlite3.OperationalError("database is locked"))
    assert _klartext_fehler(_sqlite3.OperationalError("no such table: x")) == "no such table: x"
    assert _klartext_fehler(_sqlite3.DatabaseError("file is not a database")).startswith(
        "Die Datei ist beschädigt oder keine Termin-Datei.")
    assert _klartext_fehler(ValueError("readonly")) == "readonly"


def test_klartext_fuer_typische_dateifehler():
    """Teil 9 Nr. 6, Teil 5 Nr. 4: Dateifehler in Klartext, Pfad ohne doppelte Backslashes."""
    import errno

    from desktop_gemeinsam import _klartext_fehler

    pfad = os.path.join("C:" + os.sep, "Ordner", "liste.csv")
    gesperrt = _klartext_fehler(PermissionError(errno.EACCES, "Permission denied", pfad))
    assert "in einem anderen Programm geöffnet" in gesperrt
    assert f"(Technisch: Permission denied: {os.path.normpath(pfad)})" in gesperrt
    assert "\\\\" not in gesperrt
    assert "nicht gefunden" in _klartext_fehler(FileNotFoundError(errno.ENOENT, "No such file", pfad))
    assert _klartext_fehler(OSError(errno.ENOSPC, "No space left on device")).startswith("Der Datenträger ist voll.")
    assert _klartext_fehler(OSError(errno.EIO, "I/O error")) == "I/O error"


def test_fehlertext_protokolliert_nur_programmfehler(monkeypatch):
    """Teil 9 Nr. 5: breite Fänger nennen bei Programmfehlern den Typ und schreiben sie ins
    Protokoll; Datei- und Datenbankfehler sind erwartbar."""
    import desktop_gemeinsam

    protokolliert = []
    monkeypatch.setattr(desktop_gemeinsam, "fehler_protokollieren", protokolliert.append)
    programmfehler = KeyError("Albers")
    text = desktop_gemeinsam._fehlertext(programmfehler)
    assert "KeyError: 'Albers'" in text and "Diagnose kopieren" in text
    assert protokolliert == [programmfehler]

    assert "anderen Programm" in desktop_gemeinsam._fehlertext(PermissionError(13, "Permission denied"))
    assert protokolliert == [programmfehler]


def test_url_oeffnen_meldet_fehlschlag(qtbot, monkeypatch):
    """Teil 9 Nr. 10: liefert openUrl False, kommt eine Meldung mit dem Pfad."""
    import desktop_gemeinsam

    meldungen = []
    monkeypatch.setattr(desktop_gemeinsam.QMessageBox, "warning", lambda *a, **k: meldungen.append(a[2]))
    monkeypatch.setattr(desktop_gemeinsam.QDesktopServices, "openUrl", lambda url: False)
    assert desktop_gemeinsam._url_oeffnen(None, desktop_gemeinsam.QUrl("https://example.org"),
                                          "https://example.org") is False
    assert meldungen and "https://example.org" in meldungen[0]

    monkeypatch.setattr(desktop_gemeinsam.QDesktopServices, "openUrl", lambda url: True)
    assert desktop_gemeinsam._url_oeffnen(None, desktop_gemeinsam.QUrl("https://example.org"), "x") is True
    assert len(meldungen) == 1


def test_ansichtswechsel_bei_schreibfehler_wechselt_trotzdem(qtbot, termin, monkeypatch):
    """Der Wechsel läuft trotz Schreibfehler weiter; die Eingaben bleiben ungespeichert stehen."""
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Zorn", startnummer=1, disziplin="Flächensuche")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.ergebnis_tab
    fenster.rahmen.oeffnen("ergebnisse")
    tab.punkte_eintragen(0, "Flächensuche", "58", "38")
    monkeypatch.setattr("desktop_ergebnis_speichern.eintragen_ergebnis", _schreibfehler)
    ueberall_ersetzen(monkeypatch, "_db_fehler_anzeigen", lambda *a, **k: None)
    rueckfragen_beantworten(monkeypatch, QMessageBox.Yes)

    fenster.rahmen.oeffnen("teilnehmer")

    assert fenster.rahmen.aktueller_schluessel() == "teilnehmer"
    assert tab.hat_ungespeicherte_aenderungen()


def test_dialoge_fokus_und_groesse(qtbot, tmp_path, monkeypatch):
    """Teil 2 Nr. 6 und 7: Fokus im ersten Eingabefeld (auch nach der Pflichtfeld-Meldung),
    Veranstaltungsdialog auf den Bildschirm begrenzt."""
    teilnehmer = TeilnehmerDialog(vergebene_nummern=set())
    qtbot.addWidget(teilnehmer)
    teilnehmer.show()
    assert teilnehmer.focusWidget() is teilnehmer.nachname
    teilnehmer.nachname.setText("Muster")
    meldungen_stumm(monkeypatch, "warning")
    teilnehmer._pruefen_und_akzeptieren()
    assert teilnehmer.focusWidget() is teilnehmer.vorname

    veranstaltung = _neuer_termin_dialog(qtbot, tmp_path, monkeypatch)
    veranstaltung.show()
    assert veranstaltung.focusWidget() is veranstaltung.verein
    frei = veranstaltung.screen().availableGeometry()
    assert veranstaltung.height() <= int(frei.height() * DIALOG_MAX_HOEHE_ANTEIL) + 1


def test_a9_kleinigkeiten(qtbot, monkeypatch):
    """UX-Test 03.11.2026, X14/X15: Pflichtfeld-Meldung nennt nur die fehlenden Felder,
    „14.11.26“ wird zu 14.11.2026, die Hilfe hat ein Inhaltsverzeichnis und nennt den
    Papierkorb, das Versionsfenster schließt mit Enter."""
    from desktop_dialoge import _HILFE_HTML, _hilfe_mit_inhaltsverzeichnis
    from desktop_programm import VersionDialog as _VersionDialog

    dialog = TeilnehmerDialog(vergebene_nummern=set())
    qtbot.addWidget(dialog)
    dialog.nachname.setText("Muster")
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    dialog._pruefen_und_akzeptieren()
    assert warnungen == ["Bitte noch ausfüllen: „Vorname“, „Rufname Hund“."]
    dialog.vorname.setText("Max")
    warnungen.clear()
    dialog._pruefen_und_akzeptieren()
    assert warnungen == ["Bitte noch „Rufname Hund“ ausfüllen."]

    termin_dialog = VeranstaltungsDialog(vorbelegung={"verein": "HSV", "datum": "2026-11-14"}, bearbeiten=True)
    qtbot.addWidget(termin_dialog)
    termin_dialog.datum.setText("14.11.26")
    termin_dialog._jahr_ergaenzen()
    assert termin_dialog.datum.text() == "14.11.2026"

    html = _hilfe_mit_inhaltsverzeichnis(_HILFE_HTML)
    assert "<b>Inhalt:</b>" in html and 'href="#abschnitt0"' in html and 'name="abschnitt0"' in html
    assert "Papierkorb" in _HILFE_HTML and "unwiderruflich" not in _HILFE_HTML
    assert "gewählten Richter" not in _HILFE_HTML

    version = _VersionDialog()
    qtbot.addWidget(version)
    schliessen = next(b for b in version.findChildren(QPushButton) if b.text() == "Schließen")
    assert schliessen.isDefault()
    # Abschluss-QS A11: Enter auf einem anderen fokussierten Knopf löst diesen aus, nicht „Schließen“.
    geklickt = []
    updates = next(b for b in version.findChildren(QPushButton) if b.text() == "Nach Updates suchen")
    updates.clicked.disconnect()
    updates.clicked.connect(lambda: geklickt.append(True))
    version.show()
    updates.setFocus()
    qtbot.keyClick(updates, Qt.Key_Return)
    assert geklickt and version.result() == 0


def test_ja_nein_setzt_vorgabe_und_wertet_antwort_aus(monkeypatch):
    """Abschluss-QS 15.10.2026 (A19c): gemeinsamer Helfer für Ja/Nein-Rückfragen - Vorgabe
    „Nein“, außer ausdrücklich „Ja“ gewünscht; nur „Ja“ ergibt True."""
    import desktop_gemeinsam

    aufrufe = []
    antwort = [QMessageBox.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: aufrufe.append(a) or antwort[0])

    assert desktop_gemeinsam._ja_nein(None, "Titel", "Text?") is True
    assert aufrufe[-1] == (None, "Titel", "Text?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    assert desktop_gemeinsam._ja_nein(None, "T", "X", vorgabe_ja=True) is True
    assert aufrufe[-1][4] == QMessageBox.Yes
    for antwort[0] in (QMessageBox.No, QMessageBox.Cancel, QMessageBox.NoButton):  # Esc/Schließen
        assert desktop_gemeinsam._ja_nein(None, "T", "X") is False


def test_dialoge_werden_nach_exec_freigegeben_und_wartecursor_zurueckgesetzt(qtbot, monkeypatch):
    """Desktop-Prüfung 14.10.2026, Teil 2 Nr. 9, Teil 6 Nr. 7/8: Dialoge bleiben nicht als
    Kinder liegen; der Wartecursor wird auch bei einem Fehler zurückgesetzt."""
    from PySide6.QtWidgets import QApplication, QWidget

    import desktop_einstellungen
    import desktop_gemeinsam

    eltern = QWidget()
    qtbot.addWidget(eltern)
    dialog = QDialog(eltern)
    monkeypatch.setattr(dialog, "exec", lambda: QDialog.Accepted)
    assert desktop_gemeinsam._ausfuehren(dialog) == QDialog.Accepted
    qtbot.waitUntil(lambda: not eltern.findChildren(QDialog), timeout=WARTEZEIT_MS)

    # Echte Aufrufstelle: das Versionsfenster bleibt nicht als Kind des Hauptfensters liegen.
    monkeypatch.setattr(VersionDialog, "exec", lambda self: QDialog.Rejected)
    fenster = QWidget()
    qtbot.addWidget(fenster)
    desktop_einstellungen.EinstellungenAnsicht._version_anzeigen(fenster)
    qtbot.waitUntil(lambda: not fenster.findChildren(VersionDialog), timeout=WARTEZEIT_MS)

    with pytest.raises(RuntimeError):
        with desktop_gemeinsam._wartecursor():
            assert QApplication.overrideCursor() is not None
            raise RuntimeError("Export kaputt")
    assert QApplication.overrideCursor() is None


def test_ansichtswechsel_abbrechen_bleibt_bei_den_ergebnissen(qtbot, termin, monkeypatch):
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    assert fenster.rahmen.oeffnen("ergebnisse")
    monkeypatch.setattr(type(fenster.ergebnis_tab), "hat_ungespeicherte_aenderungen", lambda self: True)
    rueckfragen_beantworten(monkeypatch, QMessageBox.Cancel)

    fenster.rahmen.seitenleiste.knopf("teilnehmer").click()

    assert fenster.rahmen.aktueller_schluessel() == "ergebnisse"
    assert fenster.rahmen.aktuelle_ansicht() is fenster.ergebnis_tab
    assert fenster.rahmen.seitenleiste.knopf("ergebnisse").isChecked()
    assert not fenster.rahmen.seitenleiste.knopf("teilnehmer").isChecked()


# --- Sicherheitskorrektur Q-1 (07.10.2026), Details folgen ----


@pytest.mark.parametrize("aktion, ziel", [("ueberschreiben", "Pruefung.sqlite"), ("kopie", "pruefung (2).sqlite")])
def test_q1_wiederherstellen_konflikt_wird_abgefragt(tmp_path, aktion, ziel):
    (tmp_path / "Pruefung.sqlite").write_bytes(b"")
    abgefragt = []

    def aktion_fuer(name):
        abgefragt.append(name)
        return aktion

    entscheidungen, _ = _wiederherstellungsziele_planen(
        ["pruefung.sqlite"], {"Pruefung.sqlite"}, tmp_path, aktion_fuer
    )

    assert abgefragt == ["pruefung.sqlite"]
    assert entscheidungen == {"pruefung.sqlite": ziel}


def test_q1_offener_termin_wird_erkannt(qtbot, tmp_path, monkeypatch):
    (tmp_path / "Pruefung.sqlite").write_bytes(b"")
    ueberall_ersetzen(monkeypatch, "termine_ordner", lambda: tmp_path)
    monkeypatch.setattr("app.QFileDialog.getOpenFileName", lambda *a, **k: ("sicherung.zip", ""))
    monkeypatch.setattr("desktop_verwaltung.sicherung_inhalt", lambda *a, **k: ["pruefung.sqlite"])
    tab = DatensicherungTab(aktueller_pfad=str(tmp_path / "Pruefung.sqlite"))
    qtbot.addWidget(tab)
    abgefragt = []
    monkeypatch.setattr(
        Wiederherstellung, "_konflikt_abfragen",
        lambda _self, name, ist_offener_termin=False: abgefragt.append((name, ist_offener_termin)) or "ueberspringen",
    )

    tab._sicherung_wiederherstellen()

    assert abgefragt == [("pruefung.sqlite", True)]


def test_q1_wiederherstellen_neue_eintraege_kollidieren_nicht(tmp_path):
    entscheidungen, _ = _wiederherstellungsziele_planen(
        ["A.sqlite", "a.sqlite"], set(), tmp_path, lambda name: pytest.fail("keine Rückfrage erwartet")
    )

    assert entscheidungen == {"A.sqlite": "A.sqlite", "a.sqlite": "a (2).sqlite"}


def test_einstellungen_schriftgroesse_vergroessert_und_bleibt_gespeichert(qtbot, termin, darstellung_speicher):
    """UX-Test 03.11.2026, X2: „Einstellungen → Schriftgröße“ vergrößert die Anwendungsschrift (Grundschrift
    11 pt, Marco 23.12.2026) samt Seitenleiste und Knöpfen; „Normal“ stellt den Ausgangswert wieder her."""
    import desktop_darstellung as darstellung

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(1400, 820)
    fenster.show()
    knoepfe = fenster.einstellungen_ansicht.schrift_knoepfe
    assert set(knoepfe) == {"normal", "gross", "sehr_gross"}
    assert knoepfe["normal"].isChecked()
    _darstellung_anwenden(QApplication.instance())
    basis = QApplication.instance().font().pointSizeF()
    assert basis == pytest.approx(11, abs=0.1)

    def beschriftungen():
        return [w.fontInfo().pointSizeF() for w in (
            fenster.rahmen.seitenleiste.knopf("teilnehmer"), fenster.teilnehmer_tab.hinzufuegen_btn)]

    vorher = beschriftungen()
    assert vorher == pytest.approx([basis, basis], abs=0.5)

    knoepfe["sehr_gross"].click()
    assert darstellung_speicher["schrift"] == "sehr_gross"
    assert darstellung.schrift_faktor() == 1.3
    assert QApplication.instance().font().pointSizeF() == pytest.approx(basis * 1.3, abs=0.1)
    assert beschriftungen() == pytest.approx([pt * 1.3 for pt in vorher], abs=0.8)

    knoepfe["normal"].click()
    assert QApplication.instance().font().pointSizeF() == pytest.approx(basis, abs=0.1)
    assert beschriftungen() == pytest.approx(vorher, abs=0.1)


def test_einstellungen_haben_design_ohne_akzentfarbe(qtbot, termin, darstellung_speicher):
    """Marco 21.11.2026 („Schiefer und Signal“): „Design“ mit drei Einträgen (seit der Seitenleiste unter
    „Einstellungen“), die frühere Akzentfarb-Wahl ist entfallen."""
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)

    einstellungen = fenster.einstellungen_ansicht
    assert set(einstellungen.design_knoepfe) == {"schiefer", "dunkel", "kontrast"}
    assert not hasattr(fenster, "_theme_actions")
    assert [name for name, knopf in einstellungen.design_knoepfe.items() if knopf.isChecked()] == ["schiefer"]
    texte = [label.text() for label in einstellungen.findChildren(QLabel)]
    assert "Design" in texte
    assert "Akzentfarbe" not in texte and "Hintergrund" not in texte


def test_designwechsel_setzt_stylesheet_und_speichert(qtbot, termin, darstellung_speicher):
    import desktop_darstellung as darstellung

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    qapp = QApplication.instance()

    fenster.einstellungen_ansicht.design_knoepfe["dunkel"].click()
    assert darstellung_speicher["design"] == "dunkel"
    assert qapp.styleSheet() == _erzeuge_qss("dunkel")
    assert darstellung._aktueller_stil.lower() == "fusion"
    assert darstellung._aktives_design == "dunkel"

    fenster.einstellungen_ansicht.design_knoepfe["schiefer"].click()
    assert qapp.styleSheet() == _erzeuge_qss("schiefer")
    assert darstellung._aktives_design == "schiefer"
    assert darstellung._aktueller_stil == darstellung._ursprung_stil


def test_designwechsel_behaelt_ungespeicherte_ergebnisse(qtbot, termin, darstellung_speicher):
    """Die Ergebniserfassung wird beim Designwechsel nur umgefärbt, nicht neu geladen -
    eine noch nicht gespeicherte Eingabe bleibt erhalten und bekommt die neue Farbe."""
    import desktop_darstellung as darstellung

    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Zorn", startnummer=1, disziplin="Flächensuche")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.ergebnis_tab

    tab.punkte_eintragen(0, "Flächensuche", "58", "38")
    assert tab.zeile_ungespeichert(0)

    fenster.einstellungen_ansicht.design_knoepfe["dunkel"].click()

    assert tab.punkte(0, "Flächensuche") == ("58", "38")
    assert tab.zeile_ungespeichert(0)
    dunkel_gelb = darstellung._DESIGNS["dunkel"]["ungespeichert_bg"].lower()
    assert tab.zellzustand(0, "Flächensuche", "suche")["hintergrund"] == dunkel_gelb


def test_rueckweg_zu_schiefer_stellt_ursprungsstil_her(qtbot, termin, darstellung_speicher, monkeypatch):
    """Unter offscreen ist der Ursprungsstil ohnehin "fusion" - damit der Rückweg
    Dunkel -> Schiefer wirklich einen Stilwechsel prüft, wird hier "windows" als
    Ursprungsstil vorgegeben (auf allen Plattformen verfügbar)."""
    import desktop_darstellung as darstellung

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    qapp = QApplication.instance()
    darstellung._darstellung_anwenden(qapp)  # Ursprung erfassen
    monkeypatch.setattr(darstellung, "_ursprung_stil", "windows")

    fenster.einstellungen_ansicht.design_knoepfe["dunkel"].click()
    assert darstellung._aktueller_stil == "fusion"
    fenster.einstellungen_ansicht.design_knoepfe["schiefer"].click()
    assert darstellung._aktueller_stil == "windows"
    qapp.setStyleSheet("")
    assert qapp.style().name().lower() == "windows"


def test_design_ohne_beschreibbaren_hakenordner_startet_trotzdem(darstellung_speicher, monkeypatch, tmp_path):
    """Kann das Häkchen-Bild nicht geschrieben werden, darf das weder den Start noch den
    Designwechsel abbrechen."""
    import desktop_darstellung as darstellung

    unmoeglich = tmp_path / "datei_statt_ordner"
    unmoeglich.write_text("x")
    monkeypatch.setattr(darstellung, "_haken_pfad", lambda: str(unmoeglich / "unter" / "haken.png"))
    darstellung_speicher["design"] = "dunkel"

    darstellung._darstellung_anwenden(QApplication.instance())

    assert darstellung._aktives_design == "dunkel"
    assert QApplication.instance().styleSheet() == _erzeuge_qss("dunkel")


def test_helles_design_bleibt_hell_bei_dunklem_systemschema(darstellung_speicher):
    """Desktop-Prüfung 14.10.2026, Teil 9 Nr. 1: Bei dunklem System-Farbschema ("Apps:
    dunkel") lieferte das damalige "hell" dunkle Scrollbereiche/Listen mit fast schwarzer
    Schrift. Helle Designs (heute "schiefer") setzen eine feste helle Palette, egal welche
    Palette vorher galt."""
    import desktop_darstellung as darstellung
    from PySide6.QtGui import QColor

    qapp = QApplication.instance()
    dunkel = QPalette()
    for rolle, farbe in ((QPalette.Window, "#1e1e1e"), (QPalette.Base, "#2d2d2d"),
                         (QPalette.WindowText, "#ffffff"), (QPalette.Text, "#ffffff")):
        dunkel.setColor(rolle, QColor(farbe))
    qapp.setPalette(dunkel)
    darstellung_speicher["design"] = "schiefer"

    darstellung._darstellung_anwenden(qapp)

    palette = qapp.palette()
    assert palette.color(QPalette.Window).lightness() > 200
    assert palette.color(QPalette.Base).lightness() > 200
    assert palette.color(QPalette.WindowText).lightness() < 100
    assert palette.color(QPalette.Text).lightness() < 100
    hinweise = qapp.styleHints()
    if hasattr(Qt, "ColorScheme") and hasattr(hinweise, "setColorScheme"):
        darstellung_speicher["design"] = "dunkel"
        darstellung._darstellung_anwenden(qapp)
        assert qapp.palette().color(QPalette.Base).lightness() < 100


def test_stylesheet_parst_mit_sonderzeichen_im_hakenpfad(qtbot, darstellung_speicher, monkeypatch):
    """Desktop-Prüfung 14.10.2026, Teil 9 Nr. 2: Ein Umlaut oder Apostroph im Pfad des
    Häkchen-Bildes ließ Qt ohne Anführungszeichen das ganze Stylesheet verwerfen ("Could not
    parse application stylesheet") - für alle Designs prüfen."""
    import desktop_darstellung as darstellung
    from PySide6.QtCore import qInstallMessageHandler
    from PySide6.QtWidgets import QCheckBox, QListWidget, QListWidgetItem

    monkeypatch.setattr(darstellung, "_haken_pfad", lambda: "C:/Users/Jürgen O'Brien (x)/SHS/haken.png")
    meldungen = []
    alter_handler = qInstallMessageHandler(lambda _art, _kontext, text: meldungen.append(text))
    qapp = QApplication.instance()
    try:
        for design in darstellung._DESIGNS:
            qapp.setStyleSheet(darstellung._erzeuge_qss(design))
            box = QCheckBox("x")
            liste = QListWidget()
            eintrag = QListWidgetItem("y", liste)
            eintrag.setCheckState(Qt.Checked)
            qtbot.addWidget(box)
            qtbot.addWidget(liste)
            box.ensurePolished()
            liste.ensurePolished()
            assert not [m for m in meldungen if "Could not parse" in m], (design, meldungen)
    finally:
        qInstallMessageHandler(alter_handler)


def test_haken_bild_wird_je_lauf_neu_geschrieben(darstellung_speicher, monkeypatch, tmp_path):
    """Desktop-Prüfung 14.10.2026, Teil 9 Nr. 3: eine schon vorhandene Datei wird nicht
    ungeprüft übernommen, sondern beim ersten Bedarf im Lauf ersetzt."""
    import desktop_darstellung as darstellung
    from PySide6.QtGui import QImage

    ziel = tmp_path / "SHS" / "haken.png"
    ziel.parent.mkdir()
    ziel.write_bytes(b"fremd")
    monkeypatch.setattr(darstellung, "_haken_pfad", lambda: str(ziel).replace("\\", "/"))
    monkeypatch.setattr(darstellung, "_haken_geschrieben", set())

    darstellung._haken_bild_bereitstellen()

    bild = QImage(str(ziel))
    assert not bild.isNull() and bild.width() == 32
    assert list(ziel.parent.iterdir()) == [ziel]
    assert darstellung._haken_geschrieben
    # Dunkles Design: dunkles Häkchen auf hellem Akzent, eigene Datei daneben.
    darstellung._haken_bild_bereitstellen("#1A1F22")
    dunkel = ziel.parent / "haken_1A1F22.png"
    assert QImage(str(dunkel)).pixelColor(13, 23).name() == "#1a1f22"


def test_haken_bild_fehlschlag_hinterlaesst_keine_zwischendatei(darstellung_speicher, monkeypatch, tmp_path):
    """Scheitert das Ersetzen, bleibt keine .tmp-Datei liegen und der nächste Designwechsel
    versucht es erneut."""
    import desktop_darstellung as darstellung

    ziel = tmp_path / "haken.png"
    monkeypatch.setattr(darstellung, "_haken_pfad", lambda: str(ziel).replace("\\", "/"))
    monkeypatch.setattr(darstellung, "_haken_geschrieben", set())

    def ersetzen_scheitert(_quelle, _ziel):
        raise OSError("gesperrt")

    monkeypatch.setattr(darstellung.os, "replace", ersetzen_scheitert)
    darstellung._haken_bild_bereitstellen()

    assert list(tmp_path.iterdir()) == []
    assert not darstellung._haken_geschrieben


def test_haken_bild_kurz_gesperrte_datei_wird_trotzdem_ersetzt(darstellung_speicher, monkeypatch, tmp_path):
    """15.12.2026 (Marco: absichern): Hält ein anderer Prozess die Datei kurz offen (PermissionError),
    versucht _bild_speichern es erneut; bleibt sie gesperrt, gibt es nach drei Versuchen auf."""
    import desktop_darstellung as darstellung
    from PySide6.QtGui import QImage

    ziel = tmp_path / "haken.png"
    monkeypatch.setattr(darstellung, "_haken_pfad", lambda: str(ziel).replace("\\", "/"))
    monkeypatch.setattr(darstellung, "_haken_geschrieben", set())
    monkeypatch.setattr(darstellung, "_ERSETZEN_PAUSE_S", 0)
    echtes_replace = darstellung.os.replace
    versuche = []

    def einmal_gesperrt(quelle, ziel_pfad):
        versuche.append(1)
        if len(versuche) == 1:
            raise PermissionError(13, "gesperrt")
        echtes_replace(quelle, ziel_pfad)

    monkeypatch.setattr(darstellung.os, "replace", einmal_gesperrt)
    darstellung._haken_bild_bereitstellen()
    assert len(versuche) == 2
    assert QImage(str(ziel)).width() == 32
    assert list(tmp_path.iterdir()) == [ziel]

    # Dauerhaft gesperrt: drei Versuche, kein Bild, keine Zwischendatei.
    ziel.unlink()
    monkeypatch.setattr(darstellung, "_haken_geschrieben", set())
    versuche.clear()

    def immer_gesperrt(_quelle, _ziel):
        versuche.append(1)
        raise PermissionError(13, "gesperrt")

    monkeypatch.setattr(darstellung.os, "replace", immer_gesperrt)
    darstellung._haken_bild_bereitstellen()
    assert len(versuche) == 3
    assert list(tmp_path.iterdir()) == []
    assert not darstellung._haken_geschrieben


def test_standardknoepfe_deutsch(qapp):
    """UX-Test 02.10.2026, U6: Standardknöpfe erscheinen deutsch (Ja/Nein/Abbrechen), auch
    ohne mitgelieferte qtbase_de.qm; andere Texte bleiben unverändert."""
    import desktop_gemeinsam
    from PySide6.QtCore import QCoreApplication

    vorher = list(desktop_gemeinsam._installierte_uebersetzer)
    try:
        desktop_gemeinsam.deutsche_qt_texte_laden(qapp)
        box = QMessageBox()
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        assert sorted(b.text() for b in box.buttons()) == ["&Ja", "&Nein"]
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        assert sorted(b.text() for b in knoepfe.buttons()) == ["Abbrechen", "OK"]
        assert QCoreApplication.translate("IrgendeinKontext", "Hallo") == "Hallo"
    finally:
        for uebersetzer in desktop_gemeinsam._installierte_uebersetzer[len(vorher):]:
            qapp.removeTranslator(uebersetzer)
        desktop_gemeinsam._installierte_uebersetzer[:] = vorher


def test_absturzprotokoll_schreibt_start_und_unbehandelte_fehler(tmp_path, monkeypatch):
    """UX-Test 02.10.2026, P1: Startzeile und unbehandelte Fehler landen im
    Absturzprotokoll; eine zu große Datei beginnt von vorn."""
    import faulthandler
    import sys

    import desktop_gemeinsam

    aktiviert = {}
    # pytest hat faulthandler selbst aktiv - hier nur den Aufruf prüfen, nicht umbiegen.
    monkeypatch.setattr(faulthandler, "enable", lambda **kw: aktiviert.update(kw))
    monkeypatch.setattr(sys, "excepthook", lambda *a: None)
    monkeypatch.setattr(desktop_gemeinsam, "_ABSTURZPROTOKOLL_MAX_BYTES", 200)
    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_datei", None)
    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_pfad", None)

    alt = tmp_path / desktop_gemeinsam.ABSTURZPROTOKOLL_DATEINAME
    alt.write_text("x" * 500, encoding="utf-8")

    pfad = desktop_gemeinsam.absturzprotokoll_einrichten("9.9.9", ordner=tmp_path)
    assert pfad == alt
    # Teil 9 Nr. 4: die zu große Datei wird zur .alt-Datei statt geleert zu werden.
    rotiert = tmp_path / desktop_gemeinsam.ABSTURZPROTOKOLL_ALT_DATEINAME
    assert rotiert.read_text(encoding="utf-8") == "x" * 500
    assert aktiviert["file"] is desktop_gemeinsam._absturzprotokoll_datei

    try:
        raise RuntimeError("Testfehler P1")
    except RuntimeError:
        sys.excepthook(*sys.exc_info())
    desktop_gemeinsam._absturzprotokoll_datei.close()

    inhalt = pfad.read_text(encoding="utf-8")
    assert "x" * 500 not in inhalt
    assert "Version 9.9.9" in inhalt
    assert "RuntimeError: Testfehler P1" in inhalt

    # "Diagnose kopieren" nimmt kurz nach der Rotation das Ende der alten Datei mit.
    assert "x" * 500 in desktop_gemeinsam.diagnose_text("9.9.9")


def test_absturzprotokoll_zaehlt_wiederholungen_und_begrenzt_den_lauf(tmp_path, monkeypatch):
    """Teil 9 Nr. 4: ein wiederkehrender gleicher Fehler steht nur einmal im Protokoll (beim
    Programmende mit Anzahl), und ein Lauf schreibt höchstens _PROTOKOLL_LAUF_MAX_BYTES."""
    import desktop_gemeinsam

    datei = open(tmp_path / "protokoll.txt", "w", encoding="utf-8")
    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_datei", datei)
    for _ in range(250):
        desktop_gemeinsam.fehler_protokollieren(KeyError("Albers"))
    desktop_gemeinsam._protokoll_eintrag("Qt-Meldung", "QPainter::begin: Paint device returned engine == 0")
    desktop_gemeinsam._wiederholungen_schreiben(datei)

    monkeypatch.setattr(desktop_gemeinsam, "_PROTOKOLL_LAUF_MAX_ZEICHEN", 2000)
    for nummer in range(100):
        desktop_gemeinsam._protokoll_eintrag("Qt-Meldung", f"Warnung {nummer} " + "y" * 50)
    datei.close()

    inhalt = (tmp_path / "protokoll.txt").read_text(encoding="utf-8")
    assert inhalt.count("KeyError: 'Albers'") == 2  # Eintrag + Zeile in der Zusammenfassung
    assert "249× wiederholt: KeyError: 'Albers'" in inhalt
    assert "QPainter::begin" in inhalt
    assert "Protokoll für diesen Programmlauf voll, weitere Einträge" in inhalt
    assert "Warnung 99" not in inhalt and len(inhalt) < 3000


def test_absturzprotokoll_qt_meldungen_eigene_grenze_und_kein_selbstblock(tmp_path, monkeypatch):
    """Verifikation A9: Qt-Meldungen verdrängen keinen späteren Fehler, und ein Eintrag, der
    während des Schreibens im selben Thread entsteht, blockiert nicht."""
    import desktop_gemeinsam

    datei = open(tmp_path / "protokoll.txt", "w", encoding="utf-8")
    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_datei", datei)
    monkeypatch.setattr(desktop_gemeinsam, "_PROTOKOLL_QT_MAX_ZEICHEN", 500)
    for nummer in range(50):
        desktop_gemeinsam._protokoll_eintrag("Qt-Meldung", f"Warnung {nummer}", qt_meldung=True)

    class _Schreiber:
        """Simuliert eine Qt-Warnung, die beim Schreiben im selben Thread entsteht."""
        def write(self, text):
            desktop_gemeinsam._protokoll_eintrag("Qt-Meldung", "verschachtelt", qt_meldung=True)
            datei.write(text)

        def flush(self):
            datei.flush()

    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_datei", _Schreiber())
    desktop_gemeinsam.fehler_protokollieren(RuntimeError("später echter Fehler"))
    datei.close()
    inhalt = (tmp_path / "protokoll.txt").read_text(encoding="utf-8")
    assert "weitere Qt-Meldungen entfallen" in inhalt and "Warnung 49" not in inhalt
    assert "RuntimeError: später echter Fehler" in inhalt and "verschachtelt" not in inhalt


def test_qt_warnungen_landen_im_absturzprotokoll(qtbot, tmp_path, monkeypatch):
    """Teil 9 Nr. 8: Qt-Warnungen gehen im installierten Programm nicht mehr verloren;
    Debug-Meldungen bleiben draußen."""
    from PySide6.QtCore import qDebug, qInstallMessageHandler, qWarning

    import desktop_gemeinsam

    datei = open(tmp_path / "protokoll.txt", "w", encoding="utf-8")
    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_datei", datei)
    alter_handler = desktop_gemeinsam.qt_meldungen_protokollieren()
    try:
        qWarning("Could not parse application stylesheet")
        qDebug("nur Debug")
    finally:
        qInstallMessageHandler(alter_handler)
    datei.close()
    inhalt = (tmp_path / "protokoll.txt").read_text(encoding="utf-8")
    assert "Qt-Meldung" in inhalt and "Could not parse application stylesheet" in inhalt
    assert "nur Debug" not in inhalt


def test_absturzprotokoll_ohne_schreibrecht_startet_trotzdem(tmp_path):
    """Kann das Protokoll nicht angelegt werden, liefert die Funktion None, statt den
    Programmstart abzubrechen."""
    import desktop_gemeinsam

    unmoeglich = tmp_path / "datei_statt_ordner"
    unmoeglich.write_text("x")
    assert desktop_gemeinsam.absturzprotokoll_einrichten("9.9.9", ordner=unmoeglich) is None


def test_exportdateiname_und_ablageort_bleiben_im_ablageordner(tmp_path):
    """Sicherheitskorrektur I-3: Ein Datum aus einer fremden Termin-Datei darf den Dateinamen nicht
    zum Pfad machen, und ohne Nachfrage landet jede Datei im Ablageort."""
    import os

    import desktop_gemeinsam
    from db import init_db, set_veranstaltung

    conn = init_db(str(tmp_path / "t.sqlite"))
    try:
        set_veranstaltung(conn, verein="V", datum="x\\..\\..\\..\\AUSSERHALB")
        name = desktop_gemeinsam._export_dateiname(conn, "Teilnehmerliste")
        assert "\\" not in name and "/" not in name and name.endswith(".pdf")
        set_veranstaltung(conn, verein="V", datum="2026-11-14")
        assert desktop_gemeinsam._export_dateiname(conn, "Zeitplan") == "Zeitplan_2026-11-14.pdf"
    finally:
        conn.close()
    ablage = desktop_gemeinsam._Ablageort(str(tmp_path / "Ausdrucke"))
    desktop_gemeinsam._ohne_nachfrage_speichern(True)
    try:
        for vorschlag in ("Liste_x\\..\\..\\AUSSERHALB.csv", "../../AUSSERHALB.csv", "/etc/AUSSERHALB.csv", ".."):
            ziel = desktop_gemeinsam._speicherort_waehlen(None, ablage, "Speichern", vorschlag, "CSV (*.csv)")
            assert os.path.dirname(os.path.abspath(ziel)) == os.path.abspath(ablage.pfad), vorschlag
    finally:
        desktop_gemeinsam._ohne_nachfrage_speichern(False)


def test_dateiname_teil_ist_begrenzt_und_schnell():
    """Sicherheitskorrektur I-2: Auch ein sehr langer Wert mit viel Leerraum braucht kaum Zeit."""
    import time

    import desktop_gemeinsam

    beginn = time.monotonic()
    ergebnis = desktop_gemeinsam._dateiname_teil("A" + " " * 400_000 + "B")
    assert time.monotonic() - beginn < 2
    assert len(ergebnis) <= 120
    assert desktop_gemeinsam._dateiname_teil("Meier/Schulz") == "Meier-Schulz"
    assert desktop_gemeinsam._dateiname_teil("") == "Teilnehmer"


def test_diagnose_text_ohne_benutzerpfad_und_mit_protokollende(tmp_path, monkeypatch):
    """Rückmeldung 13.10.2026: Diagnose zum Kopieren - Version, System, Ende des
    Absturzprotokolls; der Benutzerordner erscheint nur als "~", der Benutzername als
    "<Benutzer>" - auch in repr()-Schreibweise und anderer Groß-/Kleinschreibung."""
    from pathlib import Path

    import desktop_gemeinsam

    heim = tmp_path / "Benutzer" / "MaxMuster"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: heim))
    monkeypatch.setenv("USERNAME", "MaxMuster")
    protokoll = heim / "SHS-Pruefungsprogramm" / desktop_gemeinsam.ABSTURZPROTOKOLL_DATEINAME
    protokoll.parent.mkdir(parents=True)
    protokoll.write_text(
        "alte Zeile\n" * 100
        + f'File "{heim}\\x.py", line 1\n'
        + f"FileNotFoundError: {str(heim / 'x.db')!r}\n"
        + f"{str(heim).lower()}\\klein.txt und {heim.as_posix()}/vor.txt\n"
        + "RuntimeError: zuletzt (Benutzer maxmuster)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_pfad", protokoll)

    text = desktop_gemeinsam.diagnose_text("9.9.9", fehler="Traceback: aktueller Fehler")
    assert "Version: 9.9.9" in text
    assert "SQLite " in text  # D-2: die gebündelte SQLite-Version gehört in die Diagnose
    assert "Aktueller Fehler:\nTraceback: aktueller Fehler" in text
    assert "RuntimeError: zuletzt (Benutzer <Benutzer>)" in text
    assert text.count("alte Zeile") < 100
    assert "maxmuster" not in text.lower()
    # repr() verdoppelt unter Windows die Backslashes ('C:\\Users\\…'), unter Linux/macOS
    # bleibt es bei "/" - erwartet wird jeweils "~" an Stelle des Heimordners.
    repr_erwartet = repr(str(heim / "x.db"))[1:-1].replace(repr(str(heim))[1:-1], "~")
    assert repr_erwartet.startswith("~") and repr_erwartet in text
    assert "~\\klein.txt" in text and "~/vor.txt" in text

    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_pfad", tmp_path / "fehlt.txt")
    assert "(nicht lesbar)" in desktop_gemeinsam.diagnose_text("9.9.9")


def test_kurzer_benutzername_nur_in_pfaden_ersetzt(tmp_path, monkeypatch):
    """OFFEN.md B1 (19.10.2026): Ein kurzer Name wie "max" wird nur als Ordnername ersetzt,
    nicht in gleichlautendem Text ("max(", "Maxwert"); ab 6 Zeichen auch im Freitext."""
    from pathlib import Path

    import desktop_gemeinsam

    heim = tmp_path / "Users" / "max"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: heim))
    monkeypatch.setenv("USERNAME", "max")
    monkeypatch.setenv("USER", "max")
    monkeypatch.setattr(desktop_gemeinsam, "_kurzpfad", lambda pfad: None)
    text = desktop_gemeinsam._ohne_benutzerpfad(
        f"{heim}\\x.py\nwert = max(a, b) bei Max\nD:\\Daten\\max\\y.db und /home/MAX\nmax\n"
        f"Kein Zugriff auf {heim}.\n{chr(92).join(['D:', 'max', 'y.db'])!r} /home/max.bak")
    zeilen = text.split("\n")
    assert zeilen[0] == "~\\x.py"
    assert zeilen[1] == "wert = max(a, b) bei Max"
    assert zeilen[2] == "D:\\Daten\\<Benutzer>\\y.db und /home/<Benutzer>"
    assert zeilen[3] == "max"
    # Pfad am Satzende (Verifikation 19.10.2026): der Name darf nicht stehen bleiben
    assert "max" not in zeilen[4].lower() and zeilen[4].endswith("<Benutzer>.")
    # repr()-Form mit verdoppelten Backslashes und Ordner mit Endung
    assert "max" not in zeilen[5].lower() and zeilen[5].count("<Benutzer>") == 2

    monkeypatch.setenv("USERNAME", "muster")
    monkeypatch.setenv("USER", "muster")
    assert desktop_gemeinsam._ohne_benutzerpfad("von muster gemeldet") == "von <Benutzer> gemeldet"


def test_diagnose_text_fuehrt_fehler_aus_dem_protokoll_nicht_doppelt_auf(tmp_path, monkeypatch):
    import desktop_gemeinsam

    fehler = "Traceback (most recent call last):\nRuntimeError: steht schon im Protokoll\n"
    protokoll = tmp_path / desktop_gemeinsam.ABSTURZPROTOKOLL_DATEINAME
    protokoll.write_text("--- Start ---\nUnbehandelter Fehler:\n" + fehler, encoding="utf-8")
    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_pfad", protokoll)

    text = desktop_gemeinsam.diagnose_text("9.9.9", fehler=fehler)
    assert "Aktueller Fehler:" not in text
    assert text.count("RuntimeError: steht schon im Protokoll") == 1

    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_pfad", None)
    assert "Aktueller Fehler:" in desktop_gemeinsam.diagnose_text("9.9.9", fehler=fehler)


def test_fehlerfenster_bei_unbehandeltem_fehler_nur_einmal_gleichzeitig(fehlerfenster_hook, monkeypatch):
    """Rückmeldung 13.10.2026: unbehandelte Fehler erscheinen zusätzlich als Fenster; der
    bisherige Hook (Absturzprotokoll) läuft weiter zuerst, und ein Fehler während das
    Fenster offen ist, öffnet kein zweites."""
    import desktop_gemeinsam

    protokolliert, fenster = fehlerfenster_hook
    innen = []

    def zeigen(version, fehler, parent=None):
        fenster.append(fehler)
        _fehler_melden(ValueError("zweiter Fehler"))
        innen.append(desktop_gemeinsam._fehlerfenster_offen)

    monkeypatch.setattr(desktop_gemeinsam, "fehlerfenster_zeigen", zeigen)
    _fehler_melden(RuntimeError("erster Fehler"))

    assert protokolliert == ["erster Fehler", "zweiter Fehler"]
    assert len(fenster) == 1 and "RuntimeError: erster Fehler" in fenster[0]
    assert innen == [True]
    assert desktop_gemeinsam._fehlerfenster_offen is False


def test_fehlerfenster_wiederkehrender_fehler_nur_einmal_je_sitzung(fehlerfenster_hook):
    """Verifikation 13.10.2026: ein ständig wiederkehrender Fehler (z. B. im Timer) darf
    nicht nach jedem OK das nächste Fenster öffnen; ein anderes Fehlerbild schon."""
    protokolliert, fenster = fehlerfenster_hook
    for _ in range(3):
        _fehler_melden(RuntimeError("immer wieder"))
    _fehler_melden(RuntimeError("andere Stelle"), zeile=1)
    _fehler_melden(KeyError("anderer Typ"))

    assert len(protokolliert) == 5
    assert len(fenster) == 3


def test_fehlerfenster_je_aufrufweg_ein_fenster(fehlerfenster_hook):
    """OFFEN.md B2 (19.10.2026): Das Fehlerbild ist Typ plus ganzer Aufrufweg. Derselbe Fehler
    in einer Hilfsfunktion, erreicht über zwei Wege, zeigt zwei Fenster; die Wiederholung über
    denselben Weg (z. B. ein Timer) bleibt bei einem."""
    protokolliert, fenster = fehlerfenster_hook
    for _ in range(3):
        _ueber_weg_melden(_weg_a)
    _ueber_weg_melden(_weg_b)
    _ueber_weg_melden(_weg_b)

    assert len(protokolliert) == 5
    assert len(fenster) == 2


def test_fehlerfenster_nicht_bei_abbruch_ohne_app_oder_im_nebenthread(fehlerfenster_hook, monkeypatch):
    import threading

    import desktop_gemeinsam

    protokolliert, fenster = fehlerfenster_hook
    _fehler_melden(KeyboardInterrupt())

    nebenthread = threading.Thread(target=_fehler_melden, args=(RuntimeError("im Thread"),))
    nebenthread.start()
    nebenthread.join()

    monkeypatch.setattr(QApplication, "instance", staticmethod(lambda: None))
    assert desktop_gemeinsam._fehlerfenster_offen is False
    _fehler_melden(RuntimeError("ohne App"))

    assert len(protokolliert) == 3
    assert fenster == []


def test_fehlerfenster_fehler_beim_anzeigen_und_im_bisherigen_hook_werden_geschluckt(qtbot, monkeypatch):
    import desktop_gemeinsam

    def kaputter_hook(*_a):
        raise OSError("keine Konsole")

    def kaputtes_fenster(*_a, **_k):
        raise RuntimeError("Fenster kaputt")

    monkeypatch.setattr(sys, "excepthook", kaputter_hook)
    monkeypatch.setattr(desktop_gemeinsam, "_gezeigte_fehler", set())
    monkeypatch.setattr(desktop_gemeinsam, "fehlerfenster_zeigen", kaputtes_fenster)
    desktop_gemeinsam.fehlerfenster_einrichten("9.9.9")

    _fehler_melden(ValueError("Original"))  # darf selbst nichts auslösen
    assert desktop_gemeinsam._fehlerfenster_offen is False
    assert len(desktop_gemeinsam._gezeigte_fehler) == 1


def test_fehlerfenster_kopieren_schliesst_nicht_und_fuellt_zwischenablage(qtbot, monkeypatch):
    import desktop_gemeinsam

    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_pfad", None)
    beobachtet = {}

    def exec_(box):
        box.show()
        knopf = next(b for b in box.buttons() if b.text() == "Fehlerbericht kopieren")
        knopf.click()
        beobachtet["sichtbar_nach_klick"] = box.isVisible()
        beobachtet["knoepfe"] = [b.text() for b in box.buttons()]
        beobachtet["format"] = box.textFormat()
        box.close()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", exec_)
    desktop_gemeinsam.fehlerfenster_zeigen("9.9.9", "RuntimeError: <b>Name</b>")

    assert beobachtet["sichtbar_nach_klick"]
    assert "Protokoll-Ordner öffnen" not in beobachtet["knoepfe"]
    assert beobachtet["format"] == Qt.PlainText
    zwischenablage = QApplication.clipboard().text()
    assert "Version: 9.9.9" in zwischenablage and "RuntimeError: <b>Name</b>" in zwischenablage


def test_fehlerfenster_protokoll_ordner_oeffnen(qtbot, tmp_path, monkeypatch):
    import desktop_gemeinsam

    protokoll = tmp_path / desktop_gemeinsam.ABSTURZPROTOKOLL_DATEINAME
    protokoll.write_text("", encoding="utf-8")
    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_pfad", protokoll)
    gezeigt = []
    monkeypatch.setattr(desktop_gemeinsam, "_ordner_zeigen", lambda pfad, parent=None: gezeigt.append(pfad))

    def exec_(box):
        next(b for b in box.buttons() if b.text() == "Protokoll-Ordner öffnen").click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", exec_)
    desktop_gemeinsam.fehlerfenster_zeigen("9.9.9", "RuntimeError: x")
    assert gezeigt == [str(protokoll)]


def test_version_dialog_diagnose_kopieren_und_protokoll_ordner(qtbot, tmp_path, monkeypatch):
    import desktop_gemeinsam

    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_pfad", None)
    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    knoepfe = {b.text(): b for b in dialog.findChildren(QPushButton)}
    assert not knoepfe["Protokoll-Ordner öffnen"].isEnabled()
    knoepfe["Diagnose kopieren"].click()
    assert QApplication.clipboard().text().startswith("SHS-Prüfungsprogramm – Diagnose")
    assert dialog._diagnose_status.text() == "Diagnose kopiert."

    protokoll = tmp_path / desktop_gemeinsam.ABSTURZPROTOKOLL_DATEINAME
    protokoll.write_text("", encoding="utf-8")
    monkeypatch.setattr(desktop_gemeinsam, "_absturzprotokoll_pfad", protokoll)
    gezeigt = []
    monkeypatch.setattr(desktop_programm, "_ordner_zeigen", lambda pfad, parent=None: gezeigt.append(pfad))
    dialog = VersionDialog()
    qtbot.addWidget(dialog)
    ordner_btn = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Protokoll-Ordner öffnen")
    assert ordner_btn.isEnabled()
    ordner_btn.click()
    assert gezeigt == [str(protokoll)]


def test_schriftwechsel_rechnet_alle_ergebnistabellen_neu(qtbot, termin, monkeypatch):
    """UX-Test 2026-11, T14 (Abschluss-QS A11): Der Schriftwechsel rechnet auch die
    Ergebnistabelle eines zweiten Hauptfensters (Demo) neu."""
    conn, pfad = termin
    erstes = HauptFenster(conn, pfad)
    zweites = HauptFenster(conn, pfad)
    for fenster in (erstes, zweites):
        qtbot.addWidget(fenster)
        fenster.show()
    aufrufe = []
    for fenster in (erstes, zweites):
        monkeypatch.setattr(fenster.ergebnis_tab, "_spaltenbreiten_anpassen",
                            lambda f=fenster: aufrufe.append(f))
    monkeypatch.setattr("desktop_einstellungen._schriftstufe_speichern", lambda stufe: None)
    monkeypatch.setattr("desktop_einstellungen._darstellung_anwenden", lambda qapp: None)
    erstes.einstellungen_ansicht.schrift_knoepfe["normal"].click()
    assert erstes in aufrufe and zweites in aufrufe


def test_dialoggroesse_richtet_sich_nach_dem_inhalt(qtbot, monkeypatch):
    """Nachtest 2, N2: Bei Schrift „Groß“ war das Formular breiter als die feste Startgröße
    des Teilnehmer-Dialogs - die Breite richtet sich jetzt nach dem Inhalt (höchstens 95 %
    des Bildschirms)."""
    from PySide6.QtCore import QSize
    from desktop_dialoge import _groesse_auf_bildschirm_begrenzen

    class _Inhalt:
        def ensurePolished(self):
            pass

        def sizeHint(self):
            return QSize(500, 100)

    dialog = QDialog()
    qtbot.addWidget(dialog)
    _groesse_auf_bildschirm_begrenzen(dialog, 300, 200, inhalt=_Inhalt())
    frei = dialog.screen().availableGeometry().width()
    assert dialog.width() == min(600, int(frei * DIALOG_MAX_BREITE_ANTEIL))
    _groesse_auf_bildschirm_begrenzen(dialog, 300, 200)
    assert dialog.width() == min(300, int(frei * DIALOG_MAX_BREITE_ANTEIL))

    # Der Teilnehmer-Dialog misst sein Formular (Verdrahtung).
    from PySide6.QtWidgets import QScrollArea
    import desktop_dialoge_teilnehmer

    gemessen = []
    echt = desktop_dialoge_teilnehmer._groesse_auf_bildschirm_begrenzen
    monkeypatch.setattr(desktop_dialoge_teilnehmer, "_groesse_auf_bildschirm_begrenzen",
                        lambda d, b, h, inhalt=None, **k: gemessen.append(inhalt) or echt(d, b, h, inhalt=inhalt, **k))
    teilnehmer_dialog = desktop_dialoge_teilnehmer.TeilnehmerDialog(None)
    qtbot.addWidget(teilnehmer_dialog)
    assert gemessen == [teilnehmer_dialog.findChild(QScrollArea).widget()]


def test_fenster_passt_sich_nach_schriftwechsel_dem_bildschirm_an(qtbot, termin, monkeypatch):
    """Marco 05.11.2026 (nach 1.0.56): War das Fenster breiter als der Bildschirm, blieb es das
    nach dem Wechsel zurück auf „Normal“ - erst Minimieren/Maximieren half. Jetzt passt es sich
    an: maximiert über erneutes Maximieren, sonst durch Verkleinern und Verschieben; passt die
    Mindestgröße gar nicht, geschieht nichts."""
    from PySide6.QtCore import QRect, QSize

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    # Fester Bildschirm: Der offscreen-Bildschirm (800x800) ist kleiner als das Fenster beim Start.
    class _Bildschirm:
        def availableGeometry(self):
            return QRect(0, 0, 1366, 728)

    monkeypatch.setattr(fenster, "screen", _Bildschirm)
    frei = fenster.screen().availableGeometry()
    monkeypatch.setattr(fenster, "minimumSizeHint", lambda: QSize(100, 100))
    zu_gross = QRect(frei.x(), frei.y(), frei.width() + 200, frei.height())
    monkeypatch.setattr(fenster, "frameGeometry", lambda: zu_gross)
    aufrufe = []
    monkeypatch.setattr(fenster, "isMaximized", lambda: True)
    monkeypatch.setattr(fenster, "showNormal", lambda: aufrufe.append("normal"))
    monkeypatch.setattr(fenster, "showMaximized", lambda: aufrufe.append("maximiert"))
    fenster._an_bildschirm_anpassen()
    assert aufrufe == ["normal", "maximiert"]

    # Mindestgröße passt nicht in den Bildschirm: kein Sprung ohne Wirkung.
    aufrufe.clear()
    monkeypatch.setattr(fenster, "minimumSizeHint", lambda: QSize(frei.width() + 50, 100))
    fenster._an_bildschirm_anpassen()
    assert aufrufe == []

    # Nicht maximiert: verkleinern und in den freien Bereich schieben.
    monkeypatch.setattr(fenster, "minimumSizeHint", lambda: QSize(100, 100))
    monkeypatch.setattr(fenster, "isMaximized", lambda: False)
    gesetzt = {}
    monkeypatch.setattr(fenster, "resize", lambda b, h: gesetzt.update(groesse=(b, h)))
    monkeypatch.setattr(fenster, "move", lambda x, y: gesetzt.update(ort=(x, y)))
    # Der Rahmen folgt dem Verkleinern (wie beim echten Fenster); Rand wie gemessen.
    rand = (zu_gross.width() - fenster.width(), zu_gross.height() - fenster.height())
    monkeypatch.setattr(fenster, "frameGeometry", lambda: QRect(
        frei.x() + 300, frei.y(),
        gesetzt["groesse"][0] + rand[0] if "groesse" in gesetzt else zu_gross.width(),
        gesetzt["groesse"][1] + rand[1] if "groesse" in gesetzt else zu_gross.height()))
    fenster._an_bildschirm_anpassen()
    assert gesetzt["groesse"][0] <= frei.width()
    assert gesetzt["ort"][0] >= frei.x()

    # Passt schon: nichts tun.
    gesetzt.clear()
    monkeypatch.setattr(fenster, "frameGeometry", lambda: QRect(frei.x(), frei.y(), 200, 200))
    fenster._an_bildschirm_anpassen()
    assert gesetzt == {} and aufrufe == []

    # Jeder Darstellungswechsel stößt die Anpassung an.
    angestossen = []
    monkeypatch.setattr(fenster, "_an_bildschirm_anpassen", lambda: angestossen.append(True))
    monkeypatch.setattr("desktop_einstellungen._schriftstufe_speichern", lambda stufe: None)
    fenster.einstellungen_ansicht.schrift_knoepfe["normal"].click()
    qtbot.waitUntil(lambda: bool(angestossen), timeout=2000)


def test_seitenleiste_maskiert_namen(qtbot, termin):
    """Sicherheitsprüfung 03.10.2026, S-1: Namen aus Importen/fremden Dateien landen im
    Rich Text der Seitenleiste nur maskiert - kein eingeschleustes Markup (z. B. <img>)."""
    conn, pfad = termin
    _dk_parallel_termin(conn)
    otto = next(t for t in list_teilnehmer(conn) if t["nachname"] == "Otto")
    update_teilnehmer(conn, otto["id"], NeuerTeilnehmer(
        nachname='<img src="x.png">Otto', vorname="Max", rufname_hund="Bello", art="DK", stufe=1,
        startnummer=2))
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab
    tab.aktualisieren()
    text = tab._offene_starts_label.text()
    assert "&lt;img" in text
    # Einzige echte Bilder: die eigenen Symbole (symbol_png, Marco 01.11.2026).
    import re
    bilder = re.findall(r'<img src="([^"]*)"', text)
    assert bilder and all("/symbole/" in quelle and quelle.endswith(".png") for quelle in bilder)
    assert '<img src="x.png"' not in text


def test_meldungsfenster_zeigen_reinen_text(monkeypatch):
    """S-1: Standard-Meldungsfenster deuten Texte (mit Namen) nie als HTML."""
    from desktop_gemeinsam import meldungsfenster_als_klartext

    for name in ("question", "information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, getattr(QMessageBox, name))
    monkeypatch.setattr(QMessageBox, "_shs_klartext", False, raising=False)
    meldungsfenster_als_klartext()
    gesehen = []

    def ausfuehren(box):
        gesehen.append((box.textFormat(), box.text()))
        return int(QMessageBox.StandardButton.Yes)

    monkeypatch.setattr(QMessageBox, "exec", ausfuehren)
    antwort = QMessageBox.question(None, "Löschen", 'Teilnehmer „<img src="x">“ löschen?')
    assert antwort == QMessageBox.Yes
    QMessageBox.warning(None, "Hinweis", "<b>fett</b>")
    assert [f for f, _t in gesehen] == [Qt.PlainText, Qt.PlainText]


def test_klartext_tooltip_maskiert_namen():
    """Tooltips mit fremden Texten (Richternamen, Meldungen) zeigen Markup wörtlich statt es auszuführen."""
    from desktop_gemeinsam import _klartext_tooltip

    tooltip = _klartext_tooltip('Gleichzeitig bei <img src="//server/x.png">\nzweite Zeile')
    assert "<img" not in tooltip
    assert "&lt;img" in tooltip
    assert tooltip.startswith("<qt>") and "<br>" in tooltip


@pytest.mark.langsam
def test_screenshot_skript_erzeugt_alle_bilder(tmp_path, monkeypatch):
    """Marco 09.10.2026: tools/screenshots.py erzeugt alle Desktop-Bilder fürs Handbuch.
    Läuft in einem eigenen Prozess, weil das Skript Qt global einrichtet (Schrift,
    Übersetzer, Design) - das darf die übrigen GUI-Tests nicht beeinflussen."""
    import subprocess
    from pathlib import Path

    from PySide6.QtGui import QImage

    repo = Path(__file__).resolve().parent
    # Der Import setzt QT_QPA_FONTDIR. Erst setzen, dann löschen: so merkt sich monkeypatch
    # auch "war vorher nicht da" und stellt Umgebung und sys.modules nach dem Test wieder
    # her (delenv/delitem allein merken sich einen fehlenden Eintrag nicht).
    monkeypatch.setenv("QT_QPA_FONTDIR", "")
    monkeypatch.delenv("QT_QPA_FONTDIR")
    monkeypatch.setitem(sys.modules, "screenshots", None)
    monkeypatch.delitem(sys.modules, "screenshots")
    monkeypatch.syspath_prepend(str(repo / "tools"))
    import screenshots

    umgebung = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    lauf = subprocess.run(
        [sys.executable, str(repo / "tools" / "screenshots.py"), "--ziel", str(tmp_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=umgebung, timeout=300,
    )
    assert lauf.returncode == 0, lauf.stderr[-3000:]
    for name, (breite, hoehe) in screenshots.BILD_DATEIEN.items():
        bild = QImage(str(tmp_path / f"{name}.png"))
        assert not bild.isNull(), f"{name}.png fehlt"
        assert (bild.width(), bild.height()) == (breite, hoehe), name


@pytest.mark.langsam
def test_web_screenshot_skript_erzeugt_alle_web_bilder(tmp_path):
    """Marco 18.11.2026: tools/web_screenshots.py nimmt die Web-Bilder fürs Handbuch auf (Edge headless,
    Web-Oberfläche im Prozess mit SQLite-Ersatz). Ohne Edge (z. B. unter Linux) wird übersprungen."""
    import subprocess
    from pathlib import Path

    from PySide6.QtGui import QImage

    repo = Path(__file__).resolve().parent
    sys.path.insert(0, str(repo / "tools"))
    try:
        import web_screenshots
    finally:
        sys.path.remove(str(repo / "tools"))
    if not any(Path(p).exists() for p in web_screenshots.EDGE_PFADE):
        pytest.skip("Microsoft Edge nicht vorhanden")
    lauf = subprocess.run(
        [sys.executable, str(repo / "tools" / "web_screenshots.py"), "--ziel", str(tmp_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, timeout=300,
    )
    assert lauf.returncode == 0, lauf.stderr[-3000:]
    for name, (_pfad, breite, hoehe, _rolle) in web_screenshots.BILDER.items():
        bild = QImage(str(tmp_path / f"{name}.png"))
        assert not bild.isNull(), f"{name}.png fehlt"
        assert (bild.width(), bild.height()) == (breite, hoehe), name


# --- Erscheinungsbild „Beagle“: Kopfbalken, Symbole, kurze Hinweise (Marco 01.11.2026) ------


def test_seitenleiste_zeigt_termin_und_aktualisiert_teilnehmerzahl(qtbot, termin, monkeypatch):
    conn, pfad = termin
    set_veranstaltung(conn, "Musterverein", "2026-11-14", ort="Musterstadt")
    _teilnehmer_anlegen(conn, nachname="Eins", startnummer=1)
    nicht_da = _teilnehmer_anlegen(conn, nachname="Zwei", startnummer=2)
    setze_keine_teilnahme(conn, nicht_da, True)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)

    kopf = fenster.rahmen.seitenleiste
    assert kopf.objectName() == "seitenleiste"
    assert kopf.verein_label.text() == "Musterverein"
    assert kopf.termin_label.text() == "Sa 14.11.2026\nMusterstadt · PO 2022"
    # Nur Teilnehmende zählen („keine Teilnahme“ nicht) - die Zahlen stehen neben dem Titel von
    # „Teilnehmer“ und im Überblick.
    assert fenster.rahmen.zusatz("teilnehmer") == "1 Start · 1 Hund · 1 Hundeführer"
    assert fenster.ueberblick_ansicht.starts_kachel.toolTip() == "1 Start · 1 Hund · 1 Hundeführer"
    assert not kopf.bild_label.pixmap().isNull()

    # Anlegen über „Teilnehmer“ - der Zusatz zählt sofort mit.
    def _anlegen(_dialog):
        _teilnehmer_anlegen(conn, nachname="Drei", startnummer=3)
        return QDialog.Accepted

    ueberall_ersetzen(monkeypatch, "_ausfuehren", _anlegen)
    fenster.teilnehmer_tab._teilnehmer_hinzufuegen()
    assert fenster.rahmen.zusatz("teilnehmer") == "2 Starts · 2 Hunde · 2 Hundeführer"

    # Geänderte Veranstaltungsdaten („Termindaten“) landen ebenfalls im Kopf der Seitenleiste.
    set_veranstaltung(conn, "Anderer Verein", "2026-11-15", ort="Neustadt")
    fenster.termindaten_ansicht.veranstaltung_geaendert.emit()
    assert kopf.verein_label.text() == "Anderer Verein"
    assert kopf.termin_label.text().startswith("So 15.11.2026\nNeustadt")


@pytest.mark.parametrize("ziel", ["ueberblick", "teilnehmer"])
def test_teilnehmerzahl_stimmt_nach_dem_ansichtswechsel(qtbot, termin, ziel):
    """Überall, wo die Zahlen zu sehen sind (Überblick, Teilnehmer), sind sie nach dem Wechsel aktuell."""
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    assert fenster.rahmen.zusatz("teilnehmer") == "0 Starts · 0 Hunde · 0 Hundeführer"
    assert fenster.ueberblick_ansicht.starts_kachel.toolTip() == "0 Starts · 0 Hunde · 0 Hundeführer"
    fenster.rahmen.oeffnen("meldungen")
    _teilnehmer_anlegen(conn, nachname="Still", startnummer=1)  # z. B. aus „Meldungen einlesen“
    fenster.rahmen.oeffnen(ziel)
    gezeigt = {"ueberblick": fenster.ueberblick_ansicht.starts_kachel.toolTip(),
               "teilnehmer": fenster.rahmen.zusatz("teilnehmer")}[ziel]
    assert gezeigt == "1 Start · 1 Hund · 1 Hundeführer"


def test_startdialog_enter_im_suchfeld_oeffnet_markierten_termin(qtbot, tmp_path, monkeypatch):
    """UX-Test 2026-12, B9e: Ist ein Termin markiert, ist „Öffnen“ der Standardknopf - Enter öffnet ihn auch,
    wenn der Fokus im Suchfeld steht. Ohne Markierung bleibt es „Neuen Termin anlegen…“."""
    start = _startdialog_mit_terminen(qtbot, tmp_path, monkeypatch)
    neu = []
    monkeypatch.setattr(start, "_neuer_termin", lambda: neu.append(True))
    start.show()
    qtbot.waitExposed(start)
    start.tabelle.clearSelection()  # beim Start ist der oberste Termin markiert
    assert start.neu_btn.isDefault() and not start.oeffnen_btn.isDefault()
    start.suche_feld.setFocus()
    qtbot.keyClick(start.suche_feld, Qt.Key_Return)  # nichts markiert: Enter legt einen neuen Termin an
    assert neu == [True] and start.isVisible()
    neu.clear()
    start.tabelle.selectRow(1)
    assert start.oeffnen_btn.isDefault() and not start.neu_btn.isDefault()
    start.suche_feld.setText("gibt es nicht")  # Liste leer: wieder „Neuen Termin anlegen…“
    assert start.neu_btn.isDefault() and not start.oeffnen_btn.isDefault()
    start.suche_feld.clear()
    start.tabelle.selectRow(1)
    start.suche_feld.setFocus()
    qtbot.keyClick(start.suche_feld, Qt.Key_Return)
    assert start.pfad == str(tmp_path / "b.sqlite") and neu == []


def test_beenden_nach_loeschen_nennt_meldungen_und_rueckgaengig(qtbot, termin, monkeypatch):
    """UX-Test 2026-12, B9d: Die Rückfrage beim Beenden nach einem Löschen nennt die gelöschten Meldungen
    (Start-Nr., Name, Hund) und verweist auf „Rückgängig“ im Reiter Teilnehmer. Die Liste liefert der Reiter
    über `geloeschte_meldungen` (hier ersetzt); ohne sie bleibt der allgemeine Satz."""
    from app import beenden_nach_loeschen_text

    schluss = ("\n\nBis zum Beenden holst du sie unter „Teilnehmer“ mit „Löschen rückgängig“ (Strg+Z) zurück, "
               "danach geht das nicht mehr. Das gilt nur für das letzte Löschen und nur, bis du "
               "Startnummern vergibst, tauschst oder zurücksetzt.\n\nProgramm trotzdem beenden?")
    assert beenden_nach_loeschen_text([]) == "Du hast Teilnehmer gelöscht." + schluss
    eine = {"startnummer": 7, "vorname": "Anna", "nachname": "Adler", "rufname_hund": "Bello"}
    assert beenden_nach_loeschen_text([eine]) == "Du hast zuletzt diese Meldung gelöscht:\n• Start-Nr. 7: Anna Adler mit Bello" + schluss
    viele = [dict(eine, startnummer=nr) for nr in range(1, 12)] + [{"nachname": "Berg", "startnummer": None}]
    text = beenden_nach_loeschen_text(viele)
    assert text.startswith("Du hast zuletzt diese Meldungen gelöscht:\n• Start-Nr. 1: Anna Adler mit Bello\n")
    assert "• Start-Nr. 10: Anna Adler mit Bello\n… und 2 weitere" + schluss == text.split("\n", 10)[-1]

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    monkeypatch.setattr(fenster.teilnehmer_tab, "loeschung_noch_rueckgaengig", lambda: True)
    monkeypatch.setattr(fenster.teilnehmer_tab, "geloeschte_meldungen",
                        lambda: [{"startnummer": None, "nachname": "Berg", "vorname": "", "rufname_hund": ""}],
                        raising=False)
    fragen = []
    ueberall_ersetzen(monkeypatch, "_ja_nein", lambda parent, titel, text: fragen.append((titel, text)) or False)
    assert fenster._beenden_vorbereiten() is False
    assert fragen == [("Beenden nach dem Löschen", "Du hast zuletzt diese Meldung gelöscht:\n• ohne Start-Nr.: Berg" + schluss)]


def test_kopf_zaehlt_starts_hunde_und_hundefuehrer():
    """UX-Test 2026-12, B9a: Starts, Hunde und Hundeführer getrennt, Hunde wie überall über Kennzeichnung bzw.
    Hundeführer + Rufname erkannt; nicht zuzuordnende Meldungen zählen einzeln."""
    from app import kopf_zaehlung

    def meldung(nachname, vorname, hund, chip=None):
        return {"nachname": nachname, "vorname": vorname, "rufname_hund": hund, "chip_nr": chip}

    teilnehmer = [
        meldung("Adler", "Anna", "Bello"), meldung("adler ", "Anna", "bello"),     # ein Hund, zwei Starts
        meldung("Adler", "Anna", "Cora"),                                           # zweiter Hund derselben Person
        meldung("Berg", "Bernd", "Rex", "276098100000001"),
        meldung("Berg", "Bernd", "Rexi", "276 098 100 000 001"),                     # gleicher Chip = gleicher Hund
        meldung("Cramer", "Clara", ""), meldung("Cramer", "Clara", ""),             # ohne Rufname: je ein Hund
        meldung("", "", "Fips"),                                                    # ohne Nachname: eigener HF
    ]
    assert kopf_zaehlung(teilnehmer) == "8 Starts · 6 Hunde · 4 Hundeführer"
    assert kopf_zaehlung([]) == "0 Starts · 0 Hunde · 0 Hundeführer"


def test_seitenleiste_knoepfe_mit_symbolen_und_demo_kennzeichnung(qtbot, termin):
    from desktop_seitenleiste import ANDERER_TERMIN, ANSICHTEN, ANSICHTEN_UNTEN

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad, demo=True)
    qtbot.addWidget(fenster)
    leiste = fenster.rahmen.seitenleiste
    eintraege = [*ANSICHTEN, ANDERER_TERMIN, *ANSICHTEN_UNTEN]
    assert len(eintraege) == 16
    for eintrag in eintraege:
        knopf = leiste.knopf(eintrag.schluessel)
        assert knopf.text().strip() == eintrag.titel.replace("&", "&&")
        assert not knopf.icon().isNull(), eintrag.titel
    # Die übrigen Knöpfe des früheren Kopfbalkens: Demoprüfung in der Hilfe, Version in den Einstellungen.
    assert fenster.demo_btn.text() == "Demoprüfung" and not fenster.demo_btn.icon().isNull()
    assert fenster.einstellungen_ansicht.version_label.text() == f"Version {VERSION}"
    assert leiste.termin_label.text().startswith("DEMO")


def test_startdialog_kopf_knoepfe_mit_symbolen(qtbot, monkeypatch):
    monkeypatch.setattr("desktop_start.liste_termine", lambda: [])
    start = StartDialog()
    qtbot.addWidget(start)
    texte = {b.text(): b for b in start.kopf.findChildren(QPushButton)}
    assert set(texte) == {"Einstellungen", "Hilfe"}
    assert all(not knopf.icon().isNull() for knopf in (*texte.values(), start.demo_btn))


def test_kopf_unterzeile_fehlende_und_unlesbare_angaben():
    from desktop_gemeinsam import kopf_unterzeile

    assert kopf_unterzeile("2026-11-14", "Ort", 8) == "Sa 14.11.2026  ·  Ort  ·  8 Teilnehmer"
    assert kopf_unterzeile("2026-11-14", "Ort", 8, demo=True).startswith("DEMO  ·  Sa 14.11.2026")
    assert kopf_unterzeile(None, None, 0) == "0 Teilnehmer"
    assert kopf_unterzeile("31.02.2026", "", 1) == "31.02.2026  ·  1 Teilnehmer"


def test_kopf_titel_reiner_text(qtbot, conn):
    """S-1: Vereinsname aus der Termin-Datei nie als HTML deuten."""
    from desktop_gemeinsam import KopfBalken
    from desktop_seitenleiste import Seitenleiste
    from desktop_ueberblick import UeberblickAnsicht

    kopf = KopfBalken('<img src="x.png">Verein', "<b>Ort</b>")
    qtbot.addWidget(kopf)
    assert kopf.titel_label.textFormat() == Qt.PlainText
    assert kopf.unterzeile_label.textFormat() == Qt.PlainText

    leiste = Seitenleiste()
    qtbot.addWidget(leiste)
    leiste.termin_setzen('<img src="x.png">Verein', ["Sa 14.11.2026", "<b>Ort</b>"])
    assert leiste.verein_label.text() == '<img src="x.png">Verein'
    set_veranstaltung(conn, "HSV", "2026-11-14")
    _teilnehmer_anlegen(conn, nachname="<b>Fett</b>", startnummer=None)
    ueberblick = UeberblickAnsicht(conn)
    qtbot.addWidget(ueberblick)
    assert any("<b>Fett</b>" in z.erklaerung_label.text() for z in ueberblick.zeilen)
    for label in (leiste.verein_label, leiste.termin_label, *ueberblick.findChildren(QLabel)):
        assert label.textFormat() == Qt.PlainText


def test_jedes_verwendete_symbol_ist_aufgefuehrt():
    """Jeder Name, den der Code an symbol()/symbol_setzen()/symbol_html()/knopf_hinzufuegen()
    übergibt, steht in SYMBOL_NAMEN - die prüft der Selbsttest der gebauten Fassung - und
    liegt in symbole/."""
    import re
    from pathlib import Path

    import desktop_gemeinsam as gemeinsam

    ordner = Path(__file__).resolve().parent
    muster = re.compile(
        r'(?:symbol|symbol_html|symbol_png)\(\s*"([a-z-]+)"'
        r'|(?:symbol_setzen|knopf_hinzufuegen)\([^,()]+,\s*"([a-z-]+)"'
        r'|Ansicht\("[a-z_]+",\s*"[^"]+",\s*"([a-z-]+)"'  # Seitenleiste
    )
    namen = set()
    for datei in [ordner / "app.py", *ordner.glob("desktop_*.py")]:
        for treffer in muster.findall(datei.read_text(encoding="utf-8")):
            namen.update(n for n in treffer if n)
    # Dazu die Namen, die erst zur Laufzeit gewählt werden ("a" if … else "b").
    assert {"chevron-down", "chevron-right", "check", "school", "menue-ueberblick", "menue-hilfe"} <= namen
    assert namen <= set(gemeinsam.SYMBOL_NAMEN), namen - set(gemeinsam.SYMBOL_NAMEN)
    for name in gemeinsam.SYMBOL_NAMEN:
        assert (ordner / "symbole" / f"{name}.svg").is_file(), name


def test_benutzerordner_der_tests_ist_ein_temp_ordner():
    """Auch Unterprozesse (Screenshot-Skript) und späte Aufrufe nach einem Test schreiben nichts ins echte Profil."""
    import subprocess
    from pathlib import Path

    import conftest

    heim = os.path.normcase(conftest._HEIM)
    assert os.path.normcase(os.path.expanduser("~")) == os.path.normcase(str(Path.home())) == heim
    befehl = "import desktop_darstellung as d; print(d._haken_pfad())"
    lauf = subprocess.run([sys.executable, "-c", befehl], cwd=Path(__file__).resolve().parent, capture_output=True,
                          text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
    assert os.path.normcase(os.path.normpath(lauf.stdout.strip())) == os.path.join(
        heim, "SHS-Pruefungsprogramm".lower() if os.name == "nt" else "SHS-Pruefungsprogramm", "haken.png"), lauf.stderr


def test_symbol_png_schreibt_bild_im_programmordner():
    from pathlib import Path

    import desktop_darstellung as darstellung
    import desktop_gemeinsam as gemeinsam
    from PySide6.QtGui import QImage

    pfad = gemeinsam.symbol_png("check", "#2E7D32", 14)
    assert pfad is not None
    assert Path(pfad).parent.parent == Path(darstellung._haken_pfad()).parent
    bild = QImage(pfad)
    assert not bild.isNull() and bild.width() == 28
    assert 'width="14"' in gemeinsam.symbol_html("check", "#2E7D32", 14)


def test_kleinigkeiten_vor_dem_build_1_0_53(qtbot, conn, monkeypatch, tmp_path):
    """Marco 01.11.2026 (Build-Vorbereitung): Startfenster ohne Zeilennummern, Zeitplan-
    Listen brechen lange Blockköpfe um, der KI-Umschalter ist flach, ein langer Pfad im
    Demo-Erklärfenster bekommt Umbruchstellen."""
    import desktop_demo
    from PySide6.QtWidgets import QListWidget, QWidget

    monkeypatch.setattr("desktop_start.liste_termine", lambda: [])
    start = StartDialog()
    qtbot.addWidget(start)
    assert not start.tabelle.verticalHeader().isVisible() and start.tabelle.verticalHeader().isHidden()

    add_zeitplan_richter(conn, "R1")
    tab = _zeitplan_tab(qtbot, conn)
    listen = tab.findChildren(QListWidget)
    assert listen and all(l.wordWrap() and l.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff for l in listen)

    fenster = HauptFenster(conn, str(tmp_path / "x.sqlite"))
    qtbot.addWidget(fenster)
    stil = fenster.formular_import_tab._ki_umschalter.styleSheet()
    assert "background: transparent" in stil and "border: none" in stil

    eltern = QWidget()
    qtbot.addWidget(eltern)
    panel = desktop_demo.DemoPanel(eltern)
    panel.hinweis("Gespeichert unter: C:\\Users\\Name\\Ergebnisliste.pdf")
    assert panel.hinweis_label.text() == "Gespeichert unter: C:\\\u200bUsers\\\u200bName\\\u200bErgebnisliste.pdf"
    panel.schliessen()


def test_symbol_png_ohne_schreibrecht_faellt_auf_text_zurueck(qtbot, conn, monkeypatch):
    """Verifikation 01.11.2026: Lässt sich das Symbol-Bild nicht schreiben (z. B. Ordner
    schreibgeschützt), liefert symbol_png None, symbol_html "" - und die Seitenleiste des
    Zeitplans zeigt wieder die Textzeichen statt eines kaputten Bildes."""
    import desktop_darstellung as darstellung
    import desktop_gemeinsam as gemeinsam

    monkeypatch.setattr(darstellung, "_bild_speichern", lambda *_a, **_k: False)
    monkeypatch.setattr(gemeinsam, "_symbol_png_geschrieben", set())
    assert gemeinsam.symbol_png("check", "#123456", 14) is None
    assert gemeinsam.symbol_html("check", "#123456", 14) == ""
    _teilnehmer_anlegen(conn)
    tab = _zeitplan_tab(qtbot, conn)
    text = tab._offene_starts_label.text()
    assert "✗ " in text and "<img" not in text


def test_kurze_hinweise_mit_vollem_tooltip(qtbot, termin):
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    erwartet = {
        fenster.zeitplan_tab: "LK ist die Leistungsklasse, DK der Dreikampf, ED eine einzelne Disziplin.",
        fenster.termindaten_ansicht: "Über „Veranstaltungsdaten bearbeiten…“ lassen sich Verein",
        fenster.datensicherung_tab: "Sichert bzw. liest ALLE Termine aus dem gemeinsamen Termine-Ordner",
    }
    for tab, anfang in erwartet.items():
        hinweise = tab.findChildren(QLabel, "kurzHinweis")
        assert len(hinweise) == 1, tab
        hinweis = hinweise[0]
        assert len(hinweis.text()) < 140 and len(hinweis.text()) * 2 < len(hinweis.toolTip())
        assert anfang in hinweis.toolTip()
        symbol_label = hinweis.parent().findChild(QLabel, "kurzHinweisSymbol")
        assert symbol_label.toolTip() == hinweis.toolTip()
        assert not symbol_label.pixmap().isNull()
    # Der volle Text ist maskiert, damit Qt ihn als umbrechenden Rich Text zeigt.
    from desktop_gemeinsam import kurzer_hinweis
    huelle = kurzer_hinweis("kurz", "a <b> & c")
    qtbot.addWidget(huelle)
    assert huelle.findChild(QLabel, "kurzHinweis").toolTip() == "<p>a &lt;b&gt; &amp; c</p>"


def _hinweis_bedarf(ansicht) -> tuple[int, int]:
    """Tatsächliche und nötige Höhe der Hinweiszeile einer Ansicht."""
    (hinweis,) = ansicht.findChildren(QLabel, "kurzHinweis")
    mindest, hoehe = hinweis.minimumHeight(), hinweis.height()
    hinweis.setMinimumHeight(0)
    bedarf = hinweis.heightForWidth(hinweis.width())
    hinweis.setMinimumHeight(mindest)
    return hoehe, bedarf


def test_hinweiszeile_wird_wieder_niedriger(qtbot, termin, darstellung_speicher):
    """Beim ersten Öffnen mit großer Schrift und nach „Sehr groß“ und zurück blieb die Zeile zu hoch."""
    import desktop_darstellung as darstellung

    darstellung_speicher["schrift"] = "sehr_gross"
    darstellung._darstellung_anwenden(QApplication.instance())
    fenster = HauptFenster(*termin)
    qtbot.addWidget(fenster)
    fenster.resize(1093, 614)
    fenster.show()
    ansichten = ("sicherung", "termindaten", "zeitplan", "abrechnung")
    for stufe in ("sehr_gross", "normal"):
        fenster.einstellungen_ansicht.schrift_knoepfe[stufe].click()
        for schluessel in ansichten:
            fenster.rahmen.oeffnen(schluessel)
            qtbot.wait(20)
            hoehe, bedarf = _hinweis_bedarf(fenster.rahmen.ansicht(schluessel))
            assert abs(hoehe - bedarf) <= 2, (stufe, schluessel, hoehe, bedarf)


def test_hinweiszeile_misst_sich_nicht_im_kreis(qtbot):
    from desktop_gemeinsam import kurzer_hinweis

    huelle = kurzer_hinweis("Ein längerer Hinweis, der bei wenig Platz umbricht. " * 3, "lang")
    qtbot.addWidget(huelle)
    huelle.resize(300, 200)
    huelle.show()
    hinweis = huelle.findChild(QLabel, "kurzHinweis")
    schmal = hinweis.minimumHeight()
    huelle.resize(1600, 200)
    qtbot.wait(20)
    assert hinweis.minimumHeight() < schmal
    groessen = []

    class Zaehler(QObject):
        def eventFilter(self, _objekt, event):  # noqa: N802
            if event.type() in (QEvent.Resize, QEvent.LayoutRequest):
                groessen.append(event.type())
            return False

    zaehler = Zaehler()
    for teil in (huelle, hinweis):
        teil.installEventFilter(zaehler)
    qtbot.wait(50)
    assert groessen == []


def test_designwechsel_faerbt_kopf_und_knopfsymbole_um(qtbot, termin, darstellung_speicher):
    import desktop_darstellung as darstellung

    conn, pfad = termin
    darstellung._darstellung_anwenden(QApplication.instance())  # gespeichert: "schiefer"
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    wechseln = fenster.rahmen.seitenleiste.knopf("anderer_termin")
    schiefer_kopf = darstellung._DESIGNS["schiefer"]["KOPF_TEXT"]
    assert wechseln.icon().cacheKey() == symbol("menue-termin-oeffnen", schiefer_kopf, 20).cacheKey()

    fenster.einstellungen_ansicht.design_knoepfe["kontrast"].click()
    assert wechseln.icon().cacheKey() == symbol("menue-termin-oeffnen", "#FFFFFF", 20).cacheKey()
    ki = fenster.formular_import_tab._ki_umschalter
    kontrast_knopf = darstellung._DESIGNS["kontrast"]["TEXT_BUTTON"]
    assert ki.icon().cacheKey() == symbol("chevron-right", kontrast_knopf).cacheKey()
    hilfe = fenster.zeitplan_tab.findChild(QLabel, "kurzHinweisSymbol")
    assert hilfe.property("shsSymbolFarbe") == "TEXT_GEDAEMPFT"


def test_zahlenfeld_pfeile_werden_geschrieben(darstellung_speicher):
    import desktop_darstellung as darstellung
    from PySide6.QtGui import QImage

    darstellung_speicher["design"] = "dunkel"
    darstellung._darstellung_anwenden(QApplication.instance())
    farbe = darstellung._DESIGNS["dunkel"]["TEXT_BUTTON"]
    for richtung in ("hoch", "runter"):
        bild = QImage(darstellung._pfeil_pfad(richtung, farbe))
        assert not bild.isNull() and bild.width() == 20
    assert darstellung._pfeil_pfad("hoch", farbe) in QApplication.instance().styleSheet()


def test_beagle_zehn_schnelle_klicks_starten_die_ueberraschung(qtbot, termin, monkeypatch):
    import desktop_beagle

    fenster, zaehler, jetzt = _beagle_fenster(qtbot, termin, monkeypatch)
    _beagle_klicks(qtbot, fenster, jetzt, 9)
    assert zaehler.explosion is None
    _beagle_klicks(qtbot, fenster, jetzt, 1)
    explosion = zaehler.explosion
    assert isinstance(explosion, desktop_beagle.BeagleExplosion) and explosion.isVisible()
    assert explosion.testAttribute(Qt.WA_TransparentForMouseEvents)  # Programm bleibt bedienbar
    assert explosion.geometry() == fenster.rect()
    # Während sie läuft, startet keine zweite.
    _beagle_klicks(qtbot, fenster, jetzt, 10)
    assert zaehler.explosion is explosion
    explosion._takt.stop()


def test_beagle_zoegern_setzt_die_zaehlung_zurueck(qtbot, termin, monkeypatch):
    fenster, zaehler, jetzt = _beagle_fenster(qtbot, termin, monkeypatch)
    _beagle_klicks(qtbot, fenster, jetzt, 9)
    _beagle_klicks(qtbot, fenster, jetzt, 1, pause=2.0)  # zu lange gewartet: zählt als erster
    assert zaehler.explosion is None
    _beagle_klicks(qtbot, fenster, jetzt, 9)
    assert zaehler.explosion is not None
    zaehler.explosion._takt.stop()


def test_beagle_teilchen_bleiben_im_fenster_und_alles_verschwindet_nach_20_s(qtbot, termin):
    """Boden, Wände und (Marco 01.11.2026) Decke halten die Teilchen im Fenster."""
    import desktop_beagle

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(900, 600)
    fenster.show()
    explosion = desktop_beagle.BeagleExplosion(fenster, QPointF(30, 30), seed=7)
    explosion._takt.stop()  # Zeit von Hand vorgeben
    explosion._schritt(0.4)
    assert explosion._teilchen == [] and explosion.deckkraft() == 1.0
    explosion._schritt(0.5)  # über 0,8 s: zersprungen
    assert len(explosion._teilchen) == desktop_beagle.TEILCHEN
    for _ in range(int(16 / 0.02)):
        explosion._schritt(0.02)
    for t in explosion._teilchen:
        r = t.groesse / 2
        assert r - 0.01 <= t.x <= explosion.width() - r + 0.01
        assert r - 0.01 <= t.y <= explosion.height() - r + 0.01
    assert explosion.deckkraft() == 1.0
    explosion._schritt(2.0)  # 18,9 s: blendet aus
    assert 0.0 < explosion.deckkraft() < 1.0
    explosion._schritt(1.5)
    assert explosion.beendet and not explosion.isVisible()


def test_beagle_zaehler_haengt_am_kopfbild_des_hauptfensters(qtbot, termin):
    import desktop_beagle

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    zaehler = fenster._beagle_zaehler
    assert isinstance(zaehler, desktop_beagle.BeagleKlickZaehler)
    assert zaehler._bild is fenster.rahmen.seitenleiste.bild_label and zaehler.parent() is fenster
    for _ in range(desktop_beagle.KLICKS):
        zaehler.klick()
    assert zaehler.explosion is not None
    zaehler.explosion._takt.stop()


def test_beagle_zaehler_haelt_das_hauptfenster_nicht_am_leben(qtbot, termin):
    """Fenster -> Zähler -> Fenster als Python-Referenz hielt geschlossene Hauptfenster bis zur
    nächsten Speicherbereinigung am Leben (fiel in anderen Tests auf)."""
    import gc
    import weakref

    import desktop_beagle

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    zaehler = fenster._beagle_zaehler
    for _ in range(desktop_beagle.KLICKS):
        zaehler.klick()
    zaehler.explosion._takt.stop()
    ref = weakref.ref(fenster)
    gc.disable()
    try:
        del fenster, zaehler
        assert ref() is None
    finally:
        gc.enable()


def test_beagle_langer_takt_groessenaenderung_neustart_und_ohne_bild(qtbot, termin, monkeypatch):
    """Verifikation 01.11.2026: Ein einziger langer Takt (z. B. hängendes System) beendet
    die Explosion trotzdem nach 20 s; eine Größenänderung des Fensters nimmt sie mit; nach
    dem Ende lässt sie sich neu starten; ohne Programmsymbol startet sie gar nicht."""
    import desktop_beagle
    from PySide6.QtGui import QPixmap

    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(900, 600)
    fenster.show()
    zaehler = fenster._beagle_zaehler
    for _ in range(desktop_beagle.KLICKS):
        zaehler.klick()
    explosion = zaehler.explosion
    explosion._takt.stop()
    explosion._schritt(1.0)
    fenster.resize(700, 500)
    assert explosion.geometry() == fenster.rect()
    explosion._schritt(0.02)
    assert all(t.x <= explosion.width() - t.groesse / 2 + 0.01 for t in explosion._teilchen)

    class _LangeUhr:
        def restart(self):
            return 25_000  # Millisekunden in einem einzigen Takt

    explosion._uhr = _LangeUhr()
    explosion._ticken()
    assert explosion.beendet and not explosion.isVisible()

    for _ in range(desktop_beagle.KLICKS):
        zaehler.klick()
    assert zaehler.explosion is not explosion and not zaehler.explosion.beendet
    zaehler.explosion._takt.stop()

    monkeypatch.setattr(desktop_beagle, "beagle_rund", lambda groesse: QPixmap())
    leer = desktop_beagle.BeagleExplosion(fenster, QPointF(10, 10))
    assert leer.beendet and not leer._takt.isActive() and not leer.isVisible()


def test_aktuelle_ansicht_ist_fett():
    from desktop_darstellung import _erzeuge_qss, _DESIGN_DEFAULT

    qss = _erzeuge_qss(_DESIGN_DEFAULT)
    for selektor in ("#seitenleiste QPushButton:checked {", "#seitenleiste QLabel#seitenGruppe {"):
        block = qss.split(selektor, 1)[1].split("}", 1)[0]
        assert "font-weight: 600" in block, selektor


def test_programmschrift_wird_angewendet_und_schriftstufen_wirken(qapp, darstellung_speicher, monkeypatch):
    """„Schiefer und Signal“ (Marco 21.11.2026): Atkinson Hyperlegible Next wird beim ersten
    Anwenden zur Anwendungsschrift; die Schriftgrößen-Stufen wirken weiter auf ihre Größe."""
    import desktop_darstellung as darstellung
    from PySide6.QtGui import QFontInfo

    qapp = QApplication.instance()
    monkeypatch.setattr(darstellung, "_basis_schrift_pt", None)
    darstellung._darstellung_anwenden(qapp)
    assert QFontInfo(qapp.font()).family() == darstellung.PROGRAMMSCHRIFT
    basis = qapp.font().pointSizeF()

    darstellung_speicher["schrift"] = "gross"
    darstellung._darstellung_anwenden(qapp)
    assert QFontInfo(qapp.font()).family() == darstellung.PROGRAMMSCHRIFT
    assert qapp.font().pointSizeF() == pytest.approx(basis * 1.15, abs=0.1)


def test_programmschrift_fehlt_systemschrift_bleibt(qapp, darstellung_speicher, monkeypatch, tmp_path):
    """Fehlen die Schriftdateien, bleibt die bisherige Anwendungsschrift - kein Abbruch."""
    import desktop_darstellung as darstellung

    qapp = QApplication.instance()
    monkeypatch.setattr(darstellung, "programmschrift_pfad", lambda datei: str(tmp_path / datei))
    monkeypatch.setattr(darstellung, "_programmschrift_geladen", None)
    monkeypatch.setattr(darstellung, "_basis_schrift_pt", None)
    vorher = qapp.font().families()

    darstellung._darstellung_anwenden(qapp)

    assert darstellung._programmschrift_geladen is False
    assert qapp.font().families() == vorher
    assert darstellung._aktives_design == "schiefer"


def test_ziffern_gleich_breit(qapp, monkeypatch):
    """Punktezellen nutzen Ziffern gleicher Breite; ohne die Qt-Funktion bleibt die Schrift
    unverändert."""
    import desktop_darstellung as darstellung
    from PySide6.QtGui import QFont, QFontMetricsF

    assert darstellung._programmschrift_laden()
    schrift = QFont(darstellung.PROGRAMMSCHRIFT, 10)
    proportional = QFontMetricsF(schrift)
    assert proportional.horizontalAdvance("1") < proportional.horizontalAdvance("8")
    tabellarisch = QFontMetricsF(darstellung.ziffern_gleich_breit(schrift))
    assert tabellarisch.horizontalAdvance("1111") == pytest.approx(tabellarisch.horizontalAdvance("8888"))

    monkeypatch.delattr(QFont, "setFeature")
    assert darstellung.ziffern_gleich_breit(schrift) == schrift


@pytest.mark.parametrize("design", ["schiefer", "dunkel", "kontrast"])
def test_feld_mit_cursor_sieht_nicht_gesperrt_aus(qtbot, darstellung_speicher, design):
    """UX-Test 24.12.2026: Das Feld mit Cursor war grau gefüllt, dunkler als ein gesperrtes. Es bleibt gefüllt wie
    die übrigen und hat einen Rahmen von 2 px; dabei ändern sich weder Größe noch Lage des Textes."""
    from PySide6.QtWidgets import (
        QComboBox, QDateEdit, QLineEdit, QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

    import desktop_darstellung as darstellung

    darstellung_speicher["design"] = design
    darstellung._darstellung_anwenden(QApplication.instance())
    fenster = QWidget()
    qtbot.addWidget(fenster)
    layout = QVBoxLayout(fenster)
    felder = [QLineEdit("Muster"), QComboBox(), QSpinBox(), QDateEdit(), QPlainTextEdit("Muster")]
    felder[1].addItem("Muster")
    gesperrt = QLineEdit("Muster")
    gesperrt.setEnabled(False)
    letzter = QPushButton("OK")
    for feld in (*felder, gesperrt, letzter):
        layout.addWidget(feld)
    fenster.resize(400, 420)
    fenster.show()
    fenster.activateWindow()
    qtbot.waitUntil(fenster.isActiveWindow)

    def farbe(feld, x, y):
        bild = feld.grab().toImage()  # hat bei Windows-Skalierung (z. B. 125 %) mehr Pixel als das Feld
        faktor = bild.devicePixelRatio()
        return bild.pixelColor(int((x + 0.5) * faktor), int((y + 0.5) * faktor)).name().upper()

    flaeche, rahmen = darstellung._farbe("FLAECHE").name().upper(), darstellung._farbe("LINK").name().upper()
    letzter.setFocus()
    ohne = [(f.sizeHint(), farbe(f, 5, f.height() // 2)) for f in felder]
    grau = farbe(gesperrt, 5, gesperrt.height() // 2)
    for feld, (groesse, fuellung) in zip(felder, ohne):
        mitte = feld.height() // 2
        text_ohne = feld.cursorRect().topLeft() if hasattr(feld, "cursorRect") else None
        feld.setFocus()
        qtbot.waitUntil(feld.hasFocus)
        art = type(feld).__name__
        assert farbe(feld, 5, mitte) == fuellung == flaeche != grau, art
        assert farbe(feld, 0, mitte) == farbe(feld, 1, mitte) == rahmen, art
        assert farbe(feld, 2, mitte) == flaeche, art
        assert feld.sizeHint() == groesse, art
        if isinstance(feld, QPlainTextEdit):
            assert feld.cursorRect().topLeft() == text_ohne
        letzter.setFocus()


@pytest.mark.parametrize("schrift", ["normal", "gross", "sehr_gross"])
@pytest.mark.parametrize("design", ["schiefer", "dunkel", "kontrast"])
def test_zahlenfeld_hat_rahmen_auch_um_die_pfeile(qtbot, darstellung_speicher, design, schrift):
    """Bilder zum Handbuch 25.12.2026: Die Pfeilknöpfe überdeckten den Rahmen rechts, oben und unten. Er läuft jetzt
    durchgehend um Feld und Pfeile, auch gesperrt (dann grau gefüllt), am Ende des Bereichs und mit Cursor."""
    from PySide6.QtWidgets import QDateEdit, QDoubleSpinBox, QPushButton, QSpinBox, QVBoxLayout, QWidget

    import desktop_darstellung as darstellung

    darstellung_speicher.update(design=design, schrift=schrift)
    darstellung._darstellung_anwenden(QApplication.instance())
    fenster = QWidget()
    qtbot.addWidget(fenster)
    layout = QVBoxLayout(fenster)
    felder = [QSpinBox(), QDoubleSpinBox(), QDateEdit()]
    gesperrt = [QSpinBox(), QDoubleSpinBox(), QDateEdit()]
    am_ende = QSpinBox()
    am_ende.setValue(am_ende.maximum())
    letzter = QPushButton("OK")
    for feld in (*felder, *gesperrt, am_ende, letzter):
        layout.addWidget(feld)
    for feld in gesperrt:
        feld.setEnabled(False)
    fenster.resize(400, 560)
    fenster.show()
    fenster.activateWindow()
    qtbot.waitUntil(fenster.isActiveWindow)
    letzter.setFocus()

    def pruefen(feld, rahmen, flaeche, dicke):
        bild = feld.grab().toImage()
        faktor = bild.devicePixelRatio()
        breite, hoehe = feld.width(), feld.height()

        def farbe(x, y):
            return bild.pixelColor(int((x + 0.5) * faktor), int((y + 0.5) * faktor)).name().upper()

        # Je Linie des Rahmens (oben und unten über den Pfeilen, rechts neben ihnen) die vorkommenden Farben
        linien = [{farbe(x, y) for x in range(breite - 24, breite - 5)}
                  for y in (*range(dicke), *range(hoehe - dicke, hoehe))]
        linien += [{farbe(breite - 1 - i, y) for y in range(5, hoehe - 5)} for i in range(dicke)]
        art = f"{type(feld).__name__}, Rahmen {dicke}"
        soll = darstellung._farbe(rahmen).name().upper()
        fuellung = darstellung._farbe(flaeche).name().upper()
        if faktor == int(faktor):
            assert linien == [{soll}] * len(linien), art
        else:
            # Bei Windows-Skalierung wie 125 % verteilt sich eine Linie auf zwei Bildpunkte und mischt sich mit der
            # Fläche, bei jedem Feld. Sie muss trotzdem durchgehend sein und darf nirgends in der Fläche verschwinden.
            assert linien[0] == {soll}, art
            assert all(len(linie) == 1 and linie != {fuellung} for linie in linien), art
        # Zwischen Zahl und Pfeilen kein Strich, hinter den Pfeilen dieselbe Farbe wie im Feld
        assert {farbe(x, hoehe // 2) for x in (*range(breite - 23, breite - 18), breite - 4)} == {fuellung}, art

    for feld in (*felder, am_ende):
        pruefen(feld, "RAND", "FLAECHE", 1)
    for feld in gesperrt:
        pruefen(feld, "RAND", "FLAECHE_DISABLED", 1)
    for feld in felder:
        feld.setFocus()
        qtbot.waitUntil(feld.hasFocus)
        pruefen(feld, "LINK", "FLAECHE", 2)
