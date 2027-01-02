"""Wartet auf GitHub, bis der Testlauf (tests.yml) für genau diesen Commit fertig ist. Nur bei Grün endet es mit 0.

Aufruf durch den Job "tests-gruen" in build-installer.yml und build-container.yml, bevor ein Versions-Tag veröffentlicht wird
(Marco 02.01.2027): v1.0.67 ging hinaus, obwohl der Testlauf rot war. Die Tests laufen je Commit nur einmal, beim Push auf
main; der Tag startet keinen zweiten Lauf, sondern dieser Job sieht beim vorhandenen nach.

Braucht GITHUB_REPOSITORY, GITHUB_SHA und GITHUB_TOKEN (Recht "actions: read"). Nur Standardbibliothek.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PAUSE_SEKUNDEN = 60
#: So oft darf gar kein Lauf zu sehen sein: Tag und main kommen oft mit demselben Push, der Lauf erscheint etwas später.
OHNE_LAUF_MAX = 15
#: Die Testjobs brechen selbst nach 3 Stunden ab; dazu Wartezeit auf freie Rechner.
RUNDEN_MAX = 290


def beurteilen(laeufe: list[dict]) -> str:
    """"gruen", "laeuft", "rot" oder "fehlt". Ein grüner Lauf genügt: Es ist derselbe Commit."""
    if any(lauf.get("conclusion") == "success" for lauf in laeufe):
        return "gruen"
    if any(lauf.get("status") != "completed" for lauf in laeufe):
        return "laeuft"
    return "rot" if laeufe else "fehlt"


def laeufe_holen(repo: str, sha: str, token: str) -> list[dict]:
    # event=push: nur Läufe aus diesem Repo, keine aus Pull Requests
    frage = urllib.parse.urlencode({"head_sha": sha, "event": "push", "per_page": 50})
    anfrage = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/workflows/tests.yml/runs?{frage}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(anfrage, timeout=30) as antwort:
        return json.load(antwort)["workflow_runs"]


def warten(holen, schlafen=time.sleep, melden=print) -> int:
    """Exit-Code. `holen` liefert die Läufe zum Commit."""
    ohne_lauf = 0
    for _runde in range(RUNDEN_MAX):
        try:
            laeufe = holen()
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as fehler:
            melden(f"GitHub antwortet nicht wie erwartet ({fehler}), neuer Versuch.")
            schlafen(PAUSE_SEKUNDEN)
            continue
        stand = beurteilen(laeufe)
        adressen = ", ".join(str(lauf.get("html_url")) for lauf in laeufe)
        if stand == "gruen":
            melden(f"Tests sind grün: {adressen}")
            return 0
        if stand == "rot":
            melden(f"::error::Die Tests für diesen Commit sind nicht grün, es wird nichts veröffentlicht: {adressen} - Bei einem "
                   "Aussetzer dort „Re-run failed jobs“ wählen und nach Grün hier ebenso.")
            return 1
        if stand == "fehlt":
            ohne_lauf += 1
            if ohne_lauf >= OHNE_LAUF_MAX:
                melden("::error::Für diesen Commit gibt es keinen Testlauf. Ist main gepusht? Nach einem grünen Lauf hier "
                       "„Re-run failed jobs“ wählen.")
                return 1
        melden("Noch kein Testlauf zu sehen." if stand == "fehlt" else "Tests laufen noch.")
        schlafen(PAUSE_SEKUNDEN)
    melden("::error::Zu lange gewartet, es wird nichts veröffentlicht. Nach Grün hier „Re-run failed jobs“ wählen.")
    return 1


def main() -> int:
    repo, sha, token = (os.environ[name] for name in ("GITHUB_REPOSITORY", "GITHUB_SHA", "GITHUB_TOKEN"))
    return warten(lambda: laeufe_holen(repo, sha, token), melden=lambda text: print(text, flush=True))


if __name__ == "__main__":
    sys.exit(main())
