"""Software-Stücklisten (SBOM) und die Übersicht STUECKLISTE.md (Marco 02.01.2027).

    python tools/stueckliste.py desktop <Windows|macOS-AppleSilicon|macOS-Intel|Linux> [<ordner>]
    python tools/stueckliste.py images
    python tools/stueckliste.py ergaenzen <datei.cdx.json> <ordner>
    python tools/stueckliste.py pruefen <datei.cdx.json>...
    python tools/stueckliste.py uebersicht [--schreiben]

"desktop" schreibt die Stückliste eines Desktop-Pakets im Format CycloneDX (JSON). Grundlage ist nicht, was installiert
ist, sondern was PyInstaller wirklich einpackt: build.spec legt die Liste in build/stueckliste_inhalt.json ab. Jede Datei wird
ihrem Python-Paket, Python selbst oder unter Linux dem Systempaket zugeordnet. Dazu kommen die Bibliotheken, die Python und
die Pakete fest mitbringen.

"images" nennt die Basis-Images der Web-Version aus compose.yaml. Deren Stücklisten und die des Web-Images erzeugt Syft in der
CI (build-container.yml), weil dort auch die Systempakete hineingehören. "ergaenzen" trägt in die des Web-Images die
Bibliotheken nach, die in Python-Paketen stecken; Syft nennt sie nicht.

"uebersicht" erzeugt STUECKLISTE.md aus requirements*.txt, Containerfile, compose.yaml und den Workflows; ohne --schreiben
meldet der Aufruf nur, ob die Datei noch passt. Die Stücklisten selbst hängen am GitHub-Release, nicht im Repo.
"""
from __future__ import annotations

import datetime
import json
import os
import platform
import re
import subprocess
import sys
import uuid
from importlib import metadata
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))

import drittlizenzen  # noqa: E402

PROJEKT = Path(__file__).resolve().parent.parent
INHALT = PROJEKT / "build" / "stueckliste_inhalt.json"
UEBERSICHT = PROJEKT / "STUECKLISTE.md"
PAKETE = ("Windows", "macOS-AppleSilicon", "macOS-Intel", "Linux")
RELEASES = f"{drittlizenzen.REPO}/releases/latest"


# --- Angaben aus den Dateien des Projekts --------------------------------------------------------

def _lesen(datei: str) -> str:
    return (PROJEKT / datei).read_text(encoding="utf-8")


def _finden(muster: str, datei: str) -> re.Match:
    treffer = re.search(muster, _lesen(datei), re.MULTILINE)
    if treffer is None:
        raise SystemExit(f"In {datei} nicht gefunden: {muster}")
    return treffer


def _bauwerkzeuge() -> dict[str, str]:
    ablauf = ".github/workflows/build-installer.yml"
    return {
        "Python": _finden(r'python-version: "([\d.]+)"', ablauf)[1],
        "PyInstaller": _finden(r"pyinstaller==([\w.]+)", ablauf)[1],
        "Inno Setup": _finden(r"innosetup --version=([\w.]+)", ablauf)[1],
        "AppImage-Runtime": _finden(r"type2-runtime/releases/download/([\w.]+)/", ablauf)[1],
    }


def images() -> dict[str, tuple[str, str]]:
    """Basis-Images aus compose.yaml: Anzeigename -> (Version, Name mit Digest)."""
    ergebnis = {}
    for anzeige, name in (("PostgreSQL", "postgres"), ("Caddy", "caddy")):
        t = _finden(rf"^\s+image: {name}:([\w.]+)@(sha256:[0-9a-f]{{64}})", "compose.yaml")
        ergebnis[anzeige] = (t[1], f"docker.io/library/{name}@{t[2]}")
    return ergebnis


# --- Stückliste eines Desktop-Pakets ---------------------------------------------------------------

def _pfad(pfad: str | os.PathLike) -> str:
    return os.path.normcase(os.path.realpath(pfad))


