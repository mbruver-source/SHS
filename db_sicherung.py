"""Datensicherung: Export/Import aller Termin-Dateien als ZIP, optional passwortgeschützt.

Aus db.py ausgelagert (Codex-Architekturprüfung 27.09.2026). Baut auf db auf
(termine_ordner); db selbst importiert dieses Modul nicht, damit kein Ringimport entsteht.

Nutzt pyzipper (reines Python, keine kompilierten Zusatzabhängigkeiten) statt des
eingebauten zipfile-Moduls, da zipfile zwar passwortgeschützte ZIPs LESEN, aber keine
mit echter (AES-256-)Verschlüsselung SCHREIBEN kann. Ein Backup ohne Passwort wird
trotzdem mit dem einfacheren, garantiert überall (z.B. Windows-Explorer) kompatiblen
zipfile-Modul erzeugt.
"""

from __future__ import annotations

import bz2
import datetime
import errno
import glob
import hashlib
import json
import lzma
import os
import re
import shutil
import sqlite3
import struct
import tempfile
import zipfile
import zlib
from collections.abc import Callable, Collection, Iterator
from contextlib import ExitStack, closing, contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path

import pyzipper

import checkliste
from db import (
    JOURNAL_VERWEIS_TEXT,
    berechne_auswertung,
    datum_anzeige,
    get_veranstaltung,
    journal_hat_verweis,
    kurzer_text,
    lesen_begrenzen,
    list_teilnehmer,
    oeffne_termin_lesend,
    pruefe_journal_ohne_verweis,
    pruefe_ohne_fremdobjekte,
    pruefe_termin_aufbau,
    speichere_ausdrucke,
    starts_zuordnen,
    termin_lesend_pruefen,
    TERMIN_GROESSE_GRENZE,
    termin_stand,
    termine_ordner,
)


class PasswortFalschError(Exception):
    """Ein Sicherungs-ZIP ist passwortgeschützt und das angegebene Passwort fehlt oder
    ist falsch (siehe sicherung_inhalt()/sicherung_wiederherstellen())."""


class AufhebenFehlgeschlagenError(Exception):
    """Vom vorhandenen Termin `ziel` ließ sich vor dem Überschreiben keine Kopie anlegen. Es ist nichts geändert."""

    def __init__(self, ziel: str, ursache: BaseException):
        super().__init__(f"{ziel}: {ursache}")
        self.ziel = ziel
        self.ursache = ursache


class NichtsErsetztError(PermissionError):
    """Der erste Termin ließ sich nicht ersetzen, vermutlich weil er anderswo geöffnet ist. Geprüft: Es ist nichts geändert."""

    def __init__(self, ziel: str, ursache: PermissionError):
        super().__init__(*ursache.args)
        self.ziel = ziel
        self.ursache = ursache


class TeilweiseWiederhergestelltError(Exception):
    """Das Wiederherstellen ist abgebrochen, nachdem bereits einzelne Termin-Dateien
    ersetzt wurden. `geschrieben` nennt diese Zieldateinamen, `ursache` den eigentlichen
    Fehler (QS-Prüfung 07.10.2026, Befund 3: vorher ging die Liste mit der Ausnahme
    verloren und die Meldung klang, als sei nichts passiert)."""

    def __init__(self, geschrieben: list[str], ursache: BaseException):
        self.geschrieben = list(geschrieben)
        self.ursache = ursache
        super().__init__(
            f"{ursache}\n\nBereits wiederhergestellt (vorheriger Stand ersetzt): "
            + ", ".join(self.geschrieben)
        )


# Sicherheitsprüfung 03.10.2026, S-8: Obergrenzen für Sicherungs-ZIPs. Ein präpariertes
# ZIP hätte sonst mit wenigen KB beim Entpacken Gigabytes erzeugen können ("ZIP-Bombe").
# Großzügig gewählt - ein Termin ist typischerweise unter 1 MB groß.
_MAX_ZIP_EINTRAEGE = 500
_MAX_DATEIGROESSE = 200 * 1024 * 1024  # je Termin-Datei
_MAX_GESAMTGROESSE = 1024 * 1024 * 1024  # alle Termin-Dateien zusammen

# S-8: Unter Windows reservierte Gerätenamen - "CON.sqlite" o. Ä. würde nicht als Datei,
# sondern auf ein Gerät geschrieben.
_WINDOWS_GERAETENAMEN = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
# D-4: hochgestellte Ziffern gelten unter Windows bei COM/LPT ebenfalls als Gerätename.
_HOCHZIFFERN = str.maketrans({chr(0xB9): "1", chr(0xB2): "2", chr(0xB3): "3"})


def _zip_grenzen_pruefen(zf) -> None:
    """S-8: Wirft ValueError, wenn das ZIP zu viele Einträge hat oder eine Termin-Datei
    bzw. alle zusammen ausgepackt die Obergrenzen überschreiten. Maßgeblich ist die im
    ZIP angegebene Originalgröße; das Lesen selbst begrenzt _lesen_begrenzt (D-3)."""
    eintraege = zf.infolist()
    if len(eintraege) > _MAX_ZIP_EINTRAEGE:
        raise ValueError(
            f"Die Sicherung enthält mehr als {_MAX_ZIP_EINTRAEGE} Einträge - das ist keine "
            "mit diesem Programm erstellte Sicherung."
        )
    gesamt = 0
    for info in eintraege:
        if info.file_size > _MAX_DATEIGROESSE:
            raise ValueError(
                f"Die Datei „{kurzer_text(info.filename, 80)}“ in der Sicherung ist ausgepackt größer als "
                f"{_MAX_DATEIGROESSE // (1024 * 1024)} MB - das ist keine gültige Termin-Datei."
            )
        gesamt += info.file_size
    if gesamt > _MAX_GESAMTGROESSE:
        raise ValueError(
            f"Die Sicherung ist ausgepackt größer als {_MAX_GESAMTGROESSE // (1024 * 1024 * 1024)} GB "
            "- das ist keine mit diesem Programm erstellte Sicherung."
        )


class _BegrenzterEntpacker:
    """Ersatz für den Entpacker eines LZMA- oder BZIP2-Eintrags (Sicherheitskorrektur D-3): zipfile
    entpackt diese Verfahren ohne Obergrenze je Aufruf, ein winziger Datenstrom könnte sonst auf
    einmal Gigabyte erzeugen. Dieser Ersatz entpackt in kleinen Schritten und bricht mit ValueError ab,
    sobald die Gesamtgröße die Grenze überschreitet."""

    _SCHRITT = 1024 * 1024  # höchstens so viel Ausgabe je Schritt (BZIP2)
    _EINGABE = 256  # so viele komprimierte Bytes je Schritt (LZMA, dessen Entpacker keine Grenze kennt)

    def __init__(self, entpacker, grenze: int, name: str):
        self._entpacker = entpacker
        self._grenze = grenze
        self._name = name
        self._gesamt = 0

    @property
    def eof(self) -> bool:
        return self._entpacker.eof

    def _melden(self, menge: int) -> None:
        self._gesamt += menge
        if self._gesamt > self._grenze:
            raise ValueError(
                f"Die Datei „{kurzer_text(self._name, 80)}“ in der Sicherung ist größer als angegeben - "
                "die Sicherung ist beschädigt oder stammt nicht von diesem Programm."
            )

    def decompress(self, data: bytes) -> bytes:
        teile = []
        if isinstance(self._entpacker, bz2.BZ2Decompressor):
            rest = data
            while True:
                teil = self._entpacker.decompress(rest, max_length=self._SCHRITT)
                rest = b""
                if teil:
                    self._melden(len(teil))
                    teile.append(teil)
                if self._entpacker.eof or self._entpacker.needs_input:
                    break
        else:
            for anfang in range(0, len(data), self._EINGABE):
                if self._entpacker.eof:
                    break  # Füllbytes hinter dem Datenstrom verwerfen (der Entpacker würde sonst EOFError werfen)
                teil = self._entpacker.decompress(data[anfang:anfang + self._EINGABE])
                if teil:
                    self._melden(len(teil))
                    teile.append(teil)
        return b"".join(teile)


#: Womit zipfile und pyzipper an verfälschten Angaben im ZIP scheitern, ohne sie selbst als Schaden zu melden.
_ZIP_ANGABEN_FALSCH = (EOFError, struct.error, AttributeError, KeyError, IndexError, TypeError)


@contextmanager
def _zip_schaden_melden() -> Iterator[None]:
    """Übersetzt beim Öffnen und Lesen eines ZIPs Folgefehler verfälschter Angaben in den ValueError „beschädigt“. Ein OSError bleibt
    einer (Datei fehlt, kein Zugriff). Nur EINVAL ohne Dateinamen ist mehrdeutig: Es kommt bei einer unmöglichen Stelle in der
    Datei, unter Windows aber auch, wenn das Laufwerk weg ist. Die Meldung nennt dann beides."""
    try:
        yield
    except _ZIP_ANGABEN_FALSCH as exc:
        raise ValueError(_BESCHAEDIGT.format(f"{type(exc).__name__} {exc}".strip())) from exc
    except OSError as exc:
        if exc.errno != errno.EINVAL or exc.filename is not None:
            raise
        raise ValueError("Die Sicherung lässt sich nicht lesen: Sie ist beschädigt, oder das Laufwerk mit der Datei ist nicht mehr "
                         f"erreichbar.\n\nTechnische Angabe: {exc.strerror}") from exc


def _lesen_begrenzt(zf, name: str) -> bytes:
    """Inhalt des Eintrags `name`; ein Schaden im ZIP wird ValueError, ein fehlender Eintrag bleibt KeyError."""
    info = zf.getinfo(name)
    with _zip_schaden_melden():
        return _eintrag_lesen(zf, info)


