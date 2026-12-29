"""
Disqualifikation in der Ergebniserfassung: Rückfrage bei der Auswahl und Übertrag auf weitere
Starts (Marco 23.12.2026; die Regel steht in db_disqualifikation). Als Mixin von ErgebnisTab, weil
die Methoden auf die Tabellenzustände der Ansicht zugreifen. Bewusst KEIN `import app`.

Gerechnet wird auf dem ANGEZEIGTEN Stand, nicht auf dem gespeicherten: Nach der Auswahl stehen alle
betroffenen Zeilen sofort als ungespeichert da, das Speichern schreibt genau diesen Stand. Starts mit
„keine Teilnahme“ haben keine Zeile; ihre Änderung merkt sich `_dq_ohne_zeile` bis zum Speichern.
"""

from __future__ import annotations

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from db import (
    DISZIPLIN_SPALTEN,
    DqVorschau,
    dq_vorschau,
    dq_wert_text,
    ergebnisse_je_teilnehmer,
    list_teilnehmer,
    start_bezeichnung,
)
from shs_core import (
    DQ_GRUND_HUNDEFUEHRER,
    DQ_OHNE_GRUND,
    dq_wert,
)
from desktop_gemeinsam import (
    fehler_protokollieren,
    meldung_protokollieren,
    _db_fehler_anzeigen,
)

#: Platzhalter in den erhaltenen Status-Eingaben: hier nicht geändert, es gilt der gespeicherte Stand.
UNVERAENDERT = object()


def start_kurz(t: dict) -> str:
    """„Nr. 1 – Aal, Max“ für Meldungen."""
    nummer = f"Nr. {t['startnummer']} – " if t["startnummer"] is not None else ""
    return f"{nummer}{t['nachname']}, {t['vorname']}"


