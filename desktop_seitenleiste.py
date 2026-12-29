"""
Rahmen des Hauptfensters: Seitenleiste und Ansichtswechsel (Marco 23.12.2026, Einbau der neuen
Oberfläche, Teil 3). Ersetzt die frühere Reiterleiste (QTabWidget).

Jede Ansicht hat einen festen Schlüssel (ANSICHTEN). Kein Code hängt an Position oder Titel: gewechselt
wird immer über `AnsichtenRahmen.oeffnen("zeitplan")`, die Hilfe springt über denselben Schlüssel an ihren
Abschnitt (desktop_hilfe._hilfe_anker), und Strg+1 bis Strg+9 stehen in der Tabelle.

Der Rahmen kennt weder Termin noch Fachlogik; das Hauptfenster hängt sich über die Rückfrage vor dem
Wechsel (`rueckfrage_setzen`) und das Signal `gewechselt` ein. Bewusst KEIN `import app` (siehe
desktop_programm.py).
"""

from __future__ import annotations

import sys
import weakref
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from desktop_darstellung import schrift_faktor
from desktop_gemeinsam import _klartext_tooltip, _zeilen_umbrechen, beagle_rund, symbol_setzen
from desktop_rollen import RollFlaeche


@dataclass(frozen=True)
class Ansicht:
    """Ein Eintrag der Seitenleiste. `gruppe` ist die Überschrift, unter der er steht ("" = ohne)."""

    schluessel: str
    titel: str
    symbol: str
    gruppe: str = ""
    kuerzel: str = ""


#: Reihenfolge der Seitenleiste (Plan 23.12.2026). Strg+1 bis Strg+9 gehören den ersten neun Ansichten.
ANSICHTEN: tuple[Ansicht, ...] = (
    Ansicht("ueberblick", "Überblick", "menue-ueberblick", "", "Ctrl+1"),
    Ansicht("checkliste", "Checkliste", "menue-checkliste", "", "Ctrl+2"),
    Ansicht("termindaten", "Termindaten", "menue-termindaten", "Vorbereiten", "Ctrl+3"),
    Ansicht("meldungen", "Meldungen einlesen", "menue-meldungen", "Vorbereiten", "Ctrl+4"),
    Ansicht("teilnehmer", "Teilnehmer", "menue-teilnehmer", "Vorbereiten", "Ctrl+5"),
    Ansicht("bedarf", "Richter & Behältnisse", "menue-behaeltnisse", "Vorbereiten", "Ctrl+6"),
    Ansicht("zeitplan", "Zeitplan", "menue-zeitplan", "Vorbereiten", "Ctrl+7"),
    Ansicht("ergebnisse", "Ergebnisse eintragen", "menue-ergebnisse", "Prüfungstag", "Ctrl+8"),
    Ansicht("web", "Richter am Handy", "menue-handy", "Prüfungstag", "Ctrl+9"),
    Ansicht("rangliste", "Rangliste", "menue-rangliste", "Prüfungstag"),
    Ansicht("ausdrucke", "Ausdrucke", "menue-ausdrucke", "Abschluss"),
    Ansicht("abrechnung", "Richter abrechnen", "menue-abrechnung", "Abschluss"),
    Ansicht("sicherung", "Datensicherung", "menue-sicherung", "Abschluss"),
)

#: Unten in der Seitenleiste, unabhängig vom geöffneten Termin.
ANSICHTEN_UNTEN: tuple[Ansicht, ...] = (
    Ansicht("einstellungen", "Einstellungen", "menue-einstellungen"),
    Ansicht("hilfe", "Hilfe", "menue-hilfe"),
)

#: Kein Wechsel, sondern eine Aktion: öffnet den Startdialog (AnsichtenRahmen.anderer_termin_gewuenscht).
ANDERER_TERMIN = Ansicht("anderer_termin", "Anderer Termin", "menue-termin-oeffnen")

START_ANSICHT = "ueberblick"

_JE_SCHLUESSEL = {a.schluessel: a for a in (*ANSICHTEN, *ANSICHTEN_UNTEN, ANDERER_TERMIN)}

