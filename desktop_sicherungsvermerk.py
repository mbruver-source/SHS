"""
Vermerk der Datensicherung für alle gesicherten Termine (Frage 45, 24.12.2026): Eine Sicherung umfasst alle Termine
im Ordner, in der Termin-Datei vermerkt sie aber nur der geöffnete. Für die übrigen steht der Vermerk hier in den
Programmeinstellungen, damit ihre Dateien unverändert bleiben: je Datei der Tag, die Prüfsumme der gesicherten
Daten (db.termin_stand) und die Kennnummer der Datei im Dateisystem. Nach einer Änderung passt die Prüfsumme nicht
mehr, und der Überblick erinnert wieder.

Unter demselben Namen kann später ein anderer Termin liegen (im Explorer umbenannt oder verschoben, überschrieben).
Der Vermerk gilt deshalb nur, wenn die Datei noch dieselbe ist oder ihr Stand genau dem gesicherten entspricht. Im
Zweifel gilt er nicht: Einmal zu viel erinnern schadet nicht, „gesichert“ ohne Sicherung schon.

Ebenso steht hier, von wann der Stand einer „Als Kopie importieren“ zurückgeholten Datei ist (kopie_text). In der
Termin-Datei würde die Angabe mit auf Ausdrucke und in die nächste Sicherung wandern.

Gespeichert ist statt des Dateipfads (er enthält Vereinsname und Datum) nur dessen Prüfsumme.
Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import sqlite3
from typing import NamedTuple

from PySide6.QtCore import QSettings

import checkliste
import desktop_darstellung
from db import termin_stand

_SCHLUESSEL = "sicherung/vermerke"
_SCHLUESSEL_KOPIEN = "sicherung/kopien"
_SCHLUESSEL_ERLEDIGT = "sicherung/unterbrochen_erledigt"
#: So viele Termine merkt sich das Programm; danach fallen die ältesten Vermerke weg.
_HOECHSTENS = 1000


class _Vermerk(NamedTuple):
    tag: datetime.date
    stand: str
    #: siehe _dateinummer; leer, wenn unbekannt
    datei: str


def _einstellungen() -> QSettings:
    return QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP)


def _kennung(pfad: str) -> str:
    return hashlib.sha256(os.path.normcase(os.path.realpath(pfad)).encode("utf-8", "surrogatepass")).hexdigest()


def _dateinummer(pfad: str) -> str:
    """Kennnummer der Datei: bleibt beim Ändern und Umbenennen gleich, eine andere Datei unter demselben Namen hat eine
    andere. Leer, wenn das Laufwerk keine liefert."""
    try:
        angaben = os.stat(pfad)
    except (OSError, ValueError):
        return ""
    return f"{angaben.st_dev}-{angaben.st_ino}" if angaben.st_ino else ""


def _lesen() -> dict[str, _Vermerk]:
    """Kennung des Pfads -> Vermerk; Unlesbares entfällt."""
    try:
        daten = json.loads(str(_einstellungen().value(_SCHLUESSEL, "") or "{}"))
        eintraege = list(daten.items())
    except (AttributeError, ValueError, RecursionError):
        return {}
    ergebnis = {}
    for kennung, eintrag in eintraege:
        try:
            tag, stand, datei = eintrag
            ergebnis[kennung] = _Vermerk(datetime.date.fromisoformat(tag), str(stand), str(datei))
        except (TypeError, ValueError):
            continue
    return ergebnis


def _schreiben(vermerke: dict[str, _Vermerk]) -> None:
    neueste = sorted(vermerke.items(), key=lambda eintrag: eintrag[1].tag, reverse=True)[:_HOECHSTENS]
    _einstellungen().setValue(_SCHLUESSEL, json.dumps({k: [v.tag.isoformat(), v.stand, v.datei] for k, v in neueste}))


def merken(gesichert: dict[str, str], tag: datetime.date) -> None:
    """Vermerkt die Sicherung für alle Termine aus `gesichert` (db_sicherung.sicherung_erstellen)."""
    if gesichert:
        _schreiben({**_lesen(), **{_kennung(pfad): _Vermerk(tag, stand, _dateinummer(pfad))
                                   for pfad, stand in gesichert.items()}})


def vergessen(pfad: str) -> None:
    """Beim Anlegen und Löschen eines Termins: Der Vermerk gehört zu dem, der früher so hieß."""
    vermerke = _lesen()
    if vermerke.pop(_kennung(pfad), None) is not None:
        _schreiben(vermerke)
    kopien = _kopien_lesen()
    if kopien.pop(_kennung(pfad), None) is not None:
        _kopien_schreiben(kopien)


def _kopien_lesen() -> dict[str, list]:
    """Kennung des Pfads -> [Zeitpunkt, Kennnummer der Datei]."""
    try:
        daten = json.loads(str(_einstellungen().value(_SCHLUESSEL_KOPIEN, "") or "{}"))
    except (ValueError, RecursionError):
        return {}
    return daten if isinstance(daten, dict) else {}


def _kopien_schreiben(kopien: dict[str, list]) -> None:
    _einstellungen().setValue(_SCHLUESSEL_KOPIEN, json.dumps(dict(list(kopien.items())[-_HOECHSTENS:])))


def kopie_merken(pfad: str, zeit: datetime.datetime | None) -> None:
    """`pfad` ist eine Kopie aus einer Sicherung; `zeit`: von wann ihr Stand ist, None, wenn die Sicherung es nicht
    sagt."""
    kopien = _kopien_lesen()
    kopien.pop(_kennung(pfad), None)
    _kopien_schreiben({**kopien, _kennung(pfad): [zeit.isoformat(timespec="minutes") if zeit else "", _dateinummer(pfad)]})


def kopie_text(pfad: str | None) -> str:
    """„Kopie vom 09.01.2027, 14:20“, ohne bekannte Zeit „Kopie aus einer Sicherung“; "", wenn die Datei keine bekannte
    Kopie ist. Umbenannt, verschoben oder durch eine andere Datei ersetzt gilt die Angabe nicht mehr."""
    if not pfad:
        return ""
    try:
        zeit, datei = _kopien_lesen()[_kennung(pfad)]
        if not datei or datei != _dateinummer(pfad):
            return ""
        if zeit == "":
            return "Kopie aus einer Sicherung"
        return f"Kopie vom {datetime.datetime.fromisoformat(zeit):%d.%m.%Y, %H:%M}"
    except (KeyError, TypeError, ValueError):
        return ""


def _erledigte_lesen() -> list[str]:
    try:
        daten = json.loads(str(_einstellungen().value(_SCHLUESSEL_ERLEDIGT, "") or "[]"))
    except (ValueError, RecursionError):
        return []
    return [k for k in daten if isinstance(k, str)] if isinstance(daten, list) else []


def unterbrochen_erledigt(kopie) -> bool:
    """Ob das Startfenster auf diese Kopie (db_sicherung.UnterbrochenesErsetzen) nicht mehr hinweisen soll."""
    return _kennung(str(kopie)) in _erledigte_lesen()


def unterbrochen_erledigen(kopien) -> None:
    """Ausgeblendet oder übernommen. Ein neues abgebrochenes Wiederherstellen hat eine neue Kopie, dann kommt der Hinweis wieder."""
    neu = [_kennung(str(k)) for k in kopien]
    _einstellungen().setValue(_SCHLUESSEL_ERLEDIGT, json.dumps([*(k for k in _erledigte_lesen() if k not in neu), *neu][-_HOECHSTENS:]))


def mit_vermerk(conn, veranstaltung: dict | None) -> dict | None:
    """`veranstaltung` mit dem passenden Vermerk der Sicherung, nur zum Anzeigen. Es gilt der Vermerk, dessen Daten
    dem jetzigen Termin entsprechen, sonst der neuere. So zählt auch eine ältere Sicherung wieder, wenn der Termin
    daraus zurückgeholt wurde. Der Vermerk einer anderen Datei gleichen Namens zählt nur bei gleichem Stand."""
    if veranstaltung is None or not isinstance(conn, sqlite3.Connection):
        return veranstaltung
    pfad = next((zeile[2] for zeile in conn.execute("PRAGMA database_list") if zeile[1] == "main"), "")
    eintrag = _lesen().get(_kennung(pfad)) if pfad else None
    if eintrag is None:
        return veranstaltung
    ausdrucke = checkliste.ausdrucke_lesen(veranstaltung)
    in_datei = (ausdrucke.get("sicherung") or datetime.date.min, checkliste.sicherung_stand(veranstaltung) or "")
    dieselbe = bool(eintrag.datei) and eintrag.datei == _dateinummer(pfad)
    if in_datei[1] != eintrag.stand or not dieselbe:
        jetzt = termin_stand(conn)
        if not dieselbe and eintrag.stand != jetzt:
            return veranstaltung
        if (in_datei[1] == jetzt, in_datei[0]) >= (eintrag.stand == jetzt, eintrag.tag):
            return veranstaltung
    elif in_datei[0] >= eintrag.tag:
        return veranstaltung
    return {**veranstaltung,
            "ausdrucke": checkliste.ausdrucke_als_text({**ausdrucke, "sicherung": eintrag.tag}, eintrag.stand)}
