"""Tests für tools/drittlizenzen.py (THIRD_PARTY_LICENSES.txt, Marco 25.10.2026).

Statt echter Pakete liegen nachgebaute dist-info-Ordner in einem Temp-Ordner; die Suche
metadata.distribution() wird darauf umgelenkt. So hängen die Tests nicht davon ab, welche
Pakete in der Testumgebung installiert sind.
"""
import json
import io
import contextlib
import importlib.util
import tempfile
import unittest
from importlib import metadata
from pathlib import Path
from unittest import mock

_PFAD = Path(__file__).resolve().parent / "tools" / "drittlizenzen.py"
_SPEC = importlib.util.spec_from_file_location("drittlizenzen", _PFAD)
drittlizenzen = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(drittlizenzen)
Requirement = drittlizenzen.Requirement

MIT = "MIT License\n\nCopyright (c) Beispiel\n"


class TestDrittlizenzen(unittest.TestCase):
    def setUp(self):
        self._ordner = tempfile.TemporaryDirectory()
        self.ordner = Path(self._ordner.name)
        self.pakete = {}
        umlenkung = mock.patch.object(drittlizenzen.metadata, "distribution", self._distribution)
        umlenkung.start()
        self.addCleanup(umlenkung.stop)
        # Pythons LICENSE.txt fehlt z. B. beim System-Python von Debian/Ubuntu.
        python_lizenz = mock.patch.object(drittlizenzen, "_python_lizenz",
                                          return_value="PSF-Lizenz (Attrappe)\n")
        python_lizenz.start()
        self.addCleanup(python_lizenz.stop)
        self.addCleanup(self._ordner.cleanup)

    def _distribution(self, name):
        try:
            return self.pakete[drittlizenzen._norm(name)]
        except KeyError:
            raise metadata.PackageNotFoundError(name) from None

    def paket(self, name, requires=(), lizenzen=None, kopf=""):
        """Legt <name>-1.0.dist-info mit METADATA, RECORD und Lizenzdateien an."""
        info = self.ordner / f"{name}-1.0.dist-info"
        info.mkdir()
        zeilen = ["Metadata-Version: 2.1", f"Name: {name}", "Version: 1.0"]
        zeilen += [f"Requires-Dist: {angabe}" for angabe in requires]
        (info / "METADATA").write_text("\n".join(zeilen) + "\n" + kopf, encoding="utf-8")
        record = [f"{info.name}/METADATA,,"]
        for dateiname, text in (lizenzen or {}).items():
            (info / dateiname).write_text(text, encoding="utf-8")
            record.append(f"{info.name}/{dateiname},,")
        (info / "RECORD").write_text("\n".join(record) + "\n", encoding="utf-8")
        self.pakete[drittlizenzen._norm(name)] = metadata.PathDistribution(info)

    def erzeugen(self, *zeilen):
        with mock.patch.object(drittlizenzen, "_wurzeln",
                               return_value=[Requirement(z) for z in zeilen]):
            return drittlizenzen.erzeugen("web")

    def test_abhaengigkeiten_marker_und_extras(self):
        self.paket("haupt", requires=[
            "basis",
            'nur-mit-extra; extra == "zusatz"',
            'nie-hier; sys_platform == "keine-plattform"',
        ], lizenzen={"LICENSE": MIT})
        self.paket("basis", lizenzen={"LICENSE.txt": "BSD Basis\n"})
        self.paket("nur-mit-extra", lizenzen={"LICENSE": "Extra-Lizenz\n"})

        ohne = drittlizenzen._pakete([Requirement("haupt")])
        self.assertEqual(set(ohne), {"haupt", "basis"})
        mit = drittlizenzen._pakete([Requirement("haupt[zusatz]")])
        self.assertEqual(set(mit), {"haupt", "basis", "nur-mit-extra"})

    def test_fehlendes_paket_klare_meldung(self):
        self.paket("haupt", requires=["fehlt-noch"], lizenzen={"LICENSE": MIT})
        with self.assertRaises(SystemExit) as fehler:
            drittlizenzen._pakete([Requirement("haupt")])
        self.assertIn("Nicht installiert: fehlt-noch", str(fehler.exception))

    def test_paket_ohne_lizenzdatei_bricht_ab(self):
        self.paket("ohne-lizenz")
        with self.assertRaises(SystemExit) as fehler:
            self.erzeugen("ohne-lizenz")
        self.assertIn("Keine Lizenzdatei gefunden für: ohne-lizenz", str(fehler.exception))

    def test_doppelter_text_verweist_auf_erstes_paket(self):
        self.paket("aaa", lizenzen={"LICENSE": MIT})
        self.paket("bbb", lizenzen={"LICENSE": MIT})
        text = self.erzeugen("aaa", "bbb")
        self.assertEqual(text.count("Copyright (c) Beispiel"), 1)
        self.assertIn("LICENSE: gleicher Text wie bei aaa]", text)

    def test_qt_ohne_kommerzielle_lizenz_mit_lgpl_und_gpl(self):
        self.paket("PySide6_Essentials",
                   lizenzen={"LicenseRef-Qt-Commercial.txt": "Qt kommerziell\n"})
        text = self.erzeugen("PySide6_Essentials")
        self.assertNotIn("Qt kommerziell", text)
        self.assertIn("  PySide6_Essentials 1.0 - LGPL-3.0-only\n", text)
        self.assertIn("GNU Lesser General Public License Version 3 (LGPL-3.0)", text)
        self.assertIn("GNU LESSER GENERAL PUBLIC LICENSE", text)
        self.assertIn("GNU GENERAL PUBLIC LICENSE", text)

    def test_ohne_qt_keine_gpl_texte(self):
        self.paket("aaa", lizenzen={"LICENSE": MIT})
        text = self.erzeugen("aaa")
        self.assertNotIn("GNU LESSER GENERAL PUBLIC LICENSE", text)
        self.assertIn("Lizenz: siehe Lizenztext", text)
        self.assertIn(drittlizenzen.CONTAINER_HINWEIS, text)

    def test_lizenzbezeichnung_aus_metadaten(self):
        self.paket("aaa", lizenzen={"LICENSE": MIT}, kopf="License-Expression: MIT\n")
        self.assertIn("Lizenz: MIT\n", self.erzeugen("aaa"))

    def test_uebersicht_vorne_mit_version_und_lizenz(self):
        """Marco 01.11.2026: Übersicht je Komponente, vor den Volltexten und sortiert."""
        self.paket("bbb", lizenzen={"LICENSE": "B\n"}, kopf="License-Expression: BSD-3-Clause\n")
        self.paket("aaa", lizenzen={"LICENSE": MIT}, kopf="License-Expression: MIT\n")
        text = self.erzeugen("bbb", "aaa")
        uebersicht = text.split(drittlizenzen.TRENNER, 1)[0]
        self.assertIn("Übersicht / Overview:", uebersicht)
        self.assertIn("  Python ", uebersicht)
        self.assertLess(uebersicht.index("  aaa 1.0 - MIT\n"),
                        uebersicht.index("  bbb 1.0 - BSD-3-Clause\n"))
        with mock.patch.object(drittlizenzen, "_wurzeln", return_value=[Requirement("aaa")]):
            desktop = drittlizenzen.erzeugen("desktop").split(drittlizenzen.TRENNER, 1)[0]
        self.assertIn("  DejaVu-Schriften (PDF-Ausgabe) - Bitstream Vera", desktop)
        # Marco 01.11.2026: Symbole der Oberfläche (Tabler Icons) samt Lizenztext.
        self.assertIn("  Tabler Icons (Symbole der Oberfläche) - MIT", desktop)
        # Marco 21.11.2026: Schrift der Oberfläche (Desktop aus schrift/, Web siehe unten).
        self.assertIn("  Atkinson Hyperlegible Next (Schrift der Oberfläche) - SIL Open Font License 1.1",
                      desktop)
        # Seit 18.11.2026 liegen die Schriften auch im Web-Image (Sammel-PDF der Bewertungsbögen).
        with mock.patch.object(drittlizenzen, "_wurzeln", return_value=[Requirement("aaa")]):
            web = drittlizenzen.erzeugen("web").split(drittlizenzen.TRENNER, 1)[0]
        self.assertIn("  DejaVu-Schriften (PDF-Ausgabe) - Bitstream Vera", web)
        # Seit 21.11.2026 liefert auch die Web-Oberfläche die Schrift aus static/schrift/ aus.
        self.assertIn("  Atkinson Hyperlegible Next (Schrift der Oberfläche) - SIL Open Font License 1.1", web)
        with mock.patch.object(drittlizenzen, "_wurzeln", return_value=[Requirement("aaa")]):
            self.assertIn("Copyright (c) 2020-2026 Paweł Kuna", drittlizenzen.erzeugen("desktop"))

    def test_python_hinweis_nur_ausserhalb_von_windows(self):
        self.paket("aaa", lizenzen={"LICENSE": MIT})
        for plattform, erwartet in [("win32", False), ("linux", True), ("darwin", True)]:
            with self.subTest(plattform=plattform), \
                    mock.patch.object(drittlizenzen.sys, "platform", plattform), \
                    mock.patch.object(drittlizenzen, "_wurzeln",
                                      return_value=[Requirement("aaa")]):
                text = drittlizenzen.erzeugen("desktop")
                self.assertEqual(drittlizenzen.PYTHON_BIBLIOTHEKEN_HINWEIS in text, erwartet)

    def test_wurzeln_aus_den_requirements_dateien(self):
        namen = {req.name for req in drittlizenzen._wurzeln("desktop")}
        self.assertIn("PySide6", namen)
        namen = {req.name for req in drittlizenzen._wurzeln("web")}
        self.assertEqual(namen, {"psycopg2-binary", "Flask", "waitress", "reportlab"})


