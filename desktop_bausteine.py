"""
Gemeinsame Bausteine der Ansichten (Marco 23.12.2026, neue Oberfläche). Hier steht nur, was mindestens zwei Ansichten brauchen.

Überblick, Aufruf jeweils im Docstring:

- `AnsichtsKopf`   Titel, Unterzeile, rechts die Knöpfe mit genau einem Hauptknopf; `MehrKnopf` für Seltenes
- `Karte`          helle Fläche mit Titel; `Karte.zeile(...)` / `KartenZeile` für „Titel, Erklärung, Knopf“
- `SpaltenReihe`   Karten nebeneinander, bei wenig Breite untereinander
- `RollBereich`    rollt den Inhalt zwischen Kopf und Fußleiste, auch mit der Tastatur;
                   andere Rollflächen: `desktop_rollen.RollFlaeche`
- `Kachel`         Kennzahl als Knopf mit zwei Zeilen
- `HakenZeile`     Kästchen mit umbrechendem Text, Unterzeile und Hinweis-Schild
- `Fortschrittsbalken`, `Schild` (Zustände siehe SCHILD_ZUSTAENDE), `HinweisZeile`, `FilterChips`
- `FussLeiste`     unten: Anleitung, gewählte Zeile oder Meldung mit Rückgängig; rechts die `AktionsLeiste`
- `tabelle_einrichten`, `TabellenDelegate`, `zelle_ausstatten`   Tabellenstil mit zweizeiligen Zellen
- `als_hauptknopf`, `link_knopf`, `WechselKnopf`   Knöpfe; `UmbruchLabel` (aus desktop_seitenleiste) für Text
- `LaengenHinweis`   Hinweis unter einem Eingabefeld, das seine Höchstlänge erreicht hat
- `enter_loest_knopf_aus`   in Dialogen und im Hauptfenster: Enter löst den fokussierten Knopf aus, dunkel bleibt nur der Hauptknopf

Alle Farben kommen aus dem Stylesheet bzw. beim Malen aus `_farbe()`, ein Designwechsel braucht also keinen
Code in der Ansicht (Symbole färbt `symbole_auffrischen`). Texte sind immer reiner Text, nie HTML (S-1).

Ein Widget mit Zustand erst ins Layout setzen und dann füllen: `setVisible(True)` ohne Elternteil öffnet in Qt
ein eigenes Fenster.

Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

import weakref
from collections.abc import Callable, Iterable

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAccessible,
    QAccessibleAnnouncementEvent,
    QAction,
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from desktop_darstellung import _farbe, zeilen_kompakt, zeilen_melder
from desktop_gemeinsam import (
    UmbruchReihe,
    _klartext_tooltip,
    _zeilen_umbrechen,
    symbol,
    symbol_setzen,
    text_ohne_kuerzel,
)
from desktop_rollen import RollFlaeche
from desktop_seitenleiste import UmbruchLabel

_HAUPTKNOPF = "primaerButton"


def _eigenschaft_setzen(widget: QWidget, name: str, wert) -> None:
    """Dynamische Eigenschaft für das Stylesheet; ohne neues Polieren bliebe das alte Aussehen stehen."""
    if widget.property(name) == wert:
        return
    widget.setProperty(name, wert)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


# --- Knöpfe ----------------------------------------------------------------------------------


def als_hauptknopf(knopf: QPushButton, an: bool = True) -> QPushButton:
    """Macht den Knopf zum dunklen Hauptknopf (`an=False` nimmt es zurück). Je Ansicht höchstens einer."""
    name = _HAUPTKNOPF if an else ""
    if knopf.objectName() != name:
        knopf.setObjectName(name)
        knopf.style().unpolish(knopf)
        knopf.style().polish(knopf)
        knopf.updateGeometry()
    return knopf


class _EnterLoestKnopfAus(QObject):
    """Ein Knopf ohne `autoDefault` reicht Enter an sein Fenster weiter; hier kommt es an.

    Ausgelöst wird wie bei der Leertaste erst beim Loslassen, und nur, wenn die Taste auf demselben Knopf
    gedrückt wurde. Sonst bestätigte ein festgehaltenes Enter gleich die Rückfrage, die der Knopf öffnet, und
    das Loslassen nach dem Schließen eines Fensters löste den Knopf darunter aus. Drückt inzwischen die Leertaste
    oder die Maus den Knopf, gilt nur das."""

    def __init__(self, fenster: QWidget):
        super().__init__(fenster)
        self._fokus_vor_taste = None  # schwache Verweise, sonst blieben geschlossene Ansichten im Speicher
        self._gedrueckt = None

    def _vergessen(self) -> None:
        self._gedrueckt = None

    def eventFilter(self, fenster, event) -> bool:  # noqa: N802
        art = event.type()
        if art in (QEvent.WindowDeactivate, QEvent.Hide):
            self._vergessen()
        elif art in (QEvent.ShortcutOverride, QEvent.KeyPress, QEvent.KeyRelease) and (
                event.key() in (Qt.Key_Return, Qt.Key_Enter)):
            if not event.modifiers() & ~Qt.KeypadModifier:
                return self._enter(fenster, event)
            self._vergessen()  # z. B. mit Strg losgelassen
        return super().eventFilter(fenster, event)

    def _enter(self, fenster: QWidget, event) -> bool:
        knopf = fenster.focusWidget()
        if event.type() == QEvent.ShortcutOverride:  # kommt vor jedem Tastendruck
            self._fokus_vor_taste = None if knopf is None else weakref.ref(knopf)
            return False
        ist_knopf = knopf is not None and knopf.isEnabled() and (
            isinstance(knopf, QPushButton)
            # Klappkopf wie in der Checkliste; Symbolknöpfe in Feldern und Knöpfe mit Menü behandelt Qt selbst.
            or isinstance(knopf, QToolButton) and knopf.isCheckable() and knopf.menu() is None)
        if event.type() == QEvent.KeyPress:
            vorher, self._fokus_vor_taste = self._fokus_vor_taste, None
            if not ist_knopf or (vorher is not None and vorher() is not knopf):
                # Auch wenn das Enter aus einem Eingabefeld kommt, das den Fokus gerade auf den Knopf gesetzt hat.
                self._vergessen()
                return False
            if not event.isAutoRepeat() and not knopf.isDown():  # sonst löst ihn schon Leertaste oder Maus aus
                self._gedrueckt = weakref.ref(knopf)
                knopf.pressed.connect(self._vergessen, Qt.SingleShotConnection)
            return True
        if event.isAutoRepeat():
            return ist_knopf
        gedrueckt, self._gedrueckt = self._gedrueckt, None
        if not ist_knopf or gedrueckt is None or gedrueckt() is not knopf:
            return False
        knopf.click()
        return True


def enter_loest_knopf_aus(fenster: QWidget) -> None:
    """Enter löst den Knopf aus, auf dem der Tastaturfokus steht, überall sonst den Hauptknopf (Handbuch,
    „Bedienung ohne Maus“). In einem Dialog als letztes im Aufbau aufrufen, wenn alle Knöpfe da sind; im
    Hauptfenster gilt es auch für später eingesetzte Ansichten. Was Enter selbst verarbeitet (Punktezellen,
    Seitenleiste, Eingabefelder, Menüs), merkt davon nichts.

        enter_loest_knopf_aus(self)

    Qt kann das nur in Dialogen und nur, indem es den fokussierten Knopf vorübergehend zum Standardknopf macht
    (`autoDefault`). Dann sind zwei Knöpfe dunkel, und das Symbol des einen ist darauf nicht zu sehen.

    Den Hauptknopf eines Dialogs („OK“, „Speichern“) löst weiter Qt aus, und zwar schon beim Drücken; alle anderen
    Knöpfe lösen beim Loslassen aus. Klappköpfe (umschaltbare `QToolButton` ohne Menü) gehören dazu."""
    for knopf in fenster.findChildren(QPushButton):
        knopf.setAutoDefault(False)
    fenster.installEventFilter(_EnterLoestKnopfAus(fenster))


def link_knopf(text: str) -> QPushButton:
    """Unauffälliger Knopf für Nebenwege („Alle zeigen“, „Zeiten ändern“), sieht aus wie ein Link."""
    knopf = QPushButton(text_ohne_kuerzel(text))
    knopf.setObjectName("linkKnopf")
    return knopf


class WechselKnopf(QPushButton):
    """Knopf mit wechselnder Beschriftung, immer so breit wie die längste - daneben verrutscht nichts.

        knopf = WechselKnopf("Als bezahlt markieren", "Doch nicht bezahlt")
        knopf.setText("Doch nicht bezahlt")"""

    def __init__(self, *texte: str):
        super().__init__(text_ohne_kuerzel(texte[0]))
        self._texte = texte

    def sizeHint(self) -> QSize:  # noqa: N802
        groesse = super().sizeHint()
        # So misst auch Qt den Knopftext; andere Maße weichen durch Rundung um 1 px ab.
        def breite(text: str) -> int:
            return self.fontMetrics().size(Qt.TextShowMnemonic, text).width()

        laengster = max(breite(text_ohne_kuerzel(t)) for t in self._texte)
        return QSize(groesse.width() + max(0, laengster - breite(self.text())), groesse.height())

    minimumSizeHint = sizeHint  # noqa: N815


class MehrKnopf(QPushButton):
    """Knopf „Mehr“ mit einem Menü für seltene Funktionen. Ein Eintrag ist

    - ein vorhandener QPushButton: Das Menü zeigt seine aktuelle Beschriftung, sperrt mit ihm und klickt ihn an.
      Der Knopf selbst bleibt unsichtbar in der Ansicht (`MehrKnopf` übernimmt ihn als Kind). Bestehender Code
      und Tests, die ihn kennen, funktionieren weiter. Ein mit `hide()` ausgeblendeter Eintrag lässt sich
      nicht unterscheiden; was gerade nicht passt, mit `setEnabled(False)` sperren.
    - ein Paar (Text, Funktion),
    - `None` für eine Trennlinie.

        mehr = MehrKnopf([self.tauschen_btn, None, ("Liste kopieren", self._kopieren)])

    Nimmt eine Ansicht einen dieser Knöpfe danach in ihr eigenes Layout, darf sie ihn bei genug Platz einblenden: Dann
    fehlt er im Menü, sonst steht er dort. So ist er immer genau einmal zu erreichen (`AktionsLeiste`).

    Das Menü entsteht bei jedem Öffnen neu. `aktion("Text")` liefert den Eintrag für Tests und die Demo."""

    def __init__(self, eintraege: Iterable, text: str = "Mehr"):
        super().__init__(text_ohne_kuerzel(text))
        self.eintraege = list(eintraege)
        for eintrag in self.eintraege:
            if isinstance(eintrag, QPushButton):
                eintrag.setParent(self)
                eintrag.hide()
        menue = QMenu(self)
        menue.setToolTipsVisible(True)
        menue.aboutToShow.connect(self._fuellen)
        self.setMenu(menue)
        self.setProperty("mitMenue", "ja")  # Abstand zum Pfeil, siehe Stylesheet

    def knoepfe(self) -> list[QPushButton]:
        """Die Knöpfe hinter den Einträgen, die gerade im Menü stehen."""
        return [e for e in self.eintraege if isinstance(e, QPushButton) and e.isHidden()]

    def aktion(self, text: str) -> QAction:
        """Eintrag mit dieser Beschriftung, im aktuellen Zustand; KeyError, wenn es ihn nicht gibt."""
        self._fuellen()
        for aktion in self.menu().actions():
            if aktion.text().replace("&&", "&") == text:
                return aktion
        raise KeyError(text)

    def _fuellen(self) -> None:
        menue = self.menu()
        menue.clear()
        for eintrag in self.eintraege:
            if eintrag is None:
                menue.addSeparator()
            elif isinstance(eintrag, QPushButton):
                if not eintrag.isHidden():
                    continue  # steht gerade offen daneben
                aktion = menue.addAction(eintrag.text())
                aktion.setEnabled(eintrag.isEnabled())
                if eintrag.toolTip():
                    aktion.setToolTip(eintrag.toolTip())
                aktion.setCheckable(eintrag.isCheckable())  # Eintrag mit Haken
                aktion.setChecked(eintrag.isChecked())
                # click() wirkt auch bei einem unsichtbaren Knopf.
                aktion.triggered.connect(lambda _=False, k=eintrag: k.click())
            else:
                text, funktion = eintrag
                menue.addAction(text_ohne_kuerzel(text)).triggered.connect(lambda _=False, f=funktion: f())


# --- Kopf einer Ansicht ----------------------------------------------------------------------


class AnsichtsKopf(QWidget):
    """Überschrift einer Ansicht mit Unterzeile, rechts die Knöpfe. Reicht die Breite nicht, rutschen die Knöpfe
    unter den Titel und brechen dort um. Der Hauptknopf steht immer ganz rechts, „Mehr“ links neben ihm.

        class TeilnehmerTab(QWidget):
            eigener_titel = True          # sonst zeichnet der Rahmen den Titel noch einmal
            ...
            self.kopf = AnsichtsKopf("Teilnehmer", neben=(self.rueckgaengig_btn,),
                                     mehr=MehrKnopf([...]), haupt=self.hinzufuegen_btn)

    Heißt das Attribut `kopf`, schreibt `AnsichtenRahmen.zusatz_setzen` seine Angabe in die Unterzeile."""

    def __init__(self, titel: str, unterzeile: str = "", *, haupt: QPushButton | None = None,
                 neben: Iterable[QPushButton] = (), mehr: MehrKnopf | None = None):
        super().__init__()
        self.titel_label = QLabel(titel)
        self.titel_label.setObjectName("ansichtTitel")
        self.titel_label.setTextFormat(Qt.PlainText)
        self.unterzeile_label = UmbruchLabel(unterzeile, name="leise")
        texte = QVBoxLayout()
        texte.setSpacing(0)
        texte.addWidget(self.titel_label)
        texte.addWidget(self.unterzeile_label)
        if haupt is not None:
            als_hauptknopf(haupt)
        self.haupt = haupt
        self.mehr = mehr
        self.knopfreihe = UmbruchReihe(*neben, *(k for k in (mehr, haupt) if k is not None), abstand=8)
        self._reihe = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._reihe.setContentsMargins(0, 0, 0, 0)
        self._reihe.setSpacing(8)
        self._reihe.addLayout(texte, 1)
        self._reihe.addWidget(self.knopfreihe)
        self.unterzeile_setzen(unterzeile)

    def unterzeile_setzen(self, text: str) -> None:
        self.unterzeile_label.setText(text)
        self.unterzeile_label.setHidden(not text)
        self._richtung_waehlen()

    def _richtung_waehlen(self) -> None:
        knoepfe = self.knopfreihe.sizeHint().width()
        unterzeile = self.unterzeile_label
        # Die Unterzeile darf neben den Knöpfen umbrechen, aber nicht in lauter kurze Zeilen zerfallen.
        text = min(unterzeile.fontMetrics().horizontalAdvance(unterzeile.text()) + 4,
                   22 * unterzeile.fontMetrics().averageCharWidth() * 2)
        noetig = max(self.titel_label.sizeHint().width(), text) + self._reihe.spacing() + knoepfe
        richtung = QBoxLayout.TopToBottom if knoepfe and noetig > self.width() else QBoxLayout.LeftToRight
        if self._reihe.direction() != richtung:
            self._reihe.setDirection(richtung)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """Nur so breit wie der Titel oder der breiteste Knopf, sonst käme der Umbruch nie zum Zug."""
        breite = max(self.titel_label.sizeHint().width(), self.knopfreihe.minimumSizeHint().width())
        return QSize(breite, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._richtung_waehlen()

    def event(self, ereignis) -> bool:  # type: ignore[override]
        if ereignis.type() == QEvent.LayoutRequest:  # ein Knopf wurde breiter oder ausgeblendet
            self._richtung_waehlen()
        return super().event(ereignis)


# --- Karten und Kennzahlen -------------------------------------------------------------------


class KartenZeile(QWidget):
    """Eine Zeile in einer Karte: Trennlinie, fetter Titel, leise Erklärung, rechts Schild und Knöpfe. Aufruf
    meist über `Karte.zeile(...)`. `darunter` steht unter der Erklärung, z. B. ein Fortschrittsbalken."""

    def __init__(self, titel: str, erklaerung: str = "", *rechts: QWidget, darunter: QWidget | None = None):
        super().__init__()
        self.titel_label = UmbruchLabel(titel, name="zeilenTitel")
        self.erklaerung_label = UmbruchLabel(erklaerung, name="leise")
        texte = QVBoxLayout()
        texte.setSpacing(1)
        texte.addWidget(self.titel_label)
        texte.addWidget(self.erklaerung_label)
        if darunter is not None:
            texte.addSpacing(4)
            texte.addWidget(darunter)
        texte.insertStretch(0)  # ist die Zeile höher als nötig, bleiben die Texte beisammen
        texte.addStretch()
        zeile = QHBoxLayout()
        zeile.setSpacing(10)
        zeile.addLayout(texte, 1)
        for widget in rechts:
            zeile.addWidget(widget, 0, Qt.AlignVCenter)
        spalte = QVBoxLayout(self)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(8)
        spalte.addWidget(trennlinie())
        spalte.addLayout(zeile)
        # Erst jetzt, mit Elternteil: Sonst blitzt sie als eigenes Fenster auf und nimmt dem Hauptfenster den Fokus.
        self.erklaerung_label.setHidden(not erklaerung)

    def setzen(self, titel: str, erklaerung: str = "") -> None:
        self.titel_label.setText(titel)
        self.erklaerung_label.setText(erklaerung)
        self.erklaerung_label.setHidden(not erklaerung)


def trennlinie() -> QFrame:
    linie = QFrame()
    linie.setObjectName("trennlinie")
    linie.setFixedHeight(1)
    return linie


class Karte(QFrame):
    """Helle Fläche mit Titel. Eigene Widgets kommen in `inhalt` (QVBoxLayout).

        karte = Karte("Zurückholen")
        karte.zeile("Ganze Sicherung", "zum Beispiel auf einem neuen Rechner", self.zurueckholen_btn)
        karte.inhalt.addStretch(1)   # mit 1, sonst teilt sich der Platz mit den Zeilen

    `rechts` steht neben dem Titel, z. B. `link_knopf("Alle zeigen")` oder ein Schild. Nebeneinander liegende
    Karten sind gleich hoch, wenn sie ohne Ausrichtung ins Layout kommen; der `addStretch(1)` hält den Inhalt oben."""

    def __init__(self, titel: str = "", *rechts: QWidget):
        super().__init__()
        self.setObjectName("karte")
        self.inhalt = QVBoxLayout(self)
        self.inhalt.setContentsMargins(18, 14, 18, 14)
        self.inhalt.setSpacing(8)
        self.titel_label = UmbruchLabel(titel, name="kartenTitel")
        if titel or rechts:
            kopf = QHBoxLayout()
            kopf.setSpacing(8)
            kopf.addWidget(self.titel_label, 1)
            for widget in rechts:
                kopf.addWidget(widget, 0, Qt.AlignVCenter)
            self.inhalt.addLayout(kopf)

    def zeile(self, titel: str, erklaerung: str = "", *rechts: QWidget,
              darunter: QWidget | None = None) -> KartenZeile:
        zeile = KartenZeile(titel, erklaerung, *rechts, darunter=darunter)
        self.inhalt.addWidget(zeile)
        return zeile


class RollBereich(RollFlaeche):
    """Rollt den Inhalt einer Ansicht zwischen Kopf und Fußleiste, damit beide stehen bleiben.

        layout.addWidget(self.kopf)
        layout.addWidget(RollBereich(SpaltenReihe(karte_links, karte_rechts)), 1)
        layout.addWidget(self.fuss)

    Knöpfe, Felder und Tabellenzeilen darin rollen beim Bedienen mit der Tastatur selbst ins Bild
    (`RollFlaeche`). Gibt es nichts Bedienbares und reicht der Platz nicht, ist der Bereich ein eigener
    Tab-Halt mit Rahmen: Pfeile, Bild auf/ab, Pos1 und Ende rollen."""

    def __init__(self, *zeilen: QWidget):
        super().__init__()
        inhalt = QWidget()
        spalte = QVBoxLayout(inhalt)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.setSpacing(12)
        for zeile in zeilen:
            spalte.addWidget(zeile)
        spalte.addStretch(1)  # mit Anteil, sonst wachsen auch die Zeilen in den freien Platz
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.NoFocus)
        # Ohne Wunschhöhe: Sonst verlangt die Ansicht bei großer Schrift mehr als das Fenster und rollt doppelt.
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.setMinimumHeight(160)
        self.setAccessibleName("Inhalt der Ansicht")
        self.setAccessibleDescription("Rollt mit den Pfeiltasten, Bild auf und ab, Pos1 und Ende")
        # Liegt über dem Inhalt: Ein Rahmen des Bereichs selbst würde die Karten verschieben.
        self._rahmen = QFrame(self)
        self._rahmen.setObjectName("rollRahmen")
        self._rahmen.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._rahmen.hide()
        self.setWidget(inhalt)
        self.verticalScrollBar().rangeChanged.connect(self._tab_halt_setzen)

    def _tab_halt_setzen(self) -> None:
        inhalt = self.widget()
        bedienbar = any(w.focusPolicy() & Qt.TabFocus and w.isEnabled() and w.isVisibleTo(inhalt)
                        for w in inhalt.findChildren(QWidget))
        rollt = self.verticalScrollBar().maximum() > 0
        self.setFocusPolicy(Qt.TabFocus if rollt and not bedienbar else Qt.NoFocus)

    def event(self, ereignis) -> bool:  # type: ignore[override]
        if ereignis.type() in (QEvent.LayoutRequest, QEvent.Show):  # im Inhalt kam oder ging etwas
            self._tab_halt_setzen()
        return super().event(ereignis)

    def keyPressEvent(self, event) -> None:  # type: ignore[override]  # noqa: N802
        leiste = self.verticalScrollBar()
        ziel = {Qt.Key_Home: leiste.minimum(), Qt.Key_End: leiste.maximum()}.get(event.key())
        if ziel is None:
            super().keyPressEvent(event)
        else:
            leiste.setValue(ziel)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._rahmen.setGeometry(self.viewport().geometry())  # neben dem Rollbalken, der ihn sonst verdeckt

    def focusInEvent(self, event) -> None:  # type: ignore[override]
        super().focusInEvent(event)
        self._rahmen.raise_()
        self._rahmen.show()

    def focusOutEvent(self, event) -> None:  # type: ignore[override]
        super().focusOutEvent(event)
        self._rahmen.hide()


class SpaltenReihe(QWidget):
    """Karten nebeneinander und gleich hoch, bei wenig Breite untereinander.

        SpaltenReihe(karte_links, karte_rechts)
        SpaltenReihe(breite_karte, schmale_karte, anteile=(3, 2), zeichen=40)   # je Spalte mindestens 40 Zeichen"""

    def __init__(self, *spalten: QWidget, anteile: Iterable[int] = (), zeichen: int = 45, abstand: int = 12):
        super().__init__()
        self._spalten = spalten
        self._zeichen = zeichen
        self._reihe = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._reihe.setContentsMargins(0, 0, 0, 0)
        self._reihe.setSpacing(abstand)
        for spalte, anteil in zip(spalten, tuple(anteile) or (1,) * len(spalten), strict=True):
            self._reihe.addWidget(spalte, anteil)

    def nebeneinander(self) -> bool:
        return self._reihe.direction() == QBoxLayout.LeftToRight

    def _breite_nebeneinander(self) -> int:
        mindestens = self._zeichen * self.fontMetrics().averageCharWidth()
        return (sum(max(mindestens, s.minimumSizeHint().width()) for s in self._spalten)
                + (len(self._spalten) - 1) * self._reihe.spacing())

    def _richtung_waehlen(self) -> None:
        passt = self.width() >= self._breite_nebeneinander()
        richtung = QBoxLayout.LeftToRight if passt else QBoxLayout.TopToBottom
        if self._reihe.direction() != richtung:
            self._reihe.setDirection(richtung)

    def sizeHint(self) -> QSize:  # noqa: N802
        """Wunschbreite nebeneinander, auch solange die Spalten untereinander stehen."""
        groesse = super().sizeHint()
        return QSize(max(groesse.width(), self._breite_nebeneinander()), groesse.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        """Nur so breit wie die breiteste Spalte, sonst käme das Untereinander nie zum Zug."""
        return QSize(max(s.minimumSizeHint().width() for s in self._spalten), super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._richtung_waehlen()

    def event(self, ereignis) -> bool:  # type: ignore[override]
        if ereignis.type() == QEvent.LayoutRequest:  # andere Schrift oder ein breiterer Inhalt
            self._richtung_waehlen()
        return super().event(ereignis)


class Kachel(QPushButton):
    """Kennzahl als Knopf mit zwei Zeilen: groß der Wert, darunter die Bedeutung.

        kachel = Kachel()
        kachel.setzen("3", "ohne Startnummer", "offen")     # gelber Rand links: hier fehlt etwas
        kachel.setzen("", "alle haben bezahlt", "fertig")   # Haken statt Zahl
        kachel.clicked.connect(...)

    `Kachel(klickbar=False)` ist nur Anzeige („Richter & Behältnisse“): kein Tab-Halt, keine Reaktion auf die Maus."""

    def __init__(self, wert: str = "", text: str = "", zustand: str = "", klickbar: bool = True):
        super().__init__()
        self.setObjectName("kachel")
        self.wert_label = QLabel()
        self.wert_label.setObjectName("kachelWert")
        self.wert_label.setTextFormat(Qt.PlainText)
        self.haken_label = QLabel()
        self.haken_label.setTextFormat(Qt.PlainText)
        symbol_setzen(self.haken_label, "check", "ok", 28)
        self.text_label = UmbruchLabel(name="leise")
        spalte = QVBoxLayout(self)
        spalte.setContentsMargins(18, 10, 14, 10)
        spalte.setSpacing(0)
        for label in (self.wert_label, self.haken_label, self.text_label):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            spalte.addWidget(label)
        spalte.addStretch()
        regel = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)  # in einer Reihe alle gleich hoch
        regel.setHeightForWidth(True)
        self.setSizePolicy(regel)
        if klickbar:
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.setFocusPolicy(Qt.NoFocus)
            self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setzen(wert, text, zustand)

    def setzen(self, wert: str, text: str, zustand: str = "") -> None:
        """`zustand`: "" (nur Zahl), "offen" (gelber Rand) oder "fertig" (Haken statt Zahl)."""
        fertig = zustand == "fertig"
        self.wert_label.setText(str(wert))
        self.wert_label.setHidden(fertig)
        self.haken_label.setHidden(not fertig)
        self.haken_label.setFixedHeight(self.wert_label.sizeHint().height())
        self.text_label.setText(text)
        self.setAccessibleName(text if fertig else f"{wert} {text}".strip())
        _eigenschaft_setzen(self, "zustand", zustand)

    # QPushButton fragt sein eigenes Layout nicht nach der Größe.
    def sizeHint(self) -> QSize:  # noqa: N802
        return self.layout().sizeHint()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.layout().minimumSize()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, breite: int) -> int:  # noqa: N802
        return self.layout().totalHeightForWidth(breite)


