"""Web-Version auf diesem Rechner (Marco 25.12.2026): Abläufe, Rückfragen und Beenden, mit Podman-Attrappe."""

from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import threading
import time
from contextlib import closing
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QWidget
import shiboken6

import container_verwaltung as cw
import container_voraussetzungen as cv
import container_weg
import desktop_container as dc
import desktop_web
import version
from app import HauptFenster
from container_attrappe import FINGERABDRUCK, PodmanAttrappe, psql_vollstaendig
from container_podman import ContainerFehler, Podman, Rueckgabe
from db import set_veranstaltung
from desktop_richter_handy import RichterHandyAnsicht
from desktop_ueberblick import UeberblickAnsicht
from gui_hilfen import *  # noqa: F401,F403

ANDERER = "https://web.beispiel.invalid:5443"


class Lager:
    """Alles, was der Bereich von außen braucht."""

    def __init__(self):
        self.podman = PodmanAttrappe()
        self.fakten = dict(windows_build=22631, hypervisor=True, wsl="ok", podman_pfad="p", podman_version=(5, 8, 1), winget="winget",
                           platz=100 * 1024 ** 3, ram=16 * 1024 ** 3, netze=[cv.Netz("Verein", 1, ["192.168.1.5"])],
                           firewall="ok", weiterleitung="ok")
        self.fragen: list[tuple[str, str, list[str], str]] = []  # (Titel, Text, Kennungen, Vorgabe)
        self.antworten: dict[str, str] = {}
        self.gelesen = 0
        self.stand_text = "77\n"
        self.eintragungen_text = ""  # was die Rückfrage vor dem Löschen einzeln nennt, je Zeile JSON

    def psql(self, eingabe):
        text = eingabe.decode("utf-8") if isinstance(eingabe, bytes) else str(eingabe)
        if "'nachname'" in text:
            return psql_vollstaendig(self.eintragungen_text, self.stand_text)
        return psql_vollstaendig(self.stand_text)

    def fakten_lesen(self, rahmen, **k):
        self.gelesen += 1
        p = Podman("p", starter=self.podman, abbruch=k.get("abbruch"))
        f = cv.Fakten(**self.fakten)
        if f.podman_ok:
            f.maschinen = p.maschinen()
        if not f.bereit:
            return f, None
        f.images_fehlen = sum(i not in self.podman.images for i in rahmen.images())
        return f, p

    def wahl(self, _parent, titel, text, knoepfe, vorgabe="abbrechen", warnung=False, abbrechen=True):
        self.fragen.append((titel, text, [k for k, _t in knoepfe], vorgabe))
        antwort = self.antworten.get(titel, "abbrechen" if abbrechen else vorgabe)
        assert antwort in ("abbrechen", *(k for k, _t in knoepfe)), (titel, antwort, knoepfe)  # nur, was wirklich angeboten wird
        return antwort

    def titel(self):
        return [f[0] for f in self.fragen]


@pytest.fixture
def lager(monkeypatch):
    lager = Lager()
    monkeypatch.setattr(dc, "verfuegbar", lambda: True)
    monkeypatch.delenv(dc._TESTIMAGE, raising=False)
    monkeypatch.setattr(dc, "_wahl", lager.wahl)
    monkeypatch.setattr(cv, "fakten_lesen", lager.fakten_lesen)
    monkeypatch.setattr(cv, "podman_finden", lambda: "p")
    monkeypatch.setattr(cv, "adresse_im_netz", lambda: "192.168.1.5")
    monkeypatch.setattr(dc, "Podman", lambda p, **k: Podman(p, starter=lager.podman, **k))
    monkeypatch.setattr(cw.web_sync, "hole_fingerabdruck", lambda *_a: FINGERABDRUCK)
    monkeypatch.setattr(cw.Verwaltung, "_pause", lambda *_a: None)
    lager.podman.exec_antwort["psql"] = lager.psql
    lager.tresor = {}
    lager.angemeldet = []

    def anmelden(_client, benutzer, passwort):
        lager.angemeldet.append((benutzer, passwort))
        if lager.podman.admins.get(benutzer) != passwort:
            raise dc.web_sync.AnmeldeFehler("falsch", 401)

    monkeypatch.setattr(dc.web_sync.WebClient, "anmelden", anmelden)
    monkeypatch.setattr(dc.web_tresor, "passwort_lesen", lambda a: lager.tresor.get(a, (None, None))[1])
    monkeypatch.setattr(dc.web_tresor, "verfuegbar", lambda: True)
    monkeypatch.setattr(dc.web_tresor, "passwort_speichern", lambda a, b, p: lager.tresor.__setitem__(a, (b, p)) or True)
    monkeypatch.setattr(dc.web_tresor, "passwort_loeschen", lambda a: lager.tresor.pop(a, None) is not None)
    return lager


@pytest.fixture
def bereich(qtbot, termin, lager, monkeypatch):
    conn, pfad = termin
    ansicht = RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn)
    qtbot.addWidget(ansicht)
    ansicht.resize(1100, 700)
    ansicht.show()

    _dialoge(lager, monkeypatch)
    return ansicht.container


def _dialoge(lager, monkeypatch):
    lager.meldungen = []

    def admin(dialog):
        if isinstance(dialog, dc.RollMeldung):
            lager.meldungen.append(dialog)
            return 0
        assert isinstance(dialog, dc.AdminDialog)
        dialog.passwort_feld.setText("geheim-123")
        dialog.wiederholen_feld.setText("geheim-123")
        dialog._pruefen()
        return dialog.result()

    monkeypatch.setattr(dc, "_ausfuehren", admin)


def fertig(qtbot, bereich):
    """Wartet, bis kein Auftrag mehr läuft und auch keiner folgt."""
    s = bereich.steuerung
    for _ in range(3):
        qtbot.waitUntil(lambda: s.auftrag is None, timeout=15000)
        QApplication.processEvents()


def zeilen(bereich) -> dict[str, dc.KartenZeile]:
    platz = bereich.punkte_platz
    return {z.titel_label.text(): z for z in (platz.itemAt(i).widget() for i in range(platz.count()))}


def schritte(bereich) -> dict[str, dc.KartenZeile]:
    """Die sichtbaren Schritte beider Phasen."""
    return {z.titel_label.text(): z for platz in (bereich.vorbereitung_platz, bereich.tag_platz)
            for z in (platz.itemAt(i).widget() for i in range(platz.count()))}


def stand(bereich) -> str:
    return bereich.karte.titel_label.text()


def laeuft(bereich) -> bool:
    return bereich.steuerung.lage.zustand == "laeuft"


def gestoppt(bereich) -> bool:
    return bereich.steuerung.lage.zustand == "gestoppt"


def stoppen(qtbot, bereich):
    bereich.stoppen_btn.click()
    fertig(qtbot, bereich)


def knoepfe_sichtbar(bereich) -> list[str]:
    return [k.text() for k in bereich.findChildren(QPushButton) if k.isVisible() and k.isEnabled()]


def alte_mehr(bereich):
    return next(k for k in bereich.alte_platz.itemAt(0).widget().findChildren(QPushButton) if k.text() == "Mehr")


def einrichten(qtbot, bereich, lager):
    lager.antworten["Web-Version einrichten"] = "ja"
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)


ZWEITE = "Eintragungen der Richter löschen?"


def _gehoert(bereich, adresse="https://127.0.0.1:5444", schema="termin_1"):
    """Der geöffnete Termin ist der, der unter `adresse` als `schema` veröffentlicht ist."""
    desktop_web.zuordnung_speichern(adresse, bereich.ansicht.aktueller_pfad, schema)


def test_nur_windows_und_nicht_in_der_demo(qtbot, termin, monkeypatch):
    conn, pfad = termin
    for an, demo, erwartet in ((False, False, False), (True, True, False), (True, False, True)):
        monkeypatch.setattr(dc, "verfuegbar", lambda an=an: an)
        ansicht = RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn, demo=demo)
        qtbot.addWidget(ansicht)
        assert (ansicht.container is not None) == erwartet
    monkeypatch.setattr(dc, "verfuegbar", lambda: False)
    monkeypatch.setattr(dc, "steuerung", lambda: pytest.fail("ohne Windows nie fragen"))
    assert dc.beenden_klaeren(None, lambda: None)
    assert dc.web_stand_lesen("https://127.0.0.1:5444") is None


def test_verfuegbar_nur_unter_windows(monkeypatch):
    for plattform, erwartet in (("win32", True), ("linux", False), ("darwin", False)):
        monkeypatch.setattr(dc.sys, "platform", plattform)
        assert dc.verfuegbar() == erwartet and dc.ist_eigene_adresse("https://127.0.0.1:5444") == erwartet
    dc._merken("eigener", "0.0.1")
    assert dc.versions_hinweis() is None


def test_prueft_erst_beim_anzeigen(qtbot, termin, lager, monkeypatch):
    monkeypatch.setattr(dc, "AUTOMATISCH", True)
    conn, pfad = termin
    ansicht = RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn)
    qtbot.addWidget(ansicht)
    QApplication.processEvents()
    assert lager.gelesen == 0 and not lager.podman.aufrufe
    ansicht.show()
    qtbot.waitUntil(lambda: lager.gelesen == 1)
    fertig(qtbot, ansicht.container)
    ansicht.hide()
    ansicht.show()
    fertig(qtbot, ansicht.container)
    assert lager.gelesen == 1  # noch frisch


def test_einrichten_bis_zur_adresse(qtbot, bereich, lager):
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert bereich.haupt_btn.text() == "Einrichten…" and bereich.schild.text() == "nicht eingerichtet"
    einrichten(qtbot, bereich, lager)
    assert laeuft(bereich)
    e = desktop_web.einstellungen_lesen()
    assert (e.adresse, e.benutzer, e.fingerabdruck) == ("https://127.0.0.1:5444", "admin", FINGERABDRUCK)
    assert lager.tresor == {"https://127.0.0.1:5444": ("admin", "geheim-123")}
    # Erst wenn die Richter sich anmelden können, steht die Adresse da.
    assert haupt(bereich) == ["Zugänge anlegen…"] and not bereich.adresse_label.isVisible()
    lager.podman.richter = ["richter1", "richter2"]
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert bereich.adresse_label.text().replace("\u200b", "") == "https://192.168.1.5:5443" and bereich.adresse_label.isVisible()
    assert not dc._merker("begonnen") and lager.angemeldet == []  # vor dem ersten Konto gibt es nichts anzumelden
    assert not bereich.einzelheiten.isVisible()
    # Nirgends in den Einstellungen steht ein Geheimnis.
    alles = " ".join(str(desktop_web._einstellungen().value(k)) for k in desktop_web._einstellungen().allKeys())
    assert "geheim-123" not in alles
    assert lager.podman.inhalte["shs-programm-db-passwort"].decode() not in alles


def test_fehlendes_wird_der_reihe_nach_angeboten(qtbot, bereich, lager, monkeypatch):
    lager.fakten.update(wsl="fehlt", podman_version=None, podman_pfad=None)
    lager.podman.maschinen = []
    getan = []
    monkeypatch.setattr(cv, "startzeit_windows", lambda: 4711)

    def wsl(aktualisieren):
        getan.append("wsl")
        lager.fakten["neustart_noetig"] = True

    def podman(winget, aktualisieren):
        getan.append("podman")
        lager.fakten.update(podman_version=(5, 8, 1), podman_pfad="p")
        return False

    monkeypatch.setattr(cv, "wsl_installieren", wsl)
    monkeypatch.setattr(cv, "podman_installieren", podman)
    texte = []
    monkeypatch.setattr(dc, "_meldung", lambda _p, titel, text, warnung=False: texte.append(text))
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert getan == [] and lager.titel() == ["WSL installieren"]  # abgelehnt: nichts passiert
    titel, text, _knoepfe, vorgabe = lager.fragen[0]
    assert "Administratorrechte: ja" in text and "Neustart" in text and cv.LINK_WSL_LIZENZ in text and vorgabe == "abbrechen"
    lager.antworten.update({"WSL installieren": "ja", "Podman installieren": "ja", "Podman-Maschine anlegen": "ja",
                            "Web-Version einrichten": "ja"})
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert getan == ["wsl"] and "neu gestartet" in texte[0]
    assert int(dc._merker("wsl_neustart", 0)) == 4711
    lager.fakten.update(wsl="ok", neustart_noetig=False)  # nach dem Neustart
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert getan == ["wsl", "podman"]
    assert lager.podman.zaehlen("machine", "init") == 1
    assert laeuft(bereich)
    assert not dc._merker("wsl_neustart")


def test_winget_fehlt(qtbot, bereich, lager, monkeypatch):
    lager.fakten.update(podman_version=None, podman_pfad=None, winget=None)
    monkeypatch.setattr(cv, "podman_installieren", lambda *_a: pytest.fail("kein Umweg"))
    geoeffnet = []
    monkeypatch.setattr(dc, "_url_oeffnen", lambda _p, url, _t: geoeffnet.append(url.toString()))
    lager.antworten["Podman installieren"] = "ja"
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert geoeffnet == [cv.LINK_PODMAN]


def test_rechte_verweigert(qtbot, bereich, lager, monkeypatch):
    lager.fakten.update(firewall="fehlt", weiterleitung="fehlt")
    monkeypatch.setattr(cv, "netz_freigeben", lambda _r: (_ for _ in ()).throw(cv.RechteVerweigert()))
    lager.antworten["Zugriff der Handys"] = "abbrechen"
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert schritte(bereich)["Handys freigeben"].findChild(QPushButton) is None  # vor dem Einrichten nur ein Weg
    einrichten(qtbot, bereich, lager)
    lager.antworten["Zugriff der Handys"] = "ja"
    assert bereich.haupt_btn.text() == "Freigeben…"
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert "Administratorrechte" in bereich.fehler_zeile.text()
    assert "Weiterleitung" in lager.fragen[-1][1] and "Firewall-Regel" in lager.fragen[-1][1]


def test_abbrechen_und_bedienbar(qtbot, bereich, lager):
    frei = threading.Event()
    bereich.steuerung.starten("Lange Arbeit…", lambda a: (frei.set(), a.abbruch.wait(10), a.abbruch.is_set()))
    assert not bereich.haupt_btn.isEnabled() and bereich.auftrag_zeile.isVisible()
    assert not bereich.steuerung.starten("zweite", lambda _a: None)
    qtbot.waitUntil(frei.is_set)
    bereich.abbrechen_btn.click()
    fertig(qtbot, bereich)
    assert bereich.haupt_btn.isEnabled() and not bereich.auftrag_zeile.isVisible()


def test_auftrag_ueberlebt_den_terminwechsel(qtbot, bereich, termin, lager):
    conn, pfad = termin
    frei = threading.Event()
    bereich.steuerung.handeln("Lange Arbeit…", lambda _v: frei.wait(10))
    neu = RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn)
    qtbot.addWidget(neu)
    bereich.ansicht.hide()
    neu.show()
    assert neu.container.auftrag_zeile.isVisible()
    frei.set()
    fertig(qtbot, neu.container)
    assert neu.container.schild.text() == "nicht eingerichtet"


def test_steuerung_ruft_keine_geloeschte_ansicht(qtbot, termin, lager, monkeypatch):
    """UX-Test 25.12.2026: Nach „Anderer Termin“ meldete jede Container-Aktion „Unerwarteter Fehler“, weil der Fortschritt noch an der
    gelöschten Ansicht hing. pytest-qt lässt den Test bei jedem Fehler in einem Slot scheitern."""
    monkeypatch.setattr(dc, "_ausfuehren", lambda _d: 0)
    conn, pfad = termin

    def ansicht():
        neu = RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn)
        neu.show()
        return neu

    alt = ansicht()
    s = alt.container.steuerung
    weiter, laeuft = threading.Event(), threading.Event()

    def arbeit(_verwaltung):
        laeuft.set()
        weiter.wait(10)
        s.melden("Zweiter Schritt…")
        return "fertig"

    danach = []
    alter_bereich = alt.container
    s.handeln("Erster Schritt…", arbeit, danach.append)
    qtbot.waitUntil(laeuft.is_set)
    alt.close()
    shiboken6.delete(alt)
    assert not alter_bereich._sichtbar()
    neu = ansicht()
    qtbot.addWidget(neu)
    texte = []
    s.fortschritt.connect(lambda _t: texte.append(neu.container.auftrag_label.text()))
    s.melden("Zwischenschritt…")
    assert texte == ["Zwischenschritt…"] and neu.container.auftrag_zeile.isVisible()
    weiter.set()
    fertig(qtbot, neu.container)
    assert "Zweiter Schritt…" in texte and danach == ["fertig"]
    assert neu.container.schild.text() == "nicht eingerichtet"
    # Auch was nach dem Auftrag noch von der alten Ansicht kommt, landet in der neuen.
    alter_bereich._neu_fragen("Es hat sich etwas geändert.", lambda _m: pytest.fail("die alte Ansicht fragt nicht mehr"))
    assert "Es hat sich etwas geändert." in neu.container.fehler_zeile.text()
    s._nachgesehen.emit(True, "", s.lage.stand)
    s.pruefen()
    fertig(qtbot, neu.container)


def test_entfernen_nach_terminwechsel_loest_die_verbindung_sichtbar(qtbot, bereich, termin, lager):
    einrichten(qtbot, bereich, lager)
    conn, pfad = termin
    neu = RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn)
    qtbot.addWidget(neu)
    neu.show()
    assert neu.verbindung_schild.text() == "eingerichtet"
    bereich.ansicht.hide()
    bereich._verbindung_loesen()
    assert neu.verbindung_schild.text() == "nicht eingerichtet"


def haupt(ansicht) -> list[str]:
    return [k.text() for k in ansicht.findChildren(QPushButton) if k.objectName() == "primaerButton" and k.isVisibleTo(ansicht)]


def test_immer_genau_ein_hauptknopf_und_zwei_wege(qtbot, bereich, lager):
    ansicht = bereich.ansicht
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert haupt(ansicht) == ["Einrichten…"] and ansicht.schritte.isHidden() and ansicht.container_weg.isHidden()
    einrichten(qtbot, bereich, lager)
    assert haupt(ansicht) == ["Zugänge anlegen…"]
    bereich.server_btn.click()  # der Server hat seine eigene Verbindung, und die fehlt noch
    assert haupt(ansicht) == ["Web-Verbindung…"] and bereich.karte.isHidden() and not ansicht.schritte.isHidden()
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(ANDERER, "chef", "ab" * 32))
    ansicht.aktualisieren()
    assert haupt(ansicht) == ["Für die Richter veröffentlichen…"]
    ansicht.container_weg.click()
    assert haupt(ansicht) == ["Zugänge anlegen…"] and dc.weg() == "rechner" and ansicht.schritte.isHidden()


def test_wer_einen_eigenen_server_hat_sieht_ihn_gleich(qtbot, termin, lager):
    conn, pfad = termin
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(ANDERER, "chef", "ab" * 32))
    ansicht = RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn)
    qtbot.addWidget(ansicht)
    assert not ansicht.schritte.isHidden() and ansicht.container.karte.isHidden() and dc.steuerung().handys_bereit() is None


def test_podman_antwortet_nicht_ist_unklar(qtbot, bereich, lager):
    einrichten(qtbot, bereich, lager)
    lager.fakten.update(podman_version=None, podman_fehler="„podman.exe“ hat nicht rechtzeitig geantwortet.", port_lokal_frei=False)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    alle = zeilen(bereich)
    texte = " ".join(z.erklaerung_label.text() for z in alle.values())
    assert "Noch nicht" not in texte and "benutzt" not in texte
    assert stand(bereich) == "Podman antwortet nicht" and bereich.schild.text() == "läuft"  # die Web-Version selbst meldet sich
    assert "neu starten" not in bereich.stand_text.text() or "nicht neu starten" in bereich.stand_text.text()
    assert "Unklar" in alle["Web-Version geladen"].erklaerung_label.text() and "Unklar" in alle["Anschluss (Port)"].erklaerung_label.text()
    assert [s.text() for s in alle["Podman"].findChildren(dc.Schild)] == ["antwortet nicht"]


SERVER = desktop_web.WebEinstellungen(ANDERER, "chef", "ab" * 32)


def test_jeder_weg_behaelt_seine_verbindung(qtbot, bereich, lager, monkeypatch):
    """Eigener Server und dieser Rechner nebeneinander: Knöpfe und Marken gelten für den gewählten Weg, veröffentlicht wird nur dorthin."""
    ansicht, ziel = bereich.ansicht, []
    monkeypatch.setattr(desktop_web, "termin_veroeffentlichen", lambda *_a: ziel.append(desktop_web.einstellungen_lesen().adresse))
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda *_a: ziel.append(desktop_web.einstellungen_lesen().adresse))
    desktop_web.einstellungen_speichern(SERVER)
    desktop_web.zuordnung_speichern(ANDERER, ansicht.aktueller_pfad, "termin_7")
    ansicht.aktualisieren()
    assert not ansicht.schritte.isHidden() and not ansicht.veroeffentlicht_schild.isHidden()
    ansicht.container_weg.click()  # noch nicht eingerichtet: nichts geht still an den Server
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    lager.antworten["Web-Version starten"] = "abbrechen"
    bereich._tun("veroeffentlichen")
    bereich._tun("holen")
    fertig(qtbot, bereich)
    assert not ziel and not desktop_web.einstellungen_lesen().adresse
    vorbereitet(qtbot, bereich, lager)
    hier = desktop_web.einstellungen_lesen()
    assert (hier.adresse, hier.benutzer) == ("https://127.0.0.1:5444", "admin") and "Web-Verbindung umstellen" not in lager.titel()
    assert not bereich.umfeld().veroeffentlicht  # der Termin steht nur auf dem Server
    bereich._tun("veroeffentlichen")
    bereich.server_btn.click()
    assert desktop_web.einstellungen_lesen() == SERVER and not ansicht.veroeffentlicht_schild.isHidden()
    ansicht.web_holen_btn.click()
    neu = RichterHandyAnsicht(aktueller_pfad=ansicht.aktueller_pfad, conn=ansicht.conn)  # Neustart des Programms
    qtbot.addWidget(neu)
    assert desktop_web.einstellungen_lesen() == SERVER and dc.rechner_verbindung() == hier
    neu.weg_waehlen("rechner")
    assert desktop_web.einstellungen_lesen() == hier
    assert ziel == ["https://127.0.0.1:5444", ANDERER]


def test_eigene_adresse_von_hand_eingetragen_ist_der_andere_weg(qtbot, bereich, monkeypatch):
    bereich.ansicht.weg_waehlen("server")
    desktop_web.einstellungen_speichern(SERVER)
    monkeypatch.setattr(desktop_web, "verbindung_einrichten", lambda _a: desktop_web.einstellungen_speichern(
        desktop_web.WebEinstellungen("https://127.0.0.1:5444", "admin", FINGERABDRUCK)))
    bereich.ansicht.web_verbindung_btn.click()
    assert dc.weg() == "rechner" and desktop_web.einstellungen_lesen().benutzer == "admin"
    bereich.ansicht.weg_waehlen("server")
    assert desktop_web.einstellungen_lesen() == SERVER


def test_verbindung_loesen_laesst_den_server(qtbot, bereich, lager):
    desktop_web.einstellungen_speichern(SERVER)
    bereich.ansicht.weg_waehlen("rechner")
    einrichten(qtbot, bereich, lager)
    lager.antworten["Web-Version entfernen"] = "daten"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert not lager.podman.volumes and not desktop_web.einstellungen_lesen().adresse and not dc.rechner_verbindung().adresse
    bereich.ansicht.weg_waehlen("server")
    assert desktop_web.einstellungen_lesen() == SERVER


@pytest.mark.parametrize("gewaehlt, adresse, konflikt, erwartet", [
    ("rechner", "", False, "https://127.0.0.1:5444"), ("server", "", False, ""), ("rechner", ANDERER, False, ANDERER), ("rechner", "", True, "")])
def test_von_selbst_verbinden_nur_wenn_es_passt(qtbot, bereich, lager, gewaehlt, adresse, konflikt, erwartet):
    einrichten(qtbot, bereich, lager)
    lage = bereich.steuerung.lage
    dc._merken("weg", gewaehlt)
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(adresse))
    if konflikt:
        lage.stand.konflikt = [lage.stand.generation]
    bereich.steuerung._von_selbst_verbinden(lage)
    assert desktop_web.einstellungen_lesen().adresse == erwartet


def _termin_stand(summe: str) -> str:
    return '77\n{"schema": "termin_1", "verein": "HSV Muster", "ort": "", "datum": "2026-11-14", "summe": "%s", "web": 2}\n' % summe