#: Kleinste Zeile: Schrifthöhe plus Rand oben und unten zusammen (Seitenleiste.kleinste_zeile).
_ZEILE_RAND = 4
_ZEILE_NORMAL = 34
_BREITE_MIN = 236
_SYMBOL = 20
_BILD = 44


def ansicht_titel(schluessel: str) -> str:
    """Sichtbarer Name einer Ansicht zu ihrem Schlüssel."""
    return _JE_SCHLUESSEL[schluessel].titel


class UmbruchLabel(QLabel):
    """Label mit Wortumbruch, dessen Höhe zur Breite passt - ein schlichtes QLabel schneidet neben einem
    Knopf sonst Zeilen ab. Reiner Text (S-1: Vereinsname und Ort stammen aus der Termin-Datei)."""

    def __init__(self, text: str = "", name: str = ""):
        super().__init__(text)
        self.setObjectName(name)
        self.setTextFormat(Qt.PlainText)
        self.setWordWrap(True)
        regel = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        regel.setHeightForWidth(True)
        self.setSizePolicy(regel)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._hoehe_anpassen()

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self._hoehe_anpassen()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._hoehe_anpassen()

    def _hoehe_anpassen(self) -> None:
        if self.width() <= 0:
            return
        # Erst auf 0: heightForWidth zählt die Mindesthöhe mit, das Label würde sonst nie wieder niedriger.
        self.setMinimumHeight(0)
        if self.text():
            self.setMinimumHeight(self.heightForWidth(self.width()))


class _VereinLabel(UmbruchLabel):
    """Vereinsname in höchstens zwei Zeilen, damit ein langer das Menü nicht aus dem Bild schiebt. `text()` und
    der Bildschirmleser haben immer den ganzen Namen, der Hinweis unter dem Mauszeiger, sobald etwas fehlt."""

    ZEILEN = 2

    def _umbrechen(self, breite: int) -> tuple[list[str], bool]:
        return _zeilen_umbrechen(self.text(), self.font(), breite, self.ZEILEN)

    def heightForWidth(self, breite: int) -> int:  # noqa: N802
        hoehe = super().heightForWidth(breite)
        return min(hoehe, self.ZEILEN * self.fontMetrics().height()) if self._umbrechen(breite)[1] else hoehe

    def _hoehe_anpassen(self) -> None:
        super()._hoehe_anpassen()
        self.setToolTip(_klartext_tooltip(self.text()) if self._umbrechen(self.width())[1] else "")

    def paintEvent(self, event) -> None:  # type: ignore[override]
        zeilen, gekuerzt = self._umbrechen(self.width())
        if not gekuerzt:
            super().paintEvent(event)
            return
        maler = QPainter(self)
        maler.setPen(self.palette().color(QPalette.WindowText))
        hoehe = self.fontMetrics().height()
        for nummer, zeile in enumerate(zeilen):
            maler.drawText(0, nummer * hoehe, self.width(), hoehe, int(Qt.AlignLeft | Qt.AlignVCenter), zeile)


class _MenueKnopf(QPushButton):
    """Zeile der Seitenleiste. Der Haken (aktuelle Ansicht) ändert sich nie durch den Klick selbst, sondern
    nur über Seitenleiste.markieren() - sonst stünde er nach „Abbrechen“ in der Rückfrage falsch.
    Pfeile, Pos1 und Ende verschieben nur den Rahmen, Enter und Leertaste wechseln."""

    schritt_gewuenscht = Signal(object, int)

    def __init__(self, ansicht: Ansicht):
        super().__init__("  " + ansicht.titel.replace("&", "&&"))
        self.ansicht = ansicht
        self.setCheckable(True)
        # Nur mit der Tastatur erreichbar: Qt kennt kein :focus-visible, so zeigt nach einem Mausklick
        # nichts einen Rahmen.
        self.setFocusPolicy(Qt.NoFocus)
        self.setAccessibleName(ansicht.titel)
        symbol_setzen(self, ansicht.symbol, "KOPF_TEXT", _SYMBOL)
        self.setIconSize(QSize(_SYMBOL, _SYMBOL))
        self.grund_setzen("")

    def grund_setzen(self, grund: str) -> None:
        """Gesperrt mit Begründung, "" gibt wieder frei. Der Hinweis nennt sonst das Kürzel."""
        self.setEnabled(not grund)
        kuerzel = self.ansicht.kuerzel.replace("Ctrl", "Strg")
        hinweis = f"{self.ansicht.titel} ({kuerzel})" if kuerzel else self.ansicht.titel
        self.setToolTip(grund or hinweis)
        self.setAccessibleDescription(grund or (f"Tastenkürzel {kuerzel}" if kuerzel else ""))

    def nextCheckState(self) -> None:  # noqa: N802
        """Absichtlich leer, siehe Klassenbeschreibung."""

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        taste = event.key()
        if event.modifiers() & ~Qt.KeypadModifier:
            super().keyPressEvent(event)
        elif taste in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
        elif taste in (Qt.Key_Down, Qt.Key_Up):
            self.schritt_gewuenscht.emit(self, 1 if taste == Qt.Key_Down else -1)
        elif taste in (Qt.Key_Home, Qt.Key_End):
            self.schritt_gewuenscht.emit(self, -1000 if taste == Qt.Key_Home else 1000)
        elif taste in (Qt.Key_Left, Qt.Key_Right):
            event.accept()  # QAbstractButton spränge sonst zum räumlich nächsten Knopf
        else:
            super().keyPressEvent(event)