class Fortschrittsbalken(QProgressBar):
    """Schmaler Balken ohne Zahl; der Vorlesename nennt den Stand.

        balken.setzen(3, 13, "bewertet")   # vorgelesen: „3 von 13 bewertet“"""

    def __init__(self, wert: int = 0, von: int = 0, was: str = "erledigt"):
        super().__init__()
        self.setObjectName("fortschritt")
        self.setTextVisible(False)
        self.setFixedHeight(8)
        self.setzen(wert, von, was)

    def setzen(self, wert: int, von: int, was: str = "erledigt") -> None:
        self.setRange(0, max(von, 1))  # 0 bis 0 hieße in Qt „Dauer unbekannt“ und würde laufen
        self.setValue(max(0, min(wert, von)))
        self.setAccessibleName(f"{wert} von {von} {was}")


# --- Schild ----------------------------------------------------------------------------------

#: Zustand -> (Fläche, Schrift, Symbol). „ok“ ist die leise Form für den Normalfall in Tabellen: Haken und
#: Text ohne Fläche („bezahlt“, „gespeichert“).
SCHILD_ZUSTAENDE: dict[str, tuple[str, str, str]] = {
    "normal": ("HINTERGRUND", "TEXT_GEDAEMPFT", ""),
    "fehlt": ("BAND_HELL", "BAND_TEXT", "alert-triangle"),
    "fehler": ("ROT_HELL", "ROT_TEXT", "alert-triangle"),
    "fertig": ("GUT_HELL", "GUT_TEXT", "check"),
    "ok": ("", "GUT_TEXT", "check"),
}
_SCHILD_SYMBOL = 14