def test_stoppen_fragt_nur_bei_offenem_oder_unklarem(qtbot, bereich, lager, monkeypatch):
    einrichten(qtbot, bereich, lager)
    _gehoert(bereich)
    lager.fragen.clear()
    geholt = []
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda ansicht, *_v: geholt.append(ansicht) or False)
    lager.stand_text = _termin_stand("aa")
    lager.antworten["Web-Version stoppen"] = "holen"
    stoppen(qtbot, bereich)
    titel, text, knoepfe, vorgabe = lager.fragen[-1]
    assert "unklar" in text and "HSV Muster, 14.11.2026" in text and vorgabe == "holen" and "stoppen" in knoepfe
    assert "holt in die geöffnete Datei: " in text
    assert geholt == [bereich.ansicht] and laeuft(bereich)

    dc.web_stand_merken(cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen()).ergebnis_stand(), "termin_1")
    lager.stand_text = _termin_stand("bb")
    lager.antworten["Web-Version stoppen"] = "abbrechen"
    stoppen(qtbot, bereich)
    assert "Noch nicht geholte" in lager.fragen[-1][1] and laeuft(bereich)
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, bereich)
    assert gestoppt(bereich) and "HSV Muster, 14.11.2026" in bereich.stand_text.text() and dc.offene_titel() == ["HSV Muster, 14.11.2026"]
    assert "Noch nicht geholt: HSV Muster, 14.11.2026" in bereich.ansicht.status_label.text()

    bereich._tun("starten")
    fertig(qtbot, bereich)
    lager.stand_text = _termin_stand("aa")
    anzahl = len(lager.fragen)
    stoppen(qtbot, bereich)
    assert len(lager.fragen) == anzahl and gestoppt(bereich)


def test_entfernen_samt_daten(qtbot, bereich, lager, termin):
    einrichten(qtbot, bereich, lager)
    adresse, pfad = "https://127.0.0.1:5444", termin[1]
    desktop_web.zuordnung_speichern(adresse, pfad, "termin_1")
    desktop_web.zuordnung_speichern(ANDERER, pfad, "termin_9")
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    titel, text, knoepfe, vorgabe = lager.fragen[-1]
    assert vorgabe == "abbrechen" and knoepfe == ["container", "daten"]
    for teil in ("shs-programm-g1-db", "shs-programm-g1-daten", "endgültig"):
        assert teil in text
    assert len(lager.podman.container) == 3
    lager.antworten["Web-Version entfernen"] = "daten"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert not lager.podman.container and not lager.podman.volumes and not lager.podman.secrets
    assert desktop_web.einstellungen_lesen() == desktop_web.WebEinstellungen() and not lager.tresor
    # „termin_1“ wäre nach einem neuen Einrichten ein anderer Termin.
    assert desktop_web.zuordnung_lesen(adresse, pfad) is None
    assert desktop_web.zuordnung_lesen(ANDERER, pfad) == "termin_9"


def test_aktualisieren_wird_angeboten(qtbot, termin, bereich, lager, monkeypatch):
    set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=(dc._heute() + timedelta(days=30)).isoformat())
    einrichten(qtbot, bereich, lager)
    assert not bereich.aktualisieren_btn.isEnabled()
    monkeypatch.setattr(dc, "VERSION", "9.9.9")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    zeile = zeilen(bereich)["Version passt nicht"]
    assert f"Web-Version {version.VERSION}, Programm 9.9.9" in zeile.erklaerung_label.text() and "läuft aber noch" in bereich.stand_text.text()
    assert laeuft(bereich) and bereich.haupt_btn.text() == "Aktualisieren…"  # nichts von selbst beendet
    stoppen(qtbot, bereich)
    assert bereich.haupt_btn.text() == "Aktualisieren…"
    starts = lager.podman.zaehlen("start")
    bereich.haupt_btn.click()  # Rückfrage abgelehnt: Der alte startet nicht still
    fertig(qtbot, bereich)
    assert lager.titel()[-1] == "Web-Version aktualisieren" and lager.podman.zaehlen("start") == starts
    lager.antworten["Web-Version aktualisieren"] = "ja"
    assert zeilen(bereich)["Version passt nicht"].findChild(QPushButton) is None  # nur ein Knopf mit diesem Namen
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert "Version passt nicht" not in zeilen(bereich) and laeuft(bereich)
    monkeypatch.setattr(dc, "VERSION", "1.0.0")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert "ist neuer" in bereich.stand_text.text()
    assert not bereich.aktualisieren_btn.isEnabled() and bereich.haupt_btn.text() == "Neu prüfen"
    stoppen(qtbot, bereich)
    assert gestoppt(bereich) and stand(bereich) == "Noch nicht bereit: Programm aktualisieren"


def zwei_staende(lager, monkeypatch):
    """Der alte Container lief nach dem Aktualisieren noch einmal: Stand 1 läuft, Stand 2 ist der neue."""
    monkeypatch.setattr(dc, "VERSION", "9.9.9")
    v = dc.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen())
    with monkeypatch.context() as m:
        m.setattr(cw.Verwaltung, "_reste_entfernen", lambda _s: None)
        v.aktualisieren()
    v.stoppen()
    for rolle in cw.ROLLEN:
        lager.podman(["p", "start", f"shs-programm-g1-{rolle}"])


def test_zwei_staende_entscheidet_der_nutzer(qtbot, bereich, lager, monkeypatch):
    einrichten(qtbot, bereich, lager)
    zwei_staende(lager, monkeypatch)
    lager.stand_text = _termin_stand("aa").replace('"web": 2', '"web": 2, "ergebnisse": 12, "letzte": "2026-11-14T09:30:00+00:00"')
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich).startswith("Zwei Stände") and "nichts gelöscht" in zeilen(bereich)["Zwei Stände"].erklaerung_label.text() and "Version passt nicht" not in zeilen(bereich)
    assert bereich.haupt_btn.text() == "Stand wählen…"
    assert not bereich.aktualisieren_btn.isEnabled() and not bereich.passwort_btn.isEnabled()
    for knopf in (lambda: bereich.haupt_btn, lambda: bereich.entfernen_btn, lambda: zeilen(bereich)["Zwei Stände"].findChild(QPushButton)):
        knopf().click()
        fertig(qtbot, bereich)
        titel, text, knoepfe, vorgabe = lager.fragen[-1]
        assert (titel, knoepfe, vorgabe) == ("Zwei Stände der Web-Version", ["1", "2", "loeschen"], "abbrechen")
        assert f"Stand 1 (Version {version.VERSION}, läuft gerade, " in text and "Stand 2 (Version 9.9.9, gestoppt, " in text
        assert text.count("HSV Muster, 14.11.2026: 12 Ergebnisse, letzte Eintragung im Web 14.11.2026 ") == 2 and "unklar, ob geholt" in text
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
    assert len(lager.podman.volumes) == 2 and lager.podman._finden("shs-programm-g1-proxy")["State"]["Running"]
    lager.antworten["Zwei Stände der Web-Version"] = "2"
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    # Entschieden: oben gilt nur noch der gewählte Stand, der andere steht unter „Einzelheiten“.
    assert laeuft(bereich) and "Zwei Stände" not in zeilen(bereich) and len(lager.podman.volumes) == 2
    assert stand(bereich) == "Noch nicht bereit: Zugänge für die Richter anlegen" and bereich.steuerung.lage.ergebnisse[""]
    assert bereich.passwort_btn.isEnabled() and bereich.stoppen_btn.isEnabled() and dc.steuerung().handys_bereit()
    assert desktop_web.einstellungen_lesen().adresse == "https://127.0.0.1:5444"
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert not stand(bereich).startswith("Zwei Stände")
    lager.antworten.update({"Zwei Stände der Web-Version": "loeschen", "Stand löschen": "1"})
    lager.eintragungen_text = "kaputt"
    bereich.entfernen_btn.click()  # auch beim Entfernen: erst klären, was mit dem anderen ist
    fertig(qtbot, bereich)
    assert "Vor dem Entfernen" in lager.fragen[-3][1]
    assert lager.fragen[-2][2:] == (["1"], "abbrechen") and "endgültig weg" in lager.fragen[-2][1]  # der laufende steht nicht zur Wahl
    assert lager.fragen[-1][0] == ZWEITE and "ließ sich nicht lesen" in lager.fragen[-1][1] and len(lager.podman.volumes) == 2
    lager.eintragungen_text = json.dumps({"schema": "termin_1", "nummer": 4, "nachname": "Muster", "vorname": "Ina",
                                          "ergebnis": {"suche_truemmerfeld": 30, "anzeige_truemmerfeld": 20}}) + "\n"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert "- Nr. 4 Muster, Ina: Trümmerfeld 30/20" in lager.fragen[-1][1] and len(lager.podman.volumes) == 2
    dc.web_stand_merken(dc._gesehen(), "termin_1")  # auch, wenn dieser Stand als geholt gilt
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert "noch nicht geholt" not in lager.fragen[-2][1] and lager.fragen[-1][0] == ZWEITE and "Trümmerfeld 30/20" in lager.fragen[-1][1]
    lager.antworten[ZWEITE] = "ja"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert "Früherer Stand" not in zeilen(bereich)
    assert list(lager.podman.volumes) == ["shs-programm-g2-daten"] and "Zwei Stände" not in zeilen(bereich)
    assert "Stand 1 ist gelöscht" in bereich.ansicht.status_label.text() and laeuft(bereich)


def test_zwei_staende_mit_dem_alten_weiter(qtbot, bereich, lager, monkeypatch):
    """Zwischen Frage und Antwort geändert: neu fragen. Danach geht der alte als neuer Stand weiter, der andere bleibt."""
    einrichten(qtbot, bereich, lager)
    zwei_staende(lager, monkeypatch)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    texte = []

    def wahl(_p, _t, text, _k, **_kw):
        texte.append(text)
        if len(texte) == 1:
            for tun in ("stop", "start"):
                lager.podman(["p", tun, "shs-programm-g1-db"])
        return "1"

    monkeypatch.setattr(dc, "_wahl", wahl)
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert len(texte) == 2 and "neu entscheiden" in texte[1]
    assert sorted(lager.podman.volumes) == ["shs-programm-g2-daten", "shs-programm-g3-daten"]
    assert laeuft(bereich) and "Zwei Stände" not in zeilen(bereich) and stand(bereich).endswith("Zugänge für die Richter anlegen")
    monkeypatch.setattr(dc, "_wahl", lager.wahl)
    zeilen(bereich)["Früherer Stand"].findChild(QPushButton).click()
    fertig(qtbot, bereich)
    assert "Du arbeitest gerade mit Stand 3." in lager.fragen[-1][1]
    for aendern in (("stop", "db"), ("start", "db")):  # am anderen Stand hat jemand etwas getan: neu fragen
        lager.podman(["p", aendern[0], f"shs-programm-g2-{aendern[1]}"])
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich).startswith("Zwei Stände")


def test_stand_loeschen_uebergibt_was_gezeigt_wurde(qtbot, bereich, lager, monkeypatch):
    """Während „Welchen Stand löschen?“ offen ist, trägt jemand im anderen etwas ein: Es wird nichts gelöscht, sondern neu gefragt."""
    einrichten(qtbot, bereich, lager)
    zwei_staende(lager, monkeypatch)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    texte = []

    def wahl(_p, titel, text, _k, **_kw):
        if titel == ZWEITE:
            return "ja"
        texte.append((titel, text))
        if titel != "Stand löschen":
            return "loeschen"
        if len(texte) > 2:
            return "abbrechen"
        for tun in ("start", "stop"):
            lager.podman(["p", tun, "shs-programm-g2-db"])
        return "2"

    monkeypatch.setattr(dc, "_wahl", wahl)
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert [t for t, _x in texte] == ["Zwei Stände der Web-Version", "Stand löschen", "Stand löschen"] and "geändert" in texte[2][1]
    assert sorted(lager.podman.volumes) == ["shs-programm-g1-daten", "shs-programm-g2-daten"]


def test_erneut_versuchen(qtbot, bereich, lager):
    lager.podman.stoerung[("pull", "shs-web")] = Rueckgabe(125, b"", "manifest unknown")
    einrichten(qtbot, bereich, lager)
    assert "Eine andere Version nimmt das Programm nicht" in bereich.fehler_zeile.text() and bereich.erneut_btn.isVisible()
    bereich.erneut_btn.click()
    fertig(qtbot, bereich)
    assert laeuft(bereich) and not bereich.erneut_btn.isVisible()


def test_teststand_ist_sichtbar(qtbot, bereich, lager, monkeypatch):
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert "Teststand" not in zeilen(bereich)
    monkeypatch.setenv(dc._TESTIMAGE, "localhost/shstest-web:dev")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert "localhost/shstest-web:dev" in zeilen(bereich)["Teststand"].erklaerung_label.text()


def test_nur_container_behaelt_die_daten(qtbot, bereich, lager):
    einrichten(qtbot, bereich, lager)
    lager.fakten.update(firewall="fehlt", weiterleitung="fehlt")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    lager.antworten["Web-Version entfernen"] = "container"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert not lager.podman.container and list(lager.podman.volumes) == ["shs-programm-g1-daten"] and lager.podman.secrets
    assert desktop_web.einstellungen_lesen().adresse == "https://127.0.0.1:5444"
    assert lager.titel()[-1] == "Web-Version entfernen"  # ohne Freigabe keine Frage danach
    # Der Überblick erinnert danach nicht mehr an eine alte Version: Das nächste Einrichten nimmt von selbst die passende.
    assert not dc._merker("eigener") and dc.versions_hinweis() is None
    lager.antworten["Web-Version entfernen"] = "abbrechen"
    bereich.entfernen_btn.click()  # später nur noch die Daten
    fertig(qtbot, bereich)
    assert "shs-programm-g1-db" not in lager.fragen[-1][1] and lager.fragen[-1][2][-1] == "daten" and "container" not in lager.fragen[-1][2]


def test_entfernen_bietet_das_sperren_an(qtbot, bereich, lager, monkeypatch):
    einrichten(qtbot, bereich, lager)
    gesperrt = []
    monkeypatch.setattr(cv, "netz_sperren", lambda r: gesperrt.append(r) or lager.fakten.update(firewall="fehlt", weiterleitung="fehlt"))
    lager.antworten.update({"Web-Version entfernen": "container", "Zugriff der Handys sperren": "ja"})
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    titel, text, _knoepfe, vorgabe = lager.fragen[-1]
    assert titel == "Zugriff der Handys sperren" and "Die Web-Version ist entfernt" in text and vorgabe == "ja" and len(gesperrt) == 1


@pytest.mark.parametrize("firewall, weiterleitung, an", [("ok", "ok", True), ("fehlt", "gemischt", True), ("anders", "fehlt", True),
                                                         ("fehlt", "fremd", False), ("fehlt", "fehlt", False),
                                                         ("unklar", "fehlt", True), ("unklar", "fremd", True), ("fehlt", "unklar", True)])
def test_sperren_sobald_etwas_eigenes_da_ist(qtbot, bereich, lager, firewall, weiterleitung, an):
    lager.fakten.update(firewall=firewall, weiterleitung=weiterleitung)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert bereich.sperren_btn.isEnabled() == an


def test_loeschen_weist_auf_ergebnisse_hin_und_holt_zuerst(qtbot, bereich, lager, monkeypatch):
    einrichten(qtbot, bereich, lager)
    _gehoert(bereich)
    lager.stand_text = _termin_stand("aa")
    geholt = []

    def holen(ansicht, *_v):
        geholt.append(ansicht)
        dc.web_stand_merken(dc.web_stand_lesen("https://127.0.0.1:5444", FINGERABDRUCK), "termin_1")
        lager.antworten["Web-Version entfernen"] = "abbrechen"
        return True

    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", holen)
    lager.antworten["Web-Version entfernen"] = "holen"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    erste, zweite = lager.fragen[-2:]
    assert "HSV Muster" in erste[1] and erste[2] == ["holen", "container", "daten"]
    assert "holt in die geöffnete Datei: " in erste[1]
    assert "Noch nicht" not in zweite[1] and zweite[2] == ["container", "daten"] and len(geholt) == 1
    assert len(lager.podman.container) == 3


def test_neue_eintragung_waehrend_der_frage(qtbot, bereich, lager, monkeypatch):
    """Kommt nach dem Lesen noch etwas dazu, wird nichts gelöscht und neu gefragt; eigener und alter Container."""
    einrichten(qtbot, bereich, lager)
    lager.podman.compose_projekt("shs-alt", laeuft=True)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    for titel, oeffnen in (("Web-Version entfernen", bereich.entfernen_btn.click),
                           ("Alte Web-Version löschen", lambda: alte_mehr(bereich).aktion("Samt Daten löschen…").trigger())):
        lager.stand_text = _termin_stand("aa")
        fragen = []

        def wahl(_p, t, text, _k, _titel=titel, _fragen=fragen, **_kw):
            if t == ZWEITE:
                return "ja"
            assert t == _titel
            _fragen.append(text)
            lager.stand_text = _termin_stand("bb")
            return "daten" if len(_fragen) == 1 else "abbrechen"

        monkeypatch.setattr(dc, "_wahl", wahl)
        oeffnen()
        fertig(qtbot, bereich)
        assert len(fragen) == 2 and "neu entscheiden" in fragen[1] and "neu entscheiden" not in fragen[0]
        assert len(lager.podman.container) == 6 and len(lager.podman.volumes) == 2
        assert all(c["State"]["Running"] for c in lager.podman.container.values())


# --- Administrator-Passwort zurücksetzen ---------------------------------------------------------

def test_passwort_zuruecksetzen(qtbot, bereich, lager):
    einrichten(qtbot, bereich, lager)
    adresse = "https://127.0.0.1:5444"
    desktop_web._passwort_merken(desktop_web.einstellungen_lesen(), "geheim-123")
    lager.podman.admins["admin"] = "vergessen-vergessen"
    lager.podman.exec_antwort.clear()
    bereich.passwort_btn.click()  # Rückfrage abgelehnt
    fertig(qtbot, bereich)
    titel, text, _knoepfe, _vorgabe = lager.fragen[-1]
    assert titel == "Administrator-Passwort zurücksetzen" and "„admin“" in text and "überall abgemeldet" in text
    assert lager.podman.admins == {"admin": "vergessen-vergessen"}
    lager.antworten["Administrator-Passwort zurücksetzen"] = "ja"
    lager.tresor[adresse] = ("admin", "alt")
    bereich.passwort_btn.click()
    fertig(qtbot, bereich)
    assert lager.podman.admins == {"admin": "geheim-123"} and lager.tresor == {adresse: ("admin", "geheim-123")}
    assert bereich.ansicht.status_label.text() == "Das Passwort für „admin“ ist geändert. Das Programm hat es sich gemerkt."
    # Noch einmal: Solange das neue nicht gesetzt und gemerkt ist, darf „ist geändert“ vom letzten Mal nicht mehr dastehen.
    bereich._passwort_fragen(["admin"])
    assert bereich.ansicht.status_label.text() == ""
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # die Zeilen von vorher
    knoepfe = [k for k in bereich.findChildren(QPushButton) if k.text() == "Für die Richter veröffentlichen…"]
    assert knoepfe and not any(k.isEnabled() for k in knoepfe)  # sonst fragte es jetzt nach dem Passwort
    fertig(qtbot, bereich)
    assert "ist geändert" in bereich.ansicht.status_label.text() and lager.tresor == {adresse: ("admin", "geheim-123")}
    assert not any("geheim-123" in str(a) for a in lager.podman.aufrufe)


def test_passwort_ohne_merken_loescht_das_alte_aus_dem_tresor(qtbot, bereich, lager, monkeypatch):
    """Und ein langer Benutzername bleibt vollständig, obwohl das Eingabefeld für neue Konten nach 60 Zeichen endet."""
    einrichten(qtbot, bereich, lager)
    lang = "a" * 70
    lager.podman.admins = {lang: "vergessen-vergessen"}
    e = desktop_web.einstellungen_lesen()
    e.benutzer = lang
    desktop_web.einstellungen_speichern(e)
    lager.tresor["https://127.0.0.1:5444"] = (lang, "vergessen-vergessen")

    def dialog(d):
        d.passwort_feld.setText("neu-neu-neu")
        d.wiederholen_feld.setText("neu-neu-neu")
        d.merken_check.setChecked(False)
        d._pruefen()
        return d.result()

    monkeypatch.setattr(dc, "_ausfuehren", dialog)
    lager.antworten["Administrator-Passwort zurücksetzen"] = "ja"
    bereich.passwort_btn.click()
    fertig(qtbot, bereich)
    assert lager.podman.admins == {lang: "neu-neu-neu"} and lager.tresor == {}
    assert bereich.ansicht.status_label.text().endswith("Das Programm merkt es sich bis zum Beenden.")
    assert desktop_web.einstellungen_lesen().benutzer == lang and f"„{lang}“" in lager.fragen[-1][1]


def test_passwort_eines_anderen_kontos_laesst_die_verbindung(qtbot, bereich, lager, monkeypatch):
    einrichten(qtbot, bereich, lager)
    lager.podman.admins["zweiter"] = "alt-alt-alt"
    vorher = dict(lager.tresor), desktop_web.einstellungen_lesen()
    gesehen = []

    def dialog(d):
        gesehen.append([d.name_wahl.itemText(i) for i in range(d.name_wahl.count())])
        d.name_wahl.setCurrentText("zweiter")
        d.passwort_feld.setText("neu-neu-neu")
        d.wiederholen_feld.setText("neu-neu-neu")
        d._pruefen()
        return d.result()

    monkeypatch.setattr(dc, "_ausfuehren", dialog)
    lager.antworten["Administrator-Passwort zurücksetzen"] = "ja"
    bereich.passwort_btn.click()
    fertig(qtbot, bereich)
    assert gesehen == [["admin", "zweiter"]] and lager.podman.admins == {"admin": "geheim-123", "zweiter": "neu-neu-neu"}
    assert (lager.tresor, desktop_web.einstellungen_lesen()) == vorher


def test_passwort_nur_bei_laufendem_passendem_container(qtbot, bereich, lager, monkeypatch):
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert not bereich.passwort_btn.isEnabled()
    einrichten(qtbot, bereich, lager)
    assert bereich.passwort_btn.isEnabled()
    monkeypatch.setattr(dc, "VERSION", "9.9.9")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert not bereich.passwort_btn.isEnabled()
    monkeypatch.setattr(dc, "VERSION", version.VERSION)
    stoppen(qtbot, bereich)
    assert gestoppt(bereich) and not bereich.passwort_btn.isEnabled()


# --- Früh erinnern -------------------------------------------------------------------------------

def test_ueberblick_erinnert_nach_einem_update(qtbot, termin, lager, monkeypatch):
    conn, _pfad = termin

    def titel(ansicht):
        return [z.titel_label.text() for z in ansicht.zeilen]

    set_veranstaltung(conn, verein="HSV Muster", ort="", datum=(dc._heute() + timedelta(days=60)).isoformat())
    dc.steuerung().antwortet = False  # beim Öffnen nachgesehen: Sie läuft nicht
    for merker, zeigt in ((None, ""), (version.VERSION, ""), ("unbekannt", ""), ("0.0.1", "passt nicht mehr"), ("99.0.0", "ist neuer")):
        dc._merken("eigener", merker)
        ansicht = UeberblickAnsicht(conn)
        qtbot.addWidget(ansicht)
        assert any("Web-Version" in t for t in titel(ansicht)) == bool(zeigt)
        assert not zeigt or any(zeigt in t for t in titel(ansicht))
    ziele = []
    ansicht.ziel_gewuenscht.connect(lambda ziel, _a: ziele.append(ziel))
    next(k for k, (ziel, _a) in ansicht._knopf_schluessel.items() if ziel == "web").click()
    assert ziele == ["web"]
    assert not lager.podman.aufrufe and not lager.gelesen  # nur der Merker, kein Podman
    dc._merken("eigener", "0.0.1")
    monkeypatch.setattr(dc, "verfuegbar", lambda: False)
    ansicht.aktualisieren()
    assert not any("Web-Version" in t for t in titel(ansicht))


def _oeffnen(qtbot, lager, monkeypatch, **merker):
    """Programmstart mit eingerichteter Web-Version; liefert, was die Prüfung gefunden hat."""
    dc._steuerung = None
    for name, wert in {"eigener": version.VERSION, "fingerabdruck": FINGERABDRUCK, **merker}.items():
        dc._merken(name, wert)
    monkeypatch.setattr(dc, "AUTOMATISCH", True)
    s, da = dc.steuerung(), []
    s._nachgesehen.connect(lambda *a: da.append(a))
    lager.podman.aufrufe.clear()
    s.beim_oeffnen_pruefen()
    s.beim_oeffnen_pruefen()  # nur einmal je Programmstart
    qtbot.waitUntil(lambda: bool(da), timeout=10000)
    for verboten in (("machine", "start"), ("machine", "init"), ("pull",), ("start",), ("create",), ("run",), ("stop",), ("rm",), ("secret", "create")):
        assert not lager.podman.zaehlen(*verboten), verboten
    return dc.abweichung()


def _netz(monkeypatch, **werte):
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: dc.replace(f, firewall="ok", weiterleitung="ok", **werte) if not werte else dc.replace(f, **werte))


BEREIT = dc.container_weg.Vorbereitet(version.VERSION, "01.12.2026", True, 2, True, True).als_text()


