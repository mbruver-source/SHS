"""
Zellen, Delegates und Tabelle der Ergebniserfassung (seit 11.11.2026 aus desktop_ergebnis.py
ausgelagert): Punkte-, Disqualifiziert- und Abbruch-Zellen, ihre Delegates, das Punktefeld
und die Tabelle. Die Ansicht selbst (ErgebnisTab) steht in desktop_ergebnis.py. Bewusst KEIN
`import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

from math import ceil
from typing import TYPE_CHECKING

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QPainter,
    QPen,
    QPolygonF,
    QKeySequence,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionComboBox,
    QStylePainter,
    QTableWidget,
    QTableWidgetItem,
)

from shs_core import (
    ALLE_ABBRUCH_CODES,
    DQ_GRUENDE,
    TEILBEWERTUNG_ZUSATZ,
    abbruch_code,
    abbruch_eintrag,
    abbruch_gruende,
    abbruch_listentext,
    dq_code,
    dq_eintrag,
)
from db_verbindung import NOTIZ_MAX
from desktop_bausteine import enter_loest_knopf_aus
from desktop_darstellung import (
    GRUNDSCHRIFT_PT,
    _farbe,
    zeilen_kompakt,
    ziffern_gleich_breit,
)
from desktop_gemeinsam import (
    _ERGEBNIS_SPALTEN_JE_DISZIPLIN,
    _STATUS_SPALTE,
)

if TYPE_CHECKING:  # nur für die Typangabe; ein echter Import wäre ein Importkreis
    from desktop_ergebnis import ErgebnisTab

# Höchstpunktzahlen je Disziplin (entsprechen den CHECK-Constraints in db.py). UX-Test
# 02.10.2026, U5: das Punktefeld ließ "65" als Zwischenstand beim Tippen zu - solche
# Werte werden deshalb sofort rot markiert und beim Speichern im Klartext abgelehnt, statt
# erst an der Datenbank mit "CHECK constraint failed" zu scheitern.


def unlesbar(text: str) -> bool:
    """Ist die Eingabe keine ganze Zahl („45,“)? Unabhängig von der Spracheinstellung des Systems, die sonst "," als
    Tausender-Trennzeichen annimmt (CI-Befund 03.10.2026). Leer gilt als „noch nicht eingetragen“."""
    zahl = text.strip()
    return bool(text) and not (zahl.isascii() and zahl.isdigit())


# Hund und Prüfung sind ausgeblendet: Die Namenszelle zeigt sie in ihrer zweiten Zeile.
NR_SPALTE, NAME_SPALTE, HUND_SPALTE, PRUEFUNG_SPALTE = range(4)
# Spalten der Ergebnistabelle, deren Sortierschlüssel nur aus den Stammdaten kommt.
_SORTIERSPALTEN_AUS_STAMMDATEN = (NR_SPALTE, NAME_SPALTE, HUND_SPALTE, PRUEFUNG_SPALTE)

# --- Ergebniserfassung ohne Widget je Zelle (offene Punkte O8, 19.10.2026) -------------
# Die Zellen sind QTableWidgetItems, gezeichnet von zwei Delegates; ein Eingabefeld entsteht
# nur beim Bearbeiten. Ein Widget je Zelle war bei 1000 Teilnehmern zu langsam (Lasttest).

_PUNKTESPALTEN = frozenset(c for paar in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.values() for c in paar)
# Rollen der Punktezellen, gesetzt von ErgebnisTab._aktualisiere_zeilenstatus.
_ZU_HOCH_ROLLE = Qt.UserRole + 1
_UNGESPEICHERT_ROLLE = Qt.UserRole + 2
# B20 (Marco 05.12.2026): Notiztext der Disziplin an der Suche-Zelle (leer/None = keine Notiz);
# _PunkteDelegate malt daraus das Notiz-Symbol. Eine Data-Rolle statt setIcon, damit das Symbol
# in jedem Design aus den aktuellen Farben entsteht.
_NOTIZ_ROLLE = Qt.UserRole + 3
# Eingabe, die keine ganze Zahl ist („45,“); die Zelle zeigt sie statt ihres Werts (Marco 24.12.2026).
_UNLESBAR_ROLLE = Qt.UserRole + 4

# --- Gemeinsames Zeichnen („Schiefer und Signal“, 23.12.2026) ---------------------------------

#: Platz neben dem Text einer Status-Zelle: Rand, Symbol und Abstand.
STATUS_RAND = 38


def halbfett(schrift: QFont) -> QFont:
    neu = QFont(schrift)
    neu.setWeight(QFont.DemiBold)
    return neu


def kleine_schrift(schrift: QFont) -> QFont:
    """Schrift für Kopf, zweite Zeile und Gründe: etwas kleiner als `schrift`, aber nie unter 11 pt."""
    neu = QFont(schrift)
    pt = schrift.pointSizeF()
    neu.setPointSizeF(max(min(GRUNDSCHRIFT_PT, pt), pt * 0.93))
    return neu


def zeilenhoehe(schrift: QFont) -> int:
    """Höhe einer Tabellenzeile: zwei Textzeilen, knapp gesetzt. „Kompakt“ spart hier wenig: Noch enger liefen
    Unterlängen und Umlautpunkte ineinander."""
    return round((1.8 if zeilen_kompakt() else 1.92) * QFontMetrics(schrift).height())


class _Schriften:
    """Die Schriften der gemalten Zellen zu einer Tabellenschrift, je als Paar (Schrift, Maße)."""

    def __init__(self, schrift: QFont):
        normal = QFont(schrift)  # Kopie: option.font gehört dem Zeichenvorgang
        fett, klein, ziffern = halbfett(normal), kleine_schrift(normal), ziffern_gleich_breit(halbfett(normal))
        self.normal, self.fett, self.klein, self.ziffern = ((s, QFontMetrics(s)) for s in (normal, fett, klein, ziffern))
        self.feld_hoehe = self.normal[1].height() + 7


_zuletzt: _Schriften | None = None


def _schriften(schrift: QFont) -> _Schriften:
    """Gemerkt statt je Zelle neu gebaut (Messung 23.12.2026); alle Zellen der Tabelle haben dieselbe Schrift."""
    global _zuletzt
    if _zuletzt is None or _zuletzt.normal[0] != schrift:
        _zuletzt = _Schriften(schrift)
    return _zuletzt


def feld_in(zelle: QRect, schrift: QFont) -> QRect:
    """Rechteck des Eingabefelds, mittig und etwas kleiner als seine Zelle."""
    return _feld(zelle, _schriften(schrift))


def _feld(zelle: QRect, schriften: _Schriften) -> QRect:
    hoehe = min(schriften.feld_hoehe, zelle.height() - 6)
    return QRect(zelle.left() + 3, zelle.top() + (zelle.height() - hoehe) // 2, zelle.width() - 8, hoehe)


def _ist_ungespeichert(index) -> bool:
    """True, wenn _zeilenstatus_setzen die Zeile als ungespeichert gefärbt hat."""
    hintergrund = index.data(Qt.BackgroundRole)
    return isinstance(hintergrund, QBrush) and hintergrund.color() == _farbe("ungespeichert_bg")


def _grund_malen(painter: QPainter, zelle: QRect, index) -> bool:
    """Malt Fläche und Trennlinie; liefert, ob die Zeile ungespeichert ist."""
    ungespeichert = _ist_ungespeichert(index)
    painter.fillRect(zelle, _farbe("ungespeichert_bg" if ungespeichert else "zeile_bg"))
    painter.fillRect(zelle.left(), zelle.bottom(), zelle.width(), 1, _farbe("TRENNER"))
    return ungespeichert


def _feld_malen(painter: QPainter, feld: QRect, stift, fuellung) -> None:
    painter.setPen(stift)
    painter.setBrush(fuellung)
    painter.drawRoundedRect(QRectF(feld).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)


_LINKS_MITTIG = int(Qt.AlignLeft | Qt.AlignVCenter)


def textbreite(masse: QFontMetrics, text: str) -> int:
    """Kleinste ganze Breite, bei der elidedText den Text nicht kürzt. horizontalAdvance rundet auch ab; unter
    Windows sind Zeichen Bruchteile von Pixeln breit, dort fehlte so oft ein Pixel und „…“ stand trotzdem da."""
    return ceil(QFontMetricsF(masse).horizontalAdvance(text))


def _text_malen(painter: QPainter, r: QRect, text: str, schrift: tuple[QFont, QFontMetrics], farbe,
                wo: int = _LINKS_MITTIG) -> None:
    painter.setFont(schrift[0])
    painter.setPen(farbe)
    painter.drawText(r, wo, schrift[1].elidedText(text, Qt.ElideRight, r.width()))


def zweite_zeile(hund: str, pruefung: str, masse: QFontMetrics, breite: int) -> str:
    """„Hund · Prüfung“; wird es eng, kürzt der Hundename, die Prüfung samt Leistungsklasse bleibt lesbar."""
    rest = f" · {pruefung}"
    platz = breite - textbreite(masse, rest)
    return masse.elidedText(hund, Qt.ElideRight, max(platz, textbreite(masse, "M…"))) + rest


class _InfoDelegate(QStyledItemDelegate):
    """Zeichnet die Zellen ohne Eingabe: Startnummer, Name mit Hund und Prüfung in der zweiten Zeile und den
    Status."""

    def paint(self, painter, option, index):  # noqa: N802
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        ungespeichert = _grund_malen(painter, option.rect, index)
        r, spalte, text = option.rect, index.column(), index.data() or ""
        schriften, tinte = _schriften(option.font), _farbe("TEXT")
        if spalte == NR_SPALTE:
            if ungespeichert:  # im dunklen Design ist die Fläche gedämpft, der Streifen nicht
                painter.fillRect(QRect(r.left(), r.top(), 5, r.height()), _farbe("FOKUS_DUNKEL"))
            _text_malen(painter, r.adjusted(10, 0, -2, 0), text or "–", schriften.ziffern, tinte)
        elif spalte == NAME_SPALTE:
            hund, pruefung = (index.sibling(index.row(), s).data() or "" for s in (HUND_SPALTE, PRUEFUNG_SPALTE))
            unten = zweite_zeile(hund, pruefung, schriften.klein[1], r.width() - 8)
            if zeilen_kompakt():  # jede Zeile in voller Schrifthöhe, sonst schnitte Qt Unterlängen ab
                hoehen = schriften.fett[1].height(), schriften.klein[1].height()
                erste = QRect(r.left() + 4, r.top() - 1, r.width() - 8, hoehen[0])
                zweite = QRect(r.left() + 4, r.bottom() + 1 - hoehen[1], r.width() - 8, hoehen[1])
            else:
                mitte = r.center().y()
                erste = QRect(r.left() + 4, r.top() + 2, r.width() - 8, mitte - r.top() - 1)
                zweite = QRect(r.left() + 4, mitte, r.width() - 8, r.bottom() - mitte - 2)
            _text_malen(painter, erste, text, schriften.fett, tinte)
            _text_malen(painter, zweite, unten, schriften.klein, tinte)
        elif spalte == _STATUS_SPALTE:
            self._status_malen(painter, r.adjusted(6, 0, -4, 0), schriften, index, text, ungespeichert)
        else:
            _text_malen(painter, r.adjusted(4, 0, -4, 0), text, schriften.normal, tinte)
        if option.state & QStyle.State_HasFocus:
            painter.setPen(QPen(_farbe("LINK"), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(r.adjusted(1, 1, -1, -1))
        painter.restore()

    @staticmethod
    def _status_malen(painter, r: QRect, schriften: _Schriften, index, text: str, ungespeichert: bool) -> None:
        zeichen = index.data(Qt.DecorationRole)
        if zeichen is None or zeichen.isNull():  # „offen“, „2 Felder fehlen“: Schild statt Symbol
            if text:
                masse = schriften.normal[1]
                breite, hoehe = min(masse.horizontalAdvance(text) + 20, r.width()), masse.height() + 4
                schild = QRect(r.left(), r.center().y() - hoehe // 2, breite, hoehe)
                painter.setPen(QPen(_farbe("TRENNER"), 1))
                painter.setBrush(_farbe("HINTERGRUND"))
                painter.drawRoundedRect(QRectF(schild).adjusted(0.5, 0.5, -0.5, -0.5), hoehe / 2, hoehe / 2)
                _text_malen(painter, schild.adjusted(10, 0, -8, 0), text, schriften.normal, _farbe("TEXT"))
            return
        zeichen.paint(painter, QRect(r.left(), r.center().y() - 8, 17, 17))
        farbe = index.data(Qt.ForegroundRole)
        _text_malen(painter, r.adjusted(22, 0, 0, 0), text, schriften.fett if ungespeichert else schriften.normal,
                    farbe.color() if isinstance(farbe, QBrush) else _farbe("TEXT"))

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        rand = STATUS_RAND if index.column() == _STATUS_SPALTE else 14
        breite = QFontMetrics(halbfett(option.font)).horizontalAdvance(index.data() or "") + rand
        return QSize(breite, zeilenhoehe(option.font))


def _notiz_symbol_rechteck(zelle: QRect) -> QRect:
    """Fläche des Notiz-Symbols oben rechts in einer Suche-Zelle (Malen und Doppelklick)."""
    groesse = max(8, min(12, zelle.height() // 2 - 2))
    return QRect(zelle.right() - groesse - 4, zelle.top() + 4, groesse, groesse)


def _notiz_symbol_malen(painter: QPainter, rechteck: QRect, farbe) -> None:
    """Kleines Blatt mit Eselsohr und zwei Zeilen, in `farbe` (Textfarbe des Designs, damit es
    auf hellem wie dunklem Grund sichtbar ist) - gezeichnet, ohne zusätzliche Symboldatei."""
    r = QRectF(rechteck).adjusted(0.5, 0.5, -0.5, -0.5)
    ecke = r.width() * 0.35
    blatt = QPolygonF([
        r.topLeft(), QPointF(r.right() - ecke, r.top()), QPointF(r.right(), r.top() + ecke),
        r.bottomRight(), r.bottomLeft(),
    ])
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(farbe, 1))
    painter.setBrush(Qt.NoBrush)
    painter.drawPolygon(blatt)
    for anteil in (0.5, 0.75):
        y = r.top() + r.height() * anteil
        painter.drawLine(QPointF(r.left() + 2, y), QPointF(r.right() - 2, y))
    painter.restore()


class _NotizDialog(QDialog):
    """Notiz zum Bewertungsbogen einer Disziplin ansehen/bearbeiten (B20): höchstens NOTIZ_MAX
    Zeichen - längere Eingaben (auch eingefügte) werden abgeschnitten, ein Zähler zeigt den Stand.
    Leer lassen löscht die Notiz."""

    def __init__(self, parent, titel: str, text: str):
        super().__init__(parent)
        self.setWindowTitle(titel)
        self.feld = QPlainTextEdit()
        self.feld.setPlainText((text or "")[:NOTIZ_MAX])
        self.zaehler = QLabel()
        self.feld.textChanged.connect(self._begrenzen)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("OK")
        knoepfe.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.feld)
        layout.addWidget(self.zaehler)
        layout.addWidget(knoepfe)
        self.resize(420, 240)
        self._zaehler_setzen()
        self.feld.moveCursor(QTextCursor.End)
        knoepfe.button(QDialogButtonBox.Ok).setDefault(True)
        enter_loest_knopf_aus(self)  # im Notizfeld fügt Enter weiter eine Zeile ein

    def _begrenzen(self) -> None:
        text = self.feld.toPlainText()
        if len(text) > NOTIZ_MAX:
            cursor = self.feld.textCursor()
            position = min(cursor.position(), NOTIZ_MAX)
            self.feld.blockSignals(True)
            self.feld.setPlainText(text[:NOTIZ_MAX])
            self.feld.blockSignals(False)
            cursor = self.feld.textCursor()
            cursor.setPosition(position)
            self.feld.setTextCursor(cursor)
        self._zaehler_setzen()

    def _zaehler_setzen(self) -> None:
        self.zaehler.setText(f"{len(self.feld.toPlainText())} / {NOTIZ_MAX} Zeichen")

    def text(self) -> str:
        return self.feld.toPlainText()


def _info_item(text: str) -> QTableWidgetItem:
    """Nur-Anzeige-Zelle (Start-Nr., Name, Hund, Prüfung, Status, „–“)."""
    item = QTableWidgetItem(text)
    item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
    return item


class _PunkteItem(QTableWidgetItem):
    """Punktezelle: der Text ist der eingetragene Wert ("" = noch nicht eingetragen).
    Gesperrt (Disqualifiziert/Abbruch) über das Flag ItemIsEnabled - isEnabled/setEnabled
    wie beim früheren Eingabefeld, damit die Zeilenlogik unverändert bleibt."""

    def __init__(self, text: str = ""):
        super().__init__(text)
        self.setTextAlignment(Qt.AlignCenter)
        self.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsEditable)

    def isEnabled(self) -> bool:  # noqa: N802 - wie QWidget
        return bool(self.flags() & Qt.ItemIsEnabled)

    def setEnabled(self, an: bool) -> None:  # noqa: N802
        flags = self.flags()
        self.setFlags(flags | Qt.ItemIsEnabled if an else flags & ~Qt.ItemIsEnabled)


#: R7 (Marco 01.11.2026): Abbruch aus Daten vor R7, ohne Grund - verhält sich wie bisher
#: (Punkte gesperrt, keine Teilbewertung) und wird in der Auswahlliste nur dann angeboten.
_ABBRUCH_OHNE_GRUND = "ohne_grund"

#: PO5 (Marco 15.12.2026): Disqualifiziert ohne Grund - anders als beim Abbruch immer wählbar.
_DQ_OHNE_GRUND = "ohne_grund"

#: B9e (UX-Test 12/2026): Kurzform des DQ-Grunds für die Zelle der Ergebniserfassung, wenn der Listentext
#: (PO-Wortlaut, A6) nicht in die Spalte passt - statt „Sozialverträglichk…“. Auswahlliste und Tooltip
#: nennen weiter den vollen Wortlaut; die Spalte ist mindestens so breit wie die längste Kurzform.
DQ_KURZTEXTE: dict[str, str] = {
    "sozialvertraeglichkeit": "Sozialverträglichkeit",
    "fehlverhalten_hf": "Unsportliches Verhalten",
}

#: Build 1.0.66 (Marco 16.12.2026): noch kürzere Form, wenn auch DQ_KURZTEXTE nicht passt (bei 1400 px fehlten
#: sonst rund 50 px für die Köpfe der Punktespalten).
DQ_KURZTEXTE_ENG: dict[str, str] = {
    "fehlverhalten_hf": "Unsportlich",
}

#: Build 1.0.66 (Marco 16.12.2026): Kurzform des Abbruchgrunds, wenn auch der Grund ohne „(Teilbewertung)“
#: nicht passt - sonst waren bei 1400 px die Köpfe der Punktespalten unlesbar. Liste und Tooltip nennen
#: weiter den vollen Wortlaut.
ABBRUCH_KURZTEXTE: dict[str, str] = {
    "fehlverhalten": "Fehlverhalten",
}

#: Marco 24.12.2026: Statt zweimal „Verletz…“ steht vorn, wer verletzt ist; auch mit „…“ am Ende sind die beiden
#: dann zu unterscheiden. Nur beim Zeichnen: Die Spaltenmaße halten weiter Platz für den vollen Text frei,
#: solange es geht.
ABBRUCH_KURZTEXTE_ENG: dict[str, str] = {
    "verletzung_hund": "Hund verletzt",
    "verletzung_hf": "HF verletzt",
}

#: So viel davon passt immer in die Spalte (desktop_ergebnis_aufbau), sonst stünde beide Male „H…“ da.
ABBRUCH_MINDESTENS = ("Hu…", "HF…")


def _abbruch_bezeichnung(grund: str | None) -> str:
    if not grund:
        return ""
    if grund == _ABBRUCH_OHNE_GRUND:
        return "Abbruch"
    return abbruch_listentext(grund) or grund


def _abbruch_grund_aus_db(ergebnis: dict) -> str | None:
    """Grund wie in der Tabelle: None (kein Abbruch), Code aus ALLE_ABBRUCH_CODES (über
    shs_core.abbruch_code, auch „fehlverhalten“ der neuen PO) oder _ABBRUCH_OHNE_GRUND für einen
    Abbruch ohne (gültigen) Grund."""
    if not ergebnis.get("abbruch"):
        return None
    return abbruch_code(ergebnis) or _ABBRUCH_OHNE_GRUND


def _dq_bezeichnung(grund: str | None) -> str:
    if not grund:
        return ""
    if grund in DQ_GRUENDE:
        return DQ_GRUENDE[grund][0]
    return "ja"


def _dq_grund_aus_db(ergebnis: dict) -> str | None:
    """PO5: None (nicht disqualifiziert), Code aus DQ_GRUENDE oder _DQ_OHNE_GRUND."""
    if not ergebnis.get("disqualifiziert"):
        return None
    return dq_code(ergebnis) or _DQ_OHNE_GRUND


class _GrundItem(QTableWidgetItem):
    """Zelle mit Auswahlliste für einen Status mit Grund (Abbruch seit R7, Disqualifiziert seit
    PO5): leer, „ohne Grund“ oder ein Code. isChecked/setChecked wie bei einem Häkchen:
    irgendein Wert gesetzt bzw. „ohne Grund“ setzen/entfernen."""

    OHNE_GRUND = "ohne_grund"

    def __init__(self, grund: str | None, neue_po: bool = False):
        super().__init__("")
        self.neue_po = neue_po
        self.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled | Qt.ItemIsEditable)
        self.setTextAlignment(Qt.AlignCenter)
        self.setGrund(grund)

    def bezeichnung(self, grund: str | None) -> str:
        raise NotImplementedError

    def tooltip(self, grund: str | None) -> str:
        raise NotImplementedError

    def grund(self) -> str | None:
        return self.data(Qt.UserRole) or None

    def setGrund(self, grund: str | None) -> None:  # noqa: N802
        self.setData(Qt.UserRole, grund or "")
        self.setText(self.bezeichnung(grund))
        # UX-Test 03.11.2026, X5: voller Grund als Tooltip (die Spalte kann ihn abschneiden),
        # bei leerer Zelle der Hinweis, dass sich hier eine Auswahl öffnet.
        self.setToolTip(self.tooltip(grund))

    def isChecked(self) -> bool:  # noqa: N802
        return self.grund() is not None

    def setChecked(self, an: bool) -> None:  # noqa: N802
        if not an:
            self.setGrund(None)
        elif self.grund() is None:
            self.setGrund(self.OHNE_GRUND)


class _AbbruchItem(_GrundItem):
    """Abbruch-Zelle (R7, Marco 01.11.2026): leer oder ein Grund aus shs_core.abbruch_gruende
    (PO4: ab der neuen PO mit „Fehlverhalten“ und den Einträgen laut neuer PO), gewählt über
    eine Auswahlliste (_AbbruchDelegate)."""

    OHNE_GRUND = _ABBRUCH_OHNE_GRUND

    def bezeichnung(self, grund: str | None) -> str:
        return _abbruch_bezeichnung(grund)

    def tooltip(self, grund: str | None) -> str:
        if grund in ALLE_ABBRUCH_CODES:
            eintrag = abbruch_eintrag(grund, self.neue_po)
            if grund.startswith("verletzung") and "Verletzung" not in eintrag:
                # Die neue PO nennt es „Krankheit“; der gewählte Grund muss trotzdem ganz zu lesen sein.
                return f"{self.bezeichnung(grund)}: {eintrag}"
            return eintrag
        return "Abbruch ohne Grund" if grund else "Klicken: Abbruch mit Grund auswählen"


class _DqItem(_GrundItem):
    """Disqualifiziert-Zelle (PO5, Marco 15.12.2026; vorher ein Häkchen): leer, „ja“ (ohne
    Grund) oder ein Grund aus DQ_GRUENDE, gewählt über eine Auswahlliste (_DqDelegate)."""

    OHNE_GRUND = _DQ_OHNE_GRUND

    def bezeichnung(self, grund: str | None) -> str:
        return _dq_bezeichnung(grund)

    def tooltip(self, grund: str | None) -> str:
        if grund in DQ_GRUENDE:
            # Eintrag im Wortlaut der PO, die am Prüfungsdatum gilt (QS-Befund 15.12.2026).
            return dq_eintrag(grund, self.neue_po)
        return "Disqualifiziert ohne Grund" if grund else "Klicken: Disqualifikation (mit Grund) auswählen"


class _AbbruchAuswahl(QComboBox):
    """Auswahlliste des Abbruchgrunds (R7, Verifikation Befund 2): Im zugeklappten Feld
    blättern Pfeiltasten, Bild-Tasten, Buchstaben und das Mausrad NICHT durch die Gründe -
    sonst würde jede Zwischenstufe sofort übernommen. Sie klappen die Liste auf; übernommen
    wird erst die Wahl in der Liste (Klick oder Enter). Zugeklappt zeigt es wie die Zelle eine Kurzform, wenn der
    Text nicht hineinpasst; die Liste ist so breit wie ihr längster Eintrag (UX-Test 24.12.2026: „Unsportli“)."""

    #: Rahmen, Abstand links und Pfeil; gehört zum Stylesheet in schrift_setzen.
    NEBEN_TEXT = 2 + 5 + 16

    def __init__(self, parent=None, name: str = "Abbruchgrund", passende_form=lambda _code, text, _masse, _breite: text):
        super().__init__(parent)
        self.setAccessibleName(name)  # entsteht nur beim Bearbeiten der Zelle, ohne Beschriftung
        self._passende_form = passende_form
        self.currentIndexChanged.connect(self._tooltip_setzen)
        self.view().installEventFilter(self)

    def _tooltip_setzen(self, i: int) -> None:
        """Der volle Text und, wenn er anders lautet („Verletzung Hund“), die Erklärung dazu."""
        text, erklaerung = self.itemText(i), self.itemData(i, Qt.ToolTipRole) or ""
        self.setToolTip(erklaerung if text in erklaerung else f"{text}\n{erklaerung}".strip())

    def schrift_setzen(self, pt: float) -> None:
        """Schrift und Abstände der Zelle; mit denen der übrigen Auswahlfelder passte „Unsportlich“ nicht hinein."""
        self.setStyleSheet(f"QComboBox {{ padding: 0px 0px 0px 5px; font-size: {pt:.2f}pt; }}"
                           " QComboBox::drop-down { width: 16px; }")
        self.ensurePolished()

    def textplatz(self) -> int:
        return self.width() - self.NEBEN_TEXT

    def sichtbarer_text(self) -> str:
        masse = QFontMetrics(self.font())
        text = self._passende_form(self.currentData() or "", self.currentText(), masse, self.textplatz())
        return masse.elidedText(text, Qt.ElideRight, self.textplatz())

    def paintEvent(self, _event):  # noqa: N802
        p = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        option.currentText = ""
        p.drawComplexControl(QStyle.CC_ComboBox, option)
        p.setPen(_farbe("TEXT"))
        p.drawText(QRect(6, 0, self.textplatz() + 2, self.height()), _LINKS_MITTIG, self.sichtbarer_text())

    def showPopup(self):  # noqa: N802
        liste = self.view()
        liste.setMinimumWidth(liste.sizeHintForColumn(0) + 2 * liste.frameWidth() + 24)
        super().showPopup()

    def keyPressEvent(self, event):  # noqa: N802
        # Durchreichen: Übernehmen/Abbrechen/Weiterspringen, reine Umschalt-/Strg-/Alt-Tasten
        # und Kürzel mit Strg/Alt (z. B. Strg+S, Umschalt+Tab) - Vor-Build-Verifikation 1.0.55,
        # Befund 4. Alt+Pfeil runter klappt die Liste wie gewohnt über Qt selbst auf.
        if (event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab,
                            Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr)
                or event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)):
            super().keyPressEvent(event)
            return
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self._zuruecknehmen()
            return
        self.showPopup()

    def eventFilter(self, ziel, event):  # noqa: N802
        """Ein Mausklick klappt die Liste gleich auf: Entf muss auch dort wirken (UX-Test 24.12.2026)."""
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self._zuruecknehmen()
            return True
        return super().eventFilter(ziel, event)

    def _zuruecknehmen(self) -> None:
        """Entf und Rücktaste wie in der Zelle: wählt den ersten Eintrag („kein Abbruch“)."""
        self.hidePopup()
        self.setCurrentIndex(0)
        self.activated.emit(0)

    def wheelEvent(self, event):  # noqa: N802
        event.ignore()


class _AbbruchDelegate(QStyledItemDelegate):
    """Auswahlliste für den Abbruchgrund (R7). Sie klappt beim Öffnen gleich auf; die Wahl
    in der Liste gilt sofort (wie ein Häkchen)."""

    # Platz neben dem Text in Pixeln: Zellrand (feld_in), Abstand links, Pfeil rechts. Die Spaltenmaße
    # (desktop_ergebnis_aufbau) rechnen damit.
    TEXT_LINKS = 8
    TEXT_RECHTS = 20
    PLATZ_NEBEN_TEXT = 8 + TEXT_LINKS + TEXT_RECHTS

    def paint(self, painter, option, index):  # noqa: N802
        """Ohne Wert nur ein Strich mit Pfeil, damit die Spalte ruhig bleibt; mit Wert ein umrandetes Feld mit
        dem Grund (UX-Test 03.11.2026, X5: erkennbar als Auswahl)."""
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        _grund_malen(painter, option.rect, index)
        schriften = _schriften(option.font)
        feld = _feld(option.rect, schriften)
        text, fokus = index.data() or "", bool(option.state & QStyle.State_HasFocus)
        if text or fokus:
            _feld_malen(painter, feld, QPen(_farbe("LINK"), 2) if fokus else QPen(_farbe("RAND"), 1), _farbe("FLAECHE"))
        x, y = feld.right() - 10, feld.center().y() + 1
        painter.setPen(QPen(_farbe("TEXT"), 1.6))
        painter.setBrush(Qt.NoBrush)
        painter.drawPolyline(QPolygonF([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)]))
        platz = feld.adjusted(self.TEXT_LINKS, 0, -self.TEXT_RECHTS, 0)
        schrift = schriften.klein
        text = self.passende_form(index.data(Qt.UserRole) or "", text, schrift[1], platz.width())
        _text_malen(painter, platz, text or "–", schrift, _farbe("TEXT"))
        painter.restore()

    def passende_form(self, code: str, text: str, masse: QFontMetrics, breite: int) -> str:
        """B9e (UX-Test 12/2026): Kurzform statt „Sozialverträglichk…“; die erste, die passt. Passt keine, die
        kürzeste, beim Zeichnen dann mit „…“ (T3); der Tooltip nennt den Grund vollständig."""
        eng = [ABBRUCH_KURZTEXTE_ENG[code]] if code in ABBRUCH_KURZTEXTE_ENG else []
        for kurz in (*self.kurzformen(code, text), *eng) if text else ():
            if textbreite(masse, text) <= breite:
                break
            text = kurz
        return text

    def updateEditorGeometry(self, editor, option, index):  # noqa: N802
        editor.setGeometry(feld_in(option.rect, option.font))

    #: Barrierefreier Name der Auswahlliste.
    AUSWAHL_NAME = "Abbruchgrund"

    def __init__(self, parent=None, neue_po=lambda: False):
        super().__init__(parent)
        # PO4: liefert, ob für den geöffneten Termin die neue PO gilt (Auswahl der Gründe).
        self._neue_po = neue_po

    def kurzformen(self, code: str, text: str) -> list[str]:
        """Kürzere Beschriftungen der Zelle, längste zuerst, wenn der Listentext `text` nicht hineinpasst. Beim
        Abbruch der Grund ohne „(Teilbewertung)“ (A6): mit dem Zusatz war die Spalte bei 1280 px und „Sehr groß“
        so breit, dass die Tabelle querscrollte; danach ABBRUCH_KURZTEXTE (Build 1.0.66). Der Tooltip nennt den
        Eintrag vollständig."""
        formen = []
        ohne_zusatz = text.removesuffix(TEILBEWERTUNG_ZUSATZ)
        if ohne_zusatz != text:
            formen.append(ohne_zusatz)
        if code in ABBRUCH_KURZTEXTE:
            formen.append(ABBRUCH_KURZTEXTE[code])
        return formen

    def eintraege(self, aktuell: str) -> list[tuple[str, str, str | None]]:
        """(Text, Code, Tooltip) der Auswahlliste; `aktuell` ist der Wert der Zelle."""
        neue_po = self._neue_po()
        liste: list[tuple[str, str, str | None]] = [("kein Abbruch", "", None)]
        liste += [(text, code, abbruch_eintrag(code, neue_po)) for code, (text, _) in abbruch_gruende(neue_po).items()]
        if aktuell == _ABBRUCH_OHNE_GRUND:
            liste.append(("Abbruch (ohne Grund)", _ABBRUCH_OHNE_GRUND, None))
        elif aktuell in ALLE_ABBRUCH_CODES and aktuell not in abbruch_gruende(neue_po):
            # Gespeicherter Grund der neuen PO, obwohl das Datum inzwischen davor liegt: bleibt wählbar.
            liste.append((abbruch_listentext(aktuell), aktuell, abbruch_eintrag(aktuell, neue_po)))
        return liste

    def createEditor(self, parent, option, index):  # noqa: N802
        combo = _AbbruchAuswahl(parent, name=self.AUSWAHL_NAME, passende_form=self.passende_form)
        combo.schrift_setzen(kleine_schrift(option.font).pointSizeF())
        combo.zeile, combo.spalte = index.row(), index.column()
        for text, code, tooltip in self.eintraege(index.data(Qt.UserRole) or ""):
            combo.addItem(text, code)
            if tooltip:
                combo.setItemData(combo.count() - 1, tooltip, Qt.ToolTipRole)
        combo.activated.connect(lambda _i: (self.commitData.emit(combo), self.closeEditor.emit(combo)))
        # Mit Kontextobjekt: Wird das Feld vorher geschlossen, entfällt der Aufruf (Befund 5).
        QTimer.singleShot(0, combo, lambda: combo.isVisible() and combo.showPopup())
        return combo

    def setEditorData(self, editor, index):  # noqa: N802
        editor.setCurrentIndex(max(editor.findData(index.data(Qt.UserRole) or ""), 0))

    def setModelData(self, editor, model, index):  # noqa: N802
        grund = editor.currentData() or ""
        if grund == (index.data(Qt.UserRole) or ""):
            return
        tabelle = self.parent()
        item = tabelle.itemFromIndex(index) if isinstance(tabelle, QTableWidget) else None
        if isinstance(item, _GrundItem):
            item.setGrund(grund or None)  # Text und Tooltip passend zum Grund
            return
        model.setData(index, grund, Qt.UserRole)
        model.setData(index, _abbruch_bezeichnung(grund), Qt.DisplayRole)


class _DqDelegate(_AbbruchDelegate):
    """PO5 (Marco 15.12.2026): Auswahlliste für Disqualifiziert - ohne Grund oder mit einem Grund
    aus DQ_GRUENDE; gezeichnet und bedient wie die Abbruch-Auswahl."""

    AUSWAHL_NAME = "Disqualifikation"

    def __init__(self, parent=None, neue_po=lambda: False, auswaehlen=None):
        super().__init__(parent, neue_po=neue_po)
        # Übernimmt die Wahl (Zeile, DQ-Wert oder None) samt Rückfrage und Folgen für weitere Starts
        # (ErgebnisTab._dq_auswaehlen); ohne sie wird nur die Zelle gesetzt.
        self._auswaehlen = auswaehlen
        self._fragt = False

    def kurzformen(self, code: str, _text: str) -> list[str]:
        return [kurz for kurz in (DQ_KURZTEXTE.get(code), DQ_KURZTEXTE_ENG.get(code)) if kurz]

    def setModelData(self, editor, model, index):  # noqa: N802
        if self._auswaehlen is None:
            super().setModelData(editor, model, index)
            return
        neu = editor.currentData() or ""
        # _fragt: Die Rückfrage nimmt dem Feld den Fokus; Qt übernimmt es dabei ein zweites Mal.
        if self._fragt or neu == (index.data(Qt.UserRole) or ""):
            return
        self._fragt = True
        try:
            self._auswaehlen(index.row(), neu or None)
        finally:
            self._fragt = False

    def eintraege(self, aktuell: str) -> list[tuple[str, str, str | None]]:
        return ([("nicht disqualifiziert", "", None),
                 ("disqualifiziert (ohne Grund)", _DQ_OHNE_GRUND, "Disqualifiziert ohne Grund")]
                + [(text, code, dq_eintrag(code, self._neue_po())) for code, (text, _) in DQ_GRUENDE.items()])


def _ablehnungsgrund(text: str) -> str:
    """Warum `text` keine ganze Zahl ist, nach dem ersten unpassenden Zeichen (Nachtest 2, N8): Bei „4,5x“ ist das
    Komma aussagekräftig."""
    zeichen = next((z for z in text.strip() if z not in "0123456789"), "")
    if zeichen and zeichen in ",.":
        return "keine Kommazahlen"
    if zeichen.isalpha():
        return "keine Buchstaben"
    return "nur Ziffern"


class _PunkteFeld(QLineEdit):
    """Eingabefeld einer Punktezelle. Es nimmt jeden Text an: Was keine ganze Zahl ist („4,5“), bleibt rot stehen, bis
    es berichtigt oder gelöscht ist (Marco 24.12.2026). Nur ein unpassendes erstes Zeichen fällt weg, solange der
    bisherige Wert noch ganz markiert ist (Verifikation B14)."""

    #: Ein unpassendes erstes Zeichen ist weggefallen.
    zeichen_weggefallen = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        #: Zelle, zu der das Feld gehört (Hinweis am Feld, „Enter geht weiter“).
        self.zeile = self.spalte = -1
        self.schrift_pt = GRUNDSCHRIFT_PT
        self.maximum = 0
        #: Jemand wollte das Feld mit unzulässigem Wert verlassen: Rücktaste und Entf löschen ihn dann ganz. Neue
        #: Zeichen kommen dahinter, sie ersetzen den Fehler nicht und gehen nicht verloren.
        self.fest = False
        #: Der Anwender hat schon etwas eingegeben.
        self.getippt = False
        self.textEdited.connect(self._getippt_merken)
        self.textChanged.connect(self._zulaessiges_gibt_frei)

    def rahmen_setzen(self, rot: bool) -> None:
        """Roter Rahmen, solange der Wert unzulässig ist. Das allgemeine Feld-Stylesheet
        (desktop_darstellung, padding 4px 8px) ist für eine Tabellenzelle zu groß, und bei „Sehr groß“ ist die
        Programmschrift größer als die der Tabelle - die Ziffern würden abgeschnitten."""
        rahmen = f" border: 2px solid {_farbe('fehler').name()};" if rot else ""
        self.setStyleSheet(f"padding: 0px 2px; font-size: {self.schrift_pt:.2f}pt;{rahmen}")

    def unzulaessig(self) -> bool:
        """Keine ganze Zahl oder über dem Maximum."""
        text = self.text()
        return bool(text) and (unlesbar(text) or int(text) > self.maximum)

    def _getippt_merken(self, _text: str) -> None:
        self.getippt = True

    def _zulaessiges_gibt_frei(self, _text: str) -> None:
        if not self.unzulaessig():
            self.fest = False

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        """Markiert alles, auch „4,5“: Der erste Klick auf die gewählte Zelle hat das Feld schon geöffnet, Lostippen
        soll den Wert wie nach jedem Öffnen ersetzen."""
        self.selectAll()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        zeichen = event.text()
        kuerzel = event.modifiers() & (Qt.ControlModifier | Qt.AltModifier) == Qt.ControlModifier  # nicht AltGr
        if (zeichen and not kuerzel and zeichen.isprintable() and zeichen not in "0123456789"
                and self.ersetzt_noch_den_wert()):
            self.zeichen_weggefallen.emit()
            return
        super().keyPressEvent(event)

    def ersetzt_noch_den_wert(self) -> bool:
        """True, solange ein Zeichen den bisherigen Wert noch ganz ersetzen würde: noch nichts
        getippt UND das Feld leer oder ganz markiert. QS B22, K1: Mit dem Cursor hinter einer
        vorhandenen „4“ war „,5“ sonst ein harmloses erstes Zeichen, und es wurde 45 gespeichert."""
        return not self.getippt and self.selectedText() == self.text()


class _PunkteDelegate(QStyledItemDelegate):
    """Zeichnet eine Punktezelle wie ein umrandetes Eingabefeld (roter Rahmen über dem
    Maximum, leer und ohne Rahmen auf abgesetzter Fläche wenn gesperrt) und öffnet zum
    Bearbeiten ein _PunkteFeld (QLineEdit). Lostippen ersetzt den Wert.
    Enter geht ins nächste Feld derselben Zeile, nach dem letzten zurück in die Suche, nie in die
    nächste Zeile: Dort würde die nächste Startnummer gespeicherte Punkte überschreiben. Ein
    getippter unzulässiger Wert hält Enter, Tab, Pfeiltasten und Klicks in der Ansicht auf, bis er gelöscht ist
    (UX-Test 24.12.2026: Mit Tab oder Klick war die Eingabe sonst einfach weg). Stand er schon in der Zelle, geht es
    weiter; dabei geht nichts verloren."""

    #: Tasten, die das Feld verlassen.
    _VERLASSEN = (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp,
                  Qt.Key_PageDown)

    def __init__(self, tab: "ErgebnisTab"):
        super().__init__(tab.tabelle)
        self._tab = tab
        # T4: auch Escape (ohne Übernehmen) nimmt den Hinweis vom Tippen weg.
        self.closeEditor.connect(lambda *_: tab._zu_hoch_beim_tippen_ausblenden())

    def createEditor(self, parent, option, index):  # noqa: N802
        editor = _PunkteFeld(parent)
        editor.setAlignment(Qt.AlignCenter)
        editor.setMaxLength(40)
        editor.zeile, editor.spalte = index.row(), index.column()
        editor.schrift_pt = option.font.pointSizeF()
        editor.rahmen_setzen(rot=False)
        editor.setAccessibleName(self._tab.feldname(index.row(), index.column()))
        editor.maximum = self._tab._maximum_der_spalte(index.column())
        self._tab._eingabe_hinweis_ausblenden()
        self._tab._unlesbar_entfallen.clear()  # stand bis jetzt in der Statuszeile
        editor.zeichen_weggefallen.connect(lambda: self._tab._zeichen_weggefallen(editor))
        # UX-Test 2026-11, T4 (Marco 04.11.2026, C24 teilweise erledigt): ein zu hoher Wert wird
        # schon beim Tippen rot umrandet und erklärt, nicht erst nach dem Übernehmen.
        editor.textChanged.connect(lambda text: self._tab._wert_beim_tippen_pruefen(editor, text))
        return editor

    def setEditorData(self, editor, index):  # noqa: N802
        # Qt ruft das bei jeder Änderung der Zelle erneut auf, etwa wenn ein Designwechsel
        # den Hintergrund neu setzt - eine schon getippte Zahl darf das nicht überschreiben
        # (QS 19.10.2026).
        if editor.isModified():
            return
        editor.setText(index.data(_UNLESBAR_ROLLE) or index.data(Qt.EditRole) or "")
        editor.selectAll()  # Lostippen ersetzt den Wert (Marco 18.10.2026)

    def setModelData(self, editor, model, index):  # noqa: N802
        # Nach dem Übernehmen übernimmt das zu_hoch_label (X7) den Hinweis vom Tippen (T4).
        self._tab._zu_hoch_beim_tippen_ausblenden()
        text, stand = editor.text(), index.data(_UNLESBAR_ROLLE)
        if (stand or index.data(Qt.EditRole) or "") == text:
            return
        self._tab._aus_editor = True
        try:
            self._tab.punkte_setzen(index.row(), index.column(), text)
        finally:
            self._tab._aus_editor = False

    def updateEditorGeometry(self, editor, option, index):  # noqa: N802
        editor.setGeometry(feld_in(option.rect, option.font))

    def eventFilter(self, editor, event):  # noqa: N802
        # Strg+Tab gehört dem Wechsel der Ansicht (AnsichtenRahmen), nicht der Zellnavigation; die
        # Übernahme des Feldes erledigt dann hat_ungespeicherte_aenderungen.
        if (event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Tab, Qt.Key_Backtab)
                and event.modifiers() & Qt.ControlModifier):
            return False
        # Strg+Z ohne eigene Eingabe nimmt den letzten Eintrag der Tabelle zurück (Kürzel der Ansicht).
        if (event.type() == QEvent.ShortcutOverride and event.matches(QKeySequence.Undo)
                and not editor.isUndoAvailable()):
            event.ignore()
            return True
        if event.type() == QEvent.KeyPress and self._taste_im_feld(editor, event):
            return True
        if (event.type() == QEvent.FocusOut and event.reason() == Qt.MouseFocusReason
                and self._tab.tabelle.festzuhaltendes_feld() is editor
                and self._tab.klick_waechter.gilt_fuer(QApplication.focusWidget())):
            return False  # nicht übernehmen und schließen: Der Klick kommt gleich an und wird aufgehalten
        return super().eventFilter(editor, event)

    def _taste_im_feld(self, editor: _PunkteFeld, event) -> bool:
        """Enter und der unzulässige Wert, der stehen bleibt; True = Taste verbraucht."""
        taste = event.key()
        if taste == Qt.Key_Escape:
            self._tab.unlesbares_verwerfen(editor.zeile, editor.spalte)  # auch wenn sie schon in der Zelle stand
            return False
        if editor.fest:
            if taste in (Qt.Key_Backspace, Qt.Key_Delete):
                editor.clear()  # hebt `fest` auf
                return True
        if taste in self._VERLASSEN and self._tab.tabelle.festzuhaltendes_feld() is editor:
            self._tab.wert_festhalten(editor)
            return True
        if taste not in (Qt.Key_Return, Qt.Key_Enter):
            return False
        zeile, spalte = editor.zeile, editor.spalte
        self.commitData.emit(editor)
        self.closeEditor.emit(editor, QAbstractItemDelegate.NoHint)
        # Sofort, nicht über einen Timer: Eine schnell getippte nächste Zahl träfe sonst noch die alte Zelle.
        self._tab._weiter_nach(zeile, spalte)
        return True

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        ungespeichert = _grund_malen(painter, option.rect, index)
        schriften = _schriften(option.font)
        feld = _feld(option.rect, schriften)
        fokus, text, kennzeichen = bool(option.state & QStyle.State_HasFocus), index.data() or "", index.flags()
        if not kennzeichen & Qt.ItemIsEditable:  # „–“ für eine ED-fremde Disziplin
            if fokus:
                _feld_malen(painter, feld, QPen(_farbe("LINK"), 2), Qt.NoBrush)
            _text_malen(painter, option.rect.adjusted(8, 0, 0, 0), text, schriften.normal,
                        _farbe("TEXT" if ungespeichert else "TEXT_GEDAEMPFT"))
            painter.restore()
            return
        # Gesperrte Zellen (DQ/Abbruch) sind eine deutlich abgesetzte Fläche ohne Rahmen (Marco 19.10.2026).
        aktiv = bool(kennzeichen & Qt.ItemIsEnabled)
        if index.data(_ZU_HOCH_ROLLE):
            stift = QPen(_farbe("fehler"), 2)
        elif fokus:
            stift = QPen(_farbe("LINK"), 2)
        else:
            stift = QPen(_farbe("RAND"), 1) if aktiv else QPen(Qt.NoPen)
        _feld_malen(painter, feld, stift, _farbe("FLAECHE" if aktiv else "gesperrt_bg"))
        text = index.data(_UNLESBAR_ROLLE) or text
        if aktiv and text:
            # Punkte halbfett: Die Zahlen sind der eigentliche Inhalt („Schiefer und Signal“, Marco 21.11.2026).
            _text_malen(painter, feld, text, schriften.ziffern, _farbe("TEXT"), int(Qt.AlignCenter))
        painter.restore()
        if index.data(_NOTIZ_ROLLE):
            _notiz_symbol_malen(painter, _notiz_symbol_rechteck(option.rect), _farbe("TEXT"))

    def editorEvent(self, event, model, option, index):  # noqa: N802
        # B20: Doppelklick genau auf das Notiz-Symbol öffnet die Notiz statt des Punktefelds;
        # überall sonst in der Zelle bleibt der Doppelklick die Punktebearbeitung.
        if (event.type() == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton
                and index.data(_NOTIZ_ROLLE)
                and _notiz_symbol_rechteck(option.rect).contains(event.position().toPoint())):
            self._tab.notiz_bearbeiten(index.row(), index.column())
            return True
        return super().editorEvent(event, model, option, index)


class _ErgebnisTabelle(QTableWidget):
    """Tabelle der Ergebniserfassung: Tab/Umschalt+Tab springen nur durch bedienbare Zellen
    (Punkte, Disqualifiziert, Abbruch) - Suche → Anzeige → nächste Disziplin → DQ →
    Abbruch → nächste Zeile; Info-Spalten, „–“, gesperrte und ausgeblendete Zeilen werden
    übersprungen (Desktop-Prüfung 14.10.2026, Teil 3 Nr. 3)."""

    #: Setzt die Ansicht: übernimmt eine Disqualifikation (Zeile, DQ-Wert) samt Rückfrage.
    dq_auswaehlen = None
    #: Setzt die Ansicht: trägt Punkte ein (Zeile, Spalte, Text).
    punkte_setzen = None
    #: True, während offenen_editor_beenden ein Feld übernimmt - dann darf keine Rückfrage erscheinen, sonst
    #: hinge stilles Speichern (Beenden, Sitzungsende, Demo) an einer Antwort.
    uebernimmt_offenes_feld = False
    #: Zelle, die beim Drücken der linken Maustaste schon gewählt war.
    _klick_auf_gewaehlte = None
    #: Ein Eingabefeld ist zu, egal auf welchem Weg (der Hinweis am Feld verschwindet dann).
    feld_geschlossen = Signal()

    def closeEditor(self, editor, hinweis) -> None:  # noqa: N802
        super().closeEditor(editor, hinweis)
        self.feld_geschlossen.emit()

    def hat_fokus(self) -> bool:
        """Tastaturfokus in der Tabelle oder in ihrem offenen Eingabefeld."""
        fokus = QApplication.focusWidget()
        return fokus is not None and (fokus is self or self.isAncestorOf(fokus))

    def festzuhaltendes_feld(self) -> _PunkteFeld | None:
        """Offenes Punktefeld mit einem getippten unzulässigen Wert. Ein schon eingetragener, nur wieder geöffneter
        Wert zählt nicht: Beim Verlassen geht nichts verloren."""
        return next((feld for _index, feld in self._offene_felder()
                     if isinstance(feld, _PunkteFeld) and feld.unzulaessig()
                     and (feld.getippt or feld.fest)), None)

    def hat_eingabe_im_feld(self) -> bool:
        """Steht in einem offenen Feld etwas, das noch nicht in der Tabelle ist?"""
        return any(isinstance(feld, _AbbruchAuswahl) or feld.isModified() for _index, feld in self._offene_felder())

    def bedienbar(self, row: int, col: int) -> bool:
        return not self.isRowHidden(row) and self.bearbeitbar(row, col)

    def bearbeitbar(self, row: int, col: int) -> bool:
        """Wie bedienbar, auch wenn ein Filter die Zeile gerade ausblendet."""
        item = self.item(row, col)
        if item is None:
            return False
        flags = item.flags()
        return bool(flags & Qt.ItemIsEnabled) and bool(flags & (Qt.ItemIsEditable | Qt.ItemIsUserCheckable))

    def keyboardSearch(self, _text: str) -> None:  # noqa: N802
        """Keine Tippsuche: Eine Ziffer auf einer nicht beschreibbaren Zelle spränge sonst auf einen anderen, auch
        ausgeblendeten Start mit diesem Wert, und die nächste Ziffer überschriebe dessen Punkte."""

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() in (Qt.Key_Tab, Qt.Key_Backtab) and event.modifiers() & Qt.ControlModifier:
            event.ignore()  # Strg+Tab: Ansicht wechseln (AnsichtenRahmen)
            return
        if (event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and not event.modifiers()
                and self.state() != QAbstractItemView.State.EditingState):
            # Entf/Rücktaste leeren eine markierte Punktezelle direkt - wie früher im
            # Eingabefeld (Verifikation O9).
            item = self.currentItem()
            if isinstance(item, _DqItem) and self.dq_auswaehlen is not None:
                self.dq_auswaehlen(item.row(), None)
                event.accept()
                return
            if isinstance(item, _GrundItem):
                item.setGrund(None)  # R7/PO5: Entf nimmt Abbruch bzw. Disqualifikation zurück
                event.accept()
                return
            if item is not None and item.flags() & Qt.ItemIsEditable and item.flags() & Qt.ItemIsEnabled:
                self.punkte_setzen(item.row(), item.column(), "")
                event.accept()
                return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.state() != QAbstractItemView.State.EditingState:
            item = self.currentItem()
            if isinstance(item, (_PunkteItem, _GrundItem)) and self.bedienbar(item.row(), item.column()):
                self.editItem(item)  # z. B. nach Esc oder der Pfeiltaste ins Feld; Auswahllisten wie mit Leertaste
                event.accept()
                return
        super().keyPressEvent(event)

    def moveCursor(self, aktion, modifiers):  # noqa: N802
        if aktion not in (QAbstractItemView.CursorAction.MoveNext, QAbstractItemView.CursorAction.MovePrevious):
            return super().moveCursor(aktion, modifiers)
        aktuell = self.currentIndex()
        spalten, zeilen = self.columnCount(), self.rowCount()
        pos = aktuell.row() * spalten + aktuell.column() if aktuell.isValid() else -1
        schritt = 1 if aktion == QAbstractItemView.CursorAction.MoveNext else -1
        pos += schritt
        while 0 <= pos < zeilen * spalten:
            row, col = divmod(pos, spalten)
            if self.bedienbar(row, col):
                return self.model().index(row, col)
            pos += schritt
        # Keine weitere bedienbare Zelle: ungültiger Index - Tab bzw. Umschalt+Tab verlässt
        # dann die Tabelle, auch aus einem offenen Feld (sonst öffnete Qt dieselbe Zelle neu).
        return QModelIndex()

    def offenen_editor_beenden(self, uebernehmen: bool = True, fragen: bool = False) -> None:
        """Schließt ein offenes Eingabefeld; mit `uebernehmen` gilt die getippte Zahl vorher
        als eingetragen (vor Speichern, Ansichtswechsel, Schließen, Strg+S - die zuletzt
        getippte Zahl darf nie verloren gehen). `fragen` nur beim Speichern von Hand: Eine gewählte
        Disqualifikation, die weitere Starts trifft, fragt dann wie bei der Auswahl."""
        for index, editor in self._offene_felder():
            if self.indexWidget(index) is not editor:  # das Übernehmen davor hat es schon geschlossen
                continue
            if uebernehmen:
                self.uebernimmt_offenes_feld = not fragen
                try:
                    self.commitData(editor)
                finally:
                    self.uebernimmt_offenes_feld = False
                if self.indexWidget(index) is not editor:  # die Rückfrage hat das Feld schon geschlossen
                    continue
            self.closeEditor(editor, QAbstractItemDelegate.NoHint)

    def _offene_felder(self) -> list:
        """Alle offenen Eingabefelder als (Index, Feld), auch wenn eine andere Zelle gewählt ist. Zeile und Spalte
        trägt jedes Feld selbst (createEditor); schon geschlossene, noch nicht gelöschte Felder zählen nicht."""
        felder = []
        for feld in self.viewport().children():
            if not isinstance(feld, (_PunkteFeld, _AbbruchAuswahl)):
                continue
            index = self.model().index(feld.zeile, feld.spalte)
            if self.indexWidget(index) is feld:
                felder.append((index, feld))
        return felder

    def mousePressEvent(self, event):  # noqa: N802
        index = self.indexAt(event.position().toPoint())
        war_gewaehlt = index.isValid() and index == self.currentIndex() and self.selectionModel().isSelected(index)
        self._klick_auf_gewaehlte = (index.row(), index.column()) if (
            war_gewaehlt and event.button() == Qt.LeftButton and not event.modifiers()) else None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        """Ein Klick auf die schon gewählte Punktezelle öffnet ihr Feld sofort. Qts eigener Weg (SelectedClicked)
        wartet damit die Zeit eines Doppelklicks ab und verwirft solange jede Taste: Aus „41“ wurde 1. Das
        Notiz-Symbol bleibt frei für seinen Doppelklick."""
        super().mouseReleaseEvent(event)
        gemerkt, self._klick_auf_gewaehlte = self._klick_auf_gewaehlte, None
        stelle = event.position().toPoint()
        index = self.indexAt(stelle)
        zeile, spalte = index.row(), index.column()
        if gemerkt != (zeile, spalte) or index != self.currentIndex() or self.indexWidget(index) is not None:
            return
        if not isinstance(self.item(zeile, spalte), _PunkteItem) or not self.bedienbar(zeile, spalte):
            return
        if index.data(_NOTIZ_ROLLE) and _notiz_symbol_rechteck(self.visualRect(index)).contains(stelle):
            return
        self.edit(index)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        """Wählt die Zelle unter der Maus, bevor Qt ihr Feld öffnet: Qt tut das nur beim ersten Klick. Wechselt die
        Zelle zwischen den beiden Klicks (Tab, Sortieren), gehörte das offene Feld sonst nicht zur gewählten Zelle."""
        index = self.indexAt(event.position().toPoint())
        if index.isValid() and index != self.currentIndex():
            self.setCurrentIndex(index)
        super().mouseDoubleClickEvent(event)
