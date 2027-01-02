"""Test-Hilfe für die aufgeteilte Datenschicht (nur für Tests, wird nicht ausgeliefert).

Seit 11.11.2026 liegt der Code von db.py in den Schichtmodulen db_verbindung, db_stamm,
db_ergebnisse, db_zeitplan, db_disqualifikation, db_termine, db_web, db_web_basis und db_sync; db.py ist nur
noch eine Fassade.
Ein Aufruf innerhalb der Datenschicht schlägt den Namen im Modul nach, in dem er steht
(oder in das er importiert wurde). Ein `patch("db.NAME")` auf die Fassade erreicht ihn deshalb
nicht. `patch_db` ersetzt den Namen in der Fassade und in jedem Schichtmodul, das ihn hat.
"""

from __future__ import annotations

import contextlib
import importlib
import pathlib
import struct
from unittest import mock


def journal_mit_verweis_schreiben(termin_pfad, ziel) -> pathlib.Path:
    """Schreibt neben `termin_pfad` ein Rücksprung-Journal („-journal“) mit Verweis auf die weitere
    Datei `ziel` (Sicherheitskorrektur D-2; Aufbau siehe db_verbindung). Liefert den Journal-Pfad."""
    kennung = bytes.fromhex("d9d505f920a163d7")
    name = str(ziel).encode()
    kopf = kennung + struct.pack(">IIIII", 0, 0, 1, 512, 4096)
    kopf += b"\0" * (512 - len(kopf))
    journal = pathlib.Path(f"{termin_pfad}-journal")
    journal.write_bytes(kopf + name + struct.pack(">II", len(name), sum(name) & 0xFFFFFFFF) + kennung)
    return journal


MODULE = (
    "db", "db_verbindung", "db_stamm", "db_ergebnisse", "db_zeitplan", "db_disqualifikation",
    "db_termine", "db_web", "db_web_basis", "db_sync",
)


class patch_db:  # noqa: N801 - heißt wie mock.patch
    """Wie `mock.patch("db.NAME", new, **kwargs)`, aber in allen Datenschicht-Modulen, die den Namen
    haben. Als Kontextmanager (`with patch_db(...) as ersatz`) oder mit start()/stop() benutzbar;
    der Ersatz ist wie bei `mock.patch` ein MagicMock mit `kwargs`, wenn `new` fehlt."""

    _module = MODULE

    def __init__(self, name: str, new=mock.DEFAULT, **kwargs):
        self._name = name
        self._new = mock.MagicMock(**kwargs) if new is mock.DEFAULT else new
        self._stapel: contextlib.ExitStack | None = None

    def start(self):
        stapel = contextlib.ExitStack()
        gefunden = False
        for modulname in self._module:
            modul = importlib.import_module(modulname)
            if hasattr(modul, self._name):
                stapel.enter_context(mock.patch.object(modul, self._name, self._new))
                gefunden = True
        if not gefunden:
            stapel.close()
            raise AttributeError(f"{self._name} gibt es in keinem der Module {self._module}")
        self._stapel = stapel
        return self._new

    def stop(self) -> None:
        if self._stapel is not None:
            self._stapel.close()
            self._stapel = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *_exc) -> None:
        self.stop()


class patch_web(patch_db):  # noqa: N801
    """Dasselbe für die Module der Web-Version (app_web_*.py, seit 02.01.2027 aufgeteilt)."""

    _module = tuple(f"app_web_{teil}" for teil in ("regeln", "basis", "ablauf", "eingabe", "verwaltung", "api"))
