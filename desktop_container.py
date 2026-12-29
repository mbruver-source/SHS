"""
Web-Version auf diesem Rechner in der Ansicht „Richter am Handy“ (nur Windows, seit 25.12.2026): einmal vorbereiten (prüfen,
Fehlendes installieren, einrichten, freigeben, Zugänge, ausprobieren), am Prüfungstag starten und stoppen; aktualisieren, entfernen,
Administrator-Passwort zurücksetzen; alte Compose-Container. Was gerade gilt und der nächste Schritt ist, rechnet container_weg.py aus.

Die Arbeit macht container_verwaltung.py/container_voraussetzungen.py ohne Qt. Hier liegen die `Steuerung` (ein Objekt je
Programm: Die Ansicht entsteht bei jedem Terminwechsel neu, ein laufender Auftrag bleibt), der `ContainerBereich`, die
Fenster und die Frage beim Beenden. Geprüft wird erst, wenn der Bereich zu sehen ist. Überblick und Startfenster rechnen mit
derselben Quelle (`umfeld`) wie die Ansicht, aus Merkern und einer kurzen Probe der eigenen Adresse. Nur wenn die Web-Version antwortet,
Podman also läuft, liest der Überblick am Prüfungstag auch die Ergebnisse nach (`ergebnisse_nachlesen`); er startet nie etwas.

Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import sqlite3
import sys
import threading
import time
import weakref
from collections.abc import Callable
from contextlib import closing, suppress
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import NamedTuple
from urllib.parse import urlsplit

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

import container_voraussetzungen as voraussetzungen
import container_weg
import desktop_web
import web_beleg
import web_sync
import web_tresor
from container_podman import Abgebrochen, ContainerFehler, LadeFehler, Podman, version_aus
from container_verwaltung import (
    AlteGruppe,
    Eintragung,
    DATENBANK_LAEUFT,
    DatenbankLaeuftNoch,
    Geaendert,
    Gelesen,
    Gesehen,
    Rahmen,
    Stand,
    StandAngabe,
    TerminStand,
    Verwaltung,
    offene_ergebnisse,
    passende_eintragungen,
    sperre,
)
from db import (
    PASSWORT_MINDESTLAENGE,
    _einzeilig,
    berechne_auswertung,
    ergebnisse_je_teilnehmer,
    get_veranstaltung,
    lies_pruefungsdatum,
    list_teilnehmer,
)
from db_sync import (
    BekannteAbweichung,
    bekannte_abweichungen,
    eingetragene_werte,
    nebeneinander,
    nur_am_pc_geaendert,
    termin_titel,
    ueberholte_werte,
    unterschiede,
)
from db_sicherung import dateistand
from db_termine import lesen_begrenzen, oeffne_termin_lesend
from db_web_basis import WERT_GRUPPEN, ist_leer, werte_je_gruppe
from desktop_bausteine import (
    HinweisZeile,
    Karte,
    KartenZeile,
    MehrKnopf,
    Schild,
    UmbruchLabel,
    als_hauptknopf,
    enter_loest_knopf_aus,
    link_knopf,
)
from desktop_dialoge_basis import RollMeldung
from desktop_gemeinsam import UmbruchReihe, _ausfuehren, _heute, _kurz_warten, _url_oeffnen, bundle_pfad, fehler_protokollieren
from desktop_rollen import fokus_ohne_rollen
from version import VERSION

#: Prüfung beim ersten Anzeigen. Selbsttest, Tests und Bildschirmfotos schalten sie ab.
AUTOMATISCH = True
_FRISCH_SEKUNDEN = 120
#: So lange gilt eine gelesene Lage für `handys_bereit`
_GILT_SEKUNDEN = 600
#: Ist die Termin-Datei gerade gesperrt, versucht das Neuzeichnen es erst danach wieder.
_KOPF_PAUSE_SEKUNDEN = 5
#: Scheitert beim leisen Nachsehen etwas zum ersten Mal, liest das Programm so bald noch einmal, bevor es „Unklar“ sagt.
_BALD_MS = 10_000
#: Beim leisen Nachsehen liest das Programm die Ergebnisse höchstens so oft (ContainerBereich.NACHSEHEN_MS und jede Rückkehr ins Fenster).
_LEISE_LESEN_SEKUNDEN = 110
#: Nur für Tests mit einem Entwicklungsstand, zu dem es kein veröffentlichtes Image gibt; das ausgelieferte Programm beachtet es
#: nicht. Die Version im Image muss trotzdem zum Programm passen, und der Bereich zeigt „Teststand“.
_TESTIMAGE = "SHS_CONTAINER_TESTIMAGE"
_PRUEFEN_TITEL = "Der Rechner wird geprüft…"
_LESEN_TITEL = "Es wird geprüft, ob alle Ergebnisse geholt sind…"
#: Beim Beenden: so lange darf das Nachsehen insgesamt dauern
_BEENDEN_SEKUNDEN = 15


def verfuegbar() -> bool:
    """Marco 25.12.2026: Die Container-Verwaltung gilt nur für Windows."""
    return sys.platform == "win32"


def ist_eigene_adresse(adresse: str) -> bool:
    return verfuegbar() and bool(adresse) and adresse == Rahmen(VERSION, "").adresse


def nur_hier_erreichbar(adresse: str) -> bool:
    """`localhost` ist auf jedem Gerät das Gerät selbst: Für die Richter ist das nie eine Adresse."""
    try:
        return (urlsplit(adresse).hostname or "").lower() in ("localhost", "127.0.0.1", "::1")
    except ValueError:
        return False


def _dieser_rechner(adresse: str) -> bool:
    """Zeigt die Web-Adresse auf diesen Rechner? Alte Container sind unter Rechnername, IP-Adresse oder localhost eingetragen."""
    try:
        host = (urlsplit(adresse).hostname or "").lower()
    except ValueError:
        return False
    if not host:
        return False
    eigener = socket.gethostname().lower()
    if host in ("localhost", "127.0.0.1", "::1", eigener) or host.split(".")[0] == eigener:
        return True
    try:
        return host in socket.gethostbyname_ex(eigener)[2]
    except OSError:
        return host == voraussetzungen.adresse_im_netz()


def rahmen() -> Rahmen:
    with open(bundle_pfad("Caddyfile"), encoding="utf-8") as datei:
        caddyfile = datei.read()
    adresse = voraussetzungen.adresse_im_netz()
    testimage = "" if getattr(sys, "frozen", False) else os.environ.get(_TESTIMAGE, "").strip()
    return Rahmen(VERSION, caddyfile, web_image=testimage, teststand=bool(testimage), rechnername=socket.gethostname(),
                  netzadressen=(adresse,) if adresse else ())


# --- Merker (QSettings, nie Geheimnisse) ---------------------------------------------------------

def _merker(name: str, vorgabe=""):
    return desktop_web._einstellungen().value(f"container/{name}", vorgabe)


def _merken(name: str, wert) -> None:
    e = desktop_web._einstellungen()
    if wert in ("", None, False):
        e.remove(f"container/{name}")
    else:
        e.setValue(f"container/{name}", wert)


# --- Geholt? Der Merker nennt Prüfsumme und Dateien, der Beleg steht in der Termin-Datei (web_beleg.py) ----------------

#: So lange wird vor einer Rückfrage höchstens auf die Termin-Dateien gewartet (Netzlaufwerk, gesperrte Datei).
_BELEG_SEKUNDEN = 5.0
_BELEGE_FRISCH_SEKUNDEN = 10


def termin_setzen(pfad: str | None, ansicht=None, conn=None) -> None:
    """Die geöffnete Termin-Datei mit ihrer Verbindung `conn`; `ansicht` ist „Richter am Handy“, in deren Verbindung geholt wird."""
    if verfuegbar():
        s = steuerung()
        _termin_kopf(s.termin_conn)  # was sich am bisherigen zuletzt geändert hat, weiß danach nur noch der Merker (`_geaendert_merken`)
        s.termin_pfad = os.path.abspath(pfad) if pfad else ""
        s.termin_ansicht = weakref.ref(ansicht) if ansicht is not None else lambda: None
        s.termin_conn = ansicht.conn if ansicht is not None else conn if pfad else None
        s.kopf_von = None


def terminliste_setzen(termine) -> None:
    """Was das Startfenster an Terminen zeigt (db_termine.TerminInfo). So weiß das Programm auch ohne geöffneten Termin, wann Prüfung ist."""
    if verfuegbar():
        s, alle = steuerung(), [(os.path.abspath(t.pfad), lies_pruefungsdatum(t.datum), termin_titel(t.verein, t.ort, t.datum)) for t in termine]
        s.termine = [t for t in alle if t[1] is not None]
        s.termine_ohne_tag = [(pfad, titel) for pfad, tag, titel in alle if tag is None]
        s.dateistand = {os.path.normcase(pfad): dateistand(pfad) for pfad, _tag, _titel in alle}
        _belege_der_liste()


def _belege_der_liste() -> None:
    """Hat sich eine Datei der Terminliste geändert, in die geholt wurde (Sicherung zurückgespielt, Kopie übernommen, außerhalb des Programms
    ersetzt), gilt sofort, was sie jetzt belegt. Die Liste hat sie gerade gelesen, das hält also nicht noch einmal auf."""
    s, gesehen = steuerung(), _gesehen()
    if gesehen is None:
        return
    for schluessel in {os.path.normcase(p) for t in gesehen[1] for p in _geholt_merker(gesehen[0], t.schema)[1]}:
        stand = s.dateistand.get(schluessel)
        if stand is not None and schluessel != os.path.normcase(s.termin_pfad) and stand != s.beleg_stand.get(schluessel):
            _belege_nachlesen(schluessel, schluessel)


def _ohne_tag_im_web(stand) -> list[tuple[str, str, bool]]:
    """Wie `_termine_am` für Termine ohne lesbaren Prüfungstag, aber nur die, die in der Web-Version stehen: Von den anderen weiß niemand, ob sie
    dorthin sollen. Ein fremder, dessen Datei das Programm nicht kennt, zählt nicht."""
    s = steuerung()
    dateien = dict(s.termine_ohne_tag)
    if s.termin_pfad and s.kopf[0] is None and not any(os.path.normcase(pfad) == os.path.normcase(s.termin_pfad) for pfad in dateien):
        dateien[s.termin_pfad] = s.kopf[1]
    return [(pfad, titel, _aktuell_im_web(pfad, titel, stand)) for pfad, titel in dateien.items() if _schema_im_web(pfad, titel, stand)]


def _liste_vom(tag: date) -> list[str]:
    """Dateien der Terminliste mit diesem Prüfungstag; die geöffnete zählt nicht, ihr Datum ist aus der Datei genauer bekannt."""
    s = steuerung()
    return [pfad for pfad, am, _titel in s.termine if am == tag and os.path.normcase(pfad) != os.path.normcase(s.termin_pfad)]


def _die_eine(pfade: list[str]) -> str:
    """Die Datei, um die es geht: die einzige, sonst die einzige, die in der Web-Version steht (daneben liegt vielleicht eine Kopie)."""
    im_web = {t.schema for t in (_gesehen() or ("", []))[1]}
    zugeordnet = [p for p in pfade if _schemas(p) & im_web]
    return zugeordnet[0] if len(zugeordnet) == 1 else pfade[0] if len(pfade) == 1 else ""


def datei_zum_titel(titel: str) -> str:
    """Die Termin-Datei zu einem Termin der Web-Version, "" wenn keine oder mehrere passen. Heißt keine mehr so (Datum geändert und noch
    einmal veröffentlicht), die, aus der er kam oder in die zuletzt geholt wurde."""
    s = steuerung()
    dateien = [*((pfad, seiner) for pfad, _am, seiner in s.termine), *s.termine_ohne_tag]
    gleiche = [pfad for pfad, seiner in dateien if seiner == titel]
    if not gleiche:
        kennung, termine = _gesehen() or ("", [])
        bekannt = {os.path.normcase(p) for t in termine if t.titel == titel for p in _geholt_merker(kennung, t.schema)[1]}
        gleiche = [pfad for pfad, _titel in dateien if os.path.normcase(pfad) in bekannt]
    return _die_eine(gleiche)


def datei_fuer(aktion: str, u: container_weg.Umfeld) -> str:
    """Ohne geöffneten Termin: welche Datei zu öffnen ist, um `aktion` auszuführen; "" wenn das der Nutzer wählen muss."""
    if aktion == "holen" and u.offen_andere:
        return datei_zum_titel(u.offen_andere[0])
    tag = lies_pruefungsdatum(u.tag)
    if aktion == "veroeffentlichen":  # nur die, bei denen noch etwas zu tun ist
        stand = _stand_jetzt(steuerung().lage)
        return _die_eine([pfad for pfad, _titel, fertig in (_termine_am(tag, stand) if tag else _ohne_tag_im_web(stand)) if not fertig])
    if tag is None:
        return ""
    return _die_eine([pfad for pfad, am, _titel in steuerung().termine if am == tag])


def _schema_im_web(pfad: str, titel: str, stand) -> str:
    """Unter welcher Kennung diese Termin-Datei in der Web-Version steht: nach der Zuordnung, sonst (umbenannt, verschoben, Kopie) nach dem
    Titel, wenn es ihn dort genau einmal gibt; bei mehreren der jüngste, den die geöffnete Datei kennt. "" wenn gar nicht."""
    termine = stand[1] if stand is not None else []
    zugeordnet = next((t.schema for t in termine if t.schema in _schemas(pfad)), "")
    gleiche = [t for t in termine if titel and t.titel == titel]
    if len(gleiche) > 1:
        gleiche = [t for t in gleiche if t.kennung in _bekannte_kennungen(pfad)][-1:]
    return zugeordnet or (gleiche[0].schema if gleiche else "")


def _bekannte_kennungen(pfad: str | None) -> frozenset[str]:
    """Alle Web-Termine, die die geöffnete Datei kennt: aus ihr veröffentlicht oder schon einmal in sie geholt. Leer für jede andere Datei. Liest
    nicht selbst (`_termin_kopf`, das seinerseits hier nachsieht)."""
    s = steuerung()
    hier = pfad and os.path.normcase(os.path.abspath(pfad)) == os.path.normcase(s.termin_pfad)
    return s.zahlen.bekannt if hier else frozenset()


def _eigene_termine(stand, adresse: str | None = None, zaehlt: Callable[[TerminStand], bool] = lambda _t: True) -> set[str]:
    """Die Schemata aller Web-Termine dieses Stands, die zur geöffneten Datei gehören. Das sind auch frühere Veröffentlichungen, nicht nur die
    zuletzt gemerkte: Beim Holen nimmt das Programm alle mit, die es kennt. Kennt es keinen (anderswo veröffentlicht), zählt der Titel. Er zählt
    auch, wenn keine andere Datei der Terminliste so heißt; dann fragt das Holen, woraus.
    `adresse`: zu der die gemerkte Zuordnung gehören muss, "" für keine, None für die eigene Web-Version. `zaehlt`: welche früheren."""
    if stand is None:
        return set()
    pfad = steuerung().termin_pfad
    adresse = _eigene_adresse() if adresse is None else adresse
    gemerkt = {desktop_web.zuordnung_lesen(adresse, pfad), desktop_web.ersatz_lesen(adresse, pfad)} if adresse and pfad else set()
    titel = _titel_hier(pfad)  # liest die Datei neu, wenn nötig
    bekannt = _bekannte_kennungen(pfad)
    eigene = {t.schema for t in stand[1] if t.schema in gemerkt or t.kennung in bekannt and zaehlt(t)}
    if titel and (not eigene or os.path.normcase(datei_zum_titel(titel)) == os.path.normcase(os.path.abspath(pfad))):
        eigene |= {t.schema for t in stand[1] if t.titel == titel}
    return eigene


def _termine_am(tag: date, stand) -> list[tuple[str, str, bool]]:
    """(Datei, Titel, steht mit dem letzten Stand in der Web-Version?) für jede Datei der Terminliste mit diesem Prüfungstag. Das Datum allein
    genügt nicht: Am selben Tag kann es zwei Prüfungen geben (Prüfung 9)."""
    return [(pfad, titel, _aktuell_im_web(pfad, titel, stand)) for pfad, am, titel in steuerung().termine if am == tag]


def _aktuell_im_web(pfad: str, titel: str, stand) -> bool:
    """Steht diese Datei in der Web-Version, und zwar mit ihrem letzten Stand?"""
    schema = _schema_im_web(pfad, titel, stand)
    return bool(schema) and not _merker(f"geaendert/{stand[0]}/{schema}")


def ziel_setzen(pfad: str = "", auswahl: str = "") -> None:
    """Nach dem Öffnen von `pfad` gleich zu „Richter am Handy“, dort `auswahl` (wie `RichterHandyAnsicht.filter_setzen`)."""
    steuerung().ziel = (os.path.abspath(pfad) if pfad else "", auswahl)


def ziel_nehmen(pfad: str | None) -> str:
    """Einmal, und nur für die Datei, für die es gedacht war."""
    fuer, auswahl = steuerung().ziel
    ziel_setzen()
    return auswahl if pfad and fuer and os.path.normcase(fuer) == os.path.normcase(os.path.abspath(pfad)) else ""


def _geholt_merker(kennung: str, schema: str) -> tuple[str, list[str]]:
    """(Prüfsumme, Dateien, in die dieser Stand geholt wurde), die jüngste zuerst; ("", []) ohne Merker."""
    try:
        summe, pfade = json.loads(str(_merker(f"geholt/{kennung}/{schema}") or ""))
        return str(summe), [str(p) for p in pfade]
    except (ValueError, TypeError):
        return "", []


def _geholt_merken(kennung: str, schema: str, summe: str, pfad: str) -> None:
    alt, pfade = _geholt_merker(kennung, schema)
    pfade = [p for p in pfade if alt == summe and os.path.normcase(p) != os.path.normcase(pfad)]
    _merken(f"geholt/{kennung}/{schema}", json.dumps([summe, [pfad, *pfade][:5] if pfad else pfade]))


def _zurueckgenommen(kennung: str, schema: str) -> tuple[list[str], list[str]] | None:
    """Ließ sich ein überholter Beleg nicht aus der Datei nehmen (gerade gesperrt, Programm beendet), steht das hier: (Dateien, in denen er
    vielleicht noch steht; Dateien, in die danach wirklich geholt wurde). Solange es das gibt, zählt ein Beleg nur in den zweiten: Auch eine
    Kopie oder die umbenannte Datei trägt den überholten. None: Es gilt, was die Dateien sagen."""
    text = _merker(f"zurueckgenommen/{kennung}/{schema}")
    if not text:
        return None
    try:
        offen, gut = json.loads(str(text))
        return [str(p) for p in offen], [str(p) for p in gut]
    except (ValueError, TypeError, RecursionError):
        return [""], []  # unlesbar: Dann gilt keiner, bis wieder geholt ist


def _zurueckgenommen_merken(kennung: str, schema: str, pfad: str, steht_noch: bool, gut: bool = False) -> None:
    """`steht_noch`: vor dem Schreiben in die Datei. Danach, nur wenn es gelang, ohne; `gut`: Sie trägt jetzt einen richtigen Beleg."""
    if (bisher := _zurueckgenommen(kennung, schema)) is None and not steht_noch:
        return
    pfad = os.path.normcase(os.path.abspath(pfad)) if pfad else ""
    offene, gute = ([p for p in teil if p and p != pfad] for teil in bisher or ((), ()))
    offene, gute = [*offene, *([pfad] if steht_noch else [])], [*gute, *([pfad] if gut else [])]
    _merken(f"zurueckgenommen/{kennung}/{schema}", json.dumps([offene, gute]) if offene else None)


def _beleg_in(pfad: str, kennung: str, schema: str) -> str | None:
    """Was diese Datei zu dem Web-Termin belegt, soweit gelesen; "" auch für einen zurückgenommenen Beleg, der noch darin steht."""
    pfad = os.path.normcase(pfad)
    belege = steuerung().belege.get(pfad)
    summe = belege.get((kennung, schema)) if isinstance(belege, dict) else None
    if summe and (zurueck := _zurueckgenommen(kennung, schema)) is not None and pfad not in zurueck[1]:
        return ""
    return summe


def _ergebnisse_gemerkt(kennung: str, schema: str) -> str | None:
    """Prüfsumme des zuletzt geholten Stands. Ist der Merker verloren, weiß es vielleicht noch die geöffnete Datei."""
    return _geholt_merker(kennung, schema)[0] or _beleg_hier(kennung, schema)


def _beleg_hier(kennung: str, schema: str) -> str | None:
    pfad = steuerung().termin_pfad
    return _beleg_in(pfad, kennung, schema) if pfad else None


def _beleg_fehlt(kennung: str, schema: str) -> str:
    """Warum keine Termin-Datei den gemerkten Stand belegt; "" wenn es eine tut. Liest keine Datei: Es gilt, was
    `_belege_auffrischen` zuletzt fand."""
    grund, pfad = _beleg_grund(kennung, schema)
    return f"{grund}:\n{pfad}" if pfad else grund


_FEHLT_HIER = "In der geöffneten Datei fehlt vielleicht etwas aus dem Web, oder es steht dort anders"
_FEHLT_DORT = "In der Datei, in die sie geholt wurden, fehlt vielleicht etwas aus dem Web, oder es steht dort anders"


def _beleg_grund(kennung: str, schema: str) -> tuple[str, str]:
    """`_beleg_fehlt` als (Grund, Datei oder "")."""
    s = steuerung()
    summe, pfade = _geholt_merker(kennung, schema)
    hier = _beleg_hier(kennung, schema)
    if hier == summe or not summe:
        return "", ""
    if hier == "":  # beim Holen fehlte etwas, oder danach kam ein älterer Wert aus einer Kopie zurück
        return _FEHLT_HIER, s.termin_pfad
    if hier is not None:  # Eine ältere Kopie ist geöffnet, mit der gerade gearbeitet wird.
        return "In der geöffneten Datei fehlt der zuletzt geholte Stand", s.termin_pfad
    if not pfade:
        return "In welche Datei die Ergebnisse geholt wurden, ist nicht bekannt.", ""
    belege = [s.belege.get(os.path.normcase(p)) for p in pfade]
    if any(_beleg_in(p, kennung, schema) == summe for p in pfade):
        return "", ""
    if None in belege and _merker(f"unterschiede/{kennung}/{schema}") == summe:  # gleich nach dem Start: Nur Unterschiede blieben übrig
        return _FEHLT_DORT, pfade[belege.index(None)]
    if None in belege:
        return "", ""  # noch nicht nachgesehen (nur für die Anzeige; vor jeder Rückfrage wird gelesen)
    if anders := next((p for p in pfade if _beleg_in(p, kennung, schema) == ""), ""):
        return _FEHLT_DORT, anders
    return {web_beleg.FEHLT: "Die Datei, in die sie geholt wurden, ist nicht mehr da",
            web_beleg.UNLESBAR: "Die Datei, in die sie geholt wurden, lässt sich gerade nicht lesen"}.get(
        belege[0] if isinstance(belege[0], str) else "", "In der Datei, in die sie geholt wurden, stehen sie nicht mehr. Vielleicht "
        "wurde eine ältere Kopie eingespielt"), pfade[0]


def _alles_bestaetigt(kennung: str, t: TerminStand) -> bool:
    """Der Beleg fehlt nur, weil in der Datei etwas anderes steht als im Web. Das hat der Nutzer bestätigt, und seitdem hat sich weder dort noch in
    der Datei etwas geändert (`_Unterschiede.merken`). Nur für die Anzeige."""
    grund, pfad = _beleg_grund(kennung, t.schema)
    return grund in (_FEHLT_HIER, _FEHLT_DORT) and (
        steuerung().bestaetigt.get(os.path.normcase(pfad), {}).get((kennung, t.schema)) == t.pruefsumme)


#: (Kennung der Datenbank, Schema des Web-Termins) -> (was anders steht, schon bestätigt?)
Anders = dict[tuple[str, str], list[tuple[BekannteAbweichung, bool]]]


def _belegt(kennung: str, schema: str) -> bool:
    return not _beleg_fehlt(kennung, schema)


def _belege_aus(pfad: str) -> web_beleg.Belege | str:
    """Was die Datei belegt. Ist die Tabelle der veröffentlichten Starts beschädigt, gilt auch ein lesbarer Beleg nicht: Dann ist unklar, was
    in der Datei sonst noch fehlt, und das Programm fragt lieber nach."""
    belege = web_beleg.belege_der_datei(pfad)
    if belege and isinstance(belege, dict):
        try:
            with closing(oeffne_termin_lesend(pfad)) as conn:
                lesen_begrenzen(conn)
                conn.execute("PRAGMA busy_timeout = 2000")
                web_beleg.starter_lesen(conn)
        except (sqlite3.Error, OSError, ValueError):
            return web_beleg.UNLESBAR
    return belege


def _belege_nachlesen(schluessel: str, pfad: str) -> None:
    """Belege, bekannte Abweichungen und Bestätigtes einer nicht geöffneten Datei, nur lesend."""
    s, stand = steuerung(), dateistand(pfad)
    belege = _belege_aus(pfad)
    lesbar = bool(belege) and isinstance(belege, dict)
    s.anders[schluessel] = _lesend(pfad, _anders_lesen) if lesbar else {}
    s.bestaetigt[schluessel] = _lesend(pfad, _bestaetigt_lesen) if lesbar else {}
    s.belege[schluessel], s.beleg_stand[schluessel] = belege, stand


_LEER = dict.fromkeys(spalte for spalten in WERT_GRUPPEN.values() for spalte in spalten)


def _start_werte(conn) -> dict[str, dict[str, str]]:
    """Start -> was in der Datei bei ihm steht, je Angabe als Prüfsumme (seine Prüfung unter "pruefung"); ohne Starts, die sich gleichen."""
    ergebnisse, starts = ergebnisse_je_teilnehmer(conn), list_teilnehmer(conn)
    wer = [_kurz_gehasht(t.get("startnummer"), t.get("nachname"), t.get("vorname") or "") for t in starts]
    return {w: {"pruefung": _kurz_gehasht(*(t.get(feld) for feld in ("art", "stufe", "disziplin", "rufname_hund", "keine_teilnahme"))), **{
        gruppe: _kurz_gehasht(*wert) for gruppe, wert in werte_je_gruppe({**_LEER, **(ergebnisse.get(t["id"]) or {})}).items()}}
        for w, t in zip(wer, starts) if wer.count(w) == 1}


def _dazu_im_web(eintragungen: list[Eintragung], hier: dict[str, dict[str, str]]) -> str | None:
    """Was in der Datei zu dem steht, was im Web eingetragen ist, zum Merken beim Bestätigen (null: Den Start gibt es darin nicht); None, wenn es
    sich nicht vergleichen lässt."""
    dazu = {}
    try:
        for e in eintragungen:
            gruppen = [g for g, wert in werte_je_gruppe({**_LEER, **e.ergebnis}).items() if not ist_leer(wert)]
            if gruppen:
                start = _kurz_gehasht(e.nummer, e.nachname, e.vorname)
                dazu[start] = {g: hier[start][g] for g in ("pruefung", *gruppen)} if start in hier else None
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None
    return json.dumps(dazu, sort_keys=True)


def _noch_so(datei: dict, hier: dict[str, dict[str, str]]) -> bool:
    """Steht in der Datei zu allem, was beim Bestätigen im Web war, noch dasselbe? Was seitdem nur in der Datei dazukam, hat im Web kein
    Gegenstück; ein gelöschter, zurückgekommener, umgemeldeter oder nicht mehr eindeutiger Start zählt als Änderung."""
    return all(start not in hier if werte is None else isinstance(werte, dict) and start in hier and werte.items() <= hier[start].items()
               for start, werte in datei.items())


def _bestaetigt_lesen(conn) -> dict[tuple[str, str], str]:
    """(Kennung der Datenbank, Schema) -> Stand im Web, dessen Unterschiede zur Datei der Nutzer alle bestätigt hat und bei dem sich in der Datei
    seither nichts geändert hat."""
    staende = web_beleg.bestaetigte_staende(conn)
    hier = _start_werte(conn) if staende else {}
    return {wo: summe for wo, (summe, datei) in staende.items() if _noch_so(datei, hier)}


def _bestaetigung(a: BekannteAbweichung) -> tuple[str, str]:
    """(wozu, Prüfsumme der beiden Werte) für web_beleg.bestaetigt_merken, wie in `_paare`."""
    return _kurz_gehasht(*a.wer, a.gruppe), _kurz_gehasht(*a.werte)


def _anders_lesen(conn) -> Anders:
    """Was in geholten Web-Terminen absichtlich anders steht, und ob der Nutzer genau das schon bestätigt hat. Wirft, wenn die Datei gerade gesperrt ist."""
    conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()  # die Leser in web_beleg hielten eine Sperre für „nichts vermerkt“
    gefunden = bekannte_abweichungen(conn)
    schon = {kennung: web_beleg.bestaetigt_lesen(conn, kennung) or {} for kennung in {k for k, _schema in gefunden}}
    return {(kennung, schema): [(a, schon[kennung].get(schema, {}).get(wozu) == summe) for a in liste for wozu, summe in [_bestaetigung(a)]]
            for (kennung, schema), liste in gefunden.items()}


def _anders_auffrischen(conn, pfad: str) -> None:
    """Für die geöffnete Datei, nur aus dem Fenster-Thread. Ist sie gerade gesperrt, gilt, was zuletzt darin stand, und
    `_termin_kopf` wartet nicht gleich noch einmal."""
    try:
        with _kurz_warten(conn):
            steuerung().anders[os.path.normcase(pfad)] = _anders_lesen(conn)
    except sqlite3.Error as fehler:
        if getattr(fehler, "sqlite_errorcode", 0) & 0xFF in _VORUEBERGEHEND:
            steuerung().kopf_pause = time.monotonic() + _KOPF_PAUSE_SEKUNDEN


def _lesend(pfad: str, lesen: Callable) -> dict:
    """`lesen(conn)` an einer nicht geöffneten Datei; {} wenn sie sich nicht lesen lässt."""
    try:
        with closing(oeffne_termin_lesend(pfad)) as conn:
            lesen_begrenzen(conn)
            conn.execute("PRAGMA busy_timeout = 2000")
            return lesen(conn)
    except (sqlite3.Error, OSError, ValueError):
        return {}


def _abweichende_starts(stand, termin: TerminStand) -> int:
    """Bei wie vielen Starts dieses geholten Web-Termins in der Datei absichtlich noch etwas anderes steht, ohne schon Bestätigtes."""
    if any(_offene(stand, [termin])):
        return 0
    s, kennung = steuerung(), stand[0]
    for pfad in (s.termin_pfad, *_geholt_merker(kennung, termin.schema)[1]):
        if pfad and _beleg_in(pfad, kennung, termin.schema) == termin.pruefsumme:
            return len({a.ziel_id for a, bestaetigt in s.anders.get(os.path.normcase(pfad), {}).get((kennung, termin.schema), ()) if not bestaetigt})
    return 0


def _belege_auffrischen(staende, frist: float = _BELEG_SEKUNDEN) -> None:
    """Liest die Belege der geöffneten Datei und aller Dateien, in die diese Stände geholt wurden, nur lesend und nur im
    Hintergrund. Antwortet eine Datei nicht rechtzeitig, zählt sie als nicht lesbar."""
    s = steuerung()
    termine = [(stand[0], t.schema) for stand in staende if stand is not None for t in stand[1]]
    if not termine:
        return
    pfade = {os.path.normcase(p): p for p in (
        *(p for kennung, schema in termine for p in _geholt_merker(kennung, schema)[1]), s.termin_pfad) if p}
    ende = time.monotonic() + frist

    def lesen(schluessel: str) -> None:
        _belege_nachlesen(schluessel, pfade[schluessel])

    def warten(faden: threading.Thread) -> bool:
        faden.join(max(0.0, ende - time.monotonic()))
        return not faden.is_alive()

    faeden = {}
    for pfad in pfade:
        alt = s.beleg_faeden.get(pfad)
        if alt is not None and not warten(alt):  # nicht noch einen Faden auf dasselbe tote Laufwerk ansetzen
            s.belege[pfad] = web_beleg.UNLESBAR
            continue
        faeden[pfad] = s.beleg_faeden[pfad] = threading.Thread(target=lesen, args=(pfad,), daemon=True)
        faeden[pfad].start()
    for pfad, faden in faeden.items():
        if not warten(faden):
            s.belege[pfad] = web_beleg.UNLESBAR
    for kennung, schema in termine:
        summe, bekannt = _geholt_merker(kennung, schema)
        if summe and _beleg_hier(kennung, schema) == summe and os.path.normcase(s.termin_pfad) not in map(os.path.normcase, bekannt):
            _geholt_merken(kennung, schema, summe, s.termin_pfad)  # verschoben oder kopiert: ab jetzt auch hier nachsehen


def _belege_anstossen(stand) -> None:
    """Für die Anzeige: im Hintergrund nachsehen, höchstens alle zehn Sekunden."""
    s = steuerung()
    if not AUTOMATISCH or s.belege_laufen or time.monotonic() - s.belege_zeit < _BELEGE_FRISCH_SEKUNDEN:
        return
    s.belege_laufen, vorher = True, (dict(s.belege), dict(s.anders), dict(s.bestaetigt))

    def laufen() -> None:
        try:
            _belege_auffrischen([stand])
        finally:
            s.belege_zeit, s.belege_laufen = time.monotonic(), False
        if (s.belege, s.anders, s.bestaetigt) != vorher:
            try:
                s.geaendert.emit()
            except RuntimeError:  # Programm wird gerade beendet
                pass

    threading.Thread(target=laufen, daemon=True).start()


def _veraltet() -> bool:
    """Gehört die eigene Web-Version zu einer älteren Programmversion?"""
    seine = version_aus(str(_merker("eigener", "") or ""))
    return seine is not None and seine < version_aus(VERSION)


def versions_hinweis() -> tuple[str, str] | None:
    """(Titel, Erklärung) für den Überblick, wenn der eigene Container zu einer anderen Version gehört (Marco 25.12.2026: früh
    erinnern, nicht erst am Prüfungstag). Liest nur den Merker, also sofort und ohne Podman."""
    if not verfuegbar():
        return None
    version = str(_merker("eigener", "") or "")
    seine, unsere = version_aus(version), version_aus(VERSION)
    if seine is None or seine == unsere:
        return None
    if seine > unsere:
        return ("Die Web-Version ist neuer als das Programm", f"Web-Version {version}, Programm {VERSION}. Bitte das Programm aktualisieren")
    return ("Die Web-Version für die Richter passt nicht mehr", f"Web-Version {version}, Programm {VERSION}. Bitte vor der Prüfung "
            "aktualisieren, das braucht Internet. Ohne startet sie nicht")


def weg() -> str:
    """„rechner“ (Web-Version hier) oder „server“ (eigener Server). Ohne Wahl entscheidet die gespeicherte Adresse."""
    gewaehlt = str(_merker("weg") or "")
    if gewaehlt in ("rechner", "server"):
        return gewaehlt
    adresse = desktop_web.einstellungen_lesen().adresse
    return "server" if adresse and not ist_eigene_adresse(adresse) else "rechner"


def _eigene_adresse() -> str:
    return Rahmen(VERSION, "").adresse


def _gespeicherte_verbindung(fuer: str) -> desktop_web.WebEinstellungen:
    try:
        return desktop_web.WebEinstellungen(*(str(x) for x in json.loads(str(_merker(f"verbindung/{fuer}") or ""))))
    except (ValueError, TypeError):
        return desktop_web.WebEinstellungen()


def verbindung_merken(fuer: str, e: desktop_web.WebEinstellungen) -> None:
    if e.adresse and ist_eigene_adresse(e.adresse) == (fuer == "rechner"):
        _merken(f"verbindung/{fuer}", json.dumps([e.adresse, e.benutzer, e.fingerabdruck]))


def verbindung_zum_weg() -> None:
    """Jeder Weg hat seine eigene Verbindung: Gilt gerade die des anderen, wird sie gemerkt und die passende geholt. So geht Veröffentlichen
    und Holen nie an die andere Seite. Das Passwort hängt an der Adresse und bleibt, wo es ist."""
    if not verfuegbar():
        return
    e, ziel = desktop_web.einstellungen_lesen(), weg()
    if not e.adresse or ist_eigene_adresse(e.adresse) == (ziel == "rechner"):
        if not e.adresse and _gespeicherte_verbindung(ziel).adresse:
            desktop_web.einstellungen_speichern(_gespeicherte_verbindung(ziel))
        return
    verbindung_merken("server" if ziel == "rechner" else "rechner", e)
    desktop_web.einstellungen_speichern(_gespeicherte_verbindung(ziel))


def rechner_verbindung() -> desktop_web.WebEinstellungen:
    """Die Verbindung zur Web-Version auf diesem Rechner, auch während der eigene Server gewählt ist."""
    e = desktop_web.einstellungen_lesen()
    return e if ist_eigene_adresse(e.adresse) else _gespeicherte_verbindung("rechner")


def _schemas(pfad: str) -> set[str]:
    """Die Termine in der Web-Version auf diesem Rechner, die zu dieser Termin-Datei gehören."""
    adresse = _eigene_adresse()
    return {x for x in (desktop_web.zuordnung_lesen(adresse, pfad), desktop_web.ersatz_lesen(adresse, pfad)) if x} if pfad else set()


def _veroeffentlicht(pfad: str | None, lage: Lage | None) -> bool | None:
    """Steht der Termin in der Web-Version auf diesem Rechner? Die Zuordnung allein genügt nicht: Dort kann jemand ihn gelöscht haben.
    None: Die Liste der Termine ist nicht bekannt."""
    liste = _stand_jetzt(lage)
    if pfad and liste is not None and _schema_im_web(pfad, _titel_hier(pfad), liste):
        return True
    if not pfad or not desktop_web.zuordnung_lesen(_eigene_adresse(), pfad):
        return False
    return False if liste is not None and lage is not None and lage.stand is not None else None


def _titel_hier(pfad: str) -> str:
    """Der Titel des geöffneten Termins; "" für jede andere Datei."""
    s = steuerung()
    return _termin_kopf(s.termin_conn)[1] if pfad and os.path.normcase(os.path.abspath(pfad)) == os.path.normcase(s.termin_pfad) else ""


def _alles_gesehen(lage: Lage | None) -> bool:
    """Kennt das Programm alles, was in der Web-Version steht? Läuft sie, liest es laufend nach. Gestoppt nur, wenn es sie selbst gestoppt
    und erst danach gelesen hat: Lief sie ohne das Programm weiter, kann noch etwas dazugekommen sein."""
    if lage is not None and lage.zustand == "laeuft":
        return lage.ergebnisse.get("") is not None
    return bool(_merker("endstand"))


def _endstand_pruefen(stand: Stand) -> None:
    """Der Merker gilt nur, solange die Web-Version seitdem nicht wieder lief, auch nicht ohne das Programm."""
    if stand.irgendetwas_laeuft or stand.generation is None or stand.generation.herkunft != _merker("endstand"):
        _merken("endstand", None)


def _endstand_weiter(vorher: str, jetzt: str) -> None:
    """Das Programm hat nur die Datenbank kurz gestartet, um sie zu lesen: Was beim Stoppen galt, gilt weiter."""
    if vorher == _merker("endstand"):
        _merken("endstand", jetzt)


def _vorbereitet(version: str) -> container_weg.Vorbereitet:
    return container_weg.Vorbereitet.lesen(str(_merker("vorbereitet") or ""), version)


def _probiert_merken(ja: bool) -> None:
    v = _vorbereitet(VERSION)
    if v.version:
        _merken("vorbereitet", replace(v, probiert=ja).als_text())


def freigabe_bestaetigt() -> str:
    """TT.MM.JJJJ, wenn der Nutzer den Zugriff der Handys an diesem Rechner und für diesen Port selbst bestätigt hat, sonst ""."""
    try:
        am, rechner, port = json.loads(str(_merker("freigabe_bestaetigt") or ""))
        datetime.strptime(am, "%d.%m.%Y")
    except (ValueError, TypeError, RecursionError):
        return ""
    return str(am) if (rechner, port) == (socket.gethostname(), steuerung().rahmen_holen().port_netz) else ""


def _bestaetigung_vergessen() -> None:
    _merken("freigabe_bestaetigt", None)
    v = _vorbereitet(VERSION)
    if v.bestaetigt:
        _merken("vorbereitet", replace(v, netz=False, bestaetigt=False).als_text())


def _freigabe_vergessen() -> None:
    """Der Zugriff ist zu oder soll es sein: Bis das Programm selbst wieder „frei“ liest, zählt nichts Früheres."""
    _merken("freigabe_bestaetigt", None)
    v = _vorbereitet(VERSION)
    if v.netz or v.bestaetigt:
        _merken("vorbereitet", replace(v, netz=False, bestaetigt=False).als_text())


def _versuchen(tun: Callable[[], object], sonst=None):
    """Für die Hintergrundläufe ohne Auftrag: Eine unerwartete Antwort darf sie nie bis zum Neustart anhalten."""
    try:
        return tun()
    except (ContainerFehler, OSError, ValueError, KeyError, RuntimeError):
        return sonst
    except Exception as exc:  # noqa: BLE001 - ein Programmfehler gehört trotzdem ins Protokoll
        fehler_protokollieren(exc)
        return sonst


def _gesehen_merken(ergebnisse, projekt: str = "") -> None:
    """Was in der Web-Version zuletzt stand. So weiß das Programm auch nach dem Stoppen, was noch nicht geholt ist."""
    if ergebnisse is not None:
        kennung, termine = ergebnisse
        _merken(f"gesehen/{projekt or '-'}", json.dumps([kennung, [
            [t.schema, t.titel, t.pruefsumme, t.web_aenderungen, t.ergebnisse, t.letzte, t.kennung] for t in termine]]))


def _gesehen(projekt: str = "") -> tuple[str, list[TerminStand]] | None:
    try:
        kennung, termine = json.loads(str(_merker(f"gesehen/{projekt or '-'}") or ""))
        return str(kennung), [TerminStand(schema, _einzeilig(titel, 424), *rest) for schema, titel, *rest in termine]
    except (ValueError, TypeError):
        return None


@dataclass(frozen=True)
class _Offen:
    """Prüfungen, deren Eintragungen nach dem zuletzt gesehenen Stand nicht oder vielleicht nicht geholt sind."""
    hier: tuple[str, ...] = ()  # des geöffneten Termins
    andere: tuple[str, ...] = ()
    unklar: tuple[str, ...] = ()  # aus beiden: Es steht nur nicht fest, ob alles geholt ist
    grund: str = ""  # warum, und was zu tun ist
    bestaetigt_hier: bool = False  # Unterschiede zum Web, die der Nutzer schon bestätigt hat
    bestaetigt_andere: bool = False


def _offen_lesen() -> _Offen:
    _termin_kopf(steuerung().termin_conn)  # hat sich die geöffnete Datei geändert, gilt zuerst, was sie jetzt belegt
    gesehen = _gesehen()
    if gesehen is None:
        return _Offen()
    _belege_anstossen(gesehen)
    eigene, hier, andere, sicher, gruende, bestaetigt = _eigene_termine(gesehen), [], [], set(), {}, [False, False]
    for t in gesehen[1]:
        if not any(offene_ergebnisse((gesehen[0], [t]), _ergebnisse_gemerkt, _belegt)):
            continue
        # Nur ohne Beleg in der Datei ist es „unklar“; hat das Programm nie etwas geholt, ist sicher etwas offen.
        belegbar = _ergebnisse_gemerkt(gesehen[0], t.schema) == t.pruefsumme
        if belegbar and _alles_bestaetigt(gesehen[0], t):
            bestaetigt[t.schema not in eigene] = True
            continue
        (hier if t.schema in eigene else andere).append(t.titel)
        if belegbar:
            gruende.setdefault(t.titel, _beleg_grund(gesehen[0], t.schema)[0])
        else:
            sicher.add(t.titel)
    gruende = {titel: grund for titel, grund in gruende.items() if titel not in sicher}
    return _Offen(tuple(hier), tuple(andere), tuple(gruende), " ".join(map(_was_tun, dict.fromkeys(gruende.values()))), *bestaetigt)


def _was_tun(grund: str) -> str:
    """Der Grund aus `_beleg_grund` als Satz mit dem Weg weiter."""
    if grund not in (_FEHLT_HIER, _FEHLT_DORT):
        return f"{grund.rstrip('.')}. Bitte noch einmal holen."
    s = steuerung()
    zuerst = " und ".join(filter(None, ("öffne diesen Termin" if grund == _FEHLT_DORT else "",
                                        "" if container_weg.laeuft_vielleicht(s.lage, s.antwortet) else "wähle „Starten“")))
    return (f"{grund}. Was genau, nennt die Frage beim Stoppen{f' ({zuerst}, dann stoppen)' if zuerst else ''}. Soll der Wert aus dem Web gelten, trag "
            "ihn unter „Ergebnisse eintragen“ ein und hole noch einmal. Soll deine Datei so bleiben, bestätige es in dieser Frage.")


def offene_termine() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(des geöffneten Termins, andere), auch die nur unklaren."""
    offen = _offen_lesen()
    return offen.hier, offen.andere


