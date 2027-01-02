"""Gleicht Software-Stücklisten (CycloneDX) mit den öffentlichen Datenbanken bekannter Schwachstellen ab (Marco 02.01.2027).

    python tools/pruefung/cve_abgleich.py <datei.cdx.json>...        # Stücklisten von Hand angeben
    python tools/pruefung/cve_abgleich.py --release [vX.Y.Z]         # die des (neuesten) Releases laden (braucht gh)

Das Ergebnis landet als Bericht in _unveroeffentlicht/ (nicht im Repo) und wird nie woanders abgelegt. Auf dem Bildschirm
stehen nur Zahlen. Gesendet werden nur Namen und Versionen der Bausteine, und zwar an OSV (api.osv.dev) und die NVD.

Was der Abgleich nicht kann: Er sagt nicht, ob eine Schwachstelle im SHS-Programm überhaupt erreichbar ist. Bausteine ohne
Version, aus fremden Paketquellen oder ohne passende Datenbank stehen im Bericht unter „von Hand prüfen“. Kennt OSV ein einzelnes
Paket nicht, sieht das allerdings genauso aus wie „kein Treffer“; das lässt sich dort nicht unterscheiden.
"""
from __future__ import annotations

import datetime
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PROJEKT = Path(__file__).resolve().parents[2]
ZIEL = PROJEKT / "_unveroeffentlicht"
OSV = "https://api.osv.dev/v1/querybatch"
NVD = "https://services.nvd.nist.gov/rest/json/cves/2.0"
NVD_PAUSE = 7  # Sekunden; ohne Schlüssel sind 5 Abfragen je 30 Sekunden erlaubt
# Hersteller und Produkt in der NVD für Bausteine, die OSV nicht kennt.
NVD_PRODUKTE = {
    "python": "python:python", "openssl": "openssl:openssl", "sqlite": "sqlite:sqlite", "postgresql": "postgresql:postgresql",
    "expat": "libexpat_project:libexpat", "zlib": "zlib:zlib", "zstd": "facebook:zstandard", "qt": "qt:qt",
    "libtiff": "libtiff:libtiff", "libwebp": "webmproject:libwebp", "openjpeg": "uclouvain:openjpeg", "freetype": "freetype:freetype",
    "harfbuzz": "harfbuzz_project:harfbuzz", "littlecms": "littlecms:little_cms", "libavif": "aomedia:libavif",
    "libpng": "libpng:libpng", "libjpeg-turbo": "libjpeg-turbo:libjpeg-turbo", "xz": "tukaani:xz", "bzip2": "bzip:bzip2", "brotli": "google:brotli",
}


def zerlegen(purl: str) -> tuple[str, str, str, dict[str, str]]:
    """Art, voller Name, Version und Zusätze einer Paketangabe („pkg:deb/debian/libssl3t64@3.5.10?upstream=openssl“)."""
    kern, _, zusatz = purl.removeprefix("pkg:").partition("?")
    kern = kern.partition("#")[0]
    pfad, _, version = kern.partition("@")
    art, _, name = pfad.partition("/")
    entschluesselt = urllib.parse.unquote
    return art, entschluesselt(name), entschluesselt(version), {k: v[0] for k, v in urllib.parse.parse_qs(zusatz.replace("+", "%2B")).items()}


# Syft meldet manche Bibliothek zweimal, einmal als Systempaket und einmal allgemein nach dem Inhalt der Datei. Es zählt das
# Systempaket: Debian baut Korrekturen ein, ohne dass sich die allgemeine Versionsnummer ändert.
SYSTEMNAMEN = {"xz": "xz-utils", "zstd": "libzstd", "sqlite": "sqlite3"}