def _dateien_der_pakete() -> dict[str, list[metadata.Distribution]]:
    zuordnung: dict[str, list[metadata.Distribution]] = {}
    for verteilung in metadata.distributions():
        for datei in verteilung.files or []:
            zuordnung.setdefault(_pfad(verteilung.locate_file(datei)), []).append(verteilung)
    return zuordnung


def _systempaket(pfad: str) -> dict | None:
    """Das Debian-/Ubuntu-Paket einer Systembibliothek, sonst None."""
    def lauf(*befehl: str) -> str:
        try:
            return subprocess.run(befehl, capture_output=True, text=True, check=False).stdout
        except OSError:
            return ""

    if not sys.platform.startswith("linux"):
        return None
    # Auf Systemen mit zusammengelegtem /usr kennt dpkg manche Datei nur unter /lib/…
    for kandidat in dict.fromkeys((pfad, os.path.realpath(pfad), os.path.realpath(pfad).removeprefix("/usr"))):
        zeile = next((z for z in lauf("dpkg", "-S", kandidat).splitlines() if not z.startswith("diversion")), "")
        if zeile:
            felder = lauf("dpkg-query", "-W", "-f", "${Package}\t${Version}\t${source:Package}\t${source:Version}\t${Architecture}\n",
                          zeile.split(": ", 1)[0].split(",")[0]).splitlines()
            if felder:
                return dict(zip(("name", "version", "quelle", "quellversion", "arch"), felder[0].split("\t")))
    return None


def _bestandteil(name: str, version: str | None, purl: str = "", lizenz: str = "", art: str = "library", **angaben: str) -> dict:
    teil: dict = {"type": art, "bom-ref": purl or f"{name}@{version or 'unbekannt'}", "name": name}
    if version:
        teil["version"] = version
    if lizenz:
        teil["licenses"] = [{"license": {"name": lizenz}}]
    if purl:
        teil["purl"] = purl
    if angaben:
        teil["properties"] = [{"name": f"shs:{k}", "value": v} for k, v in angaben.items()]
    return teil


def _allgemein(name: str, version: str | None, **angaben: str) -> dict:
    return _bestandteil(name, version, f"pkg:generic/{quote(name.lower().replace(' ', '-'))}" + (f"@{quote(version)}" if version else ""),
                        **angaben)


def _ohne_doppelte(teile: list[dict]) -> list[dict]:
    """Gleicher Baustein in gleicher Version einmal, mit allen Fundorten (OpenSSL z. B. bringen Python und Pakete je selbst mit)."""
    einzeln: dict[str, dict] = {}
    for teil in teile:
        vorhanden = einzeln.setdefault(teil["bom-ref"], teil)
        if vorhanden is not teil:
            bekannt = vorhanden.setdefault("properties", [])
            bekannt += [p for p in teil.get("properties", []) if p not in bekannt]
    return list(einzeln.values())


# Bibliotheken, die Python mitbringt: Modul -> (Name, Debian-Quellpaket, Name der Systembibliothek).
_IN_PYTHON = {
    "_ssl": ("openssl", "openssl", "libssl.so"), "_sqlite3": ("sqlite", "sqlite3", "libsqlite3.so"), "pyexpat": ("expat", "expat", "libexpat.so"),
    "_zstd": ("zstd", "libzstd", "libzstd.so"), "zlib": ("zlib", "zlib", "libz.so"), "_bz2": ("bzip2", "bzip2", "libbz2.so"),
    "_lzma": ("xz", "xz-utils", "liblzma.so"), "_ctypes": ("libffi", "libffi", "libffi.so"),
    "_decimal": ("libmpdec", "mpdecimal", "libmpdec.so"),
}