def offen_satz() -> str:
    """Für Meldungen: „Noch nicht geholt: …“ oder „Unklar, ob alles geholt ist: …“; "" wenn alles geholt ist."""
    offen = _offen_lesen()
    alle = dict.fromkeys((*offen.hier, *offen.andere))
    sicher, unklar = [t for t in alle if t not in offen.unklar], [t for t in alle if t in offen.unklar]
    return ". ".join(filter(None, (f"Noch nicht geholt: {'; '.join(sicher)}" if sicher else "",
                                   f"{container_weg.UNKLAR_GEHOLT}: {'; '.join(unklar)}" if unklar else "")))


def sicherung_hinweis() -> str:
    """Für die Datensicherung: welche Ergebnisse der Richter darin fehlen oder vielleicht fehlen, weil sie nicht geholt sind. "" wenn davon nichts
    bekannt ist; sieht nur in den Merkern nach."""
    offen = _offen_lesen() if verfuegbar() else _Offen()
    alle = dict.fromkeys((*offen.hier, *offen.andere))
    sicher = [t for t in alle if t not in offen.unklar]
    return " ".join(filter(None, (
        f"Nicht in der Sicherung: Ergebnisse der Richter, die noch nicht geholt sind ({'; '.join(sicher)}). Hol sie am besten vorher: links "
        "„Richter am Handy“ → „Ergebnisse der Richter holen…“." if sicher else "",
        f"Unklar, ob alle Ergebnisse der Richter in der Sicherung sind: {'; '.join(offen.unklar)}. {offen.grund}" if offen.unklar else "")))


def _anders_im_web() -> tuple[int, int]:
    """Wie offene_termine: Starts, bei denen in einem geholten Web-Termin noch etwas anderes steht, (des geöffneten Termins, andere)."""
    if (gesehen := _gesehen()) is None:
        return 0, 0
    eigene, zahl = _eigene_termine(gesehen), [0, 0]
    for t in gesehen[1]:
        zahl[t.schema not in eigene] += _abweichende_starts(gesehen, t)
    return zahl[0], zahl[1]


def offene_titel() -> list[str]:
    hier, andere = offene_termine()
    return [*hier, *andere]


def _termin_kopf(conn) -> tuple[date | None, str]:
    """(Prüfungsdatum, Titel) des geöffneten Termins. Hat jemand anders die Datei gesperrt, wartet das Fenster nur kurz, und es gilt, was
    zuletzt darin stand; erst nach einer Pause sieht es wieder nach."""
    if conn is None:
        return None, ""
    s = steuerung()
    if s.kopf_von != id(conn):
        s.kopf, s.kopf_von, s.kopf_pause = (None, ""), id(conn), float("-inf")
        s.zahlen, s.zahlen_von = _Zahlen(), None  # die des vorigen Termins gelten nicht, auch wenn sich dieser gerade nicht lesen lässt
    if time.monotonic() >= s.kopf_pause:
        try:
            with _kurz_warten(conn):
                veranstaltung = get_veranstaltung(conn) or {}
                s.kopf = lies_pruefungsdatum(veranstaltung.get("datum")), desktop_web._termin_titel(conn)
                stand = id(conn), conn.total_changes, conn.execute("PRAGMA data_version").fetchone()[0]
                if stand != s.zahlen_von:
                    zahlen = _zahlen_lesen(conn, veranstaltung)
                    _belege_hier_nachlesen(conn, zahlen)
                    s.zahlen, s.zahlen_von = zahlen, stand
        except sqlite3.Error:
            s.kopf_pause = time.monotonic() + _KOPF_PAUSE_SEKUNDEN
        except Exception as exc:  # noqa: BLE001 - ohne diese Angaben geht es auch
            s.kopf_pause = time.monotonic() + _KOPF_PAUSE_SEKUNDEN
            fehler_protokollieren(exc)
        else:
            _geaendert_merken(conn)
    return s.kopf


def _belege_hier_nachlesen(conn, zahlen: _Zahlen) -> None:
    """Auch gleich nach dem Öffnen: Die Datei kann inzwischen durch eine ältere ersetzt sein."""
    s = steuerung()
    if conn is not s.termin_conn or not s.termin_pfad:
        return
    hier = os.path.normcase(s.termin_pfad)
    belege = _wenn_lesbar(web_beleg.belege_lesen_streng, conn, {})
    bestaetigt = _wenn_lesbar(_bestaetigt_lesen, conn, {})
    s.belege[hier] = belege if zahlen.veroeffentlicht is not None else web_beleg.UNLESBAR  # wie in `_belege_aus`
    s.bestaetigt[hier] = bestaetigt


@dataclass(frozen=True)
class _Zahlen:
    """Was die Vorbereitung sonst noch aus der geöffneten Termin-Datei braucht."""
    ohne_nummer: int = 0
    richter: int = 0
    starter: dict[int, str] = field(default_factory=dict)  # Teilnehmer-ID -> `_starter_summe`
    # So standen sie beim Veröffentlichen da (web_beleg). None: beschädigt, dann gilt weiter, was zuletzt bekannt war (Merker „geaendert“)
    veroeffentlicht: dict[tuple[str, str], frozenset[str]] | None = field(default_factory=dict)
    bericht: bool = False  # es gibt einen letzten Bericht vom Holen
    bekannt: frozenset[str] = frozenset()  # Kennungen der Web-Termine, die die Datei kennt
    alle_da: bool = False  # es gibt Starts, und jeder hat ein Ergebnis


def _zahlen_lesen(conn, veranstaltung: dict) -> _Zahlen:
    starter = list_teilnehmer(conn, nur_teilnehmende=True)
    richter = {" ".join(str(veranstaltung.get(f"wertungsrichter_{i}") or "").split()).casefold() for i in range(1, 6)} - {""}
    bericht = alle_da = False
    try:
        bericht = desktop_web.gibt_letzten_bericht(conn)
        alle_da = bool(starter) and not _wenn_lesbar(berechne_auswertung, conn, ((), (None,)))[1]
    except sqlite3.Error:
        raise
    except Exception as exc:  # noqa: BLE001 - dann eben kein Bericht und nicht „alles da“, der Rest gilt trotzdem
        fehler_protokollieren(exc)
    return _Zahlen(sum(t.get("startnummer") is None for t in starter), len(richter), {t["id"]: _starter_summe(t) for t in starter},
                   _wenn_lesbar(web_beleg.starter_lesen, conn, None), bericht, frozenset(_wenn_lesbar(desktop_web._bekannte, conn, ())), alle_da)


def _wenn_lesbar(lesen: Callable, conn, sonst):
    """`sonst`, wenn die Tabelle beschädigt ist: Der Rest der Datei gilt trotzdem. Ohne die bekannten Web-Termine zählt ein früherer als fremder,
    das führt nur zu einer Frage mehr. Eine gerade gesperrte Datei ist kein Schaden, die versucht `_termin_kopf` später noch einmal."""
    try:
        return lesen(conn)
    except sqlite3.DatabaseError as fehler:
        # Nach der Fehlernummer, nicht nach der Klasse: Ungültige Zeichen meldet Python als OperationalError, ohne Nummer.
        if getattr(fehler, "sqlite_errorcode", 0) & 0xFF in _VORUEBERGEHEND:
            raise
        fehler_protokollieren(fehler)
        return sonst


#: Die Datei ist gerade gesperrt oder das Laufwerk antwortet nicht: kein Schaden, später noch einmal versuchen
_VORUEBERGEHEND = (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_INTERRUPT)


def _starter_summe(t: dict) -> str:
    """Erkennt nach dem Veröffentlichen neue Starts, andere Startnummern und andere Prüfungen. Ergebnisse, Gebühren und Anschriften zählen nicht."""
    werte = [t.get(k) for k in ("id", "startnummer", "nachname", "vorname", "rufname_hund", "art", "stufe", "disziplin")]
    return hashlib.sha256(json.dumps(werte, default=str).encode("utf-8")).hexdigest()[:12]


def _starter_geaendert(pfad: str, stand) -> bool:
    """Gibt es im geöffneten Termin Starts, die so nicht veröffentlicht sind? Ein gelöschter oder nicht erschienener zählt nicht: Er stört die
    Richter nicht. Ohne Angabe in der Datei (mit einer älteren Programmversion veröffentlicht) sagt das Programm nichts."""
    zahlen = steuerung().zahlen
    schema = _schema_im_web(pfad, steuerung().kopf[1], stand)
    if zahlen.veroeffentlicht is None:
        return bool(schema and _merker(f"geaendert/{stand[0]}/{schema}"))
    bekannt = zahlen.veroeffentlicht.get((stand[0], schema)) if schema else None
    return bekannt is not None and not set(zahlen.starter.values()) <= bekannt


def termin_nachsehen() -> None:
    """Vor dem Beenden: Was sich am geöffneten Termin zuletzt geändert hat, wissen danach nur noch die Merker (`_geaendert_merken`)."""
    if verfuegbar():
        _termin_kopf(steuerung().termin_conn)


def _geaendert_merken(conn) -> None:
    """Nach dem Schließen des Termins sollen Startfenster und Vorbereiten-Fenster dasselbe sagen wie eben noch die Ansicht. In den Einstellungen
    steht nur Ja oder Nein, alles Weitere bleibt in der Termin-Datei. „alle_da“ gilt nur für genau diesen Stand der Datei."""
    s, stand = steuerung(), _gesehen()
    if conn is not s.termin_conn or not s.termin_pfad or stand is None:
        return
    schema = _schema_im_web(s.termin_pfad, s.kopf[1], stand)
    if not schema:
        return
    hier = os.path.normcase(s.termin_pfad)
    s.dateistand[hier] = dateistand(s.termin_pfad)
    da = _alle_da_text(hier) if s.zahlen.alle_da else None
    if (_merker(f"alle_da/{stand[0]}/{schema}") or None) != da:
        _merken(f"alle_da/{stand[0]}/{schema}", da)
    neu = {}
    if (stand[0], schema) in (s.zahlen.veroeffentlicht or ()):
        neu["geaendert"] = _starter_geaendert(s.termin_pfad, stand)
    for name, ja in neu.items():
        if bool(_merker(f"{name}/{stand[0]}/{schema}")) != ja:
            _merken(f"{name}/{stand[0]}/{schema}", ja)


def _alle_da_text(schluessel: str) -> str:
    return json.dumps([schluessel, steuerung().dateistand.get(schluessel)])


def _alle_da_gemerkt(dateien: list[tuple[str, str, bool]], stand) -> bool:
    """Wie `Umfeld.alle_da`, ohne geöffneten Termin: Heute gibt es genau diese eine Datei und keinen anderen Termin im Web, und als sie zuletzt
    offen war, hatte jeder Start ein Ergebnis. Ist sie seitdem geändert oder ersetzt, auch außerhalb des Programms, weiß es niemand."""
    if stand is None or len(dateien) != 1:
        return False
    pfad, titel, _fertig = dateien[0]
    schema = _schema_im_web(pfad, titel, stand)
    return bool(schema and _merker(f"alle_da/{stand[0]}/{schema}") == _alle_da_text(os.path.normcase(pfad))) and not _titel_vom(stand, _heute(), {schema})


def pruefungsdatum(conn) -> date | None:
    return _termin_kopf(conn)[0]


def heute_pruefung(datum: date | None) -> bool:
    """Heute ist Prüfung: im geöffneten Termin, in einem, der in der Web-Version liegt, oder in einem aus der Terminliste."""
    heute = _heute()
    return datum == heute or bool(_titel_vom(_gesehen(), heute) or _liste_vom(heute))


def _gilt_am(datum: date | None, eigene: set[str]) -> date | None:
    """Der Tag des geöffneten Termins. Wurde sein Datum nach dem Veröffentlichen geändert (Tippfehler, geleert), steht er in der
    Web-Version noch unter dem alten: Ist der heute oder gestern, zählt das, denn dort tragen die Richter vielleicht gerade ein."""
    stand = _gesehen()
    fremd = {t.schema for t in (stand or ("", []))[1]} - eigene
    return next((tag for tag in (_heute(), _gestern()) if datum == tag or _titel_vom(stand, tag, fremd)), datum)


def pruefung_gestern(datum: date | None, eigene: set[str] = frozenset()) -> str:
    """„hier“: Der geöffnete Termin war gestern. „anderer“: einer, der in der Web-Version liegt (`eigene` zählen nicht). Bei zweitägigen
    Prüfungen kann es heute weitergehen (Marco 26.12.2026)."""
    gestern = _gestern()
    return "hier" if datum == gestern else "anderer" if _titel_vom(_gesehen(), gestern, eigene) else ""


def _gestern() -> date:
    return _heute() - timedelta(days=1)


