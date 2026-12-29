"""
Voraussetzungen des Containers unter Windows (seit 25.12.2026), ohne Qt: Fakten lesen, bewerten, Fehlendes installieren und
das Vereinsnetz freigeben. `bewerten` ist eine reine Funktion über `Fakten`, damit sich jeder Zustand testen lässt.

Erhöht (mit Administratorrechten) laufen nur einzelne, hier fest stehende Befehle aus dem Windows-Systemordner:
WSL installieren sowie Firewall-Regel und Portweiterleitung setzen oder entfernen.

Portweiterleitung: Unter Windows reicht das Windows-Subsystem für Linux die Anschlüsse der Container nur an diesen Rechner selbst weiter
(gemessen 25.12.2026, auch bei `-p 0.0.0.0:…`), nie ins Netz. Für die Handys braucht es deshalb außer der
Firewall-Regel eine Weiterleitung (`netsh interface portproxy`, von Microsoft dafür vorgesehen).
"""

from __future__ import annotations

import errno
import json
import os
import shutil
import socket
import sys
import threading
import time
from dataclasses import dataclass, field, replace

from container_podman import (
    PODMAN_MINDESTENS,
    Abgebrochen,
    ContainerFehler,
    Podman,
    podman_finden,
    programm_starten,
    systemordner,
    version_aus,
)

FIREWALL_NAME = "SHS-Pruefungsprogramm Web"
WINDOWS_MINDESTENS = 19043  # Windows 10 21H1
_GB = 1024 ** 3
#: Podman-Maschine, Images und Daten brauchen beim ersten Mal rund 5 GB.
PLATZ_ERSTES_MAL = 8 * _GB
PLATZ_BETRIEB = 1 * _GB

LINK_WSL = "https://learn.microsoft.com/de-de/windows/wsl/install"
LINK_WSL_LIZENZ = "https://github.com/microsoft/WSL/blob/master/LICENSE"
LINK_PODMAN = "https://podman.io/"
LINK_PODMAN_LIZENZ = "https://github.com/containers/podman/blob/main/LICENSE"
LINK_WINGET = "https://learn.microsoft.com/de-de/windows/package-manager/winget/"


class RechteVerweigert(ContainerFehler):
    def __init__(self):
        super().__init__("Windows hat die Administratorrechte nicht erhalten. Es wurde nichts geändert.")


# --- Fakten --------------------------------------------------------------------------------------

@dataclass
class Netz:
    name: str
    kategorie: int  # 0 öffentlich, 1 privat, 2 Domäne
    adressen: list[str] = field(default_factory=list)


@dataclass
class Fakten:
    windows_build: int = 0
    arm: bool = False
    hypervisor: bool | None = None  # None: nicht feststellbar
    virtualisierung_bios: bool | None = None
    wsl: str = "fehlt"  # fehlt | alt | ok | haengt
    neustart_noetig: bool = False
    podman_pfad: str | None = None
    podman_version: tuple[int, int, int] | None = None
    podman_fehler: str = ""
    maschinen: list[dict] = field(default_factory=list)
    winget: str | None = None
    platz: int | None = None
    ram: int | None = None
    images_fehlen: int | None = None  # None: ohne laufende Maschine nicht feststellbar
    internet: bool | None = None  # None: nicht geprüft
    eigener_laeuft: bool = False
    container_unklar: bool = False  # Podman hat beim Lesen der Container nicht geantwortet
    port_lokal_frei: bool = True
    port_netz_frei: bool = True
    port_programm: str = ""  # wer einen belegten Port benutzt, wenn feststellbar
    netze: list[Netz] | None = None  # None: nicht feststellbar
    firewall: str = "fehlt"  # fehlt | ok | anders | unklar
    weiterleitung: str = "fehlt"  # fehlt | ok | fremd | gemischt (die eigene und noch eine andere) | unklar

    @property
    def podman_ok(self) -> bool:
        return self.podman_version is not None and self.podman_version[:2] >= PODMAN_MINDESTENS

    @property
    def maschine(self) -> dict | None:
        return self.maschinen[0] if self.maschinen else None

    @property
    def bereit(self) -> bool:
        """Alles da, um den Container zu laden und zu starten."""
        return self.podman_ok and bool(self.maschine and self.maschine["laeuft"])

    @property
    def podman_stumm(self) -> bool:
        """Podman ist da, aber zu alt oder ohne Antwort: Was geladen ist und wer die Ports benutzt, ist offen."""
        return self.container_unklar or bool(self.podman_pfad) and (not self.podman_ok or bool(self.podman_fehler))

    @property
    def netz_eingerichtet(self) -> bool:
        """Regel oder Weiterleitung dieses Programms ist (auch teilweise) da und lässt sich zurücknehmen. Sagt Windows nichts dazu, zählt das mit."""
        return self.firewall != "fehlt" or self.weiterleitung in ("ok", "gemischt", "unklar")

    @property
    def netz_frei(self) -> bool:
        return self.firewall == "ok" and self.weiterleitung == "ok"

    def adressen_im_netz(self) -> list[str]:
        """IPv4-Adressen dieses Rechners in privaten Netzen, für die Handys der Richter."""
        return [a for n in self.netze or [] if n.kategorie == 1 for a in n.adressen]


