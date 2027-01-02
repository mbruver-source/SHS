"""
Container der Web-Version auf diesem Rechner (nur Windows, seit 25.12.2026), ohne Qt: einrichten, starten, stoppen,
aktualisieren, entfernen; dazu alte, von Hand mit Compose eingerichtete SHS-Container.

Aufbau und Härtung wie in compose.yaml, aber ohne podman-compose. Regeln:

- Der Zustand kommt immer aus `podman inspect`, nie aus einem gemerkten Schritt. Ein abgebrochenes Einrichten geht deshalb mit
  demselben Aufruf (`starten`) weiter; Vorhandenes wird nie überschrieben.
- Angefasst wird nur, was unser Label UND unseren Namen trägt (geprüft unmittelbar vorher, danach über die ID). Nie `prune`,
  nie die Podman-Maschine beenden oder ändern. Images bleiben liegen, nur das vorige Web-Image wird nach einem Update entfernt.
- Generationen (g1, g2, …): Aktualisieren baut eine neue neben der alten auf. Erst wenn sie läuft, wird die alte entfernt. Den neuen
  Proxy (den Eingang) gibt es erst, wenn Kopie und Version geprüft sind. Zurückgenommen wird nur, nachdem Podman ihn ohne Zwang
  entfernt hat; auch ein verspätet ausgeführter Start kann ihn dann nicht mehr öffnen.
- Von selbst wird ein Datenträger nur gelöscht, wenn BELEGT ist, dass darin nichts Eigenes steht. Die Belege sind eigene Secrets, weil
  jemand gestoppte Container von Hand aufräumen kann; eine Zufallszahl bindet sie an genau diesen Datenträger:
  „ungeoeffnet“ gibt es vor dem Datenträger und nur, bis der Eingang zum ersten Mal aufgeht. Es gilt die höchste Generation ohne ihn.
  „herkunft“ sagt, aus welcher Generation die Kopie stammt und wann deren Datenbank zuletzt gestartet wurde. Nur wenn das noch genau
  passt, enthält der neue Stand alles aus dem alten.
- Fehlt der Beleg, kann in beiden Ständen etwas eingetragen sein (`Stand.konflikt`): Dann wird nichts gelöscht und keiner von selbst
  gewählt, der Nutzer entscheidet (`staende_lesen`, `stand_nehmen`, `stand_loeschen`). Seine Wahl steht im Secret „wahl“; der andere
  Stand bleibt liegen (`Stand.daneben`). Ändert sich etwas an ihm, wird neu gefragt.
- Vor dem Löschen wird unter der Sperre neu gelesen, ob noch das da ist, was die Rückfrage gezeigt hat (`Gesehen`).
- Das Web-Image hat immer genau die Version des Programms (Marco 25.12.2026). Geprüft wird die Version im Image vor dem
  Anlegen, das Label vor jedem Start und die Auskunft des laufenden Dienstes, bevor er erreichbar ist. Passt sie nicht, gibt es
  nur „Aktualisieren“, nie einen stillen Start und nie ein Ausweichen.
- Ändern darf immer nur ein Programmfenster (Sperrdatei). Zwei gleichzeitig hielten sonst den Stand des anderen für einen Rest.
- Geheimnisse sind Podman-Secrets und gehen nur über die Standardeingabe. Zertifikat und Schlüssel liegen zusammen in einem
  Secret, der Fingerabdruck (nicht geheim) steht als Label daran. Auch die Caddyfile liegt als Secret im Container: Der
  Ordner der entpackten EXE verschwindet beim Beenden des Programms.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import ssl
import tempfile
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from functools import wraps
from types import SimpleNamespace
from typing import NamedTuple

import web_sync
from db_sync import _einzeilig, termin_titel
from db_web_basis import termin_kennung
from container_podman import Abgebrochen, ContainerFehler, LadeFehler, Podman, Zeitueberschreitung, fehlermeldung, version_aus

#: Dieselben Digests wie in compose.yaml (test_container_verwaltung hält beide Stellen gleich).
DB_IMAGE = "docker.io/library/postgres@sha256:8c56a5f8982cf54400049fdfa1887ac6c3894f9a3c2e1c96646a69a7b9751084"
PROXY_IMAGE = "docker.io/library/caddy@sha256:4851e54a46b206517c574821bb5cc67f170d2156041e9fbc4c9193b45e84a75b"
#: Der Tag ist die Programmversion (version.py), die bump_version.py zusammen mit compose.yaml erhöht.
WEB_IMAGE_NAME = "ghcr.io/mbruver-source/shs-web"

ROLLEN = ("db", "web", "proxy")  # Reihenfolge beim Starten
_DB_DATEN = "/var/lib/postgresql/data"
_NIE = "0001-01-01T00:00:00Z"


@dataclass(frozen=True)
class Rahmen:
    """Alles, was die Verwaltung von außen festlegt. Tests mit echtem Podman nehmen andere Namen, Label und Ports."""

    version: str
    caddyfile: str
    web_image: str = ""
    vorsatz: str = "shs-programm"
    label: str = "io.github.mbruver-source.shs.verwaltet"
    label_wert: str = "desktop"
    port_lokal: int = 5444  # für dieses Programm
    port_weiter: int = 5446  # nur Ziel der Weiterleitung aus dem Netz (eigener Eingang, siehe Caddyfile)
    port_netz: int = 5443
    rechnername: str = ""
    netzadressen: tuple[str, ...] = ()
    teststand: bool = False  # Web-Image von Hand vorgegeben (nur für Tests)

    def __post_init__(self):
        if not re.fullmatch(r"\d+\.\d+\.\d+", self.version):
            raise ValueError(f"keine Versionsnummer: {self.version!r}")
        if not self.web_image:
            object.__setattr__(self, "web_image", f"{WEB_IMAGE_NAME}:{self.version}")

    @property
    def adresse(self) -> str:
        """Für das Programm auf diesem Rechner. 127.0.0.1 statt localhost: Windows versucht sonst erst ::1 und wartet."""
        return f"https://127.0.0.1:{self.port_lokal}"

    def images(self) -> tuple[str, str, str]:
        return DB_IMAGE, self.web_image, PROXY_IMAGE

    @property
    def caddy_secret(self) -> str:
        return f"{self.vorsatz}-caddyfile-{hashlib.sha256(self._caddy_bytes()).hexdigest()[:10]}"

    def _caddy_bytes(self) -> bytes:
        return self.caddyfile.replace("\r\n", "\n").encode("utf-8")

    def befehl(self, rolle: str, gen: int) -> list[str]:
        """Argumente für `podman create` ohne Label „konfig“; Werte wie in compose.yaml."""
        name = f"{self.vorsatz}-g{gen}"
        kopf = ["--name", f"{name}-{rolle}", "--network", f"{name}-netz", "--network-alias", rolle,
                "--restart", "no", "--pull", "never", "--security-opt", "no-new-privileges"]
        gehaertet = ["--read-only", "--cap-drop", "all"]
        if rolle == "db":
            return [*kopf, "--env", "POSTGRES_USER=shs", "--env", "POSTGRES_DB=shs",
                    "--env", "POSTGRES_PASSWORD_FILE=/run/secrets/shs_db_passwort",
                    "--secret", f"{self.vorsatz}-db-passwort,target=shs_db_passwort",
                    "--volume", f"{name}-daten:{_DB_DATEN}",
                    # -h: Beim ersten Anlegen antwortet kurz ein Zwischenserver, aber nur über den Unix-Socket.
                    "--health-cmd", json.dumps(["CMD-SHELL", "pg_isready -h 127.0.0.1 -U shs"]),
                    "--health-interval", "10s", "--health-timeout", "5s", "--health-retries", "5", DB_IMAGE]
        if rolle == "web":
            # Python als erster Prozess im Container überhört SIGTERM; das Stoppen dauerte sonst immer die volle Wartezeit.
            return [*kopf, *gehaertet, "--stop-signal", "SIGINT", "--tmpfs", "/tmp",
                    "--env", "SHS_POSTGRES_DSN=postgresql://shs@db:5432/shs",
                    "--env", "SHS_POSTGRES_PASSWORD_FILE=/run/secrets/shs_db_passwort",
                    "--env", "SHS_WEB_SECRET_KEY_FILE=/run/secrets/shs_web_secret_key",
                    "--env", "SHS_ADMIN_SETUP_CODE_FILE=/run/secrets/shs_admin_setup_code",
                    "--env", "SHS_WEB_COOKIE_SECURE=1",
                    "--secret", f"{self.vorsatz}-db-passwort,target=shs_db_passwort",
                    "--secret", f"{self.vorsatz}-web-schluessel,target=shs_web_secret_key",
                    "--secret", f"{self.vorsatz}-einrichtungscode,target=shs_admin_setup_code",
                    "--health-cmd", json.dumps(["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen("
                                                "'http://localhost:5000/', timeout=3)"]),
                    "--health-interval", "30s", "--health-timeout", "5s", "--health-retries", "3",
                    "--health-start-period", "10s", self.web_image]
        return [*kopf, *gehaertet, "--tmpfs", "/data", "--tmpfs", "/config",
                "--publish", f"127.0.0.1:{self.port_lokal}:8443", "--publish", f"127.0.0.1:{self.port_weiter}:8444",
                "--secret", f"{self.caddy_secret},target=/etc/caddy/Caddyfile",
                # Zertifikat und Schlüssel stehen in derselben Datei; Caddy liest aus beiden Pfaden seinen Teil.
                "--secret", f"{self.vorsatz}-tls,target=tls_zertifikat",
                "--secret", f"{self.vorsatz}-tls,target=tls_schluessel",
                "--health-cmd", json.dumps(["CMD", "wget", "--no-check-certificate", "-q", "-O", "/dev/null",
                                            "https://127.0.0.1:8443/"]),
                "--health-interval", "30s", "--health-timeout", "5s", "--health-retries", "3",
                "--health-start-period", "10s", PROXY_IMAGE]

    def konfig(self, rolle: str) -> str:
        """Kennung der Einstellungen; weicht sie ab, ist der Container älter (oder neuer) als das Programm."""
        return hashlib.sha256("\n".join(self.befehl(rolle, 0)).encode("utf-8")).hexdigest()[:16]


@dataclass
class Generation:
    nummer: int
    container: dict[str, dict] = field(default_factory=dict)  # Rolle -> inspect
    volume: dict | None = None
    nie_offen: bool = False  # belegt: Der Eingang war nie offen, dort konnte niemand etwas eintragen
    quelle: str = ""  # Herkunft der Kopie, siehe `herkunft`
    quelle_daten: str = ""  # Kennung der kopierten Daten

    @property
    def vollstaendig(self) -> bool:
        return set(self.container) == set(ROLLEN) and self.volume is not None

    def laeuft(self, rolle: str) -> bool:
        return bool(self.container.get(rolle, {}).get("State", {}).get("Running"))

    @property
    def lief_schon(self) -> bool:
        return self.container.get("proxy", {}).get("State", {}).get("StartedAt", _NIE) != _NIE

    @property
    def version(self) -> str:
        """Ohne Container („Nur Container“ entfernt) sagt der Datenträger, welche Version ihn zuletzt benutzt hat."""
        return next((_labels(o).get("version", "") for o in (*(self.container.get(r) for r in ("web", "db", "proxy")), self.volume)
                     if o), "")

    @property
    def herkunft(self) -> str:
        """Nummer und letzter Start der Datenbank (UTC, damit eine andere Zeitzone nichts ändert). Ein Stopp ändert ihn nicht."""
        gestartet = str(self.container.get("db", {}).get("State", {}).get("StartedAt", _NIE))
        try:
            gestartet = datetime.fromisoformat(gestartet).astimezone(timezone.utc).isoformat()
        except (ValueError, OverflowError):
            pass
        return f"{self.nummer}:{gestartet}"

    @property
    def teile(self) -> tuple:
        """Woran man merkt, dass sich etwas geändert hat."""
        return (self.nummer, tuple(sorted((r, c["Id"]) for r, c in self.container.items())), self.volume is not None, self.herkunft)


@dataclass
class Stand:
    generation: Generation | None = None
    weitere: list[Generation] = field(default_factory=list)
    version: str = ""
    aktuell: bool = True  # Images und Einstellungen passen zu diesem Programm
    neuer_als_programm: bool = False  # von einer neueren Programmversion eingerichtet, nicht zurückstufen
    fingerabdruck: str | None = None
    #: Teil von `weitere`: Dort kann etwas eingetragen sein, das `generation` nicht enthält. Nie von selbst löschen.
    konflikt: list[Generation] = field(default_factory=list)
    #: Ebenso Teil von `weitere`, aber der Nutzer hat sich schon für `generation` entschieden.
    daneben: list[Generation] = field(default_factory=list)

    @property
    def behalten(self) -> list[Generation]:
        """Was neben `generation` nie von selbst gelöscht wird."""
        return [*self.konflikt, *self.daneben]

    @property
    def zustand(self) -> str:
        """nichts | unvollstaendig | gestoppt | teilweise | laeuft"""
        g = self.generation
        if g is None:
            return "nichts"
        laufend = [r for r in ROLLEN if g.laeuft(r)]
        if not g.vollstaendig:
            return "unvollstaendig"
        return "laeuft" if len(laufend) == 3 else "teilweise" if laufend else "gestoppt"

    @property
    def irgendetwas_laeuft(self) -> bool:
        return any(g.laeuft(r) for g in [self.generation, *self.weitere] if g for r in ROLLEN)


@dataclass(frozen=True)
class TerminStand:
    schema: str
    titel: str
    pruefsumme: str
    web_aenderungen: int
    ergebnisse: int = -1  # Zahl der Teilnehmer mit Ergebnis; -1 = nicht gelesen
    letzte: str = ""  # letzte Eintragung im Web, UTC
    kennung: str = ""  # wie in der Vergleichsbasis der Termin-Datei (db_web_basis.termin_kennung); "" = nicht gelesen


@dataclass(frozen=True)
class Eintragung:
    """Ein Start mit Eintragungen im Web; alles ungeprüft."""
    nummer: object
    nachname: str
    vorname: str
    ergebnis: dict
    von_richtern: bool = True  # False: stand schon beim Veröffentlichen darin, im Web hat daran niemand etwas geändert


@dataclass(frozen=True)
class AlteGruppe:
    """Ein nach Anleitung mit Compose eingerichteter SHS-Container. Vergleichbar: Vor dem Löschen wird die
    Gruppe neu gelesen und muss genau der gezeigten entsprechen."""

    projekt: str
    container: tuple[tuple[str, str, str], ...]  # (Rolle, ID, Name)
    volumes: tuple[str, ...]
    netze: tuple[str, ...]
    db_benutzer: str = "shs"
    db_name: str = "shs"
    ordner: str = ""
    erstellt: str = ""
    version: str = ""  # aus dem Namen des Web-Images; "" = nicht angegeben
    port: int = 0  # unter dem die Web-Version auf diesem Rechner erreichbar ist

    def id(self, rolle: str) -> str | None:
        return next((i for r, i, _ in self.container if r == rolle), None)


@dataclass(frozen=True)
class Gesehen:
    """Was eine Rückfrage vor dem Löschen gezeigt hat. `teile` enthält auch den letzten Start der Datenbank: Wurde sie
    dazwischen gestartet und wieder gestoppt, kann etwas dazugekommen sein. Beim eigenen Container zählen alle Generationen."""

    teile: tuple
    ergebnisse: tuple[str, list[TerminStand]] | None


class Geaendert(ContainerFehler):
    """Seit der Rückfrage hat sich etwas geändert. Es wurde nichts gelöscht, die Frage muss neu gestellt werden."""


class ZweiStaende(ContainerFehler):
    """Es gibt zwei Stände, in denen etwas eingetragen sein kann. Es wurde nichts geändert, der Nutzer muss wählen."""

    def __init__(self):
        super().__init__("Es gibt zwei Stände der Web-Version, und in beiden kann etwas eingetragen sein. Es wurde nichts gelöscht. "
                         "Bitte unter „Zwei Stände“ entscheiden, mit welchem es weitergeht.")


DATENBANK_LAEUFT = "Die Datenbank der Web-Version ließ sich nach dem Lesen nicht wieder stoppen und läuft noch. Eintragen kann trotzdem niemand etwas."


class DatenbankLaeuftNoch(ContainerFehler):
    """Die Datenbank war nur zum Lesen gestartet und ließ sich nicht wieder stoppen."""


class Gelesen(NamedTuple):
    """Was in einem gestoppten Stand steht; None, was sich nicht lesen ließ. `teile`: alle Generationen gleich danach (`Generation.teile`).
    Sagt eine spätere Prüfung etwas anderes, lief dort inzwischen etwas, und das Gelesene gilt nicht mehr."""

    ergebnisse: tuple[str, list[TerminStand]] | None = None
    eintragungen: dict[str, list[Eintragung]] | None = None
    teile: tuple = ()
    laeuft_noch: bool = False  # Die Datenbank ließ sich nicht wieder stoppen


@dataclass(frozen=True)
class StandAngabe:
    """Einer von zwei Ständen für die Entscheidung des Nutzers."""

    nummer: int
    version: str
    geoeffnet: str  # wann der Eingang zuletzt gestartet wurde; "" = nie oder nicht feststellbar
    laeuft: bool
    ergebnisse: tuple[str, list[TerminStand]] | None  # None: nicht lesbar
    neuer_als_programm: bool = False
    eintragungen: dict[str, list[Eintragung]] | None = None  # für die Rückfrage vor dem Löschen; None: nicht lesbar
    datenbank_laeuft: bool = False  # nur sie: Nach dem Lesen ließ sie sich nicht wieder stoppen


def _labels(eintrag: dict) -> dict:
    """Container, Datenträger, Netze (klein geschrieben) und Geheimnisse legen ihre Labels verschieden ab."""
    return ((eintrag.get("Config") or {}).get("Labels") or (eintrag.get("Spec") or {}).get("Labels") or eintrag.get("Labels")
            or eintrag.get("labels") or {})


def _name(eintrag: dict) -> str:
    return str(eintrag.get("Name") or eintrag.get("name") or (eintrag.get("Spec") or {}).get("Name") or "").lstrip("/")


def _laeuft(gefunden: list[dict]) -> bool:
    return any((c.get("State") or {}).get("Running") for c in gefunden)


def _image_name(text: str) -> str:
    """„docker.io/library/postgres“ aus „docker.io/library/postgres:16@sha256:…“ (Port im Namen bleibt)."""
    ohne = text.split("@", 1)[0]
    kopf, _, letzter = ohne.rpartition("/")
    return (kopf + "/" if kopf else "") + letzter.split(":", 1)[0]


#: Ordner der Sperrdatei; "" = Temp-Ordner des Nutzers (Podman gehört unter Windows ebenfalls dem einzelnen Nutzer).
SPERR_ORDNER = ""


@contextmanager
def _sperre(name: str):
    """Rechnerweite Sperre. Das Betriebssystem hebt sie auf, sobald das Programm endet, auch nach einem Absturz."""
    pfad = os.path.join(SPERR_ORDNER or tempfile.gettempdir(), name)
    try:
        datei = open(pfad, "a+b")
    except OSError as exc:
        raise ContainerFehler(f"Die Sperrdatei ließ sich nicht anlegen ({exc.strerror or type(exc).__name__}).") from None
    with datei:
        try:
            datei.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(datei.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ContainerFehler("Ein anderes Programmfenster arbeitet gerade an der Web-Version. Bitte dort abwarten, bis es fertig ist, "
                                  "und es dann noch einmal versuchen.") from None
        yield  # das Schließen der Datei hebt die Sperre auf


def sperre(rahmen: Rahmen):
    """Dieselbe Sperre für Schritte außerhalb der `Verwaltung` (Installieren, Podman-Maschine). Nicht verschachteln."""
    return _sperre(f"{rahmen.vorsatz}.sperre")


def _nur_einer(funktion):
    """Für alles, was Container verändert oder kurz startet. Innerhalb derselben Verwaltung darf es sich gegenseitig aufrufen."""
    @wraps(funktion)
    def mit_sperre(self, *args, **kwargs):
        if self._gesperrt:
            return funktion(self, *args, **kwargs)
        with sperre(self.rahmen):
            self._gesperrt = True
            try:
                return funktion(self, *args, **kwargs)
            finally:
                self._gesperrt = False
    return mit_sperre


class Verwaltung:
    def __init__(self, podman: Podman, rahmen: Rahmen, melden=lambda text: None):
        self.podman = podman
        self.rahmen = rahmen
        self.melden = melden
        self._gesperrt = False

    # --- Lesen -----------------------------------------------------------------------------------

    def _inspect(self, art: str, *namen: str) -> list[dict]:
        if not namen:
            return []
        ergebnis = self.podman.lauf(art, "inspect", *namen, pruefen=False, was="Zustand lesen")
        try:
            gefunden = json.loads(ergebnis.text or "[]")
        except ValueError:
            gefunden = []
        # Fehlercode bei „gibt es nicht“ ist erwartbar, alles andere (Verbindung weg) nicht.
        if ergebnis.code != 0 and not re.search(r"no such (container|volume|network|secret)|network not found|no secret with name",
                                                ergebnis.fehler, re.IGNORECASE):
            raise ContainerFehler(fehlermeldung("Zustand lesen", ergebnis))
        return gefunden

    def _filter(self) -> str:
        return f"label={self.rahmen.label}={self.rahmen.label_wert}"

    def _ist_eigen(self, eintrag: dict) -> bool:
        """Label und Name; eines allein genügt nicht."""
        return (_labels(eintrag).get(self.rahmen.label) == self.rahmen.label_wert
                and _name(eintrag).startswith(f"{self.rahmen.vorsatz}-"))

    def _generationen(self) -> list[Generation]:
        ids = self.podman.lauf("ps", "-a", "--no-trunc", "--filter", self._filter(), "--format", "{{.ID}}",
                               was="Container suchen").text.split()
        namen = self.podman.lauf("volume", "ls", "--filter", self._filter(), "--format", "{{.Name}}",
                                 was="Datenträger suchen").text.split()
        gens: dict[int, Generation] = {}

        def gen(eintrag: dict, teil: str) -> Generation | None:
            nummer = _labels(eintrag).get("generation", "")
            if not nummer.isdigit() or not self._ist_eigen(eintrag) or _name(eintrag) != f"{self.rahmen.vorsatz}-g{nummer}-{teil}":
                return None
            return gens.setdefault(int(nummer), Generation(int(nummer)))

        for c in self._inspect("container", *ids):
            rolle = _labels(c).get("rolle")
            g = gen(c, rolle) if rolle in ROLLEN else None
            if g is not None:
                g.container[rolle] = c
        for v in self._inspect("volume", *namen):
            g = gen(v, "daten")
            if g is not None:
                g.volume = v
        if len(gens) > 1:  # sonst hängt nichts davon ab
            self._belege_lesen(list(gens.values()))
        return sorted(gens.values(), key=lambda g: g.nummer)

    def _beleg_name(self, nummer: int, art: str) -> str:
        return f"{self.rahmen.vorsatz}-g{nummer}-{art}"

    def _belege_lesen(self, gens: list[Generation]) -> None:
        kennungen = {g.nummer: _labels(g.volume)["beleg"] for g in gens if g.volume and _labels(g.volume).get("beleg")}
        gefunden = {_name(s): _labels(s) for s in self._inspect(
            "secret", *(self._beleg_name(n, art) for n in kennungen for art in ("ungeoeffnet", "herkunft"))) if self._ist_eigen(s)}

        def beleg(g: Generation, art: str) -> dict | None:
            labels = gefunden.get(self._beleg_name(g.nummer, art))
            return labels if labels and labels.get("beleg") == kennungen.get(g.nummer) else None

        for g in gens:
            # Ohne Eingang kann niemand etwas eintragen. Der Beleg verschwindet, bevor es einen gibt (_container_anlegen).
            g.nie_offen = beleg(g, "ungeoeffnet") is not None and "proxy" not in g.container
            herkunft = beleg(g, "herkunft") or {}
            g.quelle, g.quelle_daten = herkunft.get("quelle", ""), herkunft.get("quelle_daten", "")

    def _beleg_schreiben(self, nummer: int, art: str, kennung: str, **labels) -> None:
        self.podman.lauf("secret", "create", *self._label(beleg=kennung, **labels), self._beleg_name(nummer, art), "-", eingabe=b"-",
                         was="Einrichten")

    def stand(self, nur_lesen: bool = False) -> Stand:
        """`nur_lesen`: ohne Hilfscontainer. Was sich so nicht klären lässt, steht nur in `weitere`."""
        gens = self._generationen()
        offen = [g for g in gens if g.lief_schon or g.volume and not g.nie_offen]
        # Eine ohne Datenträger ist nur ein Rest (Entfernen mittendrin abgebrochen), solange es eine andere gibt.
        aktiv = offen[-1] if offen else next((g for g in gens if g.volume), gens[0] if gens else None)
        stand = Stand(aktiv, [g for g in gens if g is not aktiv])
        if aktiv:
            stand.version, stand.neuer_als_programm = aktiv.version, self._ist_neuer(aktiv)
            stand.aktuell = stand.version == self.rahmen.version and all(
                _labels(c).get("konfig") == self.rahmen.konfig(r) for r, c in aktiv.container.items())
            konflikt = [g for g in stand.weitere if self._darf_weg(g, gens, nur_lesen) is False]
            if konflikt and self._wahl_labels(aktiv, konflikt).items() <= _labels(self._secret(self._wahl_name) or {}).items():
                stand.daneben = konflikt
            else:
                stand.konflikt = konflikt
        tls = self._secret(f"{self.rahmen.vorsatz}-tls")
        if tls:
            stand.fingerabdruck = web_sync.fingerabdruck_normalisieren(
                ((tls.get("Spec") or {}).get("Labels") or {}).get("fingerabdruck"))
        return stand

    def _ist_neuer(self, g: Generation) -> bool:
        return (version_aus(g.version) or (0,)) > (version_aus(self.rahmen.version) or (0,))

    def _darf_weg(self, rest: Generation, gens: list[Generation], nur_lesen: bool = False) -> bool | None:
        """Ist belegt, dass `rest` nichts enthält, was nicht auch in einem anderen Stand steht? None: nur mit Hilfscontainer zu klären."""
        if rest.nie_offen or rest.volume is None:  # ohne Datenträger: Rest eines Löschens
            return True
        for g in gens:
            # Eine nie geöffnete Kopie zählt nicht: Sie verschwindet selbst.
            if g.nummer <= rest.nummer or g.nie_offen or not g.quelle.startswith(f"{rest.nummer}:"):
                continue
            if rest.container.get("db", {}).get("State", {}).get("StartedAt", _NIE) != _NIE:
                if g.quelle == rest.herkunft and not rest.laeuft("db"):
                    return True
            elif nur_lesen:
                return None
            elif g.quelle_daten and g.quelle_daten == self._daten_kennung(rest.volume["Name"]):
                return True
        return False

    @property
    def _wahl_name(self) -> str:
        return f"{self.rahmen.vorsatz}-wahl"

    @staticmethod
    def _wahl_labels(gewaehlt: Generation, andere: list[Generation]) -> dict[str, str]:
        return {"gewaehlt": str(gewaehlt.nummer), "andere": ",".join(g.herkunft for g in andere)}

    def _wahl_merken(self, entschieden: list[Generation] | None = None) -> None:
        """Der Nutzer arbeitet mit dem geltenden Stand weiter. Klappt das Merken nicht, fragt das Programm eben noch einmal. Das tut es
        auch, wenn ein anderer Stand seit der Entscheidung (`entschieden`) noch einmal gestartet wurde."""
        def merken() -> None:
            stand = self.stand()
            self._objekt_entfernen("secret", self._wahl_name)
            if stand.generation and stand.behalten and (
                    entschieden is None or {g.herkunft for g in stand.behalten} <= {g.herkunft for g in entschieden}):
                self.podman.lauf("secret", "create", *self._label(**self._wahl_labels(stand.generation, stand.behalten)), self._wahl_name, "-",
                                 eingabe=b"-", was="Merken")

        try:
            self._stets(merken)
        except ContainerFehler:
            pass

    #: Diese Datei ändert PostgreSQL bei jedem Start. Feste Befehle für den Hilfscontainer, nie mit Eingaben.
    _KENNUNG = "if [ -f /alt/global/pg_control ]; then md5sum /alt/global/pg_control; else echo leer; fi"
    #: Mit `sync`: Der alte Datenträger wird bald danach gelöscht, die Kopie muss vorher wirklich geschrieben sein.
    _KOPIE = "cp -a /alt/. /neu/ && sync && " + _KENNUNG

    @staticmethod
    def _kennung_aus(text: str) -> str:
        treffer = re.match(r"([0-9a-f]{32}|leer)\b", text.strip())
        return treffer[1] if treffer else ""

    def _daten_kennung(self, volume: str) -> str:
        """Für einen Datenträger ohne Datenbank-Container, dessen letzten Start Podman nicht mehr kennt."""
        gelesen = self.podman.lauf(
            "run", "--rm", "--pull", "never", "--image-volume", "ignore", "--network", "none", "--read-only", *self._helfer("kennung"),
            "--volume", f"{volume}:/alt:ro", "--entrypoint", "sh", DB_IMAGE, "-c", self._KENNUNG, pruefen=False, was="Zustand lesen")
        return self._kennung_aus(gelesen.text) if gelesen.code == 0 else ""

    # --- Laden, Einrichten, Starten --------------------------------------------------------------

    def images_laden(self, images=None) -> None:
        """Lädt, was fehlt, das Web-Image zuerst: Gibt es die passende Version nicht, ist sonst noch nichts geladen."""
        web = self.rahmen.web_image
        images = sorted(dict.fromkeys(images if images is not None else self.rahmen.images()), key=lambda i: i != web)
        fehlend = [i for i in images if self.podman.lauf("image", "exists", i, pruefen=False).code != 0]
        for nr, image in enumerate(fehlend, 1):
            self.melden(f"Teil {nr} von {len(fehlend)} wird aus dem Internet geladen (kann einige Minuten dauern)…")
            self._laden(image)
            if image == web:
                self._web_image_pruefen()
        if web in images and web not in fehlend:
            try:
                self._web_image_pruefen()
            except LadeFehler:
                if self.rahmen.teststand:
                    raise
                # Hier liegt unter dem richtigen Namen etwas anderes: einmal das veröffentlichte Image holen.
                self.melden("Die Web-Version wird noch einmal geladen (kann einige Minuten dauern)…")
                self._laden(web)
                self._web_image_pruefen()

    def _laden(self, image: str) -> None:
        r = self.rahmen
        if image == r.web_image and r.teststand:
            raise LadeFehler(f"Teststand: Das Image „{image}“ gibt es auf diesem Rechner nicht.")
        try:
            ergebnis = self.podman.lauf("pull", "--quiet", image, zeitgrenze=3600, pruefen=False)
        except Zeitueberschreitung as exc:
            raise LadeFehler(exc.meldung) from None
        if ergebnis.code == 0:
            return
        if image == r.web_image and re.search(r"manifest unknown|name unknown|denied|unauthorized|not found", ergebnis.fehler, re.IGNORECASE):
            raise LadeFehler(
                f"Die Web-Version {r.version} (passend zu diesem Programm) ist im Internet noch nicht zu finden. Kurz nach dem "
                "Erscheinen einer neuen Version kann das eine Weile dauern. Eine andere Version nimmt das Programm nicht.")
        raise LadeFehler(fehlermeldung("Laden", ergebnis))

    def _web_image_pruefen(self) -> None:
        """Der Name allein genügt nicht: Im Image muss dieselbe Version stecken wie in diesem Programm."""
        r = self.rahmen
        gefunden = self.podman.lauf(
            "run", "--rm", "--pull", "never", "--network", "none", "--cap-drop", "all", "--read-only", *self._helfer("version"),
            "--entrypoint", "cat", r.web_image, "/app/version.py", pruefen=False, was="Version prüfen")
        if gefunden.code != 0:
            raise LadeFehler(f"Im geladenen Image fehlt die Angabe der Version (erwartet {r.version}). Es wird nicht benutzt.")
        im_programm = re.search(r'^VERSION = "([^"]*)"', gefunden.text, re.MULTILINE)
        label = self.podman.lauf("image", "inspect", "--format", '{{index .Labels "org.opencontainers.image.version"}}', r.web_image,
                                 pruefen=False).text.strip()
        versionen = [im_programm[1] if im_programm else "unbekannt"] + ([label] if label and label != "<no value>" else [])
        falsch = next((v for v in versionen if v != r.version), None)
        if falsch is not None:
            raise LadeFehler(f"Das geladene Image passt nicht zum Programm: erwartet Version {r.version}, gefunden {falsch[:40]}. "
                             "Es wird nicht benutzt.")

    #: Läuft im Web-Container: die Version, die der laufende Dienst selbst nennt (app_web_api.api_version).
    _DIENST_VERSION = (
        "import json, urllib.request\n"
        "print(json.load(urllib.request.urlopen('http://localhost:5000/api/version', timeout=10))['version'])\n")

    def _dienst_pruefen(self, cid: str) -> None:
        gemeldet = self.podman.lauf("exec", cid, "python", "-c", self._DIENST_VERSION, pruefen=False, was="Version prüfen")
        version = gemeldet.text.strip() if gemeldet.code == 0 else "unbekannt"
        if version != self.rahmen.version:
            raise ContainerFehler(f"Die gestartete Web-Version passt nicht zum Programm: erwartet Version {self.rahmen.version}, "
                                  f"gemeldet {version[:40]}. Er wird nicht benutzt.")

    def _secret(self, name: str) -> dict | None:
        gefunden = self._inspect("secret", name)
        if not gefunden:
            return None
        if not self._ist_eigen(gefunden[0]):
            raise ContainerFehler(f"In Podman gibt es schon ein fremdes Geheimnis „{name}“. Es wurde nichts geändert.")
        return gefunden[0]

    def _label(self, **weitere) -> list[str]:
        alle = {self.rahmen.label: self.rahmen.label_wert, **weitere}
        return [teil for k, v in alle.items() for teil in ("--label", f"{k}={v}")]

    def _helfer(self, rolle: str) -> list[str]:
        """Name und Label eines kurzlebigen Hilfscontainers. Der Zufallsteil, weil nach einem Abbruch noch einer da sein kann."""
        return ["--name", f"{self.rahmen.vorsatz}-hilfe-{rolle}-{secrets.token_hex(4)}", *self._label(rolle=rolle)]

    def _secret_anlegen(self, name: str, wert, **labels) -> None:
        """Legt es nur an, wenn es fehlt. `wert` ist eine Funktion, damit sonst nichts erzeugt wird."""
        name = f"{self.rahmen.vorsatz}-{name}" if not name.startswith(self.rahmen.vorsatz) else name
        if self._secret(name) is None:
            inhalt, zusatz = wert()
            self.podman.lauf("secret", "create", *self._label(**labels, **zusatz), name, "-", eingabe=inhalt,
                             was="Zugangsdaten anlegen")

    def geheimnisse_anlegen(self) -> None:
        self.melden("Die verschlüsselte Verbindung wird vorbereitet…")
        for name in ("db-passwort", "web-schluessel", "einrichtungscode"):
            self._secret_anlegen(name, lambda: (secrets.token_hex(32).encode("ascii"), {}))
        self._secret_anlegen(self.rahmen.caddy_secret, lambda: (self.rahmen._caddy_bytes(), {}))
        self._secret_anlegen("tls", self._zertifikat)

    def _zertifikat(self) -> tuple[bytes, dict]:
        """Selbst signiert, 10 Jahre gültig, wie tools/zertifikat_erzeugen.ps1. openssl läuft im Datenbank-Image ohne Netz;
        der Schlüssel berührt keine Datei auf der Festplatte von Windows."""
        rechner = re.sub(r"[^A-Za-z0-9-]", "", self.rahmen.rechnername)[:63]
        namen = ["DNS:localhost", "IP:127.0.0.1", "IP:::1"] + ([f"DNS:{rechner}"] if rechner else [])
        namen += [f"IP:{a}" for a in self.rahmen.netzadressen if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", a)]
        pem = self.podman.lauf(
            "run", "--rm", "--pull", "never", "--image-volume", "ignore", "--network", "none", "--cap-drop", "all", "--log-driver", "none",
            *self._helfer("zertifikat"), "--entrypoint", "openssl", DB_IMAGE,
            "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "3650",
            "-subj", "/CN=localhost", "-addext", "subjectAltName=" + ",".join(namen),
            "-addext", "basicConstraints=critical,CA:FALSE", "-addext", "keyUsage=critical,digitalSignature",
            "-addext", "extendedKeyUsage=serverAuth", "-keyout", "/dev/stdout", "-out", "/dev/stdout",
            was="Zertifikat erzeugen").text
        treffer = re.search(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", pem, re.DOTALL)
        if not treffer or "PRIVATE KEY-----" not in pem:
            raise ContainerFehler("Das Zertifikat ließ sich nicht erzeugen.")
        fingerabdruck = hashlib.sha256(ssl.PEM_cert_to_DER_cert(treffer[0])).hexdigest()
        return pem.replace("\r\n", "\n").encode("ascii"), {"fingerabdruck": fingerabdruck}

    def _aufbauen(self, nummer: int, vorhanden: Generation | None = None, rollen=ROLLEN, beleg: str = "") -> None:
        """Netz, Datenträger und Container der Generation, soweit sie fehlen. `beleg` ist die Kennung einer ganz neuen für eine Kopie."""
        r = self.rahmen
        name = f"{r.vorsatz}-g{nummer}"
        da = vorhanden.container if vorhanden else {}
        fehlend = [rolle for rolle in rollen if rolle not in da]
        self.images_laden([dict(zip(ROLLEN, r.images()))[rolle] for rolle in fehlend] + ([DB_IMAGE] if fehlend else []))
        if fehlend:
            self.geheimnisse_anlegen()
        self.melden("Die Web-Version wird eingerichtet…")
        if beleg:
            self._belege_entfernen(nummer)  # Rest von früher
            self._beleg_schreiben(nummer, "ungeoeffnet", beleg)
        for art, objekt in (("network", f"{name}-netz"), ("volume", f"{name}-daten")):
            gefunden = self._inspect(art, objekt)
            if not gefunden:
                self.podman.lauf(art, "create", *self._label(generation=str(nummer), version=r.version, **({"beleg": beleg} if beleg else {})),
                                 objekt, was="Einrichten")
            elif beleg and art == "volume":
                raise ContainerFehler(f"Der Datenträger „{objekt}“ ist schon da. Es wurde nichts geändert. Bitte neu prüfen.")
            elif not self._ist_eigen(gefunden[0]):
                raise ContainerFehler(f"In Podman gibt es schon etwas Fremdes mit dem Namen „{objekt}“. Es wurde nichts geändert.")
        for rolle in fehlend:
            self._container_anlegen(nummer, rolle)

    def _container_anlegen(self, nummer: int, rolle: str, **labels) -> None:
        r = self.rahmen
        name = f"{r.vorsatz}-g{nummer}-{rolle}"
        if self._inspect("container", name):
            raise ContainerFehler(f"In Podman gibt es schon einen fremden Container „{name}“. Es wurde nichts geändert.")
        if rolle == "proxy":  # Sobald es einen Eingang gibt, kann ihn auch jemand von Hand starten: Ab jetzt gilt der Stand als geöffnet
            self._objekt_entfernen("secret", self._beleg_name(nummer, "ungeoeffnet"))
        self.podman.lauf("create", *self._label(generation=str(nummer), version=r.version, rolle=rolle, konfig=r.konfig(rolle), **labels),
                         *r.befehl(rolle, nummer), was="Einrichten")

    @staticmethod
    def _daten_da(g: Generation | None) -> None:
        """Ein Container ohne seinen Datenträger: Ein leerer neuer sähe aus wie „alles in Ordnung, keine Termine“."""
        if g is not None and g.container and g.volume is None:
            raise ContainerFehler("Der Web-Version fehlt der Datenträger mit den Terminen und Ergebnissen. Er wurde außerhalb dieses Programms "
                                  "gelöscht oder geändert. Es wurde nichts verändert. Zum neu Anfangen bitte zuerst „Web-Version entfernen…“ "
                                  "wählen, danach „Einrichten…“ und die Termine neu veröffentlichen.")

    def _warten_gesund(self, cid: str, was: str, grenze: float = 120) -> None:
        """Fragt die Prüfung des Containers selbst ab, statt auf ihren nächsten Takt (10 bis 30 s) zu warten."""
        stand = self._inspect("container", cid)
        if stand and not (stand[0].get("Config") or {}).get("Healthcheck"):
            return  # sehr alte Compose-Dateien hatten keine Prüfung
        ende = time.monotonic() + grenze
        while self.podman.lauf("healthcheck", "run", cid, pruefen=False, zeitgrenze=30).code != 0:
            stand = self._inspect("container", cid)
            if not stand or not stand[0].get("State", {}).get("Running"):
                raise ContainerFehler(f"{was} hat sich nach dem Start gleich wieder beendet. Bitte noch einmal versuchen. Hilft das nicht, unter „Mehr“ die Web-Version entfernen (die Daten bleiben auf Wunsch) und neu einrichten.")
            if time.monotonic() > ende:
                raise ContainerFehler(f"{was} ist nach {int(grenze / 60)} Minuten noch nicht bereit.")
            self._pause(1)

    def _pause(self, sekunden: float) -> None:
        if self.podman.abbruch is not None and self.podman.abbruch.wait(sekunden):
            raise Abgebrochen()
        if self.podman.abbruch is None:
            time.sleep(sekunden)

    def _generation(self, nummer: int) -> Generation | None:
        return next((g for g in self._generationen() if g.nummer == nummer), None)

    _WAS = {"db": "Die Datenbank", "web": "Die Web-Version", "proxy": "Die verschlüsselte Verbindung"}

    def _hochfahren(self, nummer: int, rollen=ROLLEN) -> list[str]:
        """Startet die Rollen der Reihe nach; liefert die IDs, die vorher nicht liefen."""
        gestartet: list[str] = []
        g = self._generation(nummer)
        if g is None or not set(rollen) <= set(g.container):
            raise ContainerFehler("Die Web-Version wurde inzwischen entfernt.")
        try:
            for rolle in rollen:
                cid = g.container[rolle]["Id"]
                self.melden(f"{self._WAS[rolle]} wird gestartet…")
                if not g.laeuft(rolle):
                    gestartet.append(cid)
                    self.podman.lauf("start", cid, zeitgrenze=120, was="Starten")
                self._warten_gesund(cid, self._WAS[rolle])
                if rolle == "db":
                    self._db_passwort_angleichen(cid)
                # Vor dem Proxy, also bevor jemand herankommt. Beim Zurücknehmen läuft hier ein älterer Container an.
                if rolle == "web" and _labels(g.container[rolle]).get("version") == self.rahmen.version:
                    self._dienst_pruefen(cid)
        except ContainerFehler:
            self._stoppen(list(reversed(gestartet)))
            raise
        return gestartet

    def _db_passwort_angleichen(self, cid: str) -> None:
        """PostgreSQL liest das Passwort nur bei leerem Datenträger. Nach dem Übernehmen vorhandener Daten gilt so
        trotzdem das Secret; es verlässt den Container dabei nicht."""
        self.podman.lauf("exec", "-i", cid, "psql", "-q", "-v", "ON_ERROR_STOP=1", "-U", "shs", "-d", "shs", was="Datenbank einrichten",
                         eingabe=b"\\set pw `cat /run/secrets/shs_db_passwort`\nALTER ROLE shs PASSWORD :'pw';\n")

    def fingerabdruck_pruefen(self) -> str:
        """Vergleicht das Zertifikat des laufenden Dienstes mit dem hier erzeugten. Sonst könnte ein anderes
        Programm auf diesem Port als eigener Container gelten."""
        erwartet = self.stand().fingerabdruck
        for versuch in range(10):
            try:
                erhalten = web_sync.hole_fingerabdruck(self.rahmen.adresse, 5)
                break
            except web_sync.WebFehler as fehler:
                if versuch == 9:
                    raise ContainerFehler("Die Web-Version ist gestartet, aber unter ihrer Adresse auf diesem Rechner nicht zu erreichen. "
                                          + fehler.meldung) from None
                self._pause(1)
        if erwartet is None or erhalten != erwartet:
            raise ContainerFehler("Unter der Adresse der Web-Version antwortet ein anderes Programm (falsches Zertifikat). "
                                  "Es wurde nichts dorthin gesendet.")
        return erhalten

    @_nur_einer
    def starten(self, gewaehlt: int | None = None) -> str:
        """Lädt, richtet ein und startet, was davon noch fehlt; liefert den geprüften Fingerabdruck. Bei zwei Ständen nur mit der
        Nummer des geltenden, die der Nutzer gewählt hat."""
        stand = self.stand()
        g = stand.generation
        if stand.konflikt and (g is None or gewaehlt != g.nummer):
            raise ZweiStaende()
        self._nicht_zurueckstufen(g)
        self._daten_da(g)
        if g is not None and not stand.aktuell:
            if g.container:
                raise ContainerFehler(f"Die Web-Version ({stand.version or 'unbekannt'}) passt nicht zum Programm "
                                      f"(Version {self.rahmen.version}). Bitte zuerst „Aktualisieren…“ wählen.")
            self.aktualisieren()  # nur noch der Datenträger da: neue Version auf einer Kopie, der alte bleibt bis zum Erfolg
            return self.fingerabdruck_pruefen()
        nummer = g.nummer if g else 1
        for anderer in stand.behalten:  # beide benutzen dieselben Ports
            self._stoppen([anderer.container[r]["Id"] for r in reversed(ROLLEN) if r in anderer.container])
        if g is None or not g.vollstaendig:
            self._stets(self._helfer_entfernen)
            self._aufbauen(nummer, g)
        gestartet = self._hochfahren(nummer)
        try:
            fingerabdruck = self.fingerabdruck_pruefen()
        except ContainerFehler:
            self._stoppen(list(reversed(gestartet)))
            raise
        if gewaehlt is not None:
            self._wahl_merken()
        self._reste_entfernen()  # ein früher abgebrochenes Aktualisieren
        return fingerabdruck

    def _nicht_zurueckstufen(self, g: Generation | None) -> None:
        if g is not None and self._ist_neuer(g):
            raise ContainerFehler(f"Die Web-Version {g.version} ist neuer als dieses Programm "
                                  f"({self.rahmen.version}). Bitte das Programm aktualisieren. Die Daten bleiben unverändert.")

    def _reste_entfernen(self) -> None:
        """Der gültige Stand läuft schon: Klappt das Wegräumen nicht, ist das kein Fehler; der nächste Start versucht es wieder.
        Danach das Web-Image des Rests, sonst sammelten sich mit jedem Update rund 200 MB an. Was weg darf, wird frisch gelesen."""
        try:
            stand = self._stets(self.stand)
        except ContainerFehler:
            return
        for rest in stand.weitere:
            if rest in stand.behalten:
                continue
            image = str(rest.container.get("web", {}).get("ImageName") or "")
            try:
                self._generation_entfernen(rest)
                if image != self.rahmen.web_image and _image_name(image) == _image_name(self.rahmen.web_image):
                    # Ohne --force: Benutzt es noch ein Container (auch ein alter), lässt Podman es liegen.
                    self._stets(lambda i=image: self.podman.lauf("rmi", "--no-prune", i, pruefen=False))
            except ContainerFehler:
                pass

    # --- Stoppen und Entfernen -------------------------------------------------------------------

    def _stoppen(self, ids: list[str], pruefen=None) -> None:
        """Nicht abbrechbar. Jede ID wird unmittelbar vorher noch einmal als eigene bestätigt."""
        pruefen = pruefen or self._ist_eigen
        for cid in ids:
            gefunden = self._stets(lambda c=cid: self._inspect("container", c))
            if gefunden and pruefen(gefunden[0]) and gefunden[0].get("State", {}).get("Running"):
                self.podman.lauf("stop", "--time", "20", gefunden[0]["Id"], zeitgrenze=60, abbrechbar=False, was="Stoppen")

    def _stets(self, funktion):
        """Führt `funktion` auch nach einem Abbruch aus (Aufräumen)."""
        abbruch, self.podman.abbruch = self.podman.abbruch, None
        try:
            return funktion()
        finally:
            self.podman.abbruch = abbruch

    @_nur_einer
    def stoppen(self) -> None:
        self.melden("Die Web-Version wird gestoppt…")
        for g in self._generationen():
            self._stoppen([g.container[r]["Id"] for r in reversed(ROLLEN) if r in g.container])

    @_nur_einer
    def stoppen_und_lesen(self) -> tuple[tuple[str, list[TerminStand]] | None, str]:
        """Stoppt zuerst Eingang und Web-Version und liest dann die Ergebnisse: Danach kann niemand mehr etwas eintragen. Liefert dazu die
        Herkunft dieses Stands; "" wenn das Lesen nicht gelang."""
        self.melden("Die Web-Version wird gestoppt…")
        gens, stand = self._generationen(), None
        try:
            for g in gens:
                self._stoppen([g.container[r]["Id"] for r in ("proxy", "web") if r in g.container])
            stand = self.ergebnis_stand()
        except (ContainerFehler, ValueError, KeyError):
            pass
        self.stoppen()
        laufend = [g for g in gens if g.laeuft("db")]
        return stand, laufend[0].herkunft if stand is not None and len(laufend) == 1 else ""

    def _generation_entfernen(self, g: Generation, mit_daten: bool = True) -> None:
        def arbeit() -> None:
            if not g.lief_schon and self._eingang_weg(g.nummer) is not False:  # nie anhalten: Vielleicht ist er gerade erst aufgegangen
                raise ContainerFehler("Die Web-Version hat sich inzwischen geändert. Es wurde nichts gelöscht. Bitte neu prüfen.")
            ids = [g.container[r]["Id"] for r in reversed(ROLLEN) if r in g.container]
            self._stoppen(ids)
            for cid in ids:
                gefunden = self._inspect("container", cid)
                if gefunden and self._ist_eigen(gefunden[0]):
                    self.podman.lauf("rm", gefunden[0]["Id"], was="Entfernen")
            name = f"{self.rahmen.vorsatz}-g{g.nummer}"
            self._objekt_entfernen("network", f"{name}-netz")
            if mit_daten:
                self._objekt_entfernen("volume", f"{name}-daten")
                # „ungeoeffnet“ bleibt bis zum nächsten Aktualisieren: Legt Podman den Datenträger verspätet doch noch an, ist er so ein Rest.
                self._objekt_entfernen("secret", self._beleg_name(g.nummer, "herkunft"))

        self._stets(arbeit)

    def _helfer_entfernen(self) -> None:
        """Kurzlebige Hilfscontainer (Zertifikat, Kopie). Bricht der Nutzer ab, laufen sie in Podman noch weiter und
        hielten den Datenträger fest."""
        for rolle in ("zertifikat", "kopie", "version", "kennung"):
            ids = self.podman.lauf("ps", "-a", "--no-trunc", "--filter", self._filter(), "--filter", f"label=rolle={rolle}",
                                   "--format", "{{.ID}}", was="Aufräumen").text.split()
            for c in self._inspect("container", *ids):
                if self._ist_eigen(c) and _labels(c).get("rolle") == rolle:
                    self.podman.lauf("rm", "--force", "--volumes", "--time", "2", "--ignore", c["Id"], was="Aufräumen")

    def _belege_entfernen(self, nummer: int) -> None:
        for art in ("ungeoeffnet", "herkunft"):
            self._objekt_entfernen("secret", self._beleg_name(nummer, art))

    def _objekt_entfernen(self, art: str, name: str) -> None:
        gefunden = self._inspect(art, name)
        if gefunden and self._ist_eigen(gefunden[0]):
            self.podman.lauf(art, "rm", name, was="Entfernen")

    def gesehen(self, gruppe: AlteGruppe | None = None) -> Gesehen:
        """Für die Rückfrage vor dem Löschen; `entfernen` und `alte_loeschen` vergleichen damit."""
        if gruppe is None:
            teile = tuple(g.teile for g in self._generationen())
        else:
            db = next(iter(self._inspect("container", gruppe.id("db"))), None) if gruppe.id("db") else None
            teile = (gruppe, *([(db.get("State") or {}).get("StartedAt", _NIE)] if db else []))
        try:
            ergebnisse = self.ergebnis_stand(gruppe)
        except Abgebrochen:
            raise
        except (ContainerFehler, ValueError, KeyError):
            ergebnisse = None  # unklar, das sagt die Rückfrage
        return Gesehen(teile, ergebnisse)

    def _vergleichen(self, gesehen: Gesehen | None, gruppe: AlteGruppe | None = None) -> None:
        """Unter der Sperre: Ist noch alles so wie in der Rückfrage? Zuerst wird der Eingang gestoppt, damit danach niemand
        mehr etwas eintragen kann; bei einer Abweichung geht er wieder auf."""
        if gesehen is None:
            return
        if gruppe is None:
            g, pruefen = self.stand().generation, self._ist_eigen
            eingang = g.container.get("proxy", {}).get("Id") if g else None
        else:
            pruefen = self._gehoert(gruppe)
            eingang = gruppe.id("proxy") or gruppe.id("web")
        offen = bool(eingang) and _laeuft(self._inspect("container", eingang))
        if offen:
            self._stoppen([eingang], pruefen)
        gleich = False
        try:
            gleich = self.gesehen(gruppe) == gesehen
        finally:
            if offen and not gleich:
                self.podman.lauf("start", eingang, zeitgrenze=120, was="Starten")
        if not gleich:
            raise Geaendert("Seit der Rückfrage hat sich etwas geändert. Es wurde nichts gelöscht.")

    @_nur_einer
    def entfernen(self, mit_daten: bool, gesehen: Gesehen | None = None) -> None:
        """Ohne Daten bleiben Datenträger und Geheimnisse: Ein neues Einrichten macht mit ihnen weiter."""
        if self.stand().behalten:
            raise ZweiStaende()
        self._vergleichen(gesehen)
        self.melden("Die Web-Version wird entfernt…")
        self._stets(self._helfer_entfernen)
        stand = self.stand()
        if stand.behalten:
            raise ZweiStaende()
        for g in stand.weitere:
            self._generation_entfernen(g)
        if stand.generation:
            self._generation_entfernen(stand.generation, mit_daten)
        if mit_daten:
            namen = self.podman.lauf("secret", "ls", "--format", "{{.Name}}", was="Entfernen").text.split()
            for name in namen:
                if name.startswith(f"{self.rahmen.vorsatz}-"):
                    gefunden = self._inspect("secret", name)
                    if gefunden and self._ist_eigen(gefunden[0]):
                        self.podman.lauf("secret", "rm", name, was="Entfernen")

    # --- Aktualisieren ---------------------------------------------------------------------------

    @_nur_einer
    def aktualisieren(self, von: int | None = None) -> None:
        """Baut die nächste Generation mit einer Kopie der Datenbank auf. Bei jedem Fehler und bei Abbruch gilt danach wieder der
        alte Stand, außer der neue war schon erreichbar: Dann bleibt der neue, denn dort kann schon etwas eingetragen sein.
        `von` ist bei zwei Ständen die Nummer des gewählten; der andere bleibt gestoppt liegen."""
        stand = self.stand()
        if stand.konflikt and von is None:
            raise ZweiStaende()
        bleiben = [g for g in [stand.generation, *stand.behalten] if g is not None]
        alt = next((g for g in bleiben if von in (None, g.nummer)), None)
        if alt is None:
            raise ContainerFehler("Es gibt keine Web-Version zum Aktualisieren.")
        self._nicht_zurueckstufen(alt)
        self._daten_da(alt)
        self._stets(self._helfer_entfernen)
        for rest in stand.weitere:
            if rest not in stand.behalten:
                self._generation_entfernen(rest)
        lief = next((g.nummer for g in bleiben if g.laeuft("proxy")), None)
        self.images_laden()  # noch läuft der alte Container weiter
        # Das Laden dauert Minuten. Hat sonst etwas (z. B. Podman von Hand) den Stand geändert, nicht mit dem alten weiterbauen.
        # Was in den gewählten Stand (`alt`) noch eingetragen wird, kommt mit der Kopie hinüber; bei den anderen nicht.
        def zeichen(gens):
            return {(g.nummer, "" if g.nummer == alt.nummer else g.herkunft) for g in gens}

        if zeichen(self._generationen()) != zeichen(bleiben):
            raise ContainerFehler("Die Web-Version hat sich inzwischen geändert. Es wurde nichts verändert. Bitte neu prüfen.")
        nummer, beleg = max(g.nummer for g in bleiben) + 1, secrets.token_hex(8)
        freigegeben = False

        def freigeben() -> None:
            self._hochfahren(nummer, ("proxy",))
            self.fingerabdruck_pruefen()

        try:
            self._aufbauen(nummer, rollen=("db", "web"), beleg=beleg)
            self.melden("Die bisherige Web-Version wird angehalten…")
            for g in bleiben:
                self._stoppen([g.container[r]["Id"] for r in reversed(ROLLEN) if r in g.container])
            herkunft = self._ruhende_herkunft(bleiben, alt.nummer)
            daten = self._kopieren(alt.volume["Name"], f"{self.rahmen.vorsatz}-g{nummer}-daten")
            if self._ruhende_herkunft(bleiben, alt.nummer) != herkunft:
                raise ContainerFehler("Die bisherige Web-Version wurde während der Kopie gestartet. Die Kopie wird nicht benutzt.")
            self._hochfahren(nummer, ("db", "web"))
            self._beleg_schreiben(nummer, "herkunft", beleg, quelle=herkunft, quelle_daten=daten)
            freigegeben = True
            self._container_anlegen(nummer, "proxy")  # erst jetzt gibt es einen Eingang
            # Ab jetzt können Richter eintragen: nicht mehr abbrechbar.
            self._stets(freigeben)
        except BaseException as fehler:
            meldung = getattr(fehler, "meldung", f"Programmfehler ({type(fehler).__name__}).")
            erreichbar = self._stets(lambda: self._eingang_weg(nummer)) if freigegeben else False
            if erreichbar is None:
                raise ContainerFehler(f"{meldung}\n\nPodman antwortet nicht richtig. Deshalb ist unklar, ob schon der neue Stand gilt. Es wurde "
                                      "nichts gelöscht. Bitte später „Neu prüfen“.") from None
            if erreichbar:
                try:
                    self._stets(freigeben)  # vielleicht war es nur ein Aussetzer
                    if len(bleiben) > 1:
                        self._wahl_merken(bleiben)
                    self._reste_entfernen()
                    return
                except ContainerFehler as zweiter:
                    meldung = zweiter.meldung
                raise ContainerFehler(
                    f"{meldung}\n\nDie Web-Version ist schon auf Version {self.rahmen.version} umgestellt, mit einer vollständigen Kopie der Daten. "
                    "Vom alten Stand wurde nichts gelöscht. Bitte „Neu prüfen“ und danach „Starten“.") from None
            self.melden("Der alte Stand wird wiederhergestellt…")
            if freigegeben:  # Podman hat den Eingang entfernt, bevor er aufging: Der Beleg gilt wieder
                self._stets(lambda: self._wieder_ungeoeffnet(nummer, beleg))
            zweiter = self._stets(lambda: self._zuruecknehmen(lief, nummer))
            if zweiter is not None:
                raise ContainerFehler(f"{meldung}\n\nDie bisherige Web-Version ließ sich danach nicht wieder starten: {zweiter.meldung}\n\nEs wurde "
                                      "nichts gelöscht. Bitte neu prüfen.") from None
            if isinstance(fehler, ContainerFehler) and not isinstance(fehler, Abgebrochen):
                raise ContainerFehler(meldung + "\n\n" + (
                    ("Der alte Stand ist wieder da und läuft weiter, es ging nichts verloren." if lief is not None else
                     "Der alte Stand ist wieder da wie vorher (gestoppt), es ging nichts verloren.") if self._stets(lambda: self._wie_vorher(stand, lief)) else
                    "Der alte Stand wurde nicht gelöscht. Ob er vollständig wieder da ist, ließ sich nicht prüfen. Bitte „Neu prüfen“.")
                                      ) from None
            raise
        if len(bleiben) > 1:
            self._wahl_merken(bleiben)
        self._reste_entfernen()

    def _wieder_ungeoeffnet(self, nummer: int, beleg: str) -> None:
        try:
            if not self._inspect("secret", self._beleg_name(nummer, "ungeoeffnet")):
                self._beleg_schreiben(nummer, "ungeoeffnet", beleg)
        except ContainerFehler:
            pass  # dann fragt das Programm, falls auch das Aufräumen scheitert

    def _ruhende_herkunft(self, bleiben: list[Generation], nummer: int) -> str:
        """Frisch gelesen: Eine laufende Datenbank zu kopieren ergäbe eine unbrauchbare Kopie."""
        jetzt = {g.nummer: g for g in self._generationen()}
        if any(jetzt[g.nummer].laeuft(r) for g in bleiben if g.nummer in jetzt for r in ROLLEN):
            raise ContainerFehler("Die bisherige Web-Version ließ sich nicht anhalten.")
        if nummer not in jetzt or jetzt[nummer].volume is None:
            raise ContainerFehler("Die bisherige Web-Version wurde inzwischen entfernt.")
        return jetzt[nummer].herkunft

    def _kopieren(self, von: str, nach: str) -> str:
        """Liefert die Kennung der kopierten Daten (`_daten_kennung`)."""
        self.melden("Die Datenbank wird kopiert…")
        kennung = self._kennung_aus(self.podman.lauf(
            # Ohne „ignore“ legte Podman für das Datenbank-Image einen namenlosen Datenträger an, der nach Abbruch liegen blieb.
            "run", "--rm", "--pull", "never", "--image-volume", "ignore", "--network", "none", *self._helfer("kopie"),
            "--volume", f"{von}:/alt:ro", "--volume", f"{nach}:/neu", "--entrypoint", "sh", DB_IMAGE, "-c", self._KOPIE,
            zeitgrenze=1800, was="Datenbank kopieren").text)
        if not kennung:
            raise ContainerFehler("Die Kopie der Datenbank ließ sich nicht prüfen.")
        return kennung

    def _eingang_weg(self, nummer: int) -> bool | None:
        """Nimmt einer Generation den Eingang, wenn er noch nie offen war. False: Er ist weg, dort kann niemand mehr etwas eintragen.
        True: Er war schon offen. None: unklar. Podman entfernt ohne Zwang nichts, was läuft; so entscheidet Podman selbst, auch wenn
        ein vorher abgeschickter Start erst jetzt ausgeführt wird."""
        name = f"{self.rahmen.vorsatz}-g{nummer}-proxy"
        try:
            for versuch in range(3):
                gefunden = self._inspect("container", name)
                if not gefunden:
                    return False
                if Generation(nummer, {"proxy": gefunden[0]}).lief_schon:
                    return True
                labels = _labels(gefunden[0])
                if versuch == 2 or not self._ist_eigen(gefunden[0]) or (labels.get("rolle"), labels.get("generation")) != ("proxy", str(nummer)):
                    return None
                self.podman.lauf("rm", gefunden[0]["Id"], pruefen=False, was="Zurücknehmen")
        except ContainerFehler:
            pass
        return None

    def _wie_vorher(self, vorher: Stand, lief: int | None) -> bool:
        try:
            jetzt = self.stand()
        except ContainerFehler:
            return False
        g, alt = jetzt.generation, vorher.generation
        return (g is not None and g.nummer == alt.nummer and g.volume is not None and len(jetzt.behalten) == len(vorher.behalten)
                and set(g.container) == set(alt.container)
                and (lief is None or any(x.laeuft("proxy") for x in [g, *jetzt.behalten] if x.nummer == lief)))

    def _zuruecknehmen(self, lief: int | None, nummer: int) -> ContainerFehler | None:
        """Zuerst den alten Container wieder starten, dann aufräumen. Scheitert das Aufräumen, holt es der nächste Start nach.
        Liefert den Fehler, wenn der alte auch beim zweiten Versuch (nach dem Aufräumen) nicht startet."""
        def starten() -> ContainerFehler | None:
            try:
                if lief is not None:
                    self._hochfahren(lief)
            except ContainerFehler as exc:
                return exc
            return None

        fehler = starten()
        for schritt in (self._helfer_entfernen, lambda: self._generation_entfernen(self._generation(nummer) or Generation(nummer))):
            try:
                schritt()
            except ContainerFehler:
                pass
        return starten() if fehler is not None else None

    # --- Zwei Stände: Der Nutzer entscheidet ------------------------------------------------------

    @_nur_einer
    def staende_lesen(self) -> tuple[list[StandAngabe], Gesehen]:
        """Alle Stände, in denen etwas eingetragen sein kann. Eine gestoppte Datenbank läuft dafür kurz, aber ohne Eingang."""
        self.melden("Die Stände werden gelesen…")
        stand = self.stand()
        angaben, danach = [], {}
        try:
            for g in sorted([x for x in [stand.generation, *stand.behalten] if x], key=lambda x: x.nummer):
                offen = str(g.container.get("proxy", {}).get("State", {}).get("StartedAt", _NIE))
                gelesen = self._lesen_und_stoppen(g) if stand.behalten else Gelesen()
                danach[g.nummer] = next((t for t in gelesen.teile if t[0] == g.nummer), None)
                angaben.append(StandAngabe(g.nummer, g.version, "" if offen == _NIE else offen, g.laeuft("proxy"), gelesen.ergebnisse,
                                           self._ist_neuer(g), gelesen.eintragungen, gelesen.laeuft_noch))
        finally:
            if stand.daneben:  # Das Lesen hat die Datenbank kurz gestartet; die Wahl gilt weiter.
                self._wahl_merken()
        teile = {g.nummer: g.teile for g in self._generationen()}
        # Lief ein Stand nach dem Lesen noch einmal, gilt das Gelesene nicht mehr.
        return [a if danach[a.nummer] == teile.get(a.nummer) else replace(a, ergebnisse=None, eintragungen=None) for a in angaben], Gesehen(
            tuple(teile.values()), None)

    @_nur_einer
    def gestoppte_lesen(self, neue_herkunft=lambda vorher, jetzt: None) -> Gelesen:
        """Für die gestoppte Web-Version, vor der Rückfrage zum Löschen. Nichts gelesen wird, wenn etwas läuft, es mehrere Stände gibt oder dort
        noch nie jemand etwas eintragen konnte. `neue_herkunft(vorher, jetzt)`: siehe `Generation.herkunft`, sie ändert sich dabei."""
        stand = self.stand()
        g = stand.generation
        if g is None or stand.behalten or stand.irgendetwas_laeuft or not g.lief_schon or g.volume is None or "db" not in g.container:
            return Gelesen()
        self.melden("Die Datenbank wird kurz gestartet, um sie mit deiner Termin-Datei zu vergleichen…")
        return self._lesen_und_stoppen(g, neue_herkunft)

    def _lesen_und_stoppen(self, g: Generation, neue_herkunft=lambda vorher, jetzt: None) -> Gelesen:
        """Startet, wenn nötig, nur die Datenbank, damit niemand etwas eintragen kann. Danach steht sie wieder, auch nach Fehler oder Abbruch;
        sonst steht es im Ergebnis, nach einem Abbruch wirft es DatenbankLaeuftNoch. Lief währenddessen auch anderes, gilt nichts als gelesen."""
        if g.laeuft("db") or "db" not in g.container:
            return Gelesen(*self._kurz_lesen(g), (g.teile,))
        fehler, ergebnisse, eintragungen = None, None, None
        try:
            ergebnisse, eintragungen = self._kurz_lesen(g)
        except Exception as exc:  # erst stoppen, dann weitergeben
            fehler = exc
        for _versuch in range(2):  # tut nichts, wenn sie schon steht
            with suppress(ContainerFehler):
                self._stoppen([g.container["db"]["Id"]])
        try:
            alle = self._stets(self._generationen)
        except ContainerFehler:
            alle = None
        danach = next((x for x in alle or () if x.nummer == g.nummer), None)
        laeuft_noch = alle is None or danach is not None and danach.laeuft("db")
        unberuehrt = danach is not None and not any(danach.laeuft(r) for r in ("web", "proxy")) and all(
            danach.container.get(r, {}).get("State") == g.container.get(r, {}).get("State") for r in ("web", "proxy"))
        if unberuehrt and not laeuft_noch:
            neue_herkunft(g.herkunft, danach.herkunft)
        if fehler is not None:
            if laeuft_noch and isinstance(fehler, Abgebrochen):
                raise DatenbankLaeuftNoch(f"Abgebrochen. {DATENBANK_LAEUFT}") from fehler
            raise fehler
        teile = tuple(x.teile for x in alle or ())
        return Gelesen(ergebnisse, eintragungen, teile, laeuft_noch) if unberuehrt else Gelesen(None, None, teile, laeuft_noch)

    def _kurz_lesen(self, g: Generation) -> tuple[tuple[str, list[TerminStand]] | None, dict[str, list[Eintragung]] | None]:
        """(Ergebnisse, Eintragungen); None, was sich nicht lesen ließ. Nur für `_lesen_und_stoppen`, das die Datenbank auf jeden Fall stoppt."""
        db = g.container.get("db")
        if db is None or g.volume is None:
            return None, None
        eintragungen = None
        try:
            if not g.laeuft("db"):
                self.podman.lauf("start", db["Id"], zeitgrenze=120, was="Starten")
                self._warten_gesund(db["Id"], self._WAS["db"])
            gelesen = self._datenbank_lesen(db["Id"])
            try:
                eintragungen = passende_eintragungen(gelesen, self._eintragungen_lesen(db["Id"]))
            except Abgebrochen:
                raise
            except (ContainerFehler, ValueError, KeyError, TypeError, RecursionError):
                pass  # das sagt die Rückfrage
            if not g.laeuft("db"):
                self._stoppen([db["Id"]])
        except Abgebrochen:
            raise
        except (ContainerFehler, ValueError, KeyError):
            return None, None  # nicht lesbar, das sagt die Rückfrage
        return gelesen, eintragungen

    def _unveraendert(self, gesehen: Gesehen) -> Stand:
        stand = self.stand()
        if not stand.behalten or tuple(g.teile for g in self._generationen()) != gesehen.teile:
            raise Geaendert("Seit der Rückfrage hat sich etwas geändert. Es wurde nichts gelöscht.")
        return stand

    @_nur_einer
    def stand_nehmen(self, nummer: int, gesehen: Gesehen) -> None:
        """Mit diesem Stand geht es weiter; der andere bleibt gestoppt und vollständig liegen. Ist es nicht der geltende oder passt
        seine Version nicht, läuft er als neue Generation mit einer Kopie seiner Daten."""
        stand = self._unveraendert(gesehen)
        if stand.generation.nummer == nummer and stand.aktuell:
            self.starten(gewaehlt=nummer)
        else:
            self.aktualisieren(von=nummer)

    @_nur_einer
    def stand_loeschen(self, nummer: int, gesehen: Gesehen) -> None:
        """Löscht einen von mehreren Ständen samt Daten, nur nach ausdrücklicher Entscheidung und nie den, der gerade offen ist."""
        stand = self._unveraendert(gesehen)
        g = next((g for g in [stand.generation, *stand.behalten] if g.nummer == nummer), None)
        if g is None:
            raise Geaendert("Diesen Stand gibt es nicht mehr. Es wurde nichts gelöscht.")
        if g.laeuft("proxy"):
            raise ContainerFehler("Dieser Stand läuft gerade. Bitte zuerst stoppen oder mit dem anderen weiterarbeiten.")
        self.melden("Der Stand wird gelöscht…")
        self._generation_entfernen(g)
        if stand.daneben and g is not stand.generation:
            self._wahl_merken()

    # --- Administrator ---------------------------------------------------------------------------

    #: Läuft im Web-Container mit dessen eigener Datenbankschicht; Auftrag, Name und Passwort kommen über die Standardeingabe.
    _ADMIN = (
        "import json, os, sys\n"
        "import db\n"
        "d = json.load(sys.stdin)\n"
        "pw = open(os.environ['SHS_POSTGRES_PASSWORD_FILE'], encoding='utf-8').read().strip()\n"
        "c = db.verbinde_postgres_server(os.environ['SHS_POSTGRES_DSN'], pw)\n"
        "if d['tun'] == 'anlegen':\n"
        "    a = db.admin_einrichten(c, d['name'], d['passwort'])\n"
        "elif d['tun'] == 'passwort':\n"
        "    a = db.admin_passwort_setzen(c, d['name'], d['passwort'])\n"
        "else:\n"
        "    a = [[b['benutzername'], b['ist_admin']] for b in db.liste_benutzer(c)]\n"
        "print(json.dumps(a))\n"
        "c.close()\n")

    def _admin(self, tun: str, art: type, **daten):
        g = self.stand().generation
        if g is None or not g.laeuft("web"):
            raise ContainerFehler("Die Web-Version läuft nicht.")
        antwort = self.podman.lauf("exec", "-i", g.container["web"]["Id"], "python", "-c", self._ADMIN, pruefen=False,
                                   eingabe=json.dumps({"tun": tun, **daten}).encode("ascii"), was="Administrator")
        try:
            ergebnis = json.loads(antwort.text) if antwort.code == 0 else None
        except ValueError:
            ergebnis = None
        # Den Fehlertext von Python nicht zeigen: Er könnte Eingaben enthalten.
        if not isinstance(ergebnis, art):
            raise ContainerFehler("Das Administrator-Konto ließ sich nicht prüfen oder ändern. Bitte die Web-Version stoppen, "
                                  "wieder starten und es noch einmal versuchen.")
        return ergebnis

    def konten(self) -> tuple[list[str], int]:
        """(Namen der Administratoren, Zahl der übrigen Zugänge)"""
        alle = self._admin("liste", list)
        return [str(name) for name, admin in alle if admin], sum(not admin for _name, admin in alle)

    def administratoren(self) -> list[str]:
        return self.konten()[0]

    def admin_anlegen(self, name: str, passwort: str) -> bool:
        """False, wenn es inzwischen schon einen gibt (dann wurde nichts geändert)."""
        return self._admin("anlegen", bool, name=name.strip(), passwort=passwort)

    @_nur_einer
    def admin_passwort_setzen(self, name: str, passwort: str) -> None:
        """Neues Passwort für ein vorhandenes Administrator-Konto (Marco 25.12.2026). Legt nie ein Konto an und macht keines zum
        Administrator. Nur im eigenen Container mit passender Version und geprüftem Zertifikat."""
        stand = self.stand()
        if stand.konflikt:
            raise ZweiStaende()
        if not stand.aktuell:
            raise ContainerFehler("Die Web-Version passt nicht zum Programm. Bitte zuerst „Aktualisieren…“ wählen.")
        self.fingerabdruck_pruefen()
        self.melden("Das neue Passwort wird gesetzt…")
        if not self._admin("passwort", bool, name=name, passwort=passwort):
            raise ContainerFehler(f"Das Administrator-Konto „{name}“ gibt es nicht mehr. Es wurde nichts geändert.")

    # --- Ergebnisse geholt? ----------------------------------------------------------------------

    #: Ein einziger psql-Aufruf (jeder kostet fast eine Sekunde): erst die Kennung, dann je Termin eine Zeile JSON.
    #: Beim Veröffentlichen entsteht für jeden Teilnehmer eine leere Ergebnis-Zeile; gezählt wird nur, wo etwas eingetragen ist.
    #: Die Kennung bleibt beim Aktualisieren gleich und ist nach Löschen und Neuanlegen eine andere. %I/%L maskieren.
    #: Ganz am Schluss die Zahl der Termine: Fehlt diese Zeile oder stimmt sie nicht, ist die Antwort unvollständig und gilt nicht. Beides
    #: kommt aus demselben Augenblick (REPEATABLE READ), auch wenn gerade jemand veröffentlicht.
    _STAND_SQL = """
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT system_identifier FROM pg_control_system();
SELECT to_regclass('public.termin_registry') IS NOT NULL AS da \\gset
\\if :da
SELECT format($q$
  SELECT json_build_object('schema', %1$L, 'erstellt', %3$L, 'verein', v.verein, 'ort', v.ort, 'datum', v.datum,
    'summe', md5((SELECT coalesce(string_agg(e::text, '|' ORDER BY e.teilnehmer_id), '') FROM %1$I.ergebnisse e) || w.text),
    'web', w.anzahl, 'letzte', w.letzte, 'ergebnisse', (SELECT count(*) FROM %1$I.ergebnisse e
      WHERE EXISTS (SELECT 1 FROM jsonb_each_text(to_jsonb(e) - 'teilnehmer_id') j
        WHERE j.value <> '' AND NOT (j.key IN ('disqualifiziert', 'abbruch', 'stechen_sieger') AND j.value = '0'))))
  FROM (%2$s) w LEFT JOIN %1$I.veranstaltung v ON v.id = 1;$q$, schema_name,
  CASE WHEN to_regclass(format('%I.web_aenderungen', schema_name)) IS NULL THEN $q$SELECT -1 AS anzahl, '' AS letzte, '' AS text$q$
  ELSE format($q$SELECT count(*) AS anzahl, coalesce(max(a.zeitpunkt), '') AS letzte, coalesce(string_agg(a::text, '|' ORDER BY a.teilnehmer_id, a.bereich), '') AS text
    FROM %I.web_aenderungen a$q$, schema_name) END,
  to_char(erstellt_am AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'))
FROM public.termin_registry ORDER BY id \\gexec
SELECT json_build_object('ende', count(*)) FROM public.termin_registry;
\\else
SELECT json_build_object('ende', 0);
\\endif
COMMIT;
"""

    #: Was die Richter eingetragen haben, je Teilnehmer eine Zeile JSON. Eine ältere Web-Version merkt sich nicht, was im Web eingetragen
    #: wurde: Dann kommen alle. Nach jedem Termin steht die Zahl seiner Zeilen (0: niemand gemeldet), ganz am Schluss die der Termine; so fällt
    #: auf, wenn etwas fehlt, siehe `_STAND_SQL`. psql führt je Termin beide Spalten nacheinander aus.
    _EINTRAGUNGEN_SQL = """
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT to_regclass('public.termin_registry') IS NOT NULL AS da \\gset
\\if :da
SELECT format($q$
  SELECT json_build_object('schema', %1$L, 'nummer', t.startnummer, 'nachname', t.nachname, 'vorname', t.vorname, 'ergebnis', to_jsonb(e),
    'richter', %2$s)
  FROM %1$I.ergebnisse e JOIN %1$I.teilnehmer t ON t.id = e.teilnehmer_id ORDER BY t.startnummer NULLS LAST, t.nachname;$q$, schema_name,
  CASE WHEN to_regclass(format('%I.web_aenderungen', schema_name)) IS NULL THEN 'true'
  ELSE format('e.teilnehmer_id IN (SELECT a.teilnehmer_id FROM %I.web_aenderungen a)', schema_name) END),
  format($q$
  SELECT json_build_object('schema', %1$L, 'anzahl', count(*)) FROM %1$I.ergebnisse e JOIN %1$I.teilnehmer t ON t.id = e.teilnehmer_id;$q$, schema_name)
FROM public.termin_registry ORDER BY id \\gexec
SELECT json_build_object('ende', count(*)) FROM public.termin_registry;
\\else
SELECT json_build_object('ende', 0);
\\endif
COMMIT;
"""

    def eintragungen(self, gruppe: AlteGruppe | None = None) -> dict[str, list[Eintragung]] | None:
        """Was in der Web-Version eingetragen ist, je Termin (auch ohne Eintragung), für die Rückfrage vor dem Löschen; None, wenn die Datenbank
        nicht läuft. Wirft bei einer unvollständigen Antwort."""
        cid = self._datenbank_id(gruppe)
        if cid is None:
            return None
        return self._eintragungen_lesen(cid, *((gruppe.db_benutzer, gruppe.db_name) if gruppe else ()))

    def _eintragungen_lesen(self, cid: str, benutzer: str = "shs", name: str = "shs") -> dict[str, list[Eintragung]]:
        antwort = self.podman.lauf(
            "exec", "-i", cid, "psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-U", benutzer, "-d", name,
            eingabe=self._EINTRAGUNGEN_SQL.encode("utf-8"), zeitgrenze=30, was="Eintragungen lesen").text
        je_termin: dict[str, list[Eintragung]] = {}
        anzahl: dict[str, int] = {}
        zeilen = _bis_zum_ende(list(map(json.loads, filter(None, map(str.strip, antwort.split("\n"))))))
        for zeile in zeilen[0]:
            if not isinstance(zeile, dict) or str(zeile["schema"]) in anzahl:
                raise ValueError("unerwartete Antwort")
            if "anzahl" in zeile:
                anzahl[str(zeile["schema"])] = zeile["anzahl"]
                continue
            if not isinstance(zeile["ergebnis"], dict):
                raise ValueError("unerwartete Antwort")
            je_termin.setdefault(str(zeile["schema"]), []).append(Eintragung(
                zeile["nummer"], str(zeile["nachname"] or ""), str(zeile["vorname"] or ""), zeile["ergebnis"],
                zeile.get("richter") is not False))
        if len(anzahl) != zeilen[1] or {s: len(e) for s, e in je_termin.items()} != {s: n for s, n in anzahl.items() if n != 0}:
            raise ValueError("unvollständige Antwort")
        return {s: je_termin.get(s, []) for s in anzahl}

    def ergebnis_stand(self, gruppe: AlteGruppe | None = None) -> tuple[str, list[TerminStand]] | None:
        """(Kennung der Datenbank, Termine mit Prüfsumme ihrer Ergebnisse); None, wenn die Datenbank nicht läuft oder ihre Antwort unvollständig
        ist."""
        benutzer, name = (gruppe.db_benutzer, gruppe.db_name) if gruppe else ("shs", "shs")
        cid = self._datenbank_id(gruppe)
        return self._datenbank_lesen(cid, benutzer, name) if cid is not None else None

    def _datenbank_id(self, gruppe: AlteGruppe | None) -> str | None:
        """Die laufende Datenbank; None, wenn keine läuft."""
        if gruppe is None:
            zeilen = self.podman.lauf("ps", "--no-trunc", "--filter", self._filter(), "--filter", "label=rolle=db", "--format",
                                      "{{.ID}} {{.Names}}", zeitgrenze=20, was="Zustand lesen").text.splitlines()
            laufend = [z.split()[0] for z in zeilen if re.search(rf" {re.escape(self.rahmen.vorsatz)}-g\d+-db$", z.rstrip())]
            return laufend[0] if len(laufend) == 1 else None
        gefunden = self._inspect("container", gruppe.id("db")) if gruppe.id("db") else []
        return gruppe.id("db") if _laeuft(gefunden) else None

    def _datenbank_lesen(self, cid: str, benutzer: str = "shs", name: str = "shs") -> tuple[str, list[TerminStand]] | None:
        zeilen = self.podman.lauf(
            "exec", "-i", cid, "psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-U", benutzer, "-d", name,
            eingabe=self._STAND_SQL.encode("utf-8"), zeitgrenze=30, was="Stand der Ergebnisse lesen").text.split("\n")  # wie in `eintragungen`
        if not zeilen[0].strip().isdigit():
            return None
        termine = []
        try:
            gelesen, anzahl = _bis_zum_ende(list(map(json.loads, filter(None, map(str.strip, zeilen[1:])))))
            if len({z["schema"] for z in gelesen}) != anzahl or len(gelesen) != anzahl:
                return None
            for zeile in gelesen:
                titel = termin_titel(zeile.get("verein"), zeile.get("ort"), zeile.get("datum")) or _einzeilig(zeile["schema"])
                termine.append(TerminStand(zeile["schema"], titel, zeile["summe"],
                                           int(zeile["web"]), int(zeile.get("ergebnisse", -1)), str(zeile.get("letzte") or ""),
                                           self._kennung_des_termins(zeile["schema"], zeile.get("erstellt"))))
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):  # auch null statt einer Zahl
            return None
        return zeilen[0].strip(), termine

    @staticmethod
    def _kennung_des_termins(schema: str, erstellt: str | None) -> str:
        """Dieselbe Kennung, die der Web-Server für diesen Termin nennt."""
        if not erstellt:
            return ""
        zeit = datetime.fromisoformat(erstellt).replace(tzinfo=timezone.utc)
        return termin_kennung(SimpleNamespace(schema_name=schema, erstellt_am=zeit))

    # --- Alte, mit Compose eingerichtete Container -----------------------------------------------

    _ALT_IMAGES = {"db": {"docker.io/library/postgres"}, "web": {WEB_IMAGE_NAME}, "proxy": {"docker.io/library/caddy"}}

    @staticmethod
    def _projekt(eintrag: dict) -> str:
        labels = _labels(eintrag)
        werte = {labels[k] for k in ("io.podman.compose.project", "com.docker.compose.project") if labels.get(k)}
        return werte.pop() if len(werte) == 1 else ""

    def alte_gruppen(self) -> list[AlteGruppe]:
        """Nur Compose-Projekte, in denen JEDER Container nach Dienstname und Image zur SHS-Anleitung passt und der
        Web-Dienst das SHS-Image benutzt. Im Zweifel erscheint ein Projekt nicht. Ausnahme: der Rest eines Löschens, also nur noch
        die Datenbank oder nur noch der Datenträger „shs_postgres_daten“ aus unserer compose.yaml."""
        ids = self.podman.lauf("ps", "-a", "--no-trunc", "--format", "{{.ID}}", was="Container suchen").text.split()
        alle = self._inspect("container", *ids)
        projekte: dict[str, list[dict]] = {}
        for c in alle:
            if self._projekt(c) and not self._ist_eigen(c):
                projekte.setdefault(self._projekt(c), []).append(c)
        gruppen = []
        for projekt, container in sorted(projekte.items()):
            rollen = {}
            for c in container:
                labels = _labels(c)
                rolle = labels.get("io.podman.compose.service") or labels.get("com.docker.compose.service") or ""
                if _image_name(str(c.get("ImageName") or "")) not in self._ALT_IMAGES.get(rolle, ()) or rolle in rollen:
                    break
                rollen[rolle] = c
            else:
                rest = f"{projekt}_shs_postgres_daten"
                if "web" in rollen or set(rollen) == {"db"} and any(m.get("Name") == rest for m in rollen["db"].get("Mounts") or []):
                    gruppen.append(self._gruppe(projekt, rollen, alle))
        return sorted(gruppen + self._alte_daten(alle), key=lambda g: g.projekt)

    def _alte_daten(self, alle: list[dict]) -> list[AlteGruppe]:
        """Datenträger, zu denen es keinen Container mehr gibt. Sie enthalten Personendaten und dürfen nicht unbemerkt bleiben."""
        ende = "_shs_postgres_daten"
        namen = self.podman.lauf("volume", "ls", "--format", "{{.Name}}", was="Datenträger suchen").text.split()
        projekte = {n: n.removesuffix(ende) for n in namen if n.endswith(ende)}
        benutzt = {str(m.get("Name")) for c in alle for m in c.get("Mounts") or []}
        benutzt |= {n for c in alle for n in (c.get("NetworkSettings") or {}).get("Networks") or {}}
        vergeben = {self._projekt(c) for c in alle}
        gruppen = []
        for v in self._inspect("volume", *(n for n, p in projekte.items() if n not in benutzt and p not in vergeben)):
            projekt = projekte.get(_name(v), "")
            if projekt and self._projekt(v) == projekt:
                netz = self._inspect("network", f"{projekt}_default")
                gruppen.append(AlteGruppe(projekt, (), (_name(v),), tuple(
                    _name(n) for n in netz if self._projekt(n) == projekt and _name(n) not in benutzt),
                                          erstellt=str(v.get("CreatedAt", ""))[:10]))
        return gruppen

    def _gruppe(self, projekt: str, rollen: dict[str, dict], alle: list[dict]) -> AlteGruppe:
        eigene_ids = {c["Id"] for c in rollen.values()}

        def nur_hier(name: str, feld) -> bool:
            return not any(name in feld(c) for c in alle if c["Id"] not in eigene_ids)

        def datentraeger(c: dict) -> set[str]:
            return {str(m.get("Name")) for m in c.get("Mounts") or [] if m.get("Type") == "volume" and m.get("Name")}

        def netze(c: dict) -> set[str]:
            return set((c.get("NetworkSettings") or {}).get("Networks") or {})

        def passend(art: str, feld) -> tuple[str, ...]:
            namen = sorted({n for c in rollen.values() for n in feld(c) if nur_hier(n, feld)})
            gefunden = self._inspect(art, *namen)
            return tuple(sorted(_name(o) for o in gefunden if self._projekt(o) == projekt))

        umgebung = dict(e.split("=", 1) for e in ((rollen.get("db") or {}).get("Config") or {}).get("Env") or [] if "=" in e)
        haupt = rollen.get("web") or rollen["db"]
        eingang = ((rollen.get("proxy") or haupt).get("HostConfig") or {}).get("PortBindings") or {}
        ports = [str(b.get("HostPort")) for innen, liste in eingang.items() if innen in ("8443/tcp", "5000/tcp") for b in liste or []]
        return AlteGruppe(
            projekt=projekt,
            container=tuple((r, rollen[r]["Id"], str(rollen[r].get("Name", ""))) for r in ROLLEN if r in rollen),
            volumes=passend("volume", datentraeger), netze=passend("network", netze),
            db_benutzer=umgebung.get("POSTGRES_USER", "shs"), db_name=umgebung.get("POSTGRES_DB", "shs"),
            ordner=str(_labels(haupt).get("com.docker.compose.project.working_dir", "")), erstellt=str(haupt.get("Created", ""))[:10],
            version=(re.search(r":(\d+\.\d+\.\d+)(@|$)", str(haupt.get("ImageName") or "") if "web" in rollen else "") or ("", ""))[1],
            port=int(ports[0]) if ports and ports[0].isdigit() else 0)

    def alte_laeuft(self, gruppe: AlteGruppe) -> bool:
        return _laeuft(self._inspect("container", *(i for _, i, _ in gruppe.container)))

    def alte_mit_zertifikat(self, fingerabdruck: str) -> AlteGruppe | None:
        """Der alte Container, dessen eigener Eingang läuft und sich auf diesem Rechner mit genau diesem Zertifikat meldet. None auch,
        wenn mehrere passen: Dann ist unklar, welcher antwortet."""
        treffer = []
        for gruppe in self.alte_gruppen():
            eingang = gruppe.id("proxy") or gruppe.id("web")
            if gruppe.port and fingerabdruck and eingang and _laeuft(self._inspect("container", eingang)):
                try:
                    if web_sync.hole_fingerabdruck(f"https://127.0.0.1:{gruppe.port}", 5) == fingerabdruck:
                        treffer.append(gruppe)
                except web_sync.WebFehler:
                    pass
        return treffer[0] if len(treffer) == 1 else None

    def _gehoert(self, gruppe: AlteGruppe):
        return lambda eintrag: self._projekt(eintrag) == gruppe.projekt

    def _bestaetigen(self, gruppe: AlteGruppe) -> None:
        """Unmittelbar vor jeder Änderung: Ist es noch genau die Gruppe, die der Nutzer gesehen hat?"""
        if gruppe not in self.alte_gruppen():
            raise ContainerFehler("Der alte Container hat sich inzwischen geändert. Bitte neu prüfen und noch einmal wählen.")

    @_nur_einer
    def alte_starten(self, gruppe: AlteGruppe) -> None:
        self._bestaetigen(gruppe)
        gestartet = []
        try:
            for rolle, cid, _name in gruppe.container:
                if _laeuft(self._inspect("container", cid)):
                    continue
                self.melden(f"{self._WAS[rolle]} des alten Containers wird gestartet…")
                gestartet.append(cid)
                self.podman.lauf("start", cid, zeitgrenze=120, was="Starten")
                if rolle != "proxy":
                    self._warten_gesund(cid, self._WAS[rolle])
        except ContainerFehler:
            self._stoppen(list(reversed(gestartet)), self._gehoert(gruppe))
            raise

    @_nur_einer
    def alte_stoppen(self, gruppe: AlteGruppe) -> None:
        self._bestaetigen(gruppe)
        self.melden("Der alte Container wird gestoppt…")
        self._stoppen([i for _, i, _ in reversed(gruppe.container)], self._gehoert(gruppe))

    @_nur_einer
    def alte_loeschen(self, gruppe: AlteGruppe, mit_daten: bool, gesehen: Gesehen | None = None) -> None:
        self._bestaetigen(gruppe)
        self._vergleichen(gesehen, gruppe)
        self.melden("Der alte Container wird gelöscht…")

        def arbeit() -> None:
            self._stoppen([i for _, i, _ in reversed(gruppe.container)], self._gehoert(gruppe))
            # Umgekehrt zum Starten: Compose verknüpft die Container (--requires), Podman löscht sie nur in dieser Reihenfolge.
            for rolle in ("proxy", "web", "db", "daten", "netz"):
                if rolle in ("daten", "netz"):
                    art, namen = ("network", gruppe.netze) if rolle == "netz" else ("volume", gruppe.volumes if mit_daten else ())
                    for name in namen:
                        # Ohne --force: Was inzwischen ein anderer Container benutzt, löscht Podman nicht.
                        if any(map(self._gehoert(gruppe), self._inspect(art, name))):
                            self.podman.lauf(art, "rm", name, was=f"„{name}“ löschen")
                    continue
                cid = gruppe.id(rolle)
                gefunden = self._inspect("container", cid) if cid else []
                if gefunden and self._projekt(gefunden[0]) == gruppe.projekt:
                    self.podman.lauf("rm", cid, was="Löschen")

        self._stets(arbeit)


def _bis_zum_ende(zeilen: list) -> tuple[list, int]:
    """(Zeilen ohne die letzte, Zahl der Termine aus der letzten). Wirft ValueError, wenn die Schlusszeile fehlt: Dann ist die Antwort der
    Datenbank abgerissen, auch wenn der Befehl keinen Fehler meldete."""
    ende = zeilen[-1].get("ende") if zeilen and isinstance(zeilen[-1], dict) else None
    if type(ende) is not int:
        raise ValueError("unvollständige Antwort")
    return zeilen[:-1], ende


def passende_eintragungen(stand: tuple[str, list[TerminStand]] | None, eintragungen: dict[str, list[Eintragung]] | None):
    """Die Eintragungen, wenn sie genau die Termine dieses Stands nennen; sonst None, denn dann fehlt in einer der beiden Antworten etwas."""
    return eintragungen if stand is not None and eintragungen is not None and {t.schema for t in stand[1]} == set(eintragungen) else None


def offene_ergebnisse(stand: tuple[str, list[TerminStand]] | None, gemerkt, belegt=lambda _kennung, _schema: True) -> tuple[list[str], list[str]]:
    """(sicher nicht geholt, unklar) als Titel. `gemerkt(kennung, schema)` liefert die Prüfsumme vom letzten Veröffentlichen
    oder vollständigen Holen, sonst None; `belegt(kennung, schema)`, ob dieser Stand noch in der Termin-Datei steht. Ohne
    Datenbankstand ist alles unklar (Eintrag „“)."""
    if stand is None:
        return [], [""]
    kennung, termine = stand
    offen, unklar = [], []
    for t in termine:
        summe = gemerkt(kennung, t.schema)
        if summe is None:
            # Nie etwas im Web eingetragen: Es gibt nichts zu holen. -1 = alter Server ohne diese Angabe.
            if t.web_aenderungen != 0:
                unklar.append(t.titel)
        elif summe != t.pruefsumme:
            offen.append(t.titel)
        # Auch Ergebnisse, die schon beim Veröffentlichen darin waren, fehlen jetzt vielleicht in der Datei.
        elif (t.web_aenderungen or t.ergebnisse) and not belegt(kennung, t.schema):
            unklar.append(t.titel)
    return offen, unklar