def _ohne_tag(stand, ohne: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """Termine der Web-Version ohne lesbaren Prüfungstag."""
    return [t.titel for t in (stand or ("", []))[1] if t.schema not in ohne and lies_pruefungsdatum(t.titel[-10:]) is None]


def _tage_bekannt(lage: Lage | None, antwortet: bool | None, eigene: set[str] | frozenset[str] = frozenset()) -> bool:
    """Läuft die Web-Version vielleicht, muss bei jedem Termin darin sicher sein, wann er ist. Nur dann ist ausgeschlossen, dass sie heute
    gebraucht wird. `eigene`: der geöffnete, sein Tag ist aus der Datei bekannt."""
    stand = _stand_jetzt(lage)
    return not container_weg.laeuft_vielleicht(lage, antwortet) or stand is not None and not _ohne_tag(stand, eigene)


def _titel_vom(stand, tag: date, ohne: set[str] = frozenset()) -> list[str]:
    return [t.titel for t in (stand or ("", []))[1] if t.schema not in ohne and t.titel.endswith(tag.strftime("%d.%m.%Y"))]


@dataclass(frozen=True)
class UeberblickHinweis:
    titel: str
    text: str
    knopf: str
    auswahl: str
    vorn: bool = False


#: Was beim Öffnen des Programms auffallen kann: (Titel, Erklärung) für den einen Hinweis im Startfenster und im Überblick.
_ABWEICHUNGEN = {
    "podman": ("Web-Version: Es fehlt ein Hilfsprogramm", "Podman ist nicht mehr installiert. Bitte vor der Prüfung neu einrichten, das braucht "
               "Internet"),
    "maschine": ("Web-Version: Ein Teil fehlt", "Das kleine Linux für Podman ist nicht mehr da. Bitte vor der Prüfung neu einrichten, das braucht "
                 "Internet"),
    "weg": ("Web-Version: Ein Teil fehlt", "Sie wurde ganz oder teilweise gelöscht. Bitte vor der Prüfung nachsehen und neu einrichten"),
    "staende": ("Web-Version: Es gibt zwei Stände", "Bitte entscheiden, mit welchem es weitergeht. Es wurde nichts gelöscht"),
    "images": ("Web-Version: Ein Teil fehlt", "Bitte vor der Prüfung einmal mit Internet starten, dann wird er geladen"),
    "freigabe": ("Web-Version: Die Handys sind nicht mehr freigegeben", "Die Richter kommen so nicht heran. Bitte neu freigeben"),
}


def abweichung() -> tuple[str, str] | None:
    """Der eine Hinweis, wenn die Web-Version nicht mehr zum Programm passt oder etwas fehlt; None, wenn alles in Ordnung ist."""
    gefunden = steuerung().abweichung if verfuegbar() else ""
    if gefunden == "freigabe":  # die Version ist wichtiger
        return versions_hinweis() or _ABWEICHUNGEN[gefunden]
    return _ABWEICHUNGEN.get(gefunden) or versions_hinweis()


#: So lange vor der Prüfung erinnert der Überblick an die Vorbereitung.
_ERINNERN_TAGE = 42
#: Diese Aufträge ändern nichts; währenddessen bleibt der letzte Stand stehen.
_NUR_LESEN = (_PRUEFEN_TITEL, _LESEN_TITEL, "Die Administrator-Konten werden gelesen…", "Die beiden Stände werden gelesen…")


def tag_des_termins(datum: date | None) -> date | None:
    """`datum` aus der geöffneten Datei, oder der Tag, unter dem sie in der Web-Version steht (siehe `_gilt_am`)."""
    return _gilt_am(datum, _schemas(steuerung().termin_pfad)) if verfuegbar() else datum


def _stand_jetzt(lage: Lage | None) -> tuple[str, list[TerminStand]] | None:
    """Was in der Web-Version steht, so aktuell wie möglich; None, wenn das nicht bekannt ist."""
    return lage.ergebnisse.get("") if lage is not None and lage.zustand == "laeuft" else _gesehen()


def _tag_ohne_termin() -> date | None:
    """Um welchen Prüfungstag geht es, solange kein Termin geöffnet ist? Heute, sonst gestern (sie geht vielleicht weiter), sonst der nächste."""
    heute, stand = _heute(), _gesehen()
    tage = [*(am for _pfad, am, _titel in steuerung().termine), *(lies_pruefungsdatum(t.titel[-10:]) for t in (stand or ("", []))[1])]
    if heute not in tage and _titel_vom(stand, _gestern()):
        return _gestern()
    return min((t for t in tage if t is not None and t >= heute), default=None)


def umfeld(conn=None, pfad: str | None = "", datum: date | None = None) -> container_weg.Umfeld:
    """Die eine Quelle für die Ansicht, das Vorbereiten-Fenster, Überblick, Checkliste, Startfenster und die Frage beim Schließen, damit überall
    dasselbe steht. `pfad` None: Es ist kein Termin geöffnet. Aus Merkern und dem, was die Steuerung zuletzt gelesen hat; ruft nichts auf."""
    s, e, heute = steuerung(), rechner_verbindung(), _heute()
    r, lage, stand = s.rahmen_holen(), s.lage, _gesehen()
    offene, eigener = _offen_lesen(), str(_merker("eigener") or "")
    hier, andere = offene.hier, offene.andere
    v = container_weg.Vorbereitet
    if s.termin_conn is not None and s.termin_pfad and time.monotonic() >= s.kopf_pause:
        _anders_auffrischen(s.termin_conn, s.termin_pfad)
    anders = _anders_im_web()
    werte = dict(
        version=r.version, port_netz=r.port_netz, abweichung=_ABWEICHUNGEN.get(s.abweichung), bestaetigt=freigabe_bestaetigt(),
        verbindung="eigen" if e.adresse == r.adresse else "keine", benutzer=bool(e.benutzer), eigener=eigener,
        vorbereitet=_vorbereitet(r.version), frueher=v.lesen(str(_merker("vorbereitet") or ""), None), antwortet=s.antwortet,
        offen=hier, offen_andere=andere, unklar=offene.unklar, unklar_grund=offene.grund, anders_bestaetigt=offene.bestaetigt_hier,
        anders=anders[0], adresse_neu=s.adresse_neu, alles_gesehen=_alles_gesehen(lage), begonnen=bool(_merker("begonnen")),
        passwort_falsch=s.passwort_falsch(), vorgang=s.auftrag.titel if s.auftrag and s.ort != "alte" and s.auftrag.titel not in _NUR_LESEN else "")
    jetzt = _stand_jetzt(lage)
    if pfad is None:
        _termin_kopf(s.termin_conn)  # das Startfenster kann über einem geöffneten Termin stehen
        tag = _tag_ohne_termin()
        # Der Termin, um den es geht, zuerst: `datei_fuer` öffnet zum Holen den ersten.
        werte |= {"offen": (), "anders": sum(anders), "anders_bestaetigt": offene.bestaetigt_hier or offene.bestaetigt_andere,
                  "offen_andere": tuple(sorted((*hier, *andere), key=lambda titel: lies_pruefungsdatum(titel[-10:]) != tag))}
        # Kein Tag bekannt, aber ein eigener Termin ohne Datum steht im Web: Dann geht es um den.
        dateien = [] if jetzt is None else _ohne_tag_im_web(jetzt) if tag is None else _termine_am(tag, jetzt) if tag >= heute else []
        drin = tuple(dict.fromkeys(titel for _pfad, titel, fertig in dateien if fertig))
        offen = [(titel, bool(_schema_im_web(pf, titel, jetzt))) for pf, titel, fertig in dateien if not fertig and titel not in drin]
        geaendert = bool(offen) and all(im_web for _titel, im_web in offen)
        # Ist dahinter ein Termin geöffnet, weiß das Programm von ihm mehr, als in der Web-Version und in der Liste steht.
        unklar = s.termin_conn is not None and s.kopf[0] in (None, _gestern()) and container_weg.laeuft_vielleicht(lage, s.antwortet)
        return container_weg.Umfeld(
            **werte, termin=False, pruefungstag=tag == heute, vorbei=tag == _gestern(), folgetag="hier" if tag == _gestern() else "",
            tag=f"{tag:%d.%m.%Y}" if tag else "", tage_bekannt=not unklar and _tage_bekannt(lage, s.antwortet),
            fehlen=tuple(dict.fromkeys(titel for titel, _im_web in offen)), drin=drin, geaendert=geaendert,
            alle_da=tag == heute and _alle_da_gemerkt(dateien, jetzt),
            veroeffentlicht=None if jetzt is None and eigener else bool(_titel_vom(jetzt, tag) if tag else dateien) and (
                not offen or geaendert))
    eigene, zahlen = _schemas(pfad), _Zahlen()
    if conn is not None:
        gelesen = pruefungsdatum(conn)
        datum, zahlen = datum or gelesen, s.zahlen
    if jetzt is not None and _veroeffentlicht(pfad, lage):
        eigene |= {_schema_im_web(pfad, _titel_hier(pfad), jetzt)}  # umbenannt: Es ist trotzdem kein anderer Termin
    tag = _gilt_am(datum, eigene)
    fehlen = dict.fromkeys(titel for pf, titel, fertig in _termine_am(tag, jetzt) if not fertig and titel != _titel_hier(pfad)
                           and os.path.normcase(pf) != os.path.normcase(s.termin_pfad)) if tag is not None and tag >= heute and jetzt is not None else ()
    return container_weg.Umfeld(
        **werte, pruefungstag=heute_pruefung(tag), vorbei=tag is not None and tag < heute, folgetag=pruefung_gestern(tag, eigene),
        heute_anderer=tag != heute and bool(_titel_vom(stand, heute, eigene) or _liste_vom(heute)), veroeffentlicht=_veroeffentlicht(pfad, lage),
        geaendert=conn is not None and jetzt is not None and _starter_geaendert(pfad, jetzt), ohne_nummer=zahlen.ohne_nummer,
        # Läuft heute noch ein anderer Termin der Web-Version, ist das Stoppen nicht dran, auch wenn hier alles fertig ist.
        alle_da=zahlen.alle_da and tag == heute and not _titel_vom(stand, heute, eigene),
        richter_im_termin=zahlen.richter, fehlen=tuple(fehlen),
        # Ohne Datum in der geöffneten Datei weiß niemand, ob ihre Prüfung nicht gerade läuft.
        tage_bekannt=_tage_bekannt(lage, s.antwortet, eigene if tag is not None else frozenset()) and (
            tag is not None or not pfad or not container_weg.laeuft_vielleicht(lage, s.antwortet)))


def start_kasten() -> UeberblickHinweis | None:
    """Für den Kasten im Startfenster, nach dem Stand der Web-Version; None: Sie wurde hier nie benutzt. `auswahl` starten, veroeffentlichen und
    holen gelten einem Termin (siehe `datei_fuer`), alles andere öffnet das Vorbereiten-Fenster."""
    if not verfuegbar():
        return None
    u, lage, H = umfeld(pfad=None), steuerung().lage, UeberblickHinweis
    anders, u = container_weg.anders_satz(u.anders), replace(u, anders=0)
    kurz, version = container_weg.kurz(lage, u), abweichung()
    if u.vorgang:
        return H(kurz.titel, kurz.text, "Ansehen…", "ansehen")
    # Läuft eine ältere Web-Version, und den Richtern fehlt der Termin, geht das vor. Vom Aktualisieren rät der Text dabei ab.
    if not u.eigener or version is not None and kurz.aktion != "veroeffentlichen":
        hinweise = _hinweis_version(lage, u, lies_pruefungsdatum(u.tag), True)
        offen = f". {offen_satz()}" if u.offen_andere else ""
        return replace(hinweise[0], text=hinweise[0].text + offen, knopf="Ansehen…" if u.eigener else hinweise[0].knopf) if hinweise else None

    def mit_datei(titel: str, text: str, knopf: str, auswahl: str) -> UeberblickHinweis:
        """Ohne eindeutige Datei führt der Knopf ins Vorbereiten-Fenster, und das sagt er auch."""
        return H(titel, text, *((knopf, auswahl) if datei_fuer(auswahl, u) else ("Ansehen…", "ansehen")))

    if u.pruefungstag and kurz.aktion == "starten":
        return mit_datei("Heute ist Prüfung: Web-Version starten", "Sie ist noch aus. Dafür braucht es kein Internet", "Termin öffnen und starten…", "starten")
    # Am Prüfungstag zählt nur der Termin von heute: Altes, das noch zu holen ist, verdrängt nicht, was heute dran ist.
    if kurz.aktion == "holen" or u.offen_andere and (not u.pruefungstag or u.offen_andere[0].endswith(u.tag)):
        return mit_datei(*(container_weg.offen_kurz(u, u.offen_andere) if u.offen_andere else (kurz.titel, kurz.text)),
                         "Termin öffnen und holen…", "holen")
    if kurz.aktion == "veroeffentlichen":
        return mit_datei(kurz.titel, kurz.text, kurz.knopf, kurz.aktion)
    text = f"{kurz.text}. {anders[:-1]}" if anders else kurz.text
    return H(kurz.titel, text, *((kurz.knopf, kurz.aktion) if kurz.aktion == "einrichten" else ("Ansehen…", "ansehen")))


def ueberblick_hinweise(datum: date | None, ergebnisse_fehlen: bool = True) -> list[UeberblickHinweis]:
    """Für den Überblick, aus derselben Quelle wie die Ansicht „Richter am Handy“ und mit derselben Aktion (container_weg.kurz). Nur aus Merkern und
    dem, was zuletzt gelesen wurde. Leer, wenn die Web-Version hier nie benutzt wurde."""
    if not verfuegbar():
        return []
    s, H, hinweise = steuerung(), UeberblickHinweis, []
    u, lage, tag = umfeld(s.termin_conn, s.termin_pfad, datum), s.lage, tag_des_termins(datum)
    anders, u = container_weg.anders_satz(u.anders), replace(u, anders=0)
    tage, kurz = None if tag is None else (tag - _heute()).days, container_weg.kurz(lage, u)
    if u.vorgang:
        return [H(kurz.titel, kurz.text, kurz.knopf, kurz.aktion, True)]
    if u.offen and not (kurz.aktion == "starten" and u.pruefungstag):  # sonst steht „Starten“ vorn, und danach wird geholt
        hinweise.append(H(*container_weg.offen_kurz(u, (*u.offen, *u.offen_andere)), "Holen…", "holen", True))
    elif u.offen_andere:
        titel, text = container_weg.offen_kurz(u, u.offen_andere)
        hinweise.append(H(titel, f"{text}. Zum Holen dessen Datei öffnen", *(
            ("Termin öffnen…", "termin") if datei_zum_titel(u.offen_andere[0]) else ("Ansehen", "ansehen")), tage != 0))
    if anders and kurz.titel in (container_weg.KURZ_FERTIG, container_weg.KURZ_FERTIG_BESTAETIGT):
        kurz = replace(kurz, text=f"{kurz.text}. {anders[:-1]}")
    elif anders and not hinweise and not u.offen:  # offen und trotzdem ohne Hinweis: Dann geht „Starten“ vor (Prüfung 15)
        hinweise.append(H("Ergebnisse der Richter sind geholt", anders[:-1], "Ansehen", "ansehen"))
    if not u.eigener or abweichung() is not None:
        if kurz.aktion == "veroeffentlichen":
            hinweise.append(H(kurz.titel, kurz.text, kurz.knopf, kurz.aktion, True))
        return hinweise + _hinweis_version(lage, u, tag, ergebnisse_fehlen)
    return hinweise + _hinweis_zum_tag(lage, u, kurz, tage, ergebnisse_fehlen)


def _hinweis_version(lage: Lage | None, u: container_weg.Umfeld, tag: date | None, ergebnisse_fehlen: bool) -> list[UeberblickHinweis]:
    """Die Web-Version ist nicht (fertig) eingerichtet, passt nicht zum Programm, oder es fehlt etwas."""
    H, version, tage = UeberblickHinweis, abweichung(), None if tag is None else (tag - _heute()).days
    if version is not None and _veraltet() and version == versions_hinweis() and container_weg.vielleicht_im_einsatz(lage, u):
        return [H("Die Web-Version für die Richter jetzt nicht aktualisieren", (
            "Heute ist Prüfung in einem anderen Termin. " if u.heute_anderer else "") + "Sie gehört zu einer anderen Version als das "
                  "Programm. Solange sie läuft, tragen die Richter vielleicht gerade ein. Bitte erst nach der Prüfung und "
                  "nach dem Holen aktualisieren", "Ansehen", "ansehen", tage == 0)]
    if version is not None:
        return [H(*version, "Ansehen", "aktualisieren", tage == 0)]
    if u.begonnen and (tage is None or tage >= 0):
        return [H("Web-Version für die Richter fertig vorbereiten", "Das Einrichten ist angefangen. Es geht an derselben Stelle weiter", "Weiter…",
                  "einrichten")]
    if _merker("nur_daten") and tage is not None and 0 <= tage <= _ERINNERN_TAGE and (tage or ergebnisse_fehlen):
        return [H("Web-Version für die Richter wieder einrichten", "Sie ist entfernt, ihre Termine und Konten sind noch da. "
                  "So können die Richter nicht am Handy eintragen", "Einrichten…", "einrichten", tage == 0)]
    return []


def _hinweis_zum_tag(lage: Lage | None, u: container_weg.Umfeld, kurz: container_weg.Gesamtstand, tage: int | None,
                     ergebnisse_fehlen: bool) -> list[UeberblickHinweis]:
    """Die passende Web-Version ist eingerichtet: Was heißt das für den Prüfungstag, den Tag danach und die Zeit davor?"""
    H = UeberblickHinweis
    if tage in (0, -1):
        netz = _netz_problem() if u.veroeffentlicht is not False else ""
        if netz and (ergebnisse_fehlen or tage):
            return [H("Die Handys der Richter kommen gerade nicht heran", netz.rstrip(".") if not tage else
                      f"Heute ist Prüfung in einem anderen Termin. {netz.rstrip('.')}" if u.heute_anderer else
                      f"{netz} Wichtig, falls die Prüfung heute weitergeht", "Ansehen", "ansehen", True)]  # eine zweitägige kann heute weitergehen
    if kurz.titel in (container_weg.KURZ_FERTIG, container_weg.KURZ_FERTIG_BESTAETIGT):
        return [H(kurz.titel, kurz.text, kurz.knopf, kurz.aktion, True)]
    if tage in (0, -1) and not u.heute_anderer:
        if not ergebnisse_fehlen and (tage == 0 or not u.veroeffentlicht or u.alles_gesehen) or tage and u.veroeffentlicht is False or (
                kurz.aktion == "holen" and u.offen):
            return []
        weiter = container_weg.kurz_eintragen(lage, u)
        return [H(k.titel, k.text, k.knopf, k.aktion, True) for k in (kurz, weiter) if k is not None]
    # Geöffnet ist ein anderer als der von heute, er kommt noch, oder er hat kein Datum, und die Handys zeigen einen alten Stand.
    if u.heute_anderer or (kurz.aktion == "veroeffentlichen" and u.geaendert if tage is None else 0 < tage <= _ERINNERN_TAGE):
        if kurz.aktion == "holen" and u.offen:  # steht schon da
            kurz = container_weg.kurz(lage, replace(u, offen=()))
        return [H(kurz.titel, kurz.text, kurz.knopf, kurz.aktion, tage == -1)]
    if tage is not None and -_ERINNERN_TAGE <= tage < 0 and not u.offen and u.veroeffentlicht and not u.alles_gesehen:
        return [H("Vielleicht fehlen noch Ergebnisse der Richter", "Die Web-Version lief nach dem letzten Nachsehen weiter. "
                  "Bitte noch einmal holen", "Holen…", "holen")]
    return []


def _netz_problem() -> str:
    """Was die Handys sicher aufhält, solange die Web-Version läuft; "" auch, wenn Windows gerade nichts sagt."""
    s = steuerung()
    if s.netz is None or s.netz.netze is None or not s.antwortet:
        return ""
    # Ob die Handys freigegeben sind, ist vielleicht unbekannt oder von Hand bestätigt. Das WLAN zählt trotzdem.
    unbekannt = "unbekannt" if container_weg.nicht_lesbar(s.netz) else ""
    return container_weg.netz_grund(Lage(s.netz, []), container_weg.Umfeld(VERSION, bestaetigt=unbekannt))


def merker_stand() -> tuple:
    """Ändert sich, wenn `ueberblick_hinweise` etwas anderes liefern könnte."""
    if not verfuegbar():
        return ()
    s = steuerung()
    u = umfeld(s.termin_conn, s.termin_pfad)
    return (u, container_weg.kurz(s.lage, u), container_weg.vielleicht_im_einsatz(s.lage, u), abweichung(), _netz_problem(),
            str(_merker("nur_daten") or ""), tuple(s.termine), tuple(s.termine_ohne_tag))


def _antwortet(adresse: str, fingerabdruck: str | None) -> bool | None:
    """Meldet sich dort die eigene Web-Version? Nur der Verbindungsaufbau, es wird nichts gesendet. None: Ohne ihren Fingerabdruck ist
    sie nicht zu erkennen."""
    if not fingerabdruck:
        return None
    try:
        return web_sync.hole_fingerabdruck(adresse, 4) == fingerabdruck
    except web_sync.WebFehler:
        return False


# --- Steuerung -----------------------------------------------------------------------------------

@dataclass
class Lage:
    fakten: voraussetzungen.Fakten
    punkte: list[voraussetzungen.Pruefpunkt]
    podman: Podman | None = None
    stand: Stand | None = None  # None: ohne laufende Podman-Maschine nicht feststellbar
    alte: list[tuple[AlteGruppe, bool]] = field(default_factory=list)  # (Gruppe, läuft)
    admins: list[str] | None = None  # None: Die Web-Version läuft nicht
    richter: int | None = None  # Zugänge „Nur Eintragen“
    ergebnisse: dict[str, tuple] = field(default_factory=dict)  # Projekt ("" = eigene) -> Stand der Ergebnisse
    antwortet: bool | None = None  # meldete sich die eigene Adresse?
    fehler: str = ""

    @property
    def admin(self) -> bool | None:
        return None if self.admins is None else bool(self.admins)

    @property
    def zustand(self) -> str:
        return self.stand.zustand if self.stand else "unbekannt"


@dataclass
class Auftrag:
    titel: str
    abbrechbar: bool
    abbruch: threading.Event = field(default_factory=threading.Event)


class Steuerung(QObject):
    """Führt höchstens einen Auftrag gleichzeitig im Hintergrund aus und hält die letzte Lage."""

    geaendert = Signal()  # Lage, Auftrag oder Fehlertext
    fortschritt = Signal(str)
    verworfen = Signal()  # „Abbrechen“: Auch was danach kommen sollte, gilt nicht mehr
    _fertig = Signal(object, object, object)  # (danach, Ergebnis, Fehler)
    _nachgesehen = Signal(object, str, object)  # (antwortet, Abweichung, Stand)
    _leise_fertig = Signal(object, object, object, object, object)  # (Lage davor, Fakten, antwortet, Konten, Ergebnisse davor und neu)
    _geprobt = Signal(object)
    _netz_gelesen = Signal(object)  # Fakten, sofort nach dem Lesen
    _netz_geprobt = Signal(object)
    _gelesen_leise = Signal(object)  # Stand der Ergebnisse, für den Überblick
    geholt = Signal(object, str, bool, object)  # wie web_stand_merken, aus einem Hintergrund-Thread

    def __init__(self):
        super().__init__()
        self.lage: Lage | None = None
        self.gelesen = 0.0
        self.auftrag: Auftrag | None = None
        self.text = ""  # letzter Schritt des laufenden Auftrags
        self.fehler = ""  # letzte Fehlermeldung, bis zum nächsten Auftrag
        self.netz_meldung = ""  # was beim Freigeben oder Sperren nicht geklappt hat; überdauert das Neulesen danach
        self.wiederholen: Callable[[], bool] | None = None  # „Erneut versuchen“ nach einem Fehler beim Laden
        self.rahmen_holen: Callable[[], Rahmen] = rahmen
        self.fortschritt.connect(self._schritt)
        self._fertig.connect(self._angekommen)
        self._nachgesehen.connect(self._nachgesehen_merken)
        self._netz_gelesen.connect(self._bestaetigung_abgleichen)
        self._leise_fertig.connect(self._leise_uebernehmen)
        self.geholt.connect(_geholt_eintragen)
        self.termin_pfad = ""  # geöffnete Termin-Datei
        self.termin_ansicht: Callable[[], object] = lambda: None
        self.termin_conn = None
        self.termine: list[tuple[str, date, str]] = []  # (Datei, Prüfungstag, Titel) aus dem Startfenster
        self.termine_ohne_tag: list[tuple[str, str]] = []  # (Datei, Titel) daraus, wo kein lesbares Datum steht
        self.zahlen, self.zahlen_von = _Zahlen(), None  # aus der geöffneten Termin-Datei, zuletzt gelesen (_termin_kopf)
        self.ziel: tuple[str, str] = ("", "")  # (Datei, Auswahl): was nach dem Öffnen dieses Termins gleich zu tun ist
        self.ort = ""  # „alte“: Auftrag und Meldung gehören zu einer von Hand eingerichteten Web-Version
        self.gerade_geholt: tuple[str, float] = ("", float("-inf"))  # (Datei, wann) des letzten gelungenen Holens vor dem Stoppen
        self.gerade_belege: web_beleg.Belege = {}  # was die Datei danach belegte
        self.unvollstaendig = False  # beim letzten Holen blieb etwas im Web, oder ob es alles war, ist nicht sicher
        self.zugaenge_vorher = 0  # so viele gab es, als die Seite dafür geöffnet wurde
        self._liest = False
        self._gelesen_leise.connect(self._ergebnisse_uebernehmen)
        self.belege: dict[str, web_beleg.Belege | str] = {}  # Datei (normcase) -> was sie belegt, zuletzt gelesen
        self.holen_zwischendurch = False  # Nach dem Holen geht das Stoppen, Entfernen oder Schließen weiter
        self.beleg_stand: dict[str, tuple] = {}  # der `dateistand`, zu dem sie gehören
        self.dateistand: dict[str, tuple] = {}  # der Dateien aus dem Startfenster, als es sie zuletzt las, und der geöffneten
        self.anders: dict[str, Anders] = {}  # ebenso: was in geholten Web-Terminen absichtlich anders steht
        self.bestaetigt: dict[str, dict[tuple[str, str], str]] = {}  # ebenso: `_bestaetigt_lesen`
        self.beleg_faeden: dict[str, threading.Thread] = {}
        self.belege_laufen, self.belege_zeit = False, float("-inf")
        self._geprobt.connect(self._probe_uebernehmen)
        self._geoeffnet = False
        self.antwortet: bool | None = None  # meldete sich die eigene Adresse beim letzten Mal?
        self.abweichung = ""  # was `beim_oeffnen_pruefen` gefunden hat (Schlüssel in _ABWEICHUNGEN)
        self._abgelehnt: tuple | None = None  # (Verbindung, Passwort), mit dem die Anmeldung zuletzt scheiterte
        self.adresse_neu = False  # seit dem letzten Programmstart in einem anderen Netz
        self._leise = self._probt = False
        self.ergebnisse_zeit = float("-inf")  # wann die Ergebnisse der laufenden Web-Version zuletzt gelesen wurden
        self.gescheitert: set[str] = set()  # was beim letzten leisen Nachsehen nicht zu lesen war: netz, konten, ergebnisse
        self.kopf: tuple[date | None, str] = (None, "")  # Prüfungsdatum und Titel des geöffneten Termins, zuletzt gelesen (_termin_kopf)
        self.kopf_von: int | None = None
        self.kopf_pause = float("-inf")
        self.zugaenge_offen = False  # die Zugänge wurden im Browser geöffnet: bei jeder Rückkehr neu zählen
        self._probe_zeit = 0.0
        self._abgebrochen = self._immer = False
        _merken("starter", None)  # die ganze Gruppe, aus einem früheren Stand des Programms; gebraucht wird sie nicht mehr
        self.netz: voraussetzungen.Fakten | None = None  # Netz und Freigabe, zuletzt gelesen (für den Überblick)
        self.netz_zeit, self._netz_laeuft = float("-inf"), False
        self._netz_geprobt.connect(self._netz_uebernehmen)

    def _schritt(self, text: str) -> None:
        self.text = text

    def starten(self, titel: str, arbeit: Callable[[Auftrag], object], danach: Callable[[object], None] | None = None,
                abbrechbar: bool = True, ort: str = "", immer: bool = False) -> bool:
        """`arbeit(auftrag)` im Hintergrund, `danach(ergebnis)` bei Erfolg im Fenster-Thread. False, wenn schon etwas läuft. `ort` „alte“:
        Fortschritt und Fehler erscheinen bei den von Hand eingerichteten Web-Versionen, dort wurde geklickt. `immer`: `danach` übernimmt nur,
        was gelesen wurde, auch wenn der Nutzer kurz vor dem Ende noch abgebrochen hat."""
        if self.auftrag is not None:
            return False
        self._abgebrochen, self._immer = False, immer
        self.auftrag, self.ort = (auftrag := Auftrag(titel, abbrechbar)), ort
        self.text, self.fehler, self.wiederholen = titel, "", None
        if titel not in (_PRUEFEN_TITEL, _LESEN_TITEL):
            self.netz_meldung = ""
        self.geaendert.emit()

        def laufen() -> None:
            ergebnis = fehler = None
            try:
                ergebnis = arbeit(auftrag)
            except BaseException as exc:  # noqa: BLE001 - jede Antwort soll ankommen
                fehler = exc
            try:
                self._fertig.emit(danach, ergebnis, fehler)
            except RuntimeError:  # Programm wird gerade beendet
                pass

        threading.Thread(target=laufen, daemon=True).start()
        return True

    def _angekommen(self, danach, ergebnis, fehler) -> None:
        self.auftrag = None
        self.text = ""
        immer, self._immer = self._immer, False
        if fehler is None and self._abgebrochen and not immer:
            fehler = Abgebrochen()  # die Arbeit war schon fertig, was danach kommen sollte, will aber niemand mehr
        if isinstance(fehler, Abgebrochen):
            self.fehler = "Abgebrochen. Du kannst jederzeit weitermachen."
        elif isinstance(fehler, ContainerFehler):
            self.fehler = fehler.meldung
        elif fehler is not None:
            fehler_protokollieren(fehler)
            self.fehler = f"Programmfehler ({type(fehler).__name__}). Einzelheiten stehen in der Diagnose unter „Einstellungen“."
        self.geaendert.emit()
        if fehler is None and danach is not None:
            danach(ergebnis)

    def abbrechen(self) -> None:
        """Bricht den Auftrag ab und mit ihm alles, was für danach vorgemerkt war, egal auf welchem Weg es kam (Prüfung 9)."""
        if self.auftrag is not None and self.auftrag.abbrechbar:
            self.auftrag.abbruch.set()
            self._abgebrochen, self.ziel = True, ("", "")
            self.verworfen.emit()
            self.fortschritt.emit("Wird abgebrochen…")

    def melden(self, text: str) -> None:
        self.fortschritt.emit(text)

    # -- Lage
    def lage_lesen(self, auftrag: Auftrag, gruendlich: bool = False) -> Lage:
        r = self.rahmen_holen()
        fakten, podman = voraussetzungen.fakten_lesen(
            r, startzeit_bei_installation=int(_merker("wsl_neustart", 0) or 0), gruendlich=gruendlich,
            abbruch=auftrag.abbruch, melden=self.melden)
        self._netz_gelesen.emit(fakten)
        lage = Lage(fakten, [], podman)
        if podman is not None and fakten.bereit:
            self.melden("Die Web-Version wird gesucht…")
            verwaltung = Verwaltung(podman, r)
            try:
                lage.stand = verwaltung.stand()
                fakten.eigener_laeuft = lage.stand.irgendetwas_laeuft
                lage.alte = [(g, verwaltung.alte_laeuft(g)) for g in verwaltung.alte_gruppen()]
                if lage.zustand == "laeuft":
                    lage.antwortet = _antwortet(r.adresse, lage.stand.fingerabdruck)
                    lage.admins, lage.richter = verwaltung.konten()
                for gruppe, an in [(None, lage.zustand == "laeuft" and not lage.stand.konflikt), *lage.alte]:
                    if an:
                        try:
                            lage.ergebnisse[gruppe.projekt if gruppe else ""] = verwaltung.ergebnis_stand(gruppe)
                        except (ContainerFehler, ValueError, KeyError):
                            pass
            except Abgebrochen:
                raise
            except ContainerFehler as exc:
                lage.fehler = exc.meldung
                fakten.container_unklar = lage.stand is None
        if lage.stand is None and fakten.podman_stumm and _merker("eigener"):
            self.melden("Die Adresse der Web-Version wird geprüft…")
            lage.antwortet = _antwortet(r.adresse, _fingerabdruck())
        belegt = [p for p, frei in ((r.port_netz, fakten.port_netz_frei or fakten.weiterleitung in ("ok", "unklar")), (r.port_lokal, fakten.port_lokal_frei),
                                    (r.port_weiter, fakten.port_lokal_frei)) if not frei]
        if belegt and not fakten.eigener_laeuft and not fakten.podman_stumm:
            fakten.port_programm = voraussetzungen.port_benutzer(belegt, abbruch=auftrag.abbruch)
        lage.punkte = _punkte(fakten, r, lage.alte)
        self.ergebnisse_zeit, self.gescheitert = time.monotonic(), set()
        return lage

    def _bestaetigung_abgleichen(self, fakten) -> None:
        """Liest das Programm selbst „fehlt“, „verändert“ oder eine fremde Weiterleitung, gilt der Test am Handy nicht mehr, auch wenn Windows
        danach wieder nichts sagt. Zählt für jedes Lesen, auch wenn sein Ergebnis sonst verworfen wird (überholt, abgebrochen, erster Fehlschlag)."""
        if not fakten.netz_frei and not container_weg.nicht_lesbar(fakten) and freigabe_bestaetigt():
            _bestaetigung_vergessen()
            self.geaendert.emit()

    # -- Ohne Auftrag: leise nachsehen, die Knöpfe bleiben bedienbar
    def leise_nachsehen(self) -> None:
        """Netz, Freigabe, eigene Adresse, Zugänge und Ergebnisse bei laufender Web-Version (UX-Test T7: Das WLAN wird öffentlich, die
        Anzeige blieb). Lässt sich etwas davon einmal nicht lesen, bleibt der letzte Stand, und es folgt bald ein zweiter Versuch; erst
        wenn auch der scheitert, heißt es „Unklar“."""
        lage = self.lage
        if self._leise or self.auftrag is not None or lage is None or lage.zustand != "laeuft":
            return
        self._leise = True
        r, bisher = self.rahmen_holen(), lage.ergebnisse.get("")
        lesen = time.monotonic() - self.ergebnisse_zeit > _LEISE_LESEN_SEKUNDEN

        def laufen() -> None:
            fakten = _versuchen(lambda: voraussetzungen.netz_lesen(lage.fakten, r), replace(lage.fakten, netze=None, firewall="unklar", weiterleitung="unklar"))
            antwortet = _versuchen(lambda: _antwortet(r.adresse, lage.stand.fingerabdruck))
            konten = ergebnisse = None
            if lesen or self.zugaenge_offen or not lage.richter or "konten" in self.gescheitert:
                verwaltung = _versuchen(lambda: _verwaltung_kurz(hoechstens=30)) if antwortet else None
                konten = _versuchen(verwaltung.konten, (None, None)) if verwaltung else (None, None)
                if lesen:
                    ergebnisse = (bisher, _versuchen(verwaltung.ergebnis_stand) if verwaltung else None)
            try:
                self._leise_fertig.emit(lage, fakten, antwortet, konten, ergebnisse)
            except RuntimeError:  # Programm wird gerade beendet
                pass

        threading.Thread(target=laufen, daemon=True).start()

    def _leise_uebernehmen(self, davor: Lage, fakten, antwortet: bool | None, konten, ergebnisse) -> None:
        self._leise = False
        self._bestaetigung_abgleichen(fakten)
        if self.lage is not davor or self.auftrag is not None:
            return  # inzwischen weiß es ein Auftrag besser
        if antwortet is False and davor.antwortet is not False:
            self.pruefen()
            return
        neu, bald = replace(davor, antwortet=antwortet), False

        def gilt(was: str, gelesen: bool) -> bool:
            """Den neuen Wert übernehmen? Beim ersten Fehlschlag noch nicht."""
            nonlocal bald
            schon, bald = was in self.gescheitert, bald or not gelesen and was not in self.gescheitert
            (self.gescheitert.discard if gelesen else self.gescheitert.add)(was)
            return gelesen or schon

        # Eine auf Dauer nicht lesbare Freigabe ist kein Fehlschlag, sonst käme ein Wechsel des WLANs verspätet an.
        if gilt("netz", fakten.netze is not None and (not container_weg.nicht_lesbar(fakten) or container_weg.nicht_lesbar(davor.fakten))):
            neu.fakten = fakten
        if ergebnisse is not None and davor.ergebnisse.get("") is ergebnisse[0]:  # sonst hat das Holen inzwischen einen neueren Stand
            if gilt("ergebnisse", ergebnisse[1] is not None):
                neu.ergebnisse = {k: v for k, v in davor.ergebnisse.items() if k} | ({"": ergebnisse[1]} if ergebnisse[1] else {})
            self.ergebnisse_zeit = time.monotonic() if ergebnisse[1] else float("-inf")  # sonst beim nächsten Mal gleich wieder
        if konten is not None and gilt("konten", konten[0] is not None):
            neu.admins, neu.richter = konten
        if bald and AUTOMATISCH:
            QTimer.singleShot(_BALD_MS, self, self.leise_nachsehen)
        neu.punkte = _punkte(neu.fakten, self.rahmen_holen(), neu.alte)
        geaendert = neu != davor
        self._lage_setzen(neu)
        if geaendert:
            self.geaendert.emit()

    def adresse_proben(self) -> None:
        """Für den Überblick am Prüfungstag: Läuft die Web-Version schon? Ohne Podman, höchstens einmal je Minute."""
        if not AUTOMATISCH or self._probt or not _merker("eigener") or time.monotonic() - self._probe_zeit < 60:
            return
        self._probt, self._probe_zeit = True, time.monotonic()
        adresse, erwartet = self.rahmen_holen().adresse, _fingerabdruck()

        def laufen() -> None:  # kommt None heraus, bleibt es bei „noch nicht geprüft“
            ergebnis = _versuchen(lambda: _antwortet(adresse, erwartet))
            try:
                self._geprobt.emit(ergebnis)
            except RuntimeError:
                pass

        threading.Thread(target=laufen, daemon=True).start()

    def _probe_uebernehmen(self, antwortet: bool | None) -> None:
        self._probt = False
        if antwortet != self.antwortet:
            self.antwortet = antwortet
            self.geaendert.emit()

    def ergebnisse_nachlesen(self) -> None:
        """Für den Überblick am Prüfungstag und am Tag danach: Gibt es etwas zu holen? Nur wenn sich die Web-Version gerade meldet. Dann läuft
        Podman ohnehin, und das Lesen startet nichts."""
        if (not AUTOMATISCH or self._liest or self.auftrag is not None or self.antwortet is not True or not _merker("eigener")
                or time.monotonic() - self.ergebnisse_zeit <= _LEISE_LESEN_SEKUNDEN):
            return
        if self.lage is not None:
            self.leise_nachsehen()
            return
        self._liest, self.ergebnisse_zeit, davor = True, time.monotonic(), _gesehen()

        def laufen() -> None:
            verwaltung = _versuchen(lambda: _verwaltung_kurz(hoechstens=30))
            stand = _versuchen(verwaltung.ergebnis_stand) if verwaltung else None
            try:
                self._gelesen_leise.emit((davor, stand))
            except RuntimeError:  # Programm wird gerade beendet
                pass

        threading.Thread(target=laufen, daemon=True).start()

    def _ergebnisse_uebernehmen(self, antwort) -> None:
        self._liest, (davor, stand) = False, antwort
        if stand is None or stand == davor or self.lage is not None or _gesehen() != davor:  # inzwischen hat jemand etwas Neueres gelesen
            return
        _gesehen_merken(stand)
        self.geaendert.emit()

    def netz_proben(self) -> None:
        """Für den Überblick am Prüfungstag und am Tag danach: Kommen die Handys heran? Ohne Podman, höchstens alle zwei Minuten."""
        if not AUTOMATISCH or self._netz_laeuft or not _merker("eigener") or time.monotonic() - self.netz_zeit < _FRISCH_SEKUNDEN:
            return
        self._netz_laeuft, r = True, self.rahmen_holen()

        def laufen() -> None:
            fakten = _versuchen(lambda: voraussetzungen.netz_lesen(voraussetzungen.Fakten(firewall="unklar", weiterleitung="unklar"), r))
            try:
                self._netz_geprobt.emit(fakten)
            except RuntimeError:
                pass

        threading.Thread(target=laufen, daemon=True).start()

    def _netz_uebernehmen(self, fakten) -> None:
        self._netz_laeuft, self.netz_zeit, davor = False, time.monotonic(), _netz_problem()
        if fakten is not None:
            self._bestaetigung_abgleichen(fakten)
        self.netz = fakten
        if _netz_problem() != davor:
            self.geaendert.emit()

    def handys_bereit(self) -> bool | None:
        """Können die Handys der Richter jetzt an die Web-Version auf diesem Rechner? None: unbekannt oder ein anderer Server. Sieht nur
        in der zuletzt gelesenen Lage nach."""
        lage = self.lage
        if (not verfuegbar() or lage is None or lage.stand is None or time.monotonic() - self.gelesen > _GILT_SEKUNDEN
                or not ist_eigene_adresse(desktop_web.einstellungen_lesen().adresse)):
            return None
        return container_weg.handys(lage, container_weg.Umfeld(VERSION, antwortet=self.antwortet, bestaetigt=freigabe_bestaetigt()))

    def beim_oeffnen_pruefen(self) -> None:
        """Marco 25.12.2026: Passen Programm und Web-Version zusammen, ist noch alles da, läuft sie? Einmal je Programmstart, im
        Hintergrund, nur wenn sie hier eingerichtet ist. Liest nur: startet, lädt und ändert nichts, auch nicht die Podman-Maschine.
        Was sich ohne sie nicht feststellen lässt, gilt weiter wie zuletzt gesehen."""
        if not AUTOMATISCH or self._geoeffnet or self.auftrag is not None or self.lage is not None or not _merker("eigener"):
            return
        self._geoeffnet, self._probe_zeit = True, time.monotonic()
        r, erwartet, war_frei = self.rahmen_holen(), _fingerabdruck(), _vorbereitet(VERSION).netz

        def laufen() -> None:
            antwortet = _versuchen(lambda: _antwortet(r.adresse, erwartet))
            abweichung, stand = _versuchen(lambda: _abweichung_lesen(r, war_frei), ("", None))
            try:
                self._nachgesehen.emit(antwortet, abweichung, stand)
            except RuntimeError:  # Programm wird gerade beendet
                pass

        threading.Thread(target=laufen, daemon=True).start()

    def _nachgesehen_merken(self, antwortet: bool | None, abweichung: str, stand: Stand | None) -> None:
        if abweichung == "freigabe":
            _bestaetigung_vergessen()  # auch wenn der Rest überholt ist, siehe _bestaetigung_abgleichen
        if self.lage is not None or self.auftrag is not None:
            return  # die Ansicht weiß es inzwischen besser
        self.antwortet = antwortet
        # Antwortet die eigene Web-Version, fehlt nichts Wesentliches; nur die Freigabe ist davon unabhängig.
        self.abweichung = "" if antwortet and abweichung in ("podman", "maschine", "weg", "images") else abweichung
        if stand is not None:
            _endstand_pruefen(stand)
        if stand is not None and stand.generation is not None and stand.generation.container:
            self._eigenen_merken(stand)
        else:
            self.geaendert.emit()

    def _eigenen_merken(self, stand: Stand) -> None:
        # Nach „Nur die Web-Version“ gibt es nichts zu aktualisieren: Das nächste Einrichten nimmt von selbst die passende Version.
        g = stand.generation
        _merken("eigener", (stand.version or "unbekannt") if g is not None and g.container else None)
        _merken("nur_daten", g is not None and not g.container)
        self.geaendert.emit()

    def _lage_setzen(self, lage: Lage) -> None:
        self.lage, self.gelesen, self.abweichung = lage, time.monotonic(), ""
        self.netz, self.netz_zeit = lage.fakten, self.gelesen
        if lage.fakten.wsl == "ok" or lage.fakten.bereit:
            _merken("wsl_neustart", None)
        if lage.stand is not None:
            self._eigenen_merken(lage.stand)
            _merken("alte", bool(lage.alte))
            _merken("laeuft", lage.stand.irgendetwas_laeuft or any(an for _g, an in lage.alte))
            _endstand_pruefen(lage.stand)
            for projekt, ergebnisse in lage.ergebnisse.items():
                _gesehen_merken(ergebnisse, projekt)
            if _merker("eigener"):
                _merken("begonnen", None)
            else:
                _merken("vorbereitet", None)
                _bestaetigung_vergessen()
        v = _vorbereitet(VERSION)
        if lage.fakten.netz_frei and v.version and (not v.netz or v.bestaetigt):  # auch gestoppt: Das hat das Programm selbst gelesen
            _merken("vorbereitet", replace(v, netz=True, bestaetigt=False).als_text())
        elif v.netz and not lage.fakten.netz_frei and not container_weg.nicht_lesbar(lage.fakten):
            _freigabe_vergessen()
        self.antwortet = lage.antwortet if lage.zustand == "laeuft" or lage.stand is None else False
        if lage.zustand == "laeuft" and lage.stand.aktuell:
            _merken("fingerabdruck", lage.stand.fingerabdruck)
            self._von_selbst_verbinden(lage)
            if lage.admins is not None:
                v, unklar = _vorbereitet(VERSION), container_weg.nicht_lesbar(lage.fakten)
                bestaetigt = unklar and bool(freigabe_bestaetigt())
                # Lässt sich die Freigabe gerade nicht lesen, gilt die letzte Prüfung des Programms weiter, mit ihrem Datum. Eine Bestätigung, die
                # nicht mehr gilt, zählt dabei nicht.
                _merken("vorbereitet", container_weg.Vorbereitet(
                    VERSION, v.am if unklar and v.am and not bestaetigt else _heute().strftime("%d.%m.%Y"), bool(lage.admins), lage.richter or 0, v.probiert,
                    bestaetigt or (v.netz and not v.bestaetigt if unklar else lage.fakten.netz_frei), bestaetigt).als_text())
            adressen = " ".join(container_weg.adressen(lage, container_weg.Umfeld(VERSION, bestaetigt=freigabe_bestaetigt())))
            if adressen:
                self.adresse_neu = self.adresse_neu or str(_merker("adresse") or adressen) != adressen
                _merken("adresse", adressen)

    def _von_selbst_verbinden(self, lage: Lage) -> None:
        """Die Verbindung zur eigenen Web-Version ist nach dem Einrichten fertig, auch wenn die Ansicht inzwischen gewechselt hat. Eine
        Verbindung zu einem anderen Server ersetzt nur der Nutzer (ContainerBereich._verbinden)."""
        e, r = desktop_web.einstellungen_lesen(), self.rahmen_holen()
        if weg() != "rechner" or e.adresse not in ("", r.adresse) or not lage.stand.fingerabdruck or lage.stand.konflikt:
            return
        neu = replace(e, adresse=r.adresse, fingerabdruck=lage.stand.fingerabdruck)
        if lage.admins and len(lage.admins) == 1:
            neu.benutzer = lage.admins[0]
        if neu != e:
            desktop_web.einstellungen_speichern(neu)

    def verbindung_nachziehen(self) -> None:
        """Nach dem Wechsel des Wegs: Läuft die eigene Web-Version, ist die Verbindung zu ihr gleich fertig."""
        if self.lage is not None and self.lage.zustand == "laeuft" and self.lage.stand.aktuell:
            self._von_selbst_verbinden(self.lage)

    def pruefen(self, gruendlich: bool = False, danach: Callable[[], None] | None = None) -> bool:
        def uebernehmen(lage: Lage) -> None:
            self._lage_setzen(lage)
            self.fehler = lage.fehler
            self.geaendert.emit()
            if danach is not None and not self._abgebrochen:
                danach()

        return self.starten(_PRUEFEN_TITEL, lambda a: self.lage_lesen(a, gruendlich), uebernehmen, immer=True)

    def handeln(self, titel: str, arbeit: Callable[[Verwaltung], object], danach: Callable[[object], None] | None = None,
                abbrechbar: bool = True, anmelden: bool = False, ort: str = "") -> bool:
        """Arbeit am Container und danach die Lage neu lesen, auch wenn sie gescheitert ist. `anmelden` prüft zusätzlich, ob die Web-Version
        das gespeicherte Passwort des Programms annimmt."""
        zugang = _zugang() if anmelden else None

        def laufen(auftrag: Auftrag):
            try:
                ergebnis, fehler = arbeit(self.verwaltung(auftrag)), None
            except BaseException as exc:  # noqa: BLE001 - erst die Lage neu lesen, dann melden
                ergebnis, fehler = None, exc
            try:
                lage = self.lage_lesen(Auftrag("", False))
            except ContainerFehler:
                lage = None
            abgelehnt = None
            if zugang is not None and lage is not None and lage.zustand == "laeuft":
                self.melden("Die Anmeldung des Programms wird geprüft…")
                abgelehnt = _abgelehnt(*zugang)
            return ergebnis, fehler, lage, abgelehnt

        def fertig(antwort) -> None:
            ergebnis, fehler, lage, abgelehnt = antwort
            if abgelehnt is not None:
                self._abgelehnt = zugang if abgelehnt else None
            if lage is not None:
                self._lage_setzen(lage)
            if isinstance(fehler, LadeFehler):
                self.wiederholen = lambda: self.handeln(titel, arbeit, danach, abbrechbar, anmelden, ort)
            self._angekommen(danach, ergebnis, fehler)

        return self.starten(titel, laufen, fertig, abbrechbar, ort, immer=True)

    def passwort_falsch(self) -> bool:
        return self._abgelehnt is not None and self._abgelehnt == _zugang()

    def verwaltung(self, auftrag: Auftrag, hoechstens: float | None = None) -> Verwaltung:
        """Frisch verbunden, startet eine vorhandene Podman-Maschine mit, wenn sie nicht läuft."""
        pfad = voraussetzungen.podman_finden()
        if pfad is None:
            raise ContainerFehler("Das Hilfsprogramm Podman ist nicht mehr installiert. Bitte neu prüfen.")
        podman = Podman(pfad, abbruch=auftrag.abbruch if auftrag.abbrechbar else None, hoechstens=hoechstens)
        r = self.rahmen_holen()
        maschinen = podman.maschinen()
        if not maschinen:
            raise ContainerFehler("Die Podman-Maschine fehlt. Bitte neu prüfen.")
        if not maschinen[0]["laeuft"]:
            self.melden("Die Podman-Maschine wird gestartet (kann eine Minute dauern)…")
            with sperre(r):
                podman.maschine_starten(maschinen[0]["name"])
        podman.verbinden(maschinen[0]["name"])
        return Verwaltung(podman, r, self.melden)


_steuerung: Steuerung | None = None


def _punkte(fakten, r: Rahmen, alte) -> list[voraussetzungen.Pruefpunkt]:
    return voraussetzungen.bewerten(fakten, r.port_lokal, r.port_netz, r.port_weiter, any(an for _g, an in alte))


def _fingerabdruck() -> str:
    """Zertifikat der eigenen Web-Version vom letzten Mal, um sie ohne Podman wiederzuerkennen."""
    e = desktop_web.einstellungen_lesen()
    return str(_merker("fingerabdruck") or "") or (e.fingerabdruck if ist_eigene_adresse(e.adresse) else "")


def _zugang() -> tuple[desktop_web.WebEinstellungen, str] | None:
    """Womit sich das Programm an der eigenen Web-Version anmeldet; None, wenn es das Passwort nicht kennt (dann fragt es später)."""
    e = desktop_web.einstellungen_lesen()
    if not ist_eigene_adresse(e.adresse) or not e.vollstaendig():
        return None
    passwort = web_tresor.passwort_lesen(e.adresse) or desktop_web._passwort_aus_speicher(e)
    return (e, passwort) if passwort else None


def _abgelehnt(e: desktop_web.WebEinstellungen, passwort: str) -> bool | None:
    """True: falsches Passwort. None: Die Anmeldung ließ sich nicht prüfen."""
    try:
        web_sync.WebClient(e.adresse, e.fingerabdruck).anmelden(e.benutzer, passwort)
        return False
    except web_sync.AnmeldeFehler as fehler:
        return True if fehler.status == 401 else None
    except web_sync.WebFehler:
        return None


def _abweichung_lesen(r: Rahmen, war_frei: bool) -> tuple[str, Stand | None]:
    """Was seit dem letzten Mal fehlt, als Schlüssel in _ABWEICHUNGEN, und der Stand, falls die Podman-Maschine schon läuft. Antwortet
    etwas nicht, ist das keine Abweichung."""
    abweichung, stand = "", None
    try:
        pfad = voraussetzungen.podman_finden()
        if pfad is None:
            return "podman", None
        podman = Podman(pfad, hoechstens=60)
        maschinen = podman.maschinen()
        if not maschinen:
            return "maschine", None
        if maschinen[0]["laeuft"]:
            podman.verbinden(maschinen[0]["name"])
            stand = Verwaltung(podman, r).stand(nur_lesen=True)
            if stand.konflikt:
                abweichung = "staende"
            elif stand.generation is None or not stand.generation.vollstaendig:
                abweichung = "weg"
            elif stand.aktuell and any(podman.lauf("image", "exists", i, pruefen=False, zeitgrenze=30).code == 1 for i in r.images()):
                abweichung = "images"
    except (ContainerFehler, OSError, ValueError, KeyError):
        pass
    if not abweichung and war_frei:
        f = voraussetzungen.netz_lesen(voraussetzungen.Fakten(firewall="unklar", weiterleitung="ok"), r)
        if not f.netz_frei and not container_weg.nicht_lesbar(f):
            abweichung = "freigabe"
    return abweichung, stand


def steuerung() -> Steuerung:
    global _steuerung
    if _steuerung is None:
        _steuerung = Steuerung()
    return _steuerung


# --- Stand der Ergebnisse merken (Aufrufe aus desktop_web) ---------------------------------------

def _verwaltung_kurz(abbruch: threading.Event | None = None, hoechstens: float | None = None) -> Verwaltung | None:
    """Ohne die Podman-Maschine zu starten; None, wenn sie nicht läuft oder Podman fehlt."""
    pfad = voraussetzungen.podman_finden() if verfuegbar() else None
    if pfad is None:
        return None
    podman = Podman(pfad, abbruch=abbruch, hoechstens=hoechstens)
    maschinen = podman.maschinen()
    if not maschinen or not maschinen[0]["laeuft"]:
        return None
    podman.verbinden(maschinen[0]["name"])
    return Verwaltung(podman, steuerung().rahmen_holen())


def web_stand_lesen(adresse: str, fingerabdruck: str = ""):
    """Stand der Ergebnisse in dem Container auf diesem Rechner, mit dem das Programm gerade verbunden ist, für `web_stand_merken`;
    None, wenn es ein anderer Server ist. Läuft im Hintergrund-Thread und scheitert nie laut: Ohne Stand fragt das Programm beim
    Stoppen eben nach."""
    try:
        if ist_eigene_adresse(adresse):
            verwaltung = _verwaltung_kurz()
            return verwaltung.ergebnis_stand() if verwaltung else None
        if verfuegbar() and str(_merker("alte", "")).lower() in ("true", "1") and _dieser_rechner(adresse):
            verwaltung = _verwaltung_kurz()
            # Das Zertifikat zeigt, dass wirklich dieser alte Container gemeint ist.
            gruppe = verwaltung and verwaltung.alte_mit_zertifikat(web_sync.fingerabdruck_normalisieren(fingerabdruck) or "")
            return verwaltung.ergebnis_stand(gruppe) if gruppe else None
    except (ContainerFehler, OSError, ValueError, KeyError):
        pass
    return None


def holen_beginnt() -> None:
    """Vor jedem Holen, auf jedem Weg: „Gerade eben hast du geholt“ gilt nur, wenn das LETZTE Holen vollständig war."""
    s = steuerung()
    s.gerade_geholt, s.unvollstaendig = ("", float("-inf")), False


def unvollstaendig_geholt() -> None:
    """Das Holen lief durch, aber nicht alles kam an. Dann zählt es vor dem Stoppen und Löschen nicht als „gerade geholt“."""
    steuerung().unvollstaendig = True


def geholtes_ueberschrieben() -> None:
    """Nach dem Holen kamen Werte aus einer älteren Kopie in die Datei: Ab jetzt gilt nichts mehr als „gerade geholt“."""
    steuerung().gerade_geholt = ("", float("-inf"))
    belege_geaendert()


def belege_geaendert() -> None:
    """Die geöffnete Datei belegt vielleicht nicht mehr dasselbe, zum Beispiel weil ein Teilnehmer mit Ergebnis gelöscht oder zurückgeholt
    wurde. Die Anzeige weiß es damit sofort. Nur aus dem Fenster-Thread."""
    s = steuerung()
    ansicht, hier = s.termin_ansicht(), os.path.normcase(s.termin_pfad) if s.termin_pfad else ""
    if ansicht is None or ansicht.conn is None or not hier or isinstance(alt := s.belege.get(hier), str):
        return
    neu = web_beleg.belege_lesen(ansicht.conn)
    if neu != alt:
        s.belege[hier] = neu
        s.geaendert.emit()


def _gerade_geholt(conn) -> bool:
    """Hat das letzte Holen aus der Frage vor dem Stoppen eben erst alles in die geöffnete Datei gebracht, und belegt sie es noch?"""
    s = steuerung()
    pfad, wann = s.gerade_geholt
    return (bool(pfad) and pfad == os.path.normcase(s.termin_pfad) and time.monotonic() - wann < _GILT_SEKUNDEN
            and web_beleg.belege_lesen(conn) == s.gerade_belege)


def web_stand_zuruecknehmen(stand, schema: str, adresse: str) -> None:
    """Gegenstück zu `web_stand_merken`, nur aus dem Fenster-Thread: In diesem Web-Termin steht etwas, das in der geöffneten Datei fehlt oder
    anders lautet. Sie belegt ihn dann nicht mehr, auch wenn sich im Web seit dem letzten Holen nichts geändert hat."""
    s = steuerung()
    ansicht = s.termin_ansicht()
    if stand is None and ist_eigene_adresse(adresse):
        stand = _gesehen()  # nicht zu lesen: Die Kennung der Datenbank ist meist noch dieselbe
    pfad = os.path.abspath(ansicht.aktueller_pfad) if ansicht is not None and ansicht.aktueller_pfad else s.termin_pfad
    if stand is not None:
        kennungen = [stand[0]]
    elif ist_eigene_adresse(adresse) or verfuegbar() and str(_merker("alte", "")).lower() in ("true", "1") and _dieser_rechner(adresse):
        kennungen = _kennungen_mit_beleg(ansicht, pfad, schema)  # Welche Datenbank es ist, weiß gerade niemand: dann alle
    else:
        return  # ein anderer Server: Zu ihm gibt es keine Belege
    if not pfad:
        return
    for kennung in kennungen:
        _zurueckgenommen_merken(kennung, schema, pfad, steht_noch=True)  # zuerst: Auch wenn das Programm jetzt endet, gilt er nicht mehr
        belege = s.belege.get(os.path.normcase(pfad))
        if isinstance(belege, dict) and (kennung, schema) in belege:
            s.belege[os.path.normcase(pfad)] = {**belege, (kennung, schema): ""}
        if ansicht is None or ansicht.conn is None:
            continue
        try:
            web_beleg.beleg_zuruecknehmen(ansicht.conn, kennung, schema)
        except sqlite3.Error as fehler:  # zum Beispiel gesperrt: Der Vermerk bleibt, bis der Beleg weg oder wieder richtig ist
            fehler_protokollieren(fehler)
        else:
            _zurueckgenommen_merken(kennung, schema, pfad, steht_noch=False)


def _kennungen_mit_beleg(ansicht, pfad: str, schema: str) -> list[str]:
    """Die Datenbanken, zu denen die Datei einen Web-Termin mit diesem Schema belegt."""
    belege = steuerung().belege.get(os.path.normcase(pfad)) if pfad else None
    belege = {**(belege if isinstance(belege, dict) else {}),
              **(web_beleg.belege_zum_sichern(ansicht.conn) if ansicht is not None and ansicht.conn is not None else {})}
    return [kennung for (kennung, seins), summe in belege.items() if seins == schema and summe]


def web_stand_merken(stand, schema: str, nur_ohne_eintraege: bool = False, adresse: str | None = None, abweichend=()) -> None:
    """Merkt: Was jetzt im Web steht, ist auch in der geöffneten Termin-Datei, und belegt es dort. Nach dem Holen gilt der VOR dem
    Abruf gelesene Stand; was danach dazukam, ändert die Prüfsumme und gilt als nicht geholt. `adresse`: woher der Stand kommt, ohne
    Angabe von der eingestellten Verbindung. `abweichend` (nur nach dem Holen): was hier absichtlich anders bleibt (bewusst_abweichend)."""
    if stand is None:
        return
    if threading.current_thread() is threading.main_thread():
        _geholt_eintragen(stand, schema, nur_ohne_eintraege, adresse, abweichend)
    else:  # beim Hochladen: Die Verbindung zur Termin-Datei gehört dem Fenster-Thread
        steuerung().geholt.emit(stand, schema, nur_ohne_eintraege, adresse)


def web_stand_unklar(stand, schema: str, adresse: str) -> None:
    """Nach `web_stand_zuruecknehmen`, nur aus dem Fenster-Thread: Dieser Stand ist fehlerfrei geholt, aber in der geöffneten Datei fehlt noch etwas
    daraus oder steht anders, und ein weiteres Holen ändert daran nichts. Er gilt damit nicht als geholt, sondern als unklar, bis der Nutzer die
    Unterschiede bestätigt. `stand` ist wie bei `web_stand_merken` der vor dem Abruf gelesene."""
    s = steuerung()
    ansicht = s.termin_ansicht()
    if stand is None or ansicht is None or ansicht.conn is None or not ansicht.aktueller_pfad:
        return
    kennung, termine = stand
    summe, pfad = next((t.pruefsumme for t in termine if t.schema == schema), ""), os.path.abspath(ansicht.aktueller_pfad)
    # Zuerst die Datei: Ohne ihren Vermerk hieße es später vielleicht, sie sei noch nicht nachgesehen.
    if not summe or not web_beleg.offen_eintragen(ansicht.conn, kennung, schema):
        return
    if isinstance(belege := s.belege.get(os.path.normcase(pfad)), dict):
        s.belege[os.path.normcase(pfad)] = {**belege, (kennung, schema): ""}
    if ist_eigene_adresse(adresse):
        _gesehen_uebernehmen(stand)
    _merken(f"unterschiede/{kennung}/{schema}", summe)
    _geholt_merken(kennung, schema, summe, pfad)


def _gesehen_uebernehmen(stand) -> None:
    """So weiß die Ansicht sofort, was jetzt dort steht. Beim Holen ist es der Stand vor dem Abruf."""
    s = steuerung()
    _gesehen_merken(stand)
    if s.lage is not None and s.lage.zustand == "laeuft":
        s.lage.ergebnisse[""] = stand
        s.ergebnisse_zeit = float("-inf")  # beim nächsten leisen Nachsehen gleich den Stand von jetzt lesen


def _geholt_eintragen(stand, schema: str, nur_ohne_eintraege: bool, adresse: str | None = None, abweichend=()) -> None:
    s = steuerung()
    ansicht = s.termin_ansicht()
    kennung, termine = stand
    if ist_eigene_adresse(desktop_web.einstellungen_lesen().adresse if adresse is None else adresse):
        _gesehen_uebernehmen(stand)
        if nur_ohne_eintraege and ansicht is not None:  # gerade veröffentlicht: Was sich danach ändert, sehen die Richter nicht
            try:
                web_beleg.starter_eintragen(ansicht.conn, kennung, schema, _zahlen_lesen(ansicht.conn, {}).starter)
            except sqlite3.Error as fehler:
                fehler_protokollieren(fehler)
            _merken(f"geaendert/{kennung}/{schema}", None)
    for t in termine:
        if t.schema != schema or (nur_ohne_eintraege and t.web_aenderungen):
            continue
        pfad = ""
        if ansicht is not None:
            try:
                hier = bekannte_abweichungen(ansicht.conn, {(kennung, schema): abweichend}).get((kennung, schema), ())
                bleibt = {_bestaetigung(a)[0] for a in hier}
                pfad = os.path.abspath(ansicht.aktueller_pfad)
                if abweichend:  # Lässt es sich nicht vermerken, gilt auch ein früherer Beleg nicht: Er sagte, alles sei gleich
                    _zurueckgenommen_merken(kennung, schema, pfad, steht_noch=True)
                web_beleg.beleg_eintragen(ansicht.conn, kennung, schema, t.pruefsumme, abweichend, bleibt)
                _zurueckgenommen_merken(kennung, schema, pfad, steht_noch=False, gut=True)
                lesbar = _wenn_lesbar(web_beleg.starter_lesen, ansicht.conn, None) is not None  # wie in `_belege_aus`
                _anders_auffrischen(ansicht.conn, pfad)
                s.belege[os.path.normcase(pfad)] = web_beleg.belege_lesen(ansicht.conn) if lesbar else web_beleg.UNLESBAR
            except sqlite3.Error as fehler:  # dann fragt das Programm vor dem Löschen eben nach
                fehler_protokollieren(fehler)
        _merken(f"unterschiede/{kennung}/{schema}", None)
        _geholt_merken(kennung, schema, t.pruefsumme, pfad)


def _ergebnis_hinweis(stand) -> str:
    """Hinweis auf nicht oder vielleicht nicht geholte Ergebnisse, mit Grund; "" wenn alles geholt ist. Vorher `_belege_auffrischen`."""
    offen, unklar = offene_ergebnisse(stand, _ergebnisse_gemerkt, _belegt)
    gruende = [_beleg_fehlt(stand[0], t.schema) for t in stand[1] if t.titel in unklar] if stand is not None else []
    return "\n\n".join(filter(None, (_ergebnis_satz(offen, unklar), *dict.fromkeys(gruende))))


def _ergebnis_satz(offen: list[str], unklar: list[str]) -> str:
    """Hinweis auf nicht geholte Ergebnisse; "" wenn alles geholt ist."""
    teile = []
    if offen:
        teile.append("Noch nicht geholte Eintragungen der Richter gibt es bei:\n" + "\n".join(f"- {t}" for t in offen))
    if unklar == [""]:
        teile.append("Ob alle Ergebnisse geholt sind, lässt sich gerade nicht feststellen (dafür muss die Web-Version laufen).")
    elif unklar:
        teile.append("Ob alle Ergebnisse geholt sind, ist unklar bei:\n" + "\n".join(f"- {t}" for t in unklar))
    return "\n\n".join(teile)


def _zeitpunkt(text: str) -> str:
    """„25.12.2026 10:15“ in der Zeit dieses Rechners; "" wenn unlesbar."""
    try:
        return datetime.fromisoformat(text).astimezone().strftime("%d.%m.%Y %H:%M")
    except (ValueError, OverflowError):
        return ""


def _stand_text(a: StandAngabe) -> str:
    """Einer von zwei Ständen, so genau, wie er sich lesen lässt."""
    zeit = _zeitpunkt(a.geoeffnet)
    kopf = ", ".join(filter(None, (f"Version {a.version or 'unbekannt'}", "läuft gerade" if a.laeuft else
                                   "nur die Datenbank läuft noch, sie ließ sich nicht wieder stoppen" if a.datenbank_laeuft else "gestoppt",
                                   f"zuletzt gestartet am {zeit}" if zeit else "")))
    if a.ergebnisse is None:
        zeilen = ["- Termine und Ergebnisse ließen sich nicht lesen."]
    else:
        _kennung, termine = a.ergebnisse
        offen, unklar = offene_ergebnisse(a.ergebnisse, _ergebnisse_gemerkt, _belegt)
        zeilen = []
        for t in termine:
            letzte = _zeitpunkt(t.letzte)
            zeilen.append("- " + ", ".join(filter(None, (
                f"{t.titel}: " + ("1 Ergebnis" if t.ergebnisse == 1 else f"{t.ergebnisse} Ergebnisse"),
                f"letzte Eintragung im Web {letzte}" if letzte else "nichts im Web eingetragen" if t.web_aenderungen == 0 else "",
                "noch nicht geholt" if t.titel in offen else "unklar, ob geholt" if t.titel in unklar else
                f"geholt, b{container_weg.anders_satz(starts)[1:-1]}" if (starts := _abweichende_starts(a.ergebnisse, t)) else ""))))
    return f"Stand {a.nummer} ({kopf})\n" + "\n".join(zeilen or ["- kein Termin"])


def datei_hinweis(ansicht, andere: list[str] | tuple = ()) -> str:
    """Zu „Erst Ergebnisse holen…“: Geholt wird immer in die geöffnete Datei. `andere`: Termine, bei denen auch noch etwas zu holen ist."""
    try:
        with _kurz_warten(ansicht.conn):
            titel = desktop_web._termin_titel(ansicht.conn)
    except sqlite3.OperationalError:  # gerade gesperrt
        titel = os.path.basename(ansicht.aktueller_pfad or "")
    return f"„Erst Ergebnisse holen…“ holt in die geöffnete Datei: {titel}." + (f"\n{_andere_holen(andere)}" if andere else "")


def _andere_holen(andere) -> str:
    return (f"Für {'; '.join(andere)} bitte abbrechen, links „Anderer Termin“ wählen, dessen Datei öffnen und dort holen.")


@dataclass(frozen=True)
class _Holen:
    """Was die Rückfragen vor dem Stoppen, Löschen und Beenden zum Holen anbieten. Geholt wird nur in den geöffneten Termin; ist dort nichts zu
    holen, gibt es den Knopf nicht, sonst käme danach dieselbe Frage wieder."""
    knoepfe: tuple[tuple[str, str], ...] = ()
    text: str = ""
    datei: str = ""  # zu „Termin vom … öffnen…“

    @property
    def vorgabe(self) -> str:
        return "holen" if self.knoepfe and self.knoepfe[0][0] == "holen" else "abbrechen"


def _offene(stand, termine) -> tuple[list[str], list[str]]:
    """(sicher nicht geholt, unklar) unter diesen Terminen des Stands."""
    return offene_ergebnisse((stand[0], list(termine)), _ergebnisse_gemerkt, _belegt)


def anderswo_zu_holen(adresse: str) -> tuple[list[str], str]:
    """Für den Bericht vom Holen: (andere Termine der eigenen Web-Version, aus denen noch etwas zu holen ist, der von heute zuerst; Datei des
    ersten oder ""). Von einem anderen Server weiß das Programm das nicht."""
    if not verfuegbar() or not ist_eigene_adresse(adresse):
        return [], ""
    titel = sorted(offene_termine()[1], key=lambda t: lies_pruefungsdatum(t[-10:]) != _heute())
    datei = datei_zum_titel(titel[0]) if titel and not steuerung().holen_zwischendurch else ""
    return titel, "" if os.path.normcase(datei) == os.path.normcase(steuerung().termin_pfad) else datei


def _holen_anbieten(stand, gruppe: AlteGruppe | None, ansicht, moeglich: bool = True) -> _Holen:
    """`stand`: was gerade in der Web-Version steht, None wenn es sich nicht lesen ließ."""
    s, offen = steuerung(), ansicht is not None and not ansicht._gesperrt and _verbunden(gruppe)
    gerade = offen and _gerade_geholt(ansicht.conn)
    schon = "Gerade eben hast du geholt. Ob danach noch etwas dazukam, lässt sich nicht feststellen."
    # Aus dem Startfenster über einem geöffneten Termin (Prüfung 9): Geholt wird dort, nicht hier.
    drueben = ("Zum Holen dieses Fenster und das Startfenster schließen. Im geöffneten Termin geht es dann unter „Richter am Handy“."
               if not offen and s.termin_pfad and _verbunden(gruppe) else "")
    if stand is None:
        if not offen or not moeglich:
            return _Holen(text=drueben)
        return _Holen(text=schon) if gerade else _Holen((("holen", "Erst Ergebnisse holen…"),), datei_hinweis(ansicht))
    fremd = _andere_termine(stand, gruppe)[1]
    sicher, unklar = _offene(stand, [t for t in stand[1] if t not in fremd])
    andere = [titel for teil in _offene(stand, fremd) for titel in teil]
    if offen and moeglich and (sicher or unklar and not gerade):
        return _Holen((("holen", "Erst Ergebnisse holen…"),), datei_hinweis(ansicht, andere))
    zusatz = [schon] if offen and unklar and gerade else [drueben] if drueben and (sicher or unklar) else []
    if gruppe is not None and not _verbunden(gruppe):
        andere = []  # aus dieser alten Web-Version holt das Programm gerade gar nichts, auch nicht in eine andere Datei
    datei = datei_zum_titel(andere[0]) if andere else ""
    if datei and os.path.normcase(datei) != os.path.normcase(s.termin_pfad):
        return _Holen((("oeffnen", f"Termin vom {andere[0][-10:]} öffnen…"),), "\n\n".join(
            [*zusatz, f"Im geöffneten Termin ist nichts zu holen. Nicht geholt ist: {'; '.join(andere)}. Dafür ist dessen Datei zu öffnen."
             if s.termin_pfad else "Zum Holen ist die Datei dieses Termins zu öffnen."]), datei)
    if andere:
        zusatz.append(_andere_holen(andere) if s.termin_pfad else "Zum Holen ist die Datei dieses Termins zu öffnen.")
    return _Holen(text="\n\n".join(zusatz))


#: So viele Eintragungen nennt die zweite Rückfrage vor dem Löschen einzeln.
_EINTRAGUNGEN_HOECHSTENS = 8
_ZUM_STOPPEN = "Zum Stoppen unter „Mehr“ „Web-Version stoppen…“ wählen."
#: Und so lang höchstens je Starter: alle Punkte und jede Notiz vollständig, denn zwei Notizen können sich erst am Ende unterscheiden.
_WERTE_HOECHSTENS = 3000


def _eintragungen_lesen(verwaltung: Verwaltung, gruppe: AlteGruppe | None, stand) -> dict[str, list[Eintragung]] | None:
    """Für die Rückfragen vor dem Stoppen und Löschen; None: ließ sich nicht lesen oder nennt andere Termine als `stand`. Eine gestoppte
    Web-Version startet dafür niemand; vor dem Löschen der eigenen liest sie `Verwaltung.gestoppte_lesen`."""
    try:
        return passende_eintragungen(stand, verwaltung.eintragungen(gruppe))
    except Abgebrochen:
        raise
    except (ContainerFehler, ValueError, KeyError, TypeError, RecursionError):
        return None


def _ergebnisse_hier(conn) -> dict[tuple, dict] | None:
    """(Startnummer, Nachname, Vorname) -> Ergebnis in der geöffneten Datei; ohne Starts, die sich darin gleichen. None, wenn keine geöffnet
    oder sie gerade gesperrt ist: Dann nennt das Programm lieber zu viel."""
    if conn is None:
        return None
    try:
        with _kurz_warten(conn):
            return _je_start(conn)
    except sqlite3.Error:
        return None


def _je_start(conn) -> dict[tuple, dict]:
    ergebnisse, starts = ergebnisse_je_teilnehmer(conn), list_teilnehmer(conn)
    wer = [(t.get("startnummer"), t.get("nachname"), t.get("vorname") or "") for t in starts]
    return {w: {**(ergebnisse.get(t["id"]) or {}), _GEMELDET: t.get("disziplin") if t.get("art") == "ED" else None}
            for w, t in zip(wer, starts) if wer.count(w) == 1}


#: Neben den Werten eines Starts in der Datei: die Einzeldisziplin, für die er gemeldet ist. Nur deren Punkte zählen; None: alle
_GEMELDET = "gemeldet_fuer"


def _wer_im_web(e: Eintragung) -> str:
    name = _einzeilig(", ".join(filter(None, (e.nachname, e.vorname))), 60)
    return f"{'ohne Startnummer' if e.nummer is None else f'Nr. {_einzeilig(e.nummer, 8)}'} {name}"


def _kurz_gehasht(*werte) -> str:
    return hashlib.sha256(json.dumps(werte, default=repr).encode()).hexdigest()


class _Unterschiede:
    """Wo im Web und in der geöffneten Datei Verschiedenes steht (Marco 27.12.2026), und was davon der Nutzer schon bestätigt hat. Nur zu den
    Terminen dieser Datei: `text` zu denen, die nicht oder vielleicht nicht geholt sind; `anders` zu geholten, bei denen die Datei
    absichtlich andere Werte behält (nur, was noch nicht bestätigt ist).

    Ein Termin gilt nur dann als bestätigt, wenn sich alles vergleichen lässt und jeder Unterschied genau so bestätigt ist. Was aus dem Web in der
    Datei fehlt, lässt sich nur bestätigen, wenn der Stand im Web schon einmal geholt war: Dann wurde es danach in der Datei gelöscht, geleert
    oder umbenannt, oder das Holen konnte es nicht zuordnen (Prüfung 18). Sonst ist es noch zu holen. Nur für die Rückfragen vor dem Stoppen und Schließen: Vor dem Löschen und Ersetzen fragt das Programm immer."""

    def __init__(self, eintragungen: dict[str, list[Eintragung]] | None, stand, gruppe: AlteGruppe | None, conn,
                 loeschen: bool = False):
        self.stand, self.conn = stand, conn
        self.bestaetigt: set[str] = set()  # Schemas
        self.text = ""
        self.anders = ""
        self._zu_merken: dict[str, dict[str, str]] = {}
        self._schon_bestaetigt: dict[str, dict[str, str]] = {}  # ebenso, aber ohne neue Frage: Nur der Stand der Datei ist nachzutragen
        fremd = {t.schema for t in _andere_termine(stand, gruppe)[1]}
        if stand is not None and conn is not None:
            self._geholte([t for t in stand[1] if t.schema not in fremd and not any(_offene(stand, [t]))
                           and _beleg_hier(stand[0], t.schema) == t.pruefsumme])
        hier = _ergebnisse_hier(conn) if eintragungen and stand is not None else None
        if hier is None:
            return
        schon = _bestaetigte(conn, stand[0])
        neue, alte, je_termin, nur_am_pc = [], [], {}, set()
        werte, staende = self._datei_und_staende()
        ohne_unterschied = []
        for t in stand[1]:
            if t.schema in fremd or not any(_offene(stand, [t])):
                continue
            paare, vergleichbar, vielleicht_web = _paare(eintragungen.get(t.schema, []), hier, self._nur_am_pc(t))
            geholt = _ergebnisse_gemerkt(stand[0], t.schema) == t.pruefsumme
            if not geholt:  # Neues bringt das Holen; genannt wird, was es nicht zuordnen könnte, bestätigen lässt sich beides nicht
                vergleichbar = vergleichbar and not any(art in ("fehlt", "ohne_start") for art, _summe, _zeile in paare.values())
                paare = {was: paar for was, paar in paare.items() if paar[0] != "fehlt"}
            if not (geholt and vergleichbar and (paare or not loeschen) or any(art in ("anders", "ohne_start", "umgemeldet") for art, _summe, _zeile in paare.values())):
                continue
            datei = _dazu_im_web(eintragungen.get(t.schema, []), werte) if vergleichbar and werte is not None else None
            je_termin[t.schema] = t, paare, datei
            gemerkt = (schon or {}).get(t.schema, {})
            if paare:
                nur_am_pc.add(vielleicht_web.isdisjoint(paare))
            for was, (_art, summe, zeile) in paare.items():
                (alte if gemerkt.get(was) == summe else neue).append(zeile)
            # Was nur in der Datei steht, kann im Web auch gelöscht worden sein. Ist dort alles wie beim Bestätigen, ist es das nicht.
            summe_im_web, damals = staende.get((stand[0], t.schema), ("", {}))
            if datei is not None and _noch_so(damals, werte) and (paare or summe_im_web == t.pruefsumme) and all(
                    gemerkt.get(was) == summe or art == "nur_hier" and gemerkt.get(web_beleg.STAND_IM_WEB) == t.pruefsumme
                    for was, (art, summe, _zeile) in paare.items()):
                self.bestaetigt.add(t.schema)
                jetzt = {web_beleg.STAND_IM_WEB: t.pruefsumme, web_beleg.STAND_DER_DATEI: datei}
                if not jetzt.items() <= gemerkt.items():
                    self._schon_bestaetigt[t.schema] = {**gemerkt, **{was: summe for was, (_art, summe, _zeile) in paare.items()}, **jetzt}
            elif not paare:  # auch wenn früher etwas bestätigt war und inzwischen wieder alles gleich ist (Prüfung 19)
                ohne_unterschied.append(t.titel)
        zeilen = list(dict.fromkeys([*neue, *alte]))
        gezeigt, mehr = set(zeilen[:_EINTRAGUNGEN_HOECHSTENS]), len(zeilen) - _EINTRAGUNGEN_HOECHSTENS
        for schema, (t, paare, datei) in je_termin.items():
            gemerkt = (schon or {}).get(schema, {})
            merken = {was: summe for was, (art, summe, zeile) in paare.items() if (zeile in gezeigt or gemerkt.get(was) == summe) and (
                datei is not None or art not in ("fehlt", "ohne_start"))}
            if len(merken) == len(paare):
                merken |= {web_beleg.STAND_IM_WEB: t.pruefsumme} | ({} if datei is None else {web_beleg.STAND_DER_DATEI: datei})
            self._zu_merken[schema] = merken
        gleich = ("Alles, was im Web eingetragen ist, steht genauso in deiner Datei"
                  + (f" ({'; '.join(dict.fromkeys(ohne_unterschied))})" if zeilen else "") + ".") if ohne_unterschied else ""
        if not zeilen:
            self.text = gleich
            return
        ohne_start = any(art == "ohne_start" for _t, paare, _datei in je_termin.values() for art, _summe, _zeile in paare.values())
        self.text = ("Im Web steht etwas anderes als in deiner Datei:\n" + "\n".join(zeilen[:_EINTRAGUNGEN_HOECHSTENS])
                     + (f"\n… und {mehr} weitere" if mehr > 0 else "") + "\n" + (
                         "Hast du es hier selbst geändert, ist alles in Ordnung." if nur_am_pc == {True} else
                         "Das kann auch ein Richter geändert haben. Was im Web neu ist, übernimmt das Holen.")
                     + (" Wer in deiner Datei nicht gefunden wird, ist dort vielleicht gelöscht, umbenannt oder hat eine andere Startnummer."
                        if ohne_start else "")
                     + " Soll der Wert aus dem Web gelten und bringt ihn das Holen nicht, trag ihn unter „Ergebnisse eintragen“ ein."
                     + ("\nBei „Samt Daten löschen“ sind die hier genannten Werte aus dem Web endgültig weg." if loeschen else "")
                     + (f"\n{gleich}" if gleich else ""))

    def _datei_und_staende(self) -> tuple[dict | None, dict]:
        """(`_start_werte`, `bestaetigte_staende`); None und {}, wenn es sich gerade nicht lesen lässt. Dann ist nichts bestätigt."""
        try:
            with _kurz_warten(self.conn):
                return _start_werte(self.conn), web_beleg.bestaetigte_staende(self.conn)
        except sqlite3.Error:
            return None, {}

    def _nur_am_pc(self, t: TerminStand) -> Callable[[int | None, str, object], bool]:
        try:
            with _kurz_warten(self.conn):
                return nur_am_pc_geaendert(self.conn, t.kennung)
        except sqlite3.Error:
            return lambda *_wert: False

    def _geholte(self, termine: list[TerminStand]) -> None:
        try:
            with _kurz_warten(self.conn):
                alle = _anders_lesen(self.conn)
        except sqlite3.Error:
            return
        je_termin = {t.schema: alle.get((self.stand[0], t.schema), []) for t in termine}
        neue = {a.text: a.ziel_id for liste in je_termin.values() for a, bestaetigt in liste if not bestaetigt}
        if not neue:
            return
        zeilen = [f"- {text}" for text in neue]
        gezeigt = set(list(neue)[:_EINTRAGUNGEN_HOECHSTENS])
        for schema, liste in je_termin.items():
            self._zu_merken[schema] = dict(_bestaetigung(a) for a, bestaetigt in liste if bestaetigt or a.text in gezeigt)
        self.anders = (_kopf_und_zeilen(container_weg.anders_satz(len(set(neue.values())))[:-1] + ":", zeilen) + "\nDeine Werte bleiben, Holen ändert "
                       "daran nichts. Soll ein Wert aus dem Web gelten, trag ihn unter „Ergebnisse eintragen“ von Hand ein.")

    def zu_fragen(self):
        """Der Stand ohne die Termine, bei denen schon alles bestätigt ist."""
        return self.stand if self.stand is None else (self.stand[0], [t for t in self.stand[1] if t.schema not in self.bestaetigt])

    def merken(self, gefragt: bool = True) -> None:
        """Der Nutzer hat die Unterschiede gesehen und bestätigt. Scheitert das Merken, fragt das Programm eben noch einmal. `gefragt` False: Es
        war nichts Neues zu bestätigen. Dann kommt nur dazu, bei welchem Stand das gilt, sonst meldete die Anzeige es weiter als unklar."""
        zu_merken = {**self._schon_bestaetigt, **(self._zu_merken if gefragt else {})}
        if not zu_merken:
            return
        try:
            for schema, was in zu_merken.items():
                with _kurz_warten(self.conn):
                    web_beleg.bestaetigt_merken(self.conn, self.stand[0], schema, was)
        except sqlite3.Error as fehler:
            fehler_protokollieren(fehler)
        if steuerung().termin_pfad:
            _anders_auffrischen(self.conn, steuerung().termin_pfad)
            _termin_kopf(steuerung().termin_conn)  # die Datei ist geändert: Der Merker „alle_da“ gehört zu ihrem Stand


def _bestaetigte(conn, kennung: str) -> dict[str, dict[str, str]] | None:
    try:
        with _kurz_warten(conn):
            return web_beleg.bestaetigt_lesen(conn, kennung)
    except sqlite3.Error:
        return None


def _paare(eintragungen: list[Eintragung], hier: dict[tuple, dict], nur_am_pc) -> tuple[dict[str, tuple[str, str, str]], bool, set[str]]:
    """(Unterschied -> (Art, Prüfsumme der beiden Werte, Zeile für die Rückfrage), lässt sich alles vergleichen?, Unterschiede, die nicht
    nachweislich nur am PC entstanden sind). Arten wie in db_sync.unterschiede, dazu „ohne_start“: Den Teilnehmer gibt es in der Datei nicht,
    und „umgemeldet“: Die Punkte stehen in der Datei, zählen dort aber nicht, weil er jetzt für eine andere Disziplin gemeldet ist.
    `nur_am_pc`: siehe db_sync.nur_am_pc_geaendert. Hat im Web niemand etwas eingetragen, ist es auch so."""
    paare, vergleichbar, gesehen, vielleicht_web = {}, True, set(), set()
    for e in eintragungen:
        wer = (e.nummer, e.nachname, e.vorname)
        hat = hier.get(wer) if isinstance(e.nummer, int | None) and wer not in gesehen else None
        gefunden = unterschiede(e.ergebnis, hat)
        vergleichbar = vergleichbar and gefunden is not None
        if hat is None:  # nicht zuzuordnen
            if gefunden:
                was = _kurz_gehasht(*wer, "ohne_start")
                vergleichbar = vergleichbar and wer not in gesehen and was not in paare  # zweimal derselbe: Welcher welcher ist, weiß niemand
                paare[was] = "ohne_start", _kurz_gehasht(*((u.gruppe, u.werte[0]) for u in gefunden)), _zeile_im_web(e) + _NICHT_GEFUNDEN
                vielleicht_web.add(was)
            continue
        gesehen.add(wer)
        for u in gefunden or ():
            if u.art in ("anders", "fehlt") or e.von_richtern:
                was = _kurz_gehasht(*wer, u.gruppe)
                paare[was] = u.art, _kurz_gehasht(*u.werte), f"- {_wer_im_web(e)} – {u.text}"
                if e.von_richtern and not nur_am_pc(hat.get("teilnehmer_id"), u.gruppe, u.werte[0]):
                    vielleicht_web.add(was)
        fuer = hat.get(_GEMELDET)
        for g, wert in werte_je_gruppe({**_LEER, **e.ergebnis}).items() if gefunden is not None and e.von_richtern and fuer else ():
            art, _, disziplin = g.partition(":")
            if art == "punkte" and disziplin != fuer and not ist_leer(wert) and (was := _kurz_gehasht(*wer, g)) not in paare:
                punkte = ", ".join(eingetragene_werte(dict(zip(WERT_GRUPPEN[g], wert))))
                paare[was] = "umgemeldet", _kurz_gehasht(*wert, fuer), (
                    f"- {_wer_im_web(e)} – {_einzeilig(punkte, 60)}: steht in deiner Datei, zählt dort aber nicht (gemeldet für {_einzeilig(fuer, 40)})")
                vielleicht_web.add(was)
    return paare, vergleichbar, vielleicht_web


_NICHT_GEFUNDEN = " (in deiner Datei nicht gefunden)"


def _zeile_im_web(e: Eintragung) -> str:
    return f"- {_wer_im_web(e)}: {_einzeilig('; '.join(eingetragene_werte(e.ergebnis)), _WERTE_HOECHSTENS)}"


def _eintragungen_text(eintragungen: dict[str, list[Eintragung]] | None, stand, gruppe: AlteGruppe | None, ansicht, warnung: str) -> str:
    """Was beim endgültigen Löschen verloren ginge: die Eintragungen der Richter, die nicht genauso in der geöffneten Termin-Datei stehen, je mit
    dem Wert von dort. Verglichen wird alles, auch was als geholt gilt: Der Beleg sieht nicht, dass jemand danach am PC etwas geleert oder
    überschrieben hat (Prüfung 12). Was sich nicht vergleichen lässt, steht getrennt da. `warnung`: was die erste Rückfrage zu nicht Geholtem
    gesagt hat; ohne sie "", wenn nichts verloren ginge."""
    if eintragungen is None or stand is None:
        if not warnung and stand is not None and all(t.web_aenderungen == 0 for t in stand[1]):
            return ""  # nie etwas im Web eingetragen
        return "Was die Richter darin eingetragen haben, ließ sich nicht lesen. Es kann etwas dabei sein, das in keiner deiner Termin-Dateien steht."
    conn = ansicht.conn if ansicht is not None and not ansicht._gesperrt else None
    hier, fremd = _ergebnisse_hier(conn), {t.schema for t in _andere_termine(stand, gruppe)[1]}
    # `fehlt`: (Start, Zeile, Web-Termin). Dieselbe Datei kann mehrmals im Web stehen.
    fehlt, unverglichen, titel, gleiche = [], [], [], 0
    for i, t in enumerate(stand[1]):
        vergleichbar = hier is not None and t.schema not in fremd
        # Ein nachweislich überholter Wert zählt nicht, aber nur, wenn der Termin sonst als geholt gilt. Der Stand nennt die Termine in der
        # Reihenfolge, in der sie veröffentlicht wurden.
        ueberholt = _ueberholt_hier(conn, t, stand[1][i + 1:]) if vergleichbar and not any(_offene(stand, [t])) else None
        for e in eintragungen.get(t.schema, []):
            werte = eingetragene_werte(e.ergebnis) if e.von_richtern else []
            if not werte:
                continue
            zeile = _zeile_im_web(e)
            if not vergleichbar:
                unverglichen.append(zeile)
                titel.append(t.titel)
                continue
            wer = e.nummer, e.nachname, e.vorname
            hat = hier.get(wer) if isinstance(e.nummer, int | None) else None
            if hat is None:
                fehlt.append((wer, zeile + _NICHT_GEFUNDEN, t))
                continue
            gefunden = unterschiede(e.ergebnis, hat)
            if gefunden is not None and all(u.art == "nur_hier" or ueberholt is not None and ueberholt(hat.get("teilnehmer_id"), u.gruppe, u.werte[0])
                                            for u in gefunden):
                gleiche += 1
                continue
            # Nur, was anders ist; lässt sich das nicht deutlich zeigen, steht alles da.
            texte = [nebeneinander(u) for u in gefunden or ()]
            if texte and None not in texte:
                fehlt.append((wer, f"- {_wer_im_web(e)} – {'; '.join(texte)}", t))  # jede Angabe ist schon begrenzt, hier fällt nichts mehr weg
                continue
            fehlt.append((wer, f"{zeile} (in deiner Datei: {_einzeilig('; '.join(eingetragene_werte(hat)), _WERTE_HOECHSTENS) or 'nichts eingetragen'})"
                          + "".join(u.stelle for u in gefunden or ()), t))
    teile = [_kopf_und_zeilen(kopf, zeilen) for kopf, zeilen in (
        ("Diese Eintragungen der Richter stehen nicht oder anders in deiner Termin-Datei:", _je_web_termin(fehlt, stand)),
        ("Diese Eintragungen der Richter lassen sich nicht vergleichen, denn ihre Termin-Datei ist gerade nicht geöffnet oder gesperrt "
         f"({'; '.join(dict.fromkeys(titel))}):", list(dict.fromkeys(unverglichen)))) if zeilen]
    if teile or not warnung:
        return "\n\n".join(teile)
    return ("Die Punkte, die jetzt darin stehen, hat auch deine geöffnete Termin-Datei. Seit dem letzten Holen wurde im Web aber etwas geändert "
            "oder gelöscht." if gleiche else "Im Web wurde seit dem letzten Holen etwas geändert oder gelöscht. Punkte stehen dort gerade keine.")


def _je_web_termin(fehlt: list[tuple[tuple, str, TerminStand]], stand) -> list[str]:
    """Steht derselbe Start in mehreren Web-Terminen, erscheint eine gleiche Zeile nur einmal, und bei verschiedenen steht dabei, aus welchem sie ist."""
    zeilen: dict[tuple, dict[str, TerminStand]] = {}
    for wer, zeile, t in fehlt:
        zeilen.setdefault(wer, {}).setdefault(zeile, t)
    alle: list[str] = []
    for je in zeilen.values():
        for zeile, t in je.items():
            gleich = [x.schema for x in stand[1] if x.titel == t.titel]  # in der Reihenfolge, in der sie veröffentlicht wurden
            alle.append(zeile if len(je) == 1 else f"{zeile} ({t.titel}{f', {gleich.index(t.schema) + 1}. Veröffentlichung' if len(gleich) > 1 else ''})")
    return alle


def _kopf_und_zeilen(kopf: str, zeilen: list[str]) -> str:
    mehr = len(zeilen) - _EINTRAGUNGEN_HOECHSTENS
    return "\n".join([kopf, *zeilen[:_EINTRAGUNGEN_HOECHSTENS], *([f"… und {mehr} weitere"] if mehr > 0 else [])])


def _ueberholt_hier(conn, termin: TerminStand, spaetere: list[TerminStand]) -> Callable[[int | None, str, object], bool] | None:
    try:
        with _kurz_warten(conn):
            return ueberholte_werte(conn, termin.kennung, [t.kennung for t in spaetere if t.kennung])
    except sqlite3.Error:
        return None


# --- Fenster -------------------------------------------------------------------------------------

def _meldung(parent, titel: str, text: str, warnung: bool = False) -> None:
    """Hinweis mit „OK“. Der Text kann von Podman stammen und wird deshalb nie als HTML gedeutet."""
    _ausfuehren(RollMeldung(parent, titel, text, [("ok", "OK")], warnung=warnung))


class AdminDialog(QDialog):
    """Erster Administrator der Web-Version, mit `konten` ein neues Passwort für einen vorhandenen. Das Passwort bleibt im
    Arbeitsspeicher, auf Wunsch kommt es in den Windows-Tresor."""

    def __init__(self, parent=None, konten: list[str] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Administrator-Passwort zurücksetzen" if konten else "Administrator anlegen")
        self.name_feld = QLineEdit(konten[0] if konten else "admin")
        self.name_feld.setMaxLength(60)
        self.name_wahl = QComboBox()  # nur zum Auswählen, nie zum Eintippen: Zurücksetzen legt kein Konto an
        self.name_wahl.addItems(konten or [])
        self.passwort_feld = QLineEdit()
        self.passwort_feld.setEchoMode(QLineEdit.Password)
        self.wiederholen_feld = QLineEdit()
        self.wiederholen_feld.setEchoMode(QLineEdit.Password)
        self.merken_check = QCheckBox(desktop_web._merken_text())
        self.merken_check.setChecked(web_tresor.verfuegbar())
        self.merken_check.setEnabled(web_tresor.verfuegbar())
        formular = QFormLayout()
        formular.setRowWrapPolicy(QFormLayout.WrapLongRows)
        formular.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        formular.addRow("Benutzername:", self.name_wahl if konten else self.name_feld)
        formular.addRow(f"{'Neues Passwort' if konten else 'Passwort'} (mindestens {PASSWORT_MINDESTLAENGE} Zeichen):", self.passwort_feld)
        formular.addRow("Passwort wiederholen:", self.wiederholen_feld)
        self.hinweis = HinweisZeile("fehlt")
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Weiter…" if konten else "Anlegen")
        knoepfe.accepted.connect(self._pruefen)
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.setWindowTitle("Administrator-Passwort zurücksetzen" if konten else "Administrator-Konto anlegen")
        layout.addWidget(UmbruchLabel(
            "Für ein vorhandenes Administrator-Konto der Web-Version auf diesem Rechner. Termine, Ergebnisse und die anderen Konten "
            "bleiben unverändert. Schreib dir das neue Passwort auf." if konten else
            "Mit diesem Konto lädst du Termine hoch und legst im Browser die Konten der Richter an. Schreib dir das "
            "Passwort auf: Das Programm kann es später nicht anzeigen."))
        layout.addLayout(formular)
        layout.addWidget(self.merken_check)
        layout.addWidget(self.hinweis)
        layout.addStretch(1)
        layout.addWidget(knoepfe)
        enter_loest_knopf_aus(self)
        self.setMinimumWidth(60 * self.fontMetrics().averageCharWidth())
        self.passwort_feld.setFocus()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._hoehe_nachziehen()

    def _hoehe_nachziehen(self) -> None:
        self.layout().activate()
        hoehe = self.layout().totalHeightForWidth(self.width())
        if hoehe > self.height():
            self.resize(self.width(), hoehe)

    def name(self) -> str:
        """Beim Zurücksetzen genau der Name aus der Liste: Das Eingabefeld kürzt lange Namen."""
        return self.name_wahl.currentText() if self.name_wahl.count() else self.name_feld.text().strip()

    def _pruefen(self) -> None:
        if not self.name().strip():
            fehler, feld = "Bitte einen Benutzernamen eingeben.", self.name_feld
        elif len(self.passwort_feld.text()) < PASSWORT_MINDESTLAENGE:
            fehler, feld = f"Das Passwort braucht mindestens {PASSWORT_MINDESTLAENGE} Zeichen.", self.passwort_feld
        elif self.passwort_feld.text() != self.wiederholen_feld.text():
            fehler, feld = "Die beiden Passwörter sind nicht gleich.", self.wiederholen_feld
        else:
            self.accept()
            return
        self.hinweis.setzen(fehler)
        self._hoehe_nachziehen()
        feld.setFocus()
        feld.selectAll()


def _wahl(parent, titel: str, text: str, knoepfe: list[tuple[str, str]], vorgabe: str = "abbrechen", warnung: bool = False,
          abbrechen: bool | str = True) -> str:
    """Rückfrage mit „Abbrechen“ als letztem Knopf; Esc und das Schließkreuz zählen als Abbrechen. `abbrechen=False`: Es gibt nichts
    abzubrechen, Esc zählt dann wie die Vorgabe. Ein Text ersetzt „Abbrechen“, wo unklar wäre, was abbricht."""
    meldung = RollMeldung(parent, titel, text, [*knoepfe, *([("abbrechen", abbrechen if isinstance(abbrechen, str) else "Abbrechen")]
                                                            if abbrechen else [])],
                          abbruch="abbrechen" if abbrechen else vorgabe, warnung=warnung, vorgabe=vorgabe)
    _ausfuehren(meldung)
    return meldung.gewaehlt


#: Bleibt im Schritt stehen, bis der erste neue Zugang da ist: Im Browser sieht man das Fenster davor nicht mehr.
_ZUGAENGE_ANLEITUNG = ("Die Seite ist im Browser offen: „Erweitert“, dann „Weiter“ wählen, mit deinem Administrator-Konto anmelden, im Menü „Benutzer“ "
                       "Namen und Passwort eintragen, Rolle „Nur Eintragen“, dann „Benutzer anlegen“. Das Programm merkt von selbst, wenn ein Zugang "
                       "dazukommt.")

_ALLES_GEHOLT = "Alles, was die Richter bisher eingetragen haben, ist geholt."
_BESTAETIGT = ("Im Web steht noch etwas anderes als in deiner Datei. Das hast du schon bestätigt, und seitdem hat es sich nicht geändert. Alles andere ist "
               "geholt.")
_PODMAN_BLEIBT = ("Podman und WSL bleiben installiert, vielleicht braucht sie ein anderes Programm. Brauchst du sie nicht mehr, entfernst du sie in "
                  "Windows unter „Einstellungen“ → „Apps“.")

#: Was nach „Erst Ergebnisse holen…“ noch aussteht (ContainerBereich._nach_dem_holen).
_WORT = {"gestoppt": "gestoppt", "entfernt": "entfernt", "geloescht": "gelöscht"}
_TUN = {"gestoppt": "stoppen", "entfernt": "entfernen", "geloescht": "löschen"}


# --- Bereich in der Ansicht ----------------------------------------------------------------------

class ContainerBereich(QWidget):
    """Der Weg „auf diesem Rechner“ in der Ansicht „Richter am Handy“ (`ansicht`): oben der wahre Stand mit genau einem Hauptknopf,
    darunter „Einmal vorbereiten“ und „Am Prüfungstag“, dann Einzelheiten und alte Container. `nur_vorbereiten`: ohne geöffneten
    Termin (aus dem Startfenster), „Am Prüfungstag“ steht dann nur da, wenn es darauf ankommt (`_tag_zeigen`)."""

    #: So oft sieht der Bereich leise nach dem Netz, solange die Web-Version läuft und er zu sehen ist.
    NACHSEHEN_MS = 120_000
    #: So oft sieht die offene Ansicht nach, ob sich der Termin geändert hat. Fragt nur die geöffnete Verbindung, nie Podman.
    TAKT_MS = 5_000

    def __init__(self, ansicht, nur_vorbereiten: bool = False):
        super().__init__()
        self.ansicht = ansicht
        self.nur_vorbereiten = nur_vorbereiten
        self.steuerung = steuerung()
        self._weiter = False  # „Einrichten“ geht nach jedem gelungenen Schritt von selbst weiter
        self._danach: Callable[[], None] | None = None  # was nach „Starten“ folgen soll
        self._alle_zeigen = False
        self._vorbereitung_zeigen = False
        self._stand_oben: container_weg.Gesamtstand | None = None

        # Oben: was gilt, und der eine nächste Schritt
        self.schild = Schild()
        self.karte = Karte("Web-Version auf diesem Rechner", self.schild)
        self.stand_text = UmbruchLabel()
        self.karte.inhalt.addWidget(self.stand_text)
        self.adresse_label = UmbruchLabel(name="kartenTitel")
        self.adresse_label.setAccessibleName("Adresse für die Richter")
        self.adresse_hinweis = UmbruchLabel(
            "Diese Adresse tippen die Richter am Handy in den Browser. An einem anderen Ort oder in einem anderen WLAN kann sie anders lauten. Beim ersten "
            "Mal warnt der Browser vor dem Zertifikat. Das ist hier normal: „Erweitert“, dann „Weiter“ wählen.", name="leise")
        self.kopieren_btn = QPushButton("Adresse kopieren")
        self.kopieren_btn.clicked.connect(self._kopieren)
        self.adresse_platz = QWidget()
        adresse = QVBoxLayout(self.adresse_platz)
        adresse.setContentsMargins(0, 2, 0, 2)
        adresse.setSpacing(4)
        for widget in (self.adresse_label, self.adresse_hinweis):
            adresse.addWidget(widget)
        self.karte.inhalt.addWidget(self.adresse_platz)
        self.erneut_btn = QPushButton("Erneut versuchen")
        self.erneut_btn.clicked.connect(lambda: self.steuerung.wiederholen and self.steuerung.wiederholen())
        self.fehler_zeile = HinweisZeile("fehlt", knopf=self.erneut_btn)

        # Nach „Erst Ergebnisse holen…“ und einem Wechsel der Ansicht ist noch nichts gestoppt oder entfernt: Das steht hier, mit dem Knopf dazu.
        self._vorgemerkt: Callable[[], None] | None = None
        self.vorgemerkt_btn = QPushButton("Weiter…")
        self.vorgemerkt_btn.clicked.connect(self._vorgemerktes)
        self.vorgemerkt_zeile = HinweisZeile("fehlt", knopf=self.vorgemerkt_btn)  # über den Karten: gilt auch beim Weg „eigener Server“

        self.auftrag_label = UmbruchLabel()
        self.balken = QProgressBar()
        self.balken.setObjectName("fortschritt")
        self.balken.setTextVisible(False)
        self.balken.setFixedHeight(8)
        self.balken.setRange(0, 0)
        self.balken.setAccessibleName("Der Auftrag läuft")
        self.abbrechen_btn = QPushButton("Abbrechen")
        self.abbrechen_btn.clicked.connect(self.steuerung.abbrechen)
        self.auftrag_zeile = QWidget()
        spalte = QVBoxLayout(self.auftrag_zeile)
        spalte.setContentsMargins(0, 4, 0, 4)
        spalte.addWidget(self.auftrag_label)
        spalte.addWidget(self.balken)
        spalte.addWidget(self.abbrechen_btn, 0, Qt.AlignLeft)
        self.vorgang_platz = QWidget()  # wandert dorthin, wo geklickt wurde (_vorgang_umhaengen)
        vorgang = QVBoxLayout(self.vorgang_platz)
        vorgang.setContentsMargins(0, 0, 0, 0)
        for widget in (self.fehler_zeile, self.auftrag_zeile):
            vorgang.addWidget(widget)
        self.karte.inhalt.addWidget(self.vorgang_platz)
        self._rechner = True  # Weg „auf diesem Rechner“, sonst „eigener Server“ (weg_zeigen)

        self.haupt_btn = als_hauptknopf(QPushButton("Einrichten…"))
        self.haupt_btn.clicked.connect(self._hauptknopf)
        self.pruefen_btn = QPushButton("Neu prüfen")
        self.pruefen_btn.clicked.connect(lambda: self._neu_pruefen())
        self.starten_btn = QPushButton("Web-Version starten")
        self.starten_btn.clicked.connect(lambda: self._tun("starten"))
        self.stoppen_btn = QPushButton("Web-Version stoppen…")
        self.stoppen_btn.clicked.connect(lambda: self._stoppen())
        self.aktualisieren_btn = QPushButton("Web-Version aktualisieren…")
        self.aktualisieren_btn.clicked.connect(self._aktualisieren)
        self.passwort_btn = QPushButton("Administrator-Passwort zurücksetzen…")
        self.passwort_btn.clicked.connect(self._passwort_zuruecksetzen)
        self.sperren_btn = QPushButton("Zugriff der Handys sperren…")
        self.sperren_btn.clicked.connect(lambda: self._netz_sperren())
        self.entfernen_btn = QPushButton("Web-Version entfernen…")
        self.entfernen_btn.clicked.connect(lambda: self._entfernen())
        self.bericht_btn = QPushButton("Letzter Bericht vom Holen…")
        self.bericht_btn.clicked.connect(lambda: desktop_web.letzten_bericht_zeigen(self.ansicht, self.ansicht.conn))
        self.mehr_btn = MehrKnopf([self.starten_btn, self.stoppen_btn, self.bericht_btn, self.aktualisieren_btn, self.passwort_btn, None,
                                   self.sperren_btn, self.entfernen_btn])
        self.karte.inhalt.addWidget(UmbruchReihe(self.haupt_btn, self.kopieren_btn, self.mehr_btn))

        # Phase 1 und 2
        self.vorbereitung_btn = link_knopf("Ansehen")
        self.vorbereitung_btn.clicked.connect(self._vorbereitung_umschalten)
        self.vorbereitung_schild = Schild("fertig", "fertig")
        self.vorbereitung_karte = Karte("Einmal vorbereiten: zu Hause, mit Internet", self.vorbereitung_schild, self.vorbereitung_btn)
        self.vorbereitung_platz = self._platz(self.vorbereitung_karte)
        self.tag_karte = Karte("Am Prüfungstag: ohne Internet")
        self.tag_platz = self._platz(self.tag_karte)

        self.server_btn = link_knopf("Ich habe einen eigenen Server")
        self.server_btn.setToolTip("Zeigt Verbinden, Veröffentlichen und Holen für einen Server, der woanders läuft")
        self.server_btn.clicked.connect(lambda: self.ansicht.weg_waehlen("server"))

        self.alle_btn = link_knopf("Einzelheiten zeigen")
        self.alle_btn.clicked.connect(self._alle_umschalten)
        self.einzelheiten_karte = Karte("Einzelheiten", self.pruefen_btn, self.alle_btn)
        self.einzelheiten = QWidget()
        self.punkte_platz = QVBoxLayout(self.einzelheiten)
        self.punkte_platz.setContentsMargins(0, 0, 0, 0)
        self.punkte_platz.setSpacing(8)
        self.einzelheiten_karte.inhalt.addWidget(self.einzelheiten)

        self.alte_karte = Karte("Früher von Hand eingerichtete Web-Versionen")
        self.alte_karte.inhalt.addWidget(UmbruchLabel(
            "Sie stammen aus der bisherigen Anleitung (Container). Du kannst sie stoppen oder löschen.", name="leise"))
        self.alte_platz = self._platz(self.alte_karte)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        for karte in (self.vorgemerkt_zeile, self.karte, self.vorbereitung_karte, self.tag_karte, self.einzelheiten_karte, self.alte_karte):
            layout.addWidget(karte)
        layout.addWidget(self.server_btn, 0, Qt.AlignLeft)
        # Die Steuerung überlebt den Terminwechsel, dieser Bereich nicht: nur eigene Methoden verbinden, nie die eines Kindes.
        # Dessen Verbindung löst PySide beim Löschen nicht (UX-Test 25.12.2026: „Unerwarteter Fehler“ nach einem Terminwechsel).
        self.steuerung.geaendert.connect(self._geaendert)
        self.steuerung.fortschritt.connect(self._fortschritt_zeigen)
        self.steuerung.verworfen.connect(self._absicht_verwerfen)
        self._zuletzt_nachgesehen = 0.0
        self._wunsch, self._wunsch_geprueft = "", False  # was der Knopf im Überblick oder Startfenster versprochen hat (ausfuehren)
        self._uhr = QTimer(self)
        self._uhr.timeout.connect(self._nachsehen)
        self._uhr.start(self.NACHSEHEN_MS)
        self._gezeigt: tuple = ()  # wovon die Anzeige abhängt (_abhaengig)
        self._datei_gezeigt: tuple | None = None
        self._takt = QTimer(self)
        self._takt.timeout.connect(self._takt_abgelaufen)
        self._takt.start(self.TAKT_MS)
        self.zeigen()

    def weg_zeigen(self, rechner: bool, server_waehlbar: bool) -> None:
        """Beim Weg „eigener Server“ bleiben nur die alten Web-Versionen auf diesem Rechner zu sehen."""
        for widget in (self.karte, self.vorbereitung_karte, self.einzelheiten_karte):
            widget.setVisible(rechner)
        self.tag_karte.setVisible(rechner and self._tag_zeigen())
        self.server_btn.setVisible(rechner and server_waehlbar)
        # Vor dem Einrichten gleich unter dem Stand: Wer einen Server hat, soll nicht erst alles lesen.
        self.layout().removeWidget(self.server_btn)
        self.layout().insertWidget(
            self.layout().count() if _merker("eigener") else self.layout().indexOf(self.karte) + 1, self.server_btn, 0, Qt.AlignLeft)
        als_hauptknopf(self.haupt_btn, rechner)
        self._rechner = rechner
        self._vorgang_umhaengen()

    def _vorgang_umhaengen(self) -> None:
        """Fortschritt und Fehler stehen in der Karte, in der geklickt wurde; ist sie nicht zu sehen, oben. Sonst endet „Starten“ einer alten
        Web-Version beim Weg „eigener Server“ wortlos."""
        lage = self.steuerung.lage
        if self.steuerung.ort == "alte" and lage is not None and lage.alte:
            ziel, stelle = self.alte_karte.inhalt, 1
        elif self._rechner:
            ziel, stelle = self.karte.inhalt, self.karte.inhalt.indexOf(self.adresse_platz) + 1
        else:
            ziel, stelle = self.layout(), 1
        if ziel.indexOf(self.vorgang_platz) < 0:
            self.vorgang_platz.parentWidget().layout().removeWidget(self.vorgang_platz)
            ziel.insertWidget(stelle, self.vorgang_platz)
        self.vorgang_platz.setVisible(not self.fehler_zeile.isHidden() or not self.auftrag_zeile.isHidden())

    def _tag_zeigen(self) -> bool:
        """Im Vorbereiten-Fenster lenkt „Am Prüfungstag“ nur ab, außer heute ist Prüfung (oder gestern), oder die Web-Version läuft schon."""
        u, lage = self._stand_umfeld, self.steuerung.lage
        return not self.nur_vorbereiten or bool(u.eigener) and (u.pruefungstag or u.vorbei or lage is not None and lage.zustand == "laeuft")

    @staticmethod
    def _platz(karte: Karte) -> QVBoxLayout:
        platz = QVBoxLayout()
        platz.setSpacing(8)
        karte.inhalt.addLayout(platz)
        return platz

    # -- Anzeige
    def _geaendert(self) -> None:
        if isValid(self):
            self.ansicht.aktualisieren()  # zeigt auch diesen Bereich
            self._weiter_nach_wunsch()

    def _absicht_verwerfen(self) -> None:
        """„Abbrechen“ meint alles, was mit einem Knopf begonnen hat: auch das Holen, Stoppen oder Starten, das erst noch gekommen wäre."""
        if isValid(self):
            self._wunsch, self._weiter, self._danach, self._vorgemerkt = "", False, None, None

    def _fortschritt_zeigen(self, text: str) -> None:
        if isValid(self):
            self.auftrag_label.setText(text)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        if AUTOMATISCH and self.steuerung.auftrag is None and (
                self.steuerung.lage is None or time.monotonic() - self.steuerung.gelesen > _FRISCH_SEKUNDEN):
            QTimer.singleShot(0, self, self._von_selbst_pruefen)

    def _von_selbst_pruefen(self) -> None:
        if self.isVisible() and self.steuerung.auftrag is None:
            self.steuerung.pruefen()

    def event(self, event) -> bool:  # type: ignore[override]
        # Zurück aus dem Browser oder den Windows-Einstellungen: Neue Zugänge und das umgestellte WLAN gleich zeigen.
        if event.type() == QEvent.WindowActivate:
            QTimer.singleShot(0, self, self._auffrischen_falls_veraltet)  # auch nach jedem Fenster davor
            if time.monotonic() - self._zuletzt_nachgesehen > 10:
                QTimer.singleShot(0, self, self._nachsehen)
        return super().event(event)

    def _abhaengig(self) -> tuple:
        """Alles, was die Anzeige außer der Lage bestimmt (die meldet sich mit `geaendert`). Aus Merkern und der geöffneten Datei, ohne Podman."""
        return (self.umfeld(), self.steuerung.zahlen.bericht, weg(), desktop_web.einstellungen_lesen(),
                desktop_web.im_web_veroeffentlicht(self.ansicht.aktueller_pfad))

    def _datei_stand(self) -> tuple | None:
        """Ändert sich mit dem Tag und mit jeder Änderung am Termin, hier oder anderswo. None: gerade gesperrt."""
        conn = self.ansicht.conn
        if conn is None:
            return (_heute(),)
        if time.monotonic() < self.steuerung.kopf_pause:
            return None
        try:
            with _kurz_warten(conn):
                return _heute(), conn.total_changes, conn.execute("PRAGMA data_version").fetchone()[0]
        except sqlite3.Error:
            return None

    def _takt_abgelaufen(self) -> None:
        if self._sichtbar() and (stand := self._datei_stand()) is not None and stand != self._datei_gezeigt:
            self._datei_gezeigt = stand
            self._auffrischen_falls_veraltet()

    def _auffrischen_falls_veraltet(self) -> None:
        """Was hier steht, darf nie älter sein als das im Überblick (Nachprobe 28.12.2026, N1). Baut nur neu, wenn es etwas Neues gibt."""
        if self._sichtbar() and self._abhaengig() != self._gezeigt:
            self.ansicht.aktualisieren()
        if time.monotonic() < self.steuerung.kopf_pause:  # gerade gesperrt: beim nächsten Takt noch einmal
            self._datei_gezeigt = None

    def _nachsehen(self) -> None:
        if AUTOMATISCH and self._sichtbar():
            self._zuletzt_nachgesehen = time.monotonic()
            self.steuerung.leise_nachsehen()

    @staticmethod
    def _leeren(platz: QVBoxLayout) -> None:
        while platz.count():
            widget = platz.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def _alle_umschalten(self) -> None:
        self._alle_zeigen = not self._alle_zeigen
        self.aktualisieren()

    def _vorbereitung_umschalten(self) -> None:
        self._vorbereitung_zeigen = not self._vorbereitung_zeigen
        self.aktualisieren()

    def umfeld(self) -> container_weg.Umfeld:
        return umfeld(self.ansicht.conn, None if self.ansicht._gesperrt else self.ansicht.aktueller_pfad)

    def aktualisieren(self) -> None:
        self.zeigen()
        self._weiter_nach_wunsch()

    def zeigen(self) -> None:
        """Zeichnet nur, stößt nichts an."""
        s, lage = self.steuerung, self.steuerung.lage
        beschaeftigt = s.auftrag is not None
        self._gezeigt = self._abhaengig()
        u = self._gezeigt[0]
        oben = container_weg.gesamtstand(lage, u)
        zustand = lage.zustand if lage else ""
        davor, self._stand_oben, self._stand_umfeld = self._stand_oben, oben, u
        self.ansicht.titel_setzen(bool(u.eigener) and (u.pruefungstag or u.vorbei))
        self.schild.setzen(*container_weg.schild(oben, lage, u))
        self.karte.titel_label.setText(oben.titel)
        self.stand_text.setText(oben.text)
        adressen = container_weg.adressen(lage, u) if oben.adresse or oben.aktion in container_weg.MIT_ADRESSE else []
        self.adresse_platz.setVisible(bool(adressen))
        self.adresse_label.setText(" oder ".join(adressen).replace(".", ".\u200b"))
        self.kopieren_btn.setVisible(bool(adressen) and oben.aktion != "kopieren")
        self.fehler_zeile.setzen("\n".join(filter(None, (s.netz_meldung, s.fehler))))
        self.erneut_btn.setVisible(s.wiederholen is not None)
        if self._vorgemerkt is None or beschaeftigt:
            self.vorgemerkt_zeile.setzen("")
        else:
            self.vorgemerkt_zeile.setzen(self._vorgemerkt_text)
        self.vorgemerkt_btn.setVisible(self._vorgemerkt is not None)
        self.auftrag_zeile.setVisible(beschaeftigt)
        if beschaeftigt:
            self.auftrag_label.setText(s.text)
            self.abbrechen_btn.setVisible(s.auftrag.abbrechbar)
        fokus_name = self._fokus_beiseite(oben, davor)
        rollen = self._rollstelle()
        self.haupt_btn.setText(oben.knopf)

        for platz in (self.punkte_platz, self.vorbereitung_platz, self.tag_platz):
            self._leeren(platz)
        if lage:
            self._zeilen_bauen(lage, beschaeftigt)
        self.einzelheiten.setVisible(self._alle_zeigen and lage is not None)
        self.alle_btn.setText("Ausblenden" if self._alle_zeigen else "Zeigen")
        self.alle_btn.setAccessibleName("Einzelheiten ausblenden" if self._alle_zeigen else "Einzelheiten zeigen")
        self.alle_btn.setVisible(lage is not None)
        self._schritte_bauen(lage, u, oben, beschaeftigt)

        stand = lage.stand if lage else None
        eigener = stand is not None and stand.generation is not None
        neuer, konflikt = bool(eigener and stand.neuer_als_programm), bool(eigener and stand.konflikt)
        for knopf in (self.haupt_btn, self.pruefen_btn, self.mehr_btn):
            knopf.setEnabled(not beschaeftigt)
        self.starten_btn.setEnabled(bool(u.eigener) and container_weg.startbar(lage, u))
        self.stoppen_btn.setEnabled(bool(stand and stand.irgendetwas_laeuft and not konflikt))
        self.aktualisieren_btn.setEnabled(bool(eigener and not stand.aktuell and not neuer and not konflikt))
        self.passwort_btn.setEnabled(bool(eigener and stand.aktuell and zustand == "laeuft" and not konflikt))
        self.entfernen_btn.setEnabled(eigener)
        self.sperren_btn.setEnabled(bool(lage and lage.fakten.netz_eingerichtet))
        self.bericht_btn.setEnabled(not self.ansicht._gesperrt and self.steuerung.zahlen.bericht)
        for knopf, grund in ((self.passwort_btn, "Dafür muss die Web-Version laufen."), (self.stoppen_btn, "Die Web-Version läuft nicht."),
                             (self.bericht_btn, "Zu diesem Termin gibt es noch keinen."),
                             (self.aktualisieren_btn, "Die Web-Version passt schon zum Programm."),
                             (self.starten_btn, "Die Web-Version läuft schon." if zustand == "laeuft" else "Das geht gerade nicht. Der Grund steht oben.")):
            knopf.setToolTip("" if knopf.isEnabled() else grund)
        self._alte_bauen(lage.alte if lage else [], beschaeftigt)
        self._vorgang_umhaengen()
        self._fokus_zurueck(fokus_name)
        rollen()

    def _fokus_beiseite(self, oben: container_weg.Gesamtstand, davor: container_weg.Gesamtstand | None) -> str:
        """Vor dem Neubau: Die Tastatur steht auf einem Knopf, den es danach nicht mehr gibt oder der etwas anderes tut. Dann wartet sie auf dem
        Text darüber, wo keine Taste etwas auslöst. Liefert den Namen des Knopfs, auf den sie zurückgehört (`_fokus_zurueck`)."""
        anders = davor is not None and davor.aktion != oben.aktion
        if anders:
            self.haupt_btn.setDown(False)  # gerade gedrückt: Das Loslassen löste sonst die neue Aufgabe aus
        fokus = self.window().focusWidget() if self.isVisible() else None
        if fokus is None or not self.stand_text.isVisible():
            return ""
        if fokus is self.haupt_btn:
            if anders:
                fokus_ohne_rollen(self.stand_text)
            return ""
        if not any(platz.parentWidget().isAncestorOf(fokus) for platz in (self.punkte_platz, self.vorbereitung_platz, self.tag_platz, self.alte_platz)):
            return ""
        name = fokus.accessibleName()
        fokus_ohne_rollen(self.stand_text)
        return name

    def _fokus_zurueck(self, name: str) -> None:
        """Auf denselben Knopf wie vorher. Gibt es ihn nicht mehr, zum Beispiel weil seine Aufgabe jetzt der Hauptknopf hat, bleibt sie beim Text."""
        knopf = next((k for k in self.findChildren(QPushButton) if name and k.accessibleName() == name and not k.isHidden() and k.isEnabled()), None)
        if knopf is not None:
            fokus_ohne_rollen(knopf)

    def _rollstelle(self) -> Callable[[], None]:
        """Liefert, was nach dem Neubau den Ausschnitt wieder dorthin stellt, wo er war."""
        flaeche = getattr(self.ansicht, "rollbereich", None)
        if flaeche is None or not self.isVisible():
            return lambda: None
        leiste = flaeche.verticalScrollBar()
        stelle = leiste.value()

        def zurueck() -> None:
            flaeche.widget().layout().activate()
            leiste.setValue(stelle)

        return zurueck

    def _schritte_bauen(self, lage, u, oben, beschaeftigt: bool) -> None:
        schritte = container_weg.vorbereitung(lage, u)
        fertig = all(x.stand == "fertig" for x in schritte if x.kennung != "probe" or not u.pruefungstag)
        self.vorbereitung_karte.titel_label.setText("Vorbereitung" if fertig else "Einmal vorbereiten: zu Hause, mit Internet")
        self.vorbereitung_schild.setVisible(fertig)
        self.vorbereitung_btn.setVisible(fertig)
        self.vorbereitung_btn.setText("Ausblenden" if self._vorbereitung_zeigen else "Ansehen")
        self.vorbereitung_btn.setAccessibleName(f"Vorbereitung {self.vorbereitung_btn.text().lower()}")
        listen = [(self.vorbereitung_platz, schritte if not fertig or self._vorbereitung_zeigen else [])]
        if self._tag_zeigen():
            listen.append((self.tag_platz, container_weg.pruefungstag(lage, u)))
        jetzt = container_weg.SCHRITT_ZU.get(oben.aktion) if oben.art in ("offen", "ruhig") else None
        if jetzt == "starten" and u.vorbei:  # Dran ist es nur, falls die Prüfung heute weitergeht; das sagt der Text oben
            jetzt = None
        for platz, liste in listen:
            for x in liste:
                dran = x.kennung == jetzt and x.stand != "fertig"
                # Steht der Schritt schon oben als Hauptknopf, hier nicht noch einmal.
                knopf = (x.knopf, lambda a=x.aktion: self._tun(a)) if x.knopf and x.aktion and x.aktion != oben.aktion else None
                kurz = x.stand == "fertig" and x.kennung not in ("zugaenge", "veroeffentlichen") and x.aktion != "freigabe_zuruecknehmen"
                text = _ZUGAENGE_ANLEITUNG if x.kennung == "zugaenge" and self.steuerung.zugaenge_offen and (
                    container_weg.richter_konten(lage, u) or 0) <= self.steuerung.zugaenge_vorher else "" if kurz else x.text
                self._zeile(platz, x.titel, text,
                            Schild("fertig", "fertig") if x.stand == "fertig" else Schild("jetzt dran") if dran else None, knopf,
                            beschaeftigt or x.kennung in ("veroeffentlichen", "holen") and self.ansicht._gesperrt and not self.nur_vorbereiten)

    def _zeile(self, platz: QVBoxLayout, titel: str, text: str, schild: Schild | None = None, knopf: tuple[str, Callable] | None = None,
               gesperrt: bool = False) -> KartenZeile:
        rechts: list[QWidget] = [schild] if schild is not None else []
        if knopf is not None:
            k = QPushButton(knopf[0])
            k.setAccessibleName(f"{knopf[0]} {titel}")
            k.clicked.connect(lambda _=False, f=knopf[1]: f())
            k.setEnabled(not gesperrt)
            rechts.append(k)
        zeile = KartenZeile(titel, text, *rechts)
        platz.addWidget(zeile)
        return zeile

    def _zeilen_bauen(self, lage: Lage, beschaeftigt: bool) -> None:
        """Einzelheiten: alle Prüfpunkte mit ihrem Zustand. Was zu tun ist, sagt schon der Stand ganz oben."""
        def zeile(titel, text, schild=None, knopf=None):
            self._zeile(self.punkte_platz, titel, text, schild, knopf, beschaeftigt)

        r, stand = self.steuerung.rahmen_holen(), lage.stand
        if r.teststand:
            zeile("Teststand", f"Nur zum Testen: Statt der veröffentlichten Web-Version wird „{r.web_image}“ benutzt.",
                  Schild("Teststand", "fehlt"))
        if stand is not None and stand.konflikt:
            zeile("Zwei Stände", "In beiden kann etwas eingetragen sein, zum Beispiel weil die frühere Web-Version nach dem Aktualisieren noch einmal "
                  "lief. Es wurde nichts gelöscht. Bitte entscheide, mit welchem es weitergeht.", Schild("offen", "fehlt"),
                  ("Ansehen…", self._staende))
        elif stand is not None and stand.generation is not None and stand.generation.container:
            if stand.aktuell:
                zeile("Version", f"Web-Version und Programm haben beide Version {r.version}.", Schild("in Ordnung", "ok"))
            else:
                zeile("Version passt nicht", f"Web-Version {stand.version or 'unbekannt'}, Programm {r.version}.", Schild(
                    "neuer" if stand.neuer_als_programm else "alt", "fehlt"))
        if stand is not None and stand.daneben:
            zeile("Früherer Stand", "Du arbeitest mit dem anderen Stand weiter. Dieser liegt noch hier, mit allem, was darin eingetragen ist. Du kannst "
                  "ihn ansehen, löschen oder doch damit weiterarbeiten.", None, ("Ansehen…", self._staende))
        am = container_weg.bestaetigung(lage, self._stand_umfeld)
        for p in lage.punkte:
            if p.kennung == "netz" and am:
                zeile(p.titel, f"{p.text} Von dir bestätigt am {am}.", Schild("von dir bestätigt", "ok"), ("Zurücknehmen", self._freigabe_zuruecknehmen))
                continue
            zeile(p.titel, p.text, Schild("in Ordnung", "ok") if p.zustand == "ok" else
                  Schild(p.schild, "fehlt") if p.zustand == "fehlt" else None,
                  ("Freigeben…", self._netz_freigeben) if p.aktion == "netz" else None)
        if lage.zustand == "laeuft" and lage.admins:
            zeile("Administrator", ", ".join(lage.admins))

    def _alte_bauen(self, alte: list[tuple[AlteGruppe, bool]], beschaeftigt: bool) -> None:
        self._leeren(self.alte_platz)
        for gruppe, laeuft in alte:
            name = f"Projekt „{gruppe.projekt}“"
            tag = ".".join(reversed(gruppe.erstellt.split("-")))
            gesehen = _gesehen(gruppe.projekt)
            pruefungen = "" if gesehen is None else ("Enthält: " + "; ".join(t.titel for t in gesehen[1]) if gesehen[1] else "Enthält keine Prüfung")
            if gruppe.container:
                schalten = QPushButton("Stoppen…" if laeuft else "Starten")
                schalten.clicked.connect(lambda _=False, g=gruppe, an=laeuft: self._alte_schalten(g, an))
                mehr = MehrKnopf([("Samt Daten löschen…", lambda g=gruppe: self._alte_loeschen(g))])
                mehr.setAccessibleName(f"Mehr zu {name}")
                knoepfe = [schalten, mehr]
                text = ", ".join(t for t in (f"Version {gruppe.version}" if gruppe.version else "Version unbekannt",
                                             f"eingerichtet am {tag}" if tag else "") if t)
                if gruppe.version != VERSION:
                    text += f"\nPasst nicht zum Programm (Version {VERSION})."
                text += "\n" + (pruefungen or "Welche Prüfungen darin sind, zeigt das Programm, sobald sie läuft.")
                if laeuft and gruppe.port:
                    text += f"\nAdresse, nur an diesem Rechner: https://localhost:{gruppe.port}"
                schild = Schild(*(("läuft", "fertig") if laeuft else ("gestoppt",)))
            else:
                schalten = QPushButton("Daten löschen…")
                schalten.clicked.connect(lambda _=False, g=gruppe: self._alte_loeschen(g))
                knoepfe = [schalten]
                text = "\n".join(filter(None, ("Die Web-Version gibt es nicht mehr, aber noch ihre Termine, Ergebnisse und Konten"
                                               + (f" vom {tag}." if tag else "."), pruefungen)))
                schild = Schild("nur Daten")
            schalten.setAccessibleName(f"{schalten.text()} {name}")
            for knopf in knoepfe:
                knopf.setEnabled(not beschaeftigt)
            self.alte_platz.addWidget(KartenZeile(name, text, schild, *knoepfe))
        self.alte_karte.setVisible(bool(alte))

    def _kopieren(self) -> None:
        adressen = container_weg.adressen(self.steuerung.lage, self.umfeld())
        if adressen:
            QApplication.clipboard().setText(adressen[0])
            self._status("Adresse kopiert.")

    # -- Knöpfe
    def _hauptknopf(self) -> None:
        self._tun(self._stand_oben.aktion)

    def ausfuehren(self, aktion: str) -> None:
        """Aus dem Überblick oder dem Startfenster: tut, was dort auf dem Knopf stand, sobald das Programm nichts anderes mehr tut. Ist es
        inzwischen überholt, bleibt es bei der Anzeige."""
        self._wunsch, self._wunsch_geprueft = aktion if aktion in ("starten", "veroeffentlichen", "holen", "termin") else "", False
        self._weiter_nach_wunsch()

    def _weiter_nach_wunsch(self) -> None:
        if self._wunsch and self.steuerung.auftrag is None:
            QTimer.singleShot(0, self, self._wunsch_erfuellen)

    def _wunsch_erfuellen(self) -> None:
        s = self.steuerung
        if not self._sichtbar():
            self._wunsch = ""  # der Nutzer ist weitergegangen: nichts hinter seinem Rücken
        if not self._wunsch or s.auftrag is not None:
            return
        if s.lage is None and self._wunsch != "termin":
            if self._wunsch_geprueft:
                self._wunsch = ""  # das Prüfen ist gescheitert, der Grund steht da: nicht von selbst noch einmal
                return
            self._wunsch_geprueft = True
            s.pruefen()  # danach meldet sich `geaendert`
            return
        aktion, self._wunsch = self._wunsch, ""
        lage, u = s.lage, self.umfeld()
        if aktion == "termin":
            self._anderen_oeffnen()
        elif aktion == "holen" and (u.veroeffentlicht is not False or u.offen):
            self._tun("holen")
        elif aktion != "holen" and (container_weg.startbar(lage, u) or aktion == container_weg.gesamtstand(lage, u).aktion or (
                aktion == "veroeffentlichen" and lage is not None and lage.zustand == "laeuft" and lage.stand.aktuell)):
            self._tun(aktion)  # was der Hauptknopf anbietet, geht auch von hier, zum Beispiel an einer älteren Web-Version
        else:  # nie wortlos
            self._status({"holen": "Dieser Termin steht nicht in der Web-Version, es gibt für ihn nichts zu holen."}.get(aktion) or (
                "Die Web-Version läuft schon." if lage is not None and lage.zustand == "laeuft" else
                "Das geht gerade nicht. Was als Nächstes dran ist, steht oben."))

    def _anderen_oeffnen(self) -> None:
        """Die Datei des anderen Termins, aus dem noch zu holen ist; ist alles geholt, die der Prüfung von heute oder gestern."""
        u = self.umfeld()
        am = _heute() if u.heute_anderer else _gestern() if u.folgetag == "anderer" else None
        heutige = _die_eine([pfad for pfad, tag, _titel in self.steuerung.termine if tag == am]) if am else ""
        self._termin_wuenschen(heutige if u.heute_anderer and heutige else datei_zum_titel(u.offen_andere[0]) if u.offen_andere else heutige, "oeffnen")

    def _termin_wuenschen(self, pfad: str, auswahl: str) -> None:
        """Bittet darum, eine andere Termin-Datei zu öffnen und dort hierher zurückzukommen."""
        if pfad:
            self.ansicht.termin_gewuenscht.emit(pfad, auswahl)
            return
        tag = f" vom {self._stand_umfeld.tag}" if self._stand_umfeld.tag else ""
        _meldung(self, "Termin öffnen", f"Bitte öffne dafür den Termin{tag} " + (
            "im Startfenster und wähle dort links „Richter am Handy“. Gibt es ihn noch nicht: „Neuen Termin anlegen…“." if self.nur_vorbereiten else
            "über „Anderer Termin“ links und wähle dort wieder „Richter am Handy“."))

    def _tun(self, aktion: str) -> None:
        self._status("")
        if self.nur_vorbereiten and aktion in ("veroeffentlichen", "holen"):  # das geht nur mit geöffnetem Termin
            self._termin_wuenschen(datei_fuer(aktion, self.umfeld()), aktion)
            return
        {"pruefen": self._neu_pruefen, "einrichten": self._einrichten, "starten": self._einrichten,
         "aktualisieren": self._aktualisieren, "staende": self._staende, "admin": self._admin_anlegen,
         "verbinden": self._verbinden, "benutzer": self._konto_waehlen, "anmelden": self._anmelden, "freigeben": self._netz_freigeben,
         "freigabe_bestaetigen": self._freigabe_bestaetigen, "freigabe_zuruecknehmen": self._freigabe_zuruecknehmen,
         "netz_windows": self._netz_windows, "zugaenge": self._zugaenge, "kopieren": self._kopieren, "stoppen": self._stoppen,
         "probe": self._ausprobieren, "termin": self._anderen_oeffnen, "veroeffentlichen": lambda: self.web_ablauf(desktop_web.termin_veroeffentlichen),
         "holen": lambda: self.web_ablauf(desktop_web.ergebnisse_aus_web_holen)}[aktion]()

    def web_ablauf(self, ablauf: Callable) -> None:
        """Veröffentlichen und Holen; eine gestoppte Web-Version auf diesem Rechner wird dafür nach Rückfrage gestartet."""
        s = self.steuerung

        def los() -> None:
            if not self._sichtbar():
                return
            verbindung = desktop_web.einstellungen_lesen()
            if not ist_eigene_adresse(verbindung.adresse):  # nie an einen anderen Server
                self._status("Das Programm ist noch nicht mit der Web-Version auf diesem Rechner verbunden. Der nächste Schritt steht oben.")
                return
            ablauf(self.ansicht, verbindung)
            pfad = self.ansicht.aktueller_pfad
            if _schemas(pfad) and s.lage is not None and _veroeffentlicht(pfad, s.lage) is not True:
                s.pruefen()  # gerade veröffentlicht, aber die Liste der Termine ist noch die alte
            elif AUTOMATISCH:
                s.leise_nachsehen()
            s.geaendert.emit()

        verbindung_zum_weg()
        if s.lage is None:
            s.pruefen(danach=lambda: self.web_ablauf(ablauf))
        elif s.lage.zustand != "laeuft" and not s.antwortet:
            if _wahl(self, "Web-Version starten", "Die Web-Version auf diesem Rechner läuft gerade nicht. Jetzt starten und danach weitermachen?\n\n"
                     "Das dauert meist unter einer Minute.", [("ja", "Web-Version starten und weiter")], vorgabe="ja") == "ja":
                self._einrichten(los)
        else:
            los()

    def _netz_windows(self) -> None:
        _url_oeffnen(self, QUrl("ms-settings:network"), "Windows-Einstellungen → Netzwerk und Internet")

    def _anmelden(self) -> None:
        gelungen, _termine = desktop_web.mit_web_anmeldung(self.ansicht, lambda client: client.termine(), "Die Anmeldung wird geprüft…")
        if gelungen:
            self._status("Das Passwort stimmt.")
        self.steuerung.geaendert.emit()

    def _konto_waehlen(self) -> None:
        namen = list(self.steuerung.lage.admins) if self.steuerung.lage else []
        name, ok = QInputDialog.getItem(self, "Konto wählen", "Mit welchem Administrator-Konto soll das Programm arbeiten?", namen, 0, False)
        if ok and name:
            e = desktop_web.einstellungen_lesen()
            e.benutzer = name
            desktop_web.einstellungen_speichern(e)
            self.steuerung.geaendert.emit()

    def _zugaenge(self) -> None:
        e, u = desktop_web.einstellungen_lesen(), self.umfeld()
        adressen = container_weg.adressen(self.steuerung.lage, u) if u.pruefungstag else []
        zettel = (f"Benutzernamen, Passwort und die Adresse {adressen[0]} auf einen Zettel." if adressen else
                  "Benutzernamen und Passwort auf einen Zettel. Die Adresse schreibst du erst am Prüfungstag dazu, sie kann am anderen Ort eine "
                  "andere sein.")
        text = ("Für jeden Richter legst du einen Zugang an. Das geht im Browser:\n\n"
                "1. Der Browser warnt beim ersten Mal vor dem Zertifikat. Das ist hier normal, die Seite liegt auf diesem Rechner: „Erweitert“, dann "
                "„Weiter“ wählen.\n"
                f"2. Mit deinem Administrator-Konto anmelden{f' („{e.benutzer}“)' if e.benutzer else ''}. Dann im Menü „Benutzer“ wählen.\n"
                "3. Unter „Neuer Benutzer“ Namen und Passwort eintragen, Rolle „Nur Eintragen“, dann „Benutzer anlegen“. Für jeden Richter "
                "wiederholen.\n\nOben im Browser steht dabei 127.0.0.1. So heißt dieser Rechner für sich selbst; an den Handys geht nur die andere Adresse."
                f"\n\nSchreib jedem Richter {zettel} Danach hierher zurück, das "
                "Programm merkt von selbst, dass es neue Zugänge gibt.")
        if _wahl(self, "Zugänge für die Richter", text, [("ja", "Seite im Browser öffnen")], vorgabe="ja") == "ja":
            adresse = self.steuerung.rahmen_holen().adresse + "/admin/benutzer"
            self._zuletzt_nachgesehen = 0.0
            self.steuerung.zugaenge_offen = True
            self.steuerung.zugaenge_vorher = container_weg.richter_konten(self.steuerung.lage, u) or 0
            self.aktualisieren()  # die Anleitung steht jetzt im Schritt
            _url_oeffnen(self, QUrl(adresse), adresse)

    # -- Alles ausprobieren
    def _ausprobieren(self) -> None:
        lief = self.steuerung.lage is not None and self.steuerung.lage.zustand == "laeuft"
        if lief:
            self._probe(True)
        else:
            self._einrichten(lambda: self._probe(False))

    def _probe(self, lief: bool) -> None:
        s, bestaetigt = self.steuerung, freigabe_bestaetigt()

        def arbeit(auftrag: Auftrag) -> tuple[Lage, bool | None]:
            lage = s.lage_lesen(auftrag)
            s.melden("Die Adresse für die Handys wird geprüft…")
            adressen = container_weg.adressen(lage, container_weg.Umfeld(
                s.rahmen_holen().version, s.rahmen_holen().port_netz, bestaetigt=bestaetigt))
            erwartet = lage.stand.fingerabdruck if lage.stand else None
            return lage, any(_antwortet(a, erwartet) for a in adressen) if adressen else None

        def danach(antwort) -> None:
            lage, kette = antwort
            s._lage_setzen(lage)
            if not self._sichtbar():
                s.geaendert.emit()
                return
            u = self.umfeld()
            fehlt = container_weg.fehlt_zur_vorbereitung(lage, u)
            if lage.zustand != "laeuft":
                fehlt.insert(0, "Web-Version starten")
            elif lage.antwortet is None:
                fehlt.insert(0, "Ob die Web-Version antwortet, ließ sich nicht prüfen. Unter „Einzelheiten“ „Neu prüfen“ wählen")
            elif not lage.antwortet:
                fehlt.insert(0, "Die Web-Version antwortet nicht. Unter „Mehr“ stoppen und wieder starten")
            if kette is False:
                fehlt.append("Die Adresse für die Handys antwortet nicht. Unter „Mehr“ den Zugriff der Handys sperren und danach neu freigeben")
            _probiert_merken(not fehlt)
            s.geaendert.emit()
            u = self.umfeld()
            netz = (f"Zum Abschluss am besten selbst testen: Handy ins selbe WLAN, dann {container_weg.adressen(lage, u)[0]} öffnen und als Richter "
                    "anmelden. Ob eine andere Firewall die Handys aufhält, zeigt nur dieser Test." if kette else container_weg.netz_hinweis(lage, u))
            if u.pruefungstag and not fehlt and netz and not kette:  # Heute zählt das WLAN
                fehlt.append("Das WLAN für die Handys")
            if fehlt:
                if u.veroeffentlicht is False:
                    fehlt.append(f"{container_weg.TERMIN}. Das geht schon zu Hause")
                _meldung(self, "Noch nicht bereit", "\n\n".join(filter(None, (
                    "Das fehlt noch:\n" + "\n".join(f"- {x}" for x in fehlt), "Der nächste Schritt steht oben in der Ansicht.", netz))), warnung=True)
                return
            konten, am = container_weg.richter_konten(lage, u), container_weg.bestaetigung(lage, u)
            frei = f"Zugriff der Handys: von dir bestätigt am {am}" if am else "Die Handys sind freigegeben"
            geht = (f"- Die Web-Version passt zum Programm (Version {u.version})\n- Alles ist geladen, am Prüfungstag braucht es kein Internet\n"
                    f"- {'1 Zugang' if konten == 1 else f'{konten} Zugänge'} für Richter\n- {frei}")
            anderswo = "An einem anderen Ort ist die Adresse eine andere, das Programm zeigt sie dann."
            enden = [("stoppen", "Web-Version stoppen"), ("laufen", "Weiterlaufen lassen")]
            if u.veroeffentlicht and not u.geaendert:
                wahl = _wahl(self, "Die Richter können eintragen" if u.pruefungstag and kette else "Bereit für den Prüfungstag",
                             f"Alles ist vorbereitet:\n{geht}\n- Der Termin ist veröffentlicht\n\n{netz}" + (
                                 "" if u.pruefungstag else f"\n\nAm Prüfungstag genügt „Starten“. {anderswo}"), enden,
                             vorgabe="laufen" if lief or kette or container_weg.pruefung_moeglich(u) else "stoppen", abbrechen=False)
            else:
                noch = container_weg.veroeffentlichen(u) if u.veroeffentlicht is False else None
                titel = noch.titel if noch else container_weg.NOCH_EINMAL if u.geaendert else "Unklar, ob der Termin veröffentlicht ist"
                wahl = _wahl(self, titel, f"Die Web-Version selbst ist fertig:\n{geht}\n\n" + (
                    f"{titel}. {noch.text}" if noch else
                    "Es fehlt noch: Den Termin noch einmal veröffentlichen. Seit dem letzten Mal haben sich Teilnehmer, Startnummern oder Prüfungen "
                    "geändert." if u.geaendert else "Ob der Termin schon veröffentlicht ist, ließ sich gerade nicht prüfen.")
                             + f"\n\n{netz}\n\n{anderswo}",
                             [("veroeffentlichen", container_weg.veroeffentlichen(u).knopf), *enden], vorgabe="veroeffentlichen", abbrechen=False)
            if wahl == "stoppen":
                self._stoppen()
            elif wahl == "veroeffentlichen":
                self._tun("veroeffentlichen")

        s.starten("Alles wird ausprobiert…", arbeit, danach)

    # -- Einrichten: ein Schritt nach dem anderen
    def _einrichten(self, danach: Callable[[], None] | None = None) -> None:
        """Alles, was bis zur laufenden Web-Version noch fehlt; am Prüfungstag ist das nur noch das Starten. `danach`, wenn sie läuft."""
        self._weiter, self._danach = True, danach
        if not _merker("eigener"):
            _merken("begonnen", True)
        lage = self.steuerung.lage
        # Woran nur der Nutzer etwas ändern kann (Neustart, BIOS, Platz), ist inzwischen vielleicht erledigt.
        if lage is None or any(p.zustand == "fehlt" and not p.aktion for p in lage.punkte):
            self.steuerung.pruefen(danach=self._naechster_schritt)
        else:
            self._naechster_schritt()

    def _weitermachen(self, _ergebnis=None) -> None:
        """Nach einem Schritt neu prüfen und mit dem nächsten weitermachen, aber nur, solange der Bereich zu sehen ist."""
        if self._weiter and self._sichtbar():
            self.steuerung.pruefen(danach=self._naechster_schritt)

    def _sichtbar(self) -> bool:
        try:
            return self.isVisible()
        except RuntimeError:  # die Ansicht gibt es nach einem Terminwechsel nicht mehr
            return False

    def _naechster_schritt(self) -> None:
        lage = self.steuerung.lage
        if not self._sichtbar() or not self._weiter or lage is None:
            return
        f = lage.fakten
        for p in lage.punkte:
            if p.zustand != "fehlt" or p.kennung == "internet" and lage.stand and lage.stand.generation:
                continue
            if p.aktion == "maschine_starten":
                self.steuerung.handeln("Die Web-Version wird vorbereitet (nach einem Neustart etwa eine Minute)…", lambda _v: None,
                                       self._naechster_schritt_danach)
                return
            schritt = {"wsl": self._wsl, "wsl_neu": lambda: self._wsl(True), "podman": self._podman,
                       "podman_neu": lambda: self._podman(True), "maschine_anlegen": self._maschine}.get(p.aktion)
            if schritt is not None:
                schritt()
            else:
                self._weiter = False
                _meldung(self, p.titel, p.text)
            return
        if not f.bereit or lage.stand is None:
            self._weiter = False
            return
        if lage.stand.konflikt:
            self._weiter = False
            self._staende()
            return
        if lage.stand.neuer_als_programm:
            self._weiter = False
            _meldung(self, "Web-Version ist neuer", f"Die Web-Version ist {lage.stand.version}, das Programm ist Version "
                     f"{VERSION}. Bitte das Programm aktualisieren. Die Daten bleiben unverändert.")
            return
        if container_weg.ist_veraltet(lage.stand):
            self._weiter = False
            self._aktualisieren()
            return
        if lage.zustand in ("nichts", "unvollstaendig") and not self._einrichten_erlaubt(lage):
            self._weiter = False
            return
        self.steuerung.handeln("Die Web-Version wird gestartet…", lambda v: v.starten(), lambda _fp: self._gestartet(), anmelden=True)

    def _naechster_schritt_danach(self, _ergebnis) -> None:
        self._naechster_schritt()

    def _einrichten_erlaubt(self, lage: Lage) -> bool:
        daten = lage.stand.generation is not None and lage.stand.generation.volume is not None
        text = ("Die Web-Version auf diesem Rechner einrichten?\n\n"
                + ("Vorhandene Termine und Konten in der Datenbank werden weiterverwendet.\n\n" if daten else "")
                + ("" if lage.fakten.images_fehlen == 0 else
                   "- Noch etwa 300 MB kommen aus dem Internet: die SHS-Web-Version (ghcr.io, MIT-Lizenz), die Datenbank "
                   "PostgreSQL (PostgreSQL-Lizenz) und der Webserver Caddy (Apache-Lizenz 2.0), beide von docker.io.\n")
                + "- Das Programm erzeugt Passwörter und ein Zertifikat für die verschlüsselte Verbindung.\n"
                  + ("" if daten else "- Danach legst du dein Administrator-Konto an.\n") + "\nSie bleibt auf diesem Rechner und im WLAN des "
                  "Vereins, nicht im Internet.\n\n"
                  "Administratorrechte braucht es dafür nicht. Du kannst jederzeit abbrechen und später weitermachen.")
        return _wahl(self, "Web-Version einrichten", text, [("ja", "Einrichten")], vorgabe="ja") == "ja"

    def _gestartet(self) -> None:
        self._weiter, danach, self._danach = False, self._danach, None
        if not self._sichtbar():
            return
        lage = self.steuerung.lage
        if lage and lage.admin is False:
            self._admin_anlegen()
        elif danach is not None:
            danach()
        else:
            adressen = container_weg.adressen(lage, self.umfeld())
            self._status(f"Die Web-Version läuft. Adresse für die Richter: {adressen[0]}" if adressen else
                         "Die Web-Version läuft. Was noch fehlt, steht oben.")

    def _verbinden(self) -> None:
        """Trägt den Container in die Web-Verbindung ein; die zu einem eigenen Server bleibt für den anderen Weg gemerkt. Der Fingerabdruck
        ist am laufenden Dienst geprüft (Verwaltung.starten)."""
        lage, r = self.steuerung.lage, self.steuerung.rahmen_holen()
        if lage is None or lage.stand is None or not lage.stand.fingerabdruck:
            return
        _merken("weg", "rechner")
        verbindung_zum_weg()
        e = desktop_web.einstellungen_lesen()
        if not e.benutzer and lage.admins and len(lage.admins) == 1:
            e.benutzer = lage.admins[0]
        e.adresse, e.fingerabdruck = r.adresse, lage.stand.fingerabdruck
        desktop_web.einstellungen_speichern(e)
        self._status("Das Programm ist jetzt mit der Web-Version auf diesem Rechner verbunden.")
        self.steuerung.geaendert.emit()

    def _admin_anlegen(self) -> None:
        dialog = AdminDialog(self)
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        name, passwort = dialog.name(), dialog.passwort_feld.text()
        merken = dialog.merken_check.isChecked()

        def danach(neu: bool) -> None:
            if not neu:
                _meldung(self if self._sichtbar() else None, "Administrator anlegen",
                         "Es gibt schon einen Administrator. Kennst du sein Passwort nicht mehr: „Mehr“ → „Administrator-Passwort "
                         "zurücksetzen…“.")
                return
            e, r = desktop_web.einstellungen_lesen(), self.steuerung.rahmen_holen()
            if e.adresse == r.adresse:
                e.benutzer = name
                desktop_web.einstellungen_speichern(e)
                if not (merken and web_tresor.passwort_speichern(e.adresse, name, passwort)):
                    desktop_web._passwort_merken(e, passwort)
            self._status(f"Das Administrator-Konto „{name}“ ist angelegt.")
            self.steuerung.geaendert.emit()  # nach einem Terminwechsel zeigt es die neue Ansicht

        self.steuerung.handeln("Der Administrator wird angelegt…", lambda v: v.admin_anlegen(name, passwort), danach, abbrechbar=False)

    def _passwort_zuruecksetzen(self) -> None:
        """Marco 25.12.2026: Passwort vergessen. Nur für vorhandene Administratoren im eigenen Container."""
        self.steuerung.starten("Die Administrator-Konten werden gelesen…", lambda a: self.steuerung.verwaltung(a).administratoren(),
                               self._passwort_fragen)

    def _passwort_fragen(self, konten: list[str]) -> None:
        if not self._sichtbar():
            return
        if not konten:
            _meldung(self, "Administrator-Passwort zurücksetzen", "Es gibt noch keinen Administrator. Bitte zuerst „Konto anlegen…“ wählen.")
            return
        benutzer = desktop_web.einstellungen_lesen().benutzer.casefold()
        dialog = AdminDialog(self, sorted(konten, key=lambda k: k.casefold() != benutzer))  # das eigene Konto zuerst
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        name, passwort, merken = dialog.name(), dialog.passwort_feld.text(), dialog.merken_check.isChecked()
        if _wahl(self, "Administrator-Passwort zurücksetzen",
                 f"Das neue Passwort für „{name}“ jetzt setzen?\n\nDas alte gilt dann nicht mehr, und dieses Konto wird überall abgemeldet, auch "
                 "auf den Handys. Alles andere bleibt unverändert.", [("ja", "Zurücksetzen")], vorgabe="ja") != "ja":
            return

        def danach(_ergebnis) -> None:
            """Erst merken, dann melden: Sonst fragt „Ergebnisse der Richter holen…“ trotz „ist geändert“ nach dem Passwort."""
            e, r, zusatz = desktop_web.einstellungen_lesen(), self.steuerung.rahmen_holen(), ""
            if e.adresse == r.adresse and e.benutzer.casefold() in ("", name.casefold()):
                e.benutzer = name
                desktop_web.einstellungen_speichern(e)
                web_tresor.passwort_loeschen(e.adresse)  # auch wenn „merken“ jetzt aus ist: Das alte stimmt nicht mehr
                desktop_web.passwort_vergessen()
                if merken and web_tresor.passwort_speichern(e.adresse, name, passwort):
                    zusatz = " Das Programm hat es sich gemerkt."
                else:
                    desktop_web._passwort_merken(e, passwort)
                    zusatz = " Das Programm merkt es sich bis zum Beenden."
            self._status(f"Das Passwort für „{name}“ ist geändert.{zusatz}")
            self.steuerung.geaendert.emit()

        self._status("")  # „ist geändert“ vom letzten Mal nicht stehen lassen, solange das neue nicht gemerkt ist
        self.steuerung.handeln("Das neue Passwort wird gesetzt…", lambda v: v.admin_passwort_setzen(name, passwort), danach,
                               abbrechbar=False)

    # -- Installieren
    def _wsl(self, aktualisieren: bool = False) -> None:
        text = (("Das Windows-Subsystem für Linux aktualisieren?" if aktualisieren else
                 "Das Windows-Subsystem für Linux (WSL 2) installieren?") + "\n\n"
                "- Was: ein Teil von Windows, in dem die Web-Version läuft\n"
                "- Woher: von Microsoft\n"
                f"- Lizenz: {voraussetzungen.LINK_WSL_LIZENZ}\n"
                "- Administratorrechte: ja, Windows fragt gleich danach. Kennst du das Kennwort nicht: abbrechen und die Person holen, die den "
                "Rechner betreut\n"
                + ("" if aktualisieren else "- Neustart: danach nötig. Den machst du selbst, wenn es passt. Danach erinnert "
                   "das Programm daran, und es geht an derselben Stelle weiter.\n")
                + "\nEs öffnet sich ein schwarzes Fenster. Bitte warten, bis es sich von selbst schließt.")
        if _wahl(self, "WSL installieren", text, [("ja", "Aktualisieren" if aktualisieren else "Installieren")]) != "ja":
            self._weiter = False
            return
        startzeit, r = voraussetzungen.startzeit_windows(), self.steuerung.rahmen_holen()

        def arbeit(_auftrag) -> None:
            with sperre(r):
                voraussetzungen.wsl_installieren(aktualisieren)

        def danach(_ergebnis) -> None:
            if not aktualisieren:
                _merken("wsl_neustart", startzeit)
            self._weitermachen()

        self.steuerung.starten("WSL wird installiert (kann einige Minuten dauern)…", arbeit, danach, abbrechbar=False)

    def _podman(self, aktualisieren: bool = False) -> None:
        winget = self.steuerung.lage.fakten.winget
        if winget is None:
            self._weiter = False
            if _wahl(self, "Podman installieren",
                     "Auf diesem Rechner fehlt der Windows-Paketmanager (winget), mit dem das Programm Podman installiert. Bitte Podman "
                     f"von der Seite des Herstellers laden und installieren:\n\n{voraussetzungen.LINK_PODMAN}\n\nDanach hier auf „Neu "
                     "prüfen“ klicken.", [("ja", "Seite öffnen")], vorgabe="ja") == "ja":
                _url_oeffnen(self, QUrl(voraussetzungen.LINK_PODMAN), voraussetzungen.LINK_PODMAN)
            return
        text = (("Podman aktualisieren?" if aktualisieren else "Podman installieren?") + "\n\n"
                "- Was: das kostenlose Hilfsprogramm, in dem die Web-Version läuft\n"
                "- Woher: winget-Paket „RedHat.Podman“ (Windows-Paketmanager)\n"
                f"- Lizenz (Apache 2.0): {voraussetzungen.LINK_PODMAN_LIZENZ}\n"
                "- Administratorrechte: vielleicht, dann fragt Windows danach\n"
                "- Neustart: normalerweise nicht\n\n"
                "Mit „Installieren“ stimmst du der Lizenz und den Bedingungen des Windows-Paketmanagers zu.")
        if _wahl(self, "Podman installieren", text, [("ja", "Aktualisieren" if aktualisieren else "Installieren")]) != "ja":
            self._weiter = False
            return

        def danach(neustart: bool) -> None:
            if neustart:
                self._weiter = False
                _meldung(self if self._sichtbar() else None, "Podman installiert",
                         "Bitte den Rechner neu starten, wenn es passt. Danach hier weitermachen, der Überblick erinnert daran.")
            self._weitermachen()

        r = self.steuerung.rahmen_holen()

        def arbeit(_auftrag) -> bool:
            with sperre(r):
                return voraussetzungen.podman_installieren(winget, aktualisieren)

        self.steuerung.starten("Podman wird geladen und installiert (kann einige Minuten dauern)…", arbeit, danach, abbrechbar=False)

    def _maschine(self) -> None:
        text = ("Das kleine Linux für Podman laden und anlegen („Podman-Maschine“)?\n\n"
                "- Was: darin läuft die Web-Version\n"
                "- Woher: vom Podman-Projekt (quay.io), etwa 1 GB; für die Web-Version kommen danach noch etwa 300 MB dazu\n"
                "- Administratorrechte und Neustart: nein\n\n"
                "Das kann einige Minuten dauern und lässt sich nicht mittendrin abbrechen.")
        if _wahl(self, "Podman-Maschine anlegen", text, [("ja", "Anlegen")], vorgabe="ja") != "ja":
            self._weiter = False
            return
        pfad, r = self.steuerung.lage.fakten.podman_pfad, self.steuerung.rahmen_holen()

        def arbeit(_auftrag) -> None:
            podman = Podman(pfad)
            with sperre(r):
                if not podman.maschinen():
                    podman.maschine_anlegen()
                self.steuerung.melden("Die Podman-Maschine wird gestartet…")
                maschine = podman.maschinen()[0]
                if not maschine["laeuft"]:
                    podman.maschine_starten(maschine["name"])

        self.steuerung.starten("Die Podman-Maschine wird angelegt (kann einige Minuten dauern)…", arbeit, self._weitermachen,
                               abbrechbar=False)

    # -- Netz
    def _netz_freigeben(self) -> None:
        r = self.steuerung.rahmen_holen()
        text = ("Den Handys der Richter den Zugriff auf diesen Rechner erlauben?\n\n"
                "Das Programm legt zwei Dinge in Windows an:\n"
                f"- eine Firewall-Regel „{voraussetzungen.FIREWALL_NAME}“ (TCP-Port {r.port_netz}, nur Netze vom Typ „Privat“, nur "
                "Geräte im selben Netz)\n"
                "- eine Weiterleitung dieses Ports an die Web-Version. Ohne sie ist sie nur an diesem Rechner erreichbar.\n\n"
                "Beides bleibt bestehen, bis du es unter „Mehr“ → „Zugriff der Handys sperren…“ wieder entfernst. Läuft die "
                "Web-Version nicht, antwortet dort nichts.\n\nWindows fragt gleich nach Administratorrechten, im Namen von „Windows-"
                "Befehlsprozessor“. Das ist dieser Schritt. Kennst du das Kennwort nicht: abbrechen und die Person holen, die den Rechner betreut.")
        if _wahl(self, "Zugriff der Handys", text, [("ja", "Freigeben")]) == "ja":
            self._netz_aendern("Der Zugriff wird freigegeben…", lambda: voraussetzungen.netz_freigeben(r) or "Die Handys sind freigegeben.")

    def _neu_pruefen(self) -> None:
        """Vom Nutzer gewählt: Sagt Windows dabei, wie es um die Freigabe steht, ist eine Meldung vom letzten Freigeben oder Sperren überholt."""
        s = self.steuerung

        def gelungen() -> None:
            if s.netz_meldung and "unklar" not in (s.lage.fakten.firewall, s.lage.fakten.weiterleitung):
                s.netz_meldung = ""
                s.geaendert.emit()

        s.pruefen(gruendlich=True, danach=gelungen)

    def _netz_aendern(self, titel: str, tun: Callable[[], str]) -> None:
        """Danach immer neu lesen: Auch wenn etwas nicht ganz geklappt hat, ist die Freigabe vielleicht eine andere als vorher. Bis dahin gilt sie
        als unklar. Was dabei herauskam, steht schon vor dem Lesen da und bleibt, auch wenn es scheitert oder abgebrochen wird."""
        s = self.steuerung

        def arbeit(_auftrag) -> tuple[str, str]:
            try:
                return tun() or "", ""
            except ContainerFehler as exc:
                return "", exc.meldung
            except Exception as exc:  # noqa: BLE001 - auch dann ist neu zu lesen
                fehler_protokollieren(exc)
                return "", (f"Programmfehler ({type(exc).__name__}). Ob die Handys herankommen, ist unklar. Einzelheiten stehen in der Diagnose unter "
                            "„Einstellungen“.")

        def danach(antwort: tuple[str, str]) -> None:
            text, s.netz_meldung = antwort
            if s.lage is not None:
                fakten = replace(s.lage.fakten, firewall="unklar", weiterleitung="unklar")
                s.lage = replace(s.lage, fakten=fakten, punkte=_punkte(fakten, s.rahmen_holen(), s.lage.alte))
                s.netz = fakten
            if text:
                self._status(text)
            if not s.pruefen():
                s.geaendert.emit()

        s.starten(titel, arbeit, danach, abbrechbar=False)

    def _freigabe_bestaetigen(self) -> None:
        """Marco 26.12.2026: Sagt Windows nichts zur Freigabe, darf der Nutzer nach einem Test am Handy selbst bestätigen, dass der Zugriff geht."""
        s, r = self.steuerung, self.steuerung.rahmen_holen()
        lage = s.lage
        if lage is None or not container_weg.nicht_lesbar(lage.fakten):
            return
        adressen = lage.fakten.adressen_im_netz() or list(r.netzadressen)
        text = ("Windows sagt hier nicht, ob die Handys freigegeben sind. Teste es deshalb selbst:\n\n"
                f"1. Ein Handy ins selbe WLAN bringen und dort {f'https://{adressen[0]}:{r.port_netz}' if adressen else 'die Adresse der Web-Version'} "
                "öffnen.\n"
                "2. Der Browser warnt beim ersten Mal vor dem Zertifikat. Das ist hier normal: „Erweitert“, dann „Weiter“ wählen.\n"
                "3. Erscheint die Anmeldung des SHS-Prüfungsprogramms, geht der Zugriff.\n\n"
                "Die Bestätigung gilt nur für diesen Rechner. Das WLAN prüft das Programm trotzdem jedes Mal. Du kannst sie bei „Handys freigeben“ "
                "zurücknehmen.")
        if _wahl(self, "Zugriff der Handys bestätigen", text, [("ja", "Die Seite geht am Handy auf")]) != "ja":
            return
        if s.lage is None or not container_weg.nicht_lesbar(s.lage.fakten):  # während der Frage doch gelesen
            self.aktualisieren()
            return
        _merken("freigabe_bestaetigt", json.dumps([_heute().strftime("%d.%m.%Y"), socket.gethostname(), r.port_netz]))
        s.geaendert.emit()
        s.pruefen(danach=lambda: self._status("Der Zugriff der Handys ist von dir bestätigt."))

    def _freigabe_zuruecknehmen(self) -> None:
        _bestaetigung_vergessen()
        self._status("Die Bestätigung ist zurückgenommen.")
        self.steuerung.geaendert.emit()

    def _netz_sperren(self, nach_entfernen: bool = False) -> None:
        r, lage = self.steuerung.rahmen_holen(), self.steuerung.lage
        unklar = lage is not None and "unklar" in (lage.fakten.firewall, lage.fakten.weiterleitung)
        if _wahl(self, "Zugriff der Handys sperren",
                 f"Die Web-Version ist entfernt. Die Firewall-Regel und die Weiterleitung für die Handys sind {'vielleicht ' if unklar else ''}noch da. "
                 "Auch entfernen?\n\nWindows "
                 "fragt gleich nach Administratorrechten. Später geht es unter „Mehr“ → „Zugriff der Handys sperren…“."
                 if nach_entfernen else
                 "Die Firewall-Regel und die Weiterleitung wieder entfernen? Die Richter kommen dann nicht mehr an die Web-Version. "
                 "Windows fragt gleich nach Administratorrechten („Windows-Befehlsprozessor“).", [("ja", "Sperren")],
                 vorgabe="ja" if nach_entfernen else "abbrechen") == "ja":
            _freigabe_vergessen()
            self._netz_aendern("Der Zugriff wird gesperrt…", lambda: voraussetzungen.netz_sperren(r))
        elif nach_entfernen:
            self._status(f"Die Web-Version ist entfernt. Die Freigabe für die Handys ist {'vielleicht ' if unklar else ''}noch da.")

    # -- Stoppen
    def _stoppen(self, gruppe: AlteGruppe | None = None) -> None:
        self._vorgemerkt = None
        self._status("")
        self.steuerung.starten(_LESEN_TITEL, lambda a: self._ergebnisse_lesen(a, gruppe),
                               lambda antwort: self._stoppen_fragen(*antwort, gruppe), ort=_ort(gruppe))

    def _ergebnisse_lesen(self, auftrag: Auftrag, gruppe: AlteGruppe | None) -> tuple:
        """(Stand der Ergebnisse, Eintragungen dazu); die Eintragungen nur, wenn nicht alles sicher geholt ist."""
        try:
            verwaltung = self.steuerung.verwaltung(auftrag)
            stand = verwaltung.ergebnis_stand(gruppe)
            _belege_auffrischen([stand])
        except Abgebrochen:
            raise
        except (ContainerFehler, ValueError, KeyError):
            return None, None  # unklar, dann wird gefragt
        return stand, _eintragungen_lesen(verwaltung, gruppe, stand) if stand is not None and any(_offene(stand, stand[1])) else None

    def _wirklich_loeschen(self, eintragungen, stand, gruppe: AlteGruppe | None, laeuft: bool, warnung: str, zum_teil: bool = False) -> bool:
        """Zweite Rückfrage vor jedem endgültigen Löschen, wenn dabei etwas verloren gehen kann, das nicht genauso in der Termin-Datei steht.
        `warnung`: was die erste zu nicht Geholtem gesagt hat, "" wenn alles als geholt gilt. `zum_teil`: Nur ein Teil von ihr läuft."""
        nachsehen = "" if laeuft or gruppe is not None and not gruppe.container else (
            f"\n\nDie Web-Version {'läuft nur zum Teil' if zum_teil else 'ist gestoppt'}. Zum Nachsehen abbrechen und zuerst „Starten“ wählen.")
        gezeigt = ""
        while (text := _eintragungen_text(eintragungen, stand, gruppe, self.ansicht, warnung)) != gezeigt:
            # Noch einmal, wenn sich die Datei geändert hat, während die Frage offen war (zum Beispiel aus einem zweiten Programmfenster).
            if text and _wahl(self, "Eintragungen der Richter löschen?",
                              f"{text}{nachsehen}\n\nNach dem Löschen sind sie im Web endgültig weg. Trotzdem löschen?",
                              [("ja", "Endgültig löschen")], warnung=True) != "ja":
                return False
            gezeigt = text
        return True

    def _erst_holen(self, gruppe: AlteGruppe | None, laeuft: bool, danach: Callable[[], None], adresse: str) -> None:
        """„Erst Ergebnisse holen…“ vor dem Löschen; ein gestoppter Container wird dafür gestartet. `adresse`: wie `_holen_von`."""
        was = "geloescht" if gruppe else "entfernt"
        wer = _wer(gruppe)

        def holen(_ergebnis=None) -> None:
            if not isValid(self):  # Terminwechsel währenddessen
                return
            if not self._sichtbar() and _noch_verbunden(adresse):
                self._vormerken(was, danach, f"{wer} läuft jetzt. Geholt ist noch nichts, und sie ist noch nicht {_WORT[was]}.")
            elif _holen_von(adresse, self.ansicht, self, _WORT[was]):
                self._nach_dem_holen(was, danach, wer)

        if laeuft or not _noch_verbunden(adresse):
            holen()
        else:
            self.steuerung.handeln("Die Web-Version wird gestartet…",
                                   (lambda v: v.alte_starten(gruppe)) if gruppe else (lambda v: v.starten()), holen, ort=_ort(gruppe))

    def _nach_dem_holen(self, was: str, danach: Callable[[], None], wer: str) -> None:
        """Stoppt oder entfernt nur, solange der Nutzer hier ist. Hat er „Ergebnisse ansehen“ gewählt, fragt das Programm, statt den Rest
        stillschweigend zu vergessen oder ihn hinter seinem Rücken zu erledigen."""
        if not isValid(self):
            return
        if self._sichtbar():
            danach()
            return
        wort = _WORT[was]
        self._vormerken(was, danach, f"{wer} ist noch nicht {wort}.")  # nicht „geholt“: Die Richter tragen vielleicht weiter ein
        fenster = self.window()
        if _wahl(fenster, f"Noch nicht {wort}", f"Das Holen ist fertig. {wer} ist aber noch nicht {wort}.\n\nSieh dir die Ergebnisse "
                 "in Ruhe an. Danach geht es in der Ansicht „Richter am Handy“ weiter, der Knopf dafür steht dort oben.",
                 [("jetzt", f"Jetzt {_TUN[was]}…"), ("spaeter", "Erst ansehen")], vorgabe="spaeter", abbrechen=False) == "jetzt":
            rahmen = getattr(fenster, "rahmen", None)
            if rahmen is not None and rahmen.oeffnen("web") and self._sichtbar():
                self._vorgemerktes()

    def _vormerken(self, was: str, danach: Callable[[], None], text: str) -> None:
        self._vorgemerkt, self._vorgemerkt_text = danach, text
        self.vorgemerkt_btn.setText(f"Jetzt {_TUN[was]}…")
        self.aktualisieren()

    def _vorgemerktes(self) -> None:
        """Beginnt den Schritt von vorn, mit neuem Blick in die Web-Version und allen Rückfragen."""
        danach, self._vorgemerkt = self._vorgemerkt, None
        self.aktualisieren()
        if danach is not None:
            danach()

    def _verschieden(self, eintragungen, stand, gruppe: AlteGruppe | None, loeschen: bool = False) -> _Unterschiede:
        return _Unterschiede(eintragungen, stand, gruppe, None if self.ansicht._gesperrt else self.ansicht.conn, loeschen)

    def _stoppen_fragen(self, stand, eintragungen, gruppe: AlteGruppe | None) -> None:
        if not self._sichtbar():
            return
        verschieden = self._verschieden(eintragungen, stand, gruppe)
        fraglich = verschieden.zu_fragen()
        offen, pruefung = _ergebnis_hinweis(fraglich), _pruefungen(stand, self.ansicht.conn, gruppe)
        adresse = desktop_web.einstellungen_lesen().adresse
        satz = "\n\n".join(filter(None, (offen or (_BESTAETIGT if verschieden.bestaetigt else _ALLES_GEHOLT), *pruefung))) if (
            offen or verschieden.anders or any(pruefung)) else ""
        if satz:
            holen = _holen_anbieten(fraglich, gruppe, self.ansicht) if offen else _Holen()
            wahl = _wahl(self, "Web-Version stoppen", "\n\n".join(filter(None, (
                satz, verschieden.text if offen else "", verschieden.anders, holen.text, "Nach dem Stoppen kommen die Richter nicht mehr heran. Es geht nichts "
                "verloren: Nach dem nächsten Start ist alles wieder da."))), [("stoppen", "Trotzdem stoppen" if offen or any(pruefung) else "Stoppen"), *holen.knoepfe], vorgabe=holen.vorgabe, warnung=True)
            if wahl == "oeffnen":
                self._termin_wuenschen(holen.datei, "oeffnen")
                return
            if wahl == "holen":
                if _holen_von(adresse, self.ansicht, self, "gestoppt"):
                    self._nach_dem_holen("gestoppt", lambda: self._stoppen(gruppe), _wer(gruppe))
                return
            if wahl != "stoppen":
                return
        verschieden.merken(bool(satz) and bool(offen or verschieden.anders))
        projekt = gruppe.projekt if gruppe else ""

        def stoppen(v: Verwaltung):
            if not gruppe:
                return v.stoppen_und_lesen()  # während der Frage kann noch etwas dazugekommen sein
            try:
                zuletzt = v.ergebnis_stand(gruppe)
            except (ContainerFehler, ValueError, KeyError):
                zuletzt = stand
            v.alte_stoppen(gruppe)
            return zuletzt, ""

        def danach(ergebnis) -> None:
            zuletzt, herkunft = ergebnis
            _gesehen_merken(zuletzt or stand, projekt)
            if gruppe is None:
                _merken("endstand", herkunft or None)
            self._status("Die Web-Version ist gestoppt. " + ((offen_satz() if gruppe is None else "") or "Es ist nichts verloren gegangen."))
            self.steuerung.geaendert.emit()

        self.steuerung.handeln("Die Web-Version wird gestoppt…", stoppen, danach, abbrechbar=False, ort=_ort(gruppe))

    # -- Aktualisieren, Entfernen
    def _zwei_staende(self) -> bool:
        lage = self.steuerung.lage
        return bool(lage and lage.stand and lage.stand.behalten)

    def _aktualisieren(self) -> None:
        r, stand = self.steuerung.rahmen_holen(), _stand_jetzt(self.steuerung.lage) or _gesehen()
        self._status("")
        # Am Prüfungstag und am Tag danach zuerst, was dagegen spricht. Verloren geht beim Aktualisieren nichts, gesperrt wird es nicht.
        gruende = _pruefungen_vor(stand, self.ansicht.conn, None, "aktualisieren")
        offen = _ergebnis_hinweis(stand) if stand is not None else ""
        text = "\n\n".join(filter(None, (
            *gruende, offen and f"{offen}\n\nSie bleiben beim Aktualisieren erhalten. Besser vorher holen, dann stehen sie auch in deiner Termin-Datei.",
            f"Die Web-Version auf Version {r.version} aktualisieren?",
            "Das Programm lädt die neue Version (etwa 300 MB) und arbeitet mit einer Kopie der Datenbank. Erst wenn die neue läuft, "
            "wird die alte entfernt. Klappt vorher etwas nicht, bleibt alles, wie es jetzt ist. Danach läuft die Web-Version.",
            "Während des Wechsels kommen die Richter für ein bis zwei Minuten nicht heran. Bitte nicht mitten in der Prüfung.")))
        if _wahl(self, "Web-Version aktualisieren", text, [("ja", "Trotzdem aktualisieren" if gruende else "Aktualisieren")],
                 warnung=bool(gruende or offen)) == "ja":
            self.steuerung.handeln("Die Web-Version wird aktualisiert…", lambda v: v.aktualisieren(),
                                   lambda _e: self._status(f"Die Web-Version ist auf Version {r.version} aktualisiert und läuft."))

    # -- Zwei Stände: Der Nutzer entscheidet, gelöscht wird nur auf ausdrücklichen Wunsch
    def _staende(self, hinweis: str = "", loeschen: bool = False) -> None:
        stand = self.steuerung.lage.stand if self.steuerung.lage else None
        if not hinweis and stand and stand.daneben:
            hinweis = f"Du arbeitest gerade mit Stand {stand.generation.nummer}."

        def lesen(auftrag: Auftrag) -> tuple[list[StandAngabe], Gesehen]:
            angaben, gesehen = self.steuerung.verwaltung(auftrag).staende_lesen()
            _belege_auffrischen([a.ergebnisse for a in angaben])
            return angaben, gesehen

        self.steuerung.starten("Die beiden Stände werden gelesen…", lesen,
                               lambda antwort: (self._stand_loeschen_fragen if loeschen else self._staende_fragen)(*antwort, hinweis))

    def _staende_fragen(self, angaben: list[StandAngabe], gesehen: Gesehen, hinweis: str = "") -> None:
        if not self._sichtbar():
            return
        if len(angaben) < 2:
            self.steuerung.pruefen()
            return
        text = "\n\n".join(filter(None, (
            hinweis, "In beiden Ständen kann etwas eingetragen sein. Mit welchem weiterarbeiten?", *map(_stand_text, angaben),
            "Der andere wird gestoppt und bleibt vollständig liegen. Du kannst hier später auch ihn wählen.\n\nBrauchst du Ergebnisse aus "
            "beiden, hole sie nacheinander, aber jeden Stand in eine eigene Kopie der Termin-Datei: In derselben Datei ersetzen die Werte "
            "des zweiten die des ersten, wo beide verschieden sind.")))
        wahl = _wahl(self, "Zwei Stände der Web-Version", text,
                     [*((str(a.nummer), f"Mit Stand {a.nummer} weiterarbeiten") for a in angaben if not a.neuer_als_programm),
                      ("loeschen", "Einen Stand löschen…")], warnung=True)
        if wahl == "loeschen":
            self._stand_loeschen_fragen(angaben, gesehen)
        elif wahl != "abbrechen":
            def danach(neu_fragen: str) -> None:
                if neu_fragen:
                    self._neu_fragen(neu_fragen, self._staende)
                else:
                    self._gestartet()

            self.steuerung.handeln(f"Stand {wahl} wird gestartet…", _wenn_unveraendert(lambda v: v.stand_nehmen(int(wahl), gesehen)), danach)

    def _stand_loeschen_fragen(self, angaben: list[StandAngabe], gesehen: Gesehen, hinweis: str = "") -> None:
        if not self._sichtbar():
            return
        if len(angaben) < 2:
            self.steuerung.pruefen()
            return
        text = "\n\n".join(filter(None, (
            hinweis, "Welchen Stand löschen? Seine Termine, Ergebnisse und Konten sind danach endgültig weg.", *map(_stand_text, angaben),
            "Der laufende Stand lässt sich erst löschen, wenn du mit dem anderen weiterarbeitest." if any(a.laeuft for a in angaben) else "")))
        geprueft = _Geprueft([a.ergebnisse for a in angaben])
        wahl = _wahl(self, "Stand löschen", text, [(str(a.nummer), f"Stand {a.nummer} löschen") for a in angaben if not a.laeuft], warnung=True)
        gewaehlt = next((a for a in angaben if str(a.nummer) == wahl), None)
        if gewaehlt is None or not self._wirklich_loeschen(gewaehlt.eintragungen, gewaehlt.ergebnisse, None, True,
                                                           _ergebnis_hinweis(gewaehlt.ergebnisse)):
            return

        def danach(neu_fragen: str) -> None:
            if neu_fragen:
                self._neu_fragen(neu_fragen, lambda meldung: self._staende(meldung, loeschen=True))
            else:
                self._status(f"Stand {wahl} ist gelöscht.")

        self.steuerung.handeln(f"Stand {wahl} wird gelöscht…", _wenn_unveraendert(
            lambda v: v.stand_loeschen(int(wahl), gesehen), geprueft), danach,
                               abbrechbar=False)

    def _status(self, text: str) -> None:
        if self._sichtbar():
            self.ansicht.status_label.setText(text)

    def _entfernen(self, hinweis: str = "") -> None:
        self._vorgemerkt = None
        if self._zwei_staende():
            self._staende("Vor dem Entfernen bitte klären, welcher Stand gebraucht wird.")
            return

        def lesen(auftrag: Auftrag) -> tuple:
            verwaltung = self.steuerung.verwaltung(auftrag)
            try:
                gelesen = verwaltung.gestoppte_lesen(_endstand_weiter)
            except DatenbankLaeuftNoch as exc:
                raise DatenbankLaeuftNoch(f"{exc.meldung} {_ZUM_STOPPEN}") from exc
            except Abgebrochen:
                raise
            except ContainerFehler:
                gelesen = Gelesen()  # dann sagt die Rückfrage, dass es sich nicht lesen ließ
            ergebnisse, eintragungen, gesehen = gelesen.ergebnisse, gelesen.eintragungen, verwaltung.gesehen()
            if gesehen.ergebnisse is not None:  # sie läuft
                ergebnisse, eintragungen = gesehen.ergebnisse, _eintragungen_lesen(verwaltung, None, gesehen.ergebnisse)
            elif gelesen.teile != gesehen.teile:  # seit dem Vergleich lief sie noch einmal
                ergebnisse = eintragungen = None
            _belege_auffrischen([ergebnisse])
            return gesehen, ergebnisse, verwaltung.stand(), eintragungen, gelesen.laeuft_noch

        self._status("")
        self.steuerung.starten(_LESEN_TITEL, lesen, lambda antwort: self._entfernen_fragen(*antwort, hinweis))

    def _entfernen_fragen(self, gesehen: Gesehen, ergebnisse, stand: Stand, eintragungen, datenbank_laeuft: bool, hinweis: str = "") -> None:
        """`gesehen` nur, um vor dem Löschen zu vergleichen. `ergebnisse`: was in der Web-Version steht, auch wenn sie gestoppt ist.
        `datenbank_laeuft`: Nach dem Vergleichen ließ sie sich nicht wieder stoppen."""
        g = stand.generation
        if not self._sichtbar():
            return
        if g is None:
            self.steuerung.pruefen()
            return
        hat_daten = g.volume is not None
        satz = _ergebnis_hinweis(ergebnisse) if hat_daten else ""
        geprueft = _Geprueft([ergebnisse])
        laeuft = stand.zustand == "laeuft"
        adresse = desktop_web.einstellungen_lesen().adresse
        holen = _holen_anbieten(ergebnisse, None, self.ansicht, laeuft or stand.aktuell) if satz else _Holen()
        namen = ", ".join(str(c.get("Name", "")).lstrip("/") for c in g.container.values())
        bekannt = ergebnisse or _gesehen()
        pruefungen = _pruefungen_vor(bekannt, self.ansicht.conn, None, "entfernen")
        liste = "In der Web-Version stehen: " + "; ".join(t.titel for t in bekannt[1]) if hat_daten and bekannt and bekannt[1] else ""
        erklaerung = ("- „Entfernen, Daten behalten“ lässt Termine, Ergebnisse und Konten für das nächste Einrichten hier liegen.\n" if namen and hat_daten
                      else "") + ("- „Samt Daten löschen“ löscht alles endgültig." if hat_daten else "")
        technik = "Für Fachleute, die Namen in Podman: " + ", ".join(filter(None, (namen, g.volume["Name"] if hat_daten else "")))
        # Hier steht immer alles, auch schon Bestätigtes: Im selben Fenster lässt es sich endgültig löschen.
        verschieden = self._verschieden(eintragungen, ergebnisse, None, loeschen=True)
        text = "\n\n".join(filter(None, (hinweis, f"{DATENBANK_LAEUFT} {_ZUM_STOPPEN}" if datenbank_laeuft else "", *pruefungen, satz,
                                         verschieden.text if satz else "", verschieden.anders, holen.text, liste, erklaerung,
                                         "Deine Termin-Dateien bleiben. " + _PODMAN_BLEIBT, technik)))
        wahl = _wahl(self, "Web-Version entfernen", text,
                     [*holen.knoepfe, *([("container", "Entfernen, Daten behalten" if hat_daten else "Entfernen")] if namen else []),
                      *([("daten", "Samt Daten löschen")] if hat_daten else [])], warnung=True)
        if wahl == "holen":
            self._erst_holen(None, laeuft, self._entfernen, adresse)
        elif wahl == "oeffnen":
            self._termin_wuenschen(holen.datei, "oeffnen")
        elif wahl == "container" or wahl == "daten" and self._wirklich_loeschen(
                eintragungen, ergebnisse, None, laeuft, satz, stand.irgendetwas_laeuft):
            mit_daten = wahl == "daten" or not hat_daten
            if not mit_daten and (satz or verschieden.anders):
                verschieden.merken()

            def danach(neu_fragen: str) -> None:
                if neu_fragen:
                    self._neu_fragen(neu_fragen, self._entfernen)
                    return
                _bestaetigung_vergessen()
                if mit_daten:
                    self._verbindung_loesen()
                    self._status("Gelöscht: die Web-Version auf diesem Rechner mit allen Terminen, Ergebnissen und Konten darin. Deine "
                                 f"Termin-Dateien sind unverändert. {_PODMAN_BLEIBT}")
                else:
                    self._status("Die Web-Version ist entfernt. Ihre Termine, Ergebnisse und Konten sind noch da.")
                lage = self.steuerung.lage
                if self._sichtbar() and lage is not None and lage.fakten.netz_eingerichtet:
                    self._netz_sperren(nach_entfernen=True)

            self.steuerung.handeln("Die Web-Version wird entfernt…", _wenn_unveraendert(
                lambda v: v.entfernen(mit_daten, gesehen), geprueft if mit_daten else None), danach,
                                   abbrechbar=False)
        elif datenbank_laeuft:
            self.steuerung.pruefen()  # damit „Web-Version stoppen…“ gleich zu wählen ist

    def _neu_fragen(self, meldung: str, fragen: Callable[[str], None]) -> None:
        if self._sichtbar():
            fragen(meldung)
        else:
            self.steuerung.fehler = meldung
            self.steuerung.geaendert.emit()

    def _verbindung_loesen(self, adresse: str = "", projekt: str = "") -> None:
        """Nach „Samt Daten löschen“: Adresse, Passwort und die Zuordnung der Termin-Dateien gelten nicht mehr. Ohne `projekt` die eigene
        Web-Version."""
        _merken(f"gesehen/{projekt or '-'}", None)
        if not projekt:
            adresse = self.steuerung.rahmen_holen().adresse
            for name in ("vorbereitet", "adresse", "fingerabdruck", "begonnen", "endstand", "verbindung/rechner"):
                _merken(name, None)
            self.steuerung.adresse_neu = False
            _merken("geaendert", None)  # die ganze Gruppe
            if self.ansicht.conn is not None:
                with suppress(sqlite3.Error):
                    web_beleg.starter_leeren(self.ansicht.conn)
        if not adresse:
            return
        desktop_web.zuordnungen_vergessen(adresse)
        if _gespeicherte_verbindung("server").adresse == adresse:  # eine alte Web-Version war als „eigener Server“ eingetragen
            _merken("verbindung/server", None)
        if desktop_web.einstellungen_lesen().adresse == adresse:
            web_tresor.passwort_loeschen(adresse)
            desktop_web.passwort_vergessen()
            desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen())
        self.steuerung.geaendert.emit()

    # -- Alte Container
    def _alte_schalten(self, gruppe: AlteGruppe, laeuft: bool) -> None:
        self._status("")
        if laeuft:
            self._stoppen(gruppe)
        elif gruppe.version == VERSION or _wahl(
                self, "Alte Web-Version starten",
                f"Sie hat Version {gruppe.version or 'unbekannt'}, das Programm Version {VERSION}. Zum Nachsehen, was darin steht, kannst du sie "
                "starten. Holen kann aber scheitern, weil die Versionen nicht zusammenpassen. Für eine neue Prüfung nimmst du die Web-Version dieses "
                "Programms.\n\nJetzt starten?",
                [("ja", "Starten")], warnung=True) == "ja":
            self.steuerung.handeln("Die alte Web-Version wird gestartet…", lambda v: v.alte_starten(gruppe),
                                   lambda _e: self._status("Die alte Web-Version läuft."), ort="alte")

    def _alte_loeschen(self, gruppe: AlteGruppe, hinweis: str = "") -> None:
        self._vorgemerkt = None

        def lesen(auftrag: Auftrag) -> tuple:
            verwaltung = self.steuerung.verwaltung(auftrag)
            gesehen = verwaltung.gesehen(gruppe)
            _belege_auffrischen([gesehen.ergebnisse])
            return gesehen, verwaltung.alte_laeuft(gruppe), _eintragungen_lesen(verwaltung, gruppe, gesehen.ergebnisse)

        self._status("")
        self.steuerung.starten(_LESEN_TITEL, lesen, lambda antwort: self._alte_loeschen_fragen(gruppe, *antwort, hinweis), ort="alte")

    def _alte_loeschen_fragen(self, gruppe: AlteGruppe, gesehen: Gesehen, laeuft: bool, eintragungen, hinweis: str = "") -> None:
        if not self._sichtbar():
            return
        satz = _ergebnis_hinweis(gesehen.ergebnisse) if gruppe.volumes else ""
        geprueft = _Geprueft([gesehen.ergebnisse])
        namen, daten = ", ".join(name for _r, _i, name in gruppe.container), ", ".join(gruppe.volumes)
        bekannt = gesehen.ergebnisse or _gesehen(gruppe.projekt)
        enthaelt = "In dieser alten Web-Version stehen: " + "; ".join(t.titel for t in bekannt[1]) if bekannt and bekannt[1] else (
            "" if bekannt else "Welche Prüfungen darin sind, ist nicht bekannt. Zum Nachsehen vorher „Starten“ wählen." if gruppe.container else "")
        verbunden, alte_adresse = _verbunden(gruppe), desktop_web.einstellungen_lesen().adresse
        holen, pruefungen = _Holen(), _pruefungen_vor(bekannt, self.ansicht.conn, gruppe, "löschen")
        if gruppe.container:
            if satz:
                holen = _holen_anbieten(gesehen.ergebnisse, gruppe, self.ansicht)
                if not verbunden and not self.ansicht._gesperrt:
                    holen = replace(holen, text="Zum Holen " + ("" if laeuft else "erst diese alte Web-Version starten, dann ") + (
                        "„Ich habe einen eigenen Server“ wählen und dort unter „Web-Verbindung…“ "
                        + (f"die Adresse https://localhost:{gruppe.port} eintragen." if gruppe.port else "die Adresse dieser alten Web-Version eintragen.")))
            text = "\n\n".join(filter(None, (
                hinweis, *pruefungen, satz, self._verschieden(eintragungen, gesehen.ergebnisse, gruppe, loeschen=True).text if satz else "", holen.text, enthaelt, "Alles darin wird endgültig gelöscht: Termine, Ergebnisse und Konten. Deine "
                "Termin-Dateien bleiben. " + ("Willst du nichts löschen, genügt „Stoppen“." if laeuft else "Sie ist gestoppt und stört nicht, du kannst "
                                              "sie auch einfach liegen lassen.") if daten else "Das lässt sich nicht rückgängig machen.",
                f"Für Fachleute, die Namen in Podman: {namen}" + (f", {daten}" if daten else "")
                + (f"\nEingerichtet aus dem Ordner {gruppe.ordner}, der bleibt." if gruppe.ordner else ""))))
            knoepfe = [*holen.knoepfe, ("daten", "Samt Daten löschen" if daten else "Löschen")]
        else:
            text = ("\n\n".join(filter(None, (hinweis, *pruefungen, enthaelt, f"Termine, Ergebnisse und Konten in Podman: {daten}")))
                    + "\n\nDie Web-Version dazu ist schon gelöscht. Ob alle Ergebnisse geholt sind, lässt sich nicht mehr feststellen.\n\n"
                      "Das Löschen lässt sich nicht rückgängig machen.")
            knoepfe = [("daten", "Daten löschen")]
        wahl = _wahl(self, "Alte Web-Version löschen", text, knoepfe, warnung=True)
        if wahl == "holen":
            self._erst_holen(gruppe, laeuft, lambda: self._alte_loeschen(gruppe), alte_adresse)
        elif wahl == "oeffnen":
            self._termin_wuenschen(holen.datei, "oeffnen")
        elif wahl == "daten" and (not gruppe.volumes and not gruppe.id("db")  # keine Datenbank, also nichts Eingetragenes
                                  or self._wirklich_loeschen(eintragungen, gesehen.ergebnisse, gruppe, laeuft, satz)):
            def danach(neu_fragen: str) -> None:
                if neu_fragen:
                    self._neu_fragen(neu_fragen, lambda meldung: self._alte_loeschen(gruppe, meldung))
                else:
                    self._verbindung_loesen(alte_adresse if verbunden else "", gruppe.projekt)
                    self._status(f"Gelöscht: die alte Web-Version „{gruppe.projekt}“ mit allen Daten. Deine Termin-Dateien sind unverändert.")

            self.steuerung.handeln("Die alte Web-Version wird gelöscht…",
                                   _wenn_unveraendert(lambda v: v.alte_loeschen(gruppe, True, gesehen), geprueft), danach, abbrechbar=False, ort="alte")


class _Pruefungen(NamedTuple):
    """Fertige Sätze vor dem Stoppen und Beenden, "" wenn es nichts zu sagen gibt."""
    eigener: str = ""  # Im geöffneten Termin von heute oder gestern fehlen noch Ergebnisse
    heute: str = ""  # andere Termine von heute
    gestern: str = ""  # Termine von gestern, die heute vielleicht weitergehen
    unbekannt: str = ""  # Termine ohne lesbaren Prüfungstag


def _andere_termine(stand, gruppe: AlteGruppe | None, zaehlt: Callable[[TerminStand], bool] = lambda _t: True) -> tuple[str, list]:
    """Der Stand ohne die Termine der geöffneten Datei (siehe `_eigene_termine`). Die gemerkte Zuordnung gilt nur für die Web-Version, in die
    veröffentlicht wurde: In einer anderen kann ein fremder Termin genauso heißen."""
    if stand is None:
        return "", []
    adresse = _eigene_adresse() if gruppe is None else desktop_web.einstellungen_lesen().adresse if _verbunden(gruppe) else ""
    eigene = _eigene_termine(stand, adresse, zaehlt)
    return stand[0], [t for t in stand[1] if t.schema not in eigene]


def _pruefungen(stand, conn, gruppe: AlteGruppe | None = None) -> _Pruefungen:
    """Marco 25./26.12.2026: Vor dem Stoppen auch dann fragen, wenn alles geholt ist, aber heute Prüfung ist oder die von gestern weitergehen
    kann (eine zweitägige steht nur mit ihrem ersten Tag im Programm). Es zählen auch die anderen Termine in der Web-Version, selbst wenn
    im geöffneten nichts fehlt."""
    steuerung().kopf_pause = float("-inf")  # vor einer Frage immer nachsehen
    heute, eigenes, eigener = _heute(), pruefungsdatum(conn), ""
    war_gestern, offen = eigenes == _gestern(), eigenes in (heute, _gestern())
    # Eine frühere Veröffentlichung dieser Datei mit anderem Datum hat ihren eigenen Prüfungstag, dort kann noch jemand eintragen.
    ohne_eigene = _andere_termine(stand, gruppe, lambda t: lies_pruefungsdatum(t.titel[-10:]) == eigenes)
    andere = ohne_eigene if offen else stand
    if offen:
        ist, ein = ("Gestern war Prüfung", "heute weiter ein") if war_gestern else ("Heute ist Prüfung", "noch ein")
        try:
            with _kurz_warten(conn):
                fehlen = len(berechne_auswertung(conn)[1])
            if fehlen:
                eigener = (f"{ist}, und {'1 Ergebnis fehlt' if fehlen == 1 else f'{fehlen} Ergebnisse fehlen'} noch. Tragen die Richter {ein}, "
                           "bitte nicht stoppen.")
        except sqlite3.Error:
            eigener = (f"{ist}. Ob noch Ergebnisse fehlen, ließ sich nicht prüfen, die Termin-Datei ist gerade gesperrt. Tragen die Richter "
                       f"{ein}, bitte nicht stoppen.")
    von_heute, von_gestern = "; ".join(_titel_vom(andere, heute)), "; ".join(_titel_vom(andere, _gestern()))
    ohne_tag = "; ".join(_ohne_tag(ohne_eigene if eigenes else stand))
    weiter = "Geht sie heute weiter? Dann bitte nicht stoppen."
    return _Pruefungen(
        eigener,
        f"Heute ist {'auch in einem anderen Termin ' if eigenes == heute else ''}Prüfung: {von_heute}. Tragen die Richter noch ein, bitte nicht "
        "stoppen." if von_heute else "",
        "\n\n".join(filter(None, (
            f"Gestern war Prüfung. {weiter}" if war_gestern and not eigener else "",
            f"Gestern war {'auch in einem anderen Termin ' if war_gestern else ''}Prüfung: {von_gestern}. {weiter}" if von_gestern else ""))),
        f"Ohne bekannten Prüfungstag: {ohne_tag}. Tragen die Richter dort noch ein, bitte nicht stoppen." if ohne_tag else "")


def _pruefungen_vor(stand, conn, gruppe: AlteGruppe | None, tun: str) -> list[str]:
    """Wie `_pruefungen`, vor dem Löschen oder Aktualisieren; auch wenn der Termin von heute gar nicht in der Web-Version steht."""
    saetze = [satz.replace("bitte nicht stoppen", f"bitte jetzt nicht {tun}") for satz in _pruefungen(stand, conn, gruppe) if satz]
    if not saetze and heute_pruefung(pruefungsdatum(conn)):
        saetze = [f"Heute ist Prüfung. Besser erst danach {tun}."]
    return saetze


def _ort(gruppe: AlteGruppe | None) -> str:
    return "alte" if gruppe else ""


def _wer(gruppe: AlteGruppe | None) -> str:
    return "Die alte Web-Version" if gruppe else "Die Web-Version"


def _verbunden(gruppe: AlteGruppe | None) -> bool:
    """Holt „Ergebnisse der Richter holen…“ aus diesem Container? Sonst käme etwas von einem anderen Server. Nach der alten Anleitung haben
    mehrere Container denselben Port: Dann zählt nur der, der gerade läuft. Läuft keiner davon, ist es unklar, also Nein."""
    adresse = desktop_web.einstellungen_lesen().adresse
    eigene = ist_eigene_adresse(adresse)
    if gruppe is None:
        return eigene
    try:
        port = urlsplit(adresse).port or 443
    except ValueError:
        return False
    if eigene or port != gruppe.port or not _dieser_rechner(adresse):
        return False
    lage = steuerung().lage
    gleiche = [(g.projekt, laeuft) for g, laeuft in (lage.alte if lage else []) if g.port == port]
    return len(gleiche) < 2 or [projekt for projekt, laeuft in gleiche if laeuft] == [gruppe.projekt]


def _noch_verbunden(adresse: str) -> bool:
    return desktop_web.einstellungen_lesen().adresse == adresse


def _holen_von(adresse: str, ansicht, parent, wort: str) -> bool:
    """Holt nur, solange die Web-Verbindung noch die ist, für die gefragt wurde (`adresse`), und dann genau von dort. Sonst passiert
    nichts, und das steht auch da."""
    verbindung = desktop_web.einstellungen_lesen()
    if verbindung.adresse == adresse:
        s = steuerung()
        holen_beginnt()
        s.holen_zwischendurch = True
        try:
            geholt = desktop_web.ergebnisse_aus_web_holen(ansicht, verbindung)
        finally:
            s.holen_zwischendurch = False
        if geholt and not s.unvollstaendig:
            s.gerade_geholt, s.gerade_belege = (os.path.normcase(s.termin_pfad), time.monotonic()), web_beleg.belege_lesen(ansicht.conn)
        return geholt
    _meldung(parent, "Nichts geholt", "Die Web-Verbindung wurde inzwischen umgestellt und führt nicht mehr zu dieser Web-Version. Es wurde nichts "
             f"geholt und nichts {wort}.\n\nWähle in „Richter am Handy“ wieder die richtige Web-Version und versuche es dann noch einmal.", warnung=True)
    return False


class _Geprueft:
    """Was die Rückfrage vor dem Löschen über die geholten Ergebnisse gesagt hat. Während sie offen ist, kann jemand die
    Termin-Datei ersetzen oder löschen."""

    def __init__(self, staende: list):
        self.staende = [s for s in staende if s is not None]
        self.hinweise = self._lesen()

    def _lesen(self) -> list[str]:
        return [_ergebnis_hinweis(s) for s in self.staende]

    def bestaetigen(self) -> None:
        _belege_auffrischen(self.staende)
        if self._lesen() != self.hinweise:
            raise Geaendert("Die Termin-Datei mit den geholten Ergebnissen hat sich seit der Rückfrage geändert. Es wurde nichts gelöscht.")


def _wenn_unveraendert(loeschen: Callable[[Verwaltung], None], geprueft: _Geprueft | None = None) -> Callable[[Verwaltung], str]:
    """Liefert die Meldung, wenn sich seit der Rückfrage etwas geändert hat (dann wurde nichts gelöscht), sonst ""."""
    def arbeit(verwaltung: Verwaltung) -> str:
        try:
            if geprueft is not None:
                geprueft.bestaetigen()
            loeschen(verwaltung)
        except Geaendert as exc:
            return exc.meldung + " Bitte neu entscheiden."
        return ""

    return arbeit


# --- Beenden -------------------------------------------------------------------------------------

def _richter_heute(u: container_weg.Umfeld, antwortet: bool = False, stand=None) -> tuple[bool | None, str]:
    """(Können die Richter gerade eintragen? None: nicht bekannt; Warnung, was am Prüfungstag noch fehlt, sonst ""). Nach dem, was zuletzt
    gelesen wurde, für die Frage beim Schließen (UX-Nachprobe 28.12.2026). `antwortet`: Die Adresse hat sich eben gemeldet. `stand`: die
    Termine in der Web-Version."""
    s = steuerung()
    lage, koennen = s.lage, None
    fehlt = [container_weg.TERMIN] if u.pruefungstag and not u.heute_anderer and u.veroeffentlicht is False else []
    if lage is not None and u.eigener and time.monotonic() - s.gelesen <= _GILT_SEKUNDEN:
        if s.netz is not None and s.netz.netze is not None and s.netz_zeit > s.gelesen:
            lage = replace(lage, fakten=replace(lage.fakten, netze=s.netz.netze))
        u = replace(u, antwortet=True) if antwortet else u
        koennen, fehlt = container_weg.koennen_eintragen(lage, u), container_weg.fehlt_den_richtern(lage, u)
    heutige = _termine_am(_heute(), stand) if stand is not None and u.heute_anderer else []
    if heutige and not any(drin for _pfad, _titel, drin in heutige) and not _titel_vom(stand, _heute()):
        fehlt = [container_weg.TERMIN, *fehlt]
    if not fehlt or not (u.pruefungstag or u.heute_anderer) or u.alle_da:
        return koennen, ""
    welcher = f" ({'; '.join(dict.fromkeys(titel for _pfad, titel, _drin in heutige))})" if heutige else ""
    return False, f"Achtung: Heute ist Prüfung{welcher}, aber die Richter können noch nicht eintragen. Es fehlt: {', '.join(fehlt)}."


def beenden_klaeren(fenster, ansicht_holen: Callable[[], QWidget | None]) -> bool:
    """Letzte Frage beim Schließen des Programms (nicht beim Abmelden oder durch das Setup): laufender Auftrag, laufender
    Container. True = beenden. Ruft Podman nur auf, wenn der Merker sagt, dass hier etwas laufen könnte."""
    if not verfuegbar():
        return True
    s = steuerung()
    auftrag = s.auftrag
    if auftrag is not None and auftrag.titel != _PRUEFEN_TITEL:
        if _wahl(fenster, "Die Web-Version wird gerade eingerichtet oder geändert",
                 f"{s.text or auftrag.titel}\n\n"
                 + ("Beim Beenden bricht der Vorgang ab. Vorhandene Termine und Ergebnisse gehen nicht verloren, du kannst später "
                    "weitermachen." if auftrag.abbrechbar else "Warte am besten, bis es fertig ist. Beendest du trotzdem, arbeitet Windows im Hintergrund "
                    "weiter, und beim nächsten Mal prüft das Programm, wie weit es gekommen ist. Termine und Ergebnisse gehen nicht verloren."),
                 [("beenden", "Trotzdem beenden")], warnung=True, abbrechen="Weiterarbeiten") != "beenden":
            return False
        if s.auftrag is auftrag:
            auftrag.abbruch.set()
            return True
        # Während der Frage fertig geworden: normal weiter mit der Frage nach dem laufenden Container.
    if str(_merker("laeuft", "") or "").lower() not in ("true", "1"):
        return True

    def trotzdem(meldung: str) -> bool:
        """Nichts hält das Beenden auf Dauer auf, auch nicht ein Podman, das nie antwortet. Meldet sich wenigstens die Web-Version selbst, sagt
        das Programm, was das für die Richter heißt."""
        r, erwartet = s.rahmen_holen(), _fingerabdruck()
        if erwartet and desktop_web.im_hintergrund(fenster, "Die Adresse der Web-Version wird geprüft…", lambda: _antwortet(r.adresse, erwartet))[0]:
            offen = offen_satz()
            conn = getattr(fenster, "conn", None)
            koennen, achtung = _richter_heute(umfeld(conn, s.termin_pfad) if conn is not None else umfeld(pfad=None), True)
            return _wahl(fenster, "Die Web-Version läuft noch", "\n\n".join(filter(None, (
                achtung, "Die Richter können weiter eintragen, auch wenn du das Programm schließt." if koennen else
                "Sie läuft weiter, auch wenn du das Programm schließt.",
                f"{meldung} Das Hilfsprogramm Podman antwortet nicht, deshalb lässt sie sich gerade nicht stoppen.",
                offen,
                "Rat: zurück und das zuerst erledigen. Den Rechner bitte nicht neu starten." if achtung else
                "Rat: weiterlaufen lassen und den Rechner nicht neu starten, solange die Richter eintragen."))),
                [("beenden", "Beenden, Web-Version läuft weiter")], vorgabe="abbrechen" if achtung else "beenden", warnung=True, abbrechen="Weiterarbeiten") == "beenden"
        return _wahl(fenster, "Web-Version unklar", f"{meldung}\n\nTrotzdem beenden? Läuft die Web-Version noch, läuft sie weiter. Es geht nichts "
                     "verloren.", [("beenden", "Trotzdem beenden")], vorgabe="beenden", warnung=True) == "beenden"

    if s.lage is not None and s.lage.stand is None and s.lage.fakten.podman_stumm and time.monotonic() - s.gelesen < _GILT_SEKUNDEN and s.antwortet:
        return trotzdem("Podman hat schon beim letzten Prüfen nicht geantwortet.")  # nicht noch einmal eine Viertelminute warten

    abbruch, eintragungen = threading.Event(), {}

    def nachsehen():
        """[(alte Gruppe oder None für den eigenen, Stand der Ergebnisse)] der laufenden Container."""
        verwaltung = _verwaltung_kurz(abbruch, _BEENDEN_SEKUNDEN)
        if verwaltung is None:
            return []
        laufend: list[AlteGruppe | None] = [None] if verwaltung.stand().irgendetwas_laeuft else []
        laufend += [g for g in verwaltung.alte_gruppen() if verwaltung.alte_laeuft(g)]

        def ergebnisse(gruppe):
            try:
                return verwaltung.ergebnis_stand(gruppe)
            except (ContainerFehler, ValueError, KeyError):
                return None

        gelesen = [(g, ergebnisse(g)) for g in laufend]
        _belege_auffrischen([stand for _g, stand in gelesen])
        for g, stand in gelesen:
            if stand is not None and any(_offene(stand, stand[1])):
                eintragungen[g.projekt if g else ""] = _eintragungen_lesen(verwaltung, g, stand)
        return gelesen

    antwort, fehler = desktop_web.im_hintergrund(fenster, "Es wird nachgesehen, ob die Web-Version noch läuft…", nachsehen)
    if fehler is not None:
        abbruch.set()  # nach „Abbrechen“ kein Podman-Aufruf mehr
        if not isinstance(fehler, (ContainerFehler, desktop_web._Abgebrochen)):
            fehler_protokollieren(fehler)
        return trotzdem("Ob die Web-Version noch läuft, ließ sich nicht feststellen.")
    if not antwort:
        _merken("laeuft", None)
        return True
    for gruppe, stand in antwort:
        _gesehen_merken(stand, gruppe.projekt if gruppe else "")
    conn = getattr(fenster, "conn", None)
    pruefungen = [_pruefungen(stand, conn, g) for g, stand in antwort]
    laufend = "\n\n".join(dict.fromkeys(filter(None, (satz for p in pruefungen for satz in p))))
    verschieden = [_Unterschiede(eintragungen.get(g.projekt if g else ""), stand, g, conn) for g, stand in antwort]
    gefragt = [(v, hinweis) for v in verschieden if (hinweis := _ergebnis_hinweis(v.zu_fragen())) or v.anders]
    saetze = [text for v, hinweis in gefragt if hinweis for text in (hinweis, v.text)]
    anders = "\n\n".join(filter(None, (v.anders for v in verschieden)))
    bestaetigt = any(v.bestaetigt for v in verschieden)
    satz = "\n\n".join(dict.fromkeys(filter(None, saetze)))
    adresse = desktop_web.einstellungen_lesen().adresse
    # Nur die Web-Version, mit der das Programm verbunden ist, kommt fürs Holen in Frage; bei einer anderen steht nur, was offen ist.
    zum_holen = next(((g, v.zu_fragen()) for (g, _stand), v in zip(antwort, verschieden) if _verbunden(g)), None) if satz else None
    ansicht = ansicht_holen() if zum_holen is not None and conn is not None else None
    holen = _holen_anbieten(zum_holen[1], zum_holen[0], ansicht) if zum_holen is not None else _Holen()
    if holen.datei and not hasattr(fenster, "termin_oeffnen"):  # aus dem Startfenster: Dort steht die Liste gleich dahinter
        holen = _Holen(text=holen.text)
    eigenes = pruefungsdatum(conn)
    u = umfeld(conn, s.termin_pfad) if conn is not None else umfeld(pfad=None)
    eigener_stand = next(((stand,) for g, stand in antwort if g is None), None)  # nur für die eigene Web-Version gilt, was `umfeld` sagt
    # Nichts darf daneben stehen, das dem widerspricht: Nicht Geholtes, auch schon Bestätigtes, und Werte, die im Web anders lauten (Prüfung 15).
    fertig, alle_da = "", u.alle_da and eigenes == _heute() and not (
        u.offen or u.offen_andere or u.fehlen or u.anders or satz or anders or bestaetigt)
    if not laufend and heute_pruefung(eigenes):
        fehlen = "; ".join(dict.fromkeys(titel for _pf, titel, drin in _termine_am(_heute(), eigener_stand[0] if eigener_stand else None) if not drin))
        fertig = (f"Heute ist Prüfung{f': {fehlen}' if fehlen else ''}. In der Web-Version steht sie noch nicht.\n\nRat: weiterlaufen lassen und den "
                  "Termin veröffentlichen." if eigenes != _heute() else
                  f"Heute ist Prüfung. {container_weg.ALLE_DA}" if alle_da else
                  "Heute ist Prüfung. Im geöffneten Termin fehlt kein Ergebnis, und es ist alles "
                  f"{'andere ' if bestaetigt else ''}geholt.\n\nRat: erst stoppen, wenn die Richter fertig sind.")
    rat, weiter = container_weg.beim_beenden(
        sicher=any(p.eigener or p.heute for p in pruefungen), moeglich=bool(laufend), unbekannt=conn is not None and eigenes is None, fertig=fertig,
        offen=bool(satz), holen=bool(holen.knoepfe), bestaetigt=bestaetigt, alle_da=alle_da)
    koennen, achtung = _richter_heute(u, True, eigener_stand[0]) if eigener_stand else (None, "")
    if achtung:
        rat = "Rat: zurück und das zuerst erledigen."
    veraltet = container_weg.fehlt_auf_den_handys(u) if eigener_stand and eigener_stand[0] is not None else ""
    wahl = _wahl(
        fenster, "Die Web-Version läuft noch",
        (f"{achtung}\n\n" if achtung else "")
        + "Die Web-Version für die Richter weiterlaufen lassen oder stoppen? Es geht in beiden Fällen nichts verloren.\n\n" + "\n\n".join(filter(None, (
            laufend, veraltet, satz or (_BESTAETIGT if bestaetigt else _ALLES_GEHOLT if (laufend or anders) and all(
                stand is not None for _g, stand in antwort) else ""), anders, holen.text, rat,
            ("Läuft sie weiter, können die Richter auch ohne dieses Programm eintragen, solange der Rechner an ist." if koennen else
             "Sie läuft auch ohne dieses Programm weiter, solange der Rechner an ist.")
            + " Nach einem Neustart des Rechners startest du sie hier wieder von Hand."))),
        [*holen.knoepfe, ("stoppen", "Stoppen"), ("laufen", "Weiterlaufen lassen")],
        vorgabe="abbrechen" if achtung else "laufen" if weiter else "stoppen", warnung=bool(satz or achtung), abbrechen="Zurück")
    if wahl == "oeffnen":
        QTimer.singleShot(0, fenster, lambda: fenster.termin_oeffnen(holen.datei, "oeffnen"))
        return False
    if wahl == "holen":
        if _holen_von(adresse, ansicht, fenster, "gestoppt"):
            _meldung(fenster, "Noch nicht beendet", "Das Holen ist fertig. Das Programm ist noch offen, und die Web-Version läuft noch.\n\n"
                     "Schließe das Programm noch einmal, wenn du fertig bist. Dann fragt es wieder.")
        return False
    if wahl == "stoppen":
        for v in verschieden:
            v.merken(any(v is g for g, _hinweis in gefragt))

        def stoppen():
            ende = None
            verwaltung = s.verwaltung(Auftrag("", False), hoechstens=180)
            for gruppe, _stand in antwort:
                if gruppe is None:
                    ende = verwaltung.stoppen_und_lesen()
                else:
                    verwaltung.alte_stoppen(gruppe)
            return ende

        ende, fehler = desktop_web.im_hintergrund(fenster, "Die Web-Version wird gestoppt…", stoppen, abbrechbar=False)
        if fehler is not None:
            return trotzdem("Die Web-Version ließ sich nicht stoppen. " + getattr(fehler, "meldung", f"Programmfehler ({type(fehler).__name__})."))
        _merken("laeuft", None)
        if ende is not None:
            _gesehen_merken(ende[0])
            _merken("endstand", ende[1] or None)
    return wahl in ("laufen", "stoppen")
