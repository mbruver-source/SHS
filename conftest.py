"""Gemeinsame pytest-Einstellungen.

- QSettings und Benutzerordner zeigen für die Tests in einen eigenen Ordner (testumgebung.py, auch für unittest);
  jeder GUI-Test bricht ab, falls nicht.
- Vor jedem GUI-Test sind die gespeicherten Einstellungen leer (kein Zustand von einem
  vorigen Test, z. B. Sortierung, Schriftgröße, „ohne Nachfrage speichern“).
- Wächter gegen hängende Meldungsfenster (Marco 10.11.2026): bleibt in einem GUI-Test ein
  modales Fenster länger als 20 Sekunden offen, wird es geschlossen und der Test scheitert mit
  dem Fenstertitel, statt den ganzen Lauf anzuhalten.
- Marke `langsam` für die Tests, die über etwa 10 Sekunden dauern (`pytest -m "not langsam"`).
"""
import pytest

# Vor dem Import der Programm-Module, auch für Testmodule ohne eigene Zeile dafür.
from testumgebung import HEIM as _HEIM  # noqa: F401 - für test_gui_darstellung
from testumgebung import QSettings
from testumgebung import im_testordner as _im_testordner

_WARTEZEIT_SEKUNDEN = 20


def pytest_configure(config):
    config.addinivalue_line("markers", "werksstandard: Test sieht die Einstellungen im Werkszustand (die Schalter in der Ansicht „Einstellungen“ sind an)")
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
    import desktop_container

    # Kein Test ruft von selbst Podman auf (auf dem Entwicklungsrechner liefe es sonst wirklich).
    desktop_container.AUTOMATISCH = False
    desktop_container._steuerung = None
    if request.node.get_closest_marker("werksstandard") is None:
        # Die zwei Schalter in der Ansicht „Einstellungen“ sind ab Werk an (Marco 12.11.2026). Die meisten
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
