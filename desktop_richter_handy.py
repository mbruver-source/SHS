"""
Ansicht „Richter am Handy“ der Desktop-Oberfläche: den Termin auf den SHS-Web-Server laden und die
dort erfassten Ergebnisse zurückholen (Abläufe in desktop_web.py). Bis 23.12.2026 die Gruppe
„Web-Version“ im Reiter „Datensicherung“ (desktop_verwaltung.py), seither nach dem Entwurf der neuen
Oberfläche drei Karten in der Reihenfolge der Arbeit. Seit 25.12.2026 gibt es zwei Wege: die Web-Version auf diesem Rechner (nur
Windows, desktop_container.ContainerBereich) oder diese drei Karten für einen eigenen Server. Aus dem Startfenster lässt sich die
Web-Version auch ohne Termin vorbereiten (`VorbereitenDialog`).

Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPushButton, QVBoxLayout, QWidget

import container_weg
import desktop_container
import desktop_web
import web_sync
from desktop_darstellung import GRUNDSCHRIFT_PT
from desktop_dialoge_basis import _groesse_auf_bildschirm_begrenzen
from desktop_bausteine import (
    AnsichtsKopf,
    FussLeiste,
    HinweisZeile,
    Karte,
    RollBereich,
    Schild,
    SpaltenReihe,
    UmbruchLabel,
    als_hauptknopf,
    enter_loest_knopf_aus,
    link_knopf,
)

#: Links unten in der Ansicht: solange die Web-Version nicht benutzt wird, danach.
_FUSS_ANFANG = "Du brauchst das nicht, wenn du die Punkte vom Papierbogen abtippst. Dann genügt „Ergebnisse eintragen“."
_UNTERZEILE = "Richter tragen ihre Punkte selbst am Handy ein (Web-Version)"
_FUSS_PAPIER = "Klappt etwas nicht, geht es immer mit den Papierbögen und „Ergebnisse eintragen“ weiter."


class RichterHandyAnsicht(QWidget):
    """Web-Anbindung des geöffneten Termins. desktop_web nutzt davon `conn`, `aktueller_pfad`, `demo`,
    `status_label`, `unbestaetigt_auf` und das Signal. Der angezeigte Stand kommt nur aus den gespeicherten
    Einstellungen, ohne Netzzugriff und ohne Zugriff auf das Passwort."""

    eigener_titel = True

    # Nach „Ergebnisse der Richter holen…“: das Hauptfenster lädt die Ansichten mit Ergebnissen neu.
    ergebnisse_aus_web_uebernommen = Signal()
    # (Termin-Datei, Auswahl für `filter_setzen`): Für das, was der Nutzer vorhat, muss dieser andere Termin geöffnet sein.
    termin_gewuenscht = Signal(str, str)

    def __init__(self, parent=None, aktueller_pfad: str | None = None, conn=None, demo: bool = False,
                 nur_vorbereiten: bool = False):
        super().__init__(parent)
        self._nur_vorbereiten = nur_vorbereiten
        self.conn = conn
        self.demo = demo
        self.aktueller_pfad = aktueller_pfad
        self.unbestaetigt_auf: str | None = None  # Server, auf dem der Termin vielleicht doch schon liegt

        self.kopf = AnsichtsKopf("Richter am Handy", _UNTERZEILE)
        self.titel_setzen(False)

        # Web-Version (Marco 18.11.2026): Termin veröffentlichen, Ergebnisse zurückholen (desktop_web.py).
        self.web_verbindung_btn = QPushButton("Web-Verbindung…")
        self.web_verbindung_btn.setToolTip("Adresse, Benutzername, Passwort und Zertifikat-Fingerabdruck des Web-Servers")
        self.web_verbindung_btn.clicked.connect(self._verbindung_einrichten)
        self.web_veroeffentlichen_btn = QPushButton(container_weg.VEROEFFENTLICHEN)
        self.web_veroeffentlichen_btn.clicked.connect(lambda: self._ausfuehren(desktop_web.termin_veroeffentlichen))
        self.web_holen_btn = QPushButton(container_weg.HOLEN)
        self.web_holen_btn.clicked.connect(lambda: self._ausfuehren(desktop_web.ergebnisse_aus_web_holen))
        if demo:
            grund = "In der Demoprüfung gesperrt."
        elif conn is None or not hasattr(conn, "backup") or not aktueller_pfad:
            grund = "Nur für Termine als Datei (SQLite)."
        else:
            grund = None
        self._gesperrt = grund is not None
        if not self._gesperrt:
            desktop_container.termin_setzen(aktueller_pfad, self)
        if grund:
            for knopf in (self.web_veroeffentlichen_btn, self.web_holen_btn):
                knopf.setEnabled(False)
                knopf.setToolTip(grund)

        self.verbindung_schild = Schild()
        self.container_weg = link_knopf("Kein eigener Server? Web-Version auf diesem Rechner nutzen")
        self.container_weg.clicked.connect(lambda: self.weg_waehlen("rechner"))
        self.veroeffentlicht_schild = Schild("veröffentlicht", "fertig")
        self.adresse_label = UmbruchLabel()
        verbinden = self._karte(
            "1. Verbinden", "Adresse des Servers und Anmeldung, nur einmal nötig. Die Verbindung ist immer "
            "verschlüsselt.", self.web_verbindung_btn, self.verbindung_schild)
        hochladen = self._karte(
            "2. Termin veröffentlichen", "Lädt eine Kopie des geöffneten Termins auf den Server. Danach können die Richter "
            "eintragen. Deine Datei hier bleibt unverändert.", self.web_veroeffentlichen_btn,
            self.veroeffentlicht_schild, self.adresse_label)
        holen = self._karte(
            "3. Ergebnisse holen", "Übernimmt, was die Richter seit dem letzten Holen eingetragen oder geändert haben, zugeordnet über die Startnummer, "
            "sonst über Name, Hund und Prüfung. Haben beide geändert, gilt der Wert der Richter. Vorher legt das Programm automatisch eine Kopie an.", self.web_holen_btn)

        self.fuss = FussLeiste(_FUSS_ANFANG)
        self.status_label = self.fuss.status_label

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self.kopf)
        self.sperrhinweis = HinweisZeile("ruhig")  # der Hinweis an einem gesperrten Knopf braucht eine Maus
        layout.addWidget(self.sperrhinweis)
        self.sperrhinweis.setzen(f"Veröffentlichen und Holen sind gesperrt: {grund}" if grund and not nur_vorbereiten else "")
        self.schritte = SpaltenReihe(verbinden, hochladen, holen, zeichen=35)
        # Web-Version auf diesem Rechner (Marco 25.12.2026, nur Windows); in der Demoprüfung ist die Ansicht gesperrt.
        self.container = (desktop_container.ContainerBereich(self, nur_vorbereiten)
                          if desktop_container.verfuegbar() and not demo else None)
        if self.container is not None:
            if nur_vorbereiten:
                desktop_container._merken("weg", "rechner")
            desktop_container.verbindung_zum_weg()
        self.rollbereich = RollBereich(self.schritte, self.container_weg, *([self.container] if self.container else []))
        layout.addWidget(self.rollbereich, 1)
        layout.addWidget(self.fuss)
        self.rollbereich.widget().layout().setAlignment(self.container_weg, Qt.AlignLeft)
        self.aktualisieren()

    def titel_setzen(self, pruefung: bool) -> None:
        """Aus dem Startfenster heißt es „vorbereiten“, aber nicht mehr am Prüfungstag und danach (UX-Nachprobe 28.12.2026)."""
        if self._nur_vorbereiten:
            self.kopf.titel_label.setText("Web-Version für die Richter" if pruefung else "Web-Version vorbereiten")
            self.kopf.unterzeile_label.setText(_UNTERZEILE if pruefung else "Einmal zu Hause, dann genügt am Prüfungstag „Starten“")

    @staticmethod
    def _karte(titel: str, erklaerung: str, knopf: QPushButton, *stand: QWidget) -> Karte:
        """Ein Schritt: Erklärung, Stand, unten der Knopf (in allen drei Karten auf gleicher Höhe)."""
        karte = Karte(titel)
        karte.inhalt.addWidget(UmbruchLabel(erklaerung, name="leise"))
        for widget in stand:
            karte.inhalt.addWidget(widget)
        karte.inhalt.addStretch(1)
        karte.inhalt.addSpacing(4)
        karte.inhalt.addWidget(knopf, 0, Qt.AlignLeft)
        return karte

    def weg_waehlen(self, weg: str) -> None:
        """„rechner“ oder „server“; die Wahl gilt, bis der Nutzer sie ändert. Jeder Weg behält seine eigene Verbindung."""
        desktop_container._merken("weg", weg)
        desktop_container.verbindung_zum_weg()
        desktop_container.steuerung().verbindung_nachziehen()
        self.aktualisieren()
        self.rollbereich.verticalScrollBar().setValue(0)
        (self.container.haupt_btn if weg == "rechner" else self.web_verbindung_btn).setFocus()

    def filter_setzen(self, auswahl: str) -> None:
        """Aus dem Überblick oder dem Startfenster (HauptFenster._zum_ziel): zur Web-Version auf diesem Rechner, und dort gleich das tun, was auf
        dem Knopf stand (UX-Test 27.12.2026, T8). Geht es nur darum, einen anderen Termin zu öffnen („termin“, danach „oeffnen“), bleibt der
        gewählte Weg: Vielleicht liegen die Ergebnisse gerade nicht in der eigenen Web-Version (Prüfung 9)."""
        if self.container is not None and auswahl:
            if auswahl not in ("termin", "oeffnen"):
                self.weg_waehlen("rechner")
            self.container.ausfuehren(auswahl)

    def _verbindung_einrichten(self) -> None:
        davor = desktop_web.einstellungen_lesen()
        self._ausfuehren(desktop_web.verbindung_einrichten)
        if self.container is not None and desktop_container.ist_eigene_adresse(desktop_web.einstellungen_lesen().adresse):
            desktop_container.verbindung_merken("server", davor)
            self.weg_waehlen("rechner")  # hier von Hand eingetragen: Das ist der andere Weg

    def _ausfuehren(self, ablauf) -> None:
        # In einem zweiten Fenster oder beim Vorbereiten kann inzwischen der andere Weg gewählt sein. Nie still an die andere Seite.
        desktop_container.verbindung_zum_weg()
        if self.container is not None and desktop_container.weg() != "server":
            self.aktualisieren()
            self.status_label.setText("Inzwischen ist „Web-Version auf diesem Rechner“ gewählt. Es wurde nichts übertragen. Bitte hier noch einmal wählen.")
            return
        ablauf(self)
        self.aktualisieren()

    def aktualisieren(self) -> None:
        """Zeigt, ob die Verbindung eingerichtet und der Termin von hier aus veröffentlicht ist. Der dunkle
        Hauptknopf steht am nächsten Schritt; nach dem Veröffentlichen gibt es keinen, auch nicht nach einem
        unbestätigten, denn ein zweites Mal veröffentlichen hieße einen zweiten Termin auf dem Server."""
        einstellungen = desktop_web.einstellungen_lesen()
        eingerichtet = bool(einstellungen.vollstaendig()
                            and web_sync.fingerabdruck_normalisieren(einstellungen.fingerabdruck))
        veroeffentlicht = not self._gesperrt and desktop_web.im_web_veroeffentlicht(self.aktueller_pfad)
        self.verbindung_schild.setzen(*(("eingerichtet", "fertig") if eingerichtet else ("nicht eingerichtet",)))
        self.veroeffentlicht_schild.setHidden(not veroeffentlicht)
        self.adresse_label.setHidden(not veroeffentlicht)
        # Unsichtbare Trennstellen: Eine lange Adresse bricht nach einem Punkt um, statt abgeschnitten zu werden.
        eigener = desktop_container.ist_eigene_adresse(einstellungen.adresse)
        self.adresse_label.setText("" if not veroeffentlicht else "Der Termin liegt in der Web-Version auf diesem Rechner." if eigener else
                                   # Eine alte Web-Version hier: „localhost“ führt auf einem Handy ins Leere.
                                   "Der Termin liegt in einer Web-Version, die nur auf diesem Rechner zu erreichen ist, nicht vom Handy."
                                   if desktop_container.nur_hier_erreichbar(einstellungen.adresse) else
                                   "Adresse für die Richter:\n" + einstellungen.adresse.replace(".", ".\u200b"))
        rechner = self.container is not None and (self._nur_vorbereiten or desktop_container.weg() == "rechner")
        self.schritte.setHidden(rechner)
        self.container_weg.setHidden(rechner or self.container is None)
        if self.container is not None:
            self.container.zeigen()  # sonst stünde dort der Stand vom letzten Prüfen, im Überblick aber der von jetzt
            self.container.weg_zeigen(rechner, not self._nur_vorbereiten)
        # „Du brauchst das nicht“ gehört an den Anfang, nicht unter eine Web-Version, die schon benutzt wird (UX-Test 27.12.2026).
        benutzt = veroeffentlicht or rechner and desktop_container.umfeld().eigener
        self.fuss.anleitung_setzen(_FUSS_PAPIER if benutzt else _FUSS_ANFANG)
        self.fuss.setHidden(self._nur_vorbereiten and not self.status_label.text())
        als_hauptknopf(self.web_verbindung_btn, not eingerichtet and not rechner)
        als_hauptknopf(self.web_veroeffentlichen_btn,
                       eingerichtet and not veroeffentlicht and not self._gesperrt and not rechner
                       and self.unbestaetigt_auf != einstellungen.adresse)


class VorbereitenDialog(QDialog):
    """Aus dem Startfenster: die Web-Version auf diesem Rechner einrichten und ausprobieren, ohne einen Termin zu öffnen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Web-Version für die Richter")
        self._weg_davor = desktop_container.weg()
        self.ansicht = RichterHandyAnsicht(nur_vorbereiten=True)
        self.gewuenscht = ("", "")  # Termin-Datei und Auswahl, wenn es nur mit geöffnetem Termin weitergeht
        self.ansicht.termin_gewuenscht.connect(self._zum_termin)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.button(QDialogButtonBox.Close).setText("Schließen")
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.ansicht, 1)
        layout.addWidget(knoepfe)
        enter_loest_knopf_aus(self)
        breite = int(860 * self.font().pointSizeF() / GRUNDSCHRIFT_PT)
        _groesse_auf_bildschirm_begrenzen(self, max(860, breite), 640)

    def _zum_termin(self, pfad: str, auswahl: str) -> None:
        self.gewuenscht = (pfad, auswahl)
        self.accept()

    def done(self, ergebnis: int) -> None:
        if self._weg_davor == "server":  # Das Vorbereiten ändert nicht, wohin der geöffnete Termin veröffentlicht wird
            desktop_container._merken("weg", "server")
            desktop_container.verbindung_zum_weg()
        super().done(ergebnis)
        desktop_container.steuerung().geaendert.emit()
