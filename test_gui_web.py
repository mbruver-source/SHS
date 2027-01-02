"""GUI-Tests: Web-Anbindung der Desktop-Oberfläche (desktop_web.py, Ansicht „Richter am Handy“).

Das Netzwerk ist durch einen Ersatz-Client ersetzt (kein Zugriff nach außen), der Windows-Tresor durch
einen Speicher im Arbeitsspeicher; die Einstellungen (QSettings) landen dank conftest.py in einer
temporären Datei. Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import os
import re
import sqlite3
from contextlib import closing, suppress
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel, QMessageBox, QPushButton

import desktop_web
import web_sync
from app import HauptFenster
import web_tresor
from db_web_basis import WERT_GRUPPEN, werte_je_gruppe
from db import DISZIPLIN_SPALTEN, NOTIZ_SPALTEN, eintragen_ergebnis, get_ergebnis, list_teilnehmer
from desktop_bausteine import als_hauptknopf
from desktop_richter_handy import RichterHandyAnsicht
from desktop_ungespeichert import VEROEFFENTLICHEN
from desktop_web import WebBerichtDialog, WebEinstellungen, WebVerbindungsDialog
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _abgeschnitten, _konflikt_box_ersetzen, _teilnehmer_anlegen

FINGERABDRUCK = "ab" * 32
ADRESSE = "https://shs.example.org"


@pytest.fixture(autouse=True)
def tresor(monkeypatch):
    """Windows-Tresor im Arbeitsspeicher."""
    speicher: dict[str, str] = {}
    monkeypatch.setattr(web_tresor, "_ist_windows", lambda: True)
    monkeypatch.setattr(web_tresor, "passwort_lesen", lambda adresse: speicher.get(adresse))
    monkeypatch.setattr(web_tresor, "passwort_speichern",
                        lambda adresse, benutzer, passwort: speicher.__setitem__(adresse, passwort) or True)
    monkeypatch.setattr(web_tresor, "passwort_loeschen", lambda adresse: speicher.pop(adresse, None) is None or True)
    desktop_web.passwort_vergessen()  # Passwort im Arbeitsspeicher (E4) nicht von Test zu Test mitnehmen
    yield speicher
    desktop_web.passwort_vergessen()


@pytest.fixture
def meldungen(monkeypatch):
    """Zeichnet Meldungsfenster auf; Rückfragen werden der Reihe nach aus `antworten` beantwortet (Ja,
    wenn leer)."""
    zustand = SimpleNamespace(information=[], warning=[], critical=[], fragen=[], antworten=[])

    def melden(art):
        return lambda parent, titel, text, *a, **k: getattr(zustand, art).append((titel, text))

    for art in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, art, melden(art))

    def frage(parent, titel, text, *a, **k):
        zustand.fragen.append((titel, text))
        antwort = zustand.antworten.pop(0) if zustand.antworten else True
        return QMessageBox.Yes if antwort else QMessageBox.No

    def exec_(meldung):
        """Rückfragen nach der Art „Abbrechen“ / „Holen“ (desktop_web._soll) zählen hier wie Ja und Nein."""
        assert _ist_ja_nein(meldung), (meldung.windowTitle(), meldung.beschriftungen())
        zustand.vorgaben.append((meldung.windowTitle(), meldung.vorgabe))
        if meldung.windowTitle() == desktop_web._HOLEN:  # immer dunkel, auch wenn Enter abbricht
            holen = meldung.knopf("ja")
            assert holen.text() == "Holen" and (holen.isDefault() or holen.objectName() == "primaerButton")
        meldung.gewaehlt = "ja" if frage(None, meldung.windowTitle(), meldung.text()) == QMessageBox.Yes else "abbrechen"
        return 1

    zustand.vorgaben = []
    zustand.exec = exec_
    monkeypatch.setattr(QMessageBox, "question", frage)
    monkeypatch.setattr(desktop_web.RollMeldung, "exec", exec_)
    return zustand


def _ist_ja_nein(meldung) -> bool:
    return set(meldung._knoepfe) == {"abbrechen", "ja"}


@pytest.fixture
def web(monkeypatch):
    """Ersatz für web_sync.WebClient; `web` hält die Aufrufe und steuert die Antworten."""
    zustand = SimpleNamespace(
        erzeugt=[], anmeldungen=[], hochgeladen=[], geholt=[], anmelde_fehler=[],
        termine=[{"schema_name": "termin_9", "verein": "", "ort": "", "datum": ""}],  # wie die leere Termin-Datei
        ergebnisse=[], veroeffentlicht=({"schema_name": "termin_5", "anzahl_teilnehmer": 1}, None),
        ergebnisse_fehler=None,
    )

    class _Client:
        def __init__(self, adresse, fingerabdruck):
            zustand.erzeugt.append((adresse, fingerabdruck))

        def anmelden(self, benutzer, passwort):
            zustand.anmeldungen.append((benutzer, passwort))
            if zustand.anmelde_fehler:
                raise zustand.anmelde_fehler.pop(0)

        def termine(self):
            return zustand.termine

        def veroeffentlichen(self, pfad, _kennung):
            verbindung = sqlite3.connect(pfad)
            try:
                namen = [z[0] for z in verbindung.execute("SELECT nachname FROM teilnehmer ORDER BY id")]
            finally:
                verbindung.close()
            zustand.hochgeladen.append((os.path.basename(pfad), pfad, namen))
            return zustand.veroeffentlicht

        def web_stand(self, schema):  # wie ein älterer Server: ohne Prüfwert und Kennung
            zustand.geholt.append(schema)
            if zustand.ergebnisse_fehler:
                raise zustand.ergebnisse_fehler
            return zustand.ergebnisse, None, None

    monkeypatch.setattr(web_sync, "WebClient", _Client)
    return zustand


@pytest.fixture
def sicherungen(monkeypatch):
    aufrufe = []
    ergebnis = {"pfad": "kopie.sqlite"}
    monkeypatch.setattr(
        desktop_web, "auto_sicherung_erstellen",
        lambda conn, pfad, **kwargs: aufrufe.append(kwargs) or ergebnis["pfad"])
    return SimpleNamespace(aufrufe=aufrufe, ergebnis=ergebnis)


@pytest.fixture
def berichte(monkeypatch):
    gezeigt = []
    monkeypatch.setattr(WebBerichtDialog, "exec", lambda dialog: gezeigt.append(dialog) or 0)
    return gezeigt


def _eingerichtet():
    desktop_web.einstellungen_speichern(WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))


def _tab(qtbot, termin, **kwargs):
    conn, pfad = termin
    tab = RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn, **kwargs)
    qtbot.addWidget(tab)
    return tab


# --- Knöpfe --------------------------------------------------------------------------------------

def test_knoepfe_sind_da_und_im_normalfall_aktiv(qtbot, termin):
    tab = _tab(qtbot, termin)
    assert tab.web_veroeffentlichen_btn.text() == "Für die Richter veröffentlichen…"
    assert tab.web_holen_btn.text() == "Ergebnisse der Richter holen…"
    assert tab.web_verbindung_btn.text() == "Web-Verbindung…"
    assert tab.web_veroeffentlichen_btn.isEnabled() and tab.web_holen_btn.isEnabled()


def test_knoepfe_in_demo_und_ohne_datei_gesperrt(qtbot, termin):
    demo = _tab(qtbot, termin, demo=True)
    assert not demo.web_veroeffentlichen_btn.isEnabled() and not demo.web_holen_btn.isEnabled()
    assert "Demo" in demo.web_holen_btn.toolTip()
    ohne = RichterHandyAnsicht(aktueller_pfad=None, conn=None)
    qtbot.addWidget(ohne)
    assert not ohne.web_veroeffentlichen_btn.isEnabled()
    assert "Nur für Termine als Datei (SQLite)." in ohne.sperrhinweis.text() and not ohne.sperrhinweis.isHidden()
    assert _tab(qtbot, termin).sperrhinweis.isHidden()


def test_ansicht_zeigt_stand_und_naechsten_schritt(qtbot, termin, web, monkeypatch):
    """Nur aus den gespeicherten Einstellungen: kein Netzzugriff, kein Blick in den Tresor."""
    monkeypatch.setattr(web_tresor, "passwort_lesen", lambda _adresse: pytest.fail("Tresor gelesen"))
    # Unter Windows ist sonst der Container der erste Weg (test_gui_container: test_immer_genau_ein_hauptknopf_und_zwei_wege)
    monkeypatch.setattr(desktop_web.desktop_container, "verfuegbar", lambda: False)
    tab = _tab(qtbot, termin)
    hauptknopf_name = als_hauptknopf(QPushButton()).objectName()

    def stand():
        haupt = [k for k in (tab.web_verbindung_btn, tab.web_veroeffentlichen_btn, tab.web_holen_btn)
                 if k.objectName() == hauptknopf_name]
        return tab.verbindung_schild.text(), not tab.veroeffentlicht_schild.isHidden(), haupt

    assert stand() == ("nicht eingerichtet", False, [tab.web_verbindung_btn])
    # Ohne Fingerabdruck fragt der Ablauf noch nach der Verbindung, also gilt sie nicht als eingerichtet.
    desktop_web.einstellungen_speichern(WebEinstellungen(ADRESSE, "admin", ""))
    tab.aktualisieren()
    assert stand() == ("nicht eingerichtet", False, [tab.web_verbindung_btn])
    _eingerichtet()
    tab.aktualisieren()
    assert stand() == ("eingerichtet", False, [tab.web_veroeffentlichen_btn])
    assert tab.adresse_label.isHidden() and tab.adresse_label.text() == ""
    desktop_web.zuordnung_speichern(ADRESSE, termin[1], "termin_5")
    tab.aktualisieren()
    assert stand() == ("eingerichtet", True, [])
    assert ADRESSE in tab.adresse_label.text().replace("\u200b", "")
    assert web.erzeugt == []


def test_ansicht_nach_dem_veroeffentlichen_aufgefrischt(qtbot, termin, web, meldungen, tresor):
    _eingerichtet()
    tresor[ADRESSE] = "geheim"
    tab = _tab(qtbot, termin)
    assert tab.veroeffentlicht_schild.isHidden()
    tab.web_veroeffentlichen_btn.click()
    assert web.hochgeladen and not tab.veroeffentlicht_schild.isHidden()


def _zeit_abgelaufen(_pfad, _kennung):
    raise web_sync.WebFehler("Zeit abgelaufen")


def test_kein_hauptknopf_nach_unbestaetigtem_veroeffentlichen(qtbot, termin, web, meldungen, monkeypatch):
    """Die Fußleiste rät, erst auf dem Server nachzusehen: Dann drängt sich der Knopf nicht auf."""
    _eingerichtet()
    tab = _tab(qtbot, termin)
    hauptknopf_name = als_hauptknopf(QPushButton()).objectName()
    assert tab.web_veroeffentlichen_btn.objectName() == hauptknopf_name

    def zeitueberschreitung(_tab, arbeit, wartetext, *_a, **_k):
        if "Terminliste" in wartetext:
            return True, ([], [])
        with pytest.raises(web_sync.WebFehler):
            arbeit(SimpleNamespace(veroeffentlichen=_zeit_abgelaufen))
        return False, None

    monkeypatch.setattr(desktop_web, "mit_web_anmeldung", zeitueberschreitung)
    tab.web_veroeffentlichen_btn.click()
    assert "nicht bestätigt" in tab.status_label.text()
    assert tab.web_veroeffentlichen_btn.objectName() != hauptknopf_name and tab.web_veroeffentlichen_btn.isEnabled()
    # Auf einem anderen Server liegt der Termin sicher nicht.
    desktop_web.einstellungen_speichern(WebEinstellungen("https://anderer.example.org", "admin", FINGERABDRUCK))
    tab.aktualisieren()
    assert tab.web_veroeffentlichen_btn.objectName() == hauptknopf_name


def test_ansicht_in_der_demo_ohne_stand_des_termins(qtbot, termin):
    _eingerichtet()
    desktop_web.zuordnung_speichern(ADRESSE, termin[1], "termin_5")
    tab = _tab(qtbot, termin, demo=True)
    assert tab.veroeffentlicht_schild.isHidden() and tab.adresse_label.text() == ""


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
@pytest.mark.parametrize("breite", [700, 1600])
def test_ansicht_nichts_abgeschnitten(qtbot, termin, darstellung_speicher, stufe, breite):
    import desktop_darstellung

    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    lang = "https://pruefungen.hundesportverein-musterstadt.example.org:8443"
    desktop_web.einstellungen_speichern(WebEinstellungen(lang, "admin", FINGERABDRUCK))
    desktop_web.zuordnung_speichern(lang, termin[1], "termin_5")
    tab = _tab(qtbot, termin)
    tab.resize(breite, 650)
    tab.show()
    qtbot.wait(30)
    assert _abgeschnitten(tab) == []
    # Knöpfe nur so breit wie nötig
    assert all(k.width() <= k.sizeHint().width() + 2 for k in (tab.web_verbindung_btn, tab.web_holen_btn))


def test_demo_ablauf_meldet_und_ruft_nichts_auf(qtbot, termin, meldungen, web):
    tab = _tab(qtbot, termin, demo=True)
    desktop_web.termin_veroeffentlichen(tab)
    assert meldungen.information and web.erzeugt == []


def test_ergebniserfassung_nennt_den_weg_zur_web_version(qtbot, termin):
    # UX-Test Web 19.11.2026 (A5): die Web-Knöpfe wurden in der Ergebniserfassung gesucht.
    from desktop_ergebnis import ErgebnisTab
    tab = ErgebnisTab(termin[0])
    qtbot.addWidget(tab)
    assert "Ansicht „Richter am Handy“" in tab.erklaerung_label.text()


def test_hauptfenster_laedt_nach_dem_holen_neu(qtbot, termin, monkeypatch):
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    aufrufe = []
    monkeypatch.setattr(fenster.ergebnis_tab, "aktualisieren", lambda: aufrufe.append("ergebnis"))
    fenster.web_ansicht.ergebnisse_aus_web_uebernommen.emit()
    assert aufrufe == ["ergebnis"]
    assert fenster.web_ansicht.web_holen_btn.isEnabled()


# --- Einstellungen -------------------------------------------------------------------------------

def test_einstellungen_und_zuordnung_runden_sich(qtbot, tmp_path):
    assert not desktop_web.einstellungen_lesen().vollstaendig()
    _eingerichtet()
    e = desktop_web.einstellungen_lesen()
    assert (e.adresse, e.benutzer, e.fingerabdruck) == (ADRESSE, "admin", FINGERABDRUCK) and e.vollstaendig()
    datei = str(tmp_path / "a.sqlite")
    assert desktop_web.zuordnung_lesen(ADRESSE, datei) is None
    desktop_web.zuordnung_speichern(ADRESSE, datei, "termin_3")
    assert desktop_web.zuordnung_lesen(ADRESSE, datei) == "termin_3"
    assert desktop_web.zuordnung_lesen(ADRESSE, str(tmp_path / "b.sqlite")) is None
    assert desktop_web.zuordnung_lesen("https://anders.example.org", datei) is None
    desktop_web.zuordnung_vergessen(ADRESSE, datei)
    assert desktop_web.zuordnung_lesen(ADRESSE, datei) is None


def test_passwort_steht_nie_in_den_einstellungen(qtbot, monkeypatch, tresor, meldungen):
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: FINGERABDRUCK)
    dialog = WebVerbindungsDialog(None, WebEinstellungen())
    qtbot.addWidget(dialog)
    dialog.adresse_feld.setText("shs.example.org")
    dialog.benutzer_feld.setText("admin")
    dialog.passwort_feld.setText("Geheim-123")
    dialog.fingerabdruck_btn.click()
    dialog._uebernehmen()
    from PySide6.QtCore import QSettings
    import desktop_darstellung
    einstellungen = QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP)
    assert all("Geheim-123" not in str(einstellungen.value(k)) for k in einstellungen.allKeys())
    assert tresor == {ADRESSE: "Geheim-123"}


# --- Dialog „Web-Verbindung…“ --------------------------------------------------------------------

def test_dialog_fingerabdruck_holen_bestaetigen_und_speichern(qtbot, monkeypatch, meldungen):
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: FINGERABDRUCK)
    dialog = WebVerbindungsDialog(None, WebEinstellungen())
    qtbot.addWidget(dialog)
    assert "Noch nicht bestätigt" in dialog.fingerabdruck_label.text()
    dialog.adresse_feld.setText("shs.example.org")
    dialog.benutzer_feld.setText("admin")
    dialog.fingerabdruck_btn.click()
    assert dialog.fingerabdruck_label.text().startswith("AB:AB:AB")
    titel, text = meldungen.fragen[0]
    assert "AB:AB" in text and "vertrauen" in text
    dialog._uebernehmen()
    assert dialog.result() == QDialog.Accepted
    e = desktop_web.einstellungen_lesen()
    assert (e.adresse, e.fingerabdruck) == (ADRESSE, FINGERABDRUCK)


def test_dialog_verlangt_https_und_fingerabdruck(qtbot, monkeypatch, meldungen):
    aufrufe = []
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: aufrufe.append(adresse) or FINGERABDRUCK)
    dialog = WebVerbindungsDialog(None, WebEinstellungen())
    qtbot.addWidget(dialog)
    dialog.adresse_feld.setText("http://shs.example.org")
    dialog.fingerabdruck_btn.click()
    assert aufrufe == [] and "https://" in meldungen.warning[-1][1]
    dialog.adresse_feld.setText(ADRESSE)
    dialog.benutzer_feld.setText("admin")
    dialog._uebernehmen()  # ohne Fingerabdruck
    assert dialog.result() != QDialog.Accepted and "Fingerabdruck" in meldungen.warning[-1][0]
    assert not desktop_web.einstellungen_lesen().vollstaendig()


def test_dialog_adresswechsel_verwirft_den_fingerabdruck(qtbot):
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
    qtbot.addWidget(dialog)
    assert dialog.fingerabdruck_label.text().startswith("AB:AB")
    dialog.adresse_feld.setText("https://anderer-server.example.org")
    assert "Noch nicht bestätigt" in dialog.fingerabdruck_label.text()


def test_dialog_geaenderter_fingerabdruck_wird_deutlich_gewarnt(qtbot, monkeypatch, meldungen):
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: "cd" * 32)
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
    qtbot.addWidget(dialog)
    meldungen.antworten.append(False)
    dialog.fingerabdruck_btn.click()
    assert "ANDEREN" in meldungen.fragen[0][1] and "abhört" in meldungen.fragen[0][1]
    assert dialog.fingerabdruck_label.text().startswith("AB:AB")  # abgelehnt: der alte bleibt


def test_sicherheitskorrektur_s_u14(qtbot, monkeypatch, meldungen, web, tresor):
    # Sicherheitskorrektur S-U14 (Details nach dem Release).
    _eingerichtet()
    tresor[ADRESSE] = "fuer-den-alten-server"
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: "cd" * 32)
    dialog = WebVerbindungsDialog(None, desktop_web.einstellungen_lesen())
    qtbot.addWidget(dialog)
    assert "gespeichert" in dialog.passwort_feld.placeholderText()
    dialog.fingerabdruck_btn.click()  # Warnung mit Ja beantwortet
    assert ADRESSE not in tresor
    assert "neu eingeben" in dialog.status_label.text()
    assert dialog.passwort_feld.placeholderText() == ""
    dialog.test_btn.click()  # ohne Eingabe keine Anmeldung
    assert web.anmeldungen == []


def test_gleicher_fingerabdruck_behaelt_das_tresor_passwort(qtbot, monkeypatch, meldungen, tresor):
    _eingerichtet()
    tresor[ADRESSE] = "bleibt"
    # gleicher Fingerabdruck, nur anders geschrieben
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: FINGERABDRUCK)
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", ":".join(["AB"] * 32)))
    qtbot.addWidget(dialog)
    dialog.fingerabdruck_btn.click()
    assert tresor == {ADRESSE: "bleibt"}
    assert "neu eingeben" not in dialog.status_label.text()


def test_neuer_fingerabdruck_nach_adresse_hin_und_zurueck(qtbot, monkeypatch, meldungen, tresor):
    _eingerichtet()
    tresor[ADRESSE] = "fuer-den-alten-server"
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: "cd" * 32)
    dialog = WebVerbindungsDialog(None, desktop_web.einstellungen_lesen())
    qtbot.addWidget(dialog)
    dialog.adresse_feld.setText("https://anderer-server.example.org")
    dialog.adresse_feld.setText(ADRESSE)
    dialog.fingerabdruck_btn.click()
    assert "ANDEREN" in meldungen.fragen[-1][1]  # gegen den gespeicherten verglichen
    assert ADRESSE not in tresor
    dialog.reject()  # Abbrechen: Tresor bleibt leer, Einstellungen behalten den alten Fingerabdruck
    assert desktop_web.einstellungen_lesen().fingerabdruck == FINGERABDRUCK


def test_neuer_fingerabdruck_nicht_uebernommen_wenn_tresor_nicht_loescht(qtbot, monkeypatch, meldungen, tresor):
    _eingerichtet()
    tresor[ADRESSE] = "fuer-den-alten-server"
    monkeypatch.setattr(web_tresor, "passwort_loeschen", lambda adresse: False)
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: "cd" * 32)
    dialog = WebVerbindungsDialog(None, desktop_web.einstellungen_lesen())
    qtbot.addWidget(dialog)
    dialog.fingerabdruck_btn.click()
    assert meldungen.warning and "nicht übernommen" in meldungen.warning[-1][1]
    assert dialog.fingerabdruck_label.text().startswith("AB:AB")
    # QS U19: auch „Gemerktes Passwort löschen…“ meldet das Scheitern ehrlich
    dialog.vergessen_btn.click()
    assert "ließ sich nicht" in dialog.status_label.text()
    assert "gelöscht" not in dialog.status_label.text()


def test_tresor_eintrag_ohne_bekannten_fingerabdruck_wird_entfernt(qtbot, monkeypatch, meldungen, tresor):
    desktop_web.einstellungen_speichern(WebEinstellungen("https://anderer-server.example.org", "admin", FINGERABDRUCK))
    tresor[ADRESSE] = "rest-von-frueher"
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: "cd" * 32)
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", ""))
    qtbot.addWidget(dialog)
    dialog.fingerabdruck_btn.click()
    assert ADRESSE not in tresor
    assert "neu eingeben" in dialog.status_label.text()


def test_neuer_fingerabdruck_ohne_tresor(qtbot, monkeypatch, meldungen):
    monkeypatch.setattr(web_tresor, "_ist_windows", lambda: False)
    _eingerichtet()
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: "cd" * 32)
    dialog = WebVerbindungsDialog(None, desktop_web.einstellungen_lesen())
    qtbot.addWidget(dialog)
    dialog.fingerabdruck_btn.click()
    assert dialog.fingerabdruck_label.text().startswith("CD:CD")
    assert dialog.status_label.text() == "Fingerabdruck bestätigt. Mit „OK“ speichern."


def test_neuer_fingerabdruck_abgelehnt_behaelt_das_tresor_passwort(qtbot, monkeypatch, meldungen, tresor):
    _eingerichtet()
    tresor[ADRESSE] = "bleibt"
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: "cd" * 32)
    dialog = WebVerbindungsDialog(None, desktop_web.einstellungen_lesen())
    qtbot.addWidget(dialog)
    meldungen.antworten.append(False)
    dialog.fingerabdruck_btn.click()
    assert tresor == {ADRESSE: "bleibt"}


def test_dialog_testen_vergessen_und_fehler(qtbot, monkeypatch, meldungen, web, tresor):
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
    qtbot.addWidget(dialog)
    dialog.test_btn.click()  # ohne Passwort
    assert meldungen.warning and web.erzeugt == []
    web.termine = [{"schema_name": "termin_1"}]
    dialog.passwort_feld.setText("pw-test")
    dialog.test_btn.click()
    assert web.anmeldungen == [("admin", "pw-test")]
    assert "in Ordnung" in dialog.status_label.text() and "1 Termin" in dialog.status_label.text()
    web.anmelde_fehler.append(web_sync.AnmeldeFehler("Benutzername oder Passwort falsch", 401))
    dialog.test_btn.click()
    assert "fehlgeschlagen" in dialog.status_label.text() and "falsch" in meldungen.warning[-1][1]
    tresor[ADRESSE] = "gemerkt"
    dialog.vergessen_btn.click()
    assert ADRESSE not in tresor


def test_gemerktes_passwort_loeschen_fragt_vorher(qtbot, meldungen, tresor, monkeypatch):
    """UX-Test Container G8: Der Knopf löscht das letzte bekannte Passwort, also nie ohne Rückfrage."""
    _eingerichtet()
    tresor[ADRESSE] = "gemerkt"
    dialog = WebVerbindungsDialog(None, desktop_web.einstellungen_lesen())
    qtbot.addWidget(dialog)
    meldungen.antworten = [False]
    dialog.vergessen_btn.click()
    assert tresor == {ADRESSE: "gemerkt"} and "gespeichert" in dialog.passwort_feld.placeholderText()
    assert "du brauchst es also noch" in meldungen.fragen[-1][1] and "zurücksetzen" not in meldungen.fragen[-1][1]
    monkeypatch.setattr(desktop_web.desktop_container, "ist_eigene_adresse", lambda adresse: adresse == ADRESSE)
    dialog.vergessen_btn.click()
    assert "„Administrator-Passwort zurücksetzen…“" in meldungen.fragen[-1][1]
    assert tresor == {} and dialog.status_label.text() == "Das gemerkte Passwort ist gelöscht."
    dialog.vergessen_btn.click()  # nichts mehr da: keine Frage, keine falsche Erfolgsmeldung
    assert len(meldungen.fragen) == 2 and dialog.status_label.text() == "Es ist kein Passwort gemerkt."


@pytest.mark.parametrize("eigen", (True, False))
def test_falsches_passwort_verweist_auf_das_zuruecksetzen(qtbot, termin, web, meldungen, tresor, monkeypatch, eigen):
    """UX-Test Container G9. Bei einem eigenen Server kann das Programm nichts zurücksetzen: kein Hinweis."""
    _eingerichtet()
    monkeypatch.setattr(desktop_web.desktop_container, "ist_eigene_adresse", lambda _adresse: eigen)
    texte = []

    def exec_(dialog):
        texte.append(dialog.findChildren(QLabel)[0].text())
        dialog.passwort_feld.setText("falsch")
        return QDialog.Accepted

    monkeypatch.setattr(desktop_web._PasswortDialog, "exec", exec_)
    web.anmelde_fehler.extend(web_sync.AnmeldeFehler("Benutzername oder Passwort falsch", 401) for _ in range(4))
    assert desktop_web.mit_web_anmeldung(None, lambda _client: None, "…") == (False, None)
    dialog = WebVerbindungsDialog(None, desktop_web.einstellungen_lesen())
    qtbot.addWidget(dialog)
    dialog.passwort_feld.setText("falsch")
    dialog.test_btn.click()
    assert len(texte) == 3 and "zurücksetzen" not in texte[0]
    gezeigt = [*texte[1:], *(text for _titel, text in meldungen.warning)]
    assert len(gezeigt) == 4 and all(("„Administrator-Passwort zurücksetzen…“" in text) is eigen for text in gezeigt)


def test_dialog_ohne_tresor_bietet_kein_merken_an(qtbot, monkeypatch):
    monkeypatch.setattr(web_tresor, "_ist_windows", lambda: False)
    dialog = WebVerbindungsDialog(None, WebEinstellungen())
    qtbot.addWidget(dialog)
    assert not dialog.merken_check.isEnabled() and not dialog.merken_check.isChecked()


def _dialog_passt(dialog, qapp):
    """Nichts abgeschnitten: kein waagerechter Bildlauf nötig, umbrechende Beschriftungen haben ihre volle
    Höhe, OK/Abbrechen liegen im Dialog, und der Dialog passt auf den Bildschirm."""
    dialog.show()
    qapp.processEvents()
    assert dialog._inhalt.minimumSizeHint().width() <= dialog._scroll.viewport().width()
    for label in dialog.findChildren(QLabel):
        if label.text() and label.wordWrap():
            assert label.height() >= label.heightForWidth(label.width()) - 2, label.text()
    assert dialog.fingerabdruck_label.wordWrap()
    frei = qapp.primaryScreen().availableGeometry()
    assert dialog.width() <= frei.width() and dialog.height() <= frei.height()
    knoepfe = dialog.findChild(QDialogButtonBox)
    assert dialog.rect().contains(knoepfe.geometry())


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
def test_dialog_bei_schriftstufen_nichts_abgeschnitten(qtbot, darstellung_speicher, stufe):
    """Mit der Schriftstufen-Mechanik des Projekts (Ansicht -> Schriftgröße)."""
    import desktop_darstellung

    qapp = QApplication.instance()
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(qapp)
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
    qtbot.addWidget(dialog)
    _dialog_passt(dialog, qapp)


def test_testergebnis_steht_ohne_rollen_unter_dem_formular(qtbot):
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.status_label.setText("Die Anmeldung hat nicht geklappt. " * 3)
    qtbot.wait(20)
    # Meldungen und Adressen kommen von außen, sie dürfen nie als Formatierung gelesen werden.
    assert all(x.textFormat() == Qt.PlainText for d in (dialog, desktop_web._PasswortDialog(None, "admin", ADRESSE))
               for x in d.findChildren(QLabel) if x.wordWrap())
    assert not dialog._inhalt.isAncestorOf(dialog.status_label)
    assert dialog._scroll.verticalScrollBar().maximum() == 0
    assert _abgeschnitten(dialog) == []


@pytest.mark.parametrize("ohne_tresor", [False, True])
@pytest.mark.parametrize("faktor", [1.0, 1.3, 1.6, 2.0])
def test_dialog_bei_grosser_schrift_nichts_abgeschnitten(qtbot, monkeypatch, faktor, ohne_tresor):
    if ohne_tresor:  # zusätzliche Erklärung unter dem Haken (UX-Test Web 19.11.2026, E6)
        monkeypatch.setattr(web_tresor, "_ist_windows", lambda: False)
    qapp = QApplication.instance()
    vorher = qapp.font()
    schrift = qapp.font()
    # Gleiche Größen wie seit je (9 bis 18 pt). Auf die Grundschrift 11 pt bezogen wären es 22 pt auf dem
    # 800-px-Testbildschirm; das Programm selbst geht höchstens bis 14,3 pt („Sehr groß“, Test darüber).
    schrift.setPointSizeF(9 * faktor)
    qapp.setFont(schrift)
    try:
        dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
        qtbot.addWidget(dialog)
        _dialog_passt(dialog, qapp)
    finally:
        qapp.setFont(vorher)


@pytest.mark.parametrize("faktor", [1.0, 2.0])
def test_passwortabfrage_ohne_tresor_bricht_den_hinweis_um(qtbot, monkeypatch, faktor):
    monkeypatch.setattr(web_tresor, "_ist_windows", lambda: False)
    qapp = QApplication.instance()
    vorher = qapp.font()
    schrift = qapp.font()
    schrift.setPointSizeF(vorher.pointSizeF() * faktor)
    qapp.setFont(schrift)
    try:
        dialog = desktop_web._PasswortDialog(None, "admin", ADRESSE)
        qtbot.addWidget(dialog)
        dialog.show()
        qapp.processEvents()
        hinweis = dialog.behalten_hinweis
        assert hinweis.wordWrap() and hinweis.height() >= hinweis.heightForWidth(hinweis.width()) - 2
        frei = qapp.primaryScreen().availableGeometry()
        assert dialog.width() <= frei.width()
    finally:
        qapp.setFont(vorher)


# --- Für die Richter veröffentlichen ---------------------------------------------------------------------

def test_rueckfragen_nennen_das_datum_wie_im_programm(termin):
    from db import set_veranstaltung
    conn, _pfad = termin
    assert desktop_web._termin_titel(conn) == "(ohne Angaben)"
    set_veranstaltung(conn, verein="HSV Musterdorf", ort="Testhausen", datum="2027-03-13")
    assert desktop_web._termin_titel(conn) == "HSV Musterdorf, Testhausen, 13.03.2027"


def test_veroeffentlichen_laedt_kopie_hoch_und_merkt_zuordnung(qtbot, termin, web, meldungen, tresor):
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Muster", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Zweiter", startnummer=2)
    _eingerichtet()
    tresor[ADRESSE] = "pw-gespeichert"
    web.veroeffentlicht = ({"schema_name": "termin_9", "anzahl_teilnehmer": 2}, "Am selben Datum gibt es schon einen Termin.")
    tab = _tab(qtbot, termin)

    desktop_web.termin_veroeffentlichen(tab)

    assert set(web.erzeugt) == {(ADRESSE, FINGERABDRUCK)}
    assert set(web.anmeldungen) == {("admin", "pw-gespeichert")}
    name, kopie_pfad, namen = web.hochgeladen[0]
    assert name == "termin.sqlite" and namen == ["Muster", "Zweiter"]
    assert not os.path.exists(kopie_pfad), "Die temporäre Kopie muss danach gelöscht sein"
    assert "2 Teilnehmer mit den schon eingetragenen Ergebnissen" in meldungen.fragen[0][1] and ADRESSE in meldungen.fragen[0][1]
    assert "teilnehmende Teilnehmer" not in meldungen.fragen[0][1]  # UX-Test Web 19.11.2026, E3
    assert desktop_web.zuordnung_lesen(ADRESSE, pfad) == "termin_9"
    # Der Server kennt einen zweiten Termin, den das Programm vorher nicht erkannt hat: Der Hinweis kommt an.
    titel, text = meldungen.warning[0]
    assert titel == "Veröffentlicht" and "Am selben Datum gibt es schon einen Termin." in text
    assert "(2 Teilnehmer). Die Richter können jetzt im Web Ergebnisse erfassen." in text
    assert "veröffentlicht" in tab.status_label.text()


def test_veroeffentlichen_nennt_nicht_teilnehmende(qtbot, termin, web, meldungen, tresor):
    from db import setze_keine_teilnahme
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Da", startnummer=1)
    fehlt = _teilnehmer_anlegen(conn, nachname="Fehlt", startnummer=2)
    setze_keine_teilnahme(conn, fehlt, True)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    meldungen.antworten.append(False)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert "1 Teilnehmer mit den" in meldungen.fragen[0][1] and "1 mit „keine Teilnahme“ nicht" in meldungen.fragen[0][1]
    assert web.hochgeladen == []  # „Nein“: nichts gesendet


def test_veroeffentlichen_fragt_passwort_und_merkt_es(qtbot, termin, web, meldungen, tresor, monkeypatch):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()

    def exec_(dialog):
        dialog.passwort_feld.setText("neu-eingegeben")
        dialog.merken_check.setChecked(True)
        return QDialog.Accepted

    monkeypatch.setattr(desktop_web._PasswortDialog, "exec", exec_)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert set(web.anmeldungen) == {("admin", "neu-eingegeben")}
    assert tresor == {ADRESSE: "neu-eingegeben"}


# --- Passwort im Arbeitsspeicher bis Programmende (UX-Test Web 19.11.2026, E4) -------------------

def _passwort_abfrage_zaehlen(monkeypatch, passwort="nur-im-speicher", merken=False):
    abfragen = []

    def exec_(dialog):
        abfragen.append(dialog)
        dialog.passwort_feld.setText(passwort)
        dialog.merken_check.setChecked(merken)
        return QDialog.Accepted

    monkeypatch.setattr(desktop_web._PasswortDialog, "exec", exec_)
    return abfragen


def test_passwort_ohne_merken_wird_bis_programmende_behalten(qtbot, termin, web, meldungen, tresor, monkeypatch):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    abfragen = _passwort_abfrage_zaehlen(monkeypatch)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert len(abfragen) == 1  # beim zweiten Mal nicht erneut gefragt
    assert len(web.hochgeladen) == 2 and {a[1] for a in web.anmeldungen} == {"nur-im-speicher"}
    assert tresor == {}  # nie im Tresor


def test_passwort_im_speicher_gilt_nur_fuer_dieselbe_verbindung(qtbot, termin, web, meldungen, tresor, monkeypatch):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    abfragen = _passwort_abfrage_zaehlen(monkeypatch)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    # anderer Fingerabdruck (z. B. neues Zertifikat bestätigt): das gemerkte Passwort gilt nicht mehr
    desktop_web.einstellungen_speichern(WebEinstellungen(ADRESSE, "admin", "cd" * 32))
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    desktop_web.einstellungen_speichern(WebEinstellungen(ADRESSE, "anderer", FINGERABDRUCK))
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert len(abfragen) == 3


def test_passwort_im_speicher_wird_bei_401_und_terminwechsel_vergessen(qtbot, termin, web, meldungen, tresor, monkeypatch):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    abfragen = _passwort_abfrage_zaehlen(monkeypatch)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    web.anmelde_fehler.append(web_sync.AnmeldeFehler("Anmeldung abgelehnt", 401))  # z. B. Passwort geändert
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert len(abfragen) == 2
    assert desktop_web._passwort_aus_speicher(desktop_web.einstellungen_lesen()) == "nur-im-speicher"
    # Terminwechsel im Hauptfenster (app._termin_setzen) verwirft es
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    assert desktop_web._passwort_aus_speicher(desktop_web.einstellungen_lesen()) is None


def test_im_dialog_eingetipptes_passwort_wird_nicht_erneut_abgefragt(qtbot, termin, web, meldungen, tresor, monkeypatch):
    monkeypatch.setattr(web_sync, "hole_fingerabdruck", lambda adresse: FINGERABDRUCK)
    dialog = WebVerbindungsDialog(None, WebEinstellungen())
    qtbot.addWidget(dialog)
    dialog.adresse_feld.setText(ADRESSE)
    dialog.benutzer_feld.setText("admin")
    dialog.passwort_feld.setText("aus-dem-dialog")
    dialog.merken_check.setChecked(False)
    dialog.fingerabdruck_btn.click()
    dialog._uebernehmen()
    assert tresor == {}
    _teilnehmer_anlegen(termin[0], startnummer=1)
    abfragen = _passwort_abfrage_zaehlen(monkeypatch)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert abfragen == [] and set(web.anmeldungen) == {("admin", "aus-dem-dialog")}
    # Der Dialog zeigt es als gemerkt an; „vergessen“ verwirft es auch im Arbeitsspeicher.
    dialog2 = WebVerbindungsDialog(None, desktop_web.einstellungen_lesen())
    qtbot.addWidget(dialog2)
    assert "bis zum Beenden gemerkt" in dialog2.passwort_feld.placeholderText()
    dialog2.vergessen_btn.click()
    assert desktop_web._passwort_aus_speicher(desktop_web.einstellungen_lesen()) is None


def test_passwort_im_speicher_steht_nicht_in_meldungen_und_einstellungen(qtbot, termin, web, meldungen, tresor, monkeypatch):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    _passwort_abfrage_zaehlen(monkeypatch, passwort="Geheim-xyz")
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))  # gemerkt (nur Arbeitsspeicher)
    web.anmelde_fehler.append(RuntimeError("Serverfehler"))
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    alle = [t for art in (meldungen.information, meldungen.warning, meldungen.critical) for _, t in art]
    assert alle and all("Geheim-xyz" not in t for t in alle)
    from PySide6.QtCore import QSettings
    import desktop_darstellung
    einstellungen = QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP)
    assert all("Geheim-xyz" not in str(einstellungen.value(k)) for k in einstellungen.allKeys())
    assert tresor == {}


def test_abgelehntes_passwort_bleibt_nach_abbruch_vergessen(qtbot, termin, web, meldungen, tresor, monkeypatch):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    _passwort_abfrage_zaehlen(monkeypatch)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    web.anmelde_fehler.append(web_sync.AnmeldeFehler("Anmeldung abgelehnt", 401))
    monkeypatch.setattr(desktop_web._PasswortDialog, "exec", lambda dialog: QDialog.Rejected)  # Abbrechen
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert desktop_web._passwort_aus_speicher(desktop_web.einstellungen_lesen()) is None


def _dialog_mit_gemerktem_passwort(qtbot, monkeypatch, passwort="gemerkt-1"):
    monkeypatch.setattr(web_tresor, "_ist_windows", lambda: False)  # ohne Tresor: nur Arbeitsspeicher
    e = WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK)
    desktop_web.einstellungen_speichern(e)
    desktop_web._passwort_merken(e, passwort)
    dialog = WebVerbindungsDialog(None, e)
    qtbot.addWidget(dialog)
    return dialog


def test_uebernehmen_behaelt_gemerktes_bei_gleicher_verbindung(qtbot, monkeypatch):
    dialog = _dialog_mit_gemerktem_passwort(qtbot, monkeypatch)
    assert "bis zum Beenden gemerkt" in dialog.passwort_feld.placeholderText()
    dialog._uebernehmen()
    assert desktop_web._passwort_aus_speicher(desktop_web.einstellungen_lesen()) == "gemerkt-1"
    assert desktop_web.passwort_im_speicher()
    desktop_web.passwort_vergessen()
    assert not desktop_web.passwort_im_speicher()


def test_uebernehmen_verwirft_gemerktes_bei_anderem_benutzer(qtbot, monkeypatch):
    dialog = _dialog_mit_gemerktem_passwort(qtbot, monkeypatch)
    dialog.benutzer_feld.setText("jemand-anders")
    assert dialog.passwort_feld.placeholderText() == ""  # Platzhalter folgt der Eingabe
    assert not dialog.passwort_hinweis.isHidden()
    dialog._uebernehmen()
    e = desktop_web.einstellungen_lesen()
    assert e.benutzer == "jemand-anders"
    assert desktop_web._passwort_aus_speicher(e) is None
    assert not desktop_web.passwort_im_speicher()


def test_verbindungstest_mit_abgelehntem_gemerkten_passwort_vergisst_es(qtbot, monkeypatch, meldungen, web):
    dialog = _dialog_mit_gemerktem_passwort(qtbot, monkeypatch)
    web.anmelde_fehler.append(web_sync.AnmeldeFehler("Benutzername oder Passwort falsch", 401))
    dialog.test_btn.click()
    assert web.anmeldungen == [("admin", "gemerkt-1")]
    assert not desktop_web.passwort_im_speicher()
    assert dialog.passwort_feld.placeholderText() == ""


def test_dialog_hinweis_bei_leerem_passwort_und_ohne_tresor(qtbot, monkeypatch):
    # Heinz F5: Hinweis, wenn kein Passwort eingetragen und keines bekannt ist; E6: sichtbare Erklärung
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
    qtbot.addWidget(dialog)
    assert not dialog.passwort_hinweis.isHidden()
    dialog.passwort_feld.setText("x")
    assert dialog.passwort_hinweis.isHidden()
    # Mit Tresor und gesetztem Haken kein Hinweis; wird der Haken abgewählt, steht da, dass das Passwort
    # bis zum Beenden behalten wird (Sicherheitsprüfung U8, G-1).
    assert dialog.behalten_hinweis.isHidden()
    dialog.merken_check.setChecked(False)
    assert not dialog.behalten_hinweis.isHidden() and "bis zum Beenden" in dialog.behalten_hinweis.text()
    monkeypatch.setattr(web_tresor, "_ist_windows", lambda: False)
    ohne = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
    qtbot.addWidget(ohne)
    assert "nicht möglich" in ohne.merken_check.text()
    assert "keinen Windows-Tresor" in ohne.behalten_hinweis.text() and not ohne.behalten_hinweis.isHidden()
    abfrage = desktop_web._PasswortDialog(None, "admin", ADRESSE)
    qtbot.addWidget(abfrage)
    assert not abfrage.behalten_hinweis.isHidden()


def test_tresor_passwort_wird_nicht_zusaetzlich_im_speicher_gehalten(qtbot, termin, web, meldungen, tresor, monkeypatch):
    # Sicherheitsprüfung U8, G-2: keine zweite, langlebige Kopie eines Tresor-Passworts.
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "aus-dem-tresor"
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert set(web.anmeldungen) == {("admin", "aus-dem-tresor")}
    assert not desktop_web.passwort_im_speicher()
    del tresor[ADRESSE]
    _passwort_abfrage_zaehlen(monkeypatch, passwort="neu-im-tresor", merken=True)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert tresor == {ADRESSE: "neu-im-tresor"} and not desktop_web.passwort_im_speicher()


def test_sitzung_behaelt_die_herkunft_des_passworts(qtbot, termin, web, meldungen, tresor, monkeypatch):
    # QS U13 (Nachbesserung zu U8, siehe Fortschritt.md)
    _eingerichtet()
    tresor[ADRESSE] = "aus-dem-tresor"
    parent = _tab(qtbot, termin)
    sitzung = desktop_web._Sitzung(desktop_web.einstellungen_lesen())
    for _ in range(2):
        ok, _erg = desktop_web.mit_web_anmeldung(parent, lambda client: None, "Test", sitzung)
        assert ok
        assert not desktop_web.passwort_im_speicher()
    assert web.anmeldungen == [("admin", "aus-dem-tresor")] * 2
    # eben im Dialog eingegeben und in den Tresor gelegt
    del tresor[ADRESSE]
    _passwort_abfrage_zaehlen(monkeypatch, passwort="neu-im-tresor", merken=True)
    sitzung = desktop_web._Sitzung(desktop_web.einstellungen_lesen())
    for _ in range(2):
        assert desktop_web.mit_web_anmeldung(parent, lambda client: None, "Test", sitzung)[0]
        assert not desktop_web.passwort_im_speicher()
    assert tresor == {ADRESSE: "neu-im-tresor"}
    # abgelehnt im zweiten Aufruf: der Tresor-Eintrag wird verworfen
    web.anmelde_fehler.append(web_sync.AnmeldeFehler("Benutzername oder Passwort falsch", 401))
    _passwort_abfrage_zaehlen(monkeypatch, passwort="danach-eingegeben", merken=False)
    assert desktop_web.mit_web_anmeldung(parent, lambda client: None, "Test", sitzung)[0]
    assert ADRESSE not in tresor


def test_verbindungstest_401_verwirft_das_tresor_passwort(qtbot, meldungen, web, tresor):
    # Sicherheitsprüfung U8, H-1: das abgelehnte Passwort wird dort verworfen, woher es kam.
    tresor[ADRESSE] = "falsch-im-tresor"
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
    qtbot.addWidget(dialog)
    web.anmelde_fehler.append(web_sync.AnmeldeFehler("Benutzername oder Passwort falsch", 401))
    dialog.test_btn.click()
    assert ADRESSE not in tresor
    assert dialog.passwort_feld.placeholderText() == ""


def test_verbindungstest_401_nach_anmeldung_verwirft_nichts(qtbot, meldungen, web, tresor, monkeypatch):
    tresor[ADRESSE] = "richtig"
    dialog = WebVerbindungsDialog(None, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK))
    qtbot.addWidget(dialog)
    monkeypatch.setattr(web_sync.WebClient, "termine",
                        lambda self: (_ for _ in ()).throw(web_sync.AnmeldeFehler("Sitzung abgelaufen", 401)))
    dialog.test_btn.click()
    assert tresor == {ADRESSE: "richtig"}


def test_dialog_nimmt_nach_fehlgriff_weiter_eingaben_an(qtbot):
    # E5 nachgestellt: Passwort versehentlich ins Feld Benutzername, dann korrigiert (Tastatur).
    from PySide6.QtCore import Qt
    dialog = WebVerbindungsDialog(None, WebEinstellungen())
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.keyClicks(dialog.benutzer_feld, "Geheim-123")
    dialog.benutzer_feld.selectAll()
    qtbot.keyClick(dialog.benutzer_feld, Qt.Key_Backspace)
    qtbot.keyClicks(dialog.benutzer_feld, "admin")
    qtbot.keyClicks(dialog.passwort_feld, "Geheim-123")
    qtbot.keyClicks(dialog.adresse_feld, "https://shs.example.org")
    assert dialog.benutzer_feld.text() == "admin"
    assert dialog.passwort_feld.text() == "Geheim-123"
    assert dialog.adresse_feld.text() == "https://shs.example.org"
    assert dialog.benutzer_feld.isEnabled() and dialog.passwort_feld.isEnabled()


def test_falsches_gespeichertes_passwort_wird_vergessen_und_neu_erfragt(qtbot, termin, web, meldungen, tresor, monkeypatch):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "alt-und-falsch"
    web.anmelde_fehler.append(web_sync.AnmeldeFehler("Anmeldung abgelehnt", 401))
    texte = []

    def exec_(dialog):
        texte.append(dialog.findChildren(QLabel)[0].text())
        dialog.passwort_feld.setText("richtig")
        dialog.merken_check.setChecked(False)
        return QDialog.Accepted

    monkeypatch.setattr(desktop_web._PasswortDialog, "exec", exec_)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert [a[1] for a in web.anmeldungen] == ["alt-und-falsch", "richtig", "richtig"]  # Terminliste, dann Hochladen
    assert "vergessen" in texte[0]
    assert ADRESSE not in tresor  # das falsche ist weg, das neue wurde nicht gemerkt


def test_zertifikatsfehler_wird_als_warnung_gezeigt_und_bricht_ab(qtbot, termin, web, meldungen, tresor):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    web.anmelde_fehler.append(web_sync.ZertifikatFehler("ACHTUNG: Zertifikat stimmt nicht. NICHTS gesendet."))
    tab = _tab(qtbot, termin)
    desktop_web.termin_veroeffentlichen(tab)
    assert meldungen.critical and "ACHTUNG" in meldungen.critical[0][1]
    assert web.hochgeladen == [] and desktop_web.zuordnung_lesen(ADRESSE, tab.aktueller_pfad) is None


def test_ohne_einrichtung_wird_die_verbindung_abgefragt(qtbot, termin, web, meldungen, monkeypatch):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    monkeypatch.setattr(WebVerbindungsDialog, "exec", lambda dialog: QDialog.Rejected)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    assert meldungen.information and "Fingerabdruck" in meldungen.information[0][1]
    assert web.erzeugt == [] and meldungen.fragen == []


# --- Ergebnisse der Richter holen --------------------------------------------------------------------

def _web_eintrag(conn, ergebnis):
    return dict(list_teilnehmer(conn)[0], ergebnis=ergebnis)


def test_holen_mit_zuordnung_sichert_vorher_und_arbeitet_ein(qtbot, termin, web, meldungen, sicherungen, berichte, tresor):
    conn, pfad = termin
    teilnehmer_id = _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    web.ergebnisse = [_web_eintrag(conn, {"suche_flaechensuche": 50, "anzeige_flaechensuche": 30})]
    tab = _tab(qtbot, termin)
    signale = []
    tab.ergebnisse_aus_web_uebernommen.connect(lambda: signale.append(1))

    assert desktop_web.ergebnisse_aus_web_holen(tab) is True

    assert web.geholt == ["termin_9"]
    assert sicherungen.aufrufe == [{"mindestabstand_sekunden": 0}]
    ergebnis = get_ergebnis(conn, teilnehmer_id)
    assert (ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]) == (50, 30)
    assert signale == [1]
    assert len(berichte) == 1 and "Für 1 Teilnehmer Ergebnisse übernommen." in berichte[0].kopf.text()
    assert "Für 1 Teilnehmer steht dort etwas Neues." in meldungen.fragen[0][1]
    # Es wird nichts ersetzt: keine Regel dazu, und „Holen“ ist vorgewählt.
    assert "gilt" not in meldungen.fragen[0][1] and meldungen.vorgaben == [(desktop_web._HOLEN, "ja")]
    assert "termin_9" not in meldungen.fragen[0][1]  # E3: keine interne Kennung in der Rückfrage


def test_zweites_holen_ohne_aenderung_behaelt_die_zuordnung(qtbot, termin, web, meldungen, sicherungen, berichte, tresor):
    # Verifikation U9: Ohne neue Web-Änderung ist „aktualisiert“ 0; weicht dabei ein Teilnehmer ab, darf
    # das nicht als „es passte kein Teilnehmer“ gelten (die übrigen passen, nur unverändert).
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Muster", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Zweiter", startnummer=2)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    passend, abweichend = list_teilnehmer(conn)
    web.ergebnisse = [dict(passend, ergebnis={}), dict(abweichend, nachname="Ganz anders", ergebnis={})]
    tab = _tab(qtbot, termin)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert desktop_web.zuordnung_lesen(ADRESSE, pfad) == "termin_9"
    assert tab.status_label.text() == "Ergebnisse der Richter geholt: 0 Teilnehmer geändert, 1 unverändert."


def _termin_frage(monkeypatch, wahl):
    """Beantwortet die Warnfenster vor dem Holen; liefert die gezeigten."""
    gezeigt, echt = [], desktop_web._ausfuehren

    def ausfuehren(dialog):
        if not isinstance(dialog, desktop_web.RollMeldung) or _ist_ja_nein(dialog):
            return echt(dialog)  # das Wartefenster und die Rückfrage vor dem Holen
        gezeigt.append(dialog)
        assert dialog.vorgabe == "abbrechen" and dialog.warnung
        dialog.gewaehlt = wahl
        return 0

    monkeypatch.setattr(desktop_web, "_ausfuehren", ausfuehren)
    return gezeigt


@pytest.mark.parametrize("wahl", ["holen", "abbrechen"])
@pytest.mark.parametrize("lage", ["fehler", "fehlt", "ohne_angaben"])
def test_holen_ohne_vergleich_sagt_es(qtbot, termin, web, meldungen, sicherungen, berichte, tresor, monkeypatch, lage, wahl):
    """Lässt sich die Terminliste nicht laden, darf der Vergleich von Verein und Datum nicht still entfallen."""
    conn, pfad = termin
    teilnehmer_id = _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    web.ergebnisse = [_web_eintrag(conn, {"suche_flaechensuche": 50, "anzeige_flaechensuche": 30})]
    web.termine = [{"schema_name": "termin_9"}] if lage == "ohne_angaben" else []
    if lage == "fehler":
        monkeypatch.setattr(web_sync.WebClient, "termine",
                            lambda self: (_ for _ in ()).throw(web_sync.ServerFehler("kaputt", 500)))
    gezeigt = _termin_frage(monkeypatch, wahl)
    for mal in (1, 2):  # eine bestätigte Ausnahme gilt nie für das nächste Mal
        assert desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin)) is (wahl == "holen")
        assert len(gezeigt) == mal
    text = gezeigt[0].textfeld.toPlainText()
    assert "ließ sich nicht prüfen" in text and "Verein und Datum" in text
    assert (get_ergebnis(conn, teilnehmer_id) or {}).get("suche_flaechensuche") == (50 if wahl == "holen" else None)
    assert desktop_web.zuordnung_lesen(ADRESSE, pfad) == "termin_9"
    if wahl == "holen" and lage != "ohne_angaben":
        assert "„zuletzt veröffentlichter Termin dieser Datei“" in meldungen.fragen[0][1]


def test_trotzdem_holen_gilt_fuer_genau_dieses_paar(qtbot, termin, web, meldungen, sicherungen, berichte, tresor, monkeypatch):
    """Nur der Vereinsname berichtigt: einmal bestätigen genügt. Ändert sich eine Angabe wieder, fragt das Programm neu."""
    from db import set_veranstaltung
    conn, pfad = termin
    _teilnehmer_anlegen(conn, startnummer=1)
    set_veranstaltung(conn, verein="HSV Muster e. V.", ort="Y", datum="2026-12-12")
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    im_web = {"schema_name": "termin_9", "verein": "HSV Muster", "ort": "Y", "datum": "2026-12-12"}
    web.termine = [im_web]
    web.ergebnisse = [_web_eintrag(conn, {"suche_flaechensuche": 50, "anzeige_flaechensuche": 30})]
    gezeigt = _termin_frage(monkeypatch, "holen")

    def holen() -> int:
        vorher = len(gezeigt)
        assert desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin)) is True
        return len(gezeigt) - vorher

    assert [holen(), holen()] == [1, 0]
    for aendern in (lambda: set_veranstaltung(conn, verein="HSV Muster 1920", datum="2026-12-12"),
                    lambda: set_veranstaltung(conn, verein="HSV Muster 1920", datum="2026-12-13"),
                    lambda: im_web.update(verein="Anderer Verein"), lambda: im_web.update(datum="2026-12-20"),
                    lambda: (im_web.update(schema_name="termin_8"), desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_8"))):
        aendern()
        assert [holen(), holen()] == [1, 0]
    # Zwischendurch passte alles: Die alte Bestätigung gilt dann nicht mehr.
    im_web.update(verein="HSV Muster 1920", datum="2026-12-13")
    assert holen() == 0
    im_web.update(verein="Anderer Verein", datum="2026-12-20")
    assert holen() == 1
    desktop_web.zuordnung_vergessen(ADRESSE, pfad)
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_8")
    assert holen() == 1
    # Die Bestätigung ersetzt nie den Vergleich, wenn der Server die Angaben nicht liefert.
    web.termine = []
    assert holen() == 1 and "ließ sich nicht prüfen" in gezeigt[-1].textfeld.toPlainText()


def test_holen_nennt_den_gemerkten_termin_mit_namen(qtbot, termin, web, meldungen, sicherungen, berichte, tresor):
    # UX-Test Web 19.11.2026 (E3): statt „gemerkter Termin [termin_9]“ Verein, Ort und Datum.
    conn, pfad = termin
    _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    from db import set_veranstaltung
    set_veranstaltung(conn, verein="Musterverein", datum="2026-11-14")
    web.termine = [{"schema_name": "termin_9", "verein": "Musterverein", "ort": "Musterstadt",
                    "datum": "2026-11-14", "anzahl_teilnehmer": 1}]
    web.ergebnisse = [_web_eintrag(conn, {"suche_flaechensuche": 50, "anzeige_flaechensuche": 30})]
    assert desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin)) is True
    assert "„Musterverein, Musterstadt, 14.11.2026“" in meldungen.fragen[0][1]
    assert len(web.anmeldungen) == 1  # Ergebnisse und Terminliste in einer Anmeldung


@pytest.mark.parametrize("gemerkt", [True, False])
@pytest.mark.parametrize("wahl", ["abbrechen", "holen"])
@pytest.mark.parametrize("verein, datum, warnt", [
    ("Mein Verein", "2026-12-12", False), ("  mein  VEREIN ", "2026-12-12", False),
    ("Mein Verein", "2026-11-14", True), ("Anderer", "2026-12-12", True), ("Mein Verein", None, True)])
def test_holen_warnt_bei_anderem_termin(qtbot, termin, web, meldungen, sicherungen, berichte, tresor, monkeypatch, gemerkt, wahl,
                                        verein, datum, warnt):
    """UX-Test 25.12.2026: Ergebnisse einer anderen Prüfung ließen sich ohne Hinweis holen. Warnung, keine Sperre."""
    from db import set_veranstaltung
    conn, pfad = termin
    teilnehmer_id = _teilnehmer_anlegen(conn, startnummer=1)
    set_veranstaltung(conn, verein="Mein Verein", ort="Y", datum="2026-12-12")
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    web.termine = [{"schema_name": "termin_9", "verein": verein, "ort": "X", "datum": datum, "anzahl_teilnehmer": 1}]
    web.ergebnisse = [_web_eintrag(conn, {"suche_flaechensuche": 50, "anzeige_flaechensuche": 30})]
    if gemerkt:
        desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    monkeypatch.setattr(desktop_web.QInputDialog, "getItem", lambda _p, _t, _x, items, *_a: (items[0], True))
    gezeigt = _termin_frage(monkeypatch, wahl)
    geholt = desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin))
    assert len(gezeigt) == warnt
    assert geholt is (not warnt or wahl == "holen")
    assert (get_ergebnis(conn, teilnehmer_id) or {}).get("suche_flaechensuche") == (50 if geholt else None)
    if warnt:
        text = gezeigt[0].textfeld.toPlainText()
        assert "Geöffnet: Mein Verein, Y, 12.12.2026" in text and f"Im Web: {verein}, X, " in text
        assert bool(sicherungen.aufrufe) == geholt
        if not geholt:
            assert desktop_web.zuordnung_lesen(ADRESSE, pfad) == ("termin_9" if gemerkt else None)


def test_holen_ohne_zuordnung_bietet_terminliste_an(qtbot, termin, web, meldungen, sicherungen, berichte, tresor, monkeypatch):
    conn, pfad = termin
    _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    web.termine = [
        {"schema_name": "termin_1", "verein": "Anderer", "ort": "X", "datum": "2026-01-01", "anzahl_teilnehmer": 4},
        {"schema_name": "termin_2", "verein": "Mein Verein", "ort": "Y", "datum": "2026-12-12", "anzahl_teilnehmer": 7},
    ]
    from db import set_veranstaltung
    set_veranstaltung(conn, verein="Mein Verein", datum="2026-12-12")
    web.ergebnisse = [_web_eintrag(conn, {"suche_flaechensuche": 50, "anzeige_flaechensuche": 30})]
    angebot = {}

    def getitem(parent, titel, text, items, current, editable):
        angebot.update(items=items, current=current)
        return items[1], True

    monkeypatch.setattr(desktop_web.QInputDialog, "getItem", getitem)
    tab = _tab(qtbot, termin)

    assert desktop_web.ergebnisse_aus_web_holen(tab) is True

    assert angebot["current"] == 1 and "Nr. 2 im Web" in angebot["items"][1]  # passender Termin vorgewählt
    assert web.geholt == ["termin_2"]
    assert len(web.anmeldungen) == 2 and web.anmeldungen[0] == web.anmeldungen[1]  # ein Passwort, zwei Anfragen
    assert desktop_web.zuordnung_lesen(ADRESSE, pfad) == "termin_2"


def test_nicht_lesbare_termine_sind_nicht_waehlbar(qtbot, termin, web, meldungen, sicherungen, tresor, monkeypatch):
    """Auch ohne Verein und Datum in der Datei ist keiner vorgewählt; ohne die Angabe (älterer Server) gilt er als lesbar."""
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    kaputt = {"schema_name": "termin_9", "verein": None, "ort": None, "datum": None, "anzahl_teilnehmer": 0, "lesbar": False}
    web.termine = [
        {"schema_name": "termin_1", "verein": "Anderer", "ort": "X", "datum": "2026-01-01", "anzahl_teilnehmer": 4},
        kaputt,
        {"schema_name": "termin_2", "verein": "Verein B", "ort": "Y", "datum": "2026-12-12", "anzahl_teilnehmer": 7, "lesbar": True},
    ]
    angebot = {}

    def getitem(parent, titel, text, items, current, editable):
        angebot.update(text=text, items=items, current=current)
        return items[1], True

    monkeypatch.setattr(desktop_web.QInputDialog, "getItem", getitem)
    tab = _tab(qtbot, termin)
    assert desktop_web._termin_waehlen(tab, web.termine)["schema_name"] == "termin_2"
    assert len(angebot["items"]) == 2 and not any("termin_9" in name for name in angebot["items"])
    assert angebot["current"] == 0
    assert "nicht lesbar" in angebot["text"] and "Nr. 9 im Web" in angebot["text"]

    angebot.clear()
    web.termine = [kaputt]
    assert desktop_web.ergebnisse_aus_web_holen(tab) is False
    assert not angebot and web.geholt == []
    assert "Nr. 9 im Web" in meldungen.warning[-1][1]


def test_holen_abbruch_bei_der_terminwahl(qtbot, termin, web, meldungen, sicherungen, tresor, monkeypatch):
    _teilnehmer_anlegen(termin[0], startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    web.termine = [{"schema_name": "termin_1", "verein": "V", "ort": "O", "datum": "d", "anzahl_teilnehmer": 1}]
    monkeypatch.setattr(desktop_web.QInputDialog, "getItem", lambda *a: ("", False))
    assert desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin)) is False
    assert web.geholt == [] and sicherungen.aufrufe == []


def test_holen_nicht_bestaetigt_aendert_nichts(qtbot, termin, web, meldungen, sicherungen, tresor):
    conn, pfad = termin
    teilnehmer_id = _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    web.ergebnisse = [_web_eintrag(conn, {"suche_flaechensuche": 50, "anzeige_flaechensuche": 30})]
    meldungen.antworten.append(False)
    assert desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin)) is False
    assert sicherungen.aufrufe == []
    assert (get_ergebnis(conn, teilnehmer_id) or {}).get("suche_flaechensuche") is None


@pytest.mark.parametrize("fortfahren", [False, True])
def test_holen_misslungene_sicherung_wird_nachgefragt(qtbot, termin, web, meldungen, sicherungen, berichte, tresor, fortfahren):
    conn, pfad = termin
    teilnehmer_id = _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    web.ergebnisse = [_web_eintrag(conn, {"suche_flaechensuche": 50, "anzeige_flaechensuche": 30})]
    sicherungen.ergebnis["pfad"] = None
    meldungen.antworten.extend([True, fortfahren])  # 1. Übernehmen?  2. Ohne Kopie fortfahren?
    ergebnis = desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin))
    assert ergebnis is fortfahren
    assert "Sicherung nicht möglich" in meldungen.fragen[1][0]
    wert = (get_ergebnis(conn, teilnehmer_id) or {}).get("suche_flaechensuche")
    assert wert == (50 if fortfahren else None)


def test_holen_unbekannter_termin_loescht_die_zuordnung(qtbot, termin, web, meldungen, sicherungen, tresor):
    conn, pfad = termin
    _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_gone")
    web.ergebnisse_fehler = web_sync.ServerFehler("unbekannt", 404)
    assert desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin)) is False
    assert desktop_web.zuordnung_lesen(ADRESSE, pfad) is None
    assert "nicht mehr" in meldungen.information[-1][1]


def test_holen_fehler_der_liste_wird_gemeldet(qtbot, termin, web, meldungen, sicherungen, tresor):
    conn, pfad = termin
    _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    web.ergebnisse = "kein Listenformat"
    assert desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin)) is False
    assert "unerwartetes Format" in meldungen.warning[-1][1]


def test_holen_ungespeicherte_eingaben_werden_geklaert(qtbot, termin, web, meldungen, sicherungen, tresor, monkeypatch):
    conn, pfad = termin
    _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    fragen = []

    class _Fenster:
        def _ungespeicherte_ergebnisse_klaeren(self, frage, **womit):
            fragen.append(womit)
            return False

    tab = _tab(qtbot, termin)
    monkeypatch.setattr(tab, "window", lambda: _Fenster())
    assert desktop_web.ergebnisse_aus_web_holen(tab) is False
    desktop_web.termin_veroeffentlichen(tab)
    assert fragen == [{"ohne_speichern": "holt die Ergebnisse der Richter,"}, {"vorgang": VEROEFFENTLICHEN}] and web.erzeugt == []


def test_401_nach_erfolgreicher_anmeldung_loescht_das_passwort_nicht(qtbot, termin, web, meldungen, sicherungen, tresor):
    conn, pfad = termin
    _teilnehmer_anlegen(conn, startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "richtig"
    desktop_web.zuordnung_speichern(ADRESSE, pfad, "termin_9")
    web.ergebnisse_fehler = web_sync.AnmeldeFehler("Token abgelaufen", 401)
    assert desktop_web.ergebnisse_aus_web_holen(_tab(qtbot, termin)) is False
    assert tresor[ADRESSE] == "richtig" and "Token abgelaufen" in meldungen.warning[-1][1]


def test_falscher_servertermin_wird_nicht_gemerkt(qtbot, termin, web, meldungen, sicherungen, berichte, tresor, monkeypatch):
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Muster", startnummer=1)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    from db import set_veranstaltung
    set_veranstaltung(conn, verein="V", datum="d")
    web.termine = [{"schema_name": "termin_1", "verein": "V", "ort": "O", "datum": "d", "anzahl_teilnehmer": 1}]
    web.ergebnisse = [dict(list_teilnehmer(conn)[0], nachname="Ganz anders", vorname="Ina", ergebnis={"suche_flaechensuche": 50, "anzeige_flaechensuche": 30})]
    monkeypatch.setattr(desktop_web.QInputDialog, "getItem", lambda parent, t, x, items, c, e: (items[0], True))
    tab = _tab(qtbot, termin)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    # der Web-Termin wird im Bestätigungstext genannt - mit Namen, ohne interne Kennung (E3)
    assert "„V, O, d“" in meldungen.fragen[0][1] and "termin_1" not in meldungen.fragen[0][1]
    assert desktop_web.zuordnung_lesen(ADRESSE, pfad) is None
    assert "nicht gemerkt" in tab.status_label.text()


def test_gehaltenes_enter_bricht_das_warten_nicht_ab(qtbot):
    """Das Enter, das den Vorgang gestartet hat, ist im Wartefenster oft noch gedrückt."""
    import threading

    weiter = threading.Event()
    fokus = []

    def gehalten():
        dialog = QApplication.activeModalWidget()
        knopf = dialog.findChild(QPushButton)
        knopf.setFocus()
        fokus.append(dialog.focusWidget() is knopf)
        for _ in range(3):
            QApplication.sendEvent(knopf, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier, "\r", True))
        QApplication.sendEvent(knopf, QKeyEvent(QEvent.KeyRelease, Qt.Key_Return, Qt.NoModifier, "\r"))
        weiter.set()

    QTimer.singleShot(50, gehalten)
    assert desktop_web.im_hintergrund(None, "Warte", lambda: weiter.wait(10)) == (True, None)
    assert fokus == [True]


def test_hochladen_ist_nicht_abbrechbar(qtbot):
    from PySide6.QtWidgets import QPushButton

    dialoge = []
    ursprung = desktop_web._WarteDialog.exec

    def exec_(dialog):
        dialoge.append(dialog)
        dialog.reject()  # Esc/X: wird ignoriert, das Fenster bleibt bis zur Antwort
        assert dialog.abbrechbar is False
        return ursprung(dialog)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(desktop_web._WarteDialog, "exec", exec_)
        assert desktop_web.im_hintergrund(None, "Warte", lambda: 5, abbrechbar=False) == (5, None)
    assert dialoge[0].findChildren(QPushButton) == []


def test_rueckfrage_ungespeichert_nennt_den_richtigen_vorgang(qtbot, termin, monkeypatch):
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    monkeypatch.setattr(fenster.ergebnis_tab, "hat_ungespeicherte_aenderungen", lambda: True)
    texte = rueckfragen_sammeln(monkeypatch, QMessageBox.Cancel)
    assert fenster._ungespeicherte_ergebnisse_klaeren("Trotzdem", ohne_speichern="holt die Web-Ergebnisse,") is False
    assert "„Verwerfen“ holt die Web-Ergebnisse," in texte[0] and "wechselt" not in texte[0]
    assert fenster._ungespeicherte_ergebnisse_klaeren("Trotzdem") is False
    assert "„Verwerfen“ wechselt ohne Speichern" in texte[1]  # Terminwechsel unverändert


_OHNE = "Ohne diese Änderungen veröffentlichen"


@pytest.mark.parametrize("knopf, weiter, gespeichert", [("Speichern", True, 50), (_OHNE, True, None),
                                                        ("Abbrechen", False, None), (None, False, None)])
def test_rueckfrage_vor_dem_veroeffentlichen(qtbot, termin, monkeypatch, knopf, weiter, gespeichert):
    """Marco 24.12.2026: Ohne Speichern geht nichts verloren, die Eingaben bleiben in der Tabelle."""
    conn, pfad = termin
    tid = _teilnehmer_anlegen(conn, startnummer=1, disziplin="Flächensuche")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.ergebnis_tab
    tab.punkte_eintragen(0, "Flächensuche", 50, 30)
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    gefragt = _konflikt_box_ersetzen(monkeypatch, knopf)
    assert desktop_web._vorbedingungen(fenster.web_ansicht, vorgang=VEROEFFENTLICHEN) is weiter
    (titel, text, knoepfe, vorgabe), = gefragt
    assert titel == "Ungespeicherte Ergebnisse" and knoepfe == ["Abbrechen", _OHNE, "Speichern"]
    assert vorgabe == "Speichern" and fragen == []
    assert f"„{_OHNE}“ lädt nur den gespeicherten Stand hoch" in text
    assert "bleiben ungespeichert in der Tabelle stehen und werden nicht mit veröffentlicht" in text
    assert "verloren" not in text and "Verwerfen" not in text
    assert get_ergebnis(conn, tid)["suche_flaechensuche"] == gespeichert
    assert tab.punkte(0, "Flächensuche") == ("50", "30")
    assert tab.hat_ungespeicherte_aenderungen() == (gespeichert is None)


@pytest.mark.parametrize("taste, antwort", [(Qt.Key_Escape, "abbrechen"), (Qt.Key_Return, "speichern")])
def test_rueckfrage_vor_dem_veroeffentlichen_mit_der_tastatur(qtbot, termin, taste, antwort):
    """Esc darf nie veröffentlichen."""
    fenster = HauptFenster(*termin)
    qtbot.addWidget(fenster)
    QTimer.singleShot(0, lambda: qtbot.keyClick(QApplication.activeModalWidget(), taste))
    assert fenster._rueckfrage_vor_vorgang(VEROEFFENTLICHEN) == antwort


def test_veroeffentlichen_mit_nicht_speicherbarem_rest(qtbot, termin, monkeypatch):
    conn, pfad = termin
    _teilnehmer_anlegen(conn, startnummer=1, disziplin="Flächensuche")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.ergebnis_tab.punkte_eintragen(0, "Flächensuche", "50", "")
    meldungen_sammeln(monkeypatch, "warning")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes)
    _konflikt_box_ersetzen(monkeypatch, "Speichern")
    assert fenster._ungespeicherte_ergebnisse_klaeren("Trotzdem fortfahren", vorgang=VEROEFFENTLICHEN)
    assert fragen == ["Nicht alle Ergebnisse konnten gespeichert werden (siehe vorherige Meldung).\n\n"
                      f"{_OHNE}? Sie bleiben ungespeichert in der Tabelle stehen."]


# --- Bericht -------------------------------------------------------------------------------------

def test_bericht_text_nennt_alle_gruppen():
    from db import ImportBericht

    bericht = ImportBericht(
        aktualisiert=3, ohne_startnummer_uebersprungen=[], nicht_gefunden=[], nicht_zugeordnet=["Ohne, Nummer: Trümmerfeld 47/36", "Nr. 99 X"],
        ersetzt=["Nr. 4 Muster, Anna – Trümmerfeld: 40/20 → 47/36"], neu_eingetragen=["Nr. 5 Neu"], ohne_nummer_zugeordnet=2,
        fehler=["Fehler, Name"], im_web_leer=["Nr. 1 X – Trümmerfeld: leer"], skizzen_verworfen=["Nr. 3 Y – Behältnisstrecke"],
        nur_hier=["Nr. 7 Z – Disqualifikation: ja"], unveraendert=1, notizen_uebernommen=1)
    kopf, ansehen, einzelheiten = desktop_web.bericht_text(bericht, _stand(3, 0, 4))
    assert kopf == "Für 3 Teilnehmer Ergebnisse übernommen. Von 7 Starts sind 3 fertig und 4 offen."
    assert ansehen == "Bitte ansehen: 5 Stellen"
    # Was zu prüfen ist, zuerst; dann Ersetztes vor neu Eingetragenem (H2)
    stellen = [einzelheiten.index(s) for s in (
        "Nr. 99", "Fehler, Name", "Nr. 3 Y", "Nr. 7 Z", "40/20 → 47/36", "Nr. 5 Neu", "Nr. 1 X",
        "Die Ergebnisse von 1 Teilnehmer hat das Holen nicht verändert.",
        "2 Starts ohne Startnummer über Name, Hund und Prüfung zugeordnet.", "Die Ergebnisse stehen jetzt", "als Notiz-Symbol")]
    assert stellen == sorted(stellen)
    assert "(n)" not in einzelheiten and "(en)" not in einzelheiten


def _stand(fertig, teilweise, offen):
    from db import Bewertungsstand
    halb = {"startnummer": 4, "nachname": "Halb", "vorname": "Hanna"}
    return Bewertungsstand([{}] * fertig, [(halb, [("Trümmerfeld", "Anzeige")])] * teilweise,
                           [{"startnummer": 10 + n, "nachname": "Offen", "vorname": f"Olli {n}"} for n in range(offen)])


def test_bericht_nennt_was_noch_fehlt_und_laesst_sich_kopieren(qtbot):
    from db import ImportBericht
    dialog = desktop_web.WebBerichtDialog(None, ImportBericht(1, [], [], unveraendert=12), stand=_stand(1, 1, 10))
    qtbot.addWidget(dialog)
    text = dialog.text_feld.toPlainText()
    assert "Zum Teil eingetragen, es fehlt noch:\n  • Nr. 4 Halb, Hanna – Trümmerfeld: Anzeige" in text
    assert "Die Ergebnisse von 12 Teilnehmern hat das Holen nicht verändert." in text and "„Letzter Bericht vom Holen…“" in text
    assert "Letzter Bericht" not in desktop_web.bericht_text(ImportBericht(0, [], [], unveraendert=12))[2]  # wird nicht aufgehoben
    dialog.kopieren_btn.click()
    from PySide6.QtWidgets import QApplication
    kopiert = QApplication.clipboard().text()
    assert dialog.kopf.text() in kopiert and text in kopiert and dialog.kopieren_btn.text() == "Kopiert"


def test_letzter_bericht_unter_ergebnisse_eintragen(veroeffentlicht, termin, server, berichte, meldungen):
    """UX-Test 27.12.2026: Nach dem Schließen war der Bericht weg."""
    from desktop_ergebnis import ErgebnisTab
    tab, conn = veroeffentlicht, termin[0]
    ergebnisse = ErgebnisTab(conn)
    ergebnisse._web_bericht_aktion_auffrischen()
    assert not ergebnisse.web_bericht_aktion.isEnabled()
    desktop_web.letzten_bericht_zeigen(tab, conn)
    assert "noch keinen Bericht" in meldungen.information[-1][1]
    desktop_web.ergebnisse_aus_web_holen(tab)
    erster = berichte[-1].text_feld.toPlainText()
    ergebnisse._web_bericht_aktion_auffrischen()
    assert ergebnisse.web_bericht_aktion.isEnabled()
    # Nichts Neues verdrängt ihn nicht und zählt als geholt: Das Stoppen der Web-Version bietet danach kein Holen mehr an.
    assert desktop_web.ergebnisse_aus_web_holen(tab)
    ergebnisse.web_bericht_aktion.trigger()
    ergebnisse.deleteLater()
    assert len(berichte) == 3 and berichte[-1].text_feld.toPlainText().split("\n")[:2] == erster.split("\n")[:2]
    assert berichte[-1].windowTitle() == "Letzter Bericht vom Holen" and berichte[-1].kopf.text().startswith("Bericht vom ")


def test_nichts_neues_wird_ohne_rueckfrage_gesagt(veroeffentlicht, termin, server, meldungen, berichte, sicherungen):
    """UX-Test 27.12.2026: Das Programm fragte, obwohl nichts zu holen war."""
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)
    meldungen.fragen.clear()
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert meldungen.fragen == [] and berichte[-1].kopf.text().startswith("Im Web steht nichts Neues.")
    # Der Richter berichtigt: Beide Werte stehen schon in der Frage, „Holen“ ist wie sonst vorgewählt (UX-Nachprobe 28.12.2026).
    server.eintragen("termin_1", "Alpha", 47, 36)
    meldungen.antworten = [False]
    assert desktop_web.ergebnisse_aus_web_holen(tab) is False
    assert meldungen.vorgaben[-1] == (desktop_web._HOLEN, "ja") and _werte(conn, "Alpha") == (40, 20)
    assert "(bisher → neu):\n- Nr. 1 Alpha" in meldungen.fragen[-1][1] and "Trümmerfeld: 40/20 → 47/36" in meldungen.fragen[-1][1]
    assert "Für 1 Teilnehmer steht dort etwas Neues." in meldungen.fragen[-1][1] and "Haben beide" not in meldungen.fragen[-1][1]


_PC, _VIELLEICHT = "Diese Werte hast du am PC geändert, das Web ersetzt sie", "Diese Werte hast du vielleicht am PC geändert, das Web ersetzt sie"


@pytest.mark.parametrize("ablauf", ["holen", "ersetzen"])
@pytest.mark.parametrize("fall, kopf, zeile", [
    ("web", "", "40/20 → 47/36"), ("beide", _PC, "45/30 → 47/36"), ("geleert", _PC, "leer → 47/36"), ("unbekannt", _VIELLEICHT, "40/20 → 47/36")])
def test_eigene_aenderung_geht_beim_holen_verloren(veroeffentlicht, termin, server, meldungen, wahlen, berichte, ablauf, fall, kopf, zeile):
    """Dann bricht Enter ab, und der Text sagt es. „Holen“ und „Abbrechen“ stehen immer am selben Platz."""
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)
    server.eintragen("termin_1", "Alpha", 47, 36)
    server.eintragen("termin_1", "Beta", 9, 9)
    if fall == "beide":
        _eintragen(conn, "Alpha", 45, 30)
    elif fall == "geleert":
        _eintragen(conn, "Alpha", None, None)
    elif fall == "unbekannt":
        conn.execute("DELETE FROM web_basis")
        conn.commit()
    vorher = _werte(conn, "Alpha")
    meldungen.antworten, wahlen.antworten = [False], ["ersetzen"] if ablauf == "ersetzen" else []
    meldungen.vorgaben.clear()
    (desktop_web.ergebnisse_aus_web_holen if ablauf == "holen" else desktop_web.termin_veroeffentlichen)(tab)
    text = meldungen.fragen[-1][1]
    assert meldungen.vorgaben[-1] == (desktop_web._HOLEN, "abbrechen" if kopf else "ja") and _werte(conn, "Alpha") == vorher
    assert f"{kopf or 'Diese Werte in deiner Datei ändern sich'} (bisher → neu):\n- Nr. 1 Alpha" in text and f"Trümmerfeld: {zeile}" in text
    assert ("trag ihn nach dem Holen noch einmal ein" in text) == bool(kopf)
    assert sum(k in text for k in (_PC, _VIELLEICHT)) == bool(kopf)


def test_eigene_aenderungen_stehen_beim_holen_zuerst(veroeffentlicht, termin, server, meldungen, berichte):
    tab, conn = veroeffentlicht, termin[0]
    server.eintragen("termin_1", "Beta", 5, 5)
    desktop_web.ergebnisse_aus_web_holen(tab)
    server.eintragen("termin_1", "Alpha", 47, 36)
    server.eintragen("termin_1", "Beta", 9, 9)
    _eintragen(conn, "Beta", 6, 6)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    text = meldungen.fragen[-1][1]
    assert text.index(_PC) < text.index("6/6 → 9/9") < text.index("Außerdem ändern sich diese Werte") < text.index("40/20 → 47/36")
    _eintragen(conn, "Beta", 6, 6)  # wie es im Fenster steht: noch einmal eingetragen, bleibt er
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _werte(conn, "Beta") == (6, 6)


@pytest.mark.parametrize("enter_auf", ["vorgabe", "text"])
@pytest.mark.parametrize("weiter", [True, False])
def test_holen_ist_dunkel_und_enter_nimmt_die_vorgabe(qtbot, monkeypatch, weiter, enter_auf):
    gezeigt = []

    def exec_(meldung):
        qtbot.addWidget(meldung)
        meldung.show()
        qtbot.waitExposed(meldung)
        holen, abbrechen = meldung.knopf("ja"), meldung.knopf("abbrechen")
        assert holen.x() < abbrechen.x() and meldung.focusWidget() is (holen if weiter else abbrechen)
        dunkel = [k.isDefault() or k.objectName() == "primaerButton" for k in (holen, abbrechen)]
        assert dunkel == [True, False]
        if enter_auf == "text":
            meldung.textfeld.setFocus()
        qtbot.keyClick(meldung.focusWidget(), Qt.Key_Return)
        gezeigt.append(meldung.isVisible())
        return 1

    monkeypatch.setattr(desktop_web.RollMeldung, "exec", exec_)
    assert desktop_web._soll(None, "Titel", "Text", "Holen", weiter=weiter, hauptknopf="ja") is weiter
    assert gezeigt == [enter_auf == "text" and not weiter]  # aus dem Text heraus löst Enter dann nichts aus


@pytest.mark.parametrize("antwort", [True, False])
def test_nichts_neues_aber_die_datei_aendert_sich_vor_der_uebernahme(
        veroeffentlicht, termin, server, meldungen, berichte, monkeypatch, antwort):
    """Der Vergleich gilt nur für den Stand, für den er gerechnet wurde: Ändert er sich, wird doch gefragt."""
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)
    meldungen.fragen.clear()
    vorher = sqlite3.connect(":memory:")
    conn.backup(vorher)
    _eintragen(conn, "Alpha", 1, 2)
    conn.execute("DELETE FROM web_basis")
    conn.commit()
    jetzt = sqlite3.connect(":memory:")
    conn.backup(jetzt)
    vorher.backup(conn)

    def sichern(*_a, **_k):
        jetzt.backup(conn)
        return "kopie"

    monkeypatch.setattr(desktop_web, "auto_sicherung_erstellen", sichern)
    meldungen.antworten = [antwort]
    assert desktop_web.ergebnisse_aus_web_holen(tab) is antwort
    assert len(meldungen.fragen) == 1 and _werte(conn, "Alpha") == ((40, 20) if antwort else (1, 2))


@pytest.fixture
def nur_enter(monkeypatch, veroeffentlicht):
    """Jede Rückfrage bekommt ihre Vorgabe. `vor(titel, wievielte)` läuft bei offenem Fenster."""
    zustand = SimpleNamespace(gezeigt=[], vor=lambda titel, nummer: None)

    def exec_(meldung):
        zustand.gezeigt.append((meldung.windowTitle(), meldung.text(), meldung.vorgabe))
        zustand.vor(meldung.windowTitle(), sum(t == meldung.windowTitle() for t, _x, _v in zustand.gezeigt))
        meldung.gewaehlt = zustand.statt.get((meldung.windowTitle(), sum(t == meldung.windowTitle() for t, _x, _v in zustand.gezeigt)),
                                             meldung.vorgabe)
        return 1

    zustand.statt = {}  # (Titel, wievielte): Antwort statt der Vorgabe
    monkeypatch.setattr(desktop_web.RollMeldung, "exec", exec_)
    return zustand


@pytest.mark.parametrize("wann", ["rueckfrage", "kopie"])
@pytest.mark.parametrize("ablauf", ["holen", "ersetzen"])
def test_datei_aendert_sich_nach_der_rueckfrage(veroeffentlicht, termin, server, nur_enter, sicherungen, berichte, monkeypatch, wann, ablauf):
    """Bestätigt war „Holen“ für einen leeren Wert. Speichert ein zweites Fenster dort etwas, wird noch einmal gefragt."""
    tab, conn = veroeffentlicht, termin[0]
    tat = desktop_web.ergebnisse_aus_web_holen if ablauf == "holen" else desktop_web.termin_veroeffentlichen
    sichern = desktop_web.auto_sicherung_erstellen
    if wann == "rueckfrage":
        nur_enter.vor = lambda titel, n: _eintragen(conn, "Alpha", 11, 11) if (titel, n) == (desktop_web._HOLEN, 1) else None
    else:
        monkeypatch.setattr(desktop_web, "auto_sicherung_erstellen", lambda *a, **k: (sichern(*a, **k), _eintragen(conn, "Alpha", 11, 11))[0])
    nur_enter.statt[desktop_web._HOLEN, 2] = "abbrechen"
    tat(tab)
    fragen = [(text, vorgabe) for titel, text, vorgabe in nur_enter.gezeigt if titel == desktop_web._HOLEN]
    assert [v for _t, v in fragen] == ["ja", "abbrechen"] and "11/11 → 40/20" in fragen[1][0] and _werte(conn, "Alpha") == (11, 11)
    assert fragen[1][0].startswith("Die Termin-Datei hat sich inzwischen geändert.") and "Haben beide geändert" in fragen[1][0]
    assert list(server.termine) == ["termin_1"] and server.geloescht == [] and berichte == [] and len(sicherungen.aufrufe) == 1
    # Mit „Holen“ gilt der Wert der Richter, und die neue Kopie enthält den ersetzten.
    monkeypatch.setattr(desktop_web, "auto_sicherung_erstellen", sichern)
    nur_enter.vor = lambda titel, n: None
    monkeypatch.setattr(desktop_web.RollMeldung, "exec", lambda m: setattr(m, "gewaehlt", "ja") or 1)
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _werte(conn, "Alpha") == (40, 20) and "11/11" in berichte[-1].text_feld.toPlainText()


def test_datei_aendert_sich_immer_wieder(veroeffentlicht, termin, meldungen, sicherungen, berichte, monkeypatch):
    """Nach dem dritten Mal hört das Programm auf zu fragen. Übernommen ist dann nichts."""
    tab, conn = veroeffentlicht, termin[0]
    meldungen.fragen.clear()
    zahl = iter(range(1, 50))
    sichern = desktop_web.auto_sicherung_erstellen

    def stoeren(*a, **k):
        _eintragen(conn, "Alpha", next(zahl), 1)
        return sichern(*a, **k)

    monkeypatch.setattr(desktop_web, "auto_sicherung_erstellen", stoeren)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is False
    assert len(meldungen.fragen) == 3 and "ändert sich gerade laufend" in meldungen.warning[-1][1]
    assert _werte(conn, "Alpha") == (3, 1) and berichte == []


@pytest.mark.parametrize("ablauf", ["holen", "ersetzen"])
@pytest.mark.parametrize("lage", ["nur_im_web", "beide", "dq_weg", "punkte_weg", "ohne_vergleich", "am_pc_geloescht"])
def test_holen_sagt_vorher_was_sich_aendert(veroeffentlicht, termin, server, nur_enter, berichte, lage, ablauf):
    """„Holen“ ist vorgewählt, außer es ginge vielleicht eine eigene Änderung verloren. Ersetzt es in der Datei etwas oder fragt es danach,
    steht das schon in der Frage, und nach „Abbrechen“ ist nichts geändert (UX-Nachprobe 28.12.2026)."""
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)  # Alpha steht jetzt in der Datei
    beta = next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Beta")
    if lage == "dq_weg":
        server.eintragen("termin_1", "Beta", disqualifiziert=1)
        desktop_web.ergebnisse_aus_web_holen(tab)
        assert get_ergebnis(conn, beta)["disqualifiziert"]
        server.eintragen("termin_1", "Beta", disqualifiziert=0)
    else:
        server.eintragen("termin_1", "Alpha", *((None, None) if lage == "punkte_weg" else (50, 30)))
    if lage == "beide":
        _eintragen(conn, "Alpha", 41, 21)
    if lage == "am_pc_geloescht":
        _eintragen(conn, "Alpha", None, None)
    if lage == "ohne_vergleich":
        conn.execute("DELETE FROM web_basis")
        conn.commit()
    vorher, nur_enter.gezeigt[:] = [get_ergebnis(conn, t["id"]) for t in list_teilnehmer(conn)], []
    nur_enter.statt[desktop_web._HOLEN, 1] = "abbrechen"
    (desktop_web.ergebnisse_aus_web_holen if ablauf == "holen" else desktop_web.termin_veroeffentlichen)(tab)
    # Ohne Vergleich steht nicht fest, dass der Web-Termin aus dieser Datei kam: Vor dem Ersetzen hält schon das Fenster davor an.
    halt = "Schon veröffentlicht" if (lage, ablauf) == ("ohne_vergleich", "ersetzen") else desktop_web._HOLEN
    titel, text, vorgabe = nur_enter.gezeigt[-1]
    assert (titel, vorgabe) == (halt, "ja" if lage in ("nur_im_web", "dq_weg", "punkte_weg") else "abbrechen")
    if halt == desktop_web._HOLEN:
        assert {"nur_im_web": "40/20 → 50/30", "beide": "41/21 → 50/30", "ohne_vergleich": "40/20 → 50/30",
                "am_pc_geloescht": "Trümmerfeld: leer → 50/30", "dq_weg": "Nr. 2 Beta"}.get(
            lage, "Bei manchen Werten fragt dich das Programm gleich") in text
    assert [get_ergebnis(conn, t["id"]) for t in list_teilnehmer(conn)] == vorher
    assert list(server.termine) == ["termin_1"] and server.geloescht == []


def test_neue_loeschung_ist_nicht_nichts_neues(veroeffentlicht, termin, server, meldungen, berichte):
    """Ein Richter löscht, hier steht inzwischen etwas anderes: Das bleibt, aber neu ist es trotzdem."""
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)
    _eintragen(conn, "Alpha", 41, 21)
    server.eintragen("termin_1", "Alpha", None, None)
    meldungen.fragen.clear()
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert "Bei 1 Teilnehmer wurden dort Punkte gelöscht. Hier steht inzwischen etwas anderes, es bleibt." in meldungen.fragen[0][1]
    assert meldungen.vorgaben[-1][1] == "ja" and berichte[-1].kopf.text().startswith("Nichts übernommen.")
    assert "im Web gelöscht, hier steht inzwischen 41/21, bleibt" in berichte[-1].text_feld.toPlainText()
    assert _werte(conn, "Alpha") == (41, 21)
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert len(meldungen.fragen) == 1 and berichte[-1].kopf.text().startswith("Im Web steht nichts Neues.")


def test_nur_der_verglichene_stand_wird_uebernommen(veroeffentlicht, termin, server, meldungen, berichte, monkeypatch):
    """Trägt ein Richter zwischen Vergleich und Übernahme ein, kommt das beim nächsten Holen."""
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)
    echt = desktop_web.auto_sicherung_erstellen

    def sichern(*a, **k):
        if _werte(conn, "Alpha") == (40, 20):
            server.eintragen("termin_1", "Alpha", 47, 36)
        return echt(*a, **k)

    monkeypatch.setattr(desktop_web, "auto_sicherung_erstellen", sichern)
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _werte(conn, "Alpha") == (40, 20)
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _werte(conn, "Alpha") == (47, 36)


def test_bericht_kopf_hat_hoechstens_zwei_kurze_zeilen():
    """Marco 26.12.2026: Einzahl und Mehrzahl richtig, alles Weitere nur in der Liste."""
    from db import ImportBericht

    def kopf(aktualisiert, stand=None, **felder):
        return desktop_web.bericht_text(ImportBericht(aktualisiert, [], [], **felder), stand and _stand(*stand))[:2]

    assert kopf(1, (0, 0, 1)) == ("Für 1 Teilnehmer Ergebnisse übernommen. Von 1 Start ist 1 offen (Nr. 10 Offen, Olli 0).", "")
    assert kopf(6, (6, 0, 0)) == ("Für 6 Teilnehmer Ergebnisse übernommen. Alle Ergebnisse sind da.", "")
    # Fehlt zu einem Eintrag aus dem Web der Teilnehmer, wäre „Alle Ergebnisse sind da“ gleich darunter widerlegt.
    for liste in ("nicht_zugeordnet", "nicht_zugeordnet_leer"):
        assert "In deiner Datei hat jeder Start ein Ergebnis." in kopf(6, (6, 0, 0), **{liste: ["Nr. 7 Weg, Willi: Trümmerfeld 40/20 – fehlt"]})[0]
    assert kopf(0, (9, 0, 3), unveraendert=12) == ("Im Web steht nichts Neues. Von 12 Starts sind 9 fertig und 3 offen.", "")
    assert kopf(2, (1, 1, 10)) == ("Für 2 Teilnehmer Ergebnisse übernommen. Von 12 Starts sind 1 fertig, 1 zum Teil eingetragen "
                                   "(Halb, Hanna: 1 Feld fehlt) und 10 offen.", "")
    assert kopf(2, (0, 3, 0))[0].endswith("Von 3 Starts sind 3 zum Teil eingetragen.")
    assert kopf(0, widersprueche=["x"]) == ("Nichts übernommen.", "Bitte ansehen: 1 Stelle")
    # Nur zur Kenntnis: kein Grund zum Nachsehen
    assert kopf(2, bleibt=["a"], ersetzt=["b"], berichtigt=["c"], im_web_geloescht=["d"], im_web_leer=["e"])[1] == ""


@pytest.mark.parametrize("offen, letzte", [(0, None), (1, "Nr. 10 Offen, Olli 0"), (8, "Nr. 17 Offen, Olli 7"), (9, "und 1 weiterer"), (13, "und 5 weitere")])
def test_bericht_nennt_ganz_offene_starts(offen, letzte):
    """UX-Nachprobe 28.12.2026, N6: „1 offen. Und wer ist das?“"""
    from db import ImportBericht
    kopf, _ansehen, text = desktop_web.bericht_text(ImportBericht(1, [], []), _stand(1, 0, offen))
    assert ("(Nr. 10 Offen, Olli 0" in kopf) == (0 < offen <= 2)
    if not offen:
        assert "offen" not in text
        return
    zeilen = text.split("Noch ganz offen:\n")[1].split("\n\n")[0].split("\n")
    assert zeilen[0] == "  • Nr. 10 Offen, Olli 0" and zeilen[-1] == f"  • {letzte}" and len(zeilen) == min(offen, 9)


@pytest.mark.parametrize("fall", ["eine", "mehrere", "schon_im_web", "lesefehler", "unbestaetigt", "veroeffentlicht", "erneut", "ohne_vergabe"])
def test_abgebrochen_nennt_schon_vergebene_nummern(qtbot, termin, server, meldungen, wahlen, berichte, monkeypatch, fall):
    """UX-Nachprobe 28.12.2026, N3: Nach „Nächste freie Nummern nehmen“ und „Abbrechen“ bleiben die Nummern vergeben; die Ansicht sagt es."""
    from db import set_veranstaltung
    conn, _pfad = termin
    set_veranstaltung(conn, verein="Musterverein", ort="Musterstadt", datum="2027-05-08",
                      startnummer_bereiche="ED1-Flächensuche=101-120,ED1-Trümmerfeld=141-160")
    tab = _tab(qtbot, termin)
    if fall in ("schon_im_web", "erneut"):
        _teilnehmer_anlegen(conn, nachname="Mit", startnummer=120)
        desktop_web.termin_veroeffentlichen(tab)
    if fall != "ohne_vergabe":
        _teilnehmer_anlegen(conn, nachname="Ohne", startnummer=None)
    if fall == "mehrere":
        _teilnehmer_anlegen(conn, nachname="Auchohne", startnummer=None, disziplin="Trümmerfeld")
    tab.status_label.setText("vorher")
    if fall == "lesefehler":
        monkeypatch.setattr(desktop_web, "_termine_laden", lambda *_a: (_ for _ in ()).throw(sqlite3.OperationalError("locked")))
    elif fall == "unbestaetigt":
        echt = desktop_web.upload_vormerken
        for _alt in range(5):  # beim nächsten Vormerken fällt die älteste weg, die Anzahl bleibt also gleich
            echt(conn, [])

        def verloren(*_a, **_k):
            echt(conn, [])
        monkeypatch.setattr(desktop_web, "_termine_laden", verloren)
    wahlen.antworten = {"ohne_vergabe": [], "schon_im_web": ["freie", "abbrechen"], "erneut": ["freie", "ersetzen"]}.get(fall, ["freie"])
    meldungen.antworten = [fall in ("veroeffentlicht", "erneut")]
    desktop_web.termin_veroeffentlichen(tab)
    text = tab.status_label.text()
    zurueck = "zurück geht es unter „Teilnehmer“ mit „Rückgängig“."
    assert text == {
        "mehrere": f"Nicht veröffentlicht. Die Startnummern 101 und 141 sind vergeben, {zurueck}", "ohne_vergabe": "vorher",
        "unbestaetigt": f"Die Startnummer 101 ist vergeben, {zurueck}", "veroeffentlicht": "Für die Richter veröffentlicht.",
        "erneut": "Termin im Web ersetzt."}.get(
        fall, f"Nicht veröffentlicht. Die Startnummer 101 ist vergeben, {zurueck}")


@pytest.mark.parametrize("ende", ["abgebrochen", "wieder_unbestaetigt", "veroeffentlicht"])
def test_vergebene_nummern_nach_unbestaetigtem_hochladen(qtbot, termin, server, meldungen, wahlen, berichte, monkeypatch, ende):
    """Prüfung 18, F2: Erkennt der zweite Versuch das frühere Hochladen, ist das nicht sein eigener Erfolg."""
    from db import set_veranstaltung
    conn, _pfad = termin
    set_veranstaltung(conn, verein="Musterverein", ort="Musterstadt", datum="2027-05-08",
                      startnummer_bereiche="ED1-Flächensuche=101-120,ED1-Trümmerfeld=141-160")
    tab = _tab(qtbot, termin)
    _teilnehmer_anlegen(conn, nachname="Eins", startnummer=None)
    _abbrechen_bei(server, monkeypatch, "hochladen", "nach")
    wahlen.antworten, meldungen.antworten = ["freie"], [True]
    desktop_web.termin_veroeffentlichen(tab)
    erster = tab.status_label.text()
    assert "nicht bestätigt" in erster and "Die Startnummer 101 ist vergeben" in erster and list(server.termine) == ["termin_1"]
    _teilnehmer_anlegen(conn, nachname="Zwei", startnummer=None)
    if ende == "wieder_unbestaetigt":
        _abbrechen_bei(server, monkeypatch, "hochladen", "nach")
    wahlen.antworten = ["freie", "abbrechen" if ende == "abgebrochen" else "zusaetzlich"]
    desktop_web.termin_veroeffentlichen(tab)
    text = tab.status_label.text()
    if ende == "veroeffentlicht":
        assert text == "Für die Richter veröffentlicht."
    else:
        assert "Die Startnummer 102 ist vergeben" in text and "101" not in text
        assert text.startswith("Nicht veröffentlicht." if ende == "abgebrochen" else "Das Veröffentlichen wurde nicht bestätigt.")


def test_grund_steht_auch_beim_zweiten_gleichen_versuch(qtbot, termin, server, meldungen, wahlen, berichte, monkeypatch):
    """Prüfung 17, H2: Scheitert es zweimal aus demselben Grund, nennt auch die zweite Meldung ihn."""
    from db import set_veranstaltung
    conn, _pfad = termin
    set_veranstaltung(conn, verein="Musterverein", ort="Musterstadt", datum="2027-05-08",
                      startnummer_bereiche="ED1-Flächensuche=101-120,ED1-Trümmerfeld=141-160")
    tab = _tab(qtbot, termin)
    monkeypatch.setattr(desktop_web, "_termine_laden", lambda *_a: (tab.status_label.setText("Der Server antwortet nicht."), None)[1])
    texte = []
    for nummer in range(2):
        start = _teilnehmer_anlegen(conn, nachname=f"Ohne{nummer}", startnummer=None)
        wahlen.antworten, meldungen.antworten = ["freie"], [False]
        tab.status_label.setText("Der Server antwortet nicht.")  # steht vom vorigen Versuch noch da
        desktop_web.termin_veroeffentlichen(tab)
        texte.append(tab.status_label.text())
        assert conn.execute("SELECT startnummer FROM teilnehmer WHERE id = ?", (start,)).fetchone()[0]
    assert all(t.startswith("Der Server antwortet nicht. Die Startnummer ") for t in texte), texte


def test_bericht_nennt_disqualifikation_bei_einem_teil_der_starts():
    """Marco 26.12.2026: unter „Bitte ansehen“, nur ein Hinweis; auch dann, wenn sonst nichts Neues kam."""
    from db import ImportBericht

    bericht = ImportBericht(0, [], [], unveraendert=2, dq_teilweise=["Disqualifiziert: Nr. 1 X. Nicht disqualifiziert: Nr. 2 X"])
    kopf, ansehen, einzelheiten = desktop_web.bericht_text(bericht, _stand(2, 0, 0))
    assert (kopf, ansehen) == ("Nichts übernommen. Alle Ergebnisse sind da.", "Bitte ansehen: 1 Stelle") and bericht.vollstaendig
    assert einzelheiten.startswith("Nur bei einem Teil der Starts disqualifiziert.") and "Geändert ist nichts." in einzelheiten


def test_veroeffentlichungszeit_unterscheidet_die_termine():
    def t(nummer, zeit=None):
        return {"schema_name": f"termin_{nummer}", "veroeffentlicht": zeit}

    termine = [t(1, "2027-05-08T09:12:10"), t(2, "2027-05-08T09:12:40"), t(3, "2027-05-07T18:00:00"), t(4), t(5, "x"),
               t(6, "2027-05-08T09:12:40"), {"schema_name": "termin_7"}]
    wann = desktop_web._wann(termine)
    assert wann == {
        "termin_1": "veröffentlicht am 08.05.2027 um 09:12:10 Uhr", "termin_2": "Nr. 2 im Web",
        "termin_3": "veröffentlicht am 07.05.2027 um 18:00 Uhr", "termin_4": "Nr. 4 im Web", "termin_5": "Nr. 5 im Web",
        "termin_6": "Nr. 6 im Web", "termin_7": "Nr. 7 im Web"}
    import datetime
    utc = datetime.datetime(2027, 5, 8, 7, 12, tzinfo=datetime.timezone.utc)
    assert desktop_web._wann([t(1, utc.isoformat())])["termin_1"] == utc.astimezone().strftime("veröffentlicht am %d.%m.%Y um %H:%M Uhr")


# --- Startnummern, Ersetzen und Bericht (UX-Test Container 25.12.2026) ----------------------------

class _WebServer:
    """Kleiner Server im Speicher mit den Regeln der Web-Version. `stoerung(nummer, aufruf, wann)` läuft vor („vor“) und
    nach („nach“) jeder Anfrage und darf Fehler werfen oder wie ein Richter eintragen."""

    def __init__(self):
        self.termine, self.stoerung, self.zaehler, self.aelter, self.geloescht = {}, None, 0, False, []
        self.datei, self.von_richtern = None, set()
        self.verloren = []  # von Richtern Eingetragenes, das beim Löschen nicht in der Termin-Datei stand

    def pruefwert(self, schema):
        return repr(self.termine[schema][1])

    def eintragen(self, schema, nachname, p1=None, p2=None, **felder):
        """Punkte im Trümmerfeld oder beliebige andere Spalten, z. B. disqualifiziert=1, notiz_flaechensuche="…"."""
        felder = felder or {"suche_truemmerfeld": p1, "anzeige_truemmerfeld": p2}
        for t in self.termine[schema][1]:
            if t["nachname"] == nachname:
                t["ergebnis"].update(felder)
                self.von_richtern |= {(schema, nachname, gruppe) for gruppe, spalten in WERT_GRUPPEN.items() if felder.keys() & set(spalten)}

    def kennung(self, schema):
        import hashlib
        return None if self.aelter else hashlib.sha256(schema.encode()).hexdigest()

    def _anfrage(self, name, tun):
        self.zaehler += 1
        nummer = self.zaehler
        if self.stoerung:
            self.stoerung(nummer, name, "vor")
        ergebnis = tun()
        if self.stoerung:
            self.stoerung(nummer, name, "nach")
        return ergebnis

    def client(self, _adresse="", _fingerabdruck=""):
        import copy
        from db import ergebnisse_je_teilnehmer, get_veranstaltung

        def hochladen(pfad, upload_kennung):
            verbindung = sqlite3.connect(pfad)
            verbindung.row_factory = sqlite3.Row
            try:
                v, ergebnisse = get_veranstaltung(verbindung) or {}, ergebnisse_je_teilnehmer(verbindung)
                # Der Server vergibt eigene IDs.
                liste = [dict(t, ergebnis={**ergebnisse[t["id"]], "teilnehmer_id": 1000 + t["id"]})
                         for t in list_teilnehmer(verbindung, nur_teilnehmende=True)]
            finally:
                verbindung.close()
            schema = f"termin_{len(self.termine) + len(self.geloescht) + 1}"
            meta = {"schema_name": schema, "verein": v.get("verein"), "ort": v.get("ort"), "datum": v.get("datum"),
                    "anzahl_teilnehmer": len(liste), "lesbar": True, "kennung": self.kennung(schema),
                    "veroeffentlicht": f"2027-05-08T09:0{schema[-1]}:00", "upload_kennung": None if self.aelter else upload_kennung}
            self.termine[schema] = (meta, liste)
            return dict(meta), None

        def holen(schema):
            if schema not in self.termine:
                raise web_sync.ServerFehler("Termin unbekannt", 404)
            return copy.deepcopy(self.termine[schema][1]), None if self.aelter else self.pruefwert(schema), self.kennung(schema)

        def loeschen(schema, pruefwert):
            if schema not in self.termine:
                return True
            if self.pruefwert(schema) != pruefwert:
                return False
            verbindung = sqlite3.connect(self.datei)
            verbindung.row_factory = sqlite3.Row
            try:
                leer = dict.fromkeys(s for spalten in WERT_GRUPPEN.values() for s in spalten)
                hier = {schluessel: werte_je_gruppe({**leer, **ergebnisse_je_teilnehmer(verbindung)[t["id"]]})
                        for t in list_teilnehmer(verbindung) for schluessel in (t["startnummer"], t["nachname"])}  # vielleicht berichtigt
                for t in self.termine[schema][1]:
                    for gruppe, wert in werte_je_gruppe({**leer, **(t["ergebnis"] or {})}).items():
                        if (schema, t["nachname"], gruppe) in self.von_richtern and wert != (
                                hier.get(t["startnummer"]) or hier.get(t["nachname"], {})).get(gruppe):
                            self.verloren.append((schema, t["nachname"], wert))
            finally:
                verbindung.close()
            self.geloescht.append(schema)
            del self.termine[schema]
            return True

        return SimpleNamespace(
            anmelden=lambda *_a: None,
            termine=lambda: self._anfrage("termine", lambda: [dict(meta, kennung=self.kennung(meta["schema_name"])) for meta, _liste in self.termine.values()]),
            veroeffentlichen=lambda pfad, kennung: self._anfrage("hochladen", lambda: hochladen(pfad, kennung)),
            web_stand=lambda s: self._anfrage("holen", lambda: holen(s)),
            loesche_wenn_unveraendert=lambda s, p: self._anfrage("loeschen", lambda: loeschen(s, p)))


@pytest.fixture
def server(monkeypatch, tresor, termin):
    s = _WebServer()
    s.datei = termin[1]
    monkeypatch.setattr(web_sync, "WebClient", s.client)
    monkeypatch.setattr(desktop_web.time, "sleep", lambda _s: None)
    _eingerichtet()
    tresor[ADRESSE] = "pw"
    yield s
    assert s.verloren == []


@pytest.fixture
def wahlen(monkeypatch, meldungen):
    """Rückfragen mit eigenen Knöpfen: aufgezeichnet (Titel, Text, Knöpfe) und der Reihe nach aus `antworten` beantwortet,
    sonst mit der Vorgabe."""
    zustand = SimpleNamespace(gezeigt=[], antworten=[])

    def exec_(meldung):
        if meldung.beschriftungen() == ["OK"]:  # keine Rückfrage, sonst eine QMessageBox
            meldungen.information.append((meldung.windowTitle(), meldung.text()))
            return 1
        if _ist_ja_nein(meldung):
            return meldungen.exec(meldung)
        zustand.gezeigt.append((meldung.windowTitle(), meldung.text(), meldung.beschriftungen()))
        meldung.gewaehlt = zustand.antworten.pop(0) if zustand.antworten else meldung.vorgabe
        assert meldung.gewaehlt in meldung._knoepfe
        return 1

    monkeypatch.setattr(desktop_web.RollMeldung, "exec", exec_)
    return zustand


def _veranstaltung(conn):
    from db import set_veranstaltung
    set_veranstaltung(conn, verein="Musterverein", ort="Musterstadt", datum="2027-05-08")


def _werte(conn, nachname):
    t = next(t for t in list_teilnehmer(conn) if t["nachname"] == nachname)
    e = get_ergebnis(conn, t["id"]) or {}
    return e.get("suche_truemmerfeld"), e.get("anzeige_truemmerfeld")


@pytest.fixture
def veroeffentlicht(qtbot, termin, server, meldungen, sicherungen, berichte, wahlen):
    """Zwei Starter, veröffentlicht als termin_1; im Web ist für „Alpha“ 40/20 eingetragen."""
    conn, _pfad = termin
    _veranstaltung(conn)
    _teilnehmer_anlegen(conn, nachname="Alpha", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Beta", startnummer=2)
    tab = _tab(qtbot, termin)
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == ["termin_1"] and wahlen.gezeigt == []
    server.eintragen("termin_1", "Alpha", 40, 20)
    server.zaehler = 0
    return tab


def _nummer_setzen(conn, teilnehmer_id, nummer):
    with conn:
        conn.execute("UPDATE teilnehmer SET startnummer = ? WHERE id = ?", (nummer, teilnehmer_id))


def _gemerkt(tab):
    return desktop_web.zuordnung_lesen(ADRESSE, tab.aktueller_pfad)


def test_fehlende_startnummern_vor_dem_veroeffentlichen(qtbot, termin, server, meldungen, wahlen, monkeypatch):
    from db import setze_keine_teilnahme
    conn, _pfad = termin
    _veranstaltung(conn)
    ohne = _teilnehmer_anlegen(conn, nachname="Ohnenummer", startnummer=None)
    setze_keine_teilnahme(conn, _teilnehmer_anlegen(conn, nachname="Fehltheute", startnummer=None), True)
    tab = _tab(qtbot, termin)
    wahlen.antworten = ["abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    titel, text, knoepfe = wahlen.gezeigt[0]
    assert titel == "Startnummern fehlen" and "Ohnenummer" in text and "Fehltheute" not in text
    assert knoepfe == ["Trotzdem veröffentlichen", "Nächste freie Nummern nehmen", "Abbrechen"]
    assert "Fläche LK 1: 1\n" in text and "legt das Programm die fehlenden Startnummern-Bereiche fest" in text
    assert server.zaehler == 0 and server.termine == {}
    desktop_web.termin_veroeffentlichen(tab)  # Vorgabe: in einem Schritt vergeben, danach geht es weiter
    assert [t["startnummer"] for t in server.termine["termin_1"][1]] == [1]
    # Geht das nicht, zum Beispiel weil der Bereich voll ist, hilft das Fenster zu den Startnummern.
    _nummer_setzen(conn, ohne, None)
    server.termine.clear()
    monkeypatch.setattr(desktop_web, "bereiche_ergaenzt", lambda _c: None)
    monkeypatch.setattr(desktop_web, "_fehlende_startnummern_vergeben_mit_meldung",
                        lambda _parent, c: _nummer_setzen(c, ohne, 7))
    desktop_web.termin_veroeffentlichen(tab)
    assert wahlen.gezeigt[-1][2][-2:] == ["Startnummern vergeben…", "Abbrechen"]
    assert [t["startnummer"] for t in list(server.termine.values())[0][1]] == [7]
    _nummer_setzen(conn, ohne, None)
    server.termine.clear()
    wahlen.antworten = ["trotzdem"]
    desktop_web.termin_veroeffentlichen(tab)
    assert len(server.termine) == 1


@pytest.mark.parametrize("was", ["bereich", "nummer", "nichts"])
def test_nummern_aendern_sich_bei_offenem_fenster(qtbot, termin, server, meldungen, wahlen, monkeypatch, was):
    """Vergeben wird nur, was zu sehen war. Was ein zweites Fenster an den Bereichen ändert, bleibt."""
    from db import get_veranstaltung, set_veranstaltung
    conn, _pfad = termin
    set_veranstaltung(conn, verein="Musterverein", ort="Musterstadt", datum="2027-05-08", startnummer_bereiche="ED1-Flächensuche=1-20")
    _teilnehmer_anlegen(conn, nachname="Ohne", startnummer=None)
    zeigen = desktop_web.RollMeldung.exec

    def exec_(meldung):
        if len(wahlen.gezeigt) == 0 and was == "bereich":
            conn.execute("UPDATE veranstaltung SET startnummer_bereiche = 'ED1-Flächensuche=101-120'")
            conn.commit()
        if len(wahlen.gezeigt) == 0 and was == "nummer":
            _teilnehmer_anlegen(conn, nachname="Dazu", startnummer=1)
        return zeigen(meldung)

    monkeypatch.setattr(desktop_web.RollMeldung, "exec", exec_)
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))
    nummern = {t["nachname"]: t["startnummer"] for t in list_teilnehmer(conn)}
    assert nummern["Ohne"] == {"bereich": 101, "nummer": 2, "nichts": 1}[was]
    assert get_veranstaltung(conn)["startnummer_bereiche"] == f"ED1-Flächensuche={'101-120' if was == 'bereich' else '1-20'}"
    texte = [text for titel, text, _k in wahlen.gezeigt if titel == "Startnummern fehlen"]
    assert len(texte) == (1 if was == "nichts" else 2) and f": {nummern['Ohne']}\n" in texte[-1]
    assert was == "nichts" or texte[1].startswith("Die Termin-Datei hat sich inzwischen geändert.")


def test_nummern_vor_dem_veroeffentlichen_wenn_ein_loeschen_endgueltig_wuerde(qtbot, termin, server, meldungen, wahlen, monkeypatch):
    conn, _pfad = termin
    _veranstaltung(conn)
    _teilnehmer_anlegen(conn, nachname="Ohnenummer", startnummer=None)
    monkeypatch.setattr(desktop_web, "_loeschen_verlust", lambda _tab: "Danach lässt sich das Löschen nicht mehr zurücknehmen.")
    desktop_web.termin_veroeffentlichen(_tab(qtbot, termin))  # Vorgabe: abbrechen
    assert "nicht mehr zurücknehmen" in wahlen.gezeigt[0][1] and server.termine == {}
    assert [t["startnummer"] for t in list_teilnehmer(conn)] == [None]


def test_beide_fenster_zaehlen_unpassende_nummern_gleich(termin):
    """UX-Test 27.12.2026: Zwei Fenster nacheinander nannten verschiedene Zahlen."""
    import desktop_startnummern as ds
    from db import set_veranstaltung
    conn, _pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2027-05-08", startnummer_bereiche="ED1-Flächensuche=1-20,ED1-Trümmerfeld=21-40")
    _teilnehmer_anlegen(conn, nachname="Ohne", startnummer=None)
    _teilnehmer_anlegen(conn, nachname="Alt", startnummer=99)
    _teilnehmer_anlegen(conn, nachname="Auchalt", startnummer=98, disziplin="Trümmerfeld")
    satz = ds.ausserhalb_satz(ds.vergebene_nummern(conn), {"ED1-Flächensuche": (1, 20), "ED1-Trümmerfeld": (21, 40)})
    assert satz.startswith("2 schon vergebene") and ds.vergabe_hinweis(conn) == satz


def test_starter_ohne_startnummer_kommt_beim_holen_an(qtbot, termin, server, meldungen, sicherungen, berichte, wahlen):
    conn, _pfad = termin
    _veranstaltung(conn)
    ohne = _teilnehmer_anlegen(conn, nachname="Ohnenummer", startnummer=None)
    wahlen.antworten = ["trotzdem"]
    tab = _tab(qtbot, termin)
    desktop_web.termin_veroeffentlichen(tab)
    server.eintragen("termin_1", "Ohnenummer", 47, 36)
    _nummer_setzen(conn, ohne, 3)  # inzwischen nur in der Datei vergeben
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert _werte(conn, "Ohnenummer") == (47, 36)
    assert "NICHT" not in tab.status_label.text()


def test_ersetzen_holt_zuerst_und_loescht_dann(veroeffentlicht, termin, server, meldungen, wahlen):
    tab, conn = veroeffentlicht, termin[0]
    _teilnehmer_anlegen(conn, nachname="Nachgemeldet", startnummer=3)
    desktop_web.termin_veroeffentlichen(tab)
    titel, text, knoepfe = wahlen.gezeigt[0]
    assert titel == "Schon veröffentlicht" and "Musterverein, Musterstadt, 08.05.2027, 2 Teilnehmer" in text
    assert knoepfe == ["Zusätzlich veröffentlichen", "Erst Ergebnisse holen, dann ersetzen", "Abbrechen"]
    assert "Für 1 Teilnehmer steht dort etwas Neues." in meldungen.fragen[-1][1]
    assert _werte(conn, "Alpha") == (40, 20)
    assert list(server.termine) == ["termin_2"] and _gemerkt(tab) == "termin_2"
    neu = {t["nachname"]: t["ergebnis"] for t in server.termine["termin_2"][1]}
    assert set(neu) == {"Alpha", "Beta", "Nachgemeldet"} and neu["Alpha"]["anzeige_truemmerfeld"] == 20
    assert meldungen.information[-1][0] == "Termin ersetzt"
    assert desktop_web.ersatz_lesen(ADRESSE, tab.aktueller_pfad) is None


# Anfragen: 1 Terminliste, 2 Terminliste und 3 Ergebnisse beim Holen, 4 Terminliste, 5 Hochladen, 6 Nachsehen, 7 Löschen
@pytest.mark.parametrize("wann", ["vor", "nach"])
@pytest.mark.parametrize("dauer", ["einmal", "ab_dann"])
@pytest.mark.parametrize("fehlerart", [web_sync.WebFehler, RuntimeError])
@pytest.mark.parametrize("nummer", range(1, 8))
def test_ersetzen_jede_unterbrechung(veroeffentlicht, termin, server, meldungen, wahlen, monkeypatch, nummer, wann, dauer,
                                     fehlerart):
    """Fehler oder Zeitüberschreitung („nach“: ausgeführt, nur die Antwort fehlt) und Programmende (RuntimeError, der Ablauf
    bricht ohne eigene Behandlung ab) bei jeder Anfrage; danach läuft alles wieder."""
    tab, conn = veroeffentlicht, termin[0]
    gemeldet = []
    monkeypatch.setattr(desktop_web, "_fehler_melden", lambda _p, f: gemeldet.append(f))

    def stoerung(n, _name, w):
        if w == wann and (n == nummer or (dauer == "ab_dann" and n > nummer)):
            raise fehlerart("unterbrochen")

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", "abbrechen", "abbrechen", "abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert server.termine, "Im Web steht kein Termin mehr"
    fertig = _gemerkt(tab) != "termin_1"
    if fertig:
        assert list(server.termine) == [_gemerkt(tab)]
    else:
        assert gemeldet or meldungen.warning or len(wahlen.gezeigt) > 1, "Abbruch ohne Meldung"
        assert "bisherige" in tab.status_label.text() or nummer == 1
    # Ein Richter trägt danach im gemerkten Termin ein, sofern es ihn noch gibt, sonst im einzigen übrigen.
    server.stoerung = None
    arbeit = _gemerkt(tab) if _gemerkt(tab) in server.termine else next(iter(server.termine))
    server.eintragen(arbeit, "Alpha", 47, 36)
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _tab, termine, *_a: termine[0])
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert _werte(conn, "Alpha") == (47, 36)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert _werte(conn, "Alpha") == (47, 36)
    # Der nächste Anlauf kommt ans Ziel.
    wahlen.antworten = []
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == [_gemerkt(tab)]
    assert _werte(conn, "Alpha") == (47, 36)


@pytest.mark.parametrize("geaendert", [False, True])
def test_unfertiger_neuer_termin_bleibt_wenn_der_datei_etwas_fehlt(veroeffentlicht, termin, server, wahlen, monkeypatch, geaendert):
    """Das Ersetzen endete vor dem Löschen. Den neuen räumt das Programm beim nächsten Mal selbst weg, aber nicht, wenn die Datei
    inzwischen etwas anderes sagt als er."""
    tab, conn = veroeffentlicht, termin[0]
    monkeypatch.setattr(desktop_web, "_fehler_melden", lambda *_a: None)

    def stoerung(n, _name, w):
        if n >= 7:
            raise RuntimeError("Programmende")

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", "abbrechen", "abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert set(server.termine) == {"termin_1", "termin_2"} and _werte(conn, "Alpha") == (40, 20)
    server.stoerung = None
    if geaendert:
        eintragen_ergebnis(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha"), "Trümmerfeld", 10, 10)
    wahlen.antworten = ["abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert set(server.termine) == ({"termin_1", "termin_2"} if geaendert else {"termin_1"})


@pytest.mark.parametrize("wann", ["vor", "nach"])
@pytest.mark.parametrize("nummer", range(1, 8))
@pytest.mark.parametrize("danach", ["nochmal", "abbrechen"])
def test_ersetzen_waehrend_ein_richter_eintraegt(veroeffentlicht, termin, server, wahlen, monkeypatch, nummer, wann, danach):
    """Ein Richter berichtigt im bisherigen Termin 40/20 in 47/36, vor oder nach jeder Anfrage: Der spätere Wert ist am Ende in
    der Datei, auch nach mehrfachem Holen."""
    tab, conn = veroeffentlicht, termin[0]

    def stoerung(n, _name, w):
        if (n, w) == (nummer, wann) and "termin_1" in server.termine:
            server.eintragen("termin_1", "Alpha", 47, 36)

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", danach]
    desktop_web.termin_veroeffentlichen(tab)
    geaendert_nach_holen = (3, "nach") <= (nummer, wann) <= (7, "vor") and (nummer, wann) != (7, "nach") and (
        nummer > 3 or wann == "nach")
    if geaendert_nach_holen:
        assert wahlen.gezeigt[1][0] == "Inzwischen wurde etwas eingetragen"
        assert list(server.termine) == ([_gemerkt(tab)] if danach == "nochmal" else ["termin_1"])
    for _ in range(2):
        assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    erwartet = (40, 20) if (nummer, wann) == (7, "nach") else (47, 36)  # da war der bisherige schon gelöscht
    assert _werte(conn, "Alpha") == erwartet
    assert len(server.termine) == 1 and _gemerkt(tab) in server.termine


@pytest.mark.parametrize("nummer, wann", [(5, "nach"), (6, "vor"), (6, "nach"), (7, "vor")])
def test_ersetzen_richter_traegt_schon_im_neuen_ein(veroeffentlicht, termin, server, meldungen, wahlen, monkeypatch, nummer, wann):
    """Auch der neue Termin wird nie samt einer Eintragung gelöscht, selbst wenn zugleich im bisherigen eingetragen wird."""
    tab, conn = veroeffentlicht, termin[0]

    def stoerung(n, _name, w):
        if (n, w) == (nummer, wann):
            server.eintragen("termin_2", "Beta", 11, 12)
            server.eintragen("termin_1", "Alpha", 47, 36)

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", "abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert set(server.termine) == {"termin_1", "termin_2"} and _gemerkt(tab) == "termin_1"
    assert re.search("mehrere Termine|einen Termin mehr", meldungen.warning[-1][1]) and "im Browser" not in meldungen.warning[-1][1]
    for ziel in ("termin_2", "termin_1"):  # beide holen, wie die Meldung rät; der gemerkte zuletzt
        monkeypatch.setattr(desktop_web, "_termin_waehlen",
                            lambda _t, termine, *_a, z=ziel: next(t for t in termine if t["schema_name"] == z))
        assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert _werte(conn, "Alpha") == (47, 36) and _werte(conn, "Beta") == (11, 12)
    server.stoerung = None
    wahlen.antworten = []
    desktop_web.termin_veroeffentlichen(tab)  # wie die Meldung rät
    assert list(server.termine) == [_gemerkt(tab)] and len(server.geloescht) == 2


def _zusaetzlich(tab, wahlen, server, anzahl):
    """Weitere Termine aus derselben Datei, bis `anzahl` im Web stehen; in allen steht für „Alpha“ 40/20."""
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    while len(server.termine) < anzahl:
        wahlen.antworten = ["zusaetzlich"]
        desktop_web.termin_veroeffentlichen(tab)
    wahlen.gezeigt.clear()
    wahlen.antworten = []
    server.zaehler = 0
    server.von_richtern.clear()  # alles geholt; ein älterer Wert darf danach einem neueren weichen


# --- Andere Web-Verbindung mitten im Ablauf (zweites Programmfenster) ----------------------------

ANDERE = WebEinstellungen("https://anderer.example.org", "andere", "cd" * 32)


@pytest.fixture
def umschalten(monkeypatch, server, meldungen, wahlen, nachfragen, berichte, sicherungen):
    """Während des Fensters Nummer `bei` wird eine andere Verbindung eingestellt. Hält fest, welche Fenster kamen, mit welcher
    Verbindung das Programm gearbeitet hat und wie viele Anfragen es bis dahin waren."""
    z = SimpleNamespace(bei=None, neu=ANDERE, fenster=[], erzeugt=[], anfragen=None)

    def dabei(titel):
        z.fenster.append(titel)
        if len(z.fenster) == z.bei:
            desktop_web.einstellungen_speichern(z.neu)
            z.anfragen = server.zaehler

    def davor(klasse, name, titel):
        original = getattr(klasse, name)
        monkeypatch.setattr(klasse, name, lambda *a, **k: (dabei(titel(*a)), original(*a, **k))[1])

    for klasse in (desktop_web.RollMeldung, desktop_web.FragenDialog, WebBerichtDialog):
        davor(klasse, "exec", lambda dialog: dialog.windowTitle())
    for name in ("question", "information", "warning"):
        davor(QMessageBox, name, lambda _eltern, titel, *_a: titel)
    monkeypatch.setattr(web_sync, "WebClient", lambda *verbindung: z.erzeugt.append(verbindung) or server.client())
    return z


def _erstes_mal(tab, server, wahlen):
    server.termine.clear()
    desktop_web.zuordnung_vergessen(ADRESSE, tab.aktueller_pfad)
    with tab.conn:
        tab.conn.execute("UPDATE teilnehmer SET startnummer = NULL WHERE nachname = 'Beta'")
    wahlen.antworten = ["trotzdem"]


def _zweimal_mit_nachfragen(tab, server, wahlen):
    _zusaetzlich(tab, wahlen, server, 2)
    server.eintragen("termin_1", "Alpha", None, None)  # im Web gelöscht: fragt nach
    server.eintragen("termin_2", "Beta", 47, 36)

    def stoerung(_nummer, aufruf, wann):
        if (aufruf, wann) == ("loeschen", "vor") and "termin_1" in server.termine and len(server.geloescht) == 1:
            server.stoerung = None
            server.eintragen("termin_1", "Beta", 48, 37)
    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", "nochmal"]


def _einer_mit_anderem_verein(tab, server, wahlen):
    from db import set_veranstaltung
    set_veranstaltung(tab.conn, verein="Musterverein e.V.", ort="Musterstadt", datum="2027-05-08")
    wahlen.antworten = ["zusaetzlich"]


def _frueheren_ersetzen(tab, server, wahlen):
    _verein(tab.conn)
    wahlen.antworten = ["ersetzen", "mit", "loeschen"]


def _nur_holen(tab, server, _wahlen):
    server.eintragen("termin_1", "Beta", 47, 36)


@pytest.mark.parametrize("vorher, ablauf", [
    (_erstes_mal, desktop_web.termin_veroeffentlichen), (_zweimal_mit_nachfragen, desktop_web.termin_veroeffentlichen),
    (_einer_mit_anderem_verein, desktop_web.termin_veroeffentlichen), (_frueheren_ersetzen, desktop_web.termin_veroeffentlichen),
    (_nur_holen, desktop_web.ergebnisse_aus_web_holen),
    (_nur_holen, desktop_web.termin_veroeffentlichen)])
def test_andere_verbindung_mitten_im_ablauf(veroeffentlicht, server, meldungen, wahlen, umschalten, vorher, ablauf):
    """In jedem Fenster einmal: Danach geht nichts mehr hinaus, weder an die alte noch an die neue Seite."""
    tab, z = veroeffentlicht, umschalten
    import copy
    vorher(tab, server, wahlen)
    datei = sqlite3.connect(":memory:")
    tab.conn.backup(datei)
    anfang = (copy.deepcopy(server.termine), list(server.geloescht), server.stoerung, list(wahlen.antworten))
    gemerkt = _gemerkt(tab)
    z.fenster.clear()
    ablauf(tab)
    alle = list(z.fenster)
    assert "Web-Verbindung geändert" not in alle and alle
    for bei in range(1, len(alle) + 1):
        server.termine, server.geloescht, server.stoerung, wahlen.antworten = (*copy.deepcopy(anfang[:2]), anfang[2], list(anfang[3]))
        datei.backup(tab.conn)
        _eingerichtet()
        (desktop_web.zuordnung_speichern(ADRESSE, tab.aktueller_pfad, gemerkt) if gemerkt else
         desktop_web.zuordnung_vergessen(ADRESSE, tab.aktueller_pfad))
        desktop_web.ersatz_vergessen(ADRESSE, tab.aktueller_pfad)
        z.fenster.clear()
        z.erzeugt.clear()
        z.bei = bei
        ablauf(tab)
        z.bei = None
        assert z.fenster[:bei] == alle[:bei]
        assert server.zaehler == z.anfragen, (bei, alle)
        assert set(z.erzeugt) <= {(ADRESSE, FINGERABDRUCK)}
        assert desktop_web.zuordnung_lesen(ANDERE.adresse, tab.aktueller_pfad) is None
        if z.fenster != alle:  # es wäre noch weitergegangen
            assert z.fenster[-1] == "Web-Verbindung geändert" or alle[bei:] == ["Ergebnisse der Richter geholt"], (bei, z.fenster, alle)


@pytest.mark.parametrize("neu, steht", [
    (ANDERE, "Jetzt eingestellt: https://anderer.example.org, Konto „andere“"),
    (WebEinstellungen(ADRESSE, "zweiter", FINGERABDRUCK), "Jetzt eingestellt: https://shs.example.org, Konto „zweiter“"),
    (WebEinstellungen(ADRESSE, "admin", "cd" * 32), "Der Fingerabdruck ist ein anderer."),
    (WebEinstellungen(), "Jetzt eingestellt: keine Verbindung")])
def test_andere_verbindung_sagt_was_geschehen_ist(veroeffentlicht, termin, server, meldungen, umschalten, neu, steht):
    tab, umschalten.neu = veroeffentlicht, neu
    server.eintragen("termin_1", "Beta", 47, 36)
    umschalten.bei = 1  # Schon veröffentlicht
    desktop_web.termin_veroeffentlichen(tab)
    titel, text = meldungen.warning[-1]
    assert titel == "Web-Verbindung geändert" and "Es wurde nichts übertragen." in text and steht in text
    assert _werte(termin[0], "Beta") == (None, None) and list(server.termine) == ["termin_1"]
    _eingerichtet()
    umschalten.fenster.clear()
    umschalten.bei = 3  # der Bericht: geholt ist schon
    desktop_web.termin_veroeffentlichen(tab)
    assert umschalten.fenster[2:] == ["Ergebnisse der Richter geholt", "Web-Verbindung geändert"]
    assert "Die geholten Ergebnisse stehen in deiner Datei. Im Web gilt weiter der bisherige Termin." in meldungen.warning[-1][1]
    assert _werte(termin[0], "Beta") == (47, 36) and list(server.termine) == ["termin_1"]


def test_verbindung_gilt_ab_dem_klick(veroeffentlicht, server, meldungen, monkeypatch):
    """Schon während der Frage nach nicht gespeicherten Ergebnissen kann sich die Verbindung ändern."""
    monkeypatch.setattr(desktop_web, "_vorbedingungen", lambda *_a, **_k: desktop_web.einstellungen_speichern(ANDERE) or True)
    for ablauf in (desktop_web.termin_veroeffentlichen, desktop_web.ergebnisse_aus_web_holen):
        _eingerichtet()
        ablauf(veroeffentlicht)
        assert meldungen.warning.pop()[0] == "Web-Verbindung geändert" and server.zaehler == 0


@pytest.mark.parametrize("ablauf", [desktop_web.termin_veroeffentlichen, desktop_web.ergebnisse_aus_web_holen])
def test_sitzung_mit_der_geprueften_verbindung(veroeffentlicht, server, meldungen, wahlen, monkeypatch, ablauf):
    """Umgestellt unmittelbar nach der ersten Prüfung: Der Ablauf bleibt bei der geprüften Verbindung und hört dann auf."""
    echt, gelesen, sitzungen = desktop_web.einstellungen_lesen, [], []

    def lesen():
        e = echt()
        gelesen.append(e)
        if len(gelesen) == 2:  # die Prüfung in _sitzung_beginnen
            desktop_web.einstellungen_speichern(ANDERE)
        return e

    klasse = desktop_web._Sitzung
    monkeypatch.setattr(desktop_web, "_Sitzung", lambda e: sitzungen.append(e) or klasse(e))
    monkeypatch.setattr(desktop_web, "einstellungen_lesen", lesen)
    ablauf(veroeffentlicht)
    assert [e.adresse for e in sitzungen] == [ADRESSE] and server.zaehler == 0
    assert meldungen.warning[-1][0] == "Web-Verbindung geändert"


def test_uebergebene_verbindung_gilt(veroeffentlicht, server, meldungen):
    begonnen = desktop_web.einstellungen_lesen()
    desktop_web.einstellungen_speichern(ANDERE)
    assert desktop_web.ergebnisse_aus_web_holen(veroeffentlicht, begonnen) is False
    assert meldungen.warning[-1][0] == "Web-Verbindung geändert" and server.zaehler == 0


def test_fehlende_verbindung_wird_abgefragt_und_nicht_neu_gelesen(veroeffentlicht, server, meldungen, monkeypatch):
    """Was im Fenster gespeichert wurde, gilt, auch wenn ein zweites Fenster gleich danach etwas anderes einstellt."""
    eigene = WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK)

    def ausfuehren(dialog):
        dialog.gespeichert = eigene
        desktop_web.einstellungen_speichern(ANDERE)
        return desktop_web.QDialog.Accepted

    monkeypatch.setattr(desktop_web, "_ausfuehren", ausfuehren)
    assert desktop_web.einstellungen_sicherstellen(veroeffentlicht, WebEinstellungen()) == eigene
    monkeypatch.setattr(desktop_web, "_ausfuehren", lambda _dialog: desktop_web.QDialog.Rejected)
    assert desktop_web.einstellungen_sicherstellen(veroeffentlicht, WebEinstellungen()) is None


def test_uebernehmen_im_verbindungsfenster_liefert_das_gespeicherte(qtbot, meldungen, tresor, monkeypatch):
    """Mit dem echten Fenster: Beim ersten Einrichten geht der Ablauf mit genau diesen Angaben weiter."""
    eigene = WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK)

    def ausfuehren(dialog):
        qtbot.addWidget(dialog)
        dialog.adresse_feld.setText(ADRESSE)
        dialog.benutzer_feld.setText("admin")
        dialog._fingerabdruck, dialog._fp_adresse = FINGERABDRUCK, ADRESSE
        dialog._uebernehmen()
        return dialog.result()

    monkeypatch.setattr(desktop_web, "_ausfuehren", ausfuehren)
    assert desktop_web.verbindung_einrichten(None) == eigene == desktop_web.einstellungen_lesen()


@pytest.mark.parametrize("staende, vermerkt, gewarnt", [
    ((("77", ["a"]), ("77", ["b"])), [("77", ["a"])], False), ((("77", ["a"]), ("88", ["a"])), [None], True),
    ((("77", ["a"]), None), [None], False), ((None,), [None], False)])
def test_geholt_nur_wenn_es_dieselbe_datenbank_blieb(veroeffentlicht, termin, server, meldungen, berichte, monkeypatch, staende, vermerkt, gewarnt):
    """Antwortet nach dem Abruf eine andere Datenbank, gehört der gelesene Stand vielleicht nicht zu den Ergebnissen."""
    lesen, gemerkt = iter(staende), []
    server.eintragen("termin_1", "Beta", 47, 36)
    monkeypatch.setattr(desktop_web.desktop_container, "web_stand_lesen", lambda *_a: next(lesen))
    monkeypatch.setattr(desktop_web.desktop_container, "web_stand_merken", lambda stand, _schema, **_k: gemerkt.append(stand))
    assert desktop_web.ergebnisse_aus_web_holen(veroeffentlicht) is True
    assert gemerkt == vermerkt and _werte(termin[0], "Beta") == (47, 36) and len(berichte) == 1
    assert ("Bitte noch einmal holen" in [t for t, _text in meldungen.warning]) == gewarnt


@pytest.mark.parametrize("fehlt, gewechselt", [(False, False), (True, False), (False, True)])
def test_unvollstaendiges_holen_steht_beim_container(veroeffentlicht, server, meldungen, berichte, monkeypatch, fehlt, gewechselt):
    """Bleibt etwas im Web, bietet die Frage vor dem Stoppen und Löschen das Holen weiter an."""
    container, echt = desktop_web.desktop_container, desktop_web.importiere_web_staende
    lesen, gemerkt = iter((("77", ["a"]), ("88" if gewechselt else "77", ["a"]))), []

    def einarbeiten(*a, **k):
        bericht = echt(*a, **k)
        if fehlt:
            bericht.fehler.append("Beta, Ina")
        return bericht

    monkeypatch.setattr(desktop_web, "importiere_web_staende", einarbeiten)
    monkeypatch.setattr(container, "web_stand_lesen", lambda *_a: next(lesen))
    monkeypatch.setattr(container, "web_stand_merken", lambda stand, _schema, **_k: gemerkt.append(stand))
    monkeypatch.setattr(container.steuerung(), "gerade_geholt", ("", float("-inf")))
    server.eintragen("termin_1", "Beta", 47, 36)
    assert container._holen_von(ADRESSE, veroeffentlicht, veroeffentlicht, "gestoppt") is True
    assert (container.steuerung().gerade_geholt[1] > 0) == (not fehlt and not gewechselt)
    assert bool(gemerkt) != fehlt


@pytest.mark.parametrize("wahl", ["ohne", "mit"])
def test_ohne_einen_termin_weitermachen_gilt_nicht_als_alles_geholt(veroeffentlicht, server, wahlen, meldungen, berichte, monkeypatch, wahl):
    """Der frühere Web-Termin mit anderem Datum hat noch Eintragungen: Nur mit ihm zusammen ist gerade alles geholt."""
    container = desktop_web.desktop_container
    wahlen.antworten = ["zusaetzlich"]
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    server.termine["termin_1"][0]["datum"] = "2026-05-08"
    server.eintragen("termin_1", "Beta", 11, 12)
    monkeypatch.setattr(container.steuerung(), "gerade_geholt", ("", float("-inf")))
    wahlen.antworten = [wahl]
    assert container._holen_von(ADRESSE, veroeffentlicht, veroeffentlicht, "gestoppt") is True
    assert (container.steuerung().gerade_geholt[1] > 0) == (wahl == "mit")


def test_mehrere_termine_lesen_den_stand_zwischendurch_nur_einmal(monkeypatch):
    folge, gelesen = iter(("77", "77", "88", "88")), []
    monkeypatch.setattr(desktop_web.desktop_container, "web_stand_lesen", lambda *_a: gelesen.append((next(folge), [])) or gelesen[-1])
    client = SimpleNamespace(web_stand=lambda _s: ([], None, None))
    staende = desktop_web._staende_laden(client, WebEinstellungen(ADRESSE, "admin", FINGERABDRUCK), [], ["a", "b", "c"])
    assert [(s.container and s.container[0], s.gewechselt) for s in staende] == [("77", False), (None, True), ("88", False)]
    assert len(gelesen) == 4


@pytest.mark.parametrize("eigene", (True, False))
def test_schon_veroeffentlicht_nennt_die_seite(veroeffentlicht, server, wahlen, monkeypatch, eigene):
    monkeypatch.setattr(desktop_web.desktop_container, "ist_eigene_adresse", lambda _adresse: eigene)
    wo = "in der Web-Version auf diesem Rechner" if eigene else f"auf deinem eigenen Server ({ADRESSE})"
    wahlen.antworten = ["zusaetzlich", "abbrechen", "abbrechen"]
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    assert f"Dieser Termin steht schon {wo}:" in wahlen.gezeigt[-1][1]
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    assert wahlen.gezeigt[-1][1].startswith(f"{wo[0].upper()}{wo[1:]} stehen zu dieser Datei schon 2 Termine.")
    del server.termine["termin_2"]
    server.termine["termin_1"][0]["lesbar"] = False
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    assert f"Dieser Termin steht schon {wo}. Er lässt sich dort aber nicht mehr lesen" in wahlen.gezeigt[-1][1]


def test_mehrere_eigene_termine_werden_zusammen_ersetzt(veroeffentlicht, termin, server, meldungen, wahlen):
    """A8 (Marco 26.12.2026): aus allen holen, neu hochladen, jeden alten einzeln geprüft löschen."""
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, 3)
    server.eintragen("termin_3", "Beta", 11, 12)
    desktop_web.termin_veroeffentlichen(tab)
    titel, text, knoepfe = wahlen.gezeigt[0]
    assert titel == "Schon veröffentlicht" and "schon 3 Termine" in text
    assert knoepfe == ["Zusätzlich veröffentlichen", "Erst Ergebnisse holen, dann ersetzen", "Abbrechen"]
    assert "veröffentlicht am 08.05.2027 um 09:02 Uhr" in text and "termin_" not in text and "Browser" not in text
    assert server.geloescht == ["termin_3", "termin_1", "termin_2"]  # der gemerkte zuerst
    assert list(server.termine) == ["termin_4"] == [_gemerkt(tab)]
    assert _werte(conn, "Alpha") == (40, 20) and _werte(conn, "Beta") == (11, 12)
    assert "die 3 alten Termine sind gelöscht" in meldungen.information[-1][1]
    from db import basis_lesen, eigene_termine
    assert set(basis_lesen(conn)) == eigene_termine(conn) == {server.kennung("termin_4")}


# Anfragen bei drei alten: 1 Terminliste, 2 Terminliste, 3 bis 5 Holen, 6 Terminliste, 7 Hochladen, 8 Nachsehen, 9 bis 11 Löschen
@pytest.mark.parametrize("wann", ["vor", "nach"])
@pytest.mark.parametrize("dauer", ["einmal", "ab_dann"])
@pytest.mark.parametrize("fehlerart", [web_sync.WebFehler, RuntimeError])
@pytest.mark.parametrize("anzahl, nummer", [(2, n) for n in range(1, 10)] + [(3, n) for n in range(1, 12)])
def test_mehrere_ersetzen_jede_unterbrechung(veroeffentlicht, termin, server, wahlen, monkeypatch, anzahl, nummer, wann, dauer, fehlerart):
    """Wie test_ersetzen_jede_unterbrechung. Danach trägt in jedem noch stehenden Termin ein Richter ein; am Ende steht einer im
    Web, und nichts fehlt."""
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, anzahl)
    monkeypatch.setattr(desktop_web, "_fehler_melden", lambda *_a: None)

    def stoerung(n, _name, w):
        if w == wann and (n == nummer or (dauer == "ab_dann" and n > nummer)):
            raise fehlerart("unterbrochen")

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", "abbrechen", "abbrechen", "abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    server.stoerung = None
    assert server.termine, "Im Web steht kein Termin mehr"
    da = list(server.termine)
    server.eintragen(da[0], "Alpha", 47, 36)
    server.eintragen(da[-1], "Beta", 11, 12)
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda *_a: pytest.fail("keine Auswahl nötig"))
    wahlen.antworten = []
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == [_gemerkt(tab)]
    for _ in range(2):
        assert _werte(conn, "Alpha") == (47, 36) and _werte(conn, "Beta") == (11, 12)
        assert desktop_web.ergebnisse_aus_web_holen(tab) is True


@pytest.mark.parametrize("wann", ["vor", "nach"])
@pytest.mark.parametrize("nummer", range(3, 10))
@pytest.mark.parametrize("wo", ["termin_1", "termin_2"])
@pytest.mark.parametrize("danach", ["nochmal", "abbrechen"])
def test_mehrere_ersetzen_waehrend_ein_richter_eintraegt(veroeffentlicht, termin, server, wahlen, nummer, wann, wo, danach):
    """Wer inzwischen in einem alten einträgt, behält ihn; die übrigen dürfen weg, und das Programm fragt neu."""
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, 2)  # gemerkt ist termin_2, er wird zuerst geholt und zuerst gelöscht
    eingetragen = []

    def stoerung(n, _name, w):
        if (n, w) == (nummer, wann) and wo in server.termine:
            server.eintragen(wo, "Alpha", 47, 36)
            eingetragen.append(wo)

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", danach]
    desktop_web.termin_veroeffentlichen(tab)
    gefragt = [t for t, _text, _k in wahlen.gezeigt if t == "Inzwischen wurde etwas eingetragen"]
    if wo not in server.geloescht:
        assert eingetragen and gefragt
        assert _gemerkt(tab) in server.termine
    server.stoerung = None
    wahlen.antworten = []
    if len(server.termine) > 1 or gefragt:
        desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == [_gemerkt(tab)]
    assert _werte(conn, "Alpha") == ((47, 36) if eingetragen else (40, 20))


def test_teilweise_ersetzt_nennt_den_gebliebenen(veroeffentlicht, termin, server, wahlen):
    tab = veroeffentlicht
    _zusaetzlich(tab, wahlen, server, 2)

    def stoerung(_n, name, w):
        if (name, w) == ("hochladen", "nach"):
            server.eintragen("termin_1", "Alpha", 47, 36)

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", "abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    text = wahlen.gezeigt[-1][1]
    assert "veröffentlicht am 08.05.2027 um 09:01 Uhr" in text and "09:02" not in text and "termin_" not in text
    # Der neue bleibt: Nur in ihm stehen noch die Ergebnisse des gelöschten.
    assert list(server.termine) == ["termin_1", "termin_3"] and _gemerkt(tab) == "termin_3"
    assert "mehrere Termine" in tab.status_label.text()
    assert desktop_web.ersatz_lesen(ADRESSE, tab.aktueller_pfad) is None


def test_widerspruch_verhindert_das_ersetzen_bis_er_geklaert_ist(veroeffentlicht, termin, server, wahlen, nachfragen, meldungen):
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, 2)
    server.eintragen("termin_1", "Beta", 47, 36)
    server.eintragen("termin_2", "Beta", 48, 37)
    for _mal in range(2):
        wahlen.gezeigt.clear()
        desktop_web.termin_veroeffentlichen(tab)
        titel, text, _knoepfe = wahlen.gezeigt[-1]
        assert titel == "Nicht ersetzt" and "47/36" in text and "48/37" in text and "Trag unter „Ergebnisse eintragen“" in text
        assert list(server.termine) == ["termin_1", "termin_2"] and nachfragen.fenster == []
    _eintragen(conn, "Beta", 48, 36)
    desktop_web.termin_veroeffentlichen(tab)  # ohne Haken bleibt alles stehen
    assert list(server.termine) == ["termin_1", "termin_2"] and nachfragen.fenster[-1].windowTitle() == "Welcher Wert gilt?"
    nachfragen.antworten, texte = [{"Trümmerfeld"}], []
    nachfragen.dabei = lambda: texte.extend(_texte(nachfragen.fenster[-1]))
    wahlen.gezeigt.clear()
    wahlen.antworten = ["ersetzen"]
    desktop_web.termin_veroeffentlichen(tab)
    # Gefragt ist jetzt genug, das zweite Fenster zu denselben Werten entfällt. Die Schlussmeldung nennt sie noch einmal.
    assert [titel for titel, _text, _knoepfe in wahlen.gezeigt] == ["Schon veröffentlicht"]
    assert "verschwinden auch ihre abweichenden Werte" in "\n".join(texte)
    assert "47/36" in meldungen.information[-1][1] and "48/37" in meldungen.information[-1][1]
    assert list(server.termine) == ["termin_3"] == [_gemerkt(tab)]
    assert _werte(conn, "Beta") == (48, 36)
    # Beide Werte aus dem Web weichen, aber nur durch das ausdrückliche Ja.
    assert sorted(server.verloren) == [("termin_1", "Beta", (47, 36)), ("termin_2", "Beta", (48, 37))]
    server.verloren.clear()
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True and len(nachfragen.fenster) == 2


FRUEHER = "Früheren Termin löschen?"


@pytest.mark.parametrize("fremd", ["andere_kennung", "nur_geholt", "anderer_verein", "anderes_datum", "nicht_lesbar"])
def test_fremde_termine_werden_nie_von_selbst_geloescht(veroeffentlicht, termin, server, wahlen, meldungen, monkeypatch, fremd):
    """Sie werden genannt und bleiben, auch wenn schon einmal aus ihnen geholt wurde."""
    import copy
    tab = veroeffentlicht
    if fremd in ("andere_kennung", "nur_geholt"):
        meta, liste = copy.deepcopy(server.termine["termin_1"])
        server.termine["termin_2"] = ({**meta, "schema_name": "termin_2"}, liste)
        monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _t, termine, *_a: termine[-1])
        if fremd == "nur_geholt":
            assert desktop_web.ergebnisse_aus_web_holen(tab) is True and _gemerkt(tab) == "termin_2"
    else:
        _zusaetzlich(tab, wahlen, server, 2)
        feld, wert = {"anderer_verein": ("verein", "Nachbarverein"), "anderes_datum": ("datum", "2026-05-08"),
                      "nicht_lesbar": ("lesbar", False)}[fremd]
        server.termine["termin_2"][0][feld] = wert  # der gemerkte
    wahlen.gezeigt.clear()
    wahlen.antworten = ["ersetzen"]
    desktop_web.termin_veroeffentlichen(tab)
    text = wahlen.gezeigt[0][1]
    abweichend, unlesbar = fremd in ("anderer_verein", "anderes_datum"), fremd == "nicht_lesbar"
    assert ("Diesen Termin löscht das Programm nicht" in text) == (not abweichend)
    assert ([titel for titel, *_ in wahlen.gezeigt if titel == FRUEHER] == [FRUEHER]) == abweichend  # Vorgabe: stehen lassen
    assert ("Früher aus dieser Datei veröffentlicht, mit anderem Verein oder Datum:" in text) == abweichend
    assert ("Auf dem Server nicht lesbar:" in text) == unlesbar
    assert ("Außerdem im Web:" in text and "nicht belegen, dass du ihn auf diesem Rechner aus dieser Datei veröffentlicht hast" in text) == (not abweichend and not unlesbar)
    assert ("steht nichts Neues" in text) == (not unlesbar and fremd != "andere_kennung")
    if fremd != "andere_kennung":  # bekannt: Die Erfolgsmeldung verschweigt ihn nicht
        assert "Außerdem steht im Web noch:" in meldungen.information[-1][1]
    assert set(server.termine) == {"termin_2", "termin_3"} and server.geloescht == ["termin_1"] and _gemerkt(tab) == "termin_3"


def test_nur_fremde_termine_lassen_sich_nicht_ersetzen(veroeffentlicht, termin, server, wahlen):
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, 2)
    conn.execute("DELETE FROM web_eigen")
    conn.commit()
    desktop_web.termin_veroeffentlichen(tab)
    _titel, text, knoepfe = wahlen.gezeigt[0]
    assert knoepfe == ["Zusätzlich veröffentlichen", "Abbrechen"] and "Diese Termine löscht das Programm nicht" in text
    assert len(server.termine) == 2


def test_rueckfrage_sagt_wo_ohne_abgleich_das_web_gilt(veroeffentlicht, termin, server, wahlen, meldungen):
    tab, conn = veroeffentlicht, termin[0]
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert "weiß das Programm nicht" not in meldungen.fragen[-1][1]
    beta = next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Beta")
    conn.execute("DELETE FROM web_basis WHERE teilnehmer_id = ?", (beta,))
    conn.commit()
    server.eintragen("termin_1", "Beta", 30, 10)
    _eintragen(conn, "Beta", 48, 36)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    text = meldungen.fragen[-1][1]
    assert "Hier weiß das Programm nicht, was seit dem Veröffentlichen geändert wurde. Es gilt der Wert der Richter" in text
    assert "- Nr. 2 Beta" in text and "Alpha" not in text and "48/36 → 30/10" in text
    assert _werte(conn, "Beta") == (30, 10)


def test_ersetzen_nicht_wenn_etwas_nicht_ankam(veroeffentlicht, termin, server, wahlen):
    from db import delete_teilnehmer
    tab, conn = veroeffentlicht, termin[0]
    delete_teilnehmer(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha"))
    desktop_web.termin_veroeffentlichen(tab)
    titel, text, knoepfe = wahlen.gezeigt[1]
    assert titel == "Nicht ersetzt" and "Alpha" in text and "40/20" in text
    assert knoepfe == ["Zusätzlich veröffentlichen", "Abbrechen"]
    assert list(server.termine) == ["termin_1"] and _gemerkt(tab) == "termin_1"


# --- Welcher Web-Termin ist der eigene? (26.12.2026) ----------------------------------------------

def _status(conn, nachname, disqualifiziert=True, abbruch=False):
    from db import setze_ergebnis_status
    setze_ergebnis_status(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == nachname), disqualifiziert, abbruch)


def _ergebnis(conn, nachname):
    return get_ergebnis(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == nachname)) or {}


def _verein(conn, verein="Musterverein e.V.", datum="2027-05-08"):
    from db import set_veranstaltung
    set_veranstaltung(conn, verein=verein, ort="Musterstadt", datum=datum)


@pytest.fixture
def zweiter_rechner(qtbot, tmp_path, server):
    """Kopiert die Termin-Datei auf „einen zweiten Rechner“: anderer Pfad, also ohne dessen Einstellungen."""
    from db import init_db
    offen = []

    def kopieren(conn):
        pfad = str(tmp_path / f"rechner{len(offen) + 2}.sqlite")
        ziel = sqlite3.connect(pfad)
        conn.backup(ziel)
        ziel.close()
        offen.append(init_db(pfad))
        return _tab(qtbot, (offen[-1], pfad))

    yield kopieren
    for conn in offen:
        conn.close()


def _abbrechen_bei(server, monkeypatch, aufruf, wann):
    """Die nächste Anfrage dieser Art endet mit einem Fehler (nach: Sie kam an, nur die Antwort fehlt)."""
    monkeypatch.setattr(desktop_web, "_fehler_melden", lambda *_a: None)

    def stoerung(_n, name, w):
        if (name, w) == (aufruf, wann):
            server.stoerung = None
            raise web_sync.WebFehler("Zeit abgelaufen")

    server.stoerung = stoerung


def test_nach_dem_haken_wird_nach_allem_anderen_weiter_gefragt(veroeffentlicht, termin, server, wahlen, nachfragen):
    """Nur der Wert, der beim Haken zu sehen war, gilt als geklärt."""
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, 2)
    server.eintragen("termin_1", "Beta", 47, 36)
    server.eintragen("termin_2", "Beta", 48, 37)
    desktop_web.ergebnisse_aus_web_holen(tab)
    _eintragen(conn, "Beta", 48, 36)
    _eintragen(conn, "Alpha", 45, 30)  # hier geändert, im Web überall 40/20
    _status(conn, "Alpha")
    nachfragen.antworten = [{"Trümmerfeld"}]
    wahlen.antworten = ["ersetzen", "abbrechen"]
    wahlen.gezeigt.clear()
    desktop_web.termin_veroeffentlichen(tab)
    titel, text, _knoepfe = wahlen.gezeigt[-1]
    assert titel == "Im Web steht etwas anderes" and "Alpha" in text and "40/20" in text and "Beta" not in text
    assert "gelten nach dem Ersetzen auch im Web:\n- Nr. 1 Alpha" in text and "Disqualifikation: im Web nein" in text
    assert list(server.termine) == ["termin_1", "termin_2"]


# --- Bericht, den niemand gesehen hat (26.12.2026) ------------------------------------------------

class _Beendet(BaseException):
    """Das Programm wird hier beendet."""


@pytest.mark.parametrize("weg", ["oeffnen", "holen", "veroeffentlichen"])
def test_bericht_nach_programmende_beim_naechsten_mal(veroeffentlicht, termin, server, wahlen, berichte, monkeypatch, weg):
    from db import delete_teilnehmer
    tab, (conn, pfad) = veroeffentlicht, termin
    _eintragen(conn, "Alpha", 45, 30)
    server.eintragen("termin_1", "Beta", 30, 10)
    gelesen = []

    def ende(_dialog):
        raise _Beendet

    monkeypatch.setattr(WebBerichtDialog, "exec", ende)
    with pytest.raises(_Beendet):
        desktop_web.ergebnisse_aus_web_holen(tab)
    assert _werte(conn, "Alpha") == (40, 20)
    monkeypatch.setattr(WebBerichtDialog, "exec", lambda d: gelesen.append((d.kopf.text(), d.text_feld.toPlainText())) or 0)
    delete_teilnehmer(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Beta"))
    # Die Datei wird neu geöffnet; der Bericht steht in ihr, aber nicht in der Kopie für den Server.
    from db import init_db, kopie_zum_hochladen
    kopie_zum_hochladen(conn, f"{pfad}.kopie")
    kopie = sqlite3.connect(f"{pfad}.kopie")
    assert not kopie.execute("SELECT 1 FROM sqlite_master WHERE name = 'web_bericht'").fetchall()
    kopie.close()
    neu = init_db(pfad)
    try:
        tab.conn = neu
        {"oeffnen": lambda: desktop_web.offenen_bericht_zeigen(tab, neu), "holen": lambda: desktop_web.ergebnisse_aus_web_holen(tab),
         "veroeffentlichen": lambda: desktop_web.termin_veroeffentlichen(tab)}[weg]()
        kopf, text = gelesen[0]
        assert "war der Bericht nicht zu sehen" in kopf and "Für 1 Teilnehmer Ergebnisse übernommen." in kopf
        assert "hier 45/30, im Web 40/20" in text and "Beta" not in text
        assert all("war der Bericht nicht zu sehen" not in k for k, _text in gelesen[1:])
        assert neu.execute("SELECT COUNT(*) FROM web_bericht").fetchone()[0] == 0
        gelesen.clear()
        desktop_web.offenen_bericht_zeigen(tab, neu)
        assert gelesen == []
    finally:
        neu.close()
        tab.conn = conn


def test_bericht_bleibt_wenn_das_programm_in_seinem_fenster_endet(veroeffentlicht, termin, berichte, monkeypatch):
    """Erst das geschlossene Fenster zählt als gesehen, auch beim nachgeholten Bericht."""
    tab, conn = veroeffentlicht, termin[0]
    zeigen = WebBerichtDialog.exec

    def ende(_dialog):
        raise _Beendet

    monkeypatch.setattr(WebBerichtDialog, "exec", ende)
    with pytest.raises(_Beendet):
        desktop_web.ergebnisse_aus_web_holen(tab)
    with pytest.raises(_Beendet):
        desktop_web.offenen_bericht_zeigen(tab, conn)
    monkeypatch.setattr(WebBerichtDialog, "exec", zeigen)
    desktop_web.offenen_bericht_zeigen(tab, conn)
    assert len(berichte) == 1 and "Trümmerfeld: 40/20" in berichte[0].text_feld.toPlainText()


# --- Ein eigener Termin ist nicht mehr im Web (26.12.2026) ----------------------------------------

def _verschwunden(meldungen):
    return [text for titel, text in meldungen.information if titel == "Nicht mehr im Web"]


@pytest.mark.parametrize("weg", ["holen", "veroeffentlichen"])
def test_anderer_rechner_hat_den_termin_ersetzt(
        veroeffentlicht, termin, server, meldungen, wahlen, berichte, zweiter_rechner, monkeypatch, weg):
    from PySide6.QtCore import QSettings

    from db import eigene_termine
    tab, conn = veroeffentlicht, termin[0]
    dort = zweiter_rechner(conn)
    hier_einstellungen = desktop_web._einstellungen
    ini = QSettings(f"{dort.aktueller_pfad}.ini", QSettings.IniFormat)
    monkeypatch.setattr(desktop_web, "_einstellungen", lambda: ini)
    _eingerichtet()
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _t, termine, *_a: termine[0])
    wahlen.antworten = ["ersetzen"]
    desktop_web.termin_veroeffentlichen(dort)
    assert list(server.termine) == ["termin_2"] and _verschwunden(meldungen) == [] and _werte(dort.conn, "Alpha") == (40, 20)
    server.verloren.clear()  # verglichen wird dort mit der Datei dieses Rechners
    monkeypatch.setattr(desktop_web, "_einstellungen", hier_einstellungen)
    wahlen.gezeigt.clear()
    if weg == "holen":
        desktop_web.ergebnisse_aus_web_holen(tab)
    else:
        desktop_web.termin_veroeffentlichen(tab)
    text, = _verschwunden(meldungen)
    assert "- Musterverein, Musterstadt, 08.05.2027, veröffentlicht am 08.05.2027 um 09:01 Uhr" in text
    assert "ein anderer Rechner ersetzt" in text and "auch die anderen Termine" in text
    for _mal in range(2):  # nur einmal, und es sperrt nichts
        desktop_web.ergebnisse_aus_web_holen(tab)
        desktop_web.termin_veroeffentlichen(tab)
    assert len(_verschwunden(meldungen)) == 1
    assert "termin_2" in server.termine and eigene_termine(conn)


def test_viele_verschwundene_termine(veroeffentlicht, termin, server, meldungen):
    conn = termin[0]
    server_kennung = conn.execute("SELECT server FROM web_eigen").fetchone()[0]
    with conn:
        for n in range(24):
            conn.execute("INSERT INTO web_eigen VALUES (?, ?, ?)", (f"k{n}", server_kennung, f"Verein {n}\nzweite Zeile"))
    desktop_web.ergebnisse_aus_web_holen(veroeffentlicht)
    text, = _verschwunden(meldungen)
    assert "- Verein 0 zweite Zeile\n" in text and text.count("\n- ") == 20 and "\nund 4 weitere\n" in text


@pytest.mark.parametrize("ablauf", [desktop_web.termin_veroeffentlichen, desktop_web.ergebnisse_aus_web_holen])
@pytest.mark.parametrize("wann", ["vorher", "mittendrin"])
def test_unlesbare_angabe_wird_gemeldet(veroeffentlicht, termin, server, meldungen, wahlen, berichte, ablauf, wann):
    """Eine verständliche Meldung statt eines Programmfehlers; hochgeladen, geholt oder gelöscht wird nichts."""
    def unlesbar(*_a):
        datei = sqlite3.connect(termin[1])  # eigene Verbindung: „mittendrin“ läuft im Hintergrund-Thread
        with datei:
            datei.execute("UPDATE teilnehmer SET nachname = CAST(x'eda080' AS TEXT) WHERE startnummer = 2")
        datei.close()
    if wann == "vorher":
        unlesbar()
    else:
        server.stoerung = lambda nummer, _aufruf, stelle: unlesbar() if (nummer, stelle) == (1, "nach") else None
    assert not ablauf(veroeffentlicht)
    (titel, text), = meldungen.critical
    assert titel == "Datenbankfehler" and ("lassen sich nicht lesen" if wann == "vorher" else "Der Vorgang ist abgebrochen") in text
    assert (server.zaehler == 0) == (wann == "vorher") and list(server.termine) == ["termin_1"] and not berichte


def test_selbst_geloescht_ist_kein_hinweis(veroeffentlicht, termin, server, meldungen, wahlen, zweiter_rechner, monkeypatch):
    """Auch nicht, wenn die Bestätigung fehlt, das Programm danach endet oder eine Sicherung von vorher eingespielt wird."""
    tab, conn = veroeffentlicht, termin[0]
    sicherung = zweiter_rechner(conn)
    sicherung.aktueller_pfad = tab.aktueller_pfad  # eingespielt: derselbe Ort
    monkeypatch.setattr(desktop_web, "_basis_vergessen", lambda *_a: None)  # so weit kam das Programm nicht mehr
    wahlen.antworten = ["ersetzen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == ["termin_2"]
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _t, termine, *_a: termine[0])
    for wer in (tab, sicherung):
        desktop_web.ergebnisse_aus_web_holen(wer)
        desktop_web.termin_veroeffentlichen(wer)
    assert _verschwunden(meldungen) == []


def test_andere_kopie_auf_demselben_rechner_hat_ersetzt(veroeffentlicht, termin, server, meldungen, wahlen, zweiter_rechner, monkeypatch):
    """Die ersetzende Datei bekommt keinen Hinweis, die andere Kopie genau einen, ohne Verdacht auf einen anderen Rechner."""
    tab, kopie = veroeffentlicht, zweiter_rechner(termin[0])
    wahlen.antworten = ["ersetzen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == ["termin_2"]
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _t, termine, *_a: termine[0])
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _verschwunden(meldungen) == []
    for _mal in range(2):
        desktop_web.ergebnisse_aus_web_holen(kopie)
        desktop_web.ergebnisse_aus_web_holen(tab)
    text, = _verschwunden(meldungen)
    assert desktop_web._geloescht_aus(server.kennung("termin_1")) == {desktop_web._datei_kennung(tab.aktueller_pfad)}
    assert "Er wurde auf diesem Rechner ersetzt: aus einer anderen Kopie dieser Datei oder, als sie noch anders hieß" in text and "anderer Rechner" not in text


@pytest.mark.parametrize("eigene", [True, False])
def test_anderer_stand_der_web_version(veroeffentlicht, termin, server, meldungen, monkeypatch, eigene):
    """Zwei Stände der Web-Version unter derselben Adresse: Der Termin steht nur im anderen."""
    tab, stand_2 = veroeffentlicht, dict(server.termine)
    desktop_web.ergebnisse_aus_web_holen(tab)
    monkeypatch.setattr(desktop_web.desktop_container, "ist_eigene_adresse", lambda _a: eigene)
    monkeypatch.setattr(desktop_web.desktop_container, "web_stand_lesen", lambda *_a: None)
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda *_a: None)
    server.termine = {"termin_7": ({**stand_2["termin_1"][0], "schema_name": "termin_7"}, stand_2["termin_1"][1])}
    desktop_web.ergebnisse_aus_web_holen(tab)
    text, = _verschwunden(meldungen)
    assert ("Vielleicht steht er in einem anderen Stand der Web-Version auf diesem Rechner." in text) == eigene
    assert "anderer Rechner" in text
    server.termine = stand_2  # zurück: alles wie vorher
    assert desktop_web.ergebnisse_aus_web_holen(tab) and len(_verschwunden(meldungen)) == 1


def test_vermerk_ohne_datei_ist_kein_hinweis(veroeffentlicht, termin, server, meldungen, monkeypatch):
    tab = veroeffentlicht
    desktop_web.ergebnisse_aus_web_holen(tab)
    desktop_web._kennung_merken(desktop_web._SELBST_GELOESCHT, server.kennung("termin_1"))
    server.termine.clear()
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _verschwunden(meldungen) == []


@pytest.mark.parametrize("fehler", [ValueError, KeyError, sqlite3.OperationalError])
def test_schlussmeldung_erscheint_trotz_lesefehler(monkeypatch, fehler):
    def kaputt(*_a):
        raise fehler("x")
    monkeypatch.setattr(desktop_web, "abweichungen_text", kaputt)
    monkeypatch.setattr(desktop_web, "fehler_protokollieren", lambda _f: None)
    a = desktop_web.Abweichung("Nr. 1 Alpha – Trümmerfeld: im Web 30/10, hier 40/20")
    assert desktop_web._anders_zeilen(None, [a, a]) == [a.text]


def test_nicht_geloeschter_termin_verschwindet_spaeter(veroeffentlicht, termin, server, meldungen, wahlen, monkeypatch):
    """Dieser Rechner wollte ihn löschen, er blieb aber stehen. Löscht ihn dann jemand anders, kommt der Hinweis."""
    tab = veroeffentlicht
    desktop_web._loeschen_merken(server.kennung("termin_1"), tab.aktueller_pfad)
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _verschwunden(meldungen) == []
    neuer = {**server.termine["termin_1"][0], "schema_name": "termin_2"}
    server.termine = {"termin_2": (neuer, server.termine["termin_1"][1])}
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda *_a: None)
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert len(_verschwunden(meldungen)) == 1


@pytest.mark.parametrize("weg", ["start", "wechsel"])
def test_bericht_erscheint_beim_oeffnen_im_hauptfenster(qtbot, termin, tmp_path, monkeypatch, weg):
    import app
    from db import bericht_merken, init_db

    conn, pfad = termin
    ziel = tmp_path / "ziel.sqlite"
    neu = init_db(str(ziel))
    tid = _teilnehmer_anlegen(neu, nachname="Alpha")
    bericht_merken(neu, tid, {"ersetzt": ["Nr. 1 Alpha – Trümmerfeld: 40/20 → 47/36"], "aktualisiert": ["ja"]})
    neu.commit()
    neu.close()
    gelesen = []
    monkeypatch.setattr(WebBerichtDialog, "exec", lambda d: gelesen.append(d.text_feld.toPlainText()) or 0)
    monkeypatch.setattr(app.HauptFenster, "laufwerk_hinweis_zeigen", lambda _f: None)
    if weg == "wechsel":
        fenster = app.HauptFenster(conn, pfad)
        qtbot.addWidget(fenster)
        monkeypatch.setattr(app, "StartDialog", lambda *_a, **_k: SimpleNamespace(
            pfad=str(ziel), demo_angefordert=False, exec=lambda: QDialog.Accepted))
        fenster._termin_wechseln()
    else:
        fenster = _programm_starten(qtbot, monkeypatch, app, str(ziel))
    assert len(gelesen) == 1 and "40/20 → 47/36" in gelesen[0]
    assert fenster.conn.execute("SELECT COUNT(*) FROM web_bericht").fetchone()[0] == 0
    fenster.conn.close()


def _programm_starten(qtbot, monkeypatch, app, pfad):
    """main() mit der Qt-Anwendung des Tests; ohne alles, was über den Test hinaus wirkt."""
    echt, fenster = QApplication.instance(), []

    class Anwendung:
        aboutToQuit = SimpleNamespace(connect=lambda _f: None)

        def __new__(cls, *argumente):
            return super().__new__(cls)

        def __getattr__(self, name):
            return getattr(echt, name)

        def exec(self):
            for _ in range(5):
                QApplication.processEvents()
            return 0

        instance, primaryScreen = staticmethod(QApplication.instance), staticmethod(QApplication.primaryScreen)

    monkeypatch.setattr(app, "QApplication", Anwendung)
    for name in ("absturzprotokoll_einrichten", "laufkennung_setzen", "meldungsfenster_als_klartext", "fehlerfenster_einrichten",
                 "qt_meldungen_protokollieren", "deutsche_qt_texte_laden", "_darstellung_anwenden", "demo_reste_aufraeumen",
                 "sitzungsende_einrichten"):
        monkeypatch.setattr(app, name, lambda *_a, **_k: None)
    monkeypatch.setattr(app, "zweitstart_pruefen", lambda: True)
    monkeypatch.setattr(app, "_startdialog_schleife", lambda: pfad)
    monkeypatch.setattr(app, "_fenster_maximiert_zeigen", lambda f: (fenster.append(f), qtbot.addWidget(f)))
    monkeypatch.setattr(app.HauptFenster, "auto_sicherung_anlegen", lambda _f: None)
    assert app.main() == 0
    return fenster[0]


@pytest.mark.parametrize("fall", ["neuer Server", "andere Adresse", "ältere Web-Version", "keine Liste"])
def test_kein_hinweis_wenn_nicht_feststeht_dass_er_fehlt(veroeffentlicht, termin, server, meldungen, wahlen, monkeypatch, tresor, fall):
    tab = veroeffentlicht
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _t, termine, *_a: None)
    if fall == "neuer Server":
        desktop_web.zuordnungen_vergessen(ADRESSE)
        del server.termine["termin_1"]
    elif fall == "andere Adresse":
        desktop_web.einstellungen_speichern(WebEinstellungen("https://andere.example.org", "admin", FINGERABDRUCK))
        tresor["https://andere.example.org"] = "pw"
        del server.termine["termin_1"]
    elif fall == "ältere Web-Version":
        server.termine["termin_9"] = ({**server.termine.pop("termin_1")[0], "schema_name": "termin_9"}, [])
        server.aelter = True
    else:
        del server.termine["termin_1"]
        _abbrechen_bei(server, monkeypatch, "termine", "vor")
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _verschwunden(meldungen) == []


@pytest.mark.parametrize("abbruch", [None, "vor"])
def test_termin_eines_anderen_rechners_gilt_nie_als_eigener(
        qtbot, termin, server, meldungen, sicherungen, berichte, wahlen, monkeypatch, zweiter_rechner, abbruch):
    """Beide haben dieselbe Datei. Hier kam das Hochladen nie an, der andere Rechner hat veröffentlicht: gleiche Starter, gleicher
    Verein, gleiches Datum. Trotzdem ist es nicht der Termin dieses Rechners."""
    from db import eigene_termine, uploads_lesen
    conn, _pfad = termin
    _veranstaltung(conn)
    _teilnehmer_anlegen(conn, nachname="Alpha", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Beta", startnummer=2)
    hier, dort = _tab(qtbot, termin), zweiter_rechner(conn)
    _status(conn, "Alpha")
    conn.execute("UPDATE ergebnisse SET notiz_truemmerfeld = 'nur hier'")
    conn.commit()
    if abbruch:
        _abbrechen_bei(server, monkeypatch, "hochladen", "vor")
        desktop_web.termin_veroeffentlichen(hier)
        assert server.termine == {} and len(uploads_lesen(conn)) == 1
    desktop_web.termin_veroeffentlichen(dort)
    server.eintragen("termin_1", "Beta", 30, 10)
    # Veröffentlichen: Die Rückfrage sagt, woran er erkannt ist; Vorgabe „Abbrechen“.
    desktop_web.termin_veroeffentlichen(hier)
    titel, text, _knoepfe = wahlen.gezeigt[-1]
    assert titel == "Schon veröffentlicht" and "kann von einem anderen Rechner stammen" in text
    assert list(server.termine) == ["termin_1"] and eigene_termine(conn) == set() and _gemerkt(hier) is None
    # Holen: Der Nutzer wählt den Termin, und die Rückfrage sagt, dass das Web gilt. Was nur hier steht, bleibt.
    gewaehlt = []
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _t, termine, *_a: gewaehlt.append(1) or termine[0])
    fragen = []
    monkeypatch.setattr(desktop_web.RollMeldung, "exec", lambda m: _ist_ja_nein(m) and meldungen.exec(m) or (
        fragen.append(m.text()) or setattr(m, "gewaehlt", m.vorgabe) or 1))
    assert desktop_web.ergebnisse_aus_web_holen(hier) is True and gewaehlt == [1] and fragen == []
    text = meldungen.fragen[-1][1]
    assert "Für 1 Teilnehmer steht dort etwas Neues." in text and "überschrieben" not in text  # ersetzt wird nichts
    assert "gelöscht" not in text
    assert _ergebnis(conn, "Alpha")["disqualifiziert"] and _ergebnis(conn, "Alpha")["notiz_truemmerfeld"] == "nur hier"
    text = berichte[-1].text_feld.toPlainText()
    assert "Steht nur in deiner Datei und bleibt." in text and "Vielleicht hat ein Richter es dort entfernt. Dann lösch es hier selbst:" in text
    assert "Disqualifikation: ja" in text and "Notiz Trümmerfeld: „nur hier“" in text
    assert _werte(conn, "Beta") == (30, 10)
    # Veröffentlichen mit Holen: Es bleibt weiter, und danach steht es auch im Web.
    monkeypatch.setattr(desktop_web.RollMeldung, "exec", lambda m: setattr(m, "gewaehlt", "ersetzen") or 1)
    desktop_web.termin_veroeffentlichen(hier)
    assert list(server.termine) == ["termin_2"]
    assert _ergebnis(conn, "Alpha")["disqualifiziert"] and _ergebnis(conn, "Alpha")["notiz_truemmerfeld"] == "nur hier"
    assert next(t["ergebnis"] for t in server.termine["termin_2"][1] if t["nachname"] == "Alpha")["disqualifiziert"] == 1


def test_anderer_status_im_web_ohne_abgleich_steht_neben_dem_hier(
        qtbot, termin, server, meldungen, sicherungen, berichte, wahlen, monkeypatch, zweiter_rechner):
    """Disqualifikation hier, Abbruch im Web: Beides zugleich ist zulässig, also geht nichts verloren."""
    conn, _pfad = termin
    _veranstaltung(conn)
    _teilnehmer_anlegen(conn, nachname="Alpha", startnummer=1)
    hier, dort = _tab(qtbot, termin), zweiter_rechner(conn)
    desktop_web.termin_veroeffentlichen(dort)
    _status(conn, "Alpha")
    server.eintragen("termin_1", "Alpha", abbruch=1, abbruch_grund="krankheit")
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _t, termine, *_a: termine[0])
    assert desktop_web.ergebnisse_aus_web_holen(hier) is True
    e = _ergebnis(conn, "Alpha")
    assert (e["disqualifiziert"], e["abbruch"], e["abbruch_grund"]) == (1, 1, "krankheit")
    text = berichte[-1].text_feld.toPlainText()
    assert "Alpha, Max – Disqualifikation: ja" in text and "disqualifiziert → " in text and "Krankheit" in text


@pytest.mark.parametrize("wahl", [None, "ersetzen", "ersetzen_mit_eintrag"])
def test_einzelner_termin_ohne_nachweis_nur_nach_ausdruecklichem_ja_ersetzt(
        qtbot, termin, server, meldungen, sicherungen, berichte, wahlen, monkeypatch, zweiter_rechner, wahl):
    """Marco 26.12.2026: erst holen, dann geprüft löschen. Auch wenn schon daraus geholt wurde, ist es kein eigener Termin."""
    from db import eigene_termine
    conn, _pfad = termin
    _veranstaltung(conn)
    _teilnehmer_anlegen(conn, nachname="Alpha", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Beta", startnummer=2)
    hier, dort = _tab(qtbot, termin), zweiter_rechner(conn)
    desktop_web.termin_veroeffentlichen(dort)
    server.eintragen("termin_1", "Beta", 30, 10)
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _t, termine, *_a: termine[0])
    assert desktop_web.ergebnisse_aus_web_holen(hier) and _gemerkt(hier) == "termin_1" and eigene_termine(conn) == set()
    server.eintragen("termin_1", "Alpha", 40, 20)
    if wahl:
        wahlen.antworten = ["ersetzen", "abbrechen"]  # „Inzwischen wurde etwas eingetragen“: Später
    if wahl == "ersetzen_mit_eintrag":  # ein Richter trägt ein, nachdem geholt ist
        def eintrag(_n, name, wann):
            if (name, wann) == ("hochladen", "nach"):
                server.stoerung = None
                server.eintragen("termin_1", "Alpha", 47, 36)
        server.stoerung = eintrag
    wahlen.gezeigt.clear()
    desktop_web.termin_veroeffentlichen(hier)
    titel, text, _knoepfe = wahlen.gezeigt[0]
    assert titel == "Schon veröffentlicht" and "Er kann von einem anderen Rechner stammen" in text and "Beim Ersetzen wird er gelöscht" in text
    assert "veröffentlicht am 08.05.2027 um 09:01 Uhr" in text
    if wahl == "ersetzen":
        assert list(server.termine) == ["termin_2"]
    else:
        assert "termin_1" in server.termine and "termin_1" not in server.geloescht
    assert _werte(conn, "Alpha") == ((40, 20) if wahl else (None, None)) or wahl == "ersetzen_mit_eintrag"


def test_kopie_der_datei_samt_vormerkung_auf_dem_zweiten_rechner(
        veroeffentlicht, termin, server, wahlen, monkeypatch, zweiter_rechner):
    """Beim Ersetzen fehlt die Bestätigung, die Datei geht so auf den zweiten Rechner. Der erkennt beide Termine als aus dieser
    Datei, räumt aber nichts ohne Rückfrage weg. Das tut nur der Rechner, der das Ersetzen begonnen hat."""
    from db import eigene_termine
    tab, conn = veroeffentlicht, termin[0]
    _abbrechen_bei(server, monkeypatch, "holen", "vor")
    echt, server.stoerung = server.stoerung, None

    def erst_nach_dem_hochladen(n, name, w):
        if "termin_2" in server.termine:
            echt(n, name, w)

    server.stoerung = erst_nach_dem_hochladen
    wahlen.antworten = ["ersetzen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert set(server.termine) == {"termin_1", "termin_2"} and _gemerkt(tab) == "termin_1"
    dort = zweiter_rechner(conn)
    wahlen.gezeigt.clear()
    wahlen.antworten = ["abbrechen"]
    desktop_web.termin_veroeffentlichen(dort)
    assert "schon 2 Termine" in wahlen.gezeigt[0][1] and set(server.termine) == {"termin_1", "termin_2"} and server.geloescht == []
    assert eigene_termine(dort.conn) == {server.kennung("termin_1"), server.kennung("termin_2")}
    wahlen.antworten = ["abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == ["termin_1"] and server.geloescht == ["termin_2"]


def test_zweimal_abgebrochen_beide_termine_wiedererkannt(
        qtbot, termin, server, meldungen, sicherungen, berichte, wahlen, monkeypatch):
    from db import eigene_termine, uploads_lesen
    conn, _pfad = termin
    _veranstaltung(conn)
    _teilnehmer_anlegen(conn, nachname="Alpha", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Beta", startnummer=2)
    tab = _tab(qtbot, termin)
    _abbrechen_bei(server, monkeypatch, "hochladen", "nach")
    desktop_web.termin_veroeffentlichen(tab)
    wahlen.antworten = ["zusaetzlich"]
    _abbrechen_bei(server, monkeypatch, "hochladen", "nach")
    desktop_web.termin_veroeffentlichen(tab)
    assert set(server.termine) == {"termin_1", "termin_2"} and len(uploads_lesen(conn)) == 1
    server.eintragen("termin_1", "Alpha", 40, 20)
    server.eintragen("termin_2", "Beta", 30, 10)
    wahlen.antworten = ["ersetzen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == ["termin_3"] and uploads_lesen(conn) == [] and eigene_termine(conn) == {server.kennung("termin_3")}
    assert _werte(conn, "Alpha") == (40, 20) and _werte(conn, "Beta") == (30, 10)


def test_aeltere_web_version_ordnet_nichts_von_selbst_zu(
        qtbot, termin, server, meldungen, sicherungen, berichte, wahlen, monkeypatch):
    """Sie nennt keine Kennung: Nach einer verlorenen Antwort fragt das Programm, statt zu raten."""
    from db import eigene_termine
    server.aelter = True
    conn, _pfad = termin
    _veranstaltung(conn)
    _teilnehmer_anlegen(conn, nachname="Alpha", startnummer=1)
    tab = _tab(qtbot, termin)
    _abbrechen_bei(server, monkeypatch, "hochladen", "nach")
    desktop_web.termin_veroeffentlichen(tab)
    desktop_web.termin_veroeffentlichen(tab)
    assert "kann von einem anderen Rechner stammen" in wahlen.gezeigt[-1][1] and _gemerkt(tab) is None and eigene_termine(conn) == set()
    assert "Wann er veröffentlicht wurde, sagt diese Web-Version nicht." not in wahlen.gezeigt[-1][1]
    del server.termine["termin_1"][0]["veroeffentlicht"]
    desktop_web.termin_veroeffentlichen(tab)
    assert "Wann er veröffentlicht wurde, sagt diese Web-Version nicht." in wahlen.gezeigt[-1][1]
    assert list(server.termine) == ["termin_1"]


@pytest.mark.parametrize("ende", ["veroeffentlichen", "holen"])
def test_verein_berichtigt_waehrend_zwei_eigene_termine_da_sind(veroeffentlicht, termin, server, meldungen, wahlen, ende):
    """Beim Ersetzen trägt je ein Richter im alten und im neuen ein, beide bleiben. Danach wird der Verein berichtigt: Die
    Eintragung im alten geht nicht unter, und Erfolg meldet das Programm erst, wenn sie geholt oder zurückgestellt ist."""
    tab, conn = veroeffentlicht, termin[0]

    def stoerung(_n, name, w):
        if (name, w) == ("loeschen", "vor") and not server.geloescht and server.stoerung:
            server.stoerung = None
            server.eintragen("termin_1", "Alpha", 47, 36)
            server.eintragen("termin_2", "Beta", 33, 22)

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert set(server.termine) == {"termin_1", "termin_2"}
    assert "holt aus allen" not in meldungen.warning[-1][1] and "sieht nach, was im Web steht" in meldungen.warning[-1][1]
    _verein(conn)
    server.termine["termin_2"][0]["verein"] = "Musterverein e.V."  # der neue trägt schon den neuen Namen
    desktop_web.zuordnung_speichern(ADRESSE, tab.aktueller_pfad, "termin_2")
    wahlen.gezeigt.clear()
    meldungen.information.clear()
    if ende == "holen":
        assert desktop_web.ergebnisse_aus_web_holen(tab) is False  # Vorgabe „Abbrechen“
        assert wahlen.gezeigt[0][0] == "Noch nicht geholt" and "47/36" in wahlen.gezeigt[0][1]
        wahlen.antworten = ["mit"]
        assert desktop_web.ergebnisse_aus_web_holen(tab) is True
        assert _werte(conn, "Alpha") == (47, 36) and _werte(conn, "Beta") == (33, 22)
        return
    wahlen.antworten = ["ersetzen", "abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    text = wahlen.gezeigt[0][1]
    assert "Früher aus dieser Datei veröffentlicht, mit anderem Verein oder Datum:" in text
    assert "Dort stehen Eintragungen, die noch nicht geholt sind" in text
    assert wahlen.gezeigt[1][0] == "Noch nicht geholt" and "47/36" in wahlen.gezeigt[1][1]
    assert meldungen.information == [] and set(server.termine) == {"termin_1", "termin_2"}
    wahlen.antworten = ["ersetzen", "mit"]
    desktop_web.termin_veroeffentlichen(tab)
    assert _werte(conn, "Alpha") == (47, 36) and _werte(conn, "Beta") == (33, 22)
    assert set(server.termine) == {"termin_1", "termin_3"} and server.geloescht == ["termin_2"]  # Vorgabe: Stehen lassen
    assert "Außerdem steht im Web noch:" in meldungen.information[-1][1] and "bleibt stehen, wie du wolltest" in meldungen.information[-1][1]
    assert "nicht alles ersetzt" not in meldungen.information[-1][1]


@pytest.mark.parametrize("was", ["verein", "datum"])
def test_einzelner_termin_mit_anderem_verein_oder_datum_wird_genannt(veroeffentlicht, termin, server, wahlen, meldungen, was):
    """Vielleicht dient die Datei als Vorlage für die nächste Prüfung: nennen, was dort noch liegt, und nichts löschen."""
    tab, conn = veroeffentlicht, termin[0]
    _verein(conn) if was == "verein" else _verein(conn, "Musterverein", "2027-06-01")
    wahlen.antworten = ["zusaetzlich"]
    desktop_web.termin_veroeffentlichen(tab)
    _titel, text, knoepfe = wahlen.gezeigt[0]
    assert knoepfe == ["Zusätzlich veröffentlichen", "Erst Ergebnisse holen, dann ersetzen", "Abbrechen"]
    assert "steht zu dieser Datei schon ein Termin" in text
    assert "Vielleicht gehört er zu einer früheren Prüfung. Bevor das Programm ihn löscht, fragt es dich noch einmal." in text
    assert "noch nicht geholt sind" in text
    assert set(server.termine) == {"termin_1", "termin_2"} and server.geloescht == []
    assert "fragt, wo es nicht sicher ist" in meldungen.warning[-1][1] and "durch einen einzigen" not in meldungen.warning[-1][1]


# --- Früherer Termin aus dieser Datei, mit anderem Verein oder Datum (Marco 26.12.2026) -------------

ANGABEN = {"verein": ("Musterverein e.V.", "2027-05-08"), "datum": ("Musterverein", "2027-06-01"),
           "beides": ("Musterverein e.V.", "2027-06-01")}


@pytest.mark.parametrize("wahl", ["loeschen", None])
@pytest.mark.parametrize("weiterer", [False, True])
@pytest.mark.parametrize("was", ANGABEN)
def test_frueherer_termin_wird_nur_nach_eigener_frage_geloescht(
        veroeffentlicht, termin, server, wahlen, meldungen, was, weiterer, wahl):
    """Erst holen, dann hochladen, dann geprüft löschen. `weiterer`: Ein neuerer mit den jetzigen Angaben steht auch schon da."""
    tab, conn = veroeffentlicht, termin[0]
    verein, datum = ANGABEN[was]
    _verein(conn, verein, datum)
    if weiterer:
        wahlen.antworten = ["zusaetzlich"]
        desktop_web.termin_veroeffentlichen(tab)
        wahlen.gezeigt.clear()
    wahlen.antworten = ["ersetzen", "mit", *([wahl] if wahl else [])]
    desktop_web.termin_veroeffentlichen(tab)
    titel, text, knoepfe = wahlen.gezeigt[-1]
    assert [t for t, *_ in wahlen.gezeigt if t != "Ergebnisse der Richter holen"] == ["Schon veröffentlicht", "Noch nicht geholt", FRUEHER]
    assert knoepfe == ["Im Web löschen", "Stehen lassen"] and "Alles, was dort eingetragen ist, steht in deiner Datei." in text
    assert "Im Web: Musterverein, Musterstadt, 08.05.2027, veröffentlicht am 08.05.2027 um 09:01 Uhr\n" in text
    assert f"Deine Datei: {verein}, Musterstadt, {'.'.join(reversed(datum.split('-')))}\n" in text
    assert "Hast du die Datei weiterverwendet, kann er zu einer früheren Prüfung gehören." in text
    assert _werte(conn, "Alpha") == (40, 20)
    neu = "termin_3" if weiterer else "termin_2"
    assert set(server.termine) == ({neu} if wahl else {"termin_1", neu}) and _gemerkt(tab) == neu
    ende = meldungen.information[-1]
    assert ende[0] == ("Termin ersetzt" if wahl or weiterer else "Veröffentlicht")
    assert ("Musterverein, Musterstadt, 08.05.2027, veröffentlicht am 08.05.2027 um 09:01 Uhr: bleibt stehen, wie du wolltest"
            in ende[1]) == (not wahl)
    assert [w for w in meldungen.warning if "Web" in w[0]] == []


def test_meldung_nach_dem_loeschen_eines_frueheren_mit_anderen_werten(veroeffentlicht, termin, server, wahlen, meldungen):
    """Der Nutzer löscht ihn, obwohl Werte abweichen: Dann stehen nicht alle Ergebnisse daraus in der Datei."""
    from db import eintragen_ergebnis
    tab, conn = veroeffentlicht, termin[0]
    assert desktop_web.ergebnisse_aus_web_holen(tab)
    eintragen_ergebnis(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha"), "Trümmerfeld", 45, 30)
    _verein(conn)
    wahlen.antworten = ["ersetzen", "loeschen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert wahlen.gezeigt[-1][0] == FRUEHER and "hier 45/30" in wahlen.gezeigt[-1][1] and list(server.termine) == ["termin_2"]
    ende = meldungen.information[-1][1]
    assert "Seine übrigen Ergebnisse sind in deiner Datei und im neuen Termin." in ende
    assert "den aus dem Web gibt es nicht mehr:\n- Nr. 1 Alpha" in ende and "im Web 40/20" in ende and "hier 45/30" in ende
    server.verloren.clear()


def test_frueherer_termin_nennt_alle_abweichenden_werte(veroeffentlicht, termin, server, wahlen, meldungen):
    """Mehr als zehn, mit langen Notizen: Nach dem Löschen stünden sie sonst nirgends mehr."""
    from db import ALLE_DISZIPLINEN, setze_notiz
    tab, conn = veroeffentlicht, termin[0]
    anfang = "Hund arbeitet ruhig und systematisch, sucht in engen Bahnen und bleibt am Leinenende. " * 4
    for name in ("Alpha", "Beta"):
        server.eintragen("termin_1", name, **{s: 11 for spalten in DISZIPLIN_SPALTEN.values() for s in spalten},
                         **{s: f"{anfang}{name} {d} im Web." for d, s in NOTIZ_SPALTEN.items()})
    assert desktop_web.ergebnisse_aus_web_holen(tab)
    for t in list_teilnehmer(conn):
        for d in ALLE_DISZIPLINEN:
            eintragen_ergebnis(conn, t["id"], d, 22, 22)
            setze_notiz(conn, t["id"], d, f"{anfang}{t['nachname']} {d} hier.")
    _verein(conn)
    wahlen.antworten = ["ersetzen", "loeschen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert wahlen.gezeigt[-1][0] == FRUEHER and list(server.termine) == ["termin_2"]
    titel, ende = meldungen.information[-1]
    assert titel == "Termin ersetzt"
    for text in (wahlen.gezeigt[-1][1], ende):
        assert text.count("\n- Nr. ") == 12 and "weitere" not in text
        for name in ("Alpha", "Beta"):
            for d in ALLE_DISZIPLINEN:
                assert f"{anfang}{name} {d} im Web." in text and f"{anfang}{name} {d} hier." in text
    server.verloren.clear()  # nur nach dem ausdrücklichen Ja


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
def test_viele_lange_notizen_rollen_in_jedem_fenster(qtbot, darstellung_speicher, stufe):
    """Der Text rollt, statt dass das Fenster aus dem Bildschirm wächst; Knöpfe im Bild, kein HTML, nichts abgeschnitten."""
    import desktop_darstellung
    from PySide6.QtWidgets import QPlainTextEdit, QScrollArea
    from db import ImportBericht, Widerspruch
    qapp = QApplication.instance()
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(qapp)
    lang = ("Hund arbeitet <b>ruhig</b> & systematisch. " * 12)[:490]
    fragen = [Widerspruch(n, f"Nr. {n} Muster, Ina", "notiz:Trümmerfeld", (lang + "hier",), (("Termin 1", (lang + "eins",)), ("Termin 2", (lang + "zwei",))))
              for n in range(1, 13)]
    zeilen = [f.text for f in fragen]
    assert all(z.count(lang) == 3 for z in zeilen)
    bericht = ImportBericht(aktualisiert=12, ohne_startnummer_uebersprungen=[], nicht_gefunden=[], beide_geaendert=zeilen, widersprueche=zeilen)
    dialoge = [desktop_web.FragenDialog(None, fragen, ersetzen=True), WebBerichtDialog(None, bericht),
               desktop_web.RollMeldung(None, "Früheren Termin löschen?", "\n".join(f"- {z}" for z in zeilen),
                                       [("abbrechen", "Stehen lassen"), ("loeschen", "Im Web löschen")], warnung=True)]
    frei = qapp.primaryScreen().availableGeometry()
    for dialog in dialoge:
        qtbot.addWidget(dialog)
        dialog.show()
        qapp.processEvents()
        assert dialog.width() <= frei.width() and dialog.height() <= frei.height()
        knoepfe = [k for k in dialog.findChildren(QPushButton) if k.isVisible()]
        assert knoepfe and all(dialog.rect().contains(k.geometry()) for k in knoepfe)
        flaeche = next(iter(dialog.findChildren(QPlainTextEdit) or dialog.findChildren(QScrollArea)))
        assert flaeche.verticalScrollBar().maximum() > 0 and flaeche.horizontalScrollBar().maximum() == 0
        for label in dialog.findChildren(QLabel):
            if label.text():
                assert label.height() >= label.heightForWidth(label.width()) - 2 and label.textFormat() == Qt.PlainText
        assert lang + "hier" in (flaeche.toPlainText() if isinstance(flaeche, QPlainTextEdit) else "\n".join(_texte(dialog)))


# --- Was hat dieser Rechner hochgeladen? (Marco: Fremde löscht das Programm nie) -------------------

def _ohne_vermerke():
    """Wie auf einem anderen Rechner oder nach einer Neuinstallation: Die Datei ist da, die Einstellungen fehlen."""
    desktop_web._einstellungen().remove(desktop_web._EIGENE_UPLOADS)


def test_kopierte_datei_loescht_den_termin_des_anderen_rechners_nicht(
        veroeffentlicht, termin, server, wahlen, meldungen, zweiter_rechner):
    from db import eigene_termine
    conn = termin[0]
    assert desktop_web.ergebnisse_aus_web_holen(veroeffentlicht)
    hier = zweiter_rechner(conn)
    _ohne_vermerke()
    server.datei = hier.aktueller_pfad
    wahlen.antworten = ["zusaetzlich"]
    desktop_web.termin_veroeffentlichen(hier)
    assert "kann von einem anderen Rechner stammen" in wahlen.gezeigt[-1][1]
    assert eigene_termine(hier.conn) == {server.kennung("termin_1"), server.kennung("termin_2")}  # in der Datei steht beides
    server.eintragen("termin_1", "Beta", 11, 12)
    server.eintragen("termin_2", "Alpha", 47, 36)
    wahlen.gezeigt.clear()
    wahlen.antworten = ["ersetzen", "mit"]
    desktop_web.termin_veroeffentlichen(hier)
    _titel, text, _knoepfe = wahlen.gezeigt[0]
    eigener, fremder = text.split("Außerdem im Web:")
    assert "09:02 Uhr" in eigener and "09:01 Uhr" not in eigener and "09:01 Uhr" in fremder
    assert "Er kann von einem anderen Rechner stammen. Nach einer Neuinstallation fehlt der Nachweis auch für eigene Termine." in fremder
    assert "Diesen Termin löscht das Programm nicht." in fremder and "Gelöscht wird er in keinem Fall." in wahlen.gezeigt[1][1]
    assert _werte(hier.conn, "Beta") == (11, 12) and _werte(hier.conn, "Alpha") == (47, 36)
    assert set(server.termine) == {"termin_1", "termin_3"} and server.geloescht == ["termin_2"]


def test_ohne_einstellungen_wird_von_mehreren_nichts_geloescht(veroeffentlicht, termin, server, wahlen, meldungen):
    _zusaetzlich(veroeffentlicht, wahlen, server, 2)
    server.eintragen("termin_1", "Beta", 11, 12)
    _ohne_vermerke()
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    _titel, text, knoepfe = wahlen.gezeigt[0]
    assert knoepfe == ["Zusätzlich veröffentlichen", "Abbrechen"] and "Diese Termine löscht das Programm nicht." in text
    assert "Nach einer Neuinstallation fehlt der Nachweis" in text and "unter „Termine verwalten“" in text
    assert desktop_web.ergebnisse_aus_web_holen(veroeffentlicht) and _werte(termin[0], "Beta") == (11, 12)  # holen geht
    assert set(server.termine) == {"termin_1", "termin_2"} and server.geloescht == []


@pytest.mark.parametrize("weiterer", [False, True])
def test_frueherer_ohne_vermerk_auf_diesem_rechner_bleibt(veroeffentlicht, termin, server, wahlen, meldungen, weiterer):
    assert desktop_web.ergebnisse_aus_web_holen(veroeffentlicht)
    _verein(termin[0])
    _ohne_vermerke()
    if weiterer:
        wahlen.antworten = ["zusaetzlich"]
        desktop_web.termin_veroeffentlichen(veroeffentlicht)
        wahlen.gezeigt.clear()
        server.eintragen("termin_1", "Beta", 11, 12)
        wahlen.antworten = ["ersetzen", "mit"]
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    assert [t for t, *_ in wahlen.gezeigt if t == FRUEHER] == [] and "termin_1" in server.termine
    assert "Früher aus dieser Datei" not in wahlen.gezeigt[0][1] and "nicht belegen" in wahlen.gezeigt[0][1]
    if weiterer:
        assert "Gelöscht wird er in keinem Fall." in wahlen.gezeigt[1][1] and _werte(termin[0], "Beta") == (11, 12)
        assert "nicht gelöscht, denn er kann von einem anderen Rechner stammen" in meldungen.information[-1][1]


def test_ueberlanger_altwert_nennt_den_teilnehmer(veroeffentlicht, termin, server, meldungen):
    """QS-Prüfung 02.01.2027: Ein einziges überlanges Feld hielt das Veröffentlichen an, ohne zu sagen, bei wem."""
    conn = termin[0]
    server.termine.clear()
    server.von_richtern.clear()
    conn.execute("UPDATE teilnehmer SET telefon = ? WHERE nachname = 'Beta'", ("0" * 45,))
    conn.commit()
    meldungen.warning.clear()
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    (titel, text), = meldungen.warning
    assert titel == "Angaben prüfen" and "Nr. 2 Beta" in text and "Telefon ist zu lang" in text and "Alpha" not in text
    assert text.endswith("Es ist noch nichts hochgeladen.") and server.termine == {}


def test_eigene_uploads_bleiben_begrenzt():
    _ohne_vermerke()
    for i in range(505):
        desktop_web.eigenen_upload_merken(f"{i:064x}")
    assert desktop_web.eigene_uploads() == {f"{i:064x}" for i in range(5, 505)}
    _ohne_vermerke()


@pytest.mark.parametrize("schon_da", [False, True])
def test_ohne_vollstaendige_kopie_wird_nichts_hochgeladen(
        qtbot, veroeffentlicht, termin, server, wahlen, meldungen, monkeypatch, tmp_path, schon_da):
    """Zum Beispiel ist der Datenträger voll: verständlich melden, und nichts bleibt halb fertig zurück."""
    import db_sync
    from db import uploads_lesen
    conn, ordner, gemeldet = termin[0], tmp_path / "temp", []
    ordner.mkdir()
    if not schon_da:
        server.termine.clear()
        server.von_richtern.clear()
    monkeypatch.setattr(desktop_web.tempfile, "tempdir", str(ordner))
    monkeypatch.setattr(desktop_web, "_db_fehler_anzeigen", lambda _t, exc, text: gemeldet.append((str(exc), text)))
    echt = db_sync.kopiere_termin_daten

    def voll(quelle, ziel):
        echt(quelle, ziel)
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(db_sync, "kopiere_termin_daten", voll)
    vorher = set(server.termine)
    wahlen.antworten = ["ersetzen"] if schon_da else []
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    assert gemeldet == [("database or disk is full", "Das Hochladen ließ sich nicht vorbereiten. Es ist noch nichts hochgeladen.")]
    assert set(server.termine) == vorher and server.geloescht == [] and uploads_lesen(conn) == [] and list(ordner.iterdir()) == []
    assert _gemerkt(veroeffentlicht) == "termin_1" and desktop_web.ersatz_lesen(ADRESSE, veroeffentlicht.aktueller_pfad) is None


def test_esc_laesst_den_frueheren_termin_stehen(qtbot, veroeffentlicht, termin, server, meldungen, wahlen, monkeypatch):

    tab, conn, gezeigt = veroeffentlicht, termin[0], []
    assert desktop_web.ergebnisse_aus_web_holen(tab)
    _verein(conn)
    echt = desktop_web.RollMeldung.__mro__[1].exec

    def exec_(meldung):
        gezeigt.append(meldung.windowTitle())
        if meldung.windowTitle() == FRUEHER:
            assert meldung.vorgabe == "abbrechen"
            QTimer.singleShot(0, lambda: qtbot.keyClick(meldung, Qt.Key_Escape))
            return echt(meldung)
        meldung.gewaehlt = "ersetzen"
        return 1

    monkeypatch.setattr(desktop_web.RollMeldung, "exec", exec_)
    desktop_web.termin_veroeffentlichen(tab)
    assert gezeigt == ["Schon veröffentlicht", FRUEHER] and set(server.termine) == {"termin_1", "termin_2"} and server.geloescht == []


@pytest.mark.parametrize("wer", ["andere", "teils", "teils_ohne_eintrag"])
@pytest.mark.parametrize("weiterer", [False, True])
def test_frueherer_termin_einer_weiterverwendeten_datei_bleibt(veroeffentlicht, termin, server, wahlen, meldungen, wer, weiterer):
    """Die Datei dient für die nächste Prüfung: Wer nicht mehr darin steht, dessen Ergebnis gibt es nur noch im Web."""
    from db import delete_teilnehmer
    tab, conn = veroeffentlicht, termin[0]
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    weg = {"andere": ("Alpha", "Beta"), "teils": ("Alpha",), "teils_ohne_eintrag": ("Beta",)}[wer]
    for t in list_teilnehmer(conn):
        if t["nachname"] in weg:
            delete_teilnehmer(conn, t["id"])
    _teilnehmer_anlegen(conn, nachname="Gamma", startnummer=1 if "Alpha" in weg else 2)
    _verein(conn, "Musterverein", "2028-05-08")
    if weiterer:
        wahlen.antworten = ["zusaetzlich"]
        desktop_web.termin_veroeffentlichen(tab)
    wahlen.gezeigt.clear()
    offen = "Alpha" in weg  # was der Datei fehlt, gilt wieder als nicht geholt
    wahlen.antworten = ["ersetzen", *(["ohne"] if offen else [])]
    desktop_web.termin_veroeffentlichen(tab)
    assert FRUEHER not in [t for t, *_ in wahlen.gezeigt] and "termin_1" in server.termine and "termin_1" not in server.geloescht
    if offen:
        titel, text, knoepfe = wahlen.gezeigt[1]
        assert titel == "Noch nicht geholt" and "Gelöscht wird er in keinem Fall." in text
        assert ("Auch daraus holen" in knoepfe) == (wer == "teils")
        assert ("Keiner der Teilnehmer dort steht in deiner Datei." if wer == "andere" else
                "1 von 2 Teilnehmern dort steht nicht in deiner Datei.") in text
    ende = meldungen.information[-1][1]
    assert "Außerdem steht im Web noch:" in ende
    assert ("dort stehen Eintragungen, die noch nicht geholt sind" if offen else
            "nicht gelöscht, denn 1 von 2 Teilnehmern dort steht nicht mit gleichem Namen und Hund in deiner Datei") in ende
    assert _werte(conn, "Gamma") == (None, None)


def test_weiterverwendete_datei_auch_daraus_holen(veroeffentlicht, termin, server, wahlen, meldungen, monkeypatch):
    """Teils gleiche Teilnehmer, und der Nutzer will trotzdem holen: Was nicht hierher gehört, kommt nicht an, und nichts geht weg."""
    from db import delete_teilnehmer
    tab, conn, gefragt = veroeffentlicht, termin[0], []
    monkeypatch.setattr(desktop_web.FragenDialog, "exec", lambda d: gefragt.append(d.windowTitle()) or 1)  # kein Haken
    server.eintragen("termin_1", "Beta", 30, 10)
    delete_teilnehmer(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha"))
    _teilnehmer_anlegen(conn, nachname="Gamma", startnummer=1)
    _verein(conn, "Musterverein", "2028-05-08")
    wahlen.antworten = ["ersetzen", "mit"]
    desktop_web.termin_veroeffentlichen(tab)
    assert "Ist das derselbe Start?" in gefragt  # gleiche Startnummer, gleicher Vorname
    assert wahlen.gezeigt[-1][0] == "Nicht ersetzt" and "Alpha" in wahlen.gezeigt[-1][1]
    assert _werte(conn, "Gamma") == (None, None) and _werte(conn, "Beta") == (30, 10) and list(server.termine) == ["termin_1"]


def test_weiterverwendete_datei_bleibt_auch_nach_bestaetigtem_start_stehen(
        veroeffentlicht, termin, server, wahlen, meldungen, monkeypatch):
    """Wer „Ja, derselbe Start“ anhakt, bekommt die Punkte. Der frühere Termin nennt trotzdem jemanden, der nicht in der Datei
    steht, und wird auch beim nächsten Mal nicht gelöscht."""
    from db import delete_teilnehmer
    tab, conn = veroeffentlicht, termin[0]
    monkeypatch.setattr(desktop_web.FragenDialog, "exec", lambda d: [h.setChecked(True) for h in d.haken] and 1)
    delete_teilnehmer(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha"))
    _teilnehmer_anlegen(conn, nachname="Gamma", startnummer=1)
    _verein(conn, "Musterverein", "2028-05-08")
    for antworten in (["ersetzen", "mit"], ["ersetzen", "ja"], ["ersetzen", "ja"]):
        wahlen.antworten = antworten
        desktop_web.termin_veroeffentlichen(tab)
        assert "steht nicht mit gleichem Namen und Hund in deiner Datei" in meldungen.information[-1][1]
    assert _werte(conn, "Gamma") == (40, 20)
    assert FRUEHER not in [t for t, *_ in wahlen.gezeigt]
    assert "termin_1" in server.termine and "termin_1" not in server.geloescht


@pytest.mark.parametrize("wahl", ["ersetzen", "zusaetzlich"])
@pytest.mark.parametrize("was", ANGABEN)
def test_frueherer_ohne_nachweis_wird_nie_zum_loeschen_angeboten(veroeffentlicht, termin, server, wahlen, meldungen, was, wahl):
    """Anderer Verein oder anderes Datum und keine belegte Herkunft: keine Löschfrage, kein Löschen."""
    tab, conn = veroeffentlicht, termin[0]
    conn.execute("DELETE FROM web_eigen")
    conn.commit()
    _verein(conn, *ANGABEN[was])
    if wahl == "ersetzen":  # ein neuerer, belegter steht auch schon da; sonst gibt es nichts zu ersetzen
        wahlen.antworten = ["zusaetzlich"]
        desktop_web.termin_veroeffentlichen(tab)
        assert wahlen.gezeigt[0][2] == ["Zusätzlich veröffentlichen", "Abbrechen"]
    for _mal in range(2):
        wahlen.antworten = [wahl, "mit", "ja"] if wahl == "ersetzen" else [wahl]
        desktop_web.termin_veroeffentlichen(tab)
    assert FRUEHER not in [t for t, *_ in wahlen.gezeigt]
    assert "termin_1" in server.termine and "termin_1" not in server.geloescht


@pytest.mark.parametrize("wann", ["frage", "hochladen"])
@pytest.mark.parametrize("weiterer", [False, True])
def test_eintragung_waehrend_der_frage_nach_dem_frueheren_termin(
        veroeffentlicht, termin, server, wahlen, meldungen, monkeypatch, weiterer, wann):
    """Der frühere bleibt stehen, das Programm holt und fragt neu."""
    tab, conn = veroeffentlicht, termin[0]
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    _verein(conn)
    if weiterer:
        wahlen.antworten = ["zusaetzlich"]
        desktop_web.termin_veroeffentlichen(tab)
    wahlen.gezeigt.clear()
    eintrag = [lambda: server.eintragen("termin_1", "Beta", 30, 10)]
    exec_ = desktop_web.RollMeldung.exec
    if wann == "frage":
        monkeypatch.setattr(desktop_web.RollMeldung, "exec", lambda m: (
            eintrag.pop()() if m.windowTitle() == FRUEHER and eintrag else None, exec_(m))[1])
    else:
        server.stoerung = lambda _n, name, w: eintrag.pop()() if (name, w) == ("hochladen", "nach") and eintrag else None
    wahlen.antworten = ["ersetzen", "loeschen", "nochmal", "mit", "loeschen"]
    desktop_web.termin_veroeffentlichen(tab)
    assert [t for t, *_ in wahlen.gezeigt if t != "Ergebnisse der Richter holen"] == ["Schon veröffentlicht", FRUEHER, "Inzwischen wurde etwas eingetragen",
                                               "Noch nicht geholt", FRUEHER]
    assert _werte(conn, "Beta") == (30, 10) and list(server.termine) == [_gemerkt(tab)] and server.verloren == []


@pytest.mark.parametrize("wann", ["vor", "nach"])
@pytest.mark.parametrize("dauer", [False, True])
@pytest.mark.parametrize("ende", ["fehler", "programmende"])
@pytest.mark.parametrize("weiterer", [False, True])
def test_frueheren_termin_loeschen_jede_unterbrechung(
        veroeffentlicht, termin, server, wahlen, meldungen, monkeypatch, weiterer, ende, dauer, wann):
    """An jeder Anfrage einmal abgebrochen; danach trägt ein Richter in jedem Termin ein, der noch da ist. Ein neuer Anlauf bringt
    alles in die Datei und zu Ende."""
    import copy
    tab, conn = veroeffentlicht, termin[0]
    monkeypatch.setattr(desktop_web, "_fehler_melden", lambda *_a: None)
    _verein(conn)
    if weiterer:
        wahlen.antworten = ["zusaetzlich"]
        desktop_web.termin_veroeffentlichen(tab)
    datei = sqlite3.connect(":memory:")
    conn.backup(datei)
    anfang, gemerkt = copy.deepcopy(server.termine), _gemerkt(tab)

    class Ende(RuntimeError):
        pass

    def antworten(meldung):
        meldung.gewaehlt = {"Schon veröffentlicht": "ersetzen", "Noch nicht geholt": "mit", FRUEHER: "loeschen",
                             "Noch nicht fertig": "abbrechen"}.get(
            meldung.windowTitle(), "ja" if _ist_ja_nein(meldung) else meldung.vorgabe)
        titel.append(meldung.windowTitle())
        return 1

    monkeypatch.setattr(desktop_web.RollMeldung, "exec", antworten)
    nummer, titel = 0, []
    while True:
        nummer += 1
        datei.backup(conn)
        server.termine, server.geloescht, server.zaehler = copy.deepcopy(anfang), [], 0
        server.von_richtern = {("termin_1", "Alpha", "punkte:Trümmerfeld")}
        desktop_web.zuordnung_speichern(ADRESSE, tab.aktueller_pfad, gemerkt)
        desktop_web.ersatz_vergessen(ADRESSE, tab.aktueller_pfad)

        def stoerung(n, _name, w, ab=nummer):
            if (n > ab or (n == ab and w == wann)) if dauer else (n, w) == (ab, wann):
                raise Ende if ende == "programmende" else web_sync.WebFehler("Zeit abgelaufen")

        server.stoerung = stoerung
        with suppress(Ende):
            desktop_web.termin_veroeffentlichen(tab)
        fertig = server.zaehler < nummer
        server.stoerung = None
        assert server.termine
        for schema in list(server.termine):
            server.eintragen(schema, "Beta", 30, 10)
        for _mal in range(3):
            titel.clear()
            desktop_web.termin_veroeffentlichen(tab)
        assert _werte(conn, "Alpha") == (40, 20) and _werte(conn, "Beta") == (30, 10), nummer
        assert list(server.termine) == [_gemerkt(tab)] and server.verloren == [], (nummer, titel, list(server.termine))
        if fertig:
            break
    assert nummer > 7


@pytest.mark.parametrize("antwort", ["abbrechen", "ohne", "mit"])
def test_aeltere_sicherung_ersetzt_nicht_still_den_neueren_wert(veroeffentlicht, termin, server, wahlen, meldungen, berichte, monkeypatch, antwort):
    """Die eingespielte Sicherung kennt den später veröffentlichten Termin nicht. Dass er etwas anderes enthält, hat das Holen
    gemeldet; beim Ersetzen darf daraus nicht der ältere Wert werden."""
    tab, conn = veroeffentlicht, termin[0]
    sicherung = sqlite3.connect(":memory:")
    conn.backup(sicherung)  # weiß nur von termin_1
    _zusaetzlich(tab, wahlen, server, 2)
    server.eintragen("termin_2", "Alpha", 47, 36)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True and _werte(conn, "Alpha") == (47, 36)
    sicherung.backup(conn)
    sicherung.close()
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _t, termine, *_a: next(t for t in termine if t["schema_name"] == "termin_2"))
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert "47/36" in berichte[-1].text_feld.toPlainText() and "40/20" in berichte[-1].text_feld.toPlainText()  # Widerspruch
    assert _werte(conn, "Alpha") == (None, None)
    wahlen.gezeigt.clear()
    meldungen.information.clear()
    wahlen.antworten = ["ersetzen", antwort]
    desktop_web.termin_veroeffentlichen(tab)
    assert wahlen.gezeigt[1][0] == "Noch nicht geholt" and "47/36" in wahlen.gezeigt[1][1]
    if antwort == "ohne":  # ausdrücklich zurückgestellt: Der Termin bleibt, und die Meldung nennt ihn
        assert set(server.termine) == {"termin_2", "termin_3"} and "noch nicht geholt sind" in meldungen.information[-1][1]
    else:
        assert set(server.termine) == {"termin_1", "termin_2"} and _werte(conn, "Alpha") == (None, None) and meldungen.information == []
        assert (wahlen.gezeigt[-1][0] == "Nicht ersetzt") == (antwort == "mit")
    assert _werte(conn, "Alpha") == ((40, 20) if antwort == "ohne" else (None, None))


def test_ersetzen_nennt_was_im_web_anders_steht(veroeffentlicht, termin, server, wahlen, meldungen):
    """Gleich ob der Vergleich mit dem letzten Abgleich sagt, dass der Wert hier gilt: vor dem Löschen noch einmal zeigen."""
    tab, conn = veroeffentlicht, termin[0]
    server.eintragen("termin_1", "Beta", notiz_truemmerfeld="aus dem Web")
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    _eintragen(conn, "Alpha", 45, 30)
    with conn:
        conn.execute("UPDATE ergebnisse SET notiz_truemmerfeld = NULL")
    desktop_web.termin_veroeffentlichen(tab)
    titel, text, knoepfe = wahlen.gezeigt[-1]
    assert titel == "Im Web steht etwas anderes" and knoepfe == ["Meine Werte gelten, ersetzen", "Abbrechen"]
    assert "40/20" in text and "hier 45/30" in text and "aus dem Web" in text and list(server.termine) == ["termin_1"]
    wahlen.antworten = ["ersetzen", "weiter"]
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == ["termin_2"] and _werte(conn, "Alpha") == (45, 30)
    assert len(server.verloren) == 2  # nur nach dem ausdrücklichen Ja
    server.verloren.clear()
    ende = meldungen.information[-1][1]
    assert "Seine übrigen Ergebnisse sind in deiner Datei und im neuen Termin." in ende and "hier 45/30" in ende


def test_nach_dem_ersetzen_stehen_abweichende_werte_der_alten_in_der_meldung(veroeffentlicht, termin, server, wahlen, meldungen):
    """Zwei eigene Termine, in einem ist 40/20 zu 47/36 berichtigt: keine Rückfrage, aber die Meldung nennt den anderen Wert."""
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, 2)
    server.eintragen("termin_1", "Alpha", 47, 36)
    desktop_web.termin_veroeffentlichen(tab)
    assert [t for t, *_ in wahlen.gezeigt] == ["Schon veröffentlicht"]
    text = meldungen.information[-1][1]
    assert "Seine" not in text and "Ihre übrigen Ergebnisse sind in deiner Datei und im neuen Termin." in text
    assert "Diese Werte standen dort anders als in deiner Datei." in text and "40/20" in text and "hier 47/36" in text
    assert _werte(conn, "Alpha") == (47, 36) and list(server.termine) == ["termin_3"]


@pytest.mark.parametrize("nochmal_geholt", [False, True])
def test_ersetzen_fragt_nach_einem_wert_aus_einer_kopie(veroeffentlicht, termin, server, wahlen, tmp_path, nochmal_geholt):
    """Prüfung 11, F1: Wie oben, aber der überholte Wert 40/20 kam aus einer Kopie zurück. Er steht auch noch in einem der Termine, gilt aber
    nicht von selbst: Das Programm nennt beide Werte, bevor es den mit dem Richterwert löscht."""
    from db import ergebnis_werte_wiederherstellen
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, 2)
    with closing(sqlite3.connect(tmp_path / "kopie.sqlite")) as kopie:
        kopie.row_factory = sqlite3.Row
        conn.backup(kopie)
        server.eintragen("termin_2", "Alpha", 47, 36)
        assert desktop_web.ergebnisse_aus_web_holen(tab) and _werte(conn, "Alpha") == (47, 36)
        alpha = next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha")
        assert ergebnis_werte_wiederherstellen(conn, kopie, [(alpha, "Trümmerfeld")]) == 1
    if nochmal_geholt:
        assert desktop_web.ergebnisse_aus_web_holen(tab)
    wahlen.gezeigt.clear()
    wahlen.antworten = ["ersetzen", "abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    titel, text, _knoepfe = wahlen.gezeigt[-1]
    assert titel == "Im Web steht etwas anderes" and "47/36" in text and "hier 40/20" in text
    assert set(server.termine) == {"termin_1", "termin_2"}


@pytest.mark.parametrize("ja", [True, False])
def test_ersetzen_nach_einem_teilnehmer_aus_einem_alten_stand(veroeffentlicht, termin, server, wahlen, nachfragen, ja):
    """Wie oben, aber der ganze Teilnehmer kommt mit dem überholten Wert zurück: Auch das ersetzt den Richterwert nicht still."""
    from db import delete_teilnehmer, teilnehmer_sichern, teilnehmer_wiederherstellen
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, 2)
    alpha = next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha")
    alt = teilnehmer_sichern(conn, alpha)
    server.eintragen("termin_2", "Alpha", 47, 36)
    assert desktop_web.ergebnisse_aus_web_holen(tab) and _werte(conn, "Alpha") == (47, 36)
    delete_teilnehmer(conn, alpha)
    assert teilnehmer_wiederherstellen(conn, alt) and _werte(conn, "Alpha") == (40, 20)
    wahlen.gezeigt.clear()
    wahlen.antworten = ["ersetzen"]
    nachfragen.antworten = [{1}] if ja else []
    desktop_web.termin_veroeffentlichen(tab)
    texte = "\n".join([*(text for _titel, text, _k in wahlen.gezeigt), *(t for f in nachfragen.fenster for t in _texte(f))])
    assert "47/36" in texte and "40/20" in texte or _werte(conn, "Alpha") == (47, 36), texte
    assert _werte(conn, "Alpha") == (47, 36) or "termin_2" in server.termine


@pytest.mark.parametrize("zuletzt", [(50, 35), (30, 10)])
def test_schlussmeldung_nennt_den_wert_der_jetzt_gilt(veroeffentlicht, termin, server, wahlen, meldungen, zuletzt):
    """Nach „Noch einmal holen und ersetzen“ gilt ein anderer Wert als beim ersten Durchgang: Er steht hinter „hier“, der alte nirgends.
    Steht der Wert aus dem gelöschten Termin inzwischen wieder in der Datei, ist er nicht mehr zu nennen."""
    tab, conn = veroeffentlicht, termin[0]
    _zusaetzlich(tab, wahlen, server, 2)
    for schema in ("termin_1", "termin_2"):
        server.eintragen(schema, "Alpha", 30, 10)
    assert desktop_web.ergebnisse_aus_web_holen(tab)
    alpha = next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha")
    eintragen_ergebnis(conn, alpha, "Trümmerfeld", 40, 20)

    def stoerung(_nummer, aufruf, wann):
        if (aufruf, wann) == ("loeschen", "vor") and len(server.geloescht) == 1:
            server.stoerung = None
            server.eintragen(next(s for s in server.termine if s != "termin_3"), "Beta", 11, 12)
            server.eintragen("termin_3", "Alpha", *zuletzt)
    server.stoerung = stoerung
    wahlen.gezeigt.clear()
    wahlen.antworten = ["ersetzen", "weiter", "nochmal"] + (["weiter"] if zuletzt == (50, 35) else [])
    desktop_web.termin_veroeffentlichen(tab)
    zwischen = next(text for titel, text, _k in wahlen.gezeigt if titel == "Inzwischen wurde etwas eingetragen")
    assert "30/10" in zwischen and "hier 40/20" in zwischen
    ende = meldungen.information[-1][1]
    assert _werte(conn, "Alpha") == zuletzt and "hier 40/20" not in ende
    assert ende.count("hier 50/35") == (2 if zuletzt == (50, 35) else 0) and ("Diese Werte standen dort anders" in ende) == (zuletzt == (50, 35))
    server.verloren.clear()  # 30/10 weicht nur nach dem ausdrücklichen Ja


@pytest.mark.parametrize("felder", [
    {"disqualifiziert": 1}, {"abbruch": 1}, {"notiz_flaechensuche": "Regen"}, {"position_flaechensuche": 5},
    {"suche_flaechensuche": 30, "anzeige_flaechensuche": 10}], ids=lambda f: next(iter(f)))
@pytest.mark.parametrize("nummer", range(3, 8))
def test_ersetzen_verliert_keine_art_von_eintrag(veroeffentlicht, termin, server, wahlen, felder, nummer):
    """Ein Richter trägt während des Ersetzens ein; `server` prüft bei jedem Löschen, dass alles in der Datei steht."""
    tab, conn = veroeffentlicht, termin[0]

    def stoerung(n, _name, w):
        if (n, w) == (nummer, "vor") and "termin_1" in server.termine:
            server.eintragen("termin_1", "Beta", **felder)

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", "nochmal"]
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == [_gemerkt(tab)] and len(server.geloescht) == (1 if nummer == 3 else 2)
    assert {f: _ergebnis(conn, "Beta")[f] for f in felder} == felder


# --- Nachfrage bei einem berichtigten Schreibfehler (Marco 25.12.2026) -----------------------------

@pytest.fixture
def nachfragen(monkeypatch):
    """Fenster „Ist das derselbe Start?“: aufgezeichnet und der Reihe nach beantwortet, ohne Antwort mit „Weiter“ ohne Haken.
    Eine Antwort ist die Menge der angehakten Startnummern (gelöschte Punkte: Disziplinen) oder None für „Abbrechen“; `dabei` läuft, solange es offen ist."""
    zustand = SimpleNamespace(fenster=[], antworten=[], dabei=None)

    def exec_(dialog):
        assert not any(h.isChecked() for h in dialog.haken)
        zustand.fenster.append(dialog)
        antwort = zustand.antworten.pop(0) if zustand.antworten else set()
        if antwort is None:
            return QDialog.Rejected
        for f, haken in zip(dialog._fragen, dialog.haken):
            haken.setChecked((f.web[0] if hasattr(f, "web") else getattr(f, "was", None) or f.disziplin) in antwort)
        if zustand.dabei:
            zustand.dabei()
        return QDialog.Accepted

    monkeypatch.setattr(desktop_web.FragenDialog, "exec", exec_)
    return zustand


def _umbenennen(conn, alt, neu):
    with conn:
        conn.execute("UPDATE teilnehmer SET nachname = ? WHERE nachname = ?", (neu, alt))


def _texte(dialog):
    return [label.text() for label in dialog.findChildren(QLabel)]


def test_schreibfehler_wird_in_einem_fenster_gefragt(veroeffentlicht, termin, server, berichte, nachfragen):
    tab, conn = veroeffentlicht, termin[0]
    server.eintragen("termin_1", "Beta", 30, 10)
    server.termine["termin_1"][1][1]["vorname"] = "Ina"
    with conn:
        conn.execute("UPDATE teilnehmer SET vorname = 'Ina' WHERE nachname = 'Beta'")
    _umbenennen(conn, "Alpha", "Alfa")
    _umbenennen(conn, "Beta", "Betha")
    nachfragen.antworten = [{1}]
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    fenster, = nachfragen.fenster
    text = "\n".join(_texte(fenster))
    assert "Im Web Nachname „Alpha“, hier „Alfa“. Ist das derselbe Start?" in text and "Nr. 2 Betha" in text
    assert "Übernommen würde: Trümmerfeld 40/20 (bisher nichts)" in text
    assert _werte(conn, "Alfa") == (40, 20) and _werte(conn, "Betha") == (None, None)
    bericht = berichte[-1]
    assert "Nr. 1 Alfa" in bericht.text_feld.toPlainText() and "Von dir als derselbe Start bestätigt" in bericht.text_feld.toPlainText()
    assert "1 NICHT übernommen" in tab.status_label.text()
    # Das Ja gilt weiter, auch wenn der Richter noch etwas ändert; das Nein wird neu gefragt.
    server.eintragen("termin_1", "Alpha", 47, 36)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert [[b.web[0] for b in f._fragen] for f in nachfragen.fenster] == [[1, 2], [2]]
    assert _werte(conn, "Alfa") == (47, 36) and _werte(conn, "Betha") == (None, None)
    # Eine Angabe ändert sich: neu fragen
    _umbenennen(conn, "Alfa", "Alffa")
    server.eintragen("termin_1", "Alpha", 48, 36)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert [b.web[0] for b in nachfragen.fenster[-1]._fragen] == [1, 2] and _werte(conn, "Alffa") == (47, 36)


def test_falsches_ja_laesst_sich_mit_der_kopie_zuruecknehmen(veroeffentlicht, termin, server, nachfragen):
    """Das Ja steht in der Termin-Datei: Wer die automatische Kopie einspielt, wird neu gefragt."""
    tab, conn = veroeffentlicht, termin[0]
    _umbenennen(conn, "Alpha", "Alfa")
    kopie = sqlite3.connect(":memory:")
    conn.backup(kopie)
    nachfragen.antworten = [{1}, set()]
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _werte(conn, "Alfa") == (40, 20)
    kopie.backup(conn)
    kopie.close()
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert len(nachfragen.fenster) == 2 and _werte(conn, "Alfa") == (None, None)


def _eintragen(conn, nachname, p1, p2):
    eintragen_ergebnis(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == nachname), "Trümmerfeld", p1, p2)


def test_nur_hier_bleibt_und_bei_beiden_gilt_das_web(veroeffentlicht, termin, server, meldungen, berichte):
    """Marco 25.12.2026: Nur hier geändert bleibt, nur im Web geändert gilt, beides geändert: das Web gilt und steht oben."""
    tab, conn = veroeffentlicht, termin[0]
    _eintragen(conn, "Beta", 11, 12)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert "gilt" not in meldungen.fragen[-1][1]  # ersetzt wird nichts
    assert _werte(conn, "Alpha") == (40, 20) and _werte(conn, "Beta") == (11, 12)
    assert "dein Wert bleibt" in berichte[-1].text_feld.toPlainText() and berichte[-1].ansehen_zeile.text() == ""
    server.eintragen("termin_1", "Alpha", 47, 36)
    _eintragen(conn, "Alpha", 45, 30)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert "\n\nHaben beide geändert, gilt der Wert der Richter. Das betrifft 1 Teilnehmer." in meldungen.fragen[-1][1]
    assert "Trümmerfeld: 45/30 → 47/36" in meldungen.fragen[-1][1] and _werte(conn, "Alpha") == (47, 36)
    assert berichte[-1].ansehen_zeile.text() == "Bitte ansehen: 1 Stelle"
    erste_zeilen = berichte[-1].text_feld.toPlainText().splitlines()[:2]
    assert erste_zeilen[0].startswith("Im Web und hier geändert") and "hier 45/30, im Web 47/36" in erste_zeilen[1]


@pytest.mark.parametrize("ja", [True, False])
def test_im_web_geloeschte_punkte_werden_gefragt(veroeffentlicht, termin, server, nachfragen, ja):
    """Falscher Hund: im Web gelöscht und beim richtigen eingetragen, nachdem es schon geholt war."""
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)
    server.eintragen("termin_1", "Alpha", None, None)
    server.eintragen("termin_1", "Beta", 40, 20)
    nachfragen.antworten = [{"Trümmerfeld"} if ja else set()]
    desktop_web.ergebnisse_aus_web_holen(tab)
    fenster, = nachfragen.fenster
    assert "Nr. 1 Alpha, Max – Trümmerfeld: im Web gelöscht, hier 40/20. Auch hier löschen?" in "\n".join(_texte(fenster))
    assert _werte(conn, "Alpha") == ((None, None) if ja else (40, 20)) and _werte(conn, "Beta") == (40, 20)
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert len(nachfragen.fenster) == 1  # für diesen Stand nicht noch einmal


def test_ein_fenster_fuer_beide_arten_von_fragen(veroeffentlicht, termin, server, nachfragen):
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)
    server.eintragen("termin_1", "Alpha", None, None)
    server.eintragen("termin_1", "Beta", 30, 10)
    _umbenennen(conn, "Beta", "Betha")
    nachfragen.antworten = [{2, "Trümmerfeld"}]
    desktop_web.ergebnisse_aus_web_holen(tab)
    fenster, = nachfragen.fenster
    assert fenster.windowTitle() == "Bitte entscheiden" and len(fenster.haken) == 2
    assert _werte(conn, "Alpha") == (None, None) and _werte(conn, "Betha") == (30, 10)


def test_alte_kopie_der_datei_bekommt_alles_wieder(veroeffentlicht, termin, server, berichte):
    """Holen, die automatische Kopie wiederherstellen, noch einmal holen: Die Punkte sind wieder da."""
    tab, conn = veroeffentlicht, termin[0]
    kopie = sqlite3.connect(":memory:")
    conn.backup(kopie)
    desktop_web.ergebnisse_aus_web_holen(tab)
    kopie.backup(conn)
    kopie.close()
    assert _werte(conn, "Alpha") == (None, None)
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert _werte(conn, "Alpha") == (40, 20)


def test_datei_auf_einem_anderen_rechner(veroeffentlicht, termin, server, monkeypatch):
    """Dort fehlt die Zuordnung in den Einstellungen; die Basis steht in der Datei, also braucht es keine Auswahl."""
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)
    desktop_web.zuordnung_vergessen(ADRESSE, tab.aktueller_pfad)
    _eintragen(conn, "Beta", 11, 12)
    server.eintragen("termin_1", "Alpha", 47, 36)
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda *_a: pytest.fail("keine Auswahl nötig"))
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert _werte(conn, "Alpha") == (47, 36) and _werte(conn, "Beta") == (11, 12) and _gemerkt(tab) == "termin_1"


def test_hochgeladene_kopie_ohne_vergleichsbasis(veroeffentlicht, termin, server, wahlen, monkeypatch):
    """Was dieses Programm im Web gesehen hat, geht den Server nichts an."""
    echt, tabellen = web_sync.WebClient, []

    def client(*a):
        c = echt(*a)
        hoch = c.veroeffentlichen

        def veroeffentlichen(pfad, kennung):
            verbindung = sqlite3.connect(pfad)
            tabellen.extend(z[0] for z in verbindung.execute("SELECT name FROM sqlite_master"))
            verbindung.close()
            return hoch(pfad, kennung)

        c.veroeffentlichen = veroeffentlichen
        return c

    monkeypatch.setattr(web_sync, "WebClient", client)
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    assert "teilnehmer" in tabellen and not [t for t in tabellen if t.startswith("web_")]
    kennungen = {z[0] for z in termin[0].execute("SELECT termin FROM web_basis")}
    assert kennungen == {server.kennung("termin_2")} and termin[0].execute("SELECT COUNT(*) FROM web_upload").fetchone()[0] == 0


def test_nachfrage_abbrechen_uebernimmt_nichts(veroeffentlicht, termin, server, sicherungen, berichte, nachfragen):
    tab, conn = veroeffentlicht, termin[0]
    server.eintragen("termin_1", "Beta", 30, 10)
    _umbenennen(conn, "Alpha", "Alfa")
    nachfragen.antworten = [None]
    vorher = len(sicherungen.aufrufe)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is False
    assert _werte(conn, "Beta") == (None, None) and berichte == [] and len(sicherungen.aufrufe) == vorher


def test_nachfrage_wiederholt_sich_wenn_sich_die_datei_dabei_aendert(veroeffentlicht, termin, nachfragen):
    tab, conn = veroeffentlicht, termin[0]
    _umbenennen(conn, "Alpha", "Alfa")
    tid = next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alfa")
    nachfragen.antworten = [{1}, set()]
    nachfragen.dabei = lambda: eintragen_ergebnis(conn, tid, "Trümmerfeld", 5, 5)
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert len(nachfragen.fenster) == 2 and _werte(conn, "Alfa") == (5, 5)
    assert "inzwischen geändert" in "\n".join(_texte(nachfragen.fenster[1]))
    assert "bisher 5/5" in "\n".join(_texte(nachfragen.fenster[1]))


def test_schreibfehler_nach_dem_holen_berichtigt_fragt_nicht(veroeffentlicht, termin, server, monkeypatch, nachfragen):
    tab, conn = veroeffentlicht, termin[0]
    gemerkt = []
    monkeypatch.setattr(desktop_web.desktop_container, "web_stand_lesen", lambda *_a: "stand")
    monkeypatch.setattr(desktop_web.desktop_container, "web_stand_merken", lambda *a, **_k: gemerkt.append(a))
    desktop_web.ergebnisse_aus_web_holen(tab)
    _umbenennen(conn, "Alpha", "Alfa")
    desktop_web.ergebnisse_aus_web_holen(tab)
    assert nachfragen.fenster == [] and len(gemerkt) == 2 and "NICHT" not in tab.status_label.text()


@pytest.mark.parametrize("ja", [True, False])
def test_ersetzen_mit_berichtigtem_schreibfehler(veroeffentlicht, termin, server, wahlen, nachfragen, ja):
    tab, conn = veroeffentlicht, termin[0]
    _umbenennen(conn, "Alpha", "Alfa")
    nachfragen.antworten = [{1} if ja else set()]
    desktop_web.termin_veroeffentlichen(tab)
    assert len(nachfragen.fenster) == 1
    if ja:
        assert list(server.termine) == ["termin_2"] and _werte(conn, "Alfa") == (40, 20)
        desktop_web.ergebnisse_aus_web_holen(tab)
        assert len(nachfragen.fenster) == 1
    else:
        assert wahlen.gezeigt[1][0] == "Nicht ersetzt" and list(server.termine) == ["termin_1"]


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
@pytest.mark.parametrize("mit_geloeschten", [False, True])
def test_nachfrage_bei_jeder_schriftstufe(qtbot, termin, darstellung_speicher, stufe, mit_geloeschten):
    """Viele Fälle rollen, die Knöpfe bleiben im Bild, nichts ist abgeschnitten, Enter übernimmt ohne Haken nichts."""
    import desktop_darstellung
    from db import Loeschung, importiere_ergebnisse_aus_liste, moegliche_berichtigungen
    qapp = QApplication.instance()
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(qapp)
    conn = termin[0]
    liste = []
    for nummer in range(1, 9):
        _teilnehmer_anlegen(conn, nachname=f"Muster{nummer}", rufname_hund="Balu & <b>Co</b>", startnummer=nummer)
        liste.append({**list_teilnehmer(conn)[-1], "rufname_hund": "Balou", "ergebnis": {"suche_truemmerfeld": 40, "anzeige_truemmerfeld": 20}})
    fragen = moegliche_berichtigungen(conn, liste)
    assert len(fragen) == 8 and importiere_ergebnisse_aus_liste(conn, liste).nachfrage_moeglich == 8
    if mit_geloeschten:
        fragen += [Loeschung(50 + n, f"Nr. {n} Musterfrau-Beispielhausen{n}, Anna", "Behältnisstrecke", (40, 20)) for n in range(6)]
    dialog = desktop_web.FragenDialog(None, fragen)
    qtbot.addWidget(dialog)
    dialog.show()
    qapp.processEvents()
    assert len(dialog.haken) == len(fragen) and not any(h.isChecked() for h in dialog.haken)
    for label in dialog.findChildren(QLabel):
        if label.text():
            assert label.height() >= label.heightForWidth(label.width()) - 2 and label.textFormat() == Qt.PlainText, label.text()
    assert "Balu & <b>Co</b>" in "\n".join(_texte(dialog))
    frei = qapp.primaryScreen().availableGeometry()
    assert dialog.width() <= frei.width() and dialog.height() <= frei.height()
    knopf = next(k for k in dialog.findChildren(QPushButton) if k.text() == "Weiter")
    assert dialog.rect().contains(knopf.geometry()) and knopf.isDefault()
    assert "Nr. 1 Muster1" in dialog.haken[0].accessibleName()
    qtbot.keyClick(dialog, Qt.Key_Return)
    assert dialog.result() == QDialog.Accepted and dialog.bestaetigt() == [] and len(dialog.abgelehnt()) == len(fragen)


def test_ersetzen_bei_aelterer_web_version(veroeffentlicht, termin, server, meldungen, wahlen):
    server.aelter = True
    wahlen.antworten = ["ersetzen", "zusaetzlich"]
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    assert "älter als dieses Programm" in wahlen.gezeigt[1][1] and "noch nichts hochgeladen" in wahlen.gezeigt[1][1]
    assert set(server.termine) == {"termin_1", "termin_2"} and server.geloescht == []
    assert _werte(termin[0], "Alpha") == (40, 20)
    assert "2 Termine" in meldungen.warning[-1][1]


def test_vorhandener_termin_wird_an_verein_und_datum_erkannt(veroeffentlicht, server, wahlen):
    desktop_web.zuordnung_vergessen(ADRESSE, veroeffentlicht.aktueller_pfad)
    desktop_web.termin_veroeffentlichen(veroeffentlicht)  # Vorgabe ist hier „Abbrechen“
    assert "kann von einem anderen Rechner stammen" in wahlen.gezeigt[0][1] and list(server.termine) == ["termin_1"]
    wahlen.antworten = ["zusaetzlich"]
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    wahlen.antworten = ["abbrechen"]
    desktop_web.termin_veroeffentlichen(veroeffentlicht)
    assert "schon 2 Termine" in wahlen.gezeigt[-1][1] and len(server.termine) == 2


@pytest.mark.parametrize("richter", [("termin_1", "termin_2"), ("termin_2", "termin_1")])
def test_holen_nimmt_alle_eigenen_termine_zusammen(veroeffentlicht, termin, server, wahlen, meldungen, berichte, monkeypatch, nachfragen, richter):
    """Zwei selbst veröffentlichte Termine: keine Auswahl, und egal in welchem jemand einträgt, der neue Wert gilt."""
    tab, conn = veroeffentlicht, termin[0]
    wahlen.antworten = ["zusaetzlich"]
    desktop_web.termin_veroeffentlichen(tab)
    assert _gemerkt(tab) == "termin_2" and "nimmt das Programm alle zusammen" in meldungen.warning[-1][1]
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda *_a: pytest.fail("keine Auswahl nötig"))
    for schema, punkte in zip(richter, ((47, 36), (48, 37))):
        server.eintragen(schema, "Beta", *punkte)
        assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    text = meldungen.fragen[-1][1]
    assert "um 09:01 Uhr" in text and "um 09:02 Uhr" in text and "termin_" not in text
    # Der zweite Wert widerspricht dem ersten: nichts überschreiben, beide nennen.
    assert _werte(conn, "Alpha") == (40, 20) and _werte(conn, "Beta") == (47, 36)
    assert "47/36" in berichte[-1].text_feld.toPlainText() and "48/37" in berichte[-1].text_feld.toPlainText()
    assert "1 NICHT übernommen" in tab.status_label.text()


def test_holen_fragt_bei_einem_unbekannten_termin(veroeffentlicht, termin, server, monkeypatch):
    """Ein Termin desselben Tags, den dieses Programm nicht veröffentlicht hat: Der Nutzer wählt."""
    import copy
    tab, conn = veroeffentlicht, termin[0]
    meta, liste = copy.deepcopy(server.termine["termin_1"])
    server.termine["termin_2"] = ({**meta, "schema_name": "termin_2"}, liste)
    server.eintragen("termin_2", "Beta", 11, 12)
    gefragt = []

    def waehlen(_tab, termine, frage="", vorgabe=None):
        gefragt.append(([t["schema_name"] for t in termine], vorgabe, "immer mit dazu" in frage))
        return termine[-1]

    monkeypatch.setattr(desktop_web, "_termin_waehlen", waehlen)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert gefragt == [(["termin_1", "termin_2"], "termin_1", True)]
    assert _werte(conn, "Alpha") == (40, 20) and _werte(conn, "Beta") == (11, 12)
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda *_a: None)
    server.termine["termin_3"] = ({**meta, "schema_name": "termin_3"}, liste)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is False


def test_termin_mit_anderem_datum_wird_nur_nach_rueckfrage_geholt(
        veroeffentlicht, termin, server, wahlen, meldungen, berichte, monkeypatch):
    """Die Datei des Vorjahres als Vorlage: Ihr alter Web-Termin gehört nicht mehr dazu."""
    tab, conn = veroeffentlicht, termin[0]
    wahlen.antworten = ["zusaetzlich"]
    desktop_web.termin_veroeffentlichen(tab)
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    server.termine["termin_1"][0]["datum"] = "2026-05-08"
    server.eintragen("termin_1", "Beta", 11, 12)
    wahlen.gezeigt.clear()
    assert desktop_web.ergebnisse_aus_web_holen(tab) is False and _werte(conn, "Beta") == (None, None)
    (titel, text, knoepfe), = wahlen.gezeigt
    assert titel == "Noch nicht geholt" and knoepfe == ["Ohne ihn weitermachen", "Auch daraus holen", "Abbrechen"]
    assert "früher aus dieser Datei veröffentlicht, mit anderem Verein oder Datum" in text and "Beta" in text and "11/12" in text
    assert "08.05.2026, veröffentlicht am 08.05.2027 um 09:01 Uhr" in text
    belegt = []  # nur woraus wirklich geholt ist, gilt in der Container-Verwaltung als geholt
    monkeypatch.setattr(desktop_web.desktop_container, "web_stand_merken", lambda _stand, schema, **_k: belegt.append(schema))
    wahlen.antworten = ["ohne"]
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True and _werte(conn, "Beta") == (None, None)
    assert "Nicht dabei:" in berichte[-1].text_feld.toPlainText() and "noch nicht geholt sind" in berichte[-1].text_feld.toPlainText()
    assert belegt == ["termin_2"]
    wahlen.antworten = ["mit"]
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True and _werte(conn, "Beta") == (11, 12)
    assert belegt == ["termin_2", "termin_2", "termin_1"]
    wahlen.gezeigt.clear()
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True  # nichts Neues mehr: keine Frage
    assert wahlen.gezeigt == [] and "dort steht nichts Neues" in berichte[-1].text_feld.toPlainText()


def test_ohne_terminliste_wird_kein_zweiter_termin_uebergangen(veroeffentlicht, termin, server, wahlen, monkeypatch):
    tab = veroeffentlicht
    wahlen.antworten = ["zusaetzlich"]
    desktop_web.termin_veroeffentlichen(tab)
    server.eintragen("termin_1", "Beta", 11, 12)
    gemeldet = []
    monkeypatch.setattr(desktop_web, "_fehler_melden", lambda _p, f: gemeldet.append(f))

    def stoerung(_n, name, wann):
        if (name, wann) == ("termine", "vor"):
            raise web_sync.ServerFehler("kaputt", 500)

    server.stoerung = stoerung
    assert desktop_web.ergebnisse_aus_web_holen(tab) is False
    assert len(gemeldet) == 1 and _werte(termin[0], "Beta") == (None, None)


def test_neu_vergebene_startnummern_verhindern_das_ersetzen_nicht(veroeffentlicht, termin, server, wahlen):
    """Nichts Neues im Web, und die Starter passen über Name, Hund und Prüfung."""
    tab, conn = veroeffentlicht, termin[0]
    desktop_web.ergebnisse_aus_web_holen(tab)
    with conn:
        conn.execute("UPDATE teilnehmer SET startnummer = startnummer + 10")
    desktop_web.termin_veroeffentlichen(tab)
    assert list(server.termine) == ["termin_2"] == [_gemerkt(tab)]
    assert _werte(conn, "Alpha") == (40, 20)


@pytest.mark.parametrize("angelegt", [True, False])
def test_abgebrochenes_erstes_veroeffentlichen(qtbot, termin, server, meldungen, sicherungen, berichte, wahlen, monkeypatch, angelegt):
    """Die Antwort kam nicht an, ein Richter trägt trotzdem schon ein: Das Holen erkennt den Termin wieder. Lehnt der Server
    ab, bleibt nichts zurück."""
    conn, _pfad = termin
    _veranstaltung(conn)
    _teilnehmer_anlegen(conn, nachname="Alpha", startnummer=1)
    _eintragen(conn, "Alpha", 40, 20)
    tab = _tab(qtbot, termin)
    monkeypatch.setattr(desktop_web, "_fehler_melden", lambda *_a: None)

    def stoerung(_n, name, wann):
        if name == "hochladen" and wann == ("nach" if angelegt else "vor"):
            raise web_sync.WebFehler("weg") if angelegt else web_sync.ServerFehler("abgelehnt", 400)

    server.stoerung = stoerung
    desktop_web.termin_veroeffentlichen(tab)
    server.stoerung = None
    assert conn.execute("SELECT COUNT(*) FROM web_upload").fetchone()[0] == angelegt and _gemerkt(tab) is None
    if angelegt:
        server.eintragen("termin_1", "Alpha", 47, 36)
        monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda *_a: pytest.fail("keine Auswahl nötig"))
        assert desktop_web.ergebnisse_aus_web_holen(tab) is True
        assert _werte(conn, "Alpha") == (47, 36) and _gemerkt(tab) == "termin_1"


def test_nur_vollstaendig_geholtes_gilt_als_geholt(veroeffentlicht, termin, server, monkeypatch):
    from db import delete_teilnehmer
    gemerkt, conn = [], termin[0]
    monkeypatch.setattr(desktop_web.desktop_container, "web_stand_lesen", lambda *_a: "stand")
    monkeypatch.setattr(desktop_web.desktop_container, "web_stand_merken", lambda stand, schema, **_k: gemerkt.append((stand, schema)))
    assert desktop_web.ergebnisse_aus_web_holen(veroeffentlicht) is True
    assert gemerkt == [("stand", "termin_1")]
    delete_teilnehmer(conn, next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha"))
    assert desktop_web.ergebnisse_aus_web_holen(veroeffentlicht) is True
    assert len(gemerkt) == 1 and "1 NICHT übernommen" in veroeffentlicht.status_label.text()


@pytest.mark.parametrize("bereit, text", [
    (True, "Die Richter können jetzt eintragen."), (False, "kommen aber noch nicht heran"),
    (None, "Ob die Handys der Richter schon herankommen, steht oben"), ("ohne_zugaenge", "Die Richter brauchen aber noch Zugänge"),
    ("fehlt", "Ob die Handys der Richter schon herankommen"),
    ("fehler", "Ob die Handys der Richter schon herankommen")])
def test_meldung_nach_dem_veroeffentlichen_je_nach_zugriff_der_handys(monkeypatch, bereit, text):
    def fragen():
        if bereit == "fehler":
            raise OSError("weg")
        return bereit == "ohne_zugaenge" or bereit

    steuerung = SimpleNamespace() if bereit == "fehlt" else SimpleNamespace(
        handys_bereit=fragen, lage=SimpleNamespace(richter=0 if bereit == "ohne_zugaenge" else 2))
    monkeypatch.setattr(desktop_web.desktop_container, "steuerung", lambda: steuerung)
    monkeypatch.setattr(desktop_web.desktop_container, "ist_eigene_adresse", lambda _a: True)
    assert text in desktop_web._richter_koennen_text(ADRESSE)
    assert "nicht ins Internet" in desktop_web._wo_text(ADRESSE)
    monkeypatch.setattr(desktop_web.desktop_container, "ist_eigene_adresse", lambda _a: False)
    assert "im Web Ergebnisse erfassen" in desktop_web._richter_koennen_text(ADRESSE) and ADRESSE in desktop_web._wo_text(ADRESSE)


def test_bericht_fuehrt_zu_den_ergebnissen(qtbot, veroeffentlicht, berichte, monkeypatch):
    geoeffnet = []
    fenster = SimpleNamespace(rahmen=SimpleNamespace(oeffnen=geoeffnet.append))
    monkeypatch.setattr(veroeffentlicht, "window", lambda: fenster)
    monkeypatch.setattr(WebBerichtDialog, "exec", lambda dialog: berichte.append(dialog) or dialog.ansehen_btn.click())
    monkeypatch.setattr(desktop_web, "_ausfuehren", lambda dialog: dialog.exec())
    desktop_web.ergebnisse_aus_web_holen(veroeffentlicht)
    assert geoeffnet == ["ergebnisse"]
    text = berichte[-1].text_feld.toPlainText()
    assert "Neu eingetragen:" in text and "Alpha" in text and "40/20" in text


@pytest.mark.parametrize("lage", ["alter_doch_weg", "neuer_unberuehrt", "neuer_mit_eintrag", "neuer_mit_eintrag_geholt",
                                  "nicht_geprueft"])
def test_naechstes_veroeffentlichen_bringt_unterbrochenes_ersetzen_zu_ende(veroeffentlicht, termin, server, wahlen, berichte, lage):
    """Beim letzten Mal blieb offen, ob der bisherige Termin gelöscht ist."""
    tab, conn = veroeffentlicht, termin[0]
    nummer = 6 if lage == "nicht_geprueft" else 7

    def stoerung(n, _name, wann):
        if n >= nummer and wann == ("nach" if lage == "alter_doch_weg" and n == nummer else "vor"):
            raise web_sync.WebFehler("Zeit abgelaufen")

    server.stoerung = stoerung
    wahlen.antworten = ["ersetzen", "abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    server.stoerung = None
    assert _gemerkt(tab) == "termin_1" and desktop_web.ersatz_lesen(ADRESSE, tab.aktueller_pfad) == server.termine["termin_2"][0]["upload_kennung"]
    eintrag = lage.startswith("neuer_mit_eintrag")
    if eintrag:
        server.eintragen("termin_2", "Beta", 11, 12)
    if lage.endswith("_geholt"):  # alles ist da, trotzdem arbeitet dort jemand
        assert desktop_web.ergebnisse_aus_web_holen(tab) is True and _werte(conn, "Beta") == (11, 12)
    wahlen.gezeigt.clear()
    wahlen.antworten = ["abbrechen"]
    desktop_web.termin_veroeffentlichen(tab)
    text = wahlen.gezeigt[0][1]
    if lage == "alter_doch_weg":
        assert _gemerkt(tab) == "termin_2" and "steht schon auf deinem eigenen Server" in text and "an Verein und Datum" not in text
    elif not eintrag:
        assert list(server.termine) == ["termin_1"] and _gemerkt(tab) == "termin_1" and "steht schon auf deinem eigenen Server" in text
    else:  # nie von selbst löschen
        assert set(server.termine) == {"termin_1", "termin_2"} and "schon 2 Termine" in text


def test_startnummern_und_ergebnisse_im_hauptfenster(qtbot, termin, server, meldungen, sicherungen, wahlen, monkeypatch):
    """Mit den echten Ansichten: Vergeben lädt „Teilnehmer“ neu und lässt sich dort zurücknehmen, „Ergebnisse ansehen“ führt zur
    Eingabe."""
    import desktop_import_meldungen
    from db import set_veranstaltung
    conn, pfad = termin
    set_veranstaltung(conn, verein="Musterverein", ort="Musterstadt", datum="2027-05-08",
                      startnummer_bereiche="ED1-Flächensuche=41-50")
    _teilnehmer_anlegen(conn, nachname="Ohnenummer", startnummer=None)
    vergeben = []
    monkeypatch.setattr(desktop_import_meldungen, "_meldung_mit_listen", lambda _p, _t, text, _l: vergeben.append(text))
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    assert fenster.rahmen.oeffnen("web")
    tab = fenster.rahmen.ansicht("web")
    desktop_web.termin_veroeffentlichen(tab)
    assert vergeben == []  # in einem Schritt, ohne weiteres Fenster
    assert [t["startnummer"] for t in server.termine["termin_1"][1]] == [41]
    assert "vergeben" in fenster.teilnehmer_tab.fuss.status_label.text()
    server.eintragen("termin_1", "Ohnenummer", 47, 36)
    monkeypatch.setattr(WebBerichtDialog, "exec", lambda dialog: dialog.ansehen_btn.click())
    assert desktop_web.ergebnisse_aus_web_holen(tab) is True
    assert fenster.rahmen.aktueller_schluessel() == "ergebnisse" and _werte(conn, "Ohnenummer") == (47, 36)