def test_pruefung_beim_oeffnen_alles_in_ordnung(qtbot, lager, monkeypatch):
    _netz(monkeypatch)
    cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen()).starten()
    assert _oeffnen(qtbot, lager, monkeypatch, vorbereitet=BEREIT) is None and dc.steuerung().antwortet
    # Reste, die sich nur mit einem Hilfscontainer klären ließen, bleiben still.
    alt = cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen())
    with monkeypatch.context() as m:
        m.setattr(dc, "VERSION", "9.9.9")
        m.setattr(cw.Verwaltung, "_reste_entfernen", lambda _s: None)
        dc.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen()).aktualisieren()
        for cid in [i for i, c in lager.podman.container.items() if "-g1-" in c["Name"]]:
            del lager.podman.container[cid]
        assert _oeffnen(qtbot, lager, monkeypatch, vorbereitet=BEREIT, eigener="9.9.9") is None
        assert dc.abweichung() is None and dc.start_kasten().auswahl != "aktualisieren"
    assert len(alt._generationen()) == 2


@pytest.mark.parametrize("was, teil", [("podman", "Podman ist nicht mehr installiert"), ("maschine", "kleine Linux"), ("weg", "gelöscht"),
                                       ("images", "mit Internet starten"), ("freigabe", "nicht heran"), ("version", "Programm 9.9.9")])
def test_pruefung_beim_oeffnen_je_abweichung_ein_hinweis(qtbot, termin, lager, monkeypatch, was, teil):
    conn, _pfad = termin
    _netz(monkeypatch)
    cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen()).starten()
    monkeypatch.setattr(cw.web_sync, "hole_fingerabdruck", lambda *_a: "nichts")
    if was == "podman":
        monkeypatch.setattr(cv, "podman_finden", lambda: None)
    elif was == "maschine":
        lager.podman.maschinen = []
    elif was == "weg":
        lager.podman.container.clear()
        lager.podman.volumes.clear()
    elif was == "images":
        lager.podman.images.remove(dc.rahmen().web_image)
    elif was == "freigabe":
        _netz(monkeypatch, firewall="fehlt")
    else:
        monkeypatch.setattr(dc, "VERSION", "9.9.9")
    titel, text = _oeffnen(qtbot, lager, monkeypatch, vorbereitet=BEREIT)
    assert teil in text
    kasten = dc.start_kasten()
    assert (kasten.titel, kasten.text) == (titel, text) and dc._merker("eigener")  # nichts vergessen, bis der Nutzer nachsieht
    ansicht = UeberblickAnsicht(conn)
    qtbot.addWidget(ansicht)
    web = [z for z in ansicht.zeilen if "Web-Version" in z.titel_label.text()]
    assert [z.titel_label.text() for z in web] == [titel] and len(web[0].findChildren(QPushButton)) == 1


def test_pruefung_beim_oeffnen_ohne_laufende_maschine_kein_fehler(qtbot, lager, monkeypatch):
    """Nach einem Neustart steht die Podman-Maschine: Es gilt der letzte bekannte Stand, und nichts wird gestartet."""
    _netz(monkeypatch)
    lager.podman.maschinen[0]["Running"] = False
    assert _oeffnen(qtbot, lager, monkeypatch, vorbereitet=BEREIT) is None
    assert set(lager.podman.aufrufe) == {("machine", "list", "--format", "json")} or not lager.podman.zaehlen("ps")
    lager.podman.stoerung[("machine", "list")] = ContainerFehler("antwortet nicht")
    assert _oeffnen(qtbot, lager, monkeypatch, vorbereitet=BEREIT) is None  # hängt: auch keine Meldung


def test_haengendes_podman_haelt_den_programmstart_nicht_auf(qtbot, lager, monkeypatch):
    frei = threading.Event()
    monkeypatch.setattr(cv, "podman_finden", lambda: frei.wait(20) and None)
    monkeypatch.setattr(cw.web_sync, "hole_fingerabdruck", lambda *_a: frei.wait(20) and "x")
    dc._merken("eigener", version.VERSION)
    monkeypatch.setattr(dc, "AUTOMATISCH", True)
    s = dc.steuerung()
    anfang = time.monotonic()
    s.beim_oeffnen_pruefen()
    assert time.monotonic() - anfang < 0.5 and s.auftrag is None  # nichts ist gesperrt
    da = []
    s._nachgesehen.connect(lambda *a: da.append(a))
    frei.set()
    qtbot.waitUntil(lambda: bool(da))


def test_pruefung_beim_oeffnen_nur_wer_sie_nutzt(qtbot, termin, lager, monkeypatch):
    monkeypatch.setattr(dc, "AUTOMATISCH", True)
    monkeypatch.setattr(dc.threading, "Thread", lambda *_a, **_k: pytest.fail("kein Hintergrundlauf"))
    dc.steuerung().beim_oeffnen_pruefen()
    dc.steuerung().adresse_proben()
    assert not lager.podman.aufrufe and dc.start_kasten() is None and not dc.ueberblick_hinweise(dc._heute())


def test_startfenster_zeigt_den_hinweis(qtbot, lager, monkeypatch):
    from desktop_start import StartDialog
    start = StartDialog()
    qtbot.addWidget(start)
    assert start.web_btn.text() == "Vorbereiten…" and "am Prüfungstag nur noch starten" in start.web_text.text()
    dc._merken("eigener", version.VERSION)
    dc.steuerung()._nachgesehen.emit(False, "podman", None)
    assert "Hilfsprogramm" in start.web_titel.text() and start.web_btn.text() == "Ansehen…"
    dc.steuerung()._nachgesehen.emit(True, "", None)
    assert start.web_btn.text() == "Weiter…" and "Es fehlt noch" in start.web_text.text()  # benutzt, aber noch nicht fertig vorbereitet


def test_spaete_antwort_ueberschreibt_nichts_neueres(qtbot, bereich, lager):
    einrichten(qtbot, bereich, lager)
    bereich.steuerung._nachgesehen_merken(False, "weg", cw.Stand())  # gelesen vor dem Einrichten
    assert dc._merker("eigener") == version.VERSION and dc.abweichung() is None


def test_merker_folgt_der_ansicht(qtbot, bereich, lager, monkeypatch):
    einrichten(qtbot, bereich, lager)
    assert dc.versions_hinweis() is None and dc._merker("eigener") == version.VERSION
    monkeypatch.setattr(dc, "VERSION", "99.9.9")
    titel, text = dc.versions_hinweis()
    assert "passt nicht mehr" in titel and "99.9.9" in text and "Internet" in text
    monkeypatch.setattr(dc, "VERSION", version.VERSION)
    lager.antworten["Web-Version entfernen"] = "daten"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert not dc._merker("eigener")


def test_nach_podman_ausfall_kein_einrichten(qtbot, bereich, lager):
    einrichten(qtbot, bereich, lager)
    lager.fakten.update(podman_version=None, podman_pfad=None)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert "fehlt" in stand(bereich).lower() or "Noch nicht" in stand(bereich)
    assert bereich.haupt_btn.text() in ("Einrichten…", "Weiter einrichten…")


def test_testimage_gilt_nicht_im_ausgelieferten_programm(monkeypatch):
    monkeypatch.setenv(dc._TESTIMAGE, "localhost/shstest-web:dev")
    assert dc.rahmen().teststand
    monkeypatch.setattr(dc.sys, "frozen", True, raising=False)
    monkeypatch.setattr(dc.sys, "_MEIPASS", os.path.dirname(dc.__file__), raising=False)
    assert not dc.rahmen().teststand and "shstest" not in dc.rahmen().web_image


def test_podman_texte_sind_nie_html(qtbot, bereich, lager):
    boese = "<b>fett</b><img src=x>"
    bereich.steuerung.fehler = boese
    bereich.aktualisieren()
    assert bereich.fehler_zeile.text() == boese and bereich.fehler_zeile.text_label.textFormat() == Qt.PlainText
    dc._meldung(None, "Titel", boese)
    assert lager.meldungen[-1].textfeld.toPlainText() == boese


def test_installieren_und_maschine_nur_unter_der_sperre(qtbot, bereich, lager, monkeypatch):
    """Zwei Programmfenster richten nicht gleichzeitig dasselbe ein."""
    getan = []
    monkeypatch.setattr(cv, "wsl_installieren", lambda *_a: getan.append("wsl"))
    monkeypatch.setattr(cv, "podman_installieren", lambda *_a: getan.append("podman"))
    monkeypatch.setattr(cv, "startzeit_windows", lambda: 1)
    monkeypatch.setattr(dc, "_meldung", lambda *_a, **_k: None)
    lager.antworten.update({"WSL installieren": "ja", "Podman installieren": "ja", "Podman-Maschine anlegen": "ja"})
    with cw.sperre(dc.rahmen()):
        for lage in (dict(wsl="fehlt"), dict(wsl="ok", podman_version=None, podman_pfad=None), dict(podman_version=(5, 8, 1), podman_pfad="p")):
            lager.fakten.update(lage)
            lager.podman.maschinen = []
            bereich.steuerung.pruefen()
            fertig(qtbot, bereich)
            bereich.haupt_btn.click()
            fertig(qtbot, bereich)
            assert "anderes Programmfenster" in bereich.fehler_zeile.text(), lage
        lager.podman.maschinen = [{"Name": "podman-machine-default", "Running": False, "Default": True}]
        bereich.steuerung.handeln("x", lambda v: getan.append("maschine"))
        fertig(qtbot, bereich)
    assert not getan and not lager.podman.zaehlen("machine", "init") and not lager.podman.zaehlen("machine", "start")


def test_alte_container(qtbot, bereich, lager):
    lager.podman.compose_projekt("shs-alt", laeuft=True)
    lager.podman.compose_projekt("fremd", db="docker.io/library/mysql:8")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert bereich.alte_platz.count() == 1 and bereich.alte_karte.isVisible()

    def knopf(text):
        return next(k for k in bereich.alte_platz.itemAt(0).widget().findChildren(QPushButton) if k.text() == text)

    assert "Version 1.0.60" in bereich.alte_platz.itemAt(0).widget().erklaerung_label.text()
    assert "Passt nicht zum Programm" in bereich.alte_platz.itemAt(0).widget().erklaerung_label.text()
    lager.antworten["Web-Version stoppen"] = "stoppen"
    knopf("Stoppen…").click()
    fertig(qtbot, bereich)
    knopf("Starten").click()  # Hinweis auf die Version, abgelehnt
    fertig(qtbot, bereich)
    assert "1.0.60" in lager.fragen[-1][1] and bereich.alte_platz.itemAt(0).widget().findChildren(QPushButton)[0].text() == "Starten"
    lager.antworten["Alte Web-Version starten"] = "ja"
    knopf("Starten").click()
    fertig(qtbot, bereich)
    knopf("Stoppen…").click()
    fertig(qtbot, bereich)
    alte_mehr(bereich).menu().aboutToShow.emit()
    assert [a.text() for a in alte_mehr(bereich).menu().actions()] == ["Samt Daten löschen…"]  # Marco 25.12.2026: kein „Nur Container“
    knopf("Mehr").aktion("Samt Daten löschen…").trigger()
    fertig(qtbot, bereich)
    titel, text, knoepfe, vorgabe = lager.fragen[-1]
    assert vorgabe == "abbrechen" and "shs-alt_web_1" in text and "shs-alt_shs_postgres_daten" in text and knoepfe == ["daten"]
    lager.antworten["Alte Web-Version löschen"] = "daten"
    knopf("Mehr").aktion("Samt Daten löschen…").trigger()  # gestoppt: was darin ist, ließ sich nicht lesen, also zweite Frage
    fertig(qtbot, bereich)
    assert lager.fragen[-1][0] == ZWEITE and "ließ sich nicht lesen" in lager.fragen[-1][1] and lager.fragen[-1][3] == "abbrechen"
    assert "shs-alt_shs_postgres_daten" in lager.podman.volumes
    lager.antworten[ZWEITE] = "ja"
    knopf("Mehr").aktion("Samt Daten löschen…").trigger()
    fertig(qtbot, bereich)
    assert not bereich.alte_karte.isVisible() and "Gelöscht: die alte Web-Version „shs-alt“" in bereich.ansicht.status_label.text()
    assert list(lager.podman.volumes) == ["fremd_shs_postgres_daten"] and len(lager.podman.container) == 3


def test_alte_daten_ohne_container_und_ihre_pruefungen(qtbot, bereich, lager):
    lager.podman.compose_projekt("shs-alt", laeuft=True)
    lager.stand_text = _termin_stand("aa")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    karte = bereich.alte_platz.itemAt(0).widget()
    assert "Enthält: HSV Muster, 14.11.2026" in karte.erklaerung_label.text()
    lager.podman.container.clear()  # jemand hat die Container von Hand gelöscht
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    karte = bereich.alte_platz.itemAt(0).widget()
    assert [k.text() for k in karte.findChildren(QPushButton)] == ["Daten löschen…"] and "HSV Muster" in karte.erklaerung_label.text()
    lager.antworten.update({"Alte Web-Version löschen": "daten", ZWEITE: "ja"})
    karte.findChild(QPushButton).click()
    fertig(qtbot, bereich)
    assert lager.titel()[-1] == ZWEITE and "gestoppt" not in lager.fragen[-1][1]  # starten ließe sie sich nicht mehr
    assert "In dieser alten Web-Version stehen: HSV Muster" in lager.fragen[-2][1] and not bereich.alte_karte.isVisible() and not lager.podman.volumes
    assert dc._gesehen("shs-alt") is None


def test_ergebnisse_eines_alten_containers_holen(qtbot, bereich, lager, monkeypatch):
    """Ist das Programm mit dem alten Container verbunden, zählt das Geholte auch dort; ein anderer Server zählt nie."""
    lager.podman.compose_projekt("shs-alt", laeuft=True, port=5443)
    lager.stand_text = _termin_stand("aa")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    lager.antworten["Alte Web-Version löschen"] = "abbrechen"

    def fragen():
        alte_mehr(bereich).aktion("Samt Daten löschen…").trigger()
        fertig(qtbot, bereich)
        return lager.fragen[-1]

    assert fragen()[2] == ["daten"] and "Web-Verbindung" in lager.fragen[-1][1]  # nicht verbunden: kein Knopf im Kreis
    assert dc.web_stand_lesen(ANDERER, FINGERABDRUCK) is None
    adresse = f"https://{socket.gethostname()}:5443"
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(adresse, "chef", FINGERABDRUCK))
    assert fragen()[2] == ["daten"]  # geöffnet ist ein anderer Termin: hier käme nichts an
    _gehoert(bereich, adresse)
    assert fragen()[2] == ["holen", "daten"]
    lager.podman.compose_projekt("shs-anderer", port=5000)  # ein zweiter alter Container auf demselben Rechner
    gruppen = {g.projekt: g for g in cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen()).alte_gruppen()}
    assert dc._verbunden(gruppen["shs-alt"]) and not dc._verbunden(gruppen["shs-anderer"])
    del gruppen
    assert dc.web_stand_lesen(adresse, "ab" * 32) is None  # anderes Zertifikat
    dc.web_stand_merken(dc.web_stand_lesen(adresse, FINGERABDRUCK), "termin_1")
    assert fragen()[2] == ["daten"] and "Noch nicht" not in lager.fragen[-1][1]


def test_zwei_alte_container_mit_demselben_port(qtbot, bereich, lager):
    """Verbunden ist nur der laufende. Den anderen zu löschen vergisst weder die Adresse noch das Passwort, und es holt nichts Fremdes."""
    lager.podman.compose_projekt("shs-alt", laeuft=True, port=5443)
    lager.podman.compose_projekt("shs-test", port=5443)
    lager.stand_text = _termin_stand("aa")
    verbindung = desktop_web.WebEinstellungen(f"https://{socket.gethostname()}:5443", "chef", FINGERABDRUCK)
    desktop_web.einstellungen_speichern(verbindung)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    gruppen = {g.projekt: g for g, _laeuft in bereich.steuerung.lage.alte}
    assert dc._verbunden(gruppen["shs-alt"]) and not dc._verbunden(gruppen["shs-test"])
    dc._gesehen_merken(("5", [cw.TerminStand("termin_1", "Verein B, 14.11.2026", "x", 0, 3)]), "shs-test")
    lager.antworten.update({"Alte Web-Version löschen": "daten", ZWEITE: "ja"})
    bereich._alte_loeschen(gruppen["shs-test"])
    fertig(qtbot, bereich)
    frage = lager.fragen[-2]
    assert frage[2] == ["daten"]
    assert [g.projekt for g, _laeuft in bereich.steuerung.lage.alte] == ["shs-alt"]
    assert desktop_web.einstellungen_lesen() == verbindung
    # Läuft keiner von beiden, ist es unklar: auch dann nichts vergessen.
    lager.podman.compose_projekt("shs-test", port=5443)
    bereich.steuerung.handeln("", lambda v: v.alte_stoppen(gruppen["shs-alt"]))
    fertig(qtbot, bereich)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert len(bereich.steuerung.lage.alte) == 2 and not any(dc._verbunden(g) for g, _laeuft in bereich.steuerung.lage.alte)


def test_admin_dialog_prueft_eingaben(qtbot):
    dialog = dc.AdminDialog()
    qtbot.addWidget(dialog)
    for name, eins, zwei, teil in (("", "12345678", "12345678", "Benutzernamen"), ("a", "kurz", "kurz", "8 Zeichen"),
                                   ("a", "12345678", "12345679", "nicht gleich")):
        dialog.name_feld.setText(name)
        dialog.passwort_feld.setText(eins)
        dialog.wiederholen_feld.setText(zwei)
        dialog._pruefen()
        assert teil in dialog.hinweis.text() and dialog.result() != QDialog.Accepted
    dialog.wiederholen_feld.setText("12345678")
    dialog._pruefen()
    assert dialog.result() == QDialog.Accepted


# --- Einmal vorbereiten, am Prüfungstag nur starten (Marco 25.12.2026) ---------------------------

TAG = "2026-11-14"


@pytest.fixture
def tag(termin, monkeypatch):
    """Heute ist der Prüfungstag des geöffneten Termins, mit einem Hund ohne Ergebnis."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum=TAG)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    return conn, pfad


def vorbereitet(qtbot, bereich, lager):
    einrichten(qtbot, bereich, lager)
    lager.podman.richter = ["richter1", "richter2"]
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)


def test_vorbereitung_klappt_zusammen_und_ist_gestoppt_sichtbar(qtbot, bereich, lager):
    vorbereitet(qtbot, bereich, lager)
    assert bereich.haupt_btn.text() == "Ausprobieren…" and stand(bereich) == "Fast bereit: Einmal alles ausprobieren"
    stoppen(qtbot, bereich)
    assert bereich.haupt_btn.text() == "Ausprobieren…" and "Vollständig geprüft" not in bereich.stand_text.text()
    morgen = dc._heute() + timedelta(days=1)
    assert dc.ueberblick_hinweise(morgen)[0].text == "Es fehlt noch: einmal alles ausprobieren, Termin veröffentlichen"
    bereich._tun("starten")
    fertig(qtbot, bereich)
    assert bereich.vorbereitung_schild.isHidden() and "Alles ausprobieren" in schritte(bereich)
    lager.antworten["Es fehlt noch: Termin veröffentlichen"] = "stoppen"
    bereich._tun("probe")
    fertig(qtbot, bereich)
    # UX-Test 27.12.2026: Ohne den veröffentlichten Termin ist nichts „bereit“, und der Knopf dafür ist vorgewählt.
    titel, text, knoepfe, vorgabe = lager.fragen[-1]
    assert (titel, knoepfe, vorgabe) == ("Es fehlt noch: Termin veröffentlichen", ["veroeffentlichen", "stoppen", "laufen"], "veroeffentlichen")
    assert "schon zu Hause" in text and "Prüfungstag genügt" not in text
    assert gestoppt(bereich) and stand(bereich) == "Es fehlt noch: Termin veröffentlichen" and bereich.haupt_btn.text() == container_weg.VEROEFFENTLICHEN
    assert bereich.vorbereitung_schild.isHidden() and "Termin veröffentlichen" in schritte(bereich)
    bereich._tun("starten")
    fertig(qtbot, bereich)
    _mit_termin(qtbot, bereich, lager, web=0)
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    lager.antworten["Bereit für den Prüfungstag"] = "stoppen"
    bereich._tun("probe")
    fertig(qtbot, bereich)
    titel, text, knoepfe, _vorgabe = lager.fragen[-1]
    assert (titel, knoepfe) == ("Bereit für den Prüfungstag", ["stoppen", "laufen"])
    assert "2 Zugänge" in text and "kein Internet" in text and "https://192.168.1.5:5443" in text and "Firewall" in text
    assert gestoppt(bereich) and stand(bereich) == "Bereit für den Prüfungstag" and bereich.haupt_btn.text() == "Starten"
    assert bereich.vorbereitung_schild.isVisible() and bereich.vorbereitung_platz.count() == 0
    bereich.vorbereitung_btn.click()
    assert bereich.vorbereitung_platz.count() == 5


def test_ausprobieren_sagt_was_fehlt(qtbot, bereich, lager, monkeypatch):
    texte = []
    monkeypatch.setattr(dc, "_meldung", lambda _p, titel, text, warnung=False: texte.append((titel, text)))
    einrichten(qtbot, bereich, lager)
    lager.fakten["netze"] = [cv.Netz("Heimnetz", 0, ["192.168.1.5"])]
    bereich._tun("probe")
    fertig(qtbot, bereich)
    assert texte[-1][0] == "Noch nicht bereit" and "Zugänge für die Richter anlegen" in texte[-1][1]
    assert "zählt erst am Prüfungsort" in texte[-1][1]
    assert not dc._vorbereitet(version.VERSION).probiert


def test_pruefungstag_ganz_ohne_internet(qtbot, tag, bereich, lager, monkeypatch):
    """Nach der Vorbereitung und einem Neustart: Starten (auch die Podman-Maschine), veröffentlichen, holen, stoppen, nie laden."""
    vorbereitet(qtbot, bereich, lager)
    stoppen(qtbot, bereich)
    lager.antworten["Web-Version stoppen"] = "stoppen"
    if laeuft(bereich):
        stoppen(qtbot, bereich)
    lager.podman.maschinen[0]["Running"] = False  # Rechner neu gestartet
    lager.podman._pull = lambda *_a: pytest.fail("nachgeladen")
    monkeypatch.setattr(cv, "internet_da", lambda: pytest.fail("Internet geprüft"))
    lager.podman.aufrufe.clear()
    lager.angemeldet.clear()
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Die Web-Version ist aus" and bereich.haupt_btn.text() == "Starten"
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert laeuft(bereich) and lager.podman.zaehlen("machine", "start") == 1 and lager.angemeldet == [("admin", "geheim-123")]
    assert "https://192.168.1.5:5443" in bereich.ansicht.status_label.text()
    assert stand(bereich) == "Es fehlt noch: Termin veröffentlichen"

    def hoch(ansicht, _verbindung):
        desktop_web.zuordnung_speichern(dc.rahmen().adresse, ansicht.aktueller_pfad, "termin_1")
        lager.stand_text = _termin_stand("aa").replace('"web": 2', '"web": 0')
        dc.web_stand_merken(dc.web_stand_lesen(dc.rahmen().adresse), "termin_1", nur_ohne_eintraege=True)

    monkeypatch.setattr(desktop_web, "termin_veroeffentlichen", hoch)
    geholt = []
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda a, *_v: geholt.append(a))
    bereich.haupt_btn.click()
    assert stand(bereich) == "Die Richter können eintragen" and bereich.schild.text() == "bereit"
    assert bereich.haupt_btn.text() == "Ergebnisse der Richter holen…" and dc.steuerung().handys_bereit() is True
    bereich.haupt_btn.click()
    assert geholt == [bereich.ansicht]
    lager.stand_text = "77\n"  # jemand löscht den Termin im Browser
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Es fehlt noch: Termin veröffentlichen"
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, bereich)
    assert gestoppt(bereich) and not lager.podman.zaehlen("pull")
    assert all("never" in a or "--pull=never" in a for a in lager.podman.aufrufe if a[0] in ("create", "run"))


def test_anderes_wlan_am_pruefungsort(qtbot, tag, bereich, lager):
    """Neue Adresse: Zertifikat, Fingerabdruck und Konten bleiben, die neue Adresse steht oben. „Öffentlich“ ist genau ein Schritt."""
    vorbereitet(qtbot, bereich, lager)
    vorher, zertifikate = desktop_web.einstellungen_lesen(), set(lager.podman.secrets)
    lager.fakten["netze"] = [cv.Netz("Gast", 0, ["10.0.0.7"])]
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Noch nicht bereit: WLAN auf „Privat“ stellen" and bereich.haupt_btn.text() == "Windows-Einstellungen öffnen"
    assert not bereich.adresse_platz.isVisible() and dc.steuerung().handys_bereit() is False
    lager.fakten["netze"] = [cv.Netz("Gast", 1, ["10.0.0.7"])]
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert "10.0.0.7" in bereich.adresse_label.text().replace("\u200b", "") and "Die Adresse ist neu" in bereich.stand_text.text()
    assert bereich.steuerung.lage.stand.aktuell and set(lager.podman.secrets) == zertifikate
    assert desktop_web.einstellungen_lesen() == vorher and lager.podman.admins


def test_leises_nachsehen_bemerkt_das_oeffentliche_wlan(qtbot, tag, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    neu = [cv.Netz("Verein", 0, ["192.168.1.5"])]
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: dc.replace(f, netze=neu))
    aufrufe = len(lager.podman.aufrufe)
    bereich.steuerung.leise_nachsehen()
    assert bereich.haupt_btn.isEnabled()
    qtbot.waitUntil(lambda: "Privat" in stand(bereich))
    assert len(lager.podman.aufrufe) == aufrufe  # Konten sind da: kein Podman
    monkeypatch.setattr(cw.web_sync, "hole_fingerabdruck", lambda *_a: "x")
    lager.podman([ "p", "stop", "shs-programm-g1-proxy"])
    bereich.steuerung.leise_nachsehen()
    qtbot.waitUntil(lambda: not laeuft(bereich) and bereich.steuerung.auftrag is None, timeout=8000)


def _leise(qtbot, bereich):
    s = bereich.steuerung
    s.ergebnisse_zeit = float("-inf")
    s.leise_nachsehen()
    qtbot.waitUntil(lambda: not s._leise, timeout=8000)
    fertig(qtbot, bereich)


def test_leises_nachsehen_liest_auch_die_ergebnisse(qtbot, tag, bereich, lager, monkeypatch):
    """Ein Richter trägt etwas ein, jemand löscht den Termin im Browser, die Liste ist nicht lesbar: Oben steht es ohne „Neu prüfen“."""
    vorbereitet(qtbot, bereich, lager)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: f)
    _mit_termin(qtbot, bereich, lager)
    assert stand(bereich) == "Die Richter können eintragen"
    lager.stand_text = "77\n"
    _leise(qtbot, bereich)
    assert stand(bereich) == "Es fehlt noch: Termin veröffentlichen"
    lager.stand_text = _termin_stand("bb")
    _leise(qtbot, bereich)
    assert stand(bereich) == "Die Richter können eintragen" and dc._gesehen()[1][0].pruefsumme == "bb"
    lager.stand_text = "kaputt"
    _leise(qtbot, bereich)
    assert stand(bereich) == "Die Richter können eintragen"  # einmal zu langsam ist noch nicht „unklar“
    bereich.steuerung.leise_nachsehen()  # liest gleich wieder, nicht erst nach zwei Minuten
    qtbot.waitUntil(lambda: stand(bereich) == "Unklar, ob der Termin in der Web-Version steht", timeout=8000)
    lager.stand_text = _termin_stand("bb")
    qtbot.waitUntil(lambda: not bereich.steuerung._leise)
    bereich.steuerung.leise_nachsehen()
    qtbot.waitUntil(lambda: stand(bereich) == "Die Richter können eintragen", timeout=8000)


@pytest.mark.parametrize("was, erwartet", [("netz", "Unklar, ob die Handys herankommen"), ("konten", "Unklar, ob die Richter eintragen können")])
def test_zweimal_nicht_lesbar_ist_unklar(qtbot, tag, bereich, lager, monkeypatch, was, erwartet):
    """Der erste Fehlschlag lässt alles stehen und liest von selbst bald noch einmal, der zweite in Folge heißt „Unklar“."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    gut = bereich.steuerung.lage.fakten
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: gut)
    merker, versuche = str(dc._merker("vorbereitet")), []

    def scheitert(*_a):
        versuche.append(stand(bereich))
        if was == "konten":
            raise ContainerFehler("zu langsam")
        return dc.replace(bereich.steuerung.lage.fakten, netze=None, firewall="unklar")

    with monkeypatch.context() as m:
        m.setattr(*((cv, "netz_lesen") if was == "netz" else (cw.Verwaltung, "konten")), scheitert)
        _leise(qtbot, bereich)
        assert stand(bereich) == "Die Richter können eintragen" and dc.steuerung().handys_bereit() is True and len(versuche) == 1
        bereich.steuerung.gescheitert.clear()
        monkeypatch.setattr(dc, "AUTOMATISCH", True)
        monkeypatch.setattr(dc, "_BALD_MS", 50)
        _leise(qtbot, bereich)
        qtbot.waitUntil(lambda: stand(bereich) == erwartet, timeout=8000)
        assert len(versuche) == 3 and set(versuche) == {"Die Richter können eintragen"}
        monkeypatch.setattr(dc, "AUTOMATISCH", False)
        assert str(dc._merker("vorbereitet")) == merker  # die letzte Prüfung gilt weiter
    _leise(qtbot, bereich)
    assert stand(bereich) == "Die Richter können eintragen" and not bereich.steuerung.gescheitert