def _version_in_python(modul: str) -> str | None:
    """Version einer mitgebrachten Bibliothek; None: Python verrät sie nicht."""
    match modul:
        case "_ssl":
            import ssl
            return ssl.OPENSSL_VERSION.split()[1]
        case "_sqlite3":
            import sqlite3
            return sqlite3.sqlite_version
        case "pyexpat":
            import pyexpat
            return pyexpat.EXPAT_VERSION.removeprefix("expat_")
        case "_zstd":
            from compression import zstd
            return zstd.zstd_version
        case "_decimal":
            import decimal
            return decimal.__libmpdec_version__
        case "zlib":
            import zlib
            return zlib.ZLIB_RUNTIME_VERSION
    return None


def _inhalt(pfad: str | os.PathLike) -> bytes:
    try:
        return Path(pfad).read_bytes()
    except OSError:
        return b""


def _bibliotheken_von_python(module: dict[str, str], systemquellen: set[str]) -> list[dict]:
    teile = []
    for modul, (name, quellpaket, datei) in _IN_PYTHON.items():
        if modul not in module and modul != "zlib":  # zlib steckt je nach System fest in Python
            continue
        inhalt = _inhalt(module[modul]) if modul in module else b""
        # Kommt sie unter Linux vom System, steht sie schon als Systempaket in der Liste. Das gleichnamige Systempaket allein beweist
        # das nicht: expat baut Python fest ein, und daneben liegt das des Systems für die Schriften.
        if quellpaket in systemquellen and (not inhalt or datei.encode() in inhalt):
            continue
        teile.append(_allgemein(name, _version_in_python(modul), enthalten_in="Python"))
    return teile


# Namen aus den Stücklisten der Pakete -> gebräuchlicher Name (den auch tools/pruefung/cve_abgleich.py kennt)
_NAMEN = {"xz utils (liblzma)": "xz", "little cms 2": "littlecms", "zstandard": "zstd"}
# Datei einer Bibliothek -> Name, unter dem sie in der Stückliste steht
_DATEINAMEN = {
    "crypto": "openssl", "ssl": "openssl", "pq": "libpq", "ldap": "openldap", "lber": "openldap", "krb5": "krb5-libs", "krb5support": "krb5-libs",
    "k5crypto": "krb5-libs", "gssapi_krb5": "krb5-libs", "sasl2": "cyrus-sasl-lib", "keyutils": "keyutils-libs", "com_err": "libcom_err",
    "selinux": "libselinux", "brotlicommon": "brotli", "brotlidec": "brotli", "jpeg": "libjpeg-turbo", "lcms2": "littlecms", "lzma": "xz",
    "openjp2": "openjpeg", "png16": "libpng", "sharpyuv": "libwebp", "webp": "libwebp", "webpmux": "libwebp", "webpdemux": "libwebp",
    "tiff": "libtiff", "xcb": "libxcb", "avif": "libavif", "Xau": "libxau", "icudata": "icu", "icuuc": "icu", "icui18n": "icu",
}
_OPENSSL = re.compile(rb"OpenSSL (\d+\.\d+\.\d+[a-z]?) ")


def _openssl_version(*dateien: str | os.PathLike) -> str | None:
    return next((t[1].decode() for d in dateien if (t := _OPENSSL.search(_inhalt(d)))), None)