def _werkzeug(pfad: str):
    spec = importlib.util.spec_from_file_location(Path(pfad).stem, Path(__file__).resolve().parent / pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


stueckliste = _werkzeug("tools/stueckliste.py")
cve_abgleich = _werkzeug("tools/pruefung/cve_abgleich.py")


class TestStuecklisteDesktop(unittest.TestCase):
    """Die Software-Stückliste nennt, was PyInstaller eingepackt hat (Marco 02.01.2027)."""

    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.ordner = Path(ordner.name) / "site-packages"
        self.ordner.mkdir()
        self.pakete = [self._paket(n, v, d) for n, v, d in (
            ("PySide6_Essentials", "6.12.1", ["PySide6/QtCore.pyd", "PySide6/__init__.py"]),
            ("PySide6_WebEngine", "6.12.1.140", ["PySide6/QtWebEngine.pyd", "PySide6/__init__.py"]),
            ("reportlab", "5.2.0", ["reportlab/__init__.py"]), ("pypdf", "7.4.2", ["pypdf/__init__.py"]),
            ("pyzipper", "0.4.0", ["pyzipper/__init__.py"]), ("pyinstaller", "6.22.3", ["PyInstaller/__init__.py"]),
            ("nur-installiert", "1.0", ["nur_installiert.py"]))]
        for name, ersatz in (("distributions", lambda **_ort: self.pakete),
                             ("distribution", lambda n: next(p for p in self.pakete if p.metadata["Name"] == n))):
            umlenkung = mock.patch.object(stueckliste.metadata, name, ersatz)
            umlenkung.start()
            self.addCleanup(umlenkung.stop)
        self.inhalt = {"pure": [[n, str(self.ordner / f"{n}/__init__.py"), "PYMODULE"] for n in ("PySide6", "reportlab", "pypdf", "pyzipper")],
                       "binaries": [["PySide6/QtCore.pyd", str(self.ordner / "PySide6/QtCore.pyd"), "EXTENSION"]]}

    def _paket(self, name, version, dateien, sbom=None):
        if sbom:
            dateien = [*dateien, f"{name}-{version}.dist-info/sboms/teile.cdx.json"]
        info = self.ordner / f"{name}-{version}.dist-info"
        info.mkdir()
        if sbom:
            (info / "sboms").mkdir()
            (info / "sboms" / "teile.cdx.json").write_text(json.dumps(sbom), encoding="utf-8")
        for datei in dateien:  # fehlende Dateien ließe importlib.metadata weg
            (self.ordner / datei).parent.mkdir(parents=True, exist_ok=True)
            (self.ordner / datei).touch()
        (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\nLicense: MIT\n", encoding="utf-8")
        (info / "RECORD").write_text("".join(f"{d},,\n" for d in dateien), encoding="utf-8")
        return metadata.PathDistribution(info)

    def _teile(self, paket="Windows"):
        liste, unklar = stueckliste.desktop(paket, self.inhalt)
        return {t["name"]: t for t in liste["components"]}, unklar, liste

    def test_nur_was_eingepackt_ist(self):
        teile, unklar, liste = self._teile()
        self.assertEqual(unklar, [])
        self.assertEqual((teile["pypdf"]["version"], teile["pypdf"]["purl"]), ("7.4.2", "pkg:pypi/pypdf@7.4.2"))
        self.assertEqual(teile["Qt"]["version"], "6.12.1")
        self.assertIn("Python", teile)
        self.assertIn("pyinstaller", teile)
        self.assertNotIn("nur-installiert", teile)
        # PySide6/__init__.py steht in jedem Teilpaket und beweist keines davon
        self.assertNotIn("PySide6_WebEngine", teile)
        self.pakete.reverse()  # gilt unabhängig davon, welches Paket zuerst kommt
        self.assertNotIn("PySide6_WebEngine", self._teile()[0])
        self.assertEqual(set(liste["dependencies"][0]["dependsOn"]), {t["bom-ref"] for t in liste["components"]})

    def test_zusatz_je_paket(self):
        self.assertIn("Inno Setup", self._teile("Windows")[0])
        self.assertNotIn("Inno Setup", self._teile("Linux")[0])
        self.assertIn("AppImage-Runtime", self._teile("Linux")[0])

    def test_unbekannte_datei_wird_genannt(self):
        self.inhalt["binaries"].append(["fremd.dll", str(self.ordner.parent / "woanders" / "fremd.dll"), "BINARY"])
        teile, unklar, _liste = self._teile()
        self.assertEqual(unklar, ["fremd.dll"])
        self.inhalt["binaries"].append(self._binaerdatei("libcrypto-3-x64.dll", b"OpenSSL 3.0.1 14 Dec 2021", "anderes"))
        self.assertEqual(self._teile()[1], ["fremd.dll"])  # erkanntes OpenSSL gilt nicht als unbekannt
        self.assertEqual(teile["fremd.dll"]["type"], "file")

    def _binaerdatei(self, name, inhalt, *ordner):
        pfad = self.ordner.parent.joinpath(*ordner, name)
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(inhalt)
        return [name, str(pfad), "BINARY"]

    def test_fremdes_openssl_mit_version(self):
        self.inhalt["binaries"] += [self._binaerdatei("libcrypto-3-x64.dll", b"\0OpenSSL 3.0.1 14 Dec 2021\0", "anderes"),
                                    self._binaerdatei("libssl-3-x64.dll", b"", "anderes")]
        _teile, unklar, liste = self._teile()
        fremd = [t for t in liste["components"] if t["name"] == "openssl" and t["version"] == "3.0.1"]
        self.assertEqual(len(fremd), 1)
        self.assertEqual([p["value"] for p in fremd[0]["properties"]], ["libcrypto-3-x64.dll", "libssl-3-x64.dll"])
        self.assertEqual(len({t["bom-ref"] for t in liste["components"]}), len(liste["components"]))

    def test_windows_laufzeit(self):
        self.assertNotIn("Microsoft Visual C++ Runtime", self._teile()[0])
        self.inhalt["binaries"].append(self._binaerdatei("VCRUNTIME140.dll", b"", "anderes"))
        teile, unklar, _liste = self._teile()
        self.assertIn("Microsoft Visual C++ Runtime", teile)
        self.assertEqual(unklar, [])

    def test_bibliothek_in_python_oder_vom_system(self):
        fest = self._binaerdatei("pyexpat.so", b"expat_9.9.9")[1]
        dynamisch = self._binaerdatei("pyexpat2.so", b"\0libexpat.so.1\0")[1]
        for datei, system, erwartet in ((fest, {"expat", "zlib"}, True), (dynamisch, {"expat", "zlib"}, False), (dynamisch, {"zlib"}, True)):
            with self.subTest(datei=datei, system=system):
                namen = [t["name"] for t in stueckliste._bibliotheken_von_python({"pyexpat": datei}, system)]
                self.assertEqual(namen, ["expat"] if erwartet else [])
        self.assertEqual([t["name"] for t in stueckliste._bibliotheken_von_python({}, set())], ["zlib"])

    def test_systempaket(self):
        zlib = {"name": "libstdc++6", "version": "14.2-1", "quelle": "gcc-14", "quellversion": "14.2-1", "arch": "amd64"}
        self.inhalt["binaries"].append(self._binaerdatei("libstdc++.so.6", b"", "usr"))
        with mock.patch.object(stueckliste, "_systempaket", return_value=zlib), \
                mock.patch.object(stueckliste.platform, "freedesktop_os_release", create=True, return_value={"ID": "debian", "VERSION_ID": "13"}):
            teile, unklar, _liste = self._teile("Linux")
        self.assertEqual(unklar, [])
        self.assertEqual(teile["libstdc++6"]["purl"], "pkg:deb/debian/libstdc%2B%2B6@14.2-1?arch=amd64&distro=debian-13&upstream=gcc-14%4014.2-1")
        self.assertEqual(cve_abgleich.osv_abfrage(teile["libstdc++6"]), ("Debian:13", "gcc-14", "14.2-1"))

    def _pillow(self):
        def teil(ref, name, version, **mehr):
            return {"type": "library", "bom-ref": ref, "name": name, "version": version, **mehr}
        erweiterung = "pkg:pypi/pillow@13#c-ext/PIL."
        return self._paket("pillow", "13", ["PIL/_imaging.so", "pillow.libs/libtiff-e1eff39f.so.6", "pillow.libs/libneu-e1eff39f.so.1"], {
            "components": [teil(erweiterung + "_imaging", "PIL._imaging", "13"), teil(erweiterung + "_webp", "PIL._webp", "13"),
                           teil("tiff", "libtiff", "4.7"), teil("lzma", "XZ Utils (liblzma)", "5.8"), teil("webp", "libwebp", "1.6"),
                           teil("xcb", "libxcb", "1.17"), teil("iq", "libimagequant", "4.4"), teil("bau", "pybind11", "3", scope="excluded")],
            "dependencies": [{"ref": erweiterung + "_imaging", "dependsOn": ["tiff", "xcb", "iq", "bau"]}, {"ref": "tiff", "dependsOn": ["lzma"]},
                             {"ref": erweiterung + "_webp", "dependsOn": ["webp"]}]})

    def test_eingebaute_bibliotheken_aus_der_liste_des_pakets(self):
        pillow = self._pillow()
        dateien = [str(pillow.locate_file(d)) for d in pillow.files if ".so" in str(d)]

        def namen(module):
            return {t["name"]: t.get("version") for t in stueckliste._eingebaute_bibliotheken(pillow, module, dateien)}
        self.assertEqual(namen({"PIL._imaging"}), {"libtiff": "4.7", "xz": "5.8", "neu": None})
        self.assertEqual(namen(None), {"libtiff": "4.7", "xz": "5.8", "neu": None, "libwebp": "1.6"})
        (self.ordner / "PIL/_imaging.so").write_bytes(b"libxcb-1234.so")
        self.assertIn("libxcb", namen({"PIL._imaging"}))

    def test_namen_der_mac_bibliotheken(self):
        teile = stueckliste._eingebaute_bibliotheken(self.pakete[2], None, [f"x/reportlab/.dylibs/{n}" for n in (
            "liblcms2.2.dylib", "libopenjp2.2.5.4.dylib", "libpng16.16.dylib", "libfreetype.6.dylib", "libz.dylib")])
        self.assertEqual([t["name"] for t in teile], ["littlecms", "openjpeg", "libpng", "freetype", "z"])

    def test_liste_von_auditwheel(self):
        rpm = "pkg:rpm/centos/krb5-libs@1.15.1-55.el7_9"
        paket = self._paket("psycopg2-binary", "2.9", ["psycopg2_binary.libs/libkrb5-fcafa220.so.3.3"], {"components": [
            {"type": "library", "bom-ref": "selbst", "name": "psycopg2_binary", "version": "2.9"},
            *[{"type": "library", "bom-ref": f"{rpm}#{n}", "name": "krb5-libs", "version": "1.15.1-55.el7_9", "purl": rpm} for n in "ab"]]})
        teile = stueckliste._eingebaute_bibliotheken(paket, None, ["x/psycopg2_binary.libs/libkrb5-fcafa220.so.3.3"])
        self.assertEqual([(t["name"], t["purl"]) for t in teile], [("krb5-libs", rpm)])

    def test_qt_plugins_sind_keine_fremden_bibliotheken(self):
        qt = self.pakete[0]
        teile = stueckliste._eingebaute_bibliotheken(qt, set(), [
            "x/PySide6/Qt/lib/libicuuc.so.73", "x/PySide6/Qt/lib/libQt6Core.so.6", "x/PySide6/Qt/plugins/platforms/libqxcb.so", "x/PySide6/opengl32sw.dll"])
        self.assertEqual([(t["name"], t.get("version")) for t in teile], [("icu", "73"), ("Mesa", None)])

    def test_web_image_ergaenzen(self):
        self.pakete.append(self._pillow())
        self.pakete.append(self._paket("psycopg2-binary", "2.9", ["psycopg2_binary.libs/libcrypto-fb8d5b21.so.3", "psycopg2_binary.libs/libpq-a17e3caa.so.5"]))
        (self.ordner / "psycopg2_binary.libs/libcrypto-fb8d5b21.so.3").write_bytes(b"OpenSSL 3.0.1 14 Dec 2021")
        self._binaerdatei("pyexpat.cpython-314.so", b"expat_2.11.0", "lib-dynload")
        self._binaerdatei("_decimal.cpython-314.so", b"\0libmpdec.so.4\0", "lib-dynload")  # vom System, steht schon in der Liste von Syft
        liste = {"components": [{"bom-ref": "pkg:generic/libtiff@4.7", "name": "libtiff", "version": "4.7"}]}
        self.assertEqual(stueckliste.ergaenzen(liste, self.ordner.parent), 6)
        self.assertEqual({t["name"]: t.get("version") for t in liste["components"]},
                         {"libtiff": "4.7", "xz": "5.8", "libwebp": "1.6", "neu": None, "openssl": "3.0.1", "libpq": None, "expat": "2.11.0"})
        self._binaerdatei("_decimal.cpython-314.so", b"fest eingebaut", "lib-dynload")
        self.assertEqual(stueckliste.ergaenzen(liste, self.ordner.parent), 1)
        self.assertEqual(liste["components"][-1]["name"], "libmpdec")
        import decimal
        teile = stueckliste._bibliotheken_von_python({"_decimal": str(self.ordner.parent / "lib-dynload/_decimal.cpython-314.so")}, set())
        self.assertIn(("libmpdec", decimal.__libmpdec_version__), [(t["name"], t.get("version")) for t in teile])
        with self.assertRaisesRegex(SystemExit, "site-packages"):
            stueckliste.ergaenzen(liste, self.ordner)

    def test_unvollstaendige_liste_bleibt_nicht_liegen(self):
        def liste(*namen):
            return {"bomFormat": "CycloneDX", "components": [{"bom-ref": n, "name": n, "version": "1"} for n in namen]}
        ziel = self.ordner.parent / "SHS-Stueckliste-1-Container-PostgreSQL-amd64.cdx.json"
        doppelt = liste("PostgreSQL", "openssl", "openssl")
        for schlecht, meldung in ((liste("openssl"), "postgresql"), (doppelt, "doppelte"), ({**liste("postgresql", "openssl"), "bomFormat": "x"}, "Format")):
            with self.subTest(meldung), self.assertRaisesRegex(SystemExit, meldung):
                stueckliste._schreiben(ziel, schlecht)
            self.assertFalse(ziel.exists())
        with contextlib.redirect_stdout(io.StringIO()):
            stueckliste._schreiben(ziel, liste("PostgreSQL", "openssl"))
        self.assertTrue(ziel.exists())
        with self.assertRaisesRegex(SystemExit, "pyside6_essentials"):
            stueckliste.pruefen("SHS-Stueckliste-1-Windows.cdx.json", liste("python"))
        web = liste("python", "flask", "waitress", "psycopg2-binary", "reportlab", "openssl", "pillow", "libjpeg-turbo", "expat")
        stueckliste.pruefen("SHS-Stueckliste-1-Container-Web-amd64.cdx.json", web)
        for teil in web["components"]:
            ohne = {**web, "components": [{k: v for k, v in t.items() if k != "version" or t is not teil} for t in web["components"]]}
            with self.subTest(teil["name"]), self.assertRaisesRegex(SystemExit, teil["name"]):
                stueckliste.pruefen("SHS-Stueckliste-1-Container-Web-amd64.cdx.json", ohne)

    def test_fehlender_baustein_bricht_ab(self):
        self.inhalt["pure"] = [z for z in self.inhalt["pure"] if z[0] != "pypdf"]
        with self.assertRaisesRegex(SystemExit, "pypdf"):
            self._teile()

    def test_modulname(self):
        for name, erwartet in (("PIL\\_imaging.cp314-win_amd64.pyd", "PIL._imaging"), ("_ssl.pyd", "_ssl"),
                               ("python3.14/lib-dynload/_ssl.cpython-314-x86_64-linux-gnu.so", "_ssl")):
            self.assertEqual(stueckliste._modulname(name), erwartet)


class TestStuecklisteUebersicht(unittest.TestCase):
    def test_uebersicht_passt_zu_den_dateien(self):
        self.assertEqual(stueckliste.UEBERSICHT.read_text(encoding="utf-8"), stueckliste.uebersicht(),
                         "veraltet: python tools/stueckliste.py uebersicht --schreiben")

    def test_uebersicht_haengt_an_allen_quellen(self):
        echt = stueckliste._lesen
        for datei, alt, neu in (("compose.yaml", "image: postgres:16.", "image: postgres:15."), ("Containerfile", "FROM python:3.", "FROM python:2."),
                                (".github/workflows/build-installer.yml", "pyinstaller==6", "pyinstaller==5")):
            with self.subTest(datei=datei), mock.patch.object(
                    stueckliste, "_lesen", lambda d, datei=datei, alt=alt, neu=neu: echt(d).replace(alt, neu) if d == datei else echt(d)):
                self.assertNotEqual(stueckliste.UEBERSICHT.read_text(encoding="utf-8"), stueckliste.uebersicht())
        with mock.patch.object(stueckliste.drittlizenzen, "_wurzeln", return_value=[Requirement("neues-paket>=1")]), \
                self.assertRaisesRegex(SystemExit, "neues-paket"):
            stueckliste.uebersicht()

    def test_ausgabe_der_images_fuer_die_ci(self):
        with contextlib.redirect_stdout(io.StringIO()) as ausgabe:
            stueckliste.main(["images"])
        self.assertRegex(ausgabe.getvalue(), r"\APostgreSQL docker\.io/library/postgres@sha256:[0-9a-f]{64}\nCaddy docker\.io/library/caddy@sha256:[0-9a-f]{64}\n\Z")

    def test_images_wie_in_der_container_verwaltung(self):
        import container_verwaltung
        self.assertEqual([name for _v, name in stueckliste.images().values()], [container_verwaltung.DB_IMAGE, container_verwaltung.PROXY_IMAGE])


class TestCveAbgleich(unittest.TestCase):
    def test_systempakete_nach_quellpaket(self):
        for purl, erwartet in (
                ("pkg:deb/debian/libssl3t64@3.5.10-1~deb13u1?arch=amd64&distro=debian-13.8&upstream=openssl", ("Debian:13", "openssl", "3.5.10-1~deb13u1")),
                ("pkg:deb/debian/libcap2@1%3A2.75-10%2Bb3?distro=debian-13&upstream=libcap2%401%3A2.75-10", ("Debian:13", "libcap2", "1:2.75-10")),
                ("pkg:deb/ubuntu/libexpat1@2.4.7-1?distro=ubuntu-22.04&upstream=expat", ("Ubuntu:22.04:LTS", "expat", "2.4.7-1")),
                ("pkg:apk/alpine/libcrypto3@3.5.9-r0?distro=alpine-3.24.4&upstream=openssl", ("Alpine:v3.24", "openssl", "3.5.9-r0")),
                ("pkg:deb/debian/libgcc-s1@14.2.0-19?distro=debian&upstream=gcc-14", ("Debian:13", "gcc-14", "14.2.0-19")),
                ("pkg:golang/github.com/caddyserver/caddy/v2@v2.11.9", ("Go", "github.com/caddyserver/caddy/v2", "2.11.9")),
                ("pkg:pypi/pypdf@7.4.2", ("PyPI", "pypdf", "7.4.2")), ("pkg:generic/python@3.14.11", None), ("pkg:generic/xz", None), ("", None)):
            with self.subTest(purl=purl):
                self.assertEqual(cve_abgleich.osv_abfrage({"purl": purl}, "13.8"), erwartet)

    def test_versionsbereich(self):
        def eintrag(**grenzen):
            kriterium = {"vulnerable": True, "criteria": f"cpe:2.3:a:openssl:openssl:{grenzen.pop('genau', '*')}:*:*:*:*:*:*:*", **grenzen}
            return {"configurations": [{"nodes": [{"cpeMatch": [kriterium]}]}]}
        bereich = eintrag(versionStartIncluding="3.5.0", versionEndExcluding="3.5.10")
        for version, erwartet in (("3.5.9", True), ("3.5.0", True), ("3.5.10", False), ("3.4.9", False)):
            self.assertEqual(cve_abgleich.betroffen(bereich, "openssl:openssl", version), erwartet, version)
        self.assertFalse(cve_abgleich.betroffen(bereich, "anderer:openssl", "3.5.9"))
        self.assertFalse(cve_abgleich.betroffen(eintrag(versionEndExcluding="4", vulnerable=False), "openssl:openssl", "3.5.9"))
        self.assertTrue(cve_abgleich.betroffen(eintrag(genau="1.0.2k"), "openssl:openssl", "1.0.2k"))
        self.assertFalse(cve_abgleich.betroffen(eintrag(genau="1.0.2k"), "openssl:openssl", "1.0.2l"))
        self.assertIsNone(cve_abgleich.betroffen(eintrag(), "openssl:openssl", "3.5.9"))  # nennt keine Versionen: von Hand prüfen
        self.assertTrue(cve_abgleich.betroffen(eintrag(versionEndIncluding="1.3"), "openssl:openssl", "1.3.0"))
        self.assertFalse(cve_abgleich.betroffen(eintrag(versionEndIncluding="1.3"), "openssl:openssl", "1.3.1"))
        self.assertFalse(cve_abgleich.betroffen(eintrag(versionStartExcluding="1.3"), "openssl:openssl", "1.3"))
        self.assertTrue(cve_abgleich.betroffen(eintrag(versionStartExcluding="1.3"), "openssl:openssl", "1.3.1"))

    def test_alle_seiten_werden_geholt(self):
        antworten = [{"results": [{"vulns": [{"id": "A"}], "next_page_token": "x"}, {}]}, {"results": [{"vulns": [{"id": "B"}]}]}]
        with mock.patch.object(cve_abgleich, "_holen", side_effect=antworten):
            self.assertEqual(cve_abgleich.osv([("PyPI", "a", "1"), ("PyPI", "b", "1")]), {("PyPI", "a", "1"): ["A", "B"], ("PyPI", "b", "1"): []})

        def seite(kennung, **kriterium):
            treffer = {"vulnerable": True, "criteria": "cpe:2.3:a:zlib:zlib:*:*:*:*:*:*:*:*", **kriterium}
            return {"totalResults": 2, "resultsPerPage": 1, "vulnerabilities": [{"cve": {"id": kennung, "configurations": [{"nodes": [{"cpeMatch": [treffer]}]}]}}]}
        with mock.patch.object(cve_abgleich, "_holen", side_effect=[seite("A"), seite("B", versionEndExcluding="2")]), \
                mock.patch.object(cve_abgleich.time, "sleep"):
            self.assertEqual(cve_abgleich.nvd("zlib", "1.3"), (["B"], ["A"]))

    def test_bericht_nur_im_gesperrten_ordner(self):
        self.assertEqual(cve_abgleich.ZIEL.name, "_unveroeffentlicht")
        self.assertIn("_unveroeffentlicht/", (cve_abgleich.PROJEKT / ".gitignore").read_text(encoding="utf-8"))

    def test_was_osv_nicht_kennt_wird_genannt(self):
        def system(name, version, distro):
            return {"type": "library", "name": name, "version": version, "purl": f"pkg:deb/debian/{name}@{version}?distro={distro}"}
        eigenes = {"type": "library", "name": "expat", "version": "2.9", "purl": "pkg:generic/expat@2.9", "properties": [{"name": "shs:enthalten_in", "value": "Python"}]}
        liste = {"components": [system("expat", "2.9-1", "debian-13"), system("neu", "1", "debian-99"), system("libpq5", "19.0-1.pgdg13", "debian-13"), eigenes,
                                {"type": "library", "name": "zstd", "version": "1.5", "purl": "pkg:generic/zstd@1.5"}, system("libzstd", "1:1.5-2", "debian-13"),
                                {"type": "library", "name": "xz", "version": "9", "purl": "pkg:generic/xz@9"}, system("xz-utils", "5.8-1", "debian-13")]}
        shadow = {"type": "library", "name": "shadow", "version": "1:4.17-1"}
        liste["components"] += [{**shadow, "purl": "pkg:deb/Debian/passwd@1:4.17-1?distro=debian-13&upstream=shadow"}, {**shadow, "purl": "pkg:generic/shadow@1:4.17-1"}]
        bericht, gefunden, offen = cve_abgleich.abgleichen(
            {"a": liste}, lambda fragen: {f: ["ALT"] if f[2] == "0.0.1" and f[0] == "Debian:13" else [] for f in fragen}, lambda n, v: (["CVE-9"], ["CVE-0"]), lambda s: None)
        self.assertIn("neu 1 (OSV kennt Debian:99 nicht)", bericht)
        self.assertIn("libpq5 19.0-1.pgdg13", bericht)
        self.assertIn("- expat 2.9 (NVD): CVE-9.", bericht)  # eigenes Exemplar neben dem gleichnamigen Systempaket
        self.assertIn("- xz 9 (NVD): CVE-9.", bericht)  # andere Version als das Systempaket
        self.assertNotIn("zstd", bericht)
        self.assertNotIn("shadow", bericht)
        self.assertIn("expat 2.9 (Meldung ohne Versionsangabe: CVE-0)", bericht)
        self.assertEqual((gefunden, offen), (2, 4))

    def test_bericht_verschweigt_nichts(self):
        def teil(name, version=None, purl=""):
            return {"type": "library", "name": name, **({"version": version} if version else {}), "purl": purl}
        liste = {"components": [
            teil("pypdf", "6.0", "pkg:pypi/pypdf@6.0"), teil("reportlab", "5.2.0", "pkg:pypi/reportlab@5.2.0"),
            teil("libssl3t64", "3.5.10", "pkg:deb/debian/libssl3t64@3.5.10?distro=debian-13&upstream=openssl"),
            teil("openssl", "3.5.10", "pkg:generic/openssl@3.5.10"),  # dasselbe noch einmal allgemein: zählt nicht
            teil("python", "3.14.11", "pkg:generic/python@3.14.11"), teil("postgresql", "16.15", "pkg:generic/postgresql@16.15"),
            teil("qt", "6.12.1", "pkg:generic/qt@6.12.1"), teil("xz", None, "pkg:generic/xz"), teil("unbekanntes", "1.0", "pkg:generic/unbekanntes@1.0")]}
        antworten = {"python": ([], []), "postgresql": (["CVE-1"], []), "qt": None}
        bericht, gefunden, offen = cve_abgleich.abgleichen(
            {"a.json": liste}, lambda fragen: {f: ["GHSA-1"] if f[1] == "pypdf" else ["DSA-1"] if f[1] == "openssl" else [] for f in fragen},
            lambda name, version: antworten[name], lambda s: None)
        self.assertEqual((gefunden, offen), (3, 3))
        self.assertIn("- pypdf 6.0 (PyPI): GHSA-1.", bericht)
        self.assertIn("- openssl 3.5.10 (Debian:13): DSA-1. **Korrektur vom System verfügbar: DSA-1.**", bericht)
        self.assertIn("- postgresql 16.15 (NVD): CVE-1.", bericht)
        self.assertIn("Von Hand prüfen: qt 6.12.1 (NVD hat nicht geantwortet), unbekanntes 1.0, xz (ohne Version).", bericht)
        self.assertIn("nur in der NVD nachgesehen: python 3.14.11.", bericht)
        self.assertNotIn("reportlab", bericht)


if __name__ == "__main__":
    unittest.main()