class _ErgebnisDqMixin:
    """Auswahl und Übertrag einer Disqualifikation; wird von ErgebnisTab geerbt (siehe Moduldocstring)."""

    def _dq_stand(self) -> dict[int, str | None]:
        """DQ-Werte aller Starts, wie sie gerade angezeigt bzw. gemerkt sind."""
        stand = {tid: dq_wert(ergebnis) for tid, ergebnis in ergebnisse_je_teilnehmer(self.conn).items()}
        stand.update(self._dq_ohne_zeile)
        for t, (dq_box, _abbruch_box) in zip(self._teilnehmer_je_zeile, self._status_boxen_je_zeile):
            stand[t["id"]] = dq_box.grund()
        return stand

    def _dq_auswaehlen(self, zeile: int, neu: str | None) -> None:
        """Auswahl von Hand (Auswahlliste, Entf/Rücktaste): fragt, wenn weitere Starts betroffen sind oder
        eingetragene Punkte aus der Wertung fallen, und trägt die Disqualifikation samt Folgen ein. Übernimmt
        das Programm selbst ein offenes Feld (Speichern, Ansichtswechsel, Beenden), fragt es nicht und zeigt auch
        bei einem Lesefehler kein Fenster: Die Auswahl bleibt dann als ungespeichert gemerkt (_dq_offen)."""
        if not 0 <= zeile < len(self._teilnehmer_je_zeile):
            return
        tid = self._teilnehmer_je_zeile[zeile]["id"]
        if tid in self._dq_offen:
            self._dq_offen.pop(tid)
            self._leiste_auffrischen()
        try:
            stand = self._dq_stand()
            if neu == stand[tid]:
                return
            plan = dq_vorschau(self.conn, {tid: neu}, stand=stand)
            if not self.tabelle.uebernimmt_offenes_feld:
                if plan.weitere:
                    wahl = self._dq_umfang_fragen(zeile, neu, plan)
                    if wahl is None:
                        return
                    if wahl == "hund":
                        plan = dq_vorschau(self.conn, {tid: neu}, stand=stand, nur_hund={tid})
                elif neu is not None and stand[tid] is None and not self._dq_rueckfrage(zeile):
                    return
        except sqlite3.Error as fehler:
            if self.tabelle.uebernimmt_offenes_feld:
                self._dq_offen[tid] = neu
                self._leiste_auffrischen()  # Knopf „n Änderungen speichern“
                fehler_protokollieren(fehler)
                meldung_protokollieren("Disqualifikation nicht eingetragen",
                                       "Lesefehler beim Übernehmen der Auswahl; sie gilt weiter als ungespeichert.")
                return
            _db_fehler_anzeigen(self, fehler, "Die Disqualifikation konnte nicht eingetragen werden.")
            return
        self._dq_anwenden(plan)

    def _dq_offen_nachholen(self, fragen: bool = False) -> list[str]:
        """Versucht noch nicht eingetragene Auswahlen (_dq_offen) erneut, mit `fragen` wie bei der Auswahl von
        Hand. Liefert je weiterhin offener Auswahl einen Text für die Meldung."""
        texte = []
        for tid, neu in list(self._dq_offen.items()):
            if tid in self._nicht_speichern[2]:
                continue
            zeile = self.zeile_von(tid)
            if fragen and zeile is not None:
                self._dq_auswaehlen(zeile, neu)
                continue
            try:
                self._dq_setzen(tid, neu)
                self._dq_offen.pop(tid)
            except sqlite3.Error as fehler:
                fehler_protokollieren(fehler)
                wer = "Zurückgezogener Start"
                if zeile is not None:
                    t = self._teilnehmer_je_zeile[zeile]
                    wer = f"{t['nachname']}, {t['vorname']}"
                texte.append(f"{wer}: Die gewählte Disqualifikation konnte nicht "
                             "eingetragen werden (Lesefehler). Bitte noch einmal speichern.")
        return texte

    def _dq_offen_ohne_zeile(self, ergebnisse: dict[int, dict]) -> dict[int, str | None]:
        """Nach dem Neuaufbau: noch nicht eingetragene Auswahlen (_dq_offen) zu Starts, die keine Zeile mehr haben.
        Ab der neuen PO gilt eine Disqualifikation auch für zurückgezogene Starts, sie wird jetzt eingetragen (ohne
        Rückfrage, wie bei jeder Übernahme durch das Programm). Sonst entfällt sie; liefert diese Auswahlen."""
        entfallen = {}
        for tid, neu in list(self._dq_offen.items()):
            if self.zeile_von(tid) is not None:
                continue
            if tid in ergebnisse and self._neue_po:
                try:
                    self._dq_setzen(tid, neu)
                except sqlite3.Error as fehler:
                    fehler_protokollieren(fehler)
                    continue  # bleibt offen und zählt weiter als ungespeichert
            else:
                entfallen[tid] = neu
            self._dq_offen.pop(tid)
        return entfallen

    def _dq_setzen(self, tid: int, neu: str | None) -> None:
        """Wie _dq_auswaehlen, aber ohne Rückfrage für alle betroffenen Starts (status_setzen, Demo)."""
        self._dq_anwenden(dq_vorschau(self.conn, {tid: neu}, stand=self._dq_stand()))

    def _dq_anwenden(self, plan: DqVorschau) -> None:
        """Zeigt den ausgerechneten Stand an: alle geänderten Zeilen stehen danach als ungespeichert da."""
        if any(self.zeile_von(tid) is None for tid in plan.nachher):
            self._wer_ohne_zeile.update({t["id"]: start_kurz(t) for t in list_teilnehmer(self.conn)
                                         if t["id"] in plan.nachher})
        for tid, wert in plan.nachher.items():
            zeile = self.zeile_von(tid)
            if zeile is None:
                self._dq_ohne_zeile[tid] = wert
                continue
            with self._intern():
                self._status_boxen_je_zeile[zeile][0].setGrund(wert)
            self._status_umgeschaltet(zeile)

    def _punktetext(self, zeile: int) -> str:
        """Punkte der Zeile, wie sie dastehen („Flächensuche 47/33“); "" ohne Eintrag."""
        punkte = []
        for disziplin, (suche_feld, anzeige_feld) in self._boxen_je_zeile[zeile].items():
            suche, anzeige = suche_feld.text().strip(), anzeige_feld.text().strip()
            if suche or anzeige:
                punkte.append(f"{disziplin} {suche or '–'}/{anzeige or '–'}")
        return ", ".join(punkte)

    def _dq_umfang_fragen(self, zeile: int, neu: str | None, plan: DqVorschau) -> str | None:
        """Rückfrage, wenn die Auswahl weitere Starts trifft: „alle“, „hund“ (nur Starts mit diesem Hund)
        oder None (Abbrechen, Vorgabe)."""
        return self._dq_fenster(*self._dq_umfang_inhalt(zeile, neu, plan))

    def dq_rueckfrage_zum_zeigen(self, zeile: int, neu: str | None) -> QMessageBox | None:
        """Für die Demo: das Fenster der Rückfrage zu dieser Auswahl, nicht modal und noch nicht gezeigt; None, wenn
        keine weiteren Starts betroffen sind. Es wartet auf nichts und bewirkt nichts, der Aufrufer schließt es."""
        plan = dq_vorschau(self.conn, {self._teilnehmer_je_zeile[zeile]["id"]: neu}, stand=self._dq_stand())
        if not plan.weitere:
            return None
        fenster, _je_knopf = self._dq_fenster_bauen(*self._dq_umfang_inhalt(zeile, neu, plan))
        fenster.setWindowModality(Qt.NonModal)
        return fenster

    def _dq_umfang_inhalt(self, zeile: int, neu: str | None, plan: DqVorschau) -> tuple[str, str, list]:
        """Titel, Text und Knöpfe der Rückfrage; nennt jeden betroffenen Start, auch „keine Teilnahme“."""
        t = self._teilnehmer_je_zeile[zeile]
        starts = {s["id"]: s for s in list_teilnehmer(self.conn)}
        ergebnisse = ergebnisse_je_teilnehmer(self.conn)
        spalten = [spalte for paar in DISZIPLIN_SPALTEN.values() for spalte in paar]

        def hat_punkte(tid: int) -> bool:
            andere_zeile = self.zeile_von(tid)
            return bool((andere_zeile is not None and self._punktetext(andere_zeile))
                        or any(ergebnisse.get(tid, {}).get(spalte) is not None for spalte in spalten))

        def liste(ueberschrift: str, ids: list[int], grund: bool = False) -> str:
            zeilen = []
            for tid in ids:
                zusatz = f", Grund danach: {dq_wert_text(plan.nachher[tid])}" if grund else ""
                punkte = " – hat schon Punkte" if plan.nachher[tid] is not None and hat_punkte(tid) else ""
                zeilen.append(f"• {start_bezeichnung(starts[tid])}{zusatz}{punkte}")
            return ueberschrift + "\n" + "\n".join(zeilen) if zeilen else ""

        frei = [x for x in plan.nachher if plan.nachher[x] is None]
        gesetzt = [x for x in plan.nachher if plan.nachher[x] is not None and plan.vorher[x] is None]
        geaendert = [x for x in plan.nachher if plan.nachher[x] is not None and plan.vorher[x] is not None]
        person = " ".join(teil for teil in (t["vorname"], t["nachname"]) if teil)
        hund = t["rufname_hund"] or "diesem Hund"
        eigener = plan.nachher[t["id"]]
        if neu is None and eigener is not None:
            # Der eigene Grund fällt weg, die Person ist mit einem anderen Hund weiter disqualifiziert.
            titel = "Disqualifikation bleibt"
            einleitung = (f"{person} ist wegen unsportlichen Verhaltens mit einem anderen Hund disqualifiziert. "
                          "Dieser Start bleibt deshalb disqualifiziert, nur der Grund wechselt.")
        elif neu is None:
            titel = "Disqualifikation zurücknehmen"
            einleitung = "Die Rücknahme gilt für alle diese Starts."
        elif neu == DQ_GRUND_HUNDEFUEHRER:
            titel = "Disqualifizieren"
            einleitung = f"Unsportliches Verhalten gilt für alle Starts von {person}, auch mit einem anderen Hund."
        else:
            titel = "Disqualifizieren"
            einleitung = f"Diese Disqualifikation gilt für alle Starts von {hund}."
        teile = [einleitung, liste("Wird disqualifiziert:", gesetzt),
                 liste("Bleibt disqualifiziert:", geaendert, grund=True),
                 liste("Wird wieder frei:", frei)]
        if plan.bleiben:
            teile.append("Unverändert disqualifiziert:\n" + "\n".join(
                f"• {start_bezeichnung(starts[tid])}" for tid in plan.bleiben))
        punkte = self._punktetext(zeile) if neu is not None and plan.vorher[t["id"]] is None else ""
        if punkte:
            teile.append(f"Die eingetragenen Punkte ({punkte}) werden bei einer Disqualifikation nicht gewertet. "
                         "Nimmst du die Disqualifikation zurück, zählen sie wieder.")
        if plan.faelle:
            knoepfe = [("alle", "Alle disqualifizieren"), ("hund", f"Nur Starts von {hund}")]
        elif gesetzt:
            knoepfe = [("alle", "Alle disqualifizieren")]
        elif neu is None and eigener is None:
            knoepfe = [("alle", "Alle zurücknehmen")]
        else:
            knoepfe = [("alle", "Grund ändern")]
        return titel, "\n\n".join(teil for teil in teile if teil), knoepfe

    def _dq_fenster(self, titel: str, text: str, knoepfe: list[tuple[str, str]]) -> str | None:
        """Zeigt die Rückfrage mit den Knöpfen (Kennung, Beschriftung) und „Abbrechen“ als Vorgabe; liefert die
        Kennung des gewählten Knopfs oder None. Einzige Stelle, an der sie auf eine Antwort wartet."""
        fenster, je_knopf = self._dq_fenster_bauen(titel, text, knoepfe)
        fenster.exec()
        self.tabelle.setFocus()  # die Auswahlliste ist zu, sonst landete der Fokus in der Seitenleiste
        return je_knopf.get(fenster.clickedButton())

    def _dq_fenster_bauen(self, titel: str, text: str, knoepfe: list[tuple[str, str]]) -> tuple[QMessageBox, dict]:
        """Das Fenster und {Knopf: Kennung}; „Abbrechen“ (ohne Kennung) ist Vorgabe- und Escape-Knopf."""
        fenster = QMessageBox(self)
        fenster.setIcon(QMessageBox.Question)
        fenster.setWindowTitle(titel)
        fenster.setTextFormat(Qt.PlainText)
        fenster.setText(text)
        # „&“ im Rufnamen wäre sonst ein Tastenkürzel.
        je_knopf = {fenster.addButton(beschriftung.replace("&", "&&"), QMessageBox.AcceptRole): kennung
                    for kennung, beschriftung in knoepfe}
        abbrechen = fenster.addButton("Abbrechen", QMessageBox.RejectRole)
        fenster.setDefaultButton(abbrechen)
        fenster.setEscapeButton(abbrechen)
        return fenster, je_knopf

    def _dq_nach_neuladen(self, status_override: dict | None, ohne_zeile: dict | None,
                          ergebnisse: dict[int, dict]) -> dict:
        """Beim Neuaufbau mit erhaltenen Eingaben: Ein Start kann inzwischen auf „keine Teilnahme“ gesetzt
        (seine Zeile entfällt) oder wiederhergestellt worden sein. Eine noch nicht gespeicherte DQ-Änderung
        wandert dann zwischen Tabelle und _dq_ohne_zeile. Liefert die Status-Eingaben für die Zeilen."""
        eingaben = dict(status_override or {})
        self._dq_ohne_zeile = {}
        in_tabelle = {t["id"] for t in self._teilnehmer_je_zeile}
        for tid, wert in (ohne_zeile or {}).items():
            if tid in in_tabelle:
                eingaben.setdefault(tid, (wert, UNVERAENDERT))
            elif tid in ergebnisse:
                self._dq_ohne_zeile[tid] = wert
        if self._neue_po:
            for tid, (wert, _abbruch) in (status_override or {}).items():
                if (wert is not UNVERAENDERT and tid not in in_tabelle and tid in ergebnisse
                        and wert != dq_wert(ergebnisse[tid])):
                    self._dq_ohne_zeile[tid] = wert
        return eingaben


def dq_aus_eingabe(wert: bool | str, bisher: str | None) -> str | None:
    """DQ-Wert zu einer Eingabe von status_setzen: Code, True (wie ein Häkchen: ein schon gewählter Grund
    bleibt, sonst ohne Grund) oder False."""
    if isinstance(wert, str):
        return wert
    return (bisher or DQ_OHNE_GRUND) if wert else None