def _eingebaute_bibliotheken(verteilung: metadata.Distribution, module: set[str] | None, dateien: list[str | os.PathLike]) -> list[dict]:
    """Fremde Bibliotheken in einem Python-Paket: aus dessen eigener Stückliste (dist-info/sboms) und aus seinen Dateien.

    module: die eingepackten Erweiterungen („PIL._imaging“), None = alle. Was nur als Datei zu sehen ist, steht ohne Version da."""
    paket = verteilung.metadata["Name"]
    norm = drittlizenzen._norm(paket)
    gefunden: dict[tuple[str, str | None], dict] = {}

    def dazu(name: str, version: str | None, purl: str = "", **angaben: str) -> None:
        angaben["enthalten_in"] = paket
        gefunden.setdefault((name, version), _bestandteil(name, version, purl, **angaben) if purl else _allgemein(name, version, **angaben))

    eigene = [d for d in verteilung.files or [] if re.search(r"\.dist-info[\\/]sboms[\\/][^\\/]+\.cdx\.json$", str(d))]
    # PySide6 beschreibt darin nur sich selbst und die Bauwerkzeuge, nicht die in Qt eingebauten Bibliotheken.
    for datei in eigene if not drittlizenzen.QT_PAKET.match(norm) else ():
        liste = json.loads(Path(verteilung.locate_file(datei)).read_text(encoding="utf-8"))
        teile = {t["bom-ref"]: t for t in liste.get("components", [])}
        folgt = {a["ref"]: a.get("dependsOn", []) for a in liste.get("dependencies", [])}
        erweiterungen = {r for r in teile if "#c-ext/" in r}
        offen = [r for r in erweiterungen if module is None or r.rpartition("/")[2] in module] if erweiterungen else list(teile)
        dabei: set[str] = set()
        while offen:
            if (r := offen.pop()) not in dabei:
                dabei.add(r)
                offen += folgt.get(r, [])
        for r in sorted(dabei & set(teile) - erweiterungen):
            teil = teile[r]
            name = _NAMEN.get(teil["name"].lower(), teil["name"].lower())
            # libimagequant (GPL) ist nur vorgesehen und fehlt in den fertigen Paketen; libxcb gibt es nur unter Linux und macOS
            if drittlizenzen._norm(name) == norm or teil.get("scope") == "excluded" or name == "libimagequant":
                continue
            if name == "libxcb" and not any(b"xcb" in _inhalt(d) for d in dateien if "_imaging." in os.path.basename(d)):
                continue
            purl = teil.get("purl", "")
            dazu(name, teil.get("version"), purl if purl.startswith("pkg:rpm/") else "")

    namen = {n for n, _v in gefunden}
    je_name: dict[str, list[str | os.PathLike]] = {}
    for datei in dateien:
        # „libssl-8bd944e8.so.3“ (Linux, auditwheel), „libicuuc.so.73“ (Qt), „libfreetype.6.dylib“ (macOS, delocate)
        treffer = re.match(r"lib([A-Za-z0-9_+]+?)(?:-[0-9a-f]{8})?(?:\.so[.\d]*|(?:\.\d[.\d]*)?\.dylib)$", os.path.basename(datei))
        if treffer and not re.match(r"Qt\d|pyside|shiboken", treffer[1]) and "/plugins/" not in str(datei).replace("\\", "/"):
            je_name.setdefault(_DATEINAMEN.get(treffer[1], treffer[1].lower()), []).append(datei)
    for name, quellen in je_name.items():
        if name in namen or f"lib{name}" in namen:
            continue
        version = None
        if name == "openssl":
            version = _openssl_version(*quellen)
        elif name == "icu":
            version = re.search(r"\.so\.(\d+)|\.(\d+)\.dylib", os.path.basename(quellen[0]))
            version = next(filter(None, version.groups())) if version else None
        dazu(name, version, dateien=", ".join(sorted(os.path.basename(q) for q in quellen)))
    if any(os.path.basename(d).lower() == "opengl32sw.dll" for d in dateien):
        dazu("Mesa", None, dateien="opengl32sw.dll")
    return list(gefunden.values())


_WINDOWS_LAUFZEIT = re.compile(r"^(api-ms-win-.*|ucrtbase|vcruntime\d+.*|msvcp\d+.*|concrt\d+.*)\.dll$", re.IGNORECASE)


def _modulname(name: str) -> str:
    """„PIL\\_imaging.cp314-win_amd64.pyd“, „python3.14/lib-dynload/_ssl.cpython-314-….so“ -> „PIL._imaging“, „_ssl“."""
    name = name.replace("\\", "/")
    name = re.sub(r"^.*lib-dynload/", "", name)
    ordner, _, datei = name.rpartition("/")
    return ".".join(filter(None, [ordner.replace("/", "."), datei.split(".")[0]]))


