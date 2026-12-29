"""
Vergleichsbasis für den Austausch mit dem Web: was das Programm zuletzt im Web gesehen hat.

Damit bleibt beim Holen, was nur am PC geändert wurde; haben beide geändert, gilt das Web (Marco 25.12.2026). Nur wer den Stand
kennt, von dem beide Seiten ausgegangen sind, weiß, ob sich im Web, in der Termin-Datei oder auf beiden Seiten etwas geändert hat. Die Basis steht in der
Termin-Datei selbst: Wer eine ältere Sicherung einspielt, bekommt auch die ältere Basis und holt alles Fehlende noch einmal.

Eigene Tabellen (_BASIS_TABELLEN), erst bei Bedarf angelegt und ohne Fremdschlüssel: Ältere Programmversionen lehnen Dateien mit
unbekannten Fremdschlüsseln ab (pruefe_fremdschluessel), unbekannte Tabellen übergehen sie. Der Inhalt wird beim Lesen wie
eine Angabe von außen behandelt: Was nicht passt, zählt als „keine Basis“. Siehe Architektur.md.
"""

from __future__ import annotations
import datetime
import hashlib
import json
import secrets
import sqlite3
from collections import Counter
from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field, replace

from db_ergebnisse import skizzen_spalten
from db_verbindung import DISZIPLIN_SPALTEN, NOTIZ_SPALTEN, POSITION_SPALTEN
from shs_core import abbruch_code, dq_code

#: Was beim Holen je für sich entschieden wird -> Spalten der Tabelle ergebnisse.
WERT_GRUPPEN: dict[str, tuple[str, ...]] = {
    **{f"punkte:{d}": tuple(spalten) for d, spalten in DISZIPLIN_SPALTEN.items()},
    "dq": ("disqualifiziert", "dq_grund"),
    "abbruch": ("abbruch", "abbruch_grund", "abbruch_grund_neu"),
    **{f"notiz:{d}": (spalte,) for d, spalte in NOTIZ_SPALTEN.items()},
    **{f"skizze:{d}": tuple(skizzen_spalten(d)) for d in POSITION_SPALTEN},
}

_BASIS_SPALTEN = ("termin", "web_id", "teilnehmer_id", "paar", "werte")
_UPLOAD_SPALTEN = ("id", "kennung", "stand")
_BASIS_TABELLEN = {
    "web_basis": (_BASIS_SPALTEN, "termin TEXT NOT NULL, web_id INTEGER NOT NULL, teilnehmer_id INTEGER NOT NULL, paar TEXT, "
                                  "werte TEXT NOT NULL, PRIMARY KEY (termin, web_id)"),
    "web_upload": (_UPLOAD_SPALTEN, "id INTEGER PRIMARY KEY, kennung TEXT NOT NULL, stand TEXT NOT NULL"),
    # Aus dieser Datei veröffentlicht. Die Basis allein sagt das nicht: Es gibt sie auch für einen Termin, aus dem nur geholt wurde.
    # `server` und `name`: wo und wie er dort zuletzt in der Terminliste stand; leer, wenn nicht (mehr) darauf geachtet wird.
    "web_eigen": (("termin", "server", "name"), "termin TEXT PRIMARY KEY, server TEXT, name TEXT"),
    # Was beim Holen geschah und noch niemand gelesen hat, siehe bericht_merken.
    "web_bericht": (("id", "teilnehmer_id", "zeilen"), "id INTEGER PRIMARY KEY, teilnehmer_id INTEGER NOT NULL, zeilen TEXT NOT NULL"),
    # Der Bericht, der zuletzt zu sehen war, siehe berichte_vergessen. Teilnehmer 0: was zu keinem Teilnehmer der Datei gehört.
    "web_bericht_letzter": (("id", "teilnehmer_id", "zeilen"),
                            "id INTEGER PRIMARY KEY, teilnehmer_id INTEGER NOT NULL, zeilen TEXT NOT NULL"),
}


