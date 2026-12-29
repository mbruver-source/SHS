"""Podman-Attrappe für die Tests der Container-Verwaltung: beantwortet die Befehle aus container_podman/_verwaltung aus dem
Arbeitsspeicher. So laufen die Tests auch ohne Podman (CI unter Linux) und berühren nie echte Container."""

from __future__ import annotations

import json
import tempfile

import container_verwaltung
from container_podman import Abgebrochen, Rueckgabe, Zeitueberschreitung

# Eigene Sperrdatei je Testlauf: Gleichzeitige Läufe und ein offenes Programm stören sich so nicht.
_ORDNER = tempfile.TemporaryDirectory(prefix="shs-sperre-")
container_verwaltung.SPERR_ORDNER = _ORDNER.name

PEM = ("-----BEGIN PRIVATE KEY-----\nQUJD\n-----END PRIVATE KEY-----\n"
       "-----BEGIN CERTIFICATE-----\nQUJDREVG\n-----END CERTIFICATE-----\n")
#: SHA-256 von b"ABCDEF", dem „Zertifikat“ oben
FINGERABDRUCK = "e9c0f8b575cbfcb42ab3b78ecc87efa3b011d9a5d10b09fa4e96f240bf6a82f5"


def psql_vollstaendig(antwort: str, stand: str = "") -> str:
    """Ergänzt die Schlusszeilen, mit denen die Datenbank zeigt, dass nichts fehlt (Verwaltung._STAND_SQL und _EINTRAGUNGEN_SQL). `antwort`:
    Kennung und Termine oder nur Eintragungen, je Zeile JSON. `stand`: bei Eintragungen die Antwort zum Stand, denn auch ein Termin ohne
    Eintragung wird genannt. Was kein JSON ist, bleibt, wie es ist."""
    def termine(text: str) -> list[str]:
        return [json.loads(z)["schema"] for z in text.split("\n") if z.strip().startswith("{")]

    try:
        zeilen = [z.strip("\r") for z in antwort.split("\n") if z.strip()]
        if zeilen and zeilen[0].strip().isdigit():
            return "\n".join([*zeilen, json.dumps({"ende": len(termine(antwort))}), ""])
        if not all(z.strip().startswith("{") for z in zeilen):
            return antwort
        neu, gemeldet = [], termine(antwort)
        alle = list(dict.fromkeys([*termine(stand), *gemeldet]))
        for schema in alle:  # wie in Wirklichkeit steht die Zahl gleich hinter ihrem Termin
            neu += [z for z, s in zip(zeilen, gemeldet) if s == schema]
            neu.append(json.dumps({"schema": schema, "anzahl": gemeldet.count(schema)}))
        return "\n".join([*neu, json.dumps({"ende": len(alle)}), ""])
    except (ValueError, KeyError, TypeError):
        return antwort


def _optionen(args: tuple[str, ...], ohne_wert=("-a", "-q", "-i", "--rm", "--no-trunc", "--read-only", "--force", "--ignore", "--volumes",
                                                "--quiet")) -> tuple[dict[str, list[str]], list[str]]:
    opt: dict[str, list[str]] = {}
    i = 0
    while i < len(args) and args[i].startswith("-") and args[i] != "-":
        if args[i] in ohne_wert:
            opt.setdefault(args[i], []).append("")
            i += 1
        else:
            opt.setdefault(args[i], []).append(args[i + 1])
            i += 2
    return opt, list(args[i:])


