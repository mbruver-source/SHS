"""
Abgleich der Richter zwischen Termindaten und Zeitplan (Frage 75, Marco 24.12.2026): Hinweise mit „Übernehmen“ in den
Ansichten „Termindaten“ und „Richter abrechnen“. Von allein wird nichts übernommen.

Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QMessageBox, QPushButton

from db import (
    VERANSTALTUNG_LAENGEN,
    add_zeitplan_richter,
    get_veranstaltung,
    gleiche_richternamen,
    kurzer_text,
    list_zeitplan_richter,
)
from desktop_bausteine import HinweisZeile
from desktop_gemeinsam import _aktualisiere_veranstaltung_feld, _ausfuehren, _db_fehler_anzeigen
from lr_abrechnung import (
    ANZAHL_RICHTER,
    km_satz_lesen,
    pauschale_lesen,
    richter_eingaben_als_text,
    richter_eingaben_lesen,
    satz_text,
)


def _fehlende(namen: list[str], in_liste: list[str]) -> list[str]:
    """Die Namen aus `namen`, die in `in_liste` nicht vorkommen, jeder einmal (verglichen wie im Zeitplan)."""
    fehlend: list[str] = []
    for name in namen:
        if name and not any(gleiche_richternamen([name, anderer]) for anderer in (*in_liste, *fehlend)):
            fehlend.append(name)
    return fehlend


def richter_abgleich(conn) -> tuple[list[str], list[str]]:
    """(nur im Zeitplan, nur in den Termindaten). Beides leer, solange der Zeitplan keine Richter hat: Er übernimmt
    sie beim ersten Öffnen selbst. Vorgegebene Namen wie „Richter 2“ zählen nicht als fehlend."""
    try:
        zeitplan = [str(r["name"] or "").strip() for r in list_zeitplan_richter(conn)]
    except sqlite3.Error:  # beschädigter Zeitplan: meldet dessen Ansicht
        return [], []
    if not zeitplan:
        return [], []
    veranstaltung = get_veranstaltung(conn) or {}
    termindaten = [str(veranstaltung.get(f"wertungsrichter_{n}") or "").strip() for n in range(1, ANZAHL_RICHTER + 1)]
    nur_zeitplan = [n for n in _fehlende(zeitplan, termindaten) if not re.fullmatch(r"Richter \d+", n)]
    return nur_zeitplan, _fehlende(termindaten, zeitplan)


#: Länger darf der Name eines Richters in den Termindaten nicht sein, im Zeitplan schon.
_NAME_HOECHSTENS = VERANSTALTUNG_LAENGEN["wertungsrichter_1"][1]


def _eingaben_text(eintrag: dict[str, str]) -> str:
    """Die Eingaben der Abrechnung an einem Platz, z. B. „250 km, Tagespauschale 30,00 €“."""
    vorlagen = {"km": "{} km", "km_satz": "{} € je km", "pauschale": "Tagespauschale {} €"}
    werte = {feld: text for feld, text in eintrag.items() if text}
    for feld, leser in (("km_satz", km_satz_lesen), ("pauschale", pauschale_lesen)):
        wert = leser(werte.get(feld))
        if wert is not None:
            werte[feld] = satz_text(wert)
    return ", ".join(vorlage.format(kurzer_text(werte[feld], 20)) for feld, vorlage in vorlagen.items()
                     if feld in werte)


def in_termindaten_uebernehmen(conn, namen: list[str], darf_leeren: Callable[[int, str, str], bool]) -> str:
    """Trägt `namen` in freie Plätze der Richter 1-5 ein und liefert die Meldung dazu. Die Eingaben der Abrechnung
    hängen am Platz und zählten sonst für den neuen Richter: Freie Plätze ohne alte Eingaben kommen zuerst. Für jeden
    weiteren entscheidet `darf_leeren(Platz, alte Eingaben, Name)`; nach dem ersten Nein bleiben die übrigen Richter
    draußen. Geschrieben wird erst nach allen Antworten, in einem Schritt."""
    veranstaltung = get_veranstaltung(conn) or {}
    eingaben = richter_eingaben_lesen(veranstaltung)
    zu_lang = [name for name in namen if len(name) > _NAME_HOECHSTENS]
    passend = [name for name in namen if len(name) <= _NAME_HOECHSTENS]
    frei = [n for n in range(1, ANZAHL_RICHTER + 1) if not str(veranstaltung.get(f"wertungsrichter_{n}") or "").strip()]
    frei.sort(key=lambda n: any(eingaben.get(n, {}).values()))  # stabil: sonst nach der Nummer
    plaetze: dict[int, str] = {}
    geleert, abgelehnt = [], []
    for platz, name in zip(frei, passend):
        alte = _eingaben_text(eingaben.get(platz, {}))
        if alte and (abgelehnt or not darf_leeren(platz, alte, name)):
            abgelehnt.append(name)
            continue
        plaetze[platz] = name
        if alte:
            del eingaben[platz]
            geleert.append(f"Platz {platz} ({alte})")
    if plaetze:
        felder = {f"wertungsrichter_{n}": name for n, name in plaetze.items()}
        if geleert:
            felder["lr_abrechnung"] = richter_eingaben_als_text(eingaben)
        _aktualisiere_veranstaltung_feld(conn, **felder)
    saetze = [f"In die Termindaten übernommen: {', '.join(plaetze[n] for n in sorted(plaetze))}."] if plaetze else []
    if geleert:
        saetze.append(f"Alte Eingaben der Abrechnung geleert: {', '.join(geleert)}.")
    if abgelehnt:
        saetze.append(f"Nicht übernommen: {', '.join(abgelehnt)}.")
    if uebrig := passend[len(frei):]:
        saetze.append(f"Kein Platz mehr für: {', '.join(uebrig)} (höchstens {ANZAHL_RICHTER} Richter).")
    if zu_lang:
        saetze.append(f"Nicht übernommen, Name länger als {_NAME_HOECHSTENS} Zeichen: "
                      f"{', '.join(kurzer_text(name, 40) for name in zu_lang)}. Bitte im Zeitplan kürzen.")
    return " ".join(saetze)


class _RichterHinweis(HinweisZeile):
    """Ruhiger Hinweis mit „Übernehmen“; `uebernommen` nennt danach, was geschehen ist."""

    uebernommen = Signal(str)

    def __init__(self, conn, ziel: str):
        self.uebernehmen_btn = QPushButton("Übernehmen")
        self.uebernehmen_btn.setAccessibleName(f"Übernehmen: Richter in {ziel}")
        super().__init__("ruhig", knopf=self.uebernehmen_btn)
        self.conn = conn
        self.uebernehmen_btn.clicked.connect(self._uebernehmen)

    def _namen(self) -> list[str]:
        raise NotImplementedError

    def _eintragen(self, namen: list[str]) -> str:
        raise NotImplementedError

    def _uebernehmen(self) -> None:
        try:
            meldung = self._eintragen(self._namen())
        except Exception as exc:  # noqa: BLE001 - Datenbankfehler als Meldung statt Absturz
            _db_fehler_anzeigen(self, exc)
            return
        self.uebernommen.emit(meldung)


class NurImZeitplanHinweis(_RichterHinweis):
    """Richter, die im Zeitplan stehen, aber nicht in den Termindaten und damit auch nicht in der Abrechnung."""

    def __init__(self, conn):
        super().__init__(conn, "die Termindaten")

    def _namen(self) -> list[str]:
        return richter_abgleich(self.conn)[0]

    def _eintragen(self, namen: list[str]) -> str:
        return in_termindaten_uebernehmen(self.conn, namen, self._leeren_erfragen)

    def _leeren_erfragen(self, platz: int, alte: str, name: str) -> bool:
        name = kurzer_text(name, _NAME_HOECHSTENS)
        box = QMessageBox(self)
        box.setTextFormat(Qt.PlainText)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Alte Eingaben in der Abrechnung")
        box.setText(
            f"Für „{name}“ ist nur noch Platz {platz} frei. Dort stehen in der Abrechnung noch Eingaben eines früheren "
            f"Richters:\n\n{alte}\n\nSie würden für „{name}“ zählen. Sollen sie geleert werden?\n\n"
            f"„Abbrechen“ lässt Platz {platz}, wie er ist, und übernimmt „{name}“ nicht.")
        leeren_btn = box.addButton("Alte Eingaben leeren und übernehmen", QMessageBox.AcceptRole)
        box.setDefaultButton(box.addButton("Abbrechen", QMessageBox.RejectRole))
        _ausfuehren(box)
        return box.clickedButton() is leeren_btn

    def aktualisieren(self) -> None:
        namen = self._namen()
        veranstaltung = get_veranstaltung(self.conn) or {}
        frei = any(not str(veranstaltung.get(f"wertungsrichter_{n}") or "").strip()
                   for n in range(1, ANZAHL_RICHTER + 1))
        self.uebernehmen_btn.setVisible(frei)
        text = f"Nur im Zeitplan, nicht in den Termindaten und der Abrechnung: {', '.join(namen)}." if namen else ""
        self.setzen(text if frei or not namen
                    else f"{text} Alle {ANZAHL_RICHTER} Plätze für Richter sind schon belegt.")


class NurInTermindatenHinweis(_RichterHinweis):
    """Richter aus den Termindaten, die im schon angelegten Zeitplan fehlen."""

    def __init__(self, conn):
        super().__init__(conn, "den Zeitplan")

    def _namen(self) -> list[str]:
        return richter_abgleich(self.conn)[1]

    def _eintragen(self, namen: list[str]) -> str:
        for name in namen:
            add_zeitplan_richter(self.conn, name)
        return f"In den Zeitplan übernommen: {', '.join(namen)}. Dort bitte noch Prüfungen zuteilen."

    def aktualisieren(self) -> None:
        namen = self._namen()
        self.setzen(f"Nur in den Termindaten, nicht im Zeitplan: {', '.join(namen)}." if namen else "")