def _vom_system(teil: dict, systemversionen: dict[str, str]) -> bool:
    """Meldet Syft hier nur noch einmal ein Systempaket? Eingebaute Bibliotheken (shs:enthalten_in) sind eigene Exemplare."""
    version = systemversionen.get(SYSTEMNAMEN.get(teil["name"].lower(), teil["name"].lower()), "")
    eigenes = any(p["name"].startswith("shs:") for p in teil.get("properties", []))
    return not eigenes and bool(teil.get("version")) and version.rpartition(":")[2].startswith(teil["version"].rpartition(":")[2])


def osv_abfrage(teil: dict, system_version: str = "") -> tuple[str, str, str] | None:
    """Ökosystem, Name, Version für OSV; None, wenn OSV diese Art nicht kennt."""
    art, name, version, zusatz = zerlegen(teil.get("purl") or "")
    if not version:
        return None
    if art == "pypi":
        return "PyPI", name, version
    if art == "golang":
        return "Go", name, version.removeprefix("v")
    if art in ("deb", "apk"):
        system, _, paket = name.partition("/")
        system = system.lower()  # Syft schreibt manchmal „Debian“
        if "pgdg" in version:  # Pakete des PostgreSQL-Projekts, OSV führt nur die von Debian
            return None
        stand = zusatz.get("distro", "").rpartition("-")[2]
        if not stand[:1].isdigit():
            stand = system_version
        # OSV führt diese Systeme nach Quellpaketen; das Binärpaket allein (libssl3t64) fände still nichts.
        quelle, _, quellversion = zusatz.get("upstream", "").partition("@")
        name, version = quelle or paket, quellversion or version
        if system == "debian":
            return f"Debian:{stand.split('.')[0]}", name, version
        if system == "ubuntu":
            return f"Ubuntu:{stand}:LTS", name, version
        if system == "alpine":
            return f"Alpine:v{'.'.join(stand.split('.')[:2])}", name, version
    return None


def _holen(anfrage: urllib.request.Request | str) -> dict:
    for versuch in range(3):
        try:
            with urllib.request.urlopen(anfrage, timeout=60) as antwort:
                return json.load(antwort)
        except (urllib.error.URLError, TimeoutError):
            if versuch == 2:
                raise
            time.sleep(NVD_PAUSE)
    raise AssertionError


def unbekannte_systeme(systeme: set[str], fragen) -> set[str]:
    """Systeme, zu denen OSV gar nichts hat (z. B. noch zu neu). Probe: Zu einem uralten OpenSSL muss es Treffer geben."""
    probe = {s: (s, "openssl", "0.0.1") for s in systeme if s not in ("PyPI", "Go")}
    treffer = fragen(sorted(probe.values())) if probe else {}
    return {s for s, abfrage in probe.items() if not treffer[abfrage]}


def osv(abfragen: list[tuple[str, str, str]]) -> dict[tuple[str, str, str], list[str]]:
    treffer: dict[tuple[str, str, str], list[str]] = {a: [] for a in abfragen}
    offen: list[tuple[tuple[str, str, str], str | None]] = [(a, None) for a in treffer]
    while offen:
        stapel, offen = offen[:500], offen[500:]
        fragen = [{"package": {"ecosystem": s, "name": n}, "version": v, **({"page_token": seite} if seite else {})}
                  for (s, n, v), seite in stapel]
        antwort = _holen(urllib.request.Request(OSV, json.dumps({"queries": fragen}).encode(), {"Content-Type": "application/json"}))
        for (abfrage, _seite), ergebnis in zip(stapel, antwort["results"], strict=True):
            treffer[abfrage] += [v["id"] for v in ergebnis.get("vulns", [])]
            if weiter := ergebnis.get("next_page_token"):
                offen.append((abfrage, weiter))
    return treffer


def _stelle(version: str) -> tuple:
    """Vergleichbare Form einer Version; Buchstaben (1.0.2k) zählen nach der Zahl, 1.3.0 ist gleich 1.3."""
    teile = [(int(zahl), text) for zahl, text in re.findall(r"(\d+)([a-z]*)", version.lower())]
    while teile and teile[-1] == (0, ""):
        teile.pop()
    return tuple(teile)


