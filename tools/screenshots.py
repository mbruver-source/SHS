"""Erzeugt die Desktop-Screenshots für Handbuch, README und Website neu (docs/bilder).

    python tools/screenshots.py                     # alle Bilder nach docs/bilder
    python tools/screenshots.py --liste             # Namen und Größen, ohne Aufnahme
    python tools/screenshots.py --nur handbuch_teilnehmer,handbuch_zeitplan
    python tools/screenshots.py --ziel C:\\temp\\bilder
    python tools/screenshots.py --pruefungstag 2026-11-14   # Termine nach der bisherigen PO

`--nur` nimmt die Dateinamen ohne „.png“ (BILD_DATEIEN); geschrieben werden nur diese Bilder.

Marcos Wunsch (09.10.2026): bisher entstand bei jedem Build ein neues Ad-hoc-Skript, die
Bilder waren dadurch uneinheitlich (Version, Testdaten, Pfade). Dieses Skript legt alles fest:
- offscreen, mitgelieferte Programmschrift (Abbruch, wenn sie fehlt), Standard-Design und Schriftgröße
  „Normal“, deutsche Qt-Texte, aktuelle Version aus version.py;
- abgeschottet: Benutzerordner und Einstellungen (QSettings, unter Windows sonst die Registry) liegen während
  des Laufs in einem temporären Ordner. Die Bilder hängen dadurch nicht vom Rechner ab, und nichts davon
  wird verändert;
- feste, erfundene Testdaten (Testuser1-9, dazu je Bild einzelne weitere), je Bild ein eigener Termin;
- „heute“ ist TAGE_VORHER Tage vor PRUEFUNGSTAG, unabhängig vom Tag der Aufnahme;
- angezeigter Termine-Ordner immer C:\\Users\\Name\\SHS-Pruefungsprogramm\\Termine. Steht doch ein Pfad, Benutzer-
  oder Rechnername dieses Rechners in einem Bild oder passt ein Fenster nicht in die Bildgröße, bricht der Lauf ab.

Nicht enthalten: Web-Bilder (tools/web_screenshots.py) und die Handarbeit: handbuch_anmeldeformular
(per LibreOffice aus dem PDF), bewertungsbogen, handbuch_edge_download_1/_2,
handbuch_smartscreen_1/_2, handbuch_setup_1 bis _3 (echte Aufnahmen von Marco),
handbuch_github_assets (Ausschnitt der GitHub-Release-Seite, siehe Skill shs-build).
Nach dem Lauf jedes geänderte Bild ansehen. Nur ein Entwickler-Werkzeug - gehört nicht zum
Programm und wird nicht mit ausgeliefert.
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import socket
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_FONTS = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
if _FONTS.is_dir():
    os.environ.setdefault("QT_QPA_FONTDIR", str(_FONTS))

from PySide6.QtCore import QPoint, QRect  # noqa: E402
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton,
    QApplication,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

import db  # noqa: E402

#: Angezeigter Termine-Ordner (nie der echte Profilpfad).
ANZEIGE_ORDNER = Path(r"C:\Users\Name\SHS-Pruefungsprogramm\Termine")

#: Prüfungstag der gezeigten Termine (--pruefungstag). Vor dem 01.01.2027 gilt darin die bisherige PO.
PRUEFUNGSTAG = datetime.date(2027, 3, 13)
#: Prüfungstag der Bilder, die es nur nach der neuen PO gibt (Rückfrage zur Disqualifikation), auch bei einem
#: --pruefungstag vor 2027.
PRUEFUNGSTAG_NEUE_PO = datetime.date(2027, 3, 13)
#: So viele Tage vor dem Prüfungstag ist in den Bildern „heute“.
TAGE_VORHER = 14

#: Größe des Hauptfensters für die Handbuch-Bilder (og:image der Website nutzt
#: handbuch_zeitplan.png, siehe Fortschritt.md 06.10.2026 - Größe beibehalten).
HAUPTFENSTER = (1400, 820)

VERANSTALTUNG = dict(
    verein="Musterverein", ort="Musterstadt", verband="MUSTER",
    wertungsrichter_1="Richterin A", wertungsrichter_2="Richter B",
    angebotene_pruefungen="DK1,DK2,DK3,ED1-Trümmerfeld,ED2-Flächensuche,ED3-Behältnisstrecke",
    startnummer_bereiche="DK1=1-10,DK2=11-20,DK3=21-30,ED1-Trümmerfeld=31-40,"
                         "ED2-Flächensuche=41-50,ED3-Behältnisstrecke=51-60",
    startnummer_bereichsgroesse="10",
)

#: Nur für die „Termindaten“: die übrigen Angaben, damit die Ansicht nicht halb leer ist.
TERMINDATEN = dict(
    vereins_nr="1234", pruefungsnummer="2027-01", pruefungsleiter="Prüfungsleiterin P",
    meldestelle="Meldestelle Musterverein\nMusterweg 1, 12345 Musterstadt\nmeldung@musterverein.example",
    pruefungsgebuehr_ed="15,00", pruefungsgebuehr_dk="25,00",
)

_DK_GEGENSTAENDE = dict(
    gegenstand_1="Leder", gegenstand_1_disziplin="Trümmerfeld",
    gegenstand_2="Metall", gegenstand_2_disziplin="Flächensuche",
    gegenstand_3="Holz", gegenstand_3_disziplin="Behältnisstrecke",
)


def _t(nachname, vorname, hund, art, stufe, disziplin, verein, startnummer, bezahlt, chip=True):
    daten = dict(
        nachname=nachname, vorname=vorname, rufname_hund=hund, art=art, stufe=stufe,
        disziplin=disziplin, verein=verein, startnummer=startnummer, bezahlt=bezahlt,
        # 15-stellige Chip-Nr. aus der Startnummer (ohne Startnummer: 80 + laufende Nummer).
        chip_nr=(f"2760999000000{startnummer or 80 + int(nachname.removeprefix('Testuser')):02d}"
                 if chip else None),
    )
    if art == "DK":
        daten.update(_DK_GEGENSTAENDE)
    else:
        daten.update(gegenstand_1="Leder", gegenstand_1_disziplin=disziplin)
    return daten


#: Grunddatensatz aller Bilder (Testuser9 = "keine Teilnahme", Testuser8 ohne Chip-Nr.).
TEILNEHMER = [
    _t("Testuser1", "Anna", "Bello", "DK", 1, None, "Musterverein", 1, True),
    _t("Testuser2", "Ben", "Luna", "DK", 1, None, "Beispielverein", 2, True),
    _t("Testuser3", "Clara", "Rocky", "DK", 2, None, "Musterverein", 11, False),
    _t("Testuser4", "David", "Emma", "DK", 3, None, "Beispielverein", 21, True),
    _t("Testuser5", "Eva", "Max", "ED", 1, "Trümmerfeld", "Musterverein", 31, True),
    _t("Testuser6", "Felix", "Nala", "ED", 1, "Trümmerfeld", "Musterverein", 32, True),
    _t("Testuser7", "Greta", "Balu", "ED", 2, "Flächensuche", "Beispielverein", 41, False),
    _t("Testuser8", "Hannes", "Kira", "ED", 3, "Behältnisstrecke", "Musterverein", 51, True, chip=False),
    _t("Testuser9", "Ina", "Paul", "ED", 1, "Trümmerfeld", "Beispielverein", 33, True),
]
KEINE_TEILNAHME = {"Testuser9"}

#: Nur für „Teilnehmer“ und „Überblick“: noch ohne Startnummer (Hinweis "Ohne Startnummer"). Höchstens zwei,
#: sonst rutscht die ausgegraute Zeile „keine Teilnahme“ aus dem Bild.
OHNE_STARTNUMMER = [
    _t("Testuser10", "Jana", "Simba", "DK", 2, None, "Beispielverein", None, False, chip=False),
    _t("Testuser11", "Kai", "Lotte", "ED", 1, "Trümmerfeld", "Musterverein", None, True),
]

#: Ergebnisse (Suche, Anzeige) je Disziplin. EINGETIPPT werden sie in der
#: Ergebniserfassung sichtbar eingegeben und gespeichert ("2 Teilnehmer gespeichert."),
#: die übrigen stehen schon vorher in der Datenbank.
#: Der Zähler zählt Teilnehmer (UX-Test 2026-11, T3): 2.
ERGEBNISSE_EINGETIPPT = {
    "Testuser2": {"Trümmerfeld": (50, 30), "Flächensuche": (45, 35), "Behältnisstrecke": (48, 30)},
    "Testuser5": {"Trümmerfeld": (58, 39)},
}
ERGEBNISSE_VORHANDEN = {
    "Testuser1": {"Trümmerfeld": (55, 36), "Flächensuche": (52, 34), "Behältnisstrecke": (58, 38)},
    "Testuser4": {"Trümmerfeld": (56, 37)},
    "Testuser6": {"Trümmerfeld": (40, 25)},
    "Testuser7": {"Flächensuche": (30, 10)},
}
DISQUALIFIZIERT = {"Testuser8"}
#: R7: Abbruch mit Grund (Teilbewertung), damit Auswahlliste und Teilpunkte im Handbuch zu
#: sehen sind (Vor-Build-Verifikation 1.0.55, Befund 2).
ABBRUCH = {"Testuser7": "verletzung_hund"}
#: In der Ergebniserfassung eingetippt, aber (noch) nicht gespeichert -> gelbe Zeile.
ERGEBNISSE_UNGESPEICHERT = {
    "Testuser3": {"Trümmerfeld": (50, 32), "Flächensuche": (47, 30)},
}

#: Erwartete Dateien und Größen (auch für den Test). Die Fenster müssen hineinpassen, siehe _speichern.
BILD_DATEIEN = {
    "handbuch_start": (900, 560),
    "handbuch_termin_anlegen": (1080, 940),
    "handbuch_ueberblick": HAUPTFENSTER,
    "handbuch_termindaten": HAUPTFENSTER,
    "handbuch_teilnehmer": HAUPTFENSTER,
    "handbuch_teilnehmer_dialog_ed": (1000, 800),
    "handbuch_teilnehmer_dialog_dk": (1000, 800),
    "handbuch_formular_import": HAUPTFENSTER,
    "handbuch_zeitplan": HAUPTFENSTER,
    "zeitplan": (1880, 835),
    "handbuch_ergebniserfassung": HAUPTFENSTER,
    "ergebniserfassung": (1917, 651),
    "handbuch_dq_rueckfrage": HAUPTFENSTER,
    "handbuch_auswertung": HAUPTFENSTER,
    "handbuch_uebersicht": HAUPTFENSTER,
    "handbuch_abrechnung": HAUPTFENSTER,
    "handbuch_verwaltung": HAUPTFENSTER,
    "handbuch_export": HAUPTFENSTER,
    "handbuch_datensicherung": HAUPTFENSTER,
    "handbuch_aus_sicherung_holen": (760, 460),
    "handbuch_ergebnisse_aus_kopie": (900, 520),
    "handbuch_richter_handy": HAUPTFENSTER,
    "handbuch_web_verbindung": (760, 560),
    "handbuch_web_bericht": (760, 420),
    "handbuch_einstellungen": HAUPTFENSTER,
    "handbuch_demo": HAUPTFENSTER,
}


# --- Umgebung -------------------------------------------------------------------------

#: „heute“ in allen Desktop-Modulen, gesetzt von _heute_setzen vor jedem Bild.
_heute = PRUEFUNGSTAG - datetime.timedelta(days=TAGE_VORHER)
#: Texte, die in keinem Bild stehen dürfen (Pfade, Benutzer- und Rechnername), gefüllt von _abschotten.
_verboten: list[re.Pattern] = []


def _heute_setzen(tag: datetime.date) -> None:
    global _heute
    _heute = tag


def _abschotten(ordner: Path) -> None:
    """Benutzerordner und Einstellungen für diesen Prozess in `ordner` umlenken, wie conftest.py für die Tests.
    Muss vor dem Import der Programm-Module laufen (sie holen sich QSettings beim Import). Bewusst nicht schon beim
    Import dieses Moduls: gui_hilfen.py lädt daraus nur die Testdaten."""
    geladen = [m for m in sys.modules if m == "app" or m.startswith("desktop_")]
    if geladen:
        raise RuntimeError(f"Programm-Module sind schon geladen, Abschotten kommt zu spät: {geladen}")
    # Kurze und übliche Namen kämen auch in den Testdaten vor („admin“ in der Web-Verbindung).
    for name in {Path.home().name, os.environ.get("USERNAME", ""), os.environ.get("USER", ""), socket.gethostname()}:
        if len(name) >= 4 and name.lower() not in ("admin", "name", "user", "root", "runner", "localhost"):
            _verboten.append(re.compile(rf"\b{re.escape(name)}\b", re.IGNORECASE))
    for pfad in {str(Path.home()), tempfile.gettempdir(), str(ordner), str(REPO)}:
        _verboten.append(re.compile(re.escape(pfad).replace(r"\\", r"[\\/]"), re.IGNORECASE))

    heim = ordner / "heim"
    heim.mkdir()
    os.environ["USERPROFILE"] = os.environ["HOME"] = str(heim)
    if Path.home() != heim or heim not in db.termine_ordner().parents:
        raise RuntimeError("Der Benutzerordner lässt sich nicht umlenken - abgebrochen.")
    for variable in ("QT_SCALE_FACTOR", "QT_SCREEN_SCALE_FACTORS", "QT_FONT_DPI"):  # sonst andere Bildgrößen
        os.environ.pop(variable, None)

    from PySide6 import QtCore

    echte = QtCore.QSettings

    class _BilderQSettings(echte):
        """`QSettings(org, app)` nimmt unter Windows immer die Registry; hier eine Ini-Datei (siehe conftest.py)."""

        def __init__(self, *args, **kwargs):
            if len(args) == 2 and not kwargs and all(isinstance(a, str) for a in args):
                super().__init__(echte.IniFormat, echte.UserScope, *args)
            else:
                super().__init__(*args, **kwargs)

    echte.setPath(echte.IniFormat, echte.UserScope, str(ordner / "einstellungen"))
    QtCore.QSettings = _BilderQSettings


def _umgebung_einrichten() -> QApplication:
    """QApplication mit fester Darstellung; leitet Termine-Ordner, „heute“ und Meldungen um. Einstellungen gibt es
    nach _abschotten keine, das Programm zeigt also überall den Werkszustand."""
    import importlib

    import desktop_darstellung
    import desktop_demo
    from desktop_gemeinsam import deutsche_qt_texte_laden, meldungsfenster_als_klartext

    einstellungen = desktop_darstellung.QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP)
    if "einstellungen" not in Path(einstellungen.fileName()).parts:
        raise RuntimeError(f"Einstellungen nicht umgelenkt: {einstellungen.fileName()}")

    # Jedes Modul holt sich diese Namen selbst per „from … import“. Deshalb in allen desktop_*.py des Repos
    # ersetzen, damit neue Module (Ansichten, Dialoggruppen …) nicht vergessen werden.
    module = [importlib.import_module(name)
              for name in ("app", *sorted(p.stem for p in REPO.glob("desktop_*.py")))]

    def ueberall(name: str, ersatz) -> None:
        treffer = [m for m in module if hasattr(m, name)]
        if not treffer:
            raise RuntimeError(f"„{name}“ gibt es in keinem Programm-Modul mehr - tools/screenshots.py anpassen")
        for modul in treffer:
            setattr(modul, name, ersatz)

    ueberall("termine_ordner", lambda: ANZEIGE_ORDNER)
    ueberall("_heute", lambda: _heute)
    ueberall("_datei_gespeichert_melden", lambda *args, **kwargs: None)
    ueberall("_startnummern_nach_import_anbieten", lambda *args, **kwargs: "")

    class _FestesDatum(datetime.date):
        @classmethod
        def today(cls):
            return _heute

    # Die Demo spielt am Tag der Aufnahme und fragt dafür die Uhr direkt.
    desktop_demo.datetime = type("datetime", (), {"date": _FestesDatum, "timedelta": datetime.timedelta})

    app = QApplication.instance() or QApplication([])
    if _FONTS.is_dir():
        from PySide6.QtGui import QFontDatabase

        for muster in ("segoe*.ttf", "segui*.ttf"):  # Ersatz für Zeichen, die der Programmschrift fehlen
            for datei in _FONTS.glob(muster):
                QFontDatabase.addApplicationFont(str(datei))
    app.setFont(QFont("Segoe UI", 9))
    meldungsfenster_als_klartext()
    deutsche_qt_texte_laden(app)
    desktop_darstellung._darstellung_anwenden(app)
    if app.font().families()[:1] != [desktop_darstellung.PROGRAMMSCHRIFT]:
        raise RuntimeError(f"Programmschrift nicht geladen, sondern {app.font().families()}")
    return app


def _warten(ms: int = 150) -> None:
    QTest.qWait(ms)


def _texte(widget: QWidget):
    """Alle sichtbaren Texte in `widget` (ohne Tabelleninhalte, die kommen nur aus den Testdaten)."""
    for w in (widget, *widget.findChildren(QWidget)):
        if not w.isVisible():
            continue
        if isinstance(w, QLabel):
            yield re.sub(r"<img [^>]*>", "", w.text())  # der Pfad eines Symbols ist nicht zu sehen
        elif isinstance(w, (QLineEdit, QAbstractButton)):
            yield w.text()
        elif isinstance(w, QComboBox):
            yield w.currentText()
        elif isinstance(w, (QPlainTextEdit, QTextEdit)):
            yield w.toPlainText()


class _Lauf:
    """Ziel und Auswahl eines Laufs, dazu Termin-Dateien in einem temporären Ordner."""

    def __init__(self, ordner: Path, ziel: Path, auswahl: set[str]):
        self.termine = _Termine(ordner)
        self.ziel = ziel
        self.auswahl = auswahl
        self.erzeugt: list[Path] = []

    def will(self, *namen: str) -> bool:
        return bool(self.auswahl.intersection(namen))

    def aufnehmen(self, widget: QWidget, name: str, davor: QWidget | None = None) -> None:
        """Nimmt `widget` als `name`.png auf, wenn das Bild gewünscht ist. `davor`: ein eigenes Fenster, das im
        Programm mitten über `widget` steht (offscreen gibt es keinen passenden Bildschirm)."""
        if name not in self.auswahl:
            return
        _warten()
        bild = self._bild(widget, name)
        if davor is not None:
            self.malen(bild, davor, name,
                       (bild.width() - davor.width()) // 2, (bild.height() - davor.height()) // 2)
        self.speichern(bild, name)

    @staticmethod
    def _bild(widget: QWidget, name: str) -> QPixmap:
        for text in _texte(widget):
            for muster in _verboten:
                if muster.search(text):
                    raise RuntimeError(f"{name}: Im Bild stünde eine Angabe dieses Rechners: {text!r}")
        return widget.grab()

    @classmethod
    def malen(cls, bild: QPixmap, fenster: QWidget, name: str, links: int, oben: int) -> None:
        """Malt `fenster` mit dünnem Rahmen auf `bild`."""
        oberes = cls._bild(fenster, name)
        if not bild.rect().contains(QRect(links, oben, oberes.width(), oberes.height())):
            raise RuntimeError(f"{name}: Das Fenster davor ({oberes.width()} x {oberes.height()}) ragt aus dem Bild")
        maler = QPainter(bild)
        maler.drawPixmap(QPoint(links, oben), oberes)
        maler.setPen(QColor("#8a8a8a"))
        maler.drawRect(links - 1, oben - 1, oberes.width() + 1, oberes.height() + 1)
        maler.end()

    def speichern(self, bild: QPixmap, name: str) -> None:
        breite, hoehe = BILD_DATEIEN[name]
        if (bild.width(), bild.height()) != (breite, hoehe):
            # Bis 24.12.2026 wurde hier still abgeschnitten: Ein Fenster, das mehr Platz braucht, verlor den
            # rechten Rand samt Knopf.
            raise RuntimeError(f"{name}: Das Fenster ist {bild.width()} x {bild.height()} groß, in BILD_DATEIEN stehen "
                               f"{breite} x {hoehe}")
        pfad = self.ziel / f"{name}.png"
        if not bild.save(str(pfad)):
            raise RuntimeError(f"{pfad} lässt sich nicht schreiben")
        self.erzeugt.append(pfad)

    def dialog(self, dialog: QWidget, name: str) -> None:
        """Zeigt ein Fenster in der Bildgröße und nimmt es auf (schließen muss es der Aufrufer)."""
        dialog.resize(*BILD_DATEIEN[name])
        dialog.show()
        _warten()
        self.aufnehmen(dialog, name)


class _Termine:
    """Legt Termin-Dateien an, jede in einem eigenen Unterordner von `ordner` (oder in `unterordner`), damit der
    Dateiname in allen Bildern gleich aussieht."""

    def __init__(self, ordner: Path):
        self.ordner = ordner
        self._nr = 0

    def neuer_ordner(self) -> Path:
        self._nr += 1
        ordner = self.ordner / f"termin{self._nr:02d}"
        ordner.mkdir()
        return ordner

    def neu(self, mit_ohne_startnummer: bool = False, ergebnisse: str = "keine",
            datum: datetime.date | None = None, unterordner: Path | None = None, zusaetzlich=(), **angaben):
        """ergebnisse: "keine" | "vorhanden" (nur ERGEBNISSE_VORHANDEN + DQ) | "alle". `angaben` ergänzen die
        Veranstaltungsdaten, `zusaetzlich` sind weitere Teilnehmer (Einträge wie TEILNEHMER)."""
        datum = datum or PRUEFUNGSTAG
        pfad = (unterordner or self.neuer_ordner()) / f"{datum.isoformat()}_Musterverein.sqlite"
        conn = db.init_db(str(pfad))
        db.set_veranstaltung(conn, **{**VERANSTALTUNG, "datum": datum.isoformat(), **angaben})
        ids = {}
        for daten in (*TEILNEHMER, *(OHNE_STARTNUMMER if mit_ohne_startnummer else ()), *zusaetzlich):
            ids[daten["nachname"]] = db.add_teilnehmer(conn, db.NeuerTeilnehmer(**daten))
        for name in KEINE_TEILNAHME:
            db.setze_keine_teilnahme(conn, ids[name], True)
        if ergebnisse in ("vorhanden", "alle"):
            quellen = [ERGEBNISSE_VORHANDEN] + ([ERGEBNISSE_EINGETIPPT] if ergebnisse == "alle" else [])
            for quelle in quellen:
                for name, werte in quelle.items():
                    for disziplin, (suche, anzeige) in werte.items():
                        db.eintragen_ergebnis(conn, ids[name], disziplin, suche, anzeige)
            for name in DISQUALIFIZIERT:
                db.setze_ergebnis_status(conn, ids[name], True, False)
            for name, grund in ABBRUCH.items():
                db.setze_ergebnis_status(conn, ids[name], False, True, abbruch_grund=grund)
        return conn, str(pfad), ids


def _hauptfenster(conn, pfad, groesse=HAUPTFENSTER):
    import app as app_modul

    fenster = app_modul.HauptFenster(conn, pfad)
    fenster.resize(*groesse)
    fenster.show()
    _warten()
    return fenster


def _ansicht(fenster, schluessel: str) -> None:
    """Öffnet eine Ansicht über ihren Schlüssel (desktop_seitenleiste.ANSICHTEN, z. B. "zeitplan")."""
    if not fenster.rahmen.oeffnen(schluessel, rueckfrage=False):
        raise RuntimeError(f"Ansicht „{schluessel}“ lässt sich nicht öffnen")
    _warten(250)


def _schliessen(fenster, conn=None) -> None:
    fenster.hide()
    fenster.deleteLater()
    if conn is not None:
        conn.close()
    _warten(50)


# --- Bilder ---------------------------------------------------------------------------


def _bild_ansicht(schluessel: str, name: str, **termin):
    """Eine Ansicht, zu der außer dem Termin nichts vorzubereiten ist. `termin`: Angaben für _Termine.neu."""
    def bild(lauf: _Lauf) -> None:
        conn, pfad, _ids = lauf.termine.neu(**termin)
        fenster = _hauptfenster(conn, pfad)
        _ansicht(fenster, schluessel)
        lauf.aufnehmen(fenster, name)
        _schliessen(fenster, conn)
    return bild


def _bild_start(lauf: _Lauf) -> None:
    import desktop_start

    ordner = lauf.termine.neuer_ordner()
    conn, _pfad, _ids = lauf.termine.neu(unterordner=ordner)
    conn.close()
    # Der frühere Termin (15.08.2026 beim Prüfungstag 13.03.2027) hatte nur vier Teilnehmer.
    alt, _alt_pfad, alt_ids = lauf.termine.neu(unterordner=ordner, datum=PRUEFUNGSTAG - datetime.timedelta(weeks=30))
    for name in ("Testuser5", "Testuser6", "Testuser7", "Testuser8", "Testuser9"):
        db.delete_teilnehmer(alt, alt_ids[name])
    alt.close()
    desktop_start.liste_termine = lambda: db.liste_termine(ordner)
    dialog = desktop_start.StartDialog()
    lauf.dialog(dialog, "handbuch_start")
    dialog.close()


def _bild_termin_anlegen(lauf: _Lauf) -> None:
    from desktop_dialoge import VeranstaltungsDialog

    dialog = VeranstaltungsDialog(vorbelegung={
        "verein": "Musterverein", "ort": "Musterstadt", "verband": "MUSTER",
        "angebotene_pruefungen": "DK1,DK2,ED1-Trümmerfeld",
        "startnummer_bereiche": "DK1=1-20,DK2=21-40,ED1-Trümmerfeld=41-60",
        "startnummer_bereichsgroesse": "20",
    })
    dialog.datum.setText(f"{PRUEFUNGSTAG:%d.%m.%Y}")
    dialog.pfad_feld.setCursorPosition(0)
    lauf.dialog(dialog, "handbuch_termin_anlegen")
    dialog.close()


def _checkliste_abhaken(conn, haken: set[str], eigene: dict | None = None) -> None:
    import checkliste
    from desktop_gemeinsam import _aktualisiere_veranstaltung_feld

    eigene_text = checkliste.eigene_als_text(eigene) if eigene else None
    kennungen = checkliste.alle_kennungen(checkliste.struktur(
        db.get_veranstaltung(conn) | {"checkliste_eigene": eigene_text}))
    if not haken <= set(kennungen):
        raise RuntimeError(f"Unbekannte Punkte der Checkliste: {haken - set(kennungen)}")
    _aktualisiere_veranstaltung_feld(
        conn, checkliste_eigene=eigene_text, checkliste=checkliste.als_text(haken, kennungen))


def _bild_ueberblick(lauf: _Lauf) -> None:
    """Zwei Wochen vor der Prüfung: Startnummern, Gebühren und Chip-Nummern offen, noch kein Zeitplan."""
    conn, pfad, _ids = lauf.termine.neu(mit_ohne_startnummer=True)
    _checkliste_abhaken(conn, {"veranstaltung", "anmeldeformular"})
    fenster = _hauptfenster(conn, pfad)
    _ansicht(fenster, "ueberblick")
    lauf.aufnehmen(fenster, "handbuch_ueberblick")
    _schliessen(fenster, conn)


def _bild_teilnehmer_dialoge(lauf: _Lauf) -> None:
    from desktop_dialoge import TeilnehmerDialog

    conn, _pfad, ids = lauf.termine.neu()
    for name, datei in (("Testuser5", "handbuch_teilnehmer_dialog_ed"),
                        ("Testuser4", "handbuch_teilnehmer_dialog_dk")):
        dialog = TeilnehmerDialog(
            vorhandener=db.get_teilnehmer(conn, ids[name]),
            vergebene_nummern=db.vergebene_startnummern(conn, ausser_teilnehmer_id=ids[name]),
            bereiche=db.startnummer_bereiche(db.get_veranstaltung(conn)),
            # UX-Test 03.11.2026, X12: mit Angebot, damit das Bild „wird angeboten“ zeigt.
            angebotene={p.kuerzel for p in db.angebotene_pruefungen(db.get_veranstaltung(conn))},
        )
        lauf.dialog(dialog, datei)
        dialog.close()
    conn.close()


def _kopien_vorbereiten(termine: _Termine):
    """Termin mit Ergebnissen, eine Kopie „vor dem Löschen“ und eine normale Kopie (beide mit
    allen Teilnehmern), danach ein gelöschter Teilnehmer und geänderte Ergebnisse. Liefert
    (conn, Liste der Kopien)."""
    from db_sicherung import auto_sicherung_erstellen, auto_sicherungen_zu_termin

    conn, pfad, ids = termine.neu(ergebnisse="vorhanden")
    ordner = termine.neuer_ordner()

    def um(*uhrzeit: int) -> datetime.datetime:
        return datetime.datetime.combine(PRUEFUNGSTAG, datetime.time(*uhrzeit))

    auto_sicherung_erstellen(conn, pfad, ordner=ordner, mindestabstand_sekunden=0, jetzt=um(8, 5, 12))
    auto_sicherung_erstellen(conn, pfad, ordner=ordner, vor_loeschen=True, jetzt=um(9, 41, 30))
    db.delete_teilnehmer(conn, ids["Testuser3"])
    db.delete_teilnehmer(conn, ids["Testuser2"])
    # Ergebnisse, die sich vom Stand der Kopie unterscheiden (überschrieben bzw. geleert).
    db.eintragen_ergebnis(conn, ids["Testuser1"], "Trümmerfeld", 41, 22)
    db.eintragen_ergebnis(conn, ids["Testuser1"], "Flächensuche", None, None)
    db.setze_ergebnis_status(conn, ids["Testuser6"], True, False)
    kopien = auto_sicherungen_zu_termin(pfad, ordner=ordner)
    if len(kopien) != 2:  # Kopien „aus der Zukunft“ blendet das Programm aus
        raise RuntimeError(f"Zwei Sicherungskopien erwartet, gefunden: {len(kopien)}")
    return conn, kopien


def _bild_sicherung_dialoge(lauf: _Lauf) -> None:
    from PySide6.QtCore import Qt

    from desktop_dialoge import ErgebnisseSicherungDialog, SicherungTeilnehmerDialog

    conn, kopien = _kopien_vorbereiten(lauf.termine)
    dialog = SicherungTeilnehmerDialog(None, conn, [k for k in kopien if "_vor-Loeschen" in k[0].name],
                                       loeschkopien=True)
    dialog.teilnehmer_liste.item(0).setCheckState(Qt.Checked)  # damit „OK“ frei ist
    lauf.dialog(dialog, "handbuch_aus_sicherung_holen")
    dialog.schliesse_quelle()
    dialog.close()
    dialog = ErgebnisseSicherungDialog(None, conn, kopien)
    for i in range(dialog.baum.topLevelItemCount()):  # Haken setzen, damit die Bedienung sichtbar wird
        kopf = dialog.baum.topLevelItem(i)
        if kopf.text(0).startswith("Testuser1"):
            kopf.setCheckState(0, Qt.Checked)
    lauf.dialog(dialog, "handbuch_ergebnisse_aus_kopie")
    dialog.schliesse_quelle()
    dialog.close()
    conn.close()


#: Frei erfundener Fingerabdruck (SHA-256, 64 Hexzeichen).
_FINGERABDRUCK = "3A7F9C21D84E05B6A1C93F7E2D0B48A5C6E1F3079B2D4A8E5C7016F9AB3D2E41"


def _bild_web_dialoge(lauf: _Lauf) -> None:
    """Dialoge der Web-Anbindung (Ansicht „Richter am Handy“): „Web-Verbindung“ mit
    bestätigtem Fingerabdruck und der Bericht nach „Ergebnisse der Richter holen“. Ohne Netzwerk und
    ohne den echten Windows-Tresor (die Dialoge bekommen ihre Werte übergeben)."""
    import web_tresor
    from db import Bewertungsstand, ImportBericht
    from desktop_web import WebBerichtDialog, WebEinstellungen, WebVerbindungsDialog

    web_tresor.verfuegbar = lambda: True
    web_tresor.passwort_lesen = lambda adresse: "gespeichert"
    dialog = WebVerbindungsDialog(None, WebEinstellungen("https://musterverein.example:5443", "admin", _FINGERABDRUCK))
    lauf.dialog(dialog, "handbuch_web_verbindung")
    dialog.close()
    bericht = ImportBericht(
        aktualisiert=6, unveraendert=3, ohne_startnummer_uebersprungen=[], nicht_gefunden=[],
        ersetzt=["Nr. 4 Testuser2, Anna – Trümmerfeld: 40/20 → 47/36", "Nr. 51 Testuser8, Emil: kein Status → disqualifiziert"],
        beide_geaendert=["Nr. 12 Testuser5, Dora – Flächensuche: vorher hier 41/30, im Web 44/30"],
        neu_eingetragen=["Nr. 7 Testuser3, Bernd – Flächensuche: 52/31"],
        im_web_leer=["Nr. 21 Testuser4, Cora – Flächensuche: 45/30"])
    dialog = WebBerichtDialog(None, bericht, stand=Bewertungsstand(
        [{}] * 9, [({"startnummer": 21, "nachname": "Testuser4", "vorname": "Cora"}, [("Trümmerfeld", "Anzeige")])],
        [{"startnummer": 31, "nachname": "Testuser6", "vorname": "Finn"}, {"startnummer": 32, "nachname": "Testuser7", "vorname": "Greta"}]))
    lauf.dialog(dialog, "handbuch_web_bericht")
    dialog.close()


def _bild_richter_handy(lauf: _Lauf) -> None:
    """Ansicht „Richter am Handy“ am Prüfungstag mit laufender Web-Version auf diesem Rechner und veröffentlichtem Termin. Die Lage des
    Containers ist gestellt, es wird weder Podman noch das Netz benutzt."""
    import container_voraussetzungen as cv
    import desktop_container
    import desktop_web
    from container_verwaltung import ROLLEN, Generation, Stand, TerminStand

    desktop_container.AUTOMATISCH = False
    _heute_setzen(PRUEFUNGSTAG)
    r = desktop_container.rahmen()
    adresse = r.adresse
    fakten = cv.Fakten(windows_build=26100, hypervisor=True, wsl="ok", podman_pfad="podman", podman_version=(5, 8, 1),
                       maschinen=[{"name": "podman", "laeuft": True}], platz=150 * 1024 ** 3, ram=16 * 1024 ** 3, images_fehlen=0,
                       eigener_laeuft=True, netze=[cv.Netz("Vereinsheim", 1, ["192.168.178.20"])], firewall="ok", weiterleitung="ok")
    laufend = {rolle: {"State": {"Running": True}} for rolle in ROLLEN}
    desktop_container.steuerung().lage = desktop_container.Lage(
        fakten, cv.bewerten(fakten, r.port_lokal, r.port_netz), None,
        Stand(Generation(1, laufend, {"Name": "daten"}), version=r.version, fingerabdruck=_FINGERABDRUCK), [], ["admin"], 3)
    desktop_container.steuerung().antwortet = True
    desktop_container.steuerung().lage.ergebnisse[""] = ("1", [TerminStand("termin_demo", "", "aa", 0)])
    desktop_container._merken("eigener", r.version)
    desktop_container._merken("vorbereitet", desktop_container.container_weg.Vorbereitet(
        r.version, "02.03.2027", True, 3, True, True).als_text())
    conn, pfad, _ids = lauf.termine.neu()
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(adresse, "admin", _FINGERABDRUCK))
    desktop_web.zuordnung_speichern(adresse, pfad, "termin_demo")
    fenster = _hauptfenster(conn, pfad)
    _ansicht(fenster, "web")
    lauf.aufnehmen(fenster, "handbuch_richter_handy")
    _schliessen(fenster, conn)
    desktop_container.steuerung().lage = desktop_container.steuerung().antwortet = None
    for merker in ("eigener", "vorbereitet", "laeuft"):
        desktop_container._merken(merker, None)
    desktop_web.zuordnung_vergessen(adresse, pfad)
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen("", "", ""))


def _bild_abrechnung(lauf: _Lauf) -> None:
    """Ansicht „Richter abrechnen“ (Marco 09.11.2026) mit zwei Richtern."""
    import lr_abrechnung
    from desktop_gemeinsam import _aktualisiere_veranstaltung_feld

    conn, pfad, _ids = lauf.termine.neu()
    _aktualisiere_veranstaltung_feld(conn, lr_abrechnung=lr_abrechnung.richter_eingaben_als_text(
        {1: {"km": "120"}, 2: {"km": "85,5", "pauschale": "25"}}))
    fenster = _hauptfenster(conn, pfad)
    _ansicht(fenster, "abrechnung")
    lauf.aufnehmen(fenster, "handbuch_abrechnung")
    _schliessen(fenster, conn)


def _bild_verwaltung(lauf: _Lauf) -> None:
    """Ansicht „Checkliste“ (Marco 09.11.2026): einige Haken und eine eigene Kategorie, alles aufgeklappt."""
    import checkliste

    conn, pfad, _ids = lauf.termine.neu()
    eigene = checkliste.kategorie_hinzufuegen(checkliste.eigene_lesen(None), "Verein")
    eigene = checkliste.punkt_hinzufuegen(eigene, "e1", "Pokale besorgen")
    _checkliste_abhaken(conn, {"veranstaltung", "anmeldeformular", "teilnehmer", "zeitplan"}, eigene)
    fenster = _hauptfenster(conn, pfad)
    _ansicht(fenster, "checkliste")
    for kopf in fenster.checkliste_ansicht.checkliste_koepfe.values():
        kopf.setChecked(True)
    _warten(250)
    lauf.aufnehmen(fenster, "handbuch_verwaltung")
    _schliessen(fenster, conn)


def _bild_datensicherung(lauf: _Lauf) -> None:
    """Ansicht „Datensicherung“ mit dem Vermerk der letzten Sicherung, danach nichts geändert."""
    import desktop_sicherungsvermerk

    conn, pfad, _ids = lauf.termine.neu()
    desktop_sicherungsvermerk.merken({pfad: db.termin_stand(conn)}, _heute - datetime.timedelta(days=3))
    fenster = _hauptfenster(conn, pfad)
    _ansicht(fenster, "sicherung")
    lauf.aufnehmen(fenster, "handbuch_datensicherung")
    _schliessen(fenster, conn)
    desktop_sicherungsvermerk.vergessen(pfad)


def _bild_zeitplan(lauf: _Lauf) -> None:
    conn, pfad, _ids = lauf.termine.neu(
        angebotene_pruefungen=VERANSTALTUNG["angebotene_pruefungen"] + ",ED1-Flächensuche")
    richter = [db.add_zeitplan_richter(conn, "Richterin A"), db.add_zeitplan_richter(conn, "Richter B")]
    db.automatische_zeitplan_verteilung(conn, richter, standard_dauer_minuten=10)
    db.add_zeitplan_pause_bei_allen(conn, "10:00", 30, "Pause")
    # Erst nach dem Verteilen gemeldet: So steht rechts unter „Offene Starts“ auch etwas Offenes.
    for daten in (_t("Testuser12", "Lena", "Ronja", "ED", 1, "Flächensuche", "Beispielverein", 61, True),
                  _t("Testuser13", "Mia", "Oskar", "ED", 1, "Flächensuche", "Musterverein", 62, True)):
        db.add_teilnehmer(conn, db.NeuerTeilnehmer(**daten))
    for name in ("handbuch_zeitplan", "zeitplan"):
        if lauf.will(name):
            fenster = _hauptfenster(conn, pfad, BILD_DATEIEN[name])
            _ansicht(fenster, "zeitplan")
            lauf.aufnehmen(fenster, name)
            _schliessen(fenster)
    conn.close()


def _ergebnisse_eintippen(fenster, ids, werte_je_name) -> None:
    tab = fenster.ergebnis_tab
    for name, werte in werte_je_name.items():
        zeile = tab.zeile_von(ids[name])
        for disziplin, (suche, anzeige) in werte.items():
            tab.punkte_eintragen(zeile, disziplin, suche, anzeige)
    _warten()


def _bild_ergebniserfassung(lauf: _Lauf) -> None:
    conn, pfad, ids = lauf.termine.neu(ergebnisse="vorhanden")
    # B20: eine Notiz aus dem Online-Bogen, damit das Notiz-Symbol im Bild ist
    db.setze_notiz(conn, ids["Testuser1"], "Trümmerfeld", "Gegenstand unter dem Brett, Hund zeigte ruhig an.")
    fenster = _hauptfenster(conn, pfad)
    _ansicht(fenster, "ergebnisse")
    tab = fenster.ergebnis_tab
    _ergebnisse_eintippen(fenster, ids, ERGEBNISSE_EINGETIPPT)
    tab.alle_speichern()  # Statuszeile "2 Teilnehmer gespeichert."
    _ergebnisse_eintippen(fenster, ids, ERGEBNISSE_UNGESPEICHERT)
    tab._spaltenbreiten_anpassen()  # wie nach einer Größenänderung
    lauf.aufnehmen(fenster, "handbuch_ergebniserfassung")
    if lauf.will("ergebniserfassung"):  # README/Website: dasselbe Fenster in die Breite gezogen.
        fenster.resize(*BILD_DATEIEN["ergebniserfassung"])
        _warten(250)
        tab._spaltenbreiten_anpassen()
        lauf.aufnehmen(fenster, "ergebniserfassung")
    # Ungespeichertes verwerfen, damit beim Schließen keine Rückfrage kommt.
    tab.aktualisieren()
    _schliessen(fenster, conn)


#: Prüfung nach der neuen PO: Testuser5 startet mit Max ein zweites Mal und dazu mit einem zweiten Hund.
_ZWEITER_START = {**_t("Testuser5", "Eva", "Max", "ED", 1, "Flächensuche", "Musterverein", 61, True),
                  "chip_nr": "276099900000031"}
_ZWEITER_HUND = _t("Testuser5", "Eva", "Frieda", "ED", 2, "Flächensuche", "Musterverein", 42, True)


def neuer_po_termin(termine: _Termine, mit_zweitem_hund: bool):
    """Termin ab dem 01.01.2027, in dem eine Disqualifikation mehrere Starts trifft (auch für web_screenshots.py).
    Liefert (conn, pfad, ID des Starts von Testuser5 mit Max im Trümmerfeld)."""
    conn, pfad, _ids = termine.neu(
        datum=PRUEFUNGSTAG_NEUE_PO,
        angebotene_pruefungen=VERANSTALTUNG["angebotene_pruefungen"] + ",ED1-Flächensuche",
        zusaetzlich=[_ZWEITER_START, *([_ZWEITER_HUND] if mit_zweitem_hund else [])])
    start = next(t["id"] for t in db.list_teilnehmer(conn) if t["startnummer"] == 31)
    db.eintragen_ergebnis(conn, start, "Trümmerfeld", 58, 39)
    return conn, pfad, start


def _bild_dq_rueckfrage(lauf: _Lauf) -> None:
    """Rückfrage zur Disqualifikation wegen unsportlichen Verhaltens: drei Starts, zwei Hunde, dieselbe Person."""
    conn, pfad, start = neuer_po_termin(lauf.termine, mit_zweitem_hund=True)
    fenster = _hauptfenster(conn, pfad)
    _ansicht(fenster, "ergebnisse")
    tab = fenster.ergebnis_tab
    frage = tab.dq_rueckfrage_zum_zeigen(tab.zeile_von(start), "fehlverhalten_hf")
    if frage is None:
        raise RuntimeError("Die Disqualifikation trifft keine weiteren Starts, es gibt keine Rückfrage")
    frage.show()
    _warten()
    lauf.aufnehmen(fenster, "handbuch_dq_rueckfrage", davor=frage)
    frage.close()
    _schliessen(fenster, conn)


def _bild_demo(lauf: _Lauf) -> None:
    import desktop_demo

    alt_tempdir = tempfile.tempdir
    tempfile.tempdir = str(lauf.termine.neuer_ordner())
    tempo = desktop_demo.DemoTour.TEMPO
    desktop_demo.DemoTour.TEMPO = 0
    _heute_setzen(PRUEFUNGSTAG)  # Die Demo findet „heute“ statt.
    conn, pfad, _ids = lauf.termine.neu()
    fenster = _hauptfenster(conn, pfad)
    tour = desktop_demo.DemoTour(fenster=fenster)
    try:
        tour.starten()
        for _ in range(30):
            _warten(100)
            if tour._schritte[tour._index].titel.endswith("Ergebnisse eintragen"):
                break
            tour.weiter()
        else:
            raise RuntimeError("Demo: Schritt „Ergebnisse eintragen“ nicht gefunden")
        _warten(800)
        # Countdown auf die echte Wartezeit des Schritts einfrieren (seit X6 nach Textlänge).
        tour._countdown.stop()
        tour._panel.countdown_anzeigen(tour._wartezeit())
        _warten()
        bild = lauf._bild(fenster, "handbuch_demo")
        # Das Erklärfenster ist ein eigenes Fenster und sitzt im Programm unten links
        # (DemoPanel._in_ecke_setzen); offscreen gibt es keinen passenden Bildschirm,
        # deshalb hier an dieselbe Stelle malen.
        lauf.malen(bild, tour._panel, "handbuch_demo", 24, bild.height() - tour._panel.height() - 24)
        lauf.speichern(bild, "handbuch_demo")
    finally:
        tour.beenden()
        _warten(300)
        desktop_demo.DemoTour.TEMPO = tempo
        tempfile.tempdir = alt_tempdir
    _schliessen(fenster, conn)


#: Funktion je Aufnahme und die Bilder, die sie liefert. Jede steht für sich und läuft nur, wenn eines ihrer Bilder
#: gewünscht ist.
AUFNAHMEN = (
    (_bild_start, ("handbuch_start",)),
    (_bild_termin_anlegen, ("handbuch_termin_anlegen",)),
    (_bild_ueberblick, ("handbuch_ueberblick",)),
    (_bild_ansicht("termindaten", "handbuch_termindaten", **TERMINDATEN), ("handbuch_termindaten",)),
    (_bild_ansicht("teilnehmer", "handbuch_teilnehmer", mit_ohne_startnummer=True), ("handbuch_teilnehmer",)),
    (_bild_teilnehmer_dialoge, ("handbuch_teilnehmer_dialog_ed", "handbuch_teilnehmer_dialog_dk")),
    (_bild_ansicht("meldungen", "handbuch_formular_import"), ("handbuch_formular_import",)),
    (_bild_zeitplan, ("handbuch_zeitplan", "zeitplan")),
    (_bild_ergebniserfassung, ("handbuch_ergebniserfassung", "ergebniserfassung")),
    (_bild_dq_rueckfrage, ("handbuch_dq_rueckfrage",)),
    (_bild_ansicht("rangliste", "handbuch_auswertung", ergebnisse="alle"), ("handbuch_auswertung",)),
    (_bild_ansicht("bedarf", "handbuch_uebersicht"), ("handbuch_uebersicht",)),
    (_bild_abrechnung, ("handbuch_abrechnung",)),
    (_bild_verwaltung, ("handbuch_verwaltung",)),
    (_bild_ansicht("ausdrucke", "handbuch_export"), ("handbuch_export",)),
    (_bild_datensicherung, ("handbuch_datensicherung",)),
    (_bild_sicherung_dialoge, ("handbuch_aus_sicherung_holen", "handbuch_ergebnisse_aus_kopie")),
    (_bild_richter_handy, ("handbuch_richter_handy",)),
    (_bild_web_dialoge, ("handbuch_web_verbindung", "handbuch_web_bericht")),
    (_bild_ansicht("einstellungen", "handbuch_einstellungen"), ("handbuch_einstellungen",)),
    (_bild_demo, ("handbuch_demo",)),
)


def argumente(argv: list[str] | None, beschreibung: str, groessen: dict[str, tuple[int, int]]) -> argparse.Namespace:
    """Kommandozeile, gemeinsam mit web_screenshots.py. `nur` ist danach die Liste der gewünschten Bilder."""
    global PRUEFUNGSTAG
    parser = argparse.ArgumentParser(description=beschreibung)
    parser.add_argument("--ziel", type=Path, default=REPO / "docs" / "bilder", help="Ordner (Vorgabe: docs/bilder)")
    parser.add_argument("--nur", default="", help="kommagetrennte Bildnamen ohne .png, siehe --liste")
    parser.add_argument("--liste", action="store_true", help="nur Namen und Größen der Bilder ausgeben")
    parser.add_argument("--pruefungstag", type=datetime.date.fromisoformat, default=PRUEFUNGSTAG, metavar="JJJJ-MM-TT",
                        help="Prüfungstag der gezeigten Termine (Vorgabe: %(default)s)")
    args = parser.parse_args(argv)
    args.nur = [n.strip().removesuffix(".png") for n in args.nur.split(",") if n.strip()] or list(groessen)
    unbekannt = [n for n in args.nur if n not in groessen]
    if unbekannt:
        parser.error(f"unbekannte Bilder: {', '.join(unbekannt)} (möglich: {', '.join(groessen)})")
    PRUEFUNGSTAG = args.pruefungstag
    if args.liste:
        for name in args.nur:
            print(f"{name}.png: {groessen[name][0]} x {groessen[name][1]}")
    return args


def main(argv: list[str] | None = None) -> list[Path]:
    args = argumente(argv, __doc__.splitlines()[0], BILD_DATEIEN)
    if args.liste:
        return []
    args.ziel.mkdir(parents=True, exist_ok=True)

    # ignore_cleanup_errors: nach der Demo hält das Hauptfenster die Datei ggf. noch offen.
    with tempfile.TemporaryDirectory(prefix="shs-screenshots-", ignore_cleanup_errors=True) as tmp:
        _abschotten(Path(tmp))
        _umgebung_einrichten()
        lauf = _Lauf(Path(tmp), args.ziel, set(args.nur))
        for aufnahme, namen in AUFNAHMEN:
            if lauf.will(*namen):
                _heute_setzen(PRUEFUNGSTAG - datetime.timedelta(days=TAGE_VORHER))
                aufnahme(lauf)
        _warten(300)
    fehlt = set(args.nur) - {pfad.stem for pfad in lauf.erzeugt}
    if fehlt:
        raise RuntimeError(f"Nicht aufgenommen: {', '.join(sorted(fehlt))}")
    for pfad in lauf.erzeugt:
        breite, hoehe = BILD_DATEIEN[pfad.stem]
        print(f"{pfad.name}: {breite} x {hoehe}, {pfad.stat().st_size // 1024} KB")
    return lauf.erzeugt


def _sauber_beenden() -> None:
    """Ohne Ereignisschleife löscht deleteLater() die Fenster nie; sie blieben bis zum
    Aufräumen von Python liegen, nach der QApplication. Mit PySide6 6.12 stürzte das Skript
    dabei unter Windows gelegentlich ab (0xC0000005, CI 01.11.2026, Build 1.0.53) - die
    Bilder waren fertig, der Rückgabewert aber falsch. Deshalb hier alle Fenster löschen und
    Qt geordnet herunterfahren, solange Python noch vollständig ist."""
    from PySide6.QtCore import QCoreApplication, QEvent

    app = QApplication.instance()
    if app is None:
        return
    for fenster in app.topLevelWidgets():
        fenster.close()
        fenster.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    if hasattr(app, "shutdown"):  # QCoreApplication.shutdown gibt es erst in neueren PySide6
        app.shutdown()


if __name__ == "__main__":
    main()
    _sauber_beenden()