@dataclass(frozen=True)
class Pruefpunkt:
    kennung: str
    titel: str
    zustand: str  # ok | fehlt (hält auf) | hinweis (hält nicht auf)
    text: str
    aktion: str = ""  # wsl | wsl_neu | podman | podman_neu | maschine_anlegen | maschine_starten | netz
    schild: str = "fehlt"  # Wort im Schild, wenn der Punkt aufhält


def bewerten(f: Fakten, port_lokal: int, port_netz: int, port_weiter: int = 5446, alte_laufen: bool = False) -> list[Pruefpunkt]:
    p: list[Pruefpunkt] = []

    def punkt(kennung, titel, zustand, text, aktion="", schild="fehlt") -> None:
        p.append(Pruefpunkt(kennung, titel, zustand, text, aktion, schild))

    laeuft = f.bereit
    if f.windows_build < WINDOWS_MINDESTENS:
        punkt("windows", "Windows", "fehlt", "Diese Windows-Version ist zu alt. Nötig ist Windows 11 oder Windows 10 ab Version "
              "21H1. Bitte Windows aktualisieren.", schild="zu alt")
    elif f.arm:
        punkt("windows", "Windows", "hinweis", "Dieser Rechner hat einen ARM-Prozessor. Die Web-Version ist dafür nicht geprüft und "
              "läuft vielleicht nicht.")
    else:
        punkt("windows", "Windows", "ok", "Die Version passt.")

    # Läuft Windows schon auf dem Hypervisor, meldet die Firmware-Abfrage „aus“ – beides zählt.
    if laeuft or f.hypervisor or f.virtualisierung_bios:
        punkt("virtualisierung", "Virtualisierung", "ok", "Eingeschaltet.")
    elif f.hypervisor is None and f.virtualisierung_bios is None:
        punkt("virtualisierung", "Virtualisierung", "hinweis", "Ließ sich nicht feststellen. Startet die Podman-Maschine nicht, "
              "liegt es meist daran.")
    else:
        punkt("virtualisierung", "Virtualisierung", "fehlt", "Ausgeschaltet. Sie lässt sich nur im BIOS/UEFI des Rechners "
              "einschalten (heißt dort „Virtualization“, „VT-x“ oder „SVM“). Die Anleitung des Herstellers hilft weiter.", schild="ausgeschaltet")

    if laeuft or f.wsl == "ok":
        punkt("wsl", "Windows-Subsystem für Linux (WSL 2)", "ok", "Vorhanden.")
    elif f.neustart_noetig:
        punkt("wsl", "Windows-Subsystem für Linux (WSL 2)", "fehlt", "Installiert, aber der Rechner muss noch neu gestartet werden "
              "(Start → Ein/Aus → „Neu starten“, nicht „Herunterfahren“). Danach hier weitermachen.", schild="Neustart nötig")
    elif f.wsl == "haengt":
        punkt("wsl", "Windows-Subsystem für Linux (WSL 2)", "fehlt", "Antwortet nicht. Läuft gerade eine Prüfung, warte damit; sonst den "
              "Rechner neu starten und noch einmal prüfen.", schild="antwortet nicht")
    elif f.wsl == "alt":
        punkt("wsl", "Windows-Subsystem für Linux (WSL 2)", "fehlt", "Zu alt, es braucht eine Aktualisierung.", "wsl_neu",
              "zu alt")
    else:
        punkt("wsl", "Windows-Subsystem für Linux (WSL 2)", "fehlt", "Fehlt. Windows bringt es mit, es muss nur installiert werden.",
              "wsl")

    if f.podman_ok:
        punkt("podman", "Podman", "ok", "Version " + ".".join(map(str, f.podman_version)) + " ist installiert.")
    elif f.podman_pfad and f.podman_version:
        punkt("podman", "Podman", "fehlt", "Version " + ".".join(map(str, f.podman_version)) + " ist zu alt, nötig ist mindestens "
              + ".".join(map(str, PODMAN_MINDESTENS)) + ".", "podman_neu", "zu alt")
    elif f.podman_pfad:
        punkt("podman", "Podman", "fehlt", f"Installiert, antwortet aber nicht. {f.podman_fehler}".strip(),
              schild="antwortet nicht")
    else:
        punkt("podman", "Podman", "fehlt", "Fehlt. Das ist das kostenlose Hilfsprogramm, in dem die Web-Version läuft.", "podman")

    if f.podman_ok:
        if f.podman_fehler:
            punkt("maschine", "Podman-Maschine", "fehlt", f"Ließ sich nicht prüfen. {f.podman_fehler}", schild="unklar")
        elif f.maschine is None:
            punkt("maschine", "Podman-Maschine", "fehlt", "Noch nicht angelegt. Dabei wird etwa 1 GB geladen.", "maschine_anlegen")
        elif not f.maschine["laeuft"]:
            punkt("maschine", "Podman-Maschine", "fehlt", "Vorhanden, läuft aber nicht. „Starten“ startet sie mit.", "maschine_starten",
                  "läuft nicht")
        else:
            punkt("maschine", "Podman-Maschine", "ok", "Läuft.")

    noetig = PLATZ_BETRIEB if laeuft and f.images_fehlen == 0 else PLATZ_ERSTES_MAL
    if f.platz is None:
        punkt("platz", "Speicherplatz", "hinweis", "Ließ sich nicht feststellen.")
    else:
        frei = f"{f.platz / _GB:.0f} GB frei"
        if f.platz < PLATZ_BETRIEB:
            punkt("platz", "Speicherplatz", "fehlt", f"Nur {f.platz / _GB:.1f} GB frei. Bitte Platz schaffen.".replace(".", ",", 1),
                  schild="zu wenig")
        elif f.platz < noetig:
            punkt("platz", "Speicherplatz", "hinweis", f"{frei}. Beim ersten Mal werden etwa {PLATZ_ERSTES_MAL // _GB} GB empfohlen.")
        else:
            punkt("platz", "Speicherplatz", "ok", f"{frei}.")
    if f.ram is not None:
        knapp = f.ram < 3.5 * _GB
        punkt("ram", "Arbeitsspeicher", "hinweis" if knapp else "ok",
              f"{f.ram / _GB:.0f} GB" + (". Das ist knapp, die Web-Version kann langsam sein." if knapp else "."))

    if f.images_fehlen == 0:
        punkt("internet", "Web-Version geladen", "ok", "Alles geladen, ab jetzt geht es ohne Internet.")
    elif f.images_fehlen is None and (f.podman_stumm or f.maschine):
        punkt("internet", "Web-Version geladen", "hinweis", "Unklar. Das zeigt sich erst, wenn mit Podman alles in Ordnung ist.")
    elif f.internet is False:
        punkt("internet", "Internet", "fehlt", "Keine Verbindung. Zum Laden der Web-Version wird einmal das Internet gebraucht. Ist hier "
              "keins, genügt der Hotspot eines Handys.",
              schild="keine Verbindung")
    else:
        punkt("internet", "Web-Version geladen", "hinweis", "Noch nicht. Beim Einrichten werden noch etwa 300 MB aus dem Internet geladen, "
              "am besten schon vor dem Prüfungstag.")

    if f.eigener_laeuft or (f.port_lokal_frei and (f.port_netz_frei or f.weiterleitung == "ok")):
        punkt("port", "Anschluss (Port)", "ok", f"{port_netz} ist verfügbar.")
    elif f.podman_stumm:  # vielleicht benutzt ihn der eigene Container
        punkt("port", "Anschluss (Port)", "hinweis", "Unklar. Das zeigt sich erst, wenn mit Podman alles in Ordnung ist.")
    elif f.port_lokal_frei and f.weiterleitung == "unklar":  # vielleicht benutzt ihn die eigene Weiterleitung
        punkt("port", "Anschluss (Port)", "hinweis", f"Unklar. Port {port_netz} wird benutzt, vielleicht von der Freigabe für die Handys.")
    else:
        belegt = port_netz if f.port_lokal_frei else f"{port_lokal} oder {port_weiter}"
        punkt("port", "Anschluss (Port)", "fehlt", f"Port {belegt} wird schon benutzt, vielleicht von einem alten SHS-Container "
              "(siehe unten). Bitte diesen zuerst stoppen." if alte_laufen else
              f"Port {belegt} wird schon von {f'„{f.port_programm}“' if f.port_programm else 'einem anderen Programm'} benutzt. Bitte dieses "
              "Programm beenden und dann neu prüfen.", schild="belegt")

    p.append(_netz_punkt(f))
    return p


