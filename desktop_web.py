"""
Web-Anbindung der Desktop-Oberfläche (Marco 18.11.2026): Termin ins Web veröffentlichen und die dort
erfassten Ergebnisse zurückholen. Die Netzwerkarbeit (HTTPS mit Zertifikat-Pinning) steckt in
web_sync.py, das Passwort liegt im Windows-Tresor (web_tresor.py); dieses Modul enthält Einstellungen,
Dialoge und die beiden Abläufe. Bewusst KEIN `import app` (siehe desktop_programm.py).

Einstellungen (QSettings, Gruppe „web“): Adresse, Benutzername, Fingerabdruck des Serverzertifikats und
je Termin-Datei die Zuordnung zum Termin auf dem Server (schema_name). Nie das Passwort.
"""

from __future__ import annotations

import datetime
import functools
import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import time
from collections import Counter
from contextlib import suppress
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QSettings

import desktop_darstellung
import web_beleg
import web_sync
import web_tresor
from db import (
    Berichtigung,
    Bewertungsstand,
    Holvorschau,
    ImportBericht,
    Loeschung,
    Vormerkung,
    Abweichung,
    WebStand,
    Widerspruch,
    _einzeilig,
    _mit_nummer,
    _name,
    _teilnehmer_kurztext,
    basis_lesen,
    gekuerzt,
    basis_nach_upload,
    basis_unberuehrt,
    basis_vergessen,
    bereiche_ergaenzt,
    bericht_gesehen,
    bewertungsstand,
    DateiGeaendert,
    fehlende_startnummern_vergeben,
    startnummern_planen,
    StartnummernGeaendert,
    holen_vorschau,
    letzter_bericht,
    letzter_bericht_da,
    startnummer_bereiche,
    status_nur_hier,
    eigene_beachten,
    eigene_nicht_beachten,
    eigene_termine,
    eingetragene_werte,
    ergebnisse_je_teilnehmer,
    get_veranstaltung,
    importiere_web_staende,
    AngabenUnzulaessig,
    kopie_zum_hochladen,
    list_teilnehmer,
    nur_im_web,
    bewusst_abweichend,
    nur_noch_unterschiede,
    nicht_in_der_datei,
    unterschiede_zum_web,
    abweichungen_text,
    abweichungen_zum_web,
    veroeffentlichte_termine,
    offene_fragen,
    offener_bericht,
    ohne_vergleich,
    teilnehmer_ohne_startnummer,
    termin_titel,
    teilnehmer_vergleichen,
    upload_vergessen,
    upload_vormerken,
    uploads_lesen,
    neues_im_web,
    web_stand,
)
from db_sicherung import auto_sicherung_erstellen
from desktop_bausteine import HinweisZeile, UmbruchLabel, enter_loest_knopf_aus, trennlinie
from desktop_ungespeichert import VEROEFFENTLICHEN
from desktop_dialoge_basis import RollMeldung, _groesse_auf_bildschirm_begrenzen, _scrollflaeche
from desktop_import_meldungen import _fehlende_startnummern_vergeben_mit_meldung, _loeschen_verlust
from desktop_startnummern import NUMMERN_SPRINGEN, neue_nummern, nummern_zeilen, vergabe_hinweis, vergeben_satz
from desktop_gemeinsam import (
    UmbruchReihe,
    _ausfuehren,
    _db_fehler_anzeigen,
    _ja_nein,
    _wartecursor,
    fehler_protokollieren,
    symbol_setzen,
)


# --- Einstellungen -------------------------------------------------------------------------------

@dataclass
class WebEinstellungen:
    adresse: str = ""
    benutzer: str = ""
    fingerabdruck: str = ""  # SHA-256 des Serverzertifikats, 64 Hexzeichen (klein)

    def vollstaendig(self) -> bool:
        return bool(self.adresse and self.benutzer and self.fingerabdruck)


def _einstellungen() -> QSettings:
    return QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP)


def einstellungen_lesen() -> WebEinstellungen:
    e = _einstellungen()
    return WebEinstellungen(
        adresse=str(e.value("web/adresse", "") or ""),
        benutzer=str(e.value("web/benutzer", "") or ""),
        fingerabdruck=str(e.value("web/fingerabdruck", "") or ""),
    )


def einstellungen_speichern(neu: WebEinstellungen) -> None:
    e = _einstellungen()
    e.setValue("web/adresse", neu.adresse)
    e.setValue("web/benutzer", neu.benutzer)
    e.setValue("web/fingerabdruck", neu.fingerabdruck)


def _neuanfang_schluessel(adresse: str) -> str:
    return "web/neuanfang/" + hashlib.sha256(adresse.encode("utf-8")).hexdigest()[:32]


def zuordnungen_vergessen(adresse: str) -> None:
    """Alle Zuordnungen zu diesem Server gelten nicht mehr: Seine Datenbank ist gelöscht oder ersetzt, „termin_1“ meint dort
    jetzt womöglich einen anderen Termin. Die Schlüssel sind Prüfsummen und lassen sich nicht je Server suchen; ein neuer
    Zusatz macht die alten unauffindbar."""
    e = _einstellungen()
    e.setValue(_neuanfang_schluessel(adresse), int(e.value(_neuanfang_schluessel(adresse), 0) or 0) + 1)


def _server_text(adresse: str) -> str:
    """Steht für den Server, solange seine Datenbank dieselbe ist."""
    return adresse + "\n" + str(_einstellungen().value(_neuanfang_schluessel(adresse), "") or "")


def _zuordnung_schluessel(adresse: str, pfad: str) -> str:
    roh = adresse + "\n" + os.path.normcase(os.path.abspath(pfad)) + str(_einstellungen().value(_neuanfang_schluessel(adresse), "") or "")
    return "web/zuordnung/" + hashlib.sha256(roh.encode("utf-8")).hexdigest()[:32]


def zuordnung_lesen(adresse: str, pfad: str) -> str | None:
    """Der gemerkte Termin auf dem Server (schema_name) zu dieser Termin-Datei und diesem Server."""
    wert = str(_einstellungen().value(_zuordnung_schluessel(adresse, pfad), "") or "")
    return wert or None


def zuordnung_speichern(adresse: str, pfad: str, schema_name: str) -> None:
    _einstellungen().setValue(_zuordnung_schluessel(adresse, pfad), schema_name)


def zuordnung_vergessen(adresse: str, pfad: str) -> None:
    _einstellungen().remove(_zuordnung_schluessel(adresse, pfad))
    _einstellungen().remove(_paar_schluessel(adresse, pfad))


def _paar_schluessel(adresse: str, pfad: str) -> str:
    """Nach „Trotzdem holen“ bestätigtes Paar aus Web-Termin und Datei (`_paar`)."""
    return _zuordnung_schluessel(adresse, pfad).replace("web/zuordnung/", "web/anderer_termin/")


def _ersatz_schluessel(adresse: str, pfad: str) -> str:
    return _zuordnung_schluessel(adresse, pfad).replace("web/zuordnung/", "web/ersatz/")


def ersatz_lesen(adresse: str, pfad: str) -> str | None:
    """Kennung des Hochladens, das den zugeordneten Termin gerade ablöst, siehe `_ersetzen`. Steht hier etwas, ist nicht
    bestätigt, dass der bisherige gelöscht ist (Verbindung weg, Programm beendet). Sie steht absichtlich in den Einstellungen
    und nicht nur in der Termin-Datei: Diese gibt es vielleicht auch auf einem anderen Rechner oder als ältere Sicherung."""
    return str(_einstellungen().value(_ersatz_schluessel(adresse, pfad), "") or "") or None


def ersatz_speichern(adresse: str, pfad: str, upload_kennung: str) -> None:
    _einstellungen().setValue(_ersatz_schluessel(adresse, pfad), upload_kennung)


#: Kennungen aller Termine, die dieser Rechner hochgeladen hat. Der Vermerk in der Termin-Datei (eigene_termine) allein genügt
#: nicht: Er steht auch in einer Kopie auf einem anderen Rechner. Fehlen die Einstellungen, löscht das Programm lieber nichts.
_EIGENE_UPLOADS = "web/eigene_uploads"
#: Web-Termine, die dieser Rechner löschen wollte, je „Kennung@Datei“ (_datei_kennung): Fehlen sie danach im Web, braucht diese Datei
#: keinen Hinweis und eine andere Kopie von ihr einen eigenen.
_SELBST_GELOESCHT = "web/selbst_geloescht"


def _kennungen_lesen(schluessel: str) -> set[str]:
    return set(str(_einstellungen().value(schluessel, "") or "").split())


def _kennung_merken(schluessel: str, kennung: str | None) -> None:
    e = _einstellungen()
    bisher = str(e.value(schluessel, "") or "").split()
    if kennung and kennung not in bisher:
        e.setValue(schluessel, " ".join([*bisher, kennung][-500:]))


def _kennungen_vergessen(schluessel: str, kennungen: set[str]) -> None:
    e = _einstellungen()
    bisher = str(e.value(schluessel, "") or "").split()
    if kennungen & set(bisher):
        e.setValue(schluessel, " ".join(k for k in bisher if k not in kennungen))