class Seitenleiste(QWidget):
    """Dunkle Leiste links: Beagle, Verein, Datum und Ort, darunter die Ansichten. Die Zeilenhöhe richtet
    sich nach der Höhe des Fensters; reicht sie auch mit den kleinsten Zeilen nicht, rollt die Leiste
    (_Leistenbereich). Für die Tabulatortaste ist das Menü ein einziger Halt (auf der aktuellen Ansicht bzw.
    dort, wo der Rahmen zuletzt stand)."""

    gewaehlt = Signal(str)
    #: Diese Zeile soll zu sehen sein (Rahmen verschoben oder Ansicht gewechselt), siehe _Leistenbereich.
    zeile_zeigen = Signal(QWidget)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("seitenleiste")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._knoepfe: dict[str, _MenueKnopf] = {}
        self._gruppen: list[QLabel] = []
        self._fertig = False
        self._platz: int | None = None  # sichtbare Höhe im Rollbereich, siehe platz_setzen
        self._feste_hoehe = 0  # alles außer den Zeilen, siehe _masse_anpassen

        self.bild_label = QLabel()
        self.bild_label.setPixmap(beagle_rund(_BILD))
        self.bild_label.setFixedSize(_BILD, _BILD)
        self.verein_label = _VereinLabel(name="seitenVerein")
        self.termin_label = UmbruchLabel(name="seitenTermin")
        texte = QVBoxLayout()
        texte.setSpacing(0)
        texte.addWidget(self.verein_label)
        texte.addWidget(self.termin_label)
        kopf = QHBoxLayout()
        kopf.setSpacing(10)
        kopf.addWidget(self.bild_label, 0, Qt.AlignTop)
        kopf.addLayout(texte, 1)

        #: Nur während der Demoprüfung sichtbar (HauptFenster._demo_sperren).
        self.demo_knopf = QPushButton("Erklärfenster zeigen")
        self.demo_knopf.setObjectName("seitenDemo")
        self.demo_knopf.setToolTip("Holt das Erklärfenster der laufenden Demoprüfung wieder nach vorn.")
        self.demo_knopf.hide()

        spalte = QVBoxLayout(self)
        spalte.setContentsMargins(10, 12, 10, 8)
        spalte.setSpacing(0)
        spalte.addLayout(kopf)
        spalte.addSpacing(6)
        spalte.addWidget(self.demo_knopf)
        gruppe = ""
        for ansicht in ANSICHTEN:
            if ansicht.gruppe != gruppe:
                gruppe = ansicht.gruppe
                label = QLabel(gruppe)
                label.setObjectName("seitenGruppe")
                label.setContentsMargins(10, 0, 0, 0)
                label.setAlignment(Qt.AlignLeft | Qt.AlignBottom)
                self._gruppen.append(label)
                spalte.addWidget(label)
            self._knopf_anlegen(ansicht, spalte)
        spalte.addStretch(1)
        trenner = QFrame()
        trenner.setObjectName("seitenTrenner")
        trenner.setFixedHeight(1)
        spalte.addWidget(trenner)
        spalte.addSpacing(4)
        for ansicht in (ANDERER_TERMIN, *ANSICHTEN_UNTEN):
            self._knopf_anlegen(ansicht, spalte)
        self._fertig = True
        self.markieren(START_ANSICHT)
        self._masse_anpassen()

    def _knopf_anlegen(self, ansicht: Ansicht, spalte: QVBoxLayout) -> None:
        knopf = _MenueKnopf(ansicht)
        knopf.clicked.connect(self._geklickt)
        knopf.schritt_gewuenscht.connect(self._rahmen_verschieben)
        self._knoepfe[ansicht.schluessel] = knopf
        spalte.addWidget(knopf)

    # --- Schnittstelle ---------------------------------------------------------------------------

    def knopf(self, schluessel: str) -> QPushButton:
        return self._knoepfe[schluessel]

    def markieren(self, schluessel: str) -> None:
        """Zeigt `schluessel` als aktuelle Ansicht (wechselt nichts)."""
        for name, knopf in self._knoepfe.items():
            knopf.setChecked(name == schluessel)
        self._tabhalt_setzen(self._knoepfe[schluessel])

    def grund_setzen(self, schluessel: str, grund: str) -> None:
        self._knoepfe[schluessel].grund_setzen(grund)

    def termin_setzen(self, verein: str, zeilen: list[str]) -> None:
        """Kopf der Leiste: Verein und darunter je Zeile eine Angabe (Datum, Ort)."""
        self.verein_label.setText(verein)
        self.termin_label.setText("\n".join(z for z in zeilen if z))
        self._masse_anpassen()

    def demo_zeigen(self, aktiv: bool) -> None:
        self.demo_knopf.setVisible(aktiv)
        self._masse_anpassen()

    # --- Tastatur --------------------------------------------------------------------------------

    def _geklickt(self) -> None:
        self.gewaehlt.emit(self.sender().ansicht.schluessel)

    def _tabhalt_setzen(self, ziel: _MenueKnopf) -> None:
        for knopf in self._knoepfe.values():
            knopf.setFocusPolicy(Qt.TabFocus if knopf is ziel else Qt.NoFocus)
        self.zeile_zeigen.emit(ziel)

    def _rahmen_verschieben(self, von: _MenueKnopf, schritt: int) -> None:
        """Rahmen um `schritt` Zeilen weiter, gesperrte Zeilen übersprungen, am Rand bleibt er stehen."""
        frei = [k for k in self._knoepfe.values() if k.isEnabled()]
        ziel = frei[max(0, min(len(frei) - 1, frei.index(von) + schritt))]
        self._tabhalt_setzen(ziel)
        ziel.setFocus(Qt.TabFocusReason)

    # --- Maße ------------------------------------------------------------------------------------

    def kleinste_zeile(self) -> int:
        """Kleinste Zeilenhöhe, in der die Schrift samt Rahmen Platz hat - wächst mit der Schriftgröße."""
        fett = QFont(self.font())
        fett.setWeight(QFont.DemiBold)
        return QFontMetrics(fett).height() + _ZEILE_RAND

    def platz_setzen(self, hoehe: int) -> None:
        """Sichtbare Höhe. Die eigene Höhe taugt nicht als Maß: Der Rollbereich macht die Leiste nie niedriger als
        ihre gerade festen Zeilen, sie bliebe nach dem Verkleinern oder einem Schriftwechsel also zu hoch."""
        self._platz = hoehe
        self._masse_anpassen()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """Höhe mit den kleinsten Zeilen: Die gerade eingestellten (festen) Zeilenhöhen hielten die Leiste
        sonst auf ihrer Höhe fest, und sie rollte, obwohl kleinere Zeilen reichten."""
        return QSize(self.width(), self._feste_hoehe + self.kleinste_zeile() * len(self._zeilen())
                     - _ZEILE_RAND * len(self._gruppen))

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._masse_anpassen()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if self._fertig and event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._masse_anpassen()

    def _masse_anpassen(self) -> None:
        """Breite aus dem längsten Eintrag in Fett (beim Anwählen springt so nichts), Zeilenhöhe aus der
        Höhe der Leiste. Beides hängt nicht am Stylesheet."""
        fett = QFont(self.font())
        fett.setWeight(QFont.DemiBold)
        metrik = QFontMetrics(fett)
        laengster = max(metrik.horizontalAdvance("  " + k.ansicht.titel) for k in self._knoepfe.values())
        breite = max(_BREITE_MIN, laengster + _SYMBOL + 8 + 2 * 8 + 2 * 10 + 14)
        self.setFixedWidth(breite)
        text_breite = breite - 2 * 10 - _BILD - 10
        kopf = 0
        for label in (self.verein_label, self.termin_label):
            label.ensurePolished()
            kopf += label.heightForWidth(text_breite) if label.text() else 0
        self._feste_hoehe = 12 + max(kopf, _BILD) + 6 + 1 + 4 + 8
        zeilen = self._zeilen()
        verfuegbar = self.height() if self._platz is None else self._platz
        platz = (verfuegbar - self._feste_hoehe) // len(zeilen)
        hoehe = max(self.kleinste_zeile(), min(round(_ZEILE_NORMAL * schrift_faktor()), platz))
        for zeile in zeilen:
            # Wird es eng, geben zuerst die Überschriften ihren Rand her: Sie tragen keinen Rahmen.
            zeile.setFixedHeight(hoehe - _ZEILE_RAND if platz < hoehe and zeile in self._gruppen else hoehe)
        self.updateGeometry()

    def _zeilen(self) -> list[QWidget]:
        """Alles mit der gemeinsamen Zeilenhöhe: Knöpfe, Gruppenüberschriften und der Demo-Knopf."""
        demo = [] if self.demo_knopf.isHidden() else [self.demo_knopf]
        return [*self._knoepfe.values(), *self._gruppen, *demo]