def nicht_anlegbar(f: Fakten) -> str:
    """Warum „Freigeben…“ gerade nichts anlegt, obwohl etwas fehlt; "", wenn Windows die Weiterleitungen zeigt oder die Regel stimmt."""
    if f.weiterleitung != "unklar" or f.firewall not in ("fehlt", "anders"):
        return ""
    return (f"Die Firewall-Regel für die Handys {'fehlt' if f.firewall == 'fehlt' else 'wurde verändert'}. Anlegen geht im Moment nicht, weil Windows "
            "nicht sagt, ob es für diesen Port schon eine andere Weiterleitung gibt. Bitte neu prüfen.")


def _netz_punkt(f: Fakten) -> Pruefpunkt:
    titel = "Zugriff der Handys"
    if nicht_anlegbar(f):
        return Pruefpunkt("netz", titel, "hinweis", nicht_anlegbar(f))
    if f.weiterleitung in ("fremd", "gemischt"):
        return Pruefpunkt("netz", titel, "hinweis", "Auf diesem Rechner gibt es schon eine andere Weiterleitung für diesen Port. Das "
                          "Programm ändert sie nicht; bitte die Person fragen, die sie eingerichtet hat.")
    if f.firewall == "anders" and f.weiterleitung == "ok":
        return Pruefpunkt("netz", titel, "hinweis", "Die Firewall-Regel wurde verändert: Vielleicht kommen mehr Geräte heran als "
                          "gedacht, vielleicht keine. „Freigeben…“ stellt sie wieder richtig ein.", "netz")
    oeffentlich = f.netze is not None and bool(f.netze) and not any(n.kategorie == 1 for n in f.netze)
    if oeffentlich:
        return Pruefpunkt("netz", titel, "hinweis", "Windows behandelt das verbundene Netz als öffentlich (oder als Firmennetz) und "
                          "lässt deshalb keine Handys heran. Ist es euer Vereinsnetz: Windows-Einstellungen → Netzwerk und "
                          "Internet → Eigenschaften der Verbindung → „Privates Netzwerk“. Das Programm stellt das nicht selbst um.",
                          "" if f.netz_frei or f.weiterleitung == "unklar" else "netz")
    if not f.netz_frei:
        text = ("Noch nicht freigegeben: Die Web-Version ist nur an diesem Rechner erreichbar." if f.weiterleitung == "fehlt" else
                "Ließ sich nicht feststellen." if "unklar" in (f.firewall, f.weiterleitung) else
                "Nur teilweise freigegeben: Die Firewall-Regel fehlt. Die Handys kommen wahrscheinlich nicht heran.")
        return Pruefpunkt("netz", titel, "hinweis", text, "" if f.weiterleitung == "unklar" else "netz")
    if not f.netze:
        return Pruefpunkt("netz", titel, "hinweis", "Freigegeben, aber dieser Rechner ist gerade mit keinem Netz verbunden."
                          if f.netze is not None else "Freigegeben. Das Netz ließ sich nicht prüfen.")
    return Pruefpunkt("netz", titel, "ok", "Freigegeben für Geräte im selben privaten Netz.")


