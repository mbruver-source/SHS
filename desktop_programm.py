"""
Programm-Drumherum der Desktop-Oberfläche (aus app.py ausgelagert, offene Punkte O3,
19.10.2026): Versionsfenster mit Update-Prüfung über die GitHub-API, Beenden durch
Windows/Setup (Sitzungsende) und Schutz vor einem zweiten Programmstart.

Bewusst KEIN `import app`: Läuft das Programm als `python app.py` bzw. als EXE, lebt das
Hauptfenster im Modul `__main__` - ein `import app` würde eine zweite, getrennte Kopie
laden (vgl. desktop_demo.py). Was dieses Modul aus dem Hauptfenster braucht, bekommt es
als Argument; gemeinsame Helfer liegen in desktop_gemeinsam.py.
"""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QFontDatabase, QFontMetrics
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from db import termine_ordner
from desktop_bausteine import Karte, UmbruchLabel, enter_loest_knopf_aus
from desktop_darstellung import GRUNDSCHRIFT_PT
from desktop_dialoge_basis import _groesse_auf_bildschirm_begrenzen, _scrollflaeche
from desktop_gemeinsam import (
    UmbruchReihe,
    _ausfuehren,
    _ja_nein,
    _ordner_zeigen,
    _url_oeffnen,
    absturzprotokoll_pfad,
    bundle_pfad,
    diagnose_text,
)

if TYPE_CHECKING:  # nur für die Typangaben, zur Laufzeit nie (siehe oben)
    from app import HauptFenster

try:
    # version.py wird von bump_version.py automatisch erzeugt (siehe dort) und ist daher
    # in einer frischen Arbeitskopie vor dem allerersten Build noch nicht vorhanden - der
    # Fallback verhindert, dass das Programm deswegen gar nicht erst startet.
    from version import VERSION
except ImportError:
    VERSION = "dev"


#: Adresse der GitHub-Releases-Seite (zum Herunterladen einer neueren Version) bzw. der
#: dazugehörigen GitHub-API (zum automatischen Prüfen, ob es eine gibt) - siehe
#: VersionDialog._updates_pruefen. Seit das Repository öffentlich ist, funktioniert die
#: API-Abfrage OHNE Zugangsdaten (bei einem privaten Repository wäre dafür ein
#: angemeldetes GitHub-Konto mit Zugriff nötig gewesen - deshalb öffnete der Button
#: früher nur die Releases-Seite im Browser zum manuellen Nachschauen).
GITHUB_RELEASES_URL = "https://github.com/mbruver-source/SHS/releases"
GITHUB_LATEST_RELEASE_API_URL = "https://api.github.com/repos/mbruver-source/SHS/releases/latest"


def _version_tupel(text: str) -> tuple[int, int, int] | None:
    """Wandelt eine Versionsnummer der Form 'X.Y.Z' (optional mit führendem 'v', wie in
    GitHub-Tag-Namen üblich) in ein vergleichbares Tupel um - liefert None bei
    unerwartetem Format, statt eine Exception zu werfen (z. B. falls GitHub künftig
    einmal einen anders benannten Pre-Release als "latest" führt)."""
    text = text.strip().lstrip("vV")
    teile = text.split(".")
    if len(teile) != 3:
        return None
    try:
        a, b, c = (int(t) for t in teile)
    except ValueError:
        return None
    return (a, b, c)