def termin_kennung(termin) -> str:
    """Steht für genau diesen veröffentlichten Termin. Der Schema-Name allein genügt nicht: Nach einem Neuanfang des Servers
    beginnt die Zählung von vorn."""
    zeit = termin.erstellt_am
    if isinstance(zeit, datetime.datetime) and zeit.tzinfo is not None:
        zeit = zeit.astimezone(datetime.timezone.utc)  # unabhängig von der Zeitzone der Verbindung
    return hashlib.sha256(f"{termin.schema_name}|{zeit}".encode()).hexdigest()


def werte_je_gruppe(ergebnis: Mapping | None) -> dict[str, tuple]:
    """Die Werte eines Ergebnisses je Gruppe, vergleichbar gemacht (0 und leer beim Status, Leerzeichen um eine Notiz). Eine
    Gruppe fehlt, wenn eine ihrer Spalten fehlt (ältere Gegenseite)."""
    ergebnis = ergebnis or {}
    werte = {}
    for gruppe, spalten in WERT_GRUPPEN.items():
        if any(s not in ergebnis for s in spalten):
            continue
        roh = tuple(ergebnis[s] for s in spalten)
        if gruppe == "dq":
            roh = (bool(roh[0]), dq_code(ergebnis))
        elif gruppe == "abbruch":
            roh = (bool(roh[0]), abbruch_code(ergebnis))
        elif gruppe.startswith("notiz:"):
            roh = ((roh[0].strip() or None) if isinstance(roh[0], str) else roh[0],)
        werte[gruppe] = roh
    return werte


def ist_leer(wert: tuple) -> bool:
    """Nichts eingetragen; 0 Punkte sind ein Eintrag."""
    return all(w is None or w is False for w in wert)


def zusammengefuehrt(gruppe: str, datei: tuple, web: tuple) -> tuple:
    """Der Wert aus dem Web, ergänzt um die Teilangaben, die nur in der Datei stehen: der Grund einer Disqualifikation oder eines
    Abbruchs, die Kammer zum selben Behältnis. Nur ohne Basis: Ob jemand sie im Web entfernt hat, weiß dann niemand (Marco
    26.12.2026)."""
    if ist_leer(web):
        return datei
    if ist_leer(datei) or gruppe.startswith("punkte:"):  # Suche und Anzeige gehören zusammen
        return web
    if gruppe.startswith("skizze:") and None not in (datei[0], web[0]) and datei[0] != web[0]:
        return web  # die Kammer gehört zu einem anderen Behältnis
    return tuple(d if w is None else w for d, w in zip(datei, web))


# --- Entscheidung je Wert ------------------------------------------------------------------------

@dataclass(frozen=True)
class WebWert:
    """Ein Wert, wie er gerade in einem Web-Termin steht, und wie ihn das Programm dort zuletzt gesehen hat (None: noch nie)."""

    web: tuple
    basis: tuple | None = None
    termin: str = ""
    behalten: tuple | None = None  # siehe Basiszeile


@dataclass(frozen=True)
class Entscheidung:
    """`art`: „gleich“ (nichts zu tun), „web“ (Web gilt), „beide“ (auf beiden Seiten geändert, Web gilt), „bleibt“ (nur in der
    Datei geändert), „behalten“ (Punkte im Web gelöscht, hier geändert oder nach Rückfrage behalten; `neu`: seit dem letzten Holen gelöscht), „leer“ (ohne Basis: im Web leer, der Wert der Datei bleibt; Marco 26.12.2026), „geloescht“ (Punkte im Web gelöscht, hier
    unverändert: nachfragen) oder „widerspruch“ (zwei Web-Termine sagen Verschiedenes: nichts übernehmen)."""

    art: str
    wert: tuple | None = None  # bei „web“ und „beide“: was übernommen wird
    im_web: tuple[WebWert, ...] = ()  # die Web-Werte, um die es geht
    neu: bool = False

    @property
    def uebernehmen(self) -> bool:
        return self.art in ("web", "beide")


