"""
Podman und andere Programme aufrufen (Container-Verwaltung für die Web-Version, nur Windows, seit 25.12.2026).
Ohne Qt. Aufrufe immer als Argumentliste (nie shell=True), mit Zeitgrenze, abbrechbar und ohne Konsolenfenster.
Geheimnisse gehen ausschließlich über die Standardeingabe hinein, nie als Argument; Fehlertexte nennen deshalb
nur die letzte Zeile des Programms, nie die Eingabe.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from typing import NamedTuple

#: Kleinste unterstützte Podman-Version (Labels an Secrets, `healthcheck run`).
PODMAN_MINDESTENS = (5, 0)
_KEIN_FENSTER = 0x08000000  # CREATE_NO_WINDOW
#: Lenkten sonst alle Befehle auf einen fremden Rechner.
_UMGEBUNG_OHNE = ("CONTAINER_HOST", "CONTAINER_CONNECTION", "CONTAINER_SSHKEY", "DOCKER_HOST")


class ContainerFehler(Exception):
    """Erwartbarer Fehler; `meldung` ist ein fertiger deutscher Text ohne Geheimnisse."""

    def __init__(self, meldung: str):
        super().__init__(meldung)
        self.meldung = meldung


class Abgebrochen(ContainerFehler):
    def __init__(self):
        super().__init__("Der Vorgang wurde abgebrochen.")


class Zeitueberschreitung(ContainerFehler):
    pass


class LadeFehler(ContainerFehler):
    """Das passende Image war nicht zu bekommen. Später erneut versuchen, nie eine andere Version nehmen."""


class Rueckgabe(NamedTuple):
    code: int
    roh: bytes
    fehler: str

    @property
    def text(self) -> str:
        return text_aus(self.roh)


def text_aus(roh: bytes) -> str:
    """Ausgabe lesen: wsl.exe schreibt UTF-16 ohne Kennung, winget und Podman UTF-8, ältere Programme die OEM-Codepage."""
    if roh.startswith(b"\xef\xbb\xbf"):
        roh = roh[3:]
    if roh.startswith(b"\xff\xfe") or roh.count(b"\0") > len(roh) // 4:
        return roh.decode("utf-16-le", "replace").lstrip("\ufeff")
    try:
        return roh.decode("utf-8")
    except UnicodeDecodeError:
        return roh.decode("oem" if sys.platform == "win32" else "latin-1", "replace")


def systemordner() -> str:
    """Der Windows-Systemordner aus der Systemfunktion, nicht aus einer veränderbaren Umgebungsvariable."""
    if sys.platform != "win32":
        return "/"
    import ctypes

    puffer = ctypes.create_unicode_buffer(260)
    if not ctypes.windll.kernel32.GetSystemDirectoryW(puffer, 260):
        raise ContainerFehler("Der Windows-Systemordner ließ sich nicht ermitteln.")
    return puffer.value


def _umgebung() -> dict[str, str]:
    umgebung = {k: v for k, v in os.environ.items() if k.upper() not in _UMGEBUNG_OHNE}
    umgebung["WSL_UTF8"] = "1"
    return umgebung


def programm_starten(args: list[str], *, eingabe: bytes | None = None, zeitgrenze: float = 30,
                     abbruch: threading.Event | None = None) -> Rueckgabe:
    """Startet `args` (args[0] ist ein absoluter Pfad) und wartet. Bei Abbruch oder Zeitüberschreitung wird nur dieser
    eine Prozess beendet."""
    if not os.path.isabs(args[0]):
        raise ValueError("Programme nur mit vollem Pfad starten")
    try:
        prozess = subprocess.Popen(
            args, stdin=subprocess.DEVNULL if eingabe is None else subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=_umgebung(), cwd=systemordner(), creationflags=_KEIN_FENSTER if sys.platform == "win32" else 0)
    except OSError as exc:
        raise ContainerFehler(
            f"„{os.path.basename(args[0])}“ ließ sich nicht starten ({exc.strerror or type(exc).__name__}).") from None
    teile: dict[str, bytes] = {"aus": b"", "fehler": b""}

    def lesen(name: str, strom) -> None:
        with strom:
            teile[name] = strom.read()

    def schreiben() -> None:
        try:
            with prozess.stdin:
                prozess.stdin.write(eingabe)
        except OSError:
            pass  # das Programm hat sich vorher beendet, sein Fehlertext sagt warum

    faeden = [threading.Thread(target=lesen, args=("fehler", prozess.stderr), daemon=True),
              threading.Thread(target=lesen, args=("aus", prozess.stdout), daemon=True)]
    if eingabe is not None:
        faeden.append(threading.Thread(target=schreiben, daemon=True))
    for faden in faeden:
        faden.start()
    ende = time.monotonic() + zeitgrenze
    while True:
        try:
            prozess.wait(0.1)
            break
        except subprocess.TimeoutExpired:
            pass
        abgebrochen = abbruch is not None and abbruch.is_set()
        if abgebrochen or time.monotonic() > ende:
            prozess.kill()
            try:
                prozess.wait(5)
            except subprocess.TimeoutExpired:
                pass
            if abgebrochen:
                raise Abgebrochen()
            raise Zeitueberschreitung(
                f"„{os.path.basename(args[0])}“ hat nicht rechtzeitig geantwortet. Bitte gleich noch einmal versuchen.")
    for faden in faeden:
        faden.join(5)
    return Rueckgabe(prozess.returncode, teile["aus"], text_aus(teile["fehler"]))


# --- Podman ------------------------------------------------------------------------------------------

def _pfad_ordner() -> list[str]:
    """Ordner aus PATH, frisch aus der Registry: Nach einer Installation kennt das laufende Programm den neuen
    Eintrag noch nicht. Nur absolute Ordner, nie der aktuelle."""
    texte = [os.environ.get("PATH", "")]
    if sys.platform == "win32":
        import winreg

        for wurzel, schluessel in (
                (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                (winreg.HKEY_CURRENT_USER, "Environment")):
            try:
                with winreg.OpenKey(wurzel, schluessel) as offen:
                    texte.append(os.path.expandvars(str(winreg.QueryValueEx(offen, "Path")[0])))
            except OSError:
                pass
    ordner = [o.strip().strip('"') for text in texte for o in text.split(os.pathsep)]
    return [o for o in dict.fromkeys(ordner) if o and os.path.isabs(o)]


def podman_finden() -> str | None:
    kandidaten = []
    for variable, *teile in (("ProgramFiles", "RedHat", "Podman"), ("LOCALAPPDATA", "Programs", "Podman"),
                             ("LOCALAPPDATA", "Programs", "RedHat", "Podman")):
        basis = os.environ.get(variable, "")
        if os.path.isabs(basis):
            kandidaten.append(os.path.join(basis, *teile))
    for ordner in kandidaten + _pfad_ordner():
        pfad = os.path.join(ordner, "podman.exe" if sys.platform == "win32" else "podman")
        if os.path.isfile(pfad):
            return pfad
    return None


def version_aus(text: str) -> tuple[int, int, int] | None:
    treffer = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    return (int(treffer[1]), int(treffer[2]), int(treffer[3] or 0)) if treffer else None


#: (Muster im Fehlertext, Meldung); das erste passende gilt.
_FEHLERTEXTE = (
    (r"address already in use|port is already allocated|bind: ",
     "Ein anderes Programm oder ein alter SHS-Container benutzt den nötigen Anschluss (Port) schon."),
    (r"no space left|not enough space", "Der Speicherplatz reicht nicht aus. Bitte Platz schaffen und erneut versuchen."),
    (r"manifest unknown|name unknown|requested access to the resource is denied",
     "Die Web-Version zu dieser Programmversion ist im Internet nicht zu finden. Bitte unter „Einstellungen“ nach "
     "Updates suchen."),
    (r"cannot connect to podman|unable to connect to podman|connection refused.*podman|machine.*not running",
     "Podman antwortet nicht. Die Podman-Maschine läuft vermutlich nicht."),
    (r"no such host|dial tcp|i/o timeout|tls handshake|network is unreachable|connection reset|unexpected eof",
     "Keine Verbindung zum Internet, oder sie ist abgebrochen. Zum Laden wird das Internet gebraucht; schon Geladenes "
     "bleibt erhalten."),
    (r"only one vm can be active|already running",
     "Es läuft schon eine andere Podman-Maschine. Das Programm beendet sie nicht; bitte in Podman Desktop nachsehen."),
)


def fehlermeldung(was: str, rueckgabe: Rueckgabe) -> str:
    for muster, meldung in _FEHLERTEXTE:
        if re.search(muster, rueckgabe.fehler, re.IGNORECASE):
            return f"{was}: {meldung}"
    zeilen = [z.strip() for z in rueckgabe.fehler.splitlines() if z.strip()]
    letzte = "".join(z if z.isprintable() else " " for z in zeilen[-1])[:300] if zeilen else f"Fehlercode {rueckgabe.code}"
    return f"{was}: Podman meldet einen Fehler.\n\n{letzte}"


class Podman:
    """Aufrufe von podman.exe. `verbindung` nennt die Podman-Maschine ausdrücklich, damit eine in Podman als Vorgabe
    eingestellte Verbindung zu einem anderen Rechner nie gemeint ist."""

    def __init__(self, pfad: str, verbindung: str | None = None, abbruch: threading.Event | None = None,
                 starter=programm_starten, hoechstens: float | None = None):
        """`hoechstens`: Sekunden für ALLE Aufrufe zusammen, z. B. beim Beenden des Programms."""
        self.pfad = pfad
        self.verbindung = verbindung
        self.abbruch = abbruch
        self._starter = starter
        self._ende = None if hoechstens is None else time.monotonic() + hoechstens

    def lauf(self, *args: str, was: str = "Podman", pruefen: bool = True, zeitgrenze: float = 60,
             maschine: bool = False, abbrechbar: bool = True, **strom) -> Rueckgabe:
        """`maschine`: Befehl an podman.exe selbst (machine, system), nicht an die Maschine."""
        vorsatz = ["--connection", self.verbindung] if self.verbindung and not maschine else []
        if self._ende is not None:
            rest = self._ende - time.monotonic()
            if rest <= 0:
                raise Zeitueberschreitung("Podman hat nicht rechtzeitig geantwortet.")
            zeitgrenze = min(zeitgrenze, rest)
        ergebnis = self._starter([self.pfad, *vorsatz, *args], zeitgrenze=zeitgrenze,
                                 abbruch=self.abbruch if abbrechbar else None, **strom)
        if pruefen and ergebnis.code != 0:
            raise ContainerFehler(fehlermeldung(was, ergebnis))
        return ergebnis

    def json(self, *args: str, **kwargs):
        text = self.lauf(*args, **kwargs).text.strip()
        try:
            return json.loads(text) if text else []
        except ValueError:
            raise ContainerFehler("Die Antwort von Podman ließ sich nicht lesen.") from None

    # -- Maschine
    def version(self) -> tuple[int, int, int] | None:
        return version_aus(self.lauf("--version", maschine=True, zeitgrenze=15).text)

    def maschinen(self) -> list[dict]:
        """[{name, laeuft, standard}]; die Maschine, mit der das Programm arbeitet, zuerst."""
        liste = self.json("machine", "list", "--format", "json", maschine=True, zeitgrenze=20,
                          was="Podman-Maschine suchen") or []
        maschinen = [{"name": str(m.get("Name", "")).rstrip("*"), "laeuft": bool(m.get("Running")),
                      "standard": bool(m.get("Default"))} for m in liste]
        return sorted(maschinen, key=lambda m: not m["standard"])

    def verbinden(self, name: str) -> None:
        """Verbindung der Maschine `name`; eine mit Administratorrechten angelegte benutzt „<name>-root“."""
        liste = self.json("system", "connection", "list", "--format", "json", maschine=True, zeitgrenze=20) or []
        passend = [v for v in liste if v.get("Name") in (name, f"{name}-root")]
        passend.sort(key=lambda v: (not v.get("Default"), v.get("Name") != name))
        self.verbindung = passend[0]["Name"] if passend else name

    def maschine_anlegen(self) -> None:
        # Nicht abbrechbar: Ein mitten im Anlegen beendetes Podman ließe eine halbe Maschine zurück.
        self.lauf("machine", "init", maschine=True, zeitgrenze=5400, abbrechbar=False, was="Podman-Maschine anlegen")

    def maschine_starten(self, name: str) -> None:
        self.lauf("machine", "start", name, maschine=True, zeitgrenze=300, abbrechbar=False,
                  was="Podman-Maschine starten")