def desktop(paket: str, inhalt: dict[str, list[list[str]]]) -> tuple[dict, list[str]]:
    """Die Stückliste und die Dateien, die sich nicht zuordnen ließen (stehen dort als einzelne Datei ohne Version)."""
    pakete_dateien = _dateien_der_pakete()
    ordner_python = tuple({_pfad(p) + os.sep for p in (sys.base_prefix, os.path.dirname(os.__file__))})
    ordner_projekt = _pfad(PROJEKT) + os.sep
    pakete: dict[str, metadata.Distribution] = {}
    system: dict[str, dict] = {}
    laufzeit = False
    unklar: list[tuple[str, str]] = []
    dateien: dict[str, list[str | os.PathLike]] = {}
    for name, quelle, *_ in inhalt["pure"] + inhalt["binaries"]:
        if not quelle or quelle == "-":  # Namensraum ohne Datei
            continue
        pfad = _pfad(quelle)
        if besitzer := pakete_dateien.get(pfad):
            if len(besitzer) == 1:  # PySide6/__init__.py z. B. bringen alle Teilpakete mit, das sagt nichts über sie
                paketname = drittlizenzen._norm(besitzer[0].metadata["Name"])
                pakete[paketname] = besitzer[0]
                dateien.setdefault(paketname, []).append(quelle)
        elif _WINDOWS_LAUFZEIT.match(os.path.basename(name)):
            laufzeit = True
        elif pfad.startswith(ordner_python) and "site-packages" not in pfad:
            pass  # Python selbst
        elif gefunden := _systempaket(quelle):
            system[gefunden["name"]] = gefunden
        elif not pfad.startswith(ordner_projekt):
            unklar.append((name, quelle))
    pakete.setdefault("pyinstaller", metadata.distribution("pyinstaller"))  # der Programmstarter (Bootloader)

    fehlend = [w.name for w in drittlizenzen._wurzeln("desktop")
               if drittlizenzen._norm(w.name) not in pakete and w.name != "PySide6"]  # PySide6 ist nur die Klammer um seine Teilpakete
    if fehlend or "pyside6-essentials" not in pakete:
        raise SystemExit("Im Paket nicht gefunden: " + ", ".join(fehlend or ["PySide6"]))

    teile = [_bestandteil("Python", platform.python_version(), f"pkg:generic/python@{platform.python_version()}", "PSF-2.0")]
    for name, verteilung in pakete.items():
        lizenz = "LGPL-3.0-only" if drittlizenzen.QT_PAKET.match(name) else drittlizenzen._lizenz_bezeichnung(verteilung)
        version = verteilung.version.strip()
        teile.append(_bestandteil(verteilung.metadata["Name"], version, f"pkg:pypi/{name}@{quote(version)}", lizenz))
    teile.append(_allgemein("Qt", ".".join(pakete["pyside6-essentials"].version.split(".")[:3]), enthalten_in="PySide6"))
    # Ehrlich bleiben: Was Qt selbst einbaut (PCRE2, HarfBuzz, libpng …), nennt PySide6 nirgends.
    teile.append(_allgemein("In Qt eingebaute Bibliotheken", None, siehe="https://doc.qt.io/qt-6/licenses-used-in-qt.html"))

    module = {_modulname(n): q for n, q, *_ in inhalt["binaries"]}
    teile += _bibliotheken_von_python(module, {s["quelle"] for s in system.values()})
    for name, verteilung in pakete.items():
        teile += _eingebaute_bibliotheken(verteilung, set(module), dateien.get(name, []))
    if system:
        angaben = platform.freedesktop_os_release()
        distro = f"{angaben['ID']}-{angaben['VERSION_ID']}"
        for s in system.values():
            purl = f"pkg:deb/{angaben['ID']}/{quote(s['name'])}@{quote(s['version'])}?arch={s['arch']}&distro={distro}"
            if (s["quelle"], s["quellversion"]) != (s["name"], s["version"]):
                purl += f"&upstream={quote(s['quelle'] + '@' + s['quellversion'])}"
            teile.append(_bestandteil(s["name"], s["version"], purl))
    if laufzeit:
        teile.append(_allgemein("Microsoft Visual C++ Runtime", None))
    ohne_zuordnung = []
    teile += [_bestandteil(titel, None, lizenz=lizenz, art="data") for titel, _datei, lizenz in drittlizenzen.EIGENE_DATEIEN["desktop"]]
    werkzeuge = _bauwerkzeuge()
    if paket == "Windows":
        teile.append(_allgemein("Inno Setup", werkzeuge["Inno Setup"], enthalten_in="Setup-Datei"))
    elif paket == "Linux":
        teile.append(_allgemein("AppImage-Runtime", werkzeuge["AppImage-Runtime"], enthalten_in="AppImage"))
    for name, quelle in unklar:
        # Unter Windows findet PyInstaller für ein Qt-Plugin mitunter das OpenSSL eines anderen Programms auf dem Rechner.
        # libssl nennt seine Version nicht, die libcrypto daneben schon.
        partner = Path(quelle).with_name(Path(quelle).name.replace("libssl", "libcrypto"))
        if re.match(r"lib(crypto|ssl)", os.path.basename(name)) and (version := _openssl_version(quelle, partner)):
            teile.append(_allgemein("openssl", version, datei=os.path.basename(name)))
        else:
            teile.append(_bestandteil(name, None, art="file"))
            ohne_zuordnung.append(name)
    teile = _ohne_doppelte(teile)

    version = _lesen("version.txt").strip()
    selbst = {"type": "application", "bom-ref": "shs", "name": "SHS-Pruefungsprogramm", "version": version,
              "licenses": [{"license": {"id": "MIT"}}],
              "externalReferences": [{"type": "vcs", "url": drittlizenzen.REPO}]}
    teile.sort(key=lambda t: (t["type"] == "file", t["name"].lower()))
    return {
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tools": {"components": [{"type": "application", "name": "tools/stueckliste.py", "version": version}]},
            "component": selbst,
            "properties": [{"name": "shs:paket", "value": paket}, {"name": "shs:architektur", "value": platform.machine()}],
        },
        "components": teile,
        "dependencies": [{"ref": "shs", "dependsOn": [t["bom-ref"] for t in teile]}],
    }, ohne_zuordnung