class _Leistenbereich(QScrollArea):
    """Rollbereich der Seitenleiste, so breit wie sie (samt Rollbalken, falls nötig). Er verlangt dem Fenster
    keine Höhe ab: Auf 1366x768 bei 125 % (1093x614) ragte das Fenster sonst unten aus dem Bildschirm."""

    def __init__(self, leiste: Seitenleiste):
        super().__init__()
        self.setObjectName("leistenBereich")
        self.setFocusPolicy(Qt.NoFocus)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWidgetResizable(True)
        self.setWidget(leiste)
        leiste.installEventFilter(self)
        leiste.zeile_zeigen.connect(self._zeile_zeigen)
        self.verticalScrollBar().rangeChanged.connect(self._breite_anpassen)
        self._breite_anpassen()

    def resizeEvent(self, event) -> None:  # type: ignore[override]  # noqa: N802
        self.widget().platz_setzen(self.viewport().height())  # vor der Aufteilung durch Qt
        super().resizeEvent(event)

    def _breite_anpassen(self, *_bereich) -> None:
        balken = self.verticalScrollBar()
        self.setFixedWidth(self.widget().width() + (balken.sizeHint().width() if balken.maximum() > 0 else 0))

    def _zeile_zeigen(self, zeile: QWidget) -> None:
        self.ensureWidgetVisible(zeile, 0, 4)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Resize and obj is self.widget():
            self._breite_anpassen()
        return super().eventFilter(obj, event)