def schild_groesse(text: str, zustand: str, schrift: QFont) -> QSize:
    metrik = QFontMetrics(schrift)
    flaeche, _farbname, zeichen = SCHILD_ZUSTAENDE[zustand]
    breite = metrik.horizontalAdvance(text) + (20 if flaeche else 2) + (_SCHILD_SYMBOL + 5 if zeichen else 0)
    return QSize(breite, metrik.height() + 4)


def schild_malen(maler: QPainter, platz: QRect, text: str, zustand: str, schrift: QFont) -> None:
    """Malt das Schild linksbündig und senkrecht mittig in `platz`; zu langer Text endet mit „…“."""
    flaeche, farbname, zeichen = SCHILD_ZUSTAENDE[zustand]
    groesse = schild_groesse(text, zustand, schrift)
    hoehe = min(groesse.height(), platz.height())
    r = QRect(platz.left(), platz.top() + (platz.height() - hoehe) // 2, min(groesse.width(), platz.width()), hoehe)
    farbe = _farbe(farbname)
    maler.save()
    maler.setRenderHint(QPainter.Antialiasing)
    if flaeche:
        maler.setPen(QPen(_farbe("SCHILD_RAND"), 1))
        maler.setBrush(_farbe(flaeche))
        maler.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), r.height() / 2, r.height() / 2)
        r = r.adjusted(10, 0, -9, 0)
    if zeichen:
        symbol(zeichen, farbname, _SCHILD_SYMBOL).paint(
            maler, QRect(r.left(), r.center().y() - _SCHILD_SYMBOL // 2 + 1, _SCHILD_SYMBOL, _SCHILD_SYMBOL))
        r.setLeft(r.left() + _SCHILD_SYMBOL + 5)
    maler.setFont(schrift)
    maler.setPen(farbe)
    maler.drawText(r, int(Qt.AlignLeft | Qt.AlignVCenter),
                   QFontMetrics(schrift).elidedText(text, Qt.ElideRight, r.width() + 1))
    maler.restore()


class Schild(QLabel):
    """Kleines Schild mit einem Zustand aus SCHILD_ZUSTAENDE. Dasselbe Aussehen in Tabellen: `zelle_ausstatten`.

        Schild("offen"), Schild("Chip-Nr. fehlt", "fehlt"), Schild("vollständig", "fertig")"""

    def __init__(self, text: str = "", zustand: str = "normal"):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.zustand = zustand
        self.setzen(text, zustand)

    def setzen(self, text: str, zustand: str = "normal") -> None:
        SCHILD_ZUSTAENDE[zustand]  # Tippfehler gleich hier melden, nicht erst beim Malen
        self.zustand = zustand
        self.setText(text)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return schild_groesse(self.text(), self.zustand, self.font())

    minimumSizeHint = sizeHint  # noqa: N815

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        if self.text():
            maler = QPainter(self)
            schild_malen(maler, self.rect(), self.text(), self.zustand, self.font())


class HakenZeile(QWidget):
    """Kästchen zum Abhaken mit Text, der umbricht (QCheckBox allein kann das nicht); ein Klick auf den Text hakt
    mit ab. Erledigtes ist leise. Für Karten, siehe Checkliste und Überblick.

        zeile = HakenZeile("Zeitplan erstellt", "8 Tage vorher", knopf)   # Unterzeile und Knöpfe rechts freiwillig
        zeile.haken.toggled.connect(...)
        zeile.hinweis_setzen("heute erstellt, bitte abhaken")   # grünes Schild, nur solange nicht abgehakt
        zeile.rechts_anfuegen(knopf)                            # Knopf erst bei Bedarf

    Schild und Unterzeile entstehen erst, wenn sie gebraucht werden: Jedes Widget kostet beim Designwechsel."""

    def __init__(self, text: str, unterzeile: str = "", *rechts: QWidget):
        super().__init__()
        self.haken = QCheckBox()
        self.haken.setAccessibleName(text)
        self.text_label = UmbruchLabel(text)
        self._schild: Schild | None = None
        self._texte = texte = QVBoxLayout()
        texte.setSpacing(2)
        texte.addWidget(self.text_label)
        if unterzeile:
            texte.addWidget(UmbruchLabel(unterzeile, name="leise"))
        links = QHBoxLayout()
        links.setSpacing(8)
        links.addWidget(self.haken, 0, Qt.AlignTop)
        links.addLayout(texte, 1)
        mitte = QVBoxLayout()  # ist ein Knopf höher als der Text, bleiben Kästchen und Text auf einer Höhe
        mitte.addStretch()
        mitte.addLayout(links)
        mitte.addStretch()
        zeile = QHBoxLayout(self)
        zeile.setContentsMargins(0, 0, 0, 0)
        zeile.setSpacing(8)
        zeile.addLayout(mitte, 1)
        for widget in rechts:
            self.rechts_anfuegen(widget)
        self._hinweis = ""
        self._unterzeile = unterzeile
        self.haken.toggled.connect(self.stand_zeigen)
        self.stand_zeigen()

    @property
    def schild(self) -> Schild:
        if self._schild is None:
            self._schild = Schild("", "fertig")
            self._schild.hide()
            self._texte.insertWidget(1, self._schild)
        return self._schild

    def rechts_anfuegen(self, widget: QWidget) -> None:
        self.layout().addWidget(widget, 0, Qt.AlignVCenter)

    def hinweis_setzen(self, text: str) -> None:
        self._hinweis = text
        self.stand_zeigen()

    def stand_zeigen(self, *_an) -> None:
        erledigt = self.haken.isChecked()
        if self._hinweis or self._schild is not None:
            self.schild.setzen(self._hinweis, "fertig")
            self.schild.setHidden(erledigt or not self._hinweis)
        self.haken.setAccessibleDescription(
            " · ".join(t for t in ("" if erledigt else self._hinweis, self._unterzeile) if t))
        name = "leise" if erledigt else ""
        if self.text_label.objectName() != name:
            self.text_label.setObjectName(name)
            self.text_label.style().unpolish(self.text_label)
            self.text_label.style().polish(self.text_label)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        event.setAccepted(event.button() == Qt.LeftButton)  # sonst käme das Loslassen nicht hier an

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.LeftButton and self.text_label.geometry().contains(event.position().toPoint()):
            self.haken.click()


# --- Hinweis und Filter ----------------------------------------------------------------------


class HinweisZeile(QFrame):
    """Hinweis über dem Inhalt einer Ansicht: Symbol, Text, rechts höchstens ein Knopf (oder eine AktionsLeiste). Ohne Text unsichtbar.

        self.hinweis = HinweisZeile("fehlt", knopf=self.nummern_btn)   # gelb; "ruhig" = neutrale Auskunft
        layout.addWidget(self.hinweis)
        self.hinweis.setzen("3 Teilnehmer haben noch keine Startnummer.")   # "" blendet ihn aus"""

    def __init__(self, art: str = "fehlt", knopf: QWidget | None = None):
        super().__init__()
        if art not in ("fehlt", "ruhig"):
            raise ValueError(art)
        self.setObjectName("hinweisZeile")
        self.setProperty("art", art)
        zeichen = QLabel()
        if art == "fehlt":
            symbol_setzen(zeichen, "alert-triangle", "BAND_TEXT", 18)
        else:
            symbol_setzen(zeichen, "info-circle", "TEXT_GEDAEMPFT", 18)
        self.text_label = UmbruchLabel()
        self.knopf = knopf
        zeile = QHBoxLayout(self)
        zeile.setContentsMargins(12, 7, 10, 7)
        zeile.setSpacing(10)
        zeile.addWidget(zeichen, 0, Qt.AlignVCenter)
        zeile.addWidget(self.text_label, 1, Qt.AlignVCenter)
        if knopf is not None:
            zeile.addWidget(knopf, 0, Qt.AlignVCenter)
        self.hide()

    def setzen(self, text: str) -> None:
        self.text_label.setText(text)
        self.setVisible(bool(text))

    def text(self) -> str:
        return self.text_label.text()


class FilterChips(UmbruchReihe):
    """Kleine Umschalter für einen Filter, immer genau einer an. Für die Tabulatortaste ein Halt, die Pfeiltasten
    schalten um.

        self.chips = FilterChips()
        self.chips.setzen([("alle", "Alle 16"), ("offen", "Nur offene 5")])   # beliebig oft, die Wahl bleibt
        self.chips.gewaehlt.connect(self._filter_anwenden)                    # Schlüssel als str

    Fällt der gewählte Eintrag weg, gilt wieder der erste (ohne Signal; `wahl()` nach `setzen` lesen)."""

    gewaehlt = Signal(str)

    def __init__(self):
        super().__init__(abstand=6)
        self._gruppe = QButtonGroup(self)
        self._gruppe.setExclusive(True)
        self._gruppe.buttonToggled.connect(self._umgeschaltet)
        self._chips: dict[str, QPushButton] = {}
        self._still = False

    def setzen(self, eintraege: Iterable[tuple[str, str]]) -> None:
        eintraege = list(eintraege)
        for schluessel, text in eintraege:
            chip = self._chips.get(schluessel)
            if chip is None:
                chip = QPushButton()
                chip.setObjectName("chip")
                chip.setCheckable(True)
                self._chips[schluessel] = chip
                self._gruppe.addButton(chip)
                self.hinzufuegen(chip)
            chip.setText(text_ohne_kuerzel(text))
        da = [s for s, _text in eintraege]
        if da and self.wahl() not in da:
            self.waehlen(da[0])
        for schluessel, chip in self._chips.items():
            chip.setVisible(schluessel in da)

    def chip(self, schluessel: str) -> QPushButton:
        return self._chips[schluessel]

    def wahl(self) -> str:
        return next((s for s, chip in self._chips.items() if chip.isChecked()), "")

    def waehlen(self, schluessel: str) -> None:
        """Wählt ohne Signal, z. B. beim Sprung aus einer anderen Ansicht."""
        self._still = True
        try:
            self._chips[schluessel].setChecked(True)
        finally:
            self._still = False

    def _umgeschaltet(self, _chip, an: bool) -> None:
        if an and not self._still:
            self.gewaehlt.emit(self.wahl())


# --- Fußleiste -------------------------------------------------------------------------------


class _ZweiZeilenLabel(QLabel):
    """Text in höchstens zwei Zeilen; mehr steht im Hinweis unter dem Mauszeiger. `text()` liefert immer den
    ganzen Text, ein Bildschirmleser ebenso."""

    ZEILEN = 2
    geaendert = Signal(str)

    def __init__(self, farbe: str):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self.farbe = farbe
        self.fett = False
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self._hinweis_anpassen()
        self.geaendert.emit(text)

    def _schrift(self) -> QFont:
        schrift = QFont(self.font())
        if self.fett:
            schrift.setWeight(QFont.DemiBold)
        return schrift

    def gekuerzt(self) -> bool:
        return _zeilen_umbrechen(self.text(), self._schrift(), self.width(), self.ZEILEN)[1]

    def _hinweis_anpassen(self) -> None:
        self.setToolTip(_klartext_tooltip(self.text()) if self.gekuerzt() else "")

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._hinweis_anpassen()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(1, self.fontMetrics().height())

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        schrift = self._schrift()
        zeilen, _gekuerzt = _zeilen_umbrechen(self.text(), schrift, self.width(), self.ZEILEN)
        hoehe = QFontMetrics(schrift).height()
        oben = (self.height() - hoehe * len(zeilen)) // 2
        maler = QPainter(self)
        maler.setFont(schrift)
        maler.setPen(_farbe(self.farbe))
        for nummer, zeile in enumerate(zeilen):
            maler.drawText(QRect(0, oben + nummer * hoehe, self.width(), hoehe),
                           int(Qt.AlignLeft | Qt.AlignVCenter), zeile)


class AktionsLeiste(UmbruchReihe):
    """Knöpfe zur ausgewählten Zeile, gehört in eine FussLeiste. Ohne Auswahl sind sie nicht zu sehen.

        self.aktionen = AktionsLeiste(self.bearbeiten_btn, self.bezahlt_btn, MehrKnopf([...]))

    Reihenfolge und Zahl der Knöpfe bleiben gleich: Was zur Zeile nicht passt, sperren statt ausblenden, und
    wechselnde Beschriftungen als `WechselKnopf`. So steht nach einem Klick kein anderer Knopf unter der Maus.

    `bei_platz` (UX-Test 24.12.2026): Knöpfe aus der Reihe und zugleich Einträge von `mehr`, der wichtigste zuerst.
    Reicht der Platz, stehen sie offen da, sonst im Menü. Die FussLeiste entscheidet das nur nach Breite und Schrift,
    nicht nach Auswahl oder Beschriftung - sonst sprängen die Knöpfe beim Klicken durch die Liste."""

    def __init__(self, *knoepfe: QPushButton, bei_platz: Iterable[QPushButton] = (), mehr: MehrKnopf | None = None):
        super().__init__(*knoepfe, abstand=8)
        self._bei_platz = list(bei_platz)
        self._mehr = mehr

    def platz_nutzen(self, breite: int) -> bool:
        """Zeigt so viele der `bei_platz`-Knöpfe, wie mit den übrigen in `breite` nebeneinander passen. Liefert, ob
        sich etwas geändert hat."""
        immer = [w for w in self._eintraege if w not in self._bei_platz and not w.isHidden()]
        belegt = sum(w.sizeHint().width() for w in immer) + self._abstand * (len(immer) - 1)
        geaendert = False
        for knopf in self._bei_platz:
            knopf.ensurePolished()  # noch nie gezeigt, hätte er die Maße ohne Stylesheet
            belegt += knopf.sizeHint().width() + self._abstand
            zeigen = belegt <= breite  # passt einer nicht, passt auch keiner danach
            if knopf.isHidden() == zeigen:
                if not zeigen and self.window().focusWidget() is knopf:
                    self._mehr.setFocus()  # dort steht er jetzt
                knopf.setVisible(zeigen)
                geaendert = True
        return geaendert


class FussLeiste(QFrame):
    """Leiste unten in einer Ansicht. Links steht genau eines davon: die Anleitung, die gewählte Zeile oder die
    letzte Meldung; rechts die AktionsLeiste. Ihre Höhe hängt nur an Breite und Schrift, nie am Inhalt.

        self.fuss = FussLeiste("Zeile anklicken, um jemanden zu bearbeiten.", self.aktionen)
        self.fuss.auswahl_setzen("Nr. 7 · Mia Muster mit Bello")      # "" = nichts gewählt
        self.fuss.melden("Nr. 7: als bezahlt markiert.", rueckgaengig=True)
        self.fuss.rueckgaengig.connect(self._rueckgaengig)            # derselbe Slot wie der Knopf im Kopf

    `status_label` ersetzt das frühere Label unter der Tabelle: `setText()` zeigt eine Meldung, `""` nimmt sie weg;
    es lässt sich unverändert an `_datei_exportieren` und Verwandte übergeben.

    Eine Meldung bleibt, bis eine andere Zeile gewählt oder etwas Neues gemeldet wird. Erst die Tabelle neu laden,
    dann melden. Fällt die Zeile beim Neuladen weg oder sind alle Knöpfe gesperrt, geht die Tastatur von dort in
    die Tabelle der Ansicht. Ob es etwas zurückzunehmen gibt, weiß weiter der RueckgaengigSpeicher der Ansicht."""

    rueckgaengig = Signal()

    def __init__(self, anleitung: str = "", aktionen: AktionsLeiste | None = None):
        super().__init__()
        self.setObjectName("fussLeiste")
        self._anleitung = anleitung
        self._auswahl: object = None  # zuletzt gewählte Zeile, beim Neuladen der Tabelle noch die alte
        self._gewaehlt = False
        self._warten = QTimer(self, singleShot=True, interval=0)
        self._warten.timeout.connect(self._beruhigt)
        self._knoepfe = aktionen.findChildren(QAbstractButton) if aktionen is not None else []
        self._fokus_knopf: QWidget | None = None
        self._fokus_ersatz: QWidget | None = None
        for knopf in self._knoepfe:
            knopf.installEventFilter(self)
        self._mit_rueckgaengig = False
        self.aktionen = aktionen

        self.text_label = _ZweiZeilenLabel("TEXT_GEDAEMPFT")
        self.status_label = _ZweiZeilenLabel("MELDUNG_TEXT")
        self.status_label.geaendert.connect(self._meldung_geaendert)
        self.rueckgaengig_knopf = QPushButton("Rückgängig")
        self.rueckgaengig_knopf.setObjectName("meldungKnopf")
        self.rueckgaengig_knopf.setToolTip("Macht die letzte Änderung rückgängig (Strg+Z)")
        self.rueckgaengig_knopf.clicked.connect(self.rueckgaengig)
        meldung = QFrame()
        meldung.setObjectName("meldung")
        zeile = QHBoxLayout(meldung)
        zeile.setContentsMargins(12, 0, 6, 0)
        zeile.setSpacing(8)
        zeile.addWidget(self.status_label, 1)
        zeile.addWidget(self.rueckgaengig_knopf, 0, Qt.AlignVCenter)
        self._stapel = QStackedWidget()
        self._stapel.addWidget(self.text_label)
        self._stapel.addWidget(meldung)
        self._stapel.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._reihe = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._reihe.setContentsMargins(12, 6, 12, 6)
        self._reihe.setSpacing(8)
        self._reihe.addWidget(self._stapel, 1)
        if aktionen is not None:
            self._reihe.addWidget(aktionen, 0, Qt.AlignVCenter)
            aktionen.hide()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._text_zeigen()
        self._hoehe_anpassen()

    # --- Schnittstelle ---------------------------------------------------------------------------

    def anleitung_setzen(self, text: str) -> None:
        self._anleitung = text
        self._text_zeigen()

    def auswahl_setzen(self, text: str, schluessel: object = None) -> None:
        """Nennt die gewählte Zeile und zeigt ihre Knöpfe; "" = nichts gewählt. Wird eine andere Zeile gewählt,
        verschwindet die letzte Meldung. Ist die Auswahl nur beim Neuladen der Tabelle kurz leer, bleiben die
        Meldung und die Tastatur auf ihrem Knopf.

        `schluessel` (z. B. die id) sagt, welche Zeile es ist, wenn zwei gleich lauten können; sonst gilt der Text."""
        self._gewaehlt = bool(text)
        if text:
            if schluessel is None:
                schluessel = text
            if schluessel != self._auswahl:
                self.meldung_weg()
                self._auswahl = schluessel
            if self.aktionen is not None:
                self.aktionen.show()
        else:
            self._warten.start()  # erst nach dem Neuladen entscheiden
        self._text_zeigen(text)

    def melden(self, text: str, rueckgaengig: bool = False) -> None:
        """Zeigt eine Meldung, auf Wunsch mit „Rückgängig“ daneben, und lässt sie vorlesen."""
        self._mit_rueckgaengig = rueckgaengig
        try:
            self.status_label.setText(text)
        finally:
            self._mit_rueckgaengig = False

    def meldung_weg(self) -> None:
        self.status_label.setText("")

    def meldung(self) -> str:
        return self.status_label.text()

    # --- Intern ----------------------------------------------------------------------------------

    def eventFilter(self, knopf, event) -> bool:  # type: ignore[override]  # noqa: N802
        """Merkt sich den Knopf, auf dem die Tastatur stand, als er gesperrt oder ausgeblendet wurde: Qt gibt sie
        dann an das nächste Feld im Fenster weiter."""
        art = event.type()
        if art == QEvent.FocusIn and (self._fokus_knopf is None or not self._warten.isActive()):
            self._fokus_knopf = knopf
        elif art == QEvent.FocusOut and knopf is self._fokus_knopf and knopf.isEnabled() and knopf.isVisible():
            if event.reason() not in (Qt.ActiveWindowFocusReason, Qt.PopupFocusReason):
                self._fokus_knopf = None  # von sich aus weitergegangen
        elif art == QEvent.EnabledChange and self._fokus_knopf is not None and not knopf.isEnabled():
            self._fokus_ersatz = self.window().focusWidget()
            self._warten.start()
        return super().eventFilter(knopf, event)

    def _beruhigt(self) -> None:
        """Nach dem Neuladen: Knöpfe weg, wenn nichts mehr gewählt ist; die Tastatur zurück an ihren Platz."""
        fokus = self.window().focusWidget()
        if not self._gewaehlt:
            self._auswahl = None
            if self.aktionen is not None:
                self.aktionen.hide()
        knopf, self._fokus_knopf = self._fokus_knopf, None
        ersatz, self._fokus_ersatz = self._fokus_ersatz, None
        if knopf is None or not self.isVisible():
            return
        if fokus is not None and fokus is not ersatz and fokus not in self._knoepfe:
            return  # die Ansicht hat sie selbst gesetzt
        frei = [k for k in (knopf, *self._knoepfe) if k.isEnabled() and k.isVisible()]
        ziel = frei[0] if frei else self._tabelle_der_ansicht()
        if ziel is not None:
            ziel.setFocus()
            self._fokus_knopf = ziel if ziel in self._knoepfe else None  # hatte er sie noch, kommt kein FocusIn

    def _tabelle_der_ansicht(self) -> QAbstractItemView | None:
        ansicht = self.parentWidget()
        return next((t for t in ansicht.findChildren(QAbstractItemView)
                     if t.isVisible() and t.isEnabled() and t.focusPolicy() & Qt.TabFocus), None) if ansicht else None

    def _text_zeigen(self, auswahl: str = "") -> None:
        self.text_label.fett = bool(auswahl)
        self.text_label.farbe = "TEXT" if auswahl else "TEXT_GEDAEMPFT"
        self.text_label.setText(auswahl or self._anleitung)

    def _meldung_geaendert(self, text: str) -> None:
        self.rueckgaengig_knopf.setHidden(not self._mit_rueckgaengig)
        self._stapel.setCurrentIndex(1 if text else 0)
        if text and QAccessible.isActive():
            QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(self, text))

    def _hoehe_anpassen(self) -> None:
        metrik = self.fontMetrics()
        texthoehe = max(2 * metrik.height() + 6, self.rueckgaengig_knopf.sizeHint().height() + 4)
        rand = self._reihe.contentsMargins()
        breite = self.width() - rand.left() - rand.right()
        hoehe, richtung = texthoehe, QBoxLayout.LeftToRight
        andere_knoepfe = False
        if self.aktionen is not None:
            # Neben den offenen Knöpfen bleiben dem Text mehr als die 30 Zeichen von unten: eine Meldung samt
            # „Rückgängig“ soll noch hineinpassen, und die Anordnung kippt durch sie nie.
            andere_knoepfe = self.aktionen.platz_nutzen(
                breite - self._reihe.spacing() - 40 * metrik.averageCharWidth())
            knoepfe = self.aktionen.sizeHint()
            if breite - knoepfe.width() - self._reihe.spacing() >= 30 * metrik.averageCharWidth():
                hoehe = max(texthoehe, knoepfe.height())
            else:  # zu schmal: Text oben, Knöpfe darunter - auch ohne Auswahl so hoch, damit nichts springt
                richtung = QBoxLayout.TopToBottom
                hoehe = texthoehe + self._reihe.spacing() + self.aktionen.heightForWidth(breite)
        if self._reihe.direction() != richtung:
            self._reihe.setDirection(richtung)
        hoehe += rand.top() + rand.bottom()
        if self.minimumHeight() != hoehe or self.maximumHeight() != hoehe:
            self.setFixedHeight(hoehe)
        if andere_knoepfe:  # gleich anordnen; bis zum nächsten Durchlauf der Ereignisschleife stünden sie übereinander
            self.aktionen.updateGeometry()  # das Layout merkte sich sonst ihre alte Breite
            self._reihe.activate()
            self.aktionen._neu_anordnen()  # behält sie ihre Größe, kam kein resizeEvent
            self._reihe.activate()  # und nun mit der passenden Höhe

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._hoehe_anpassen()

    def event(self, ereignis) -> bool:  # type: ignore[override]
        ergebnis = super().event(ereignis)
        if ereignis.type() in (QEvent.LayoutRequest, QEvent.FontChange, QEvent.StyleChange, QEvent.Polish):
            if hasattr(self, "_reihe"):
                self._hoehe_anpassen()
        return ergebnis


# --- Tabellen --------------------------------------------------------------------------------

#: Eigene Rollen, weit weg von denen der Ergebnistabelle (desktop_ergebnis_zellen, UserRole + 1 bis + 3).
UNTERZEILE_ROLLE = Qt.UserRole + 100
SCHILD_ROLLE = Qt.UserRole + 101
_ZELLE_RAND = 8


def zelle_ausstatten(item: QTableWidgetItem, unterzeile: str = "", schild: str = "") -> QTableWidgetItem:
    """Zweite Zeile und/oder Schild für eine Zelle, deren Text schon gesetzt ist. Der Text bleibt für Sortieren,
    Suchen und Tests unverändert; vorgelesen werden beide Zeilen.

        zelle_ausstatten(QTableWidgetItem("Muster, Mia"), unterzeile="Bello · Dreikampf LK 1")
        zelle_ausstatten(QTableWidgetItem("Chip-Nr. fehlt"), schild="fehlt")"""
    if schild:
        SCHILD_ZUSTAENDE[schild]  # Tippfehler gleich hier melden
    item.setData(UNTERZEILE_ROLLE, unterzeile or None)
    item.setData(SCHILD_ROLLE, schild or None)
    item.setData(Qt.AccessibleTextRole, f"{item.text()}, {unterzeile}" if unterzeile else None)
    return item


def zeilenhoehe(schrift: QFont, zweizeilig: bool) -> int:
    """Höhe einer Tabellenzeile, je nach Einstellung „Zeilen: Normal / Kompakt“. Kompakt passt ein Schild (Schrift
    + 4) noch ganz hinein, und jede Textzeile behält ihre volle Höhe."""
    hoehe = QFontMetrics(schrift).height()
    if zeilen_kompakt():
        return 2 * hoehe + 4 if zweizeilig else hoehe + 10
    return 2 * hoehe + 8 if zweizeilig else hoehe + 14


def zeile_halten(tabelle: QTableWidget, umstellen: Callable[[], None]) -> None:
    """Führt `umstellen` aus, das die Zeilenhöhen ändert. Danach steht die gewählte Zeile, sonst die oberste, wieder
    an derselben Stelle: Derselbe Rollstand in Pixeln zeigte eine andere Zeile."""
    sicht = tabelle.viewport().height()
    zeile = tabelle.currentRow()
    stelle = tabelle.rowViewportPosition(zeile) if zeile >= 0 and not tabelle.isRowHidden(zeile) else -1
    if not 0 <= stelle < sicht:
        zeile = tabelle.rowAt(0)
        stelle = max(0, tabelle.rowViewportPosition(zeile))
    umstellen()
    if zeile >= 0:
        tabelle.updateGeometries()  # sonst kennt der Rollbalken die neue Länge noch nicht
        stelle = max(0, min(stelle, sicht - tabelle.rowHeight(zeile)))
        tabelle.verticalScrollBar().setValue(tabelle.verticalHeader().sectionPosition(zeile) - stelle)


class TabellenDelegate(QStyledItemDelegate):
    """Zeichnet Zellen im Stil des Entwurfs: Trennlinie statt Gitter, gewählte Zeile mit Balken links, zweite
    Zeile (UNTERZEILE_ROLLE), Schild (SCHILD_ROLLE). Schrift, Schriftfarbe, Hintergrund, Symbol und Ausrichtung
    einer Zelle gelten wie gewohnt. Gekürztes erscheint ganz im Hinweis unter dem Mauszeiger.

    Eigene Delegates (Punktezellen) können davon erben und `grund_malen` für Fläche und Trennlinie nutzen.

    `kompakt_einzeilig`: Bei der Zeilenhöhe „Kompakt“ steht die zweite Zeile hinter der ersten („Muster, Mia“)."""

    #: Zwischen erster und zweiter Zeile, wenn beide in einer stehen.
    TRENNER = ", "

    def __init__(self, tabelle: QTableWidget, zweizeilig: bool = False, kompakt_einzeilig: bool = False):
        super().__init__(tabelle)
        self.zweizeilig = zweizeilig
        self.kompakt_einzeilig = kompakt_einzeilig

    def in_einer_zeile(self) -> bool:
        return self.kompakt_einzeilig and zeilen_kompakt()

    def zeilenhoehe(self, schrift: QFont) -> int:
        return zeilenhoehe(schrift, self.zweizeilig and not self.in_einer_zeile())

    def grund_malen(self, maler: QPainter, option: QStyleOptionViewItem, index) -> None:
        r = option.rect
        eigener = index.data(Qt.BackgroundRole)
        gewaehlt = bool(option.state & QStyle.State_Selected)
        if eigener is not None:  # z. B. „nicht gespeichert“ bleibt auch in der gewählten Zeile sichtbar
            maler.fillRect(r, QBrush(eigener))
        else:
            maler.fillRect(r, _farbe("AUSWAHL" if gewaehlt else "KARTE"))
        maler.setPen(QPen(_farbe("TRENNER"), 1))
        maler.drawLine(r.bottomLeft(), r.bottomRight())
        if gewaehlt and self._erste_spalte(option) == index.column():
            maler.fillRect(QRect(r.left(), r.top(), 4, r.height()), _farbe("AKZENT"))

    @staticmethod
    def _erste_spalte(option: QStyleOptionViewItem) -> int:
        kopf = option.widget.horizontalHeader()
        return next((kopf.logicalIndex(i) for i in range(kopf.count()) if not kopf.isSectionHidden(kopf.logicalIndex(i))),
                    0)

    def _teile(self, option: QStyleOptionViewItem, index):
        """Optionen der Zelle, Schrift der ersten Zeile, Unterzeile, Platz für die Schrift."""
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        unten = index.data(UNTERZEILE_ROLLE) or ""
        schrift = QFont(opt.font)
        if unten:
            schrift.setWeight(QFont.DemiBold)
        platz = QRect(option.rect).adjusted(_ZELLE_RAND, 1, -_ZELLE_RAND // 2, -2)
        if not opt.icon.isNull():
            platz.setLeft(platz.left() + opt.decorationSize.width() + 6)
        return opt, schrift, unten, platz

    def paint(self, maler, option, index) -> None:  # type: ignore[override]
        if index.data(Qt.CheckStateRole) is not None:  # Kästchen zeichnet Qt samt Stylesheet
            super().paint(maler, option, index)
            return
        opt, schrift, unten, platz = self._teile(option, index)
        maler.save()
        self.grund_malen(maler, option, index)
        schild = index.data(SCHILD_ROLLE)
        if schild:
            if opt.text:
                schild_malen(maler, platz, opt.text, schild, schrift)
        else:
            if not opt.icon.isNull():
                groesse = opt.decorationSize
                opt.icon.paint(maler, QRect(QPoint(option.rect.left() + _ZELLE_RAND,
                                                   platz.center().y() - groesse.height() // 2 + 1), groesse))
            eigene = index.data(Qt.ForegroundRole)
            farbe = QBrush(eigene).color() if eigene is not None else _farbe("TEXT")
            waagrecht = opt.displayAlignment & Qt.AlignHorizontal_Mask or Qt.AlignLeft
            # Auf einer eigenen Fläche (Gelb) wäre der leise Ton zu schwach.
            leise = _farbe("TEXT" if index.data(Qt.BackgroundRole) is not None else "TEXT_GEDAEMPFT")
            einzeilig = bool(unten) and self.in_einer_zeile()
            if einzeilig:
                rest = platz.adjusted(QFontMetrics(schrift).horizontalAdvance(opt.text), 0, 0, 0)
                if rest.width() > QFontMetrics(opt.font).horizontalAdvance(self.TRENNER + "…"):
                    self._zeile(maler, platz, opt.text, schrift, farbe, waagrecht)
                    self._zeile(maler, rest, self.TRENNER + unten, opt.font, leise, Qt.AlignLeft)
                else:  # Daneben ist gar kein Platz: Das „…“ hinter der ersten Zeile sagt, dass etwas fehlt.
                    self._zeile(maler, platz, opt.text + self.TRENNER + unten, schrift, farbe, waagrecht)
            elif not unten:
                self._zeile(maler, platz, opt.text, schrift, farbe, waagrecht)
            else:
                mitte = platz.top() + platz.height() // 2
                self._zeile(maler, QRect(platz.left(), platz.top(), platz.width(), platz.height() // 2),
                            opt.text, schrift, farbe, waagrecht)
                self._zeile(maler, QRect(platz.left(), mitte, platz.width(), platz.bottom() - mitte + 1), unten,
                            opt.font, leise, waagrecht)
        if (option.state & QStyle.State_HasFocus
                and option.widget.selectionBehavior() != QAbstractItemView.SelectRows):
            maler.setPen(QPen(_farbe("LINK"), 2))
            maler.setBrush(Qt.NoBrush)
            maler.drawRect(option.rect.adjusted(1, 1, -2, -2))
        maler.restore()

    @staticmethod
    def _zeile(maler: QPainter, r: QRect, text: str, schrift: QFont, farbe: QColor, waagrecht) -> None:
        maler.setFont(schrift)
        maler.setPen(farbe)
        maler.drawText(r, int(waagrecht | Qt.AlignVCenter),
                       QFontMetrics(schrift).elidedText(text.replace("\n", " "), Qt.ElideRight, r.width()))

    def breite_uebereinander(self, index) -> int:
        """Breite der Zelle, wenn beide Zeilen übereinander stehen wie bei „Normal“, gleich was gerade gilt."""
        option = QStyleOptionViewItem()
        self.parent().initViewItemOption(option)
        return self._breite(option, index, nebeneinander=False)

    def _breite(self, option, index, nebeneinander: bool | None = None) -> int:
        """Breite, die der Inhalt der Zelle braucht."""
        if nebeneinander is None:
            nebeneinander = self.in_einer_zeile()
        opt, schrift, unten, _platz = self._teile(option, index)
        schild = index.data(SCHILD_ROLLE)
        if schild:
            text = schild_groesse(opt.text, schild, schrift).width()
        else:
            oben, masse = QFontMetrics(schrift).horizontalAdvance(opt.text), QFontMetrics(opt.font)
            text = (oben + masse.horizontalAdvance(self.TRENNER + unten) if unten and nebeneinander
                    else max(oben, masse.horizontalAdvance(unten)))
        symbolplatz = 0 if opt.icon.isNull() else opt.decorationSize.width() + 6
        return text + symbolplatz + _ZELLE_RAND + _ZELLE_RAND // 2 + 2

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        if index.data(Qt.CheckStateRole) is not None:
            return super().sizeHint(option, index)
        return QSize(self._breite(option, index), self.zeilenhoehe(option.font))

    def gekuerzter_text(self, view, option, index) -> str:
        """Hinweis für eine Zelle, die nicht ganz zu lesen ist: ihr voller Text, darunter ihr eigener Hinweis. Sonst
        ""."""
        if (index.data(Qt.CheckStateRole) is not None
                or self._breite(option, index) <= view.visualRect(index).width() + 1):
            return ""
        voll = "\n".join(t for t in (str(index.data() or ""), index.data(UNTERZEILE_ROLLE)) if t)
        eigener = str(index.data(Qt.ToolTipRole) or "")
        teile = [eigener if eigener.startswith("<qt>") else _klartext_tooltip(eigener)] if eigener else []
        if voll not in eigener:
            teile.insert(0, _klartext_tooltip(voll))
        return "<qt>" + "<br><br>".join(t.removeprefix("<qt>").removesuffix("</qt>") for t in teile) + "</qt>"

    def helpEvent(self, event, view, option, index) -> bool:  # noqa: N802
        if event.type() == QEvent.ToolTip and index.isValid() and (text := self.gekuerzter_text(view, option, index)):
            QToolTip.showText(event.globalPos(), text, view)
            return True
        return super().helpEvent(event, view, option, index)


class _TabellenMasse(QObject):
    """Hält die Zeilenhöhe passend zur Schrift (Stufe „Groß“, Designwechsel) und zur Einstellung „Zeilen“."""

    def __init__(self, tabelle: QTableWidget, delegate: TabellenDelegate):
        super().__init__(tabelle)
        self._tabelle = tabelle
        self._delegate = delegate
        tabelle.installEventFilter(self)
        zeilen_melder.geaendert.connect(self._zeilen_gewechselt)
        self.anpassen()

    def _zeilen_gewechselt(self) -> None:
        zeile_halten(self._tabelle, self.anpassen)

    def anpassen(self) -> None:
        hoehe = self._delegate.zeilenhoehe(self._tabelle.font())
        kopf = self._tabelle.verticalHeader()
        if kopf.defaultSectionSize() != hoehe:
            kopf.setMinimumSectionSize(min(hoehe, 20))
            kopf.setDefaultSectionSize(hoehe)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self.anpassen()
        return super().eventFilter(obj, event)


def tabelle_einrichten(tabelle: QTableWidget, zweizeilig: bool = False,
                       kompakt_einzeilig: bool = False) -> TabellenDelegate:
    """Gibt einer Tabelle den Stil des Entwurfs: ohne Gitter und Rahmen (sie liegt in einer Karte), ganze Zeilen
    wählbar, Zeilenhöhe nach Schrift, Tastaturrahmen um die Tabelle. Inhalte, Spaltenbreiten, Sortierung und
    Bearbeitbarkeit bleiben Sache der Ansicht.

        tabelle_einrichten(self.tabelle, zweizeilig=True)
        karte = Karte(); karte.inhalt.addWidget(self.tabelle)

    Eigene Delegates einzelner Spalten danach mit `setItemDelegateForColumn` setzen."""
    delegate = TabellenDelegate(tabelle, zweizeilig, kompakt_einzeilig)
    tabelle.setItemDelegate(delegate)
    tabelle.setShowGrid(False)
    tabelle.setAlternatingRowColors(False)
    tabelle.setFrameShape(QFrame.NoFrame)
    tabelle.setSelectionBehavior(QAbstractItemView.SelectRows)
    tabelle.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    tabelle.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    tabelle.verticalHeader().hide()
    tabelle.horizontalHeader().setHighlightSections(False)
    tabelle.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    _eigenschaft_setzen(tabelle, "inKarte", "ja")
    _TabellenMasse(tabelle, delegate)
    return delegate


class LaengenHinweis(QObject):
    """„Der Text darf höchstens N Zeichen lang sein.“ unter einem Eingabefeld, solange es voll ist: Ein längerer
    eingefügter Text wird vom Feld still gekürzt (Frage 68, 24.12.2026; dieselbe Regel wie beim Anlegen eigener
    Punkte in der Checkliste).

        LaengenHinweis(self.verein)      # nach setMaxLength; das Feld steht (später) in einem QFormLayout

    Die Hinweiszeile entsteht erst, wenn sie gebraucht wird, und verschwindet mit der Zeile ihres Felds
    (Klappbereiche, bei Einzeldisziplinen ausgeblendete Gegenstände)."""

    def __init__(self, feld: QLineEdit):
        super().__init__(feld)
        self.feld = feld
        self.text = f"Der Text darf höchstens {feld.maxLength()} Zeichen lang sein."
        self.label: UmbruchLabel | None = None
        self._formular: QFormLayout | None = None
        self._zeile: QWidget | None = None
        feld.textChanged.connect(self._pruefen)

    def _voll(self) -> bool:
        return len(self.feld.text().encode("utf-16-le", "surrogatepass")) // 2 >= self.feld.maxLength()  # wie Qt zählt

    def _pruefen(self) -> None:
        voll = self._voll()
        self.feld.setAccessibleDescription(self.text if voll else "")
        if voll and self.label is None:
            self._zeile_anlegen()
        self._zeigen()

    def _zeile_anlegen(self) -> None:
        """Sucht die Formularzeile, in der das Feld (oder das Widget darum herum) steht, und setzt den Hinweis
        darunter."""
        zeile = self.feld
        while (eltern := zeile.parentWidget()) is not None:
            for formular in eltern.findChildren(QFormLayout):
                nummer, _rolle = formular.getWidgetPosition(zeile)
                if nummer >= 0:
                    self.label = UmbruchLabel(self.text, name="leise")
                    self._formular, self._zeile = formular, zeile
                    formular.insertRow(nummer + 1, "", self.label)
                    zeile.installEventFilter(self)
                    return
            zeile = eltern

    def _zeigen(self) -> None:
        if self.label is not None:
            self._formular.setRowVisible(self.label, self._voll() and not self._zeile.isHidden())

    def eventFilter(self, obj, event) -> bool:  # type: ignore[override]  # noqa: N802
        if event.type() in (QEvent.ShowToParent, QEvent.HideToParent):
            self._zeigen()
        return super().eventFilter(obj, event)


__all__ = [
    "AktionsLeiste", "AnsichtsKopf", "FilterChips", "Fortschrittsbalken", "FussLeiste", "HakenZeile", "HinweisZeile",
    "Kachel", "Karte", "KartenZeile", "LaengenHinweis", "MehrKnopf", "RollBereich", "SCHILD_ROLLE",
    "SCHILD_ZUSTAENDE", "Schild", "SpaltenReihe", "TabellenDelegate", "UNTERZEILE_ROLLE", "UmbruchLabel",
    "WechselKnopf", "als_hauptknopf", "enter_loest_knopf_aus", "link_knopf", "schild_groesse", "schild_malen",
    "tabelle_einrichten", "trennlinie", "zeile_halten", "zeilenhoehe", "zelle_ausstatten",
]
