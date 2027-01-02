"""Die Sperre vor dem Veröffentlichen: nur mit grünem Testlauf desselben Commits (Marco 02.01.2027)."""
from __future__ import annotations

import pathlib
import re
import sys
import unittest
import urllib.error

WURZEL = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(WURZEL / "tools"))

import tests_gruen_abwarten as freigabe  # noqa: E402

GRUEN = {"status": "completed", "conclusion": "success", "html_url": "u1"}
ROT = {"status": "completed", "conclusion": "failure", "html_url": "u2"}
ABGEBROCHEN = {"status": "completed", "conclusion": "cancelled", "html_url": "u3"}
LAEUFT = {"status": "in_progress", "conclusion": None, "html_url": "u4"}


class TestFreigabe(unittest.TestCase):
    def _warten(self, *antworten):
        """Exit-Code und Zahl der Pausen; die letzte Antwort gilt für alle weiteren Runden."""
        folge, pausen, texte = list(antworten), [], []

        def holen():
            antwort = folge.pop(0) if len(folge) > 1 else folge[0]
            if isinstance(antwort, Exception):
                raise antwort
            return antwort

        return freigabe.warten(holen, pausen.append, texte.append), len(pausen), texte

    def test_beurteilen(self):
        for laeufe, erwartet in (([], "fehlt"), ([GRUEN], "gruen"), ([ROT], "rot"), ([ABGEBROCHEN], "rot"), ([LAEUFT], "laeuft"),
                                 ([ROT, LAEUFT], "laeuft"), ([ROT, GRUEN], "gruen")):
            with self.subTest(laeufe=laeufe):
                self.assertEqual(freigabe.beurteilen(laeufe), erwartet)

    def test_gruen_ohne_warten(self):
        self.assertEqual(self._warten([GRUEN])[:2], (0, 0))

    def test_wartet_auf_den_lauf_und_sein_ende(self):
        self.assertEqual(self._warten([], [LAEUFT], [LAEUFT], [GRUEN])[:2], (0, 3))

    def test_rot_sperrt(self):
        code, pausen, texte = self._warten([LAEUFT], [ROT])
        self.assertEqual((code, pausen), (1, 1))
        self.assertIn("nicht grün", texte[-1])

    def test_ohne_lauf_sperrt_nach_einer_viertelstunde(self):
        code, pausen, texte = self._warten([])
        self.assertEqual((code, pausen), (1, freigabe.OHNE_LAUF_MAX - 1))
        self.assertIn("keinen Testlauf", texte[-1])

    def test_aussetzer_der_schnittstelle_zaehlen_nicht_als_rot(self):
        self.assertEqual(self._warten(urllib.error.URLError("weg"), [GRUEN])[:2], (0, 1))

    def test_endet_auch_ohne_ergebnis(self):
        self.assertEqual(self._warten([LAEUFT])[:2], (1, freigabe.RUNDEN_MAX))


class TestWorkflows(unittest.TestCase):
    def _lesen(self, name):
        return (WURZEL / ".github" / "workflows" / name).read_text(encoding="utf-8")

    def _job(self, text, name):
        return re.search(rf"^  {name}:\n(?:(?:    .*|\s*)\n)+", text, re.M).group()

    def test_veroeffentlichen_haengt_an_der_freigabe(self):
        for datei, job in (("build-installer.yml", "release"), ("build-container.yml", "publish")):
            with self.subTest(datei=datei):
                text = self._lesen(datei)
                self.assertRegex(self._job(text, job), r"needs: \[.*tests-gruen.*\]")
                self.assertIn("python3 tools/tests_gruen_abwarten.py", self._job(text, "tests-gruen"))
                self.assertIn("actions: read", self._job(text, "tests-gruen"))
        # always() im release-Job hebt die Sperre durch needs auf, deshalb ausdrücklich
        self.assertIn("needs.tests-gruen.result == 'success'", self._job(self._lesen("build-installer.yml"), "release"))

    def test_stuecklisten_haengen_am_release_und_halten_es_nicht_auf(self):
        installer, container = self._lesen("build-installer.yml"), self._lesen("build-container.yml")
        self.assertIn("Output/SHS-Stueckliste-*.cdx.json", self._job(installer, "release"))
        for job in ("build", "build-macos", "build-linux"):
            with self.subTest(job=job):
                self.assertRegex(self._job(installer, job), r"continue-on-error: true\n        run: python tools/stueckliste\.py desktop "
                                 + {"build": "Windows ", "build-macos": '"macOS-', "build-linux": "Linux "}[job])
                self.assertRegex(self._job(installer, job), r"Output[\\/]SHS-Stueckliste-\*\.cdx\.json")
        self.assertNotIn("stuecklisten", self._job(container, "publish"))
        # S-3: Das Schreibrecht hat nur der Job, der keinen Code des Projekts ausführt
        self.assertNotIn("contents: write", self._job(container, "stuecklisten"))
        job = self._job(container, "stuecklisten")
        self.assertIn("packages: read", job)
        self.assertIn('SYFT_PACKAGE_EXCLUDE_BINARY_OVERLAP_BY_OWNERSHIP: "false"', job)  # sonst fehlt „postgresql“ in der Liste
        self.assertIn('web="registry:$IMAGE@$DIGEST"', job)
        self.assertIn('image="$IMAGE@$DIGEST"', job)
        self.assertEqual(job.count("DIGEST: ${{ needs.publish.outputs.digest }}"), 2)
        self.assertIn("digest: ${{ steps.image.outputs.digest }}", self._job(container, "publish"))
        self.assertIn('docker cp "$kennung:/usr/local/lib" "$RUNNER_TEMP/web-lib"', job)
        self.assertIn('-Container-Web-amd64.cdx.json" "$RUNNER_TEMP/web-lib"', job)
        self.assertRegex(job, r"[0-9a-f]{64}  \$RUNNER_TEMP/syft\.tar\.gz\" \| sha256sum -c -")
        self.assertIn("needs.publish.result == 'success' || !startsWith(github.ref, 'refs/tags/v')", job)
        self.assertLess(job.index("stueckliste.py ergaenzen"), job.index("stueckliste.py pruefen Output/*.cdx.json"))
        self.assertRegex((pathlib.Path(__file__).resolve().parent / "build.spec").read_text(encoding="utf-8"), r'getattr\(a, art\).*\("pure", "binaries"\)')
        anhaengen = self._job(container, "stuecklisten-anhaengen")
        self.assertIn("contents: write", anhaengen)
        self.assertNotIn("actions/checkout", anhaengen)
        self.assertIn("startsWith(github.ref, 'refs/tags/v')", anhaengen)

    def test_netzwerkmodul_von_qt_wird_nicht_eingepackt(self):
        """Solange kein Programmteil es nutzt (Marco 02.01.2027)."""
        ordner = pathlib.Path(__file__).resolve().parent
        self.assertRegex((ordner / "build.spec").read_text(encoding="utf-8"), r'\n    excludes=\["PySide6\.QtNetwork"\],')
        nutzer = [d.name for d in ordner.glob("*.py") if not d.name.startswith("test_") and "QtNetwork" in d.read_text(encoding="utf-8")]
        self.assertEqual(nutzer, [])

    def test_tests_laufen_nicht_noch_einmal_fuer_den_tag(self):
        ausloeser = re.search(r"^on:\n(?:  .*\n)+", self._lesen("tests.yml"), re.M).group()
        self.assertIn("  push:\n    branches:\n", ausloeser)
        self.assertNotIn("tags", ausloeser)


if __name__ == "__main__":
    unittest.main()