def test_anderswo_geloeschte_zugaenge_fallen_auf(qtbot, tag, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: f)
    _mit_termin(qtbot, bereich, lager)
    lager.podman.richter = []
    _leise(qtbot, bereich)
    assert stand(bereich) == "Noch nicht bereit: Zugänge für die Richter anlegen"


def test_spaetes_leises_ergebnis_stoert_keinen_auftrag(qtbot, tag, bereich, lager):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    s, ende = bereich.steuerung, threading.Event()
    davor = s.lage
    neuer = ("77", [cw.TerminStand("termin_1", "HSV Muster, 14.11.2026", "spaet", 3)])
    s.starten("Etwas läuft…", lambda _a: ende.wait(10))
    s._leise_uebernehmen(davor, davor.fakten, True, (["admin"], 2), (davor.ergebnisse[""], neuer))
    assert s.lage is davor and davor.ergebnisse[""] is not neuer
    ende.set()
    fertig(qtbot, bereich)
    s.lage = dc.replace(davor)
    s._leise_uebernehmen(davor, davor.fakten, True, (["admin"], 2), (davor.ergebnisse[""], neuer))
    assert s.lage.ergebnisse[""] is not neuer


def test_fremde_sperre_haelt_das_fenster_nur_kurz_auf(qtbot, tag, bereich, lager):
    """Ein anderes Programm sperrt die Termin-Datei: Datum und Titel gelten wie zuletzt gelesen, und das Fenster friert nicht ein."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    desktop_web.zuordnung_vergessen(dc.rahmen().adresse, bereich.ansicht.aktueller_pfad)
    bereich.aktualisieren()
    vorher = stand(bereich), dc.offene_termine()
    assert vorher[1] == (("HSV Muster, 14.11.2026",), ())
    conn, pfad = tag
    with closing(sqlite3.connect(pfad, isolation_level=None)) as fremd:
        fremd.execute("BEGIN EXCLUSIVE")
        anfang = time.monotonic()
        for _ in range(5):
            bereich.aktualisieren()
        assert time.monotonic() - anfang < 2.5 and (stand(bereich), dc.offene_termine()) == vorher
        assert "ließ sich nicht prüfen" in dc._pruefungen(None, conn).eigener
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] > 1000
        fremd.execute("ROLLBACK")
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum="2026-11-20")
    bereich.steuerung.kopf_pause = float("-inf")
    assert dc.pruefungsdatum(conn) == date(2026, 11, 20)


def test_leises_nachsehen_ueberholt_das_holen_nicht(qtbot, tag, bereich, lager):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    s = bereich.steuerung
    davor, neuer = s.lage.ergebnisse[""], ("77", [cw.TerminStand("termin_1", "HSV Muster, 14.11.2026", "neu", 3)])
    s.lage.ergebnisse[""] = neuer  # das Holen war schneller
    s._leise_uebernehmen(s.lage, s.lage.fakten, True, None, (davor, davor))
    assert s.lage.ergebnisse[""] is neuer


def test_nach_dem_holen_gleich_wieder_lesen(qtbot, tag, bereich, lager, monkeypatch):
    """Das Holen merkt den Stand VOR dem Abruf. Trägt ein Richter währenddessen etwas ein, steht es beim nächsten leisen Nachsehen oben."""
    vorbereitet(qtbot, bereich, lager)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: f)
    _mit_termin(qtbot, bereich, lager)
    s = bereich.steuerung
    davor = s.lage.ergebnisse[""]
    lager.stand_text = _termin_stand("neu")
    s.ergebnisse_zeit = time.monotonic()  # gerade erst gelesen
    dc.web_stand_merken(davor, "termin_1")
    assert dc.offene_termine() == ((), ())
    s.leise_nachsehen()
    qtbot.waitUntil(lambda: not s._leise, timeout=5000)
    assert s.lage.ergebnisse[""][1][0].pruefsumme == "neu" and dc.offene_termine() != ((), ())


def test_endstand_gilt_nicht_nach_einem_start_ohne_das_programm(qtbot, lager, monkeypatch):
    """Auch das Nachsehen beim Öffnen des Programms bemerkt das, nicht erst die Ansicht."""
    monkeypatch.setattr(dc, "_steuerung", None)  # das Programm wurde gerade erst geöffnet
    v = cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen())
    v.starten()
    _ergebnis, herkunft = v.stoppen_und_lesen()
    dc._merken("endstand", herkunft or v.stand().generation.herkunft)
    dc.steuerung()._nachgesehen_merken(False, "", v.stand(nur_lesen=True))
    assert dc._merker("endstand")
    v.starten()
    v.stoppen()
    dc.steuerung()._nachgesehen_merken(False, "", v.stand(nur_lesen=True))
    assert not dc._merker("endstand")


def test_laeuft_aber_antwortet_nicht(qtbot, tag, bereich, lager, monkeypatch):
    """Podman sagt „läuft“, die Adresse schweigt: nie „können eintragen“, und das leise Nachsehen löst nicht jedes Mal eine volle Prüfung aus."""
    vorbereitet(qtbot, bereich, lager)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: f)
    _mit_termin(qtbot, bereich, lager)
    monkeypatch.setattr(cw.web_sync, "hole_fingerabdruck", lambda *_a: "x")
    _leise(qtbot, bereich)
    assert laeuft(bereich) and stand(bereich) == "Noch nicht bereit: Die Web-Version antwortet nicht" and bereich.stoppen_btn.isEnabled()
    assert bereich.steuerung.handys_bereit() is False
    geprueft = []
    monkeypatch.setattr(bereich.steuerung, "pruefen", lambda *_a, **_k: geprueft.append(1))
    _leise(qtbot, bereich)
    monkeypatch.setattr(cw.web_sync, "hole_fingerabdruck", lambda *_a: FINGERABDRUCK)
    _leise(qtbot, bereich)
    assert not geprueft and stand(bereich) == "Die Richter können eintragen" and bereich.steuerung.handys_bereit() is True


def test_ohne_fingerabdruck_wird_nichts_behauptet():
    assert dc._antwortet("https://127.0.0.1:5444", "") is None is dc._antwortet("https://127.0.0.1:5444", None)


def test_alles_geholt_nur_wenn_das_programm_es_zuletzt_gelesen_hat(qtbot, tag, bereich, lager, monkeypatch):
    """Selbst gestoppt und danach gelesen: belegt. Lief die Web-Version ohne das Programm weiter, heißt es „Unklar“, auch im Überblick."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    monkeypatch.setattr(dc, "_heute", lambda: date(2026, 11, 16))  # am Folgetag könnte die Prüfung noch weitergehen
    stoppen(qtbot, bereich)
    assert gestoppt(bereich) and stand(bereich) == "Die Web-Version ist aus" and "alle Eintragungen der Richter geholt" in bereich.stand_text.text()
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert "alle Eintragungen der Richter geholt" in bereich.stand_text.text() and not dc.ueberblick_hinweise(date(2026, 11, 14))
    for tun in ("start", "stop"):  # von Hand, oder der Rechner ging bei laufender Web-Version aus
        for rolle in cw.ROLLEN:
            lager.podman(["p", tun, f"shs-programm-g1-{rolle}"])
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Die Web-Version ist aus" and "nicht alles geholt" in bereich.stand_text.text()
    assert bereich.haupt_btn.text() == "Ergebnisse der Richter holen…" and "Starten" in knoepfe_sichtbar(bereich)
    assert [h.titel for h in dc.ueberblick_hinweise(date(2026, 11, 14))] == ["Vielleicht fehlen noch Ergebnisse der Richter"]


def test_server_knopf_nie_an_die_andere_seite(qtbot, bereich, lager, monkeypatch):
    """Im zweiten Fenster ist inzwischen „auf diesem Rechner“ gewählt: Der noch sichtbare Server-Knopf überträgt nichts."""
    ansicht, ziel = bereich.ansicht, []
    monkeypatch.setattr(desktop_web, "termin_veroeffentlichen", lambda *_a: ziel.append(desktop_web.einstellungen_lesen().adresse))
    desktop_web.einstellungen_speichern(SERVER)
    ansicht.aktualisieren()
    dc._merken("weg", "rechner")
    dc.verbindung_zum_weg()
    ansicht.web_veroeffentlichen_btn.click()
    assert not ziel and ansicht.schritte.isHidden() and "nichts übertragen" in ansicht.status_label.text()
    ansicht.weg_waehlen("server")
    desktop_web.einstellungen_speichern(dc._gespeicherte_verbindung("rechner"))
    ansicht.web_veroeffentlichen_btn.click()
    assert ziel == [ANDERER]


def test_vorbereiten_stellt_den_server_nicht_um(qtbot, lager, monkeypatch):
    _dialoge(lager, monkeypatch)
    from desktop_richter_handy import VorbereitenDialog
    desktop_web.einstellungen_speichern(SERVER)
    dialog = VorbereitenDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    vorbereitet(qtbot, dialog.ansicht.container, lager)
    assert dc.ist_eigene_adresse(desktop_web.einstellungen_lesen().adresse)
    dialog.reject()
    assert dc.weg() == "server" and desktop_web.einstellungen_lesen() == SERVER and dc.rechner_verbindung().benutzer == "admin"


def test_neue_zugaenge_werden_von_selbst_bemerkt(qtbot, bereich, lager, monkeypatch):
    einrichten(qtbot, bereich, lager)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: f)
    geoeffnet = []
    monkeypatch.setattr(dc, "_url_oeffnen", lambda _p, url, _t: geoeffnet.append(url.toString()))
    lager.antworten["Zugänge für die Richter"] = "ja"
    bereich.haupt_btn.click()
    assert geoeffnet == ["https://127.0.0.1:5444/admin/benutzer"] and "Nur Eintragen" in lager.fragen[-1][1]
    lager.podman.richter = ["richter1"]
    monkeypatch.setattr(dc, "AUTOMATISCH", True)
    QApplication.sendEvent(bereich, QEvent(QEvent.WindowActivate))  # zurück aus dem Browser
    qtbot.waitUntil(lambda: stand(bereich).startswith("Fast bereit"))
    for konten in (["richter1", "richter2"], []):  # später noch einer dazu, dann alle wieder gelöscht
        lager.podman.richter = konten
        bereich._zuletzt_nachgesehen = 0.0
        QApplication.sendEvent(bereich, QEvent(QEvent.WindowActivate))
        qtbot.waitUntil(lambda: bereich.steuerung.lage.richter == len(konten))
    assert stand(bereich) == "Noch nicht bereit: Zugänge für die Richter anlegen"


def test_falsches_passwort_beim_starten(qtbot, tag, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, bereich)
    lager.podman.admins["admin"] = "inzwischen-anders"
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Noch nicht bereit: Passwort eingeben" and "zurücksetzen" in bereich.stand_text.text()
    lager.tresor["https://127.0.0.1:5444"] = ("admin", "inzwischen-anders")
    monkeypatch.setattr(desktop_web, "mit_web_anmeldung", lambda *_a, **_k: (True, []))
    bereich.haupt_btn.click()
    assert stand(bereich) == "Es fehlt noch: Termin veröffentlichen"


def test_stoppen_am_folgetag_fragt_nach(qtbot, tag, bereich, lager, monkeypatch):
    """Marco 26.12.2026: Eine zweitägige Prüfung steht nur mit ihrem ersten Tag im Programm. Gestoppt werden darf immer."""
    from gui_hilfen import _teilnehmer_anlegen
    conn, _pfad = tag
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    _geholt(lager, "bb")
    erster = date.fromisoformat(TAG)

    def fragt(tage):
        monkeypatch.setattr(dc, "_heute", lambda: erster + timedelta(days=tage))
        return _fragt(qtbot, bereich, lager)

    text = fragt(1)
    assert "Gestern war Prüfung. Geht sie heute weiter? Dann bitte nicht stoppen." in text and "kommen die Richter nicht mehr heran" in text
    assert lager.fragen[-1][2:] == (["stoppen"], "abbrechen") and laeuft(bereich)
    assert stand(bereich) == "Die Richter können eintragen" and bereich.haupt_btn.text() == dc.container_weg.HOLEN
    assert "gebraucht" not in bereich.stand_text.text() and "Geht sie heute weiter" in bereich.stand_text.text()
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum="2026-12-20")  # eine andere Datei ist offen
    assert "Gestern war Prüfung: HSV Muster, 14.11.2026. Geht sie heute weiter?" in fragt(1)
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum=TAG)
    _teilnehmer_anlegen(conn)
    assert "Gestern war Prüfung, und 1 Ergebnis fehlt noch. Tragen die Richter heute weiter ein" in fragt(1)
    # Geholt ist alles: kein Holen-Knopf mehr, sonst käme danach dieselbe Frage wieder.
    assert "eingetragen haben, ist geholt" in lager.fragen[-1][1] and lager.fragen[-1][2:] == (["stoppen"], "abbrechen") and laeuft(bereich)
    lager.antworten["Web-Version stoppen"] = "stoppen"
    fragt(1)
    assert gestoppt(bereich)
    bereich.aktualisieren()
    assert "vorbei" not in bereich.stand_text.text()
    assert fragt(2) == "" and gestoppt(bereich)


def _termine(lager, *weitere, holen=True):
    """Der geöffnete Termin (termin_1, 14.11.2026) und weitere (Verein, Datum) in der Web-Version, alles geholt."""
    lager.stand_text = _termin_stand("aa") + "".join(
        '{"schema": "termin_%d", "verein": "%s", "ort": "", "datum": "%s", "summe": "x", "web": 0}\n' % (n, verein, datum)
        for n, (verein, datum) in enumerate(weitere, 2))
    stand_neu = dc.web_stand_lesen("https://127.0.0.1:5444", FINGERABDRUCK)
    for t in stand_neu[1] if holen else ():
        dc.web_stand_merken(stand_neu, t.schema)


HEUTE_B, GESTERN_C = ("Verein B", TAG), ("Verein C", "2026-11-13")


@pytest.mark.parametrize("zugeordnet", [True, False], ids=["zugeordnet", "nur_titel"])
@pytest.mark.parametrize("weitere, erwartet", [
    ((), ()), ((HEUTE_B,), ("Heute ist auch in einem anderen Termin Prüfung: Verein B, 14.11.2026.",)),
    ((GESTERN_C,), ("Gestern war Prüfung: Verein C, 13.11.2026. Geht sie heute weiter?",)),
    ((HEUTE_B, GESTERN_C), ("Prüfung: Verein B, 14.11.2026", "Prüfung: Verein C, 13.11.2026")), ((("Verein D", "2026-11-12"),), ())])
def test_stoppen_zaehlt_andere_termine(qtbot, termin, bereich, lager, monkeypatch, weitere, erwartet, zugeordnet):
    """Der geöffnete Termin ist heute und vollständig. Andere von heute und gestern fragen trotzdem, stoppen geht danach immer."""
    set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=TAG)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    vorbereitet(qtbot, bereich, lager)
    if zugeordnet:
        _mit_termin(qtbot, bereich, lager)
    _termine(lager, *weitere)
    text = _fragt(qtbot, bereich, lager)
    assert bool(text) == bool(erwartet) and laeuft(bereich) == bool(erwartet)
    assert all(satz in text for satz in erwartet) and "HSV Muster" not in text
    if erwartet:
        assert lager.fragen[-1][2:] == (["stoppen"], "abbrechen")
        lager.antworten["Web-Version stoppen"] = "stoppen"
        _fragt(qtbot, bereich, lager)
        assert gestoppt(bereich)


def test_gleiche_kennung_in_der_alten_web_version(qtbot, termin, bereich, lager, monkeypatch):
    """In der alten Web-Version kann ein ganz anderer Termin dieselbe Kennung haben wie der geöffnete in der eigenen."""
    set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=TAG)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    lager.podman.compose_projekt("shs-alt", laeuft=True, port=5443)
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    gruppe = bereich.steuerung.lage.alte[0][0]
    stand_neu = ("88", [cw.TerminStand("termin_1", "Verein B, 14.11.2026", "x", 0, 0, "")])
    assert "Verein B" in dc._pruefungen(stand_neu, termin[0], gruppe).heute and not dc._pruefungen(stand_neu, termin[0]).heute
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(f"https://{socket.gethostname()}:5443", "chef", FINGERABDRUCK))
    assert "Verein B" in dc._pruefungen(stand_neu, termin[0], gruppe).heute
    desktop_web.zuordnung_speichern(f"https://{socket.gethostname()}:5443", bereich.ansicht.aktueller_pfad, "termin_1")
    assert not dc._pruefungen(stand_neu, termin[0], gruppe).heute
    monkeypatch.setattr(cw.Verwaltung, "ergebnis_stand", lambda _s, _g=None: stand_neu)
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen("https://127.0.0.1:5444", "admin", FINGERABDRUCK))
    lager.fragen.clear()
    bereich._stoppen(gruppe)
    fertig(qtbot, bereich)
    assert "Verein B, 14.11.2026" in lager.fragen[-1][1]


def test_fehlende_freigabe_wird_bei_jedem_start_gemeldet(qtbot, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    s = bereich.steuerung
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: dc.replace(f, firewall="fehlt", weiterleitung="ok"))
    monkeypatch.setattr(dc, "AUTOMATISCH", True)
    da = []
    s._nachgesehen.connect(lambda *a: da.append(a[1]))
    for start in (1, 2, 3):
        s.lage, s._geoeffnet, s.abweichung = None, False, ""
        s.beim_oeffnen_pruefen()
        qtbot.waitUntil(lambda n=start: len(da) == n)
        assert "nicht mehr freigegeben" in dc.start_kasten().titel
    assert da == ["freigabe"] * 3


def test_vor_dem_stoppen_wird_das_datum_neu_gelesen(tag, lager):
    """War die Termin-Datei eben noch gesperrt, zählt vor der Frage trotzdem, was jetzt darin steht."""
    conn, _pfad = tag
    s = dc.steuerung()
    assert dc.pruefungsdatum(conn) == date.fromisoformat(TAG)
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum="2026-11-13")
    s.kopf_pause = time.monotonic() + 60
    assert dc.pruefungsdatum(conn) == date.fromisoformat(TAG)
    assert dc._pruefungen(None, conn).gestern.startswith("Gestern war Prüfung.")


def test_folgetag_nur_in_der_web_version(qtbot, termin, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    dc._probiert_merken(True)
    for datum in ("2026-12-20", "", "unsinn"):
        set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=datum)
        lager.stand_text = "77\n"
        monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
        bereich.steuerung.kopf_pause = float("-inf")
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        assert "Gestern war" not in bereich.stand_text.text()
        lager.stand_text = _termin_stand("aa").replace("HSV Muster", "Verein C").replace(TAG, GESTERN_C[1]).replace("termin_1", "termin_3")
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        assert "Gestern war Prüfung in einem anderen Termin" in bereich.stand_text.text(), datum
        assert "Bereit" not in stand(bereich)


def test_ohne_geoeffneten_termin_ist_gestern_ein_anderer(qtbot, termin, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=GESTERN_C[1])
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    _termine(lager, GESTERN_C)
    bereich.steuerung.kopf_pause = float("-inf")
    assert bereich.umfeld().folgetag == "hier"
    dc._gesehen_merken(("77", [cw.TerminStand("termin_2", "Verein C, 13.11.2026", "x", 0)]))
    monkeypatch.setattr(bereich.ansicht, "_gesperrt", True)  # es ist keine Datei offen, aus der eine „andere“ zu machen wäre
    u = bereich.umfeld()
    assert (u.termin, u.folgetag, u.tag, u.veroeffentlicht) == (False, "hier", "13.11.2026", True)
    assert "Zum Holen dessen Datei öffnen" in container_weg._nicht_geholt(dc.replace(u, offen_andere=("Verein C, 13.11.2026",)))


def test_ohne_geoeffneten_termin_ist_heute_ein_anderer(qtbot, termin, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=TAG)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    _termine(lager, HEUTE_B)
    bereich.steuerung.kopf_pause = float("-inf")
    assert not bereich.umfeld().heute_anderer
    monkeypatch.setattr(bereich.ansicht, "_gesperrt", True)
    u = bereich.umfeld()
    assert (u.termin, u.pruefungstag, u.heute_anderer, u.tag, u.veroeffentlicht) == (False, True, False, "14.11.2026", True)


@pytest.mark.parametrize("eigener, datum, web, antwortet, abraten", [
    ("0.0.1", TAG, [TAG], True, True), ("0.0.1", GESTERN_C[1], [GESTERN_C[1]], True, True), ("0.0.1", "2026-12-20", [TAG], True, True),
    ("0.0.1", "2026-12-20", [TAG], None, True), ("0.0.1", "2026-12-20", ["2026-12-20"], True, False),
    ("0.0.1", TAG, [TAG], False, False), ("0.0.1", "2026-12-20", None, True, True), ("0.0.1", "2026-12-20", None, None, True),
    ("99.0.0", TAG, [TAG], True, False)])