def entscheide(gruppe: str, datei: tuple, web: Iterable[WebWert]) -> Entscheidung:
    """Was mit einem Wert beim Holen geschieht. `web`: derselbe Start in allen bekannten Web-Terminen, meist nur einem. Die
    Reihenfolge ist ohne Bedeutung."""
    web = tuple(web)
    punkte = gruppe.startswith("punkte:")
    # Neu ist, was vom zuletzt Gesehenen abweicht. Ohne Basis zählt es als neu; ein leerer Wert sagt dann aber nichts, wenn
    # ein anderer Termin etwas weiß.
    neu = [w for w in web if (w.web != w.basis if w.basis is not None else len(web) == 1 or not ist_leer(w.web))]
    geaendert = neu
    if punkte and any(not ist_leer(w.web) for w in neu):
        neu = [w for w in neu if not ist_leer(w.web)]  # im einen Termin gelöscht, im anderen eingetragen
    anders = tuple(w for w in web if w.web != datei)  # im Bericht steht jeder abweichende Web-Wert, auch ein schon gesehener
    alle = tuple(w for w in web if w in geaendert or w.basis is None or not ist_leer(w.web))
    if not neu:
        if len(anders) < len(web):
            return Entscheidung("gleich")
        if punkte and any(w.behalten == datei for w in web) and all(ist_leer(w.web) for w in web):
            return Entscheidung("behalten", im_web=anders)
        return Entscheidung("leer" if all(w.basis is None for w in web) else "bleibt", im_web=anders)
    if len({w.web for w in neu}) > 1:
        return Entscheidung("widerspruch", im_web=alle)
    wert = neu[0].web
    if wert == datei:
        return Entscheidung("gleich")
    grundlagen = [w.basis for w in neu if w.basis is not None]
    if ist_leer(wert) and not grundlagen:  # nie gesehen: Ob es im Web entfernt wurde oder dort nie stand, weiß niemand
        return Entscheidung("leer", im_web=anders)
    if punkte and ist_leer(wert):
        return Entscheidung("geloescht" if datei in grundlagen else "behalten", im_web=anders, neu=True)
    if datei not in grundlagen and not ist_leer(datei):
        if len(anders) < len(web):  # der Wert der Datei kam aus dem anderen Termin: wie beim gleichzeitigen Holen
            return Entscheidung("widerspruch", im_web=alle)
    # Ein Wert, der nur stehen blieb, als ein Richter ihn löschte, ist keine Änderung am PC.
    hier_geaendert = grundlagen and datei not in grundlagen and not any(w.behalten == datei for w in neu)
    return Entscheidung("beide" if hier_geaendert else "web", wert, tuple(neu))


# --- Ablage in der Termin-Datei ------------------------------------------------------------------

@dataclass(frozen=True)
class Basiszeile:
    """Zuletzt gesehener Stand eines Teilnehmers im Web. `paar`: (Angaben im Web, Angaben in der Datei), für die feststeht,
    dass es derselbe Start ist. `behalten`: Punkte der Datei, die stehen blieben, obwohl ein Richter sie im Web gelöscht hat; ohne
    diesen Vermerk sähe es später so aus, als wären sie am PC eingetragen worden. `geholt`: (Wert, der aus diesem Web-Termin wirklich in die
    Datei kam; Werte der Datei, die er dabei ersetzt hat). Dass die Werte gleich sind, beweist das nicht: Beim Veröffentlichen kommt ja der
    Wert der Datei ins Web."""

    teilnehmer_id: int
    werte: dict[str, tuple]
    paar: tuple | None = None
    behalten: dict[str, tuple] = field(default_factory=dict)
    geholt: dict[str, tuple] = field(default_factory=dict)


@dataclass(frozen=True)
class Vormerkung:
    """Ein begonnenes Veröffentlichen, dessen Ausgang noch nicht feststeht."""

    id: int
    kennung: str  # zufällig; der Server legt sie zu dem Termin ab, der daraus entsteht. Nur daran wird er wiedererkannt
    stand: tuple[tuple[int, tuple, dict[str, tuple]], ...]  # (Teilnehmer-ID, Angaben, Werte) wie hochgeladen


