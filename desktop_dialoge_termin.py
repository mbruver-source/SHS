"""
Dialoge rund um den Termin: Veranstaltungsdaten, Termin-Import, Sicherung erstellen.

Aus desktop_dialoge.py ausgelagert (11.11.2026), Code unverändert; desktop_dialoge.py bleibt als
Fassade. Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations
import datetime
import os
import re
import sqlite3
from PySide6.QtCore import QPoint, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QIntValidator, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from db import (
    ALLE_PRUEFUNGEN,
    ergebnis_unterschiede,
    ergebnisse_nicht_zuzuordnen,
    ergebnis_wert_text,
    angebotene_pruefungen,
    bereiche_automatisch_berechnen,
    dateiname_vorschlagen,
    datum_anzeige,
    fehlende_teilnehmer,
    start_text,
    verdraengte_teilnehmer,
    get_veranstaltung,
    gleiche_richter_satz,
    leistungsklasse_label,
    lies_pruefungsdatum,
    liste_termine,
    list_teilnehmer,
    neue_po_gilt,
    normalisiere_datum,
    pruefe_startnummer_bereiche,
    pruefungen_als_text,
    startnummer_bereiche,
    startnummer_bereiche_als_text,
    startnummer_bereichsgroesse,
    termin_lesend_pruefen,
    termin_unversehrt_pruefen,
    termine_ordner,
    VERANSTALTUNG_LAENGEN,
)
# QS 16.12.2026: _heute und der Stichtag-Text kommen aus shs_core; Tests ersetzen _heute hier im Modul.
from shs_core import heute as _heute, po_stichtag_text as _po_stichtag_text
from db_sicherung import (
    eindeutigen_dateinamen_finden,
    kopie_abweichung,
    ist_ersetzt_kopie,
    kopie_art_text,
)
from desktop_bausteine import HinweisZeile, LaengenHinweis, SpaltenReihe, UmbruchLabel, enter_loest_knopf_aus
from desktop_darstellung import _farbe
from desktop_gemeinsam import zugaengliche_namen_setzen
from desktop_gemeinsam import (
    _ausfuehren,
    _ja_nein,
    fehlende_formularangaben,
    fehlende_formularangaben_satz,
    _klartext_fehler,
)
from desktop_dialoge_basis import (
    _groesse_auf_bildschirm_begrenzen,
    _scrollflaeche,
    _speichern_vor_dem_schliessen,
    RollMeldung,
    VerwerfenRueckfrage,
)
from desktop_rollen import fokus_ohne_rollen
from desktop_startnummern import bereiche_vorschau
from lr_abrechnung import gebuehr_ist_betrag, gebuehr_text


def _kopie_abweichung_lesen(pfad, conn) -> str | None:
    """Hinweis, wenn Verein oder Datum der Kopie `pfad` nicht zum Termin `conn` passen
    (db_sicherung.kopie_abweichung, Sicherheitskorrektur D-5); None bei Übereinstimmung oder wenn
    sich die Kopie nicht lesen lässt (das meldet der Dialog an anderer Stelle)."""
    quelle = None
    try:
        quelle = termin_lesend_pruefen(pfad, ohne_fremdobjekte=True)
        abweichung = kopie_abweichung(quelle, conn)
        quelle.set_progress_handler(None, 0)
        return abweichung
    except (sqlite3.Error, OSError, KeyError, IndexError, TypeError, ValueError):
        return None
    finally:
        if quelle is not None:
            quelle.close()


def _vorauswahl_kopie(anzahlen: list, abweichungen: list) -> int:
    """Index der vorzuwählenden Kopie: die jüngste mit Treffern, die zum Termin passt; sonst die
    jüngste, die passt; eine abweichende Kopie nur, wenn keine passt."""
    for index, (anzahl, abweichung) in enumerate(zip(anzahlen, abweichungen)):
        if anzahl and abweichung is None:
            return index
    return next((index for index, abweichung in enumerate(abweichungen) if abweichung is None), 0)


def _abweichungs_label() -> QLabel:
    """Klartext-Feld für den Hinweis zu einer abweichenden Kopie (der Text enthält Werte aus der
    Kopie, deshalb nie als Rich Text deuten)."""
    label = QLabel("")
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    label.hide()
    return label


def _gleicher_pfad(pfad_a: str | None, pfad_b: str | None) -> bool:
    """Vergleicht zwei Pfade unabhängig von "/" bzw. "\\" und (unter Windows) von der
    Groß-/Kleinschreibung."""
    if not pfad_a or not pfad_b:
        return False
    return os.path.normcase(os.path.abspath(pfad_a)) == os.path.normcase(os.path.abspath(pfad_b))


class _NurMitHaken:
    """Baustein vor QDialog für die Fenster mit Hakenliste: „OK“ geht erst, wenn etwas angehakt ist, und solange steht
    darüber, warum nicht (Marco 24.12.2026; vorher schloss „OK“ ohne Haken das Fenster ohne Wirkung und Meldung).

    Der Dialog setzt `buttons` und ruft nach jedem Füllen der Liste und bei jedem Haken `_ok_aktualisieren`."""

    def _haken_hinweis(self, was: str) -> UmbruchLabel:
        self._haken_text = f"Bitte mindestens {was} anhaken, dann geht „OK“."
        self.haken_hinweis = UmbruchLabel(self._haken_text, name="leise")
        regel = self.haken_hinweis.sizePolicy()
        regel.setRetainSizeWhenHidden(True)  # sonst springt die Liste beim ersten Haken
        self.haken_hinweis.setSizePolicy(regel)
        self.haken_hinweis.hide()
        return self.haken_hinweis

    def _ok_aktualisieren(self, waehlbar: bool, gewaehlt: bool) -> None:
        """`waehlbar`: Es gibt etwas zum Anhaken (sonst steht der Grund schon in der Liste)."""
        ok = self.buttons.button(QDialogButtonBox.Ok)
        ok.setEnabled(waehlbar and gewaehlt)
        fehlt = waehlbar and not gewaehlt
        ok.setToolTip(self._haken_text if fehlt else "")
        self.haken_hinweis.setVisible(fehlt)


class TerminImportDialog(_NurMitHaken, QDialog):
    """Übernimmt ausgewählte Teilnehmer-STAMMDATEN aus einem anderen Termin in den aktuell
    geöffneten (Nutzerwunsch 20.09., Anmerkung zum Programm: 'Teilnehmer müssen wieder
    einzeln eingegeben werden [...] ist Option möglich, von anderem Termin importieren?').
    Öffnet dafür kurzzeitig eine ZWEITE, separate Verbindung zur gewählten Quell-Termin-
    Datei (siehe _termin_gewaehlt/schliesse_quelle) - der aktuell geöffnete Termin (in
    dessen Tab dieser Dialog geöffnet wurde) bleibt davon komplett unberührt, es wird
    ausschließlich per db.importiere_teilnehmer_stammdaten() gezielt in ihn hinein
    geschrieben. Bewusst NICHT wiederverwendet wird kopiere_termin_daten() (Web-Sync) - die
    kopiert einen kompletten Termin 1:1 inkl. Startnummer/Ergebnis/Bezahlt-Status, hier soll
    aber gezielt nur eine Auswahl an dauerhaften Stammdaten übernommen werden (Absprache mit
    dem Nutzer)."""

    def __init__(self, parent, aktueller_pfad: str | None):
        super().__init__(parent)
        self.setWindowTitle("Teilnehmer aus anderem Termin importieren")
        self.resize(560, 480)
        self._quelle_conn: sqlite3.Connection | None = None
        # Desktop-Prüfung 14.10.2026, Teil 1 Nr. 1: Qt liefert Pfade mit "/", liste_termine()
        # mit "\" - der geöffnete Termin muss trotzdem sicher ausgeschlossen sein.
        self._termine = [
            t for t in liste_termine() if t.lesbar and not _gleicher_pfad(t.pfad, aktueller_pfad)
        ]

        self.termin_combo = QComboBox()
        for t in self._termine:
            self.termin_combo.addItem(
                f"{t.verein or '(ohne Verein)'} – {datum_anzeige(t.datum)} – "
                + (f"{t.teilnehmend} Teilnehmer, +{t.anzahl_abgemeldet} abgemeldet"
                   if t.anzahl_abgemeldet else f"{t.anzahl_teilnehmer} Teilnehmer")
            )
        self.termin_combo.currentIndexChanged.connect(self._termin_gewaehlt)

        self.teilnehmer_liste = QListWidget()
        self.teilnehmer_liste.itemChanged.connect(lambda _item: self._haken_geaendert())

        alle_btn = QPushButton("Alle auswählen")
        alle_btn.clicked.connect(lambda: self._alle_umschalten(Qt.Checked))
        keine_btn = QPushButton("Keine auswählen")
        keine_btn.clicked.connect(lambda: self._alle_umschalten(Qt.Unchecked))
        auswahl_zeile = QHBoxLayout()
        auswahl_zeile.addWidget(alle_btn)
        auswahl_zeile.addWidget(keine_btn)
        auswahl_zeile.addStretch()
        hinweis = self._haken_hinweis("einen Teilnehmer")

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        if not self._termine:
            layout.addWidget(QLabel("Kein anderer Termin gefunden, aus dem importiert werden könnte."))
            self.buttons.button(QDialogButtonBox.Ok).setEnabled(False)
        else:
            layout.addWidget(QLabel("Termin, aus dem importiert werden soll:"))
            layout.addWidget(self.termin_combo)
            layout.addWidget(QLabel(
                "Zu importierende Teilnehmer (nur Stammdaten - Startnummer, Gegenstände, "
                "Bezahlt-Status und Ergebnis werden bewusst NICHT übernommen):"
            ))
            layout.addLayout(auswahl_zeile)
            layout.addWidget(self.teilnehmer_liste)
            layout.addWidget(hinweis)
        layout.addWidget(self.buttons)
        enter_loest_knopf_aus(self)

        if self._termine:
            self._termin_gewaehlt(0)

    def _termin_gewaehlt(self, index: int) -> None:
        if self._quelle_conn is not None:
            self._quelle_conn.close()
            self._quelle_conn = None
        self.teilnehmer_liste.clear()
        if not (0 <= index < len(self._termine)):
            return
        # Die Quelle wird nur gelesen (Desktop-Prüfung 14.10.2026, Teil 1 Nr. 2): kein
        # init_db, also keine Migration und kein Schreiben in den anderen Termin - auch
        # schreibgeschützte Dateien älterer Versionen lassen sich so verwenden. Die Auswahl
        # spielt ein Journal nicht zurück (Marcos Entscheidung 15.10.2026); ist die Datei schon
        # halb beschrieben, gilt sie als nicht lesbar. Die Terminliste aus liste_termine hat
        # liegengebliebene Journale wie im Startdialog schon beim Öffnen des Dialogs
        # zurückgespielt - das betrifft also nur ein Journal, das erst danach entsteht.
        try:
            self._quelle_conn = termin_lesend_pruefen(self._termine[index].pfad)
            # Offene Punkte O2 (Marco 18.10.2026): nur hier, nicht in der Terminübersicht
            # (der Start bleibt schnell).
            termin_unversehrt_pruefen(self._quelle_conn)
            eintraege = []
            for t in list_teilnehmer(self._quelle_conn):
                text = f"{t['nachname']}, {t['vorname']} – {t['rufname_hund']} ({leistungsklasse_label(t)})"
                # Nur ein Vermerk (Marco 18.10.2026): übernommen werden ohnehin nur die
                # Stammdaten. .get, weil sehr alte Quelldateien die Spalte nicht haben.
                if t.get("keine_teilnahme"):
                    text += " – im Quelltermin nicht erschienen"
                eintraege.append((text, t["id"]))
            self._quelle_conn.set_progress_handler(None, 0)
        except (sqlite3.Error, OSError, KeyError, IndexError, TypeError, ValueError) as exc:
            self.schliesse_quelle()
            if isinstance(exc, (sqlite3.Error, OSError)):
                grund = _klartext_fehler(exc).replace(chr(10) * 2, " ")
            else:
                # Fehlende Spalte o. Ä. in der fremden Datei: str(KeyError) wäre nur der
                # Schlüssel (offener Punkt 18.10.2026). Kein Programmfehler, daher auch kein
                # Eintrag ins Absturzprotokoll.
                grund = (
                    "Die Datei enthält nicht alle erwarteten Angaben "
                    f"(Technisch: {type(exc).__name__}: {exc})."
                )
            hinweis = QListWidgetItem(
                f"Die Teilnehmer dieses Termins konnten nicht gelesen werden. {grund}\n"
                "Bitte einen anderen Termin wählen."
            )
            hinweis.setFlags(Qt.NoItemFlags)
            self.teilnehmer_liste.addItem(hinweis)
            self._ok_aktualisieren(False, False)
            return
        for text, teilnehmer_id in eintraege:
            item = QListWidgetItem(text)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            item.setData(Qt.UserRole, teilnehmer_id)
            self.teilnehmer_liste.addItem(item)
        if not eintraege:
            hinweis = QListWidgetItem("In diesem Termin stehen keine Teilnehmer. Bitte einen anderen Termin wählen.")
            hinweis.setFlags(Qt.NoItemFlags)
            self.teilnehmer_liste.addItem(hinweis)
        self._haken_geaendert()

    def _haken_geaendert(self) -> None:
        waehlbar = any(self.teilnehmer_liste.item(row).flags() & Qt.ItemIsUserCheckable
                       for row in range(self.teilnehmer_liste.count()))
        self._ok_aktualisieren(waehlbar, bool(self.ausgewaehlte_ids()))

    def _alle_umschalten(self, zustand) -> None:
        with QSignalBlocker(self.teilnehmer_liste):  # sonst zählte jeder Haken die ganze Liste neu
            for row in range(self.teilnehmer_liste.count()):
                if self.teilnehmer_liste.item(row).flags() & Qt.ItemIsUserCheckable:
                    self.teilnehmer_liste.item(row).setCheckState(zustand)
        self._haken_geaendert()

    def ausgewaehlte_ids(self) -> list[int]:
        return [
            self.teilnehmer_liste.item(row).data(Qt.UserRole)
            for row in range(self.teilnehmer_liste.count())
            if self.teilnehmer_liste.item(row).checkState() == Qt.Checked
        ]

    def quelle_conn(self) -> sqlite3.Connection | None:
        return self._quelle_conn

    def schliesse_quelle(self) -> None:
        """Muss vom Aufrufer nach exec() gerufen werden (egal ob akzeptiert oder
        abgebrochen), damit die zweite, nur für den Import geöffnete Verbindung nicht
        offen bleibt."""
        if self._quelle_conn is not None:
            self._quelle_conn.close()
            self._quelle_conn = None


class SicherungTeilnehmerDialog(_NurMitHaken, QDialog):
    """Holt gelöschte Teilnehmer aus einer automatischen Kopie des Termins zurück (Marco
    12.11.2026; Ordner „Auto-Sicherung“, siehe db_sicherung.auto_sicherungen_zu_termin). Zeigt je
    Kopie die Teilnehmer, die im geöffneten Termin fehlen. Die Kopie wird nur gelesen; das
    Zurückholen (mit Ergebnis, gleiche ID) macht der Aufrufer mit der offenen `quelle_conn()`
    und muss danach `schliesse_quelle()` rufen."""

    def __init__(self, parent, conn, kopien: list, loeschkopien: bool | None = None):
        super().__init__(parent)
        self.setWindowTitle("Gelöschte Teilnehmer aus Sicherung holen")
        self._conn = conn
        self._kopien = kopien
        self._quelle_conn: sqlite3.Connection | None = None

        self.kopie_combo = QComboBox()
        # Je Kopie vorab zählen, wer im Termin fehlt: Die Klappliste zeigt es an und die jüngste
        # Kopie mit Fehlenden ist vorgewählt (Marco 12.11.2026: die neueste Kopie entsteht beim
        # Beenden und enthält den Gelöschten oft nicht mehr).
        anzahlen = [self._fehlende_zaehlen(pfad) for pfad, _zeit in kopien]
        # D-5: Passt eine Kopie nicht zum Termin (Verein/Datum), steht es in der Liste, sie wird nie
        # vorgewählt, und beim Übernehmen kommt eine Rückfrage.
        self._abweichungen = [_kopie_abweichung_lesen(pfad, conn) for pfad, _zeit in kopien]
        self._abweichung_label = _abweichungs_label()
        for (pfad, zeit), anzahl, abweichung in zip(kopien, anzahlen, self._abweichungen):
            text = zeit.strftime("Kopie vom %d.%m.%Y um %H:%M:%S Uhr")
            text += kopie_art_text(pfad)
            if anzahl is None:
                text += " – nicht lesbar"
            elif anzahl == 0:
                text += " – niemand fehlt"
            elif anzahl == 1:
                text += " – 1 Teilnehmer fehlt"
            else:
                text += f" – {anzahl} Teilnehmer fehlen"
            if abweichung:
                text += " – Verein/Datum weichen ab"
            self.kopie_combo.addItem(text)
        vorauswahl = _vorauswahl_kopie(anzahlen, self._abweichungen)
        self.kopie_combo.setCurrentIndex(vorauswahl)
        self.kopie_combo.currentIndexChanged.connect(self._kopie_gewaehlt)
        self.teilnehmer_liste = QListWidget()
        self.teilnehmer_liste.itemChanged.connect(lambda _item: self._haken_geaendert())
        zugaengliche_namen_setzen(self, {
            "kopie_combo": "Sicherungskopie des Termins",
            "teilnehmer_liste": "Teilnehmer, die im Termin fehlen",
        })
        haken_hinweis = self._haken_hinweis("einen Teilnehmer")
        alle_btn = QPushButton("Alle auswählen")
        alle_btn.clicked.connect(lambda: self._alle_umschalten(Qt.Checked))
        keine_btn = QPushButton("Keine auswählen")
        keine_btn.clicked.connect(lambda: self._alle_umschalten(Qt.Unchecked))
        auswahl_zeile = QHBoxLayout()
        auswahl_zeile.addWidget(alle_btn)
        auswahl_zeile.addWidget(keine_btn)
        auswahl_zeile.addStretch()
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        if not kopien:
            if loeschkopien:
                text = ("Es gibt keine Kopie vor dem Löschen für diesen Termin. Sie entsteht vor jedem "
                        "Löschen von Teilnehmern, solange der Schalter unter „Einstellungen“ an ist. "
                        "Ist er aus, zeigt dieser Dialog die normalen automatischen Kopien.")
            elif loeschkopien is not None:
                text = ("Es gibt keine automatische Kopie dieses Termins. Sie entsteht beim Öffnen und "
                        "Beenden des Programms. Ist der Schalter „Vor dem Löschen von Teilnehmern eine "
                        "Sicherung anlegen“ unter „Einstellungen“ an, zeigt dieser Dialog stattdessen "
                        "die Kopien vor dem Löschen.")
            else:
                text = ("Es gibt keine automatische Kopie dieses Termins. Sie entsteht beim Öffnen und "
                        "Beenden des Programms sowie vor dem Löschen, wenn der Schalter unter "
                        "„Einstellungen“ eingeschaltet ist.")
            kein = QLabel(text)
            kein.setWordWrap(True)
            layout.addWidget(kein)
            self.buttons.button(QDialogButtonBox.Ok).setEnabled(False)
        else:
            layout.addWidget(UmbruchLabel(
                "Sicherungskopie dieses Termins (Pfeil rechts aufklappen, um eine andere Kopie "
                "zu wählen; vorgewählt ist die neueste, in der jemand fehlt):"))
            if loeschkopien is not None:
                layout.addWidget(UmbruchLabel(
                    ("Angezeigt werden die Kopien vor dem Löschen (Schalter in „Einstellungen“ an)" if loeschkopien
                     else "Angezeigt werden die normalen automatischen Kopien (Schalter „Vor dem Löschen …“ aus)")
                    + (" und die Kopien vor dem Überschreiben durch „Sicherung wiederherstellen…“."
                       if any(ist_ersetzt_kopie(pfad) for pfad, _zeit in kopien) else ".")))
            layout.addWidget(self.kopie_combo)
            layout.addWidget(self._abweichung_label)
            layout.addWidget(UmbruchLabel(
                "Teilnehmer, die in der Kopie stehen, im Termin aber fehlen (sie kommen mit "
                "Ergebnis zurück; ist ihre Startnummer inzwischen vergeben, ohne Nummer):"))
            layout.addLayout(auswahl_zeile)
            layout.addWidget(self.teilnehmer_liste)
            layout.addWidget(haken_hinweis)
        layout.addWidget(self.buttons)
        enter_loest_knopf_aus(self)
        # So breit wie der längste Eintrag der Kopien, soweit der Bildschirm reicht; ein langer Eintrag darf das
        # Fenster aber nicht breiter erzwingen.
        self.kopie_combo.ensurePolished()
        breite = self.kopie_combo.sizeHint().width() + 40
        self.kopie_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.kopie_combo.setMinimumContentsLength(30)
        _groesse_auf_bildschirm_begrenzen(self, max(680, breite), 520)
        if kopien:
            self._kopie_gewaehlt(vorauswahl)

    def _fehlende_zaehlen(self, pfad) -> int | None:
        """Anzahl der im Termin fehlenden Teilnehmer in dieser Kopie, None wenn nicht lesbar."""
        quelle = None
        try:
            quelle = termin_lesend_pruefen(pfad, ohne_fremdobjekte=True)  # D-6
            termin_unversehrt_pruefen(quelle)
            anzahl = len(self._fehlende_lesen(quelle, pfad))
            quelle.set_progress_handler(None, 0)
            return anzahl
        except (sqlite3.Error, OSError, KeyError, IndexError, TypeError, ValueError):
            return None
        finally:
            if quelle is not None:
                quelle.close()

    def _fehlende_lesen(self, quelle, pfad) -> list[tuple[str, int]]:
        """(Text, Kennnummer in der Kopie). In einer Kopie vor dem Überschreiben auch Starts, unter deren Kennnummer der
        andere Rechner inzwischen einen anderen Start führt; sie kommen zusätzlich dazu."""
        fehlende = [(start_text(t), t["id"]) for t in fehlende_teilnehmer(quelle, self._conn)]
        if ist_ersetzt_kopie(pfad):
            fehlende += [(f"{start_text(t)}\n    kommt zusätzlich dazu; im Termin steht an seiner Stelle: {start_text(jetzt)}", t["id"])
                         for t, jetzt in verdraengte_teilnehmer(quelle, self._conn)]
        return sorted(fehlende, key=lambda e: e[0].casefold())

    def _hinweis(self, text: str) -> None:
        hinweis = QListWidgetItem(text)
        hinweis.setFlags(Qt.NoItemFlags)
        self.teilnehmer_liste.addItem(hinweis)
        self._ok_aktualisieren(False, False)

    def _abweichung_anzeigen(self, index: int) -> None:
        text = self._abweichungen[index] if 0 <= index < len(self._abweichungen) else None
        self._abweichung_label.setText(text or "")
        self._abweichung_label.setVisible(bool(text))

    def accept(self) -> None:
        """D-5: Eine Kopie, die nicht zum Termin passt, wird nur nach Rückfrage übernommen (gefragt
        wird nur, wenn etwas angekreuzt ist)."""
        index = self.kopie_combo.currentIndex()
        abweichung = self._abweichungen[index] if 0 <= index < len(self._abweichungen) else None
        if (abweichung and self.ausgewaehlte_ids()
                and not _ja_nein(self, "Kopie eines anderen Termins?", f"{abweichung}\n\nTrotzdem übernehmen?")):
            return
        super().accept()

    def _kopie_gewaehlt(self, index: int) -> None:
        self.schliesse_quelle()
        self.teilnehmer_liste.clear()
        self._abweichung_anzeigen(index)
        if not (0 <= index < len(self._kopien)):
            return
        try:
            self._quelle_conn = termin_lesend_pruefen(self._kopien[index][0], ohne_fremdobjekte=True)  # D-6
            termin_unversehrt_pruefen(self._quelle_conn)
            fehlende = self._fehlende_lesen(self._quelle_conn, self._kopien[index][0])
            self._quelle_conn.set_progress_handler(None, 0)
        except (sqlite3.Error, OSError, KeyError, IndexError, TypeError, ValueError) as exc:
            self.schliesse_quelle()
            grund = _klartext_fehler(exc).replace(chr(10) * 2, " ") if isinstance(exc, (sqlite3.Error, OSError)) \
                else f"Die Datei enthält nicht alle erwarteten Angaben (Technisch: {type(exc).__name__}: {exc})."
            self._hinweis(f"Diese Kopie konnte nicht gelesen werden. {grund}\nBitte eine andere Kopie wählen.")
            return
        if not fehlende:
            self._hinweis("In dieser Kopie steht niemand, der im Termin fehlt. Eine ältere oder "
                          "neuere Kopie wählen?")
            return
        for text, teilnehmer_id in fehlende:
            item = QListWidgetItem(text)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)  # nichts ohne bewusstes Ankreuzen zurückholen
            item.setData(Qt.UserRole, teilnehmer_id)
            self.teilnehmer_liste.addItem(item)
        self._haken_geaendert()

    def _haken_geaendert(self) -> None:
        waehlbar = any(self.teilnehmer_liste.item(row).flags() & Qt.ItemIsUserCheckable
                       for row in range(self.teilnehmer_liste.count()))
        self._ok_aktualisieren(waehlbar, bool(self.ausgewaehlte_ids()))

    def _alle_umschalten(self, zustand) -> None:
        with QSignalBlocker(self.teilnehmer_liste):  # sonst zählte jeder Haken die ganze Liste neu
            for row in range(self.teilnehmer_liste.count()):
                if self.teilnehmer_liste.item(row).flags() & Qt.ItemIsUserCheckable:
                    self.teilnehmer_liste.item(row).setCheckState(zustand)
        self._haken_geaendert()

    def ausgewaehlte_ids(self) -> list[int]:
        return [
            self.teilnehmer_liste.item(row).data(Qt.UserRole)
            for row in range(self.teilnehmer_liste.count())
            if self.teilnehmer_liste.item(row).checkState() == Qt.Checked
        ]

    def quelle_conn(self) -> sqlite3.Connection | None:
        return self._quelle_conn

    def schliesse_quelle(self) -> None:
        if self._quelle_conn is not None:
            self._quelle_conn.close()
            self._quelle_conn = None


class ErgebnisseSicherungDialog(_NurMitHaken, QDialog):
    """Holt einzelne Ergebniswerte aus einer automatischen Kopie des Termins zurück (Marco
    12.11.2026, Ansicht „Datensicherung“). Je Teilnehmer mit Unterschieden stehen die Werte (eine
    Disziplin, Disqualifiziert, Abbruch, Stechen-Sieger) mit dem jetzigen Stand und dem der Kopie
    nebeneinander; angekreuzte Werte werden auf den Stand der Kopie gesetzt. Nichts ist
    vorangekreuzt. Die Kopie wird nur gelesen; das Schreiben macht der Aufrufer mit der offenen
    `quelle_conn()` und muss danach `schliesse_quelle()` rufen."""

    def __init__(self, parent, conn, kopien: list):
        super().__init__(parent)
        self.setWindowTitle("Ergebnisse aus automatischer Kopie wiederherstellen")
        self.resize(760, 520)
        self._conn = conn
        self._kopien = kopien
        self._quelle_conn: sqlite3.Connection | None = None

        self.kopie_combo = QComboBox()
        gezaehlt = [self._unterschiede_zaehlen(pfad) for pfad, _zeit in kopien]
        # D-5: wie im Dialog „Aus Sicherung holen“ - abweichende Kopien markiert, nie vorgewählt,
        # beim Übernehmen mit Rückfrage.
        self._abweichungen = [_kopie_abweichung_lesen(pfad, conn) for pfad, _zeit in kopien]
        self._abweichung_label = _abweichungs_label()
        for (pfad, zeit), zahlen, abweichung in zip(kopien, gezaehlt, self._abweichungen):
            text = zeit.strftime("Kopie vom %d.%m.%Y um %H:%M:%S Uhr")
            text += kopie_art_text(pfad)
            if zahlen is None:
                text += " – nicht lesbar"
            elif not any(zahlen):
                text += " – keine Unterschiede"
            else:
                anders, nur_kopie, nur_termin = zahlen
                text += "".join([f" – {anders} Teilnehmer mit Unterschieden" if anders else "",
                                 f" – {nur_kopie} nicht zuzuordnen" if nur_kopie else "",
                                 f" – {nur_termin} nur im Termin" if nur_termin and not (anders or nur_kopie) else ""])
            if abweichung:
                text += " – Verein/Datum weichen ab"
            self.kopie_combo.addItem(text)
        # die neueste mit etwas zum Zurückholen, sonst die neueste, in der etwas steht, das im Termin fehlt
        stelle = 0 if any(z and z[0] and a is None for z, a in zip(gezaehlt, self._abweichungen)) else 1
        vorauswahl = _vorauswahl_kopie([z and z[stelle] for z in gezaehlt], self._abweichungen)
        self.kopie_combo.setCurrentIndex(vorauswahl)
        self.kopie_combo.currentIndexChanged.connect(self._kopie_gewaehlt)

        self.baum = QTreeWidget()
        self.baum.setColumnCount(3)
        self.baum.setHeaderLabels(["Teilnehmer / Wert", "Jetzt im Termin", "In der Kopie"])
        self.baum.setRootIsDecorated(True)
        self.baum.header().setStretchLastSection(True)
        self.baum.setColumnWidth(0, 260)
        self.baum.setColumnWidth(1, 220)
        zugaengliche_namen_setzen(self, {
            "kopie_combo": "Automatische Kopie des Termins",
            "baum": "Ergebniswerte, die sich von der Kopie unterscheiden",
        })
        self.baum.itemChanged.connect(lambda _item, _spalte: self._haken_geaendert())
        self.rest_label = UmbruchLabel("")
        self.rest_label.hide()
        haken_hinweis = self._haken_hinweis("einen Wert")
        alle_btn = QPushButton("Alle auswählen")
        alle_btn.clicked.connect(lambda: self._alle_umschalten(Qt.Checked))
        keine_btn = QPushButton("Keine auswählen")
        keine_btn.clicked.connect(lambda: self._alle_umschalten(Qt.Unchecked))
        auswahl_zeile = QHBoxLayout()
        auswahl_zeile.addWidget(alle_btn)
        auswahl_zeile.addWidget(keine_btn)
        auswahl_zeile.addStretch()
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        if not kopien:
            layout.addWidget(QLabel(
                "Es gibt keine automatische Kopie dieses Termins. Sie entsteht beim Öffnen und "
                "Beenden des Programms sowie vor dem Löschen, wenn der Schalter unter "
                "„Einstellungen“ eingeschaltet ist."))
            self.buttons.button(QDialogButtonBox.Ok).setEnabled(False)
        else:
            hinweis = QLabel(
                "Automatische Kopie des Termins (Pfeil rechts aufklappen, um eine andere zu wählen; "
                "vorgewählt ist die neueste mit Unterschieden). Angekreuzte Werte werden auf den "
                "Stand der Kopie zurückgesetzt, die jetzigen Werte dabei überschrieben. "
                "Fehlende Teilnehmer holt „Aus Sicherung holen…“ unter „Teilnehmer“, „Weitere Aktionen“.")
            hinweis.setWordWrap(True)
            layout.addWidget(hinweis)
            layout.addWidget(self.kopie_combo)
            layout.addWidget(self._abweichung_label)
            layout.addLayout(auswahl_zeile)
            layout.addWidget(self.baum)
            layout.addWidget(self.rest_label)
            layout.addWidget(haken_hinweis)
        layout.addWidget(self.buttons)
        enter_loest_knopf_aus(self)
        if kopien:
            self._kopie_gewaehlt(vorauswahl)

    def _unterschiede_lesen(self, pfad) -> tuple[sqlite3.Connection, list[dict], list[dict], int]:
        """Dazu die Ergebnisse der Kopie ohne eindeutig gleichen Start im Termin und wie viele Starts mit Ergebnis es nur dort gibt."""
        quelle = termin_lesend_pruefen(pfad, ohne_fremdobjekte=True)  # D-6
        try:
            termin_unversehrt_pruefen(quelle)
            unterschiede = ergebnis_unterschiede(quelle, self._conn)
            nur_kopie, nur_termin = ergebnisse_nicht_zuzuordnen(quelle, self._conn)
            quelle.set_progress_handler(None, 0)
        except BaseException:
            quelle.close()
            raise
        return quelle, unterschiede, nur_kopie, nur_termin

    def _unterschiede_zaehlen(self, pfad) -> tuple[int, int, int] | None:
        try:
            quelle, unterschiede, nur_kopie, nur_termin = self._unterschiede_lesen(pfad)
        except (sqlite3.Error, OSError, KeyError, IndexError, TypeError, ValueError):
            return None
        quelle.close()
        return len(unterschiede), len(nur_kopie), nur_termin

    def _hinweis(self, text: str) -> None:
        item = QTreeWidgetItem([text])
        item.setFlags(Qt.NoItemFlags)
        self.baum.addTopLevelItem(item)
        self._ok_aktualisieren(False, False)

    def _abweichung_anzeigen(self, index: int) -> None:
        text = self._abweichungen[index] if 0 <= index < len(self._abweichungen) else None
        self._abweichung_label.setText(text or "")
        self._abweichung_label.setVisible(bool(text))

    def accept(self) -> None:
        """D-5: Eine Kopie, die nicht zum Termin passt, wird nur nach Rückfrage übernommen (gefragt
        wird nur, wenn etwas angekreuzt ist)."""
        index = self.kopie_combo.currentIndex()
        abweichung = self._abweichungen[index] if 0 <= index < len(self._abweichungen) else None
        if (abweichung and self.ausgewaehlte_werte()
                and not _ja_nein(self, "Kopie eines anderen Termins?", f"{abweichung}\n\nTrotzdem übernehmen?")):
            return
        super().accept()

    def _kopie_gewaehlt(self, index: int) -> None:
        self.schliesse_quelle()
        self.baum.clear()
        self.rest_label.hide()
        self._abweichung_anzeigen(index)
        if not (0 <= index < len(self._kopien)):
            return
        try:
            self._quelle_conn, unterschiede, nur_kopie, nur_termin = self._unterschiede_lesen(self._kopien[index][0])
        except (sqlite3.Error, OSError, KeyError, IndexError, TypeError, ValueError) as exc:
            grund = _klartext_fehler(exc).replace(chr(10) * 2, " ") if isinstance(exc, (sqlite3.Error, OSError)) \
                else f"Die Datei enthält nicht alle erwarteten Angaben (Technisch: {type(exc).__name__}: {exc})."
            self._hinweis(f"Diese Kopie konnte nicht gelesen werden. {grund} Bitte eine andere Kopie wählen.")
            return
        if not unterschiede and not nur_kopie:
            self._hinweis((f"Im Termin {'steht ein Ergebnis' if nur_termin == 1 else f'stehen {nur_termin} Ergebnisse'} zu Starts, "
                           "die es in dieser Kopie nicht gibt. Alle anderen Ergebnisse stimmen überein. " if nur_termin else
                           "Die Ergebnisse in dieser Kopie stimmen mit dem Termin überein. ")
                          + "Eine ältere oder neuere Kopie wählen?")
            return
        with QSignalBlocker(self.baum):
            self._baum_fuellen(unterschiede)
            self._rest_zeigen(nur_kopie, bool(unterschiede))
        self._haken_geaendert()

    def _haken_geaendert(self) -> None:
        waehlbar = any(self.baum.topLevelItem(i).flags() & Qt.ItemIsUserCheckable for i in range(self.baum.topLevelItemCount()))
        self._ok_aktualisieren(waehlbar, bool(self.ausgewaehlte_werte()))

    def _rest_zeigen(self, nur_kopie: list[dict], auch_unterschiede: bool) -> None:
        """Ergebnisse, die nur in der Kopie stehen: ohne Haken, denn sie gehören zu keinem Start im Termin eindeutig."""
        for eintrag in nur_kopie:
            kopf = QTreeWidgetItem([f"Nicht zuzuordnen: {eintrag['name']}"])
            kopf.setFlags(Qt.ItemIsEnabled)
            self.baum.addTopLevelItem(kopf)
            kopf.setFirstColumnSpanned(True)
            for wert in eintrag["werte"]:
                kind = QTreeWidgetItem([wert["bezeichnung"], "–", ergebnis_wert_text(wert["schluessel"], wert["kopie"])])
                kind.setFlags(Qt.ItemIsEnabled)
                kopf.addChild(kind)
            kopf.setExpanded(True)
        self.rest_label.setText(
            "„Nicht zuzuordnen“ heißt: Im Termin steht kein eindeutig gleicher Start (Team, Chip-Nr., Prüfung und LK). Zurückholen "
            "lässt es sich hier deshalb nicht. Fehlt der Teilnehmer ganz, hilft „Aus Sicherung holen…“. Sonst öffne die Kopie selbst "
            "und übertrage die Punkte von Hand: in der Terminübersicht „Andere Termin-Datei öffnen…“, Ordner „Auto-Sicherung“, "
            f"Datei „{os.path.basename(self._kopien[self.kopie_combo.currentIndex()][0])}“.")
        self.rest_label.setVisible(bool(nur_kopie))

    def _baum_fuellen(self, unterschiede: list[dict]) -> None:
        for eintrag in unterschiede:
            kopf = QTreeWidgetItem([eintrag["name"]])
            kopf.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            kopf.setCheckState(0, Qt.Unchecked)  # nichts ohne bewusstes Ankreuzen überschreiben
            self.baum.addTopLevelItem(kopf)
            kopf.setFirstColumnSpanned(True)
            for wert in eintrag["werte"]:
                kind = QTreeWidgetItem([
                    wert["bezeichnung"],
                    ergebnis_wert_text(wert["schluessel"], wert["aktuell"]),
                    ergebnis_wert_text(wert["schluessel"], wert["kopie"]),
                ])
                kind.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
                kind.setCheckState(0, Qt.Unchecked)
                kind.setData(0, Qt.UserRole, (eintrag["teilnehmer_id"], wert["schluessel"]))
                kopf.addChild(kind)
            kopf.setExpanded(True)

    def _alle_umschalten(self, zustand) -> None:
        with QSignalBlocker(self.baum):  # sonst zählte jeder Haken den ganzen Baum neu
            for i in range(self.baum.topLevelItemCount()):
                kopf = self.baum.topLevelItem(i)
                for j in range(kopf.childCount() if kopf.flags() & Qt.ItemIsUserCheckable else 0):
                    kopf.child(j).setCheckState(0, zustand)
        if self.baum.topLevelItemCount() and self.baum.topLevelItem(0).childCount():
            self._haken_geaendert()

    def ausgewaehlte_werte(self) -> list[tuple[int, str]]:
        """Die angekreuzten Werte als (Teilnehmer-ID, Schlüssel)."""
        auswahl = []
        for i in range(self.baum.topLevelItemCount()):
            kopf = self.baum.topLevelItem(i)
            for j in range(kopf.childCount()):
                kind = kopf.child(j)
                if kind.checkState(0) == Qt.Checked:
                    auswahl.append(kind.data(0, Qt.UserRole))
        return auswahl

    def quelle_conn(self) -> sqlite3.Connection | None:
        return self._quelle_conn

    def schliesse_quelle(self) -> None:
        if self._quelle_conn is not None:
            self._quelle_conn.close()
            self._quelle_conn = None


#: Was eine Sicherung enthält (UX-Test 12/2026); db_sicherung.sicherung_erstellen packt nur die Termin-Dateien ein.
SICHERUNG_INHALT = (
    "Darin sind alle Termine mit Teilnehmern, Zeitplan, Ergebnissen und Abrechnung, aber nicht deine Ausdrucke (PDF) "
    "und die Einstellungen des Programms.")


def passwort_anzeigen_haken(*felder: QLineEdit) -> QCheckBox:
    """Haken „Passwort anzeigen“ für Passwortfelder; anfangs aus, die Eingabe ist also verdeckt."""
    haken = QCheckBox("Passwort anzeigen")
    for feld in felder:
        feld.setEchoMode(QLineEdit.Password)
        haken.toggled.connect(
            lambda an, feld=feld: feld.setEchoMode(QLineEdit.Normal if an else QLineEdit.Password))
    return haken


class PasswortAbfrage(QDialog):
    """Fragt beim Wiederherstellen nach dem Passwort der Sicherung. Gespeichert wird es nicht."""

    def __init__(self, parent, titel: str, text: str):
        super().__init__(parent)
        self.setWindowTitle(titel)
        self.passwort_feld = QLineEdit()
        self.passwort_feld.setAccessibleName("Passwort")
        self.anzeigen_haken = passwort_anzeigen_haken(self.passwort_feld)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(text))
        layout.addWidget(self.passwort_feld)
        layout.addWidget(self.anzeigen_haken)
        layout.addWidget(knoepfe)
        enter_loest_knopf_aus(self)
        self.passwort_feld.setFocus()

    @classmethod
    def fragen(cls, parent, titel: str, text: str) -> str | None:
        """Das eingegebene Passwort (auch leer) oder None bei Abbruch."""
        dialog = cls(parent, titel, text)
        return dialog.passwort_feld.text() if _ausfuehren(dialog) == QDialog.Accepted else None


class SicherungErstellenDialog(QDialog):
    """Fragt vor dem Erstellen einer Sicherung ab, ob das ZIP mit einem Passwort
    geschützt werden soll (Checkbox, Passwortfeld standardmäßig deaktiviert) - siehe
    DatensicherungTab._sicherung_erstellen. Ohne Häkchen entsteht ein normales,
    unverschlüsseltes ZIP. `richter_hinweis`: was über nicht geholte Ergebnisse der Richter zu sagen ist, "" für nichts."""

    def __init__(self, parent=None, richter_hinweis: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Sicherung erstellen")

        self.passwort_checkbox = QCheckBox("Mit Passwort schützen")

        self.passwort_feld = QLineEdit()
        self.passwort_wiederholen_feld = QLineEdit()
        self.anzeigen_haken = passwort_anzeigen_haken(self.passwort_feld, self.passwort_wiederholen_feld)
        for teil in (self.passwort_feld, self.passwort_wiederholen_feld, self.anzeigen_haken):
            teil.setEnabled(False)
            self.passwort_checkbox.toggled.connect(teil.setEnabled)

        formular = QFormLayout()
        formular.addRow("Passwort:", self.passwort_feld)
        formular.addRow("Passwort wiederholen:", self.passwort_wiederholen_feld)
        formular.addRow("", self.anzeigen_haken)

        hinweis = UmbruchLabel(
            "Sichert ALLE Termine in eine einzige Sicherungsdatei (nicht nur den gerade "
            f"geöffneten Termin) - z. B. auf einen USB-Stick. {SICHERUNG_INHALT}\n\nMit Passwort wird die "
            "Sicherungsdatei verschlüsselt, sodass niemand ohne Passwort die Teilnehmerdaten "
            "lesen kann. Das Passwort wird nicht gespeichert und lässt sich nicht "
            "wiederherstellen - bitte gut aufbewahren.\n\n"
            # UX-Test 12/2026 (B10, Marco 16.12.2026)
            "Ohne Passwort ist die Sicherung unverschlüsselt – für USB-Sticks ein Passwort wählen."
        )

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._pruefen_und_akzeptieren)
        buttons.rejected.connect(self.reject)

        # Nur ein Hinweis, keine Sperre (Nachprobe 28.12.2026, N5)
        self.richter_hinweis = HinweisZeile("fehlt")
        self.richter_hinweis.setzen(richter_hinweis)

        layout = QVBoxLayout(self)
        layout.addWidget(self.richter_hinweis)
        layout.addWidget(hinweis)
        layout.addWidget(self.passwort_checkbox)
        layout.addLayout(formular)
        layout.addWidget(buttons)
        enter_loest_knopf_aus(self)

    def showEvent(self, event) -> None:  # type: ignore[override]
        """Vor dem Anzeigen rechnet Qt mit einer geschätzten Breite, der Hinweis war dann unten abgeschnitten."""
        super().showEvent(event)
        hoehe = self.layout().totalHeightForWidth(self.width())
        if hoehe > self.height():
            self.resize(self.width(), hoehe)

    def _pruefen_und_akzeptieren(self) -> None:
        if self.passwort_checkbox.isChecked():
            if not self.passwort_feld.text():
                QMessageBox.warning(self, "Passwort fehlt", "Bitte ein Passwort eingeben oder das Häkchen entfernen.")
                return
            if self.passwort_feld.text() != self.passwort_wiederholen_feld.text():
                QMessageBox.warning(self, "Passwörter unterschiedlich", "Die beiden Passwort-Eingaben stimmen nicht überein.")
                return
        self.accept()

    def passwort(self) -> str | None:
        """Gibt das eingegebene Passwort zurück, oder None, wenn kein Passwortschutz
        gewünscht wurde."""
        if self.passwort_checkbox.isChecked():
            return self.passwort_feld.text()
        return None


def _wiederherstellungsziele_planen(namen, vorhandene, ordner, aktion_fuer) -> tuple[dict[str, str], int]:
    """Legt für jede Termin-Datei einer Sicherung den Zieldateinamen fest und liefert
    (entscheidungen, anzahl_uebersprungen) für db_sicherung.sicherung_wiederherstellen().
    `aktion_fuer(name)` wird nur bei einem Namenskonflikt aufgerufen und liefert
    "ueberschreiben", "kopie" oder "ueberspringen" (siehe Wiederherstellung._konflikt_abfragen).

    Codeprüfung 22.09., G5: Die Kopie-Namen werden bewusst erst NACH allen Rückfragen
    vergeben und dabei alle schon eingeplanten Zielnamen (auch die auf sich selbst
    abgebildeten, also neue und zu überschreibende Einträge) als belegt übergeben. Sonst
    konnten zwei ZIP-Einträge auf dieselbe Zieldatei landen - z. B. enthält die Sicherung
    "A.sqlite" (vorhanden, als Kopie -> "A (2).sqlite") UND ein noch nicht vorhandenes
    "A (2).sqlite", und einer überschrieb still den anderen. Die Reihenfolge der Einträge
    im ZIP spielt durch die zweite Runde keine Rolle mehr.

    Sicherheitskorrektur Q-1 (07.10.2026), Details folgen."""
    vorhandene_namen = {n.casefold(): n for n in vorhandene}
    entscheidungen: dict[str, str] = {}
    als_kopie: list[str] = []
    uebersprungen = 0
    for name in namen:
        vorhandener_name = vorhandene_namen.get(name.casefold())
        if vorhandener_name is None:
            if name.casefold() in {ziel.casefold() for ziel in entscheidungen.values()}:
                als_kopie.append(name)
            else:
                entscheidungen[name] = name
            continue
        aktion = aktion_fuer(name)
        if aktion == "ueberschreiben":
            entscheidungen[name] = vorhandener_name
        elif aktion == "kopie":
            als_kopie.append(name)
        else:  # "ueberspringen"
            uebersprungen += 1
    for name in als_kopie:
        # Die vorhandenen Namen ausdrücklich als belegt mitgeben (Q-1).
        entscheidungen[name] = eindeutigen_dateinamen_finden(
            ordner, name, bereits_vergeben=set(entscheidungen.values()) | set(vorhandene_namen.values())
        )
    return entscheidungen, uebersprungen


#: Vorschlag für die Prüfungsgebühr, solange noch keine eigene hinterlegt wurde (siehe
#: VeranstaltungsDialog unten) - frei änderbar je Termin, dient nur als Startwert.
_STANDARD_PRUEFUNGSGEBUEHR = "12,00"


def _mit_sqlite_endung(pfad: str) -> str:
    return pfad if not pfad or pfad.lower().endswith(".sqlite") else pfad + ".sqlite"


def _volles_jahr(text: str) -> str:
    """„14.11.26“ als 14.11.2026, alles andere unverändert."""
    treffer = re.fullmatch(r"\s*(\d{1,2})\.(\d{1,2})\.(\d{2})\s*", text)
    if not treffer:
        return text
    tag, monat, jahr = treffer.groups()
    return f"{int(tag):02d}.{int(monat):02d}.20{jahr}"


class VeranstaltungsDialog(VerwerfenRueckfrage, QDialog):
    """Abfrage der Veranstaltungs-Stammdaten - entweder beim Neuanlegen eines Termins
    (inklusive Speicherort, der aus Verein + Datum vorgeschlagen wird und sich anpasst,
    solange der Nutzer ihn nicht selbst geändert hat) oder zum nachträglichen Bearbeiten
    eines bereits geöffneten Termins (ohne Speicherort-Feld, mit den bisherigen Werten
    vorbelegt). Die Zusatzfelder (Vereins-Nr., Prüfungsnummer, Richter 1-5,
    Prüfungsleiter) sind rein optional und werden nur für die Statistik-PDF gebraucht
    (siehe pdf_export.erstelle_statistik_pdf) - sie stehen oft erst kurz vor oder am
    Prüfungstag fest, daher lassen sie sich jederzeit nachträglich ergänzen/ändern. Die
    Prüfungsgebühr ED/DK wird für die "Übersicht für Prüfungsleitung"-PDF gebraucht
    (siehe pdf_export.erstelle_pruefungsleitung_uebersicht_pdf) und ist mit einem
    Standardwert vorbelegt, der sich pro Termin überschreiben lässt.
    Nutzerwunsch 28.09.2026: Verband, Meldestelle und die angebotenen Prüfungen erscheinen
    im ausfüllbaren Anmeldeformular (siehe pdf_export.erstelle_anmeldeformular_pdf) - nur
    die hier angehakten Prüfungen sind dort ankreuzbar."""

    def __init__(self, parent=None, vorbelegung: dict | None = None, bearbeiten: bool = False,
                 speichern=None, vorlagen: list | None = None, starts: dict[str, int] | None = None,
                 nummern: list[tuple[str, int]] | None = None):
        super().__init__(parent)
        # Schon vergebene Startnummern (desktop_startnummern.vergebene_nummern) für die Vorschau der Bereiche.
        self._nummern = nummern or []
        self._bearbeiten = bearbeiten
        # Gemeldete Starts je Prüfungskürzel, für die Rückfrage beim Abwählen (_abgewaehlte_pruefungen_klaeren).
        self._starts = starts or {}
        # UX-Test 12/2026 (A8, Marco 16.12.2026): beim Anlegen Richter und Angebot aus einem vorhandenen Termin
        # übernehmen (TerminInfo-Einträge, z. B. aus liste_termine) - ohne Teilnehmer und Ergebnisse.
        self._vorlagen = [] if bearbeiten else [t for t in (vorlagen or []) if t.lesbar]
        # Rückruf speichern(dialog), siehe _speichern_vor_dem_schliessen.
        self._speichern = speichern
        self.setWindowTitle("Veranstaltungsdaten bearbeiten" if bearbeiten else "Neuen Termin anlegen")
        vorbelegung = vorbelegung or {}
        self._lr_saetze = {name: vorbelegung.get(name) for name in ("lr_km_satz", "lr_tagespauschale", "checkliste_eigene")}

        self._felder_erstellen(vorbelegung, bearbeiten)
        self._pruefungsgruppe_aufbauen(vorbelegung)
        self._bereichsgruppe_aufbauen(vorbelegung)
        self._layout_aufbauen(self._formular_aufbauen(bearbeiten))
        self._beim_oeffnen = self._eingaben()  # fragt vor dem Verwerfen, seit Frage 48 auch beim Anlegen

    def _eingaben(self, ohne: tuple = ()) -> list:
        """Das Datum mit vollem Jahr: Beim Verlassen des Felds ergänzt es _jahr_ergaenzen, das ist keine Eingabe."""
        return [*super()._eingaben((self.datum, *ohne)), _volles_jahr(self.datum.text()).strip()]

    def _felder_erstellen(self, vorbelegung: dict, bearbeiten: bool) -> None:
        """Eingabefelder der Veranstaltungsdaten (mit Vorbelegung)."""

        def feld(name: str) -> QLineEdit:
            text = vorbelegung.get(name) or ""
            eingabe = QLineEdit(text)
            # Sicherheitskorrektur I-5: Obergrenze wie beim Speichern (db.VERANSTALTUNG_LAENGEN); ein
            # schon vorhandener, längerer Altwert bleibt unbegrenzt, damit er nicht still gekürzt wird.
            hoechstens = VERANSTALTUNG_LAENGEN.get(name, (None, None))[1]
            if hoechstens and len(text) <= hoechstens:
                eingabe.setMaxLength(hoechstens)
                LaengenHinweis(eingabe)
            return eingabe

        def geld_feld(name: str) -> QLineEdit:
            # Teil 2 Nr. 8a: Standardgebühr nur beim Anlegen - ein bewusst geleertes Feld
            # bleibt beim Bearbeiten leer.
            return QLineEdit(vorbelegung.get(name) or ("" if bearbeiten else _STANDARD_PRUEFUNGSGEBUEHR))

        self.verein = feld("verein")
        self.ort = feld("ort")
        self.datum = QLineEdit(datum_anzeige(vorbelegung.get("datum")))
        self.datum.setPlaceholderText("TT.MM.JJJJ")
        # UX-Test 03.11.2026, X15: „14.11.26“ wurde abgelehnt - beim Verlassen des Felds zu
        # 14.11.2026 ergänzen (nur hier, ein Prüfungstermin liegt nie im 20. Jahrhundert).
        self.datum.editingFinished.connect(self._jahr_ergaenzen)
        # Funktionstest 12/2026, V4 (Marco 16.12.2026): welche PO zum eingetragenen Datum gilt. Das bisherige
        # Datum in ISO-Form, auch wenn es noch in einer Altform gespeichert ist (sonst fragte das erste
        # Bearbeiten unnötig nach); die Demo schaltet die Rückfrage ab (vergangenheit_pruefen).
        vorher = lies_pruefungsdatum(vorbelegung.get("datum"))
        self._datum_vorher = vorher.isoformat() if vorher else ""
        self.vergangenheit_pruefen = True
        self.po_hinweis = QLabel("")
        self.po_hinweis.setWordWrap(True)
        self.datum.textChanged.connect(self._po_hinweis_aktualisieren)
        self._po_hinweis_aktualisieren()
        self.vereins_nr = feld("vereins_nr")
        self.pruefungsnummer = feld("pruefungsnummer")
        self.wertungsrichter_1 = feld("wertungsrichter_1")
        self.wertungsrichter_2 = feld("wertungsrichter_2")
        self.wertungsrichter_3 = feld("wertungsrichter_3")
        self.wertungsrichter_4 = feld("wertungsrichter_4")
        self.wertungsrichter_5 = feld("wertungsrichter_5")
        self.pruefungsleiter = feld("pruefungsleiter")
        self.pruefungsgebuehr_ed = geld_feld("pruefungsgebuehr_ed")
        self.pruefungsgebuehr_dk = geld_feld("pruefungsgebuehr_dk")
        self.verband = feld("verband")
        self.meldestelle = QPlainTextEdit(vorbelegung.get("meldestelle") or "")
        self.meldestelle.setPlaceholderText("z. B. Name, Anschrift, E-Mail-Adresse")
        self.meldestelle.setTabChangesFocus(True)
        self.meldestelle.setFixedHeight(self.meldestelle.fontMetrics().lineSpacing() * 4 + 12)

    def _pruefungsgruppe_aufbauen(self, vorbelegung: dict) -> None:
        # Ankreuzbare Prüfungen des Anmeldeformulars, angeordnet wie dort: je Art/Disziplin
        # eine Zeile (DK, Trümmer, Behältnisse, Fläche), je Leistungsklasse eine Spalte.
        vorher_angeboten = {p.kuerzel for p in angebotene_pruefungen(vorbelegung)}
        self._vorher_angeboten = vorher_angeboten
        self.pruefung_checkboxen: dict[str, QCheckBox] = {}
        self.gruppe_pruefungen = QGroupBox("Angebotene Prüfungen (für das Anmeldeformular)")
        pruefungen_raster = QGridLayout(self.gruppe_pruefungen)
        for i, pruefung in enumerate(ALLE_PRUEFUNGEN):
            checkbox = QCheckBox(pruefung.bezeichnung)
            checkbox.setChecked(pruefung.kuerzel in vorher_angeboten)
            self.pruefung_checkboxen[pruefung.kuerzel] = checkbox
            pruefungen_raster.addWidget(checkbox, i // 3, i % 3)

    def _bereichsgruppe_aufbauen(self, vorbelegung: dict) -> None:
        # UX-Test 02.10.2026, U1: Startnummern-Bereich je Prüfung für "Fehlende
        # Startnummern vergeben…". Nur für angebotene Prüfungen sichtbar (sind keine
        # angehakt, für alle 12) - Marcos Entscheidung 03.10.2026.
        self._vorher_bereiche = vorher_bereiche = startnummer_bereiche(vorbelegung)
        self.bereich_felder: dict[str, tuple[QLabel, QLineEdit, QLineEdit]] = {}
        self.gruppe_bereiche = QGroupBox("Startnummern-Bereiche (für „Fehlende Startnummern vergeben…“)")
        bereiche_raster = QGridLayout(self.gruppe_bereiche)
        # Marco 09.10.2026: Bereiche aus einer Anzahl je Prüfung automatisch festlegen
        # (Standardgröße, je Prüfung änderbar), lückenlos ab 1 in der Reihenfolge der
        # Prüfungen. Die Anzahl je Prüfung wird nicht gespeichert, sondern beim Öffnen aus
        # dem vorhandenen Bereich abgeleitet.
        self.standard_groesse = QSpinBox()
        self.standard_groesse.setRange(1, 999)
        self.standard_groesse.setValue(startnummer_bereichsgroesse(vorbelegung))
        self.standard_uebernehmen_btn = QPushButton("Für alle übernehmen")
        self.standard_uebernehmen_btn.clicked.connect(self._standardgroesse_uebernehmen)
        self.automatisch_btn = QPushButton("Bereiche automatisch festlegen")
        self.automatisch_btn.clicked.connect(self._bereiche_automatisch_festlegen)
        # Zwei Zeilen statt einer: in einer Zeile war die Gruppe breiter als der Dialog
        # (waagerechte Scrollleiste, Marco 09.10.2026).
        groesse_zeile = QHBoxLayout()
        groesse_zeile.addWidget(QLabel("Standardgröße je Prüfung:"))
        groesse_zeile.addWidget(self.standard_groesse)
        groesse_zeile.addStretch(1)
        knopf_zeile = QHBoxLayout()
        knopf_zeile.addWidget(self.standard_uebernehmen_btn)
        knopf_zeile.addWidget(self.automatisch_btn)
        knopf_zeile.addStretch(1)
        bereiche_raster.addLayout(groesse_zeile, 0, 0, 1, 5)
        bereiche_raster.addLayout(knopf_zeile, 1, 0, 1, 5)
        bereiche_raster.addWidget(QLabel("Prüfung"), 2, 0)
        bereiche_raster.addWidget(QLabel("Anzahl"), 2, 1)
        bereiche_raster.addWidget(QLabel("von"), 2, 2)
        bereiche_raster.addWidget(QLabel("bis"), 2, 3)
        self.anzahl_felder: dict[str, QSpinBox] = {}
        for zeile, pruefung in enumerate(ALLE_PRUEFUNGEN, start=3):
            beschriftung = QLabel(pruefung.bezeichnung)
            anzahl_feld = QSpinBox()
            anzahl_feld.setRange(0, 999)
            anzahl_feld.setSpecialValueText("keine")
            anzahl_feld.setValue(self.standard_groesse.value())
            von_feld, bis_feld = QLineEdit(), QLineEdit()
            for nummer_feld in (von_feld, bis_feld):
                nummer_feld.setValidator(QIntValidator(1, 999, nummer_feld))  # wie Startnummer-Feld
                nummer_feld.setMaximumWidth(80)
            if pruefung.kuerzel in vorher_bereiche:
                von, bis = vorher_bereiche[pruefung.kuerzel]
                von_feld.setText(str(von))
                bis_feld.setText(str(bis))
                if 1 <= bis - von + 1 <= 999:
                    anzahl_feld.setValue(bis - von + 1)
            bereiche_raster.addWidget(beschriftung, zeile, 0)
            bereiche_raster.addWidget(anzahl_feld, zeile, 1)
            bereiche_raster.addWidget(von_feld, zeile, 2)
            bereiche_raster.addWidget(bis_feld, zeile, 3)
            self.bereich_felder[pruefung.kuerzel] = (beschriftung, von_feld, bis_feld)
            self.anzahl_felder[pruefung.kuerzel] = anzahl_feld
            # Verifikation V1 (Marco 09.10.2026): von Hand geänderte von/bis-Felder ziehen
            # die Anzahl mit, damit ein späteres "automatisch festlegen" sie beibehält.
            for nummer_feld in (von_feld, bis_feld):
                nummer_feld.textEdited.connect(
                    lambda _text, kuerzel=pruefung.kuerzel: self._anzahl_aus_bereich(kuerzel)
                )
        bereiche_raster.setColumnStretch(4, 1)
        bereiche_hinweis = QLabel(
            "Nur für die oben angehakten Prüfungen (ohne Haken: alle). Bereiche abgewählter "
            "Prüfungen werden beim Speichern entfernt. Leer lassen = keine automatische Vergabe. "
            "„Bereiche automatisch festlegen“ überschreibt die von/bis-Felder aller angebotenen "
            "Prüfungen: lückenlos ab 1, "
            "je Prüfung so viele Nummern wie unter „Anzahl“ (Anzahl „keine“ = kein Bereich)."
        )
        bereiche_hinweis.setWordWrap(True)
        bereiche_raster.addWidget(bereiche_hinweis, len(ALLE_PRUEFUNGEN) + 3, 0, 1, 5)
        for checkbox in self.pruefung_checkboxen.values():
            checkbox.toggled.connect(self._bereichszeilen_anpassen)
        self._bereichszeilen_anpassen()

    def _formular_aufbauen(self, bearbeiten: bool) -> QWidget:
        """Linke Spalte: Veranstaltung (beim Anlegen mit Speicherort), Richter und Gebühren."""
        spalte = QWidget()
        gruppen = QVBoxLayout(spalte)
        gruppen.setContentsMargins(0, 0, 0, 0)

        def gruppe(titel: str) -> QFormLayout:
            kasten = QGroupBox(titel)
            gruppen.addWidget(kasten)
            formular = QFormLayout(kasten)
            # Eingabefelder wachsen mit der Dialogbreite mit, statt bei einer
            # Fenstervergrößerung auf ihrer ursprünglichen Größe stehen zu bleiben.
            formular.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            return formular

        form = gruppe("Veranstaltung")
        form.addRow("Austragender Verein*", self.verein)
        form.addRow("Vereins-Nr.", self.vereins_nr)
        form.addRow("Ort", self.ort)
        form.addRow("Datum* (TT.MM.JJJJ)", self.datum)
        form.addRow("", self.po_hinweis)
        form.addRow("Prüfungsnummer", self.pruefungsnummer)
        form.addRow("Prüfungsleiter", self.pruefungsleiter)
        form.addRow("Verband", self.verband)
        form.addRow("Meldestelle", self.meldestelle)

        # Teil 2 Nr. 2: Speicherort vor dem Anlegen prüfen; die Demo schaltet das ab (ihr
        # Termin liegt fest im Demo-Ordner und existiert schon).
        self.pfad_pruefen = True
        self.bestehenden_oeffnen = False
        if not bearbeiten:
            self.pfad_feld = QLineEdit()
            self._pfad_manuell_geaendert = False
            self.pfad_feld.textEdited.connect(self._pfad_manuell_markieren)
            self.verein.textChanged.connect(self._pfad_vorschlagen)
            self.datum.textChanged.connect(self._pfad_vorschlagen)
            self._pfad_vorschlagen()

            self.durchsuchen_btn = QPushButton("Durchsuchen…")
            self.durchsuchen_btn.clicked.connect(self._durchsuchen)
            # Eigene Zeile für den Knopf: daneben blieb bei großer Schrift kaum Platz für den Pfad.
            knopf_zeile = QHBoxLayout()
            knopf_zeile.addWidget(self.durchsuchen_btn)
            knopf_zeile.addStretch()
            form.addRow("Speicherort*", self.pfad_feld)
            form.addRow("", knopf_zeile)

        form = gruppe("Richter und Gebühren")
        if self._vorlagen:
            self._vorlage_auswahl_aufbauen()
            form.addRow("Richter, Angebot, Gebühren aus:", self.vorlage_combo)
        for nr, richter in enumerate(self._richterfelder(), start=1):
            form.addRow(f"Richter {nr}", richter)
            richter.textChanged.connect(self._gleiche_richter_zeigen)
        self.gleiche_richter = UmbruchLabel("", name="leise")  # Hinweis, keine Sperre (Marco 24.12.2026)
        form.addRow("", self.gleiche_richter)
        self._gleiche_richter_zeigen()
        for art, gebuehr in (("ED", self.pruefungsgebuehr_ed), ("DK", self.pruefungsgebuehr_dk)):
            form.addRow(f"Prüfungsgebühr {art} (€)", gebuehr)
            self._gebuehr_hinweis_anbringen(form, gebuehr)
        self.gebuehren_herkunft = UmbruchLabel("", name="leise")
        form.addRow("", self.gebuehren_herkunft)
        self._gebuehren_uebernommen: tuple[list[str], str] | None = None  # (Werte ED/DK, Name des Termins)
        for feld in self._gebuehrenfelder():
            feld.textChanged.connect(self._gebuehren_herkunft_zeigen)
        self._gebuehren_herkunft_zeigen()
        gruppen.addStretch()
        return spalte

    def _gebuehrenfelder(self) -> list[QLineEdit]:
        return [self.pruefungsgebuehr_ed, self.pruefungsgebuehr_dk]

    def _gebuehren_herkunft_zeigen(self, *_args) -> None:
        """Woher übernommene Gebühren stammen (Marco 24.12.2026, Frage 74), nur solange sie noch so dastehen."""
        text = ""
        if self._gebuehren_uebernommen is not None:
            werte, termin = self._gebuehren_uebernommen
            gleich = [art for art, wert, feld in zip(("ED", "DK"), werte, self._gebuehrenfelder())
                      if wert and feld.text().strip() == wert]
            if gleich:
                was = "Prüfungsgebühren" if len(gleich) == 2 else f"Prüfungsgebühr {gleich[0]}"
                text = f"{was} übernommen aus: {termin}"
            elif not any(werte):
                text = f"Keine Gebühren eingetragen in: {termin}. Es bleibt bei den bisherigen Beträgen."
        self.gebuehren_herkunft.setText(text)
        self.gebuehren_herkunft.setVisible(bool(text))

    @staticmethod
    def _gebuehr_hinweis_anbringen(form: QFormLayout, gebuehr: QLineEdit) -> None:
        """Hinweis unter dem Feld, wenn dort kein Betrag steht; keine Sperre, nichts wird umgerechnet (Frage 67,
        24.12.2026)."""
        hinweis = UmbruchLabel("", name="leise")
        form.addRow("", hinweis)

        def zeigen(text: str) -> None:
            fraglich = bool(text.strip()) and not gebuehr_ist_betrag(text)
            satz = f"Kein üblicher Betrag. Gedruckt wird „{gebuehr_text(text)}“." if fraglich else ""
            hinweis.setText(satz)
            gebuehr.setAccessibleDescription(satz)
            form.setRowVisible(hinweis, fraglich)

        gebuehr.textChanged.connect(zeigen)
        zeigen(gebuehr.text())

    def _richterfelder(self) -> list[QLineEdit]:
        return [self.wertungsrichter_1, self.wertungsrichter_2, self.wertungsrichter_3, self.wertungsrichter_4,
                self.wertungsrichter_5]

    def _gleiche_richter_zeigen(self) -> None:
        text = gleiche_richter_satz([feld.text() for feld in self._richterfelder()])
        self.gleiche_richter.setText(text)
        self.gleiche_richter.setVisible(bool(text))

    def _vorlage_auswahl_aufbauen(self) -> None:
        """A8: Auswahl des Termins, aus dem Richter 1-5, die angebotenen Prüfungen und die Gebühren übernommen
        werden; „– nicht übernehmen –“ nimmt das zurück (siehe _eigene_werte)."""
        self.vorlage_combo = QComboBox()
        self.vorlage_combo.addItem("– nicht übernehmen –")
        for t in self._vorlagen:
            self.vorlage_combo.addItem(self._vorlage_name(t))
        self.vorlage_combo.setToolTip("Übernimmt Richter 1–5, die angebotenen Prüfungen und die Prüfungsgebühren, "
                                      "keine Teilnehmer und keine Ergebnisse. Alles bleibt änderbar.")
        self.vorlage_combo.setAccessibleName("Richter, Angebot und Gebühren übernehmen aus Termin")
        self._vor_uebernahme: dict = {}
        self._uebernommen: dict = {}  # was die Übernahme eingetragen hat; leer ohne Übernahme
        self.vorlage_combo.currentIndexChanged.connect(self._vorlage_gewaehlt)

    def _uebernehmbare_werte(self) -> dict:
        """Stand aller Felder, die eine Übernahme füllt: Feldname bzw. Prüfungskürzel -> Text bzw. Haken."""
        return {**{f"wertungsrichter_{nr}": f.text() for nr, f in enumerate(self._richterfelder(), start=1)},
                **{f"pruefungsgebuehr_{art}": f.text() for art, f in zip(("ed", "dk"), self._gebuehrenfelder())},
                **{k: c.isChecked() for k, c in self.pruefung_checkboxen.items()}}

    def _eigene_werte(self) -> dict:
        """Der Stand ohne Übernahme: Wo noch das Übernommene steht, der Wert von davor; seitdem von Hand Geändertes
        bleibt."""
        return {name: self._vor_uebernahme[name] if name in self._uebernommen and wert == self._uebernommen[name]
                else wert for name, wert in self._uebernehmbare_werte().items()}

    @staticmethod
    def _vorlage_name(termin) -> str:
        return f"{termin.verein or '(ohne Verein)'} – {datum_anzeige(termin.datum)}"

    def _vorlage_gewaehlt(self, index: int) -> None:
        self._vor_uebernahme = self._eigene_werte()
        werte = dict(self._vor_uebernahme)
        self._gebuehren_uebernommen = None
        if index > 0:
            vorlage = self._vorlagen[index - 1]
            try:
                # Nur lesend wie beim Teilnehmer-Import: keine Migration, kein Schreiben in den anderen Termin.
                quelle = termin_lesend_pruefen(vorlage.pfad)
                try:
                    daten = get_veranstaltung(quelle) or {}
                finally:
                    quelle.close()
            except (sqlite3.Error, OSError) as exc:
                QMessageBox.warning(self, "Termin nicht lesbar",
                                    "Richter, Angebot und Gebühren ließen sich aus diesem Termin nicht übernehmen.\n\n"
                                    + _klartext_fehler(exc))
                self.vorlage_combo.blockSignals(True)
                self.vorlage_combo.setCurrentIndex(0)
                self.vorlage_combo.blockSignals(False)
            else:
                # Eine fremde Datei kann in einer Textspalte anderes enthalten (z. B. ein BLOB) - nur Text
                # übernehmen, sonst bleibt das Feld leer (Verifikation 16.12.2026).
                def text(spalte: str) -> str:
                    wert = daten.get(spalte)
                    return wert if isinstance(wert, str) else ""

                werte.update({f"wertungsrichter_{nr}": text(f"wertungsrichter_{nr}") for nr in range(1, 6)})
                angeboten = {p.kuerzel for p in angebotene_pruefungen(
                    {"angebotene_pruefungen": text("angebotene_pruefungen")})}
                werte.update({k: k in angeboten for k in self.pruefung_checkboxen})
                dort = [text("pruefungsgebuehr_ed").strip(), text("pruefungsgebuehr_dk").strip()]
                # Leer (alter Termin oder nie eingetragen): Es bleibt beim bisherigen Betrag.
                werte.update({name: wert for name, wert in zip(("pruefungsgebuehr_ed", "pruefungsgebuehr_dk"), dort)
                              if wert})
                self._gebuehren_uebernommen = (dort, self._vorlage_name(vorlage))
        for nr, feld in enumerate(self._richterfelder(), start=1):
            feld.setText(werte[f"wertungsrichter_{nr}"])
        for art, feld in zip(("ed", "dk"), self._gebuehrenfelder()):
            feld.setText(werte[f"pruefungsgebuehr_{art}"])
        self._gebuehren_herkunft_zeigen()  # auch wenn sich an den Beträgen nichts geändert hat
        for kuerzel, checkbox in self.pruefung_checkboxen.items():
            checkbox.setChecked(werte[kuerzel])
        # Aus den Feldern gelesen: Ein zu langer Text kann dort gekürzt angekommen sein.
        self._uebernommen = self._uebernehmbare_werte() if self._gebuehren_uebernommen is not None else {}

    def _layout_aufbauen(self, links: QWidget) -> None:
        # Namen für Bildschirmleser: Felder ohne eigenes Beschriftungsfeld.
        zugaengliche_namen_setzen(self, {"standard_groesse": "Standardgröße der Startnummern-Bereiche je Prüfung"})
        if hasattr(self, "pfad_feld"):
            self.pfad_feld.setAccessibleName("Speicherort der Termin-Datei")
        for pruefung in ALLE_PRUEFUNGEN:
            self.anzahl_felder[pruefung.kuerzel].setAccessibleName(f"Anzahl Startnummern {pruefung.bezeichnung}")
            _beschriftung, von_feld, bis_feld = self.bereich_felder[pruefung.kuerzel]
            von_feld.setAccessibleName(f"Startnummer von, {pruefung.bezeichnung}")
            bis_feld.setAccessibleName(f"Startnummer bis, {pruefung.bezeichnung}")
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self._pruefen_und_akzeptieren)
        self.buttons.rejected.connect(self._abbrechen)
        # UX-Test 24.12.2026: wie im Teilnehmerfenster, auch aus einem Feld heraus.
        ok_btn = self.buttons.button(QDialogButtonBox.Ok)
        ok_btn.setToolTip("Tastenkürzel: Strg+S")
        self._speichern_kuerzel = QShortcut(QKeySequence.Save, self)
        self._speichern_kuerzel.setAutoRepeat(False)
        self._speichern_kuerzel.activated.connect(self._speichern_klicken)

        # Mit Meldestelle und Prüfungsauswahl (28.09.2026) wurde der Dialog für kleinere
        # Bildschirme zu hoch - Inhalt deshalb wie im TeilnehmerDialog in einem
        # QScrollArea, OK/Abbrechen bleiben fest am unteren Rand erreichbar.
        # Nachtest 2 (N14): zweispaltig - links die Eckdaten, rechts Prüfungen und
        # Startnummern-Bereiche; „Behältnisse“, „Fläche“ und die Bereiche lagen sonst unter dem
        # Bildlauf. Die Höhe richtet sich nach dem Inhalt (höchstens 90 % des Bildschirms).
        # Reicht die Breite nicht (Schrift „Sehr groß“), stehen die Spalten untereinander.
        rechts = QWidget()
        rechts_layout = QVBoxLayout(rechts)
        rechts_layout.setContentsMargins(0, 0, 0, 0)
        rechts_layout.addWidget(self.gruppe_pruefungen)
        rechts_layout.addWidget(self.gruppe_bereiche)
        rechts_layout.addStretch()  # überschüssige Höhe nicht auf die Prüfungsauswahl verteilen
        inhalt_container = SpaltenReihe(links, rechts, zeichen=0)
        self._zuerst_bereiche = False
        self._inhalt_scroll = inhalt_scroll = _scrollflaeche(inhalt_container)
        inhalt_scroll.setFrameShape(QFrame.NoFrame)  # die Gruppen haben schon einen Rahmen

        layout = QVBoxLayout(self)
        layout.addWidget(inhalt_scroll, 1)
        layout.addWidget(self.buttons)
        # UX-Test 12/2026 (B9e): Mit dem Fokus wurde ein Knopf zum Standardknopf und damit fett (Stylesheet
        # „:default“) - breiter als sein Platz, „ereiche automatisch festlege“. Standardknopf bleibt „OK“, Enter
        # löst trotzdem den Knopf mit dem Fokus aus.
        enter_loest_knopf_aus(self)
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint)
        _groesse_auf_bildschirm_begrenzen(self, 1000, 700, inhalt=inhalt_container, hoehe_nach_inhalt=True)
        self.verein.setFocus()

    def _speichern_klicken(self) -> None:
        """Wie der Mausklick: Erst nimmt der Knopf dem Feld den Fokus (es übernimmt dabei, was gerade getippt ist),
        dann löst er aus."""
        knopf = self.buttons.button(QDialogButtonBox.Ok)
        if knopf.isEnabled():
            knopf.setFocus()
            knopf.click()

    def bereiche_zeigen(self) -> None:
        """Rollt beim Öffnen zur Überschrift der Startnummern-Bereiche, der Fokus steht auf „Bereiche automatisch
        festlegen“ (UX-Test 25.12.2026: Bei „Sehr groß“ waren sonst nur leere Felder zu sehen)."""
        self._zuerst_bereiche = True

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._zuerst_bereiche:
            self._zuerst_bereiche = False
            fokus_ohne_rollen(self.automatisch_btn)
            # Wie weit sich rollen lässt, steht erst nach dem Anzeigen fest.
            QTimer.singleShot(0, self, self._zu_den_bereichen_rollen)

    def _zu_den_bereichen_rollen(self) -> None:
        self.layout().activate()
        oben = self.gruppe_bereiche.mapTo(self._inhalt_scroll.widget(), QPoint(0, 0)).y()
        self._inhalt_scroll.verticalScrollBar().setValue(oben)

    def veranstaltung_werte(self) -> dict:
        """Alle Eingaben als Argumente für db.set_veranstaltung bzw.
        _aktualisiere_veranstaltung_feld (nach _pruefen_und_akzeptieren aufrufen) - vorher
        wortgleich in StartDialog._neuer_termin und VerwaltungTab._veranstaltung_bearbeiten,
        jetzt auch von der Demoprüfung genutzt."""
        werte = dict(
            verein=self.verein.text().strip(),
            datum=self.datum_iso(),
            ort=self.ort.text().strip() or None,
            vereins_nr=self.vereins_nr.text().strip() or None,
            pruefungsnummer=self.pruefungsnummer.text().strip() or None,
            wertungsrichter_1=self.wertungsrichter_1.text().strip() or None,
            wertungsrichter_2=self.wertungsrichter_2.text().strip() or None,
            wertungsrichter_3=self.wertungsrichter_3.text().strip() or None,
            wertungsrichter_4=self.wertungsrichter_4.text().strip() or None,
            wertungsrichter_5=self.wertungsrichter_5.text().strip() or None,
            pruefungsleiter=self.pruefungsleiter.text().strip() or None,
            pruefungsgebuehr_ed=self.pruefungsgebuehr_ed.text().strip() or None,
            pruefungsgebuehr_dk=self.pruefungsgebuehr_dk.text().strip() or None,
            verband=self.verband.text().strip() or None,
            meldestelle=self.meldestelle_text(),
            angebotene_pruefungen=self.angebotene_pruefungen_text(),
            startnummer_bereiche=self.startnummer_bereiche_text(),
            startnummer_bereichsgroesse=str(self.standard_groesse.value()),
        )
        # Marco 09.11.2026: Sätze der Leistungsrichter-Abrechnung stehen nicht im Dialog; sie
        # werden nur durchgereicht (Vorschlag aus dem letzten Termin beim Anlegen).
        werte.update({name: wert for name, wert in self._lr_saetze.items() if wert})
        return werte

    def meldestelle_text(self) -> str | None:
        """Meldestelle (mehrzeilig) in Speicherform; None, wenn leer."""
        return self.meldestelle.toPlainText().strip() or None

    def angebotene_pruefungen_text(self) -> str | None:
        """Angehakte Prüfungen in Speicherform (siehe db.pruefungen_als_text)."""
        return pruefungen_als_text([k for k, cb in self.pruefung_checkboxen.items() if cb.isChecked()])

    def _sichtbare_bereich_kuerzel(self) -> list[str]:
        angehakt = [k for k, cb in self.pruefung_checkboxen.items() if cb.isChecked()]
        return angehakt or list(self.pruefung_checkboxen)

    def _bereichszeilen_anpassen(self, _checked: bool = False) -> None:
        sichtbar = set(self._sichtbare_bereich_kuerzel())
        for kuerzel, widgets in self.bereich_felder.items():
            for widget in (*widgets, self.anzahl_felder[kuerzel]):
                widget.setVisible(kuerzel in sichtbar)

    def _anzahl_aus_bereich(self, kuerzel: str) -> None:
        _beschriftung, von_feld, bis_feld = self.bereich_felder[kuerzel]
        if not von_feld.text().strip() and not bis_feld.text().strip():
            # Verifikation C: Bereich von Hand entfernt -> beim automatischen Festlegen
            # nicht wieder anlegen.
            self.anzahl_felder[kuerzel].setValue(0)
            return
        try:
            anzahl = int(bis_feld.text()) - int(von_feld.text()) + 1
        except ValueError:
            return
        if 1 <= anzahl <= 999:
            self.anzahl_felder[kuerzel].setValue(anzahl)

    def _standardgroesse_uebernehmen(self) -> None:
        for anzahl_feld in self.anzahl_felder.values():
            anzahl_feld.setValue(self.standard_groesse.value())

    def _bereiche_automatisch_festlegen(self) -> None:
        """Füllt die von/bis-Felder der sichtbaren Prüfungen lückenlos aus ihrer Anzahl
        (Marco 09.10.2026: überschreibt alle bisherigen Bereiche)."""
        sichtbar = self._sichtbare_bereich_kuerzel()
        try:
            bereiche = bereiche_automatisch_berechnen(
                {kuerzel: self.anzahl_felder[kuerzel].value() for kuerzel in sichtbar}
            )
        except ValueError as fehler:
            QMessageBox.warning(self, "Startnummern-Bereiche", str(fehler))
            return
        if bereiche:
            # UX-Test 25.12.2026: erst zeigen, was herauskommt und welche alten Nummern nicht dazu passen.
            vorschau = RollMeldung(self, "Bereiche automatisch festlegen", bereiche_vorschau(bereiche, self._nummern),
                                   [("abbrechen", "Abbrechen"), ("uebernehmen", "Übernehmen")], abbruch="abbrechen")
            _ausfuehren(vorschau)
            if vorschau.gewaehlt != "uebernehmen":
                return
            fokus_ohne_rollen(self.buttons.button(QDialogButtonBox.Ok))  # Enter speichert als Nächstes
        for kuerzel in sichtbar:
            _beschriftung, von_feld, bis_feld = self.bereich_felder[kuerzel]
            von, bis = bereiche.get(kuerzel, ("", ""))
            von_feld.setText(str(von))
            bis_feld.setText(str(bis))

    def _startnummer_bereiche_lesen(self) -> dict[str, tuple[int, int]]:
        """Eingetragene Bereiche der sichtbaren Prüfungen. Wirft ValueError mit einem
        Text für den Nutzer, wenn nur "von" oder nur "bis" ausgefüllt ist."""
        bereiche: dict[str, tuple[int, int]] = {}
        for kuerzel in self._sichtbare_bereich_kuerzel():
            beschriftung, von_feld, bis_feld = self.bereich_felder[kuerzel]
            von, bis = von_feld.text().strip(), bis_feld.text().strip()
            if not von and not bis:
                continue
            if not von or not bis:
                self._bereich_fehler_feld = bis_feld if von else von_feld
                raise ValueError(f"{beschriftung.text()}: bitte „von“ UND „bis“ eintragen oder beide leer lassen.")
            # Teil 2 Nr. 3: Zwischeneingaben wie „20.“ ergaben sonst eine englische Meldung.
            werte = []
            for text, nummer_feld in ((von, von_feld), (bis, bis_feld)):
                try:
                    werte.append(int(text))
                except ValueError:
                    self._bereich_fehler_feld = nummer_feld
                    raise ValueError(f"{beschriftung.text()}: „{text}“ ist keine Startnummer (1–999).") from None
            bereiche[kuerzel] = (werte[0], werte[1])
        return bereiche

    def startnummer_bereiche_text(self) -> str | None:
        """Bereiche in Speicherform (siehe db.startnummer_bereiche_als_text) - bereits in
        _pruefen_und_akzeptieren geprüft."""
        return startnummer_bereiche_als_text(self._startnummer_bereiche_lesen())

    def datum_iso(self) -> str:
        """Eingegebenes Datum in Speicherform JJJJ-MM-TT (bereits in
        _pruefen_und_akzeptieren geprüft, siehe db.normalisiere_datum)."""
        return normalisiere_datum(self.datum.text()) or ""

    def _po_hinweis_aktualisieren(self, *_args) -> None:
        """V4: Unter dem Datum steht, welche Prüfungsordnung dafür gilt. Leer, solange das Datum nicht so gespeichert
        würde (normalisiere_datum, wie beim Speichern; zweistellige Jahre ergänzt _jahr_ergaenzen erst beim
        Verlassen des Felds, deshalb gelten sie hier schon als 20xx)."""
        try:
            datum_iso = normalisiere_datum(_volles_jahr(self.datum.text()))
        except ValueError:
            datum_iso = None
        datum = datetime.date.fromisoformat(datum_iso) if datum_iso else None
        # UX-Test 12/2026 (B8, Marco 16.12.2026): ein vergangenes Datum schon in der PO-Zeile rot und benannt - die
        # Rückfrage beim Speichern (_vergangenes_datum_pruefen) bleibt. Wie dort nur bei einem neuen oder geänderten
        # Datum (Marco 16.12.2026) - ein vergangener Termin, der nachbearbeitet wird, bleibt ohne Markierung; das
        # bisherige Datum ist in ISO-Form gemerkt, auch wenn es in einer Altform gespeichert war.
        vergangen = datum is not None and datum < _heute() and datum.isoformat() != self._datum_vorher
        zusatz = " – das Datum liegt in der Vergangenheit" if vergangen else ""
        self.po_hinweis.setStyleSheet(f"color: {_farbe('fehler').name()};" if vergangen else "")
        if datum is None:
            self.po_hinweis.setText("")
        elif neue_po_gilt(datum):
            self.po_hinweis.setText(f"Es gilt die neue Prüfungsordnung (ab {_po_stichtag_text()}){zusatz}.")
        else:
            self.po_hinweis.setText(f"Es gilt die bisherige Prüfungsordnung (bis {_po_stichtag_text(-1)}){zusatz}.")

    def _gleicher_termin_geklaert(self) -> bool:
        """Frage 73 (24.12.2026): Gibt es schon einen Termin mit diesem Verein und Datum? Rückfrage, keine Sperre."""
        def schluessel(verein: str | None) -> str:
            return " ".join((verein or "").split()).casefold()

        def ist_gleich(termin) -> bool:
            tag = lies_pruefungsdatum(termin.datum)
            return (tag is not None and tag.isoformat() == self.datum_iso()
                    and schluessel(termin.verein) == schluessel(self.verein.text()))

        gleiche = [t for t in self._vorlagen if ist_gleich(t)]
        if not gleiche:
            return True
        einer = len(gleiche) == 1
        zeilen = [f"• {t.dateiname}, Teilnehmer: {t.teilnehmer_anzeige}" for t in gleiche[:5]]
        if len(gleiche) > 5:
            zeilen.append(f"• und {len(gleiche) - 5} weitere")
        box = QMessageBox(self)
        box.setTextFormat(Qt.PlainText)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Diesen Termin gibt es schon")
        box.setText(f"Für „{self.verein.text().strip()}“ gibt es am {datum_anzeige(self.datum_iso())} schon "
                    + ("einen Termin:\n" if einer else f"{len(gleiche)} Termine:\n") + "\n".join(zeilen)
                    + ("" if einer else "\n\n„Vorhandenen öffnen“ öffnet den ersten davon."))
        oeffnen_btn = box.addButton("Vorhandenen öffnen", QMessageBox.AcceptRole)
        anlegen_btn = box.addButton("Trotzdem anlegen", QMessageBox.ActionRole)
        box.setDefaultButton(box.addButton("Abbrechen", QMessageBox.RejectRole))
        _ausfuehren(box)
        if box.clickedButton() is anlegen_btn:
            return True
        if box.clickedButton() is oeffnen_btn:
            self.pfad_feld.setText(gleiche[0].pfad)
            self.bestehenden_oeffnen = True
            self.accept()
        else:
            self.datum.setFocus()
        return False

    def _vergangenes_datum_pruefen(self) -> bool:
        """V4 (Marco 16.12.2026): Ein Datum in der Vergangenheit nur nach Rückfrage (Vorgabe „Nein“), keine Sperre -
        Nachträge bleiben möglich. Nur wenn das Datum vom vorbelegten abweicht (beim Bearbeiten das gespeicherte,
        beim Anlegen meist keins) - sonst käme die Frage bei jeder Änderung eines vergangenen Termins."""
        datum_iso = normalisiere_datum(self.datum.text()) or ""
        if not datum_iso or datum_iso == self._datum_vorher or datum_iso >= _heute().isoformat():
            return True
        if _ja_nein(self, "Datum in der Vergangenheit",
                    f"Das Datum {datum_anzeige(datum_iso)} liegt in der Vergangenheit.\n\nTrotzdem speichern?"):
            return True
        self.datum.setFocus()
        return False

    def _abgewaehlte_pruefungen_klaeren(self) -> bool:
        """Frage 72 (24.12.2026): Prüfungen mit gemeldeten Starts nur nach Rückfrage abwählen (Vorgabe „Nein“).
        Gefragt wird auch, wenn vorher gar keine angehakt war (dann gelten die Bereiche aller) und durch die ersten
        Haken der Startnummern-Bereich einer Prüfung mit Starts wegfällt."""
        angehakt = {k for k, cb in self.pruefung_checkboxen.items() if cb.isChecked()}
        bereich_bleibt = set(self._sichtbare_bereich_kuerzel())
        zeilen, erste, ohne_bereich = [], None, False
        for pruefung in ALLE_PRUEFUNGEN:
            k = pruefung.kuerzel
            starts = self._starts.get(k, 0)
            bereich = self._vorher_bereiche.get(k) if k not in bereich_bleibt else None
            if not starts or k in angehakt or not (k in self._vorher_angeboten or bereich):
                continue
            zeile = f"{pruefung.bezeichnung}: {starts} {'Start' if starts == 1 else 'Starts'} gemeldet"
            if bereich:
                zeile += f", der Startnummern-Bereich {bereich[0]} bis {bereich[1]} wird entfernt"
                ohne_bereich = True
            zeilen.append(zeile)
            erste = erste or k
        if not zeilen:
            return True
        folgen = "Die Starts bleiben gemeldet und behalten ihre Startnummern. "
        if angehakt:
            folgen += "Im Anmeldeformular fehlt die Prüfung, neue Meldungen dafür werden beim Einlesen abgelehnt."
        else:
            folgen += "Ohne angehakte Prüfung lassen sich keine Anmeldeformulare einlesen."
        if ohne_bereich:
            folgen += " Ohne Bereich vergibt „Fehlende Startnummern vergeben…“ dort keine Nummern."
        if _ja_nein(self, "Prüfung mit gemeldeten Starts",
                    "Nicht angehakt, aber gemeldet:\n" + "\n".join(zeilen) + f"\n\n{folgen}\n\nTrotzdem speichern?"):
            return True
        self.pruefung_checkboxen[erste].setFocus()
        return False

    def _pfad_manuell_markieren(self, _text: str) -> None:
        self._pfad_manuell_geaendert = True

    def _jahr_ergaenzen(self) -> None:
        voll = _volles_jahr(self.datum.text())
        if voll != self.datum.text():
            self.datum.setText(voll)

    def _pfad_vorschlagen(self) -> None:
        if self._pfad_manuell_geaendert:
            return
        # Solange das Datum (noch) nicht lesbar ist, z. B. mitten in der Eingabe, den Text
        # unverändert verwenden - sobald es passt, landet JJJJ-MM-TT im Dateinamen.
        try:
            datum = normalisiere_datum(self.datum.text()) or ""
        except ValueError:
            datum = self.datum.text().strip()
        ordner = termine_ordner()
        # Teil 2 Nr. 2: bei gleichem Verein und Datum nicht die vorhandene Datei vorschlagen.
        name = eindeutigen_dateinamen_finden(ordner, dateiname_vorschlagen(self.verein.text().strip(), datum))
        self.pfad_feld.setText(str(ordner / name))

    def _durchsuchen(self) -> None:
        # Ob eine vorhandene Datei gemeint ist, fragt _pruefen_und_akzeptieren (eine Frage statt
        # zwei sich widersprechender).
        pfad, _ = QFileDialog.getSaveFileName(self, "Speicherort wählen", self.pfad_feld.text(),
                                              "SHS-Termin (*.sqlite)", options=QFileDialog.DontConfirmOverwrite)
        if pfad:
            self.pfad_feld.setText(_mit_sqlite_endung(pfad))
            self._pfad_manuell_geaendert = True

    def _speicherort_pruefen(self) -> bool:
        """Teil 2 Nr. 2: Pfad absolut, Ordner vorhanden, Endung .sqlite (sonst erscheint der
        Termin nie im Startdialog), Datei noch nicht vorhanden - gibt es sie schon, wird
        gefragt, ob stattdessen dieser Termin geöffnet werden soll."""
        eingabe = self.pfad_feld.text().strip()
        pfad = _mit_sqlite_endung(eingabe)
        ordner = eingabe.endswith(("/", "\\")) or os.path.isdir(eingabe) or os.path.isdir(pfad)
        self.pfad_feld.setText(eingabe if ordner else pfad)
        if ordner:
            QMessageBox.warning(self, "Speicherort", "Bitte zum Ordner auch einen Dateinamen angeben.")
        elif not os.path.isabs(pfad):
            QMessageBox.warning(self, "Speicherort", "Bitte einen vollständigen Speicherort angeben, "
                                "z. B. über „Durchsuchen…“.")
        elif not os.path.isdir(os.path.dirname(pfad)):
            QMessageBox.warning(self, "Speicherort", f"Den Ordner gibt es nicht:\n{os.path.dirname(pfad)}")
        elif os.path.exists(pfad):
            if _ja_nein(
                self, "Datei existiert bereits",
                f"Die Datei „{pfad}“ existiert bereits.\n\nStattdessen als bestehenden Termin öffnen? "
                "(„Nein“: zurück, um einen anderen Speicherort zu wählen.)",
            ):
                self.bestehenden_oeffnen = True
                self.accept()
                return False
        else:
            return True
        self.pfad_feld.setFocus()
        return False

    def _pruefen_und_akzeptieren(self) -> None:
        self._jahr_ergaenzen()  # auch bei Enter direkt im Datumsfeld
        ohne_verein, ohne_datum = not self.verein.text().strip(), not self.datum.text().strip()
        if ohne_verein or ohne_datum:
            fehlt = "Verein und Datum" if ohne_verein and ohne_datum else "den Verein" if ohne_verein else "das Datum"
            QMessageBox.warning(self, "Angaben unvollständig", f"Bitte {fehlt} angeben.")
            (self.verein if ohne_verein else self.datum).setFocus()
            return
        try:
            normalisiere_datum(self.datum.text())
        except ValueError as fehler:
            QMessageBox.warning(self, "Ungültiges Datum", f"Datum: {fehler}")
            self.datum.setFocus()
            return
        if not self._bearbeiten and not self.pfad_feld.text().strip():
            QMessageBox.warning(self, "Angaben unvollständig", "Bitte einen Speicherort angeben.")
            self.pfad_feld.setFocus()
            return
        if not self._bearbeiten and self.pfad_pruefen and not self._speicherort_pruefen():
            return
        self._bereich_fehler_feld = None
        try:
            bereich_fehler = pruefe_startnummer_bereiche(self._startnummer_bereiche_lesen())
        except ValueError as fehler:
            bereich_fehler = str(fehler)
        if bereich_fehler:
            QMessageBox.warning(self, "Startnummern-Bereiche", bereich_fehler)
            if self._bereich_fehler_feld is not None:
                self._bereich_fehler_feld.setFocus()
            return
        # Rückfragen ohne Eingabefehler erst nach den harten Prüfungen: ein „Ja“ gefolgt von einer Warnung
        # fragte sonst beim nächsten OK noch einmal (Verifikation 16.12.2026).
        if not self._gleicher_termin_geklaert():  # beim Bearbeiten nie: dann gibt es keine Vorlagen
            return
        if self.vergangenheit_pruefen and not self._vergangenes_datum_pruefen():
            return
        if not self._abgewaehlte_pruefungen_klaeren():
            return
        # UX-Test 02.10.2026, K6: Beim Anlegen darauf hinweisen, dass leere Angaben auf dem
        # Anmeldeformular fehlen - Speichern bleibt trotzdem möglich. UX-Test 2026-11, T7 (Marco
        # 04.11.2026): Vorgabe „Nein“ - wer Enter drückt, trägt die Angaben nach, statt ein
        # Formular ohne Meldestelle zu bekommen.
        fehlend = fehlende_formularangaben(self.verband.text(), self.meldestelle_text())
        if not self._bearbeiten and fehlend:
            if not _ja_nein(
                self, "Angaben für das Anmeldeformular",
                fehlende_formularangaben_satz(fehlend) + " für die Teilnehmer.\n\n"
                "Du kannst das auch später in den „Termindaten“ über „Veranstaltungsdaten "
                "bearbeiten…“ nachtragen.\n\n"
                "Trotzdem jetzt speichern?",
            ):
                (self.verband if "Verband" in fehlend else self.meldestelle).setFocus()
                return
        if not _speichern_vor_dem_schliessen(self, self._speichern):
            return
        self.accept()