def test_ueberblick_raet_waehrend_der_pruefung_nicht_zum_aktualisieren(qtbot, bereich, monkeypatch, eigener, datum, web, antwortet, abraten):
    """Wie die Ansicht „Richter am Handy“: Läuft eine ältere Web-Version vielleicht noch für eine Prüfung, heißt es warten."""
    dc._merken("eigener", eigener)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    monkeypatch.setattr(dc.steuerung(), "antwortet", antwortet)
    monkeypatch.setattr(dc, "_gesehen", lambda projekt="": None if web is None else ("77", [
        cw.TerminStand(f"termin_{i}", f"Verein {i}, {date.fromisoformat(t):%d.%m.%Y}", "aa", 0) for i, t in enumerate(web, 5)]))
    hinweis = next(h for h in dc.ueberblick_hinweise(date.fromisoformat(datum)) if h.auswahl != "holen")
    assert ("nicht aktualisieren" in hinweis.titel) == abraten, hinweis
    assert ("braucht Internet" in hinweis.text) == (not abraten and eigener == "0.0.1")
    if web == [TAG]:
        assert ("nicht aktualisieren" in dc.start_kasten().titel) == abraten


@pytest.mark.parametrize("zustand", ["laeuft", "antwortet nicht", "liste unlesbar", "maschine aus", "gestoppt"])
def test_ueberblick_und_ansicht_raten_dasselbe(qtbot, termin, bereich, lager, monkeypatch, zustand):
    """Ältere Web-Version: Wo die Ansicht vom Aktualisieren abrät, rät auch der Überblick ab, und umgekehrt."""
    conn, pfad = termin
    vorbereitet(qtbot, bereich, lager)
    s = bereich.steuerung
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    desktop_web.zuordnung_speichern(dc.rahmen().adresse, pfad, "termin_1")
    if zustand == "gestoppt":
        lager.antworten["Web-Version stoppen"] = "stoppen"
        stoppen(qtbot, bereich)
    monkeypatch.setattr(dc, "VERSION", "9.9.9")
    if zustand == "antwortet nicht":
        monkeypatch.setattr(dc, "_antwortet", lambda *_a: False)
    elif zustand == "maschine aus":
        lager.podman.maschinen[0]["Running"] = False
    gesehen = set()
    for web in (TAG, GESTERN_C[1], "2026-12-20"):
        for datei in ("2026-12-20", "", TAG, "2025-11-14"):
            set_veranstaltung(conn, verein="HSV Muster", ort="", datum=datei)
            lager.stand_text = "" if zustand == "liste unlesbar" else _termin_stand("aa").replace(TAG, web)
            s.kopf_pause = float("-inf")
            s.pruefen()
            fertig(qtbot, bereich)
            dc._gesehen_merken(("77", [cw.TerminStand("termin_1", f"HSV Muster, {date.fromisoformat(web):%d.%m.%Y}", "aa", 0)]))
            oben = dc.container_weg.gesamtstand(s.lage, bereich.umfeld())
            abraten = oben.titel in ("Heute nicht mehr aktualisieren", "Unklar, ob heute noch eingetragen wird")
            titel = [h.titel for h in dc.ueberblick_hinweise(dc.pruefungsdatum(conn))]
            assert any("nicht aktualisieren" in t for t in titel) == abraten, (web, datei, oben.titel, titel)
            assert any("passt nicht mehr" in t for t in titel) == (not abraten), (web, datei, oben.titel, titel)
            gesehen.add(abraten)
    assert gesehen == {"laeuft": {True, False}, "antwortet nicht": {True, False}, "liste unlesbar": {True}}.get(zustand, {False})


def test_ueberblick_nimmt_den_tag_aus_der_web_version(qtbot, termin, bereich, lager, monkeypatch):
    """Datum in der Datei geleert oder vertippt, der Termin steht im Web mit heute: Der Überblick sagt „Starten“ und frischt sich auf."""
    _conn, pfad = termin
    vorbereitet(qtbot, bereich, lager)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    monkeypatch.setattr(bereich.steuerung, "antwortet", False)
    monkeypatch.setattr(bereich.steuerung, "lage", None)  # Programm frisch geöffnet, Podman noch nicht gelesen
    desktop_web.zuordnung_speichern(dc.rahmen().adresse, pfad, "termin_1")
    staende = []
    for web, starten in (("20.12.2026", False), ("14.11.2026", True)):
        dc._gesehen_merken(("77", [cw.TerminStand("termin_1", f"HSV Muster, {web}", "aa", 0)]))
        staende.append(dc.merker_stand())
        for datum in (None, date(2026, 12, 20), date(2025, 11, 14)):
            assert ("starten" in [h.auswahl for h in dc.ueberblick_hinweise(datum)]) == starten, (web, datum)
    assert staende[0] != staende[1]


@pytest.mark.parametrize("web, folgetag", [(TAG, ""), (GESTERN_C[1], "hier")])
def test_eigener_termin_bleibt_der_eigene_nach_geaendertem_datum(qtbot, termin, bereich, lager, monkeypatch, web, folgetag):
    """Nach dem Veröffentlichen das Datum in der Datei geändert oder geleert: Das Programm fragt nicht nach einer anderen Datei."""
    conn, pfad = termin
    vorbereitet(qtbot, bereich, lager)
    dc._probiert_merken(True)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    desktop_web.zuordnung_speichern(dc.rahmen().adresse, pfad, "termin_1")
    lager.stand_text = _termin_stand("aa").replace(TAG, web)
    for datum in ("2026-12-20", "", "unsinn", "2026-11-01", "2025-11-14", GESTERN_C[1]):
        set_veranstaltung(conn, verein="HSV Muster", ort="", datum=datum)
        bereich.steuerung.kopf_pause = float("-inf")
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        u = bereich.umfeld()
        assert (u.heute_anderer, u.folgetag, u.pruefungstag) == (False, folgetag, web == TAG), datum
        text = bereich.stand_text.text()
        assert "anderen Termin" not in text and "nicht mehr gebraucht" not in text, (datum, text)
        assert bereich._stand_oben.aktion != "stoppen", datum
    # Gestoppt: Es sagt weiter, dass gestern Prüfung war.
    if folgetag:
        for datum in ("2026-12-20", ""):
            set_veranstaltung(conn, verein="HSV Muster", ort="", datum=datum)
            bereich.steuerung.kopf_pause = float("-inf")
            u = bereich.umfeld()
            assert u.vorbei and u.folgetag == "hier"
    # Zugleich ist heute eine andere Prüfung: Steht der eigene Termin auch auf heute, geht er vor.
    gesehen = dc._gesehen
    monkeypatch.setattr(dc, "_gesehen", lambda projekt="": ("k", [
        cw.TerminStand("termin_1", f"HSV Muster, {date.fromisoformat(web):%d.%m.%Y}", "", 0),
        cw.TerminStand("termin_2", f"Verein B, {date.fromisoformat(TAG):%d.%m.%Y}", "", 0)]))
    assert bereich.umfeld().heute_anderer == (web != TAG)
    monkeypatch.setattr(dc, "_gesehen", gesehen)
    # Berichtigt auf heute: Der Prüfungstag geht vor, auch wenn im Web noch gestern steht.
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum=TAG)
    bereich.steuerung.kopf_pause = float("-inf")
    assert bereich.umfeld().folgetag == "" and bereich.umfeld().pruefungstag


@pytest.mark.parametrize("eigenes, weitere, titel, text", [
    (TAG, (), "Heute nicht mehr aktualisieren", "Umbenennen der Datei"),
    (GESTERN_C[1], (), "Heute nicht mehr aktualisieren", "Umbenennen der Datei"),
    ("2026-12-20", (HEUTE_B,), "Heute nicht mehr aktualisieren", "Heute ist Prüfung in einem anderen Termin"),
    (GESTERN_C[1], (HEUTE_B,), "Heute nicht mehr aktualisieren", "Heute ist Prüfung in einem anderen Termin"),
    ("", (HEUTE_B,), "Heute nicht mehr aktualisieren", "Heute ist Prüfung in einem anderen Termin"),
    ("2026-12-20", (GESTERN_C,), "Heute nicht mehr aktualisieren", "Gestern war Prüfung in einem anderen Termin"),
    ("2026-12-20", (("Verein D", "2026-11-12"),), "Noch nicht bereit: Web-Version aktualisieren", "läuft aber noch"),
    ("2026-12-20", (("Verein D", ""),), "Unklar, ob heute noch eingetragen wird", "nicht feststellen"),
    ("2026-12-20", None, "Unklar, ob heute noch eingetragen wird", "nicht feststellen")])
def test_aeltere_web_version_nur_ohne_laufende_pruefung_aktualisieren(qtbot, termin, bereich, lager, monkeypatch, eigenes, weitere, titel, text):
    """Der geöffnete Termin steht nicht (erkennbar) in der Web-Version. „Mehr“ → „Aktualisieren…“ geht immer."""
    vorbereitet(qtbot, bereich, lager)
    set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=eigenes)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    monkeypatch.setattr(dc, "VERSION", "9.9.9")
    lager.stand_text = "" if weitere is None else "77\n" + "".join(
        '{"schema": "termin_%d", "verein": "%s", "ort": "", "datum": "%s", "summe": "x", "web": 0}\n' % (n, *w) for n, w in enumerate(weitere, 5))
    bereich.steuerung.kopf_pause = float("-inf")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich) == titel and text in bereich.stand_text.text()
    assert (bereich.haupt_btn.text() == "Aktualisieren…") == ("aktualisieren" in titel and "nicht mehr" not in titel)
    assert bereich.aktualisieren_btn.isEnabled()


def test_titel_steht_in_einer_zeile(qtbot, tag, bereich, lager):
    """Derselbe Titel auf beiden Seiten: Der Termin bleibt der geöffnete, und in der Rückfrage steht er in einer Zeile."""
    vorbereitet(qtbot, bereich, lager)
    roh = "HSV\n\nOrtsgruppe\u202e\n\nNord"
    set_veranstaltung(tag[0], verein=roh, ort="", datum=TAG)
    bereich.steuerung.kopf_pause = float("-inf")
    lager.stand_text = _termin_stand("aa").replace('"HSV Muster"', dc.json.dumps(roh))
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    sauber = "HSV Ortsgruppe Nord, 14.11.2026"
    assert dc.offene_termine() == ((sauber,), ()) and dc._andere_termine(dc._gesehen(), None)[1] == []
    lager.fragen.clear()
    stoppen(qtbot, bereich)
    text = lager.fragen[-1][1]
    assert sauber in text and "\u202e" not in text and not any(z.startswith(("Ortsgruppe", "Nord")) for z in text.splitlines())
    dc._gesehen_merken(("77", [cw.TerminStand("termin_1", roh + ", 14.11.2026", "aa", 2)]))  # von einer früheren Fassung gemerkt
    assert dc._gesehen()[1][0].titel == sauber


def test_ueberblick_am_folgetag_nennt_das_wlan(qtbot, tag, bereich, lager, monkeypatch):
    """Zusätzlich zu „noch nicht geholt“; unbekannt ist kein Problem, und am Tag danach ist es vorbei."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    erster, gut = date.fromisoformat(TAG), dict(netze=[cv.Netz("Verein", 1, ["192.168.1.5"])], firewall="ok")
    titel = "Die Handys der Richter kommen gerade nicht heran"

    def hinweise(tage, **fakten):
        monkeypatch.setattr(dc, "_heute", lambda: erster + timedelta(days=tage))
        lager.fakten.update({**gut, **fakten})
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        return {h.titel: h for h in dc.ueberblick_hinweise(erster)}

    oeffentlich = [cv.Netz("Gast", 0, ["10.0.0.7"])]
    for fakten, text in ((dict(netze=oeffentlich), "„Privat“"), (dict(netze=[]), "keinem Netz"), (dict(firewall="fehlt"), "nicht freigegeben")):
        da = hinweise(1, **fakten)
        assert "Ergebnisse der Richter sind noch nicht geholt" in da and text in da[titel].text and da[titel].vorn and da[titel].auswahl == "ansehen"
        assert "Prüfungsort" not in da[titel].text and "Geht sie heute weiter" in bereich.stand_text.text()
    assert titel not in hinweise(1) and titel not in hinweise(1, netze=None) and titel not in hinweise(1, firewall="unklar")
    da = hinweise(1, firewall="unklar", netze=oeffentlich)  # Windows sagt nichts, vielleicht ist die Freigabe von Hand bestätigt
    assert "„Privat“" in da[titel].text and "keinem Netz" in hinweise(1, weiterleitung="unklar", netze=[])[titel].text
    lager.fakten["weiterleitung"] = "ok"
    assert titel not in hinweise(2, netze=oeffentlich)
    assert titel in hinweise(1, netze=oeffentlich)
    bereich.steuerung.antwortet = False
    assert titel not in {h.titel for h in dc.ueberblick_hinweise(erster)}


def test_ueberblick_liest_am_folgetag_das_netz(qtbot, tag, bereich, lager, monkeypatch):
    """Ohne dass „Richter am Handy“ offen war, im Hintergrund und höchstens alle zwei Minuten."""
    from desktop_ueberblick import UeberblickAnsicht
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    s, gelesen = bereich.steuerung, []
    s.lage = s.netz = None
    s.netz_zeit = float("-inf")
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: gelesen.append(1) or dc.replace(f, netze=[], firewall="ok", weiterleitung="ok"))
    monkeypatch.setattr(dc, "AUTOMATISCH", True)
    vorher, zeichen = dc.merker_stand(), []
    s.geaendert.connect(lambda: zeichen.append(1))
    lage = SimpleNamespace(datum=date.fromisoformat(TAG), heute=date.fromisoformat(TAG), ohne_ergebnis=[1])
    ansicht = SimpleNamespace(_gesperrt={})
    ansicht._web_nachsehen = lambda: UeberblickAnsicht._web_nachsehen(ansicht)
    monkeypatch.setattr("desktop_ueberblick._heute", lambda: lage.heute)
    aufrufe = len(lager.podman.aufrufe)
    for _ in range(2):  # am Prüfungstag und am Folgetag
        gelesen.clear()
        s.netz_zeit = float("-inf")
        UeberblickAnsicht._web_hinweise(ansicht, lage)
        qtbot.waitUntil(lambda: bool(gelesen) and not s._netz_laeuft)
        if lage.heute == date.fromisoformat(TAG):
            lage.heute += timedelta(days=1)
            monkeypatch.setattr(dc, "_heute", lambda: lage.heute)
    qtbot.waitUntil(lambda: not s._liest)
    assert not any(a[:2] == ("machine", "start") or a[0] in ("start", "create") for a in lager.podman.aufrufe[aufrufe:])
    hinweise = UeberblickAnsicht._web_hinweise(ansicht, lage)
    assert "Die Handys der Richter kommen gerade nicht heran" in [h.titel for h in hinweise] and zeichen and dc.merker_stand() != vorher
    assert not s._netz_laeuft and len(gelesen) == 1
    s.netz_zeit = float("-inf")
    monkeypatch.setattr(cv, "netz_lesen", lambda *_a: (_ for _ in ()).throw(OSError("weg")))
    s.netz_proben()
    qtbot.waitUntil(lambda: not s._netz_laeuft)
    assert not dc._netz_problem()


def test_ueberblick_mit_verfallener_bestaetigung(qtbot, bereich, lager):
    vorbereitet(qtbot, bereich, lager)
    dc._merken("vorbereitet", dc.container_weg.Vorbereitet(version.VERSION, "14.11.2026", True, 2, True, True, True).als_text())
    morgen = dc._heute() + timedelta(days=1)
    set_veranstaltung(bereich.ansicht.conn, verein="HSV Muster", ort="", datum=morgen.isoformat())
    _gehoert(bereich)
    dc._gesehen_merken(("77", [cw.TerminStand("termin_1", f"HSV Muster, {morgen:%d.%m.%Y}", "aa", 0)]))
    bereich.steuerung.lage = bereich.steuerung.antwortet = None
    for rechner, bereit in ((socket.gethostname(), True), ("ANDERER-PC", False)):
        vorher = dc.merker_stand()
        dc._merken("freigabe_bestaetigt", json.dumps(["14.11.2026", rechner, 5443]))
        assert dc.merker_stand() != vorher
        hinweis = dc.ueberblick_hinweise(morgen)[0]
        assert ("bereit für den Prüfungstag" in hinweis.titel) == bereit and ("Freigabe der Handys prüfen" in hinweis.text) != bereit
        bereich.steuerung.lage = None
        bereich.aktualisieren()
        assert (stand(bereich) == "Bereit für den Prüfungstag") == bereit


def test_waehrend_der_bestaetigung_doch_gelesen(qtbot, tag, bereich, lager, monkeypatch):
    """Liest das Programm, während die Frage offen ist, dass die Regel fehlt, zählt das „Ja“ nicht mehr."""
    vorbereitet(qtbot, bereich, lager)
    lager.fakten["firewall"] = "unklar"
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    s = bereich.steuerung

    def wahl(*_a, **_k):
        s.lage = dc.replace(s.lage, fakten=dc.replace(s.lage.fakten, firewall="fehlt"))
        return "ja"

    monkeypatch.setattr(dc, "_wahl", wahl)
    bereich._freigabe_bestaetigen()
    assert s.auftrag is None and not dc._merker("freigabe_bestaetigt")


def test_unlesbare_freigabe_behaelt_stand_und_datum(qtbot, tag, bereich, lager, monkeypatch):
    """Nur die Firewall-Regel ist einmal nicht lesbar: Der Stand bleibt. Auch danach nennt das Programm den Tag, an dem es sie zuletzt las."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: dc.replace(f, firewall="unklar"))
    _leise(qtbot, bereich)
    assert bereich.steuerung.lage.fakten.firewall == "ok"
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG) + timedelta(days=1))
    _leise(qtbot, bereich)
    assert bereich.steuerung.lage.fakten.firewall == "unklar" and dc._vorbereitet(version.VERSION).am == "14.11.2026"
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: dc.replace(f, firewall="ok"))
    _leise(qtbot, bereich)
    assert dc._vorbereitet(version.VERSION).am == "15.11.2026"


def test_freigabe_selbst_bestaetigen(qtbot, tag, bereich, lager, monkeypatch):
    """Marco 26.12.2026: Sagt Windows auf Dauer nichts zur Freigabe, bestätigt der Nutzer sie nach einem Test am Handy."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: dc.replace(f, **{k: lager.fakten[k] for k in ("firewall", "weiterleitung", "netze")}))

    def neu():
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)

    def knopf(name):
        return next((k for k in bereich.findChildren(QPushButton) if k.accessibleName() == f"{name} Handys freigeben" and not k.isHidden()), None)

    lager.fakten["firewall"] = "unklar"
    neu()
    assert stand(bereich) == "Unklar, ob die Handys herankommen" and dc.steuerung().handys_bereit() is None
    knopf("Bestätigen…").click()  # „Abbrechen“ ist die Vorgabe
    assert lager.fragen[-1][3] == "abbrechen" and "https://192.168.1.5:5443" in lager.fragen[-1][1] and not dc.freigabe_bestaetigt()
    lager.antworten["Zugriff der Handys bestätigen"] = "ja"
    knopf("Bestätigen…").click()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Die Richter können eintragen" and "von dir bestätigt am 14.11.2026" in bereich.stand_text.text()
    assert dc.steuerung().handys_bereit() is True and dc._vorbereitet(version.VERSION).netz
    assert "Von dir bestätigt am 14.11.2026" in zeilen(bereich)["Zugriff der Handys"].erklaerung_label.text()
    lager.fakten["netze"] = [cv.Netz("Gast", 0, ["10.0.0.7"])]  # ein anderes WLAN zählt weiter
    _leise(qtbot, bereich)
    assert stand(bereich) == "Noch nicht bereit: WLAN auf „Privat“ stellen"
    lager.fakten["netze"] = [cv.Netz("Verein", 1, ["192.168.1.5"])]
    gemerkt = str(dc._merker("freigabe_bestaetigt"))
    for anderer in (json.dumps(["14.11.2026", "ANDERER-PC", 5443]), json.dumps(["14.11.2026", socket.gethostname(), 5555]), "kaputt"):
        dc._merken("freigabe_bestaetigt", anderer)
        neu()
        assert stand(bereich) == "Unklar, ob die Handys herankommen"
    dc._merken("freigabe_bestaetigt", gemerkt)
    neu()
    bereich._vorbereitung_zeigen = True
    bereich.aktualisieren()
    knopf("Zurücknehmen").click()
    assert stand(bereich) == "Unklar, ob die Handys herankommen" and not dc._merker("freigabe_bestaetigt") and not dc._vorbereitet(version.VERSION).netz
    dc._merken("freigabe_bestaetigt", gemerkt)
    for weg, titel in ((dict(firewall="fehlt"), "Handys freigeben"), (dict(weiterleitung="fremd"), "Handys freigeben")):
        lager.fakten.update(firewall="unklar", weiterleitung="ok")
        dc._merken("freigabe_bestaetigt", gemerkt)
        neu()
        assert stand(bereich) == "Die Richter können eintragen"
        lager.fakten.update(weg)
        neu()
        assert stand(bereich) == f"Noch nicht bereit: {titel}" and not dc._merker("freigabe_bestaetigt")  # Das Programm weiß es besser


@pytest.mark.parametrize("unlesbar", [dict(firewall="unklar", weiterleitung="unklar"), dict(weiterleitung="unklar")], ids=["beides", "weiterleitung"])
def test_auch_unklare_weiterleitung_laesst_sich_bestaetigen(qtbot, tag, bereich, lager, monkeypatch, unlesbar):
    """Der Test am Handy belegt Regel und Weiterleitung. Liest das Programm danach eine fehlende Regel, gilt er nicht mehr."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    gut = dict(firewall="ok", weiterleitung="ok")
    lager.fakten.update(gut | unlesbar)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Unklar, ob die Handys herankommen"
    lager.antworten["Zugriff der Handys bestätigen"] = "ja"
    next(k for k in bereich.findChildren(QPushButton) if k.accessibleName() == "Bestätigen… Handys freigeben" and not k.isHidden()).click()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Die Richter können eintragen" and "von dir bestätigt" in bereich.stand_text.text()
    for danach, erwartet in ((dict(firewall="fehlt", weiterleitung="unklar"), "Noch nicht bereit: Handys freigeben"),
                             (gut | unlesbar, "Unklar, ob die Handys herankommen")):
        lager.fakten.update(danach)
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        assert stand(bereich) == erwartet and not dc.freigabe_bestaetigt()


def test_ungueltige_bestaetigung_zaehlt_auch_als_vorbereitung_nicht(qtbot, bereich, lager):
    """Eine Bestätigung von einem anderen Rechner oder ohne gültiges Datum hinterlässt keine „freigegebenen“ Handys."""
    vorbereitet(qtbot, bereich, lager)
    lager.fakten["firewall"] = "unklar"
    ich = socket.gethostname()
    for text in (json.dumps(["14.11.2026", "ANDERER-PC", 5443]), json.dumps(["<b>x</b>", ich, 5443]), json.dumps([5, ich, 5443]),
                 json.dumps(["31.02.2026", ich, 5443]), "[" * 200_000, "null", ""):
        dc._merken("freigabe_bestaetigt", text)
        dc._merken("vorbereitet", dc.container_weg.Vorbereitet(version.VERSION, "14.11.2026", True, 2, True, True, True).als_text())
        assert dc.freigabe_bestaetigt() == ""
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        v = dc._vorbereitet(version.VERSION)
        assert v.version and not v.netz and not v.bestaetigt
    # Was das Programm selbst gelesen hat, gilt dagegen weiter.
    dc._merken("vorbereitet", dc.container_weg.Vorbereitet(version.VERSION, "14.11.2026", True, 2, True, True, False).als_text())
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert dc._vorbereitet(version.VERSION).netz