# --- Fakten lesen --------------------------------------------------------------------------------

#: Fester Text ohne Eingaben; Zahlen statt Wörtern, damit die Windows-Sprache keine Rolle spielt.
_ABFRAGE = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$e = @{}
$e.hypervisor = [bool](Get-CimInstance Win32_ComputerSystem).HypervisorPresent
$e.bios = [bool](@(Get-CimInstance Win32_Processor | Where-Object { $_.VirtualizationFirmwareEnabled }).Count)
# „Nichts gefunden“ ist eine Antwort, jeder andere Fehler heißt „nicht lesbar“ ($null).
function Test-Gelesen { -not @($Error | Where-Object { $_.FullyQualifiedErrorId -notlike 'CmdletizationQuery_NotFound*' }).Count }
$Error.Clear()
$e.netze = @(Get-NetConnectionProfile | ForEach-Object {
  @{ name = [string]$_.Name; kategorie = [int]$_.NetworkCategory
     adressen = @(Get-NetIPAddress -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4 | ForEach-Object { [string]$_.IPAddress }) } })
if (-not (Test-Gelesen)) { $e.netze = $null }
$Error.Clear()
$e.regeln = @(Get-NetFirewallRule -DisplayName 'REGELNAME' | ForEach-Object {
  $p = $_ | Get-NetFirewallPortFilter; $a = $_ | Get-NetFirewallAddressFilter
  @{ an = [int]$_.Enabled; richtung = [int]$_.Direction; aktion = [int]$_.Action; profil = [int]$_.Profile
     protokoll = [string]$p.Protocol; port = [string]$p.LocalPort; von = [string]$a.RemoteAddress } })