def _eintrag_lesen(zf, info) -> bytes:
    """Liest den ZIP-Eintrag `info` blockweise und bricht mit ValueError ab, sobald mehr Bytes
    kommen, als das ZIP-Verzeichnis angibt (höchstens _MAX_DATEIGROESSE). Ein Eintrag mit zu kleiner
    Größenangabe wird so nie vollständig entpackt (Sicherheitskorrektur D-3); `zf.read` hätte
    erst den ganzen Datenstrom entpackt und danach gekürzt. Bei LZMA und BZIP2 begrenzt
    _BegrenzterEntpacker die Ausgabe je Schritt (zipfile selbst kennt dort keine Grenze)."""
    name = info.filename
    grenze = min(info.file_size, _MAX_DATEIGROESSE)
    teile = []
    gelesen = 0
    with zf.open(info) as quelle:
        if info.compress_type in (zipfile.ZIP_LZMA, zipfile.ZIP_BZIP2) and hasattr(quelle, "_decompressor"):
            quelle._decompressor = _BegrenzterEntpacker(quelle._decompressor, grenze, name)
        while True:
            block = quelle.read(1024 * 1024)
            if not block:
                break
            gelesen += len(block)
            if gelesen > grenze:
                raise ValueError(
                    f"Die Datei „{kurzer_text(name, 80)}“ in der Sicherung ist größer als angegeben - "
                    "die Sicherung ist beschädigt oder stammt nicht von diesem Programm."
                )
            teile.append(block)
    return b"".join(teile)


def _ist_sicherer_dateiname(name: str) -> bool:
    """Prüft, ob `name` ein "flacher" Dateiname ohne Pfadanteile ist - also ohne '/'
    oder '\\\\' und ohne '..'-Segmente. sicherung_erstellen() schreibt ZIP-Einträge
    immer nur mit ihrem reinen Dateinamen (arcname=datei.name, siehe dort), ein
    legitimes, von dieser App selbst erstelltes Backup enthält also nie etwas anderes.

    QS-Review (19./20.09., Path Traversal beim Backup-Import): Ohne diese Prüfung wurde
    ein ZIP-Eintragsname wie '../../irgendwas/wichtig.sqlite' unverändert als Zielname für
    os.replace() in sicherung_wiederherstellen() übernommen - ein präpariertes (nicht
    selbst erstelltes) Sicherungs-ZIP hätte damit beim "Wiederherstellen" eine Datei
    AUSSERHALB des Termine-Ordners schreiben/überschreiben können. Da ein solcher Name nie
    mit einer vorhandenen Termin-Datei im Zielordner übereinstimmt, wurde dabei sogar der
    Konflikt-Dialog übersprungen (Behandlung wie "neuer Termin", stiller
    Überschreibversuch). Wird sowohl in sicherung_inhalt() angewendet (unsichere Einträge
    tauchen erst gar nicht in der dem Nutzer angezeigten Liste auf) als auch sicherheitshalber
    nochmal in sicherung_wiederherstellen() direkt vor dem Schreiben geprüft."""
    if not name or name != os.path.basename(name):
        return False
    if len(name) > _MAX_DATEINAME_LAENGE:  # beim Wiederherstellen kommen Vorsatz und Endung der temporären Datei dazu
        return False
    if "\\" in name or ".." in Path(name).parts:
        return False
    # Punkt oder Leerzeichen am Ende streicht Windows still weg (Sicherheitskorrektur D-4).
    if name != name.rstrip(" ."):
        return False
    # S-8: Windows-Gerätenamen (auch mit Endung oder Leerzeichen vor dem Punkt; D-4: auch mit
    # hochgestellten Ziffern bei COM/LPT).
    if name.split(".")[0].rstrip(" ").upper().translate(_HOCHZIFFERN) in _WINDOWS_GERAETENAMEN:
        return False
    # Desktop-Prüfung 14.10.2026 (Teil 7 Nr. 10): unter Windows ungültige Zeichen und
    # Steuerzeichen ablehnen.
    if any(zeichen in _UNGUELTIGE_ZEICHEN or ord(zeichen) < 32 for zeichen in name):
        return False
    return True


_UNGUELTIGE_ZEICHEN = frozenset(':*?"<>|')
_MAX_DATEINAME_LAENGE = 200


def eindeutigen_dateinamen_finden(
    ordner: Path, gewuenschter_name: str, bereits_vergeben: set[str] | frozenset[str] = frozenset()
) -> str:
    """Hängt bei einem im Ordner bereits vergebenen Dateinamen einen Zähler an (z.B.
    'Termin (2).sqlite'), bis ein noch freier Name gefunden ist - für die Option "als
    Kopie importieren" beim Wiederherstellen einer Sicherung (siehe
    desktop_dialoge_termin._wiederherstellungsziele_planen).

    `bereits_vergeben`: Namen, die noch nicht auf der Platte liegen, aber im selben
    Vorgang schon als Ziel eingeplant sind (Codeprüfung 22.09., G5: enthielt eine
    Sicherung "A.sqlite" und "A (2).sqlite", landeten sonst beide auf "A (2).sqlite" und
    einer überschrieb still den anderen). Siehe auch Sicherheitskorrektur Q-1
    (07.10.2026), Details folgen."""
    ordner = Path(ordner)
    vergeben = {n.casefold() for n in bereits_vergeben}

    def belegt(name: str) -> bool:
        return name.casefold() in vergeben or (ordner / name).exists()

    if not belegt(gewuenschter_name):
        return gewuenschter_name
    ziel = Path(gewuenschter_name)
    stamm, endung = ziel.stem, ziel.suffix
    zaehler = 2
    while belegt(f"{stamm} ({zaehler}){endung}"):
        zaehler += 1
    return f"{stamm} ({zaehler}){endung}"


# Endung der Rücksprung-Datei (Rollback-Journal) neben einer Termin-Datei.
_JOURNAL_ENDUNG = "-journal"
# Was sonst noch neben einer Termin-Datei liegen kann: Eine fremde Datei im WAL-Modus hat ihre letzten Änderungen in „-wal“.
_WAL_ENDUNGEN = ("-wal", "-shm")


def _sicherung_in_kopie_vermerken(kopie: sqlite3.Connection) -> str | None:
    """Vermerkt die Sicherung schon in der Kopie, die ins ZIP kommt: Ein wiederhergestellter Termin weiß so, von
    wann seine Sicherung ist, und der Überblick erinnert erst nach einer Änderung wieder. Der Termin selbst bleibt
    unberührt. Klappt es nicht (z. B. Datei aus einer Programmversion ohne den Vermerk), geht die Kopie
    unverändert ins ZIP. Es gelten Arbeitsgrenze und Aufbauprüfung wie in der Terminübersicht.
    Liefert die Prüfsumme der gesicherten Daten (termin_stand), auch wenn nur das Vermerken nicht geht; sonst None."""
    stand = None
    try:
        lesen_begrenzen(kopie)
        pruefe_termin_aufbau(kopie)
        pruefe_ohne_fremdobjekte(kopie)
        kopie.row_factory = sqlite3.Row
        stand = termin_stand(kopie)
        ausdrucke = {**checkliste.ausdrucke_lesen(get_veranstaltung(kopie)), "sicherung": datetime.date.today()}
        speichere_ausdrucke(kopie, checkliste.ausdrucke_als_text(ausdrucke, stand))
    except Exception:  # noqa: BLE001 - der Vermerk darf die Sicherung nie verhindern
        kopie.set_progress_handler(None, 0)  # vor dem Zurückrollen, sonst bräche auch das ab
        kopie.rollback()
    finally:
        kopie.set_progress_handler(None, 0)
    return stand


def _momentaufnahme(pfad: Path, staende: list[str] | None = None) -> bytes | None:
    """Stimmiger Stand einer Termin-Datei über die SQLite-Sicherungsfunktion (offene Punkte
    O1, Marco 18.10.2026): Die Quelle wird nur lesend geöffnet, der Stand landet in einer
    Datenbank im Arbeitsspeicher und wird von dort als Bytes geliefert - eine gerade
    laufende, nicht abgeschlossene Schreibtransaktion (z. B. einer zweiten
    Programminstanz) ist nicht enthalten, und es entsteht keine Temp-Datei mit
    Personendaten. None, wenn sich die Datei so nicht lesen lässt (beschädigt, keine
    SQLite-Datei, liegengebliebenes Journal, das nur schreibend zurückgespielt werden
    könnte, gerade von einer anderen Verbindung gesperrt) - dann sichert der Aufrufer die
    Datei roh.

    Die Lesesperre wird vorher mit einer eigenen Abfrage geholt: Connection.backup()
    wiederholt bei einer gesperrten Quelle sonst endlos, und die Sicherung hinge, solange
    eine andere Instanz (oder die eigene Verbindung) schreibt. So gilt die übliche Wartezeit
    der Verbindung, danach kommt ein Fehler und damit die Rohsicherung. Ausnahme: eine fremde
    Datei im WAL-Modus ohne "-wal" öffnet oeffne_termin_lesend mit immutable=1, dann ohne
    Sperre (siehe dort).

    staende: Mit einer Liste wird die Sicherung in der Kopie vermerkt und deren Prüfsumme angehängt, wenn sie sich
    bestimmen lässt (siehe _sicherung_in_kopie_vermerken)."""
    try:
        quelle = oeffne_termin_lesend(pfad)
    except sqlite3.Error:
        return None
    try:
        quelle.execute("BEGIN")
        quelle.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
        ziel = sqlite3.connect(":memory:")
        try:
            quelle.backup(ziel)
            stand = None
            if staende is not None and os.path.getsize(pfad) <= TERMIN_GROESSE_GRENZE:
                stand = _sicherung_in_kopie_vermerken(ziel)
            daten = ziel.serialize()
            if stand:
                staende.append(stand)
            return daten
        finally:
            ziel.close()
    except (sqlite3.Error, MemoryError):
        # Auch zu wenig Arbeitsspeicher für die Momentaufnahme: dann eben roh (streamend).
        return None
    finally:
        quelle.close()


AUTO_SICHERUNG_BEHALTEN = 10
AUTO_SICHERUNG_MINDESTABSTAND_SEKUNDEN = 600
# Kopien „vor dem Löschen“ (Marco 12.11.2026) liegen getrennt von den normalen: eigener Namensteil,
# eigene Rotation. So verdrängt normales Starten und Beenden nie eine Kopie mit einem Gelöschten.
AUTO_SICHERUNG_LOESCHEN_BEHALTEN = 5
AUTO_SICHERUNG_LOESCHEN_ENDUNG = "_vor-Loeschen"
# Der Stand eines Termins, bevor ihn „Sicherung wiederherstellen…“ überschreibt (28.12.2026): ebenfalls getrennt.
AUTO_SICHERUNG_ERSETZT_BEHALTEN = 5
AUTO_SICHERUNG_ERSETZT_ENDUNG = "_vor-Ueberschreiben"
_ZEITSTEMPEL = "%Y-%m-%d_%H%M%S"