def test_sperren_halb_gelungen_zeigt_den_neuen_stand(qtbot, tag, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    assert stand(bereich) == "Die Richter können eintragen"

    def sperren(_r):
        lager.fakten.update(firewall="unklar", weiterleitung="fehlt")
        raise cv.ContainerFehler("Ob die Firewall-Regel weg ist, sagt Windows gerade nicht.")

    monkeypatch.setattr(cv, "netz_sperren", sperren)
    lager.antworten["Zugriff der Handys sperren"] = "ja"
    bereich.sperren_btn.click()
    fertig(qtbot, bereich)
    assert "sagt Windows gerade nicht" in bereich.fehler_zeile.text() and stand(bereich) == "Noch nicht bereit: Handys freigeben"
    assert bereich.sperren_btn.isEnabled()  # die übrig gebliebene Regel lässt sich weiter entfernen
    monkeypatch.setattr(cv, "netz_sperren", lambda _r: lager.fakten.update(firewall="fehlt") or "Der Zugriff der Handys ist gesperrt.")
    bereich.sperren_btn.click()
    fertig(qtbot, bereich)
    assert "gesperrt" in bereich.ansicht.status_label.text() and not bereich.sperren_btn.isEnabled()


@pytest.mark.parametrize("danach", ["abgebrochen", "scheitert", "gelingt", "belegt"])
@pytest.mark.parametrize("tun", ["sperren", "freigeben", "programmfehler"])
def test_meldung_zur_freigabe_bleibt_stehen(qtbot, tag, bereich, lager, monkeypatch, tun, danach):
    """Was beim Sperren oder Freigeben nicht geklappt hat, steht auch da, wenn das Neulesen danach nicht zu Ende kommt."""
    vorbereitet(qtbot, bereich, lager)
    s, meldung = bereich.steuerung, "Vielleicht kommen die Handys noch heran."
    if tun == "freigeben":
        lager.fakten["firewall"] = "fehlt"
        s.pruefen()
        fertig(qtbot, bereich)

    def scheitert(_r):
        lager.fakten.update(firewall="unklar", weiterleitung="unklar")
        raise (TypeError("x") if tun == "programmfehler" else cv.ContainerFehler(meldung))

    if tun == "programmfehler":
        meldung = "Programmfehler (TypeError). Ob die Handys herankommen, ist unklar"
    monkeypatch.setattr(cv, "netz_freigeben" if tun == "freigeben" else "netz_sperren", scheitert)
    monkeypatch.setattr(dc, "fehler_protokollieren", lambda _e: None)
    echt = s.lage_lesen

    def lesen(auftrag, gruendlich=False):
        if danach == "abgebrochen":
            raise dc.Abgebrochen()
        if danach == "scheitert":
            raise ContainerFehler("Podman antwortet nicht.")
        return echt(auftrag, gruendlich)

    if danach == "belegt":  # ein anderer Auftrag kommt dazwischen, das Neulesen beginnt gar nicht
        monkeypatch.setattr(s, "pruefen", lambda *_a, **_k: False)
    s.lage_lesen = lesen
    lager.antworten.update({"Zugriff der Handys sperren": "ja", "Zugriff der Handys": "ja"})
    (bereich._netz_freigeben if tun == "freigeben" else bereich._netz_sperren)()
    fertig(qtbot, bereich)
    text = bereich.fehler_zeile.text()
    assert meldung in text and ("Abgebrochen" in text) == (danach == "abgebrochen") and ("Podman antwortet" in text) == (danach == "scheitert")
    assert s.lage.fakten.firewall == "unklar" and not dc._vorbereitet(version.VERSION).netz  # nie der Stand von vorher
    s.lage_lesen = echt
    if danach == "belegt":
        return
    s.pruefen()  # von selbst: bleibt
    fertig(qtbot, bereich)
    assert meldung in bereich.fehler_zeile.text()
    bereich._tun("pruefen")  # Windows sagt immer noch nichts: bleibt
    fertig(qtbot, bereich)
    assert meldung in bereich.fehler_zeile.text()
    lager.fakten.update(firewall="fehlt", weiterleitung="fehlt")
    bereich._tun("pruefen")
    fertig(qtbot, bereich)
    assert not bereich.fehler_zeile.text()


def test_erfolg_beim_sperren_bleibt_neben_dem_fehler_stehen(qtbot, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    monkeypatch.setattr(cv, "netz_sperren", lambda _r: "Der Zugriff der Handys ist gesperrt.")
    lager.antworten["Zugriff der Handys sperren"] = "ja"
    monkeypatch.setattr(bereich.steuerung, "lage_lesen", lambda *_a: (_ for _ in ()).throw(dc.Abgebrochen()))
    bereich._netz_sperren()
    fertig(qtbot, bereich)
    assert "gesperrt" in bereich.ansicht.status_label.text() and "Abgebrochen" in bereich.fehler_zeile.text()


def test_nach_dem_sperren_zaehlt_nur_ein_gelesenes_ok(qtbot, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)

    def netz():
        return dc._vorbereitet(version.VERSION).netz

    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: dc.replace(f, firewall="unklar", weiterleitung="unklar"))
    assert netz() and not dc._vorbereitet(version.VERSION).bestaetigt  # selbst gelesen, nicht bestätigt
    monkeypatch.setattr(cv, "netz_sperren", lambda _r: lager.fakten.update(firewall="unklar", weiterleitung="unklar") or "Gesperrt.")
    lager.antworten["Zugriff der Handys sperren"] = "ja"
    echt = bereich.steuerung.lage_lesen
    monkeypatch.setattr(bereich.steuerung, "lage_lesen", lambda *_a: (_ for _ in ()).throw(dc.Abgebrochen()))
    bereich._netz_sperren()
    fertig(qtbot, bereich)
    assert not netz()
    for _ in range(2):  # auch das leise Nachsehen nimmt den Stand von vor dem Sperren nicht wieder auf
        _leise(qtbot, bereich)
        assert not netz() and bereich.steuerung.lage.fakten.firewall == "unklar"
    monkeypatch.setattr(bereich.steuerung, "lage_lesen", echt)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert not netz() and "Freigabe" in " ".join(dc.container_weg.fehlt_zur_vorbereitung(bereich.steuerung.lage, bereich.umfeld()))
    for fakten, erwartet in ((dict(firewall="ok", weiterleitung="ok"), True), (dict(firewall="fehlt"), False), (dict(firewall="ok"), True)):
        lager.fakten.update(fakten)
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        assert netz() == erwartet
        if erwartet and laeuft(bereich):
            stoppen(qtbot, bereich)  # was das Programm liest, zählt auch bei gestoppter Web-Version


@pytest.mark.parametrize("fehler", [TypeError("x"), AttributeError("x"), RecursionError("x"), IndexError("x")], ids=lambda e: type(e).__name__)
def test_unerwartete_antwort_haelt_das_nachsehen_nicht_an(qtbot, tag, bereich, lager, monkeypatch, fehler):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    s, protokoll = bereich.steuerung, []
    monkeypatch.setattr(dc, "fehler_protokollieren", protokoll.append)
    with monkeypatch.context() as m:
        m.setattr(cv, "netz_lesen", lambda *_a: (_ for _ in ()).throw(fehler))
        _leise(qtbot, bereich)
        _leise(qtbot, bereich)
        assert "Unklar" in stand(bereich) and bool(protokoll) != isinstance(fehler, RecursionError)
        m.setattr(dc, "AUTOMATISCH", True)
        s.netz_zeit = float("-inf")
        s.netz_proben()
        qtbot.waitUntil(lambda: not s._netz_laeuft)
        m.setattr(dc, "_antwortet", lambda *_a: (_ for _ in ()).throw(fehler))
        s._probe_zeit = float("-inf")
        s.adresse_proben()
        qtbot.waitUntil(lambda: not s._probt)
        m.setattr(dc, "_abweichung_lesen", lambda *_a: (_ for _ in ()).throw(fehler))
        da, s.lage = [], None
        s._nachgesehen.connect(lambda *a: da.append(a))
        s.beim_oeffnen_pruefen()
        qtbot.waitUntil(lambda: bool(da))
        assert da == [(None, "", None)]
    s.pruefen()
    fertig(qtbot, bereich)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: f)
    _leise(qtbot, bereich)
    assert stand(bereich) == "Die Richter können eintragen"


@pytest.mark.parametrize("wo", ["neu_pruefen", "leise", "leise_ohne_wlan", "leise_ueberholt", "abgebrochen", "programmstart", "programmstart_ueberholt"])
@pytest.mark.parametrize("gelesen", [dict(firewall="fehlt"), dict(firewall="anders"), dict(weiterleitung="fremd")], ids=["fehlt", "veraendert", "fremd"])
def test_widerlegte_bestaetigung_kommt_nicht_wieder(qtbot, tag, bereich, lager, monkeypatch, gelesen, wo):
    """Bestätigt, das Programm liest einmal etwas anderes, danach sagt Windows wieder nichts: Die alte Bestätigung gilt nicht mehr, egal auf
    welchem Weg gelesen wurde und ob das übrige Ergebnis verworfen wird."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: dc.replace(f, **{k: lager.fakten[k] for k in ("firewall", "weiterleitung", "netze")}))
    s, netze = bereich.steuerung, lager.fakten["netze"]

    def neu():
        s.pruefen()
        fertig(qtbot, bereich)

    unlesbar = dict(firewall="unklar", weiterleitung="ok", netze=netze)
    lager.fakten.update(unlesbar)
    dc._merken("freigabe_bestaetigt", json.dumps(["14.11.2026", socket.gethostname(), 5443]))
    neu()
    assert stand(bereich) == "Die Richter können eintragen" and dc._vorbereitet(version.VERSION).bestaetigt
    lager.fakten.update(gelesen)
    if wo == "neu_pruefen":
        neu()
    elif wo == "leise":
        _leise(qtbot, bereich)
    elif wo == "leise_ohne_wlan":  # als erster Fehlschlag wird das Übrige noch nicht übernommen
        lager.fakten["netze"] = None
        _leise(qtbot, bereich)
        assert s.lage.fakten.firewall == "unklar"
    elif wo == "leise_ueberholt":
        s._leise_uebernehmen(dc.replace(s.lage), dc.replace(s.lage.fakten, **gelesen), True, None, None)
        assert s.lage.fakten.firewall == "unklar"
    elif wo == "abgebrochen":  # nach dem Lesen von Windows, vor dem Ende der Prüfung
        with monkeypatch.context() as m:
            m.setattr(cw.Verwaltung, "stand", lambda *_a, **_k: (_ for _ in ()).throw(cv.Abgebrochen()))
            neu()
        assert s.lage.fakten.firewall == "unklar" and "Abgebrochen" in s.fehler
    else:
        monkeypatch.setattr(dc, "AUTOMATISCH", True)
        lage, da = s.lage, []
        s._nachgesehen.connect(lambda *a: da.append(a))
        s.lage = None
        s.beim_oeffnen_pruefen()
        if wo == "programmstart_ueberholt":
            s.lage = lage
        qtbot.waitUntil(lambda: bool(da), timeout=10000)
        assert da[0][1] == "freigabe"
        monkeypatch.setattr(dc, "AUTOMATISCH", False)
    lager.fakten.update(unlesbar)
    neu()
    assert stand(bereich) == "Unklar, ob die Handys herankommen" and dc.steuerung().handys_bereit() is None
    assert not dc.freigabe_bestaetigt() and not dc._vorbereitet(version.VERSION).bestaetigt and not dc._vorbereitet(version.VERSION).netz


@pytest.mark.parametrize("wie", ["sperren", "container", "daten"])
def test_bestaetigung_verfaellt(qtbot, bereich, lager, monkeypatch, wie):
    vorbereitet(qtbot, bereich, lager)
    lager.fakten["firewall"] = "unklar"
    dc._merken("freigabe_bestaetigt", json.dumps(["14.11.2026", socket.gethostname(), 5443]))
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert dc._vorbereitet(version.VERSION).bestaetigt
    monkeypatch.setattr(cv, "netz_sperren", lambda _r: None)
    if wie == "sperren":
        lager.antworten["Zugriff der Handys sperren"] = "ja"
        bereich._netz_sperren()
    else:
        lager.antworten["Web-Version entfernen"] = wie
        bereich._entfernen()
    fertig(qtbot, bereich)
    assert not dc._merker("freigabe_bestaetigt") and not dc._vorbereitet(version.VERSION).netz


def test_stoppen_am_pruefungstag_fragt_auch_wenn_alles_geholt_ist(qtbot, tag, bereich, lager):
    conn, _pfad = tag
    vorbereitet(qtbot, bereich, lager)
    lager.fragen.clear()
    stoppen(qtbot, bereich)
    assert gestoppt(bereich) and not lager.fragen  # noch niemand gemeldet: nichts fehlt
    bereich.haupt_btn.click()
    fertig(qtbot, bereich)
    from gui_hilfen import _teilnehmer_anlegen
    _teilnehmer_anlegen(conn)
    stoppen(qtbot, bereich)
    assert "Heute ist Prüfung, und 1 Ergebnis fehlt noch" in lager.fragen[-1][1] and laeuft(bereich)


def test_gestoppt_starten_und_weiter(qtbot, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    stoppen(qtbot, bereich)
    geholt = []
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda a, *_v: geholt.append(a))
    bereich._tun("holen")
    fertig(qtbot, bereich)
    assert gestoppt(bereich) and not geholt  # abgelehnt
    lager.antworten["Web-Version starten"] = "ja"
    bereich._tun("holen")
    fertig(qtbot, bereich)
    assert laeuft(bereich) and geholt == [bereich.ansicht]


def test_ueberblick_begleitet_bis_zum_pruefungstag(qtbot, lager, termin, monkeypatch):
    heute = date(2027, 3, 1)
    monkeypatch.setattr(dc, "_heute", lambda: heute)

    def titel(datum, **k):
        return [(h.titel, h.knopf) for h in dc.ueberblick_hinweise(datum, **k)]

    spaeter, fern = date(2027, 3, 13), date(2027, 9, 1)
    assert not titel(spaeter) and not titel(heute)  # nie benutzt
    dc._merken("begonnen", True)
    assert titel(spaeter) == [("Web-Version für die Richter fertig vorbereiten", "Weiter…")] == titel(None)
    dc._merken("begonnen", None)
    dc._merken("eigener", version.VERSION)
    assert titel(spaeter) == [("Web-Version für die Richter vorbereiten", "Weiter…")] and not titel(fern)
    dc._merken("vorbereitet", BEREIT)
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(dc.rahmen().adresse, "admin", FINGERABDRUCK))
    assert titel(spaeter) == [("Termin veröffentlichen", "Veröffentlichen…")]  # vorher ist nichts „bereit“
    conn, pfad = termin
    dc.steuerung().termin_pfad = pfad
    desktop_web.zuordnung_speichern(dc.rahmen().adresse, pfad, "termin_5")
    dc._gesehen_merken(("77", [cw.TerminStand("termin_5", "HSV Muster, 13.03.2027", "aa", 0)]))
    assert titel(spaeter) == [("Web-Version ist bereit für den Prüfungstag", "Ansehen")]
    dc._gesehen_merken(("77", [cw.TerminStand("termin_5", "HSV Muster, 01.03.2027", "aa", 0)]))
    unbekannt, = dc.ueberblick_hinweise(heute)
    assert "aus" not in unbekannt.titel and unbekannt.vorn  # noch keine Antwort: nicht behaupten, sie sei aus
    dc.steuerung().antwortet = False
    assert titel(heute)[0][1] == "Starten…" and not titel(heute, ergebnisse_fehlen=False)
    dc.steuerung().antwortet = True
    assert titel(heute) == [("Die Web-Version läuft, der Termin ist veröffentlicht", "Ansehen")]
    desktop_web.zuordnung_vergessen(dc.rahmen().adresse, pfad)
    dc.steuerung().termin_pfad = ""
    dc._gesehen_merken(("77", [cw.TerminStand("termin_1", "HSV Muster, 13.02.2027", "aa", 2)]))
    assert titel(date(2027, 2, 13)) == [("Ergebnisse der Richter sind noch nicht geholt", "Ansehen")]  # gehört nicht zur offenen Datei
    conn, pfad = termin
    halten = SimpleNamespace(conn=conn, aktueller_pfad=pfad)
    dc.steuerung().termin_ansicht = lambda: halten
    dc.steuerung().termin_pfad = pfad
    desktop_web.zuordnung_speichern(dc.rahmen().adresse, pfad, "termin_1")
    assert titel(date(2027, 2, 13)) == [("Ergebnisse der Richter sind noch nicht geholt", "Holen…")]
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    assert titel(date(2027, 2, 13)) == [("Vielleicht fehlen noch Ergebnisse der Richter", "Holen…")]  # niemand hat nach dem Stoppen gelesen
    dc._merken("endstand", "1:x")
    assert not titel(date(2027, 2, 13))


def _mit_termin(qtbot, bereich, lager, summe="aa", web=2, schema="termin_1", titel=None):
    """Der geöffnete Termin (oder mit `schema`/`titel` ein anderer) steht in der Web-Version."""
    if titel is None:
        desktop_web.zuordnung_speichern(dc.rahmen().adresse, bereich.ansicht.aktueller_pfad, schema)
    lager.stand_text = _termin_stand(summe).replace("termin_1", schema).replace('"web": 2', f'"web": {web}').replace("HSV Muster", titel or "HSV Muster")
    if titel:
        lager.stand_text = lager.stand_text.replace("2026-11-14", "2026-01-10")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)


def test_anderer_termin_offen_am_pruefungstag(qtbot, tag, bereich, lager):
    """Am Prüfungstag geht „Starten“ vor. Nicht Geholtes aus einem anderen Termin ist ein Hinweis mit dessen Namen, kein „Holen“."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager, schema="termin_9", titel="Alter Verein")
    assert stand(bereich) == "Es fehlt noch: Termin veröffentlichen" and "Alter Verein, 10.01.2026" in bereich.stand_text.text()
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, bereich)
    assert bereich.haupt_btn.text() == "Starten" and "Alter Verein, 10.01.2026" in bereich.stand_text.text()
    assert dc.offene_termine() == ((), ("Alter Verein, 10.01.2026",))
    hinweise = dc.ueberblick_hinweise(dc._heute())
    assert [h.knopf for h in hinweise] == ["Ansehen", "Starten…"] and "dessen Datei öffnen" in hinweise[0].text and not hinweise[0].vorn