if (-not (Test-Gelesen)) { $e.regeln = $null }
$e | ConvertTo-Json -Depth 5 -Compress
""".replace("REGELNAME", FIREWALL_NAME)


def _powershell() -> str:
    return os.path.join(systemordner(), "WindowsPowerShell", "v1.0", "powershell.exe")


def port_benutzer(ports: list[int], starter=programm_starten, abbruch=None) -> str:
    """Name des Programms, das auf einem dieser Ports lauscht; "" wenn unklar. Nur feste Zahlen im Befehl."""
    befehl = (f"$p = Get-NetTCPConnection -State Listen -LocalPort {','.join(str(int(p)) for p in ports)} -ErrorAction SilentlyContinue | "
              "Select-Object -First 1; if ($p) { (Get-Process -Id $p.OwningProcess).ProcessName }")
    try:
        name = starter([_powershell(), "-NoProfile", "-NonInteractive", "-Command", befehl], zeitgrenze=20, abbruch=abbruch).text.strip()
    except Abgebrochen:
        raise
    except ContainerFehler:
        return ""
    return name if name.isprintable() and len(name) <= 60 and name.lower() not in ("svchost", "system", "idle") else ""


def netz_lesen(f: Fakten, rahmen) -> Fakten:
    """Nur Netz und Freigabe frisch, ohne Podman: Das WLAN kann wechseln, während die Web-Version läuft. Antwortet Windows nicht, sind
    `netze` None und die Firewall „unklar“, nie der frühere Stand."""
    w = windows_abfragen()
    return replace(f, netze=_netze(w), firewall=firewall_stand(w.get("regeln"), rahmen.port_netz),
                   weiterleitung=weiterleitung_stand(_weiterleitungen_lesen(), rahmen.port_weiter, rahmen.port_netz))


def _form(x, **typen) -> bool:
    """Ist das ein Eintrag, wie ihn die Abfrage liefert? Genau diese Typen, ein bool ist keine Zahl."""
    return isinstance(x, dict) and all(type(x.get(feld)) is typ for feld, typ in typen.items())


def _netze(w: dict) -> list[Netz] | None:
    netze = w.get("netze")
    if not isinstance(netze, list) or not all(_form(n, name=str, kategorie=int, adressen=list) for n in netze):
        return None  # nicht lesbar oder keine Antwort dieser Abfrage
    return [Netz(n["name"], n["kategorie"], [str(a) for a in n["adressen"]]) for n in netze]


def windows_abfragen(starter=programm_starten, abbruch=None) -> dict:
    """Virtualisierung, Netze und Firewall-Regel; {} wenn PowerShell nicht antwortet."""
    try:
        antwort = starter([_powershell(), "-NoProfile", "-NonInteractive", "-Command", _ABFRAGE], zeitgrenze=45, abbruch=abbruch)
        daten = json.loads(antwort.text)
        return daten if isinstance(daten, dict) else {}
    except Abgebrochen:
        raise
    except (ValueError, RecursionError, ContainerFehler):
        return {}


def firewall_stand(regeln: list[dict] | None, port: int) -> str:
    """Die Regel gilt nur, wenn alles genau so ist, wie das Programm es anlegt. Windows nennt „localsubnet“ immer „LocalSubnet“."""
    if not isinstance(regeln, list) or not all(
            _form(r, an=int, richtung=int, aktion=int, profil=int, protokoll=str, port=str, von=str) for r in regeln):
        return "unklar"
    if not regeln:
        return "fehlt"
    passt = all(
        r["an"] == 1 and r["richtung"] == 1 and r["aktion"] == 2 and r["profil"] == 2
        and r["protokoll"].upper() in ("TCP", "6") and r["port"] == str(port) and r["von"].lower() == "localsubnet" for r in regeln)
    return "ok" if passt else "anders"


def weiterleitung_stand(eintraege: dict[str, str | None], port_weiter: int, port_netz: int) -> str:
    """`eintraege`: {"0.0.0.0/5443": "127.0.0.1/5446"} aus der Registry, None für eine nicht (ganz) lesbare Liste. Was gelesen wurde, geht vor."""
    lesbar = None not in eintraege.values()
    betroffen = {k: v for k, v in eintraege.items() if v is not None and k.rsplit("/", 1)[-1] == str(port_netz)}
    if not betroffen:
        return "fehlt" if lesbar else "unklar"
    if not _eigene_da(eintraege, port_weiter, port_netz):
        return "fremd"
    return "gemischt" if len(betroffen) > 1 else "ok" if lesbar else "unklar"


def _eigene_da(eintraege: dict[str, str | None], port_weiter: int, port_netz: int) -> bool:
    return eintraege.get(f"0.0.0.0/{port_netz}") == f"127.0.0.1/{port_weiter}"


def _weiterleitungen_lesen() -> dict[str, str | None]:
    """Gibt es eine Liste nicht, ist sie leer. Bei jedem anderen Fehler steht {Name der Liste: None} dabei, neben dem schon Gelesenen."""
    import winreg

    eintraege: dict[str, str | None] = {}
    for art in ("v4tov4", "v4tov6"):
        try:
            try:
                schluessel = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\PortProxy\{art}\tcp")
            except FileNotFoundError:
                continue
            with schluessel as offen:
                for i in range(winreg.QueryInfoKey(offen)[1]):
                    name, wert, _ = winreg.EnumValue(offen, i)
                    # Derselbe Anschluss kann in beiden Listen stehen; der zweite darf den ersten nicht verdecken.
                    eintraege[name if art == "v4tov4" else f"v6 {name}"] = str(wert)
        except OSError:
            eintraege[art] = None
    return eintraege


def wsl_stand(starter=programm_starten, abbruch=None) -> str:
    """Nur nach Rückgabewert und Versionsnummer, die Texte hängen von der Windows-Sprache ab."""
    wsl = os.path.join(systemordner(), "wsl.exe")
    if not os.path.isfile(wsl):
        return "fehlt"
    try:
        if starter([wsl, "--status"], zeitgrenze=25, abbruch=abbruch).code != 0:
            return "fehlt"
        version = starter([wsl, "--version"], zeitgrenze=25, abbruch=abbruch)
    except Abgebrochen:
        raise
    except ContainerFehler:
        return "haengt"
    # Das alte, fest eingebaute WSL kennt „--version“ nicht.
    nummer = version_aus(version.text)
    return "ok" if version.code == 0 and nummer and nummer[0] >= 2 else "alt"


def winget_finden() -> str | None:
    basis = os.environ.get("LOCALAPPDATA", "")
    pfad = os.path.join(basis, "Microsoft", "WindowsApps", "winget.exe")
    # lexists: Der Eintrag ist ein Verweis, dem sich nicht folgen lässt.
    return pfad if os.path.isabs(basis) and os.path.lexists(pfad) else None


def port_frei(adresse: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind((adresse, port))
            return True
        except OSError as exc:
            return exc.errno not in (errno.EADDRINUSE, errno.EACCES, 10048, 10013)


def internet_da() -> bool:
    """Nur ein Verbindungsaufbau zum Ladeort des Containers, es wird nichts gesendet."""
    try:
        with socket.create_connection(("ghcr.io", 443), timeout=5):
            return True
    except OSError:
        return False


def adresse_im_netz() -> str | None:
    """IPv4-Adresse der Verbindung ins Netz, ohne etwas zu senden (UDP „verbindet“ nur im Rechner)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            adresse = s.getsockname()[0]
        except OSError:
            return None
    return None if adresse.startswith(("127.", "0.")) else adresse