def _tabelle_brauchbar(conn, tabelle: str) -> bool:
    spalten = {z[1] for z in conn.execute(f'PRAGMA table_info("{tabelle}")').fetchall()}
    return spalten == set(_BASIS_TABELLEN[tabelle][0])


def _web_tabellen_anlegen(conn) -> None:
    for tabelle, (_spalten, aufbau) in _BASIS_TABELLEN.items():
        if not _tabelle_brauchbar(conn, tabelle):
            conn.execute(f"DROP TABLE IF EXISTS {tabelle}")
            conn.execute(f"CREATE TABLE {tabelle} ({aufbau})")


def _tupel(wert):
    return tuple(_tupel(w) for w in wert) if isinstance(wert, list) else wert


def _werte_aus_json(daten) -> dict[str, tuple]:
    return {g: _tupel(w) for g, w in daten.items() if g in WERT_GRUPPEN and isinstance(w, list)}


def _zeilen(conn, tabelle: str) -> list:
    if not isinstance(conn, sqlite3.Connection):
        return []
    try:
        if not _tabelle_brauchbar(conn, tabelle):
            return []
        spalten = _BASIS_TABELLEN[tabelle][0]
        # Die Datenbank sortiert.
        return conn.execute(f"SELECT {', '.join(spalten)} FROM {tabelle}{' ORDER BY id' if 'id' in spalten else ''}").fetchall()
    except sqlite3.Error:
        return []


def _gefuellt(conn, tabelle: str, bedingung: str = "1") -> bool:
    """Steht etwas in der Tabelle? Ohne es zu lesen."""
    if not isinstance(conn, sqlite3.Connection):
        return False
    try:
        return _tabelle_brauchbar(conn, tabelle) and conn.execute(
            f"SELECT 1 FROM {tabelle} WHERE {bedingung} LIMIT 1").fetchone() is not None
    except sqlite3.Error:
        return False


#: Steht bei den Werten einer Zeile, nicht in einer eigenen Spalte: Ältere Programme übergehen es dort.
_BEHALTEN = "behalten"
_GEHOLT = "geholt"
#: So viele ersetzte Werte nennt `Basiszeile.geholt` je Wert, die jüngsten.
_ERSETZT_HOECHSTENS = 10


def basis_lesen(conn) -> dict[str, dict[int, Basiszeile]]:
    """Kennung des Web-Termins -> Teilnehmer-ID im Web -> Basiszeile; ohne Teilnehmer, die es in der Datei nicht mehr gibt."""
    zeilen = _zeilen(conn, "web_basis")
    da = {z[0] for z in conn.execute("SELECT id FROM teilnehmer").fetchall()} if zeilen else set()
    basis: dict[str, dict[int, Basiszeile]] = {}
    for termin, web_id, teilnehmer_id, paar, werte in zeilen:
        if teilnehmer_id not in da:
            continue
        try:
            daten = json.loads(werte)
            zeile = Basiszeile(teilnehmer_id, _werte_aus_json(daten), _tupel(json.loads(paar)) if paar else None,
                               _werte_aus_json(daten.get(_BEHALTEN) or {}),
                               {g: w for g, w in _werte_aus_json(daten.get(_GEHOLT) or {}).items() if len(w) == 2 and isinstance(w[1], tuple)})
        except (AttributeError, TypeError, ValueError, RecursionError):
            continue
        basis.setdefault(termin, {})[web_id] = zeile
    return basis


def basis_schreiben(conn, termin: str, zeilen: Mapping[int, Basiszeile]) -> None:
    """Ohne Commit: Die Basis gehört in dieselbe Transaktion wie die übernommenen Werte."""
    _web_tabellen_anlegen(conn)
    for web_id, z in zeilen.items():
        werte = {**z.werte, **({_BEHALTEN: z.behalten} if z.behalten else {}), **({_GEHOLT: z.geholt} if z.geholt else {})}
        conn.execute("DELETE FROM web_basis WHERE termin = ? AND web_id = ?", (termin, web_id))
        conn.execute("INSERT INTO web_basis (termin, web_id, teilnehmer_id, paar, werte) VALUES (?, ?, ?, ?, ?)",
                     (termin, web_id, z.teilnehmer_id, json.dumps(z.paar) if z.paar else None, json.dumps(werte)))


