"""Umleitung für die Tests: Kein Test liest oder schreibt die echten Programmeinstellungen oder den echten Benutzerordner.

Es genügt, dieses Modul zu importieren, aber VOR app, desktop_*.py und gui_hilfen: Sie holen sich QSettings mit
„from PySide6.QtCore import“. pytest bekommt es über conftest.py. `python -m unittest` lädt conftest.py nicht; dort
importiert es jedes Testmodul mit TestCase-Klassen, das etwas von der Oberfläche benutzt (test_pruefkasten prüft das).

- QSettings zeigen in einen eigenen Ordner, der am Ende gelöscht wird, sonst schrieben die Tests in die echten
  Benutzereinstellungen, z. B. in die Registry unter Windows.
- Der Benutzerordner (`~`, `Path.home()`) ist für den ganzen Testlauf ein leerer Temp-Ordner, auch für
  Unterprozesse wie tools/screenshots.py: Sie schrieben sonst Häkchen, Pfeile und Symbole in den echten
  Programmordner (Funktionstest 24.12.2026). QSettings erben Unterprozesse dagegen nicht.

Ohne PySide6 (CI, Standardliste in CLAUDE.md) ist QSettings hier None. Gehört nicht zum ausgelieferten Programm."""

import atexit
import os
import shutil
import sys
import tempfile

ORDNER = tempfile.mkdtemp(prefix="shs_qsettings_")
atexit.register(shutil.rmtree, ORDNER, ignore_errors=True)

HEIM = os.path.join(ORDNER, "heim")
os.mkdir(HEIM)
os.environ["USERPROFILE"] = os.environ["HOME"] = HEIM  # Windows bzw. Linux/macOS

try:
    from PySide6 import QtCore

    _EchteQSettings = QtCore.QSettings
    _zu_spaet = sorted(name for name, modul in list(sys.modules.items()) if getattr(modul, "QSettings", None) is _EchteQSettings
                       and (name == "app" or name.startswith("desktop_")))
    if _zu_spaet:
        raise RuntimeError(f"testumgebung muss vor den Programm-Modulen importiert werden, schon geladen: {_zu_spaet}")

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

    QtCore.QSettings = _TestQSettings
    QSettings = _TestQSettings
    QSettings.setDefaultFormat(QSettings.IniFormat)
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, ORDNER)
except ImportError:
    QSettings = None


def im_testordner(einstellungen) -> bool:
    """True, wenn `einstellungen` eine Ini-Datei im Testordner ist (nicht Registry/echte Datei)."""
    datei = os.path.normcase(os.path.abspath(einstellungen.fileName()))
    return (einstellungen.format() == QSettings.IniFormat
            and datei.startswith(os.path.normcase(os.path.abspath(ORDNER)) + os.sep))