def _neueste_version_pruefen() -> tuple[str | None, str | None]:
    """Fragt die öffentliche GitHub-Releases-API nach der neuesten veröffentlichten
    Version - liefert (Versionsnummer-Text ohne führendes 'v', None) bei Erfolg bzw.
    (None, verständlicher Fehlertext) bei jedem Problem (kein Internet - z. B. im
    Vereinsnetz am Prüfungstag typischerweise ohne Internetzugang -, GitHub nicht
    erreichbar, noch kein Release vorhanden usw.), damit VersionDialog (Abfrage im
    Hintergrund-Thread, siehe _updates_pruefen) dem Nutzer in jedem Fall eine verständliche
    Rückmeldung zeigen kann, statt dass das Programm an dieser Stelle abstürzt."""
    import http.client
    import json
    import ssl
    import urllib.error
    import urllib.request

    anfrage = urllib.request.Request(
        GITHUB_LATEST_RELEASE_API_URL, headers={"Accept": "application/vnd.github+json"}
    )
    try:
        with urllib.request.urlopen(anfrage, timeout=5) as antwort:
            daten = json.loads(antwort.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None, "Es wurde noch kein Release veröffentlicht."
        return None, f"GitHub antwortete mit Fehler {exc.code}."
    except (urllib.error.URLError, OSError) as exc:
        # Desktop-Prüfung 14.10.2026 (Teil 8 Nr. 5): ein Zertifikatsfehler ist kein fehlender
        # Internetzugang.
        if isinstance(exc, ssl.SSLError) or isinstance(getattr(exc, "reason", None), ssl.SSLError):
            return None, ("Die sichere Verbindung zu GitHub ließ sich nicht prüfen (Zertifikatsfehler, "
                          "z. B. falsche Uhrzeit am Rechner oder ein Firmen-Proxy).")
        return None, "Keine Verbindung zu GitHub möglich (kein Internetzugang?)."
    except (http.client.HTTPException, ValueError):
        # Teil 8 Nr. 1: abgebrochene/kaputte Antwort (IncompleteRead u. Ä.) bzw. kein JSON.
        return None, "Die Antwort von GitHub konnte nicht gelesen werden."

    if not isinstance(daten, dict):
        return None, "Die Antwort von GitHub konnte nicht gelesen werden."
    tag = str(daten.get("tag_name", "")).strip()
    if not tag:
        return None, "GitHub hat keine Versionsnummer geliefert."
    return tag.lstrip("vV"), None


def _lizenz_pfad() -> str:
    """Lizenz des Programms selbst (LICENSE, per build.spec mitgeliefert)."""
    return bundle_pfad("LICENSE")


def _drittlizenzen_pfad() -> str:
    """Lizenzen der Fremdkomponenten - erzeugt build.spec beim Bauen über
    tools/drittlizenzen.py; im Quellcode-Ordner fehlt die Datei deshalb normalerweise."""
    return bundle_pfad("THIRD_PARTY_LICENSES.txt")


def _text_lesen(pfad: str, ersatz: str) -> str:
    """Liest eine Lizenzdatei; fehlt sie oder ist sie nicht lesbar, kommt der Ersatztext."""
    try:
        with open(pfad, encoding="utf-8", errors="replace") as datei:
            return datei.read()
    except OSError:
        return ersatz


class LizenzDialog(QDialog):
    """Lizenzübersicht (OFFEN B14, Marco 01.11.2026): erst die MIT-Lizenz des Programms
    (LICENSE), dann die Übersicht und Lizenztexte der mitgelieferten Fremdkomponenten
    (THIRD_PARTY_LICENSES.txt). Reiner Text in einem schreibgeschützten Feld; fehlt eine der
    Dateien, steht dort ein Hinweis statt eines Fehlers."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Lizenzen")

        einleitung = UmbruchLabel(
            "Das SHS Prüfungsprogramm steht unter der MIT-Lizenz. Darunter folgen die "
            "mitgelieferten Fremdkomponenten mit Version und Lizenz sowie deren Lizenztexte."
        )

        eigene = _text_lesen(
            _lizenz_pfad(),
            "Der Lizenztext (LICENSE) fehlt in dieser Fassung. Das Programm steht unter der "
            "MIT-Lizenz, Copyright (c) 2026 Marco; der Text steht auch unter "
            "https://github.com/mbruver-source/SHS.",
        )
        fremde = _text_lesen(
            _drittlizenzen_pfad(),
            "Die Liste der Fremdkomponenten (THIRD_PARTY_LICENSES.txt) wird beim Bauen des "
            "Programms erzeugt und fehlt in dieser Fassung. Sie steht auch unter "
            "https://github.com/mbruver-source/SHS.",
        )
        trenner = "\n\n" + "=" * 72 + "\n\n"

        self.text_feld = QPlainTextEdit()
        self.text_feld.setObjectName("leseText")  # Rahmen nur bei Tastaturfokus, die Karte grenzt schon ab
        self.text_feld.setReadOnly(True)
        schrift = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        schrift.setPointSizeF(QApplication.font().pointSizeF() - 1)  # folgt der eingestellten Schriftgröße
        self.text_feld.setFont(schrift)
        self.text_feld.setPlainText(eigene.rstrip() + trenner + fremde.rstrip() + "\n")
        self.text_feld.setAccessibleName("Lizenztexte")
        karte = Karte()
        karte.inhalt.setContentsMargins(8, 8, 8, 8)
        karte.inhalt.addWidget(self.text_feld)

        schliessen_btn = QPushButton("Schließen")
        schliessen_btn.clicked.connect(self.accept)
        schliessen_zeile = QHBoxLayout()
        schliessen_zeile.addStretch()
        schliessen_zeile.addWidget(schliessen_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        layout.addWidget(einleitung)
        layout.addWidget(karte, 1)
        layout.addLayout(schliessen_zeile)
        schliessen_btn.setDefault(True)  # Enter im Text schließt
        enter_loest_knopf_aus(self)
        # Breit genug für die fest umbrochenen Zeilen (höchstens 80 Zeichen) in jeder Schriftgröße.
        _groesse_auf_bildschirm_begrenzen(self, QFontMetrics(schrift).horizontalAdvance("x" * 80) + 90, 620)


class _UpdateBote(QObject):
    """Überbringt das Ergebnis der Update-Prüfung aus dem Hintergrund-Thread an das Fenster."""
    ergebnis = Signal(int, object)


class VersionDialog(QDialog):
    """Zeigt die aktuell laufende Programmversion (siehe VERSION oben, aus version.py -
    von bump_version.py bei jedem Release automatisch erzeugt) sowie einen Button, der
    per GitHub-API prüft, ob eine neuere Version veröffentlicht wurde (siehe
    _neueste_version_pruefen oben; im Hintergrund-Thread mit Gesamtzeitgrenze). Wird über
    die „Einstellungen“ geöffnet (desktop_einstellungen): „Version, Lizenzen und Diagnose…“ oder
    „Nach Updates suchen…“, das die Suche gleich startet (updates_sofort_suchen, UX-Test 2026-11
    T9). Unter der Versionszeile stehen die Lizenz des Programms
    und ein Button, der alle Lizenztexte zeigt (LizenzDialog, Marco 01.11.2026, OFFEN B14)."""

    def __init__(self, parent=None, updates_sofort_suchen: bool = False):
        super().__init__(parent)
        self.setWindowTitle("Version")

        # OFFEN B14 (Marco 01.11.2026): Lizenz des Programms und Lizenzübersicht samt
        # Fremdkomponenten (LizenzDialog unten).
        lizenz_btn = QPushButton("Lizenzen anzeigen")
        lizenz_btn.clicked.connect(self._lizenzen_zeigen)
        programm = Karte("SHS Prüfungsprogramm")
        version_zeile = programm.zeile(f"Version {VERSION}", "Lizenz: MIT (© 2026 Marco)", lizenz_btn)
        version_zeile.titel_label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        seite_link_btn = self._update_widgets_aufbauen()
        updates = Karte("Updates")
        updates.inhalt.addWidget(UmbruchLabel(
            # UX-Test 03.11.2026, X16: „GitHub-Releases-Seite“ war für Laien ein Fachwort.
            "Der Knopf unten fragt beim Klick die Download-Seite dieses Programms "
            "(bei GitHub) ab und zeigt an, ob eine neuere Version verfügbar ist. Dafür "
            "wird kurz eine Internetverbindung gebraucht - ohne Internet (z. B. am "
            "Prüfungstag im Vereinsnetz) erscheint stattdessen ein entsprechender "
            "Hinweis.", name="leise"))
        updates.inhalt.addWidget(UmbruchReihe(self._updates_btn, seite_link_btn, abstand=8))
        updates.inhalt.addWidget(self._ergebnis_zeile)
        updates.inhalt.addWidget(self._download_btn, 0, Qt.AlignLeft)
        self.fehler_karte = self._fehler_karte_aufbauen()

        schliessen_btn = QPushButton("Schließen")
        schliessen_btn.clicked.connect(self.accept)
        # UX-Test 03.11.2026, X15: Enter schließt das Fenster - vorher war „Lizenzen anzeigen“
        # als erster Knopf (AutoDefault) die Vorgabe.
        schliessen_btn.setDefault(True)
        # Abschluss-QS A11: Enter auf einem anderen Knopf (z. B. „Nach Updates suchen“) löst diesen
        # aus, siehe enter_loest_knopf_aus. Der Anfangsfokus liegt auf „Schließen“, gesetzt in
        # showEvent: vor dem Zeigen griff setFocus() nicht, der Fokus landete auf dem ersten
        # Knopf (UX-Test 2026-11, T9 - im Nachtest öffnete Enter deshalb „Lizenzen anzeigen“).
        self._schliessen_btn = schliessen_btn
        schliessen_zeile = QHBoxLayout()
        schliessen_zeile.addStretch()
        schliessen_zeile.addWidget(schliessen_btn)

        inhalt = QWidget()
        karten = QVBoxLayout(inhalt)
        karten.setContentsMargins(0, 0, 8, 0)  # Abstand zur Bildlaufleiste
        karten.setSpacing(10)
        karten.addWidget(programm)
        karten.addWidget(updates)
        karten.addWidget(self.fehler_karte)
        karten.addStretch(1)  # die Karten bleiben so hoch wie ihr Inhalt
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        # Rollbereich: Mit Schrift „Sehr groß“ und gefundenem Update reicht die Höhe kleiner Bildschirme nicht,
        # „Schließen“ bleibt trotzdem sichtbar.
        bereich = _scrollflaeche(inhalt)
        bereich.setObjectName("ansichtBereich")
        bereich.setFrameShape(QFrame.NoFrame)
        layout.addWidget(bereich, 1)
        layout.addLayout(schliessen_zeile)
        enter_loest_knopf_aus(self)
        # Bei großer Schrift größer; die Höhe hat Platz für das Ergebnis der Suche.
        faktor = max(QApplication.font().pointSizeF() / GRUNDSCHRIFT_PT, 1)
        _groesse_auf_bildschirm_begrenzen(self, int(660 * faktor), int(640 * faktor))

        # UX-Test 2026-11, T9: „Hilfe → Nach Updates suchen…“ öffnet das Fenster und sucht gleich.
        if updates_sofort_suchen:
            QTimer.singleShot(0, self, self._updates_pruefen)

    def _update_widgets_aufbauen(self) -> QPushButton:
        """Update-Prüfung (Knopf, Ergebniszeile, Download); liefert den Knopf „Download-Seite öffnen“."""
        self._update_lauf = 0
        self._fokus_zurueck = False
        self._update_bote = _UpdateBote(self)
        self._update_bote.ergebnis.connect(self._update_ergebnis)
        # Kind des Fensters: schließt es vorher, verfällt der Zeitgeber.
        self._zeitgrenze = QTimer(self)
        self._zeitgrenze.setSingleShot(True)
        self._zeitgrenze.timeout.connect(self._zeitgrenze_erreicht)
        self._updates_btn = QPushButton("Nach Updates suchen")
        self._updates_btn.clicked.connect(self._updates_pruefen)

        # Reiner Text (UmbruchLabel) statt Qts automatischer Rich-Text-Erkennung - der angezeigte
        # Text stammt aus der GitHub-API (tag_name), ein dort manipulierter Rich-Text-artiger
        # Inhalt soll im Label keinesfalls als HTML interpretiert werden.
        self._ergebnis_zeile = UmbruchLabel(name="zeilenTitel")
        self._ergebnis_zeile.hide()

        self._download_btn = QPushButton("Neue Version herunterladen (GitHub öffnen)")
        self._download_btn.clicked.connect(self._releases_seite_oeffnen)
        self._download_btn.hide()

        seite_link_btn = QPushButton("Download-Seite im Browser öffnen")
        seite_link_btn.clicked.connect(self._releases_seite_oeffnen)
        return seite_link_btn

    def _fehler_karte_aufbauen(self) -> Karte:
        """Karte „Für Fehlermeldungen“ (Diagnose kopieren, Protokoll-Ordner)."""
        # Rückmeldung Marco 13.10.2026: Diagnose für Fehlermeldungen zum Kopieren statt eines
        # Dumps mit Termindaten (siehe desktop_gemeinsam.diagnose_text). UX-Test 2026-11, T9:
        # in einem eigenen Bereich „Für Fehlermeldungen“ - ein Teilnehmer hielt „Diagnose“ und
        # „Absturzprotokoll“ für etwas, das er bedienen müsse.
        fehler_hinweis = UmbruchLabel(
            "Nur nötig, wenn du einen Fehler melden möchtest: „Diagnose kopieren“ und in die "
            "Nachricht einfügen. Sie enthält Version, System und die letzten Fehlermeldungen des "
            "Programms, aber keine Termin-Datei. Vor dem Einfügen kurz prüfen, ob Teilnehmerdaten "
            "darin stehen (z. B. in Fehlertexten).", name="leise")
        diagnose_btn = QPushButton("Diagnose kopieren")
        diagnose_btn.clicked.connect(self._diagnose_kopieren)
        protokoll_btn = QPushButton("Protokoll-Ordner öffnen")
        protokoll_btn.clicked.connect(self._protokoll_ordner_zeigen)
        protokoll_btn.setEnabled(absturzprotokoll_pfad() is not None)
        self._diagnose_status = QLabel("")
        karte = Karte("Für Fehlermeldungen")
        karte.inhalt.addWidget(fehler_hinweis)
        karte.inhalt.addWidget(UmbruchReihe(diagnose_btn, protokoll_btn, self._diagnose_status, abstand=8))
        return karte

    def _lizenzen_zeigen(self) -> None:
        _ausfuehren(LizenzDialog(self))

    def _protokoll_ordner_zeigen(self) -> None:
        _ordner_zeigen(str(absturzprotokoll_pfad()), self)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if not event.spontaneous():  # nicht beim Wiederherstellen aus der Taskleiste
            self._schliessen_btn.setFocus()

    def _diagnose_kopieren(self) -> None:
        QApplication.clipboard().setText(diagnose_text(VERSION))
        self._diagnose_status.setText("Diagnose kopiert.")

    # Desktop-Prüfung 14.10.2026 (Teil 8 Nr. 5): die Abfrage läuft in einem Hintergrund-Thread
    # (DNS und Verbindungsaufbau haben unter urllib keine Gesamtzeitgrenze und froren sonst das
    # Fenster ein); nach UPDATE_ZEITGRENZE_MS gilt sie als gescheitert, eine spätere Antwort
    # wird verworfen.
    UPDATE_ZEITGRENZE_MS = 15000

    def _updates_pruefen(self) -> None:
        import threading

        # Verifikation B3: Beim Sperren schöbe Qt den Fokus auf den nächsten Knopf („Diagnose
        # kopieren“), ein Enter löste dann diesen aus. Solange gesucht wird, liegt der Fokus auf
        # „Schließen“, danach wieder auf dem Suchknopf.
        self._fokus_zurueck = self.focusWidget() is self._updates_btn
        if self._fokus_zurueck:
            self._schliessen_btn.setFocus()
        self._updates_btn.setEnabled(False)
        self._updates_btn.setText("Wird geprüft…")
        self._download_btn.hide()
        self._ergebnis_zeile.setText("")
        self._ergebnis_zeile.hide()
        self._update_lauf += 1
        lauf = self._update_lauf
        bote = self._update_bote

        def abfragen() -> None:
            try:
                ergebnis = _neueste_version_pruefen()
            except Exception as exc:  # noqa: BLE001 - jede Antwort soll im Fenster ankommen
                ergebnis = (None, f"Die Update-Prüfung ist fehlgeschlagen ({type(exc).__name__}).")
            try:
                bote.ergebnis.emit(lauf, ergebnis)
            except RuntimeError:  # Fenster inzwischen geschlossen
                pass

        threading.Thread(target=abfragen, daemon=True).start()
        self._zeitgrenze.start(self.UPDATE_ZEITGRENZE_MS)  # läuft er noch vom letzten Mal, beginnt er neu

    def _zeitgrenze_erreicht(self) -> None:
        self._update_ergebnis(
            self._update_lauf, (None, "GitHub hat nicht rechtzeitig geantwortet. Bitte später erneut versuchen."))

    def _update_ergebnis(self, lauf: int, ergebnis) -> None:
        if lauf != self._update_lauf or self._updates_btn.isEnabled():
            return  # veraltet bzw. schon beantwortet (Zeitgrenze oder Antwort)
        neueste_version, fehler = ergebnis
        try:
            self._ergebnis_anzeigen(neueste_version, fehler)
        finally:
            # Teil 8 Nr. 1: der Knopf wird in jedem Fall wieder frei.
            self._updates_btn.setEnabled(True)
            self._updates_btn.setText("Nach Updates suchen")
            self._ergebnis_zeile.show()
            if self._fokus_zurueck and self.focusWidget() is self._schliessen_btn:
                self._updates_btn.setFocus()

    def _ergebnis_anzeigen(self, neueste_version: str | None, fehler: str | None) -> None:
        if fehler is not None:
            self._ergebnis_zeile.setText(fehler)
            return
        aktuell = _version_tupel(VERSION)
        neueste = _version_tupel(neueste_version)
        if aktuell is not None and neueste is not None:
            if neueste > aktuell:
                self._ergebnis_zeile.setText(f"Neue Version {neueste_version} verfügbar (installiert: {VERSION}).")
                self._download_btn.show()
            else:
                self._ergebnis_zeile.setText("Du hast bereits die neueste Version.")
        else:
            # Teil 8 Nr. 4: nicht vergleichbare Versionsnummer - neutral statt „neueste“.
            self._ergebnis_zeile.setText(
                f"Neueste veröffentlichte Version: {neueste_version} (installiert: {VERSION}).")
            self._download_btn.show()

    def _releases_seite_oeffnen(self) -> None:
        _url_oeffnen(self, QUrl(GITHUB_RELEASES_URL), GITHUB_RELEASES_URL)


_WM_ENDSESSION = 0x0016


class SitzungsendeFilter(QAbstractNativeEventFilter):
    """H-4 (dritte Verifikation 05.10.2026): Erkennt unter Windows ein abgebrochenes
    Abmelden/Herunterfahren (WM_ENDSESSION mit wParam=FALSE) und nimmt dann die Freigabe aus
    HauptFenster._sitzungsende_pruefen zurück. Qt meldet diesen Abbruch selbst nicht - ohne
    den Filter schlösse ein späteres Fenster-X ungeprüft, neue Eingaben gingen verloren."""

    def __init__(self, fenster: "HauptFenster"):
        super().__init__()
        self._fenster = fenster

    def nativeEventFilter(self, event_type, message):
        # Läuft für jede Windows-Nachricht: ein unerwarteter Fehler darf hier nie bis zur
        # Bedienung durchschlagen (PySide6 reicht ihn sonst an den gerade laufenden
        # Python-Code weiter) - im schlimmsten Fall bleibt eine Freigabe stehen.
        try:
            if bytes(event_type) == b"windows_generic_MSG" and int(message):
                # Erst hier importiert: ctypes.wintypes gibt es sinnvoll nur unter Windows
                # (die GUI-Tests der CI laufen unter Linux und importieren app.py).
                import ctypes.wintypes

                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == _WM_ENDSESSION and not msg.wParam:
                    self._fenster._beenden_freigegeben = False
        except Exception:  # noqa: BLE001 - ein Fehler im nativen Ereignisfilter darf Windows nicht stören
            pass
        return False, 0


# Kennung, an der das Setup ein laufendes Programm erkennt (installer.iss, AppMutex).
# NIE ändern ohne installer.iss mitzuziehen - test_gui_termin prüft, dass beide gleich sind.
LAUF_MUTEX_NAME = "SHS-Pruefungsprogramm-Laufend"
# Zusätzlich im globalen Namensraum: erkennt auch ein Setup unter einem anderen Konto bzw.
# eine laufende App in einer anderen Windows-Sitzung (Empfehlung der Inno-Setup-Doku).
LAUF_MUTEX_NAMEN = (LAUF_MUTEX_NAME, "Global\\" + LAUF_MUTEX_NAME)
_lauf_mutex: list = []  # Handles bleiben bis Programmende offen


# Desktop-Prüfung 14.10.2026 (Teil 8 Nr. 6, Marcos Entscheidung): ein zweiter Programmstart
# wird erkannt (QLockFile, auf allen Systemen) und nur nach Rückfrage zugelassen - zwei
# Fenster am selben Termin überschreiben sich sonst gegenseitig.
ZWEITSTART_SPERRDATEI = "programm.lock"
_zweitstart_sperre: list = []


def zweitstart_pruefen(ordner=None) -> bool:
    """True, wenn das Programm starten soll (kein anderes Fenster offen oder Rückfrage mit
    „Ja“ beantwortet). Braucht eine QApplication. Lässt sich die Sperrdatei nicht anlegen
    (Ordner schreibgeschützt), startet das Programm ohne Rückfrage."""
    from PySide6.QtCore import QLockFile

    try:
        basis = ordner if ordner is not None else termine_ordner().parent
    except OSError:
        return True
    pfad = os.path.join(str(basis), ZWEITSTART_SPERRDATEI)
    sperre = QLockFile(pfad)
    sperre.setStaleLockTime(0)  # nur ein beendetes Programm gibt die Sperre frei, keine Zeitgrenze
    if sperre.tryLock(0):
        _zweitstart_sperre.append(sperre)  # bleibt bis zum Programmende gesperrt
        return True
    if sperre.error() != QLockFile.LockFailedError:
        return True
    return _ja_nein(
        None, "Programm läuft bereits",
        "Das SHS-Prüfungsprogramm ist schon geöffnet. Arbeiten zwei Fenster am selben Termin, "
        "können sich Änderungen gegenseitig überschreiben.\n\nTrotzdem ein weiteres Fenster öffnen?",
    )


def laufkennung_setzen() -> bool:
    """Meldet das laufende Programm unter Windows mit einem benannten Mutex an.

    Anlass (Update-Test 05.10.2026): Ein Virenscanner (McAfee) hielt die EXE ebenfalls offen.
    Den darf das Setup nicht schließen, deshalb verzichtete Inno Setup ganz auf das
    automatische Schließen über den Restart Manager - die laufende App blieb unerkannt
    offen, und das Ersetzen der EXE schlug mit „Zugriff verweigert“ fehl. Über `AppMutex`
    erkennt das Setup das laufende Programm unabhängig davon gleich zu Beginn und bittet,
    es zu schließen (dann mit dem normalen Auto-Speichern und der Rückfrage). True, wenn
    die Kennung gesetzt ist (mindestens der lokale Name; der globale ist eine Zugabe)."""
    if sys.platform != "win32" or _lauf_mutex:
        return bool(_lauf_mutex)
    try:
        import ctypes

        # Eigener Prototyp statt windll.kernel32.CreateMutexW.restype prozessweit zu ändern.
        erzeugen = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)(
            ("CreateMutexW", ctypes.windll.kernel32)
        )
        for name in LAUF_MUTEX_NAMEN:
            handle = erzeugen(None, False, name)
            if handle:
                _lauf_mutex.append(handle)
    except Exception:  # noqa: BLE001 - ohne Kennung läuft das Programm trotzdem
        pass
    return bool(_lauf_mutex)


def sitzungsende_einrichten(app: QApplication, fenster: "HauptFenster") -> None:
    """H-4: Verbindet das Beenden durch Windows/Setup mit dem Hauptfenster - Ablehnen ist
    nur in commitDataRequest möglich, closeEvent kommt erst nach der Zusage (siehe
    HauptFenster._sitzungsende_pruefen). Unter Windows zusätzlich SitzungsendeFilter für
    ein abgebrochenes Abmelden; die Referenz am Fenster hält den Filter am Leben."""
    app.commitDataRequest.connect(fenster._sitzungsende_pruefen)
    if sys.platform == "win32":
        fenster._sitzungsende_filter = SitzungsendeFilter(fenster)
        app.installNativeEventFilter(fenster._sitzungsende_filter)
