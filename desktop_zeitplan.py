"""
Ansicht „Zeitplan“ der Desktop-Oberfläche (aus app.py ausgelagert, offene Punkte O5,
19.10.2026): Richter-Spuren mit frei sortierbaren Prüfungsblöcken und Pausen, automatische
Verteilung, Überschneidungsprüfung und PDF-Ausgabe. Die Planungslogik selbst steht in db.py
(Abschnitt Zeitplan).

Bewusst KEIN `import app` (siehe desktop_programm.py): gemeinsame Helfer liegen in
desktop_gemeinsam.py.
"""

from __future__ import annotations

import datetime
import html
import sqlite3
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from functools import partial

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QContextMenuEvent,
    QCursor,
    QFont,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from db import (
    _zeitplan_startzeit,
    lies_pruefungsdatum,
    add_zeitplan_pause,
    feste_pausenzeit,
    add_zeitplan_pause_bei_allen,
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    aendere_feste_pause,
    aktualisiere_zeitplan_eintrag,
    automatische_zeitplan_verteilung,
    letzter_block_vor,
    berechne_zeitplan,
    berechne_zeitplan_bloecke,
    dk_mindestabstand,
    GROESSTER_MINDESTABSTAND,
    GROESSTE_PRUEFUNGSDAUER,
    get_veranstaltung,
    gleiche_richter_satz,
    gleiche_richternamen,
    list_zeitplan_eintraege,
    list_zeitplan_richter,
    loese_feste_pause,
    pausen_vorschau,
    pausen_zur_uhrzeit,
    verteilung_vorschau,
    speichere_standard_dauer,
    loesche_zeitplan_eintrag,
    loesche_zeitplan_richter,
    termine_ordner,
    umbenennen_zeitplan_richter,
    verschiebe_zeitplan_eintrag,
    verschiebe_zeitplan_eintrag_zu_richter,
    verschiebe_zeitplan_richter,
    zeitplan_bloecke_je_pruefung,
    zeitplan_eintrag,
    zeitplan_gruppen_status,
    zeitplan_richter_aus_veranstaltung_anlegen,
    zeitplan_schaeden,
    zeitplan_standard_dauer,
    zeitplan_start_hinweis,
    zeitplan_disziplin_einzeln,
    zeitplan_stand,
    zeitplan_stand_herstellen,
    zeitplan_ueberschneidungen,
    zeitplan_bezeichnung,
)
from desktop_bausteine import (
    AktionsLeiste,
    AnsichtsKopf,
    FussLeiste,
    HinweisZeile,
    MehrKnopf,
    UmbruchLabel,
    _zeilen_umbrechen,
    als_hauptknopf,
)
from desktop_darstellung import _farbe
from shs_core import FREITAG_FRUEHESTER_BEGINN, freitag_beginn_zu_frueh
from desktop_dialoge import PauseDialog, PruefungsblockDialog, VerteilenDialog
from desktop_dialoge_planung import uhrzeit_lesen
from desktop_gemeinsam import zugaengliche_namen_setzen
from desktop_gemeinsam import (
    UmbruchReihe,
    mit_beschriftung,
    _Ablageort,
    _ablageort_ordner_oeffnen,
    _aktualisiere_veranstaltung_feld,
    text_ohne_kuerzel,
    _ausfuehren,
    _db_fehler_anzeigen,
    _ja_nein,
    _klartext_tooltip,
    _zeitplan_pdf_exportieren,
    kurzer_hinweis,
    symbol,
    symbol_html,
    symbol_setzen,
)
from desktop_rollen import RollFlaeche, fokus_ohne_rollen, zuletzt_maus
from desktop_rueckgaengig import RueckgaengigSpeicher, Suchfeld

#: Bezeichnung der Pause aus „Automatisch verteilen…“ - daran erkennt ein erneutes Verteilen
#: die bisherige Mittagspause wieder (UX-Test 2026-11, T1). Eine von Hand ebenso benannte
#: Pause gilt dabei bewusst auch als Mittagspause (Abschluss-QS B11).
MITTAGSPAUSE = "Mittagspause"

#: Die Kürzel der Blöcke (UX-Test 12/2026, G10), als Hinweis unter dem Mauszeiger.
KUERZEL_IM_ZEITPLAN = "LK ist die Leistungsklasse, DK der Dreikampf, ED eine einzelne Disziplin."

#: Steht am zweiten Teil eines Blocks, den eine feste Pause unterbricht (Marco 25.12.2026).
FORTSETZUNG = "Fortsetzung nach der Pause"


def _gleicher_stand(a: dict, b: dict) -> bool:
    """Gleiche Stände des Zeitplans; ein nie gespeicherter Wert gilt wie der gleich große gespeicherte."""
    return (all(a[k] == b[k] for k in a
                if k not in ("dk_mindestabstand", "zeitplan_standard_dauer", "zeitplan_disziplin_einzeln"))
            and zeitplan_disziplin_einzeln(a) == zeitplan_disziplin_einzeln(b)
            and dk_mindestabstand(a) == dk_mindestabstand(b)
            and zeitplan_standard_dauer(a) == zeitplan_standard_dauer(b))


def _block_titel(block: dict) -> str:
    """„Trümmer LK 3“ bzw. die Pause „Besprechung“, in Anführungszeichen."""
    if block["typ"] == "pause":
        return f"die Pause „{block['bezeichnung'] or 'Pause'}“"
    return f"„{zeitplan_bezeichnung(block['art'], block['stufe'], block['disziplin'])}“"


def _weil(beginn: str, wunsch: str, davor: dict | None, unterbricht: dict | None = None) -> str:
    """Warum eine Pause nicht zur gewünschten Uhrzeit beginnt, als Nebensatz; "" zur Wunschzeit. `davor`: was bis zu
    ihrem Beginn läuft. `unterbricht`: der Block, der nach ihr weitergeht (Marco 25.12.2026); er wird immer genannt."""
    if unterbricht:
        return f", zwischen zwei Teams von {_block_titel(unterbricht)}"
    if beginn == wunsch:
        return ""
    if beginn < wunsch:
        return ", direkt nach dem Block davor"
    return f", weil {_block_titel(davor)} bis dahin läuft" if davor else ", weil der Zeitplan erst dann beginnt"


def _keine_pause_noetig(vorschau: list[dict], wunsch: str) -> str:
    """Leer, solange wenigstens ein Richter die Pause bekommt; sonst, dass das in Ordnung ist (UX-Test 12/2026)."""
    if not vorschau or any(v["beginn"] for v in vorschau):
        return ""
    enden = [v["planende"] for v in vorschau if v["planende"]]
    if not enden:
        return "Im Plan steht noch keine Prüfung."
    return f"Der Plan ist schon um {max(enden)} Uhr zu Ende, ihr braucht um {wunsch} Uhr keine Pause."


def _pausen_zeilen(vorschau: list[dict], wunsch: str) -> list[str]:
    """Je Richter, wann die Pause bei ihm beginnt und warum (UX-Test 12/2026), aus pausen_vorschau."""
    zeilen = []
    for v in vorschau:
        if v["beginn"]:
            text = f"{v['beginn']} Uhr{_weil(v['beginn'], wunsch, v['davor'], v['unterbricht'])}"
        elif v["planende"]:
            text = f"keine Pause, schon um {v['planende']} Uhr fertig"
        else:
            text = "keine Pause, noch nichts im Plan"
        zeilen.append(f"{v['richter_name'] or 'Richter'}: {text}")
    return zeilen


def _pausen_vorschau_text(vorschau: list[dict], wunsch: str) -> str:
    """Vor dem Einfügen: wo die Pause landen wird."""
    keine = _keine_pause_noetig(vorschau, wunsch)
    return keine or "So kommt die Pause in den Plan:\n" + "\n".join(_pausen_zeilen(vorschau, wunsch))


def _pause_bei_allen_hinweis(vorschau: list[dict], wunsch: str) -> tuple[int, str]:
    """Gemeinsame Meldung für „Pause bei allen Richtern“ und die Mittagspause aus
    „Automatisch verteilen…“ (Abschluss-QS B11, K2): (Zahl der Richter mit Pause, Hinweis).
    Der Hinweis ist leer, wenn die Pause überall zur Wunschzeit beginnt. `vorschau`: pausen_vorschau vor dem
    Einfügen."""
    anzahl = sum(1 for v in vorschau if v["beginn"])
    if vorschau and anzahl == 0:
        # Verifikation A4, Befund 4: der häufigste Fall bei kleinen Prüfungen.
        grund = _keine_pause_noetig(vorschau, wunsch)
        if not any(v["planende"] for v in vorschau):
            return 0, f"Keine Pause eingefügt: {grund}"
        return 0, (f"Keine Pause eingefügt, und das ist in Ordnung: {grund}\n\nWird der Plan später länger, füge sie im "
                   "Kopf einer Spalte mit „Pause…“ ein (bei wenig Platz unter „Mehr“) und setze dort den Haken „Bei "
                   "allen Richtern einfügen, um“.")
    if any(v["beginn"] != wunsch for v in vorschau):
        # UX-Nachtest 03.10.2026, N3: "um 12:00 eingefügt" stimmte nicht, wenn ein Block noch
        # läuft - tatsächliche Zeiten nennen. UX-Test 03.11.2026, X1: Wer vorher fertig ist,
        # bekommt keine Pause - das steht ebenfalls da.
        return anzahl, f"Die Pause beginnt nicht überall um {wunsch}:\n\n" + "\n".join(_pausen_zeilen(vorschau, wunsch))
    return anzahl, ""


def _laenger_satz(laenger: dict, mindestabstand: int) -> str:
    """Um wie viel „Automatisch verteilen“ den Tag verlängert hat und wofür (Marco 25.12.2026), "" ohne
    Verlängerung. `laenger`: Ergebnis von automatische_zeitplan_verteilung."""
    stunden, minuten = divmod(laenger["minuten"], 60)
    if not stunden and not minuten:
        return ""
    dauer = " und ".join(
        [f"{stunden} {'Stunde' if stunden == 1 else 'Stunden'}"] * bool(stunden)
        + [f"{minuten} {'Minute' if minuten == 1 else 'Minuten'}"] * bool(minuten))
    texte = {"gleichzeitig": "niemand gleichzeitig bei zwei Richtern steht",
             "abstand": f"zwischen zwei Starts mindestens {mindestabstand} Minuten liegen",
             "disziplin": "keine Disziplin bei zwei Richtern gleichzeitig läuft"}
    gruende = [texte[g] for g in laenger["gruende"]]
    damit = " und ".join(", ".join(gruende).rsplit(", ", 1))
    return f"Der Tag endet {dauer} später" + (f", damit {damit}." if damit else ".")


def _anzahl_pruefungen(gruppen: list[dict]) -> int:
    """Zahl der Prüfungen in Zeitplan-Gruppen - der Dreikampf zählt als eine, obwohl er je
    Disziplin eine Gruppe hat (Nachtest 2, N10)."""
    return len({(g["art"], g["stufe"], g["disziplin"] if g["art"] == "ED" else None) for g in gruppen})


def _doppelt_kurz(status_liste: list[dict]) -> str:
    """„doppelt eingeplant: Trümmer LK 1“, bei mehreren nur die Anzahl."""
    namen = _doppelte(status_liste, mit_richter=False)
    return f"{len(namen)} Prüfungen doppelt eingeplant" if len(namen) > 1 else f"doppelt eingeplant: {namen[0]}"


def _doppelte(status_liste: list[dict], mit_richter: bool = True) -> list[str]:
    """Doppelt eingeplante Prüfungen (UX-Test 12/2026), z. B. „Trümmer LK 1 (Anna, Bernd)“."""
    return [zeitplan_bezeichnung(g["art"], g["stufe"], g["disziplin"])
            + (f" ({', '.join(dict.fromkeys(b['richter_name'] or 'Richter' for b in g['bloecke']))})" if mit_richter else "")
            for g in status_liste if len(g["bloecke"]) > 1]


def _offen_text(status_liste: list[dict]) -> str:
    """Stand von „Offene Starts“ in einem Satzteil, z. B. „2 Prüfungen offen“. Fehlt von einem Dreikampf nur ein Teil
    der Disziplinen, ist er „teilweise offen“."""
    offen = [g for g in status_liste if not g["eingeplant"]]
    if not offen:
        return "Alles eingeplant"
    anzahl = _anzahl_pruefungen(offen)
    # Was in beiden Listen steht, zählte doppelt: so viele sind nur zum Teil eingeplant.
    teilweise = anzahl + _anzahl_pruefungen([g for g in status_liste if g["eingeplant"]]) - _anzahl_pruefungen(status_liste)
    ganz = anzahl - teilweise
    teile = [f"{ganz} {'Prüfung' if ganz == 1 else 'Prüfungen'} offen"] if ganz else []
    if teilweise:
        wort = "" if ganz else "Prüfung " if teilweise == 1 else "Prüfungen "
        teile.append(f"{teilweise} {wort}teilweise offen")
    return ", ".join(teile)


#: Verifikation 16.12.2026: Seit F3 zählen auch Hundeführer mit zwei Hunden als Überschneidung.
_BZW_HUNDEFUEHRER = " bzw. Hundeführer"


def _mit_hundefuehrer(konflikte: list[dict]) -> bool:
    return any(k.get("hundefuehrer") for k in konflikte)


#: Höchstbreite einer Richter-Spalte im Zeitplan (Pixel): breit genug, dass Blockköpfe wie
#: „DK LK 1 – Behältnisstrecke (2 Teilnehmer, 09:00–09:20)“ in einer Zeile stehen.
_RICHTER_SPALTE_MAX = 460
_OHNE_GRENZE = 16777215  # QWIDGETSIZE_MAX

#: Zusätze zum gemeinsamen Stylesheet, ohne Farben (die wechseln mit dem Design): fetter Gruppentitel, und in den
#: schmaleren Knöpfen einer Richter-Spalte Platz für den Pfeil von „Mehr“.
_TITEL_QSS = "QGroupBox { font-weight: bold; }"
_SPALTEN_QSS = _TITEL_QSS + """
#richterSpalte QPushButton[mitMenue="ja"] { padding-right: 20px; }
#richterSpalte QPushButton[mitMenue="ja"]:focus { padding-right: 19px; }"""


class _OffeneZeile(QPushButton):
    """„Offene Starts“ in einer Zeile unter den Spalten, wenn daneben kein Platz ist (Marco 24.12.2026): Pfeil, Symbol
    und Stand. Umgeschaltet zeigt die Ansicht darunter die ganze Liste."""

    def __init__(self):
        super().__init__()
        self.setObjectName("linkKnopf")
        self.setCheckable(True)
        self.setToolTip("Offene Starts: ganze Liste zeigen oder zuklappen")
        # Darf schmaler werden als sein Text (siehe minimumSizeHint): Sonst machte ein langer Stand die Ansicht so breit,
        # dass „Offene Starts“ wieder daneben passte, und beides wechselte sich ohne Ende ab.
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self._pfeil, self._zeichen, self.text_label = QLabel(), QLabel(), QLabel()
        self.text_label.setTextFormat(Qt.PlainText)
        reihe = QHBoxLayout(self)
        reihe.setContentsMargins(8, 5, 8, 5)
        reihe.setSpacing(6)
        for label in (self._pfeil, self._zeichen, self.text_label):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            reihe.addWidget(label)
        reihe.addStretch()
        self.toggled.connect(self._klappen_zeigen)
        self._klappen_zeigen(False)

    def _klappen_zeigen(self, offen: bool) -> None:
        symbol_setzen(self._pfeil, "chevron-down" if offen else "chevron-right")
        self.setAccessibleDescription("aufgeklappt" if offen else "zugeklappt")

    def setzen(self, text: str, zeichen: str = "", farbe: str = "") -> None:
        self.text_label.setText(text)
        self.setAccessibleName(f"Offene Starts: {text}")
        self._zeichen.setHidden(not zeichen)
        if zeichen:
            symbol_setzen(self._zeichen, zeichen, farbe)

    # QPushButton fragt sein eigenes Layout nicht nach der Größe.
    def sizeHint(self) -> QSize:  # noqa: N802
        return self.layout().sizeHint()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(200, self.layout().minimumSize().height())  # ein langer Text macht die Ansicht nicht breiter


@dataclass(frozen=True)
class _Zeile:
    """Inhalt einer Listenzeile für `_BlockDelegate`. Der Text des Listeneintrags bleibt daneben vollständig
    (Bildschirmleser, Rückfragen)."""

    art: str  # "block" (Kopf eines Prüfungsblocks), "pause" oder "team"
    titel: str
    zeit: str
    nummer: str = ""  # nur "team"
    zusatz: str = ""  # „2 Teilnehmer“, „fest um 12:00 Uhr“
    hinweis: str = ""  # Überschneidung im Klartext
    letzte: bool = True  # letzte Zeile ihres Blocks


#: Die `_Zeile` eines Listeneintrags; weit weg von den Rollen der Tabellen (desktop_bausteine).
_ZEILE_ROLLE = Qt.UserRole + 110