_AUTO_SICHERUNG_NAME = "Auto-Sicherung"


def auto_sicherung_ordner() -> Path:
    """Ordner der automatischen Kopien (Marco 10.11.2026): neben, nicht in „Termine“, damit
    weder die Terminübersicht noch die ZIP-Sicherung sie als Termine ansehen."""
    return termine_ordner().parent / _AUTO_SICHERUNG_NAME


def auto_sicherung_erstellen(
    conn, termin_pfad: str, ordner: Path | None = None, behalten: int | None = None,
    mindestabstand_sekunden: int = AUTO_SICHERUNG_MINDESTABSTAND_SEKUNDEN, jetzt=None,
    vor_loeschen: bool = False,
) -> str | None:
    """Legt eine Kopie des geöffneten Termins ab (SQLite-Sicherungsfunktion, konsistent auch bei
    offener Verbindung) und behält je Termin nur die letzten `behalten`. Liegt die letzte Kopie
    noch keine `mindestabstand_sekunden` zurück, passiert nichts. Gibt den Pfad der neuen Kopie
    zurück, sonst None. Fehler (Datenträger voll, Termin auf USB-Stick abgezogen …) stören nie
    die Arbeit: sie ergeben None.

    `vor_loeschen`: Kopie unmittelbar vor dem Löschen von Teilnehmern, getrennt von den normalen
    Kopien (eigene Endung, eigene Rotation, Standard 5). Liegt die letzte solche Kopie noch keine
    `mindestabstand_sekunden` zurück, entfällt die neue: die ältere enthält alle damals vorhandenen
    Teilnehmer (nicht aber seither neu angelegte oder geänderte Ergebnisse) und würde sonst durch
    Serien von Löschungen verdrängt. `behalten` None = 10 bzw. bei `vor_loeschen` 5."""
    if not hasattr(conn, "backup") or not termin_pfad:
        return None  # z. B. PostgreSQL: dort sichert der Datenbankserver
    jetzt = jetzt or datetime.datetime.now()
    name = _kopien_name(Path(termin_pfad).stem)
    endung = AUTO_SICHERUNG_LOESCHEN_ENDUNG if vor_loeschen else ""
    if behalten is None:
        behalten = AUTO_SICHERUNG_LOESCHEN_BEHALTEN if vor_loeschen else AUTO_SICHERUNG_BEHALTEN
    try:
        ordner = ordner or auto_sicherung_ordner()
        ordner.mkdir(parents=True, exist_ok=True)
        # Klammern im Terminnamen sind keine Platzhalter; das Muster der normalen Kopien passt nicht
        # auf die „vor dem Löschen“ (dort steht die Endung vor „.sqlite“) und umgekehrt.
        muster = f"{glob.escape(name)}_????-??-??_??????{endung}.sqlite"
        vorhandene = sorted(ordner.glob(muster))
        if vorhandene and mindestabstand_sekunden > 0:
            letzte = datetime.datetime.fromtimestamp(vorhandene[-1].stat().st_mtime)
            if 0 <= (jetzt - letzte).total_seconds() < mindestabstand_sekunden:
                return None
        ziel = ordner / f"{name}_{jetzt.strftime('%Y-%m-%d_%H%M%S')}{endung}.sqlite"
        kopie = sqlite3.connect(str(ziel))
        try:
            conn.backup(kopie)
        except BaseException:
            kopie.close()
            with suppress(OSError):
                ziel.unlink()  # keine halbe Datei als "letzte Kopie" liegen lassen
            raise
        else:
            kopie.close()
        for alt in sorted(ordner.glob(muster))[:-max(behalten, 1)]:
            with suppress(OSError):
                alt.unlink()
        return str(ziel)
    except (OSError, sqlite3.Error):
        return None


def _dateien_entfernen(kopie: Path) -> None:
    """Entfernt eine Kopie samt Begleitdateien; Fehler stören nicht."""
    for endung in ("", _JOURNAL_ENDUNG, *_WAL_ENDUNGEN):
        with suppress(OSError):
            os.remove(f"{kopie}{endung}")


def _roh_kopieren(quelle: Path, ziel: Path) -> None:
    """Kopiert die Datei samt „-journal“ und „-wal“ Byte für Byte und spielt offene Änderungen danach nur in der Kopie
    ein. Gelingt das nicht, bleiben die Begleitdateien neben ihr liegen."""
    for endung in ("", _JOURNAL_ENDUNG, "-wal"):
        von = Path(f"{quelle}{endung}")
        if endung and not von.exists():
            continue
        with open(von, "rb") as lesen, open(f"{ziel}{endung}", "xb") as schreiben:
            shutil.copyfileobj(lesen, schreiben)
            schreiben.flush()
            os.fsync(schreiben.fileno())
    with suppress(sqlite3.Error, OSError):
        pruefe_journal_ohne_verweis(ziel)  # D-2
        with closing(sqlite3.connect(str(ziel))) as conn:
            conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()


def _stand_kopieren(quelle: Path, ziel: Path) -> None:
    """Kopiert einen Termin samt noch nicht übernommener Änderungen nach `ziel`, das es noch nicht geben darf (FileExistsError).
    Eine gerade gesperrte Datei wird nicht kopiert, dort könnten Änderungen fehlen. Nach einem Fehler bleibt nichts Halbes."""
    open(ziel, "xb").close()
    try:
        try:
            with closing(oeffne_termin_lesend(quelle)) as von:
                von.execute("BEGIN")  # Lesesperre mit der üblichen Wartezeit, siehe _momentaufnahme
                von.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
                with closing(sqlite3.connect(str(ziel))) as nach:
                    von.backup(nach)
        except sqlite3.Error as exc:
            if (getattr(exc, "sqlite_errorcode", None) or 0) & 0xFF in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            _dateien_entfernen(ziel)
            _roh_kopieren(quelle, ziel)  # beschädigt oder mit offenem Journal
    except BaseException:
        _dateien_entfernen(ziel)
        raise


def dateistand(pfad) -> tuple[tuple[int, int] | None, ...]:
    """Größe und Änderungszeit, auch der Dateien mit noch nicht übernommenen Änderungen. Daran fällt eine Änderung auf."""
    def stand(datei: str) -> tuple[int, int] | None:
        try:
            angaben = os.stat(datei)
        except OSError:
            return None
        return angaben.st_size, angaben.st_mtime_ns

    return tuple(stand(f"{pfad}{endung}") for endung in ("", _JOURNAL_ENDUNG, "-wal"))


def _vor_ueberschreiben_aufheben(termin: Path, ordner: Path) -> Path:
    """Hebt `termin` samt noch nicht übernommener Änderungen als Kopie in `ordner` auf. Anders als bei
    auto_sicherung_erstellen ist ein Fehler hier einer: Ohne Kopie wird nichts überschrieben."""
    ordner.mkdir(parents=True, exist_ok=True)
    name, zeit = _kopien_name(termin.stem), datetime.datetime.now()
    while (ziel := ordner / f"{name}_{zeit.strftime(_ZEITSTEMPEL)}{AUTO_SICHERUNG_ERSETZT_ENDUNG}.sqlite").exists():
        zeit += datetime.timedelta(seconds=1)
    _stand_kopieren(termin, ziel)
    try:
        # An der Zeit erkennt _aufgehobene_aufraeumen, ob sie danach geändert wurde, am Bruchteil der Sekunde (Mikrosekunden) die
        # wievielte sie ist: Auf Datum und Uhrzeit ist dafür kein Verlass, die Uhr kann falsch gehen.
        nummer = min(1 + max((nr for nr, _d in _unveraenderte_aufgehobene(ordner, name) if _d != ziel), default=0), 999_999)
        os.utime(ziel, ns=(int(zeit.timestamp()) * 10**9 + nummer * 1000,) * 2)
    except BaseException:
        _dateien_entfernen(ziel)
        raise
    return ziel