def _datei_kennung(pfad: str) -> str:
    return hashlib.sha256(os.path.normcase(os.path.abspath(pfad)).encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _loeschen_merken(kennung: str | None, pfad: str) -> None:
    """Vor dem Löschen: Vielleicht kommt nur die Antwort nicht an."""
    if kennung:
        _kennung_merken(_SELBST_GELOESCHT, f"{kennung}@{_datei_kennung(pfad)}")


def _geloescht_aus(kennung: str) -> set[str]:
    """Aus welchen Dateien heraus (_datei_kennung) dieser Rechner den Web-Termin gelöscht hat; "": nicht vermerkt."""
    return {datei for k, _, datei in (e.partition("@") for e in _kennungen_lesen(_SELBST_GELOESCHT)) if k == kennung}


def eigene_uploads() -> set[str]:
    return _kennungen_lesen(_EIGENE_UPLOADS)


def eigenen_upload_merken(upload_kennung: str) -> None:
    _kennung_merken(_EIGENE_UPLOADS, upload_kennung)


def _ersatz_schema(adresse: str, pfad: str, termine: list[dict]) -> str | None:
    """Der Web-Termin, den dieser Rechner beim Ersetzen nachweislich selbst angelegt hat."""
    kennung = ersatz_lesen(adresse, pfad)
    return next((t["schema_name"] for t in termine if kennung and t.get("upload_kennung") == kennung), None)


def ersatz_vergessen(adresse: str, pfad: str) -> None:
    _einstellungen().remove(_ersatz_schluessel(adresse, pfad))


def im_web_veroeffentlicht(pfad: str | None) -> bool:
    """Ob diese Termin-Datei von diesem Rechner aus auf dem eingestellten Server steht (gemerkte Zuordnung, ohne
    Netzzugriff). Von einem anderen Rechner aus veröffentlicht oder die Datei seitdem verschoben: False."""
    adresse = einstellungen_lesen().adresse
    return bool(pfad and adresse and zuordnung_lesen(adresse, pfad))


# --- Arbeit im Hintergrund -----------------------------------------------------------------------

class _Abgebrochen(Exception):
    """Der Nutzer hat das Warten abgebrochen."""


class _Bote(QObject):
    fertig = Signal(object, object)


class _WarteDialog(QDialog):
    """Wartefenster; ohne `abbrechbar` lässt es sich weder per Esc noch per Fenster-X schließen."""

    abbrechbar = True

    def reject(self) -> None:
        if self.abbrechbar:
            super().reject()


def im_hintergrund(parent, text: str, aufgabe, abbrechbar: bool = True):
    """Führt `aufgabe()` in einem Hintergrund-Thread aus, damit das Fenster nicht einfriert (Muster
    wie VersionDialog._updates_pruefen), und zeigt solange ein Wartefenster mit „Abbrechen“. Liefert
    (Ergebnis, None) oder (None, Ausnahme); bei Abbruch (None, _Abgebrochen). Die Aufgabe darf keine
    Qt-Objekte anfassen. Eine nach dem Abbruch eintreffende Antwort wird verworfen. Ist die Aufgabe
    nicht abbrechbar (Hochladen: der Server legt den Termin sonst womöglich trotzdem an), gibt es
    keinen Abbrechen-Knopf."""
    dialog = _WarteDialog(parent)
    dialog.abbrechbar = abbrechbar
    dialog.setWindowTitle("Bitte warten")
    dialog.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
    beschriftung = QLabel(text)
    beschriftung.setWordWrap(True)
    beschriftung.setTextFormat(Qt.PlainText)
    layout = QVBoxLayout(dialog)
    layout.addWidget(beschriftung)
    if abbrechbar:
        abbrechen = QPushButton("Abbrechen")
        abbrechen.clicked.connect(dialog.reject)
        zeile = QHBoxLayout()
        zeile.addStretch()
        zeile.addWidget(abbrechen)
        layout.addLayout(zeile)
        enter_loest_knopf_aus(dialog)  # ein noch gehaltenes Enter bricht nicht gleich wieder ab
    dialog.setMinimumWidth(360)

    zustand: dict = {}
    bote = _Bote(dialog)

    def angekommen(ergebnis, fehler) -> None:
        zustand["antwort"] = (ergebnis, fehler)
        dialog.accept()

    bote.fertig.connect(angekommen)

    def arbeiten() -> None:
        try:
            ergebnis, fehler = aufgabe(), None
        except BaseException as exc:  # noqa: BLE001 - jede Antwort soll im Fenster ankommen
            ergebnis, fehler = None, exc
        try:
            bote.fertig.emit(ergebnis, fehler)
        except RuntimeError:  # Fenster inzwischen geschlossen
            pass

    threading.Thread(target=arbeiten, daemon=True).start()
    _ausfuehren(dialog)
    return zustand.get("antwort", (None, _Abgebrochen()))


# --- Meldungen -----------------------------------------------------------------------------------

def _zuruecksetzen_hinweis(adresse: str) -> str:
    """Wohin mit einem vergessenen Passwort (UX-Test Container 25.12.2026, G9)? Leer bei einem eigenen Server: Dort kann das
    Programm nichts zurücksetzen."""
    if not desktop_container.ist_eigene_adresse(adresse):
        return ""
    return ("Weißt du es nicht mehr? In der Ansicht „Richter am Handy“ gibst du dem Konto unter „Mehr“ → "
            "„Administrator-Passwort zurücksetzen…“ ein neues.")


def _fehler_melden(parent, fehler: BaseException, titel: str = "Web-Verbindung", zusatz: str = "") -> None:
    """Zeigt einen Fehler der Web-Verbindung. Der Text enthält nie Passwort oder Token."""
    if isinstance(fehler, web_sync.ZertifikatFehler):
        QMessageBox.critical(parent, "Zertifikat stimmt nicht", fehler.meldung)
    elif isinstance(fehler, web_sync.WebFehler):
        QMessageBox.warning(parent, titel, fehler.meldung + (f"\n\n{zusatz}" if zusatz else ""))
    else:
        fehler_protokollieren(fehler)
        QMessageBox.warning(
            parent, titel,
            f"Programmfehler ({type(fehler).__name__}). Bitte unter „Einstellungen“ → "
            "„Version, Lizenzen und Diagnose…“ → „Diagnose kopieren“ melden.")


# --- Dialoge -------------------------------------------------------------------------------------

def _merken_text() -> str:
    """Beschriftung des Hakens „Passwort merken“ (siehe _behalten_hinweis)."""
    if web_tresor.verfuegbar():
        return "Passwort merken (im Windows-Tresor)"
    return "Passwort merken (auf diesem Rechner nicht möglich)"


def _behalten_hinweis(merken_check: QCheckBox) -> QLabel:
    """Sichtbare Erklärung unter dem Haken „Passwort merken“. UX-Test Web 19.11.2026 (E6): Ohne Windows-
    Tresor war der Haken nur ausgegraut, die Erklärung stand bloß im Tooltip. Sicherheitsprüfung U8: auch
    bei bewusst abgewähltem Haken steht da, dass das Programm das Passwort bis zum Beenden behält (E4) -
    sichtbar, solange der Haken nicht gesetzt ist."""
    if web_tresor.verfuegbar():
        text = ("Ohne Haken behält das Programm das Passwort nur bis zum Beenden (oder bis zum Wechsel des "
                "Termins) und fragt danach wieder.")
    else:
        text = ("Auf diesem Rechner gibt es keinen Windows-Tresor. Das Programm behält das Passwort deshalb nur "
                "bis zum Beenden (oder bis zum Wechsel des Termins) und fragt danach wieder.")
    hinweis = UmbruchLabel(text, name="leise")
    if merken_check.isChecked():  # kein setVisible(True): ohne Elternteil wäre das ein eigenes Fenster
        hinweis.hide()
    merken_check.toggled.connect(lambda gesetzt: hinweis.setVisible(not gesetzt))
    return hinweis


class _PasswortDialog(QDialog):
    """Fragt das Passwort ab, wenn keines im Tresor liegt (oder es nicht mehr stimmt)."""

    def __init__(self, parent, benutzer: str, adresse: str, hinweis: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Passwort für die Web-Version")
        text = f"Passwort für „{benutzer}“ auf {adresse}:"
        if hinweis:
            text = hinweis + "\n\n" + text
        beschriftung = UmbruchLabel(text)
        self.passwort_feld = QLineEdit()
        self.passwort_feld.setAccessibleName("Passwort")
        self.passwort_feld.setEchoMode(QLineEdit.Password)
        self.merken_check = QCheckBox(_merken_text())
        self.merken_check.setChecked(web_tresor.verfuegbar())
        self.merken_check.setEnabled(web_tresor.verfuegbar())
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(self._pruefen)
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(beschriftung)
        layout.addWidget(self.passwort_feld)
        layout.addWidget(self.merken_check)
        self.behalten_hinweis = _behalten_hinweis(self.merken_check)
        layout.addWidget(self.behalten_hinweis)
        layout.addWidget(knoepfe)
        enter_loest_knopf_aus(self)
        self.setMinimumWidth(380)

    def showEvent(self, event) -> None:  # type: ignore[override]
        """Qt bemisst die Höhe umbrechender Zeilen vorab für eine geschätzte Breite; bei großer
        Schrift war der Hinweis unter dem Haken dann unten abgeschnitten (CI unter Linux,
        21.11.2026). Nach dem Anzeigen kennt der Dialog seine Breite: Höhe dafür nachziehen."""
        super().showEvent(event)
        hoehe = self.layout().totalHeightForWidth(self.width())
        if hoehe > self.height():
            self.resize(self.width(), hoehe)

    def _pruefen(self) -> None:
        if not self.passwort_feld.text():
            QMessageBox.warning(self, "Passwort fehlt", "Bitte das Passwort eingeben.")
            return
        self.accept()


def _fingerabdruck_text(hexwert: str) -> str:
    return web_sync.fingerabdruck_anzeige(hexwert)


# Woher das Passwort für „Verbindung testen“ kam (WebVerbindungsDialog._passwort_fuer_test).
_QUELLE_EINGABE, _QUELLE_TRESOR, _QUELLE_SPEICHER = "eingabe", "tresor", "speicher"


class WebVerbindungsDialog(QDialog):
    """„Web-Verbindung…“: Adresse, Benutzername, Passwort und Fingerabdruck des Serverzertifikats. Der
    Server nutzt ein selbstsigniertes Zertifikat: beim ersten Verbinden wird sein Fingerabdruck angezeigt
    und muss bestätigt werden (Trust on first use); danach vergleicht das Programm bei jeder Verbindung,
    bevor es etwas sendet."""

    def __init__(self, parent=None, einstellungen: WebEinstellungen | None = None):
        super().__init__(parent)
        self.setWindowTitle("Web-Verbindung")
        e = einstellungen or einstellungen_lesen()
        self._alte_adresse = e.adresse
        self.gespeichert: WebEinstellungen | None = None  # was „Übernehmen“ gespeichert hat
        self._fingerabdruck: str | None = e.fingerabdruck or None
        self._fp_adresse: str | None = e.adresse or None

        einleitung = UmbruchLabel(
            "Zugang zum SHS-Web-Server, auf dem Termine veröffentlicht und Ergebnisse erfasst werden. "
            "Es sind nur verschlüsselte Verbindungen (https://) erlaubt, und es kann sich nur ein "
            "Administrator-Konto anmelden.", name="leise")

        self.adresse_feld = QLineEdit(e.adresse)
        self.adresse_feld.setPlaceholderText("https://shs.example.org")
        self.benutzer_feld = QLineEdit(e.benutzer)
        self.passwort_feld = QLineEdit()
        self.passwort_feld.setEchoMode(QLineEdit.Password)
        self._passwort_bekannt = False  # siehe _passwort_stand_aktualisieren
        self._tresor_stand: dict[str, bool] = {}  # siehe _im_tresor
        self.merken_check = QCheckBox(_merken_text())
        self.merken_check.setChecked(web_tresor.verfuegbar())
        self.merken_check.setEnabled(web_tresor.verfuegbar())
        # UX-Test Web 19.11.2026 (Heinz F5): Hinweis direkt im Dialog statt eines weiteren Meldungsfensters.
        self.passwort_hinweis = UmbruchLabel(
            "Ohne Passwort hier fragt das Programm beim ersten Veröffentlichen oder Zurückholen danach.", name="leise")
        self.passwort_feld.textChanged.connect(self._passwort_hinweis_anzeigen)

        self.fingerabdruck_label = QLabel()
        self.fingerabdruck_label.setTextFormat(Qt.PlainText)
        self.fingerabdruck_label.setWordWrap(True)
        self.fingerabdruck_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        # Groß genug zum Vergleichen: Die Systemschrift allein ist unter Windows eine winzige Bildschirmschrift.
        schrift = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        schrift.setFamilies(["Consolas", schrift.family()])
        schrift.setPointSizeF(QApplication.font().pointSizeF())
        self.fingerabdruck_label.setFont(schrift)
        self.fingerabdruck_btn = QPushButton("Fingerabdruck vom Server holen…")
        self.fingerabdruck_btn.clicked.connect(self._fingerabdruck_holen)
        self.test_btn = QPushButton("Verbindung testen")
        self.test_btn.clicked.connect(self._testen)
        self.vergessen_btn = QPushButton("Gemerktes Passwort löschen…")
        self.vergessen_btn.clicked.connect(self._vergessen)
        self.status_label = UmbruchLabel()

        formular = QFormLayout()
        formular.setRowWrapPolicy(QFormLayout.WrapLongRows)
        formular.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        formular.addRow("Adresse:", self.adresse_feld)
        formular.addRow("Benutzername:", self.benutzer_feld)
        formular.addRow("Passwort:", self.passwort_feld)
        formular.addRow("", self.passwort_hinweis)
        formular.addRow("", self.merken_check)
        self.behalten_hinweis = _behalten_hinweis(self.merken_check)
        formular.addRow("", self.behalten_hinweis)
        formular.addRow("", UmbruchReihe(self.vergessen_btn))

        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(self._uebernehmen)
        knoepfe.rejected.connect(self.reject)

        # Wie die übrigen Formular-Dialoge (desktop_dialoge_basis): Inhalt in einer Scrollfläche, die
        # Startgröße richtet sich nach dem Platzbedarf des Inhalts (auch bei großer Schrift) und wird
        # nur durch den Bildschirm begrenzt - keine feste Pixelbreite.
        inhalt = QWidget()
        inhalt_layout = QVBoxLayout(inhalt)
        inhalt_layout.setSpacing(8)
        inhalt_layout.addWidget(einleitung)
        inhalt_layout.addLayout(formular)
        inhalt_layout.addWidget(trennlinie())
        inhalt_layout.addWidget(UmbruchLabel("Fingerabdruck des Serverzertifikats (SHA-256):"))
        inhalt_layout.addWidget(self.fingerabdruck_label)
        inhalt_layout.addWidget(UmbruchReihe(self.fingerabdruck_btn, self.test_btn))
        inhalt_layout.addStretch()
        self._inhalt = inhalt
        self._scroll = _scrollflaeche(inhalt)
        layout = QVBoxLayout(self)
        layout.addWidget(self._scroll, 1)
        layout.addWidget(self.status_label)  # das Ergebnis des Tests ist auch ohne Rollen zu sehen
        layout.addWidget(knoepfe)
        enter_loest_knopf_aus(self)
        self._fingerabdruck_anzeigen()  # vor dem Messen: der Fingerabdruck braucht vier Zeilen
        inhalt.ensurePolished()
        meldung = 2 * self.status_label.fontMetrics().height()  # Platz für das Ergebnis unter dem Formular
        _groesse_auf_bildschirm_begrenzen(
            self, 520, inhalt.sizeHint().height() + 110 + meldung, inhalt=inhalt, hoehe_nach_inhalt=True)
        self._passwort_stand_aktualisieren()
        self.adresse_feld.textChanged.connect(self._adresse_geaendert)
        # Die Adresse erst nach abgeschlossener Eingabe neu bewerten (liest den Tresor), den Benutzer
        # sofort (nur Arbeitsspeicher, der Tresor-Stand je Adresse ist zwischengespeichert).
        self.adresse_feld.editingFinished.connect(self._passwort_stand_aktualisieren)
        self.benutzer_feld.textChanged.connect(self._passwort_stand_aktualisieren)

    # -- Hilfen
    def _im_tresor(self, adresse: str) -> bool:
        """Liegt für die Adresse ein Passwort im Tresor? Je Adresse nur einmal gelesen (Sicherheitsprüfung
        U8: keine Klartextkopie bei jedem Tastendruck); das gelesene Passwort wird sofort verworfen."""
        if not web_tresor.verfuegbar():
            return False
        if adresse not in self._tresor_stand:
            self._tresor_stand[adresse] = web_tresor.passwort_lesen(adresse) is not None
        return self._tresor_stand[adresse]

    def _passwort_hinweis_anzeigen(self, _text: str = "") -> None:
        self.passwort_hinweis.setVisible(not self.passwort_feld.text() and not self._passwort_bekannt)

    def _passwort_stand_aktualisieren(self, _text: str = "") -> None:
        """Platzhalter und Hinweis nach dem, was für die GERADE eingetragene Verbindung bekannt ist
        (Tresor oder Arbeitsspeicher); ändern sich Adresse, Benutzer oder Fingerabdruck im Dialog,
        gilt ein gemerktes Passwort nicht mehr (siehe _uebernehmen)."""
        adresse = self._adresse_normal()
        gespeichert = bool(adresse) and self._im_tresor(adresse)
        im_speicher = bool(adresse) and _passwort_aus_speicher(self._eingegebene_verbindung(adresse)) is not None
        if gespeichert:
            self.passwort_feld.setPlaceholderText("gespeichert – leer lassen, um es zu behalten")
        elif im_speicher:
            self.passwort_feld.setPlaceholderText("bis zum Beenden gemerkt – leer lassen, um es zu behalten")
        else:
            self.passwort_feld.setPlaceholderText("")
        self._passwort_bekannt = gespeichert or im_speicher
        self._passwort_hinweis_anzeigen()

    def _fingerabdruck_anzeigen(self) -> None:
        if self._fingerabdruck:
            self.fingerabdruck_label.setText(_fingerabdruck_text(self._fingerabdruck))
        else:
            self.fingerabdruck_label.setText("Noch nicht bestätigt – bitte „Fingerabdruck vom Server holen…“.")

    def _adresse_normal(self, melden: bool = False) -> str | None:
        try:
            return web_sync.adresse_pruefen(self.adresse_feld.text())
        except web_sync.AdressFehler as fehler:
            if melden:
                QMessageBox.warning(self, "Adresse", fehler.meldung)
            return None

    def _adresse_geaendert(self, _text: str) -> None:
        """Ein bestätigter Fingerabdruck gilt nur für die Adresse, für die er geholt wurde."""
        if self._fingerabdruck and self._adresse_normal() != self._fp_adresse:
            self._fingerabdruck = None
            self._fingerabdruck_anzeigen()
            self.status_label.setText("Die Adresse wurde geändert: der Fingerabdruck muss neu geholt und bestätigt werden.")
        # Platzhalter/Hinweis erst nach abgeschlossener Eingabe (editingFinished), siehe __init__.

    def _eingegebene_verbindung(self, adresse: str) -> WebEinstellungen:
        """Die gerade im Dialog eingetragene Verbindung (Adresse wie angegeben, Benutzer, bestätigter
        Fingerabdruck) - Schlüssel für das Passwort im Arbeitsspeicher."""
        return WebEinstellungen(adresse, self.benutzer_feld.text().strip(), self._fingerabdruck or "")

    def _passwort_fuer_test(self, adresse: str) -> tuple[str | None, str]:
        """(Passwort, Quelle) mit Quelle _QUELLE_EINGABE, _QUELLE_TRESOR oder _QUELLE_SPEICHER - damit ein
        abgelehntes Passwort genau dort verworfen wird, woher es kam (Sicherheitsprüfung U8)."""
        eingabe = self.passwort_feld.text()
        if eingabe:
            return eingabe, _QUELLE_EINGABE
        gespeichert = web_tresor.passwort_lesen(adresse) if web_tresor.verfuegbar() else None
        if gespeichert is not None:
            return gespeichert, _QUELLE_TRESOR
        return _passwort_aus_speicher(self._eingegebene_verbindung(adresse)), _QUELLE_SPEICHER

    # -- Aktionen
    def _fingerabdruck_holen(self) -> None:
        """Holt den Fingerabdruck vom Server, lässt ihn bestätigen (mit Warnung, wenn er abweicht) und
        verwirft dann ein Tresor-Passwort, das zu einem anderen Fingerabdruck gehört."""
        adresse = self._adresse_normal(melden=True)
        if adresse is None:
            return
        ergebnis, fehler = im_hintergrund(
            self, "Verbindung zum Server wird aufgebaut (es werden keine Daten gesendet)…",
            lambda: web_sync.hole_fingerabdruck(adresse))
        if isinstance(fehler, _Abgebrochen):
            return
        if fehler is not None:
            _fehler_melden(self, fehler)
            return
        hexwert = ergebnis
        bisher = self._bisherige_fingerabdruecke(adresse)
        anders = bool(bisher) and web_sync.fingerabdruck_normalisieren(hexwert) not in bisher
        # Sicherheitskorrektur S-U14 (Details nach dem Release).
        tresor_rest = not bisher and self._im_tresor(adresse)
        if anders:
            text = (
                "ACHTUNG: Der Server meldet einen ANDEREN Fingerabdruck als bisher gespeichert. Das "
                "passiert, wenn sein Zertifikat erneuert wurde - oder wenn jemand die Verbindung "
                "abhört. Bitte beim Betreiber des Servers nachfragen, ob der neue Fingerabdruck stimmt.\n\n"
                f"Neu:\n{_fingerabdruck_text(hexwert)}\n\nBisher:\n"
                + "\n".join(_fingerabdruck_text(fp) for fp in sorted(bisher))
                + "\n\nDen neuen Fingerabdruck übernehmen?")
        else:
            text = (
                f"Der Server {adresse} hat dieses Zertifikat:\n\n{_fingerabdruck_text(hexwert)}\n\n"
                "Vergleiche den Fingerabdruck mit dem, den dir der Betreiber des Servers nennt. Nur wenn "
                "beide übereinstimmen, dem Server vertrauen.\n\nDiesem Server vertrauen?")
        if not _ja_nein(self, "Fingerabdruck bestätigen", text):
            return
        war_im_tresor = False
        if anders or tresor_rest:
            war_im_tresor = self._im_tresor(adresse)
            if not self._tresor_passwort_verwerfen(adresse):
                return
        self._fingerabdruck = hexwert
        self._fp_adresse = adresse
        self._fingerabdruck_anzeigen()
        self._passwort_stand_aktualisieren()
        self.status_label.setText(
            "Fingerabdruck bestätigt. Das gespeicherte Passwort gehörte zum bisherigen Fingerabdruck und wurde "
            "entfernt - bitte neu eingeben. Mit „OK“ speichern." if war_im_tresor
            else "Fingerabdruck bestätigt. Mit „OK“ speichern.")

    def _tresor_passwort_verwerfen(self, adresse: str) -> bool:
        """Teil der Sicherheitskorrektur S-U14 (Details nach dem Release). False (mit Meldung), wenn das
        Entfernen aus dem Tresor scheitert."""
        if not web_tresor.verfuegbar():
            return True
        if not web_tresor.passwort_loeschen(adresse):
            QMessageBox.warning(
                self, "Passwort nicht entfernt",
                "Das gespeicherte Passwort dieses Servers ließ sich nicht aus dem Windows-Tresor entfernen. "
                "Der neue Fingerabdruck wurde deshalb nicht übernommen. Bitte zuerst „Gemerktes "
                "Passwort löschen…“ versuchen.")
            return False
        self._tresor_stand[adresse] = False
        return True

    def _bisherige_fingerabdruecke(self, adresse: str) -> set[str]:
        """Für diese Adresse bisher bestätigte Fingerabdrücke (gespeichert und im Dialog), normalisiert."""
        kandidaten = []
        gespeichert = einstellungen_lesen()
        if gespeichert.adresse == adresse:
            kandidaten.append(gespeichert.fingerabdruck)
        if self._fp_adresse == adresse and self._fingerabdruck:
            kandidaten.append(self._fingerabdruck)
        return {fp for fp in map(web_sync.fingerabdruck_normalisieren, kandidaten) if fp}

    def _testen(self) -> None:
        adresse = self._adresse_normal(melden=True)
        if adresse is None:
            return
        if not self._fingerabdruck or self._fp_adresse != adresse:
            QMessageBox.warning(self, "Fingerabdruck fehlt", "Bitte zuerst den Fingerabdruck holen und bestätigen.")
            return
        benutzer = self.benutzer_feld.text().strip()
        passwort, quelle = self._passwort_fuer_test(adresse)
        if not benutzer or not passwort:
            QMessageBox.warning(self, "Zugangsdaten fehlen", "Bitte Benutzername und Passwort eingeben.")
            return
        fingerabdruck = self._fingerabdruck
        angemeldet = []

        def pruefen():
            client = web_sync.WebClient(adresse, fingerabdruck)
            client.anmelden(benutzer, passwort)
            angemeldet.append(True)
            return len(client.termine())

        anzahl, fehler = im_hintergrund(self, "Verbindung wird getestet…", pruefen)
        if isinstance(fehler, _Abgebrochen):
            return
        if fehler is not None:
            self.status_label.setText("Verbindungstest fehlgeschlagen.")
            zusatz = ""
            # Nur ein 401 der ANMELDUNG heißt „Passwort falsch“ (wie in mit_web_anmeldung). Ein abgelehntes
            # gemerktes Passwort wird dort verworfen, woher es kam (E4, Sicherheitsprüfung U8).
            if isinstance(fehler, web_sync.AnmeldeFehler) and fehler.status == 401 and not angemeldet:
                if quelle == _QUELLE_SPEICHER:
                    passwort_vergessen()
                elif quelle == _QUELLE_TRESOR:
                    web_tresor.passwort_loeschen(adresse)
                    self._tresor_stand.pop(adresse, None)
                self._passwort_stand_aktualisieren()
                zusatz = _zuruecksetzen_hinweis(adresse)
            _fehler_melden(self, fehler, zusatz=zusatz)
            return
        self.status_label.setText(f"Verbindung in Ordnung. Auf dem Server liegen {anzahl} Termin(e).")

    def _vergessen(self) -> None:
        """„Gemerktes Passwort löschen…“. Fragt vorher: Der alte Name „… vergessen“ klang nach Hilfe bei einem vergessenen
        Passwort und löschte das letzte bekannte (UX-Test Container 25.12.2026, G8)."""
        adresse = self._adresse_normal() or self._alte_adresse
        im_speicher = passwort_im_speicher()
        gemerkt = im_speicher or bool(adresse and self._im_tresor(adresse))
        if gemerkt:
            hinweis = _zuruecksetzen_hinweis(adresse)
            if not _ja_nein(self, "Gemerktes Passwort löschen",
                            "Das Programm löscht nur das Passwort, das es sich auf diesem Rechner gemerkt hat. Das Konto in der "
                            "Web-Version und sein Passwort bleiben, wie sie sind. Beim nächsten Veröffentlichen oder Holen fragt "
                            "das Programm wieder danach, du brauchst es also noch.\n\n"
                            + (f"{hinweis}\n\n" if hinweis else "") + "Gemerktes Passwort löschen?"):
                return
        passwort_vergessen()  # E4: auch das im Arbeitsspeicher gehaltene Passwort
        self._tresor_stand.clear()
        self._passwort_bekannt = False
        self.passwort_feld.clear()
        self.passwort_feld.setPlaceholderText("")
        self._passwort_hinweis_anzeigen()
        if not adresse or not web_tresor.verfuegbar():
            self.status_label.setText("Das gemerkte Passwort ist gelöscht." if im_speicher else "Es ist kein Passwort gemerkt.")
            return
        if not web_tresor.passwort_loeschen(adresse):
            # QS U19: ehrlich melden statt „entfernt“ (sonst Kreislauf mit dem Hinweis aus _fingerabdruck_holen).
            self.status_label.setText(
                "Das gespeicherte Passwort ließ sich nicht aus dem Windows-Tresor entfernen. Bitte in der "
                "Windows-Anmeldeinformationsverwaltung (Windows-Anmeldeinformationen) den Eintrag dieses "
                "Servers löschen.")
            return
        self.status_label.setText("Das gemerkte Passwort ist gelöscht." if gemerkt else "Es ist kein Passwort gemerkt.")

    def _uebernehmen(self) -> None:
        adresse = self._adresse_normal(melden=True)
        if adresse is None:
            return
        benutzer = self.benutzer_feld.text().strip()
        if not benutzer:
            QMessageBox.warning(self, "Benutzername fehlt", "Bitte den Benutzernamen eingeben.")
            return
        if not self._fingerabdruck or self._fp_adresse != adresse:
            QMessageBox.warning(
                self, "Fingerabdruck fehlt",
                "Bitte zuerst „Fingerabdruck vom Server holen…“ und bestätigen - ohne ihn kann das "
                "Programm nicht prüfen, ob es mit dem richtigen Server spricht.")
            return
        if self._alte_adresse and self._alte_adresse != adresse and web_tresor.verfuegbar():
            web_tresor.passwort_loeschen(self._alte_adresse)  # nicht beim alten Server liegen lassen
        neu = WebEinstellungen(adresse, benutzer, self._fingerabdruck)
        alt_passwort = _passwort_aus_speicher(neu)  # None, wenn sich die Verbindung geändert hat
        einstellungen_speichern(neu)
        self.gespeichert = neu
        passwort = self.passwort_feld.text()
        im_tresor = False
        if web_tresor.verfuegbar():
            if not self.merken_check.isChecked():
                web_tresor.passwort_loeschen(adresse)
            elif passwort:
                im_tresor = web_tresor.passwort_speichern(adresse, benutzer, passwort)
                if not im_tresor:
                    QMessageBox.information(
                        self, "Passwort nicht gespeichert",
                        "Das Passwort ließ sich nicht im Windows-Tresor speichern. Das Programm behält es "
                        "bis zum Beenden und fragt danach wieder.")
        # E4: ein hier eingetipptes Passwort gilt bis zum Programmende (nur im Arbeitsspeicher), außer es
        # liegt jetzt im Tresor (keine zweite Kopie, Sicherheitsprüfung U8); bei geänderten
        # Verbindungsdaten wird ein früher gemerktes verworfen.
        _passwort_merken(neu, "" if im_tresor else (passwort or alt_passwort or ""))
        self.accept()


# --- Zugang für die Abläufe ----------------------------------------------------------------------

class _Sitzung:
    """Ein Ablauf mit mehreren Schritten: Die Verbindung steht am Anfang fest und gilt für alle, ebenso das Passwort, damit das
    Programm nicht zweimal danach fragt. Beides gehört zusammen und gilt nur für diese Verbindung."""

    def __init__(self, verbindung: WebEinstellungen):
        self.verbindung = replace(verbindung)
        self.passwort: str | None = None
        self.aus_tresor = False  # liegt das Passwort im Windows-Tresor (siehe mit_web_anmeldung)
        self.geschehen = "Es wurde nichts übertragen."  # für die Meldung, falls der Ablauf mittendrin endet


# --- Passwort im Arbeitsspeicher (UX-Test Web 19.11.2026, E4, Marco) -----------------------------
#
# Ohne „Passwort merken“ (oder ohne Windows-Tresor) fragte das Programm bei JEDEM Veröffentlichen und
# Zurückholen erneut nach dem Passwort, auch wenn es eben im Dialog „Web-Verbindung“ stand. Jetzt hält
# es das Passwort bis zum Programmende im Arbeitsspeicher - nie auf der Platte, nie in Einstellungen,
# Protokollen oder Meldungen. Es gilt nur für genau die Verbindung (Adresse, Benutzer, Fingerabdruck),
# mit der es eingegeben wurde, und wird verworfen bei: Terminwechsel (passwort_vergessen() aus
# app._termin_setzen), geänderten Verbindungsdaten, „Gemerktes Passwort löschen…“ und wenn der
# Server die Anmeldung ablehnt (401). Zugriff nur über die Funktionen unten (lesen, merken, vergessen,
# passwort_im_speicher); nur der GUI-Thread benutzt sie.

_passwort_speicher: tuple[tuple[str, str, str], str] | None = None


def _verbindungs_schluessel(e: WebEinstellungen) -> tuple[str, str, str]:
    return (e.adresse, e.benutzer, web_sync.fingerabdruck_normalisieren(e.fingerabdruck) or "")


def _passwort_aus_speicher(e: WebEinstellungen) -> str | None:
    if _passwort_speicher is None or _passwort_speicher[0] != _verbindungs_schluessel(e):
        return None
    return _passwort_speicher[1]


def _passwort_merken(e: WebEinstellungen, passwort: str) -> None:
    global _passwort_speicher
    _passwort_speicher = (_verbindungs_schluessel(e), passwort) if passwort else None


def passwort_vergessen() -> None:
    """Verwirft das im Arbeitsspeicher gehaltene Passwort (z. B. beim Terminwechsel)."""
    global _passwort_speicher
    _passwort_speicher = None


def passwort_im_speicher() -> bool:
    """Hält das Programm gerade ein Passwort im Arbeitsspeicher (für irgendeine Verbindung)?"""
    return _passwort_speicher is not None


def verbindung_einrichten(parent) -> WebEinstellungen | None:
    """Öffnet „Web-Verbindung…“; liefert die dort gespeicherten Einstellungen oder None bei Abbruch."""
    dialog = WebVerbindungsDialog(parent)
    return dialog.gespeichert if _ausfuehren(dialog) == QDialog.Accepted else None


def einstellungen_sicherstellen(parent, e: WebEinstellungen | None = None) -> WebEinstellungen | None:
    """`e`: die schon gelesene Verbindung; ohne Angabe gilt die eingestellte."""
    e = einstellungen_lesen() if e is None else e
    if e.vollstaendig() and web_sync.fingerabdruck_normalisieren(e.fingerabdruck):
        return e
    QMessageBox.information(
        parent, "Web-Verbindung einrichten",
        "Für die Web-Version fehlen noch Adresse, Benutzername und der bestätigte Fingerabdruck des "
        "Servers. Sie werden jetzt abgefragt.")
    e = verbindung_einrichten(parent)
    return e if e is not None and e.vollstaendig() else None


def _verbindung_text(e: WebEinstellungen) -> str:
    if not e.adresse:
        return "keine Verbindung"
    wo = "die Web-Version auf diesem Rechner" if desktop_container.ist_eigene_adresse(e.adresse) else e.adresse
    return f"{wo}, Konto „{e.benutzer or '?'}“"


def _verbindung_unveraendert(parent, begonnen: WebEinstellungen, geschehen: str) -> bool:
    """Ist noch die Verbindung eingestellt, mit der dieser Ablauf begonnen hat? Sonst erfährt der Nutzer, was schon geschehen ist,
    und der Ablauf endet: Weder an die alte noch an die neue Seite soll das Programm dann noch etwas schicken."""
    jetzt = einstellungen_lesen()
    if _verbindungs_schluessel(jetzt) == _verbindungs_schluessel(begonnen):
        return True
    davor, danach = _verbindung_text(begonnen), _verbindung_text(jetzt)
    QMessageBox.warning(
        parent, "Web-Verbindung geändert",
        "Inzwischen ist eine andere Web-Verbindung eingestellt, zum Beispiel in einem zweiten Fenster des Programms. "
        f"Deshalb hat das Programm hier aufgehört. {geschehen}\n\n"
        + (f"Begonnen mit: {davor}\nJetzt eingestellt: {danach}" if davor != danach else
           f"Verbindung: {danach}. Der Fingerabdruck ist ein anderer.")
        + "\n\nPrüf in der Ansicht „Richter am Handy“, welche Verbindung gelten soll, und beginn dann noch einmal.")
    return False


def _sitzung_beginnen(tab, begonnen: WebEinstellungen) -> _Sitzung | None:
    """`begonnen`: die Verbindung beim Klick auf den Knopf, sie gilt für den ganzen Ablauf. Fehlt sie noch, fragt das Programm sie jetzt
    ab."""
    if not _verbindung_unveraendert(tab, begonnen, "Es wurde nichts übertragen."):
        return None
    e = einstellungen_sicherstellen(tab, begonnen)
    return _Sitzung(e) if e is not None else None


def mit_web_anmeldung(parent, aufgabe, wartetext: str, sitzung: _Sitzung | None = None,
                      abbrechbar: bool = True):
    """Meldet sich am Server an und führt `aufgabe(client)` im Hintergrund aus. Liefert (True, Ergebnis)
    oder (False, None) nach Abbruch bzw. gemeldetem Fehler (die Meldung ist dann schon gezeigt).
    Das Passwort kommt aus dem Windows-Tresor, sonst aus dem Arbeitsspeicher (bis Programmende gemerkt,
    siehe _passwort_speicher), sonst aus einer Abfrage; ein abgelehntes gespeichertes
    Passwort wird vergessen und neu abgefragt (höchstens dreimal). Ist inzwischen eine andere Verbindung eingestellt als die der
    `sitzung`, geht nichts mehr hinaus."""
    if sitzung is None:
        eingestellt = einstellungen_sicherstellen(parent)
        if eingestellt is None:
            return False, None
        sitzung = _Sitzung(eingestellt)
    e = sitzung.verbindung
    if not _verbindung_unveraendert(parent, e, sitzung.geschehen):
        return False, None
    passwort = sitzung.passwort
    aus_tresor = sitzung.aus_tresor if passwort is not None else False
    if passwort is None:
        passwort = web_tresor.passwort_lesen(e.adresse)
        aus_tresor = passwort is not None
    if passwort is None:
        passwort = _passwort_aus_speicher(e)  # E4: bis Programmende im Arbeitsspeicher
    merken_neu = False
    hinweis = ""
    for _versuch in range(3):
        if passwort is None:
            dialog = _PasswortDialog(parent, e.benutzer, e.adresse, hinweis)
            if _ausfuehren(dialog) != QDialog.Accepted:
                return False, None
            passwort = dialog.passwort_feld.text()
            merken_neu = dialog.merken_check.isChecked() and web_tresor.verfuegbar()
            aus_tresor = False
            if not _verbindung_unveraendert(parent, e, sitzung.geschehen):
                return False, None
        aktuelles = passwort

        angemeldet = []

        def arbeit(adresse=e.adresse, fingerabdruck=e.fingerabdruck, benutzer=e.benutzer, pw=aktuelles,
                   angemeldet=angemeldet):
            client = web_sync.WebClient(adresse, fingerabdruck)
            client.anmelden(benutzer, pw)
            angemeldet.append(True)
            return aufgabe(client)

        ergebnis, fehler = im_hintergrund(parent, wartetext, arbeit, abbrechbar)
        if fehler is None:
            sitzung.passwort = passwort
            im_tresor = aus_tresor or (merken_neu and web_tresor.passwort_speichern(e.adresse, e.benutzer, passwort))
            sitzung.aus_tresor = bool(im_tresor)
            # E4: nur behalten, was NICHT im Tresor liegt - keine zweite, langlebige Kopie eines
            # Tresor-Passworts im Arbeitsspeicher (Sicherheitsprüfung U8).
            _passwort_merken(e, "" if im_tresor else passwort)
            return True, ergebnis
        if isinstance(fehler, _Abgebrochen):
            return False, None
        # Nur ein 401 der ANMELDUNG heißt „Passwort falsch“; ein späteres 401 (Token) vergisst nichts.
        if isinstance(fehler, web_sync.AnmeldeFehler) and fehler.status == 401 and not angemeldet:
            if aus_tresor:
                if web_tresor.passwort_lesen(e.adresse) == passwort:  # sonst steht dort inzwischen ein neues
                    web_tresor.passwort_loeschen(e.adresse)
                hinweis = "Das gespeicherte Passwort wurde nicht angenommen und vergessen."
            else:
                hinweis = "Das Passwort wurde nicht angenommen."
            hinweis = f"{hinweis} {_zuruecksetzen_hinweis(e.adresse)}".rstrip()
            passwort = None
            sitzung.passwort = None
            sitzung.aus_tresor = False
            if _passwort_aus_speicher(e) is not None:
                passwort_vergessen()
            continue
        _fehler_melden(parent, fehler)
        return False, None
    QMessageBox.warning(parent, "Anmeldung fehlgeschlagen", f"Die Anmeldung ist mehrfach fehlgeschlagen. Bitte „Web-Verbindung…“ prüfen. {_zuruecksetzen_hinweis(e.adresse)}".rstrip())
    return False, None


# --- Bericht -------------------------------------------------------------------------------------

def _zahl(anzahl: int, einzahl: str, mehrzahl: str) -> str:
    """„1 Teilnehmer“, „3 Notizen“"""
    return f"{anzahl} {einzahl if anzahl == 1 else mehrzahl}"


def _stand_satz(stand: Bewertungsstand, rest_im_web: bool = False) -> str:
    """„Von 12 Starts sind 1 fertig, 1 zum Teil eingetragen (Albers, Anna: 4 Felder fehlen) und 10 offen.“ Die Zahlen gehen immer
    auf (UX-Test 27.12.2026: „2 übernommen, 11 fehlen“ bei 12 Starts). `rest_im_web`: Der Bericht nennt Einträge, zu denen es in der Datei
    keinen Teilnehmer gibt; dann gilt der Satz ausdrücklich nur für die Datei."""
    fertig, teilweise, offen = map(len, (stand.fertig, stand.teilweise, stand.offen))
    alle = fertig + teilweise + offen
    if alle == fertig:
        return "" if not alle else "In deiner Datei hat jeder Start ein Ergebnis." if rest_im_web else "Alle Ergebnisse sind da."
    namen = "; ".join(f"{_name(t)}: {_zahl(len(fehlen), 'Feld fehlt', 'Felder fehlen')}" for t, fehlen in stand.teilweise)
    teile = [f"{fertig} fertig"] if fertig else []
    teile += [f"{teilweise} zum Teil eingetragen{f' ({namen})' if teilweise <= 2 else ''}"] if teilweise else []
    wer = "; ".join(_mit_nummer(t.get("startnummer"), _name(t)) for t in stand.offen)
    teile += [f"{offen} offen{f' ({wer})' if offen <= 2 else ''}"] if offen else []
    return (f"Von {_zahl(alle, 'Start', 'Starts')} {'ist' if alle == 1 else 'sind'} "
            f"{' und '.join(filter(None, [', '.join(teile[:-1]), teile[-1]]))}.")


def _teilweise_zeilen(stand: Bewertungsstand) -> list[str]:
    """„Nr. 3 Albers, Anna – Flächensuche: Suche und Anzeige, Trümmerfeld: Anzeige“"""
    zeilen = []
    for t, fehlen in stand.teilweise:
        je_disziplin: dict[str, list[str]] = {}
        for disziplin, feld in fehlen:
            je_disziplin.setdefault(disziplin, []).append(feld)
        zeilen.append(f"{_mit_nummer(t.get('startnummer'), _name(t))} – "
                      + ", ".join(f"{d}: {' und '.join(felder)}" for d, felder in je_disziplin.items()))
    return zeilen


#: So viele ganz offene Starts nennt der Bericht einzeln.
_OFFENE_HOECHSTENS = 8


def _offene_zeilen(stand: Bewertungsstand) -> list[str]:
    zeilen = [_mit_nummer(t.get("startnummer"), _name(t)) for t in stand.offen]
    mehr = len(zeilen) - _OFFENE_HOECHSTENS
    return [*zeilen[:_OFFENE_HOECHSTENS], *([f"und {mehr} weitere{'r' if mehr == 1 else ''}"] if mehr > 0 else [])]


def bericht_text(bericht: ImportBericht, stand: Bewertungsstand | None = None, zusatz: str = "",
                 letzter: bool = False) -> tuple[str, str, str]:
    """(was übernommen wurde und wie viel noch fehlt; „Bitte ansehen: 3 Stellen“ oder ""; Einzelheiten) nach dem Holen, als
    reiner Text. `stand`: was in der Datei jetzt fertig ist und was fehlt. `zusatz`: Absatz vor dem Schluss.
    `letzter`: noch einmal angesehen (letzten_bericht_zeigen).

    Der Kopf ist absichtlich so kurz (Marco 26.12.2026): Alles Weitere steht in den Einzelheiten, was zu prüfen ist, zuerst."""
    pruefen = bericht.zu_pruefen
    if bericht.aktualisiert:
        kopf = f"Für {_zahl(bericht.aktualisiert, 'Teilnehmer', 'Teilnehmer')} Ergebnisse übernommen."
    else:
        kopf = "Nichts übernommen." if pruefen or bericht.neu_geloescht or bericht.im_web_anders else "Im Web steht nichts Neues."
    abschnitte = bericht.abschnitte()
    if stand is not None:
        kopf = f"{kopf} {_stand_satz(stand, bool(bericht.nicht_zugeordnet or bericht.nicht_zugeordnet_leer))}".strip()
        if stand.teilweise:
            abschnitte.append(("Zum Teil eingetragen, es fehlt noch:", _teilweise_zeilen(stand)))
        if stand.offen:
            abschnitte.append(("Noch ganz offen:", _offene_zeilen(stand)))
    teile = [titel + "\n" + "\n".join(f"  • {zeile}" for zeile in zeilen) for titel, zeilen in abschnitte]
    if zusatz:
        teile.append(zusatz)
    schluss = []
    if bericht.unveraendert:
        schluss.append(f"Die Ergebnisse von {_zahl(bericht.unveraendert, 'Teilnehmer', 'Teilnehmern')} hat das Holen nicht verändert.")
    if bericht.ohne_nummer_zugeordnet and bericht.aktualisiert:
        schluss.append(f"{_zahl(bericht.ohne_nummer_zugeordnet, 'Start', 'Starts')} ohne Startnummer über Name, Hund und Prüfung "
                       "zugeordnet.")
    if not letzter and bericht.aktualisiert:  # sonst bleibt der davor (bericht_gesehen)
        schluss.append("Die Ergebnisse stehen jetzt unter „Ergebnisse eintragen“ und in der Rangliste.")
        schluss.append("Diesen Bericht findest du unter „Ergebnisse eintragen“, „Weitere Aktionen“, „Letzter Bericht vom Holen…“.")
    if bericht.notizen_uebernommen:
        schluss.append("Die Notizen der Richter stehen auf dem Bewertungsbogen (PDF) und unter „Ergebnisse eintragen“ als "
                       "Notiz-Symbol an der Disziplin.")
    return kopf, f"Bitte ansehen: {_zahl(pruefen, 'Stelle', 'Stellen')}" if pruefen else "", "\n\n".join([*teile, " ".join(schluss)])


class WebBerichtDialog(QDialog):
    """Zeigt den Bericht des Ergebnis-Imports (Zusammenfassung oben, Einzelheiten scrollbar). `ansehen`: ob der Nutzer
    „Ergebnisse ansehen“ gewählt hat; `mit_ansehen` False, wenn danach noch etwas folgt (Ersetzen)."""

    def __init__(self, parent, bericht: ImportBericht, stand: Bewertungsstand | None = None, mit_ansehen: bool = True,
                 vorweg: str = "", zusatz: str = "", letzter: bool = False, termin: str = "", anderswo: tuple[list[str], str] = ([], "")):
        """`termin`: in welchen geholt wurde. `anderswo`: weitere Web-Termine, aus denen noch etwas zu holen ist, und die Datei des ersten."""
        super().__init__(parent)
        self.setWindowTitle("Ergebnisse der Richter geholt")
        self.ansehen, self.oeffnen = False, ""
        titel, datei = anderswo
        self.termin_zeile = UmbruchLabel(f"Geholt für: {termin}" if termin else "", name="kartenTitel")
        self.anderswo_zeile = HinweisZeile("fehlt")
        self.anderswo_zeile.setzen("" if not titel else (
            f"Aus {'einem anderen Termin' if len(titel) == 1 else 'anderen Terminen'} im Web ist noch etwas zu holen: {'; '.join(titel)}. "
            f"Dafür {'ist dessen Datei' if len(titel) == 1 else 'ist jeweils deren Datei'} zu öffnen."))
        uebernommen, ansehen, einzelheiten = bericht_text(bericht, stand, zusatz, letzter)
        if vorweg:
            uebernommen = f"{vorweg}\n\n{uebernommen}"
        self.kopf = UmbruchLabel(uebernommen)
        self.ansehen_zeile = UmbruchLabel(ansehen, name="kartenTitel")
        warnzeichen = QLabel()
        symbol_setzen(warnzeichen, "alert-triangle", "warnung", round(self.fontMetrics().height() * 1.2))
        ansehen_reihe = QHBoxLayout()
        for widget in (warnzeichen, self.ansehen_zeile):
            ansehen_reihe.addWidget(widget, int(widget is self.ansehen_zeile))
            widget.setVisible(bool(ansehen))
        self.text_feld = QPlainTextEdit()
        self.text_feld.setReadOnly(True)
        self.text_feld.setPlainText(einzelheiten)
        self.schliessen_btn = schliessen = QPushButton("Schließen" if mit_ansehen else "Weiter")
        schliessen.clicked.connect(self.accept)
        schliessen.setDefault(True)
        self.kopieren_btn = QPushButton("Bericht kopieren")
        self.kopieren_btn.setToolTip("Kopiert den ganzen Bericht, z. B. für eine E-Mail")
        self.kopieren_btn.clicked.connect(self._kopieren)
        zeile = QHBoxLayout()
        zeile.addWidget(self.kopieren_btn)
        zeile.addStretch()
        if datei:
            self.oeffnen_btn = QPushButton(f"Termin vom {titel[0][-10:]} öffnen…")
            self.oeffnen_btn.clicked.connect(lambda: self._oeffnen(datei))
            zeile.addWidget(self.oeffnen_btn)
        if mit_ansehen:
            self.ansehen_btn = QPushButton("Ergebnisse ansehen")
            self.ansehen_btn.clicked.connect(self._ansehen)
            zeile.addWidget(self.ansehen_btn)
        zeile.addWidget(schliessen)
        layout = QVBoxLayout(self)
        if termin:
            layout.addWidget(self.termin_zeile)
        layout.addWidget(self.kopf)
        if titel:
            layout.addWidget(self.anderswo_zeile)
        if ansehen:
            layout.addLayout(ansehen_reihe)
        layout.addWidget(self.text_feld, 1)
        layout.addLayout(zeile)
        enter_loest_knopf_aus(self)
        schliessen.setFocus()
        self.ensurePolished()
        zeichen = self.fontMetrics().averageCharWidth()
        _groesse_auf_bildschirm_begrenzen(self, max(640, 90 * zeichen), max(480, 26 * self.fontMetrics().lineSpacing()))

    def _kopieren(self) -> None:
        teile = (self.termin_zeile.text(), self.kopf.text(), self.ansehen_zeile.text(), self.text_feld.toPlainText())
        QApplication.clipboard().setText("\n\n".join(t for t in teile if t))
        self.kopieren_btn.setText("Kopiert")

    def _oeffnen(self, datei: str) -> None:
        self.oeffnen = datei
        self.accept()

    def _ansehen(self) -> None:
        self.ansehen = True
        self.accept()


class FragenDialog(QDialog):
    """Was das Programm beim Holen nicht selbst entscheidet (Marco 25.12.2026), alles in einem Fenster: Starts, die trotz
    abweichendem Nachnamen oder Hund dieselben sein können, Punkte, die im Web gelöscht wurden, und Werte, bei denen sich mehrere
    Web-Termine widersprechen. Kein Haken ist gesetzt: Es gilt nur, was angehakt ist (`bestaetigt`)."""

    def __init__(self, parent, fragen: list[Berichtigung | Loeschung | Widerspruch], hinweis: str = "", ersetzen: bool = False):
        super().__init__(parent)
        starts = [f for f in fragen if isinstance(f, Berichtigung)]
        geloescht = [f for f in fragen if isinstance(f, Loeschung)]
        verschieden = [f for f in fragen if isinstance(f, Widerspruch)]
        mehrere = sum(map(bool, (starts, geloescht, verschieden))) > 1
        self.setWindowTitle("Bitte entscheiden" if mehrere else "Im Web gelöscht" if geloescht else
                            "Welcher Wert gilt?" if verschieden else "Ist das derselbe Start?")
        self._fragen: list[Berichtigung | Loeschung | Widerspruch] = []
        self.haken: list[QCheckBox] = []
        inhalt = QWidget()
        self._liste = QVBoxLayout(inhalt)
        self._liste.setSpacing(8)
        if starts:
            self._abschnitt(
                "Derselbe Start?" if mehrere else "",
                (f"Bei {len(starts)} Starts weicht" if len(starts) > 1 else "Bei einem Start weicht")
                + " der Nachname oder der Hund ab. Startnummer, Vorname und Prüfung stimmen. Hast du nur einen Schreibfehler "
                "berichtigt, setz den Haken. Ohne Haken wird für den Start nichts übernommen; er steht dann im Bericht.")
            for nummer, b in enumerate(starts):
                wer = _mit_nummer(b.datei[0], _teilnehmer_kurztext(dict(zip(
                    ("startnummer", "nachname", "vorname", "rufname_hund", "art", "stufe", "disziplin"), b.datei))))
                werte = "Übernommen würde: " + "; ".join(_aenderung_text(a) for a in b.aenderungen)
                self._frage(b, nummer, f"{wer}: {b.abweichung}. Ist das derselbe Start?", werte, "Ja, derselbe Start", wer)
        if geloescht:
            self._abschnitt(
                "Im Web gelöscht" if mehrere else "",
                "Diese Punkte hat jemand im Web gelöscht, in deiner Datei stehen sie noch. Setz den Haken, wenn sie auch hier weg "
                "sollen, z. B. weil sie beim falschen Hund standen. Ohne Haken bleiben sie stehen, und das Programm fragt erst "
                "wieder, wenn sich im Web etwas ändert.")
            for nummer, g in enumerate(geloescht):
                self._frage(g, nummer, f"{g.text}. Auch hier löschen?", "", "Ja, auch hier löschen", f"{g.wer}, {g.disziplin}")
        if verschieden:
            self._abschnitt(
                "Welcher Wert gilt?" if mehrere else "",
                "In mehreren Web-Terminen steht Verschiedenes. Setz den Haken, wenn der Wert in deiner Datei der richtige ist. Sonst "
                "lass ihn weg, trag den richtigen Wert unter „Ergebnisse eintragen“ ein und hol die Ergebnisse noch einmal."
                + (" Danach wird ersetzt: Mit den bisherigen Terminen verschwinden auch ihre abweichenden Werte." if ersetzen else ""))
            for nummer, w in enumerate(verschieden):
                self._frage(w, nummer, f"{w.text}. Gilt der Wert hier?", w.hinweis, "Ja, der Wert hier gilt", f"{w.wer}, {w.was}")
        self._liste.addStretch()
        weiter, abbrechen = QPushButton("Weiter"), QPushButton("Abbrechen")
        weiter.clicked.connect(self.accept)
        abbrechen.clicked.connect(self.reject)
        weiter.setDefault(True)
        zeile = QHBoxLayout()
        zeile.addStretch()
        zeile.addWidget(weiter)
        zeile.addWidget(abbrechen)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        if hinweis:
            layout.addWidget(UmbruchLabel(hinweis))
        layout.addWidget(_scrollflaeche(inhalt), 1)
        layout.addLayout(zeile)
        enter_loest_knopf_aus(self)
        weiter.setFocus()
        self.ensurePolished()
        zeichen, zeilenhoehe = self.fontMetrics().averageCharWidth(), self.fontMetrics().lineSpacing()
        _groesse_auf_bildschirm_begrenzen(self, max(560, 80 * zeichen),
                                         (10 + 6 * len(starts) + 4 * len(geloescht) + 5 * bool(geloescht)
                                          + 5 * len(verschieden) + 5 * bool(verschieden)) * zeilenhoehe)

    def _abschnitt(self, titel: str, text: str) -> None:
        if titel:
            if self._fragen:
                self._liste.addSpacing(16)
            self._liste.addWidget(UmbruchLabel(titel, name="kartenTitel"))
        self._liste.addWidget(UmbruchLabel(text))

    def _frage(self, frage, nummer: int, text: str, leise: str, ja_text: str, wer: str) -> None:
        if nummer:
            self._liste.addWidget(trennlinie())
        ja = QCheckBox(ja_text)
        ja.setAccessibleName(f"{ja_text}: {wer}")
        ja.setAccessibleDescription(f"{text} {leise}".strip())
        self._fragen.append(frage)
        self.haken.append(ja)
        self._liste.addWidget(UmbruchLabel(text))
        if leise:
            self._liste.addWidget(UmbruchLabel(leise, name="leise"))
        self._liste.addWidget(ja)

    def bestaetigt(self) -> list[Berichtigung | Loeschung | Widerspruch]:
        return [f for f, haken in zip(self._fragen, self.haken) if haken.isChecked()]

    def abgelehnt(self) -> list[Berichtigung | Loeschung | Widerspruch]:
        return [f for f, haken in zip(self._fragen, self.haken) if not haken.isChecked()]


def _aenderung_text(a) -> str:
    """„Trümmerfeld 47/36 (bisher 40/20)“"""
    return f"{a.bezeichnung or 'Status:'} {a.neu}" + (f" (bisher {a.alt})" if a.alt else " (bisher nichts)")


def _fragen_klaeren(tab, staende: list[WebStand], hinweis: str = "", ersetzen: bool = False) -> tuple[list, list] | None:
    """(bestätigt, abgelehnt) zu allem, was das Programm beim Holen nicht selbst entscheidet; None = abgebrochen."""
    fragen = offene_fragen(tab.conn, staende)
    if not fragen:
        return [], []
    dialog = FragenDialog(tab, fragen, hinweis, ersetzen)
    if _ausfuehren(dialog) != QDialog.Accepted:
        return None
    return dialog.bestaetigt(), dialog.abgelehnt()


def _bericht_zeigen(fenster, conn, bericht: ImportBericht, **womit) -> None:
    """`fenster`: über dem der Bericht erscheint. Danach ist er erledigt (db_web_basis.bericht_merken) und bleibt als letzter Bericht
    abrufbar."""
    stand = None
    with suppress(Exception):  # nur eine Angabe im Kopf; der Bericht muss trotzdem zu sehen sein
        stand = bewertungsstand(conn)
    dialog = WebBerichtDialog(fenster, bericht, stand=stand, termin=_termin_titel(conn), **womit)
    _ausfuehren(dialog)
    try:
        bericht_gesehen(conn, bericht)
    except sqlite3.Error:  # dann erscheint er beim nächsten Mal noch einmal
        with suppress(sqlite3.Error):
            conn.rollback()
    if dialog.oeffnen:  # erst wenn das Holen ganz fertig ist
        QTimer.singleShot(0, fenster, lambda: fenster.termin_gewuenscht.emit(dialog.oeffnen, "oeffnen"))
    rahmen = getattr(fenster.window(), "rahmen", None)
    if dialog.ansehen and rahmen is not None:
        rahmen.oeffnen("ergebnisse")


def offenen_bericht_zeigen(fenster, conn, **womit) -> None:
    """Der Bericht eines Holens, den noch niemand gesehen hat: beim Öffnen der Termin-Datei und vor dem nächsten Holen oder
    Veröffentlichen."""
    try:
        bericht = offener_bericht(conn)
    except sqlite3.Error as exc:
        fehler_protokollieren(exc)
        return
    if bericht is not None:
        _bericht_zeigen(fenster, conn, bericht, **womit, vorweg=(
            "Beim letzten Holen der Ergebnisse war der Bericht nicht zu sehen, zum Beispiel weil das Programm vorher beendet wurde. "
            "Das hat es dabei übernommen:"))


def gibt_letzten_bericht(conn) -> bool:
    """Lässt sich ein Bericht vom Holen noch einmal ansehen?"""
    with suppress(sqlite3.Error):
        return conn is not None and letzter_bericht_da(conn)
    return False


def letzten_bericht_zeigen(fenster, conn) -> None:
    """Den Bericht des letzten Holens noch einmal (UX-Test 27.12.2026), mit Zeitpunkt. Ändert nichts."""
    try:
        antwort = letzter_bericht(conn)
    except sqlite3.Error as exc:
        _db_fehler_anzeigen(fenster, exc, "Der letzte Bericht ließ sich nicht lesen.")
        return
    if antwort is None:
        QMessageBox.information(fenster, "Letzter Bericht vom Holen", "Zu diesem Termin gibt es noch keinen Bericht vom Holen.")
        return
    bericht, wann = antwort
    dialog = WebBerichtDialog(fenster, bericht, mit_ansehen=False, letzter=True, termin=_termin_titel(conn), vorweg=(
        f"Bericht vom {wann} Uhr. " if wann else "") + "Was du seither geändert hast, steht hier nicht.")
    dialog.setWindowTitle("Letzter Bericht vom Holen")
    dialog.schliessen_btn.setText("Schließen")
    _ausfuehren(dialog)


# --- Abläufe -------------------------------------------------------------------------------------

def _termin_titel(conn) -> str:
    v = get_veranstaltung(conn) or {}
    return termin_titel(v.get("verein"), v.get("ort"), v.get("datum")) or "(ohne Angaben)"


def _lesefehler_melden(ablauf):
    """Für Veröffentlichen und Holen: Ein Fehler der Termin-Datei, den kein Schritt selbst meldet (z. B. mittendrin gesperrt), beendet
    den Ablauf mit einer Meldung statt mit einem Programmfehler."""
    @functools.wraps(ablauf)
    def gesichert(tab, *weitere):
        try:
            return ablauf(tab, *weitere)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(tab, exc, "Die Termin-Datei ließ sich mittendrin nicht lesen oder beschreiben. Der Vorgang ist abgebrochen. "
                                          "Beginn ihn noch einmal: Das Programm sieht dann nach, was schon im Web steht.")
            return False
    return gesichert


def _vorbedingungen(tab, **klaeren_mit) -> bool:
    """Demo und Termine ohne Datei (PostgreSQL) sind ausgeschlossen; ungespeicherte Eingaben der
    Ergebniserfassung werden geklärt (`klaeren_mit`: siehe HauptFenster._ungespeicherte_ergebnisse_klaeren).
    False = Vorgang abbrechen."""
    if getattr(tab, "demo", False):
        QMessageBox.information(tab, "Demoprüfung", "In der Demoprüfung ist die Web-Verbindung gesperrt.")
        return False
    if not tab.aktueller_pfad or not hasattr(tab.conn, "backup"):
        QMessageBox.information(tab, "Web-Verbindung", "Das geht nur mit einem Termin als Datei (SQLite).")
        return False
    try:  # alles, was die Abläufe lesen: besser jetzt melden als mittendrin
        list_teilnehmer(tab.conn), ergebnisse_je_teilnehmer(tab.conn), get_veranstaltung(tab.conn)
    except sqlite3.Error as exc:
        _db_fehler_anzeigen(tab, exc, "Die Angaben in der Termin-Datei lassen sich nicht lesen. Es ist nichts veröffentlicht und nichts "
                                      "geholt. Öffne die Datei neu oder spiel unter „Datensicherung“ eine Kopie ein.")
        return False
    klaeren = getattr(tab.window(), "_ungespeicherte_ergebnisse_klaeren", None)
    if klaeren is not None and not klaeren("Trotzdem fortfahren", **klaeren_mit):
        return False
    offenen_bericht_zeigen(tab, tab.conn, mit_ansehen=False)
    return True


_VEROEFFENTLICHEN = "Für die Richter veröffentlichen"
_HOLEN = "Ergebnisse der Richter holen"


def _gewaehlt(tab, titel: str, text: str, knoepfe: list[tuple[str, str]], **womit) -> str:
    """Rückfrage mit eigenen Knöpfen; Esc zählt als „Abbrechen“, der letzte in `knoepfe` ist die Vorgabe. „Abbrechen“ steht immer ganz
    rechts, wie in den übrigen Fenstern der Web-Version (UX-Nachprobe 28.12.2026)."""
    womit.setdefault("vorgabe", knoepfe[-1][0])
    knoepfe = sorted(knoepfe, key=lambda k: k[0] == "abbrechen")
    meldung = RollMeldung(tab, titel, text, knoepfe, abbruch="abbrechen", **womit)
    _ausfuehren(meldung)
    return meldung.gewaehlt


def _soll(tab, titel: str, text: str, tat: str, *, weiter: bool, warnung: bool = False, **womit) -> bool:
    """Rückfrage mit „Abbrechen“ und einem Knopf, der nach der Tat heißt (UX-Test 27.12.2026: „Ja“ und „Nein“ wechselten den Platz).
    `weiter`: Die Tat ist die Vorgabe, denn es kann nichts verloren gehen; sonst ist es „Abbrechen“. `womit`: für RollMeldung."""
    return _gewaehlt(tab, titel, text, [("abbrechen", "Abbrechen"), ("ja", tat)], warnung=warnung,
                     vorgabe="ja" if weiter else "abbrechen", **womit) == "ja"


def _startnummern_geklaert(tab, vergebene: list[int]) -> bool:
    """Warnung vor dem Hochladen, wenn Startnummern fehlen (UX-Test Container 25.12.2026). False = abbrechen. `vergebene` bekommt die
    Nummern, die dabei vergeben wurden."""
    inzwischen = ""
    while fehlen := teilnehmer_ohne_startnummer(tab.conn):
        eins = len(fehlen) == 1
        teilnehmer = getattr(tab.window(), "teilnehmer_tab", None)
        verlust = _loeschen_verlust(teilnehmer)
        bereiche = bereiche_ergaenzt(tab.conn)
        gezeigt = startnummern_planen(tab.conn, bereiche=bereiche)
        if bereiche is None:  # erst von Hand Platz schaffen oder Bereiche festlegen
            vergeben, tat = ("Vergib die Startnummern am besten jetzt.", ""), ("vergeben", "Startnummern vergeben…")
        else:
            neue_bereiche = bereiche != startnummer_bereiche(get_veranstaltung(tab.conn))
            vergeben = ("Am besten nimmst du jetzt die nächsten freien Nummern:\n"
                        + nummern_zeilen(neue_nummern(tab.conn, bereiche=bereiche)), "\n\n".join(filter(None, [
                            f"Dabei legt das Programm die fehlenden Startnummern-Bereiche fest. {NUMMERN_SPRINGEN} Ändern kannst du "
                            "die Bereiche unter „Termindaten“." if neue_bereiche else "",
                            vergabe_hinweis(tab.conn, bereiche=bereiche), verlust])))
            tat = ("freie", "Nächste freie Nummern nehmen")
        wahl = _gewaehlt(
            tab, "Startnummern fehlen",
            inzwischen + f"{'Ein Teilnehmer hat' if eins else f'{len(fehlen)} Teilnehmer haben'} noch keine Startnummer:\n"
            + "\n".join(f"- {_teilnehmer_kurztext(t)}" for t in fehlen)
            + f"\n\n{vergeben[0]}\n\nOhne Nummer ordnet das Programm die Ergebnisse der Richter nach Name, Hund und Prüfung zu. Ist das "
            "nicht eindeutig, musst du sie von Hand eintragen." + (f"\n\n{vergeben[1]}" if vergeben[1] else ""),
            [("abbrechen", "Abbrechen"), ("trotzdem", "Trotzdem veröffentlichen"), tat],
            warnung=True, vorgabe="abbrechen" if verlust and tat[0] == "freie" else tat[0])
        if wahl not in ("vergeben", "freie"):
            return wahl == "trotzdem"
        # Wie der Knopf unter „Teilnehmer“: Die Ansicht dort lädt neu und bietet „Rückgängig“ an.
        if wahl == "vergeben":
            vergabe = _fehlende_startnummern_vergeben_mit_meldung(teilnehmer or tab, tab.conn)
        else:
            try:
                vergabe = fehlende_startnummern_vergeben(tab.conn, bereiche=bereiche, gezeigt=gezeigt)
            except StartnummernGeaendert:
                inzwischen = "Die Termin-Datei hat sich inzwischen geändert. Vergeben ist noch nichts, sieh bitte noch einmal hin.\n\n"
                continue
        if vergabe is not None:
            vergebene.extend(nummer for _t, nummer in vergabe.vergeben)
        if teilnehmer is not None:
            teilnehmer._nach_vergabe(vergabe)
    return True


def _passt(veranstaltung: dict | None, termin: dict) -> bool:
    """Hat der Web-Termin denselben Verein und dasselbe Datum wie die Datei?"""
    hier, dort = (tuple(" ".join(str(quelle.get(feld) or "").split()).casefold() for feld in ("verein", "datum"))
                  for quelle in (veranstaltung or {}, termin))
    return hier == dort


def _termine_zur_datei(veranstaltung: dict | None, termine: list[dict], bekannt: str | None) -> list[dict]:
    """Der gemerkte Web-Termin (zuerst) und alle mit demselben Verein und Datum."""
    v = veranstaltung or {}
    passend = [t for t in termine if t["schema_name"] == bekannt or (v.get("verein") and v.get("datum") and _passt(v, t))]
    return sorted(passend, key=lambda t: t["schema_name"] != bekannt)


def _bekannte(conn) -> set[str]:
    """Kennungen der Web-Termine, die aus dieser Datei veröffentlicht wurden oder aus denen sie schon geholt hat."""
    return veroeffentlichte_termine(conn) | set(basis_lesen(conn))


def _vorhandene(conn, termine: list[dict], gemerkt: str | None) -> list[dict]:
    """Was der Nutzer vor dem Veröffentlichen wissen muss: _termine_zur_datei und alle bekannten, auch wenn Verein oder Datum
    inzwischen anders lauten."""
    passend, bekannt = _termine_zur_datei(get_veranstaltung(conn), termine, gemerkt), _bekannte(conn)
    return passend + [t for t in termine if t not in passend and t.get("kennung") in bekannt]


def _ersetzbare(conn, vorhanden: list[dict]) -> list[dict]:
    """Welche der Termine (_vorhandene) „Erst Ergebnisse holen, dann ersetzen“ ablöst. Einen einzelnen nach der Rückfrage, von
    mehreren nur, was dieser Rechner nachweislich aus dieser Datei veröffentlicht hat. Nie einen mit anderem Verein oder Datum:
    Vielleicht ist die Datei eine Vorlage, und er gehört zu einer früheren Prüfung."""
    veranstaltung = get_veranstaltung(conn)
    return [t for t in (_eigene(conn, vorhanden) if len(vorhanden) > 1 else vorhanden)
            if t.get("lesbar", True) and _passt(veranstaltung, t)]


def _eigene(conn, termine: list[dict]) -> list[dict]:
    """Nachweislich von diesem Rechner aus dieser Datei veröffentlicht, mit ihrem Verein und Datum; die Reihenfolge bleibt."""
    veranstaltung = get_veranstaltung(conn)
    return [t for t in _von_hier(termine, eigene_termine(conn)) if _passt(veranstaltung, t)]


def _von_hier(termine: list[dict], aus_der_datei: set[str]) -> list[dict]:
    """Die Termine aus der Datei (`aus_der_datei`: Kennungen), die dieser Rechner hochgeladen hat."""
    uploads = eigene_uploads()
    return [t for t in termine if t.get("kennung") in aus_der_datei and t.get("upload_kennung") in uploads]


def _wann(termine: list[dict]) -> dict[str, str]:
    """Schema -> „veröffentlicht am 08.05.2027 um 09:12 Uhr“. So unterscheidet der Nutzer mehrere Web-Termine mit gleichem Namen
    (Marco 26.12.2026: keine internen Namen). Ein älterer Server nennt keinen Zeitpunkt, dann steht dort die laufende Nummer des Servers."""
    def zeit(t: dict, form: str) -> str | None:
        try:
            wann = datetime.datetime.fromisoformat(t["veroeffentlicht"])
            return (wann.astimezone() if wann.tzinfo else wann).strftime(form)
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            return None

    texte: dict[str, str] = {}
    for form in ("veröffentlicht am %d.%m.%Y um %H:%M Uhr", "veröffentlicht am %d.%m.%Y um %H:%M:%S Uhr"):
        je = {t["schema_name"]: text for t in termine if t["schema_name"] not in texte and (text := zeit(t, form))}
        anzahl = Counter(je.values())
        texte.update({schema: text for schema, text in je.items() if anzahl[text] == 1})
    return {t["schema_name"]: texte.get(t["schema_name"], f"Nr. {_einzeilig(t['schema_name'].rpartition('_')[2], 12)} im Web")
            for t in termine}


@dataclass
class _Stand:
    """Ein Web-Termin, wie er gerade geladen wurde."""

    schema: str
    termin: dict | None  # seine Angaben aus der Terminliste; None: nicht zu bekommen
    liste: list
    pruefwert: str | None  # None: älterer Server
    kennung: str | None  # None: älterer Server
    wann: str = ""  # siehe _wann(), für Texte
    container: object = None  # was VOR dem Abruf im Container auf diesem Rechner stand (Frage beim Stoppen); None: nicht sicher bekannt
    gewechselt: bool = False  # Während des Abrufs antwortete dort eine andere Datenbank

    @property
    def web(self) -> WebStand:
        return web_stand(self.liste, self.kennung, self.wann)


def _staende_laden(client, e: WebEinstellungen, termine: list[dict], schemata) -> list[_Stand]:
    """Läuft im Hintergrund. Termine, die es nicht mehr gibt, fehlen im Ergebnis."""
    angaben, wann = {t["schema_name"]: t for t in termine}, _wann(termine)
    staende, danach = [], None
    for schema in dict.fromkeys(schemata):
        davor = danach or desktop_container.web_stand_lesen(e.adresse, e.fingerabdruck)
        try:
            liste, pruefwert, kennung = client.web_stand(schema)
        except web_sync.ServerFehler as fehler:
            if fehler.status != 404:
                raise
            continue
        # Nur wenn vorher und nachher dieselbe Datenbank da war, gehören der gelesene Stand und die geladene Liste sicher zusammen.
        danach = desktop_container.web_stand_lesen(e.adresse, e.fingerabdruck) if davor is not None else None
        gleich = davor is not None and danach is not None and davor[0] == danach[0]
        staende.append(_Stand(schema, angaben.get(schema), liste, pruefwert, kennung, wann.get(schema, ""), davor if gleich else None,
                              danach is not None and not gleich))
    return staende


def _hochgeladene(termine: list[dict], uploads: list[Vormerkung]) -> list[str]:
    """Lesbare Termine, die nachweislich aus einem Hochladen stammen, dessen Bestätigung noch aussteht."""
    kennungen = {u.kennung for u in uploads}
    return [t["schema_name"] for t in termine if t.get("lesbar", True) and t.get("upload_kennung") in kennungen]


def _uploads_zuordnen(tab, e: WebEinstellungen, termine: list[dict], staende: list[_Stand]) -> None:
    """Erkennt Termine wieder, deren Hochladen nicht bestätigt wurde (Verbindung weg, Programm beendet)."""
    conn, pfad, da = tab.conn, tab.aktueller_pfad, {t["schema_name"] for t in termine}
    for upload in uploads_lesen(conn):  # die jüngste zuerst, sie bestimmt den gemerkten Termin
        for s in staende:
            if (basis_nach_upload(conn, upload, s.web, (s.termin or {}).get("upload_kennung"))
                    and zuordnung_lesen(e.adresse, pfad) not in da):
                zuordnung_speichern(e.adresse, pfad, s.schema)


#: Was Angaben vom Server oder aus einer beschädigten Termin-Datei beim Festhalten auslösen können.
_UNBRAUCHBAR = (sqlite3.Error, ValueError, TypeError, OverflowError)


def _termine_laden(tab, e: WebEinstellungen, sitzung: _Sitzung) -> list[dict] | None:
    """Terminliste vor dem Veröffentlichen; None nach Abbruch oder gemeldetem Fehler. Bringt dabei zu Ende, was beim
    letzten Mal offenblieb. Ohne Rückfrage entfernt es dabei nur einen Termin, den nachweislich dieser Rechner beim Ersetzen
    angelegt hat (_ersatz_schema) und in dem nichts steht, was in der Datei fehlt."""
    conn, pfad = tab.conn, tab.aktueller_pfad
    uploads = uploads_lesen(conn)

    def laden(client):
        termine = client.termine()
        ersatz = _ersatz_schema(e.adresse, pfad, termine)
        return termine, _staende_laden(client, e, termine, _hochgeladene(
            termine, uploads) + [
            t["schema_name"] for t in termine if t["schema_name"] == ersatz and t.get("lesbar", True)])

    ok, antwort = mit_web_anmeldung(tab, laden, "Die Terminliste wird geladen…", sitzung, abbrechbar=False)
    if not ok:
        return None
    termine, staende = antwort
    try:
        _uploads_zuordnen(tab, e, termine, staende)
        _verschwundene_nennen(tab, e, termine)
        bekannt, ersatz = zuordnung_lesen(e.adresse, pfad), _ersatz_schema(e.adresse, pfad, termine)
        neuer = next((s for s in staende if s.schema == ersatz), None)
        entbehrlich = neuer is not None and neuer.pruefwert and basis_unberuehrt(
            basis_lesen(conn).get(neuer.kennung), [ergebnis for _t, ergebnis in neuer.web.paare]) and not (
                neuer.web.ungueltig or nur_im_web(conn, [neuer.web]))
    except _UNBRAUCHBAR as exc:
        _db_fehler_anzeigen(tab, exc, "In der Termin-Datei ließ sich nicht festhalten, was im Web steht.")
        return None
    if ersatz is None:
        return termine
    if ersatz == bekannt:
        ersatz_vergessen(e.adresse, pfad)
        return termine
    if bekannt not in {t["schema_name"] for t in termine}:  # der bisherige ist doch noch gelöscht worden
        zuordnung_speichern(e.adresse, pfad, ersatz)
        ersatz_vergessen(e.adresse, pfad)
        return termine
    if not entbehrlich:  # beide stehen noch, und im neuen hat schon jemand eingetragen
        return termine

    def entfernen(client):
        _loeschen_merken(neuer.kennung, pfad)
        try:
            return client.loesche_wenn_unveraendert(ersatz, neuer.pruefwert)
        except web_sync.ServerFehler as fehler:
            if 400 <= (fehler.status or 0) < 500:
                return False
            raise

    ok, weg = mit_web_anmeldung(tab, entfernen, "Ein unfertiger Termin im Web wird entfernt…", sitzung, abbrechbar=False)
    if not ok:
        return None
    if not weg:
        return termine
    ersatz_vergessen(e.adresse, pfad)
    _basis_vergessen(tab, neuer.kennung)
    return [t for t in termine if t["schema_name"] != ersatz]


def _basis_vergessen(tab, kennung: str | None) -> None:
    """Der Web-Termin ist weg. Bleibt seine Basis stehen, schadet das nicht: Seine Kennung kommt nie wieder vor."""
    with suppress(sqlite3.Error):
        basis_vergessen(tab.conn, kennung)


def _umfang_text(conn) -> str:
    alle = list_teilnehmer(conn)
    ohne = sum(1 for t in alle if t.get("keine_teilnahme"))
    return (f"Hochgeladen werden die Termindaten und {len(alle) - ohne} Teilnehmer mit den schon eingetragenen Ergebnissen."
            + (f" {ohne} mit „keine Teilnahme“ nicht." if ohne else ""))


def _in_welcher(adresse: str) -> str:
    """„in der Web-Version auf diesem Rechner“ oder „auf deinem eigenen Server (https://…)“, siehe „Schon veröffentlicht“."""
    return ("in der Web-Version auf diesem Rechner" if desktop_container.ist_eigene_adresse(adresse) else
            f"auf deinem eigenen Server ({adresse})")


def _wo_text(adresse: str) -> str:
    return ("Der Termin bleibt auf diesem Rechner und im WLAN des Vereins, er kommt nicht ins Internet."
            if desktop_container.ist_eigene_adresse(adresse) else f"Server: {adresse}")


def _richter_koennen_text(adresse: str) -> str:
    """Was nach dem Veröffentlichen für die Richter gilt. Beim Container auf diesem Rechner sagt seine Steuerung, ob die
    Handys schon herankommen; weiß sie es nicht, bleibt der Satz neutral."""
    bereit = None
    if desktop_container.ist_eigene_adresse(adresse):
        try:
            fragen = getattr(desktop_container.steuerung(), "handys_bereit", None)
            bereit = fragen() if fragen is not None else None
        except Exception as fehler:  # noqa: BLE001 - nur eine Auskunft, der Termin ist schon veröffentlicht
            fehler_protokollieren(fehler)
        if bereit is None:
            return "Ob die Handys der Richter schon herankommen, steht oben in der Ansicht „Richter am Handy“."
        if bereit and getattr(getattr(desktop_container.steuerung(), "lage", None), "richter", None) == 0:
            return "Die Richter brauchen aber noch Zugänge, „Zugänge anlegen…“ steht in der Ansicht „Richter am Handy“."
    if bereit is None:
        return "Die Richter können jetzt im Web Ergebnisse erfassen."
    return ("Die Richter können jetzt eintragen." if bereit else
            "Die Handys der Richter kommen aber noch nicht heran. Was noch fehlt, steht oben in der Ansicht „Richter am Handy“.")


def _kopie_zum_hochladen(tab, ziel_pfad: str) -> Vormerkung | None:
    """Legt die Kopie an und merkt in der Termin-Datei vor, was gleich hochgeladen wird und unter welcher Kennung. Damit
    erkennt das Programm den Termin auch dann wieder, wenn die Antwort ausbleibt. None nach gemeldetem Fehler, dann ist auch
    nichts vorgemerkt."""
    try:
        with _wartecursor():
            return upload_vormerken(tab.conn, kopie_zum_hochladen(tab.conn, ziel_pfad))
    except AngabenUnzulaessig as exc:
        QMessageBox.warning(tab, "Angaben prüfen", f"{exc}\n\nEs ist noch nichts hochgeladen.")
        return None
    except (OSError, *_UNBRAUCHBAR) as exc:
        _db_fehler_anzeigen(tab, exc, "Das Hochladen ließ sich nicht vorbereiten. Es ist noch nichts hochgeladen.")
        return None


def _abgelehnt(fehler: Exception | None) -> bool:
    """Hat der Server die Anfrage eindeutig abgelehnt? Dann ist nichts angekommen."""
    return 400 <= (getattr(fehler, "status", None) or 0) < 500


def _upload_abschliessen(tab, e: WebEinstellungen, upload: Vormerkung, stand: _Stand | None) -> None:
    """Hält fest, was seit dem Hochladen im Web steht (Vergleichsbasis). Klappt es noch nicht, bleibt die Vormerkung, und
    `_uploads_zuordnen` holt es nach."""
    if stand is None:
        return
    kennung = (stand.termin or {}).get("upload_kennung")
    try:
        if basis_nach_upload(tab.conn, upload, stand.web, kennung):
            _eigene_beachten(tab, e, [stand.termin])
        elif kennung is None:
            upload_vergessen(tab.conn, upload.id)  # älterer Server: Er nennt die Kennung auch später nicht
    except _UNBRAUCHBAR as fehler:  # veröffentlicht ist der Termin trotzdem
        fehler_protokollieren(fehler)


def _eigene_beachten(tab, e: WebEinstellungen, termine: list[dict]) -> dict[str, str]:
    """Merkt sich, welche eigenen Termine auf diesem Server stehen; liefert die davon verschwundenen (Kennung -> Name)."""
    wann = _wann(termine)
    server = hashlib.sha256(_server_text(e.adresse).encode("utf-8")).hexdigest()[:32]
    return eigene_beachten(tab.conn, server, {t["kennung"]: f"{_servertermin_name(t)}, {wann[t['schema_name']]}" for t in termine})


def _verschwunden_text(e: WebEinstellungen, namen: list[str], auf_diesem: bool) -> str:
    """`auf_diesem`: Dieser Rechner hat sie aus einer anderen Kopie der Termin-Datei heraus ersetzt."""
    einer = len(namen) == 1
    ihn = "ihn" if einer else "sie"
    text = (f"{'Diesen Termin' if einer else 'Diese Termine'} hast du aus dieser Datei veröffentlicht. Im Web "
            f"{'steht er' if einer else 'stehen sie'} nicht mehr:\n"
            + "\n".join(gekuerzt([f"- {_einzeilig(name, 200)}" for name in namen], 20)) + "\n\n")
    if auf_diesem:
        return text + (
            f"{'Er wurde' if einer else 'Sie wurden'} auf diesem Rechner ersetzt: aus einer anderen Kopie dieser Datei oder, als sie noch "
            "anders hieß oder woanders lag. Gibt es eine andere Kopie, steht dort, was die Richter bis dahin eingetragen haben. Arbeite "
            "dann am besten nur mit einer der beiden Dateien weiter.")
    if desktop_container.ist_eigene_adresse(e.adresse):
        text += (f"Vielleicht {'steht er' if einer else 'stehen sie'} in einem anderen Stand der Web-Version auf diesem Rechner. Oder ein "
                 f"anderer Rechner hat {ihn} ersetzt, oder jemand hat {ihn} in der Web-Verwaltung gelöscht.")
    else:
        text += f"Vielleicht hat {ihn} ein anderer Rechner ersetzt, oder jemand hat {ihn} in der Web-Verwaltung gelöscht."
    return text + (" Was die Richter eingetragen haben, kann jetzt in einem anderen Web-Termin stehen. Sieh dir bitte auch die anderen "
                   "Termine dieses Tages an.")


def _verschwundene_nennen(tab, e: WebEinstellungen, termine: list[dict]) -> None:
    """Hinweis ohne Sperre, einmal je Termin: Ein aus dieser Datei veröffentlichter steht nicht mehr im Web, und dieser Rechner
    hat ihn nicht gelöscht."""
    if any(not t.get("kennung") for t in termine):  # ältere Web-Version: Ob einer fehlt, ist nicht zu sehen
        return
    try:
        # Was noch da ist, hat dieser Rechner doch nicht gelöscht: Verschwindet es später, war es jemand anders.
        da = {t["kennung"] for t in termine}
        _kennungen_vergessen(_SELBST_GELOESCHT, {k for k in _kennungen_lesen(_SELBST_GELOESCHT) if k.partition("@")[0] in da})
        weg = _eigene_beachten(tab, e, termine)
        hier, fremd = [], []
        for kennung, name in weg.items():
            dateien = _geloescht_aus(kennung)
            if not dateien & {_datei_kennung(tab.aktueller_pfad), ""}:
                (hier if dateien else fremd).append(name)
        for namen, auf_diesem in ((hier, True), (fremd, False)):
            if namen:
                QMessageBox.information(tab, "Nicht mehr im Web", _verschwunden_text(e, namen, auf_diesem))
        eigene_nicht_beachten(tab.conn, weg)
    except _UNBRAUCHBAR as fehler:  # nur ein Hinweis
        fehler_protokollieren(fehler)


def _hochladen(client, e: WebEinstellungen, kopie: str, upload_kennung: str) -> tuple[dict, str | None]:
    """Lädt die Kopie hoch und liefert den neuen Termin und den Hinweis des Servers auf einen zweiten."""
    eigenen_upload_merken(upload_kennung)  # vorher: Vielleicht kommt nur die Antwort nicht an
    termin, hinweis = client.veroeffentlichen(kopie, upload_kennung)
    # Container auf diesem Rechner: merken, dass hier noch nichts zu holen ist (Frage beim Stoppen).
    desktop_container.web_stand_merken(
        desktop_container.web_stand_lesen(e.adresse, e.fingerabdruck), str(termin["schema_name"]), nur_ohne_eintraege=True,
        adresse=e.adresse)
    return termin, hinweis


@_lesefehler_melden
def termin_veroeffentlichen(tab, verbindung: WebEinstellungen | None = None) -> None:
    """„Für die Richter veröffentlichen…“: konsistente Kopie der Termin-Datei hochladen und den Termin auf dem
    Server der Datei zuordnen. Steht er dort schon, wird vorher gefragt. `verbindung`: wie bei ergebnisse_aus_web_holen."""
    vergebene: list[int] = []
    veroeffentlicht: list[set[str]] = []
    davor, gemeldet = None, [""]  # was dieser Versuch zuletzt gemeldet hat, auch wenn derselbe Text schon vorher dastand

    def merken(text: str) -> None:
        gemeldet.append(text)

    tab.status_label.geaendert.connect(merken)
    try:
        davor = _uploads(tab.conn)
        veroeffentlicht.append(veroeffentlichte_termine(tab.conn))
        _veroeffentlichen(tab, verbindung, vergebene, veroeffentlicht)
    finally:
        tab.status_label.geaendert.disconnect(merken)
        # Vergebene Nummern bleiben auch nach „Abbrechen“ (UX-Test 28.12.2026): Das muss dastehen.
        if vergebene and davor is not None:
            with suppress(sqlite3.Error):
                if veroeffentlichte_termine(tab.conn) == veroeffentlicht[-1]:
                    # Ist ein Hochladen unbestätigt, kann der Termin trotzdem im Web stehen.
                    vorn = gemeldet[-1] or ("Nicht veröffentlicht." if _uploads(tab.conn) <= davor else "")
                    tab.status_label.setText(f"{vorn} {vergeben_satz(vergebene)}".strip())


def _uploads(conn) -> set[str]:
    """Nicht die Anzahl und nicht die Nummer: Alte Vormerkungen fallen beim Vormerken weg, und erkannte machen ihre Nummer wieder frei."""
    return {u.kennung for u in uploads_lesen(conn)}


def _veroeffentlichen(tab, verbindung: WebEinstellungen | None, vergebene: list[int], veroeffentlicht: list[set[str]]) -> None:
    """`veroeffentlicht`: hier kommt dazu, was schon vor diesem Versuch im Web stand. Ein früheres Hochladen ohne Bestätigung wird erst beim
    Laden der Terminliste erkannt (Prüfung 18)."""
    begonnen = verbindung or einstellungen_lesen()
    if not _vorbedingungen(tab, vorgang=VEROEFFENTLICHEN):
        return
    sitzung = _sitzung_beginnen(tab, begonnen)
    if sitzung is None or not _startnummern_geklaert(tab, vergebene):
        return
    e = sitzung.verbindung
    termine = _termine_laden(tab, e, sitzung)
    with suppress(sqlite3.Error):
        veroeffentlicht.append(veroeffentlichte_termine(tab.conn))
    if termine is None:
        return
    bekannt = zuordnung_lesen(e.adresse, tab.aktueller_pfad)
    vorhanden = _vorhandene(tab.conn, termine, bekannt)
    if not vorhanden:
        if _soll(tab, _VEROEFFENTLICHEN,
                    f"Termin „{_termin_titel(tab.conn)}“ für die Richter veröffentlichen?\n\n{_umfang_text(tab.conn)} "
                    f"An deinen Daten ändert sich dabei nichts.\n\n{_wo_text(e.adresse)}\n\n"
                    "Nach der Prüfung holst du die Ergebnisse mit „Ergebnisse der Richter holen…“ zurück.", "Veröffentlichen", weiter=True):
            _zusaetzlich_veroeffentlichen(tab, e, sitzung, 0)
        return
    alte = _ersetzbare(tab.conn, vorhanden)
    neues = _neues_in_anderen(tab, e, sitzung, termine, [t for t in vorhanden if t not in alte], bekannt)
    if neues is None:
        return
    wahl = _vorhandenen_klaeren(tab, e, vorhanden, alte, bekannt, neues)
    if wahl == "ersetzen":
        wahl = _ersetzen(tab, e, sitzung, [t["schema_name"] for t in alte])
    if wahl == "zusaetzlich":
        _zusaetzlich_veroeffentlichen(tab, e, sitzung, len(vorhanden), nur_eigene=len(_eigene(tab.conn, vorhanden)) == len(vorhanden))


def _hat_neues(conn, s: _Stand) -> bool:
    """Steht in diesem Web-Termin etwas, das die Datei noch nicht geholt hat?"""
    return bool(s.web.ungueltig) or neues_im_web(basis_lesen(conn).get(s.kennung), [ergebnis for _t, ergebnis in s.web.paare])


def _neuere(termine: list[dict] | None) -> dict[str, list[str]]:
    """Kennung eines Web-Termins -> Kennungen derer, die sicher später veröffentlicht sind. Ohne Angabe steht einer in keiner Liste."""
    wann = {}
    for t in termine or []:
        with suppress(TypeError, ValueError):
            zeit = datetime.datetime.fromisoformat(t.get("veroeffentlicht"))  # fehlt bei älteren Servern
            if t.get("kennung"):
                wann[t["kennung"]] = zeit.replace(tzinfo=zeit.tzinfo or datetime.timezone.utc)
    return {k: [n for n, spaeter in wann.items() if spaeter > zeit] for k, zeit in wann.items()}


def _anderes(conn, s: _Stand, termine: list[dict] | None) -> list[str]:
    """Was in diesem Web-Termin steht und in der Datei fehlt oder anders lautet, auch wenn es schon einmal geholt war: Vielleicht
    hat jemand den alten Wert aus einer Kopie zurückgeholt oder den Teilnehmer gelöscht. Ohne das, was ein Richter in einem neueren Web-Termin
    berichtigt hat und was von dort geholt ist."""
    return [a.text for a in nicht_in_der_datei(conn, s.web, _neuere(termine).get(s.kennung, ()))]


def _nichts_neues_text(conn, s: _Stand, termine: list[dict] | None) -> str:
    """Zu einem Web-Termin, in dem seit dem letzten Holen niemand etwas geändert hat."""
    anders = _anderes(conn, s, termine)
    return ("dort steht nichts Neues" if not anders else
            f"dort steht anderes als in deiner Datei, Holen ändert daran nichts ({'; '.join(gekuerzt(anders, _ANDERES_HOECHSTENS))})")


def _beleg_nachfuehren(conn, e: WebEinstellungen, s: _Stand, termine: list[dict] | None, vollstaendig: bool) -> str:
    """Hält für die Frage vor dem Stoppen und Löschen fest, ob dieser Web-Termin geholt ist: wenn das Holen vollständig war und dort nichts
    steht, was in der Datei fehlt oder anders lautet, oder wenn feststeht, dass die Datei nur am PC geänderte Werte behält und das Holen nichts
    mehr brächte. Liefert, ob dort etwas anderes steht: "", „bewusst“ oder „offen“."""
    try:
        anders = bewusst_abweichend(conn, s.web, _neuere(termine).get(s.kennung, ()))
    except (sqlite3.Error, ValueError) as fehler:  # im Zweifel nicht geholt
        fehler_protokollieren(fehler)
        anders = None
    if anders is None:
        desktop_container.web_stand_zuruecknehmen(s.container, s.schema, e.adresse)
        return "offen"
    if anders or vollstaendig:
        desktop_container.web_stand_merken(s.container, s.schema, adresse=e.adresse, abweichend=anders)
    return "bewusst" if anders else ""


#: So viele Unterschiede nennt `_nichts_neues_text`.
_ANDERES_HOECHSTENS = 5


def _unterschiede_festhalten(conn, e: WebEinstellungen, bericht: ImportBericht, geholt: list[_Stand], unveraendert: list[_Stand],
                             anders: dict[str, str], termine: list[dict] | None) -> None:
    """Nach dem Holen, für Web-Termine, in denen noch etwas anderes steht als in der Datei (`anders`: „offen“): Lief alles fehlerfrei und
    brächte ein weiteres Holen nichts mehr, ist nicht mehr „noch nicht geholt“ richtig, sondern „unklar“, und das lässt sich beim Stoppen
    bestätigen (Nacharbeit 21). Als geholt gilt der Termin damit nicht. Einer, in dem alles gleich ist, gilt auch dann als geholt, wenn nur aus
    einem anderen etwas nicht zuzuordnen war."""
    if bericht.fehler or bericht.widersprueche:
        return
    for s in [*geholt, *unveraendert]:
        if s.gewechselt:
            continue
        try:
            if s.schema not in anders:
                if not bericht.vollstaendig and s in geholt and holen_vorschau(conn, [s.web]).nichts_neues:
                    _beleg_nachfuehren(conn, e, s, termine, vollstaendig=True)
                continue
            if anders[s.schema] != "offen":
                continue
            genannt = [*bericht.nicht_zugeordnet, *bericht.nicht_zugeordnet_leer]
            if s in unveraendert:  # diese nennt der Bericht unter „Nicht dabei“
                genannt = anderes if len(anderes := _anderes(conn, s, termine)) <= _ANDERES_HOECHSTENS else []
            if nur_noch_unterschiede(conn, s.web, genannt):
                desktop_container.web_stand_unklar(s.container, s.schema, e.adresse)
        except (sqlite3.Error, ValueError) as fehler:  # dann bleibt es bei „noch nicht geholt“
            fehler_protokollieren(fehler)


def _neues_in_anderen(tab, e: WebEinstellungen, sitzung: _Sitzung, termine: list[dict], andere: list[dict],
                      gemerkt: str | None) -> dict[str, str] | None:
    """Für alle bekannten Termine, die beim Ersetzen stehen bleiben: Schema -> was dort steht, als Satz. None nach gemeldetem
    Fehler."""
    bekannt = _bekannte(tab.conn)
    fragen = [t["schema_name"] for t in andere
              if t.get("lesbar", True) and (t.get("kennung") in bekannt or t["schema_name"] == gemerkt)]
    if not fragen:
        return {}
    ok, staende = mit_web_anmeldung(
        tab, lambda client: _staende_laden(client, e, termine, fragen), "Die Terminliste wird geladen…", sitzung, abbrechbar=False)
    if not ok:
        return None
    try:
        return {s.schema: "Dort stehen Eintragungen, die noch nicht geholt sind" if _hat_neues(tab.conn, s) else
                _nichts_neues_text(tab.conn, s, termine).replace("dort", "Dort", 1) for s in staende}
    except ValueError as exc:
        QMessageBox.warning(tab, _VEROEFFENTLICHEN, str(exc))
        return None


def _vorhandenen_klaeren(tab, e: WebEinstellungen, vorhanden: list[dict], alte: list[dict], bekannt: str | None,
                         neues: dict[str, str]) -> str:
    """Der Termin steht schon im Web (UX-Test Container 25.12.2026, Marco: vorher fragen, dann ersetzen). `alte`: was
    „Erst Ergebnisse holen, dann ersetzen“ ablöst (_ersetzbare), `neues`: siehe _neues_in_anderen."""
    knoepfe = [("abbrechen", "Abbrechen"), ("zusaetzlich", "Zusätzlich veröffentlichen")]
    ersetzen = ("ersetzen", "Erst Ergebnisse holen, dann ersetzen")
    wann, wo = _wann(vorhanden), _in_welcher(e.adresse)
    # Gemerkt ist auch ein Termin, aus dem nur geholt wurde, und der Nachweis steht auch in einer Kopie der Datei: nur beides zählt.
    eigener = vorhanden[0]["schema_name"] == bekannt and bool(_eigene(tab.conn, vorhanden[:1]))

    def liste(termine: list[dict]) -> str:
        return "\n".join(f"- {_servertermin_name(t)}, {_teilnehmerzahl(t)}"
                         + (f", {wann[t['schema_name']]}" if len(vorhanden) > 1 or not eigener else "")
                         + (f". {neues[t['schema_name']]}" if t["schema_name"] in neues else "") for t in termine)

    def bleibt(titel: str, termine: list[dict], grund: tuple[str, str]) -> str:
        """Eine Gruppe von Terminen, die das Programm nicht anrührt; `grund` für einen und für mehrere."""
        einer = len(termine) == 1
        return (f"\n\n{titel}:\n{liste(termine)}\n\n{'Diesen Termin' if einer else 'Diese Termine'} löscht das Programm nicht. "
                f"{grund[not einer]}") if termine else ""

    if len(vorhanden) > 1 or (not alte and vorhanden[0].get("lesbar", True)):
        eigene, veranstaltung, uebrige = veroeffentlichte_termine(tab.conn), get_veranstaltung(tab.conn), [t for t in vorhanden if t not in alte]
        unlesbar = [t for t in uebrige if not t.get("lesbar", True)]
        frueher = [t for t in _von_hier(uebrige, eigene) if t not in unlesbar and not _passt(veranstaltung, t)]
        text = f"{wo[0].upper()}{wo[1:]} " + ("steht zu dieser Datei schon ein Termin." if len(vorhanden) == 1 else
                                             f"stehen zu dieser Datei schon {len(vorhanden)} Termine.")
        ablauf = ("Beim Ersetzen holt das Programm zuerst die Ergebnisse der Richter{} in deine Datei. Dann lädt es den neuen Stand "
                  "hoch. Einen alten Termin löscht es erst, wenn der neue vollständig im Web steht, und nur, wenn dort seit dem Holen "
                  "niemand etwas eingetragen hat.")
        if alte:
            text += (f"\n\nAus dieser Datei veröffentlicht:\n{liste(alte)}\n\n"
                     + ablauf.format("" if len(alte) == 1 else " aus diesen Terminen"))
        if frueher:
            einer = len(frueher) == 1
            text += (f"\n\nFrüher aus dieser Datei veröffentlicht, mit anderem Verein oder Datum:\n{liste(frueher)}\n\n"
                     f"{'' if alte else ablauf.format('') + ' '}Vielleicht {'gehört er' if einer else 'gehören sie'} zu einer früheren "
                     f"Prüfung. Bevor das Programm {'ihn' if einer else 'einen davon'} löscht, fragt es dich noch einmal.")
        text += bleibt("Außerdem im Web" if alte or frueher else "Im Web", [t for t in uebrige if t not in unlesbar and t not in frueher], (
            "Es kann nicht belegen, dass du ihn auf diesem Rechner aus dieser Datei veröffentlicht hast. Er kann von einem anderen "
            "Rechner stammen. Nach einer Neuinstallation fehlt der Nachweis auch für eigene Termine. Ergebnisse holen kannst du daraus "
            "trotzdem. Wird er nicht mehr gebraucht, lösch ihn in der Web-Version unter „Termine verwalten“.",
            "Es kann nicht belegen, dass du sie auf diesem Rechner aus dieser Datei veröffentlicht hast. Sie können von einem anderen "
            "Rechner stammen. Nach einer Neuinstallation fehlt der Nachweis auch für eigene Termine. Ergebnisse holen kannst du daraus "
            "trotzdem. Werden sie nicht mehr gebraucht, lösch sie in der Web-Version unter „Termine verwalten“."))
        text += bleibt("Auf dem Server nicht lesbar", unlesbar, (
            "Ob dort etwas eingetragen ist, kann es nicht feststellen.",) * 2)
        if alte or frueher:
            text += (f"\n\n{_umfang_text(tab.conn)}\n\nSag den Richtern kurz Bescheid: Wer gerade etwas einträgt, soll vorher "
                     "speichern.")
        return _gewaehlt(
            tab, "Schon veröffentlicht",
            text + "\n\nBei „Zusätzlich veröffentlichen“ sehen die Richter noch einen Termin mehr.",
            [*knoepfe, *([ersetzen] if alte or frueher else [])], warnung=not alte, vorgabe="ersetzen" if alte else "abbrechen")
    if not vorhanden[0].get("lesbar", True):
        return _gewaehlt(
            tab, "Schon veröffentlicht",
            f"Dieser Termin steht schon {wo}. Er lässt sich dort aber nicht mehr lesen, deshalb kann das Programm nichts holen und "
            "ihn nicht ersetzen.", knoepfe, warnung=True, vorgabe="abbrechen")
    return _gewaehlt(
        tab, "Schon veröffentlicht",
        f"Dieser Termin steht schon {wo}:\n{liste(vorhanden)}\n\n"
        + ("" if eigener else "Er kann von einem anderen Rechner stammen: Das Programm kann nicht belegen, dass du ihn hier aus dieser "
           "Datei veröffentlicht hast. Ersetze ihn nur, wenn du sicher bist, dass er zu dieser Datei gehört. Beim Ersetzen wird er "
           "gelöscht." + ("" if "veröffentlicht am" in wann[vorhanden[0]["schema_name"]] else " Wann er veröffentlicht wurde, sagt diese "
                          "Web-Version nicht.") + "\n\n") +
        "Beim Ersetzen holt das Programm zuerst die Ergebnisse der Richter in deine Datei. Dann lädt es den neuen Stand hoch. "
        "Den alten Termin löscht es erst, wenn der neue vollständig im Web steht und bis dahin niemand mehr etwas eingetragen "
        f"hat.\n\n{_umfang_text(tab.conn)}\n\n"
        "Sag den Richtern kurz Bescheid: Wer gerade etwas einträgt, soll vorher speichern.\n\n"
        "Bei „Zusätzlich veröffentlichen“ sehen die Richter danach zwei Termine.",
        [*knoepfe, ersetzen], warnung=not eigener, vorgabe="ersetzen" if eigener else "abbrechen")


def _zusaetzlich_veroeffentlichen(tab, e: WebEinstellungen, sitzung: _Sitzung, schon_da: int, nur_eigene: bool = False,
                                  stehen: list[str] = ()) -> None:
    """Lädt den Termin als neuen hoch, ohne einen vorhandenen (`schon_da` Stück) anzurühren. `nur_eigene`: Beim nächsten Mal
    lassen sich alle zusammen ersetzen. `stehen`: frühere Termine, die beim Ersetzen stehen bleiben, als Zeilen."""
    with tempfile.TemporaryDirectory(prefix="shs_web_", ignore_cleanup_errors=True) as ordner:
        kopie = os.path.join(ordner, "termin.sqlite")
        upload = _kopie_zum_hochladen(tab, kopie)
        if upload is None:
            return
        begonnen = []  # je Versuch der Fehler, sonst None

        def hochladen(client):
            begonnen.append(None)
            try:
                termin, hinweis = _hochladen(client, e, kopie, upload.kennung)
            except web_sync.WebFehler as fehler:
                begonnen[-1] = fehler
                raise
            stand = None
            with suppress(web_sync.WebFehler):  # klappt es nicht, holt es `_uploads_zuordnen` nach
                stand = next(iter(_staende_laden(client, e, [termin], [str(termin["schema_name"])])), None)
            return termin, hinweis, stand

        ok, antwort = mit_web_anmeldung(
            tab, hochladen, "Der Termin wird hochgeladen. Bitte nicht abbrechen…", sitzung, abbrechbar=False)
    if not ok:
        if not begonnen or _abgelehnt(begonnen[-1]):
            with suppress(sqlite3.Error):
                upload_vergessen(tab.conn, upload.id)
        if begonnen:
            tab.unbestaetigt_auf = e.adresse
            tab.status_label.setText(
                "Das Veröffentlichen wurde nicht bestätigt. Vielleicht steht der Termin trotzdem im Web. Versuch es noch "
                "einmal: Steht er schon dort, fragt das Programm vorher.")
        return
    termin, hinweis, stand = antwort
    zuordnung_speichern(e.adresse, tab.aktueller_pfad, termin["schema_name"])
    _upload_abschliessen(tab, e, upload, stand)
    ersatz_vergessen(e.adresse, tab.aktueller_pfad)
    tab.unbestaetigt_auf = None
    zahl = termin.get("anzahl_teilnehmer")
    meldung = f"Der Termin ist veröffentlicht{'' if zahl is None else f' ({zahl} Teilnehmer)'}. {_richter_koennen_text(e.adresse)}"
    if stehen:
        meldung += f"{_steht_noch_text(stehen)}\n\nSag den Richtern, dass sie in dem neuen eintragen sollen."
    elif schon_da:
        meldung += (f"\n\nIm Web stehen jetzt {schon_da + 1} Termine zu dieser Datei. Sag den Richtern, dass sie in dem neuen "
                    "eintragen sollen. "
                    + ("Beim Holen nimmt das Programm alle zusammen. Veröffentlichst du später noch einmal, kann es sie wieder "
                       "durch einen einzigen ersetzen." if nur_eigene else
                       "Beim Holen nimmt das Programm den neuen und fragt, wo es nicht sicher ist, ob ein Termin dazugehört."))
    elif hinweis:  # erst zwischen Terminliste und Hochladen dazugekommen, oder die Vorprüfung erkannte ihn nicht
        meldung += f"\n\n{hinweis}"
    tab.status_label.setText("Für die Richter veröffentlicht.")
    (QMessageBox.warning if schon_da or hinweis else QMessageBox.information)(tab, "Veröffentlicht", meldung)


# --- Den Termin im Web ersetzen (Marco 25. und 26.12.2026) ----------------------------------------
#
# Reihenfolge: aus allen alten holen, neu hochladen, nachsehen, jeden alten einzeln löschen. Ein alter geht nur, wenn sein Stand
# noch der geholte ist; das prüft der Server in derselben Transaktion, in der er löscht. Bis das erste Löschen bestätigt ist,
# bleibt der bisher gemerkte der gemerkte Termin, der neue steht nur als `ersatz_speichern` daneben. Danach gilt der neue: Nur in
# ihm steht noch alles. Hat jemand inzwischen in einem alten eingetragen, bleibt dieser. Ist dann noch keiner gelöscht, ist der
# neue überflüssig und wird wieder entfernt. Sonst stehen mehrere da, und der nächste Anlauf ersetzt sie alle zusammen; dank der
# Vergleichsbasis (db_web_basis) zählt beim Holen aus jedem nur, was dort seit dem Hochladen geändert wurde.
#
# Mehrere auf einmal ersetzt das Programm nur, wenn dieser Rechner sie nachweislich aus dieser Datei veröffentlicht hat
# (_ersetzbare). Einen solchen mit anderem Verein oder Datum löscht es im selben Ablauf nur nach einer eigenen Frage und nur, wenn alles daraus und alle seine
# Teilnehmer in der Datei stehen (_fruehere_klaeren): Die Datei kann weiterverwendet sein. Alle anderen nennt es nur; steht in einem bekannten davon etwas, das nicht geholt ist, fragt es
# vorher (_mitholen).

@dataclass
class _Ersetzung:
    """Wie weit das Ersetzen kam. `ausgang`: „fertig“, „nicht_hochgeladen“, „hochladen_unklar“, „nicht_geprueft“,
    „loeschen_unklar“, „geaendert“ (alle alten noch da, neuer wieder entfernt), „teilweise“ (nur geänderte alte noch da) oder
    „beide“ (alle alten noch da, neuer nicht entfernt)."""

    offen: list[_Stand]  # die alten Termine, die noch im Web stehen, wie sie geholt wurden
    ausgang: str = "nicht_hochgeladen"
    neu: str | None = None
    stand: _Stand | None = None  # der neue Termin, wie er nach dem Hochladen im Web stand
    fehler: web_sync.WebFehler | None = None
    geloescht: list[_Stand] = field(default_factory=list)


def _starter_zaehlen(paare) -> Counter:
    """Die Starter samt eingetragenen Werten aus (Teilnehmer, Ergebnis), zum Vergleich von Datei und Web. Skizzen zählen
    nicht: Eine, die nicht zur Leistungsklasse passt, wird beim Veröffentlichen nicht übertragen."""
    felder = ("startnummer", "nachname", "vorname", "rufname_hund", "art", "stufe", "disziplin")
    return Counter((*(t.get(f) for f in felder), *(w for w in eingetragene_werte(ergebnis or {}) if not w.startswith("Skizze ")))
                   for t, ergebnis in paare)


def _geprueft_loeschen(client, lauf: _Ersetzung, alt: _Stand, pfad: str) -> bool | None:
    """Gibt es den alten Termin nicht mehr? False: Er wurde seit dem Holen geändert und steht noch da. None: nicht bestätigt."""
    _loeschen_merken(alt.kennung, pfad)
    for _versuch in range(3):
        try:
            return client.loesche_wenn_unveraendert(alt.schema, alt.pruefwert)
        except web_sync.WebFehler as fehler:
            lauf.fehler = fehler
            if getattr(fehler, "status", None) != 503:  # 503: Dort wird gerade gespeichert
                break
            time.sleep(1)
    with suppress(web_sync.WebFehler):
        if alt.schema not in {t["schema_name"] for t in client.termine()}:
            return True
    return None


def _alte_loeschen(client, lauf: _Ersetzung, e: WebEinstellungen, pfad: str) -> _Ersetzung:
    """Letzter Schritt; lässt sich nach „loeschen_unklar“ gefahrlos wiederholen. Der gemerkte Termin steht vorn: Bricht das
    Programm danach ab, erkennt es am fehlenden, dass der neue gilt."""
    for alt in list(lauf.offen):
        weg = _geprueft_loeschen(client, lauf, alt, pfad)
        if weg is None:
            lauf.ausgang = "loeschen_unklar"  # der neue bleibt: Kommt das Löschen verspätet an, wäre sonst keiner mehr da
            return lauf
        if weg:
            zuordnung_speichern(e.adresse, pfad, lauf.neu)
            ersatz_vergessen(e.adresse, pfad)
            lauf.offen.remove(alt)
            lauf.geloescht.append(alt)
    if lauf.geloescht:
        lauf.ausgang = "teilweise" if lauf.offen else "fertig"
        return lauf
    lauf.ausgang = "beide"
    with suppress(web_sync.WebFehler):
        if client.loesche_wenn_unveraendert(lauf.neu, lauf.stand.pruefwert):
            ersatz_vergessen(e.adresse, pfad)
            lauf.ausgang = "geaendert"
    return lauf


def _neuen_hochladen_und_alte_loeschen(client, e: WebEinstellungen, pfad: str, kopie: str, starter,
                                       alte: list[_Stand], upload_kennung: str) -> _Ersetzung:
    """Läuft im Hintergrund. Vor dem Hochladen gemeldete Fehler gehen an den Aufrufer, danach stehen sie im Ergebnis."""
    client.termine()  # Anmeldung und Verbindung prüfen, solange noch nichts geschehen ist
    ersatz_speichern(e.adresse, pfad, upload_kennung)
    lauf = _Ersetzung(list(alte))
    try:
        termin = _hochladen(client, e, kopie, upload_kennung)[0]
    except web_sync.WebFehler as fehler:
        lauf.fehler = fehler
        try:  # Vielleicht ist er angelegt, und nur die Antwort kam nicht an. Ob er vollständig ist, zeigt der nächste Schritt.
            termin = next((t for t in client.termine() if t.get("upload_kennung") == upload_kennung), None)
        except web_sync.WebFehler:
            lauf.ausgang = "hochladen_unklar"
            return lauf
        if termin is None:
            return lauf
    lauf.neu, lauf.ausgang = termin["schema_name"], "nicht_geprueft"
    try:
        lauf.stand = next(iter(_staende_laden(client, e, [termin], [lauf.neu])), None)
        gleich = lauf.stand is not None and _starter_zaehlen((t, t.get("ergebnis")) for t in lauf.stand.liste) == starter
    except (web_sync.WebFehler, AttributeError, TypeError) as fehler:
        lauf.fehler = fehler if isinstance(fehler, web_sync.WebFehler) else None
        return lauf
    if not gleich or not lauf.stand.pruefwert or termin.get("upload_kennung") != upload_kennung:
        return lauf
    lauf.fehler = None
    return _alte_loeschen(client, lauf, e, pfad)


def _ersetzen(tab, e: WebEinstellungen, sitzung: _Sitzung, alte: list[str]) -> str:
    """„Erst Ergebnisse holen, dann ersetzen“ für die Termine `alte` (Schemata, der gemerkte vorn; leer, wenn nur frühere mit
    anderem Verein oder Datum da sind). Liefert „zusaetzlich“, wenn der Nutzer das stattdessen will."""
    pfad = tab.aktueller_pfad
    gilt = "Im Web gilt weiter der bisherige Termin." if len(alte) <= 1 else "Im Web stehen weiter die bisherigen Termine."
    anders: list[Abweichung] = []  # was in schon gelöschten Terminen anders stand als in der Datei
    behalten: dict[str, str] = {}  # „Stehen lassen“: Schema -> Prüfwert, für den das gilt
    while True:
        # Das Holen lädt die Eingabetabelle neu; was dort noch offen ist, vorher klären.
        geholt = _holen(tab, e, sitzung, alte[0] if alte else None, ersetzen=alte) if _vorbedingungen(
            tab, ohne_speichern="holt die Ergebnisse der Richter,") else None
        if geholt is None:
            tab.status_label.setText(f"Nicht ersetzt. {gilt}")
            return "abbrechen"
        if geholt.staende:
            sitzung.geschehen = f"Die geholten Ergebnisse stehen in deiner Datei. {gilt}"
        hindernis = _hindernis_text(geholt)
        if hindernis:
            wahl = _gewaehlt(
                tab, "Nicht ersetzt", f"{hindernis}\n\nIm Web ist deshalb nichts gelöscht, und es ist noch nichts hochgeladen. Bei "
                "„Zusätzlich veröffentlichen“ sehen die Richter danach einen Termin mehr.",
                [("abbrechen", "Abbrechen"), ("zusaetzlich", "Zusätzlich veröffentlichen")], warnung=True, vorgabe="abbrechen")
            if wahl == "abbrechen":
                tab.status_label.setText(f"Ergebnisse geholt, aber nicht ersetzt. {gilt}")
            return wahl
        abzuloesen = [s for s in geholt.staende if s.schema in alte]  # geholt ist vielleicht auch aus anderen, die bleiben
        fehlt, abgeloest = abweichungen_zum_web(
            tab.conn, [s.web for s in abzuloesen], [s.web for s in geholt.staende if s not in abzuloesen], geholt.geklaert)
        # Steht der Wert der Datei in einem anderen der Termine, hat ihn dort ein Richter berichtigt. Kam er aus einer Kopie zurück, ist
        # vielleicht der andere der spätere (Marco 27.12.2026).
        aus_kopie = web_beleg.aus_kopie_lesen(tab.conn)
        nur_dort = [a.text for a in [*fehlt, *(a for a in abgeloest if aus_kopie is None or a.ziel_id in aus_kopie)]]
        if nur_dort and _gewaehlt(
                tab, "Im Web steht etwas anderes",
                "Diese Werte aus dem Web stehen in deiner Datei nicht oder anders. Beim Ersetzen gilt deine Datei, danach gibt es "
                "sie nicht mehr:\n"
                + "\n".join(f"- {z}" for z in nur_dort) + _status_nur_hier_text(tab.conn, abzuloesen)
                + "\n\nHast du sie am PC selbst geändert, ist alles in Ordnung. Sonst brich ab und trag die richtigen Werte unter "
                "„Ergebnisse eintragen“ ein. Dann veröffentliche noch einmal.",
                [("abbrechen", "Abbrechen"), ("weiter", "Meine Werte gelten, ersetzen")], warnung=True,
                vorgabe="abbrechen") != "weiter":
            tab.status_label.setText(f"Ergebnisse geholt, aber nicht ersetzt. {gilt}")
            return "abbrechen"
        try:
            fruehere = _fruehere_klaeren(tab, geholt, behalten)
        except ValueError as exc:
            QMessageBox.warning(tab, _VEROEFFENTLICHEN, str(exc))
            return "abbrechen"
        abzuloesen += fruehere
        if not abzuloesen:  # nichts zu löschen: der neue kommt einfach dazu
            _zusaetzlich_veroeffentlichen(tab, e, sitzung, 0, stehen=list(geholt.uebrige.values()))
            return "fertig"
        # Was mit den alten verschwindet, obwohl in der Datei etwas anderes gilt: für die Schlussmeldung
        abweichend = {s.schema: [a for teil in abweichungen_zum_web(tab.conn, [s.web]) for a in teil] for s in abzuloesen}
        ergebnisse = ergebnisse_je_teilnehmer(tab.conn)
        starter = _starter_zaehlen((t, ergebnisse.get(t["id"])) for t in list_teilnehmer(tab.conn, nur_teilnehmende=True))
        with tempfile.TemporaryDirectory(prefix="shs_web_", ignore_cleanup_errors=True) as ordner:
            kopie = os.path.join(ordner, "termin.sqlite")
            lauf, upload, begonnen = None, _kopie_zum_hochladen(tab, kopie), []
            if upload is not None:
                lauf = mit_web_anmeldung(
                    tab, lambda client: begonnen.append(True) or _neuen_hochladen_und_alte_loeschen(  # noqa: B023 - läuft sofort
                        client, e, pfad, kopie, starter, abzuloesen, upload.kennung),
                    "Der Termin wird ersetzt. Bitte nicht abbrechen…", sitzung, abbrechbar=False)[1]
        if lauf is None:  # der Fehler ist gemeldet
            if upload is not None and not begonnen:
                with suppress(sqlite3.Error):
                    upload_vergessen(tab.conn, upload.id)
            tab.status_label.setText(f"Ergebnisse geholt, aber nicht ersetzt. {gilt}")
            return "abbrechen"
        sitzung.geschehen = ("Der neue Termin steht im Web. Ob alle bisherigen gelöscht sind, ist offen. Die geholten Ergebnisse stehen "
                             "in deiner Datei.")
        while lauf.ausgang == "loeschen_unklar" and _gewaehlt(
                tab, "Noch nicht fertig",
                "Der neue Termin steht im Web. Ob " + ("der bisherige schon gelöscht ist" if len(lauf.offen) == 1 else
                                                       "die bisherigen schon gelöscht sind") + ", hat der Server nicht bestätigt.\n\n"
                "Verloren ist nichts: Was du geholt hast, steht in deiner Datei. Einen Termin, in dem danach noch jemand etwas "
                "eingetragen hat, löscht der Server nicht.\n\n"
                + (lauf.fehler.meldung if lauf.fehler else ""),
                [("abbrechen", "Später"), ("nochmal", "Noch einmal versuchen")], warnung=True) == "nochmal":
            lauf = mit_web_anmeldung(
                tab, lambda client: _alte_loeschen(client, lauf, e, pfad),  # noqa: B023
                "Der bisherige Termin wird gelöscht…", sitzung, abbrechbar=False)[1] or lauf
        if lauf.ausgang == "geaendert" or (lauf.ausgang == "nicht_hochgeladen" and _abgelehnt(lauf.fehler)):
            with suppress(sqlite3.Error):
                upload_vergessen(tab.conn, upload.id)
            ersatz_vergessen(e.adresse, pfad)
        else:
            _upload_abschliessen(tab, e, upload, lauf.stand)
        for alt in lauf.geloescht:
            _basis_vergessen(tab, alt.kennung)
            anders += abweichend[alt.schema]
        if lauf.ausgang not in ("geaendert", "teilweise"):
            _ersetzt_melden(tab, e, lauf, geholt.uebrige, _anders_zeilen(tab.conn, anders), nur_gewollt=geholt.uebrige.keys() <= behalten.keys())
            return "fertig"
        if lauf.ausgang == "teilweise":
            text = ("Während des Ersetzens hat ein Richter noch in einem bisherigen Termin etwas eingetragen. Deshalb hat das "
                    f"Programm {'ihn' if len(lauf.offen) == 1 else 'diese Termine'} nicht gelöscht:\n"
                    + "\n".join(f"- {_servertermin_name(s.termin or {})}, {s.wann}" for s in lauf.offen)
                    + "\n\nDer neue Termin steht auch im Web, er gilt ab jetzt." + _anders_text(_anders_zeilen(tab.conn, anders)))
            alte = [lauf.neu, *(s.schema for s in lauf.offen if s not in fruehere)]  # nach den früheren fragt es neu
            gilt = "Im Web stehen jetzt mehrere Termine."
        else:
            einer = len(abzuloesen) == 1
            text = ("Während des Ersetzens hat ein Richter im bisherigen Termin etwas eingetragen. Deshalb "
                    + ("ist der bisherige Termin noch im Web und gilt weiter." if einer else "sind die bisherigen Termine noch im Web.")
                    + " Den neuen hat das Programm wieder entfernt.")
        sitzung.geschehen = f"Die geholten Ergebnisse stehen in deiner Datei. {gilt}"
        if _gewaehlt(
                tab, "Inzwischen wurde etwas eingetragen",
                f"{text}\n\nVerloren ist nichts. Sag den Richtern Bescheid, dass sie kurz warten, und versuch es noch einmal.",
                [("abbrechen", "Später"), ("nochmal", "Noch einmal holen und ersetzen")], warnung=True) != "nochmal":
            tab.status_label.setText(f"Nicht vollständig ersetzt, im Web kam etwas dazu. {gilt}" if lauf.geloescht else
                                     f"Nicht ersetzt, im Web kam etwas dazu. {gilt}")
            return "abbrechen"


def _fruehere_klaeren(tab, geholt: _Geholt, behalten: dict[str, str]) -> list[_Stand]:
    """Welche früheren Termine aus dieser Datei, mit anderem Verein oder Datum, nach dem Hochladen gelöscht werden (Marco 26.12.2026).
    Nur nach einem Ja für jeden einzelnen und nur, wenn dort nichts steht, was der Datei fehlt. Bei allen anderen steht der Grund
    danach in `geholt.uebrige`."""
    loeschen, eigene = [], eigene_termine(tab.conn)
    for s in geholt.fruehere:
        if s.kennung not in eigene:
            continue
        name = f"{_servertermin_name(s.termin)}, {s.wann}"
        if not _von_hier([s.termin], eigene):
            geholt.uebrige[s.schema] = f"{name}: nicht gelöscht, denn er kann von einem anderen Rechner stammen"
            continue
        _passende, fremd = teilnehmer_vergleichen(tab.conn, s.web)
        if fremd or not s.liste or not s.pruefwert:
            grund = ("dort steht kein Teilnehmer" if not s.liste else
                     "die Web-Version ist älter als dieses Programm" if not fremd else
                     f"{len(fremd)} von {len(s.liste)} Teilnehmern dort {'steht' if len(fremd) == 1 else 'stehen'} nicht mit "
                     "gleichem Namen und Hund in deiner Datei")
            geholt.uebrige[s.schema] = f"{name}: nicht gelöscht, denn {grund}"
            continue
        if behalten.get(s.schema) != s.pruefwert:
            behalten.pop(s.schema, None)
            zeilen = [z for teil in unterschiede_zum_web(tab.conn, [s.web]) for z in teil]
            wahl = _gewaehlt(
                tab, "Früheren Termin löschen?",
                "Diesen Termin hast du früher aus dieser Datei veröffentlicht, mit anderem Verein oder Datum.\n\n"
                f"Im Web: {name}\nDeine Datei: {_termin_titel(tab.conn)}\n\n"
                + ("Diese Werte lauten in deiner Datei anders. Nach dem Löschen gibt es die aus dem Web nicht mehr:\n"
                   + "\n".join(f"- {z}" for z in zeilen) if zeilen else
                   "Alles, was dort eingetragen ist, steht in deiner Datei.")
                + "\n\nHast du die Datei weiterverwendet, kann er zu einer früheren Prüfung gehören. Lass ihn dann stehen: Löschen "
                "lässt sich nicht rückgängig machen.\n\n"
                "Sonst löscht das Programm ihn, sobald der neue Stand vollständig im Web steht, und nur, wenn bis dahin niemand dort "
                "etwas einträgt.",
                [("abbrechen", "Stehen lassen"), ("loeschen", "Im Web löschen")], warnung=True, vorgabe="abbrechen")
            if wahl == "loeschen":
                geholt.uebrige.pop(s.schema, None)
                loeschen.append(s)
                continue
            behalten[s.schema] = s.pruefwert
        geholt.uebrige[s.schema] = f"{name}: bleibt stehen, wie du wolltest"
    return loeschen


def _steht_noch_text(zeilen: list[str]) -> str:
    return "\n\nAußerdem steht im Web noch:\n" + "\n".join(f"- {z}" for z in zeilen) if zeilen else ""


def _status_nur_hier_text(conn, staende: list[_Stand]) -> str:
    zeilen = status_nur_hier(conn, [s.web for s in staende])
    return ("\n\nDisqualifikation und Abbruch, die nur in deiner Datei stehen, gelten nach dem Ersetzen auch im Web:\n"
            + "\n".join(f"- {z}" for z in zeilen)) if zeilen else ""


def _hindernis_text(geholt: _Geholt) -> str:
    """Warum der bisherige Web-Termin nicht gelöscht werden darf; "" = er darf."""
    bericht = geholt.bericht
    if bericht.widersprueche:
        return ("In den bisherigen Web-Terminen steht Verschiedenes. Welcher Wert gilt, kann das Programm nicht wissen:\n"
                + "\n".join(f"- {z}" for z in bericht.widersprueche)
                + "\n\nTrag unter „Ergebnisse eintragen“ den richtigen Wert ein und klick dann noch einmal auf „Für die Richter "
                "veröffentlichen…“. Das Programm fragt dich, ob dein Wert gilt, und macht danach weiter.")
    if bericht.nicht_zugeordnet or bericht.fehler:
        return ("Nicht alles aus dem Web ist in deiner Datei angekommen. Nur dort steht noch:\n"
                + "\n".join(f"- {z}" for z in [*bericht.nicht_zugeordnet, *bericht.fehler])
                + "\n\nTrag sie von Hand nach, wenn du sie brauchst.")
    if any(s.liste for s in geholt.staende) and not (bericht.aktualisiert or bericht.unveraendert or bericht.passende):
        return "Kein Teilnehmer des Web-Termins steht in deiner Datei. Er gehört wohl zu einer anderen Datei."
    if not all(s.pruefwert for s in geholt.staende):
        return ("Die Web-Version auf dem Server ist älter als dieses Programm. Sie kann nicht prüfen, ob beim Ersetzen noch "
                "jemand etwas einträgt.")
    return ""


def _anders_zeilen(conn, anders: list[Abweichung]) -> list[str]:
    """Erst für die Meldung mit dem Wert aus der Datei: „Noch einmal holen und ersetzen“ kann ihn seither geändert haben."""
    try:
        return abweichungen_text(conn, anders)
    except (*_UNBRAUCHBAR, LookupError) as fehler:  # gelöscht ist schon; die Meldung darf daran nicht scheitern
        fehler_protokollieren(fehler)
        return list(dict.fromkeys(a.text for a in anders))


def _anders_text(zeilen: list[str]) -> str:
    return ("\n\nDiese Werte standen dort anders als in deiner Datei. Es gilt der Wert hinter „hier“, den aus dem Web gibt es nicht "
            "mehr:\n" + "\n".join(f"- {z}" for z in zeilen)) if zeilen else ""


def _ersetzt_melden(tab, e: WebEinstellungen, lauf: _Ersetzung, uebrige: dict[str, str], anders: list[str],
                    nur_gewollt: bool) -> None:
    """Sagt nach dem Ersetzen, was jetzt im Web gilt und welche bekannten Termine (`uebrige`) dort noch stehen. `nur_gewollt`: Alle
    hat der Nutzer bewusst stehen lassen."""
    if lauf.ausgang == "fertig":
        tab.unbestaetigt_auf = None
        tab.status_label.setText("Termin im Web ersetzt.")
        text = (
            "Im Web steht jetzt der neue Stand, "
            + ("der alte Termin ist gelöscht. Seine" if len(lauf.geloescht) == 1 else
               f"die {len(lauf.geloescht)} alten Termine sind gelöscht. Ihre")
            + (" übrigen" if anders else "") + " Ergebnisse sind in deiner Datei und im neuen Termin."
            + _anders_text(anders)
            + ("" if nur_gewollt else "\n\nDas Programm hat nicht alles ersetzt.")
            + _steht_noch_text(list(uebrige.values()))
            + f"\n\n{_richter_koennen_text(e.adresse)}")
        if anders:  # so lang, wie die Notizen darin sind: Der Text muss rollen
            _ausfuehren(RollMeldung(tab, "Termin ersetzt", text, [("ok", "OK")]))
        else:
            QMessageBox.information(tab, "Termin ersetzt", text)
        return
    grund = f"\n\n{lauf.fehler.meldung}" if lauf.fehler else ""
    einer = len(lauf.offen) + len(lauf.geloescht) == 1
    gilt = "Es gilt weiter der bisherige." if einer else "Die bisherigen stehen weiter dort."
    text = {
        "nicht_hochgeladen": f"Der neue Termin ließ sich nicht hochladen. {gilt}",
        "hochladen_unklar": f"Ob der neue Termin im Web angekommen ist, hat der Server nicht bestätigt. {gilt} Vielleicht sehen die "
                            "Richter jetzt einen Termin mehr.",
        "nicht_geprueft": "Der neue Termin steht im Web, ließ sich aber nicht vollständig prüfen. Das Programm hat deshalb nichts "
                          f"gelöscht. {gilt} Die Richter sehen jetzt einen Termin mehr.",
        "loeschen_unklar": "Der neue Termin steht im Web. Ob " + ("der bisherige schon gelöscht ist" if len(lauf.offen) == 1 else
                                                                  "die bisherigen schon gelöscht sind") + ", ist offen.",
        "beide": f"Im bisherigen Termin hat ein Richter inzwischen etwas eingetragen, deshalb ist nichts gelöscht. {gilt} Der neue "
                 "ließ sich nicht wieder entfernen, vielleicht hat auch dort schon jemand eingetragen. Die Richter sehen jetzt "
                 "mehrere Termine.",
    }[lauf.ausgang]
    weiter = {"nicht_hochgeladen": "Versuch es später noch einmal."}.get(
        lauf.ausgang, "Klick noch einmal auf „Für die Richter veröffentlichen…“: Das Programm sieht nach, was im Web steht, und "
                      "fragt, wie es weitergeht.")
    tab.status_label.setText(text)
    QMessageBox.warning(tab, "Nicht vollständig ersetzt",
                        f"{text}\n\nVerloren ist nichts: Die geholten Ergebnisse stehen in deiner Datei. {weiter}{grund}")


def _termin_waehlen(tab, termine: list[dict], frage: str = "Dieser Termin-Datei ist noch kein Termin auf dem Server "
                    "zugeordnet. Welcher ist es?", vorgabe: str | None = None) -> dict | None:
    """Auswahl des Servertermins, wenn die Datei noch keinem zugeordnet ist oder mehrere passen (`vorgabe`: Schema)."""
    if not termine:
        QMessageBox.information(tab, _HOLEN, "Auf dem Server ist kein Termin veröffentlicht.")
        return None
    # Nicht lesbare Termine nur nennen, nicht zur Wahl stellen; ein älterer Server schickt die Angabe nicht mit.
    wann = _wann(termine)
    unlesbar = [wann[t["schema_name"]] for t in termine if not t.get("lesbar", True)]
    termine = [t for t in termine if t.get("lesbar", True)]
    hinweis = (f"\n\nAuf dem Server nicht lesbar und deshalb nicht wählbar: {', '.join(unlesbar[:5])}"
               f"{f' und {len(unlesbar) - 5} weitere' if len(unlesbar) > 5 else ''}.") if unlesbar else ""
    if not termine:
        QMessageBox.warning(tab, _HOLEN,
                            "Auf dem Server gibt es keinen Termin, der sich lesen lässt." + hinweis)
        return None
    v = get_veranstaltung(tab.conn) or {}
    namen, vorbelegt = [], 0
    for i, t in enumerate(termine):
        # Der Zeitpunkt unterscheidet gleichnamige Termine; der Name ohne ihn steht in der Rückfrage.
        namen.append(f"{_servertermin_name(t)} ({_teilnehmerzahl(t)}), {wann[t['schema_name']]}")
        if t["schema_name"] == vorgabe if vorgabe else (
                str(t.get("datum") or "") == str(v.get("datum") or "")
                and str(t.get("verein") or "").casefold() == str(v.get("verein") or "").casefold()):
            vorbelegt = i
    auswahl, ok = QInputDialog.getItem(
        tab, "Termin auf dem Server wählen",
        frage + hinweis,
        namen, vorbelegt, False)
    if not ok:
        return None
    return termine[namen.index(auswahl)]


def _paar(servertermin: dict, conn) -> dict[str, tuple[str, str]]:
    """Verein und Prüfungsdatum: (im Web, in der geöffneten Datei). Was der Server nicht mitschickt, fehlt."""
    v = get_veranstaltung(conn) or {}
    return {feld: tuple(" ".join(str(quelle.get(feld) or "").split()).casefold() for quelle in (servertermin, v))
            for feld in ("verein", "datum") if feld in servertermin}


def _termin_bestaetigt(tab, adresse: str, servertermin: dict | None, bezeichnung: str) -> bool:
    """Passt der Web-Termin zur Datei, oder will der Nutzer trotzdem holen? Nach „Trotzdem holen“ fragt das Programm für genau
    dieses Paar nicht noch einmal (jemand hat z. B. nur den Vereinsnamen berichtigt), nach jeder Änderung wieder."""
    paar = _paar(servertermin or {}, tab.conn)
    if not paar:
        return _ungeprueft_trotzdem(tab, bezeichnung)
    schluessel, e = _paar_schluessel(adresse, tab.aktueller_pfad), _einstellungen()
    dieses = json.dumps([servertermin.get("schema_name"), paar], sort_keys=True)
    passt = all(im_web == hier for im_web, hier in paar.values())
    if not passt and str(e.value(schluessel, "") or "") == dieses:
        return True
    e.remove(schluessel)
    if passt:
        return True
    if not _anderer_termin_trotzdem(tab, bezeichnung):
        return False
    e.setValue(schluessel, dieses)
    return True


def _ungeprueft_trotzdem(tab, bezeichnung: str) -> bool:
    """Ohne die Angaben des Servers darf der Vergleich nicht still entfallen."""
    meldung = RollMeldung(
        tab, "Termin nicht geprüft",
        "Ob der Web-Termin zur geöffneten Datei gehört, ließ sich nicht prüfen: Verein und Datum waren vom Server nicht zu bekommen.\n\n"
        f"Im Web: {bezeichnung}\n"
        f"Geöffnet: {_termin_titel(tab.conn)}\n\n"
        "Gehört er zu einer anderen Prüfung, überschreibt er Ergebnisse in dieser Datei, wo Startnummer und Teilnehmer übereinstimmen.\n\n"
        "Am besten abbrechen und es gleich noch einmal versuchen.",
        [("holen", "Ungeprüft holen"), ("abbrechen", "Abbrechen")], abbruch="abbrechen", warnung=True, vorgabe="abbrechen")
    _ausfuehren(meldung)
    return meldung.gewaehlt == "holen"


def _anderer_termin_trotzdem(tab, bezeichnung: str) -> bool:
    """Warnung ohne Sperre: Sonst landen die Ergebnisse einer anderen Prüfung in dieser Datei (UX-Test 25.12.2026)."""
    meldung = RollMeldung(
        tab, "Anderer Termin",
        "Der Web-Termin passt nicht zur geöffneten Datei:\n\n"
        f"Im Web: {bezeichnung}\n"
        f"Geöffnet: {_termin_titel(tab.conn)}\n\n"
        "Die Ergebnisse einer anderen Prüfung würden die Ergebnisse in dieser Datei überschreiben, wo Startnummer und Teilnehmer "
        "übereinstimmen.\n\n"
        "Meist ist nur die falsche Datei geöffnet: abbrechen, links „Anderer Termin“ wählen und die passende öffnen.",
        [("holen", "Trotzdem holen"), ("abbrechen", "Abbrechen")], abbruch="abbrechen", warnung=True, vorgabe="abbrechen")
    _ausfuehren(meldung)
    return meldung.gewaehlt == "holen"


def _servertermin_name(t: dict) -> str:
    """„Verein, Ort, TT.MM.JJJJ“ eines Termins auf dem Server (UX-Test Web 19.11.2026, E3: statt der
    internen Kennung „termin_1“)."""
    datum = str(t.get("datum") or "")
    teile = datum.split("-")
    if len(teile) == 3 and all(teil.isdigit() for teil in teile):
        datum = f"{teile[2]}.{teile[1]}.{teile[0]}"
    return f"{_einzeilig(t.get('verein') or '?')}, {_einzeilig(t.get('ort') or '-')}, {_einzeilig(datum or '-', 20)}"


def _teilnehmerzahl(t: dict) -> str:
    zahl = t.get("anzahl_teilnehmer")
    return f"{'?' if zahl is None else zahl} Teilnehmer"


@dataclass
class _Geholt:
    staende: list[_Stand]  # woraus geholt wurde, der gemerkte Termin zuerst
    bericht: ImportBericht
    uebrige: dict[str, str]  # Schema -> bekannter Web-Termin, aus dem nicht geholt wurde oder der beim Ersetzen bleibt, samt Grund
    fruehere: list[_Stand]  # beim Ersetzen: bekannte mit anderem Verein oder Datum, in denen nichts Neues steht oder nun geholt ist
    geklaert: tuple = ()  # Fragen, auf die der Nutzer „Ja, der Wert hier gilt“ gesagt hat (Widerspruch)


@_lesefehler_melden
def ergebnisse_aus_web_holen(tab, verbindung: WebEinstellungen | None = None) -> bool:
    """„Ergebnisse der Richter holen…“: lädt die Ergebnisse des zugeordneten Servertermins und arbeitet sie
    in die geöffnete Termin-Datei ein (vorher automatische Sicherung). True, wenn übernommen wurde. `verbindung`: woher, wenn der
    Aufrufer das schon geprüft hat; sonst gilt die eingestellte."""
    begonnen = verbindung or einstellungen_lesen()
    desktop_container.holen_beginnt()
    if not _vorbedingungen(tab, ohne_speichern="holt die Ergebnisse der Richter,"):
        return False
    sitzung = _sitzung_beginnen(tab, begonnen)
    if sitzung is None:
        return False
    e = sitzung.verbindung
    return _holen(tab, e, sitzung, zuordnung_lesen(e.adresse, tab.aktueller_pfad)) is not None


def _hol_frage(conn, staende: list[_Stand], namen: dict[str, str], v: Holvorschau, nicht_dabei: str) -> str:
    """Rückfrage vor dem Holen: was neu ist, dann nur die Regeln, die hier wirklich gelten (UX-Test 27.12.2026)."""
    text = (f"Web-Termin „{namen[staende[0].schema]}“" if len(staende) == 1 else
            "Web-Termine:\n" + "\n".join(f"- {namen[s.schema]}, {s.wann}" for s in staende))
    neues = []
    if v.neu:
        neues.append(f"Für {_zahl(v.neu, 'Teilnehmer', 'Teilnehmer')} steht dort etwas Neues.")
    if v.ungeklaert:
        neues.append(f"Für {_zahl(v.ungeklaert, 'Teilnehmer', 'Teilnehmer')} steht dort etwas, das das Programm nicht übernehmen kann. "
                     "Der Bericht nennt es.")
    if v.entfernt:
        neues.append(f"Bei {_zahl(v.entfernt, 'Teilnehmer', 'Teilnehmern')} wurden dort Punkte gelöscht. Hier steht inzwischen etwas "
                     "anderes, es bleibt.")
    text += "\n\n" + (" ".join(neues) or "Dort steht nichts Neues.") + nicht_dabei
    alle_bekannt = all(s.kennung in basis_lesen(conn) for s in staende)
    unbekannt = ohne_vergleich(conn, [s.web for s in staende]) if alle_bekannt else []
    regeln = []
    if v.beide:
        regeln.append(f"Haben beide geändert, gilt der Wert der Richter. Das betrifft {_zahl(v.beide, 'Teilnehmer', 'Teilnehmer')}.")
    if v.ersetzt and not alle_bekannt:
        regeln.append("Das Programm weiß nicht, was seit dem Veröffentlichen geändert wurde. Wo im Web und in deiner Datei Verschiedenes "
                      f"steht, gilt der Wert der Richter. Das betrifft {_zahl(v.ersetzt, 'Teilnehmer', 'Teilnehmer')}.")
    elif v.ersetzt > v.beide:
        regeln.append(f"Bei {_zahl(v.ersetzt, 'Teilnehmer', 'Teilnehmern')} ersetzt das Holen einen Wert in deiner Datei.")
    eigene = bool(v.eigene or v.vielleicht_eigene)
    for zeilen, kopf, hoechstens in (  # was der Nutzer selbst geändert hat, zuerst (Nachprobe 28.12.2026)
            (v.eigene, "Diese Werte hast du am PC geändert, das Web ersetzt sie", 20),
            (v.vielleicht_eigene, "Diese Werte hast du vielleicht am PC geändert, das Web ersetzt sie", 20),
            (v.ersetzungen, "Außerdem ändern sich diese Werte in deiner Datei" if eigene else "Diese Werte in deiner Datei ändern sich", 8)):
        if zeilen:
            text += f"\n\n{kopf} (bisher → neu):\n" + "\n".join(f"- {z}" for z in gekuerzt(zeilen, hoechstens))
    if eigene:
        text += "\n\nSoll einer deiner Werte gelten, trag ihn nach dem Holen noch einmal ein. Dann bleibt er."
    if regeln:
        if v.bleibt:
            regeln.append("Was du nur hier geändert hast, bleibt.")
        regeln.append("Der Bericht nennt jeden Wert vorher und jetzt, auch Disqualifikation und Abbruch.")
        text += "\n\n" + " ".join(regeln)
    if unbekannt:
        text += ("\n\nHier weiß das Programm nicht, was seit dem Veröffentlichen geändert wurde. Es gilt der Wert der Richter, auch wenn "
                 "du ihn hier geändert hast:\n" + "\n".join(f"- {z}" for z in gekuerzt(unbekannt, 5)))
    if v.fragen:
        text += "\n\nBei manchen Werten fragt dich das Programm gleich, was gelten soll."
    return (f"{text}\n\nIn „{_termin_titel(conn)}“ übernehmen? Vorher legt das Programm eine automatische Kopie an.")


def _mitholen(tab, s: _Stand, ersetzen: bool) -> str:
    """Rückfrage zu einem bekannten Web-Termin mit nicht geholten Eintragungen, den das Programm nicht von selbst mitnimmt:
    „mit“, „ohne“ oder „abbrechen“."""
    v, name = get_veranstaltung(tab.conn), f"- {_servertermin_name(s.termin)}, {s.wann}"
    if _passt(v, s.termin):
        woher = "Diesen Termin kennt das Programm vom letzten Holen. Vielleicht gehört er zu einem anderen Rechner"
    elif s.kennung in veroeffentlichte_termine(tab.conn):
        woher = "Diesen Termin hast du früher aus dieser Datei veröffentlicht, mit anderem Verein oder Datum"
    else:
        woher = "Aus diesem Termin hast du schon einmal geholt. Verein oder Datum sind anders als in deiner Datei"
    fremd, passende = [], 1
    if not _passt(v, s.termin):
        passende, fremd = teilnehmer_vergleichen(tab.conn, s.web)
    zeilen = nur_im_web(tab.conn, [s.web]) or ["Dort wurde etwas gelöscht oder zurückgenommen, oder es lässt sich nicht lesen."]
    mehr = len(zeilen) - 10
    return _gewaehlt(
        tab, "Noch nicht geholt",
        f"{woher}:\n{name}\n\nGeöffnet: {_termin_titel(tab.conn)}\n\nDort stehen Eintragungen, die noch nicht geholt sind:\n"
        + "\n".join(f"- {z}" for z in zeilen[:10]) + (f"\n- und {mehr} weitere" if mehr > 0 else "")
        + ("\n\n" + ("Keiner der Teilnehmer dort steht" if not passende else
                      f"{len(fremd)} von {len(s.liste)} Teilnehmern dort {'steht' if len(fremd) == 1 else 'stehen'} nicht")
           + " in deiner Datei. Wahrscheinlich ist es eine andere Prüfung, für die du die Datei früher benutzt hast." if fremd else "")
        + ("\n\nGehört der Termin zu dieser Prüfung, hol auch daraus. Gehört er zu einer anderen, mach ohne ihn weiter: Sonst kommen "
           "deren Ergebnisse in deine Datei." if passende else " Das Programm holt daraus nichts.")
        + ((" Bevor es ihn löscht, fragt das Programm noch einmal." if not fremd and not _passt(v, s.termin)
            and _von_hier([s.termin], eigene_termine(tab.conn)) else " Gelöscht wird er in keinem Fall.") if ersetzen else ""),
        [("abbrechen", "Abbrechen"), ("ohne", "Ohne ihn weitermachen"), *([("mit", "Auch daraus holen")] if passende else [])],
        warnung=True, vorgabe="abbrechen")


def _staende_zum_holen(tab, e: WebEinstellungen, sitzung: _Sitzung, schema: str | None, ersetzen: list[str] | None):
    """Welche Web-Termine geholt werden: der gemerkte (`schema`) und alle weiteren, die das Programm schon kennt. Nur so ist die
    Reihenfolge egal, wenn Richter in zweien eintragen. Bekannte mit anderem Verein oder Datum nur nach einer Rückfrage: Die
    Datei kann eine Vorlage sein. Beim Ersetzen von selbst nur die abzulösenden (`ersetzen`: ihre Schemata), nach allen anderen
    fragt es; None: nur holen. Liefert (Stände, der wichtigste zuerst; Terminliste oder None, wenn sie nicht zu bekommen war; was
    außerdem bekannt ist, siehe _Geholt.uebrige und .fruehere; davon die, in denen seit dem letzten Holen niemand etwas geändert
    hat) oder None."""
    conn, pfad = tab.conn, tab.aktueller_pfad
    veranstaltung, uploads, bekannt = get_veranstaltung(conn), uploads_lesen(conn), _bekannte(conn)

    def laden(client):  # im Hintergrund: ohne Zugriff auf `conn`
        try:
            termine = client.termine()
        except web_sync.WebFehler as fehler:
            # Ein einzelner Termin geht auch ohne Liste, `_termin_bestaetigt` sagt dann, dass der Vergleich fehlt. Bei
            # mehreren fehlte sonst still, was in den anderen steht.
            if schema is None or isinstance(fehler, web_sync.AnmeldeFehler) or len(bekannt) > 1 or uploads or ersatz_lesen(e.adresse, pfad):
                raise
            return None, _staende_laden(client, e, [], [schema])
        ersatz = _ersatz_schema(e.adresse, pfad, termine)
        return termine, _staende_laden(client, e, termine, [
            *(ersetzen or ([schema] if schema else [])), *_hochgeladene(termine, uploads),
            *(t["schema_name"] for t in termine
              if t.get("lesbar", True) and (t.get("kennung") in bekannt or t["schema_name"] == ersatz))])

    ok, antwort = mit_web_anmeldung(tab, laden, "Die Ergebnisse werden geladen…", sitzung)
    if not ok:
        return None
    termine, geladen = antwort
    if termine is None and geladen:
        return geladen, None, {}, [], []
    try:
        _uploads_zuordnen(tab, e, termine or [], geladen)
    except _UNBRAUCHBAR as exc:
        _db_fehler_anzeigen(tab, exc, "In der Termin-Datei ließ sich nicht festhalten, was im Web steht.")
        return None
    if termine is not None:
        _verschwundene_nennen(tab, e, termine)
    bekannt, ersatz = _bekannte(conn), _ersatz_schema(e.adresse, pfad, termine or [])
    if ersetzen and len(ersetzen) > 1:  # noch einmal am gerade geladenen Stand prüfen, gelöscht wird nur Eigenes
        darf = {t["schema_name"] for t in _eigene(conn, termine)} & set(ersetzen)
    elif ersetzen is not None:
        darf = set(ersetzen)
    else:
        darf = {schema} | {t["schema_name"] for t in termine or [] if _passt(veranstaltung, t)}
    staende = [s for s in geladen if s.schema in darf]
    andere = [s for s in geladen if s.schema not in darf and (s.kennung in bekannt or s.schema == ersatz)]
    if schema and all(s.schema != schema for s in staende):  # der gemerkte ist weg
        if not staende or len(ersetzen or ()) == 1:
            zuordnung_vergessen(e.adresse, pfad)
            QMessageBox.information(
                tab, _HOLEN,
                "Den gemerkten Termin gibt es auf dem Server nicht mehr. Die Zuordnung wurde gelöscht. Klick noch einmal auf "
                "„Ergebnisse der Richter holen…“ und such den Termin neu aus.")
            return None
        ersatz_vergessen(e.adresse, pfad)  # war einer gemerkt, ist das Ersetzen doch noch fertig geworden
    # Stehen noch andere Termine dieses Tags im Web, die das Programm nicht kennt, entscheidet der Nutzer.
    passend, da = _termine_zur_datei(veranstaltung, termine, schema), {s.schema for s in staende}
    if ersetzen is None and not (staende and all(t["schema_name"] in da or not t.get("lesbar", True) for t in passend)):
        if staende:
            gewaehlt = _termin_waehlen(
                tab, passend, f"Im Web stehen {len(passend)} Termine zu dieser Datei. Aus welchem willst du die Ergebnisse holen? "
                "Vorgewählt ist der zuletzt gemerkte."
                + ("\n\nTermine, die das Programm aus dieser Datei schon kennt, nimmt es immer mit dazu."
                   if any(s.kennung in bekannt for s in staende) else ""), staende[0].schema)
        else:
            gewaehlt = _termin_waehlen(tab, termine)
        if gewaehlt is None:
            return None
        name = gewaehlt["schema_name"]
        if name not in {s.schema for s in geladen}:
            ok, neue = mit_web_anmeldung(
                tab, lambda client: _staende_laden(client, e, termine, [name]), "Die Ergebnisse werden geladen…", sitzung)
            if not ok:
                return None
            if not neue:
                QMessageBox.information(tab, _HOLEN, "Diesen Termin gibt es auf dem Server nicht mehr. Versuch es noch einmal.")
                return None
            geladen += neue
        staende = [s for s in geladen if s.schema == name or (s in staende and s.kennung in bekannt)]
        staende.sort(key=lambda s: s.schema != name)
        andere = [s for s in andere if s.schema != name]
        if any(t["schema_name"] != name and t["schema_name"] not in {s.schema for s in staende} for t in passend):
            desktop_container.unvollstaendig_geholt()  # Was in den nicht gewählten zu dieser Prüfung steht, weiß das Programm nicht
    wann = _wann(termine or [])
    uebrige = {t["schema_name"]: f"{_servertermin_name(t)}, {wann[t['schema_name']]}: auf dem Server nicht lesbar"
               for t in termine or [] if t.get("kennung") in bekannt and not t.get("lesbar", True)}
    if uebrige:
        desktop_container.unvollstaendig_geholt()
    fruehere, unveraendert = [], []
    try:
        for s in andere:
            neues = _hat_neues(conn, s)
            # Vor der Frage: Auch nach „Abbrechen“ gilt nicht als geholt, was in der Datei fehlt. Ist alles da, gilt er als geholt, sonst böte
            # die Frage beim Stoppen immer wieder das Holen an.
            if _beleg_nachfuehren(conn, e, s, termine, vollstaendig=not neues) == "offen" and not neues:
                desktop_container.unvollstaendig_geholt()
            wahl = _mitholen(tab, s, ersetzen is not None) if neues else ""
            if wahl == "abbrechen":
                return None
            if wahl == "ohne":  # dort steht noch etwas
                desktop_container.unvollstaendig_geholt()
            if not wahl:
                unveraendert.append(s)
            if wahl == "mit":
                staende.append(s)
            if wahl != "ohne" and ersetzen is not None and not _passt(veranstaltung, s.termin):
                fruehere.append(s)
            if wahl != "mit" or ersetzen is not None:
                uebrige[s.schema] = f"{_servertermin_name(s.termin)}, {s.wann}: " + (
                    _nichts_neues_text(conn, s, termine) if not wahl else {
                        "mit": "auch daraus ist geholt", "ohne": "dort stehen Eintragungen, die noch nicht geholt sind"}[wahl])
        for s in staende:  # bis alles übernommen ist, auch wenn der Nutzer vorher abbricht
            _beleg_nachfuehren(conn, e, s, termine, vollstaendig=False)
    except ValueError as exc:
        QMessageBox.warning(tab, _HOLEN, str(exc))
        return None
    return staende, termine, uebrige, fruehere, unveraendert


#: So oft beginnt das Holen von vorn, wenn sich die Termin-Datei währenddessen ändert.
_HOL_VERSUCHE = 3
_INZWISCHEN = "Die Termin-Datei hat sich inzwischen geändert."


def _holen(tab, e: WebEinstellungen, sitzung: _Sitzung, schema: str | None,
           ersetzen: list[str] | None = None) -> _Geholt | None:
    """Holt die Ergebnisse der Richter in die Datei: laden, vergleichen, fragen, sichern, einarbeiten, berichten. `schema`: der
    gemerkte Termin. None = nichts übernommen (abgebrochen oder Fehler gemeldet)."""
    conn, pfad = tab.conn, tab.aktueller_pfad
    desktop_container.holen_beginnt()  # auch beim Ersetzen
    antwort = _staende_zum_holen(tab, e, sitzung, schema, ersetzen)
    if antwort is None:
        return None
    staende, termine, uebrige, fruehere, unveraendert = antwort
    if not staende:  # nur beim Ersetzen: In den früheren Terminen steht nichts, was zu holen wäre
        return _Geholt([], ImportBericht(0, [], []), uebrige, fruehere)
    haupt = staende[0]
    namen = {s.schema: _servertermin_name(s.termin) if s.termin else "zuletzt veröffentlichter Termin dieser Datei"
             for s in staende}
    # Nach einem früheren Termin hat das Programm beim Ersetzen schon gefragt (_mitholen).
    if haupt not in fruehere and not _termin_bestaetigt(tab, e.adresse, haupt.termin, namen[haupt.schema]):
        return None

    def nicht_dabei_text(zeilen) -> str:
        return "\n\nNicht dabei:\n" + "\n".join(f"- {z}" for z in zeilen) if zeilen else ""

    nicht_dabei = nicht_dabei_text(uebrige.values() if ersetzen is None else ())

    try:
        web = [s.web for s in staende]
        # Übernommen wird genau der verglichene Stand; was ein Richter danach einträgt, kommt beim nächsten Holen. Ändert sich
        # dagegen die Datei, bevor alles übernommen ist, beginnt es hier von vorn: Bestätigt ist nur, was zu sehen war.
        for versuch in range(_HOL_VERSUCHE):
            inzwischen = _INZWISCHEN if versuch else ""
            vorschau = holen_vorschau(conn, web)
            # Steht fest, dass sich nichts ändert, sagt es gleich der Bericht. „Holen“ ist immer hervorgehoben (UX-Nachprobe 28.12.2026). Enter
            # bricht aber ab, wenn dabei etwas verloren geht, das am PC geändert wurde oder geändert worden sein kann.
            ohne_frage = vorschau.nichts_neues
            if not ohne_frage and not _soll(
                    tab, _HOLEN, (f"{inzwischen}\n\n" if inzwischen else "") + _hol_frage(conn, staende, namen, vorschau, nicht_dabei),
                    "Holen", weiter=not (vorschau.eigene or vorschau.vielleicht_eigene), hauptknopf="ja"):
                return None
            antworten = _fragen_klaeren(tab, web, inzwischen, ersetzen is not None)
            if antworten is None:
                return None
            # Jedes Mal neu: Was seit der vorigen Kopie dazukam, soll auch in einer stehen.
            if auto_sicherung_erstellen(conn, pfad, mindestabstand_sekunden=0) is None and not _soll(
                    tab, "Sicherung nicht möglich",
                    "Die automatische Kopie vor dem Überschreiben ließ sich nicht anlegen (Datenträger voll "
                    "oder nicht beschreibbar?).\n\nOhne Kopie lassen sich die jetzigen Ergebnisse danach nicht wiederherstellen.",
                    "Ohne Kopie holen", weiter=False, warnung=True):
                return None
            basis = basis_lesen(conn)
            angeruehrt = {s.schema for s in staende if not basis_unberuehrt(
                basis.get(s.kennung), [ergebnis for _t, ergebnis in s.web.paare])}
            try:
                with _wartecursor():
                    bericht = importiere_web_staende(conn, web, *antworten, merken=True, gezeigt=vorschau, daneben=[s.web for s in unveraendert],
                                                      neuere=_neuere(termine))
                break
            except DateiGeaendert:
                continue
            except ValueError:
                raise
            except Exception as exc:  # noqa: BLE001 - z. B. gesperrte Datei; je Teilnehmer wird einzeln gespeichert
                _db_fehler_anzeigen(tab, exc, "Die Ergebnisse konnten nicht (vollständig) übernommen werden.")
                tab.ergebnisse_aus_web_uebernommen.emit()
                offenen_bericht_zeigen(tab, conn, mit_ansehen=False)
                return None
        else:
            QMessageBox.warning(tab, _HOLEN, "Die Termin-Datei ändert sich gerade laufend, zum Beispiel in einem zweiten "
                                             "Programmfenster. Übernommen ist nichts.\n\nSchließ das andere Fenster und hol die Ergebnisse noch einmal.")
            return None
    except ValueError as exc:
        QMessageBox.warning(tab, _HOLEN, str(exc))
        return None
    # „Es passte kein Teilnehmer“ nur, wenn keiner zugeordnet werden konnte und auch keiner unter anderer Nummer in der Datei
    # steht. Unverändert passende zählen mit, sonst vergaß ein zweites Holen ohne neue Web-Änderung die Zuordnung.
    if not (bericht.aktualisiert or bericht.unveraendert or bericht.passende) and (
            bericht.abweichungen or bericht.nicht_gefunden):
        # Vermutlich der falsche Servertermin: nicht merken, beim nächsten Mal neu wählen lassen.
        nicht_dabei = nicht_dabei if ohne_frage else ""  # sonst stand es schon in der Rückfrage
        zuordnung_vergessen(e.adresse, pfad)
        desktop_container.unvollstaendig_geholt()
        tab.status_label.setText(
            "Nichts übernommen - es passte kein Teilnehmer. Der gewählte Web-Termin wurde nicht gemerkt; "
            "beim nächsten Mal kann ein anderer gewählt werden.")
    else:
        zuordnung_speichern(e.adresse, pfad, haupt.schema)
        ersatz = _ersatz_schema(e.adresse, pfad, termine or [])
        if ersatz in angeruehrt or ersatz == haupt.schema:
            ersatz_vergessen(e.adresse, pfad)  # dort arbeitet jemand: nicht mehr von selbst entfernen
        # Nur wenn wirklich alles ankam und jetzt in der Datei steht, gilt der Termin als geholt (Frage beim Stoppen des Containers).
        anders = {s.schema: art for s in [*staende, *unveraendert] if
                  (art := _beleg_nachfuehren(conn, e, s, termine, bericht.vollstaendig or s in unveraendert))}
        bericht.im_web_anders = bool(anders)
        if ersetzen is None:
            _unterschiede_festhalten(conn, e, bericht, staende, unveraendert, anders, termine)
        for s in unveraendert:  # mit dem, was jetzt in der Datei steht
            if s.schema in uebrige:
                uebrige[s.schema] = f"{_servertermin_name(s.termin)}, {s.wann}: {_nichts_neues_text(conn, s, termine)}"
        nicht_dabei = nicht_dabei_text([z for schema_, z in uebrige.items() if schema_ in anders or ohne_frage and ersetzen is None])
        if not bericht.vollstaendig or "offen" in anders.values() or any(s.gewechselt for s in staende):
            desktop_container.unvollstaendig_geholt()
        if any(s.gewechselt for s in staende):
            QMessageBox.warning(
                tab, "Bitte noch einmal holen",
                "Während des Holens wurde die Web-Version auf diesem Rechner gewechselt. Was geladen wurde, steht in deiner Datei, der "
                "Bericht nennt es gleich. Ob das alle Ergebnisse sind, ist nicht sicher, deshalb gilt der Termin noch nicht als "
                "geholt.\n\nHol die Ergebnisse bitte noch einmal.")
        offen = len(bericht.nicht_zugeordnet) + len(bericht.fehler) + len(bericht.widersprueche)
        tab.status_label.setText(
            f"Ergebnisse der Richter geholt: {bericht.aktualisiert} Teilnehmer geändert, {bericht.unveraendert} unverändert"
            + (f", {offen} NICHT übernommen (stehen nur im Web)." if offen else "."))
    tab.ergebnisse_aus_web_uebernommen.emit()
    _bericht_zeigen(tab, conn, bericht, mit_ansehen=ersetzen is None, zusatz=nicht_dabei.strip(),
                    **({"anderswo": desktop_container.anderswo_zu_holen(e.adresse)} if ersetzen is None else {}))
    return _Geholt(staende, bericht, uebrige, fruehere, tuple(f for f in antworten[0] if isinstance(f, Widerspruch)))


# Unten, weil sich beide Module gegenseitig brauchen: desktop_container nutzt Einstellungen und Abläufe von hier.
import desktop_container  # noqa: E402