def basis_vergessen(conn, termin: str) -> None:
    """Der Web-Termin ist gelöscht."""
    for tabelle in ("web_basis", "web_eigen"):
        if _gefuellt(conn, tabelle):
            conn.execute(f"DELETE FROM {tabelle} WHERE termin = ?", (termin,))
    conn.commit()


def bericht_merken(conn, teilnehmer_id: int, zeilen: Mapping[str, list[str]]) -> None:
    """Ohne Commit: Was das Holen an diesem Teilnehmer ändert, gehört in dieselbe Transaktion wie die Werte. Endet das Programm,
    bevor der Bericht zu sehen war, stünde der ersetzte Wert sonst nirgends mehr. `zeilen`: Feld des ImportBerichts -> Texte."""
    _web_tabellen_anlegen(conn)
    conn.execute("INSERT INTO web_bericht (teilnehmer_id, zeilen) VALUES (?, ?)", (teilnehmer_id, json.dumps(zeilen)))


def _berichte(conn, tabelle: str) -> list[tuple[int, dict[str, list[str]]]]:
    """(Teilnehmer-ID, Zeilen je Feld), das älteste zuerst; ohne Teilnehmer, die es in der Datei nicht mehr gibt."""
    zeilen = _zeilen(conn, tabelle)
    da = {0} | {z[0] for z in conn.execute("SELECT id FROM teilnehmer").fetchall()} if zeilen else set()
    berichte = []
    for _nummer, teilnehmer_id, inhalt in zeilen:
        with suppress(AttributeError, TypeError, ValueError, RecursionError):
            if teilnehmer_id in da:
                berichte.append((teilnehmer_id, {feld: [str(t) for t in texte] for feld, texte in json.loads(inhalt).items()
                                                 if isinstance(texte, list)}))
    return berichte


def gemerkte_berichte(conn) -> list[tuple[int, dict[str, list[str]]]]:
    """Alles aus bericht_merken, was noch niemand gesehen hat."""
    return _berichte(conn, "web_bericht")


def letzter_bericht_zeilen(conn) -> list[tuple[int, dict[str, list[str]]]]:
    """Der Bericht, der zuletzt zu sehen war; leer, wenn es keinen gibt."""
    return _berichte(conn, "web_bericht_letzter")


def letzter_bericht_da(conn) -> bool:
    """Gibt es Zeilen für letzter_bericht_zeilen()? Schneller, denn der Inhalt wird nicht gelesen."""
    return _gefuellt(conn, "web_bericht_letzter", "teilnehmer_id = 0 OR teilnehmer_id IN (SELECT id FROM teilnehmer)")


def berichte_vergessen(conn, letzter: Iterable[tuple[int, Mapping[str, list[str]]]] | None = None) -> None:
    """Der Bericht war zu sehen. `letzter`: sein Inhalt, zum Wiederansehen (letzter_bericht_zeilen); er ersetzt den davor."""
    if letzter is not None:
        _web_tabellen_anlegen(conn)
        conn.execute("DELETE FROM web_bericht_letzter")
        for teilnehmer_id, zeilen in letzter:
            conn.execute("INSERT INTO web_bericht_letzter (teilnehmer_id, zeilen) VALUES (?, ?)", (teilnehmer_id, json.dumps(zeilen)))
    offen = _gefuellt(conn, "web_bericht")
    if offen:
        conn.execute("DELETE FROM web_bericht")
    if offen or letzter is not None:
        conn.commit()