class _Seite(QWidget):
    """Eine Ansicht im Stapel: Titel, darunter der Inhalt in einem Rollbereich. So verlangt keine Ansicht
    dem Fenster eine Mindestgröße ab, und auf kleinen Bildschirmen wird gerollt statt abgeschnitten.
    Eine Ansicht mit dem Klassenattribut `eigener_titel = True` zeichnet ihre Überschrift selbst (meist mit
    desktop_bausteine.AnsichtsKopf im Attribut `kopf`, dann steht dort auch die Angabe von `zusatz_setzen`)."""

    def __init__(self, ansicht: Ansicht, inhalt: QWidget):
        super().__init__()
        self.setObjectName("ansichtSeite")
        self.inhalt = inhalt
        spalte = QVBoxLayout(self)
        spalte.setContentsMargins(14, 10, 14, 10)
        spalte.setSpacing(4)
        self._zusatz_text = ""
        self.zusatz = QLabel()
        self.zusatz.setObjectName("leise")
        self.zusatz.setTextFormat(Qt.PlainText)
        self.zusatz.setAlignment(Qt.AlignRight | Qt.AlignBottom)
        self.zusatz.hide()
        if not getattr(inhalt, "eigener_titel", False):
            titel = QLabel(ansicht.titel)
            titel.setObjectName("ansichtTitel")
            titel.setTextFormat(Qt.PlainText)
            kopf = QHBoxLayout()
            kopf.addWidget(titel)
            kopf.addStretch()
            kopf.addWidget(self.zusatz)
            spalte.addLayout(kopf)
        self.bereich = RollFlaeche()
        self.bereich.setObjectName("ansichtBereich")
        self.bereich.setFocusPolicy(Qt.NoFocus)  # sonst ein Tab-Halt ohne sichtbaren Rahmen
        self.bereich.setFrameShape(QFrame.NoFrame)
        spalte.addWidget(self.bereich, 1)

    def inhalt_einsetzen(self) -> None:
        """Erst aufrufen, wenn die Seite im Stapel steckt: Bei jedem Umhängen gestaltet Qt alles darunter neu, die
        fertige Ansicht soll deshalb nur einmal umziehen."""
        self.bereich.setWidget(self.inhalt)
        if self.inhalt.layout() is not None:  # bündig mit dem Titel, der Rand kommt von der Seite
            self.inhalt.layout().setContentsMargins(0, 0, 0, 0)

    def zusatz_setzen(self, text: str) -> None:
        self._zusatz_text = text
        if self.zusatz.parent() is not None:
            self.zusatz.setText(text)
            self.zusatz.setVisible(bool(text))
        elif hasattr(getattr(self.inhalt, "kopf", None), "unterzeile_setzen"):
            self.inhalt.kopf.unterzeile_setzen(text)

    def zusatz_text(self) -> str:
        return self._zusatz_text


