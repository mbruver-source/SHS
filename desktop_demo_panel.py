"""
Erklärfenster und Markierung der geführten Demoprüfung (seit 11.11.2026 aus desktop_demo.py
ausgelagert, Code unverändert): DemoMarkierung rahmt das aktive Element, DemoPanel zeigt die
Erklärung mit den Knöpfen. Die Steuerung (DemoTour) steht in desktop_demo.py. Bewusst KEIN
`import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import shiboken6
from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QKeySequence, QPainter, QPalette, QPen, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from desktop_gemeinsam import (
    symbol_setzen,
)


@dataclass
class DemoSchritt:
    titel: str
    text: str
    #: Liefert beim Betreten des Schritts die einzelnen Teilaktionen, die nacheinander
    #: (mit kurzer Pause, damit man zusehen kann) ausgeführt werden.
    aktionen: Callable[[], list[Callable[[], None]]] | None = None
    #: So lang kann der Hinweis dieses Schritts werden (für DemoPanel.breite_festlegen).
    hinweis_muster: str = ""


def _lebt(objekt) -> bool:
    return objekt is not None and shiboken6.isValid(objekt)


class DemoMarkierung(QWidget):
    """Farbiger Rahmen um das Element, an dem die Demo gerade arbeitet. Selbst gezeichnet
    (Akzentfarbe aus der Palette) statt per Stylesheet, damit die Stylesheets der Reiter
    (z. B. gelbe ungespeicherte Zeilen) und die Design-Tests unberührt bleiben. Lässt
    Mausklicks durch und folgt dem Ziel, falls es sich verschiebt. Mit `bereich` nur ein
    Ausschnitt des Ziels (in dessen Koordinaten), z. B. eine Tabellenzelle der
    Ergebniserfassung - die hat seit O8 kein eigenes Widget mehr. Liefert `bereich` ein
    leeres Rechteck oder None, bleibt die Markierung verborgen."""

    RAND = 4

    def __init__(self, ziel: QWidget, bereich: Callable[[], QRect | None] | None = None):
        super().__init__(ziel.window())
        self._ziel = ziel
        self._bereich = bereich
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self.ausrichten)
        self._timer.start()
        self.ausrichten()

    def ausrichten(self) -> None:
        ziel = self._ziel
        fenster = self.parentWidget()
        if not _lebt(ziel) or fenster is None or not ziel.isVisible() or ziel.window() is not fenster:
            self.hide()
            return
        ausschnitt = QRect(QPoint(0, 0), ziel.size())
        if self._bereich is not None:
            ausschnitt = self._bereich()
            if ausschnitt is None or ausschnitt.isEmpty():
                self.hide()
                return
        oben_links = ziel.mapTo(fenster, ausschnitt.topLeft())
        r = self.RAND
        self.setGeometry(QRect(oben_links, ausschnitt.size()).adjusted(-r, -r, r, r))
        self.show()
        self.raise_()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        maler = QPainter(self)
        maler.setRenderHint(QPainter.Antialiasing)
        # Akzentfarbe (QPalette.Link) - Highlight ist in den hellen Designs die blasse
        # Auswahlfarbe und auf gelben Zeilen kaum zu sehen (Verifikation O9).
        maler.setPen(QPen(self.palette().color(QPalette.Link), 3))
        maler.setBrush(Qt.NoBrush)
        maler.drawRoundedRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), 6, 6)

    def entfernen(self) -> None:
        self._timer.stop()
        self.hide()
        self.deleteLater()


class _TextBereich(QScrollArea):
    """Rollfläche um den Erklärtext: so hoch wie der Text, höchstens aber `grenze`. Erst dann lässt sie sich rollen
    und bekommt einen Tab-Halt."""

    def __init__(self, label: QLabel):
        super().__init__()
        self.setObjectName("ansichtBereich")  # ohne eigenen Grund und Rahmen
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWidgetResizable(True)
        self.setWidget(label)
        self.setAccessibleName("Erklärung")
        self.setFocusPolicy(Qt.NoFocus)
        regel = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        regel.setHeightForWidth(True)
        self.setSizePolicy(regel)
        self._grenze: int | None = None

    def begrenzen(self, grenze: int | None) -> None:
        self._grenze = grenze
        self.setFocusPolicy(Qt.NoFocus if grenze is None else Qt.TabFocus)
        # Ohne Grenze passt der Text ganz. Ein noch sichtbarer Rollbalken nähme ihm sonst Breite, bräche ihn um eine Zeile
        # länger um und bliebe deshalb stehen.
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff if grenze is None else Qt.ScrollBarAsNeeded)
        self.updateGeometry()  # auch ohne neue Grenze: Von einem neuen Text im Label erfährt das äußere Layout sonst nichts

    def texthoehe(self, breite: int) -> int:
        return self.widget().heightForWidth(breite)

    def heightForWidth(self, breite: int) -> int:  # type: ignore[override]  # noqa: N802
        hoehe = self.texthoehe(breite)
        return hoehe if self._grenze is None else min(hoehe, self._grenze)

    def sizeHint(self) -> QSize:  # type: ignore[override]  # noqa: N802
        wunsch = self.widget().sizeHint()
        return QSize(wunsch.width(), self.heightForWidth(wunsch.width()))

    def minimumSizeHint(self) -> QSize:  # type: ignore[override]  # noqa: N802
        return QSize(self.widget().minimumSizeHint().width(), self.fontMetrics().lineSpacing())


class DemoPanel(QWidget):
    """Nicht-modales Erklärfenster der Demo: Schritt-Zähler, Überschrift, Erklärung und
    die Knöpfe „Weiter“/„Beenden“ (optional ein Zusatzknopf, z. B. „PDF öffnen“). Alle
    Texte als reiner Text (S-1: nie als HTML deuten)."""

    _STARTBREITE = 480
    #: Zusatzknöpfe der Demo (desktop_demo_schritte.py, extra()) und ob dabei „Vorheriger Text“/„Schritt zurück“
    #: daneben steht.
    _ZUSATZKNOEPFE = (("Neue PO vorführen", False), ("PDFs öffnen", True))

    #: Abstand zum linken und unteren Bildschirmrand.
    _RAND = 24
    #: So viele Zeilen der Erklärung sind immer zu sehen, auch über `hoehe_begrenzen` hinaus.
    _ZEILEN_MINDESTENS = 4

    def _startbreite(self) -> int:
        """So breit, dass die Knopfzeile in jedem Schritt hineinpasst: Dann muss das Fenster mitten in der Demo
        nicht breiter werden (seit der Programmschrift in 1.0.63 reichten 480 px dafür nicht mehr, CI
        21.11.2026). Höchstens so breit wie der Bildschirm abzüglich der Ränder."""
        vorher = (self.extra_btn.text(), self.extra_btn.isHidden(), self.zurueck_btn.isHidden())
        breite = 0
        self.extra_btn.setHidden(False)
        for text, mit_zurueck in self._ZUSATZKNOEPFE:
            self.extra_btn.setText(text)
            self.zurueck_btn.setHidden(not mit_zurueck)
            self.layout().activate()
            breite = max(breite, self.minimumSizeHint().width())
        self.extra_btn.setText(vorher[0])
        self.extra_btn.setHidden(vorher[1])
        self.zurueck_btn.setHidden(vorher[2])
        self.layout().activate()
        hoechstens = (self.parentWidget() or self).screen().availableGeometry().width() - 2 * self._RAND
        return max(self._STARTBREITE, min(breite, hoechstens))

    weiter_geklickt = Signal()
    beenden_geklickt = Signal()  # Fenster geschlossen: ohne Rückfrage beenden
    beenden_angefragt = Signal()  # Knopf „Beenden“: erst nachfragen (Nachtest 2, N9)
    auto_weiter_umgeschaltet = Signal(bool)
    rueckblick_geoeffnet = Signal()
    rueckblick_beendet = Signal()
    schritt_zurueck_geklickt = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent, Qt.Tool)
        self.setWindowTitle("Demoprüfung")
        self._schliessen_erlaubt = False
        self._extra_aktion: Callable[[], None] | None = None
        self._letzter = False

        self._labels_aufbauen()
        self._knoepfe_aufbauen()
        self._layout_aufbauen()

    def _labels_aufbauen(self) -> None:
        self.schritt_label = QLabel()
        self.titel_label = QLabel()
        schrift = QFont(self.titel_label.font())
        schrift.setBold(True)
        schrift.setPointSizeF(schrift.pointSizeF() * 1.25)
        self.titel_label.setFont(schrift)
        self.text_label = QLabel()
        self.hinweis_label = QLabel()
        # Eigene Zeile statt hinweis_label (das z. B. den Speicherort der PDF zeigt).
        self.pause_label = QLabel("Automatisch weiter angehalten – weiter mit „Weiter“.")
        self.pause_label.setVisible(False)
        for label in (self.schritt_label, self.titel_label, self.text_label, self.hinweis_label, self.pause_label):
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
        self.text_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.text_bereich = _TextBereich(self.text_label)
        #: Höchste Höhe mit Rahmen, solange ein Eingabefenster der Demo offen ist (hoehe_begrenzen).
        self._hoechstens: int | None = None
        self.text_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.hinweis_label.setVisible(False)

    def _knoepfe_aufbauen(self) -> None:
        self.extra_btn = QPushButton()
        self.extra_btn.setVisible(False)
        self.extra_btn.clicked.connect(self._extra_ausfuehren)
        # Automatisch weiter (Marcos Wunsch 05.10.2026): gilt für die ganze Demo, wird
        # nicht über sie hinaus gespeichert.
        self.auto_box = QCheckBox("Automatisch weiter")
        self.auto_box.setChecked(True)
        from desktop_demo import DemoTour  # erst hier: desktop_demo importiert dieses Modul

        self.auto_box.setToolTip(
            "Ist ein Schritt fertig, geht es nach einer Lesezeit (mindestens "
            f"{DemoTour.AUTO_WEITER_S} Sekunden, bei langen Texten länger) von allein weiter."
        )
        # UX-Test 03.11.2026, X6: die Erklärung eines früheren Schritts noch einmal lesen; seit
        # UX-Test 2026-11 (T12) ab Schritt 4 „Schritt zurück“ (siehe zurueck_modus).
        self.zurueck_btn = QPushButton("Vorheriger Text")
        self.zurueck_btn.setToolTip("Zeigt die Erklärung des vorigen Schritts noch einmal – das automatische Weiter "
                                    "wartet solange.")
        self.zurueck_btn.setVisible(False)
        self.zurueck_btn.clicked.connect(self._zurueck_gedrueckt)
        self._echtes_zurueck = False  # siehe zurueck_modus
        self._verlauf: list[tuple[str, str, str]] = []
        self._rueckblick: int | None = None
        self._sichtbar_vor_rueckblick: tuple[bool, bool, bool] | None = None
        self.auto_box.toggled.connect(self.auto_weiter_umgeschaltet)
        self.beenden_btn = QPushButton("Beenden")
        self.beenden_btn.setToolTip("Demo abbrechen – der Demo-Termin wird gelöscht.")
        self.beenden_btn.clicked.connect(self.beenden_angefragt)
        self.weiter_btn = QPushButton("Weiter")
        self.weiter_btn.setObjectName("primaerButton")  # siehe _QSS_TEMPLATE
        # Symbol rechts vom Text (Pfeil nach vorn): Qt setzt das Icon bei umgekehrter
        # Leserichtung ans Ende; der Text selbst bleibt links nach rechts (Marco 01.11.2026,
        # Symbole statt „▶“/„✔“).
        self.weiter_btn.setLayoutDirection(Qt.RightToLeft)
        symbol_setzen(self.weiter_btn, "chevron-right", "AKZENT_TEXT")
        # „Weiter“ behält auch mit Countdown und als „Fertig“ seine Größe.
        breiten = []
        for text in ("Weiter (99)", "Fertig", "Weiter"):
            self.weiter_btn.setText(text)
            breiten.append(self.weiter_btn.sizeHint().width())
        self.weiter_btn.setMinimumWidth(max(breiten))
        self.weiter_btn.setDefault(True)
        self.weiter_btn.clicked.connect(self._weiter_gedrueckt)
        # setDefault wirkt nur in QDialog - das Erklärfenster ist ein QWidget (UX-Test
        # 03.11.2026: Enter bewirkte nichts).
        for taste in (Qt.Key_Return, Qt.Key_Enter):
            QShortcut(QKeySequence(taste), self, activated=self._enter_gedrueckt)

    def _layout_aufbauen(self) -> None:
        # „Automatisch weiter“ steht oben: Mit ihm in der Knopfzeile war das Fenster bei „Sehr groß“ über 800 px
        # breit und verdeckte auf 1366 px die halbe Tabelle, die es erklärt (UX-Test 12/2026, B14).
        kopf_zeile = QHBoxLayout()
        kopf_zeile.addWidget(self.schritt_label, 1)
        kopf_zeile.addWidget(self.auto_box)
        knopf_zeile = QHBoxLayout()
        knopf_zeile.addWidget(self.zurueck_btn)
        knopf_zeile.addWidget(self.extra_btn)
        knopf_zeile.addStretch()
        knopf_zeile.addWidget(self.beenden_btn)
        knopf_zeile.addWidget(self.weiter_btn)

        layout = QVBoxLayout(self)
        layout.addLayout(kopf_zeile)
        layout.addWidget(self.titel_label)
        layout.addWidget(self.text_bereich, 1)
        layout.addWidget(self.hinweis_label)
        layout.addWidget(self.pause_label)
        layout.addLayout(knopf_zeile)
        self.setMinimumWidth(440)
        self._positioniert = False
        # Unterkante (Bildschirmkoordinate), an der das Fenster mit seinen Knöpfen stehen
        # bleibt, solange es nicht verschoben wird - siehe _im_bildschirm_halten.
        self._unten: int | None = None
        # True, solange das Programm selbst Größe und Lage anpasst (_groesse_anpassen) - nur
        # dann wird die Unterkante festgehalten, nicht wenn der Anwender am Rand zieht.
        self._eigene_groessenaenderung = False
        # True, während anzeigen() die Zeilen zurücksetzt - die Größe passt es danach einmal an.
        self._anpassung_aufgeschoben = False
        # True, während eine Zeile ein-/ausgeblendet wird (_sichtbarkeit_setzen).
        self._anpassung_folgt = False
        #: Übliche Breite; nur Texte, die so nicht auf den Bildschirm passen, bekommen mehr (_passende_groesse).
        self._breite = self._startbreite()
        self._gesetzte_breite = self._breite  # vom Programm, nicht vom Anwender gezogen
        self.resize(self._breite, 320)

    def breite_festlegen(self, schritte: list[DemoSchritt]) -> None:
        """Eine Breite für die ganze Demo: so schmal wie möglich, aber so, dass auch der längste Text auf den
        Bildschirm passt. Würde das Fenster erst dort breiter, rückte „Weiter“ mitten in der Demo weg
        (Marco 01.11.2026 und 24.12.2026)."""
        gemerkt = (self.schritt_label.text(), self.titel_label.text(), self.text_label.text())
        sichtbar = [(w, w.isHidden()) for w in (self.pause_label, self.hinweis_label)]
        self._anpassung_folgt = True  # keine Größe übernehmen, die Qt zwischendurch setzt
        try:
            breite = self._startbreite()
            for w, _verborgen in sichtbar:
                w.setHidden(False)
            for schritt in schritte:
                self.titel_label.setText(schritt.titel)
                self.text_label.setText(schritt.text)
                self.hinweis_label.setText(self._umbrechbar(schritt.hinweis_muster))
                self.hinweis_label.setHidden(not schritt.hinweis_muster)
                breite = self._groesse_fuer(breite)[0]
            for label, text in zip((self.schritt_label, self.titel_label, self.text_label), gemerkt, strict=True):
                label.setText(text)
            self.hinweis_label.setText("")
            for w, verborgen in sichtbar:
                w.setHidden(verborgen)
            self.layout().activate()
        finally:
            self._anpassung_folgt = False
        if breite != self._breite:
            self._breite = breite
            self._positioniert = False  # anzeigen() setzt es neu in die Ecke

    def anzeigen(self, nummer: int, anzahl: int, schritt: DemoSchritt, letzter: bool) -> None:
        # Nummer 0 = Begrüßung; die übrigen Schritte tragen ihre Nummer auch im Titel.
        self.schritt_label.setText(f"Schritt {nummer} von {anzahl}" if nummer else "Einführung")
        self.titel_label.setText(schritt.titel)
        self.text_label.setText(schritt.text)
        self.text_bereich.verticalScrollBar().setValue(0)
        self._verlauf.append((self.schritt_label.text(), schritt.titel, schritt.text))
        self._rueckblick = None
        self._sichtbar_vor_rueckblick = None  # hinweis()/extra() unten setzen die Zeilen neu
        self._sichtbarkeit_setzen(self.zurueck_btn, len(self._verlauf) > 1)
        self.zurueck_btn.setEnabled(True)
        # Die Zeilen unten einzeln zurücksetzen, die Größe aber nur einmal am Ende anpassen:
        # sonst rückte das Fenster je Zeile neu (Verifikation 21.11.2026).
        self._anpassung_aufgeschoben = True
        try:
            self.hinweis(None)
            self.extra(None)
            self._letzter = letzter
            self.countdown_anzeigen(None)
            self.angehalten_anzeigen(False)
        finally:
            self._anpassung_aufgeschoben = False
        self.weiter_btn.setEnabled(True)
        self._groesse_anpassen()
        if not self._positioniert:
            self._positioniert = True
            self._in_ecke_setzen()
        self.show()
        # B5 (UX-Test 12/2026): Fokus auf „Weiter“ - sonst bekam beim Öffnen der erste Knopf der Zeile
        # („Neue PO vorführen“) den Fokus, und Enter löste ihn statt „Weiter“ aus (_enter_gedrueckt).
        self.weiter_btn.setFocus()
        # Erst nach show() kennt Qt den Fensterrahmen (Titelleiste) und damit die echte Höhe.
        self._im_bildschirm_halten()
        self.raise_()

    def countdown_anzeigen(self, sekunden: int | None) -> None:
        """Knopftext „Weiter (n)“ während des Countdowns, sonst „Weiter“ bzw. im letzten
        Schritt „Fertig“ (dort gibt es keinen Countdown) - mit Pfeil bzw. Haken als Symbol."""
        # Schriftfarbe auf dem Akzent (primaerButton), im dunklen Design dunkel.
        symbol_setzen(self.weiter_btn, "check" if self._letzter else "chevron-right", "AKZENT_TEXT")
        if self._letzter:
            self.weiter_btn.setText("Fertig")
        elif sekunden is None:
            self.weiter_btn.setText("Weiter")
        else:
            self.weiter_btn.setText(f"Weiter ({sekunden})")

    def _texte_zeigen(self, eintrag: tuple[str, str, str], rueckblick: bool) -> None:
        schritt, titel, text = eintrag
        self.schritt_label.setText(f"Rückblick – {schritt}" if rueckblick else schritt)
        self.titel_label.setText(titel)
        self.text_label.setText(text)
        self.text_bereich.verticalScrollBar().setValue(0)
        # Hinweis- und Zusatzzeile gehören zum laufenden Schritt - im Rückblick ausblenden
        # (Verifikation A6, Befund 4), danach wie vorher zeigen.
        if rueckblick:
            if self._sichtbar_vor_rueckblick is None:
                self._sichtbar_vor_rueckblick = (self.hinweis_label.isVisible(), self.extra_btn.isVisible(),
                                                 self.pause_label.isVisible())
            for widget in (self.hinweis_label, self.extra_btn, self.pause_label):
                self._sichtbarkeit_setzen(widget, False)
        elif self._sichtbar_vor_rueckblick is not None:
            for widget, sichtbar in zip((self.hinweis_label, self.extra_btn, self.pause_label),
                                        self._sichtbar_vor_rueckblick):
                self._sichtbarkeit_setzen(widget, sichtbar)
            self._sichtbar_vor_rueckblick = None
        self._groesse_anpassen()

    def im_rueckblick(self) -> bool:
        return self._rueckblick is not None

    def zurueck_modus(self, echt: bool) -> None:
        """UX-Test 2026-11, T12 (Marco 04.11.2026, ersetzt R4): ab Schritt 4 spielt „Schritt
        zurück“ den vorigen Schritt wirklich noch einmal ab (der Stand davor wird
        wiederhergestellt). Bis Schritt 3 gibt es keinen früheren Schritt im Demo-Termin, dort
        bleibt „Vorheriger Text“."""
        self._echtes_zurueck = echt
        if echt:
            self.zurueck_btn.setText("Schritt zurück")
            self.zurueck_btn.setToolTip(
                "Nimmt den vorigen Schritt zurück und spielt ihn noch einmal ab (aus Schritt 10 "
                "und 11 zurück bis „Ergebnisse eintragen“)."
            )
        else:
            self.zurueck_btn.setText("Vorheriger Text")
            self.zurueck_btn.setToolTip("Zeigt die Erklärung des vorigen Schritts noch einmal – das automatische "
                                        "Weiter wartet solange.")

    def verlauf_kuerzen(self, anzahl: int) -> None:
        """Nach „Schritt zurück“: nur die Erklärungen der Schritte vor dem Ziel behalten."""
        del self._verlauf[anzahl:]

    def _zurueck_gedrueckt(self) -> None:
        if self._echtes_zurueck and self._rueckblick is None:
            self.schritt_zurueck_geklickt.emit()
        else:
            self._rueckblick_zeigen()

    def _rueckblick_zeigen(self) -> None:
        """Eine Erklärung weiter zurück; die Tour wartet solange (rueckblick_geoeffnet)."""
        aktuell = len(self._verlauf) - 1 if self._rueckblick is None else self._rueckblick
        if aktuell <= 0:
            return
        erster = self._rueckblick is None
        self._rueckblick = aktuell - 1
        self._texte_zeigen(self._verlauf[self._rueckblick], rueckblick=True)
        self.zurueck_btn.setEnabled(self._rueckblick > 0)
        if erster:
            self.rueckblick_geoeffnet.emit()
        self.weiter_btn.setText("Aktueller Schritt")

    def _rueckblick_beenden(self) -> None:
        if self._rueckblick is None:
            return
        self._rueckblick = None
        self._texte_zeigen(self._verlauf[-1], rueckblick=False)
        self.zurueck_btn.setEnabled(True)
        self.countdown_anzeigen(None)
        self.rueckblick_beendet.emit()

    def _weiter_gedrueckt(self) -> None:
        if self._rueckblick is not None:
            # Erst zurück zum laufenden Schritt, nicht gleich weiter.
            self._rueckblick_beenden()
            return
        self.weiter_geklickt.emit()

    def _enter_gedrueckt(self) -> None:
        # Enter löst wie unter Windows üblich den Knopf mit dem Fokus aus, sonst „Weiter“
        # (Verifikation A6, Befund 5).
        fokus = self.focusWidget()
        knopf = fokus if isinstance(fokus, QPushButton) and fokus.isVisible() else self.weiter_btn
        if knopf.isEnabled() and knopf.isVisible():
            knopf.click()

    def _zeile_zeigen(self, nummer: int, widget: QWidget, sichtbar: bool) -> None:
        """Hinweis-/Zusatz-/Pausenzeile zeigen oder ausblenden - im Rückblick erst bei der
        Rückkehr zum laufenden Schritt (Verifikation A6, Befund 4)."""
        if self._sichtbar_vor_rueckblick is not None:
            werte = list(self._sichtbar_vor_rueckblick)
            werte[nummer] = sichtbar
            self._sichtbar_vor_rueckblick = tuple(werte)
            return
        self._sichtbarkeit_setzen(widget, sichtbar)

    def _sichtbarkeit_setzen(self, widget: QWidget, sichtbar: bool) -> None:
        """Zeile ein-/ausblenden. Qt vergrößert das Fenster dabei sofort selbst nach unten;
        das ist kein Ziehen des Anwenders und wird nicht verankert, denn jeder Aufrufer ruft
        gleich danach _groesse_anpassen, das Größe und Lage in einem Schritt setzt (sonst
        sprang das Fenster zweimal, 21.11.2026)."""
        self._anpassung_folgt = True
        try:
            widget.setVisible(sichtbar)
        finally:
            self._anpassung_folgt = False

    def angehalten_anzeigen(self, angehalten: bool) -> None:
        self._zeile_zeigen(2, self.pause_label, angehalten)
        self._groesse_anpassen()

    @staticmethod
    def _umbrechbar(text: str) -> str:
        """Unsichtbare Umbruchstellen nach jedem Pfadtrenner: ein langer Speicherpfad bricht so im Fenster um,
        statt rechts abgeschnitten zu werden (Marco 01.11.2026)."""
        return text.replace("\\", "\\​").replace("/", "/​")

    def hinweis(self, text: str | None) -> None:
        self.hinweis_label.setText(self._umbrechbar(text or ""))
        self._zeile_zeigen(0, self.hinweis_label, bool(text))
        self._groesse_anpassen()

    def extra(self, beschriftung: str | None, aktion: Callable[[], None] | None = None) -> None:
        self._extra_aktion = aktion
        self.extra_btn.setText(beschriftung or "")
        self._zeile_zeigen(1, self.extra_btn, bool(beschriftung))
        self._groesse_anpassen()

    def _passende_groesse(self) -> tuple[int, int]:
        """Festgelegte Breite und die Höhe dazu; nur wenn der Text so nicht auf den Bildschirm passt, breiter. Mit
        `hoehe_begrenzen` niedriger: Dann rollt der Erklärtext, die Knöpfe bleiben stehen."""
        breite, hoehe = self._groesse_fuer(self._breite)
        if self._hoechstens is not None:
            zu_viel = hoehe + self.frameGeometry().height() - self.height() - self._hoechstens
            if zu_viel > 0:
                raender = self.layout().contentsMargins()
                text = self.text_bereich.texthoehe(breite - raender.left() - raender.right())
                self.text_bereich.begrenzen(max(self._ZEILEN_MINDESTENS * self.fontMetrics().lineSpacing(),
                                                text - zu_viel))
                self.layout().activate()
                hoehe = max(self.layout().totalHeightForWidth(breite), self.minimumSizeHint().height())
        return breite, hoehe

    def hoehe_begrenzen(self, hoechstens: int | None) -> None:
        """Das Fenster samt Rahmen höchstens so hoch, damit ein Eingabefenster der Demo darüber passt (UX-Test 12/2026,
        G2); None: wieder so hoch wie der Text. Die Unterkante und damit „Weiter“ bleiben stehen."""
        if hoechstens != self._hoechstens:
            self._hoechstens = hoechstens
            self._groesse_anpassen()

    def _groesse_fuer(self, breite: int) -> tuple[int, int]:
        """Breite (mindestens `breite`) und Höhe, bei denen der ganze Text zu sehen ist."""
        self.text_bereich.begrenzen(None)
        frei = self.screen().availableGeometry()
        self.layout().activate()
        klein = self.minimumSizeHint()
        # Vor dem ersten Anzeigen kennt Qt den Fensterrahmen noch nicht: Titelleiste aus dem Stil.
        rahmen = max(self.frameGeometry().height() - self.height(),
                     self.style().pixelMetric(QStyle.PM_TitleBarHeight) + 8)
        platz = frei.height() - rahmen - self._RAND
        breite = max(breite, klein.width())
        while True:
            hoehe = self.layout().totalHeightForWidth(breite)
            hoehe = max(hoehe, klein.height()) if hoehe > 0 else self.height()
            if hoehe <= platz or breite + 20 > frei.width() - 2 * self._RAND:
                return breite, hoehe
            breite += 20

    def _groesse_anpassen(self) -> None:
        """Höhe passend zum Inhalt, Breite gleich (siehe breite_festlegen). Kommt während eines
        Schritts eine Zeile dazu (z. B. „Gespeichert unter …“), wächst das Fenster mit - sonst quetschte Qt den
        umbrechenden Erklärtext, er war mitten in der Zeile abgeschnitten (A4-Prüfung am
        echten Windows, Marco 01.11.2026). Bewusst nicht adjustSize(): das änderte je Schritt
        auch die Breite (und damit die Lage von „Weiter“) und machte das Fenster für einen
        langen Speicherpfad so breit, dass es rechts aus dem Bildschirm ragte. Die Unterkante
        bleibt dabei fest (wie in _im_bildschirm_halten).

        Braucht die Knopfzeile mehr Breite (z. B. mit „PDF öffnen“ bei großer Schrift), wächst
        das Fenster nach links: Sonst verbreiterte Qt es nach rechts und „Weiter“ rückte weg
        (CI unter Linux, 21.11.2026). Größe und Lage ändern sich in einem Schritt
        (setGeometry statt resize + move), damit das Fenster nicht mehrmals springt."""
        if self._anpassung_aufgeschoben:
            return  # anzeigen() passt am Ende einmal an
        # Layout jetzt aktualisieren, nicht erst im nächsten Ereignisdurchlauf: sonst rechnete
        # das mit veralteten Mindestmaßen, und Qt vergrößerte das Fenster danach selbst noch
        # einmal (ein zweiter Sprung). Wächst das Fenster dabei von selbst (Qt setzt die Mindesthöhe),
        # ist das kein Ziehen des Anwenders und soll weder verankern noch die Unterkante merken
        # (resizeEvent): ab 01.01.2027 ist Schritt 12 niedriger, und das Fenster sprang in Schritt 13
        # dreimal statt zweimal (Durchsicht 28.11.2026).
        self._anpassung_folgt = True
        try:
            self.layout().activate()
        finally:
            self._anpassung_folgt = False
        geo = self.geometry()
        breite, hoehe = self._passende_groesse()
        x, y = geo.x(), geo.y()
        if self._positioniert:
            rahmen = self.frameGeometry()
            frei = self.screen().availableGeometry()
            # Die rechte Kante bleibt stehen, solange links Platz ist.
            x -= min(breite - geo.width(), rahmen.left() - frei.left())
            oben = self._oben_fuer(hoehe + rahmen.height() - geo.height())
            y += oben - rahmen.top()
        # Auch die Lage vergleichen: Hat Qt die Höhe beim Einblenden einer Zeile schon selbst
        # gesetzt (siehe _sichtbarkeit_setzen), fehlt noch das Verankern.
        if (x, y, breite, hoehe) == (geo.x(), geo.y(), geo.width(), geo.height()):
            return
        self._eigene_groessenaenderung = True
        self._gesetzte_breite = breite
        try:
            self.setGeometry(x, y, breite, hoehe)
        finally:
            self._eigene_groessenaenderung = False

    def fehler(self, text: str) -> None:
        # Verifikation A6, Befund 1: erst zurück zum fehlerhaften Schritt - sonst stand der
        # Fehler unter einem alten Text und kein Knopf führte zurück.
        if self._rueckblick is not None:
            self._rueckblick = None
            self._texte_zeigen(self._verlauf[-1], rueckblick=False)
        self.zurueck_btn.setVisible(False)
        self.hinweis(text)
        self.weiter_btn.setEnabled(False)

    def _in_ecke_setzen(self) -> None:
        """Unten links, für die ganze Demo: Dort liegt ein Teil über der Seitenleiste und nicht über der erklärten
        Tabelle (UX-Test 12/2026, B14). Früher wich das Fenster in die andere Ecke aus, wenn es die erklärte Stelle
        verdeckte; dabei sprang „Weiter“ weg (Marco 24.12.2026)."""
        bildschirm = (self.parentWidget() or self).screen().availableGeometry()
        y = bildschirm.bottom() - self.frameGeometry().height() + 1 - self._RAND  # wie _oben_fuer
        self.move(bildschirm.left() + self._RAND, max(bildschirm.top(), y))

    def _im_bildschirm_halten(self) -> None:
        """Unterkante verankern: Ändert sich die Höhe (anderer Schritt, „Gespeichert unter …“),
        wächst oder schrumpft das Fenster nach oben. Die Knöpfe unten, vor allem „Weiter“,
        bleiben so an derselben Stelle, statt dass man ihnen mit der Maus nachfahren muss
        (Marco 01.11.2026). Nie unter den Bildschirmrand bzw. die Taskleiste (Desktop-Prüfung
        14.10.2026, Teil 10 Nr. 1). Verschiebt der Anwender das Fenster, gilt dessen neue
        Unterkante (moveEvent)."""
        if not self._positioniert:
            return
        oben = self._oben_fuer(self.frameGeometry().height())
        if oben != self.frameGeometry().top():
            self.move(self.x(), oben)

    def _oben_fuer(self, rahmen_hoehe: int) -> int:
        """Oberkante (mit Rahmen), bei der ein Fenster dieser Höhe auf der verankerten
        Unterkante steht - nie unter den Bildschirmrand bzw. die Taskleiste, nie über den
        oberen Rand."""
        # Bildschirm, auf dem das Erklärfenster gerade steht (ggf. vom Anwender auf einen
        # zweiten Monitor gezogen).
        bildschirm = self.screen().availableGeometry()
        unten_max = bildschirm.bottom() - self._RAND
        unten = min(self._unten if self._unten is not None else self.frameGeometry().bottom(), unten_max)
        return max(bildschirm.top(), unten - rahmen_hoehe + 1)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self._anpassung_folgt:
            return  # siehe _sichtbarkeit_setzen
        if not self._eigene_groessenaenderung and self._positioniert:
            # Der Anwender zieht selbst am Rand: dort bleiben, die neue Unterkante gilt.
            self._unten = self.frameGeometry().bottom()
            if event.size().width() not in (event.oldSize().width(), self._gesetzte_breite):
                self._breite = event.size().width()
        self._im_bildschirm_halten()

    def moveEvent(self, event) -> None:  # type: ignore[override]
        super().moveEvent(event)
        if self._positioniert:
            self._unten = self.frameGeometry().bottom()

    def _extra_ausfuehren(self) -> None:
        if self._extra_aktion is not None:
            self._extra_aktion()

    def schliessen(self) -> None:
        self._schliessen_erlaubt = True
        self.close()
        self.deleteLater()

    def closeEvent(self, event) -> None:  # type: ignore[override]
        # Schließen über das X des Fensters = Demo beenden.
        if not self._schliessen_erlaubt:
            self.beenden_geklickt.emit()
        event.accept()