def eigene_beachten(conn, server: str, da: Mapping[str, str]) -> dict[str, str]:
    """`da`: Kennung -> Name aller Termine, die gerade auf diesem Server stehen. Merkt sich die aus dieser Datei veröffentlichten
    und liefert, welche davon seit dem letzten Mal verschwunden sind (Kennung -> Name)."""
    weg = {}
    for termin, bisher, name in _zeilen(conn, "web_eigen"):
        if termin in da:
            if (bisher, name) != (server, da[termin]):
                conn.execute("UPDATE web_eigen SET server = ?, name = ? WHERE termin = ?", (server, da[termin], termin))
        elif bisher == server:
            weg[termin] = str(name)[:200]
    conn.commit()
    return weg


def eigene_nicht_beachten(conn, termine: Iterable[str]) -> None:
    """Über das Verschwinden dieser Termine ist alles gesagt."""
    for termin in termine:
        conn.execute("UPDATE web_eigen SET server = NULL, name = NULL WHERE termin = ?", (termin,))
    conn.commit()


def eigen_merken(conn, termin: str) -> None:
    """Ohne Commit: Dieser Web-Termin wurde aus dieser Datei veröffentlicht."""
    _web_tabellen_anlegen(conn)
    conn.execute("DELETE FROM web_eigen WHERE termin = ?", (termin,))
    conn.execute("INSERT INTO web_eigen (termin) VALUES (?)", (termin,))


def eigene_termine(conn) -> set[str]:
    """Kennungen der Web-Termine, die nachweislich aus dieser Datei veröffentlicht wurden und zu denen es eine Basis gibt. Nur
    sie darf das Programm beim Ersetzen von mehreren löschen, wenn außerdem dieser Rechner sie hochgeladen hat
    (desktop_web.eigene_uploads): In einer Kopie der Datei steht das hier auch."""
    return {z[0] for z in _zeilen(conn, "web_eigen")} & set(basis_lesen(conn))


def veroeffentlichte_termine(conn) -> set[str]:
    """Wie eigene_termine, aber auch ohne Basis: Sie fehlt, wenn alle Teilnehmer von damals gelöscht sind."""
    return {z[0] for z in _zeilen(conn, "web_eigen")}


def upload_vormerken(conn, stand) -> Vormerkung:
    """Vor dem Hochladen: Bricht das Programm danach ab, erkennt es den Termin beim nächsten Mal wieder und weiß, was es
    hochgeladen hatte."""
    _web_tabellen_anlegen(conn)
    nummer = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM web_upload").fetchone()[0]
    conn.execute("INSERT INTO web_upload (id, kennung, stand) VALUES (?, ?, ?)",
                 (nummer, secrets.token_hex(32), json.dumps(stand)))
    conn.execute("DELETE FROM web_upload WHERE id <= ?", (nummer - 5,))  # nie bestätigte bleiben nicht ewig liegen
    conn.commit()
    return next(u for u in uploads_lesen(conn) if u.id == nummer)


def uploads_lesen(conn) -> list[Vormerkung]:
    """Die jüngste zuerst."""
    uploads = []
    for nummer, kennung, stand in reversed(_zeilen(conn, "web_upload")):
        try:
            upload = Vormerkung(nummer, kennung, tuple(
                (tid, _tupel(angaben), _werte_aus_json(werte)) for tid, angaben, werte in json.loads(stand)))
            hash(tuple((tid, angaben) for tid, angaben, _werte in upload.stand))  # wird zum Vergleichen gebraucht
            uploads.append(upload)
        except (AttributeError, TypeError, ValueError, RecursionError):
            continue
    return uploads


def upload_vergessen(conn, nummer: int) -> None:
    if _gefuellt(conn, "web_upload"):
        conn.execute("DELETE FROM web_upload WHERE id = ?", (nummer,))
        conn.commit()


def web_id(ergebnis: Mapping | None) -> int | None:
    """ID des Teilnehmers im Web-Termin; sie steht in jeder Ergebniszeile."""
    nummer = (ergebnis or {}).get("teilnehmer_id")
    return nummer if type(nummer) is int else None