def _arm() -> bool:
    """ARM-Prozessor? Direkt bei Windows erfragt, auch wenn das Programm dort nur nachgebildet (x64) läuft.
    `platform.machine()` würde bei einer Störung der Windows-Verwaltung „cmd /c ver“ starten (Konsolenfenster)."""
    if sys.platform != "win32":
        return False
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32")
    if not hasattr(kernel32, "IsWow64Process2"):  # Windows vor 1709, ohnehin zu alt für die Web-Version
        return False
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    kernel32.IsWow64Process2.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ushort), ctypes.POINTER(ctypes.c_ushort)]
    prozess, rechner = ctypes.c_ushort(), ctypes.c_ushort()
    if not kernel32.IsWow64Process2(kernel32.GetCurrentProcess(), ctypes.byref(prozess), ctypes.byref(rechner)):
        return False
    return rechner.value in (0xAA64, 0x01C4)  # ARM64, ARM (32 Bit)


def _ram() -> int | None:
    if sys.platform != "win32":
        return None
    import ctypes

    class Speicher(ctypes.Structure):
        _fields_ = [("laenge", ctypes.c_ulong), ("last", ctypes.c_ulong), ("gesamt", ctypes.c_ulonglong),
                    *((n, ctypes.c_ulonglong) for n in "abcdef")]

    stand = Speicher(laenge=ctypes.sizeof(Speicher))
    return stand.gesamt if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stand)) else None


def startzeit_windows() -> int:
    """Zeitpunkt des letzten echten Neustarts (Sekunden). „Herunterfahren“ mit Schnellstart zählt nicht."""
    if sys.platform != "win32":
        return 0
    import ctypes

    ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
    return int(time.time() - ctypes.windll.kernel32.GetTickCount64() / 1000)


def neustart_steht_aus(startzeit_bei_installation: int) -> bool:
    """`startzeit_bei_installation`: startzeit_windows() beim Installieren von WSL, 0 = nichts installiert. Die Uhr
    darf dazwischen um ein paar Minuten gestellt worden sein."""
    return bool(startzeit_bei_installation) and abs(startzeit_windows() - startzeit_bei_installation) < 300


def fakten_lesen(rahmen, *, startzeit_bei_installation: int = 0, gruendlich: bool = False,
                 abbruch: threading.Event | None = None, melden=lambda text: None) -> tuple[Fakten, Podman | None]:
    """Alle Fakten und, wenn es läuft, das verbundene Podman. Ändert nichts und startet nichts. `gruendlich` prüft auch
    das Internet (nur auf Wunsch des Nutzers)."""
    f = Fakten(windows_build=sys.getwindowsversion().build, arm=_arm(), ram=_ram(),
               winget=winget_finden())
    try:
        f.platz = shutil.disk_usage(os.path.expanduser("~")).free
    except OSError:
        pass
    # Die Windows-Abfrage dauert allein bis zu 8 Sekunden und läuft deshalb neben den Podman-Aufrufen.
    windows: dict = {}

    def windows_lesen() -> None:
        try:
            windows.update(windows_abfragen(abbruch=abbruch))
        except Abgebrochen:
            pass

    faden = threading.Thread(target=windows_lesen, daemon=True)
    faden.start()
    melden("Podman wird gesucht…")
    podman = None
    f.podman_pfad = podman_finden()
    if f.podman_pfad:
        podman = Podman(f.podman_pfad, abbruch=abbruch)
        try:
            f.podman_version = podman.version()
            if f.podman_ok:
                f.maschinen = podman.maschinen()
        except Abgebrochen:
            raise
        except ContainerFehler as exc:
            f.podman_fehler = exc.meldung
    if f.bereit:
        try:
            podman.verbinden(f.maschine["name"])
            f.images_fehlen = sum(podman.lauf("image", "exists", image, pruefen=False, zeitgrenze=30).code != 0
                                  for image in rahmen.images())
        except Abgebrochen:
            raise
        except ContainerFehler as exc:
            f.podman_fehler = exc.meldung
            f.maschinen = [{**f.maschinen[0], "laeuft": False}]
    else:
        podman = None
        melden("Das Windows-Subsystem für Linux wird geprüft…")
        f.wsl = wsl_stand(abbruch=abbruch)
        f.neustart_noetig = f.wsl != "ok" and neustart_steht_aus(startzeit_bei_installation)
    melden("Netz und Firewall werden geprüft…")
    faden.join()
    if abbruch is not None and abbruch.is_set():
        raise Abgebrochen()
    w = windows
    if w:
        f.hypervisor, f.virtualisierung_bios = bool(w.get("hypervisor")), bool(w.get("bios"))
        f.netze = _netze(w)
    f.firewall = firewall_stand(w.get("regeln") if w else None, rahmen.port_netz)
    f.weiterleitung = weiterleitung_stand(_weiterleitungen_lesen(), rahmen.port_weiter, rahmen.port_netz)
    f.port_lokal_frei = all(port_frei("127.0.0.1", port) for port in (rahmen.port_lokal, rahmen.port_weiter))
    f.port_netz_frei = port_frei("0.0.0.0", rahmen.port_netz)
    if gruendlich and f.images_fehlen != 0:
        melden("Die Internetverbindung wird geprüft…")
        f.internet = internet_da()
    return f, podman