def ergaenzen(liste: dict, ordner: Path) -> int:
    """Trägt in die Stückliste des Web-Images nach, was Syft nicht sieht: die in Python und seine Pakete eingebauten Bibliotheken.

    ordner: /usr/local/lib aus dem Image. Gelesen werden nur Dateien, ausgeführt wird nichts daraus. Ergebnis: Zahl der Nachträge."""
    gefunden = []
    pakete = next(ordner.glob("**/site-packages"), None)
    if pakete is None:
        raise SystemExit(f"Kein site-packages unter {ordner}")
    for verteilung in metadata.distributions(path=[str(pakete)]):
        dateien = [verteilung.locate_file(d) for d in verteilung.files or [] if re.search(r"\.so(\.|$)", str(d))]
        gefunden += _eingebaute_bibliotheken(verteilung, None, dateien)
    for modul, muster in (("pyexpat", rb"expat_(\d+\.\d+\.\d+)"), ("_decimal", None)):  # libmpdec nennt seine Version in der Datei nicht
        name, _quellpaket, system = _IN_PYTHON[modul]
        for datei in ordner.glob(f"**/lib-dynload/{modul}.*.so"):
            if (inhalt := _inhalt(datei)) and system.encode() not in inhalt:
                version = re.search(muster, inhalt) if muster else None
                gefunden.append(_allgemein(name, version[1].decode() if version else None, enthalten_in="Python"))
    vorhanden = {t.get("bom-ref") for t in liste["components"]}
    neu = [t for t in _ohne_doppelte(gefunden) if t["bom-ref"] not in vorhanden]
    liste["components"] += neu
    return len(neu)