def betroffen(eintrag: dict, produkt: str, version: str) -> bool | None:
    """Liegt die Version in einem als verwundbar gemeldeten Bereich? None: Der Eintrag nennt gar keine Versionen.
    Die NVD selbst liefert zum Produkt auch alle alten Meldungen."""
    hier, ergebnis = _stelle(version), False
    for angabe in (m for k in eintrag.get("configurations", []) for n in k["nodes"] for m in n["cpeMatch"]):
        teile = re.split(r"(?<!\\):", angabe["criteria"])
        if not angabe["vulnerable"] or ":".join(teile[3:5]) != produkt:
            continue
        if teile[5] not in ("*", "-"):
            if _stelle(teile[5]) == hier and teile[6] in ("*", "-"):
                return True
            continue
        grenzen = (("versionStartIncluding", lambda g: hier >= g), ("versionStartExcluding", lambda g: hier > g),
                   ("versionEndIncluding", lambda g: hier <= g), ("versionEndExcluding", lambda g: hier < g))
        gesetzt = [(pruefung, angabe[name]) for name, pruefung in grenzen if name in angabe]
        if not gesetzt:
            ergebnis = None
        elif all(pruefung(_stelle(grenze)) for pruefung, grenze in gesetzt):
            return True
    return ergebnis


def nvd(name: str, version: str) -> tuple[list[str], list[str]] | None:
    """Kennungen aus der NVD (Treffer, Meldungen ohne Versionsangabe); None, wenn sie nicht (richtig) geantwortet hat."""
    produkt, eintraege, start = NVD_PRODUKTE[name], [], 0
    try:
        while True:
            antwort = _holen(NVD + "?" + urllib.parse.urlencode(
                {"virtualMatchString": f"cpe:2.3:a:{produkt}", "startIndex": start}) + "&noRejected")
            eintraege += [v["cve"] for v in antwort["vulnerabilities"]]
            start += antwort["resultsPerPage"]
            if start >= antwort["totalResults"] or not antwort["resultsPerPage"]:
                break
            time.sleep(NVD_PAUSE)
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
        return None
    urteil = {e["id"]: betroffen(e, produkt, version) for e in eintraege}
    return [i for i, u in urteil.items() if u], [i for i, u in urteil.items() if u is None]