def _unveraenderte_aufgehobene(ordner: Path, name: str) -> list[tuple[int, Path]]:
    """Die Kopien vor dem Überschreiben, mit denen niemand weitergearbeitet hat, je mit ihrer laufenden Nummer; die zuletzt
    angelegte zuerst."""
    endung = f"{AUTO_SICHERUNG_ERSETZT_ENDUNG}.sqlite"
    gefunden = []
    for datei in ordner.glob(f"{glob.escape(name)}_????-??-??_??????{endung}"):
        with suppress(OSError, ValueError, OverflowError):
            angelegt = datetime.datetime.strptime(datei.name.removesuffix(endung)[len(name) + 1:], _ZEITSTEMPEL)
            zeit = datei.stat().st_mtime_ns
            if abs(zeit / 10**9 - angelegt.timestamp()) < 3:  # FAT-Sticks runden auf 2 Sekunden
                gefunden.append((zeit % 10**9 // 1000, datei))
    return sorted(gefunden, key=lambda e: (e[0], e[1].name), reverse=True)


#: Reine Vermerke zum Stand im Web (web_beleg, db_web_basis). Die Berichte über das Geholte (web_bericht…) gehören nicht dazu: Darin
#: steht, was das Holen ersetzt hat.
_WEB_VERMERKE = {b"geholt_belege", b"veroeffentlichte_starter", b"web_basis", b"web_upload", b"web_eigen"}


def _ohne_sicherungstag(wert):
    """Spalte veranstaltung.ausdrucke ohne die letzte Datensicherung; Unlesbares unverändert."""
    try:
        daten = json.loads(wert[1])
        rest = {k: w for k, w in daten.items() if k not in ("sicherung", checkliste.SICHERUNG_STAND)}
    except (AttributeError, TypeError, ValueError, RecursionError):
        return wert
    return json.dumps(rest, sort_keys=True) if rest else None


def _inhalt_abdruck(kopie: Path) -> str | None:
    """Prüfsumme über den Inhalt der Datei: jede Tabelle, auch die Haken der Checkliste und Unbekanntes, nur nicht die Vermerke zum
    Stand im Web und zur letzten Datensicherung. None, wenn sie nicht feststeht. Gelesen wird im Arbeitsspeicher, die Datei
    bleibt unberührt."""
    try:
        if any(os.path.exists(f"{kopie}{e}") for e in (_JOURNAL_ENDUNG, "-wal")) or kopie.stat().st_size > TERMIN_GROESSE_GRENZE:
            return None
        daten = kopie.read_bytes()
    except (OSError, MemoryError):
        return None
    summe = hashlib.sha256()
    try:
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.text_factory = lambda b: ("Text", b)  # auch ungültige Zeichen; und nie gleich einem Binärwert
            conn.deserialize(daten)
            lesen_begrenzen(conn)
            aufbau = [zeile[:3] for zeile in conn.execute(
                "SELECT type, CAST(name AS BLOB), sql, CAST(tbl_name AS BLOB) FROM sqlite_master ORDER BY type, name")
                if zeile[3] not in _WEB_VERMERKE]
            summe.update(repr(aufbau).encode())
            for art, name, _sql in aufbau:
                if art[1] == b"table":
                    abfrage = conn.execute('SELECT * FROM "' + name.decode().replace('"', '""') + '"')
                    zeilen = abfrage.fetchall()
                    if name == b"veranstaltung":
                        spalten = [s[0] for s in abfrage.description]
                        zeilen = [tuple(_ohne_sicherungstag(w) if s == "ausdrucke" else w for s, w in zip(spalten, z)) for z in zeilen]
                    summe.update(repr((name, sorted(map(repr, zeilen)))).encode())
        return summe.hexdigest()
    except (sqlite3.Error, MemoryError, ValueError, OverflowError):
        return "Bytes " + hashlib.sha256(daten).hexdigest()


def _aufgehobene_aufraeumen(kopie: Path, neue: Collection[Path]) -> None:
    """Behält je Termin die zuletzt angelegten Kopien vor dem Überschreiben. Von inhaltlich gleichen bleibt nur die jüngste, damit
    wiederholtes Zurückholen den eigenen Stand nicht verdrängt. Die gerade angelegten bleiben immer, ebenso eine danach
    geänderte: Mit ihr hat jemand weitergearbeitet."""
    name = kopie.name.removesuffix(f"{AUTO_SICHERUNG_ERSETZT_ENDUNG}.sqlite")[:-len("_JJJJ-MM-TT_HHMMSS")]
    behalten, inhalte = 0, set()
    with suppress(OSError):
        for _nummer, datei in _unveraenderte_aufgehobene(kopie.parent, name):
            inhalt = _inhalt_abdruck(datei)
            if datei not in neue and (behalten >= AUTO_SICHERUNG_ERSETZT_BEHALTEN or inhalt is not None and inhalt in inhalte):
                _dateien_entfernen(datei)
                continue
            behalten += 1
            inhalte.add(inhalt)


def auto_sicherungen_zu_termin(termin_pfad: str, ordner: Path | None = None,
                               auch_ersetzte: bool = False) -> list[tuple[Path, datetime.datetime]]:
    """Die automatischen Kopien eines Termins (Marco 12.11.2026, Teilnehmer aus der Sicherung
    zurückholen), normale und „vor dem Löschen“ gemischt: (Pfad, Zeitpunkt aus dem Dateinamen),
    neueste zuerst. Leer, wenn der Ordner fehlt oder nichts passt. Welche Art eine Kopie ist,
    sagt `ist_loeschen_kopie`. `auch_ersetzte`: dazu die vor dem Überschreiben aufgehobenen Stände."""
    termin = Path(termin_pfad)
    namen = [_kopien_name(termin.stem)]
    try:
        # Bis 1.0.67 hießen die Kopien auch bei Sonderzeichen nur nach dem bereinigten Namen. Sie bleiben auffindbar, außer
        # daneben liegt der Termin, der wirklich so heißt: Dann gehören sie wohl ihm.
        bisher = _sicherer_dateiname_teil(termin.stem)
        if bisher not in namen and not termin.with_name(f"{bisher}.sqlite").exists():
            namen.append(bisher)
        ordner = ordner or auto_sicherung_ordner()
        endungen = ["", AUTO_SICHERUNG_LOESCHEN_ENDUNG, *([AUTO_SICHERUNG_ERSETZT_ENDUNG] if auch_ersetzte else [])]
        dateien = [(n, d) for n in namen for e in endungen
                   for d in ordner.glob(f"{glob.escape(n)}_????-??-??_??????{e}.sqlite")]
    except OSError:
        return []
    ergebnis = []
    for name, datei in dateien:
        try:
            zeit = datetime.datetime.strptime(
                datei.stem[len(name) + 1:].removesuffix(AUTO_SICHERUNG_LOESCHEN_ENDUNG)
                .removesuffix(AUTO_SICHERUNG_ERSETZT_ENDUNG), _ZEITSTEMPEL)
        except ValueError:
            continue
        ergebnis.append((datei, zeit))
    return sorted(ergebnis, key=lambda eintrag: eintrag[1], reverse=True)


def _verein_datum(verbindung) -> tuple[str, str]:
    zeile = verbindung.execute("SELECT verein, datum FROM veranstaltung WHERE id = 1").fetchone()
    if zeile is None:
        return "", ""
    return tuple(" ".join(str(wert if wert is not None else "").split()) for wert in (zeile[0], zeile[1]))


def kopie_abweichung(quelle, conn) -> str | None:
    """Hinweistext (Klartext), wenn Verein oder Datum der Kopie `quelle` nicht zum geöffneten Termin
    `conn` passen, sonst None (Sicherheitskorrektur D-5). Nur ein Hinweis: Verein und Datum eines
    Termins können sich nachträglich ändern."""
    verein_kopie, datum_kopie = _verein_datum(quelle)
    verein_termin, datum_termin = _verein_datum(conn)
    if verein_kopie.casefold() == verein_termin.casefold() and datum_kopie == datum_termin:
        return None
    return (f"Verein oder Datum dieser Kopie weichen vom geöffneten Termin ab "
            f"(Kopie: „{kurzer_text(verein_kopie, 40)}“, {kurzer_text(datum_anzeige(datum_kopie), 40)}). "
            "Vermutlich gehört sie zu einer anderen Datei mit gleichem Namen.")


def ist_loeschen_kopie(pfad) -> bool:
    """True für eine Kopie, die vor dem Löschen von Teilnehmern angelegt wurde."""
    return Path(pfad).stem.endswith(AUTO_SICHERUNG_LOESCHEN_ENDUNG)


def ist_ersetzt_kopie(pfad) -> bool:
    """True für den Stand, den „Sicherung wiederherstellen…“ vor dem Überschreiben aufgehoben hat."""
    return Path(pfad).stem.endswith(AUTO_SICHERUNG_ERSETZT_ENDUNG)


def kopie_art_text(pfad) -> str:
    """Zusatz für die Kopienlisten der Fenster: wann die Kopie entstand, "" bei einer normalen."""
    if ist_loeschen_kopie(pfad):
        return " (vor dem Löschen)"
    return " (vor dem Überschreiben)" if ist_ersetzt_kopie(pfad) else ""


def _sicherer_dateiname_teil(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", text).strip(" .-") or "Termin"


def _kopien_name(stamm: str) -> str:
    """Name eines Termins in den Dateinamen seiner automatischen Kopien. Ändert das Bereinigen ihn („A-“ wird „A“), kommt eine
    Prüfsumme des ganzen Namens dazu: Sonst teilten sich zwei Termine die Plätze und verdrängten gegenseitig ihre Kopien.
    Groß- und Kleinschreibung zählt in der Prüfsumme nicht, weil Windows sie bei Dateinamen nicht unterscheidet."""
    name = _sicherer_dateiname_teil(stamm)
    if name == stamm:
        return name
    return f"{name}~{hashlib.sha256(stamm.casefold().encode('utf-8', 'surrogatepass')).hexdigest()[:8]}"


def sicherung_erstellen(
    ziel_pfad: str, passwort: str | None = None, nur_dateien: list[str] | None = None, ordner: Path | None = None,
    zusaetzliche: list[str] | None = None, roh_gesichert: list[str] | None = None,
    gesichert: dict[str, str] | None = None,
) -> int:
    """Erstellt ein ZIP-Backup der Termin-Dateien aus `ordner` (Standard: termine_ordner()).

    nur_dateien: optionale Liste von Dateinamen (nicht volle Pfade) - falls angegeben,
    werden nur diese gesichert, sonst ALLE *.sqlite-Dateien im Ordner.
    zusaetzliche: volle Pfade weiterer Termin-Dateien außerhalb von `ordner` (der geöffnete
    Termin, Desktop-Prüfung 14.10.2026, Teil 7 Nr. 1). Ist ihr Name im ZIP schon vergeben,
    bekommen sie einen Zähler wie beim Import als Kopie.
    passwort: falls angegeben (nicht leer), wird das ZIP AES-256-verschlüsselt.
    roh_gesichert: optionale Liste, in die die Namen (im ZIP) der Dateien geschrieben
    werden, die sich nicht als Termin lesen ließen und deshalb roh gesichert wurden.
    gesichert: optionales Verzeichnis, in das nach dem Erfolg je enthaltenem Termin Pfad -> Prüfsumme der
    gesicherten Daten (termin_stand) kommt; roh gesicherte Dateien fehlen darin.
    Gibt die Anzahl der gesicherten Termin-Dateien zurück.
    Wirft ValueError, falls es nichts zu sichern gibt.

    Jede Datei kommt als stimmige Momentaufnahme ins ZIP (siehe _momentaufnahme), nicht als
    Byte-Kopie der gerade geöffneten Datei. Lässt sie sich so nicht lesen, wird sie wie
    bisher roh gesichert, eine daneben liegende Rücksprung-Datei („-journal“) mit - in die
    Quelldatei wird dabei nie geschrieben (Marco 18.10.2026).

    Das ZIP entsteht zuerst als temporäre Datei im Zielordner und ersetzt erst nach dem
    vollständigen Schreiben per os.replace() die Zieldatei (QS-Prüfung 07.10.2026,
    Befund 2: vorher wurde direkt in ziel_pfad geschrieben - ein Abbruch, z. B. bei
    vollem USB-Stick, löschte eine gleichnamige ältere Sicherung und hinterließ ein
    gültig aussehendes ZIP mit nur einem Teil der Termine).
    """
    ordner = ordner or termine_ordner()
    dateien = sorted(p for p in ordner.glob("*.sqlite") if p.is_file())
    if nur_dateien is not None:
        gewaehlt = set(nur_dateien)
        dateien = [p for p in dateien if p.name in gewaehlt]
    eintraege = [(datei, datei.name) for datei in dateien]
    vergeben = {datei.name for datei in dateien}
    for pfad in zusaetzliche or []:
        pfad = Path(pfad)
        if any(_gleiche_datei(pfad, datei) for datei in dateien):
            continue
        name = eindeutigen_dateinamen_finden(ordner, _zip_name_fuer(pfad.name), bereits_vergeben=vergeben)
        vergeben.add(name)
        eintraege.append((pfad, name))
    if not eintraege:
        raise ValueError("Es gibt keine Termine zum Sichern.")

    ziel = Path(ziel_pfad)
    # Wie in sicherung_wiederherstellen(): im selben Ordner, damit os.replace() atomar ist.
    tmp_fd, tmp_pfad_str = tempfile.mkstemp(dir=ziel.parent, prefix=f".{ziel.name}.", suffix=".tmp")
    os.close(tmp_fd)
    roh: list[str] = []
    enthalten: dict[str, str] = {}

    def eintraege_schreiben(zf) -> None:
        for datei, name in eintraege:
            staende: list[str] = []
            daten = _momentaufnahme(datei, staende)
            if daten is not None:
                zf.writestr(name, daten)
                if staende:
                    enthalten[str(datei)] = staende[0]
                continue
            zf.write(datei, arcname=name)
            journal = Path(f"{datei}{_JOURNAL_ENDUNG}")
            # D-2: ein Journal mit Verweis auf eine weitere Datei kommt nicht in die Sicherung
            # (beim Wiederherstellen würde es abgelehnt und die ganze Sicherung unbrauchbar).
            if journal.is_file() and not journal_hat_verweis(journal):
                zf.write(journal, arcname=f"{name}{_JOURNAL_ENDUNG}")
            roh.append(name)

    try:
        if passwort:
            with pyzipper.AESZipFile(
                tmp_pfad_str, "w", compression=pyzipper.ZIP_LZMA, encryption=pyzipper.WZ_AES
            ) as zf:
                zf.setpassword(passwort.encode("utf-8"))
                eintraege_schreiben(zf)
        else:
            with zipfile.ZipFile(tmp_pfad_str, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                eintraege_schreiben(zf)
        os.replace(tmp_pfad_str, ziel)
    except BaseException:
        with suppress(FileNotFoundError):
            os.remove(tmp_pfad_str)
        raise
    if roh_gesichert is not None:
        roh_gesichert.extend(roh)
    if gesichert is not None:
        gesichert.update(enthalten)
    return len(eintraege)


def _zip_name_fuer(name: str) -> str:
    """Name im ZIP für einen mitgesicherten Termin: endet auf .sqlite und besteht
    _ist_sicherer_dateiname - sonst böte das Wiederherstellen ihn nicht an."""
    if not name.lower().endswith(".sqlite"):
        name += ".sqlite"
    if not _ist_sicherer_dateiname(name):
        name = "".join("_" if z in _UNGUELTIGE_ZEICHEN or ord(z) < 32 else z for z in name)
        if not _ist_sicherer_dateiname(name):
            name = "Termin.sqlite"
    return name


def _gleiche_datei(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


_BESCHAEDIGT = (
    "Die Sicherung ist beschädigt: Eine Termin-Datei darin lässt sich nicht fehlerfrei "
    "lesen.\n\nTechnische Angabe: {}"
)


@contextmanager
def _zip_oeffnen(zip_pfad: str, passwort: str | None):
    """Öffnet ein Sicherungs-ZIP zum Lesen, setzt das Passwort und prüft die Obergrenzen
    (S-8). Übersetzt Passwortfehler - auch solche, die erst beim Lesen im with-Block
    auftreten - in PasswortFalschError und ein ungültiges ZIP in ValueError. Gemeinsam für
    sicherung_inhalt() und sicherung_wiederherstellen() (QS-Prüfung 07.10.2026, Befund 4).

    Lässt sich das ZIP öffnen, ein Eintrag aber nicht fehlerfrei lesen (Prüfsummen- oder
    Entpackfehler), lautet die Meldung "beschädigt" statt "keine gültige ZIP-Datei"
    (Marco 07.10.2026, Nachtrag zur Verifikation)."""
    geoeffnet = False
    try:
        with _zip_schaden_melden():
            zip_datei = pyzipper.AESZipFile(zip_pfad)
        with zip_datei as zf:
            geoeffnet = True
            if passwort:
                zf.setpassword(passwort.encode("utf-8"))
            _zip_grenzen_pruefen(zf)
            yield zf
    except NotImplementedError as exc:
        # Teil 7 Nr. 11: Komprimierungs- bzw. Verschlüsselungsverfahren, das zipfile/pyzipper
        # nicht lesen (ZIP aus einem fremden Programm). Vor RuntimeError, deren Unterklasse
        # NotImplementedError ist.
        raise ValueError(
            "Die Sicherung nutzt ein Komprimierungs- oder Verschlüsselungsverfahren, das hier "
            f"nicht unterstützt wird ({exc})."
        ) from exc
    except RuntimeError as exc:
        if "password" in str(exc).lower():
            raise PasswortFalschError(
                "Das Passwort ist falsch, oder die Datei ist passwortgeschützt und es "
                "wurde keines angegeben."
            ) from exc
        raise
    except (zipfile.BadZipFile, pyzipper.zipfile.BadZipFile) as exc:
        # pyzipper verwendet eine eigene, von zipfile GEERBTE/geforkte BadZipFile-Klasse
        # (pyzipper.zipfile.BadZipFile) statt der Standardbibliotheks-Klasse - beide
        # werden hier abgefangen, da AESZipFile ausschließlich die eigene wirft (per
        # echtem CI-Testlauf bestätigt).
        if geoeffnet:
            raise ValueError(_BESCHAEDIGT.format(exc)) from exc
        raise ValueError("Das ist keine gültige ZIP-Datei.") from exc
    except (zlib.error, lzma.LZMAError) as exc:
        raise ValueError(_BESCHAEDIGT.format(exc)) from exc


def sicherung_inhalt(zip_pfad: str, passwort: str | None = None) -> list[str]:
    """Liefert die Namen der Termin-Dateien (*.sqlite) in einem Sicherungs-ZIP, ohne sie
    zu entpacken - Grundlage für die Konflikterkennung vor dem eigentlichen
    Wiederherstellen (siehe sicherung_wiederherstellen() und desktop_verwaltung.py).

    Wirft PasswortFalschError, wenn das ZIP passwortgeschützt ist und `passwort` fehlt
    oder falsch ist; ValueError, wenn die Datei kein gültiges ZIP ist oder keine
    Termin-Dateien enthält.
    """
    with _zip_oeffnen(zip_pfad, passwort) as zf:
        # _ist_sicherer_dateiname() filtert Einträge mit Pfadanteilen (z.B.
        # '../../wichtig.sqlite') schon hier heraus, BEVOR sie dem Nutzer in der
        # Konflikt-Auswahl angezeigt werden (siehe Docstring dort).
        namen = [n for n in zf.namelist() if n.lower().endswith(".sqlite") and _ist_sicherer_dateiname(n)]
        if not namen:
            raise ValueError("Das ZIP enthält keine Termin-Dateien (.sqlite).")
        # Erzwingt die Passwortprüfung sofort (Lesen der ersten Datei), statt erst
        # beim eigentlichen Wiederherstellen mittendrin zu scheitern.
        _lesen_begrenzt(zf, namen[0])
    return sorted(namen)


@dataclass(frozen=True)
class Fassung:
    """Eine von mehreren Fassungen eines Termins, für die Rückfrage beim Wiederherstellen und die Terminliste
    (UX-Test 12/2026, B19 und B20). None heißt: nicht feststellbar."""
    #: Datei im Ordner: zuletzt geändert oder nur geöffnet, denn auch das Öffnen schreibt. Im ZIP: gesichert am.
    zeit: datetime.datetime | None = None
    lesbar: bool = False
    verein: str = ""
    datum: str = ""
    teilnehmer: int | None = None
    bewertet: int | None = None
    #: Prüfsumme der Daten (termin_stand)
    summe: str | None = None
    #: Tag der letzten vermerkten Sicherung und ob die Daten seitdem unverändert sind
    gesichert: datetime.date | None = None
    unveraendert: bool = False
    #: Prüfsumme der Daten bei dieser vermerkten Sicherung
    vermerk: str | None = None
    startnummern: int | None = None
    bezahlt: int | None = None
    #: Inhalt für was_wegfaellt; None, wenn nicht vollständig lesbar
    inhalt: _Inhalt | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class _Inhalt:
    veranstaltung: dict
    teilnehmer: list[dict]
    #: Teilnehmer-id -> Ergebnis
    ergebnisse: dict
    #: je Richter Name und Einträge, ohne Kennnummern
    zeitplan: list


def _inhalt_lesen(conn: sqlite3.Connection) -> _Inhalt:
    def zeilen(tabelle: str, sortiert: str = "id") -> list[dict]:
        return [dict(z) for z in conn.execute(f"SELECT * FROM {tabelle} ORDER BY {sortiert}").fetchall()]

    tabellen = {z[0] for z in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
    mit_zeitplan = {"zeitplan_eintrag", "zeitplan_richter"} <= tabellen  # ältere Dateien haben ihn noch nicht
    eintraege = zeilen("zeitplan_eintrag", "reihenfolge, id") if mit_zeitplan else []
    return _Inhalt(
        next(iter(zeilen("veranstaltung")), {}), zeilen("teilnehmer"),
        {z["teilnehmer_id"]: z for z in zeilen("ergebnisse", "teilnehmer_id")},
        [(r["name"], [{k: v for k, v in e.items() if k not in ("id", "richter_id", "reihenfolge") and v}
                      for e in eintraege if e["richter_id"] == r["id"]])
         for r in (zeilen("zeitplan_richter", "reihenfolge, id") if mit_zeitplan else [])])


#: Ja/Nein-Spalten: 0 heißt dort „nichts eingetragen“, bei Punkten dagegen „0 Punkte“.
_JA_NEIN_SPALTEN = {"bezahlt", "keine_teilnahme", "disqualifiziert", "abbruch", "stechen_sieger"}
#: Ändern sich schon durch das Sichern selbst und zählen deshalb nicht zum Stand (termin_stand).
_VERMERK_SPALTEN = {"checkliste", "ausdrucke"}
WEG_NUR_HAKEN = "Haken der Checkliste"


def _nur_hier(hier: dict, dort: dict, ohne: set[str] | frozenset[str] = frozenset()) -> set[str]:
    """Spalten, deren Wert aus `hier` in `dort` fehlt oder anders lautet."""
    return {spalte for spalte, wert in hier.items()
            if spalte not in ohne and wert not in (None, "") and not (spalte in _JA_NEIN_SPALTEN and not wert)
            and dort.get(spalte) != wert}


def _paare(hier: list[dict], dort: list[dict]) -> list[tuple[dict, dict | None]]:
    """Ordnet die Starts beider Stände einander zu, zuerst wie db_stamm.starts_zuordnen. Hier wird nur gezählt und nichts
    geschrieben; danach gelten deshalb auch gleiche Angaben ohne eindeutige Zuordnung und (nach einem berichtigten
    Tippfehler) die Kennnummer, wenn höchstens eine Angabe zum Team abweicht. Der Unterschied wird dann genannt."""
    def text(t: dict, *spalten: str) -> tuple:
        return tuple(str(t.get(s) or "").strip().casefold() for s in spalten)

    start = ("nachname", "vorname", "rufname_hund", "art", "stufe", "disziplin")
    uebrig = list(dort)
    paare: dict[int, dict] = {}
    sicher = starts_zuordnen(hier, dort)
    for passt in (lambda a, b: a.get("id") in sicher and sicher[a["id"]] == b.get("id"),
                  lambda a, b: text(a, *start) == text(b, *start) and a.get("id") == b.get("id"),
                  lambda a, b: text(a, *start) == text(b, *start),
                  lambda a, b: (a.get("id") == b.get("id") and text(a, *start[3:]) == text(b, *start[3:])
                                and sum(text(a, s) == text(b, s) for s in start[:3]) >= 2)):
        for nr, a in enumerate(hier):
            if nr not in paare and (b := next((b for b in uebrig if passt(a, b)), None)) is not None:
                paare[nr] = b
                uebrig.remove(b)
    return [(a, paare.get(nr)) for nr, a in enumerate(hier)]


def was_wegfaellt(vorhanden: Fassung, sicherung: Fassung) -> list[str] | None:
    """Was nur im vorhandenen Termin steht und beim Überschreiben wegfiele, in Worten; leer: nichts, None: nicht
    feststellbar."""
    a, b = vorhanden.inhalt, sicherung.inhalt
    if a is None or b is None:
        return [] if vorhanden.summe is not None and vorhanden.summe == sicherung.summe else None

    def zahl(n: int, eins: str, mehrere: str) -> list[str]:
        return [f"{n} {eins if n == 1 else mehrere}"] if n else []

    ohne = {"id", "teilnehmer_id", "startnummer", "bezahlt"}
    fehlend = mit_ergebnis = ergebnisse = nummern = bezahlt = andere = 0
    for hier, dort in _paare(a.teilnehmer, b.teilnehmer):
        ergebnis = a.ergebnisse.get(hier.get("id"), {})
        neu = b.ergebnisse.get(dort.get("id"), {}) if dort is not None else {}
        geaendert = bool(_nur_hier(ergebnis, neu, ohne))
        if dort is None:
            fehlend += 1
            mit_ergebnis += geaendert
            continue
        weg = _nur_hier(hier, dort)
        ergebnisse += geaendert
        nummern += "startnummer" in weg
        bezahlt += "bezahlt" in weg
        andere += bool(weg - ohne)
    termin = _nur_hier(a.veranstaltung, b.veranstaltung)
    haken = termin & _VERMERK_SPALTEN
    termin -= haken
    abrechnung = {s for s in termin if s.startswith("lr_")}
    zeitplan = {s for s in termin if s.startswith("zeitplan_")}
    return [
        *([f"{fehlend} Teilnehmer" + (f" (davon {mit_ergebnis} mit Ergebnis)" if mit_ergebnis else "")] if fehlend else []),
        *zahl(ergebnisse, "Ergebnis", "Ergebnisse"),
        *zahl(nummern, "Startnummer", "Startnummern"),
        *zahl(bezahlt, "bezahlte Gebühr", "bezahlte Gebühren"),
        *([f"andere Angaben zu {andere} Teilnehmer{'n' if andere > 1 else ''}"] if andere else []),
        *(["der Zeitplan"] if zeitplan or a.zeitplan and a.zeitplan != b.zeitplan else []),
        *(["Eingaben der Richterabrechnung"] if abrechnung else []),
        *(["eigene Punkte der Checkliste"] if "checkliste_eigene" in termin else []),
        *(["Termindaten"] if termin - abrechnung - zeitplan - {"checkliste_eigene"} else []),
        *([WEG_NUR_HAKEN] if haken else []),
    ]


def _fassung_lesen(conn: sqlite3.Connection, zeit: datetime.datetime | None) -> Fassung:
    """`conn` ist schon geprüft und begrenzt. Ältere Dateien (hier ohne Migration gelesen) können an einzelnen
    Angaben scheitern; dann fehlt nur diese."""
    def versuchen(lesen):
        try:
            return lesen()
        except Exception:  # noqa: BLE001 - eine fehlende Angabe verhindert die Rückfrage nicht
            return None

    verein, datum = _verein_datum(conn)
    veranstaltung = versuchen(lambda: get_veranstaltung(conn))
    dabei = versuchen(lambda: list_teilnehmer(conn, nur_teilnehmende=True))
    starts = None if dabei is None else len(dabei)
    offen = versuchen(lambda: len(berechne_auswertung(conn)[1]))
    summe = versuchen(lambda: termin_stand(conn))
    vermerk = versuchen(lambda: checkliste.sicherung_stand(veranstaltung))
    return Fassung(
        zeit=zeit, lesbar=True, verein=verein, datum=datum,
        teilnehmer=starts if starts is not None
        else versuchen(lambda: int(conn.execute("SELECT COUNT(*) FROM teilnehmer").fetchone()[0])),
        bewertet=None if starts is None or offen is None else starts - offen,
        summe=summe, gesichert=versuchen(lambda: checkliste.ausdrucke_lesen(veranstaltung).get("sicherung")),
        unveraendert=summe is not None and summe == vermerk, vermerk=vermerk,
        startnummern=versuchen(lambda: sum(t["startnummer"] is not None for t in dabei)),
        bezahlt=versuchen(lambda: sum(bool(t["bezahlt"]) for t in dabei)),
        inhalt=versuchen(lambda: _inhalt_lesen(conn)),
    )


def fassung_im_ordner(pfad) -> Fassung:
    """Angaben zu einer Termin-Datei, nur lesend und mit den Prüfungen der Terminübersicht. Wirft nie."""
    zeit = None
    with suppress(OSError, ValueError, OverflowError):
        zeit = datetime.datetime.fromtimestamp(os.path.getmtime(pfad))
    try:
        with closing(termin_lesend_pruefen(pfad, ohne_fremdobjekte=True)) as conn:
            return _fassung_lesen(conn, zeit)
    except Exception:  # noqa: BLE001 - beschädigt, gesperrt, zu groß: dann ohne Angaben
        return Fassung(zeit=zeit)


def fassung_in_sicherung(zip_pfad: str, name: str, passwort: str | None = None) -> Fassung:
    """Angaben zu einem Termin in der Sicherung. Er wird nur im Arbeitsspeicher geöffnet (keine Temp-Datei mit
    Personendaten), mit denselben Grenzen und Prüfungen wie beim Wiederherstellen und Lesen. Wirft nie."""
    zeit = None
    try:
        with _zip_oeffnen(zip_pfad, passwort) as zf:
            info = zf.getinfo(name)
            with suppress(ValueError, TypeError):
                if info.date_time[0] > 1980:  # 1980 heißt: im ZIP steht keine Zeit
                    zeit = datetime.datetime(*info.date_time)
            # Mit Rücksprung-Datei ist der Stand ohne sie womöglich widersprüchlich.
            if info.file_size > TERMIN_GROESSE_GRENZE or f"{name}{_JOURNAL_ENDUNG}" in zf.namelist():
                return Fassung(zeit=zeit)
            daten = _lesen_begrenzt(zf, name)
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.row_factory = sqlite3.Row
            conn.deserialize(daten)
            conn.execute("PRAGMA query_only = ON")
            lesen_begrenzen(conn)
            pruefe_termin_aufbau(conn)
            pruefe_ohne_fremdobjekte(conn)
            return _fassung_lesen(conn, zeit)
    except Exception:  # noqa: BLE001 - die Rückfrage kommt trotzdem, das Wiederherstellen prüft selbst
        return Fassung(zeit=zeit)


#: Vorher gab es das Programm nicht: Eine frühere Zeitangabe stammt von einer falsch gestellten Uhr.
_ERSTE_VERSION = datetime.date(2026, 9, 1)


def _unklar(grund: str) -> str:
    return (f"Unklar, welche Fassung neuer ist: {grund} Im Zweifel „Als Kopie importieren“, dann bleiben beide "
            "erhalten.")


def fassungen_vergleich(vorhanden: Fassung, sicherung: Fassung, jetzt: datetime.datetime | None = None) -> str:
    """Satz dazu, welche Fassung neuer ist. Belegt ist nur, was sich aus den Daten selbst ergibt (gleiche Prüfsumme).
    Zeitangaben sagen lediglich, wann gesichert oder zuletzt geschrieben wurde, womöglich auf verschiedenen
    Rechnern: Eine spätere Sicherung kann ältere, zurückgeholte Daten enthalten. Daraus folgt höchstens
    „vermutlich“, und wo sie sich widersprechen, „unklar“."""
    if vorhanden.summe is not None and vorhanden.summe == sicherung.summe:
        return "Beide haben denselben Stand."
    if None not in (vorhanden.summe, sicherung.summe) and vorhanden.vermerk == sicherung.summe:
        return "Achtung: Der vorhandene Termin wurde nach dieser Sicherung noch geändert."
    if not vorhanden.lesbar or not sicherung.lesbar or vorhanden.zeit is None or sicherung.zeit is None:
        return "Stand unbekannt: Welche Fassung neuer ist, lässt sich nicht feststellen."
    tag, gesichert = sicherung.zeit.date(), vorhanden.gesichert
    spaetestens = (jetzt or datetime.datetime.now()).date() + datetime.timedelta(days=1)
    if not all(_ERSTE_VERSION <= t <= spaetestens for t in (tag, vorhanden.zeit.date(), gesichert or tag)):
        return _unklar("Eine Zeitangabe kann nicht stimmen, vermutlich ging die Uhr eines Rechners falsch.")
    if gesichert is not None and gesichert > tag and (vorhanden.unveraendert or vorhanden.zeit <= sicherung.zeit):
        return _unklar(f"Der vorhandene Termin wurde später noch einmal gesichert ({gesichert:%d.%m.%Y}), kann aber "
                       "auch ein älterer, zurückgeholter Stand sein.")
    if gesichert == tag and (vorhanden.unveraendert or vorhanden.zeit > sicherung.zeit):
        return _unklar("Der vorhandene Termin wurde am selben Tag mit einem anderen Stand gesichert.")
    if vorhanden.unveraendert and gesichert is not None or vorhanden.zeit <= sicherung.zeit:
        return ("Die Sicherung ist vermutlich neuer. Den Zeitangaben nach entstand sie nach der letzten Änderung des "
                "vorhandenen Termins.")
    return ("Achtung: Die Sicherung ist vermutlich älter. Den Zeitangaben nach wurde der vorhandene Termin danach "
            "noch geöffnet oder geändert.")


def _beiseitelegen(pfad: Path) -> str:
    """Benennt `pfad` in eine versteckte Datei im selben Ordner um und gibt deren Pfad zurück."""
    fd, beiseite = tempfile.mkstemp(dir=pfad.parent, prefix=f".{pfad.name}.", suffix=".alt")
    os.close(fd)
    try:
        os.replace(pfad, beiseite)
    except BaseException:
        with suppress(OSError):
            os.remove(beiseite)
        raise
    return beiseite


def _termin_ersetzen(ordner: Path, ziel: str, tmp_termin: str, tmp_journal: str | None) -> None:
    """Ersetzt `ordner/ziel` samt Rücksprung-Datei als Einheit (Marco 19.10.2026).

    Eine alte „<ziel>-journal“ (bei einer fremden Datei im WAL-Modus auch „-wal“ und „-shm“) wird immer entfernt -
    SQLite würde sie sonst beim nächsten Öffnen auf die neue Datei zurückspielen; mit `tmp_journal` kommt die aus dem ZIP an ihre
    Stelle. Die alten Dateien werden zuerst beiseitegelegt. Scheitert ein Schritt, kommen sie
    zurück und eine schon ersetzte neue Termin-Datei wird wieder entfernt: dann bleibt der
    bisherige Stand vollständig erhalten."""
    termin = ordner / ziel
    journal = ordner / f"{ziel}{_JOURNAL_ENDUNG}"
    beiseite: list[tuple[str, Path]] = []
    termin_ersetzt = False
    try:
        for begleitend in (journal, *(ordner / f"{ziel}{endung}" for endung in _WAL_ENDUNGEN)):
            if begleitend.exists():
                beiseite.append((_beiseitelegen(begleitend), begleitend))
        # Ohne Journal ersetzt os.replace() die Termin-Datei atomar; mit Journal sind es zwei
        # Schritte, deshalb muss die alte Termin-Datei für den Rückweg erhalten bleiben.
        if tmp_journal is not None and termin.exists():
            beiseite.append((_beiseitelegen(termin), termin))
        os.replace(tmp_termin, termin)
        termin_ersetzt = True
        if tmp_journal is not None:
            os.replace(tmp_journal, journal)
    except BaseException:
        if termin_ersetzt and not any(original == termin for _, original in beiseite):
            with suppress(OSError):
                os.remove(termin)
        # Jede Datei einzeln zurückholen; scheitert das bei einer, bleibt sie als „.alt“
        # liegen, und gemeldet wird weiter der ursprüngliche Fehler.
        for alt, original in reversed(beiseite):
            with suppress(OSError):
                os.replace(alt, original)
        raise
    for alt, _original in beiseite:
        with suppress(OSError):
            os.remove(alt)


@dataclass(frozen=True)
class UnterbrochenesErsetzen:
    """Ein Termin, der seit einem abgebrochenen Wiederherstellen fehlt oder nicht mehr lesbar ist."""

    name: str
    #: sein letzter Stand, vor dem Überschreiben aufgehoben
    kopie: Path


@contextmanager
def _wiederherstellen_sperre(ordner: Path, allein: bool = False) -> Iterator[bool]:
    """Zeigt anderen Programmfenstern, dass in `ordner` gerade Termine ersetzt werden. `allein`: liefert True, wenn das nirgends
    geschieht, und hält neue so lange auf. Eine Dateisperre von SQLite, weil sie nach einem Absturz von selbst endet; die leere
    Datei dazu liegt bei den temporären Dateien, nicht im Termine-Ordner. Ohne Sperre geht das Wiederherstellen trotzdem."""
    kennung = hashlib.sha256(os.path.normcase(os.path.realpath(ordner)).encode("utf-8", "surrogatepass")).hexdigest()[:24]
    datei = Path(tempfile.gettempdir()) / f"shs-wiederherstellen-{kennung}.sperre"
    conn = None
    try:
        conn = sqlite3.connect(str(datei), timeout=0 if allein else 5, isolation_level=None)
        conn.execute("BEGIN EXCLUSIVE" if allein else "BEGIN")
        conn.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
        frei = True
    except (sqlite3.Error, OSError):
        frei = False
    try:
        yield frei
    finally:
        letzter = False
        if conn is not None:
            with suppress(sqlite3.Error):
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                conn.execute("PRAGMA busy_timeout = 0")
                conn.execute("BEGIN EXCLUSIVE")
                letzter = True
            conn.close()
        if letzter:  # sonst nähme es einem anderen Fenster die Sperre weg (Linux)
            with suppress(OSError):
                os.remove(datei)


_VERSTECKTER_REST = re.compile(r"\.(?P<name>.+\.sqlite)(?:-journal|-wal|-shm)?\.[^.]+\.(?P<art>alt|tmp)", re.IGNORECASE)


def _versteckte_reste(ordner: Path) -> list[tuple[str, str, Path]]:
    """Was ein abgebrochenes _termin_ersetzen liegen lässt: (Name des Termins, „alt“ oder „tmp“, Datei)."""
    return [(treffer["name"], treffer["art"].lower(), datei) for datei in ordner.glob(".*")
            if (treffer := _VERSTECKTER_REST.fullmatch(datei.name))]


def _letzter_aufgehobener(ordner: Path, name: str) -> Path | None:
    """Die zuletzt vor dem Überschreiben angelegte Kopie des Termins `name`. Hat jemand mit einer jüngeren weitergearbeitet, diese."""
    auto = ordner.parent / _AUTO_SICHERUNG_NAME
    unveraendert = [d for _nr, d in _unveraenderte_aufgehobene(auto, _kopien_name(Path(name).stem))]
    bearbeitet = [d for d, _zeit in auto_sicherungen_zu_termin(str(ordner / name), auto, auch_ersetzte=True)
                  if ist_ersetzt_kopie(d) and d not in unveraendert]
    if bearbeitet and (not unveraendert or bearbeitet[0].name > unveraendert[0].name):
        return bearbeitet[0]
    return unveraendert[0] if unveraendert else None


def unterbrochene_ersetzungen(ordner: Path, unlesbar: Collection[str] = ()) -> list[UnterbrochenesErsetzen]:
    """Termine, die ein abgebrochenes Wiederherstellen (Absturz, Stromausfall) beschädigt hat und deren bisheriger Stand als Kopie
    bereitliegt. Dafür muss der Termin fehlen oder in `unlesbar` stehen (Dateinamen aus liste_termine) und ein beiseitegelegter
    Rest von ihm da sein; ohne ihn ist er mit Absicht weg. Liest nur. Ersetzt gerade ein anderes Programmfenster, leer."""
    ordner = Path(ordner)
    gefunden: dict[str, UnterbrochenesErsetzen] = {}
    with suppress(OSError):
        namen = {os.path.normcase(name): name for name, art, datei in _versteckte_reste(ordner)
                 if art == "alt" and datei.stat().st_size}  # leer: noch nichts beiseitegelegt
        kaputt = {os.path.normcase(n) for n in unlesbar}
        namen = {k: n for k, n in namen.items() if k in kaputt or not (ordner / n).exists()}
        if not namen:
            return []
        with _wiederherstellen_sperre(ordner, allein=True) as frei:
            if not frei:
                return []
            for schluessel, name in namen.items():
                da = (ordner / name).exists()
                kopie = _letzter_aufgehobener(ordner, name)
                # Statt eines nicht lesbaren Termins hilft nur eine lesbare Kopie.
                if kopie is not None and (not da or schluessel in kaputt and fassung_im_ordner(kopie).lesbar):
                    gefunden[schluessel] = UnterbrochenesErsetzen(name, kopie)
    return [gefunden[k] for k in sorted(gefunden)]


def kopie_als_termin(ordner: Path, eintrag: UnterbrochenesErsetzen) -> str:
    """Legt eine Abschrift der Kopie in den Termine-Ordner, unter dem Namen des Termins oder, wenn er belegt ist, unter einem freien
    („A (2).sqlite“). Überschreibt nie etwas; die Kopie selbst bleibt. Liefert den Dateinamen."""
    ordner = Path(ordner)
    vergeben: set[str] = set()
    # Neben einem freien Namen kann noch ein Journal oder WAL liegen; SQLite spielte es in die neue Datei ein.
    while any(os.path.exists(f"{ordner / (name := eindeutigen_dateinamen_finden(ordner, eintrag.name, vergeben))}{e}")
              for e in (_JOURNAL_ENDUNG, *_WAL_ENDUNGEN)):
        vergeben.add(name)
    _stand_kopieren(eintrag.kopie, ordner / name)
    return name


def reste_entfernen(termin, entfernen: Callable[[str], object] = os.remove) -> bool:
    """Nach dem Löschen eines Termins: entfernt, was ein abgebrochenes Wiederherstellen von genau diesem Termin versteckt liegen
    ließ, und sein liegengebliebenes Journal oder WAL. Ersetzt gerade ein anderes Programmfenster, bleibt alles (False)."""
    termin = Path(termin)
    with _wiederherstellen_sperre(termin.parent, allein=True) as frei:
        if not frei:
            return False
        with suppress(OSError):
            dateien = [datei for name, _art, datei in _versteckte_reste(termin.parent)
                       if os.path.normcase(name) == os.path.normcase(termin.name)]
            if not termin.exists():
                dateien += [d for e in (_JOURNAL_ENDUNG, *_WAL_ENDUNGEN) if (d := Path(f"{termin}{e}")).exists()]
            for datei in dateien:
                with suppress(OSError):
                    entfernen(str(datei))
    return True


def sicherung_wiederherstellen(
    zip_pfad: str, entscheidungen: dict[str, str], passwort: str | None = None, ordner: Path | None = None,
    vor_dem_ersetzen: Callable[[], object] = lambda: None, aufgehoben: dict[str, str] | None = None,
) -> list[str]:
    """Entpackt ausgewählte Termin-Dateien aus einem Sicherungs-ZIP in `ordner`
    (Standard: termine_ordner()).

    entscheidungen: {Dateiname im ZIP: Zieldateiname im Zielordner} - ein von
    sicherung_inhalt() gelieferter Name, der hier NICHT vorkommt, wird übersprungen
    (z.B. weil der Nutzer diesen Termin beim Konflikt-Dialog übersprungen hat). Bei
    Namensgleichheit mit einer vorhandenen Datei wird diese überschrieben; für "als Kopie
    importieren" vorher eindeutigen_dateinamen_finden() für einen freien Zielnamen
    verwenden. Gibt die Liste der tatsächlich geschriebenen Zieldateinamen zurück.

    Enthält das ZIP zu einem gewählten Termin eine Rücksprung-Datei („<name>-journal“,
    siehe sicherung_erstellen: roh gesicherte Datei), wird sie als „<Zielname>-journal“
    mit zurückgeschrieben (offene Punkte O1, 19.10.2026) - direkt nach der Termin-Datei.
    Sie erscheint nicht in der Rückgabe. Enthält das ZIP keine, wird eine alte
    „<Zielname>-journal“ im Zielordner (etwa nach einem Absturz) beim Ersetzen gelöscht.
    Termin-Datei und Rücksprung-Datei werden als Einheit ersetzt (_termin_ersetzen): scheitert
    ein Schritt, bleibt der bisherige Stand dieses Termins samt Journal erhalten (Marco
    19.10.2026).

    Jede Datei wird ATOMAR geschrieben (temporäre Datei im selben Zielordner, danach
    os.replace()) statt direkt in die Zieldatei - bricht das Schreiben mittendrin ab
    (Absturz, Stromausfall, volle Platte während GENAU dieser Datei), bleibt entweder
    die alte Datei vollständig unverändert oder die neue vollständig geschrieben zurück,
    nie eine abgeschnittene/korrupte Datei mit einem dabei unwiederbringlich verlorenen
    bisherigen Terminstand (QS-Review 19./20.09.: vorher direktes Path.write_bytes() auf
    die Zieldatei selbst, ohne diese Absicherung).

    Zweiphasig (QS-Prüfung 07.10.2026, Befund 3): Zuerst werden ALLE gewählten Einträge
    in temporäre Dateien entpackt - Lese-, Passwort-, Prüfsummen- und Platzfehler treten
    hier auf, bevor irgendein vorhandener Termin ersetzt ist. Erst danach folgen die
    os.replace()-Aufrufe. Scheitert einer davon (z. B. weil die Datei unter Windows
    gesperrt ist), nennt TeilweiseWiederhergestelltError die schon ersetzten Termine.
    `vor_dem_ersetzen` läuft dazwischen einmal: Wirft es, ist nichts geändert.

    Vor dem Überschreiben (28.12.2026) wird jeder vorhandene Termin samt noch nicht übernommener Änderungen als Kopie im
    Ordner „Auto-Sicherung“ neben `ordner` aufgehoben, immer vor `vor_dem_ersetzen`, damit eine Änderung dazwischen
    auffällt. Gelingt eine Kopie nicht, wird nichts ersetzt (AufhebenFehlgeschlagenError). `aufgehoben` nennt danach je
    ersetztem Termin den Pfad seiner Kopie, auch nach einem Teilfehler; Kopien nicht ersetzter Termine werden wieder
    entfernt.

    Wirft PasswortFalschError bei fehlendem oder falschem Passwort; ValueError bei einem
    ungültigen ZIP, überschrittenen Obergrenzen (S-8) oder einem unsicheren bzw.
    doppelten Zieldateinamen;
    TeilweiseWiederhergestelltError, wenn nach dem ersten Ersetzen ein Fehler auftritt;
    NichtsErsetztError, wenn der erste Termin nicht zu ersetzen ist und nachweislich alles beim Alten blieb.
    Andere Fehler (z. B. OSError) vor dem ersten Ersetzen werden unverändert
    weitergereicht - dann ist nichts geändert.
    """
    ordner = ordner or termine_ordner()
    # Zweite, unabhängige Absicherung gegen Path Traversal (siehe
    # _ist_sicherer_dateiname()) - auch wenn sicherung_inhalt() unsichere Namen bereits
    # vorher herausfiltert, verlässt sich diese Funktion hier nicht darauf, dass jeder
    # Aufrufer das auch tatsächlich vorschaltet. Ebenso werden doppelte Zielnamen
    # abgelehnt.
    gesehen: set[str] = set()
    for ziel in entscheidungen.values():
        if not _ist_sicherer_dateiname(ziel):
            raise ValueError(f"Unsicherer Zieldateiname: {ziel!r}")
        if ziel.casefold() in gesehen:
            raise ValueError(f"Zieldateiname mehrfach vergeben: {ziel!r}")
        gesehen.add(ziel.casefold())

    # (Zieldateiname, temporäre Termin-Datei, temporäre Rücksprung-Datei oder None)
    vorbereitet: list[tuple[str, str, str | None]] = []
    temporaere: list[str] = []
    kopien: dict[str, Path] = {}
    staende: dict[str, tuple] = {}
    geschrieben: list[str] = []
    sperre = ExitStack()
    sperre.enter_context(_wiederherstellen_sperre(Path(ordner)))
    try:
        with _zip_oeffnen(zip_pfad, passwort) as zf:
            vorhandene_eintraege = set(zf.namelist())

            def vorbereiten(quelle: str, ziel: str) -> str:
                daten = _lesen_begrenzt(zf, quelle)
                # os.replace() ist nur innerhalb DESSELBEN Dateisystems atomar - die
                # temporäre Datei muss deshalb im selben Ordner liegen wie das Ziel, nicht
                # z.B. im System-Temp-Verzeichnis.
                tmp_fd, tmp_pfad_str = tempfile.mkstemp(dir=ordner, prefix=f".{ziel}.", suffix=".tmp")
                temporaere.append(tmp_pfad_str)
                with os.fdopen(tmp_fd, "wb") as tmp_datei:
                    tmp_datei.write(daten)
                return tmp_pfad_str

            for quelle, ziel in entscheidungen.items():
                tmp_termin = vorbereiten(quelle, ziel)
                # Roh gesicherte Datei mit Rücksprung-Datei (siehe sicherung_erstellen):
                # beide gehören zusammen, sonst ist der Stand womöglich widersprüchlich.
                # Der Name leitet sich aus dem oben geprüften Zielnamen ab.
                tmp_journal = None
                if f"{quelle}{_JOURNAL_ENDUNG}" in vorhandene_eintraege:
                    tmp_journal = vorbereiten(f"{quelle}{_JOURNAL_ENDUNG}", f"{ziel}{_JOURNAL_ENDUNG}")
                    # D-2: Journal mit Verweis auf eine weitere Datei -> Sicherung abgelehnt,
                    # bevor ein Termin ersetzt ist (die temporären Dateien räumt finally auf).
                    if journal_hat_verweis(tmp_journal):
                        raise ValueError(f"Die Sicherung ist nicht verwendbar ({quelle}): {JOURNAL_VERWEIS_TEXT}")
                vorbereitet.append((ziel, tmp_termin, tmp_journal))

        for ziel, _termin, _journal in vorbereitet:
            if (ordner / ziel).exists():
                try:
                    kopien[ziel] = _vor_ueberschreiben_aufheben(ordner / ziel, Path(ordner).parent / _AUTO_SICHERUNG_NAME)
                except (OSError, sqlite3.Error) as exc:
                    raise AufhebenFehlgeschlagenError(ziel, exc) from exc
        staende = {ziel: dateistand(ordner / ziel) for ziel in kopien}
        vor_dem_ersetzen()
        vorher = {ziel: dateistand(ordner / ziel) for ziel, _termin, _journal in vorbereitet}
        for ziel, tmp_termin, tmp_journal in vorbereitet:
            try:
                _termin_ersetzen(ordner, ziel, tmp_termin, tmp_journal)
            except Exception as exc:
                if geschrieben:
                    raise TeilweiseWiederhergestelltError(geschrieben, exc) from exc
                if isinstance(exc, PermissionError) and all(dateistand(ordner / z) == stand for z, stand in vorher.items()):
                    raise NichtsErsetztError(ziel, exc) from exc
                raise
            geschrieben.append(ziel)
    finally:
        # Nach Erfolg sind alle temporären Dateien umbenannt; nach einem Fehler werden
        # die übrigen hier entfernt.
        for tmp_pfad_str in temporaere:
            # OSError: Hält z. B. ein Virenscanner sie fest, darf das den eigentlichen Fehler nicht verdecken.
            with suppress(OSError):
                os.remove(tmp_pfad_str)
        for ziel, kopie in kopien.items():
            # Nur wenn der Termin nachweislich noch da ist, wie er war: Auch das Zurücklegen kann scheitern.
            if ziel not in geschrieben and (ziel not in staende or dateistand(ordner / ziel) == staende[ziel]):
                _dateien_entfernen(kopie)
                continue
            if aufgehoben is not None:
                aufgehoben[ziel] = str(kopie)
            _aufgehobene_aufraeumen(kopie, set(kopien.values()))
        sperre.close()
    return geschrieben