def pruefen(name: str, liste: dict) -> str:
    """Grobe Prüfung einer Stückliste (auch der von Syft). Bricht mit Meldung ab."""
    teile = liste.get("components") or []
    namen = {t["name"].lower() for t in teile if t.get("version")}
    erwartet = next((soll for kennung, soll in {
        "Container-Web": {"python", "flask", "waitress", "psycopg2-binary", "reportlab", "openssl", "pillow", "libjpeg-turbo", "expat"},
        "Container-PostgreSQL": {"postgresql", "openssl"},
        "Container-Caddy": {"github.com/caddyserver/caddy/v2", "stdlib"},
    }.items() if kennung in name), {"python", "qt", "pyside6_essentials", "reportlab", "pypdf", "pyzipper", "pillow", "pyinstaller", "libjpeg-turbo"})
    if liste.get("bomFormat") != "CycloneDX" or not erwartet <= namen:
        raise SystemExit(f"{name} ist unvollständig, es fehlt: {', '.join(sorted(erwartet - namen)) or 'das Format CycloneDX'}")
    doppelt = len(teile) - len({t.get("bom-ref") for t in teile})
    if doppelt:
        raise SystemExit(f"{name}: {doppelt} doppelte Kennungen")
    return f"{name}: {len(teile)} Bestandteile"


def _laden(datei: str) -> dict:
    return json.loads(Path(datei).read_text(encoding="utf-8"))