def basis_aus_stand(stand, im_web: Iterable[tuple[tuple, Mapping | None]]) -> dict[int, Basiszeile]:
    """Verbindet den hochgeladenen Stand mit den Teilnehmern, die im daraus entstandenen Web-Termin stehen (Angaben, Ergebnis):
    ID im Web -> Basiszeile mit den HOCHGELADENEN Werten. Was dort inzwischen eingetragen wurde, zählt damit als geändert. Nicht
    unterscheidbare Teilnehmer fehlen, ebenso inzwischen aus der Datei gelöschte."""
    im_web = list(im_web)
    hier, dort = Counter(angaben for _tid, angaben, _werte in stand), Counter(angaben for angaben, _e in im_web)
    nach_angaben = {angaben: (tid, werte) for tid, angaben, werte in stand if hier[angaben] == dort[angaben] == 1}
    zeilen = {}
    for angaben, ergebnis in im_web:
        if angaben in nach_angaben and (nummer := web_id(ergebnis)) is not None:
            tid, werte = nach_angaben[angaben]
            zeilen[nummer] = Basiszeile(tid, werte, (angaben, angaben))
    return zeilen


def basis_unberuehrt(zeilen: Mapping[int, Basiszeile] | None, ergebnisse: Iterable[Mapping | None]) -> bool:
    """Steht im Web-Termin noch genau das, was die Basis sagt? Im Zweifel False."""
    ergebnisse = list(ergebnisse)
    try:
        return bool(zeilen) and bool(ergebnisse) and all(
            (nummer := web_id(e)) in zeilen and werte_je_gruppe(e) == zeilen[nummer].werte for e in ergebnisse)
    except (AttributeError, TypeError):  # ungeprüfte Angaben aus dem Netz
        return False


def neues_im_web(zeilen: Mapping[int, Basiszeile] | None, ergebnisse: Iterable[Mapping | None]) -> bool:
    """Steht im Web-Termin etwas, das seit dem letzten Abgleich dazukam, geändert oder gelöscht wurde? Ohne Basis zählt jede
    Eintragung. Im Zweifel True."""
    try:
        for e in ergebnisse:
            zeile = (zeilen or {}).get(web_id(e))
            bekannt = zeile.werte if zeile else {}
            if any(wert != bekannt[gruppe] if gruppe in bekannt else not ist_leer(wert) for gruppe, wert in werte_je_gruppe(e).items()):
                return True
        return False
    except (AttributeError, TypeError):  # ungeprüfte Angaben aus dem Netz
        return True


def basis_vorgerueckt(alt: Basiszeile | None, teilnehmer_id: int, gesehen: Mapping[str, tuple], paar: tuple | None,
                      behalten: Mapping[str, tuple] | None = None, geholt: Mapping[str, tuple] | None = None) -> Basiszeile:
    """Die Basis nach dem Holen: `gesehen` enthält nur, was entschieden ist. Alles andere behält den alten Stand und gilt beim
    nächsten Mal weiter als geändert. `paar` None: Das alte bleibt. `behalten` kommt zu Basiszeile.behalten dazu; steht
    im Web wieder etwas, ist der Vermerk erledigt. `geholt`: Gruppe -> (Wert, der jetzt von hier in die Datei kommt; ersetzter Wert)."""
    ersetzt = alt.geholt if alt is not None else {}
    neu = {g: (wert, (*(w for w in ersetzt.get(g, (None, ()))[1] if w not in (wert, vorher)), vorher)[-_ERSETZT_HOECHSTENS:])
           for g, (wert, vorher) in (geholt or {}).items()}
    leer = {g: w for g, w in (behalten or {}).items() if ist_leer(gesehen.get(g, ()))}
    if alt is None:
        return Basiszeile(teilnehmer_id, dict(gesehen), paar, leer, neu)
    bisher = {g: w for g, w in alt.behalten.items() if ist_leer(gesehen.get(g, ()))}
    return replace(alt, werte={**alt.werte, **gesehen}, paar=paar or alt.paar, behalten={**bisher, **leer},
                   geholt={**alt.geholt, **neu})
