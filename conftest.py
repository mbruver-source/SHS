"""Gemeinsame pytest-Einstellungen.

- QSettings zeigen für die Tests in einen eigenen Ordner (sonst schreiben die Tests in die echten
  Benutzereinstellungen, z. B. Registry unter Windows); der Ordner wird am Ende gelöscht. Auch
  `QSettings(org, app)` wird dorthin umgelenkt, und jeder GUI-Test bricht ab, falls nicht.
- Vor jedem GUI-Test sind die gespeicherten Einstellungen leer (kein Zustand von einem
  vorigen Test, z. B. Sortierung, Schriftgröße, „ohne Nachfrage speichern“).
- Wächter gegen hängende Meldungsfenster (Marco 10.11.2026): bleibt in einem GUI-Test ein
  modales Fenster länger als 20 Sekunden offen, wird es geschlossen und der Test scheitert mit
  dem Fenstertitel, statt den ganzen Lauf anzuhalten.
- Marke `langsam` für die Tests, die über etwa 10 Sekunden dauern (`pytest -m "not langsam"`).
"""
import atexit
import os
import shutil
import tempfile

import pytest

_ORDNER = tempfile.mkdtemp(prefix="shs_qsettings_")
atexit.register(shutil.rmtree, _ORDNER, ignore_errors=True)

try:
    from PySide6 import QtCore

    _EchteQSettings = QtCore.QSettings

    class _TestQSettings(_EchteQSettings):
        """Funktionstest 16.12.2026: `setDefaultFormat` wirkt nur auf `QSettings()` ohne Namen. Das
        Programm nutzt `QSettings(org, app)`, das unter Windows trotzdem die Registry nimmt - die
        Tests haben so die echten Einstellungen des installierten Programms geleert. Hier wird
        dieser Aufruf auf eine Ini-Datei im Testordner umgelenkt."""

        def __init__(self, *args, **kwargs):
            if len(args) == 2 and not kwargs and all(isinstance(a, str) for a in args):
                super().__init__(_EchteQSettings.IniFormat, _EchteQSettings.UserScope, *args)
            else:
                super().__init__(*args, **kwargs)

    # Vor dem Import der Programm-Module (sie holen sich QSettings mit „from PySide6.QtCore import“).
    QtCore.QSettings = _TestQSettings
    QSettings = _TestQSettings
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, _ORDNER)
except ImportError:  # CI-Läufe ohne PySide6
    QSettings = None

_WARTEZEIT_SEKUNDEN = 20


def _im_testordner(einstellungen) -> bool:
    """True, wenn `einstellungen` eine Ini-Datei im Testordner ist (nicht Registry/echte Datei)."""
    datei = os.path.normcase(os.path.abspath(einstellungen.fileName()))
    return (einstellungen.format() == QSettings.IniFormat
            and datei.startswith(os.path.normcase(os.path.abspath(_ORDNER)) + os.sep))


def pytest_configure(config):
    config.addinivalue_line("markers", "werksstandard: Test sieht die Einstellungen im Werkszustand (die Schalter im Menü „Einstellungen“ sind an)")
    config.addinivalue_line("markers", "langsam: dauert über etwa 10 Sekunden (pytest -m \"not langsam\" lässt sie aus)")


@pytest.fixture(autouse=True)
def _einstellungen_leeren_und_fenster_wachen(request):
    if QSettings is None or "qtbot" not in request.fixturenames:
        yield
        return
    import time

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QDialog

    import desktop_darstellung

    einstellungen = QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP)
    # Nie die echten Einstellungen leeren: abbrechen, falls die Umlenkung nicht greift.
    assert _im_testordner(einstellungen), f"Einstellungen nicht umgelenkt: {einstellungen.fileName()}"
    einstellungen.clear()
    if request.node.get_closest_marker("werksstandard") is None:
        # Die zwei Schalter im Menü „Einstellungen“ sind ab Werk an (Marco 12.11.2026). Die meisten
        # Tests setzen ihre Dateien ohne Dialog-Stubs voraus und kennen den Zustand „aus“; nur
        # Tests mit der Marke `werksstandard` sehen den echten Werksstand.
        import desktop_gemeinsam

        einstellungen.setValue(desktop_gemeinsam._OHNE_NACHFRAGE_SCHLUESSEL, False)
        einstellungen.setValue(desktop_gemeinsam._SICHERUNG_VOR_LOESCHEN_SCHLUESSEL, False)
    haengende: list[str] = []
    zustand = {"fenster": None, "seit": 0.0}

    def pruefen() -> None:
        modal = QApplication.activeModalWidget()
        if modal is None:
            zustand["fenster"] = None
            return
        if modal is not zustand["fenster"]:
            zustand["fenster"], zustand["seit"] = modal, time.monotonic()
            return
        if time.monotonic() - zustand["seit"] >= _WARTEZEIT_SEKUNDEN:
            haengende.append(f"{type(modal).__name__} „{modal.windowTitle()}“")
            zustand["fenster"] = None
            modal.reject() if isinstance(modal, QDialog) else modal.close()

    zeitgeber = QTimer()
    zeitgeber.setInterval(500)
    zeitgeber.timeout.connect(pruefen)
    zeitgeber.start()
    try:
        yield
    finally:
        zeitgeber.stop()
    assert not haengende, f"Der Test ließ ein echtes Fenster offen (nicht abgefangen): {', '.join(haengende)}"