def _schreiben(ziel: Path, liste: dict) -> None:
    """Erst prüfen, dann schreiben: Eine unvollständige Liste soll nicht liegen bleiben und mit ans Release gehen."""
    print(pruefen(ziel.name, liste))
    ziel.write_text(json.dumps(liste, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


# --- Übersicht im Repo -------------------------------------------------------------------------------

ZWECK = {
    "pyside6": "Oberfläche (Qt)",
    "reportlab": "PDF-Ausgabe",
    "pyzipper": "verschlüsselte Datensicherung",
    "pypdf": "Einlesen der Anmeldeformulare",
    "flask": "Web-Oberfläche",
    "waitress": "Webserver im Container",
    "psycopg2-binary": "Zugriff auf PostgreSQL",
}


def _bereich(anforderung) -> str:
    """„<8,>=7.2“ -> „ab 7.2, unter 8“."""
    worte = {">=": "ab", "<": "unter", "==": "genau", "<=": "bis", ">": "über", "!=": "nicht", "~=": "etwa"}
    angaben = sorted(anforderung.specifier, key=lambda s: s.operator.startswith("<"))
    return ", ".join(f"{worte[s.operator]} {s.version}" for s in angaben) or "beliebig"


def uebersicht() -> str:
    werkzeuge = _bauwerkzeuge()
    python_web = _finden(r"^FROM python:([\w.]+)-slim@sha256:", "Containerfile")[1]

    def pakete(variante: str) -> list[str]:
        zeilen = []
        for w in sorted(drittlizenzen._wurzeln(variante), key=lambda w: w.name.lower()):
            zweck = ZWECK.get(drittlizenzen._norm(w.name))
            if zweck is None:
                raise SystemExit(f"{w.name}: Zweck in tools/stueckliste.py (ZWECK) ergänzen")
            zeilen.append(f"| {w.name} | {_bereich(w)} | {zweck} |")
        return zeilen

    eigene = [f"| {titel} | im Repo | {lizenz} |" for titel, _d, lizenz in drittlizenzen.EIGENE_DATEIEN["desktop"]]
    return "\n".join([
        "# Software-Stückliste (Übersicht)",
        "",
        "Diese Datei wird erzeugt: `python tools/stueckliste.py uebersicht --schreiben`. Nicht von Hand ändern; ein Test",
        "vergleicht sie mit `requirements*.txt`, `Containerfile`, `compose.yaml` und den Build-Abläufen.",
        "",
        "Hier stehen die wichtigsten Bausteine. Bei einem Bereich („ab …, unter …“) nimmt der Build die neueste passende Version.",
        "Was in einem Release **genau** steckt, auch alle mitgezogenen Pakete, steht in den Stücklisten (SBOM, Format CycloneDX)",
        f"`SHS-Stueckliste-….cdx.json` beim [jeweiligen Release]({RELEASES}).",
        "",
        "## Desktop (Windows, macOS, Linux)",
        "",
        "| Baustein | Version | Wofür |",
        "|---|---|---|",
        f"| Python | {werkzeuge['Python']} | Laufzeit, im Programm enthalten |",
        *pakete("desktop"),
        f"| PyInstaller | {werkzeuge['PyInstaller']} | packt das Programm und startet es |",
        f"| Inno Setup | {werkzeuge['Inno Setup']} | Setup-Datei für Windows |",
        f"| AppImage-Runtime | {werkzeuge['AppImage-Runtime']} | AppImage für Linux |",
        "",
        "## Web-Version (Container)",
        "",
        "| Baustein | Version | Wofür |",
        "|---|---|---|",
        f"| Python (Image `python:{python_web}-slim`, Debian) | {python_web} | Laufzeit der Web-Version |",
        *pakete("web"),
        f"| PostgreSQL (eigenes Image) | {images()['PostgreSQL'][0]} | Datenbank |",
        f"| Caddy (eigenes Image) | {images()['Caddy'][0]} | verschlüsselte Verbindung (HTTPS) |",
        "",
        "## Schriften und Symbole",
        "",
        "| Baustein | Quelle | Lizenz |",
        "|---|---|---|",
        *eigene,
        "",
    ])


def main(argumente: list[str]) -> int:
    match argumente:
        case ["desktop", paket, *rest] if paket in PAKETE and len(rest) <= 1:
            liste, unklar = desktop(paket, json.loads(INHALT.read_text(encoding="utf-8")))
            ordner = Path(rest[0] if rest else "Output")
            ordner.mkdir(parents=True, exist_ok=True)
            ziel = ordner / f"SHS-Stueckliste-{_lesen('version.txt').strip()}-{paket}.cdx.json"
            _schreiben(ziel, liste)
            if unklar:
                print("Ohne Zuordnung (stehen als einzelne Datei in der Liste): " + ", ".join(unklar))
        case ["images"]:
            for anzeige, (_version, name) in images().items():
                print(anzeige, name)
        case ["pruefen", *dateien] if dateien:
            for datei in dateien:
                print(pruefen(Path(datei).name, _laden(datei)))
        case ["ergaenzen", datei, ordner]:
            liste = _laden(datei)
            print(f"{ergaenzen(liste, Path(ordner))} eingebaute Bibliotheken nachgetragen")
            _schreiben(Path(datei), liste)
        case ["uebersicht"]:
            if not UEBERSICHT.is_file() or UEBERSICHT.read_text(encoding="utf-8") != uebersicht():
                print("STUECKLISTE.md passt nicht mehr: python tools/stueckliste.py uebersicht --schreiben")
                return 1
            print("STUECKLISTE.md passt")
        case ["uebersicht", "--schreiben"]:
            UEBERSICHT.write_text(uebersicht(), encoding="utf-8", newline="\n")
            print("STUECKLISTE.md geschrieben")
        case _:
            raise SystemExit(__doc__)
    return 0


if __name__ == "__main__":
    for strom in (sys.stdout, sys.stderr):  # Windows-Runner: Umlaute
        strom.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
