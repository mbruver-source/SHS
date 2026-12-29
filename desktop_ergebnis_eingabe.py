"""
Eingabefluss der Ansicht „Ergebnisse eintragen“ (seit 23.12.2026, neue Oberfläche): Startnummer suchen,
Enter, Punkte, nach dem letzten Feld zurück in die Suche; dazu eine Ebene Rückgängig für noch nicht
gespeicherte Eingaben. Als Mixin von ErgebnisTab (desktop_ergebnis.py); arbeitet auf dessen Zeilenlisten.
Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

import sqlite3

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QScrollBar, QWidget

from db import gleicher_hund, leistungsklasse_label
from desktop_ergebnis_zellen import _PUNKTESPALTEN, _ZU_HOCH_ROLLE, _PunkteItem, _dq_bezeichnung, unlesbar
from desktop_gemeinsam import _ABBRUCH_SPALTE, _ERGEBNIS_SPALTEN_JE_DISZIPLIN, fehler_protokollieren
from desktop_rueckgaengig import Suchfeld

_NICHTS_MEHR = "Es gibt nichts mehr zurückzunehmen."


class ErgebnisSuche(Suchfeld):
    """Suchfeld der Ansicht: Wer hierher zurückkommt, ersetzt beim Tippen den alten Text (aus „9“ wurde sonst „99“).
    Strg+Z nimmt nur zurück, was seit der letzten Änderung an der Tabelle hier getippt wurde."""

    def focusInEvent(self, ereignis) -> None:  # noqa: N802
        super().focusInEvent(ereignis)
        # Nicht bei Mausklick (setzt den Cursor), Rückkehr aus einem anderen Programm oder Menü: mitten im Tippen.
        if ereignis.reason() not in (Qt.MouseFocusReason, Qt.ActiveWindowFocusReason, Qt.PopupFocusReason,
                                     Qt.MenuBarFocusReason):
            self.selectAll()

    def keyPressEvent(self, ereignis) -> None:  # noqa: N802
        if ereignis.key() == Qt.Key_Escape and not ereignis.modifiers() and self.text():
            self.clear()  # wie unter „Teilnehmer“
            ereignis.accept()
            return
        super().keyPressEvent(ereignis)

    def event(self, ereignis) -> bool:
        if (ereignis.type() == QEvent.ShortcutOverride and ereignis.matches(QKeySequence.Undo)
                and not self.isUndoAvailable()):
            ereignis.ignore()  # das Kürzel der Ansicht sagt, dass es nichts mehr gibt
            return False
        return super().event(ereignis)

    def verlauf_vergessen(self) -> None:
        """Strg+Z ändert den jetzigen Suchtext nicht mehr; sonst stünde unbemerkt ein anderer Start da."""
        if not self.isUndoAvailable():
            return
        anfang, laenge, stelle = self.selectionStart(), len(self.selectedText()), self.cursorPosition()
        self.blockSignals(True)
        self.setText(self.text())  # setText leert den Verlauf
        self.blockSignals(False)
        if anfang >= 0:
            self.setSelection(anfang, laenge)
        else:
            self.setCursorPosition(stelle)


class _KlickWaechter(QObject):
    """Hält einen unzulässigen Wert im offenen Punktefeld fest, wenn jemand in der Ansicht woandershin klickt, wie
    Enter und Tab. Filtert nur, solange so ein Wert dasteht, dafür alle Ereignisse des Programms: Qt gibt dem
    angeklickten Element den Fokus, bevor es den Klick bekommt."""

    def __init__(self, tab):
        super().__init__(tab)
        self._tab = tab
        self._wacht = False

    def wachen(self, an: bool) -> None:
        if an != self._wacht:
            self._wacht = an
            app = QApplication.instance()
            app.installEventFilter(self) if an else app.removeEventFilter(self)

    def gilt_fuer(self, ziel) -> bool:
        """Klicks auf `ziel` hält ein unzulässiger Wert auf. Speichern und Rückgängig sagen selbst, was aus ihm wird;
        Rollen schließt das Feld nicht."""
        tab = self._tab
        return (isinstance(ziel, QWidget) and tab.isAncestorOf(ziel) and not isinstance(ziel, QScrollBar)
                and ziel not in (tab.speichern_btn, tab.rueck_btn, tab.melde_rueck_btn))

    def eventFilter(self, ziel, ereignis) -> bool:  # noqa: N802
        if ereignis.type() not in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            return False
        feld = self._tab.tabelle.festzuhaltendes_feld()
        if feld is None or ziel is feld or not self.gilt_fuer(ziel):
            return False
        self._tab.wert_festhalten(feld)
        return True


class _ErgebnisEingabeMixin:
    """Suche, Sprung von Feld zu Feld und Rückgängig; wird von ErgebnisTab geerbt (siehe Moduldocstring)."""

    #: (Teilnehmer-ID, Spalte) der Eingabe, die Rückgängig zurücknimmt.
    _letztes_feld: tuple[int, int] | None = None

    # --- Von der Suche in die Felder und zurück --------------------------------------------------

    def _zur_suche(self) -> None:
        self.filter_name.setFocus()
        self.filter_name.selectAll()

    def _zum_treffer(self) -> None:
        """Enter in der Suche: genau ein Treffer öffnet das erste ungültig ausgefüllte Punktefeld, sonst das erste
        leere (sind alle voll, das erste). Ohne Suchtext geht es zum ersten offenen Feld der gezeigten Liste: Blieb
        der Cursor hier, landeten die Punkte in der Suche (UX-Test 12/2026)."""
        zeilen = [row for row in range(len(self._teilnehmer_je_zeile)) if not self.tabelle.isRowHidden(row)]
        if not self.filter_name.text().strip():
            # Ein abgebrochener Start ist mit leeren Feldern fertig; Punkte dort gibt es nur über seine Startnummer.
            ziel = next((feld for zeile in zeilen for feld in self._auszufuellende_felder(zeile)
                         if feld.data(_ZU_HOCH_ROLLE) or not any(self.status(zeile))), None)
            if ziel is not None:
                self.status_label.setText("")
                self._feld_oeffnen(ziel)
            elif not self._teilnehmer_je_zeile:
                self.status_label.setText("Noch keine Starts gemeldet.")
            elif not zeilen and not self.chip_offen.isChecked():
                self.status_label.setText("Kein Treffer. Bitte Suche und Filter prüfen.")
            else:
                self.status_label.setText("Hier fehlen keine Punkte mehr. " + (
                    "Bitte noch speichern (Strg+S)." if self.hat_ungespeicherte_aenderungen()
                    else "„Alle“ zeigt wieder alle Starts." if self.chip_offen.isChecked()
                    else "Zum Ändern die Startnummer eingeben."))
            return
        if len(zeilen) != 1:
            self.status_label.setText(f"{len(zeilen)} Treffer. Bitte die Startnummer eingeben." if zeilen else
                                      "Kein Treffer. Bitte Suche und Filter prüfen.")
            return
        felder = self._offene_felder(zeilen[0])
        if not felder:
            self.status_label.setText("Punkte gesperrt: Für diesen Start ist Disqualifiziert oder Abbruch eingetragen.")
            return
        self.status_label.setText("")
        self._feld_oeffnen((self._auszufuellende_felder(zeilen[0]) or felder)[0])

    def _auszufuellende_felder(self, zeile: int) -> list[_PunkteItem]:
        """Punktezellen der Zeile, in denen noch etwas zu tun ist: erst die ungültig ausgefüllten, dann die leeren."""
        felder = self._offene_felder(zeile)
        return [f for f in felder if f.data(_ZU_HOCH_ROLLE)] + [f for f in felder if not f.text()]

    def _offene_felder(self, zeile: int) -> list[_PunkteItem]:
        """Punktezellen der Zeile, in die sich etwas eintragen lässt, von links nach rechts."""
        return sorted((feld for paar in self._boxen_je_zeile[zeile].values() for feld in paar if feld.isEnabled()),
                      key=lambda feld: feld.column())

    def _feld_oeffnen(self, feld: _PunkteItem) -> None:
        self.tabelle.setCurrentItem(feld)
        self.tabelle.scrollToItem(feld)
        self.tabelle.editItem(feld)

    def _weiter_nach(self, zeile: int, spalte: int) -> None:
        """Enter in einem Punktefeld: nächstes Feld derselben Zeile, sonst zurück in die Suche."""
        naechstes = next((feld for feld in self._offene_felder(zeile) if feld.column() > spalte), None)
        if naechstes is not None:
            self._feld_oeffnen(naechstes)
        else:
            self._zur_suche()

    def wert_festhalten(self, feld) -> None:
        """Ein unzulässiger Wert bleibt stehen, bis er gelöscht ist; so gehen Enter, Tab, Strg+F und Klicks gleich
        aus."""
        feld.fest = True
        feld.setFocus()
        feld.deselect()
        feld.setCursorPosition(len(feld.text()))
        self._feldhinweis_zusatz("Rücktaste löscht, Esc verwirft.")

    def suche_ansteuern(self) -> None:
        """Strg+F: ins Suchfeld, außer ein getippter unzulässiger Wert steht noch im offenen Feld."""
        feld = self.tabelle.festzuhaltendes_feld()
        if feld is not None:
            self.wert_festhalten(feld)
        else:
            self._zur_suche()

    def _wer(self, zeile: int) -> str:
        t = self._teilnehmer_je_zeile[zeile]
        return f"Nr. {t['startnummer']}" if t["startnummer"] is not None else t["nachname"]

    @staticmethod
    def _spaltenname(spalte: int) -> str:
        """„Flächensuche Anzeige“ für eine Punktespalte."""
        return next(f"{disziplin} {teil}" for disziplin, paar in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.items()
                    for s, teil in zip(paar, ("Suche", "Anzeige")) if s == spalte)

    def feldname(self, zeile: int, spalte: int) -> str:
        """Name eines Punktefelds zum Vorlesen."""
        return (f"{self._wer(zeile)} {self._teilnehmer_je_zeile[zeile]['nachname']}, {self._spaltenname(spalte)}, "
                f"höchstens {self._maximum_der_spalte(spalte)}")

    # --- Punkte eintragen, auch was keine ganze Zahl ist ----------------------------------------------
    # „45,“ steht rot in der Zelle, bis es berichtigt oder gelöscht ist (Marco 24.12.2026), wird aber nie zum Wert
    # der Zelle: Darunter bleibt, was vorher eingetragen war. Speichern, Vergleichen und Sortieren sehen nur das.

    def punkte_setzen(self, zeile: int, spalte: int, text: str) -> None:
        """Trägt `text` in eine Punktezelle ein wie eine Eingabe des Anwenders."""
        if unlesbar(text):
            self.unlesbares_eintragen(zeile, spalte, text)
            return
        text = text.strip()
        if len(text) > 2:
            text = str(int(text))  # „045“
        vorher = self._stand_je_zeile[zeile]
        ersetzt = self._unlesbar.pop((self._teilnehmer_je_zeile[zeile]["id"], spalte), None)
        zelle = self.tabelle.item(zeile, spalte)
        if zelle.text() != text:
            zelle.setText(text)  # weiter in _zelle_geaendert
        elif ersetzt is not None:
            self._aktualisiere_zeilenstatus(zeile)
            self._eingabe_merken(zeile, spalte, vorher)

    def unlesbares_eintragen(self, zeile: int, spalte: int, text: str) -> None:
        """Merkt eine Eingabe, die keine ganze Zahl ist, und zeigt sie statt des Werts."""
        vorher = self._stand_je_zeile[zeile]
        self._unlesbar[self._teilnehmer_je_zeile[zeile]["id"], spalte] = text
        self._aktualisiere_zeilenstatus(zeile)
        self._eingabe_merken(zeile, spalte, vorher)

    def unlesbares_verwerfen(self, zeile: int, spalte: int) -> None:
        """Esc im Feld: Es gilt wieder der Wert, der vorher eingetragen war."""
        tid = self._teilnehmer_je_zeile[zeile]["id"]
        if self._unlesbar.pop((tid, spalte), None) is None:
            return
        self._aktualisiere_zeilenstatus(zeile)
        if self._letztes_feld is not None and self._letztes_feld[0] == tid:
            self._rueckgaengig_leeren()  # Zurücknehmen brächte sie wieder

    def _unlesbare_der_zeile(self, zeile: int) -> dict[int, str]:
        """Gezeigte Eingaben der Zeile, die keine ganze Zahl sind, je Spalte; in gesperrten Feldern stehen keine."""
        if not self._unlesbar:
            return {}
        tid = self._teilnehmer_je_zeile[zeile]["id"]
        return {feld.column(): self._unlesbar[tid, feld.column()] for feld in self._offene_felder(zeile)
                if (tid, feld.column()) in self._unlesbar}

    def _unlesbare_texte(self) -> dict[tuple[int, int], str]:
        """„Nr. 12 Esch, Trümmerfeld Suche „45,““ je gezeigter Eingabe (Teilnehmer-ID, Spalte), von oben nach unten."""
        texte = {}
        for zeile, t in enumerate(self._teilnehmer_je_zeile if self._unlesbar else []):
            wer = t["nachname"] if t["startnummer"] is None else f"{self._wer(zeile)} {t['nachname']}"
            for spalte, text in self._unlesbare_der_zeile(zeile).items():
                texte[t["id"], spalte] = f"{wer}, {self._spaltenname(spalte)} „{text}“"
        return texte

    def _unlesbare_ohne_feld_entfernen(self, texte: dict[tuple[int, int], str]) -> None:
        """Nach dem Neuladen: Eingaben, deren Feld es nicht mehr gibt (Start zurückgezogen, gelöscht oder anderswo
        disqualifiziert, andere Disziplin), nennt nur noch die nächste Meldung. `texte`: _unlesbare_texte vorher."""
        for schluessel in list(self._unlesbar):
            zeile = self.zeile_von(schluessel[0])
            if zeile is not None and self.spalte_bearbeitbar(zeile, schluessel[1]) and not (
                    self._punkte_gesperrt(self._status_der_zeile(zeile))
                    and self._punkte_gesperrt(self._status_geladen_je_zeile[zeile])):
                continue
            del self._unlesbar[schluessel]
            if zeile is not None:
                self._stand_je_zeile[zeile] = self._zeilenstand(zeile)
            if schluessel in texte:
                self._unlesbar_entfallen[schluessel] = texte[schluessel]

    def abgelehnte_eingabe(self) -> str | None:
        """Meldung zu allen Eingaben, die keine ganze Zahl sind („45,“), sonst None. Ein offenes Feld wird vorher
        übernommen."""
        self.tabelle.offenen_editor_beenden()
        return self._unlesbar_meldung({**self._unlesbar_entfallen, **self._unlesbare_texte()})

    @staticmethod
    def _unlesbar_meldung(texte: dict[tuple[int, int], str]) -> str | None:
        return f"Keine ganze Zahl, nicht gespeichert: {'; '.join(texte.values())}." if texte else None

    def abgelehntes_feld_da(self) -> bool:
        """Gibt es noch ein Feld mit so einer Eingabe? Gleicht vorher mit der Datei ab, denn in einer anderen
        Ansicht kann der Start inzwischen entfallen oder disqualifiziert sein. Ist die Datei gerade nicht lesbar,
        gilt die Tabelle, wie sie dasteht."""
        stand = self._datenstand()
        if stand is not None and stand != self._geladener_datenstand:
            try:
                self.aktualisieren_eingaben_erhalten()
            except sqlite3.Error as fehler:
                fehler_protokollieren(fehler)
        return bool(self._unlesbare_texte())

    def zurueck_zur_abgelehnten_eingabe(self, meldung: str) -> None:
        """Öffnet das erste Feld mit einer solchen Eingabe, wenn es noch eins gibt; blendet ein Filter die Zeile aus,
        werden vorher alle gezeigt. `meldung` steht darunter."""
        erstes = next(iter(self._unlesbare_texte()), None)
        if erstes is not None:
            zeile = self.zeile_von(erstes[0])
            if self.tabelle.isRowHidden(zeile):
                self._alle_zeigen()
            self._feld_oeffnen(self.tabelle.item(zeile, erstes[1]))
        if meldung not in self.status_label.text():
            self.status_label.setText(meldung)

    # --- Rückgängig --------------------------------------------------------------------------------

    def _zeilenstand(self, zeile: int) -> tuple:
        """Alles, was der Anwender an einer Zeile ändern kann: Status, Punkte, beim Sperren gemerkte Punkte und
        Eingaben, die keine ganze Zahl sind."""
        gemerkt = self._gesperrte_punkte.get(zeile)
        tid = self._teilnehmer_je_zeile[zeile]["id"]
        return (self._status_der_zeile(zeile),
                {d: (suche.text(), anzeige.text()) for d, (suche, anzeige) in self._boxen_je_zeile[zeile].items()},
                dict(gemerkt) if gemerkt is not None else None,
                {spalte: text for (wer, spalte), text in self._unlesbar.items() if wer == tid})

    def _gespeicherter_stand(self) -> tuple[dict, bool]:
        """Was laut Tabelle in der Datenbank steht (Status und Punkte je Teilnehmer-ID), und ob noch eine
        Disqualifikation für zurückgezogene Starts aussteht. Vergleich zeigt, ob gespeichert wurde."""
        return ({t["id"]: (status, dict(punkte)) for t, status, punkte in
                 zip(self._teilnehmer_je_zeile, self._status_geladen_je_zeile, self._geladen_je_zeile)},
                bool(self._dq_ohne_zeile))

    def _schritt_merken(self, vorher: dict[int, tuple], ohne_zeile: dict, text: str, zeigen: bool = True) -> None:
        """Merkt für Rückgängig den Stand vor einer Änderung: `vorher` je Teilnehmer-ID (_zeilenstand),
        `ohne_zeile` wie _dq_ohne_zeile. Mit `zeigen` erscheint `text` in der Fußzeile."""
        def zurueck() -> str:
            for tid, stand in vorher.items():
                zeile = self.zeile_von(tid)
                if zeile is not None:
                    self._zeilenstand_setzen(zeile, stand)
            self._dq_ohne_zeile = ohne_zeile
            return f"Rückgängig gemacht: {text}"

        self._unlesbar_entfallen.clear()  # stand bis jetzt in der Statuszeile
        self._rueckgaengig.merken(text.rstrip("."), zurueck)
        self._letztes_feld = None  # setzt _eingabe_merken; eine Disqualifikation kann mehrere Zeilen treffen
        self._rueckgaengig_zeigen = zeigen
        self.filter_name.verlauf_vergessen()
        self.status_label.setText(text if zeigen else "")

    def _zeilenstand_setzen(self, zeile: int, stand: tuple) -> None:
        (dq, abbruch), punkte, gemerkt, unlesbare = stand
        tid = self._teilnehmer_je_zeile[zeile]["id"]
        self._unlesbar = {k: text for k, text in self._unlesbar.items() if k[0] != tid}
        self._unlesbar.update({(tid, spalte): text for spalte, text in unlesbare.items()})
        with self._intern():
            dq_box, abbruch_box = self._status_boxen_je_zeile[zeile]
            dq_box.setGrund(dq)
            abbruch_box.setGrund(abbruch)
            if gemerkt is None:
                self._gesperrte_punkte.pop(zeile, None)
            else:
                self._gesperrte_punkte[zeile] = dict(gemerkt)
            for disziplin, felder in self._boxen_je_zeile[zeile].items():
                for feld, text in zip(felder, punkte[disziplin]):
                    feld.setText(text)
            self._punkteeingabe_sperren(zeile, self._punkte_gesperrt((dq, abbruch)))
        self._aktualisiere_zeilenstatus(zeile)

    def rueckgaengig(self) -> None:
        """Nimmt die letzte noch nicht gespeicherte Eingabe zurück (Knopf und Strg+Z)."""
        if not self.rueck_btn.isEnabled() and not self.tabelle.hat_eingabe_im_feld():
            self._eingabe_hinweis_ausblenden()  # sonst verdeckt er die Meldung
            self.status_label.setText(_NICHTS_MEHR)
            return
        in_tabelle = self.tabelle.hat_fokus()
        self.tabelle.offenen_editor_beenden()
        eintrag = self._rueckgaengig.entnehmen()
        if eintrag is None:
            return
        text = eintrag[1]()
        if in_tabelle and self._letztes_feld is not None:
            # Zurück in das geleerte Feld, sonst landete die Berichtigung im nächsten.
            tid, spalte = self._letztes_feld
            zeile = self.zeile_von(tid)
            if zeile is not None and not self.tabelle.isRowHidden(zeile):
                self.tabelle.setCurrentCell(zeile, spalte)
        self._spaltenbreiten_anpassen()
        self._leiste_auffrischen()
        self._rueckgaengig_zeigen = False
        self.filter_name.verlauf_vergessen()
        self.status_label.setText(text)

    def _rueckgaengig_leeren(self) -> None:
        """Nach Speichern und Neuladen gibt es nichts mehr zurückzunehmen."""
        if self._rueckgaengig.entnehmen() is not None:
            self.filter_name.verlauf_vergessen()
        self._rueckgaengig_zeigen = False
        self._fuss_auffrischen()

    def _eingabe_merken(self, zeile: int, spalte: int, vorher: tuple) -> None:
        """Merkt eine Änderung an Punkten oder Abbruch (von _zelle_geaendert)."""
        nachher = self._zeilenstand(zeile)
        if nachher == vorher:
            return
        zeigen = True
        if spalte in _PUNKTESPALTEN:
            feld = self.tabelle.item(zeile, spalte)
            disziplin, i = next((d, paar.index(spalte)) for d, paar in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.items()
                                if spalte in paar)
            alt = vorher[3].get(spalte) or vorher[1][disziplin][i]
            neu = nachher[3].get(spalte) or feld.text()
            text = f"{self._wer(zeile)}: {self._spaltenname(spalte)} {alt or 'leer'} → {neu or 'leer'}."
            zeigen = bool(alt)  # neue Punkte stehen sichtbar im Feld, eine Meldung je Zahl wäre nur Unruhe
        elif spalte == _ABBRUCH_SPALTE:
            # item.text() ist hier noch der alte: _GrundItem setzt erst den Code, dann den Text.
            box = self._status_boxen_je_zeile[zeile][1]
            grund = nachher[0][1]
            text = f"{self._wer(zeile)}: Abbruch zurückgenommen."
            if grund:
                bezeichnung = box.bezeichnung(grund)
                text = f"{self._wer(zeile)}: Abbruch{'' if bezeichnung == 'Abbruch' else ', ' + bezeichnung}."
            if grund == "verletzung_hund":
                text += self._weitere_starts_des_hundes(zeile)
        else:
            return
        tid = self._teilnehmer_je_zeile[zeile]["id"]
        self._schritt_merken({tid: vorher}, dict(self._dq_ohne_zeile), text, zeigen)
        self._letztes_feld = (tid, spalte)

    def _weitere_starts_des_hundes(self, zeile: int) -> str:
        """Marco 23.12.2026: Bei „Verletzung Hund“ nur ein Hinweis auf weitere Starts, keine Automatik."""
        t = self._teilnehmer_je_zeile[zeile]
        andere = [f"{self._wer(row)}, {leistungsklasse_label(x)}" for row, x in enumerate(self._teilnehmer_je_zeile)
                  if x["id"] != t["id"] and gleicher_hund(x, t)]
        if not andere:
            return ""
        return f" {t['rufname_hund']} ist noch einmal gemeldet: {'; '.join(andere)}. Bitte dort selbst entscheiden."

    def _dq_anwenden(self, plan) -> None:
        """Wie in desktop_ergebnis_dq, merkt aber vorher den Stand aller betroffenen Starts für Rückgängig."""
        zeilen = {tid: self.zeile_von(tid) for tid in plan.nachher}
        vorher = {tid: self._zeilenstand(zeile) for tid, zeile in zeilen.items() if zeile is not None}
        ohne_zeile = dict(self._dq_ohne_zeile)
        super()._dq_anwenden(plan)
        self._spaltenbreiten_anpassen()
        self._leiste_auffrischen()  # auch bei einer Änderung nur an zurückgezogenen Starts
        geaendert = [zeile for tid, zeile in zeilen.items() if zeile is not None and self._zeilenstand(zeile) != vorher[tid]]
        if not geaendert:
            return
        wer = ", ".join(self._wer(zeile) for zeile in geaendert)
        werte = {self._status_der_zeile(zeile)[0] for zeile in geaendert}
        if werte == {None}:
            text = f"{wer}: Disqualifikation zurückgenommen."
        elif len(werte) == 1:
            bezeichnung = _dq_bezeichnung(next(iter(werte)))
            text = f"{wer}: Disqualifiziert{'' if bezeichnung == 'ja' else ', ' + bezeichnung}."
        else:
            text = f"{wer}: Disqualifikation geändert."
        self._schritt_merken(vorher, ohne_zeile, text)

    def alle_speichern(self, meldungen: bool = True) -> None:
        """Speichert (desktop_ergebnis_speichern) und bringt danach Filter und Rückgängig auf den neuen Stand."""
        vorher = self._gespeicherter_stand()
        self._baut_auf = True  # Zähler und Knopf erst am Ende auffrischen, nicht je gespeicherter Zeile
        try:
            super().alle_speichern(meldungen)
        finally:
            self._baut_auf = False
            # Schon ein teilweises Speichern beendet Rückgängig: Der gemerkte Schritt kann in der Datenbank stehen,
            # auch bei Starts ohne Zeile. Wurde nichts gespeichert, lässt er sich weiter zurücknehmen.
            if self._gespeicherter_stand() != vorher or not self._anzahl_offen():
                self._rueckgaengig_leeren()
            # Beim Speichern entfallen gemerkte Punkte gesperrter Starts.
            self._stand_je_zeile = [self._zeilenstand(zeile) for zeile in range(len(self._teilnehmer_je_zeile))]
            if self.chip_offen.isChecked():
                self._filter_anwenden()
            else:
                self._leiste_auffrischen()
