"""
Eine Ebene „Rückgängig“ für Ansichten der Desktop-Oberfläche (seit 11.11.2026 aus
desktop_teilnehmer.py herausgelöst; dort Marco 10.11.2026: Löschen und Startnummern
zurücksetzen ließen sich nicht zurücknehmen). Die Klasse hält nur Zustand und Knopf; das
Ausführen, Fehlermeldungen und das Neuladen der Anzeige bleiben bei der Ansicht.
Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEvent
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QLineEdit, QPushButton

from desktop_gemeinsam import _klartext_tooltip

NICHTS_ZURUECK = "Nichts zum Rückgängigmachen"


class Suchfeld(QLineEdit):
    """Suche einer Ansicht mit Rückgängig. Nach dem letzten Punktefeld und nach dem Löschen eines Treffers steht
    der Cursor hier: Strg+Z gilt dann der Tabelle, nicht dem Suchtext. `tabelle_zurueck()` sagt, ob es dort einen
    Schritt gibt oder wenigstens den Grund zu zeigen, warum keiner zurückgeht."""

    def __init__(self, tabelle_zurueck: Callable[[], bool]):
        super().__init__()
        self._tabelle_zurueck = tabelle_zurueck

    def event(self, ereignis) -> bool:
        if (ereignis.type() == QEvent.ShortcutOverride and ereignis.matches(QKeySequence.Undo)
                and self._tabelle_zurueck()):
            ereignis.ignore()
            return False
        return super().event(ereignis)


class RueckgaengigSpeicher:
    """Merkt die zuletzt gemerkte Aktion samt Beschreibung und steuert den Knopf (aktiv und
    Tooltip nur, solange etwas zum Rückgängigmachen da ist). Eine neue Aktion ersetzt die alte.
    `gilt_fuer` nennt im Hinweis am gesperrten Knopf, was sich in dieser Ansicht zurücknehmen lässt."""

    def __init__(self, knopf: QPushButton, gilt_fuer: str = ""):
        self.knopf = knopf
        self._beschriftung = knopf.text()
        self._nichts = f"{NICHTS_ZURUECK}. {gilt_fuer}" if gilt_fuer else NICHTS_ZURUECK
        self._aktion: tuple[str, Callable[[], str]] | None = None
        self._knopf_zuruecksetzen()

    def merken(self, beschreibung: str, aktion: Callable[[], str], beschriftung: str = "") -> None:
        """Merkt eine Aktion; `aktion` liefert beim Ausführen den Text für die Statuszeile. `beschriftung` steht so
        lange auf dem Knopf, z. B. „Löschen rückgängig“."""
        self._aktion = (beschreibung, aktion)
        self._grund = ""
        self.knopf.setEnabled(True)
        self.knopf.setText(beschriftung or self._beschriftung)
        self.hinweis_setzen()

    def hinweis_setzen(self, zusatz: str = "") -> None:
        """Hinweis am Knopf zur gemerkten Aktion, auf Wunsch mit einem Satz dahinter."""
        # Die Beschreibung kann einen Namen aus importierten Daten enthalten (D-8): als Klartext.
        self.knopf.setToolTip(_klartext_tooltip(f"Macht rückgängig: {self.gemerkt()} (Strg+Z)"
                                                + (f". {zusatz}" if zusatz else "")))

    def grund(self) -> str:
        """Warum gerade nichts zurückzunehmen ist, für die Fußleiste (Strg+Z bei gesperrtem Knopf); "" = nie etwas
        gemerkt oder schon zurückgenommen."""
        return self._grund

    def gemerkt(self) -> str:
        """Beschreibung der gemerkten Aktion; "" = nichts gemerkt."""
        return self._aktion[0] if self._aktion is not None else ""

    def entnehmen(self) -> tuple[str, Callable[[], str]] | None:
        """Gibt (Beschreibung, Aktion) zurück und leert den Speicher (der Knopf wird wieder
        gesperrt), oder None, wenn nichts gemerkt ist."""
        if self._aktion is None:
            return None
        eintrag = self._aktion
        self._aktion = None
        self._knopf_zuruecksetzen()
        return eintrag

    def verwerfen(self, grund: str = "") -> None:
        """Vergisst die gemerkte Aktion, weil sie nicht mehr passt; `grund` steht dann im Hinweis am Knopf."""
        self._aktion = None
        self._knopf_zuruecksetzen()
        if grund:
            self._grund = grund
            self.knopf.setToolTip(_klartext_tooltip(grund))

    def _knopf_zuruecksetzen(self) -> None:
        self._grund = ""
        self.knopf.setEnabled(False)
        self.knopf.setText(self._beschriftung)
        self.knopf.setToolTip(self._nichts)
