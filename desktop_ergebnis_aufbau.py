"""
Aufbau der Ansicht „Ergebnisse eintragen“ rund um die Tabelle (seit 23.12.2026, neue Oberfläche):
zweizeiliger Tabellenkopf, Spaltenmaße, Hinweis am Feld und Stylesheet. Die Zellen stehen in
desktop_ergebnis_zellen.py, die Ansicht in desktop_ergebnis.py. Bewusst KEIN `import app` (siehe
desktop_programm.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QHeaderView, QLabel

from db import ALLE_DISZIPLINEN
from desktop_darstellung import GRUNDSCHRIFT_PT, _farbe
from desktop_ergebnis_zellen import (
    ABBRUCH_MINDESTENS,
    HUND_SPALTE,
    NAME_SPALTE,
    NR_SPALTE,
    PRUEFUNG_SPALTE,
    STATUS_RAND,
    _AbbruchDelegate,
    _PUNKTESPALTEN,
    halbfett,
    kleine_schrift,
)
from desktop_gemeinsam import _ABBRUCH_SPALTE, _DQ_SPALTE, _ERGEBNIS_SPALTEN_JE_DISZIPLIN, _STATUS_SPALTE
from shs_core import ANZEIGE_MAX, SUCHE_MAX

#: Kopf der Namensspalte: Die Zelle zeigt Name, Hund und Prüfung; jedes Wort sortiert nach seiner Spalte.
_NAMENSKOPF = ((NAME_SPALTE, "Name,"), (HUND_SPALTE, "Hund,"), (PRUEFUNG_SPALTE, "Prüfung"))
_DISZIPLIN_AB_SPALTE = {_ERGEBNIS_SPALTEN_JE_DISZIPLIN[d][0]: d for d in ALLE_DISZIPLINEN}
#: Platz für den Sortierpfeil hinter dem Text; nur in der sortierten Spalte.
PFEIL_PLATZ = 13
_KOPF_LINKS = 4

#: Beschriftung je Spalte, wie sie im Kopf steht.
KOPFTEXTE: dict[int, str] = {
    NR_SPALTE: "Nr.", NAME_SPALTE: "Name, Hund, Prüfung", HUND_SPALTE: "Hund", PRUEFUNG_SPALTE: "Prüfung",
    **{spalte: text for paar in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.values()
       for spalte, text in zip(paar, (f"Suche /{SUCHE_MAX}", f"Anzeige /{ANZEIGE_MAX}"))},
    _DQ_SPALTE: "Disqualifiziert", _ABBRUCH_SPALTE: "Abbruch", _STATUS_SPALTE: "Status",
}

#: Bei wenig Platz ohne die Höchstpunktzahl; ErgebnisKopf schreibt sie dann in eine dritte Zeile.
KOPFTEXTE_KURZ: dict[int, str] = {spalte: text.partition(" /")[0] for spalte, text in KOPFTEXTE.items()}

#: Dasselbe eindeutig, für das Menü „Sortieren nach“ und zum Vorlesen.
KOPFNAMEN: dict[int, str] = {
    **KOPFTEXTE, NR_SPALTE: "Startnummer", NAME_SPALTE: "Name",
    **{spalte: f"{disziplin} {teil}" for disziplin, paar in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.items()
       for spalte, teil in zip(paar, ("Suche", "Anzeige"))},
}


class ErgebnisKopf(QHeaderView):
    """Zweizeiliger Tabellenkopf: der Name der Disziplin über ihren beiden Spalten, darunter Suche und
    Anzeige mit der Höchstpunktzahl; bei wenig Platz (KOPFTEXTE_KURZ) steht sie in einer dritten Zeile. In der
    Namensspalte sortiert jedes Wort nach seiner eigenen Spalte (`gemeinte_spalte`)."""

    def __init__(self, tabelle):
        super().__init__(Qt.Horizontal, tabelle)
        self._tabelle = tabelle
        self.setSectionsClickable(True)
        self.setHighlightSections(False)
        self.setSectionResizeMode(QHeaderView.Fixed)
        self.setMinimumSectionSize(20)
        self._gedrueckt: int | None = None

    def gezeichnete_schrift(self) -> QFont:
        return kleine_schrift(self._tabelle.font())

    def sizeHint(self) -> QSize:  # noqa: N802
        zeile = QFontMetrics(self.gezeichnete_schrift()).height()
        return QSize(super().sizeHint().width(), 3 * zeile + 5 if self.dreizeilig() else 2 * zeile + 8)

    def dreizeilig(self) -> bool:
        """Steht die Höchstpunktzahl unter „Suche“ und „Anzeige“ statt daneben?"""
        spalte = min(_PUNKTESPALTEN)
        return self._kopftext(spalte) == KOPFTEXTE_KURZ[spalte]

    def _kopftext(self, spalte: int) -> str:
        return self.model().headerData(spalte, Qt.Horizontal) or ""

    def mousePressEvent(self, event) -> None:  # noqa: N802
        x = int(event.position().x())
        self._gedrueckt = self._spalte_im_namenskopf(x) if self.logicalIndexAt(x) == NAME_SPALTE else None
        super().mousePressEvent(event)

    def gemeinte_spalte(self, spalte: int) -> int:
        """Spalte, nach der ein Klick sortieren soll: in der Namensspalte die des angeklickten Worts."""
        gedrueckt, self._gedrueckt = self._gedrueckt, None
        return gedrueckt if spalte == NAME_SPALTE and gedrueckt is not None else spalte

    def _namensteile(self) -> list[tuple[int, str, int]]:
        """(Spalte, Text, x) der Wörter im Kopf der Namensspalte; der Pfeil steht hinter seinem Wort."""
        masse = QFontMetrics(self.gezeichnete_schrift())
        x, teile = self.sectionViewportPosition(NAME_SPALTE) + _KOPF_LINKS, []
        for spalte, wort in _NAMENSKOPF:
            teile.append((spalte, wort, x))
            x += masse.horizontalAdvance(wort + " ") + (PFEIL_PLATZ if self.sortIndicatorSection() == spalte else 0)
        return teile

    def _spalte_im_namenskopf(self, x: int) -> int:
        return next((spalte for spalte, _wort, links in reversed(self._namensteile()) if x >= links), NAME_SPALTE)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.viewport().rect(), _farbe("TABELLE_ALT"))
        schrift = self.gezeichnete_schrift()
        masse = QFontMetrics(schrift)
        p.setFont(schrift)
        dreizeilig = self.dreizeilig()
        zeile = self.height() // (3 if dreizeilig else 2)
        for spalte in range(self.count()):
            if self.isSectionHidden(spalte):
                continue
            anfang, breite = self.sectionViewportPosition(spalte), self.sectionSize(spalte)
            links = anfang + (10 if spalte == NR_SPALTE else _KOPF_LINKS)
            oben, hoehe = (zeile, zeile - (0 if dreizeilig else 2)) if spalte in _PUNKTESPALTEN else (0, self.height())
            if dreizeilig and spalte in _PUNKTESPALTEN:
                hoechstens = KOPFTEXTE[spalte].removeprefix(f"{KOPFTEXTE_KURZ[spalte]} ")
                self._schreiben(p, QRect(links, 2 * zeile - 1, breite - _KOPF_LINKS, zeile), hoechstens, masse)
            if spalte in _DISZIPLIN_AB_SPALTE:
                ueber = breite + self.sectionSize(spalte + 1) - _KOPF_LINKS - 2
                self._schreiben(p, QRect(links, 2, ueber, zeile - 2), _DISZIPLIN_AB_SPALTE[spalte], masse)
            eigener = [(spalte, self._kopftext(spalte), links)]
            for gemeint, text, x in self._namensteile() if spalte == NAME_SPALTE else eigener:
                self._schreiben(p, QRect(x, oben, anfang + breite - x, hoehe), text, masse)
                if self.sortIndicatorSection() == gemeint:
                    self._pfeil(p, x + masse.horizontalAdvance(text) + PFEIL_PLATZ // 2, oben + hoehe // 2)
        p.setPen(QPen(_farbe("RAND"), 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)

    @staticmethod
    def _schreiben(p: QPainter, r: QRect, text: str, masse: QFontMetrics) -> None:
        p.setPen(_farbe("TEXT_HEADER"))
        p.drawText(r, int(Qt.AlignLeft | Qt.AlignVCenter), masse.elidedText(text, Qt.ElideRight, r.width()))

    def _pfeil(self, p: QPainter, x: int, y: int) -> None:
        d = -3 if self.sortIndicatorOrder() == Qt.AscendingOrder else 3
        p.setPen(Qt.NoPen)
        p.setBrush(_farbe("TEXT_HEADER"))
        p.drawPolygon(QPolygonF([QPointF(x - 4, y - d), QPointF(x + 4, y - d), QPointF(x, y + d)]))


# --- Spaltenmaße --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Spaltenmasse:
    """Schriftgröße der Tabelle, Kopftexte und Breite je sichtbarer Spalte; `passt`: ohne Querrollen."""

    pt: float
    koepfe: dict[int, str]
    breiten: dict[int, int]
    passt: bool


#: Je Auswahlspalte (Disqualifiziert, Abbruch) die eingetragenen Gründe mit ihren Formen, längste zuerst.
Gruende = dict[int, list[list[str]]]

#: Mit diesen Gründen rechnen Schrift und Köpfe immer: die längste Kurzform und der häufigste Abbruch.
_UEBLICHE_GRUENDE: Gruende = {_DQ_SPALTE: [["Sozialverträglichkeit"]], _ABBRUCH_SPALTE: [["Verletzung Hund"]]}
#: So viel bleibt von einem gekürzten Grund, solange dafür nur die Schrift kleiner werden muss.
GRUND_GEKUERZT = ("Verle…",)


def spaltenmasse(platz: int, schrift: QFont, name_bedarf: float, gruende: Gruende,
                 sortierspalte: int | None) -> Spaltenmasse:
    """Verteilt `platz` Pixel auf die Spalten. `name_bedarf` ist die Breite des längsten Eintrags der Namensspalte je
    Punkt Schriftgröße. Reicht der Platz nicht, gibt es der Reihe nach etwas nach:

    1. lange Namen und Gründe (Kurzform, ganz im Hinweistext),
    2. die Köpfe der Punktespalten („/60“ in einer eigenen Zeile unter „Suche“),
    3. die Gründe bis auf GRUND_GEKUERZT („…“),
    4. die Schrift der Tabelle, in kleinen Schritten bis 11 pt, nie darunter,
    5. die Gründe bis auf die Breite ihrer Überschrift, beim Abbruch mindestens ABBRUCH_MINDESTENS.

    Erst danach rollt die Tabelle quer. Schrift und Köpfe hängen nicht davon ab, welche Gründe gerade eingetragen
    sind: Sonst änderte eine Disqualifikation die Schrift der ganzen Tabelle (UX-Test 24.12.2026)."""
    pt = schrift.pointSizeF()

    def mit(koepfe: dict[int, str], formen: Gruende, kuerzen_bis: tuple[str, ...] | None = None) -> Spaltenmasse:
        versuch = QFont(schrift)
        versuch.setPointSizeF(pt)
        return _verteilen(platz, versuch, name_bedarf * pt, formen, sortierspalte, koepfe, kuerzen_bis)

    while pt > GRUNDSCHRIFT_PT and not mit(KOPFTEXTE_KURZ, _UEBLICHE_GRUENDE, GRUND_GEKUERZT).passt:
        pt = max(GRUNDSCHRIFT_PT, pt - 0.25)
    koepfe = KOPFTEXTE if mit(KOPFTEXTE, _UEBLICHE_GRUENDE).passt else KOPFTEXTE_KURZ
    for kuerzen_bis in (None, GRUND_GEKUERZT):
        masse = mit(koepfe, gruende, kuerzen_bis)
        if masse.passt:
            return masse
    return mit(koepfe, gruende, ABBRUCH_MINDESTENS)


def _verteilen(platz: int, schrift: QFont, name_bedarf: float, gruende: Gruende, sortierspalte: int | None,
               koepfe: dict[int, str], kuerzen_bis: tuple[str, ...] | None = None) -> Spaltenmasse:
    """Breiten für genau diese Schrift und diese Köpfe; `name_bedarf` hier in Pixeln. Mit `kuerzen_bis` dürfen die
    Gründe enden, wo diese Texte noch hineinpassen, sonst passt mindestens ihre kürzeste Form."""
    gruende_kuerzen = kuerzen_bis is not None
    klein, fett = QFontMetrics(kleine_schrift(schrift)), QFontMetrics(halbfett(schrift))

    def kopf(spalte: int, rand: int = 7) -> int:
        return klein.horizontalAdvance(koepfe[spalte]) + rand + (PFEIL_PLATZ if spalte == sortierspalte else 0)

    breiten = {spalte: max(kopf(spalte), fett.horizontalAdvance("88") + 24) for spalte in _PUNKTESPALTEN}
    for spalte, disziplin in _DISZIPLIN_AB_SPALTE.items():  # der Name der Disziplin steht über beiden Spalten
        fehlt = klein.horizontalAdvance(disziplin) + _KOPF_LINKS + 4 - breiten[spalte] - breiten[spalte + 1]
        breiten[spalte] += max(0, fehlt)
    breiten[NR_SPALTE] = max(kopf(NR_SPALTE, 13), fett.horizontalAdvance("888") + 14)
    breiten[_STATUS_SPALTE] = fett.horizontalAdvance("nicht gespeichert") + STATUS_RAND
    grund_rand = _AbbruchDelegate.PLATZ_NEBEN_TEXT + 2
    voll = {}
    for spalte in (_DQ_SPALTE, _ABBRUCH_SPALTE):
        formen = gruende.get(spalte, [])
        kuerzeste = [klein.horizontalAdvance(f[-1]) + grund_rand for f in formen]
        if gruende_kuerzen:
            mindestens = kuerzen_bis if spalte == _ABBRUCH_SPALTE and formen else ()
            kuerzeste = [klein.horizontalAdvance(text) + grund_rand for text in mindestens]
        breiten[spalte] = max([kopf(spalte)] + kuerzeste)
        voll[spalte] = max([breiten[spalte]] + [klein.horizontalAdvance(f[0]) + grund_rand for f in formen])
    pfeil = PFEIL_PLATZ if sortierspalte in (NAME_SPALTE, HUND_SPALTE, PRUEFUNG_SPALTE) else 0
    breiten[NAME_SPALTE] = kopf(NAME_SPALTE) + (0 if sortierspalte == NAME_SPALTE else pfeil)

    rest = platz - sum(breiten.values())
    if rest >= 0:
        name = (NAME_SPALTE, int(name_bedarf) + 14)
        anteile = [(spalte, ziel, rest) for spalte, ziel in voll.items()]
        if gruende_kuerzen:
            # Müssen die Gründe kürzen, teilen sie und die Namen sich den Rest, sonst bliebe von einem nur „V…“.
            fuer_gruende = rest - min(rest // 3, max(0, name[1] - breiten[NAME_SPALTE]))
            bedarf = sum(ziel - breiten[spalte] for spalte, ziel in voll.items())
            anteile = [(spalte, ziel, fuer_gruende * (ziel - breiten[spalte]) // max(1, bedarf))
                       for spalte, ziel in voll.items()]
        for spalte, ziel, hoechstens in ((*name, rest // 3 if gruende_kuerzen else rest), *anteile, (*name, rest)):
            mehr = min(platz - sum(breiten.values()), max(0, ziel - breiten[spalte]), hoechstens)
            breiten[spalte] += mehr
        # Was übrig bleibt: etwas Luft für Punkte und Gründe, der Rest geht an „Status“.
        uebrig = platz - sum(breiten.values())
        for spalte in _PUNKTESPALTEN:
            breiten[spalte] += min(uebrig // 12, 30)
        for spalte in (_DQ_SPALTE, _ABBRUCH_SPALTE):
            breiten[spalte] += min(uebrig // 8, 60)
        breiten[_STATUS_SPALTE] += platz - sum(breiten.values())
    return Spaltenmasse(schrift.pointSizeF(), koepfe, breiten, rest >= 0)


# --- Kleine Bausteine -----------------------------------------------------------------------------


class MeldeLabel(QLabel):
    """Meldung der Ansicht als Klartext; `geaendert` nach jedem setText (die Fußzeile blendet dann um)."""

    geaendert = Signal()

    def __init__(self):
        super().__init__("")
        self.setTextFormat(Qt.PlainText)  # S-1: Meldungen immer als Klartext
        self.setWordWrap(True)

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self.geaendert.emit()


class FeldHinweis(QLabel):
    """Kurzer Hinweis zum gerade bearbeiteten Punktefeld. Er steht in derselben Zeile über Disqualifiziert,
    Abbruch und Status, damit er kein Punktefeld verdeckt."""

    def __init__(self, tabelle):
        super().__init__("", tabelle.viewport())
        self.setObjectName("feldHinweis")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setTextFormat(Qt.PlainText)
        self.setWordWrap(True)
        self.hide()

    def zeigen(self, bereich: QRect, text: str) -> None:
        self.setText(text)
        self.ensurePolished()
        breite = bereich.width() - 6
        hoehe = max(self.heightForWidth(breite), bereich.height() - 4)
        oben = max(0, min(bereich.top() + 2, self.parentWidget().height() - hoehe))
        self.setGeometry(bereich.left() + 2, oben, breite, hoehe)
        self.raise_()
        self.show()


def ergebnis_stil() -> str:
    """Stylesheet der Ansicht in den Farben des aktiven Designs."""
    f = {name: _farbe(name).name() for name in (
        "FLAECHE", "HINTERGRUND", "TEXT", "RAND", "LINK", "AKZENT", "AKZENT_TEXT", "FOKUS_DUNKEL", "KOPF",
        "KOPF_TEXT", "KOPF_RAND", "ok", "fehler", "zeile_bg")}
    return f"""
    QFrame#karte QTableWidget {{ border: none; border-radius: 0; }}
    QTableWidget QLineEdit {{ border: 2px solid {f['LINK']}; border-radius: 7px; background: {f['FLAECHE']};
        font-weight: 600; }}
    QPushButton#primaerButton[erledigt="true"] {{ background: transparent; border-color: transparent;
        color: {f['ok']}; }}
    QPushButton#primaerButton[erledigt="true"]:focus {{ border-color: {f['LINK']}; }}
    QPushButton#ergebnisChip {{ background: {f['HINTERGRUND']}; color: {f['TEXT']}; border: 1px solid {f['RAND']};
        border-radius: 12px; padding: 4px 12px; }}
    QPushButton#ergebnisChip:checked {{ background: {f['AKZENT']}; color: {f['AKZENT_TEXT']};
        border-color: {f['AKZENT']}; }}
    QPushButton#ergebnisChip:focus {{ border: 2px solid {f['LINK']}; padding: 3px 11px; }}
    QPushButton#ergebnisChip:checked:focus {{ border-color: {f['FOKUS_DUNKEL']}; }}
    QPushButton#ergebnisVerweis {{ background: transparent; border: 1px solid transparent; color: {f['LINK']};
        text-decoration: underline; padding: 0 4px; }}
    QPushButton#ergebnisVerweis:focus {{ border-color: {f['LINK']}; }}
    QFrame#ergebnisMeldung {{ background: {f['KOPF']}; border: 1px solid {f['KOPF_RAND']}; border-radius: 9px; }}
    QFrame#ergebnisMeldung QLabel {{ color: {f['KOPF_TEXT']}; background: transparent; }}
    QFrame#ergebnisMeldung QPushButton {{ color: {f['FOKUS_DUNKEL']}; background: transparent;
        border: 2px solid transparent; text-decoration: underline; font-weight: 600; padding: 2px 6px; }}
    QFrame#ergebnisMeldung QPushButton:focus {{ border-color: {f['FOKUS_DUNKEL']}; }}
    QLabel#feldHinweis {{ background: {f['fehler']}; color: {f['zeile_bg']}; border-radius: 7px; padding: 2px 8px;
        font-weight: 600; }}
    QLabel#ergebnisLeer {{ color: {f['TEXT']}; background: transparent; }}
    """