def abgleichen(listen: dict[str, dict], osv_fragen=osv, nvd_fragen=nvd, warten=time.sleep) -> tuple[str, int, int]:
    """Bericht, Zahl der Bausteine mit Treffern und Zahl der von Hand zu prüfenden."""
    je_liste: dict[str, list[tuple[dict, tuple | None]]] = {}
    for datei, liste in listen.items():
        alle = liste["components"]
        system = next((t.get("version", "") for t in alle if t["type"] == "operating-system"), "")
        teile = [(t, osv_abfrage(t, system)) for t in alle if t["type"] not in ("operating-system", "data")]
        vorhanden = {a[1]: a[2] for _t, a in teile if a and a[0].split(":")[0] in ("Debian", "Ubuntu", "Alpine")}
        je_liste[datei] = [(t, a) for t, a in teile if a or not _vom_system(t, vorhanden)]
    unbekannt = unbekannte_systeme({a[0] for teile in je_liste.values() for _t, a in teile if a}, osv_fragen)
    osv_treffer = osv_fragen(sorted({a for teile in je_liste.values() for _t, a in teile if a}))
    nvd_treffer: dict[tuple[str, str], tuple[list[str], list[str]] | None] = {}
    zeilen, gefunden, offen = [], 0, 0
    for datei, teile in je_liste.items():
        mit, hand, nur_nvd = {}, set(), set()
        for teil, abfrage in teile:
            name, version = teil["name"], teil.get("version", "")
            if abfrage and abfrage[0] in unbekannt:
                hand.add(f"{name} {version} (OSV kennt {abfrage[0]} nicht)")
            elif abfrage:
                if ids := osv_treffer[abfrage]:
                    mit[f"{abfrage[1]} {abfrage[2]} ({abfrage[0]})"] = ids
            elif version and name.lower() in NVD_PRODUKTE:
                schluessel = (name.lower(), version)
                if schluessel not in nvd_treffer:
                    if nvd_treffer:
                        warten(NVD_PAUSE)
                    nvd_treffer[schluessel] = nvd_fragen(*schluessel)
                if (antwort := nvd_treffer[schluessel]) is None:
                    hand.add(f"{name} {version} (NVD hat nicht geantwortet)")
                    continue
                ids, ohne_version = antwort
                if ohne_version:
                    hand.add(f"{name} {version} (Meldung ohne Versionsangabe: {', '.join(ohne_version)})")
                if ids:
                    mit[f"{name} {version} (NVD)"] = ids
                else:
                    nur_nvd.add(f"{name} {version}")
            else:
                hand.add(f"{name} {version or '(ohne Version)'}")
        zeilen += [f"## {datei}", "", f"{len(teile)} Bausteine, {len(mit)} mit Treffern, {len(hand)} von Hand zu prüfen.", ""]
        for baustein, ids in sorted(mit.items(), key=lambda e: e[0].lower()):
            korrigiert = [i for i in ids if re.match(r"(DSA|DLA|USN)-", i)]
            hinweis = f" **Korrektur vom System verfügbar: {', '.join(korrigiert)}.**" if korrigiert else ""
            zeilen.append(f"- {baustein}: {', '.join(sorted(set(ids)))}.{hinweis}")
        zeilen += ["", "Von Hand prüfen: " + (", ".join(sorted(hand, key=str.lower)) or "nichts") + ".", ""]
        if nur_nvd:
            zeilen += ["Kein Treffer, aber nur in der NVD nachgesehen: " + ", ".join(sorted(nur_nvd, key=str.lower)) + ". Ganz neue Meldungen "
                       "wertet die NVD oft erst Wochen später aus, deshalb zusätzlich die Seite des Herstellers ansehen.", ""]
        gefunden, offen = gefunden + len(mit), offen + len(hand)
    return "\n".join(zeilen), gefunden, offen


def _vom_release(version: str | None) -> dict[str, dict]:
    with tempfile.TemporaryDirectory() as ordner:
        subprocess.run(["gh", "release", "download", *([version] if version else []), "--repo", "mbruver-source/SHS",
                        "--pattern", "SHS-Stueckliste-*.cdx.json", "--dir", ordner], check=True)
        return _laden(sorted(Path(ordner).glob("*.json")))


def _laden(dateien: list[Path]) -> dict[str, dict]:
    return {d.name: json.loads(d.read_text(encoding="utf-8")) for d in dateien}


def main(argumente: list[str]) -> int:
    if argumente[:1] == ["--release"] and len(argumente) <= 2:
        listen = _vom_release(argumente[1] if len(argumente) == 2 else None)
    elif argumente and not argumente[0].startswith("-"):
        listen = _laden([Path(a) for a in argumente])
    else:
        raise SystemExit(__doc__)
    jetzt = datetime.datetime.now()
    bericht, gefunden, offen = abgleichen(listen)
    ZIEL.mkdir(exist_ok=True)
    ziel = ZIEL / f"CVE-Abgleich-{jetzt:%Y-%m-%d-%H%M%S}.md"
    kopf = (f"# CVE-Abgleich der Stücklisten, {jetzt:%d.%m.%Y %H:%M}\n\nNicht veröffentlichen. Ein Treffer heißt nur, dass die Version in "
            "der Datenbank steht, nicht, dass das Programm betroffen ist.\n\n")
    ziel.write_text(kopf + bericht, encoding="utf-8")
    print(f"{len(listen)} Stücklisten: {gefunden} Bausteine mit Treffern, {offen} von Hand zu prüfen. Bericht: {ziel}")
    return 0


if __name__ == "__main__":
    for strom in (sys.stdout, sys.stderr):
        strom.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
