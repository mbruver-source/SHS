"""
Ansicht „Checkliste“ der Desktop-Oberfläche: der Ablauf eines Prüfungstermins zum Abhaken, je Termin
gespeichert (Fachlogik in checkliste.py). Bis 23.12.2026 Teil des Reiters „Verwaltung“
(desktop_verwaltung.py), seither nach dem Entwurf der neuen Oberfläche: je Kategorie eine Karte, Ändern der
Liste über „Liste anpassen“. Ist zu einem Punkt ein Ausdruck erstellt worden, steht dort ein Hinweis -
abgehakt wird immer von Hand (Marco 23.12.2026).

Bewusst KEIN `import app` (siehe desktop_programm.py): gemeinsame Helfer liegen in
desktop_gemeinsam.py.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import checkliste
import desktop_container
import pdf_export
from db import berechne_auswertung, get_veranstaltung, lies_pruefungsdatum, termine_ordner
from desktop_bausteine import (
    AnsichtsKopf,
    enter_loest_knopf_aus,
    Fortschrittsbalken,
    HakenZeile,
    Karte,
    link_knopf,
    MehrKnopf,
    trennlinie,
    UmbruchLabel,
)
from desktop_gemeinsam import (
    _Ablageort,
    _ablageort_ordner_oeffnen,
    _aktualisiere_veranstaltung_feld,
    _ausfuehren,
    _db_fehler_anzeigen,
    _export_dateiname,
    _heute,
    _ja_nein,
    _klartext_tooltip,
    _pdf_exportieren,
    symbol_setzen,
    text_ohne_kuerzel,
    UmbruchReihe,
)
from desktop_rollen import RollFlaeche
from desktop_sicherungsvermerk import mit_vermerk


class _TextDialog(QDialog):
    """Eine Zeile Text mit Höchstlänge. Ist sie erreicht (auch durch Einfügen), steht das unter dem Feld; bei OK
    ohne Text steht dort `leer`, und das Fenster bleibt offen (UX-Test 12/2026, B12)."""

    def __init__(self, parent, titel: str, beschriftung: str, grenze: str, hoechstens: int, leer: str):
        super().__init__(parent)
        self.setWindowTitle(titel)
        self.feld = QLineEdit()
        self.feld.setMaxLength(hoechstens)
        self.feld.setMinimumWidth(self.fontMetrics().averageCharWidth() * 50)
        name = QLabel(beschriftung)
        name.setBuddy(self.feld)
        self.hinweis = QLabel(grenze)
        self.hinweis.setObjectName("leise")
        platz = self.hinweis.sizePolicy()
        platz.setRetainSizeWhenHidden(True)  # sonst springen beim Tippen die Knöpfe
        self.hinweis.setSizePolicy(platz)
        self._grenze = grenze
        self._leer = leer
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("OK")
        knoepfe.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        for teil in (name, self.feld, self.hinweis, knoepfe):
            layout.addWidget(teil)
        self.hinweis.hide()
        self.feld.textChanged.connect(self._grenze_zeigen)
        knoepfe.button(QDialogButtonBox.Ok).setDefault(True)
        enter_loest_knopf_aus(self)

    def _grenze_zeigen(self, text: str) -> None:
        voll = len(text.encode("utf-16-le", "surrogatepass")) // 2 >= self.feld.maxLength()  # Qt zählt in UTF-16
        self._hinweis_zeigen(self._grenze if voll else "")

    def _hinweis_zeigen(self, text: str, fehlt: bool = False) -> None:
        if text:
            self.hinweis.setText(text)
            self.hinweis.setObjectName("zeilenTitel" if fehlt else "leise")
            self.hinweis.style().polish(self.hinweis)  # der Name wählt die Regel im Stylesheet
        self.hinweis.setVisible(bool(text))
        self.feld.setAccessibleDescription(text)

    def accept(self) -> None:
        if self.feld.text().strip():
            super().accept()
            return
        self._hinweis_zeigen(self._leer, fehlt=True)
        self.feld.setFocus()


def _text_abfragen(parent, titel: str, beschriftung: str, grenze: str, hoechstens: int, leer: str) -> tuple[str, bool]:
    dialog = _TextDialog(parent, titel, beschriftung, grenze, hoechstens, leer)
    ok = _ausfuehren(dialog) == QDialog.Accepted
    return dialog.feld.text(), ok


def hinweise_erstellt(veranstaltung: dict | None) -> dict[str, str]:
    """Kennung -> „heute erstellt, bitte abhaken“ für alle Punkte mit erstelltem Ausdruck."""
    heute = _heute()
    return {k: checkliste.erstellt_text(tag, heute) for k, tag in checkliste.ausdrucke_lesen(veranstaltung).items()}


def haken_speichern(parent: QWidget, conn, kennung: str, an: bool) -> bool:
    """Setzt oder entfernt einen einzelnen Haken; False nach einer Fehlermeldung."""
    veranstaltung = get_veranstaltung(conn)
    erledigt = checkliste.erledigte(veranstaltung)
    (erledigt.add if an else erledigt.discard)(kennung)
    reihenfolge = checkliste.alle_kennungen(checkliste.struktur(veranstaltung))
    try:
        _aktualisiere_veranstaltung_feld(conn, checkliste=checkliste.als_text(erledigt, reihenfolge))
    except Exception as exc:  # noqa: BLE001 - Datenbankfehler als Meldung statt Absturz
        _db_fehler_anzeigen(parent, exc)
        return False
    return True


class ChecklisteAnsicht(QWidget):
    """Checkliste zum Prüfungstermin: Kategorien zum Aufklappen, Haken, eigene Punkte, PDF."""

    eigener_titel = True
    #: Wie im Überblick (Ansicht, Auswahl): der Hinweis zur Web-Version.
    ziel_gewuenscht = Signal(str, str)

    def __init__(self, conn, parent=None, ablageort: _Ablageort | None = None, web: bool = True):
        super().__init__(parent)
        self._web = web
        self._web_auswahl = ""
        self.conn = conn
        self._ablageort = ablageort if ablageort is not None else _Ablageort(str(termine_ordner()))

        self.status_label = UmbruchLabel()  # reiner Text (S-1): enthält Pfade/Namen

        self._checkliste_laedt = False
        #: Von Hand auf- oder zugeklappt (nur für diese Sitzung); alle anderen sind offen, solange etwas fehlt.
        self._checkliste_klappstand: dict[str, bool] = {}
        self._anpassen = False
        self._checkliste_kategorien: list[checkliste.Kategorie] = []
        self.checkliste_zeilen: dict[str, HakenZeile] = {}
        self.checkliste_felder: dict[str, QCheckBox] = {}
        self.checkliste_koepfe: dict[str, QToolButton] = {}
        self.checkliste_inhalte: dict[str, QWidget] = {}
        self._nur_anpassen: list[QWidget] = []
        self._zeilenknoepfe: dict[str, list[QPushButton]] = {}  # Punkt oder Kategorie -> Knöpfe zum Anpassen

        self.checkliste_pdf_btn = QPushButton("Drucken (PDF)…")
        self.checkliste_pdf_btn.setToolTip("Die Checkliste mit dem aktuellen Stand der Haken zum Mitnehmen auf Papier")
        self.checkliste_pdf_btn.clicked.connect(self._checkliste_exportieren)
        self.anpassen_btn = QPushButton("Liste anpassen")
        self.anpassen_btn.setToolTip("Eigene Punkte und Kategorien anlegen, nicht benötigte ausblenden")
        self.anpassen_btn.clicked.connect(lambda: self.anpassen_setzen(True))
        self.fertig_btn = QPushButton("Fertig")
        self.fertig_btn.clicked.connect(lambda: self.anpassen_setzen(False))
        self.kategorie_btn = QPushButton("Kategorie hinzufügen…")
        self.kategorie_btn.clicked.connect(self._checkliste_kategorie_hinzufuegen)
        zuruecksetzen_btn = QPushButton("Alle Haken entfernen")
        zuruecksetzen_btn.clicked.connect(self._checkliste_zuruecksetzen)
        self.checkliste_einblenden_btn = QPushButton("Ausgeblendetes zeigen")
        self.checkliste_einblenden_btn.setToolTip("Blendet alle ausgeblendeten Schritte und Kategorien wieder ein")
        self.checkliste_einblenden_btn.clicked.connect(self._checkliste_alle_einblenden)
        self.ablageort_btn = QPushButton("Ablageort öffnen")
        self.ablageort_btn.clicked.connect(lambda: _ablageort_ordner_oeffnen(self, self._ablageort))
        self.kopf = AnsichtsKopf(
            "Checkliste", "Schritt für Schritt durch den Prüfungstermin",
            neben=(self.checkliste_pdf_btn, self.anpassen_btn, self.kategorie_btn),
            mehr=MehrKnopf([self.checkliste_einblenden_btn, zuruecksetzen_btn, None, self.ablageort_btn]),
            haupt=self.fertig_btn)

        self.checkliste_stand = QLabel("")
        self.checkliste_stand.setTextFormat(Qt.PlainText)
        self.checkliste_stand.setObjectName("leise")
        self.balken = Fortschrittsbalken()
        # UX-Test 12/2026: Die Ansicht beginnt bei der Kategorie, die zum Datum passt. Was weiter oben noch offen ist,
        # steht deshalb hier.
        self.frueher_btn = link_knopf("")
        self.frueher_btn.setToolTip("Zeigt den ersten offenen Punkt weiter oben")
        self.frueher_btn.clicked.connect(self._frueheres_zeigen)
        self._frueher_offen: list[str] = []
        # Kein Punkt zum Abhaken: Er steht nur da, wenn dieser Rechner die Web-Version benutzt.
        self.web_btn = link_knopf("")
        self.web_btn.setAccessibleName("Web-Version für die Richter")
        self.web_btn.clicked.connect(lambda: self.ziel_gewuenscht.emit("web", self._web_auswahl))
        self.web_btn.hide()
        self._einstieg_offen = True  # nur beim ersten Anzeigen: Danach bleibt stehen, wo man war

        inhalt = QWidget()
        self._checkliste_liste = QVBoxLayout(inhalt)
        self._checkliste_liste.setContentsMargins(0, 0, 0, 0)
        self._checkliste_liste.setSpacing(10)
        bildlauf = self._checkliste_bildlauf = RollFlaeche()
        bildlauf.setObjectName("ansichtBereich")
        bildlauf.setFocusPolicy(Qt.NoFocus)  # sonst ein Tab-Halt ohne sichtbaren Rahmen
        bildlauf.setFrameShape(QFrame.NoFrame)
        bildlauf.setWidget(inhalt)
        # Wunschhöhe nicht mitrechnen, sonst rollt auf kleinen Bildschirmen zusätzlich die ganze Ansicht.
        bildlauf.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        bildlauf.setMinimumHeight(160)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.kopf)
        stand_zeile = QHBoxLayout()
        stand_zeile.setSpacing(16)
        stand_zeile.addWidget(self.checkliste_stand)
        stand_zeile.addWidget(self.frueher_btn)
        stand_zeile.addStretch(1)
        layout.addLayout(stand_zeile)
        layout.addWidget(self.balken)
        layout.addWidget(self.web_btn, 0, Qt.AlignLeft)
        layout.addWidget(bildlauf, 1)
        layout.addWidget(self.status_label)
        self.anpassen_setzen(False)
        self.aktualisieren()

    def _checkliste_exportieren(self) -> None:
        _pdf_exportieren(
            self, self._ablageort, self.status_label, "Checkliste speichern",
            _export_dateiname(self.conn, "Checkliste"),
            lambda pfad: pdf_export.erstelle_checkliste_pdf(self.conn, pfad),
            "Checkliste gespeichert")

    def anpassen_setzen(self, an: bool) -> None:
        """Knöpfe zum Ändern der Liste zeigen („Liste anpassen“) oder verbergen („Fertig“)."""
        fokus = self.anpassen_btn.hasFocus() or self.fertig_btn.hasFocus()
        self._anpassen = an
        if an and not self._nur_anpassen:
            self._anpassknoepfe_bauen()
        self.anpassen_btn.setHidden(an)
        for widget in (self.fertig_btn, self.kategorie_btn, *self._nur_anpassen):
            widget.setHidden(not an)
        if fokus:
            (self.fertig_btn if an else self.anpassen_btn).setFocus()

    def aktualisieren(self) -> None:
        """Liest die Checkliste frisch aus der Datenbank."""
        veranstaltung = mit_vermerk(self.conn, get_veranstaltung(self.conn))
        kategorien = checkliste.struktur(veranstaltung)
        if kategorien != self._checkliste_kategorien:
            self._checkliste_aufbauen(kategorien)
        erledigt = checkliste.erledigte(veranstaltung)
        hinweise = hinweise_erstellt(veranstaltung)
        self._checkliste_laedt = True
        try:
            for kennung, zeile in self.checkliste_zeilen.items():
                zeile.haken.setChecked(kennung in erledigt)
                zeile.hinweis_setzen(hinweise.get(kennung, ""))
            for kat in kategorien:
                offen = not kat.punkte or any(p.kennung not in erledigt for p in kat.punkte)
                self.checkliste_koepfe[kat.schluessel].setChecked(
                    self._checkliste_klappstand.get(kat.schluessel, offen))
        finally:
            self._checkliste_laedt = False
        self._checkliste_stand_anzeigen(erledigt)
        self._web_zeigen(lies_pruefungsdatum((veranstaltung or {}).get("datum")))
        versteckt = checkliste.anzahl_ausgeblendet(checkliste.eigene_lesen(veranstaltung))
        self.checkliste_einblenden_btn.setEnabled(versteckt > 0)
        self.checkliste_einblenden_btn.setText(
            f"Ausgeblendetes zeigen ({versteckt})" if versteckt else "Ausgeblendetes zeigen")

    def _web_zeigen(self, datum) -> None:
        """Der wichtigste Hinweis zur Web-Version, derselbe wie im Überblick."""
        fehlen = datum != _heute() or bool(berechne_auswertung(self.conn)[1])
        hinweise = desktop_container.ueberblick_hinweise(datum, fehlen) if self._web else []
        hinweise.sort(key=lambda h: not h.vorn)
        self.web_btn.setVisible(bool(hinweise))
        if hinweise:
            self.web_btn.setText(text_ohne_kuerzel(hinweise[0].titel))
            self.web_btn.setAccessibleName(hinweise[0].titel)
            self.web_btn.setToolTip(_klartext_tooltip(hinweise[0].text))
            self._web_auswahl = hinweise[0].auswahl

    def showEvent(self, event) -> None:  # type: ignore[override]  # noqa: N802
        super().showEvent(event)
        if self._einstieg_offen:
            QTimer.singleShot(0, self, self._einstieg_zeigen)  # erst angeordnet stimmen die Maße

    def _einstieg_zeigen(self) -> None:
        """Rollt beim ersten Anzeigen zur Kategorie, die zum Prüfungsdatum passt. Auf- und Zugeklapptes bleibt."""
        if not self._einstieg_offen or not self.isVisible():
            return
        self._einstieg_offen = False
        schluessel, _frueher = checkliste.einstieg(self._checkliste_kategorien, set(), self._tage())
        if schluessel is not None and not self._checkliste_bildlauf.verticalScrollBar().value():  # noch nicht gerollt
            self._nach_oben_rollen(schluessel)

    def _tage(self) -> int | None:
        """Tage bis zur Prüfung, None ohne lesbares Datum."""
        datum = lies_pruefungsdatum((get_veranstaltung(self.conn) or {}).get("datum"))
        return None if datum is None else (datum - _heute()).days

    def _nach_oben_rollen(self, schluessel: str) -> None:
        """Die Kategorie steht danach ganz oben (oder so weit oben, wie die Liste reicht)."""
        bereich = self._checkliste_bildlauf
        self._checkliste_liste.activate()
        karte = self.checkliste_koepfe[schluessel].parentWidget()
        bereich.verticalScrollBar().setValue(karte.mapTo(bereich.widget(), QPoint(0, 0)).y())

    def _kategorie_oeffnen(self, schluessel: str) -> None:
        self._einstieg_offen = False
        kopf = self.checkliste_koepfe[schluessel]
        kopf.setChecked(True)
        kopf.setFocus()
        # Gleich und nach dem Anordnen: Eben erst Aufgeklapptes hat noch keine Höhe.
        self._nach_oben_rollen(schluessel)
        QTimer.singleShot(0, kopf, lambda: self._nach_oben_rollen(schluessel))

    def _frueheres_zeigen(self) -> None:
        if self._frueher_offen:
            self._kategorie_oeffnen(self._frueher_offen[0])

    def zur_checkliste(self) -> None:
        """Klappt die Kategorie auf, in der der nächste offene Punkt steht - derselbe wie im Überblick, passend zum
        Datum -, und setzt den Fokus darauf (sind alle erledigt, bleibt der Zustand)."""
        self.aktualisieren()
        punkte, _frueher = checkliste.naechste_punkte(get_veranstaltung(self.conn), self._tage(), 1)
        for kat in self._checkliste_kategorien:
            if punkte and punkte[0][0] in kat.punkte:
                self._kategorie_oeffnen(kat.schluessel)
                return

    def _checkliste_aufbauen(self, kategorien: list) -> None:
        """Baut Kategorien und Punkte neu auf (nur wenn sich die Struktur geändert hat)."""
        self._checkliste_kategorien = kategorien
        fokus = self.focusWidget()  # der Neuaufbau löscht z. B. den gerade gedrückten Knopf „Ausblenden“
        kategorie = next((k for k, inhalt in self.checkliste_inhalte.items()
                          if fokus is not None and inhalt.isAncestorOf(fokus)), None)
        liste = self._checkliste_liste
        while liste.count():
            karte = liste.takeAt(0).widget()  # None beim Dehner am Ende
            if karte is not None:
                karte.setParent(None)
                karte.deleteLater()
        for merker in (self.checkliste_zeilen, self.checkliste_felder, self.checkliste_koepfe,
                       self.checkliste_inhalte, self._nur_anpassen, self._zeilenknoepfe):
            merker.clear()
        for kat in kategorien:
            karte = self._kategorie_karte(kat)
            liste.addWidget(karte)
            karte.show()  # gleich: Ordnet Qt vorher an, ist der Inhalt leer und der Ausschnitt springt nach oben
        liste.addStretch()
        if self._anpassen:
            self._anpassknoepfe_bauen()
        else:
            self._tab_folge_setzen()
        if kategorie is not None and self.isVisible():
            ziel = self.checkliste_koepfe.get(kategorie, self.fertig_btn)
            QTimer.singleShot(0, ziel, ziel.setFocus)  # erst sichtbar kann er den Fokus nehmen

    def _kategorie_karte(self, kat: checkliste.Kategorie) -> Karte:
        kopf = QToolButton()
        kopf.setObjectName("kategorieKopf")
        kopf.setCheckable(True)
        kopf.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        kopf.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        symbol_setzen(kopf, "chevron-right")
        inhalt = QWidget()
        zeilen = QVBoxLayout(inhalt)
        zeilen.setContentsMargins(4, 0, 0, 4)
        zeilen.setSpacing(6)
        for punkt in kat.punkte:
            zeile = self._punkt_zeile(punkt)
            zeilen.addWidget(trennlinie())
            zeilen.addWidget(zeile)
        inhalt.hide()
        kopf.toggled.connect(lambda an, k=kat.schluessel: self._checkliste_klappen(k, an))
        self.checkliste_koepfe[kat.schluessel] = kopf
        self.checkliste_inhalte[kat.schluessel] = inhalt
        karte = Karte()
        karte.inhalt.setContentsMargins(12, 6, 16, 6)
        karte.inhalt.setSpacing(4)
        karte.inhalt.addWidget(kopf)
        karte.inhalt.addWidget(inhalt)
        return karte

    def _tab_folge_setzen(self) -> None:
        """Tab folgt der Anzeige: Kategorie, je Punkt der Haken und sein Knopf, zuletzt die Knöpfe der Kategorie."""
        folge: list[QWidget] = []
        for kat in self._checkliste_kategorien:
            folge.append(self.checkliste_koepfe[kat.schluessel])
            for punkt in kat.punkte:
                folge += [self.checkliste_zeilen[punkt.kennung].haken, *self._zeilenknoepfe.get(punkt.kennung, ())]
            folge += self._zeilenknoepfe.get(kat.schluessel, ())
        for vorher, nachher in zip(folge, folge[1:], strict=False):
            QWidget.setTabOrder(vorher, nachher)

    def _anpassknoepfe_bauen(self) -> None:
        """Die Knöpfe von „Liste anpassen“, erst beim ersten Mal: Sie kosten sonst bei jedem Designwechsel mit."""
        for kat in self._checkliste_kategorien:
            for punkt in kat.punkte:
                knopf = self._entfernen_knopf(punkt)
                self.checkliste_zeilen[punkt.kennung].rechts_anfuegen(knopf)
                self._nur_anpassen.append(knopf)
                self._zeilenknoepfe[punkt.kennung] = [knopf]
            fuss = self._kategorie_fuss(kat)
            self._zeilenknoepfe[kat.schluessel] = fuss.findChildren(QPushButton)
            self.checkliste_inhalte[kat.schluessel].layout().addWidget(fuss)
            self._nur_anpassen.append(fuss)
        self._tab_folge_setzen()

    def _kategorie_fuss(self, kat: checkliste.Kategorie) -> UmbruchReihe:
        neu_btn = QPushButton("Punkt hinzufügen…")
        neu_btn.clicked.connect(lambda _=False, k=kat.schluessel: self._checkliste_punkt_hinzufuegen(k))
        if kat.eigen:
            weg_btn = link_knopf("Kategorie löschen")
            weg_btn.clicked.connect(lambda _=False, k=kat.schluessel: self._checkliste_kategorie_loeschen(k))
        else:
            weg_btn = link_knopf("Kategorie ausblenden")
            weg_btn.clicked.connect(lambda _=False, k=kat.schluessel: self._checkliste_ausblenden(k, "Kategorie"))
        for knopf in (neu_btn, weg_btn):
            knopf.setAccessibleName(f"{knopf.text()} – {kat.titel}")
        return UmbruchReihe(neu_btn, weg_btn)

    def _entfernen_knopf(self, punkt: checkliste.Punkt) -> QPushButton:
        if punkt.eigen:
            entfernen = link_knopf("Löschen")
            entfernen.setToolTip("Diesen eigenen Punkt löschen")
            entfernen.clicked.connect(lambda: self._checkliste_punkt_loeschen(punkt.kennung))
        else:
            entfernen = link_knopf("Ausblenden")
            entfernen.setToolTip("Diesen Punkt ausblenden (für diesen Termin; über „Ausgeblendetes zeigen“ wieder da)")
            entfernen.clicked.connect(lambda: self._checkliste_ausblenden(punkt.kennung, "Punkt"))
        entfernen.setAccessibleName(f"{entfernen.text()} – {punkt.text}")
        return entfernen

    def _punkt_zeile(self, punkt: checkliste.Punkt) -> HakenZeile:
        zeile = HakenZeile(punkt.text)
        if not punkt.eigen and "OMA" in punkt.text:
            # Kürzel erklären (UX-Test 12/2026, G10); der Text selbst bleibt, er steht auch in der PDF.
            zeile.setToolTip("OMA ist die Online-Meldeannahme im Internet, CSV eine einfache Tabellendatei "
                             "(z. B. aus Excel).")
        zeile.haken.toggled.connect(self._checkliste_geaendert)
        self.checkliste_zeilen[punkt.kennung] = zeile
        self.checkliste_felder[punkt.kennung] = zeile.haken
        return zeile

    def _checkliste_klappen(self, schluessel: str, auf: bool) -> None:
        self.checkliste_inhalte[schluessel].setHidden(not auf)
        symbol_setzen(self.checkliste_koepfe[schluessel], "chevron-down" if auf else "chevron-right")
        if not self._checkliste_laedt:
            self._checkliste_klappstand[schluessel] = auf

    def _checkliste_stand_anzeigen(self, erledigt: set[str]) -> None:
        alle = checkliste.alle_kennungen(self._checkliste_kategorien)
        fertig = len(erledigt & set(alle))
        self.checkliste_stand.setText(f"{fertig} von {len(alle)} erledigt")
        self.balken.setzen(fertig, len(alle))
        _schluessel, self._frueher_offen = checkliste.einstieg(self._checkliste_kategorien, erledigt, self._tage())
        anzahl = len(self._frueher_offen)
        self.frueher_btn.setText("Weiter oben ist noch 1 Punkt offen" if anzahl == 1
                                 else f"Weiter oben sind noch {anzahl} Punkte offen")
        self.frueher_btn.setHidden(not anzahl)
        for kat in self._checkliste_kategorien:
            kennungen = {p.kennung for p in kat.punkte}
            self.checkliste_koepfe[kat.schluessel].setText(
                f" {text_ohne_kuerzel(kat.titel)} – {len(erledigt & kennungen)} von {len(kennungen)}")

    def _checkliste_geaendert(self, *_an) -> None:
        if self._checkliste_laedt:
            return
        erledigt = {k for k, feld in self.checkliste_felder.items() if feld.isChecked()}
        reihenfolge = checkliste.alle_kennungen(self._checkliste_kategorien)
        if self._checkliste_speichern(checkliste=checkliste.als_text(erledigt, reihenfolge)):
            self._checkliste_stand_anzeigen(erledigt)

    def _checkliste_speichern(self, **felder) -> bool:
        try:
            _aktualisiere_veranstaltung_feld(self.conn, **felder)
        except Exception as exc:  # noqa: BLE001 - Datenbankfehler als Meldung statt Absturz
            _db_fehler_anzeigen(self, exc)
            self.aktualisieren()
            return False
        return True

    def _checkliste_eigene_aendern(self, aenderung, **weitere) -> None:
        """Wendet `aenderung(eigene)` auf die eigenen Kategorien/Punkte an und speichert; die
        Haken gelöschter Punkte entfallen mit."""
        veranstaltung = get_veranstaltung(self.conn)
        try:
            eigene = aenderung(checkliste.eigene_lesen(veranstaltung))
        except ValueError as fehler:
            self.status_label.setText(str(fehler))
            return
        nach = dict(veranstaltung or {}, checkliste_eigene=checkliste.eigene_als_text(eigene))
        gueltig = checkliste.alle_kennungen(checkliste.struktur(nach))
        felder = {"checkliste_eigene": nach["checkliste_eigene"],
                  "checkliste": checkliste.als_text(checkliste.erledigte(veranstaltung), gueltig)}
        felder.update(weitere)
        if self._checkliste_speichern(**felder):
            self.aktualisieren()

    def _checkliste_kategorie_hinzufuegen(self) -> None:
        name, ok = _text_abfragen(
            self, "Kategorie hinzufügen", "Name der neuen Kategorie:",
            f"Der Name darf höchstens {checkliste.MAX_NAME} Zeichen lang sein.", checkliste.MAX_NAME,
            "Bitte einen Namen eingeben.")
        if ok and name.strip():
            self._checkliste_eigene_aendern(lambda e: checkliste.kategorie_hinzufuegen(e, name))

    def _checkliste_punkt_hinzufuegen(self, schluessel: str) -> None:
        text, ok = _text_abfragen(
            self, "Punkt hinzufügen", "Text des neuen Punkts:",
            f"Der Text darf höchstens {checkliste.MAX_TEXT} Zeichen lang sein.", checkliste.MAX_TEXT,
            "Bitte einen Text eingeben.")
        if ok and text.strip():
            self._checkliste_klappstand[schluessel] = True
            self._checkliste_eigene_aendern(lambda e: checkliste.punkt_hinzufuegen(e, schluessel, text))

    def _name(self, kennung: str) -> str:
        """Text des Punkts bzw. Titel der Kategorie, für die Rückfragen (UX-Test 12/2026, B13)."""
        return next(name for kat in self._checkliste_kategorien
                    for k, name in ((kat.schluessel, kat.titel), *((p.kennung, p.text) for p in kat.punkte))
                    if k == kennung)

    def _checkliste_punkt_loeschen(self, kennung: str) -> None:
        if _ja_nein(self, "Punkt löschen", f"Den eigenen Punkt „{self._name(kennung)}“ löschen?"):
            self._checkliste_eigene_aendern(lambda e: checkliste.punkt_loeschen(e, kennung))

    def _checkliste_ausblenden(self, kennung: str, art: str) -> None:
        """Blendet einen vorgegebenen Punkt oder eine vorgegebene Kategorie für diesen Termin aus
        (Haken darauf entfallen); „Ausgeblendetes zeigen“ stellt alles wieder her."""
        if not _ja_nein(self, f"{art} ausblenden",
                        f"{'Den' if art == 'Punkt' else 'Die'} {art} „{self._name(kennung)}“ für diesen Termin "
                        "ausblenden? "
                        "Über „Ausgeblendetes zeigen“ lässt sich alles wieder einblenden."
                        + (" Eigene Punkte darin bleiben gespeichert, sind aber ebenfalls ausgeblendet."
                           if art == "Kategorie" else "")):
            return
        self._checkliste_klappstand.pop(kennung, None)
        self._checkliste_eigene_aendern(lambda e: checkliste.ausblenden(e, kennung))

    def _checkliste_alle_einblenden(self) -> None:
        self._checkliste_eigene_aendern(checkliste.alle_einblenden)

    def _checkliste_kategorie_loeschen(self, schluessel: str) -> None:
        if _ja_nein(self, "Kategorie löschen",
                    f"Die eigene Kategorie „{self._name(schluessel)}“ mit allen ihren Punkten löschen?"):
            self._checkliste_klappstand.pop(schluessel, None)
            self._checkliste_eigene_aendern(lambda e: checkliste.kategorie_loeschen(e, schluessel))

    def _checkliste_zuruecksetzen(self) -> None:
        if not any(feld.isChecked() for feld in self.checkliste_felder.values()):
            return
        if not _ja_nein(self, "Haken entfernen", "Alle Haken der Checkliste dieses Termins entfernen?"):
            return
        for feld in self.checkliste_felder.values():
            feld.setChecked(False)  # speichert über _checkliste_geaendert