class _BlockDelegate(QStyledItemDelegate):
    """Zeichnet die Zeilen eines Prüfungsblocks zusammen als eine Fläche mit Balken links: oben Name, Zeitraum
    und Zahl der Teilnehmer, darunter je Team Beginn, Startnummer und Name. Zu lange Texte brechen um."""

    BALKEN = 5
    LINKS = BALKEN + 9
    RECHTS = 8
    OBEN = 5
    LUECKE = 6  # zwischen zwei Blöcken
    SYMBOL = 14

    def _texte(self, zeile: _Zeile, grundschrift: QFont, breite: int) -> tuple[list[tuple], int]:
        """Textstücke (x, y, Breite, Text, Schrift, Farbe, Ausrichtung) und die Höhe der Zeile ohne die Lücke."""
        metrik = QFontMetrics(grundschrift)
        hoehe = metrik.height()
        rechts = max(breite - self.RECHTS, self.LINKS + 40)
        stuecke: list[tuple] = []

        def umbrechen(text: str, schrift: QFont, x: int, y: int, farbe: str) -> int:
            zeilen, _gekuerzt = _zeilen_umbrechen(text, schrift, rechts - x, 8)
            for stueck in zeilen:
                stuecke.append((x, y, rechts - x, stueck, schrift, farbe, Qt.AlignLeft))
                y += hoehe
            return y

        if zeile.art == "team":
            y = 1
            zeit_breite = metrik.horizontalAdvance("00:00")
            nummer_breite = max(metrik.horizontalAdvance("000"), metrik.horizontalAdvance(zeile.nummer))
            x = self.LINKS
            farbe = "ROT_TEXT" if zeile.hinweis else "TEXT"
            stuecke.append((x, y, zeit_breite, zeile.zeit, grundschrift, farbe, Qt.AlignLeft))
            x += zeit_breite + 8
            stuecke.append((x, y, nummer_breite, zeile.nummer, grundschrift, farbe, Qt.AlignRight))
            x += nummer_breite + 8
            y = umbrechen(zeile.titel, grundschrift, x, y, farbe)
            if zeile.hinweis:
                y = umbrechen(zeile.hinweis, grundschrift, x, y, farbe) + 2
            return stuecke, y + 1 + (self.OBEN if zeile.letzte else 0)

        fett = QFont(grundschrift)
        fett.setBold(zeile.art == "block")
        x = self.LINKS + (self.SYMBOL + 5 if zeile.hinweis else 0)
        y = self.OBEN
        farbe = "ROT_TEXT" if zeile.hinweis else "TEXT"
        angaben = " · ".join(t for t in (zeile.zeit, zeile.zusatz) if t)
        angaben_breite = metrik.horizontalAdvance(angaben) + 2
        if x + QFontMetrics(fett).horizontalAdvance(zeile.titel) + 16 + angaben_breite <= rechts:
            stuecke.append((x, y, rechts - x - angaben_breite - 8, zeile.titel, fett, farbe, Qt.AlignLeft))
            stuecke.append((rechts - angaben_breite, y, angaben_breite, angaben, grundschrift, "TEXT_GEDAEMPFT",
                            Qt.AlignRight))
            y += hoehe
        else:
            y = umbrechen(zeile.titel, fett, x, y, farbe)
            y = umbrechen(angaben, grundschrift, x, y, "TEXT_GEDAEMPFT")
        return stuecke, y + (self.OBEN if zeile.letzte else 2)

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        zeile = index.data(_ZEILE_ROLLE)
        liste = option.widget
        if zeile is None or liste is None:
            return super().sizeHint(option, index)
        breite = liste.viewport().width()
        # Die Schrift der Liste, nicht option.font: Kopfzeilen tragen dort schon ihre Fettschrift.
        return QSize(breite, self._texte(zeile, liste.font(), breite)[1] + (self.LUECKE if zeile.letzte else 0))

    def paint(self, maler, option, index) -> None:  # type: ignore[override]
        zeile = index.data(_ZEILE_ROLLE)
        liste = option.widget
        if zeile is None or liste is None:
            super().paint(maler, option, index)
            return
        r = QRect(option.rect)
        gewaehlt = index.data(Qt.UserRole) == liste.gewaehlter_eintrag()
        maler.save()
        maler.setClipRect(r)
        maler.setRenderHint(QPainter.Antialiasing)
        # Runde Ecken nur an der ersten und letzten Zeile: sonst reicht die Fläche über den Rand hinaus.
        flaeche = QRectF(r).adjusted(1.5, 1.5 if zeile.art != "team" else -20, -1.5,
                                     -self.LUECKE - 1.5 if zeile.letzte else 20)
        pfad = QPainterPath()
        pfad.addRoundedRect(flaeche, 6, 6)
        maler.fillPath(pfad, _farbe("AUSWAHL" if gewaehlt else "HINTERGRUND" if zeile.art == "pause" else "KARTE"))
        maler.save()
        maler.setClipPath(pfad, Qt.IntersectClip)
        if zeile.art == "team" and zeile.hinweis:
            maler.fillRect(r, _farbe("ROT_HELL"))
        maler.fillRect(QRectF(flaeche.left(), r.top(), self.BALKEN, r.height()),
                       _farbe("RAND" if zeile.art == "pause" else "AKZENT"))
        maler.restore()
        rahmen = QPen(_farbe("AKZENT"), 2) if gewaehlt else QPen(_farbe("TRENNER"), 1)
        maler.setPen(rahmen)
        maler.drawPath(pfad)
        stuecke, _hoehe = self._texte(zeile, liste.font(), r.width())
        if zeile.art != "team" and zeile.hinweis:
            zeichen = QFontMetrics(liste.font()).height()
            symbol("alert-triangle", "ROT_TEXT", self.SYMBOL).paint(maler, QRect(
                r.left() + self.LINKS, r.top() + self.OBEN + (zeichen - self.SYMBOL) // 2, self.SYMBOL, self.SYMBOL))
        for x, y, breite, text, schrift, farbe, seite in stuecke:
            maler.setFont(schrift)
            maler.setPen(_farbe(farbe))
            maler.drawText(QRect(r.left() + x, r.top() + y, breite, QFontMetrics(schrift).height()),
                           int(seite | Qt.AlignVCenter | Qt.TextDontClip), text)
        maler.restore()


class _ZuKnopf(QPushButton):
    """„Zu <Name>“: immer so breit wie der breiteste mögliche Name, damit die Knöpfe daneben stehen bleiben."""

    NAME_ZEICHEN = 16  # längere Namen werden gekürzt, der volle steht im Hinweis

    def __init__(self) -> None:
        super().__init__("Zu anderem Richter")
        self._namen: list[str] = []

    def beschriftung(self, name: str) -> str:
        metrik = self.fontMetrics()
        return text_ohne_kuerzel("Zu " + metrik.elidedText(
            name, Qt.ElideRight, self.NAME_ZEICHEN * metrik.averageCharWidth()))

    def namen_setzen(self, namen: list[str]) -> None:
        self._namen = namen
        self.updateGeometry()

    def sizeHint(self) -> QSize:  # noqa: N802
        groesse = super().sizeHint()
        metrik = self.fontMetrics()

        def breite(text: str) -> int:
            return metrik.size(Qt.TextShowMnemonic, text).width()  # „&&“ ist nur ein Zeichen

        laengster = max((breite(self.beschriftung(n)) for n in self._namen), default=0)
        return QSize(groesse.width() + max(laengster - breite(self.text()), 0), groesse.height())


@dataclass
class _Zug:
    """Was gerade mit der Maus gezogen wird; eins je Ansicht, von allen ihren Listen gelesen."""

    quelle: "_BlockListe | None" = None
    eintrag_id: int = 0


class _BlockListe(QListWidget):
    """Liste einer Richter-Spalte, in der sich Prüfungsblöcke und Pausen mit der Maus an eine
    andere Stelle ziehen lassen (Marco 10.11.2026, UI-Abgleich: bisher nur „Hoch“/„Runter“), auch in die Liste
    eines anderen Richters (Marco 24.12.2026).
    Qt verschiebt dabei nichts selbst - die Liste meldet nur (gezogener Eintrag, Ziel-Eintrag) bzw. den Punkt des
    Loslassens, die Ansicht ordnet in der Datenbank um und baut die Spalte neu auf."""

    eintrag_verschoben = Signal(int, int)  # gezogener Eintrag, Eintrag an der Zielstelle
    zug_begonnen = Signal()
    zug_beendet = Signal()  # auch nach Esc oder Loslassen daneben
    losgelassen = Signal(QPoint)  # Eintrag eines anderen Richters losgelassen (Bildschirmpunkt)
    menue_gewuenscht = Signal(QPoint)  # Rechtsklick oder Menütaste auf einem Eintrag (Bildschirmpunkt)

    LEER_TEXT = ("Noch nichts eingeplant. „Prüfungsblock hinzufügen…“ steht oben in der Spalte, bei wenig Platz unter "
                 "„Mehr“.")

    def __init__(self, richter_id: int = 0, richter: str = "", zug: _Zug | None = None) -> None:
        super().__init__()
        self.richter_id = richter_id
        self.richter = richter
        self._zug = zug if zug is not None else _Zug()
        self._marke: int | None = None  # Höhe der Einfügemarke, siehe marke_setzen
        self.setFrameShape(QFrame.NoFrame)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setItemDelegate(_BlockDelegate(self))
        self.itemSelectionChanged.connect(self.viewport().update)  # ein Block hat mehrere Zeilen

    def gewaehlter_eintrag(self) -> int | None:
        gewaehlt = self.selectedItems()
        return gewaehlt[0].data(Qt.UserRole) if gewaehlt else None

    def eintrag_ids(self) -> list[int]:
        """Die Einträge in ihrer Reihenfolge, jeder einmal."""
        return list(dict.fromkeys(self.item(i).data(Qt.UserRole) for i in range(self.count())))

    def pausen_im_block(self) -> dict[int, int]:
        """Pause, die einen Block unterbricht -> dieser Block (Marco 25.12.2026). Seine Zeilen stehen davor und
        danach."""
        ids = [self.item(i).data(Qt.UserRole) for i in range(self.count())]
        letzte = {eintrag_id: i for i, eintrag_id in enumerate(ids)}
        ergebnis, block = {}, None
        for i, eintrag_id in enumerate(ids):
            if block is None or i > letzte[block]:
                block = eintrag_id
            elif eintrag_id != block:
                ergebnis[eintrag_id] = block
        return ergebnis

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        """Rechtsklick wählt den Eintrag wie im Explorer; die Menütaste gilt für den gewählten."""
        if event.reason() == QContextMenuEvent.Keyboard:
            item = self.selectedItems()[0] if self.selectedItems() else None
            punkt = self.viewport().mapToGlobal(self.visualItemRect(item).center()) if item is not None else None
        else:
            item, punkt = self.itemAt(event.pos()), event.globalPos()
        event.accept()
        if item is not None:
            self.setCurrentItem(item)
            self.menue_gewuenscht.emit(punkt)

    def focusInEvent(self, event) -> None:  # type: ignore[override]
        super().focusInEvent(event)
        self.viewport().update()

    def focusOutEvent(self, event) -> None:  # type: ignore[override]
        super().focusOutEvent(event)
        self.viewport().update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        super().paintEvent(event)
        maler = QPainter(self.viewport())
        rand = self.viewport().rect()
        if not self.count():
            maler.setPen(_farbe("TEXT_GEDAEMPFT"))
            maler.drawText(rand.adjusted(8, 8, -8, -8), int(Qt.AlignTop | Qt.AlignLeft | Qt.TextWordWrap), self.LEER_TEXT)
        if self.hasFocus():  # Tastatur: welche Spalte gerade gilt
            maler.setPen(QPen(_farbe("LINK"), 2))
            maler.drawRect(rand.adjusted(1, 1, -1, -1))
        if self._marke is not None:  # hier landet der gezogene Block eines anderen Richters
            maler.setRenderHint(QPainter.Antialiasing)
            maler.setPen(QPen(_farbe("AKZENT"), 3))
            y = min(max(self._marke, 5), rand.height() - 5)
            maler.drawLine(8, y, rand.width() - 4, y)
            maler.setBrush(_farbe("AKZENT"))
            maler.drawEllipse(QPoint(6, y), 3, 3)

    # --- Ziehen ------------------------------------------------------------------------------

    def startDrag(self, aktionen) -> None:  # type: ignore[override]  # noqa: N802
        item = self.currentItem()
        if item is None or item.data(Qt.UserRole) is None:
            return
        self._zug.quelle, self._zug.eintrag_id = self, int(item.data(Qt.UserRole))
        self.zug_begonnen.emit()
        try:
            super().startDrag(aktionen)
        finally:
            self._zug.quelle = None
            self.zug_beendet.emit()

    def _von_anderem_richter(self) -> bool:
        return self._zug.quelle is not None and self._zug.quelle is not self

    def einfuegestelle(self, punkt: QPoint) -> tuple[int | None, int]:
        """(Eintrag, vor dem ein hier losgelassener Block landet, oder None = ans Ende; Höhe der Marke). Es zählt
        die Mitte jedes Blocks mit allen seinen Zeilen, auch über eine Pause mitten darin hinweg."""
        unten = 0
        im_block = self.pausen_im_block()
        for eintrag_id in self.eintrag_ids():
            if eintrag_id in im_block:
                continue
            zeilen = [self.visualItemRect(self.item(i)) for i in range(self.count())
                      if self.item(i).data(Qt.UserRole) == eintrag_id]
            oben, unten = zeilen[0].top(), zeilen[-1].bottom()
            if punkt.y() < (oben + unten) / 2:
                return eintrag_id, oben - 2
        return None, unten - 2

    def marke_setzen(self, punkt: QPoint | None) -> None:
        """Zeigt, wo der Block beim Loslassen an `punkt` (in der Liste) landet; None nimmt die Marke weg."""
        marke = None if punkt is None else self.einfuegestelle(punkt)[1]
        if marke != self._marke:
            self._marke = marke
            self.viewport().update()

    def _zug_annehmen(self, event) -> None:
        self.marke_setzen(event.position().toPoint())
        event.setDropAction(Qt.MoveAction)
        event.accept()

    def dragEnterEvent(self, event) -> None:  # type: ignore[override]  # noqa: N802
        if self._von_anderem_richter():  # Qt nimmt hier sonst nur die eigenen Zeilen an
            self._zug_annehmen(event)
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:  # type: ignore[override]  # noqa: N802
        if self._von_anderem_richter():
            self._zug_annehmen(event)
        else:
            super().dragMoveEvent(event)

    def dragLeaveEvent(self, event) -> None:  # type: ignore[override]  # noqa: N802
        self.marke_setzen(None)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # type: ignore[override]
        self.marke_setzen(None)
        punkt = event.position().toPoint()
        # Ist die Ansicht unter dem stehenden Zeiger weitergerollt, meldet Qt das Loslassen noch der alten Liste.
        if self._von_anderem_richter() or (self._zug.quelle is self and not self.viewport().rect().contains(punkt)):
            event.ignore()
            self.losgelassen.emit(self.viewport().mapToGlobal(punkt))
            return
        quelle = self.currentItem()
        ziel = self.itemAt(event.position().toPoint()) if event.source() is self else None
        event.ignore()  # die Reihenfolge ändert allein die Datenbank
        if quelle is None or ziel is None:
            return
        quell_id, ziel_id = quelle.data(Qt.UserRole), ziel.data(Qt.UserRole)
        if quell_id is not None and ziel_id is not None and quell_id != ziel_id:
            self.eintrag_verschoben.emit(int(quell_id), int(ziel_id))


class _SpaltenKnoepfe(QWidget):
    """Zweite Kopfzeile einer Richter-Spalte mit den beiden Knöpfen zum Hinzufügen. Ausgeblendet stehen sie unter
    „Mehr“. Die Zeile verlangt keine Breite, sonst würden die Spalten durch sie breiter."""

    PAUSE_KURZ = "Pause…"  # im Menü steht mehr

    def __init__(self, block: QPushButton, pause: QPushButton, mehr: MehrKnopf):
        super().__init__()
        self._block, self._pause, self._mehr = block, pause, mehr
        pause.setAccessibleName("Pause hinzufügen…")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        reihe = QHBoxLayout(self)
        reihe.setContentsMargins(0, 0, 0, 0)
        reihe.setSpacing(4)
        reihe.addWidget(block)
        reihe.addWidget(pause)
        reihe.addStretch()

    def breite(self) -> int:
        """So breit muss die Spalte innen sein, damit beide Knöpfe ganz zu lesen sind."""
        for knopf in (self._block, self._pause):
            knopf.ensurePolished()
        masse = self._pause.fontMetrics()
        return (self._block.sizeHint().width() + self.layout().spacing() + self._pause.sizeHint().width()
                - masse.horizontalAdvance(self._pause.text()) + masse.horizontalAdvance(self.PAUSE_KURZ))

    def zeigen(self, offen: bool) -> None:
        """Erst aufrufen, wenn die Zeile im Layout der Spalte steht (sonst öffnete Qt ein eigenes Fenster)."""
        if self.isHidden() != offen and self._block.isHidden() != offen:
            return
        if not offen and self.window().focusWidget() in (self._block, self._pause):
            self._mehr.setFocus()  # dort stehen sie jetzt
        self._pause.setText(self.PAUSE_KURZ if offen else "Pause hinzufügen…")
        for widget in (self._block, self._pause, self):
            widget.setVisible(offen)


class ZeitplanTab(QWidget):
    """Zeitplan-Planung: beliebig viele Richter-Spuren, jede mit einer frei
    sortierbaren Abfolge aus Prüfungsblöcken und Pausen (siehe db.py, Abschnitt
    "Zeitplan"). "Automatisch verteilen…" erzeugt über db.automatische_zeitplan_verteilung
    einen ausgewogenen Erstvorschlag über alle Richter, der danach beliebig von Hand
    angepasst werden kann: Reihenfolge ändern, Dauer je Block überschreiben, Pausen an
    beliebiger Stelle einfügen, Blöcke und Pausen einem anderen Richter geben. Start-/Endzeiten werden nicht gespeichert, sondern
    bei jedem Aufbau dieses Tabs aus der Zeitplan-Startzeit und den aktuell erfassten
    Teilnehmern neu berechnet (siehe db.berechne_zeitplan) - ein nachträglich geänderter
    Teilnehmerstand wirkt sich dadurch automatisch aus, ohne dass der Zeitplan von Hand
    nachgezogen werden müsste. Die Spalten zeigen dabei jeden einzelnen Teilnehmer mit
    seiner berechneten Zeit (nicht nur den zusammengefassten Prüfungsblock) - Verschieben/
    Bearbeiten/Entfernen wirkt trotzdem auf den gesamten zugrundeliegenden Block, da die
    Zuteilung einzelner Teilnehmer zu einem Block automatisch aus den aktuellen
    Anmeldedaten folgt und nicht einzeln von Hand festgelegt wird.

    Der Zeitplan entsteht vor dem Prüfungstag und ist eine Orientierung für die Teilnehmer (Marco 23.12.2026):
    Hinweise bleiben ruhig und drängen nicht zum Umplanen."""

    eigener_titel = True  # siehe AnsichtsKopf

    def __init__(self, conn, ablageort: _Ablageort | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._letzte_mittagspause: tuple[str, int] | None = None  # T1, siehe _mittagspause_vorschlag
        self._letzte_mittagspause_fest = False  # „genau“ beim letzten Verteilen
        self._laenger = {"minuten": 0, "gruende": []}  # letztes Verteilen, siehe _laenger_satz
        self._letzte_mittagspause_fehlt = False  # B11: letzte Pause nirgends eingefügt
        # Wird ein `ablageort` übergeben (siehe HauptFenster), ist es dasselbe Objekt wie
        # unter „Ausdrucke“ - ein dort gewählter Ordner gilt dann auch hier als Standard-
        # Speicherort für "Zeitplan (PDF)…", und umgekehrt.
        self._ablageort = ablageort if ablageort is not None else _Ablageort(str(termine_ordner()))
        # ID des zuletzt verschobenen/bearbeiteten Eintrags - nach jedem Neuaufbau der
        # Spalten (aktualisieren()) wird die dazugehörige Zeile wieder markiert, damit
        # "Hoch"/"Runter" mehrfach hintereinander geklickt werden kann, ohne den Eintrag
        # jedes Mal erneut in der Liste auswählen zu müssen.
        self._markierter_eintrag_id: int | None = None
        self._richter_uebernahme_erfolgt = False  # siehe aktualisieren() (U8)
        # Großansicht (Marco 21.11.2026): ID des Richters, dessen Spalte allein und über die ganze
        # Breite gezeigt wird (siehe _gross_anzeigen); None zeigt alle Spalten.
        self._fokus_richter_id: int | None = None

        veranstaltung = get_veranstaltung(conn) or {}

        self._listen: list[_BlockListe] = []  # die Listen der gerade gezeigten Spalten
        self._richter: list[tuple[int, str]] = []  # alle Richter, auch die in der Großansicht verdeckten
        self._zug = _Zug()
        self._zug_takt = QTimer(self, interval=40)  # rollt beim Ziehen am Rand, siehe _zug_rollen
        self._zug_takt.timeout.connect(lambda: self._zug_rollen(QCursor.pos()))
        # Je Spalte (Kasten, Knopf „Groß anzeigen“, Mindestbreite, Mindestbreite mit dem kurzen Knopf „Groß“).
        self._spalten: list[tuple[QGroupBox, QPushButton, int, int]] = []
        self._spaltenknoepfe: list[_SpaltenKnoepfe] = []  # je Spalte, alle offen oder alle unter „Mehr“
        self._spaltenknoepfe_offen = False
        self._im_aufbau = False  # solange noch Spalten fehlen, nicht über ihre Knöpfe entscheiden
        self._folge: tuple[str, dict] | None = None  # (Feld, Stand davor), siehe _schritt
        self._start_abgelehnt = ""  # Meldung zur eben verworfenen Startzeit, siehe _start_uebernehmen
        self._doppelt_ids: set[int] = set()  # Blöcke doppelt eingeplanter Prüfungen
        self._gemerkter_stand: dict | None = None  # Stand nach dem Schritt, den „Rückgängig“ zurücknimmt
        self._schritt_laeuft = False
        self._gerade_gemerkt = False  # hat der letzte Schritt etwas geändert? Sonst gehört kein Knopf an seine Meldung
        self._verfallen = ""  # warum sich der letzte Schritt nicht mehr zurücknehmen lässt
        self._schaeden: list[str] = []  # was am gespeicherten Plan nicht lesbar ist, siehe _schaden_zeigen

        zeiten_zeile = self._kopf_aufbauen(veranstaltung)
        hinweis, inhalt_zeile = self._inhalt_aufbauen()
        # Nicht in der Großansicht (UX-Test 12/2026): Dort zählt die Höhe der Liste. Warnungen bleiben immer stehen.
        self._nur_mit_allen_spalten = (zeiten_zeile, hinweis)
        self._fuss_aufbauen()
        zugaengliche_namen_setzen(self, {
            "zeitplan_start": "Zeitplan-Start (Uhrzeit HH:MM)",
            "standard_dauer": "Standard-Prüfungsdauer in Minuten",
            "mindestabstand": "Mindestabstand zwischen zwei Starts desselben Teams in Minuten",
        })

        # Neue PO 8.2 (Marco 15.12.2026): Freitagsprüfung nicht vor 12:00 - nur Hinweis, keine
        # Sperre; sichtbar nur ab der neuen PO, siehe _freitag_hinweis_aktualisieren.
        self.freitag_hinweis = HinweisZeile("fehlt")
        self.freitag_hinweis.text_label.setText(
            "Freitagsprüfung: Beginn laut Prüfungsordnung frühestens "
            f"{FREITAG_FRUEHESTER_BEGINN.strftime('%H:%M')} Uhr."
        )
        self.konflikt_hinweis = HinweisZeile("fehlt")
        # Eine Zeile für alles Ruhige (gleiche Richternamen, unlesbare Zeiten): Zwei nähmen bei „Sehr groß“ zu viel Platz.
        self.ruhig_hinweis = HinweisZeile("ruhig")

        layout = QVBoxLayout(self)
        layout.setSpacing(max(layout.spacing() - 2, 4))  # „Sehr groß“ auf 720 Pixel: Platz für alle Hinweise
        layout.addWidget(self.kopf)
        layout.addWidget(zeiten_zeile)
        layout.addWidget(hinweis)
        layout.addWidget(self.freitag_hinweis)
        layout.addWidget(self.konflikt_hinweis)
        layout.addWidget(self.ruhig_hinweis)
        layout.addLayout(inhalt_zeile, stretch=1)
        layout.addWidget(self.fuss)

        self.aktualisieren()

    def _fuss_aufbauen(self) -> None:
        """Fußleiste mit den Knöpfen für den gewählten Block; dieselben stehen im Rechtsklickmenü. Eine Auswahl
        gilt über alle Spalten, siehe `_auswahl_geaendert`."""
        self.hoch_btn = QPushButton("Hoch")
        self.hoch_btn.setToolTip("Eine Stelle früher")
        self.hoch_btn.clicked.connect(lambda: self._eintrag_verschieben(self._gewaehlte_liste(), -1))
        self.runter_btn = QPushButton("Runter")
        self.runter_btn.setToolTip("Eine Stelle später")
        self.runter_btn.clicked.connect(lambda: self._eintrag_verschieben(self._gewaehlte_liste(), 1))
        # Zu einem anderen Richter (Marco 24.12.2026): bei zweien ein Knopf mit dem Namen, bei mehr ein Menü.
        self.zu_richter_btn = _ZuKnopf()
        self.zu_richter_btn.clicked.connect(self._zum_einzigen_anderen)
        self.zu_anderem_btn = QPushButton("Zu anderem Richter")
        self.zu_anderem_btn.setProperty("mitMenue", "ja")
        self.zu_anderem_btn.setToolTip("Gibt den Block einem anderen Richter, möglichst zur selben Uhrzeit")
        zu_menue = QMenu(self.zu_anderem_btn)
        zu_menue.aboutToShow.connect(lambda: self._richter_menue_fuellen(zu_menue))
        self.zu_anderem_btn.setMenu(zu_menue)
        self.pause_danach_btn = QPushButton("Pause danach…")
        self.pause_danach_btn.clicked.connect(self._pause_danach)
        self.bearbeiten_btn = QPushButton("Bearbeiten…")
        self.bearbeiten_btn.setToolTip("Dauer je Teilnehmer bzw. Dauer, Bezeichnung und feste Uhrzeit der Pause ändern")
        self.bearbeiten_btn.clicked.connect(lambda: self._eintrag_bearbeiten(self._gewaehlte_liste()))
        self.entfernen_btn = QPushButton("Entfernen")
        self.entfernen_btn.setToolTip("Nimmt den Block aus dem Zeitplan; die Meldungen bleiben")
        self.entfernen_btn.clicked.connect(lambda: self._eintrag_entfernen(self._gewaehlte_liste()))
        self._block_knoepfe = (self.hoch_btn, self.runter_btn, self.zu_richter_btn, self.zu_anderem_btn,
                               self.pause_danach_btn, self.bearbeiten_btn, self.entfernen_btn)
        self.fuss = FussLeiste("", AktionsLeiste(*self._block_knoepfe))
        self.fuss.rueckgaengig.connect(self._rueckgaengig_ausfuehren)
        self.status_label = self.fuss.status_label

    def _kopf_aufbauen(self, veranstaltung: dict) -> QWidget:
        """Kopf der Ansicht (`self.kopf`) und die Zeile mit Startzeit, Dauer und Mindestabstand."""
        # Strg+Z gehört in den Feldern zuerst der eigenen Eingabe; ist dort nichts zurückzunehmen, dem Plan.
        self.zeitplan_start = Suchfeld(lambda: not self.zeitplan_start.isUndoAvailable())
        self.zeitplan_start.setText(self._start_text(veranstaltung))
        self.zeitplan_start.setPlaceholderText("HH:MM")
        self.start_speichern_btn = start_speichern_btn = QPushButton("Startzeit speichern")
        start_speichern_btn.clicked.connect(self._start_speichern)
        # Desktop-Prüfung 14.10.2026 (Teil 4 Nr. 3): Enter speichert, und eine gültige Eingabe
        # wird beim Verlassen des Feldes übernommen - sonst setzte der nächste Neuaufbau sie
        # still zurück bzw. das PDF begann zur alten Zeit.
        self.zeitplan_start.returnPressed.connect(self._start_speichern)
        self.zeitplan_start.editingFinished.connect(lambda: self._start_uebernehmen(still=True))
        self._konflikt_hinweise: dict[tuple, str] = {}

        self.standard_dauer = QSpinBox()
        dauer_feld = Suchfeld(lambda: not dauer_feld.isUndoAvailable())
        self.standard_dauer.setLineEdit(dauer_feld)
        self.standard_dauer.setRange(1, GROESSTE_PRUEFUNGSDAUER)
        self._dauer_gespeichert = zeitplan_standard_dauer(veranstaltung)
        self.standard_dauer.setValue(self._dauer_gespeichert)
        self.standard_dauer.setSuffix(" Min.")
        self.standard_dauer.setKeyboardTracking(False)  # wie beim Mindestabstand, je Termin gespeichert
        self.standard_dauer.valueChanged.connect(self._standard_dauer_speichern)
        self.standard_dauer.editingFinished.connect(self._folge_beenden)

        # UX-Test 02.10.2026, U2: Mindestabstand zwischen zwei Starts desselben Teams
        # (DK-Disziplinen, ab der neuen PO auch zwei Einzeldisziplinen eines Hundes, Marco
        # 15.12.2026); gilt für "Automatisch verteilen…" und die Überschneidungs-Markierung,
        # je Termin gespeichert.
        self.mindestabstand = QSpinBox()
        abstand_feld = Suchfeld(lambda: not abstand_feld.isUndoAvailable())
        self.mindestabstand.setLineEdit(abstand_feld)
        self.mindestabstand.setRange(0, GROESSTER_MINDESTABSTAND)
        self.mindestabstand.setSuffix(" Min.")
        self.mindestabstand.setToolTip(
            "So viel Zeit liegt mindestens zwischen zwei Starts desselben Teams, z. B. im Dreikampf für den Weg und eine "
            "Pause. Ab der Prüfungsordnung 2027 gilt das auch für zwei Einzeldisziplinen eines Hundes."
        )
        self._abstand_gespeichert = dk_mindestabstand(veranstaltung)  # siehe _felder_zeigen
        self.mindestabstand.setValue(self._abstand_gespeichert)
        # Erst nach Abschluss der Eingabe speichern, nicht bei jedem Tastendruck
        # (Desktop-Prüfung 14.10.2026, Teil 4 Nr. 7).
        self.mindestabstand.setKeyboardTracking(False)
        self.mindestabstand.valueChanged.connect(self._mindestabstand_speichern)
        self.mindestabstand.editingFinished.connect(self._folge_beenden)

        self.richter_hinzufuegen_btn = richter_hinzufuegen_btn = QPushButton("Richter hinzufügen")
        richter_hinzufuegen_btn.clicked.connect(self._richter_hinzufuegen)

        self.verteilen_btn = verteilen_btn = QPushButton("Automatisch verteilen…")  # Attribut für die Demoprüfung
        verteilen_btn.clicked.connect(self._automatisch_verteilen)

        self.export_btn = QPushButton("Zeitplan (PDF)…")
        self.export_btn.clicked.connect(self._pdf_exportieren)
        # Marco 10.11.2026 (UI-Abgleich): wie bei den übrigen Reitern mit PDF-Export.
        self.ablageort_btn = QPushButton("Ablageort öffnen")
        self.ablageort_btn.setToolTip("Zeigt den Ordner, in dem der Zeitplan gespeichert wird")
        self.ablageort_btn.clicked.connect(lambda: _ablageort_ordner_oeffnen(self, self._ablageort))

        # Eine Ebene „Rückgängig“ wie in den anderen Ansichten (Marco 24.12.2026), siehe _schritt.
        self.rueckgaengig_btn = QPushButton("Rückgängig")
        self._rueckgaengig = RueckgaengigSpeicher(self.rueckgaengig_btn)
        self.rueckgaengig_btn.clicked.connect(self._rueckgaengig_ausfuehren)
        kuerzel = QShortcut(QKeySequence.Undo, self)
        # Im ganzen Fenster, solange die Ansicht zu sehen ist: Nach einem Fenster oder Menü steht die Tastatur manchmal
        # in der Seitenleiste (UX-Test 12/2026).
        kuerzel.setContext(Qt.WindowShortcut)
        kuerzel.activated.connect(self._rueckgaengig_ausfuehren)

        # Der Hauptknopf wechselt mit dem Stand (siehe _stand_zeigen): ohne Plan „Automatisch verteilen…“, sonst
        # das PDF. Die Plätze bleiben gleich, nur die Hervorhebung wandert.
        self.kopf = AnsichtsKopf("Zeitplan", neben=(self.rueckgaengig_btn, verteilen_btn), haupt=self.export_btn,
                                 mehr=MehrKnopf([richter_hinzufuegen_btn, self.ablageort_btn]))
        # Marco 05.11.2026 (nach 1.0.56): Bei Schrift „Sehr groß“ war eine gemeinsame Zeile mit den Knöpfen
        # breiter als ein 1536-px-Bildschirm. Neben der Seitenleiste reicht auch die eigene Zeile nicht immer,
        # deshalb bricht sie bei Bedarf um.
        return UmbruchReihe(
            mit_beschriftung("Zeitplan-Start (HH:MM):", self.zeitplan_start, start_speichern_btn),
            mit_beschriftung("Standard-Prüfungsdauer:", self.standard_dauer),
            mit_beschriftung("Mindestabstand Team:", self.mindestabstand), abstand=18)

    def _inhalt_aufbauen(self) -> tuple[QWidget, QHBoxLayout]:
        """Hinweis, Richter-Spalten (scrollbar) und die feste Seitenleiste „Offene Starts“, die bei wenig Platz als
        Zeile unter die Spalten rückt (siehe _offene_starts_anordnen)."""
        # Kurz mit Hilfe-Symbol, der volle Text im Tooltip (Marco 01.11.2026).
        hinweis = kurzer_hinweis(
            "Je Richter eine Spalte – Blöcke und Pausen frei anordnen. „Automatisch "
            "verteilen…“ ersetzt den Plan aller Richter durch einen Vorschlag.",
            f"{KUERZEL_IM_ZEITPLAN} Jeder Block ist eine Prüfung mit allen ihren Teilnehmern. Blöcke und Pausen kannst du "
            "verschieben. „Automatisch verteilen…“ verteilt alle Prüfungen gleichmäßig auf die Richter und nimmt dafür die "
            "Standard-Prüfungsdauer. Mit „Bearbeiten…“ änderst du die Dauer eines Blocks.",
        )

        self._spalten_layout = QHBoxLayout()
        spalten_container = QWidget()
        spalten_container.setLayout(self._spalten_layout)
        self._spalten_layout.setContentsMargins(0, 0, 0, 4)
        spalten_container.setStyleSheet(_SPALTEN_QSS)
        self._scroll = RollFlaeche()
        self._scroll.installEventFilter(self)
        self._scroll.setWidget(spalten_container)

        # Feste Seitenleiste "Offene Starts" (Nutzerwunsch 21.09.: "ich tue mir etwas
        # schwer, ob ich von den benötigten Starts auch schon alles erwischt habe,
        # nachdem ich scrollen muss" - zeigt je Art/Leistungsklasse/Disziplin mit
        # Teilnehmern, ob dafür bereits ein Prüfungsblock angelegt wurde. Bewusst
        # AUSSERHALB von self._scroll platziert, damit sie beim horizontalen Scrollen durch
        # viele Richter-Spalten sichtbar bleibt statt mit-zu-scrollen.
        self._offene_starts_box = QGroupBox("Offene Starts")
        self._offene_starts_box.setStyleSheet(_TITEL_QSS)
        # UX-Test 03.11.2026, X15: breiter (vorher 230-280 px, lange Zeilen brachen dreifach um).
        # Nachtest 2 (N14): Breite nach der längsten möglichen Zeile, siehe
        # _seitenleiste_breite_anpassen - rechts neben den Richtern ist meist Platz frei.
        self._offene_starts_label = QLabel("")
        self._offene_starts_label.setToolTip(KUERZEL_IM_ZEITPLAN)
        self._offene_starts_label.setWordWrap(True)
        self._offene_starts_label.setTextFormat(Qt.RichText)
        self._offene_starts_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        offene_starts_scroll = QScrollArea()
        offene_starts_scroll.setWidget(self._offene_starts_label)
        offene_starts_scroll.setWidgetResizable(True)
        # Kein Kasten im Kasten: ohne Rahmen, und „Offene Starts“ auf derselben Fläche wie seine Gruppe.
        self._scroll.setFrameShape(QFrame.NoFrame)
        offene_starts_scroll.setFrameShape(QFrame.NoFrame)
        offene_starts_scroll.viewport().setBackgroundRole(QPalette.Base)
        self._offene_starts_label.setBackgroundRole(QPalette.Base)
        # Die Höhe nimmt sich der Inhalt aus dem, was übrig ist: Seine Wunschhöhe schöbe sonst bei großer Schrift
        # die Fußleiste mit den Knöpfen aus dem Fenster.
        for bereich in (self._scroll, self._offene_starts_box):
            bereich.setSizePolicy(bereich.sizePolicy().horizontalPolicy(), QSizePolicy.Ignored)
            bereich.setMinimumHeight(self._INHALT_MIN_HOEHE)
        offene_starts_layout = QVBoxLayout(self._offene_starts_box)
        offene_starts_layout.addWidget(offene_starts_scroll)

        self.offene_zeile = _OffeneZeile()
        self.offene_zeile.hide()
        self.offene_zeile.toggled.connect(self._offene_starts_klappen)

        self._inhalt_layout = QHBoxLayout()
        self._inhalt_layout.addWidget(self._scroll, stretch=1)
        self._inhalt_layout.addWidget(self.offene_zeile, 0, Qt.AlignLeft)
        self._inhalt_layout.addWidget(self._offene_starts_box)
        return hinweis, self._inhalt_layout

    # --- Aufbau --------------------------------------------------------------

    #: Längste eingeplante Zeile der Seitenleiste „Offene Starts“ (Nachtest 2, N14); offene
    #: Zeilen (fett, „– noch offen“) dürfen umbrechen.
    _LAENGSTE_OFFENE_ZEILE = "DK LK 3 – Behältnisstrecke (99 Teilnehmer)"
    #: Zuschlag zur Textbreite: Häkchen-Symbol, Ränder der Gruppe, Bildlaufleiste.
    SEITENLEISTE_ZUSCHLAG = 90
    #: Höchstens dieser Anteil der Bildschirmbreite für Mindest- bzw. Höchstbreite.
    SEITENLEISTE_MIN_ANTEIL = 0.2
    SEITENLEISTE_MAX_ANTEIL = 0.25
    #: Längste Wörter der Seitenleiste: Schmaler darf sie nie werden, alles andere bricht um.
    _LAENGSTE_WOERTER = ("Überschneidungen", "Behältnisstrecke")
    #: Mindesthöhe von Spalten und „Offene Starts“, in jeder Anordnung zusammen dieselbe: Sonst erschiene mit der Zeile
    #: die Bildlaufleiste der Ansicht, nähme Breite weg und schaltete die Anordnung gleich wieder um.
    _INHALT_MIN_HOEHE = 220
    #: So hoch muss der Bereich der Spalten in Textzeilen sein, damit ihre Knopfzeile den Blöcken nicht zu viel nimmt.
    _KNOPFZEILE_AB_ZEILEN = 20

    def _seitenleiste_breite_anpassen(self) -> None:
        """Seitenleiste so breit, dass eingeplante Zeilen wie „DK LK 3 – Behältnisstrecke
        (99 Teilnehmer)“ in eine Zeile passen - in der aktuellen Schrift (aufgerufen von
        aktualisieren() und nach einem Wechsel von Schrift oder Stylesheet, siehe changeEvent).
        Häkchen-Symbol, Ränder der Gruppe und Bildlaufleiste kommen dazu. Auf kleinen
        Bildschirmen bleibt sie bei höchstens einem Fünftel (Minimum) bzw. einem Viertel (Maximum)
        der Breite, mindestens aber bei den bisherigen 280-360 px - sonst bräuchten drei
        Richter-Spalten bei Schrift „Sehr groß“ auf 1366 px einen Bildlauf (Verifikation B19).

        Funktionstest 24.12.2026: Zwei Richter-Spalten sollen ganz zu sehen sein. Reicht der Platz nicht, wird die
        Seitenleiste schmaler (Zeilen brechen um), notfalls heißt der Knopf „Groß anzeigen“ nur noch „Groß“. Ab drei
        Richtern kann sie eine Zeile unter den Spalten werden, siehe _anordnung."""
        self.zeitplan_start.ensurePolished()  # Startzeit „00:00“ samt Rändern des Feldes
        self.zeitplan_start.setFixedWidth(
            max(70, self.zeitplan_start.fontMetrics().horizontalAdvance("00:00") + 32))
        self._offene_starts_label.ensurePolished()
        text = self._offene_starts_label.fontMetrics().horizontalAdvance(self._LAENGSTE_OFFENE_ZEILE)
        breite = text + self.SEITENLEISTE_ZUSCHLAG
        bildschirm = self.screen() or QApplication.primaryScreen()
        frei = bildschirm.availableGeometry().width() if bildschirm is not None else 10 * breite
        mindestens = max(280, min(breite, int(frei * self.SEITENLEISTE_MIN_ANTEIL)))
        hoechstens = max(360, min(breite + 60, int(frei * self.SEITENLEISTE_MAX_ANTEIL)))
        als_zeile, kurzer_knopf, rest = self._anordnung(mindestens)
        for box, knopf, lang, kurz in self._spalten:
            if lang != kurz:
                knopf.setText("Groß" if kurzer_knopf else "Groß anzeigen")
                box.setMinimumWidth(kurz if kurzer_knopf else lang)
        self._offene_starts_box.setMinimumWidth(0 if als_zeile else min(mindestens, rest))
        self._offene_starts_box.setMaximumWidth(_OHNE_GRENZE if als_zeile else min(hoechstens, rest))
        self._offene_starts_anordnen(als_zeile)

    def _anordnung(self, mindestens: int) -> tuple[bool, bool, int]:
        """(„Offene Starts“ als Zeile unter den Spalten?, Knopf „Groß“ statt „Groß anzeigen“?, Breite, die der
        Seitenleiste höchstens bleibt). `mindestens` ist ihre übliche Mindestbreite.

        Marco 24.12.2026: Passen drei Spalten nicht daneben, rückt sie als Zeile darunter, aber nur, wenn dann mehr
        ganze Spalten zu sehen sind. Gerechnet wird nur mit Maßen, die nicht von der Anordnung abhängen - sonst
        schaltete sie an der Grenze hin und her."""
        raender = self.layout().contentsMargins()
        voll = self.width() - raender.left() - raender.right()
        daneben = voll - self._inhalt_layout.spacing()
        abstand = self._spalten_layout.spacing()

        def breite(anzahl: int, kurz: bool) -> int:
            spalten = self._spalten[:anzahl]
            return sum(s[3 if kurz else 2] for s in spalten) + abstand * (len(spalten) - 1)

        def ganze(platz: int, kurz: bool) -> int:
            return sum(breite(n, kurz) <= platz for n in range(1, len(self._spalten) + 1))

        drei = len(self._spalten) >= 3
        if drei and daneben - breite(3, False) >= mindestens:
            return False, False, daneben - breite(3, False)
        # Zwei Spalten: die Seitenleiste behält wenigstens die Breite ihrer längsten Wörter.
        fett = QFont(self._offene_starts_label.font())
        fett.setBold(True)
        lesbar = max(map(QFontMetrics(fett).horizontalAdvance, self._LAENGSTE_WOERTER)) + self.SEITENLEISTE_ZUSCHLAG
        kurzer_knopf = daneben - breite(2, False) < lesbar <= daneben - breite(2, True)
        rest = max(lesbar, daneben - breite(2, kurzer_knopf))
        if drei and ganze(voll, True) > ganze(daneben - min(mindestens, rest), kurzer_knopf):
            return True, True, voll
        return False, kurzer_knopf, rest

    def _offene_starts_anordnen(self, als_zeile: bool) -> None:
        """Seitenleiste neben den Spalten oder Zeile darunter, aufgeklappt mit der ganzen Liste."""
        layout, box = self._inhalt_layout, self._offene_starts_box
        offen = als_zeile and self.offene_zeile.isChecked()
        layout.setDirection(QHBoxLayout.TopToBottom if als_zeile else QHBoxLayout.LeftToRight)
        # Nur bei einer Änderung: Auch ein unnötiges Einblenden lässt Qt schon anordnen.
        for widget, versteckt in ((self.offene_zeile, not als_zeile), (box, als_zeile and not offen)):
            if widget.isHidden() != versteckt:
                widget.setHidden(versteckt)
        # Aufgeklappt nimmt die Liste höchstens zwei Fünftel der Höhe und nie mehr, als sie braucht.
        layout.setStretchFactor(self._scroll, 3)
        layout.setStretchFactor(box, 2 if offen else 0)
        spalten = self._INHALT_MIN_HOEHE
        if als_zeile:
            spalten -= self.offene_zeile.sizeHint().height() + layout.spacing()
        liste = self._INHALT_MIN_HOEHE
        hoechstens = _OHNE_GRENZE
        if offen:
            liste = (spalten - layout.spacing()) // 2
            spalten -= liste + layout.spacing()
            aussen, innen = box.contentsMargins(), box.layout().contentsMargins()
            breite = self.width() - sum((aussen.left(), aussen.right(), innen.left(), innen.right()))
            hoechstens = max(liste, self._offene_starts_label.heightForWidth(breite) + 4 + sum(
                (aussen.top(), aussen.bottom(), innen.top(), innen.bottom())))
        self._scroll.setMinimumHeight(spalten)
        box.setMinimumHeight(liste)
        box.setMaximumHeight(hoechstens)

    def _offene_starts_klappen(self) -> None:
        self._seitenleiste_breite_anpassen()
        self._sofort_anordnen()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._seitenleiste_breite_anpassen()
        self._sofort_anordnen()

    def _sofort_anordnen(self) -> None:
        """Verteilt den Platz gleich neu: Qt hat eine neue Größe schon mit den alten Breiten verteilt und holte das
        sonst erst im nächsten Durchlauf der Ereignisschleife nach; bis dahin wären Spalten angeschnitten."""
        self._spalten_layout.activate()
        self.layout().activate()
        # Die Rollfläche passt ihren Inhalt sonst nur an, wenn sie selbst eine andere Größe bekommt - nicht, wenn die
        # Spalten durch den kurzen Knopf „Groß“ schmaler werden dürfen.
        QApplication.sendEvent(self._scroll, QEvent(QEvent.LayoutRequest))
        self._spaltenknoepfe_anordnen()

    def _spaltenknoepfe_anordnen(self) -> None:
        """„Prüfungsblock hinzufügen…“ und „Pause…“ offen in einer eigenen Zeile je Spalte, wenn genug Platz ist, sonst
        unter „Mehr“ (UX-Test 24.12.2026). Stehen die offenen Starts schon unter den Spalten, ist es dafür zu eng.
        Breite der Spalten und Höhe des Bereichs hängen nicht davon ab - es kann also nichts hin und her schalten."""
        if self._im_aufbau or not self._spaltenknoepfe:
            return

        def innen(box: QGroupBox) -> int:  # aus der Box selbst: ihr Layout hat eine neue Größe noch nicht übernommen
            rand = box.layout().contentsMargins()
            return box.contentsRect().width() - rand.left() - rand.right()

        noetig = self._KNOPFZEILE_AB_ZEILEN * self.fontMetrics().height()
        if self._fokus_richter_id is not None:
            # Die Höhe der ausgeblendeten Zeilen gehört in der Großansicht der Liste, nicht einer neuen Knopfzeile.
            noetig += sum(z.sizeHint().height() + self.layout().spacing() for z in self._nur_mit_allen_spalten)
        offen = (self.offene_zeile.isHidden() and self._scroll.height() >= noetig
                 and all(k.breite() <= innen(box)
                         for k, (box, *_rest) in zip(self._spaltenknoepfe, self._spalten)))
        self._spaltenknoepfe_offen = offen
        for reihe in self._spaltenknoepfe:
            reihe.zeigen(offen)

    def eventFilter(self, widget, event) -> bool:  # type: ignore[override]  # noqa: N802
        """Bereich oder Spalte bekommt eine neue Größe, auch ohne dass sich die Ansicht ändert (z. B. weil oben eine
        Zeile umbricht)."""
        if event.type() == QEvent.Resize:
            self._spaltenknoepfe_anordnen()
        return super().eventFilter(widget, event)

    def changeEvent(self, event) -> None:  # type: ignore[override]
        # Nach dem Wechsel der Schriftgröße (neues Stylesheet) erst messen, wenn die Schrift
        # angekommen ist - aktualisieren() lief da noch mit der alten (Verifikation B19).
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            QTimer.singleShot(0, self, self._schrift_gewechselt)
        super().changeEvent(event)

    def _schrift_gewechselt(self) -> None:
        self._spalten = [self._spalte_messen(box, knopf) for box, knopf, _lang, _kurz in self._spalten]
        self._seitenleiste_breite_anpassen()
        self._sofort_anordnen()

    def showEvent(self, event) -> None:  # type: ignore[override]
        """UX-Test 02.10.2026, U8: beim ERSTEN Anzeigen der Ansicht (nicht schon beim
        Öffnen des Termins - das soll die Datei nicht verändern) die Richter aus den
        Veranstaltungsdaten als Spalten anlegen, solange der Zeitplan noch leer ist. Nur
        einmal je geöffnetem Termin, damit bewusst gelöschte Richter nicht wieder auftauchen."""
        super().showEvent(event)
        if not self._richter_uebernahme_erfolgt and not self._schaeden:
            self._richter_uebernahme_erfolgt = True
            try:
                angelegt = zeitplan_richter_aus_veranstaltung_anlegen(self.conn)
            except sqlite3.Error as exc:
                _db_fehler_anzeigen(
                    self, exc, "Die Richter aus den Veranstaltungsdaten konnten nicht in den "
                    "Zeitplan übernommen werden.",
                )
                return
            if angelegt:
                self.aktualisieren()

    @staticmethod
    def _start_text(veranstaltung: dict) -> str:
        """Startzeit für das Feld; bei einer unlesbaren die, mit der gerechnet wird (siehe _start_uebernehmen)."""
        if zeitplan_start_hinweis(veranstaltung):
            return _zeitplan_startzeit(veranstaltung).strftime("%H:%M")
        return veranstaltung.get("zeitplan_start") or "09:00"

    def _schaden_zeigen(self) -> None:
        """Lässt sich der gespeicherte Plan nicht lesen (Marco 24.12.2026), steht statt der Spalten da, was nicht
        lesbar ist und was hilft. Die Ansicht selbst entsteht trotzdem, geändert wird nichts."""
        verteilbar = False  # nur, wenn ein neuer Plan den Schaden ganz ersetzt
        try:
            richter = zeitplan_stand(self.conn)["richter"]
            verteilbar = bool(richter) and all(
                isinstance(r["name"], str) and isinstance(r["reihenfolge"], int) for r in richter)
        except sqlite3.OperationalError:
            pass  # unlesbare Zeichen, siehe zeitplan_schaeden
        flaeche = QWidget()
        spalte = QVBoxLayout(flaeche)
        spalte.addWidget(UmbruchLabel("Der Zeitplan dieses Termins ist beschädigt und lässt sich nicht anzeigen.",
                                      name="kartenTitel"))
        zeilen = self._schaeden[:5]
        if len(self._schaeden) > 5:
            zeilen.append(f"Und {len(self._schaeden) - 5} weitere Stellen.")
        spalte.addWidget(UmbruchLabel("\n".join(zeilen)))
        spalte.addWidget(UmbruchLabel(
            "Geändert wurde nichts, und alle anderen Ansichten funktionieren weiter.\n"
            + ("„Automatisch verteilen…“ erstellt einen neuen Plan und ersetzt diesen. Soll der alte Plan zurück, lässt"
               if verteilbar else "Für einen lesbaren Zeitplan lässt")
            + " sich unter „Datensicherung“ eine frühere Sicherung wiederherstellen; damit gilt für den ganzen Termin "
              "deren Stand.", name="leise"))
        flaeche.setMinimumWidth(300)
        self._spalten_layout.addWidget(flaeche, 1, Qt.AlignTop)
        self._offene_starts_label.setText("Der Zeitplan ist nicht lesbar.")
        self._seitenleiste_breite_anpassen()  # ohne Spalten wieder daneben
        self.kopf.unterzeile_setzen("Nicht lesbar")
        self.konflikt_hinweis.setzen("")
        self.fuss.anleitung_setzen("")
        self.fuss.auswahl_setzen("")
        self.verteilen_btn.setEnabled(verteilbar)
        for feld in (self.zeitplan_start, self.start_speichern_btn, self.mindestabstand, self.standard_dauer):
            feld.setEnabled(verteilbar)  # sonst hilft nur die Sicherung, siehe Text
        als_hauptknopf(self.verteilen_btn, False)

    def aktualisieren(self) -> None:
        """Baut die Richter-Spalten komplett neu aus dem aktuellen Datenbankstand auf -
        kein Zwischenspeicher, damit z.B. ein nachträglich geänderter Teilnehmerstand
        sofort in den neu berechneten Start-/Endzeiten sichtbar wird."""
        self._seitenleiste_breite_anpassen()
        veranstaltung = get_veranstaltung(self.conn) or {}
        if not self.zeitplan_start.hasFocus():
            self.zeitplan_start.setText(self._start_text(veranstaltung))
        self._freitag_hinweis_aktualisieren(veranstaltung)
        self._schaeden, ersetzt = zeitplan_schaeden(self.conn)
        if len(ersetzt) > 3:
            ersetzt[3:] = [f"Dazu {len(ersetzt) - 3} weitere Stellen."]
        self.ruhig_hinweis.setzen(" ".join(ersetzt))
        for knopf in (self.verteilen_btn, self.richter_hinzufuegen_btn, self.export_btn):
            knopf.setEnabled(not self._schaeden)
        if not self._schaeden:
            for feld in (self.zeitplan_start, self.start_speichern_btn, self.mindestabstand, self.standard_dauer):
                feld.setEnabled(True)
        self._verfall_pruefen()
        meldung = self.fuss.meldung()
        mit_rueckgaengig = not self.fuss.rueckgaengig_knopf.isHidden()

        # Stand die Tastatur in einer Spalte, bleibt sie dort: Qt gäbe den Fokus eines gelöschten Elements sonst
        # an das nächste Feld weiter.
        fokus_spalte = self._spalte_mit_fokus()
        if fokus_spalte is not None:
            fokus_ohne_rollen(self._scroll)
        self._listen = []
        self._spalten = []
        self._spaltenknoepfe = []
        self._im_aufbau = True
        while self._spalten_layout.count():
            item = self._spalten_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if self._schaeden:
            self._fokus_richter_id = None
            self._zeilen_oben_zeigen()
            self._schaden_zeigen()
            return
        richter_liste = list_zeitplan_richter(self.conn)
        namen_je_richter = {r["id"]: r["name"] for r in richter_liste}
        self._richter_merken(richter_liste)
        gleiche = gleiche_richter_satz(namen_je_richter.values())
        gleiche = gleiche and f"{gleiche} Im PDF sind sie nicht zu unterscheiden."
        self.ruhig_hinweis.setzen(" ".join(text for text in (gleiche, *ersetzt) if text))
        konflikte = zeitplan_ueberschneidungen(self.conn) if richter_liste else []
        # (Block, Team) -> Erklärung für die rote Markierung der betroffenen Zeilen.
        self._konflikt_hinweise: dict[tuple, str] = {}
        self._konflikt_kurz: dict[tuple, str] = {}  # dasselbe knapp, steht direkt unter dem Namen
        abstand = dk_mindestabstand(veranstaltung)
        for k in konflikte:
            for eigene, andere in ((k["erste"], k["zweite"]), (k["zweite"], k["erste"])):
                art = "gleichzeitig" if k["gleichzeitig"] else f"weniger als {abstand} Min. Abstand"
                richter_text = f"{namen_je_richter.get(andere['richter_id'], '?')} ({andere['disziplin']})"
                # Ab der neuen PO können die beiden Zeilen verschiedene Teilnehmer-Einträge desselben
                # Hundes sein (zwei Einzeldisziplinen): jede Zeile unter ihrem eigenen Eintrag ablegen.
                if k.get("hundefuehrer"):
                    # Funktionstest 12/2026, F3: derselbe Hundeführer mit einem anderen Hund.
                    hund = (andere["teilnehmer"].get("rufname_hund") or "").strip() or "einem anderen Hund"
                    text = (f"Überschneidung (Hundeführer gleichzeitig): steht um "
                            f"{andere['start'].strftime('%H:%M')} mit {hund} bei {richter_text}.")
                    kurz = f"Hundeführer gleichzeitig um {andere['start'].strftime('%H:%M')} mit {hund} bei {richter_text}"
                else:
                    text = (f"Überschneidung ({art}): steht um {andere['start'].strftime('%H:%M')} auch bei "
                            f"{richter_text}.")
                    kurz = (f"{'gleichzeitig' if k['gleichzeitig'] else 'zu wenig Abstand:'} um "
                            f"{andere['start'].strftime('%H:%M')} bei {richter_text}")
                schluessel = (eigene["eintrag_id"], eigene["teilnehmer"]["id"])
                # Ein Start kann sich mit mehreren überschneiden (Dreikampf bei drei Richtern): alle nennen.
                for ziel, satz, trenner in ((self._konflikt_hinweise, text, " "), (self._konflikt_kurz, kurz, ", ")):
                    ziel[schluessel] = f"{ziel[schluessel]}{trenner}{satz}" if schluessel in ziel else satz
        self._doppelt_ids = {b["id"] for g in zeitplan_gruppen_status(self.conn) if len(g["bloecke"]) > 1
                             for b in g["bloecke"]}
        zeilen_je_richter_id: dict[int, list] = {}
        anzahl_richter = len(richter_liste)
        if not richter_liste:
            self._fokus_richter_id = None
            self._spalten_layout.addWidget(self._leer_anzeige(), 0, Qt.AlignTop)
        else:
            zeilen_je_richter_id = {plan["richter_id"]: plan["zeilen"] for plan in berechne_zeitplan(self.conn)}
            # Großansicht (Marco 21.11.2026): nur die gewählte Spalte, über die ganze Breite. Gibt es
            # den Richter nicht mehr (gelöscht), zurück zu allen Spalten.
            if self._fokus_richter_id not in {r["id"] for r in richter_liste}:
                self._fokus_richter_id = None
            if self._fokus_richter_id is not None:
                richter_liste = [r for r in richter_liste if r["id"] == self._fokus_richter_id]
            # Persona Heinz (21.11.2026): Mit der breiteren Schrift der Oberfläche brachen die
            # Blockköpfe in 300 px breiten Spalten öfter um, obwohl daneben Platz frei war. Die
            # Spalten wachsen deshalb in den freien Platz (Streckfaktor 1, höchstens
            # _RICHTER_SPALTE_MAX); bei vielen Richtern bleibt es bei der Mindestbreite mit
            # seitlichem Rollen wie bisher.
            for richter in richter_liste:
                spalte = self._richter_spalte(richter, zeilen_je_richter_id.get(richter["id"], []))
                self._spalten_layout.addWidget(spalte, 1)
                spalte.show()  # gleich, nicht erst mit dem nächsten Durchlauf der Ereignisschleife
        self._spalten_layout.addStretch()
        status_liste = self._offene_starts_aktualisieren(konflikte, namen_je_richter)
        # Die Rollfläche merkt sich die Wunschbreite der Liste bei der ersten Frage: erst mit Text, auch wenn die Liste
        # noch hinter der Zeile versteckt ist. Sonst wäre die Seitenleiste später schmaler als üblich.
        self._offene_starts_box.findChild(QScrollArea).sizeHint()
        self._zeilen_oben_zeigen()
        self._seitenleiste_breite_anpassen()
        self._im_aufbau = False
        if self.isVisible():  # sonst folgt das mit der Größe beim Anzeigen
            self._sofort_anordnen()
        self._stand_zeigen(anzahl_richter, zeilen_je_richter_id, status_liste, konflikte)
        self._auswahl_anzeigen()
        # Der Neuaufbau nennt den gewählten Block mit seinen neuen Zeiten; eine Meldung von eben bleibt stehen.
        if meldung and not self.fuss.meldung():
            self.fuss.melden(meldung, rueckgaengig=mit_rueckgaengig)
        if fokus_spalte is not None:
            liste = next((lw for lw in self._listen if lw.richter_id == fokus_spalte), None)
            if liste is not None:
                # erst angezeigt nimmt sie den Fokus an
                # Ohne zu rollen: Auch nach dem Ziehen mit der Maus oder einem Auffrischen im Hintergrund bleibt
                # stehen, was gerade zu sehen ist. Was gezeigt werden soll, macht `_spalte_zeigen`.
                QTimer.singleShot(0, liste, partial(fokus_ohne_rollen, liste))

    def _zeilen_oben_zeigen(self) -> None:
        """Einstellungen und Erklärung über den Spalten, außer in der Großansicht."""
        for zeile in self._nur_mit_allen_spalten:
            zeile.setHidden(self._fokus_richter_id is not None)

    def _zum_startfeld(self) -> None:
        if self._fokus_richter_id is not None:
            self._alle_richter_zeigen()  # in der Großansicht steht das Feld nicht da
            self.aktualisieren()
        self.zeitplan_start.setFocus()

    def _spalte_zeigen(self, richter_id: int) -> None:
        """Rollt nach einem Neuaufbau zur Spalte und darin zum gewählten Block."""
        QTimer.singleShot(0, self, partial(self._spalte_ins_bild, richter_id))  # erst angeordnet stimmen die Maße

    def _spalte_ins_bild(self, richter_id: int) -> None:
        liste = next((lw for lw in self._listen if lw.richter_id == richter_id), None)
        if liste is None:
            return
        gewaehlt = liste.gewaehlter_eintrag()
        if gewaehlt is not None:
            zeilen = [z for z in range(liste.count()) if liste.item(z).data(Qt.UserRole) == gewaehlt]
            liste.scrollToItem(liste.item(zeilen[-1]))  # möglichst der ganze Block, auf jeden Fall sein Kopf
            liste.scrollToItem(liste.item(zeilen[0]))
        self._scroll.ensureWidgetVisible(liste.parentWidget(), 0, 0)
        self._scroll.element_zeigen(liste)

    def _spalte_mit_fokus(self) -> int | None:
        """Richter, in dessen Spalte die Tastatur gerade steht."""
        mit_fokus = QApplication.focusWidget()
        if mit_fokus is None:
            return None
        for liste in self._listen:
            spalte = liste.parentWidget()
            if spalte is not None and spalte.isAncestorOf(mit_fokus):
                return liste.richter_id
        return None

    def _leer_anzeige(self) -> QWidget:
        """Noch kein Richter: ein Satz und der Knopf, der sonst unter „Mehr“ steht."""
        flaeche = QWidget()
        text = UmbruchLabel("Noch keine Richter angelegt. Je Richter entsteht hier eine Spalte.", name="leise")
        knopf = QPushButton("Ersten Richter anlegen…")
        knopf.clicked.connect(self._richter_hinzufuegen)
        spalte = QVBoxLayout(flaeche)
        spalte.addWidget(text)
        spalte.addWidget(knopf, 0, Qt.AlignLeft)
        flaeche.setMinimumWidth(300)
        return flaeche

    def _stand_zeigen(self, anzahl_richter: int, zeilen_je_richter: dict, status_liste: list, konflikte: list) -> None:
        """Unterzeile, Hauptknopf, Hinweis auf Überschneidungen und Anleitung nach dem gerade geladenen Stand."""
        zeilen = [z for liste in zeilen_je_richter.values() for z in liste]
        geplant = [z for z in zeilen if z["typ"] == "pruefung" and z["teilnehmer"] is not None]
        doppelt = _doppelte(status_liste)
        if geplant:
            teile = [f"{min(z['start'] for z in geplant).strftime('%H:%M')} bis "
                     f"{max(z['ende'] for z in zeilen).strftime('%H:%M')} Uhr", f"{anzahl_richter} Richter"]
            if doppelt:
                teile.append(_doppelt_kurz(status_liste))
            elif not konflikte and all(e["eingeplant"] for e in status_liste):
                teile.append("alles eingeplant, keine Überschneidungen")
            self.kopf.unterzeile_setzen(" · ".join(teile))
        else:
            self.kopf.unterzeile_setzen("Orientierung für die Teilnehmer, entsteht vor dem Prüfungstag")
        als_hauptknopf(self.verteilen_btn, not zeilen)
        als_hauptknopf(self.export_btn, bool(zeilen))
        saetze = []
        if doppelt:
            weitere = f" und {len(doppelt) - 2} weitere" if len(doppelt) > 2 else ""  # alle in „Offene Starts“
            saetze.append(f"Doppelt eingeplant: {', '.join(doppelt[:2])}{weitere}."
                          + ("" if konflikte else " Jedes Team hätte dort mehr als eine Startzeit."))
        if konflikte:
            wer = "Hundeführer" if _mit_hundefuehrer(konflikte) else ""
            saetze.append(
                f"Überschneidung: Ein Team{' oder ein ' + wer if wer else ''} ist zweimal zur gleichen Zeit dran oder "
                "hat zu wenig Abstand. Die Stellen sind rot.")
        self.konflikt_hinweis.setzen(" ".join(saetze))
        if not anzahl_richter:
            self.fuss.anleitung_setzen("Zuerst die Richter anlegen, danach oben „Automatisch verteilen…“.")
        elif not zeilen:
            self.fuss.anleitung_setzen("Am schnellsten: oben „Automatisch verteilen…“.")
        else:
            self.fuss.anleitung_setzen("Block anklicken oder mit der Maus ziehen"
                                       + (", auch zu einem anderen Richter." if anzahl_richter > 1 else "."))

    def _freitag_hinweis_aktualisieren(self, veranstaltung: dict) -> None:
        """Neue PO 8.2: Hinweis zeigen, wenn die Prüfung an einem Freitag (ab der neuen PO) vor
        12:00 Uhr beginnt - gemessen an der gespeicherten Zeitplan-Startzeit."""
        zu_frueh = freitag_beginn_zu_frueh(
            lies_pruefungsdatum(veranstaltung.get("datum")), _zeitplan_startzeit(veranstaltung).time()
        )
        self.freitag_hinweis.setHidden(not zu_frueh)

    def _freitag_verstoss_satz(self) -> str:
        """UX-Test 2026-12, A3: Satz für die Meldung nach „Automatisch verteilen…“, wenn der Plan
        an einem Freitag (neue PO) vor 12:00 Uhr beginnt, sonst leer."""
        veranstaltung = get_veranstaltung(self.conn) or {}
        beginn = _zeitplan_startzeit(veranstaltung).time()
        if not freitag_beginn_zu_frueh(lies_pruefungsdatum(veranstaltung.get("datum")), beginn):
            return ""
        return (f"Freitagsprüfung: Der Plan beginnt um {beginn.strftime('%H:%M')} Uhr, laut "
                f"Prüfungsordnung (PO 8.2) frühestens um {FREITAG_FRUEHESTER_BEGINN.strftime('%H:%M')} Uhr. "
                "Bitte die Startzeit oben ändern und neu verteilen.")

    def _folge_beenden(self) -> None:
        self._folge = None

    def _felder_zeigen(self) -> None:
        """Setzt Mindestabstand und Standard-Prüfungsdauer auf die gespeicherten Werte, ohne sie zu speichern. Lässt sich die Datei gerade nicht
        lesen (gesperrt), gilt der zuletzt gelesene."""
        with suppress(sqlite3.Error):
            veranstaltung = get_veranstaltung(self.conn)
            self._abstand_gespeichert = dk_mindestabstand(veranstaltung)
            self._dauer_gespeichert = zeitplan_standard_dauer(veranstaltung)
        for feld, wert in ((self.mindestabstand, self._abstand_gespeichert),
                           (self.standard_dauer, self._dauer_gespeichert)):
            with QSignalBlocker(feld):
                feld.setValue(wert)

    def _standard_dauer_speichern(self, wert: int) -> None:
        """Gilt für neue Blöcke; der jetzige Plan ändert sich nicht."""
        try:
            with self._schritt("Ändern der Standard-Prüfungsdauer", folge="standard_dauer"):
                speichere_standard_dauer(self.conn, str(wert))
        except sqlite3.Error as exc:
            self._felder_zeigen()
            _db_fehler_anzeigen(self, exc)
            return
        self._dauer_gespeichert = wert
        self._eingabe_abschliessen(self.standard_dauer)
        self.fuss.meldung_weg()

    @staticmethod
    def _eingabe_abschliessen(feld: QSpinBox) -> None:
        """Die Eingabe ist gespeichert: Strg+Z im Feld nimmt jetzt den Schritt zurück, nicht den Text."""
        with QSignalBlocker(feld.lineEdit()):
            feld.lineEdit().setText(feld.lineEdit().text())

    def _mindestabstand_speichern(self, wert: int) -> None:
        try:
            with self._schritt("Ändern des Mindestabstands", folge="mindestabstand"):
                _aktualisiere_veranstaltung_feld(self.conn, dk_mindestabstand=str(wert))
        except sqlite3.Error as exc:
            # Feld auf den gespeicherten Wert zurücksetzen, damit Anzeige und Datei
            # übereinstimmen (Desktop-Prüfung 14.10.2026, Teil 4 Nr. 4).
            self._felder_zeigen()
            _db_fehler_anzeigen(self, exc)
            return
        self._abstand_gespeichert = wert
        self._eingabe_abschliessen(self.mindestabstand)
        self.fuss.meldung_weg()
        # Wie bei der Startzeit: Das Feld verliert den Fokus oft durch einen Klick in eine Spalte.
        self._nach_mausklick_aktualisieren()

    def _offene_starts_aktualisieren(self, konflikte: list | None = None, namen_je_richter: dict | None = None) -> list:
        """Baut den Text von "Offene Starts" (Seitenleiste und Zeile) aus zeitplan_gruppen_status()
        neu auf: eine Zeile je Art/Leistungsklasse/Disziplin mit mindestens einem
        Teilnehmer, grün mit Haken wenn bereits ein Prüfungsblock dafür angelegt wurde,
        sonst fett im Ton „hier fehlt noch etwas“ mit "noch offen" - Rot bleibt den
        Überschneidungen vorbehalten. Liefert die gelesenen Gruppen."""
        status_liste = zeitplan_gruppen_status(self.conn)
        if not status_liste:
            self._offene_starts_label.setText("Noch keine Teilnehmer erfasst.")
            self.offene_zeile.setzen("Noch keine Teilnehmer erfasst")
            return status_liste
        zeilen = []
        stand = [_offen_text(status_liste)]  # dasselbe in einer Zeile
        zeichen = ("check", "ok") if all(e["eingeplant"] for e in status_liste) else ("x", "BAND_TEXT")
        ok = _farbe("ok").name()
        fehler = _farbe("fehler").name()
        fehlt = _farbe("BAND_TEXT").name()
        # Symbole als Bild statt „✓“/„✗“ (Marco 01.11.2026); fehlt das Bild, ein Textzeichen.
        haken = symbol_html("check", ok) or "✓ "
        kreuz = symbol_html("x", fehlt) or "✗ "
        doppelt = _doppelte(status_liste)
        if doppelt:
            stand.append(_doppelt_kurz(status_liste))
            zeichen = ("alert-triangle", "fehler")
            zeilen.append(f'<span style="color:{fehler}; font-weight:bold;">{symbol_html("alert-triangle", fehler)}'
                          f'Doppelt eingeplant: {html.escape(", ".join(doppelt))}</span>')
            zeilen.append("")
        # UX-Test 02.10.2026, U2: Überschneidungen oben und auffällig - vorher war die
        # Seitenleiste auch bei doppelt eingeplanten Teams komplett grün.
        if konflikte:
            namen_je_richter = namen_je_richter or {}
            # Je Team zusammengefasst (statt je Paar): alle betroffenen Starts mit Richter.
            je_team: dict[int, tuple[dict, set]] = {}
            for k in konflikte:
                team, starts = je_team.setdefault(k["teilnehmer"]["id"], (k["teilnehmer"], set()))
                for zeile in (k["erste"], k["zweite"]):
                    name = namen_je_richter.get(zeile["richter_id"], "?")
                    if k.get("hundefuehrer") and zeile["teilnehmer"]["id"] != team["id"]:
                        # Funktionstest 12/2026, F3: der andere Hund desselben Hundeführers.
                        andere_nr = zeile["teilnehmer"]["startnummer"]
                        name += f" (Nr. {andere_nr if andere_nr is not None else '–'}, gleicher Hundeführer)"
                    starts.add((zeile["start"], name))
            titel = (f"Überschneidungen ({len(je_team)} Team(s)"
                     f"{_BZW_HUNDEFUEHRER if _mit_hundefuehrer(konflikte) else ''})")
            stand.append(titel)
            zeichen = ("alert-triangle", "fehler")
            zeilen.append(
                f'<span style="color:{fehler}; font-weight:bold;">{symbol_html("alert-triangle", fehler)}{titel}</span>'
            )
            for team, starts in je_team.values():
                nr = team["startnummer"] if team["startnummer"] is not None else "–"
                liste = ", ".join(f"{start.strftime('%H:%M')} {name}" for start, name in sorted(starts))
                # Sicherheitsprüfung 03.10.2026, S-1: Namen/Bezeichnungen maskieren (Rich Text).
                zeilen.append(
                    f'<span style="color:{fehler};">Nr. {nr} {html.escape(str(team["nachname"]))}: '
                    f'{html.escape(liste)}</span>'
                )
            zeilen.append("")
        for eintrag in status_liste:
            bezeichnung = zeitplan_bezeichnung(eintrag["art"], eintrag["stufe"], eintrag["disziplin"])
            if eintrag["eingeplant"]:
                zeilen.append(
                    f'<span style="color:{ok};">{haken}{html.escape(bezeichnung)} ({eintrag["anzahl"]} Teilnehmer)</span>'
                )
            else:
                zeilen.append(
                    f'<span style="color:{fehlt}; font-weight:bold;">'
                    f'{kreuz}{html.escape(bezeichnung)} ({eintrag["anzahl"]} Teilnehmer) – noch offen</span>'
                )
        self._offene_starts_label.setText("<br>".join(zeilen))
        self.offene_zeile.setzen(" · ".join(stand), *zeichen)
        return status_liste

    def _richter_spalte(self, richter: dict, zeilen: list) -> QGroupBox:
        richter_id = richter["id"]
        # Gleich mit Elternteil: dessen Stylesheet (_SPALTEN_QSS) zählt für die Mindestbreite unten mit.
        box = QGroupBox(text_ohne_kuerzel(richter["name"]), self._scroll.widget())
        box.setObjectName("richterSpalte")  # schmalere Knöpfe, siehe _QSS_TEMPLATE

        liste = self._block_liste(richter, zeilen)
        # Für Bildschirmleser; Umsortieren geht auch ohne Maus über „Hoch“ und „Runter“.
        liste.setAccessibleName(f"Blöcke und Pausen von {richter['name']}")
        self._listen.append(liste)

        layout = QVBoxLayout(box)
        layout.setContentsMargins(8, 4, 8, 8)  # der Platz gehört der Liste
        layout.addLayout(self._richter_kopf(richter, liste, zeilen))
        layout.addWidget(self._spaltenknoepfe[-1])
        self._spaltenknoepfe[-1].zeigen(self._spaltenknoepfe_offen)  # wie vor dem Neuaufbau, sonst flackerte es
        layout.addWidget(liste, stretch=1)
        self._spalten.append(self._spalte_messen(box, box.findChild(QPushButton, "grossAnzeigenButton")))
        box.installEventFilter(self)
        return box

    def _spalte_messen(self, box: QGroupBox, knopf: QPushButton) -> tuple[QGroupBox, QPushButton, int, int]:
        """Eintrag für `_spalten`. Mindestens so breit, dass kein Knopf abgeschnitten wird (Marco 23.12.2026: 11 pt);
        passen nicht alle Spalten nebeneinander, rollt der Bereich."""
        def breite(text: str) -> int:
            knopf.setText(text)
            box.layout().itemAt(0).layout().invalidate()  # die Kopfzeile merkte sich sonst die alte Breite
            box.layout().invalidate()
            return max(300, box.minimumSizeHint().width())

        if self._fokus_richter_id is not None:  # Großansicht: ohne Höchstbreite
            lang = kurz = breite(knopf.text())
        else:
            kurz, lang = breite("Groß"), breite("Groß anzeigen")
            box.setMaximumWidth(max(_RICHTER_SPALTE_MAX, lang))
        box.setMinimumWidth(lang)
        return box, knopf, lang, kurz

    def _richter_kopf(self, richter: dict, liste: "_BlockListe", zeilen: list) -> QHBoxLayout:
        """Kopfzeile einer Richter-Spalte: Ende des Plans, Spalte verschieben, Großansicht und „Mehr“ mit allem,
        was den Richter betrifft. Die Knöpfe zum gewählten Block stehen in der Fußleiste."""
        richter_id = richter["id"]
        bis_label = QLabel(f"bis {zeilen[-1]['ende'].strftime('%H:%M')}" if zeilen else "leer")
        bis_label.setObjectName("leise")
        bis_label.setMinimumWidth(bis_label.fontMetrics().horizontalAdvance("bis 00:00") + 2)  # alle Spalten gleich breit
        links_btn = QPushButton()
        symbol_setzen(links_btn, "chevron-left")
        links_btn.setToolTip("Spalte nach links verschieben")
        links_btn.setAccessibleName("Spalte nach links verschieben")  # Knopf nur mit Symbol
        links_btn.clicked.connect(lambda: self._richter_verschieben(richter_id, -1))
        rechts_btn = QPushButton()
        symbol_setzen(rechts_btn, "chevron-right")
        rechts_btn.setToolTip("Spalte nach rechts verschieben")
        rechts_btn.setAccessibleName("Spalte nach rechts verschieben")  # Knopf nur mit Symbol
        rechts_btn.clicked.connect(lambda: self._richter_verschieben(richter_id, 1))
        umbenennen_btn = QPushButton("Umbenennen…")
        umbenennen_btn.clicked.connect(lambda: self._richter_umbenennen(richter_id))
        block_btn = QPushButton("Prüfungsblock hinzufügen…")
        block_btn.clicked.connect(lambda: self._pruefungsblock_hinzufuegen(richter_id))
        pause_btn = QPushButton("Pause hinzufügen…")
        pause_btn.clicked.connect(lambda: self._pause_hinzufuegen(richter_id, liste))
        loeschen_btn = QPushButton("Richter löschen")
        loeschen_btn.clicked.connect(lambda: self._richter_loeschen(richter_id, richter["name"]))
        mehr_btn = MehrKnopf([block_btn, pause_btn, None, umbenennen_btn, loeschen_btn])
        mehr_btn.setAccessibleName(f"Mehr zu {richter['name']}")
        self._spaltenknoepfe.append(_SpaltenKnoepfe(block_btn, pause_btn, mehr_btn))
        # Großansicht (Marco 21.11.2026): die Spalte allein über die ganze Breite zeigen, um sie
        # besser zu sehen und einzurichten - vor allem bei großer Schrift oder vielen Richtern.
        gross = self._fokus_richter_id == richter_id
        gross_btn = QPushButton("Alle Richter zeigen" if gross else "Groß anzeigen")
        gross_btn.setObjectName("grossAnzeigenButton")
        gross_btn.setAccessibleName(gross_btn.text())  # bei wenig Platz steht nur „Groß“ darauf
        gross_btn.setProperty("richterId", richter_id)
        gross_btn.setToolTip("Zurück zu allen Richtern. Dort stehen auch Startzeit, Dauer und Mindestabstand." if gross
                             else "Zeigt nur diesen Richter, breiter und höher.")
        gross_btn.clicked.connect(lambda: self._gross_anzeigen(None if gross else richter_id))
        # In der Großansicht ergibt das Verschieben der Spalte keinen Sinn. Nur ausblenden, nie
        # setVisible(True): die Knöpfe haben hier noch kein Elternfenster und erschienen sonst kurz
        # als eigenes Fenster (Verifikation 21.11.2026).
        if gross:
            links_btn.hide()
            rechts_btn.hide()

        kopf_zeile = QHBoxLayout()
        kopf_zeile.setSpacing(4)  # je schmaler der Kopf, desto mehr Spalten nebeneinander
        kopf_zeile.addWidget(bis_label)
        kopf_zeile.addStretch()
        kopf_zeile.addWidget(links_btn)
        kopf_zeile.addWidget(rechts_btn)
        kopf_zeile.addWidget(gross_btn)
        kopf_zeile.addWidget(mehr_btn)
        return kopf_zeile

    def _gross_anzeigen(self, richter_id: int | None) -> None:
        """Zeigt nur die Spalte `richter_id` über die ganze Breite (None: wieder alle Spalten).
        Der Tastaturfokus landet danach auf dem Umschaltknopf der betroffenen Spalte."""
        vorher = self._fokus_richter_id
        self._fokus_richter_id = richter_id
        # Den Fokus vorher vom alten Knopf nehmen: wird ein fokussierter Knopf gelöscht, reicht Qt
        # den Fokus an das nächste Feld weiter (z. B. „Zeitplan-Start“).
        self._scroll.setFocus()
        self.aktualisieren()
        ziel = richter_id if richter_id is not None else vorher
        # Rückwärts: die alten Knöpfe sind erst zum Löschen vorgemerkt (deleteLater) und stehen
        # noch vor den eben erzeugten in der Liste.
        for knopf in reversed(self._scroll.widget().findChildren(QPushButton, "grossAnzeigenButton")):
            if knopf.property("richterId") == ziel:
                # Erst nach dem Anzeigen der neu aufgebauten Spalten - ein noch unsichtbarer Knopf
                # nimmt den Fokus nicht an.
                QTimer.singleShot(0, knopf, knopf.setFocus)
                break

    def _alle_richter_zeigen(self) -> None:
        """Verlässt die Großansicht still (vor Aktionen, die alle Richter betreffen oder einen
        neuen anlegen - sonst bliebe das Ergebnis unsichtbar)."""
        self._fokus_richter_id = None

    def _block_liste(self, richter: dict, zeilen: list) -> "_BlockListe":
        """Liste der Blöcke und Pausen einer Richter-Spalte (Kopfzeile je Block, Teilnehmer darunter)."""
        liste = _BlockListe(richter["id"], richter["name"], self._zug)
        liste.eintrag_verschoben.connect(lambda quelle, ziel, r=richter["id"]: self._eintrag_ziehen(r, quelle, ziel))
        liste.zug_begonnen.connect(self._zug_takt.start)
        liste.zug_beendet.connect(self._zug_beenden)
        liste.losgelassen.connect(self._zug_loslassen)
        # Symbole (Blockkopf, Warndreieck) so klein wie die Schrift, nicht in Stil-Größe.
        liste.setIconSize(QSize(14, 14))
        # Lange Blockköpfe umbrechen statt rechts abgeschnitten zu werden (schmale Spalten bei
        # vielen Richtern, Build-Vorbereitung 1.0.53, Marco 01.11.2026).
        liste.setWordWrap(True)
        liste.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        liste.setResizeMode(QListWidget.Adjust)
        markierte_zeile = None
        # UX-Test 02.10.2026, U9: je Prüfungsblock eine fette Kopfzeile, die Teilnehmer
        # eingerückt darunter - so ist sichtbar, dass "Hoch"/"Runter"/"Entfernen" den ganzen
        # Block bewegen.
        zeilen_je_block: dict[int, list] = {}
        for zeile in zeilen:
            if zeile["typ"] == "pruefung":
                zeilen_je_block.setdefault(zeile["eintrag_id"], []).append(zeile)
        letzter_block = None
        for i, zeile in enumerate(zeilen):
            if zeile["typ"] == "pruefung" and zeile["eintrag_id"] != letzter_block:
                block = zeilen_je_block[zeile["eintrag_id"]]
                fortsetzung = bool(zeile.get("fortsetzung"))  # eine feste Pause hat ihn unterbrochen
                if fortsetzung:
                    block = block[next(n for n, z in enumerate(block) if z is zeile):]
                anzahl = sum(1 for z in block if z["teilnehmer"] is not None)
                umfang = (
                    f"{anzahl} Teilnehmer, {block[0]['start'].strftime('%H:%M')}–{block[-1]['ende'].strftime('%H:%M')}"
                    if anzahl else "keine Teilnehmer gemeldet"
                )
                if fortsetzung:
                    umfang = f"{FORTSETZUNG}, {umfang}"
                hinweise = [
                    self._konflikt_hinweise.get((z["eintrag_id"], z["teilnehmer"]["id"]))
                    for z in block if z["teilnehmer"] is not None
                ]
                hinweise = [h for h in hinweise if h]
                # Symbol statt „▸ “/„⚠ “ vor dem Text (Marco 01.11.2026).
                titel = zeitplan_bezeichnung(zeile["art"], zeile["stufe"], zeile["disziplin"])
                doppelt = ", doppelt eingeplant" if zeile["eintrag_id"] in self._doppelt_ids else ""
                kopf = QListWidgetItem(f"{titel}  ({umfang}{doppelt})")
                kopf.setData(_ZEILE_ROLLE, _Zeile(
                    "block", titel,
                    zeit=f"{block[0]['start'].strftime('%H:%M')}–{block[-1]['ende'].strftime('%H:%M')}" if anzahl else "",
                    zusatz=FORTSETZUNG if fortsetzung else (f"{anzahl} Teilnehmer" if anzahl else umfang) + doppelt,
                    hinweis="Überschneidung" if hinweise else "doppelt eingeplant" if doppelt else "", letzte=not anzahl))
                kopf.setIcon(symbol("alert-triangle", "fehler") if hinweise or doppelt else symbol("chevron-right", "TEXT_GEDAEMPFT"))
                kopf.setData(Qt.UserRole, zeile["eintrag_id"])
                schrift = kopf.font()
                schrift.setBold(True)
                kopf.setFont(schrift)
                kopf.setToolTip(KUERZEL_IM_ZEITPLAN)
                if hinweise or doppelt:
                    # Verifikation U9: Überschneidung auch an der Kopfzeile sichtbar machen.
                    kopf.setForeground(_farbe("fehler"))
                    kopf.setToolTip(" ".join((["Diese Prüfung ist doppelt eingeplant."] if doppelt else [])
                                             + ([f"{len(hinweise)} Team(s) dieses Blocks mit Überschneidung."]
                                                if hinweise else [])))
                liste.addItem(kopf)
                if markierte_zeile is None and zeile["eintrag_id"] == self._markierter_eintrag_id:
                    markierte_zeile = liste.count() - 1
            letzter_block = zeile["eintrag_id"] if zeile["typ"] == "pruefung" else None
            if zeile["typ"] == "pruefung" and zeile["teilnehmer"] is None:
                continue  # leerer Block: nur die Kopfzeile
            letzte = i + 1 == len(zeilen) or zeilen[i + 1]["eintrag_id"] != zeile["eintrag_id"]
            item = self._zeile_listenelement(zeile, letzte)
            liste.addItem(item)
            if markierte_zeile is None and self._markierter_eintrag_id is not None and zeile["eintrag_id"] == self._markierter_eintrag_id:
                markierte_zeile = liste.count() - 1
        if markierte_zeile is not None:
            liste.setCurrentRow(markierte_zeile)
        liste.itemSelectionChanged.connect(lambda: self._auswahl_geaendert(liste))
        liste.menue_gewuenscht.connect(self._block_menue_zeigen)
        return liste

    # --- Auswahl -------------------------------------------------------------

    def _gewaehlte_liste(self) -> _BlockListe | None:
        """Die Spalte mit dem gewählten Block; None ohne Auswahl."""
        return next((liste for liste in self._listen if liste.selectedItems()), None)

    def _auswahl_geaendert(self, liste: _BlockListe) -> None:
        """Es gibt immer nur einen gewählten Block über alle Spalten - die Knöpfe unten gelten für ihn."""
        if liste not in self._listen:
            return  # Spalte von vor dem Neuaufbau
        if liste.selectedItems():
            for andere in self._listen:
                if andere is not liste and andere.currentItem() is not None:
                    andere.blockSignals(True)
                    andere.setCurrentItem(None)
                    andere.clearSelection()
                    andere.blockSignals(False)
                    andere.viewport().update()
        self._markierter_eintrag_id = liste.gewaehlter_eintrag()
        if self._markierter_eintrag_id is not None:
            self.fuss.meldung_weg()  # auch wenn derselbe Block wieder gewählt wird
        self._auswahl_anzeigen()

    def _auswahl_anzeigen(self) -> None:
        """Nennt den gewählten Block in der Fußleiste und sperrt, was an seiner Stelle nicht geht."""
        liste = self._gewaehlte_liste()
        if liste is None:
            for knopf in self._block_knoepfe:
                knopf.setEnabled(True)
            self.fuss.auswahl_setzen("")
            return
        item = liste.selectedItems()[0]
        eintrag_id = item.data(Qt.UserRole)
        kopf = next(liste.item(i) for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == eintrag_id)
        block = kopf.data(_ZEILE_ROLLE)
        # Nur der Block: Was sich überschneidet, steht ungekürzt an der Zeile des Teams.
        teile = [f"{liste.richter}: {block.titel}", block.zeit, block.zusatz]
        im_block = liste.pausen_im_block()
        # Marco 25.12.2026: Block und Pause, die sich unterbrechen, nennen einander.
        for eintrag in map(liste.item, range(liste.count())):
            if im_block.get(eintrag.data(Qt.UserRole)) == eintrag_id:
                teile.append(f"unterbrochen {eintrag.data(_ZEILE_ROLLE).zeit}")
            elif im_block.get(eintrag_id) == eintrag.data(Qt.UserRole):
                teile.append(f"unterbricht „{eintrag.data(_ZEILE_ROLLE).titel}“")
                break
        reihenfolge = [i for i in liste.eintrag_ids() if i not in im_block]
        for knopf, geht in ((self.hoch_btn, reihenfolge[0] != eintrag_id), (self.runter_btn, reihenfolge[-1] != eintrag_id)):
            if not geht and knopf.hasFocus():
                self.bearbeiten_btn.setFocus()  # sonst springt die Tastatur auf den Gegenknopf
            knopf.setEnabled(geht)
        andere = self._andere_richter()
        if andere:
            self.zu_richter_btn.setText(self.zu_richter_btn.beschriftung(andere[0][1]))
            self.zu_richter_btn.setToolTip(_klartext_tooltip(
                f"Gibt den Block an {andere[0][1]}, möglichst zur selben Uhrzeit"))
        self.fuss.auswahl_setzen(" · ".join(t for t in teile if t))

    def _block_menue(self) -> QMenu:
        """Rechtsklickmenü des gewählten Blocks: dieselben Knöpfe wie in der Fußleiste."""
        menue = QMenu(self)  # nicht an der Liste: ein Eintrag baut die Spalten neu auf
        menue.setToolTipsVisible(True)
        for knopf in self._block_knoepfe:
            if knopf.isHidden():
                continue
            if knopf is self.zu_anderem_btn:
                richter_menue = QMenu(knopf.text(), menue)
                self._richter_menue_fuellen(richter_menue)
                menue.addMenu(richter_menue)
                continue
            aktion = menue.addAction(knopf.text())
            if knopf is self.zu_richter_btn:
                aktion.setToolTip(knopf.toolTip())
            aktion.setEnabled(knopf.isEnabled())
            aktion.triggered.connect(lambda _=False, k=knopf: k.click())
        return menue

    def _block_menue_zeigen(self, punkt: QPoint) -> None:
        menue = self._block_menue()
        menue.aboutToHide.connect(menue.deleteLater)
        menue.popup(punkt)

    def _pause_danach(self) -> None:
        liste = self._gewaehlte_liste()
        if liste is None:
            self._keine_auswahl_melden()
            return
        self._pause_hinzufuegen(liste.richter_id, liste)

    def _keine_auswahl_melden(self) -> None:
        QMessageBox.information(self, "Kein Eintrag ausgewählt", "Bitte zuerst einen Eintrag in der Liste auswählen.")

    def _pause_neu_einordnen(self, zeile: dict, geplant: str | None) -> bool:
        """Beginnt diese feste Pause mehr als 5 Minuten zu spät, und „Bearbeiten…“ brächte sie näher an ihre Uhrzeit
        (Marco 25.12.2026)? Fertige Pläne ändern sich nicht von selbst, z. B. nach einer neuen Startzeit."""
        beginn = zeile["start"].strftime("%H:%M")
        if geplant is None or beginn <= geplant:
            return False
        zu_spaet = datetime.datetime.strptime(beginn, "%H:%M") - datetime.datetime.strptime(geplant, "%H:%M")
        if zu_spaet <= datetime.timedelta(minutes=5):
            return False
        richter_id = zeitplan_eintrag(self.conn, zeile["eintrag_id"])["richter_id"]
        spur = {"richter_id": richter_id, "richter_name": None,
                "bloecke": self._bloecke(richter_id, ohne_eintrag_id=zeile["eintrag_id"])}
        neu = pausen_vorschau(self.conn, geplant, True, spuren=[spur])[0]["beginn"]
        return neu is not None and neu < beginn

    def _zeile_listenelement(self, zeile: dict, letzte: bool = True) -> QListWidgetItem:
        """Eine Listenzeile je einzelnem Teilnehmer (bzw. je Pause) - "Hoch"/"Runter"/
        "Bearbeiten…"/"Entfernen" wirken trotzdem auf den zugrundeliegenden Prüfungsblock
        als Ganzes (siehe zeile["eintrag_id"]), da einzelne Teilnehmer nicht manuell
        umverteilt werden, sondern sich automatisch aus Art/Leistungsklasse/Disziplin des
        Blocks ergeben."""
        zeit = f"{zeile['start'].strftime('%H:%M')}–{zeile['ende'].strftime('%H:%M')}"
        if zeile["typ"] == "pause":
            text = f"{zeit}  Pause: {zeile['bezeichnung']}"
            # R-B20; beginnt sie später, weil davor noch etwas läuft, stünden sonst zwei Uhrzeiten nebeneinander.
            geplant = feste_pausenzeit(zeile)
            fest = "" if not geplant else (
                f"fest um {geplant} Uhr" if zeile["start"].strftime("%H:%M") == geplant
                else f"geplant {geplant}, beginnt {zeile['start'].strftime('%H:%M')}")
            if self._pause_neu_einordnen(zeile, geplant):
                fest = fest.replace("beginnt", "beginnt erst") + " – mit „Bearbeiten…“ neu einordnen"
            if fest:
                text += f" ({fest})"
            bezeichnung = zeile["bezeichnung"] or ""
            # „Pause: Mittagspause“ wäre in der schmalen Spalte doppelt gemoppelt.
            titel = bezeichnung if "pause" in bezeichnung.casefold() else f"Pause: {bezeichnung}".rstrip(": ")
            inhalt = _Zeile("pause", titel, zeit, zusatz=fest)
        else:
            # Block-Angaben stehen in der Kopfzeile darüber (siehe _richter_spalte, U9).
            t = zeile["teilnehmer"]
            startnr = t["startnummer"] if t["startnummer"] is not None else "–"
            text = f"      {zeit}  Nr. {startnr}  {t['nachname']}, {t['vorname']} ({t['rufname_hund']})"
        hinweis = None
        if zeile["typ"] == "pruefung" and zeile.get("teilnehmer") is not None:
            hinweis = self._konflikt_hinweise.get((zeile["eintrag_id"], zeile["teilnehmer"]["id"]))
        if zeile["typ"] != "pause":
            inhalt = _Zeile("team", f"{t['nachname']}, {t['vorname']} ({t['rufname_hund']})",
                            zeile["start"].strftime("%H:%M"), nummer=str(startnr), letzte=letzte,
                            hinweis=self._konflikt_kurz.get((zeile["eintrag_id"], t["id"]), ""))
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, zeile["eintrag_id"])
        item.setData(_ZEILE_ROLLE, inhalt)
        if hinweis:
            item.setIcon(symbol("alert-triangle", "fehler"))
            # UX-Test 02.10.2026, U2: betroffene Zeilen rot, Tooltip erklärt die Überschneidung.
            item.setForeground(_farbe("fehler"))
            item.setToolTip(_klartext_tooltip(hinweis))  # S-1: enthält Richternamen
        return item

    # --- Rückgängig ------------------------------------------------------------

    @contextmanager
    def _schritt(self, beschreibung: str, eintrag_id: int | None = None, folge: str = ""):
        """Umschließt jede Änderung am Zeitplan und merkt den Stand davor für „Rückgängig“ (genau eine Ebene,
        Marco 24.12.2026). Geschachtelt zählt nur der äußere Schritt: Verteilen samt Mittagspause ist einer.
        Gemerkt wird auch, was vor einem Fehler schon gespeichert war; ohne Änderung bleibt der letzte Schritt.
        `eintrag_id`: Block, der nach dem Zurücknehmen wieder gewählt ist. `folge`: Name eines Feldes; ändert es sich
        mehrmals hintereinander (Pfeile), ist das ein Schritt, bis das Feld verlassen wird (UX-Test 12/2026)."""
        if self._schritt_laeuft:
            yield
            return
        vorher = zeitplan_stand(self.conn)
        pause = (self._letzte_mittagspause, self._letzte_mittagspause_fest, self._letzte_mittagspause_fehlt)
        anfang = vorher
        if folge and self._folge is not None and self._folge[0] == folge and self._gemerkter_stand == vorher:
            anfang = self._folge[1]
        self._schritt_laeuft = True
        try:
            yield
        finally:
            self._schritt_laeuft = False
            try:
                nachher = zeitplan_stand(self.conn)
            except sqlite3.Error:
                nachher = vorher  # der Fehler des Schritts selbst wird schon gemeldet
            self._gerade_gemerkt = nachher != vorher
            if anfang is not vorher and _gleicher_stand(anfang, nachher):  # Folge endet, wo sie begann
                self._gerade_gemerkt = False
                self._folge = self._gemerkter_stand = None
                self._rueckgaengig.entnehmen()
            elif self._gerade_gemerkt:
                self._folge = (folge, anfang) if folge else None
                self._gemerkter_stand = nachher
                self._verfallen = ""
                self._rueckgaengig.merken(
                    beschreibung, partial(self._stand_herstellen, anfang, nachher, pause, eintrag_id))

    def _eintrag_name(self, eintrag_id: int) -> str:
        """Block oder Pause samt Richter für die Beschreibung eines Schritts."""
        eintrag = zeitplan_eintrag(self.conn, eintrag_id)
        if eintrag is None:
            return "Eintrag"
        return f"{self._eintrag_titel(eintrag_id)} bei {self._richter_name(eintrag['richter_id'])}"

    def _eintrag_titel(self, eintrag_id: int) -> str:
        eintrag = zeitplan_eintrag(self.conn, eintrag_id)
        if eintrag is None:
            return "Eintrag"
        titel = ((eintrag["bezeichnung"] or "Pause") if eintrag["typ"] == "pause"
                 else zeitplan_bezeichnung(eintrag["art"], eintrag["stufe"], eintrag["disziplin"]))
        return f"„{titel}“"

    def _richter_name(self, richter_id: int) -> str:
        return next((r["name"] for r in list_zeitplan_richter(self.conn) if r["id"] == richter_id), "?")

    def _verfall_pruefen(self) -> None:
        """„Rückgängig“ verfällt, sobald der Plan anderswo geändert wurde oder die Starts andere sind: Der alte
        Stand ließe sich dann nicht mehr vollständig herstellen."""
        if self._gemerkter_stand is None or self._schritt_laeuft:
            return
        if self._schaeden:
            self._verfallen_lassen("Rückgängig geht nicht mehr: Der Zeitplan ist nicht lesbar.")
            return
        stand = zeitplan_stand(self.conn)
        if stand != self._gemerkter_stand:
            self._verfallen_lassen(self._verfall_grund(stand, self._gemerkter_stand))

    @staticmethod
    def _verfall_grund(stand: dict, gemerkt: dict) -> str:
        if {**stand, "starts": None} != {**gemerkt, "starts": None}:
            return "Rückgängig geht nicht mehr: Der Zeitplan wurde inzwischen an anderer Stelle geändert."
        return "Rückgängig geht nicht mehr: Meldungen oder Startnummern haben sich inzwischen geändert."

    def _verfallen_lassen(self, grund: str) -> None:
        self._rueckgaengig.entnehmen()
        self._gemerkter_stand = None
        self._verfallen = grund
        self.rueckgaengig_btn.setToolTip(grund)
        if not self.fuss.rueckgaengig_knopf.isHidden():
            self.fuss.melden(self.fuss.meldung())  # die Meldung bleibt, ihr Knopf nicht

    def _rueckgaengig_ausfuehren(self) -> None:
        mit_tastatur = self.rueckgaengig_btn.hasFocus() or self.fuss.rueckgaengig_knopf.hasFocus()
        eintrag = self._rueckgaengig.entnehmen()
        if eintrag is None:
            if self._verfallen:
                self.fuss.melden(self._verfallen)
            return
        beschreibung, aktion = eintrag
        try:
            grund = aktion()
        except sqlite3.Error as exc:
            self._rueckgaengig.merken(beschreibung, aktion)  # nichts geändert, ein zweiter Versuch geht
            _db_fehler_anzeigen(self, exc, "Das ließ sich nicht rückgängig machen.")
            return
        self.fuss.melden(grund or f"Rückgängig gemacht: {beschreibung}.")
        if mit_tastatur and self._listen:
            # Der Knopf ist jetzt gesperrt; ohne das stünde die Tastatur auf „Automatisch verteilen…“.
            QTimer.singleShot(0, self._listen[0], partial(fokus_ohne_rollen, self._gewaehlte_liste() or self._listen[0]))

    def _stand_herstellen(self, vorher: dict, nachher: dict, pause: tuple, eintrag_id: int | None) -> str:
        """Nimmt den Schritt zurück und baut neu auf. Liefert den Grund, falls das nicht mehr geht, sonst ""."""
        if not zeitplan_stand_herstellen(self.conn, vorher, nachher):
            self._verfallen_lassen(self._verfall_grund(zeitplan_stand(self.conn), nachher))
            self.aktualisieren()
            return self._verfallen
        self._gemerkter_stand = None
        self._letzte_mittagspause, self._letzte_mittagspause_fest, self._letzte_mittagspause_fehlt = pause
        try:
            self._nach_zuruecknehmen_zeigen(vorher, nachher, eintrag_id)
        except sqlite3.Error as exc:  # zurückgenommen ist der Schritt trotzdem
            _db_fehler_anzeigen(self, exc)
        return ""

    def _nach_zuruecknehmen_zeigen(self, vorher: dict, nachher: dict, eintrag_id: int | None) -> None:
        # Beide Felder ausdrücklich: Mit der Tastatur darin frischt der Neuaufbau sie nicht auf, und beim Verlassen
        # würde der alte Wert wieder gespeichert.
        self.zeitplan_start.setText(self._start_text(vorher))
        self._felder_zeigen()
        geaendert = [z for liste, andere in ((vorher, nachher), (nachher, vorher))
                     for z in liste["eintraege"] if z not in andere["eintraege"]]
        if vorher["richter"] != nachher["richter"] or {z["richter_id"] for z in geaendert} - {self._fokus_richter_id}:
            self._alle_richter_zeigen()  # sonst bliebe in der Großansicht unsichtbar, was sich geändert hat
        self._markierter_eintrag_id = eintrag_id
        self.aktualisieren()
        gewaehlt = self._gewaehlte_liste()
        if gewaehlt is not None:
            self._spalte_zeigen(gewaehlt.richter_id)

    # --- Aktionen: Richter -----------------------------------------------------

    def _start_speichern(self) -> None:
        self._start_uebernehmen(still=False, auch_standard=True)

    def _start_uebernehmen(self, still: bool, auch_standard: bool = False) -> bool:
        """Speichert die Startzeit aus dem Feld, falls sie von der gespeicherten abweicht, in
        einheitlicher Schreibweise HH:MM (Teil 4 Nr. 6: „9:5“ wurde sonst so gespeichert).
        Liefert False bei ungültiger Eingabe; `still` (beim Verlassen des Feldes): Dann steht dort wieder die
        geltende Zeit, und unten eine Meldung (UX-Test 12/2026). War es ein Klick auf einen Knopf, der die Startzeit
        braucht, hält der erste Klick mit einem Fenster an. Steht in der Datei eine unlesbare Startzeit, zeigt das Feld
        09:00 Uhr: Unverändert ersetzt das den alten Wert nur mit `auch_standard` („Startzeit speichern“)."""
        abgelehnt, self._start_abgelehnt = self._start_abgelehnt, ""
        if not still and abgelehnt and self.fuss.meldung() == abgelehnt:
            QMessageBox.warning(self, "Ungültige Uhrzeit", abgelehnt)
            self._zum_startfeld()
            return False
        text = self.zeitplan_start.text().strip()
        try:
            zeit = uhrzeit_lesen(text)
        except ValueError:
            if still and not self.zeitplan_start.hasFocus():  # nach Enter steht die Tastatur noch im Feld
                self._start_verwerfen(text)
            if not still:
                QMessageBox.warning(
                    self, "Ungültige Uhrzeit",
                    "Bitte die Zeitplan-Startzeit im Format HH:MM angeben (z.B. 09:00).",
                )
                self.zeitplan_start.setFocus()
            return False
        try:
            veranstaltung = get_veranstaltung(self.conn) or {}
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return False
        if (zeitplan_start_hinweis(veranstaltung) and not auch_standard and not self.zeitplan_start.isModified()
                and zeit == self._start_text(veranstaltung)):
            return True
        if text == zeit == (veranstaltung.get("zeitplan_start") or "09:00"):
            if not still:
                self.status_label.setText("Zeitplan-Startzeit gespeichert.")
            return True
        try:
            with self._schritt("Ändern der Startzeit"):
                _aktualisiere_veranstaltung_feld(self.conn, zeitplan_start=zeit)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return False
        self.zeitplan_start.setText(zeit)
        self.fuss.melden("Zeitplan-Startzeit gespeichert.", rueckgaengig=self._gerade_gemerkt)
        if still:
            # Verifikation A14: Das Feld verliert den Fokus meist durch einen Mausklick - ein
            # sofortiger Neuaufbau löschte den gerade gedrückten Knopf einer Richter-Spalte.
            self._nach_mausklick_aktualisieren()
        else:
            self.aktualisieren()
        return True

    def _start_verwerfen(self, text: str) -> None:
        try:
            geltend = self._start_text(get_veranstaltung(self.conn) or {})
        except sqlite3.Error:
            return  # gesperrt oder geschlossen: Die Eingabe bleibt stehen
        self.zeitplan_start.setText(geltend)
        self._start_abgelehnt = (f"„{text}“ ist keine Uhrzeit" if text else "Ohne Uhrzeit geht es nicht"
                                 ) + f". Der Zeitplan beginnt weiter um {geltend} Uhr."
        self.fuss.melden(self._start_abgelehnt)

    def _nach_mausklick_aktualisieren(self) -> None:
        # Abschluss-QS 15.10.2026 (K-1): auch warten, solange der Klick einen modalen Dialog
        # geöffnet hat (z. B. „Pause hinzufügen…“) - dessen Aufrufer greift danach noch auf
        # seine Spalte zu.
        # Dasselbe gilt für ein offenes Menü („Mehr“ einer Spalte): es gehört zu einem Knopf der Spalte.
        if (QApplication.mouseButtons() != Qt.NoButton or QApplication.activeModalWidget() is not None
                or QApplication.activePopupWidget() is not None):
            # Mit der Ansicht als Kontext: wird sie inzwischen (Terminwechsel) gelöscht, verfällt
            # der Timer.
            QTimer.singleShot(50, self, self._nach_mausklick_aktualisieren)
            return
        try:
            self.aktualisieren()
        except sqlite3.ProgrammingError:
            pass  # Verbindung schon geschlossen (Terminwechsel) - die neue Ansicht baut selbst auf

    def _richter_hinzufuegen(self) -> None:
        # Nachtest 2 (N7, Marco 04.11.2026): gleich nach dem Namen fragen - leer bleibt es
        # „Richter N“, umbenennen geht weiterhin.
        name, ok = QInputDialog.getText(
            self, "Richter hinzufügen", "Name des Richters (leer lassen für „Richter N“):",
        )
        if not ok:
            return
        try:
            with self._schritt("Hinzufügen des Richters"):
                add_zeitplan_richter(self.conn, name.strip() or None)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.fuss.meldung_weg()
        self._alle_richter_zeigen()  # sonst bliebe der neue Richter in der Großansicht unsichtbar
        self.aktualisieren()

    def _richter_umbenennen(self, richter_id: int) -> None:
        aktueller_name = self._richter_name(richter_id)
        name, ok = QInputDialog.getText(self, "Richter umbenennen", "Name:", text=aktueller_name)
        if not ok or not name.strip():
            return
        try:
            with self._schritt(f"Umbenennen von „{aktueller_name}“"):
                umbenennen_zeitplan_richter(self.conn, richter_id, name.strip())
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.fuss.meldung_weg()
        self.aktualisieren()
        self._tastatur_in_spalte(richter_id)

    def _richter_verschieben(self, richter_id: int, richtung: int) -> None:
        try:
            with self._schritt(f"Verschieben der Spalte „{self._richter_name(richter_id)}“"):
                verschiebe_zeitplan_richter(self.conn, richter_id, richtung)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.fuss.meldung_weg()
        self.aktualisieren()
        if not zuletzt_maus(self):  # die Pfeile rollen mit: Der nächste Klick träfe sonst einen anderen Knopf
            self._spalte_zeigen(richter_id)

    def _richter_loeschen(self, richter_id: int, name: str) -> None:
        if not _ja_nein(
            self, "Richter löschen",
            f"„{name}“ samt allen dort eingeplanten Prüfungsblöcken/Pausen löschen?",
        ):
            return
        try:
            with self._schritt(f"Löschen von „{name}“"):
                loesche_zeitplan_richter(self.conn, richter_id)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.aktualisieren()
        self.fuss.melden(f"„{name}“ gelöscht.", rueckgaengig=self._gerade_gemerkt)

    def verteilen_ohne_rueckfrage(self, pause: tuple[str, int, bool] | None = None,
                                  disziplin_einzeln: bool | None = None) -> bool:
        """Kern von „Automatisch verteilen…“ ohne Rückfragen - auch von der Demoprüfung
        genutzt (Desktop-Prüfung 14.10.2026, Teil 10 Nr. 10). True = Vorschlag erstellt. `pause`: die Mittagspause,
        die danach eingefügt wird (Uhrzeit, Dauer, genau). `disziplin_einzeln`: dieselbe Disziplin nicht gleichzeitig
        bei zwei Richtern, None = wie zuletzt für den Termin gewählt."""
        richter = list_zeitplan_richter(self.conn)
        if not richter:
            return False
        try:
            with self._schritt("Automatisch verteilen"):
                self._laenger = automatische_zeitplan_verteilung(
                    self.conn, [r["id"] for r in richter], standard_dauer_minuten=self.standard_dauer.value(),
                    pause=pause, disziplin_einzeln=disziplin_einzeln,
                )
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return False
        self.fuss.melden("Automatischer Zeitplan-Vorschlag erstellt.", rueckgaengig=self._gerade_gemerkt)
        self._alle_richter_zeigen()  # der Vorschlag betrifft alle Richter
        self.aktualisieren()
        return True

    def _automatisch_verteilen(self) -> None:
        if not self._start_uebernehmen(still=False):  # Teil 4 Nr. 3: zur eingetippten Startzeit
            return
        richter = list_zeitplan_richter(self.conn)
        if not richter:
            QMessageBox.information(
                self, "Keine Richter",
                "Bitte zuerst mindestens einen Richter anlegen.",
            )
            return
        if not zeitplan_gruppen_status(self.conn):
            # Abschluss-QS B11, K3: sonst hieße es „Alle 0 Prüfung(en) … eingeplant“.
            QMessageBox.information(self, "Keine Teilnehmer", "Noch keine Teilnehmer – nichts zu verteilen.")
            return
        # UX-Test 02.10.2026, U9: nur warnen, wenn es schon einen Plan gibt, der verloren ginge.
        # UX-Test 2026-11, T1: im Dialog mit der optionalen Mittagspause statt einer Rückfrage.
        ersetzt_plan = bool(zeitplan_stand(self.conn)["eintraege"])  # auch Einträge ohne Richter
        def vorschau(uhrzeit: str, dauer: int, fest: bool, disziplin_einzeln: bool) -> str:
            plan = verteilung_vorschau(self.conn, [r["id"] for r in richter], self.standard_dauer.value(),
                                       (uhrzeit, dauer, fest), disziplin_einzeln)
            return _pausen_vorschau_text(pausen_vorschau(self.conn, uhrzeit, fest, spuren=plan), uhrzeit)

        dialog = VerteilenDialog(self, ersetzt_plan=ersetzt_plan, pause=self._mittagspause_vorschlag(),
                                 pause_fest=self._mittagspause_fest(), vorschau=vorschau, anzahl_richter=len(richter),
                                 disziplin_einzeln=zeitplan_disziplin_einzeln(get_veranstaltung(self.conn)))
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        pause = dialog.pause()
        pause_text = ""
        pausen = []
        try:
            with self._schritt("Automatisch verteilen"):  # samt Mittagspause ein Schritt
                if not self.verteilen_ohne_rueckfrage(None if pause is None else (*pause, dialog.pause_fest()),
                                                      dialog.disziplin_einzeln.isChecked()):
                    return
                self._letzte_mittagspause = pause
                self._letzte_mittagspause_fest = dialog.pause_fest()
                self._letzte_mittagspause_fehlt = False
                if pause is not None:
                    pausen = pausen_vorschau(self.conn, pause[0], dialog.pause_fest())
                    add_zeitplan_pause_bei_allen(self.conn, pause[0], pause[1], MITTAGSPAUSE, fest=dialog.pause_fest())
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            with suppress(sqlite3.Error):  # gesperrte Datei: gemeldet ist es schon
                self.aktualisieren()
            return
        if pause is not None:
            anzahl, hinweis = _pause_bei_allen_hinweis(pausen, pause[0])
            # UX-Test 2026-12, B11: Wurde die gewünschte Pause nirgends eingefügt (Plan vorher zu
            # Ende), steht sie nicht im Plan - beim nächsten Verteilen trotzdem vorbelegen.
            self._letzte_mittagspause_fehlt = anzahl == 0
            pause_text = "\n\n" + (hinweis or f"Mittagspause ({pause[1]} Min.) um {pause[0]} Uhr bei "
                                             f"{anzahl} Richter(n) eingeplant.")
            # Nach dem Einfügen der Pause neu aufbauen (verteilen_ohne_rueckfrage baute den Plan
            # ohne sie auf); den Statustext setzt danach _verteilung_bestaetigen.
            self.aktualisieren()
        start_hinweis = zeitplan_start_hinweis(get_veranstaltung(self.conn))
        self._verteilung_bestaetigen(pause_text + (f"\n\n{start_hinweis}" if start_hinweis else ""))

    def _mittagspause_vorschlag(self) -> tuple[str, int] | None:
        """T1: beim Neu-Verteilen die bisherige Mittagspause vorbelegen, damit sie erhalten
        bleibt - die zuletzt hier gewählte Wunschzeit (die tatsächliche Startzeit kann nach
        einem laufenden Block später liegen), sonst Beginn und Dauer aus dem jetzigen Plan."""
        if self._schaeden:
            return None  # der alte Plan ist nicht lesbar
        im_plan = self._mittagspause_im_plan()
        if im_plan is None:
            # UX-Test 2026-12, B11 (Entscheidung B5, 04.11.2026: „die zuletzt gewählte
            # Wunschzeit“): Kam die gewählte Pause beim letzten Verteilen nirgends in den Plan,
            # weil alle Richter vorher fertig waren, bleibt sie trotzdem vorbelegt. Eine eingefügte
            # und danach von Hand gelöschte Pause kommt dagegen nicht zurück.
            return self._letzte_mittagspause if self._letzte_mittagspause_fehlt else None
        # Dauer aus dem Plan (von Hand geändert?), Uhrzeit aus dem letzten Wunsch.
        uhrzeit = self._letzte_mittagspause[0] if self._letzte_mittagspause is not None else im_plan[0]
        return uhrzeit, im_plan[1]

    def _mittagspause_fest(self) -> bool:
        """R-B20: „genau“ beim Verteilen, wie bei der Mittagspause im jetzigen Plan. Eine neue beginnt ohne eigene
        Wahl genau zur Uhrzeit (Marco 25.12.2026)."""
        if self._schaeden:
            return True  # der alte Plan ist nicht lesbar, die Pause also neu
        if self._mittagspause_im_plan() is None:
            # B11: wie _mittagspause_vorschlag
            return self._letzte_mittagspause_fest if self._letzte_mittagspause_fehlt else True
        return any(
            block["typ"] == "pause" and (block.get("bezeichnung") or "") == MITTAGSPAUSE and feste_pausenzeit(block)
            for spur in berechne_zeitplan_bloecke(self.conn) for block in spur["bloecke"]
        )

    def _mittagspause_im_plan(self) -> tuple[str, int] | None:
        for spur in berechne_zeitplan_bloecke(self.conn):
            for block in spur["bloecke"]:
                if block["typ"] == "pause" and (block.get("bezeichnung") or "") == MITTAGSPAUSE:
                    # R-B20: bei fester Uhrzeit diese, nicht die (evtl. spätere) tatsächliche.
                    return feste_pausenzeit(block) or block["start"].strftime("%H:%M"), block["dauer_minuten"]
        return None

    def _verteilung_bestaetigen(self, pause_text: str = "") -> None:
        """UX-Test 2026-11, T1 (Nachtest N1): ausdrücklich bestätigen, dass alles eingeplant ist
        und es keine Überschneidungen gibt - grüne Haken hießen nur „eingeplant“."""
        status = zeitplan_gruppen_status(self.conn)
        offen = [g for g in status if not g["eingeplant"]]
        konflikte = zeitplan_ueberschneidungen(self.conn)
        teams = len({k["teilnehmer"]["id"] for k in konflikte})
        laenger = _laenger_satz(self._laenger, dk_mindestabstand(get_veranstaltung(self.conn)))
        if laenger and not konflikte:  # sonst stimmte „damit niemand …“ nicht
            pause_text = f"\n\n{laenger}{pause_text}"
        freitag = self._freitag_verstoss_satz()
        zeilen = []
        if not offen and not konflikte:
            # Nachtest 2 (N10): gezählt wie im Termin - der Dreikampf ist eine Prüfung (nicht drei
            # Disziplinen), jeder Teilnehmer zählt einmal („10 Prüfung(en) mit 28 Start(s)“ bei
            # 6 Prüfungen und 16 Teilnehmern).
            pruefungen = _anzahl_pruefungen(status)
            teilnehmer = len({t["id"] for g in status for t in g["teilnehmer"]})
            mit = f"mit {teilnehmer} {'Teilnehmer' if teilnehmer == 1 else 'Teilnehmern'}"
            wer = (f"Die Prüfung {mit} ist" if pruefungen == 1
                   else f"Alle {pruefungen} Prüfungen {mit} sind")
            if not freitag:
                QMessageBox.information(
                    self, "Zeitplan erstellt",
                    f"{wer} eingeplant, und es gibt keine Überschneidungen." + pause_text,
                )
                self.fuss.melden("Zeitplan erstellt: alles eingeplant, keine Überschneidungen.", rueckgaengig=self._gerade_gemerkt)
                return
            zeilen.append(f"{wer} eingeplant, und es gibt keine Überschneidungen.")
        if freitag:
            # UX-Test 2026-12, A3 (Marco 16.12.2026): an einem Freitag (neue PO) wird wie
            # eingestellt verteilt, die Meldung nennt aber den Verstoß gegen PO 8.2 - keine
            # automatische Anhebung der Startzeit.
            zeilen.append(freitag)
        if offen:
            anzahl = _anzahl_pruefungen(offen)
            wo = "„Offene Starts“" if self.offene_zeile.isHidden() else "Zeile unter den Spalten"
            zeilen.append(f"{anzahl} {'Prüfung' if anzahl == 1 else 'Prüfungen'} noch nicht (ganz) "
                          f"eingeplant (siehe {wo}).")
        if konflikte:
            zeilen.append(f"Überschneidungen bei {teams} Team(s)"
                          f"{_BZW_HUNDEFUEHRER if _mit_hundefuehrer(konflikte) else ''} – rot markiert, bitte von "
                          "Hand verschieben.")
        QMessageBox.warning(self, "Zeitplan erstellt – bitte prüfen", "\n".join(zeilen) + pause_text)
        if offen or konflikte:
            wo = "rechts" if self.offene_zeile.isHidden() else "unter den Spalten"
            self.fuss.melden(f"Zeitplan erstellt – bitte die Hinweise {wo} prüfen.", rueckgaengig=self._gerade_gemerkt)
        else:  # A3: nur der Freitag - der Hinweis steht über den Richter-Spalten
            self.fuss.melden("Zeitplan erstellt – Freitagsprüfung beginnt vor "
                             f"{FREITAG_FRUEHESTER_BEGINN.strftime('%H:%M')} Uhr (Hinweis oben).", rueckgaengig=self._gerade_gemerkt)

    # --- Aktionen: Einträge ------------------------------------------------

    def _pruefungsblock_hinzufuegen(self, richter_id: int) -> None:
        try:
            offen = next(((g["art"], g["stufe"], g["disziplin"]) for g in zeitplan_gruppen_status(self.conn)
                          if not g["eingeplant"]), None)
            geplant = self._geplant_bei()
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        dialog = PruefungsblockDialog(self, standard_dauer_minuten=self.standard_dauer.value(), vorgabe=offen,
                                      geplant=geplant)
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        try:
            werte = dialog.werte()
            block = zeitplan_bezeichnung(werte["art"], werte["stufe"], werte["disziplin"])
            schon_bei = self._geplant_bei().get((werte["art"], werte["stufe"], werte["disziplin"]))
            if schon_bei and not _ja_nein(
                self, "Schon eingeplant",
                f"„{block}“ steht schon bei {schon_bei}. Ein Block umfasst immer alle Teilnehmer der Prüfung, jedes Team "
                "hätte dann mehr als eine Startzeit.\n\nTrotzdem noch einmal einplanen?",
            ):
                self._tastatur_in_spalte(richter_id)
                return
            with self._schritt(f"Hinzufügen von „{block}“ bei {self._richter_name(richter_id)}"):
                block_id = add_zeitplan_pruefungsblock(self.conn, richter_id, **werte)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self._nach_aenderung(block_id)
        self.fuss.melden(f"„{block}“ steht jetzt bei {self._richter_name(richter_id)}.",
                         rueckgaengig=self._gerade_gemerkt)
        self._spalte_zeigen(richter_id)
        self._tastatur_in_spalte(richter_id)

    def _geplant_bei(self) -> dict[tuple, str]:
        """(Art, Leistungsklasse, Disziplin) -> die Richter, bei denen die Prüfung steht, in einem Satzteil."""
        return {schluessel: " und ".join(dict.fromkeys(b["richter_name"] or "Richter" for b in bloecke))
                for schluessel, bloecke in zeitplan_bloecke_je_pruefung(self.conn).items()}

    def _tastatur_in_spalte(self, richter_id: int) -> None:
        """Nach einem Fenster aus dem Kopf der Spalte: Der Knopf dazu ist neu gebaut, die Tastatur stünde sonst in der
        Seitenleiste."""
        liste = next((lw for lw in self._listen if lw.richter_id == richter_id), None)
        if liste is not None:
            QTimer.singleShot(0, liste, partial(fokus_ohne_rollen, liste))

    def _pause_hinzufuegen(self, richter_id: int, liste: QListWidget | None = None) -> None:
        # Markierte Zeile vor dem Dialog lesen - die Spalte kann währenddessen neu aufgebaut
        # werden (Abschluss-QS 15.10.2026, K-1).
        nach_id = liste.gewaehlter_eintrag() if liste is not None else None
        dialog = PauseDialog(self, neu=True, vorschau=lambda uhrzeit, fest: _pausen_vorschau_text(
            pausen_vorschau(self.conn, uhrzeit, fest), uhrzeit))
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        try:
            if dialog.fuer_alle.isChecked():
                # Teil 4 Nr. 6: „9:20“ wie „09:20“ (die Prüfung im Dialog lässt beides zu).
                wunsch = datetime.datetime.strptime(dialog.uhrzeit.text().strip(), "%H:%M").strftime("%H:%M")
                schon_da = pausen_zur_uhrzeit(self.conn, wunsch, dialog.genau.isChecked())
                ohne = set() if not schon_da or self._zweite_pause_gewollt(schon_da) else {
                    p["richter_id"] for p in schon_da}
                pausen = pausen_vorschau(self.conn, wunsch, dialog.genau.isChecked(), ohne)
                with self._schritt("Einfügen der Pause bei allen Richtern"):
                    add_zeitplan_pause_bei_allen(self.conn, wunsch, **dialog.werte(),
                                                 fest=dialog.genau.isChecked(), ohne_richter=ohne)
                anzahl, hinweis = _pause_bei_allen_hinweis(pausen, wunsch)
                if hinweis:
                    QMessageBox.information(
                        self, "Pause eingefügt" if anzahl else "Keine Pause eingefügt", hinweis,
                    )
                self.fuss.melden(f"Pause bei {anzahl} Richter(n) eingefügt." if anzahl else "Keine Pause eingefügt.",
                                 rueckgaengig=self._gerade_gemerkt)
                self._alle_richter_zeigen()  # betrifft alle Richter
            else:
                # UX-Test 02.10.2026, U9: nach der markierten Zeile statt immer am Ende.
                with self._schritt(f"Einfügen der Pause bei {self._richter_name(richter_id)}", nach_id):
                    self._markierter_eintrag_id = add_zeitplan_pause(
                        self.conn, richter_id, nach_eintrag_id=nach_id, **dialog.werte()
                    )
                self.fuss.meldung_weg()
                self._spalte_zeigen(richter_id)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.aktualisieren()
        self._tastatur_in_spalte(richter_id)

    def _zweite_pause_gewollt(self, schon_da: list[dict]) -> bool:
        """UX-Test 12/2026: „Bei allen Richtern“ ein zweites Mal legte still eine zweite Pause direkt dahinter."""
        zeilen = [f"{p['richter_name'] or 'Richter'}: „{p['bezeichnung'] or 'Pause'}“ "
                  f"{p['start'].strftime('%H:%M')}–{p['ende'].strftime('%H:%M')}" for p in schon_da]
        return _ja_nein(
            self, "Schon eine Pause um diese Zeit",
            "Um diese Zeit steht schon eine Pause im Plan:\n\n" + "\n".join(zeilen)
            + "\n\nDort trotzdem eine zweite einfügen? Bei „Nein“ bekommen nur die übrigen Richter eine.")

    def _eintrag_ziehen(self, richter_id: int, eintrag_id: int, ziel_id: int) -> None:
        """Der gezogene Eintrag übernimmt die Stelle des Ziel-Eintrags (die dazwischen rücken
        nach) - über dieselbe Nachbar-Vertauschung wie „Hoch“/„Runter“. Block und Pause, die sich unterbrechen,
        zählen als eine Stelle: Aufeinander gezogen bleibt alles, wie es ist."""
        def reihenfolge() -> list[int]:
            return [e["id"] for e in list_zeitplan_eintraege(self.conn, richter_id)]

        try:
            ids = reihenfolge()
            if eintrag_id not in ids or ziel_id not in ids:
                return
            im_block = {b["id"]: b["unterbricht"]["id"] for b in self._bloecke(richter_id) if b["unterbricht"]}
            ziel_id = im_block.get(ziel_id, ziel_id)
            if ziel_id in (eintrag_id, im_block.get(eintrag_id)):
                return
            richtung = 1 if ids.index(ziel_id) > ids.index(eintrag_id) else -1
            with self._schritt(f"Verschieben von {self._eintrag_name(eintrag_id)}", eintrag_id):
                for _ in ids:  # höchstens so viele Schritte; ein Block wandert samt seinen Pausen
                    verschiebe_zeitplan_eintrag(self.conn, eintrag_id, richtung)
                    ids = reihenfolge()
                    if (ids.index(ziel_id) - ids.index(eintrag_id)) * richtung < 0:
                        break
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self._nach_aenderung(eintrag_id)

    # --- Zu einem anderen Richter ------------------------------------------------

    def _richter_merken(self, richter_liste: list[dict]) -> None:
        """Merkt alle Richter und zeigt den passenden Knopf: keinen bei einem Richter, „Zu <Name>“ bei zweien, das
        Menü bei mehr. Dort bekommen gleiche Namen ihre Spalte dazu; bei zweien gibt es nur den einen anderen."""
        namen = [str(r["name"] or "").strip() or f"Richter {i}" for i, r in enumerate(richter_liste, 1)]
        mehrfach = gleiche_richternamen(namen)
        doppelt = {n for n in namen if len(namen) > 2 and gleiche_richternamen([n, *mehrfach])}
        self._richter = [(r["id"], f"{name} (Spalte {i})" if name in doppelt else name)
                         for i, (r, name) in enumerate(zip(richter_liste, namen), 1)]
        self.zu_richter_btn.namen_setzen([name for _id, name in self._richter])
        for knopf, da in ((self.zu_richter_btn, len(self._richter) == 2), (self.zu_anderem_btn, len(self._richter) > 2)):
            if knopf.isHidden() == da:
                knopf.setHidden(not da)

    def _andere_richter(self) -> list[tuple[int, str]]:
        """Alle Richter außer dem des gewählten Blocks."""
        liste = self._gewaehlte_liste()
        return [] if liste is None else [(rid, name) for rid, name in self._richter if rid != liste.richter_id]

    def _richter_menue_fuellen(self, menue: QMenu) -> None:
        menue.clear()
        menue.setToolTipsVisible(True)
        for richter_id, name in self._andere_richter():
            kurz = QFontMetrics(menue.font()).elidedText(name, Qt.ElideMiddle, 320)  # „(Spalte 2)“ bleibt
            aktion = menue.addAction(text_ohne_kuerzel(kurz))
            if kurz != name:
                aktion.setToolTip(_klartext_tooltip(name))
            aktion.triggered.connect(lambda _=False, r=richter_id: self._gewaehlten_umziehen(r))

    def _zum_einzigen_anderen(self) -> None:
        andere = self._andere_richter()
        if andere:
            self._gewaehlten_umziehen(andere[0][0])

    def _gewaehlten_umziehen(self, richter_id: int) -> None:
        liste = self._gewaehlte_liste()
        if liste is None:
            self._keine_auswahl_melden()
            return
        if self._eintrag_umziehen(liste.gewaehlter_eintrag(), richter_id, nach_uhrzeit=True):
            self._spalte_zeigen(richter_id)

    def _eintrag_umziehen(self, eintrag_id: int, richter_id: int, vor_eintrag_id: int | None = None,
                          nach_uhrzeit: bool = False) -> bool:
        """Gibt den Eintrag einem anderen Richter, siehe verschiebe_zeitplan_eintrag_zu_richter. Er bleibt gewählt,
        die Tastatur geht mit."""
        try:
            titel, richter = self._eintrag_titel(eintrag_id), self._richter_name(richter_id)
            vorher = {b["id"]: b["start"] for s in berechne_zeitplan_bloecke(self.conn) for b in s["bloecke"]
                      if s["richter_id"] == richter_id}
            with self._schritt(f"Verschieben von {titel} zu {richter}", eintrag_id):
                beginn = verschiebe_zeitplan_eintrag_zu_richter(
                    self.conn, eintrag_id, richter_id, vor_eintrag_id, nach_uhrzeit)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return False
        if beginn is None:
            self.aktualisieren()
            QMessageBox.information(
                self, "Nichts verschoben",
                "Der Zeitplan wurde inzwischen an anderer Stelle geändert. Es wurde nichts verschoben; hier steht jetzt "
                "der aktuelle Stand.")
            return False
        if self._fokus_richter_id is not None:
            self._alle_richter_zeigen()  # in der Großansicht wäre der Block sonst weg
        self._nach_aenderung(eintrag_id)
        self.fuss.melden(f"{titel} steht jetzt um {beginn} Uhr bei {richter}."
                         + self._spaetere_feste_pausen(richter_id, vorher), rueckgaengig=self._gerade_gemerkt)
        liste = self._gewaehlte_liste()
        if liste is not None:
            QTimer.singleShot(0, liste, partial(fokus_ohne_rollen, liste))
        return True

    def _zug_rollen(self, punkt: QPoint) -> None:
        """Rollt, solange ein Block gezogen wird und der Zeiger (Bildschirmpunkt) am Rand steht: waagerecht den
        Bereich der Spalten, senkrecht die Liste unter dem Zeiger. In der eigenen Liste rollt Qt selbst."""
        ausschnitt = self._scroll.viewport()
        stelle = ausschnitt.mapFromGlobal(punkt)
        if not ausschnitt.rect().adjusted(-30, 0, 30, 0).contains(stelle):
            return
        leiste = self._scroll.horizontalScrollBar()
        vorher = leiste.value()
        if stelle.x() < 40:
            leiste.setValue(vorher - 16)
        elif stelle.x() > ausschnitt.width() - 40:
            leiste.setValue(vorher + 16)
        gerollt = leiste.value() != vorher
        ziel = self._liste_unter(punkt)
        if ziel is not None and ziel is not self._zug.quelle:
            hoehe, y = ziel.viewport().height(), ziel.viewport().mapFromGlobal(punkt).y()
            senkrecht = ziel.verticalScrollBar()
            davor = senkrecht.value()
            if y < 24:
                senkrecht.setValue(davor - 8)
            elif y > hoehe - 24:
                senkrecht.setValue(davor + 8)
            gerollt = gerollt or senkrecht.value() != davor
        if gerollt:  # ohne Mausbewegung meldet sich keine Liste
            for liste in self._listen:
                liste.marke_setzen(liste.viewport().mapFromGlobal(punkt)
                                   if liste is ziel and liste is not self._zug.quelle else None)

    def _liste_unter(self, punkt: QPoint) -> _BlockListe | None:
        ausschnitt = self._scroll.viewport()
        if not ausschnitt.rect().contains(ausschnitt.mapFromGlobal(punkt)):
            return None
        return next((lw for lw in self._listen
                     if lw.viewport().rect().contains(lw.viewport().mapFromGlobal(punkt))), None)

    def _zug_beenden(self) -> None:
        self._zug_takt.stop()
        for liste in self._listen:
            liste.marke_setzen(None)

    def _zug_loslassen(self, punkt: QPoint) -> None:
        """Losgelassen über der Spalte eines anderen Richters: genau dort einfügen. Erst nach dem Ziehen, der
        Neuaufbau löscht auch die Liste, aus der gezogen wird."""
        quelle, ziel = self._zug.quelle, self._liste_unter(punkt)
        if quelle is None or ziel is None or ziel is quelle:
            return
        vor_eintrag_id, _hoehe = ziel.einfuegestelle(ziel.viewport().mapFromGlobal(punkt))
        QTimer.singleShot(0, self, partial(self._eintrag_umziehen, self._zug.eintrag_id, ziel.richter_id, vor_eintrag_id))

    def _nach_aenderung(self, eintrag_id: int | None) -> None:
        """Baut neu auf und wählt den Eintrag wieder. Die letzte Meldung weicht, damit unten der Block mit seinen
        neuen Zeiten steht."""
        self.fuss.meldung_weg()
        self._markierter_eintrag_id = eintrag_id
        self.aktualisieren()

    def _eintrag_verschieben(self, liste: _BlockListe | None, richtung: int) -> None:
        eintrag_id = liste.gewaehlter_eintrag() if liste is not None else None
        if eintrag_id is None:
            return
        try:
            with self._schritt(f"Verschieben von {self._eintrag_name(eintrag_id)}", eintrag_id):
                verschiebe_zeitplan_eintrag(self.conn, eintrag_id, richtung)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        # Nach dem Neuaufbau bleibt derselbe Block markiert, damit "Hoch"/"Runter" auch
        # mehrfach hintereinander geklickt werden kann, ohne ihn jedes Mal neu auszuwählen.
        self._nach_aenderung(eintrag_id)
        self._spalte_zeigen(liste.richter_id)

    def _pause_bearbeiten(self, eintrag: dict) -> tuple[str, str] | None:
        """Fenster für eine Pause samt fester Uhrzeit: ändern, festlegen oder lösen (Marco 24.12.2026), geprüft und
        eingeordnet wie beim Anlegen. Liefert (Titel, Text) für eine Meldung danach, der Text leer, wenn es nichts
        zu sagen gibt; None nach „Abbrechen“."""
        bisher = feste_pausenzeit(eintrag)
        jetzt = next(b["start"] for b in self._bloecke(eintrag["richter_id"]) if b["id"] == eintrag["id"])
        dialog = PauseDialog(self, dauer_minuten=eintrag["dauer_minuten"], bezeichnung=eintrag["bezeichnung"] or "",
                             **({"fest_um": bisher} if bisher else {"beginn": jetzt.strftime("%H:%M")}))
        if _ausfuehren(dialog) != QDialog.Accepted:
            return None
        dauer, bezeichnung = dialog.werte()["dauer_minuten"], dialog.werte()["bezeichnung"] or "Pause"
        wunsch = (datetime.datetime.strptime(dialog.uhrzeit.text().strip(), "%H:%M").strftime("%H:%M")
                  if dialog.genau.isChecked() else None)
        with self._schritt(f"Ändern von {self._eintrag_name(eintrag['id'])}", eintrag["id"]):
            # Eine feste Pause kommt dabei immer neu an die Stelle ihrer Uhrzeit (Marco 25.12.2026): eine früher
            # eingefügte, damit sie jetzt unterbricht, die übrigen, weil sich davor etwas verschoben haben kann.
            if wunsch is None and bisher is None:
                aktualisiere_zeitplan_eintrag(self.conn, eintrag["id"], dauer_minuten=dauer, bezeichnung=bezeichnung)
                return "", ""
            if wunsch is None:
                loese_feste_pause(self.conn, eintrag["id"], dauer, bezeichnung)
                if eintrag["bezeichnung"] == MITTAGSPAUSE:
                    self._letzte_mittagspause = None
                return "", ""
            beginn = aendere_feste_pause(self.conn, eintrag["id"], wunsch, dauer, bezeichnung)
            if beginn is not None and eintrag["bezeichnung"] == MITTAGSPAUSE:
                self._letzte_mittagspause = None  # beim Neu-Verteilen gilt jetzt die Uhrzeit aus dem Plan
        if beginn is None and wunsch == bisher:
            return "", ""
        if beginn is None:
            name = self._richter_name(eintrag["richter_id"])
            bloecke = self._bloecke(eintrag["richter_id"], ohne_eintrag_id=eintrag["id"])
            if not bloecke:
                fertig = f"Außer dieser Pause steht bei {name} nichts im Plan."
            else:
                ende = max(b["ende"] for b in bloecke)
                fertig = f"Ohne diese Pause ist {name} um {ende.strftime('%H:%M')} Uhr schon fertig."
            return "Uhrzeit nicht geändert", fertig + (
                f" Die Pause bleibt bei {bisher} Uhr." if bisher else " Die Pause bleibt, wo sie ist.")
        if beginn == wunsch:
            return "", ""
        weil = _weil(beginn, wunsch, *self._laeuft_davor(eintrag["richter_id"], eintrag["id"]))
        return "Pause geändert", f"Die Pause beginnt erst um {beginn} Uhr statt um {wunsch} Uhr{weil}."

    def _laeuft_davor(self, richter_id: int, pause_id: int) -> tuple[dict | None, dict | None]:
        """(Was bis zum Beginn der Pause läuft, der Block, den sie unterbricht), für _weil."""
        bloecke = self._bloecke(richter_id)
        stelle = next(i for i, b in enumerate(bloecke) if b["id"] == pause_id)
        return letzter_block_vor(bloecke[:stelle]), bloecke[stelle]["unterbricht"]

    def _spaetere_feste_pausen(self, richter_id: int, vorher: dict[int, datetime.datetime]) -> str:
        """Nach einem Umzug: welche festen Pausen des Richters dadurch später beginnen und warum (UX-Test 12/2026).
        `vorher`: Eintrags-ID -> Beginn davor."""
        saetze = ""
        for block in self._bloecke(richter_id):
            fest = feste_pausenzeit(block) if block["typ"] == "pause" else None
            beginn = block["start"].strftime("%H:%M")
            if fest and beginn > fest and block["start"] > vorher.get(block["id"], block["start"]):
                weil = _weil(beginn, fest, *self._laeuft_davor(richter_id, block["id"]))
                saetze += (f" Die „{block['bezeichnung'] or 'Pause'}“ dort beginnt erst um {beginn} statt {fest} Uhr"
                           f"{weil}.")
        return saetze

    def _bloecke(self, richter_id: int, ohne_eintrag_id: int | None = None) -> list[dict]:
        return next(spur["bloecke"] for spur in berechne_zeitplan_bloecke(self.conn, ohne_eintrag_id=ohne_eintrag_id)
                    if spur["richter_id"] == richter_id)

    def _eintrag_bearbeiten(self, liste: _BlockListe | None) -> None:
        eintrag_id = liste.gewaehlter_eintrag() if liste is not None else None
        if eintrag_id is None:
            self._keine_auswahl_melden()
            return
        try:
            eintrag = zeitplan_eintrag(self.conn, eintrag_id)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        if eintrag is None:
            return

        hinweis = ("", "")
        try:
            if eintrag["typ"] == "pause":
                hinweis = self._pause_bearbeiten(eintrag)
                if hinweis is None:
                    return
            else:
                neue_dauer, ok = QInputDialog.getInt(
                    self, "Prüfungsblock bearbeiten", "Dauer je Teilnehmer (Minuten):",
                    value=eintrag["dauer_minuten"], minValue=1, maxValue=240,
                )
                if not ok:
                    return
                with self._schritt(f"Ändern von {self._eintrag_name(eintrag_id)}", eintrag_id):
                    aktualisiere_zeitplan_eintrag(self.conn, eintrag_id, dauer_minuten=neue_dauer)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self._nach_aenderung(eintrag_id)
        self._spalte_zeigen(liste.richter_id)
        if hinweis[1]:
            QMessageBox.information(self, *hinweis)

    def _eintrag_entfernen(self, liste: _BlockListe | None) -> None:
        eintrag_id = liste.gewaehlter_eintrag() if liste is not None else None
        if eintrag_id is None:
            self._keine_auswahl_melden()
            return
        # Rückfrage wie bei „Richter löschen“ - ein ganzer Prüfungsblock verschwand sonst mit
        # einem Klick (Abdeckungstests 01.11.2026, Marcos Entscheidung). Genannt wird immer der ganze Block,
        # auch wenn die Zeile eines Teams gewählt ist: entfernt wird nie ein einzelnes Team.
        kopf = next(liste.item(i) for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == eintrag_id)
        bezeichnung = kopf.text().splitlines()[0] if kopf.text() else "Eintrag"
        if not _ja_nein(self, "Eintrag entfernen", f"„{bezeichnung}“ aus dem Zeitplan entfernen?"):
            return
        mit_tastatur = self.entfernen_btn.hasFocus()
        try:
            name = self._eintrag_name(eintrag_id)
            with self._schritt(f"Entfernen von {name}", eintrag_id):
                loesche_zeitplan_eintrag(self.conn, eintrag_id)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self._nach_aenderung(None)
        self.fuss.melden(f"{name} entfernt.", rueckgaengig=self._gerade_gemerkt)
        # Die Knopfleiste ist jetzt weg; die Tastatur bleibt in der Spalte.
        spalte = next((lw for lw in self._listen if lw.richter_id == liste.richter_id), None)
        if mit_tastatur and spalte is not None:
            QTimer.singleShot(0, spalte, spalte.setFocus)

    # --- Export --------------------------------------------------------------

    def _pdf_exportieren(self) -> None:
        if not self._start_uebernehmen(still=False):  # Teil 4 Nr. 3: zur eingetippten Startzeit
            return
        _zeitplan_pdf_exportieren(self, self.conn, self._ablageort, self.status_label)
