"""
Rollflächen, die sich beim Bedienen mit Tastatur und Maus richtig verhalten (Marco 24.12.2026, neue Oberfläche).

- `RollFlaeche`        statt `QScrollArea`, sobald etwas Bedienbares darin steht
- `zuletzt_maus`       war die letzte Eingabe im Fenster die Maus? Dann darf nichts von selbst rollen.
- `fokus_ohne_rollen`  Fokus setzen, ohne dass sich der Ausschnitt bewegt

Eigenes Modul unter `desktop_bausteine` und `desktop_seitenleiste`, weil beide es brauchen. Bewusst KEIN
`import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

import weakref
from collections.abc import Iterator

from PySide6.QtCore import QEvent, QObject, QRect, Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QScrollArea, QWidget


class _LetzteEingabe(QObject):
    """Merkt je Fenster, ob die letzte Eingabe Maus (auch Rad und Finger) oder Taste war; siehe zuletzt_maus.

    Echte Eingaben gehen durch das Fenster des Betriebssystems. Das Element mit dem Fokus kommt dazu, weil Tests
    ihre Ereignisse unmittelbar an Elemente schicken. Ein Filter am ganzen Programm sähe jedes Ereignis und
    bremste alles."""

    _MAUS = (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.Wheel, QEvent.TouchBegin, QEvent.TabletPress)
    _NUR_ZUSATZ = (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_AltGr, Qt.Key_Meta)

    def __init__(self, programm: QApplication):
        super().__init__(programm)
        self._mit_maus = weakref.WeakSet()  # Fenster, deren letzte Eingabe die Maus war
        programm.focusChanged.connect(self._fokus_gewechselt)
        self._fokus_gewechselt(None, QApplication.focusWidget())

    @staticmethod
    def _quellen(element: QWidget) -> list[QObject]:
        return [element, element.viewport()] if isinstance(element, QAbstractItemView) else [element]

    def _fokus_gewechselt(self, vorher: QWidget | None, element: QWidget | None) -> None:
        if vorher is not None:
            for quelle in self._quellen(vorher):
                quelle.removeEventFilter(self)
        if element is None:
            return
        fenster = element.window()
        if QApplication.mouseButtons() != Qt.NoButton:
            self._mit_maus.add(fenster)
        for quelle in (*self._quellen(element), fenster.windowHandle()):
            if quelle is not None:
                quelle.installEventFilter(self)

    def eventFilter(self, quelle, event) -> bool:  # noqa: N802
        art = event.type()
        maus = art in self._MAUS
        if maus or (art in (QEvent.KeyPress, QEvent.ShortcutOverride) and event.key() not in self._NUR_ZUSATZ):
            fenster = quelle.window() if isinstance(quelle, QWidget) else next(
                (w for w in QApplication.topLevelWidgets() if w.windowHandle() == quelle), None)
            if fenster is not None:
                (self._mit_maus.add if maus else self._mit_maus.discard)(fenster)
        return False

    def ist_maus(self, fenster: QWidget) -> bool:
        return QApplication.mouseButtons() != Qt.NoButton or fenster in self._mit_maus


def zuletzt_maus(element: QWidget) -> bool:
    """War die letzte Eingabe im Fenster von `element` die Maus? Dann darf nichts von selbst rollen: Beim zweiten
    Klick eines Doppelklicks läge sonst etwas anderes unter dem Zeiger. `mouseButtons()` allein genügt nicht, denn
    vieles geschieht erst beim Loslassen oder kurz danach. Gilt bis zum nächsten Tastendruck."""
    programm = QApplication.instance()
    eingabe = programm.findChild(_LetzteEingabe, options=Qt.FindDirectChildrenOnly) or _LetzteEingabe(programm)
    return eingabe.ist_maus(element.window())


def _rollflaechen(element: QWidget) -> Iterator[RollFlaeche]:
    """Die Rollflächen, in deren Inhalt `element` steht, von innen nach außen."""
    eltern = element.parentWidget()
    while eltern is not None and not element.isWindow():
        if isinstance(eltern, RollFlaeche) and eltern.widget() is not None and eltern.widget().isAncestorOf(element):
            yield eltern
        if eltern.isWindow():
            return
        eltern = eltern.parentWidget()


def fokus_ohne_rollen(element: QWidget) -> None:
    """Setzt den Fokus, der Ausschnitt bleibt stehen."""
    flaeche = next(_rollflaechen(element), None)
    if flaeche is None:
        element.setFocus()
        return
    flaeche._still = True
    try:
        element.setFocus()
    finally:
        flaeche._still = False


class RollFlaeche(QScrollArea):
    """Rollt das Element ins Bild, das mit der Tastatur den Fokus bekommt, in Tabellen und Listen die gewählte Zeile,
    auch wenn sie wechselt. Qt allein rollt nur beim Weitergehen innerhalb der Fläche, nicht beim Betreten von
    außen, und kennt nur ganze Tabellen.

    Nach einem Mausklick rollt bis zum nächsten Tastendruck nichts (`zuletzt_maus`), auch nicht, wenn der Klick das
    Element mit dem Fokus sperrt, versteckt oder entfernt und Qt den Fokus weiterreicht.

    Stecken Rollflächen ineinander, führt nur die innerste: Sie zeigt das Element bei sich und danach das Stück, das
    dort zu sehen ist, in den Flächen darum."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        zuletzt_maus(self)  # ab jetzt mitschreiben, und zwar vor dem eigenen Anschluss an focusChanged
        self._still = False  # siehe fokus_ohne_rollen
        self._zuletzt = None  # schwacher Verweis: das Element, das den Fokus in der Fläche zuletzt hatte
        self._tabellen = weakref.WeakSet()  # deren Zeilenwechsel schon verbunden ist
        QApplication.instance().focusChanged.connect(self._fokus_gewechselt)

    def focusNextPrevChild(self, weiter: bool) -> bool:  # type: ignore[override]  # noqa: N802
        # Mit Absicht an QScrollArea vorbei: Die rollte hier selbst, auch nach einem Klick und zur Tabellenmitte.
        return QWidget.focusNextPrevChild(self, weiter)

    def _fokus_gewechselt(self, vorher: QWidget | None, element: QWidget | None) -> None:
        if element is None:  # das Fenster verliert den Fokus
            return
        if next(_rollflaechen(element), None) is not self:
            if element.window() is self.window():
                self._zuletzt = None
            return
        zurueck = (vorher is None or vorher.window() is not element.window()) and (
            self._zuletzt is not None and self._zuletzt() is element)
        self._zuletzt = weakref.ref(element)
        if isinstance(element, QAbstractItemView) and element not in self._tabellen:
            self._tabellen.add(element)
            element.selectionModel().currentChanged.connect(self._zeile_gewechselt)
        if not zurueck:  # beim Zurückkehren ins Fenster bleibt stehen, was gerade gerollt war
            self._zeigen(element)

    def _zeile_gewechselt(self, *_args) -> None:
        element = QApplication.focusWidget()
        if isinstance(element, QAbstractItemView) and next(_rollflaechen(element), None) is self:
            self._zeigen(element)

    def _zeigen(self, element: QWidget) -> None:
        # Mit der Maus ist das Element schon zu sehen; ein Sprung zöge es unter dem Zeiger weg.
        if self._still or not self.isVisible() or zuletzt_maus(element):
            return
        if isinstance(element, QAbstractItemView) and element.currentIndex().isValid():
            element.scrollTo(element.currentIndex())  # sie kann in der Tabelle selbst weggerollt sein
        self.element_zeigen(element)

    def element_zeigen(self, element: QWidget) -> None:
        """Rollt `element` in dieser Fläche ins Bild, gleich womit zuletzt bedient wurde. Die Flächen darum rollen nur
        nach einer Taste mit: Dort liegt der angeklickte Knopf, etwa „Hoch“ in der Fußleiste des Zeitplans."""
        flaeche, stueck = element, QRect()
        if isinstance(element, QAbstractItemView) and element.currentIndex().isValid():
            flaeche = element.viewport()  # die ganze Tabelle ist oft höher als der Ausschnitt
            stueck = element.visualRect(element.currentIndex()) & flaeche.rect()
        if stueck.isEmpty():
            flaeche, stueck = element, element.rect()
            self.ensureWidgetVisible(element)
            platz = self.viewport().size()
            if stueck.width() < platz.width() and stueck.height() < platz.height():
                self._stueck_zeigen(element, stueck)  # Qt richtet sich nach dem Cursor im Feld, der Rand fehlte
        else:
            self._stueck_zeigen(flaeche, stueck)
        if zuletzt_maus(element):
            return
        innen = self
        for aussen in _rollflaechen(self):
            stueck = QRect(flaeche.mapTo(innen.viewport(), stueck.topLeft()), stueck.size()) & innen.viewport().rect()
            if stueck.isEmpty():
                return
            flaeche = innen.viewport()
            aussen._stueck_zeigen(flaeche, stueck)
            innen = aussen

    def _stueck_zeigen(self, flaeche: QWidget, stueck: QRect) -> None:
        mitte = flaeche.mapTo(self.widget(), stueck.center())
        self.ensureVisible(mitte.x(), mitte.y(), stueck.width() // 2 + 1, stueck.height() // 2 + 1)