# --- Mit Administratorrechten --------------------------------------------------------------------

def erhoeht_ausfuehren(programm: str, parameter: str, *, sichtbar: bool = False, zeitgrenze: float = 3600) -> int:
    """Startet ein Windows-Systemprogramm über die Rückfrage von Windows (UAC) und liefert den Rückgabewert. `parameter`
    kommt nur aus den festen Texten unten, nie aus Eingaben."""
    import ctypes
    from ctypes import wintypes

    class Aufruf(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    ordner = systemordner()
    a = Aufruf(cbSize=ctypes.sizeof(Aufruf), fMask=0x40 | 0x100, lpVerb="runas", lpFile=os.path.join(ordner, programm),
               lpParameters=parameter, lpDirectory=ordner, nShow=1 if sichtbar else 0)  # NOCLOSEPROCESS | NOASYNC
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(Aufruf)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    if not shell32.ShellExecuteExW(ctypes.byref(a)):
        nummer = ctypes.get_last_error()
        if nummer in (1223, 5):  # abgelehnt bzw. kein Zugriff
            raise RechteVerweigert()
        raise ContainerFehler(f"Der Schritt mit Administratorrechten ließ sich nicht starten (Windows-Fehler {nummer}).")
    try:
        if kernel32.WaitForSingleObject(a.hProcess, int(zeitgrenze * 1000)) != 0:
            raise ContainerFehler("Der Schritt mit Administratorrechten ist noch nicht fertig. Bitte warten und dann neu prüfen.")
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(a.hProcess, ctypes.byref(code))
        return code.value
    finally:
        kernel32.CloseHandle(a.hProcess)


def freigabe_befehl(port_weiter: int, port_netz: int, ordner: str) -> str:
    """Parameter für cmd.exe: Regel und Weiterleitung in EINEM Schritt, damit Windows nur einmal fragt."""
    netsh = f'"{ordner}\\netsh.exe"'
    return (f'/d /s /c "{netsh} advfirewall firewall delete rule name="{FIREWALL_NAME}" >nul & '
            f'{netsh} advfirewall firewall add rule name="{FIREWALL_NAME}" dir=in action=allow protocol=TCP '
            f'localport={int(port_netz)} profile=private remoteip=localsubnet && '
            f'{netsh} interface portproxy set v4tov4 listenaddress=0.0.0.0 listenport={int(port_netz)} '
            f'connectaddress=127.0.0.1 connectport={int(port_weiter)}"')


def sperre_befehl(port_netz: int, ordner: str, weiterleitung: bool = True) -> str:
    """Nimmt beides zurück; `weiterleitung=False`, wenn die vorhandene nicht von diesem Programm ist."""
    netsh = f'"{ordner}\\netsh.exe"'
    weg = f' & {netsh} interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport={int(port_netz)}' if weiterleitung else ""
    return f'/d /s /c "{netsh} advfirewall firewall delete rule name="{FIREWALL_NAME}"{weg}"'


def _netz_stand(rahmen) -> tuple[str, str]:
    w = windows_abfragen()
    return (firewall_stand(w.get("regeln") if w else None, rahmen.port_netz),
            weiterleitung_stand(_weiterleitungen_lesen(), rahmen.port_weiter, rahmen.port_netz))


def netz_freigeben(rahmen, erhoeht=erhoeht_ausfuehren) -> None:
    befehl = freigabe_befehl(rahmen.port_weiter, rahmen.port_netz, systemordner())
    vorher = weiterleitung_stand(_weiterleitungen_lesen(), rahmen.port_weiter, rahmen.port_netz)  # unmittelbar davor
    if vorher in ("fremd", "gemischt"):
        raise ContainerFehler("Für diesen Port gibt es schon eine andere Weiterleitung. Es wurde nichts geändert.")
    if vorher == "unklar":
        raise ContainerFehler("Windows sagt gerade nicht, ob es für diesen Port schon eine andere Weiterleitung gibt. Damit nichts überschrieben "
                              "wird, wurde nichts geändert. Bitte neu prüfen und dann noch einmal versuchen.")
    erhoeht("cmd.exe", befehl, zeitgrenze=120)
    # Der Rückgabewert allein beweist nichts: nachsehen, was wirklich da ist.
    stand = _netz_stand(rahmen)
    if "unklar" in stand and all(x in ("ok", "unklar") for x in stand):
        raise ContainerFehler("Windows sagt nicht, ob die Freigabe eingerichtet ist. Bitte an einem Handy testen. Geht die Seite dort auf, kannst "
                              "du das unter „Handys freigeben“ bestätigen.")
    if stand != ("ok", "ok"):
        raise ContainerFehler("Die Freigabe ließ sich nicht vollständig einrichten. Vielleicht verwaltet eine Firma oder ein "
                              "anderes Schutzprogramm die Firewall.")


def netz_sperren(rahmen, erhoeht=erhoeht_ausfuehren) -> str:
    """Nimmt nur das Eigene zurück; eine andere Weiterleitung für denselben Port bleibt. Liefert, was zu sagen ist, wenn alles Eigene weg ist.
    „Entfernt“ heißt eine Weiterleitung nur, wenn sie vorher zu lesen war und danach nachweislich fehlt."""
    ordner, weiter, netz = systemordner(), rahmen.port_weiter, rahmen.port_netz
    eigene = _eigene_da(_weiterleitungen_lesen(), weiter, netz)  # unmittelbar davor
    erhoeht("cmd.exe", sperre_befehl(netz, ordner, eigene), zeitgrenze=120)
    w = windows_abfragen()
    firewall, danach = firewall_stand(w.get("regeln") if w else None, netz), _weiterleitungen_lesen()
    noch_da, lesbar = _eigene_da(danach, weiter, netz), None not in danach.values()
    andere = weiterleitung_stand(danach, weiter, netz) in ("fremd", "gemischt")
    saetze = ["Die Weiterleitung dieses Programms ist noch da." if noch_da else
              "Ob es noch eine Weiterleitung für die Handys gibt, sagt Windows gerade nicht." if not lesbar else
              "Die Weiterleitung ist entfernt." if eigene else "Eine Weiterleitung dieses Programms gibt es nicht.",
              "Die Firewall-Regel ist entfernt." if firewall == "fehlt" else
              "Ob die Firewall-Regel weg ist, sagt Windows gerade nicht." if firewall == "unklar" else "Die Firewall-Regel ist noch da."]
    if andere:
        saetze.append("Für diesen Port gibt es noch eine andere Weiterleitung. Das Programm ändert sie nicht; bitte die Person fragen, die sie "
                      "eingerichtet hat.")
    if firewall == "fehlt" and lesbar and not noch_da:
        return " ".join(saetze) if andere else "Der Zugriff der Handys ist gesperrt."
    if noch_da or not lesbar or not eigene or andere:  # sonst ist die Web-Version nachweislich nur noch an diesem Rechner erreichbar
        saetze.append("Vielleicht kommen die Handys noch heran.")
    raise ContainerFehler(" ".join(["Die Freigabe ist nicht nachweislich entfernt.", *saetze, "Bitte neu prüfen und dann noch einmal versuchen."]))


def wsl_installieren(aktualisieren: bool = False, erhoeht=erhoeht_ausfuehren) -> None:
    """Danach ist beim ersten Mal ein Neustart nötig, den der Nutzer selbst auslöst."""
    code = erhoeht("wsl.exe", "--update" if aktualisieren else "--install --no-distribution", sichtbar=True)
    if code not in (0, 3010, 1641):  # 3010/1641: fertig, Neustart nötig
        raise ContainerFehler(
            f"Windows hat die Installation des Windows-Subsystems für Linux nicht abgeschlossen (Code {code}). Ohne Internet oder "
            f"bei gesperrtem Windows Update geht es nicht. Anleitung von Microsoft: {LINK_WSL}")


_WINGET_FERTIG = {0, 0x8A15002B, 0x8A15004F, 0x8A150061, 0x8A15010D, 0x8A15010E}  # auch: schon vorhanden
_WINGET_NEUSTART = {0x8A150109, 0x8A15010A, 0x8A15010B}
_WINGET_NETZ = {0x8A150008, 0x8A15002E, 0x8A150040, 0x8A150044, 0x8A150045, 0x8A15006D, 0x8A150086, 0x8A150107,
                0x80072EE7, 0x80072EFD, 0x80072EE2}


def podman_installieren(winget: str, aktualisieren: bool = False, starter=programm_starten) -> bool:
    """Installiert Podman über winget; True, wenn erst ein Neustart nötig ist. Nicht abbrechbar, sonst bliebe
    eine halbe Installation zurück."""
    antwort = starter([winget, "upgrade" if aktualisieren else "install", "--id", "RedHat.Podman", "--exact", "--source", "winget",
                       "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity", "--silent"],
                      zeitgrenze=1800)
    code = antwort.code & 0xFFFFFFFF
    if code in _WINGET_FERTIG:
        return False
    if code in _WINGET_NEUSTART:
        return True
    if code in _WINGET_NETZ:
        grund = "Keine Verbindung zum Internet, oder das Laden ist abgebrochen."
    elif code == 0x8A15010C:
        grund = "Die Installation wurde abgebrochen oder die Administratorrechte wurden abgelehnt."
    elif code in (0x8A15003A, 0x8A15010F):
        grund = "Auf diesem Rechner sind Installationen durch eine Vorgabe gesperrt."
    elif code == 0x8A150105:
        grund = "Der Speicherplatz reicht nicht aus."
    elif code == 0x8A150011:
        grund = "Die geladene Datei passt nicht zur erwarteten Prüfsumme und wurde nicht installiert."
    else:
        grund = f"winget meldet den Fehler 0x{code:08X}."
    raise ContainerFehler(f"Podman wurde nicht installiert. {grund}\n\nVon Hand geht es über {LINK_PODMAN}.")