class PodmanAttrappe:
    """`Podman(pfad, starter=attrappe)`. `stoerung[(befehl, teil)] = Ausnahme oder Rueckgabe` lässt den ersten passenden Aufruf
    scheitern; `ungesund` sind Images, deren Container nie gesund werden, `faellt_um` solche, die gleich enden."""

    def __init__(self):
        self.container: dict[str, dict] = {}
        self.volumes: dict[str, dict] = {}
        self.netze: dict[str, dict] = {}
        self.secrets: dict[str, dict] = {}
        self.inhalte: dict[str, bytes] = {}  # der Geheimnisse
        self.images: set[str] = set()
        self.versionen: dict[str, str] = {}  # Image -> Version darin, wenn sie vom Namen abweicht
        self.dienst_version: str | None = None  # was der laufende Dienst meldet, wenn es abweicht
        self.version_labels: dict[str, str] = {}
        self.maschinen = [{"Name": "podman-machine-default", "Default": True, "Running": True}]
        self.version = "podman version 5.8.1"
        self.stoerung: dict[tuple[str, str], object] = {}
        self.ungesund: set[str] = set()
        self.faellt_um: set[str] = set()
        self.exec_antwort = {}  # Programm -> Funktion(eingabe) -> Text
        self.admins: dict[str, str] = {}  # Administrator-Konten der Web-Version: Name -> Passwort
        self.richter: list[str] = []  # Konten „Nur Eintragen“
        self.benutzt: set[str] = set()  # Images, die ein fremder Container benutzt
        self.aufrufe: list[tuple[str, ...]] = []
        self.eingaben: list[bytes] = []
        self._nr = 0
        self._starts = 0
        self._kontrolle: dict[str, int] = {}  # Datenträger -> letzter Start einer Datenbank darauf (wie pg_control)

    def __call__(self, args, *, eingabe=None, zeitgrenze=30, abbruch=None):
        a = tuple(args[1:])
        if a and a[0] == "--connection":
            a = a[2:]
        self.aufrufe.append(a)
        if eingabe is not None:
            self.eingaben.append(eingabe)
        if abbruch is not None and abbruch.is_set():
            raise Abgebrochen()
        for (befehl, teil), was in list(self.stoerung.items()):
            if a[0] == befehl and any(teil in x for x in a):
                del self.stoerung[(befehl, teil)]
                if isinstance(was, Rueckgabe):
                    return was
                raise was
        text = getattr(self, "_" + a[0].strip("-").replace("-", "_"))(a[1:], eingabe)
        if isinstance(text, Rueckgabe):
            return text
        return Rueckgabe(0, (text or "").encode("utf-8"), "")

    @staticmethod
    def _fehler(text: str, code: int = 125) -> Rueckgabe:
        return Rueckgabe(code, b"[]", "Error: " + text)

    def zaehlen(self, *anfang: str) -> int:
        return sum(a[:len(anfang)] == anfang for a in self.aufrufe)

    # -- Befehle
    def _version(self, _a, _e):
        return self.version

    def _machine(self, a, _e):
        if a[0] == "list":
            return json.dumps(self.maschinen)
        if a[0] == "init":
            self.maschinen.append({"Name": "podman-machine-default", "Default": True, "Running": False})
        elif a[0] == "start":
            next(m for m in self.maschinen if m["Name"] == a[1])["Running"] = True
        else:
            raise AssertionError(f"verboten: machine {a}")

    def _system(self, _a, _e):
        return json.dumps([{"Name": m["Name"], "Default": m["Default"]} for m in self.maschinen])

    def _image(self, a, _e):
        if a[0] == "inspect":
            return self.version_labels.get(a[-1], "")
        assert a[0] == "exists", a
        return "" if a[1] in self.images else self._fehler("", 1)

    def _pull(self, a, _e):
        self.images.add(a[-1])

    def _rmi(self, a, _e):
        assert a[0] == "--no-prune" and len(a) == 2, a
        if a[1] not in self.images or a[1] in self.benutzt or any(c["ImageName"] == a[1] for c in self.container.values()):
            return self._fehler("image is in use by a container", 2)
        self.images.discard(a[1])

    def _passt(self, labels: dict, opt: dict) -> bool:
        return all(labels.get(f.split("=", 2)[1]) == f.split("=", 2)[2] for f in opt.get("--filter", []))

    def _ps(self, a, _e):
        opt, _ = _optionen(a)
        return "\n".join(opt["--format"][0].replace("{{.ID}}", c["Id"]).replace("{{.Names}}", c["Name"]) for c in self.container.values()
                         if self._passt(c["Config"]["Labels"], opt) and ("-a" in opt or c["State"]["Running"]))

    def _finden(self, name: str) -> dict | None:
        return self.container.get(name) or next((c for c in self.container.values() if c["Name"] == name), None)

    def _inspizieren(self, quelle, namen, art):
        gefunden = [quelle[n] for n in namen if n in quelle]
        if len(gefunden) < len(namen):
            return Rueckgabe(125, json.dumps(gefunden).encode(), f"Error: no such {art}")
        return json.dumps(gefunden)

    def _container(self, a, _e):
        assert a[0] == "inspect", a
        gefunden = [c for c in map(self._finden, a[1:]) if c]
        if len(gefunden) < len(a) - 1:
            return Rueckgabe(125, json.dumps(gefunden).encode(), "Error: no such container")
        return json.dumps(gefunden)

    def _objekt(self, art, quelle, a, eingabe):
        if a[0] == "inspect":
            return self._inspizieren(quelle, a[1:], art)
        if a[0] == "ls":
            opt, _ = _optionen(a[1:])
            return "\n".join(n for n, o in quelle.items() if self._passt(o.get("Labels", o.get("labels", {})), opt))
        if a[0] == "create":
            opt, rest = _optionen(a[1:])
            assert rest[0] not in quelle, f"überschreibt {rest[0]}"
            labels = dict(x.split("=", 1) for x in opt.get("--label", []))
            # Wie das echte Podman: Netze beschreibt es klein geschrieben.
            quelle[rest[0]] = {"name": rest[0], "labels": labels} if art == "network" else {"Name": rest[0], "Labels": labels}
            return rest[0]
        assert a[0] == "rm" and len(a) == 2, a
        benutzt = any(a[1] in [m.get("Name") for m in c["Mounts"]] or a[1] in c["NetworkSettings"]["Networks"]
                      for c in self.container.values())
        if benutzt:
            return self._fehler(f"{art} is being used")
        del quelle[a[1]]

    def _volume(self, a, e):
        return self._objekt("volume", self.volumes, a, e)

    def _network(self, a, e):
        return self._objekt("network", self.netze, a, e)

    def _secret(self, a, e):
        ergebnis = self._objekt("secret", self.secrets, a, e)
        if a[0] == "create":
            s = self.secrets[_optionen(a[1:])[1][0]]
            s["Spec"], self.inhalte[s["Name"]] = {"Labels": s.pop("Labels")}, e
        return ergebnis

    def _create(self, a, _e):
        opt, rest = _optionen(a)
        cid = self.anlegen(opt["--name"][0], rest[0], dict(x.split("=", 1) for x in opt.get("--label", [])),
                           [v.split(":", 1)[0] for v in opt.get("--volume", [])], opt["--network"])
        self.container[cid]["HostConfig"] = {"PortBindings": {
            f"{p.split(':')[2]}/tcp": [{"HostIp": p.split(":")[0], "HostPort": p.split(":")[1]}] for p in opt.get("--publish", [])}}
        return cid

    def anlegen(self, name, image, labels, volumes=(), netze=(), laeuft=False, env=()):
        assert self._finden(name) is None, f"überschreibt {name}"
        self._nr += 1
        cid = f"{self._nr:064x}"
        self.container[cid] = {
            "Id": cid, "Name": name, "ImageName": image, "Created": "2026-11-21T10:15:05+01:00",
            "Config": {"Labels": labels, "Env": list(env), "Healthcheck": {"Test": ["CMD"]}}, "Mounts": [{"Type": "volume", "Name": v} for v in volumes],
            "State": {"Running": laeuft, "StartedAt": "0001-01-01T00:00:00Z"},
            "NetworkSettings": {"Networks": {n: {} for n in netze}}}
        return cid

    def _run(self, a, _e):
        opt, rest = _optionen(a)
        assert "-hilfe-" in opt["--name"][0]
        assert "postgres" not in rest[0] or opt.get("--image-volume") == ["ignore"], "namenloser Datenträger bliebe liegen"
        if "sh" in opt["--entrypoint"]:  # Datenbank kopieren oder nur ihre Kennung lesen
            von, *nach = (v.split(":")[0] for v in opt["--volume"])
            assert von in self.volumes and rest[1] == "-c" and "pg_control" in rest[2] and bool(nach) == ("cp -a" in rest[2]), rest
            stand = self._kontrolle.get(von)
            for ziel in nach:
                self.kopiert(von, ziel)
                self._kontrolle.update({ziel: stand} if stand else {})
            return f"{stand:032x}  /alt/global/pg_control" if stand else "leer"
        if "cat" in opt["--entrypoint"]:
            assert rest[0] in self.images and rest[1] == "/app/version.py", rest
            return f'"""Doku"""\nVERSION = "{self._version_in(rest[0])}"\n'
        return PEM if "openssl" in opt["--entrypoint"] else ""

    def _version_in(self, image: str) -> str:
        return self.versionen.get(image, image.rpartition(":")[2])

    def kopiert(self, von: str, nach: str) -> None:
        """Für Unterklassen, deren Datenträger einen Inhalt haben."""

    @staticmethod
    def _ports(c: dict) -> set[str]:
        return {b["HostPort"] for liste in (c.get("HostConfig") or {}).get("PortBindings", {}).values() for b in liste}

    def _start(self, a, _e):
        c = self._finden(a[0])
        if c is None:
            return self._unbekannt(a[0])
        if c["State"]["Running"]:
            return None  # wie das echte Podman: kein Fehler, die Startzeit bleibt
        if any(x is not c and x["State"]["Running"] and self._ports(x) & self._ports(c) for x in self.container.values()):
            return self._fehler("unable to start container: rootlessport listen tcp: bind: address already in use")  # bleibt „nie gestartet“
        self._starts += 1
        c["State"] = {"Running": c["ImageName"] not in self.faellt_um,
                      "StartedAt": f"2026-12-25T{10 + self._starts // 3600:02}:{self._starts // 60 % 60:02}:{self._starts % 60:02}.123456789+01:00"}
        if "/postgres" in c["ImageName"]:
            self._kontrolle.update({m["Name"]: self._starts for m in c["Mounts"]})

    def _unbekannt(self, name: str) -> Rueckgabe:
        return self._fehler(f'no container with name or ID "{name}" found: no such container')

    def _healthcheck(self, a, _e):
        c = self._finden(a[1])
        if c is None:
            return self._unbekannt(a[1])
        gesund = c["State"]["Running"] and c["ImageName"] not in self.ungesund
        return "" if gesund else self._fehler("unhealthy", 1)

    def _stop(self, a, _e):
        c = self._finden(a[-1])
        if c is None:
            return self._unbekannt(a[-1])
        c["State"]["Running"] = False

    def _rm(self, a, _e):
        opt, (name,) = _optionen(a)
        c = self._finden(name)
        if c is None:
            return None if "--ignore" in opt else self._unbekannt(name)
        cid = c["Id"]
        if c["State"]["Running"] and "--force" not in opt:
            return self._fehler(f"cannot remove container {cid} as it is running - running or paused containers cannot be removed "
                                "without force: container state improper", 2)
        if any(cid in c.get("Dependencies", ()) for c in self.container.values()):
            return self._fehler(f"container {cid} has dependent containers which must be removed before it")
        del self.container[cid]

    def _exec(self, a, eingabe):
        _opt, rest = _optionen(a)
        if self._finden(rest[0]) is None:
            return self._unbekannt(rest[0])
        if not self.container[rest[0]]["State"]["Running"]:
            return self._fehler("can only create exec sessions on running containers: container state improper", 255)
        if "localhost:5000" in rest[-1]:
            return self.dienst_version or self._version_in(self.container[rest[0]]["ImageName"])
        if rest[1] == "python" and "python" not in self.exec_antwort:
            return self._admin(json.loads(eingabe))
        return self.exec_antwort.get(rest[1], lambda _e: "")(eingabe)

    def _admin(self, d: dict) -> str:
        if d["tun"] == "liste":
            return json.dumps([[n, True] for n in self.admins] + [[n, False] for n in self.richter])
        darf = d["name"] in self.admins if d["tun"] == "passwort" else not self.admins
        if darf:
            self.admins[d["name"]] = d["passwort"]
        return json.dumps(darf)

    # -- fertige Lagen
    def compose_projekt(self, projekt: str, laeuft: bool = False, *, web="ghcr.io/mbruver-source/shs-web:1.0.60",
                        db="docker.io/library/postgres:16", proxy="docker.io/library/caddy@sha256:abc", zusatz=(), port=0):
        marke = {"io.podman.compose.project": projekt, "com.docker.compose.project": projekt}
        self.volumes[f"{projekt}_daten"] = {"Name": f"{projekt}_daten", "Labels": dict(marke)}
        self.netze[f"{projekt}_default"] = {"name": f"{projekt}_default", "labels": dict(marke)}
        self.volumes[f"{projekt}_shs_postgres_daten"] = self.volumes.pop(f"{projekt}_daten") | {"Name": f"{projekt}_shs_postgres_daten"}
        vorher = []
        for dienst, image in (("db", db), ("web", web), ("proxy", proxy), *zusatz):
            cid = self.anlegen(f"{projekt}_{dienst}_1", image, {**marke, "io.podman.compose.service": dienst},
                         [f"{projekt}_shs_postgres_daten"] if dienst == "db" else [], [f"{projekt}_default"], laeuft)
            self.container[cid]["Dependencies"], vorher = vorher, [cid]  # podman-compose: --requires
            if dienst == "proxy" and port:
                self.container[cid]["HostConfig"] = {"PortBindings": {"8443/tcp": [{"HostIp": "0.0.0.0", "HostPort": str(port)}]}}


ZEITUEBERSCHREITUNG = Zeitueberschreitung("„podman.exe“ hat nicht rechtzeitig geantwortet.")
