"""
Startfenster der Desktop-Oberfläche: Übersicht der vorhandenen Termine zum Öffnen und Löschen, neuen Termin
anlegen, andere Datei öffnen, Demoprüfung, Einstellungen und Hilfe. Am 24.12.2026 aus app.py
ausgelagert; den Ablauf darum (Demoprüfung, Terminwechsel) steuert weiter app.py.

Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

import contextlib
import datetime
import os
import re
import sqlite3
from collections import Counter

from PySide6.QtCore import QEvent, QFile, QSize, Qt, QTimer
from PySide6.QtGui import QFontMetrics, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

import desktop_container
import desktop_sicherungsvermerk
from db import (
    GRUND_ZEICHEN,
    GRUND_ZU_GROSS,
    ZEICHEN_TEXT,
    datum_anzeige,
    init_db,
    lies_pruefungsdatum,
    liste_termine,
    set_veranstaltung,
    termine_ordner,
)
from db_sicherung import fassung_im_ordner, kopie_als_termin, reste_entfernen, unterbrochene_ersetzungen
from desktop_bausteine import (
    AktionsLeiste,
    AnsichtsKopf,
    FussLeiste,
    HinweisZeile,
    Karte,
    RollBereich,
    UmbruchLabel,
    als_hauptknopf,
    enter_loest_knopf_aus,
    tabelle_einrichten,
    zeilenhoehe,
    zelle_ausstatten,
)
from desktop_darstellung import GRUNDSCHRIFT_PT, zeilen_melder
from desktop_dialoge import HilfeDialog, VeranstaltungsDialog
from desktop_dialoge_basis import _groesse_auf_bildschirm_begrenzen
from desktop_einstellungen import EinstellungenDialog
from desktop_richter_handy import VorbereitenDialog
from desktop_gemeinsam import (
    KopfBalken,
    _ausfuehren,
    _heute,
    _ja_nein,
    _klartext_fehler,
    _klartext_tooltip,
    _pfad_anzeige,
    symbol_setzen,
    tab_verlaesst_tabelle,
    zugaengliche_namen_setzen,
)
from desktop_verwaltung import Wiederherstellung


def _termin_datei_anlegen(dialog) -> None:
    """Rückruf für VeranstaltungsDialog beim Anlegen: legt die Termin-Datei an, solange
    sie noch nicht existiert (ob eine vorhandene Datei geöffnet werden soll, hat der Dialog
    schon gefragt; entsteht sie erst danach, wird nichts angelegt und nichts geöffnet). Scheitert das Anlegen (z. B. Ordner fehlt, Datenträger schreibgeschützt),
    wird eine halb angelegte Datei wieder entfernt und der Fehler an den Dialog gemeldet,
    der dann mit allen Eingaben offen bleibt (Desktop-Prüfung 14.10.2026)."""
    pfad = dialog.pfad_feld.text().strip()
    if os.path.exists(pfad):
        return
    try:
        conn = init_db(pfad)
        try:
            set_veranstaltung(conn, **dialog.veranstaltung_werte())
        finally:
            conn.close()
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(pfad)
        raise
    desktop_sicherungsvermerk.vergessen(pfad)
    dialog.termin_angelegt = True


def _tage_text(datum: str | None) -> str:
    """„heute“, „morgen“ oder „in 14 Tagen“; leer für vergangene Termine und ohne lesbares Datum."""
    try:
        tage = (datetime.date.fromisoformat(datum or "") - _heute()).days
    except ValueError:
        return ""
    return {0: "heute", 1: "morgen"}.get(tage, f"in {tage} Tagen" if tage > 1 else "")


_MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
           "November", "Dezember")
#: „6.3.“, „06.03“, „6.3.27“ oder „6.3.2027“
_TAG_MONAT = re.compile(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{0,4}))?")


def _wort_im_datum(wort: str, tag: datetime.date) -> bool:
    """Ob ein Wort der Terminsuche zum Datum passt (UX-Test 12/2026, B11). Tag und Monat zählen als Zahlen: „6.3.“
    findet den 06.03., aber nicht den 16.03. Während des Tippens genügt der Anfang von Monat und Jahr."""
    if re.fullmatch(r"\d{1,2}\.", wort):
        return int(wort[:-1]) in (tag.day, tag.month)
    treffer = _TAG_MONAT.fullmatch(wort)
    if treffer and int(treffer[2]) <= 12:
        monat, jahr = treffer[2], treffer[3]
        if int(treffer[1]) != tag.day:
            return False
        if jahr is None and len(monat) == 1 and (str(tag.month).startswith(monat) or f"{tag.month:02}".startswith(monat)):
            return True
        return int(monat) == tag.month and (str(tag.year).startswith(jahr or "") or jahr == f"{tag.year % 100:02}")
    monat = _MONATE[tag.month - 1].casefold()
    return any(wort in text for text in (f"{tag:%d.%m.%Y}", tag.isoformat(), monat, monat.replace("ä", "ae")))


def _zusaetze_gleicher_termine(termine: list) -> dict[str, str]:
    """Unterscheidender Zusatz (Pfad -> Text) für Termine mit gleichem Verein und Datum, z. B. eine als Kopie
    importierte Sicherung: „Kopie vom 01.03.2027, 14:20“ (oder „Kopie aus einer Sicherung“) wie in der Seitenleiste. Ist nichts vermerkt
    (ältere Version, umbenannt), „Kopie 2, unverändert seit der Sicherung vom 01.03.2027“ (UX-Test 12/2026, B19)."""
    gruppen: dict[tuple[str, str], list] = {}
    for t in termine:
        if t.lesbar and t.verein:
            gruppen.setdefault((" ".join(t.verein.split()).casefold(), t.datum or ""), []).append(t)
    zusaetze = {t.pfad: text for t in termine if (text := desktop_sicherungsvermerk.kopie_text(t.pfad))}
    for gruppe in gruppen.values():
        if len(gruppe) < 2:
            continue
        texte = {}
        for t in gruppe:
            if t.pfad in zusaetze:
                texte[t.pfad] = zusaetze[t.pfad]
                continue
            fassung = fassung_im_ordner(t.pfad)
            # Die Dateizeit sagt bei einer zurückgeholten Kopie nur, wann sie importiert wurde.
            stand = (f"unverändert seit der Sicherung vom {fassung.gesichert:%d.%m.%Y}"
                     if fassung.unveraendert and fassung.gesichert
                     else f"zuletzt benutzt {fassung.zeit:%d.%m.%Y, %H:%M}" if fassung.zeit else "")
            nummer = re.search(r" \((\d+)\)$", os.path.splitext(t.dateiname)[0])
            texte[t.pfad] = ", ".join(x for x in (f"Kopie {nummer[1]}" if nummer else "", stand) if x)
        haeufig = Counter(texte.values())
        for t in gruppe:
            text = texte[t.pfad]
            zusaetze[t.pfad] = (text if text and haeufig[text] == 1
                                else f"{text}, {t.dateiname}" if t.pfad in zusaetze else t.dateiname)
    return zusaetze


#: Was der Kasten zur Web-Version nur mit einem geöffneten Termin tun kann (desktop_container.start_kasten)
_MIT_TERMIN = ("starten", "veroeffentlichen", "holen")

#: Höhe der Titelleiste mit etwas Luft; vor dem Anzeigen kennt Qt sie noch nicht
_TITELLEISTE = 40
#: So hoch bleiben die beiden Karten unten auch auf dem kleinsten Bildschirm, dann rollen sie
_KARTEN_MINDESTENS = 90
_KARTEN_ALLERMINDESTENS = 50


class _KartenBereich(RollBereich):
    """So hoch wie die Karten darin. Reicht der Bildschirm nicht, wird er niedriger, und sie rollen."""

    def __init__(self, zeile: QWidget):
        super().__init__(zeile)
        self.setMinimumHeight(0)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        self.mindestens = _KARTEN_MINDESTENS

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.widget().minimumSizeHint()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        inhalt = self.widget().minimumSizeHint()
        return QSize(inhalt.width(), min(inhalt.height(), self.mindestens))

    def eventFilter(self, objekt, ereignis) -> bool:  # type: ignore[override]  # noqa: N802
        if objekt is self.widget() and ereignis.type() == QEvent.LayoutRequest:  # der Text einer Karte ist länger oder kürzer
            self.updateGeometry()
        return super().eventFilter(objekt, ereignis)


class StartDialog(QDialog):
    """Startfenster: Übersicht aller vorhandenen Termine aus dem Standard-Ordner (siehe
    db.termine_ordner) zum Öffnen/Löschen, sowie neuen Termin anlegen oder eine
    Termin-Datei an anderer Stelle öffnen (z. B. von einem USB-Stick)."""

    def __init__(self, parent=None, aktueller_pfad: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("SHS Prüfungsprogramm")
        self.pfad: str | None = None
        # "Demoprüfung" gewählt - der Aufrufer startet dann die Demo (desktop_demo).
        self.demo_angefordert = False
        # True, wenn `pfad` eben erst über „Neuen Termin anlegen“ entstanden ist - siehe
        # HauptFenster._neu_angelegten_termin_entfernen.
        self.neu_angelegt = False
        self._termine: list = []
        # Nur gesetzt, wenn der Dialog aus einem bereits offenen Hauptfenster heraus
        # („Anderer Termin“) gestartet wurde - siehe _termin_loeschen.
        self._aktueller_pfad = aktueller_pfad

        self._knoepfe_aufbauen()
        self._liste_aufbauen()
        self._layout_aufbauen()
        enter_loest_knopf_aus(self)
        QShortcut(QKeySequence.Find, self, activated=self.suche_feld.setFocus)
        QShortcut(QKeySequence.HelpContents, self, activated=self._hilfe_zeigen)
        self._aktualisieren()
        # Nur beim Start (Marco 24.12.2026): Danach markiert _aktualisieren nur dann von selbst eine Zeile, wenn der
        # markierte Termin wegfällt (z. B. durch die Suche: oberster Treffer) oder ein einziger übrig bleibt.
        # Ist heute Prüfung, ist dieser Termin markiert, nicht der oberste (UX-Test 27.12.2026, T5).
        heute = next((zeile for zeile, t in enumerate(self._angezeigt) if self._ist_heute(t)), 0)
        if self._angezeigt and self._angezeigt[heute].lesbar:
            self.tabelle.selectRow(heute)
        self._groesse_nach_schrift()
        self.tabelle.setFocus()

    def _groesse_nach_schrift(self) -> None:
        """Fenstergröße passend zur Schriftgröße, höchstens so groß wie der Bildschirm. Bei großer Schrift breiter,
        sonst brechen Titel, Demo-Hinweis und Speicherort um und die Liste schrumpft."""
        self._schrift_pt = QApplication.font().pointSizeF()
        breite = int(820 * self._schrift_pt / GRUNDSCHRIFT_PT)
        # Zweimal: Vor dem Anzeigen erfahren die umbrechenden Texte ihre Breite nicht. Ohne neues Messen verlangen
        # sie zu viel Höhe, und das Fenster wird größer als gewünscht.
        for _ in range(2):
            _groesse_auf_bildschirm_begrenzen(self, max(820, breite), 640)
            self.layout().activate()
            unten = self.karten_bereich.widget()  # die Rollfläche gibt ihre Breite sonst erst beim Anzeigen weiter
            unten.resize(self.karten_bereich.width(), unten.height())
            for flaeche in (unten, *unten.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)):
                flaeche.layout().activate()
            for karte in self.findChildren(Karte):
                karte.inhalt.activate()  # sonst messen die Texte darin mit der Breite 640 statt mit ihrer eigenen
            self.titelzeile.unterzeile_setzen("")  # und die Titelzeile ließe ihre Knöpfe umbrechen, obwohl sie daneben passen
            self.titelzeile.updateGeometry()
            for text in self.findChildren(UmbruchLabel):
                text.setText(text.text())
            self.layout().activate()
            self._hoehe_anpassen()
        self._eigene_groesse = self.size()  # weicht das Fenster davon ab, hat der Nutzer daran gezogen

    def _groesse_nach_schriftwechsel(self) -> None:
        """Bestimmt die Größe neu, wenn die Schrift gewechselt hat. Was der Nutzer größer gezogen hat, bleibt."""
        if self._schrift_pt == QApplication.font().pointSizeF() or self.isMaximized() or self.isFullScreen():
            return
        gezogen = self.size() if self.size() != self._eigene_groesse else None
        self._groesse_nach_schrift()
        if gezogen is not None:
            self.resize(self.size().expandedTo(gezogen))
        self._in_den_bildschirm()

    def _knoepfe_aufbauen(self) -> None:
        self.neu_btn = QPushButton("Neuen Termin anlegen…")
        self.neu_btn.clicked.connect(self._neuer_termin)
        self.andere_datei_btn = QPushButton("Andere Termin-Datei öffnen…")
        self.andere_datei_btn.setToolTip("Öffnet eine Termin-Datei von einem anderen Ort, z. B. vom USB-Stick")
        self.andere_datei_btn.clicked.connect(self._andere_datei_oeffnen)
        # Marco 27.12.2026: auf einem neuen Rechner gibt es noch keinen Termin, in dem man „Datensicherung“ öffnen könnte.
        # Zweimal: groß in der leeren Liste, sonst unauffällig neben der Suche.
        self.sicherung_btn, self.sicherung_leer_btn = (QPushButton("Sicherung wiederherstellen…") for _ in range(2))
        for knopf in (self.sicherung_btn, self.sicherung_leer_btn):
            knopf.setToolTip("Holt Termine aus einer Sicherungsdatei zurück, die du unter „Datensicherung“ erstellt hast")
            knopf.clicked.connect(self._sicherung_wiederherstellen)
        self.uebernehmen_btn = QPushButton("Kopie übernehmen")
        self.uebernehmen_btn.setToolTip("Legt den bisherigen Stand wieder in die Liste. Es wird nichts überschrieben, die Kopie bleibt erhalten")
        self.uebernehmen_btn.clicked.connect(self._unterbrochene_uebernehmen)
        self.ausblenden_btn = QPushButton("Ausblenden")
        self.ausblenden_btn.setToolTip("Zeigt diesen Hinweis nicht mehr. Die Kopie bleibt im Ordner „Auto-Sicherung“")
        self.ausblenden_btn.clicked.connect(self._unterbrochene_ausblenden)
        self.oeffnen_btn = QPushButton("Öffnen")
        self.oeffnen_btn.clicked.connect(self._termin_oeffnen)
        self.loeschen_btn = QPushButton("Löschen…")
        self.loeschen_btn.clicked.connect(self._termin_loeschen)
        self.demo_btn = QPushButton("Demoprüfung")
        self.demo_btn.setToolTip(
            "Spielt einmal einen kompletten Prüfungstag mit erfundenen Daten vor – "
            "deine Termine bleiben unverändert."
        )
        symbol_setzen(self.demo_btn, "school")
        self.demo_btn.clicked.connect(self._demo_waehlen)
        # Marco 10.11.2026 (UI-Abgleich): Schrift und Design müssen sich auch ohne geöffneten Termin
        # einstellen lassen. Seit 23.12.2026 als Knöpfe statt als Menüs „Ansicht“ und „Hilfe“.
        self.einstellungen_btn = QPushButton("Einstellungen")
        self.einstellungen_btn.setToolTip("Schriftgröße, Design, Sicherheit und Dateien, Version und Updates")
        self.einstellungen_btn.clicked.connect(self._einstellungen_zeigen)
        # Marco 25.12.2026: zu Hause vorbereiten, am Prüfungstag nur starten; dafür braucht es keinen Termin.
        self.web_btn = QPushButton("Vorbereiten…")
        self.web_btn.setAccessibleName("Web-Version für die Richter vorbereiten")
        self.web_btn.clicked.connect(self._web_vorbereiten)
        self.hilfe_btn = QPushButton("Hilfe")
        self.hilfe_btn.setToolTip("Hilfe anzeigen (F1), mit „PO Stand“")
        self.hilfe_btn.clicked.connect(self._hilfe_zeigen)

    def _liste_aufbauen(self) -> None:
        """Terminliste mit Suche, Knöpfe zum markierten Termin in der Fußleiste."""
        self.tabelle = QTableWidget(0, 4)
        self.tabelle.setHorizontalHeaderLabels(["Datum", "Verein", "Ort", "Teilnehmer"])
        tabelle_einrichten(self.tabelle)
        tab_verlaesst_tabelle(self.tabelle)
        self.tabelle.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabelle.setSelectionMode(QTableWidget.SingleSelection)
        self.tabelle.setMinimumHeight(100)
        self.tabelle.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)  # gibt bei wenig Platz zuerst nach
        self.tabelle.itemSelectionChanged.connect(self._auswahl_geaendert)
        self.tabelle.itemDoubleClicked.connect(self._termin_oeffnen)
        # Teil 7 Nr. 8: Enter in der Liste öffnet den markierten Termin (sonst griffe der
        # Standardknopf „Neuen Termin anlegen…“).
        self.tabelle.installEventFilter(self)
        self.tabelle.viewport().installEventFilter(self)  # Spaltenbreiten folgen der Fensterbreite
        # Marco 10.11.2026 (UI-Abgleich): bei vielen Terminen Suche (Verein, Ort, Datum) und
        # Sortierung per Klick auf die Spaltenüberschrift; Standard bleibt „neueste oben“.
        self._angezeigt: list = []
        self._zusaetze: dict[str, str] = {}
        zeilen_melder.geaendert.connect(self._zeilenhoehen_setzen)
        self._sortspalte: int | None = None
        self._sortaufsteigend = True
        self.tabelle.horizontalHeader().setSectionsClickable(True)
        self.tabelle.horizontalHeader().sectionClicked.connect(self._spalte_geklickt)
        self.leer_label = UmbruchLabel(name="leise")
        self.sicherung_label = UmbruchLabel("Neuer Rechner? Hier holst du deine Termine aus einer Sicherung.")
        self.suche_feld = QLineEdit()
        self.suche_feld.setPlaceholderText("Suche nach Verein, Ort oder Datum")
        self.suche_feld.setClearButtonEnabled(True)
        self.suche_feld.textChanged.connect(self._suche_geaendert)
        self.suche_feld.installEventFilter(self)
        self.fuss = FussLeiste("Termin anklicken, dann „Öffnen“. Ein Doppelklick öffnet ihn gleich.",
                               AktionsLeiste(self.oeffnen_btn, self.loeschen_btn))
        zugaengliche_namen_setzen(self, {
            "tabelle": "Terminliste",
            "suche_feld": "Suche nach Verein, Ort oder Datum",
        })

    def _layout_aufbauen(self) -> None:
        # Großer Beagle (Marco 01.11.2026, Erscheinungsbild „Beagle“).
        self.kopf = KopfBalken("SHS-Prüfungsprogramm", "Prüfungen im Spürhundsport verwalten", bildgroesse=52)
        self.kopf.knopf_hinzufuegen(self.einstellungen_btn, "menue-einstellungen")
        self.kopf.knopf_hinzufuegen(self.hilfe_btn, "help-circle")

        self._unterbrochen: list = []
        self.unterbrochen_hinweis = HinweisZeile("fehlt", AktionsLeiste(self.uebernehmen_btn, self.ausblenden_btn))
        liste = Karte()
        liste.inhalt.setContentsMargins(8, 6, 8, 8)
        liste.inhalt.addWidget(self.leer_label)
        neuer_rechner = QHBoxLayout()
        neuer_rechner.setSpacing(8)
        neuer_rechner.addWidget(self.sicherung_label, 1)
        neuer_rechner.addWidget(self.sicherung_leer_btn)
        liste.inhalt.addLayout(neuer_rechner)
        liste.inhalt.addWidget(self.tabelle, 1)
        liste.inhalt.addStretch()  # hält den Text oben, solange die leere Tabelle ausgeblendet ist
        demo, self.web_karte = Karte(), Karte()
        self.web_titel, self.web_text = UmbruchLabel(name="zeilenTitel"), UmbruchLabel(name="leise")
        # Der Knopf steht unter dem Text: Daneben ließe ein langer („Termin öffnen und veröffentlichen…“) dem Text nur eine schmale Spalte,
        # und die hohe Karte nähme der Terminliste den Platz.
        for karte, titel, text, knopf in (
                (demo, UmbruchLabel("Zum ersten Mal hier?", name="zeilenTitel"),
                 UmbruchLabel("Die Demoprüfung zeigt einen ganzen Prüfungstag mit erfundenen Daten.", name="leise"), self.demo_btn),
                (self.web_karte, self.web_titel, self.web_text, self.web_btn)):
            karte.inhalt.setContentsMargins(14, 6, 14, 8)  # knapp: Auf 1280x720 muss das Fenster auch in „Sehr groß“ passen
            karte.inhalt.setSpacing(0)
            karte.inhalt.addWidget(titel)
            karte.inhalt.addWidget(text)
            karte.inhalt.addStretch()  # sind die Karten verschieden hoch, bleiben Titel und Text beisammen
            karte.inhalt.addSpacing(4)
            karte.inhalt.addWidget(knopf, 0, Qt.AlignLeft)
        # UX-Test 02.10.2026, U14: Laien fanden das Design "Hoher Kontrast" nicht.
        self.hinweis_label = UmbruchLabel(name="leise")
        self._speicherort = _pfad_anzeige(str(termine_ordner()))
        self.hinweis_label.setToolTip(_klartext_tooltip(self._speicherort))
        self._speicherort_zeigen()

        innen = QVBoxLayout()
        innen.setContentsMargins(14, 10, 14, 10)
        # Ausdrücklich: Ohne eigenen Wert übernähme es den Abstand 0 des äußeren Layouts.
        innen.setSpacing(8)
        self.titelzeile = AnsichtsKopf("Deine Termine", neben=(self.andere_datei_btn,), haupt=self.neu_btn)
        innen.addWidget(self.titelzeile)
        innen.addWidget(self.unterbrochen_hinweis)
        suche = QHBoxLayout()
        suche.setSpacing(8)
        suche.addWidget(self.suche_feld, 1)
        suche.addWidget(self.sicherung_btn)
        self.sicherung_btn.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)  # nicht höher als das Suchfeld
        innen.addLayout(suche)
        innen.addWidget(liste, 1)
        innen.addWidget(self.fuss)
        zeile = QWidget()
        karten = QHBoxLayout(zeile)  # nebeneinander: übereinander wäre das Fenster in „Sehr groß“ zu hoch für kleine Laptops
        karten.setContentsMargins(0, 0, 0, 0)
        karten.setSpacing(8)
        karten.addWidget(demo, 1)
        karten.addWidget(self.web_karte, 1)
        self.karten_bereich = _KartenBereich(zeile)
        innen.addWidget(self.karten_bereich)
        # Nur ausblenden, nie hier einblenden: Ohne Elternteil blitzte die Karte als eigenes Fenster auf.
        if not desktop_container.verfuegbar():
            self.web_karte.hide()
        desktop_container.ziel_setzen()  # was ein früherer Knopf vorhatte, gilt nicht mehr
        self._web_karte_fuellen()
        if desktop_container.verfuegbar():
            steuerung = desktop_container.steuerung()
            steuerung.geaendert.connect(self._web_karte_fuellen)
            QTimer.singleShot(1000, self, steuerung.beim_oeffnen_pruefen)  # erst, wenn das Fenster steht
        innen.addWidget(self.hinweis_label)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.kopf)
        layout.addLayout(innen, 1)

    def _speicherort_zeigen(self) -> None:
        """Der Ordner steht in einer Zeile, ein langer Pfad in der Mitte gekürzt. Der ganze steht unter dem Mauszeiger."""
        satz, masse = "Neue Termine werden standardmäßig unter {} gespeichert.", QFontMetrics(self.hinweis_label.font())
        platz = self.hinweis_label.width() - masse.horizontalAdvance(satz.format("")) - 4
        pfad = masse.elidedText(self._speicherort, Qt.ElideMiddle, max(platz, masse.horizontalAdvance("M" * 12)))
        text = satz.format(pfad) + "\nSchrift zu klein oder zu blass? „Einstellungen“ → „Sehr groß“ oder „Hoher Kontrast“."
        if text != self.hinweis_label.text():
            self.hinweis_label.setText(text)

    def _hoehe_anpassen(self) -> None:
        """So hoch, dass die Karten unten ganz zu sehen sind, aber nie höher als der Bildschirm (UX-Test 27.12.2026): Zuerst gibt die
        Terminliste nach, danach rollen die Karten. Kopf, Liste und „Öffnen“ bleiben immer zu sehen."""
        self._speicherort_zeigen()
        layout = self.layout()
        self.karten_bereich.updateGeometry()  # nach einem neuen Text gälte sonst noch die alte Höhe
        layout.activate()
        hoehe = layout.totalHeightForWidth(self.width()) if layout.hasHeightForWidth() else layout.totalSizeHint().height()
        bildschirm = self.screen() or QApplication.primaryScreen()
        if bildschirm is not None:
            hoechstens = bildschirm.availableGeometry().height() - _TITELLEISTE
            hoehe = min(hoehe, hoechstens)
            # Passt nicht einmal das Kleinste (1024 x 560 mit sehr großer Schrift), geben die Karten noch etwas mehr nach.
            self.karten_bereich.mindestens = _KARTEN_MINDESTENS
            self.karten_bereich.updateGeometry()
            layout.activate()
            zu_viel = max(layout.totalMinimumHeightForWidth(self.width()), layout.totalMinimumSize().height()) - hoechstens
            if zu_viel > 0:
                self.karten_bereich.mindestens = max(_KARTEN_ALLERMINDESTENS, _KARTEN_MINDESTENS - zu_viel)
                self.karten_bereich.updateGeometry()
                layout.activate()
                if not self.isMaximized() and not self.isFullScreen():
                    self.resize(self.width(), min(self.height(), hoechstens))
        if hoehe > self.height() and not self.isMaximized() and not self.isFullScreen():
            self.resize(self.width(), hoehe)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self.layout() is not None:
            self._speicherort_zeigen()

    def _in_den_bildschirm(self) -> None:
        """Nach dem Wachsen nicht über den Rand des Bildschirms ragen."""
        frei, rahmen = self.screen().availableGeometry(), self.frameGeometry()
        self.move(max(frei.left(), min(rahmen.left(), frei.right() + 1 - rahmen.width())),
                  max(frei.top(), min(rahmen.top(), frei.bottom() + 1 - rahmen.height())))

    def _einstellungen_zeigen(self) -> None:
        _ausfuehren(EinstellungenDialog(self))

    def _web_vorbereiten(self) -> None:
        """Tut, was auf dem Knopf steht: den passenden Termin öffnen und dort weitermachen, sonst das Vorbereiten-Fenster."""
        auswahl = self._web_auswahl
        pfad = desktop_container.datei_fuer(auswahl, desktop_container.umfeld(pfad=None)) if auswahl in _MIT_TERMIN else ""
        if not pfad:
            dialog = VorbereitenDialog(self)
            _ausfuehren(dialog)
            self._web_karte_fuellen()
            pfad, auswahl = dialog.gewuenscht
        if pfad:
            self.pfad = pfad
            desktop_container.ziel_setzen(pfad, auswahl)
            self.accept()

    def _web_karte_fuellen(self) -> None:
        """Wie weit die Web-Version ist und was als Nächstes dran ist (UX-Test 27.12.2026, G3); wurde sie nie benutzt, das Angebot."""
        if not isValid(self):
            return
        hinweis = desktop_container.start_kasten()
        self._web_auswahl = hinweis.auswahl if hinweis else ""
        self.web_titel.setText(hinweis.titel if hinweis else "Richter tragen am Handy ein?")
        self.web_text.setText(f"{hinweis.text}." if hinweis else "Einmal zu Hause vorbereiten, am Prüfungstag nur noch starten.")
        self.web_btn.setText(hinweis.knopf if hinweis else "Vorbereiten…")
        self.web_btn.setAccessibleName(f"{self.web_titel.text()} {self.web_btn.text()}")
        if self.isVisible():  # ein längerer Text lässt das Fenster nach unten wachsen
            self._hoehe_anpassen()
            self._in_den_bildschirm()

    def _hilfe_zeigen(self) -> None:
        """Ohne offenen Termin nennt „PO Stand“ in der Hilfe beide Fassungen mit ihrem Zeitraum."""
        _ausfuehren(HilfeDialog(self))

    def _spalte_geklickt(self, spalte: int) -> None:
        self._sortaufsteigend = not self._sortaufsteigend if self._sortspalte == spalte else True
        self._sortspalte = spalte
        self._aktualisieren(neu_lesen=False)

    @staticmethod
    def _ist_heute(t) -> bool:
        return t.lesbar and lies_pruefungsdatum(t.datum) == _heute()

    @staticmethod
    def _termin_anzeigename(t) -> str:
        return (t.verein or t.dateiname) if t.lesbar else t.dateiname

    def _termine_anzeigen(self) -> list:
        """Die Termine nach Suchtext gefiltert und nach der gewählten Spalte sortiert."""
        woerter = self.suche_feld.text().casefold().split()

        def passt(t) -> bool:
            texte = [self._termin_anzeigename(t), t.ort, self._zusaetze.get(t.pfad)]
            try:
                tag = datetime.date.fromisoformat(t.datum or "")
            except ValueError:
                tag = None
                texte.append(t.datum)  # nicht lesbar: suchen, wie es in der Liste steht
            text = " ".join(x for x in texte if x).casefold()
            return all(w in text or (tag is not None and _wort_im_datum(w, tag)) for w in woerter)

        termine = [t for t in self._termine if passt(t)]
        if self._sortspalte is not None:
            schluessel = {
                0: lambda t: t.datum or "",
                1: lambda t: self._termin_anzeigename(t).casefold(),
                2: lambda t: (t.ort or "").casefold(),
                3: lambda t: t.teilnehmend if t.lesbar else -1,
            }[self._sortspalte]
            termine.sort(key=schluessel, reverse=not self._sortaufsteigend)
        return termine

    def _suche_geaendert(self, _text: str) -> None:
        self._aktualisieren()

    def _aktualisieren(self, neu_lesen: bool = True) -> None:
        """Füllt die Liste neu; der markierte Termin bleibt markiert, auch wenn er in eine andere Zeile rutscht."""
        vorher = self._ausgewaehlter_termin()
        if neu_lesen:
            self._termine = liste_termine()
            self._zusaetze = _zusaetze_gleicher_termine(self._termine)
            desktop_container.terminliste_setzen([t for t in self._termine if t.lesbar])
            self._web_karte_fuellen()
            self._unterbrochene_zeigen()
        self._angezeigt = self._termine_anzeigen()
        if vorher is not None:  # beim ersten Füllen nicht: Qt setzt sonst mit dem Fokus keine Zeile mehr (Enter)
            self.tabelle.setCurrentItem(None)
            self.tabelle.clearSelection()
        self.tabelle.setRowCount(len(self._angezeigt))
        for row, t in enumerate(self._angezeigt):
            zu_gross = not t.lesbar and t.grund == GRUND_ZU_GROSS
            werte = [
                (datum_anzeige(t.datum) or "?") + (" · heute" if self._ist_heute(t) else ""),
                (t.verein or t.dateiname) if t.lesbar
                # Eine nur zu große Datei lässt sich nach Rückfrage öffnen (Marco 19.10.2026).
                else f"{t.dateiname} (ungewöhnlich groß)" if zu_gross
                else f"{t.dateiname} (nicht lesbar{': ' + t.grund if t.grund else ''})",
                t.ort or "",
                t.teilnehmer_anzeige if t.lesbar else "",
            ]
            for col, wert in enumerate(werte):
                self.tabelle.setItem(row, col, QTableWidgetItem(wert))
            if t.pfad in self._zusaetze:
                zelle_ausstatten(self.tabelle.item(row, 1), unterzeile=self._zusaetze[t.pfad])
            if not t.lesbar:
                zelle_ausstatten(self.tabelle.item(row, 1), schild="fehlt" if zu_gross else "fehler")
        self.leer_label.setText(
            "" if self._angezeigt
            else "Kein Termin passt zur Suche." if self._termine
            else "Noch keine Termine. Mit „Neuen Termin anlegen…“ legst du den ersten an.")
        self.leer_label.setHidden(bool(self._angezeigt))
        for widget in (self.suche_feld, self.sicherung_btn):  # ohne Termine gibt es nichts zu suchen, und der Platz ist knapp
            widget.setHidden(not self._termine)
        for widget in (self.sicherung_label, self.sicherung_leer_btn):
            widget.setHidden(bool(self._termine))
        self.tabelle.setHidden(not self._angezeigt)
        self.fuss.setHidden(not self._termine)
        self._spalten_anpassen()
        self._zeilenhoehen_setzen()
        pfade = [t.pfad for t in self._angezeigt]
        if vorher is not None and vorher.pfad in pfade:
            self.tabelle.selectRow(pfade.index(vorher.pfad))
        # UX-Test 03.11.2026, X15: Bei genau einem Termin diesen gleich markieren - „Öffnen“
        # war sonst ausgegraut, obwohl es nur einen gibt. Hat die Suche den markierten Termin
        # ausgeblendet, ist der oberste Treffer markiert, und Enter öffnet ihn.
        elif pfade and (vorher is not None or (len(pfade) == 1 and self._angezeigt[0].lesbar)):
            self.tabelle.selectRow(0)
        self._auswahl_geaendert()

    def _unterbrochene_ermitteln(self) -> list:
        unlesbar = [t.dateiname for t in self._termine if not t.lesbar and t.grund != GRUND_ZU_GROSS]
        return [u for u in unterbrochene_ersetzungen(termine_ordner(), unlesbar)
                if not desktop_sicherungsvermerk.unterbrochen_erledigt(u.kopie)]

    def _unterbrochene_zeigen(self) -> None:
        """Hinweis auf Termine, die seit einem abgebrochenen Wiederherstellen fehlen oder nicht lesbar sind. In den Termine-Ordner
        kommt erst etwas, wenn der Nutzer es will."""
        self._unterbrochen = self._unterbrochene_ermitteln()
        namen = []
        for u in self._unterbrochen:
            kopie = fassung_im_ordner(u.kopie)
            namen.append(f"„{kopie.verein or u.name}“" + (f" ({datum_anzeige(kopie.datum)})" if kopie.datum else ""))
        aufzaehlung = " und ".join(x for x in (", ".join(namen[:-1]), namen[-1]) if x) if namen else ""
        self.unterbrochen_hinweis.setzen(
            f"Das Wiederherstellen von {aufzaehlung} wurde unterbrochen. Der bisherige Stand liegt als Kopie bereit." if namen else "")
        self.uebernehmen_btn.setText("Kopien übernehmen" if len(namen) > 1 else "Kopie übernehmen")
        if self.isVisible():
            self._hoehe_anpassen()
            self._in_den_bildschirm()

    def _unterbrochene_uebernehmen(self) -> None:
        gezeigt = {u.kopie for u in self._unterbrochen}
        self._termine = liste_termine()  # inzwischen kann ein anderes Programmfenster geholfen haben
        uebernommen, meldungen = [], []
        for u in self._unterbrochene_ermitteln():
            if u.kopie not in gezeigt:
                continue
            try:
                name = kopie_als_termin(termine_ordner(), u)
            except (OSError, sqlite3.Error) as exc:
                QMessageBox.critical(self, "Kopie nicht übernommen",
                                     f"„{u.name}“ ließ sich nicht zurückholen.\n\n{_klartext_fehler(exc)}\n\n"
                                     f"Die Kopie liegt weiter hier:\n{_pfad_anzeige(str(u.kopie))}")
                continue
            uebernommen.append((u.kopie, name))
            if os.path.normcase(name) != os.path.normcase(u.name):
                meldungen.append(f"Der bisherige Stand steht als „{name}“ in der Liste, „{u.name}“ ist unverändert.")
        desktop_sicherungsvermerk.unterbrochen_erledigen([kopie for kopie, _name in uebernommen])
        self._wiederhergestellte_zeigen([name for _kopie, name in uebernommen])
        if uebernommen:
            self.fuss.status_label.setText(" ".join(meldungen) or "Der bisherige Stand steht wieder in der Liste.")

    def _unterbrochene_ausblenden(self) -> None:
        desktop_sicherungsvermerk.unterbrochen_erledigen([u.kopie for u in self._unterbrochen])
        self._unterbrochene_zeigen()
        self.tabelle.setFocus()

    def _zeilenhoehen_setzen(self) -> None:
        for zeile, t in enumerate(self._angezeigt):
            self.tabelle.setRowHeight(zeile, zeilenhoehe(self.tabelle.font(), t.pfad in self._zusaetze))

    def _spalten_anpassen(self) -> None:
        """Datum und Teilnehmer so breit wie ihr Inhalt, den Rest teilen sich Verein und Ort. Gekürztes steht
        ganz im Hinweis unter dem Mauszeiger; von Hand nachziehen geht weiter."""
        kopf = self.tabelle.horizontalHeader()
        bedarf = [max(self.tabelle.sizeHintForColumn(s), kopf.sectionSizeHint(s)) for s in range(4)]
        frei = max(self.tabelle.viewport().width() - bedarf[0] - bedarf[3], 0)
        verein, ort = bedarf[1], bedarf[2]
        if verein + ort > frei:  # beide kürzen, aber keine unter ihre Überschrift
            ort = max(min(ort, frei * 2 // 5), frei - verein, kopf.sectionSizeHint(2))
        bedarf[1] = max(frei - ort, kopf.sectionSizeHint(1))
        bedarf[2] = ort
        for spalte, breite in enumerate(bedarf):
            self.tabelle.setColumnWidth(spalte, breite)

    def darstellung_geaendert(self) -> None:
        """Haken von desktop_einstellungen.darstellung_neu_anwenden: andere Schrift, andere Fenstergröße
        und Spaltenbreiten."""
        self._groesse_nach_schriftwechsel()
        self._zeilenhoehen_setzen()
        self._spalten_anpassen()

    def eventFilter(self, obj, event) -> bool:  # type: ignore[override]
        if (obj is self.tabelle and event.type() == QEvent.KeyPress
                and event.key() in (Qt.Key_Return, Qt.Key_Enter)):
            # Ohne sichtbare Markierung öffnet Enter nichts (Marco 24.12.2026), auch nicht die Zeile, auf der nur
            # der Tastaturrahmen steht; geschluckt, sonst löste es „Neuen Termin anlegen…“ aus.
            if self._ausgewaehlter_termin() is not None:
                self._termin_oeffnen()
            return True
        if obj is self.suche_feld and event.type() == QEvent.KeyPress and self.suche_feld.text():
            if event.key() == Qt.Key_Escape:  # leert zuerst die Suche, erst das nächste Esc schließt (Frage 66)
                self.suche_feld.clear()
                return True
            # Wer sucht, will keinen neuen Termin anlegen (Frage 49): ohne markierten Treffer tut Enter nichts.
            if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self._ausgewaehlter_termin() is None:
                return True
        if event.type() == QEvent.Resize and obj is self.tabelle.viewport():
            self._spalten_anpassen()
        return super().eventFilter(obj, event)

    def _ausgewaehlter_termin(self):
        """Der sichtbar markierte Termin (die aktuelle Zeile allein zählt nicht, siehe eventFilter)."""
        zeile = self.tabelle.currentRow()
        if self.tabelle.selectionModel().hasSelection() and 0 <= zeile < len(self._angezeigt):
            return self._angezeigt[zeile]
        return None

    def _auswahl_geaendert(self) -> None:
        termin = self._ausgewaehlter_termin()
        hat_auswahl = termin is not None
        self.oeffnen_btn.setEnabled(hat_auswahl)
        self.loeschen_btn.setEnabled(hat_auswahl)
        teile = [] if termin is None else [self._termin_anzeigename(termin), datum_anzeige(termin.datum),
                                           self._zusaetze.get(termin.pfad) or _tage_text(termin.datum)]
        self.fuss.auswahl_setzen(" · ".join(t for t in teile if t))
        # UX-Test 2026-12, B9e: Enter öffnet den markierten Termin auch, wenn der Fokus nicht in der
        # Liste steht (z. B. im Suchfeld) - der Standardknopf wechselt zu „Öffnen“. Dunkel ist immer nur
        # er; ein anderer Knopf mit Tastaturfokus bekommt nur den Rahmen (enter_loest_knopf_aus).
        for knopf, zeichen, an in ((self.oeffnen_btn, "folder-open", hat_auswahl), (self.neu_btn, "plus", not hat_auswahl)):
            knopf.setDefault(an)
            als_hauptknopf(knopf, an)
            symbol_setzen(knopf, zeichen, "AKZENT_TEXT" if an else "TEXT_BUTTON")

    def _neuer_termin(self) -> None:
        # Nutzerwunsch (20.09., Anmerkung Punkt 2): Verein/Vereins-Nr./Ort müssen nicht
        # jedes Mal neu eingetippt werden, wenn ohnehin wieder derselbe Verein gemeint
        # ist - Vorbelegung aus dem in der Terminübersicht obersten (nach Datum
        # neuesten) Termin, sofern schon einer existiert. Bleibt jederzeit überschreibbar,
        # das Datum selbst wird bewusst NICHT übernommen.
        vorbelegung = {}
        if self._termine:
            letzter = self._termine[0]
            vorbelegung = {
                "verein": letzter.verein,
                "vereins_nr": letzter.vereins_nr,
                "ort": letzter.ort,
                # Marco, 28.09.2026: Verband ebenfalls übernehmen, Meldestelle NICHT
                # (die wechselt je Termin).
                "verband": letzter.verband,
                # UX-Test U1 (Marco 03.10.2026): Startnummern-Bereiche ebenfalls übernehmen.
                "startnummer_bereiche": letzter.startnummer_bereiche,
                # Marco 09.10.2026: die Standardgröße der Bereiche ebenso.
                "startnummer_bereichsgroesse": letzter.startnummer_bereichsgroesse,
                # Marco 09.11.2026: die Sätze der Leistungsrichter-Abrechnung ebenso.
                "lr_km_satz": letzter.lr_km_satz,
                "lr_tagespauschale": letzter.lr_tagespauschale,
                # Marco 09.11.2026: eigene Kategorien/Punkte der Checkliste (ohne Haken).
                "checkliste_eigene": letzter.checkliste_eigene,
            }
        # UX-Test 12/2026 (A8, Marco 16.12.2026): Richter und Angebot aus einem vorhandenen Termin übernehmbar.
        dialog = VeranstaltungsDialog(self, vorbelegung=vorbelegung, speichern=_termin_datei_anlegen,
                                      vorlagen=self._termine)
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        pfad = dialog.pfad_feld.text().strip()

        # Desktop-Prüfung 14.10.2026 (Teil 2 Nr. 2): ob eine vorhandene Datei geöffnet werden
        # soll, hat der Dialog schon gefragt - bei „Nein“ bleiben dort die Eingaben stehen.
        # Geöffnet wird nur der angelegte bzw. der bewusst gewählte vorhandene Termin.
        if dialog.bestehenden_oeffnen or getattr(dialog, "termin_angelegt", False):
            self.pfad = pfad
            self.neu_angelegt = getattr(dialog, "termin_angelegt", False) and not dialog.bestehenden_oeffnen
            self.accept()

    def _termin_oeffnen(self, *_signal) -> None:
        termin = self._ausgewaehlter_termin()
        if termin is None:
            return
        # Eine nur zu große Datei darf trotzdem geöffnet werden - die Rückfrage stellt
        # _termin_oeffnen_mit_meldung (offene Punkte O2).
        if not termin.lesbar and termin.grund != GRUND_ZU_GROSS:
            if termin.grund == GRUND_ZEICHEN:
                QMessageBox.warning(self, "Termin lässt sich nicht öffnen", f"„{termin.dateiname}“:\n\n{ZEICHEN_TEXT}")
            elif termin.grund:
                QMessageBox.warning(self, "Datei nicht lesbar",
                                    f"„{termin.dateiname}“ ist {termin.grund} und lässt sich nicht als Termin-Datei lesen.")
            else:
                QMessageBox.warning(self, "Datei beschädigt", f"„{termin.dateiname}“ lässt sich nicht als Termin-Datei lesen.")
            return
        self.pfad = termin.pfad
        self.accept()

    def _termin_loeschen(self) -> None:
        termin = self._ausgewaehlter_termin()
        if termin is None:
            return
        if self._aktueller_pfad and os.path.abspath(termin.pfad) == os.path.abspath(self._aktueller_pfad):
            QMessageBox.warning(
                self, "Termin gerade geöffnet",
                "Dieser Termin ist gerade im Hauptfenster geöffnet und kann deshalb nicht "
                "gelöscht werden. Bitte zuerst einen anderen Termin öffnen oder das "
                "Programm schließen.",
            )
            return
        # Desktop-Prüfung 14.10.2026 (Teil 7 Nr. 5, Marcos Entscheidung): Vorgabe „Nein“ und
        # Löschen in den Papierkorb; ohne Papierkorb endgültig nach eigener Rückfrage.
        bezeichnung = f"„{termin.verein or termin.dateiname}“ ({datum_anzeige(termin.datum) or '?'})"
        if not _ja_nein(
            self,
            "Termin löschen",
            f"Termin {bezeichnung} inklusive aller Teilnehmer- und Ergebnisdaten in den Papierkorb "
            f"verschieben?\n\nDatei: {_pfad_anzeige(termin.pfad)}",
        ):
            return
        try:
            if not self._in_papierkorb(termin.pfad):
                if not _ja_nein(
                    self,
                    "Kein Papierkorb",
                    f"Der Termin {bezeichnung} lässt sich nicht in den Papierkorb verschieben (z. B. "
                    "auf einem USB-Stick oder Netzlaufwerk ohne Papierkorb, oder die Datei ist in "
                    "einem anderen Programm geöffnet). Endgültig löschen?",
                ):
                    return
                os.remove(termin.pfad)
        except OSError as exc:
            QMessageBox.critical(self, "Löschen fehlgeschlagen",
                                 f"Der Termin konnte nicht gelöscht werden.\n\n{_klartext_fehler(exc)}")
            return
        desktop_sicherungsvermerk.vergessen(termin.pfad)
        reste_entfernen(termin.pfad, self._rest_loeschen)
        self._aktualisieren()
        # Danach ist nichts markiert - ein zweites „Löschen…“ + Enter träfe sonst den nächsten.
        self.tabelle.setCurrentItem(None)
        self.tabelle.clearSelection()
        self._auswahl_geaendert()

    @classmethod
    def _rest_loeschen(cls, pfad: str) -> None:
        if not cls._in_papierkorb(pfad):
            os.remove(pfad)

    @staticmethod
    def _in_papierkorb(pfad: str) -> bool:
        if not os.path.exists(pfad):
            raise FileNotFoundError(2, "No such file or directory", pfad)
        # PySide6 liefert hier je nach Version ein bool oder (bool, Pfad im Papierkorb).
        ergebnis = QFile.moveToTrash(pfad)
        return bool(ergebnis[0] if isinstance(ergebnis, tuple) else ergebnis)

    def _demo_waehlen(self) -> None:
        self.demo_angefordert = True
        self.accept()

    def _sicherung_wiederherstellen(self) -> None:
        """Derselbe Ablauf wie unter „Datensicherung“; geöffnet wird danach nichts von selbst."""
        def wo(zahl: int) -> str:
            return f"{'Er steht' if zahl == 1 else 'Sie stehen'} jetzt in der Liste „Deine Termine“." if zahl else ""

        Wiederherstellung(self, self._aktueller_pfad, wo=wo,
                          melden=self.fuss.status_label.setText, geschrieben=self._wiederhergestellte_zeigen).starten()

    def _wiederhergestellte_zeigen(self, dateinamen: list[str]) -> None:
        """Liest die Liste neu und markiert unter den zurückgeholten Terminen den von heute, sonst den neuesten."""
        self.suche_feld.clear()  # sonst blendet sie den Termin womöglich aus
        self._aktualisieren()
        namen = {name.casefold() for name in dateinamen}
        zeilen = [z for z, t in enumerate(self._angezeigt) if t.dateiname.casefold() in namen]
        if zeilen:
            self.tabelle.selectRow(max(zeilen, key=lambda z: (self._ist_heute(t := self._angezeigt[z]), t.lesbar, t.datum or "")))
            self.tabelle.setFocus()

    def _andere_datei_oeffnen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Termin öffnen", str(termine_ordner()), "SHS-Termin (*.sqlite)")
        if pfad:
            self.pfad = pfad
            self.accept()