class AnsichtenRahmen(QWidget):
    """Seitenleiste und Stapel der Ansichten. Schnittstelle:

    - `ansichten_setzen({schlüssel: widget oder fabrik})` setzt oder ersetzt Ansichten (alte werden gelöscht);
      eine Fabrik läuft erst beim ersten Zeigen oder Zugriff (`ist_gebaut`, `nach_aufbau_setzen`);
    - `oeffnen(schlüssel, rueckfrage=True) -> bool`, False = gesperrt, unbekannt oder abgebrochen;
    - `aktueller_schluessel()`, `aktuelle_ansicht()`, `ansicht(schlüssel)`, `schluessel_von(widget)`;
    - `sperren(schlüssel, grund)`, `freigeben(schlüssel)`, `ist_gesperrt(schlüssel)`;
    - `zusatz_setzen(schlüssel, text)`: kurze Angabe rechts neben dem Titel;
    - `rueckfrage_setzen(f)`: `f(von, nach) -> bool` vor jedem Wechsel, False bricht ihn ab;
    - Signal `gewechselt(von, nach)` nach dem Wechsel, `anderer_termin_gewuenscht()` für die Aktion."""

    gewechselt = Signal(str, str)
    anderer_termin_gewuenscht = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._seiten: dict[str, _Seite] = {}
        self._fabriken: dict[str, Callable[[], QWidget]] = {}  # Ansichten, die noch niemand gebraucht hat
        self._nach_aufbau: weakref.WeakMethod | None = None
        self._gesperrt: dict[str, str] = {}
        self._aktuell = ""
        self._rueckfrage: Callable[[], Callable[[str, str], bool] | None] | None = None
        self._fragt = False
        self.seitenleiste = Seitenleiste()
        self.seitenleiste.gewaehlt.connect(self._gewaehlt)
        self._stapel = QStackedWidget()
        reihe = QHBoxLayout(self)
        reihe.setContentsMargins(0, 0, 0, 0)
        reihe.setSpacing(0)
        reihe.addWidget(_Leistenbereich(self.seitenleiste))
        reihe.addWidget(self._stapel, 1)

    def ansichten_setzen(self, ansichten: dict[str, QWidget | Callable[[], QWidget]]) -> None:
        """Setzt die Ansichten ein; eine vorhandene mit demselben Schlüssel wird gelöscht. Statt der Ansicht darf
        eine Fabrik stehen: Sie läuft erst beim ersten Zeigen oder Zugriff (`ansicht`). Meldet keinen
        Wechsel - danach ruft der Aufrufer `oeffnen(…, rueckfrage=False)`."""
        for schluessel, ansicht in ansichten.items():
            self._fabriken.pop(schluessel, None)
            alt = self._seiten.pop(schluessel, None)
            if alt is not None:
                self._stapel.removeWidget(alt)
                alt.hide()
                alt.deleteLater()
            if isinstance(ansicht, QWidget):
                self._einsetzen(schluessel, ansicht)
            else:
                self._fabriken[schluessel] = ansicht
        if self._aktuell in ansichten or not self._aktuell:
            self._zeigen(START_ANSICHT if START_ANSICHT in self._seiten else next(iter(self._seiten)))
        else:
            self._stapel.setCurrentWidget(self._seiten[self._aktuell])

    def _einsetzen(self, schluessel: str, widget: QWidget) -> _Seite:
        seite = self._seiten[schluessel] = _Seite(_JE_SCHLUESSEL[schluessel], widget)
        self._stapel.addWidget(seite)
        seite.inhalt_einsetzen()
        return seite

    def _seite(self, schluessel: str) -> _Seite:
        """Die Seite der Ansicht; baut sie, falls bisher nur ihre Fabrik da ist. Scheitert das, bleibt die Fabrik."""
        if schluessel in self._fabriken:
            seite = self._einsetzen(schluessel, self._fabriken[schluessel]())
            del self._fabriken[schluessel]
            gebaut = self._nach_aufbau() if self._nach_aufbau is not None else None
            if gebaut is not None:
                gebaut(schluessel)
            return seite
        return self._seiten[schluessel]

    def nach_aufbau_setzen(self, melden: Callable[[str], None]) -> None:
        """`melden(schlüssel)` läuft, sobald eine Fabrik ihre Ansicht gebaut hat, noch vor dem Zeigen. Kein Signal:
        Es muss auch bei blockierten Signalen ankommen. Die gebundene Methode wird nur schwach gehalten."""
        self._nach_aufbau = weakref.WeakMethod(melden)

    def ist_gebaut(self, schluessel: str) -> bool:
        return schluessel in self._seiten

    def schluessel(self) -> list[str]:
        """Schlüssel aller Ansichten in der Reihenfolge der Seitenleiste, auch der noch nicht gebauten."""
        return [a.schluessel for a in (*ANSICHTEN, *ANSICHTEN_UNTEN)
                if a.schluessel in self._seiten or a.schluessel in self._fabriken]

    def ansicht(self, schluessel: str) -> QWidget:
        return self._seite(schluessel).inhalt

    def aktueller_schluessel(self) -> str:
        return self._aktuell

    def aktuelle_ansicht(self) -> QWidget | None:
        seite = self._seiten.get(self._aktuell)
        return seite.inhalt if seite is not None else None

    def schluessel_von(self, widget: QWidget) -> str | None:
        """Schlüssel der Ansicht mit diesem Inhalt - None, wenn sie (nicht mehr) dazugehört."""
        return next((s for s, seite in self._seiten.items() if seite.inhalt is widget), None)

    def sperren(self, schluessel: str, grund: str) -> None:
        """Sperrt einen Eintrag der Seitenleiste (auch ANDERER_TERMIN); `grund` steht im Hinweis."""
        self._gesperrt[schluessel] = grund
        self.seitenleiste.grund_setzen(schluessel, grund)

    def freigeben(self, schluessel: str) -> None:
        self._gesperrt.pop(schluessel, None)
        self.seitenleiste.grund_setzen(schluessel, "")

    def ist_gesperrt(self, schluessel: str) -> bool:
        return schluessel in self._gesperrt

    def zusatz_setzen(self, schluessel: str, text: str) -> None:
        """Kurze Angabe rechts neben dem Titel einer Ansicht, z. B. „16 Starts · 14 Hunde“ ("" = keine)."""
        self._seite(schluessel).zusatz_setzen(text)

    def zusatz(self, schluessel: str) -> str:
        return self._seite(schluessel).zusatz_text()

    def rueckfrage_setzen(self, frage: Callable[[str, str], bool] | None) -> None:
        """`frage(von, nach)` läuft vor jedem Wechsel. Eine gebundene Methode wird nur schwach gehalten,
        sonst hielten sich Fenster und Rahmen gegenseitig am Leben."""
        if frage is None:
            self._rueckfrage = None
        elif hasattr(frage, "__self__"):
            self._rueckfrage = weakref.WeakMethod(frage)
        else:
            self._rueckfrage = lambda: frage

    def oeffnen(self, schluessel: str, rueckfrage: bool = True) -> bool:
        """Zeigt die Ansicht. Erst die Rückfrage, dann der Wechsel: Bei „Abbrechen“ bleibt alles, auch die
        Markierung im Menü. `rueckfrage=False` für Demo und Terminwechsel."""
        if schluessel == self._aktuell:
            return True
        if schluessel not in self.schluessel() or schluessel in self._gesperrt or self._fragt:
            return False
        frage = self._rueckfrage() if rueckfrage and self._rueckfrage is not None else None
        if frage is not None:
            self._fragt = True
            try:
                if not frage(self._aktuell, schluessel):
                    return False
            finally:
                self._fragt = False
        vorher = self._aktuell
        self._zeigen(schluessel)
        self.gewechselt.emit(vorher, schluessel)
        return True

    def weiter(self, schritt: int) -> None:
        """Strg+Tab: nächste (1) bzw. vorige (-1) Ansicht, gesperrte übersprungen, am Ende von vorn. Eine Ansicht,
        deren Aufbau scheitert, wird ebenfalls übersprungen - gemeldet einmal, nach dem Wechsel."""
        if self._fragt:
            return
        frei = [s for s in self.schluessel() if s not in self._gesperrt]
        ab = frei.index(self._aktuell)
        fehler: Exception | None = None
        for nummer in range(1, len(frei)):
            ziel = frei[(ab + schritt * nummer) % len(frei)]
            try:
                self._seite(ziel)  # vor der Rückfrage: Sie gilt dann einer Ansicht, die sich zeigen lässt
            except Exception as exc:  # noqa: BLE001 - gleich gemeldet
                if fehler is None:
                    fehler = exc
                else:
                    fehler.add_note(f"Auch „{ziel}“ ließ sich nicht aufbauen: {type(exc).__name__}: {exc}")
                continue
            self.oeffnen(ziel)
            break
        if fehler is not None:
            sys.excepthook(type(fehler), fehler, fehler.__traceback__)

    def _zeigen(self, schluessel: str) -> None:
        seite = self._seite(schluessel)  # zuerst: Scheitert der Aufbau, bleibt die bisherige Ansicht
        self._aktuell = schluessel
        self._stapel.setCurrentWidget(seite)
        self.seitenleiste.markieren(schluessel)
        self.fokus_aus_menue_nehmen()

    def fokus_aus_menue_nehmen(self) -> None:
        """Der Rahmen soll nur erscheinen, wo jemand mit der Tastatur steht: Steht er im Menü auf einem anderen
        Eintrag als der aktuellen Ansicht (Mausklick, Kürzel) oder beim Öffnen des Fensters noch auf keinem,
        bekommt der Rahmen selbst (ohne sichtbare Markierung) den Fokus. Tab führt von hier ins Menü."""
        fokus = self.focusWidget()
        if fokus is None or (self.seitenleiste.isAncestorOf(fokus) and fokus is not self.seitenleiste.knopf(self._aktuell)):
            self.setFocus()

    def _gewaehlt(self, schluessel: str) -> None:
        if schluessel == ANDERER_TERMIN.schluessel:
            self.anderer_termin_gewuenscht.emit()
        else:
            self.oeffnen(schluessel)

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        # Kommt aus jeder Ansicht hier an, auch aus einer Punktezelle (desktop_ergebnis_zellen reicht
        # Strg+Tab durch) - wie früher bei der Reiterleiste.
        if event.key() in (Qt.Key_Tab, Qt.Key_Backtab) and event.modifiers() & Qt.ControlModifier:
            zurueck = event.key() == Qt.Key_Backtab or event.modifiers() & Qt.ShiftModifier
            self.weiter(-1 if zurueck else 1)
            event.accept()
            return
        super().keyPressEvent(event)