def test_eigener_termin_offen_ist_holen(qtbot, tag, bereich, lager, monkeypatch):
    """Zugeordnet oder, wenn die Datei verschoben wurde, am Titel erkannt."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, bereich)
    assert bereich.haupt_btn.text() == "Starten" and "Noch nicht geholt: HSV Muster, 14.11.2026" in bereich.stand_text.text()
    monkeypatch.setattr(dc, "_heute", lambda: date(2026, 11, 15))
    bereich.aktualisieren()
    assert bereich.haupt_btn.text() == "Ergebnisse der Richter holen…"
    desktop_web.zuordnung_vergessen(dc.rahmen().adresse, bereich.ansicht.aktueller_pfad)
    assert dc.offene_termine() == (("HSV Muster, 14.11.2026",), ())


def test_konten_oder_termine_nicht_lesbar_ist_unklar(qtbot, tag, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    assert stand(bereich) == "Die Richter können eintragen"

    def kaputt(*_a):
        raise ContainerFehler("nicht lesbar")

    with monkeypatch.context() as m:
        m.setattr(cw.Verwaltung, "konten", kaputt)
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        assert stand(bereich).startswith("Unklar, ob") and bereich.schild.text() == "unklar"
    with monkeypatch.context() as m:
        m.setattr(cw.Verwaltung, "ergebnis_stand", kaputt)
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        assert stand(bereich) == "Unklar, ob der Termin in der Web-Version steht" and bereich.adresse_platz.isVisible()


def test_podman_stumm_und_die_handys_kommen_nicht_heran(qtbot, tag, bereich, lager):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    lager.fakten.update(podman_version=None, podman_fehler="stumm")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Die Richter können weiter eintragen" and bereich.adresse_platz.isVisible()
    for fakten, erwartet in ((dict(firewall="fehlt", weiterleitung="fehlt"), "Handys freigeben"),
                             (dict(firewall="ok", weiterleitung="ok", netze=[cv.Netz("Gast", 0, ["10.0.0.7"])]), "„Privat“")):
        lager.fakten.update(fakten)
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        assert erwartet in stand(bereich) and "nicht neu starten" in bereich.stand_text.text() and not bereich.adresse_platz.isVisible()


def test_pruefung_vorbei_kein_rat_zum_veroeffentlichen(qtbot, tag, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    monkeypatch.setattr(dc, "_heute", lambda: date(2026, 12, 1))
    bereich.aktualisieren()
    assert stand(bereich) == "Die Prüfung ist vorbei" and bereich.haupt_btn.text() == "Stoppen…" and bereich.schild.text() == "läuft"
    stoppen(qtbot, bereich)
    assert stand(bereich) == "Die Web-Version ist aus" and bereich.schild.text() == "aus"


def test_ueberblick_nach_ohne_daten_entfernen(qtbot, tag, bereich, lager):
    vorbereitet(qtbot, bereich, lager)
    lager.antworten["Web-Version entfernen"] = "container"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    heute = dc._heute()
    for datum, vorn in ((heute, True), (heute + timedelta(days=5), False)):
        hinweis, = dc.ueberblick_hinweise(datum)
        assert (hinweis.knopf, hinweis.vorn) == ("Einrichten…", vorn) and "noch da" in hinweis.text
    assert not dc.ueberblick_hinweise(heute, ergebnisse_fehlen=False) and not dc.ueberblick_hinweise(heute - timedelta(days=1))
    lager.antworten.update({"Web-Version entfernen": "daten", ZWEITE: "ja"})
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert not dc.ueberblick_hinweise(heute)


def test_ausprobieren_ohne_antwort_der_adresse(qtbot, bereich, lager, monkeypatch):
    """Die Adresse für die Handys meldet sich nicht: nicht bereit, und der alte Erfolg zählt nicht mehr."""
    texte = []
    monkeypatch.setattr(dc, "_meldung", lambda _p, titel, text, warnung=False: texte.append((titel, text)))
    vorbereitet(qtbot, bereich, lager)
    dc._probiert_merken(True)
    monkeypatch.setattr(dc, "_antwortet", lambda adresse, _f: "192.168." not in adresse)
    bereich._tun("probe")
    fertig(qtbot, bereich)
    assert texte[-1][0] == "Noch nicht bereit" and "Adresse für die Handys antwortet nicht" in texte[-1][1]
    assert not dc._vorbereitet(version.VERSION).probiert


@pytest.mark.parametrize("antwort, text", [(False, "Die Web-Version antwortet nicht"), (None, "Ob die Web-Version antwortet, ließ sich nicht prüfen")])
def test_ausprobieren_ohne_antwort_der_web_version(qtbot, bereich, lager, monkeypatch, antwort, text):
    texte = []
    monkeypatch.setattr(dc, "_meldung", lambda _p, titel, t, warnung=False: texte.append((titel, t)))
    vorbereitet(qtbot, bereich, lager)
    monkeypatch.setattr(dc, "_antwortet", lambda adresse, _f: True if "192.168." in adresse else antwort)
    bereich._tun("probe")
    fertig(qtbot, bereich)
    assert texte[-1][0] == "Noch nicht bereit" and text in texte[-1][1] and not dc._vorbereitet(version.VERSION).probiert


@pytest.mark.parametrize("netze, grund", [([], "mit keinem Netz verbunden"), (None, "ließ sich gerade nicht prüfen"),
                                          ([cv.Netz("Gast", 0, ["10.0.0.7"])], "nicht als „Privat“")])
def test_ausprobieren_ohne_wlan_passt_zum_stand_oben(qtbot, bereich, lager, monkeypatch, netze, grund):
    """Zu Hause ist die Vorbereitung damit fertig, in der Meldung und oben. Am Prüfungstag fehlt das WLAN wirklich, ebenfalls in beiden."""
    texte = []
    monkeypatch.setattr(dc, "_meldung", lambda _p, titel, t, warnung=False: texte.append((titel, t)))
    vorbereitet(qtbot, bereich, lager)
    lager.fakten["netze"] = netze
    _mit_termin(qtbot, bereich, lager, web=0)
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    lager.antworten["Bereit für den Prüfungstag"] = "laufen"
    bereich._tun("probe")
    fertig(qtbot, bereich)
    assert lager.fragen[-1][0] == stand(bereich) == "Bereit für den Prüfungstag" and not texte
    for text in (lager.fragen[-1][1], bereich.stand_text.text()):
        assert grund in text and "zählt erst am Prüfungsort" in text
    conn = bereich.ansicht.conn
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum=TAG)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    _mit_termin(qtbot, bereich, lager)
    bereich._tun("probe")
    fertig(qtbot, bereich)
    assert texte[-1][0] == "Noch nicht bereit" and grund in texte[-1][1] and "Bereit" not in stand(bereich)


def test_ausprobieren_nennt_die_fehlende_freigabe(qtbot, bereich, lager, monkeypatch):
    texte = []
    monkeypatch.setattr(dc, "_meldung", lambda _p, titel, t, warnung=False: texte.append(t))
    vorbereitet(qtbot, bereich, lager)
    lager.fakten.update(firewall="fehlt", weiterleitung="ok")
    bereich._tun("probe")
    fertig(qtbot, bereich)
    assert "noch nicht freigegeben" in texte[-1] and "Privat" not in texte[-1] and "erst am Prüfungsort" not in texte[-1]


def test_holen_nie_von_einem_anderen_server(qtbot, bereich, lager, monkeypatch):
    """Ist die Verbindung trotz allem eine fremde, überträgt der Knopf dieses Rechners nichts."""
    vorbereitet(qtbot, bereich, lager)
    monkeypatch.setattr(dc, "verbindung_zum_weg", lambda: None)
    desktop_web.einstellungen_speichern(SERVER)
    gelaufen = []
    bereich.web_ablauf(lambda *a: gelaufen.append(a))
    assert not gelaufen and "noch nicht mit der Web-Version auf diesem Rechner verbunden" in bereich.ansicht.status_label.text()


@pytest.mark.parametrize("ablauf", ["termin_veroeffentlichen", "ergebnisse_aus_web_holen"])
def test_ablauf_nimmt_die_gepruefte_verbindung(qtbot, bereich, lager, monkeypatch, ablauf):
    """Die Verbindung wird einmal gelesen und geprüft; genau diese gilt dann auch für den Ablauf."""
    vorbereitet(qtbot, bereich, lager)
    eigene, begonnen = desktop_web.einstellungen_lesen(), []
    monkeypatch.setattr(desktop_web, "_vorbedingungen", lambda *_a, **_k: desktop_web.einstellungen_speichern(SERVER) or True)
    monkeypatch.setattr(desktop_web, "_sitzung_beginnen", lambda _tab, verbindung: begonnen.append(verbindung))
    echt = getattr(desktop_web, ablauf)

    def umgestellt(*angaben):  # ein zweites Fenster stellt genau nach der Prüfung um
        desktop_web.einstellungen_speichern(SERVER)
        return echt(*angaben)
    bereich.web_ablauf(umgestellt)
    assert begonnen == [eigene] and eigene.adresse != SERVER.adresse


def test_handys_bereit_mit_veralteter_lage(qtbot, bereich, lager):
    vorbereitet(qtbot, bereich, lager)
    assert bereich.steuerung.handys_bereit() is True
    bereich.steuerung.gelesen -= dc._GILT_SEKUNDEN + 1
    assert bereich.steuerung.handys_bereit() is None


def test_gestoppt_nennt_was_fehlt(qtbot, bereich, lager):
    einrichten(qtbot, bereich, lager)
    lager.fakten.update(firewall="fehlt", weiterleitung="fehlt")
    stoppen(qtbot, bereich)
    assert stand(bereich) == "Die Web-Version ist aus, Vorbereitung noch nicht fertig"
    assert "Es fehlt noch: Handys freigeben, Zugänge für die Richter anlegen" in bereich.stand_text.text()


def test_web_hinweis_der_checkliste_woertlich(qtbot, tmp_path, monkeypatch):
    """S-1 (1.0.68): Der Hinweis am Web-Knopf enthält Angaben zum Termin und wird nie als HTML gedeutet."""
    import desktop_checkliste
    from db import init_db, set_veranstaltung
    from types import SimpleNamespace
    text = "<b>Verein</b>: Ergebnisse noch nicht geholt"
    hinweis = SimpleNamespace(titel="Ergebnisse holen", text=text, vorn=True, auswahl=("web", "holen"))
    monkeypatch.setattr(desktop_checkliste.desktop_container, "ueberblick_hinweise", lambda *_: [hinweis])
    conn = init_db(str(tmp_path / "t.db"))
    set_veranstaltung(conn, verein="V", ort="O", datum="13.03.2027")
    ansicht = desktop_checkliste.ChecklisteAnsicht(conn)
    qtbot.addWidget(ansicht)
    ansicht._web = True
    ansicht.aktualisieren()
    assert ansicht.web_btn.toolTip() == "<qt>&lt;b&gt;Verein&lt;/b&gt;: Ergebnisse noch nicht geholt</qt>"


def test_checkliste_nennt_die_web_version_nur_wenn_benutzt(qtbot, lager, tmp_path, monkeypatch):

    import desktop_checkliste
    from db import init_db
    monkeypatch.setattr(dc, "_heute", lambda: date(2027, 3, 1))
    monkeypatch.setattr(desktop_checkliste, "_heute", lambda: date(2027, 3, 1))
    conn = init_db(str(tmp_path / "t.db"))
    set_veranstaltung(conn, verein="Musterverein", ort="Musterstadt", datum="13.03.2027")
    ansicht = desktop_checkliste.ChecklisteAnsicht(conn)
    qtbot.addWidget(ansicht)
    ansicht.show()
    assert ansicht.web_btn.isHidden()
    dc._merken("eigener", version.VERSION)
    ansicht.aktualisieren()
    ziele = []
    ansicht.ziel_gewuenscht.connect(lambda *z: ziele.append(z))
    ansicht.web_btn.click()
    assert ansicht.web_btn.text() == "Web-Version für die Richter vorbereiten" and ziele == [("web", "einrichten")]
    assert not lager.podman.aufrufe


def test_nichts_blitzt_als_eigenes_fenster_auf(qtbot, lager, termin):
    """Ein Widget ohne Elternteil, das beim Aufbau eingeblendet wird, erscheint kurz als eigenes Fenster (Startfenster, 25.12.2026)."""
    from desktop_richter_handy import VorbereitenDialog
    from desktop_start import StartDialog

    class Zuschauer(QObject):
        gesehen: list[str] = []

        def eventFilter(self, objekt, ereignis):  # noqa: N802
            if ereignis.type() == QEvent.Show and isinstance(objekt, QWidget) and objekt.isWindow():
                self.gesehen.append(type(objekt).__name__)
            return False

    zuschauer = Zuschauer()
    QApplication.instance().installEventFilter(zuschauer)
    try:
        conn, pfad = termin
        for bauen in (StartDialog, VorbereitenDialog, lambda: RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn)):
            qtbot.addWidget(bauen())
    finally:
        QApplication.instance().removeEventFilter(zuschauer)
    assert zuschauer.gesehen == []


def test_vorbereiten_ohne_termin(qtbot, lager, monkeypatch):
    _dialoge(lager, monkeypatch)
    from desktop_richter_handy import VorbereitenDialog
    dialog = VorbereitenDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    bereich = dialog.ansicht.container
    vorbereitet(qtbot, bereich, lager)
    assert stand(bereich) == "Fast bereit: Einmal alles ausprobieren" and bereich.haupt_btn.text() == "Ausprobieren…"
    dc._probiert_merken(True)
    bereich.aktualisieren()
    # Ohne geöffneten Termin: Es fehlt der veröffentlichte Termin, und der Knopf führt dorthin.
    assert stand(bereich) == "Es fehlt noch: Termin veröffentlichen" and bereich.haupt_btn.text() == container_weg.OEFFNEN_UND_VEROEFFENTLICHEN
    naechste = date.today() + timedelta(days=20)
    lager.stand_text = _termin_stand("aa").replace(TAG, naechste.isoformat()).replace('"web": 2', '"web": 0')
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Die Richter können eintragen" and "dann genügt „Starten“" in bereich.stand_text.text()
    assert not bereich.tag_karte.isHidden() and bereich.server_btn.isHidden() and dialog.ansicht.schritte.isHidden()
    stoppen(qtbot, bereich)
    assert bereich.tag_karte.isHidden() and gestoppt(bereich) and stand(bereich) == "Bereit für den Prüfungstag" and bereich.haupt_btn.text() == "Starten"
    dialog.reject()


# --- Beenden -------------------------------------------------------------------------------------

def schliessen(fenster) -> bool:
    ereignis = QCloseEvent()
    fenster.closeEvent(ereignis)
    return ereignis.isAccepted()


@pytest.fixture
def fenster(qtbot, termin, lager):
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    return fenster


def test_beenden_ohne_container_fragt_podman_nicht(fenster, lager):
    assert schliessen(fenster)
    assert not lager.podman.aufrufe and not lager.fragen


def _laufen_lassen(lager):
    cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen()).starten()
    dc._merken("laeuft", True)


def test_beenden_bei_laufendem_container(fenster, termin, lager):
    set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=(dc._heute() + timedelta(days=30)).isoformat())
    _laufen_lassen(lager)
    assert not schliessen(fenster)  # Abbrechen
    titel, text, knoepfe, vorgabe = lager.fragen[-1]
    assert knoepfe == ["stoppen", "laufen"] and vorgabe == "stoppen" and "von Hand" in text and "nichts verloren" in text and "Rat: stoppen" in text
    lager.antworten["Die Web-Version läuft noch"] = "laufen"
    assert schliessen(fenster) and dc._merker("laeuft")
    lager.antworten["Die Web-Version läuft noch"] = "stoppen"
    lager.stand_text = _termin_stand("aa")
    assert schliessen(fenster) and not dc._merker("laeuft")
    stand_jetzt = cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen()).stand()
    assert dc._merker("endstand") == stand_jetzt.generation.herkunft  # nach dem Schließen des Eingangs gelesen
    assert not any(c["State"]["Running"] for c in lager.podman.container.values())
    anzahl = len(lager.fragen)
    dc._merken("laeuft", True)  # inzwischen von Hand gestoppt
    assert schliessen(fenster) and len(lager.fragen) == anzahl


def test_beenden_am_folgetag(fenster, tag, lager, monkeypatch):
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG) + timedelta(days=1))
    _laufen_lassen(lager)
    assert not schliessen(fenster)
    _titel, text, _knoepfe, vorgabe = lager.fragen[-1]
    assert "Gestern war Prüfung. Geht sie heute weiter?" in text and "Rat: im Zweifel weiterlaufen lassen" in text and vorgabe == "laufen"


@pytest.mark.parametrize("weitere, rat", [
    ((), "Rat: erst stoppen, wenn die Richter fertig sind"), ((HEUTE_B,), "Rat: weiterlaufen lassen"),
    ((GESTERN_C,), "Rat: im Zweifel weiterlaufen lassen")])
def test_beenden_am_pruefungstag_wenn_nichts_fehlt(fenster, termin, lager, monkeypatch, weitere, rat):
    set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=TAG)
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG))
    _laufen_lassen(lager)
    desktop_web.zuordnung_speichern(dc.rahmen().adresse, fenster.pfad, "termin_1")
    if weitere:
        _termine(lager, *weitere)
    else:  # dort hat noch niemand eingetragen
        lager.stand_text = _termin_stand("aa").replace('"web": 2', '"web": 0')
    assert not schliessen(fenster)
    _titel, text, _knoepfe, vorgabe = lager.fragen[-1]
    assert rat in text and vorgabe == "laufen" and "keine Prüfung" not in text
    assert ("Im geöffneten Termin fehlt kein Ergebnis" in text) == (not weitere)


def test_beenden_am_pruefungstag(fenster, tag, lager):
    """Fehlen noch Ergebnisse, ist „Weiterlaufen lassen“ vorgewählt, auch wenn alles geholt ist."""
    from gui_hilfen import _teilnehmer_anlegen
    _teilnehmer_anlegen(tag[0])
    _laufen_lassen(lager)
    desktop_web.zuordnung_speichern(dc.rahmen().adresse, fenster.pfad, "termin_1")
    _termine(lager)
    assert not schliessen(fenster)
    _titel, text, knoepfe, vorgabe = lager.fragen[-1]
    assert "Heute ist Prüfung, und 1 Ergebnis fehlt noch" in text and "Rat: weiterlaufen lassen" in text
    assert knoepfe == ["stoppen", "laufen"] and vorgabe == "laufen"


KOENNEN = "können die Richter auch ohne dieses Programm eintragen"


@pytest.mark.parametrize("fall", ["alles", "termin", "wlan", "beides", "zugaenge", "alt", "anderer", "anderer_wlan"])
def test_beenden_am_pruefungstag_sagt_was_fehlt(qtbot, tag, bereich, lager, monkeypatch, fall):
    """UX-Nachprobe 28.12.2026: Das Fenster riet zum Weiterlaufen und behauptete, die Richter könnten eintragen."""
    from gui_hilfen import _teilnehmer_anlegen
    _teilnehmer_anlegen(tag[0], startnummer=1)
    vorbereitet(qtbot, bereich, lager)
    if fall not in ("termin", "beides"):
        _mit_termin(qtbot, bereich, lager, web=0)
    if "anderer" in fall:  # Heute ist nur Verein B dran. Was beim geöffneten Termin fehlt, zählt dann nicht
        set_veranstaltung(tag[0], verein="HSV Muster", ort="", datum="2026-12-20")
        lager.stand_text = _termin_stand("aa").replace("termin_1", "termin_4").replace('"web": 2', '"web": 0').replace("HSV Muster", "Verein B")
    if fall in ("wlan", "beides", "anderer_wlan"):
        lager.fakten["netze"] = [cv.Netz("Gast", 0, ["10.0.0.7"])]
    if fall == "zugaenge":
        lager.podman.richter = []
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    if fall == "alt":  # Was vor langer Zeit gelesen wurde, trägt keine Aussage
        bereich.steuerung.gelesen -= dc._GILT_SEKUNDEN + 1
    lager.fragen.clear()
    fenster = bereich.ansicht
    assert not dc.beenden_klaeren(fenster, lambda: fenster)
    _titel, text, knoepfe, vorgabe = lager.fragen[-1]
    fehlt = {"termin": "Termin veröffentlichen", "wlan": "WLAN auf „Privat“ stellen", "anderer_wlan": "WLAN auf „Privat“ stellen", "zugaenge": "Zugänge",
             "beides": "Termin veröffentlichen"}.get(fall)
    assert knoepfe == ["stoppen", "laufen"] and (KOENNEN in text) == (fall in ("alles", "anderer")), text
    if fehlt is None:
        assert "noch nicht eintragen" not in text and vorgabe == "laufen"
        return
    anfang = text.split("\n")[0]
    assert anfang.startswith("Achtung: Heute ist Prüfung, aber die Richter können noch nicht eintragen. Es fehlt: ") and fehlt in anfang
    assert ("WLAN" in anfang) == (fall in ("wlan", "beides", "anderer_wlan")) and ("Termin" in anfang) == (fall in ("termin", "beides"))
    assert vorgabe == "abbrechen" and "Rat: zurück und das zuerst erledigen." in text and "Rat: weiterlaufen" not in text


@pytest.mark.parametrize("stand_", ["alles_da", "ungeholt", "anderer_heute"])
def test_beenden_wenn_alle_ergebnisse_geholt_sind(qtbot, tag, bereich, lager, stand_):
    """UX-Nachprobe 28.12.2026: Haben alle Starts ein Ergebnis und ist alles geholt, rät das Programm nicht mehr zum Weiterlaufen."""
    from db import eintragen_ergebnis
    from gui_hilfen import _teilnehmer_anlegen
    tid = _teilnehmer_anlegen(tag[0], startnummer=1, disziplin="Trümmerfeld")
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    assert stand(bereich) != container_weg.FERTIG
    eintragen_ergebnis(tag[0], tid, "Trümmerfeld", 40, 30)
    if stand_ != "ungeholt":
        _termine(lager, *([HEUTE_B] if stand_ == "anderer_heute" else []))
    else:
        lager.stand_text = _termin_stand("neu")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    lager.fragen.clear()
    assert not dc.beenden_klaeren(bereich.ansicht, lambda: bereich.ansicht)
    _titel, text, _knoepfe, vorgabe = lager.fragen[-1]
    fertig_ = stand_ == "alles_da"
    assert (container_weg.ALLE_DA in text) == fertig_ and (vorgabe == "stoppen") == fertig_, (text, vorgabe)
    assert (stand(bereich) == container_weg.FERTIG) == fertig_
    kurz = dc.ueberblick_hinweise(dc.pruefungsdatum(tag[0]))[0]
    assert (kurz.titel == container_weg.KURZ_FERTIG) == fertig_
    if fertig_:
        assert bereich.stand_text.text().endswith(container_weg.ALLE_DA) and not bereich.adresse_label.isHidden()
        assert "kannst du die Web-Version stoppen" in kurz.text


@pytest.mark.parametrize("fehler", [ValueError("kaputt"), sqlite3.DatabaseError("beschädigt")])
def test_unlesbare_ergebnisse_gelten_nie_als_alles_da(tag, monkeypatch, fehler):
    from gui_hilfen import _teilnehmer_anlegen
    _teilnehmer_anlegen(tag[0], startnummer=None)

    def kaputt(_conn):
        raise fehler

    monkeypatch.setattr(dc, "berechne_auswertung", kaputt)
    zahlen = dc._zahlen_lesen(tag[0], {})
    assert not zahlen.alle_da and zahlen.ohne_nummer == 1  # der Rest gilt trotzdem


def test_am_folgetag_ist_starten_nicht_dran(qtbot, tag, bereich, lager, monkeypatch):
    def dran():
        return [titel for titel, zeile in schritte(bereich).items() if any(s.text() == "jetzt dran" for s in zeile.findChildren(dc.Schild))]

    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager, web=0)
    stoppen(qtbot, bereich)
    assert gestoppt(bereich)
    assert len(dran()) == 1 and "tarten" in dran()[0], dran()
    monkeypatch.setattr(dc, "_heute", lambda: date.fromisoformat(TAG) + timedelta(days=1))
    bereich.aktualisieren()
    assert dran() == []


def test_beenden_erst_ergebnisse_holen(fenster, lager, monkeypatch):
    _laufen_lassen(lager)
    lager.stand_text = _termin_stand("aa")
    geholt = []
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda a, *_v: geholt.append(a))
    assert not schliessen(fenster) and "holen" not in lager.fragen[-1][2]  # nicht mit diesem Container verbunden
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen("https://127.0.0.1:5444", "admin", FINGERABDRUCK))
    assert not schliessen(fenster) and "holen" not in lager.fragen[-1][2]  # der offene Termin steht dort nicht
    desktop_web.zuordnung_speichern("https://127.0.0.1:5444", fenster.pfad, "termin_1")
    lager.antworten["Die Web-Version läuft noch"] = "holen"
    assert not schliessen(fenster)
    assert geholt == [fenster.rahmen.ansicht("web")]
    _dialoge(lager, monkeypatch)
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda *_a: True)
    assert not schliessen(fenster) and lager.meldungen[-1].windowTitle() == "Noch nicht beendet"
    lager.antworten["Die Web-Version läuft noch"] = "laufen"
    # Gerade geholt: beim nächsten Schließen kein Holen mehr, sonst drehte man sich im Kreis.
    assert schliessen(fenster) and "holen" not in lager.fragen[-1][2] and "Gerade eben hast du geholt" in lager.fragen[-1][1]


@pytest.fixture
def im_fenster(qtbot, fenster, lager, monkeypatch):
    """Im echten Hauptfenster: „Erst Ergebnisse holen…“ endet mit „Ergebnisse ansehen“, also einem Wechsel der Ansicht."""
    _dialoge(lager, monkeypatch)
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    bereich = fenster.rahmen.ansicht("web").container
    einrichten(qtbot, bereich, lager)
    _gehoert(bereich)
    lager.stand_text = _termin_stand("aa")
    lager.fragen.clear()

    def holen(*_a):
        dc.web_stand_merken(dc.web_stand_lesen("https://127.0.0.1:5444", FINGERABDRUCK), "termin_1")
        assert fenster.rahmen.oeffnen("ergebnisse")
        return True

    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", holen)
    return fenster, bereich


@pytest.mark.parametrize("was, knopf, frage", [("gestoppt", "stoppen_btn", "Web-Version stoppen"),
                                               ("entfernt", "entfernen_btn", "Web-Version entfernen")])
def test_nach_ergebnisse_ansehen_bleibt_der_schritt(qtbot, im_fenster, lager, was, knopf, frage):
    """Vorher unterblieb das Stoppen oder Entfernen ohne ein Wort."""
    fenster, bereich = im_fenster
    lager.antworten[frage] = "holen"
    getattr(bereich, knopf).click()
    fertig(qtbot, bereich)
    assert lager.titel() == [frage, f"Noch nicht {was}"] and f"noch nicht {was}" in lager.fragen[-1][1] and lager.fragen[-1][3] == "spaeter"
    assert fenster.rahmen.aktueller_schluessel() == "ergebnisse" and len(lager.podman.container) == 3
    assert all(c["State"]["Running"] for c in lager.podman.container.values())  # nichts im Hintergrund

    assert fenster.rahmen.oeffnen("web")
    fertig(qtbot, bereich)
    assert bereich.vorgemerkt_zeile.isVisible() and f"noch nicht {was}" in bereich.vorgemerkt_zeile.text()
    knoepfe = [k for k in (bereich.haupt_btn, bereich.kopieren_btn, bereich.mehr_btn) if k.isVisible()]
    assert not any(a.geometry().intersects(b.geometry()) for a in knoepfe for b in knoepfe if a is not b)
    lager.antworten[frage] = "container" if was == "entfernt" else "stoppen"
    bereich.vorgemerkt_btn.click()
    fertig(qtbot, bereich)
    assert not bereich.vorgemerkt_zeile.isVisible()
    if was == "gestoppt":
        assert gestoppt(bereich)
    else:
        assert not lager.podman.container and "container" in lager.fragen[2][2]  # erst nach der erneuten Rückfrage


def test_geholt_wird_von_der_geprueften_verbindung(bereich, monkeypatch):
    """Stellt ein zweites Fenster die Verbindung unmittelbar nach der Prüfung um, gilt trotzdem die geprüfte."""
    hier, geholt = desktop_web.WebEinstellungen("https://127.0.0.1:5444", "admin", FINGERABDRUCK), []
    gelesen = iter([hier])
    monkeypatch.setattr(desktop_web, "einstellungen_lesen",
                        lambda: next(gelesen, desktop_web.WebEinstellungen("https://shs.example.org", "chef", "cd" * 32)))
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda *a: geholt.append(a) or True)
    assert dc._holen_von(hier.adresse, bereich.ansicht, bereich, "gestoppt")
    assert geholt == [(bereich.ansicht, hier)]


@pytest.mark.parametrize("weg, frage, lief", [
    ("stoppen", "Web-Version stoppen", True), ("entfernen", "Web-Version entfernen", True), ("entfernen", "Web-Version entfernen", False),
    ("alte", "Alte Web-Version löschen", True), ("alte", "Alte Web-Version löschen", False), ("beenden", "Die Web-Version läuft noch", True)])
def test_verbindung_waehrend_der_frage_umgestellt(qtbot, im_fenster, lager, monkeypatch, weg, frage, lief):
    """Geholt wird nur dort, wofür gefragt wurde. Sonst geschieht nichts, auch kein Start, und das Programm sagt es."""
    fenster, bereich = im_fenster
    if weg == "alte":
        lager.podman.compose_projekt("shs-alt", laeuft=True, port=5443)
        desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(f"https://{socket.gethostname()}:5443", "chef", FINGERABDRUCK))
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        gruppe = bereich.steuerung.lage.alte[0][0]
        _gehoert(bereich, f"https://{socket.gethostname()}:5443")
        if not lief:
            cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen()).alte_stoppen(gruppe)
    elif not lief:
        bereich.steuerung.handeln("x", lambda v: v.stoppen())
        fertig(qtbot, bereich)
    vorher = {n: c["State"]["Running"] for n, c in lager.podman.container.items()}
    geholt, volumes = [], set(lager.podman.volumes)
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda a, *_v: geholt.append(a) or True)

    def wahl(parent, titel, *a, **k):
        antwort = lager.wahl(parent, titel, *a, **k)
        if titel == frage:
            desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen("https://shs.example.org", "chef", "cd" * 32))
        return antwort

    monkeypatch.setattr(dc, "_wahl", wahl)
    lager.antworten[frage] = "holen"
    if weg == "beenden":
        assert not schliessen(fenster)
    else:
        {"stoppen": bereich._stoppen, "entfernen": bereich._entfernen, "alte": lambda: bereich._alte_loeschen(gruppe)}[weg]()
        fertig(qtbot, bereich)
    assert not geholt and lager.titel()[-1] == frage and lager.meldungen[-1].windowTitle() == "Nichts geholt"
    assert vorher == {n: c["State"]["Running"] for n, c in lager.podman.container.items()} and volumes == set(lager.podman.volumes)
    assert not bereich.vorgemerkt_zeile.isVisible()
    lager.antworten[frage] = "laufen" if weg == "beenden" else "abbrechen"  # das Fenster schließt am Ende noch einmal


def test_nach_ergebnisse_ansehen_gleich_weiter(qtbot, im_fenster, lager):
    fenster, bereich = im_fenster
    lager.antworten.update({"Web-Version stoppen": "holen", "Noch nicht gestoppt": "jetzt"})
    bereich.stoppen_btn.click()
    fertig(qtbot, bereich)
    assert fenster.rahmen.aktueller_schluessel() == "web" and gestoppt(bereich) and not bereich.vorgemerkt_zeile.isVisible()


class _WebImSpeicher:
    """Die Web-Version für den ganzen Weg: was hochgeladen ist, trägt der Richter in `ergebnisse` ein (Nachname -> Spalten)."""

    def __init__(self, lager):
        self.lager, self.teilnehmer, self.ergebnisse, self.beim_abruf = lager, [], {}, None

    def __call__(self, _adresse, _fingerabdruck):
        return SimpleNamespace(anmelden=lambda *_a: None, termine=lambda: [self.meta()], web_stand=self.web_stand)

    def meta(self):
        return {"schema_name": "termin_1", "verein": "HSV Muster", "ort": "", "datum": "2027-05-08", "kennung": None,
                "anzahl_teilnehmer": len(self.teilnehmer), "lesbar": True, "veroeffentlicht": None}

    def web_stand(self, _schema):
        from db_web_basis import WERT_GRUPPEN
        leer = dict.fromkeys(s for spalten in WERT_GRUPPEN.values() for s in spalten)  # wie vom Server: immer alle Spalten
        stand = [dict(t, ergebnis={**leer, **self.ergebnisse.get(t["nachname"], {})}) for t in self.teilnehmer]
        if self.beim_abruf:  # gerade gelesen, da trägt ein Richter noch etwas ein
            tun, self.beim_abruf = self.beim_abruf, None
            tun()
        return stand, None, None

    def eintragen(self, nachname, **spalten):
        self.ergebnisse.setdefault(nachname, {}).update(spalten)
        self.lager.stand_text = _termin_stand(str(hash(str(self.ergebnisse)))).replace("2026-11-14", "2027-05-08")


@pytest.fixture
def ganzer_weg(qtbot, termin, fenster, lager, monkeypatch):
    """Hauptfenster, laufende Web-Version und echtes Holen: zwei Starts desselben Hundes, die Datei kennt den Termin im Web."""
    from db import NeuerTeilnehmer, add_teilnehmer, list_teilnehmer

    conn, pfad = termin
    _dialoge(lager, monkeypatch)
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum="2027-05-08")
    monkeypatch.setattr(dc, "_heute", lambda: date(2027, 6, 1))
    for nummer, name, disziplin in ((1, "Alpha", "Trümmerfeld"), (2, "Alphax", "Flächensuche")):
        add_teilnehmer(conn, NeuerTeilnehmer(nachname=name, vorname="Ina", rufname_hund="Rex", art="ED", stufe=1, disziplin=disziplin,
                                             startnummer=nummer, chip_nr="999000000000001"))
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    bereich = fenster.rahmen.ansicht("web").container
    einrichten(qtbot, bereich, lager)
    web = _WebImSpeicher(lager)
    web.teilnehmer = [dict(t) for t in list_teilnehmer(conn)]
    monkeypatch.setattr(dc.web_sync, "WebClient", web)
    desktop_web.zuordnung_speichern(dc.rahmen().adresse, pfad, "termin_1")
    monkeypatch.setattr(desktop_web, "auto_sicherung_erstellen", lambda *_a, **_k: "kopie.sqlite")
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(desktop_web, "_soll", lambda *_a, **_k: True)
    for art in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, art, lambda _p, titel, text, *_a, **_k: pytest.fail(f"{titel}: {text}"))
    berichte = []
    monkeypatch.setattr(desktop_web.WebBerichtDialog, "exec", lambda dialog: berichte.append(
        (dialog.ansehen_zeile.text(), dialog.text_feld.toPlainText())) or 0)
    lager.fragen.clear()
    lager.antworten["Web-Version stoppen"] = "holen"
    return SimpleNamespace(conn=conn, fenster=fenster, bereich=bereich, web=web, berichte=berichte)


def _aus_datei(conn, nachname):
    from db import ergebnisse_je_teilnehmer, list_teilnehmer
    return ergebnisse_je_teilnehmer(conn)[next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == nachname)]


def test_stoppen_holt_wirklich_und_stoppt_dann(qtbot, ganzer_weg, lager):
    """Der ganze Weg ohne Ersatz für das Holen: Die Werte stehen in der Datei, bevor die Web-Version stoppt."""
    w = ganzer_weg
    w.web.eintragen("Alpha", suche_truemmerfeld=47, anzeige_truemmerfeld=36)
    w.web.eintragen("Alphax", disqualifiziert=1)
    stoppen(qtbot, w.bereich)
    assert lager.titel() == ["Web-Version stoppen"] and lager.fragen[0][3] == "holen"
    e = _aus_datei(w.conn, "Alpha")
    assert (e["suche_truemmerfeld"], e["anzeige_truemmerfeld"]) == (47, 36) and _aus_datei(w.conn, "Alphax")["disqualifiziert"]
    assert len(w.berichte) == 1 and w.berichte[0][0] == "Bitte ansehen: 1 Stelle"
    text = w.berichte[0][1]
    assert "Disqualifiziert: Nr. 2" in text and "Nicht disqualifiziert: Nr. 1" in text  # hält das Stoppen nicht auf
    assert gestoppt(w.bereich) and dc.offene_titel() == [] and "Es ist nichts verloren" in w.bereich.ansicht.status_label.text()
    # Noch einmal starten und stoppen: Es ist nichts offen, also keine Frage.
    w.bereich._tun("starten")
    fertig(qtbot, w.bereich)
    stoppen(qtbot, w.bereich)
    assert len(lager.fragen) == 1 and gestoppt(w.bereich)


def test_stoppen_fragt_nach_dem_holen_noch_einmal(qtbot, ganzer_weg, lager):
    """Trägt ein Richter während des Holens ein, ist das danach noch offen: Es wird wieder gefragt, nicht gestoppt."""
    w = ganzer_weg
    w.web.eintragen("Alpha", suche_truemmerfeld=47, anzeige_truemmerfeld=36)
    w.web.beim_abruf = lambda: w.web.eintragen("Alpha", suche_truemmerfeld=48)
    stoppen(qtbot, w.bereich)
    assert lager.titel() == ["Web-Version stoppen"] * 2 and "Noch nicht geholte" in lager.fragen[1][1]
    assert _aus_datei(w.conn, "Alpha")["suche_truemmerfeld"] == 48 and gestoppt(w.bereich) and len(w.berichte) == 2


@pytest.mark.parametrize("fall", ["verbindung", "abgelehnt", "nicht_zugeordnet"])
def test_stoppen_ohne_vollstaendiges_holen(qtbot, ganzer_weg, lager, monkeypatch, fall):
    """Scheitert das Holen, bleibt die Web-Version an; fehlt etwas in der Datei, stoppt sie nicht ohne neue Frage."""
    from PySide6.QtWidgets import QMessageBox
    w = ganzer_weg
    w.web.eintragen("Alpha", suche_truemmerfeld=47, anzeige_truemmerfeld=36)
    meldungen = []
    for art in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, art, lambda _p, titel, text, *_a, **_k: meldungen.append(titel))
    if fall == "verbindung":
        def weg():
            raise dc.web_sync.ServerFehler("nicht erreichbar", 503)
        w.web.beim_abruf = weg
    elif fall == "abgelehnt":
        monkeypatch.setattr(desktop_web, "_soll", lambda *_a, **_k: False)
    else:
        w.web.teilnehmer.append(dict(w.web.teilnehmer[0], id=99, startnummer=9, nachname="Fremd", rufname_hund="Ulk", chip_nr=None))
        w.web.eintragen("Fremd", suche_truemmerfeld=30, anzeige_truemmerfeld=10)
        wahl = lager.wahl

        def einmal(*a, **k):  # beim zweiten Mal: Abbrechen
            antwort = wahl(*a, **k)
            lager.antworten["Web-Version stoppen"] = "abbrechen"
            return antwort
        monkeypatch.setattr(dc, "_wahl", einmal)
    stoppen(qtbot, w.bereich)
    assert laeuft(w.bereich)
    if fall == "nicht_zugeordnet":
        assert lager.titel() == ["Web-Version stoppen"] * 2 and "Fremd" in w.berichte[0][1]
        assert _aus_datei(w.conn, "Alpha")["suche_truemmerfeld"] == 47
    else:
        assert lager.titel() == ["Web-Version stoppen"] and not w.berichte and not _aus_datei(w.conn, "Alpha").get("suche_truemmerfeld")
        assert bool(meldungen) == (fall == "verbindung")


def test_alte_loeschen_nach_ergebnisse_ansehen(qtbot, fenster, lager, monkeypatch):
    """Auch beim Weg „eigener Server“, bei dem die Karte der eigenen Web-Version nicht zu sehen ist."""
    _dialoge(lager, monkeypatch)
    lager.podman.compose_projekt("shs-alt", laeuft=True, port=5443)
    lager.stand_text = _termin_stand("aa")
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(f"https://{socket.gethostname()}:5443", "chef", FINGERABDRUCK))
    dc._merken("weg", "server")
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    bereich = fenster.rahmen.ansicht("web").container
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda *_a: fenster.rahmen.oeffnen("ergebnisse"))
    _gehoert(bereich, f"https://{socket.gethostname()}:5443")
    lager.antworten[ZWEITE] = "ja"
    lager.antworten["Alte Web-Version löschen"] = "holen"
    alte_mehr(bereich).aktion("Samt Daten löschen…").trigger()
    fertig(qtbot, bereich)
    assert lager.titel()[-1] == "Noch nicht gelöscht" and "Die alte Web-Version" in lager.fragen[-1][1] and lager.podman.volumes
    assert fenster.rahmen.oeffnen("web")
    fertig(qtbot, bereich)
    assert not bereich.karte.isVisible() and bereich.vorgemerkt_zeile.isVisible()
    lager.antworten["Alte Web-Version löschen"] = "daten"
    bereich.vorgemerkt_btn.click()
    fertig(qtbot, bereich)
    assert not lager.podman.volumes and not bereich.vorgemerkt_zeile.isVisible()


def test_vor_dem_holen_weggegangen(qtbot, im_fenster, lager):
    """Zum Holen startet die gestoppte Web-Version; wer währenddessen weggeht, erfährt danach, dass noch nichts entfernt ist."""
    fenster, bereich = im_fenster
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, bereich)
    lager.antworten["Web-Version entfernen"] = "holen"
    bereich.entfernen_btn.click()
    qtbot.waitUntil(lambda: "Web-Version entfernen" in lager.titel(), timeout=15000)
    assert fenster.rahmen.oeffnen("ergebnisse")
    fertig(qtbot, bereich)
    assert fenster.rahmen.oeffnen("web")
    fertig(qtbot, bereich)
    assert "noch nicht entfernt" in bereich.vorgemerkt_zeile.text() and len(lager.podman.container) == 3


def test_beenden_haengt_nicht_an_podman(fenster, lager):
    _laufen_lassen(lager)
    for antwort, zu in (("abbrechen", False), ("beenden", True)):
        lager.podman.stoerung[("machine", "list")] = ContainerFehler("antwortet nicht")
        lager.antworten["Web-Version unklar"] = antwort
        assert schliessen(fenster) == zu
        titel, text, _knoepfe, vorgabe = lager.fragen[-1]
        assert titel == "Web-Version unklar" and "nicht feststellen" in text and vorgabe == "beenden"
    assert dc._merker("laeuft")  # beim nächsten Mal wieder nachsehen


def test_beenden_mit_gesamtgrenze(fenster, lager, monkeypatch):
    """Viele langsame Antworten zusammen halten das Beenden nicht länger auf als eine."""
    _laufen_lassen(lager)
    monkeypatch.setattr(dc, "_BEENDEN_SEKUNDEN", 0.5)
    echt = lager.podman._ps
    lager.podman._ps = lambda a, e: time.sleep(0.3) or echt(a, e)
    lager.antworten["Web-Version unklar"] = "beenden"
    anfang = time.monotonic()
    assert schliessen(fenster) and lager.titel()[-1] == "Web-Version unklar"
    assert time.monotonic() - anfang < 5


def test_beenden_abbrechen_im_wartefenster(fenster, lager, monkeypatch):
    _laufen_lassen(lager)
    monkeypatch.setattr(desktop_web, "im_hintergrund", lambda *_a, **_k: (None, desktop_web._Abgebrochen()))
    assert not schliessen(fenster) and lager.titel()[-1] == "Web-Version unklar"
    lager.antworten["Web-Version unklar"] = "beenden"
    assert schliessen(fenster)


def test_beenden_stoppen_scheitert(fenster, lager):
    _laufen_lassen(lager)
    lager.antworten.update({"Die Web-Version läuft noch": "stoppen", "Web-Version unklar": "beenden"})
    lager.podman._stop = lambda _a, _e: lager.podman._fehler("kaputt")
    assert schliessen(fenster) and not dc._merker("endstand") and "nicht stoppen" in lager.fragen[-1][1] and dc._merker("laeuft")


def test_beenden_bei_laufendem_altem_container(fenster, lager):
    lager.podman.compose_projekt("shs-alt", laeuft=True)
    dc._merken("laeuft", True)
    lager.stand_text = _termin_stand("aa")
    lager.antworten["Die Web-Version läuft noch"] = "stoppen"
    assert schliessen(fenster)
    assert "HSV Muster" in lager.fragen[-1][1] and lager.fragen[-1][2] == ["stoppen", "laufen"]  # nicht verbunden: kein „holen“
    assert not any(c["State"]["Running"] for c in lager.podman.container.values()) and not dc._merker("laeuft")


def test_abmelden_fragt_nie_nach_dem_container(fenster, lager):
    """Beim Abmelden und durch das Setup darf kein Fenster das Beenden aufhalten."""
    _laufen_lassen(lager)
    aufrufe = len(lager.podman.aufrufe)
    assert fenster._beenden_vorbereiten(rueckfrage_moeglich=True)
    assert fenster._beenden_vorbereiten(rueckfrage_moeglich=False)
    assert len(lager.podman.aufrufe) == aufrufe and not lager.fragen


def test_beenden_waehrend_eines_auftrags(fenster, lager):
    ende = threading.Event()
    dc.steuerung().starten("Die Web-Version wird aktualisiert…", lambda a: ende.wait(10))
    try:
        assert not schliessen(fenster)
        assert "aktualisiert" in lager.fragen[-1][1]
        lager.antworten["Die Web-Version wird gerade eingerichtet oder geändert"] = "beenden"
        assert schliessen(fenster)
    finally:
        ende.set()


def test_auftrag_endet_waehrend_der_frage(qtbot, fenster, lager, monkeypatch):
    ende = threading.Event()
    s = dc.steuerung()
    s.starten("Die Web-Version wird aktualisiert…", lambda a: ende.wait(10), abbrechbar=False)

    def wahl(_parent, titel, text, knoepfe, **_k):
        assert "Warte am besten" in text
        ende.set()
        qtbot.waitUntil(lambda: s.auftrag is None)
        return "beenden"

    monkeypatch.setattr(dc, "_wahl", wahl)
    assert schliessen(fenster)


# --- „Geholt“ gilt nur, wenn die Termin-Datei es belegt ----------------------------------------------

def _geholt(lager, summe="aa", schema="termin_1"):
    """Wie nach einem vollständigen Holen in die geöffnete Datei."""
    lager.stand_text = _termin_stand(summe)
    dc.web_stand_merken(dc.web_stand_lesen("https://127.0.0.1:5444", FINGERABDRUCK), schema)


def _fragt(qtbot, bereich, lager) -> str:
    """Text der Rückfrage beim Stoppen; "" wenn ohne Frage gestoppt wurde. Danach läuft die Web-Version wieder."""
    if not laeuft(bereich):
        bereich._tun("starten")
        fertig(qtbot, bereich)
    lager.fragen.clear()
    stoppen(qtbot, bereich)
    return lager.fragen[-1][1] if lager.fragen else ""


def _zurueckspielen(kopie, conn):
    """Der Inhalt der Termin-Datei ist wieder der einer älteren Kopie."""
    with closing(sqlite3.connect(kopie)) as quelle:
        quelle.backup(conn)


def test_aeltere_kopie_nach_dem_holen_eingespielt(qtbot, bereich, lager, termin, tmp_path):
    conn, pfad = termin
    einrichten(qtbot, bereich, lager)
    kopie = shutil.copy2(pfad, tmp_path / "vorher.sqlite")
    _geholt(lager)
    assert not _fragt(qtbot, bereich, lager)  # Normalfall: alles geholt, kein Alarm
    _zurueckspielen(kopie, conn)
    text = _fragt(qtbot, bereich, lager)
    assert "unklar" in text and "HSV Muster, 14.11.2026" in text and pfad in text
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert "unklar" in lager.fragen[-1][1]
    _geholt(lager)  # noch einmal geholt: wieder in Ordnung
    assert not _fragt(qtbot, bereich, lager)


def test_spaetere_aenderungen_am_pc_sind_kein_fehlalarm(qtbot, bereich, lager, termin):
    from db import delete_teilnehmer, eintragen_ergebnis
    conn, _pfad = termin
    tid = _teilnehmer_anlegen(conn)
    eintragen_ergebnis(conn, tid, "Trümmerfeld", 40, 20)
    einrichten(qtbot, bereich, lager)
    _geholt(lager)
    eintragen_ergebnis(conn, tid, "Trümmerfeld", None, None)
    delete_teilnehmer(conn, tid)
    assert not _fragt(qtbot, bereich, lager)


def _andere_datei(tmp_path, ordner="anderer"):
    from db import init_db
    pfad = tmp_path / ordner / "anderer.sqlite"
    pfad.parent.mkdir()
    init_db(str(pfad)).close()
    return str(pfad)


@pytest.mark.parametrize("lage, erwartet", [
    ("da", ""), ("weg", "nicht mehr da"), ("aelter", "ältere Kopie"), ("keine_termindatei", "nicht lesen"), ("gesperrt", "nicht lesen"),
    ("verschoben_und_geoeffnet", ""), ("aeltere_kopie_geoeffnet", "geöffneten Datei fehlt")])
def test_termin_datei_ist_nicht_geoeffnet(qtbot, bereich, lager, termin, tmp_path, lage, erwartet):
    conn, pfad = termin
    einrichten(qtbot, bereich, lager)
    vorher = shutil.copy2(pfad, tmp_path / "vorher.sqlite")
    _geholt(lager, "alt")
    alt = shutil.copy2(pfad, tmp_path / "alt.sqlite")
    _geholt(lager)
    nachher = shutil.copy2(pfad, tmp_path / "nachher.sqlite")
    dc.termin_setzen(_andere_datei(tmp_path))
    if lage in ("weg", "verschoben_und_geoeffnet"):
        # Die offene Verbindung der Ansicht hält die Datei fest; gemerkt wird deshalb ein Pfad, den es nicht mehr gibt.
        dc._merken("geholt/77/termin_1", None)
        dc._geholt_merken("77", "termin_1", "aa", str(tmp_path / "weg.sqlite"))
    if lage == "aelter":
        _zurueckspielen(vorher, conn)
    elif lage == "keine_termindatei":
        dc._merken("geholt/77/termin_1", None)
        (tmp_path / "zip.sqlite").write_bytes(b"PK" + bytes(range(256)) * 8)  # z. B. verschlüsselt
        dc._geholt_merken("77", "termin_1", "aa", str(tmp_path / "zip.sqlite"))
    elif lage == "gesperrt":
        dc._merken("geholt/77/termin_1", None)
        dc._geholt_merken("77", "termin_1", "aa", str(nachher))
        sperre = sqlite3.connect(nachher)
        sperre.execute("BEGIN EXCLUSIVE")
    elif lage == "verschoben_und_geoeffnet":
        dc.termin_setzen(str(nachher))
    elif lage == "aeltere_kopie_geoeffnet":
        dc.termin_setzen(str(alt))
    text = _fragt(qtbot, bereich, lager)
    if lage == "gesperrt":
        sperre.rollback()
        sperre.close()
    assert (erwartet in text and "unklar" in text) if erwartet else not text
    if lage == "verschoben_und_geoeffnet":  # ab jetzt auch ohne sie zu öffnen
        dc.termin_setzen(None)
        assert not _fragt(qtbot, bereich, lager)


def test_haengendes_netzlaufwerk_haelt_nichts_auf(qtbot, bereich, lager, termin, monkeypatch):
    einrichten(qtbot, bereich, lager)
    _geholt(lager)
    ende, aufrufe = threading.Event(), []
    monkeypatch.setattr(dc.web_beleg, "belege_der_datei", lambda p: aufrufe.append(p) or ende.wait(30) and {})
    monkeypatch.setattr(dc._belege_auffrischen, "__defaults__", (1.5,))  # so lange würde die Oberfläche stehen, wenn sie wartete
    try:
        for _ in range(2):
            lager.fragen.clear()
            beginn = time.monotonic()
            bereich.stoppen_btn.click()
            assert time.monotonic() - beginn < 1  # die Oberfläche wartet nie (Luft für langsame Rechner, sonst hält der Test das Release auf)
            fertig(qtbot, bereich)
            assert "nicht lesen" in lager.fragen[-1][1]
        assert len(aufrufe) == 1  # kein zweiter Faden auf dasselbe Laufwerk
    finally:
        ende.set()


def test_anzeige_liest_im_hintergrund_und_ohne_falschen_alarm(qtbot, bereich, lager, termin, tmp_path, monkeypatch):
    conn, pfad = termin
    kopie = shutil.copy2(pfad, tmp_path / "vorher.sqlite")
    dc._gesehen_merken(("77", [cw.TerminStand("termin_1", "HSV Muster, 13.02.2027", "aa", 2)]))
    _geholt(lager)
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    _zurueckspielen(kopie, conn)
    dc.termin_setzen(None)  # die geöffnete Datei liest es gleich über ihre Verbindung
    dc.steuerung().belege.clear()  # wie nach einem Neustart des Programms
    assert dc.offene_titel() == []  # noch nicht nachgesehen: nicht warnen, nicht warten
    monkeypatch.setattr(dc, "AUTOMATISCH", True)
    with qtbot.waitSignal(dc.steuerung().geaendert, timeout=5000):
        dc.offene_titel()
    assert dc.offene_titel() == ["HSV Muster, 13.02.2027"]


def test_datei_wird_waehrend_der_rueckfrage_ersetzt(qtbot, bereich, lager, termin, tmp_path, monkeypatch):
    conn, pfad = termin
    einrichten(qtbot, bereich, lager)
    kopie = shutil.copy2(pfad, tmp_path / "vorher.sqlite")
    _geholt(lager)
    texte = []

    def wahl(_parent, titel, text, knoepfe, **_k):
        if titel != "Web-Version entfernen":
            return "abbrechen"
        texte.append(text)
        if len(texte) > 1:
            return "abbrechen"
        _zurueckspielen(kopie, conn)
        return "daten"

    monkeypatch.setattr(dc, "_wahl", wahl)
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert len(texte) == 2 and "unklar" not in texte[0]
    assert "Es wurde nichts gelöscht" in texte[1] and "unklar" in texte[1] and laeuft(bereich)


@pytest.mark.parametrize("was", ["stand", "alte"])
def test_datei_wird_vor_dem_loeschen_noch_einmal_geprueft(qtbot, bereich, lager, termin, tmp_path, monkeypatch, was):
    """Wie oben, beim Löschen eines Stands und einer alten Web-Version."""
    conn, pfad = termin
    kopie = shutil.copy2(pfad, tmp_path / "vorher.sqlite")
    if was == "stand":
        einrichten(qtbot, bereich, lager)
        zwei_staende(lager, monkeypatch)
        lager.stand_text = _termin_stand("aa")
        gelesen = cw.Verwaltung(Podman("p", starter=lager.podman), dc.rahmen()).ergebnis_stand()
        dc._geholt_eintragen(gelesen, "termin_1", False)
    else:
        lager.podman.compose_projekt("shs-alt", laeuft=True, port=5443)
        lager.stand_text = _termin_stand("aa")
        adresse = f"https://{socket.gethostname()}:5443"
        desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(adresse, "chef", FINGERABDRUCK))
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    if was == "alte":
        dc.web_stand_merken(dc.web_stand_lesen(adresse, FINGERABDRUCK), "termin_1")
    vorher, texte = sorted(lager.podman.volumes), []

    def wahl(_p, titel, text, _k, **_kw):
        if titel == "Zwei Stände der Web-Version":
            return "loeschen"
        texte.append(text)
        if len(texte) > 1:
            return "abbrechen"
        _zurueckspielen(kopie, conn)
        return "2" if was == "stand" else "daten"

    monkeypatch.setattr(dc, "_wahl", wahl)
    (bereich.haupt_btn.click if was == "stand" else alte_mehr(bereich).aktion("Samt Daten löschen…").trigger)()
    fertig(qtbot, bereich)
    assert len(texte) == 2 and "hat sich seit der Rückfrage geändert" in texte[1] and sorted(lager.podman.volumes) == vorher


def test_beim_hochladen_gehoert_die_verbindung_dem_fenster(qtbot, bereich, lager, termin):
    conn, _pfad = termin
    stand = ("77", [cw.TerminStand("termin_1", "A", "aa", 0, 3)])
    faden = threading.Thread(target=dc.web_stand_merken, args=(stand, "termin_1", True))
    faden.start()
    faden.join()
    qtbot.waitUntil(lambda: dc.web_beleg.belege_lesen(conn) == {("77", "termin_1"): "aa"})
    assert dc._ergebnis_hinweis(stand) == ""


def test_geoeffnete_datei_ist_gesperrt(qtbot, bereich, lager, termin):
    """Gefragt wird trotzdem (zuvor brach der Schritt mit einem Programmfehler ab)."""
    conn, pfad = termin
    einrichten(qtbot, bereich, lager)
    _geholt(lager)
    conn.execute("PRAGMA busy_timeout = 50")
    with closing(sqlite3.connect(pfad)) as sperre:
        sperre.execute("BEGIN EXCLUSIVE")
        text = _fragt(qtbot, bereich, lager)
        sperre.rollback()
    assert "nicht lesen" in text


def test_beenden_fragt_ohne_beleg(qtbot, termin, lager, tmp_path, monkeypatch):
    conn, pfad = termin
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    _laufen_lassen(lager)
    fenster.rahmen.oeffnen("web")
    kopie = shutil.copy2(pfad, tmp_path / "vorher.sqlite")
    _geholt(lager)
    for erwartet in (False, True):
        lager.fragen.clear()
        assert not dc.beenden_klaeren(fenster, lambda: None)
        assert lager.fragen[-1][0] == "Die Web-Version läuft noch" and ("unklar" in lager.fragen[-1][1]) == erwartet
        _zurueckspielen(kopie, conn)


# --- Merken, was geholt ist ----------------------------------------------------------------------

def test_stand_merken():
    stand = ("77", [cw.TerminStand("termin_1", "A", "aa", 0), cw.TerminStand("termin_2", "B", "bb", 3)])
    dc.web_stand_merken(None, "termin_1")
    dc.web_stand_merken(stand, "termin_1", nur_ohne_eintraege=True)
    dc.web_stand_merken(stand, "termin_2", nur_ohne_eintraege=True)  # schon Eintragungen: nicht als geholt merken
    assert dc._ergebnisse_gemerkt("77", "termin_1") == "aa" and dc._ergebnisse_gemerkt("77", "termin_2") is None
    dc.web_stand_merken(stand, "termin_2")
    assert dc._ergebnisse_gemerkt("77", "termin_2") == "bb"
