"""
Speichern der Ergebniserfassung (seit 11.11.2026 aus desktop_ergebnis.py ausgelagert): Alle
speichern mit Einzel- und Sammel-Commit, Abgleich vor dem Speichern aus einer anderen Ansicht,
Zurücknehmen eines gescheiterten Sammelspeicherns, Meldungen. Als Mixin von ErgebnisTab, weil die
Methoden auf die Tabellenzustände der Ansicht zugreifen. Bewusst KEIN `import app`.
"""

from __future__ import annotations

import contextlib
import sqlite3

from PySide6.QtWidgets import (
    QMessageBox,
)

from db import (
    DISZIPLIN_SPALTEN,
    abbruch_spalten,
    dq_spalten,
    dq_vorschau,
    eintragen_ergebnis,
    ergebnisse_je_teilnehmer,
    pruefe_ergebnis_eingabe,
    setze_status_mehrere,
)
from shs_core import (
    ANZEIGE_MAX,
    SUCHE_MAX,
)
from desktop_ergebnis_dq import UNVERAENDERT, start_kurz
from desktop_ergebnis_zellen import (
    _SORTIERSPALTEN_AUS_STAMMDATEN,
)
from desktop_gemeinsam import (
    _ERGEBNIS_SPALTEN_JE_DISZIPLIN,
    fehler_protokollieren,
    meldung_protokollieren,
    _db_fehler_anzeigen,
)

# Lasttest 16.10.2026 (Marcos Entscheidung): Bei mehr Teilnehmern speichert "Alle speichern"
# in EINER Transaktion statt mit einem Commit je Ergebnis (bei 1000 Teilnehmern 2,9 s -> 0,6 s).
# Ein Datenbankfehler speichert dann gar nichts; bis einschließlich dieser Zahl bleibt es beim
# bisherigen Verhalten, bei dem schon gespeicherte Zeilen erhalten bleiben.
_SAMMELSPEICHERN_UEBER_TEILNEHMER = 200
# B9e (UX-Test 12/2026): Ein unmöglicher Wert steht meist schon so auf dem Richterzettel.
_ZU_HOCH_HINWEIS = "Punkte über dem Höchstwert: bitte beim Richter nachfragen und den richtigen Wert eintragen."
#: So lange wartet das Speichern nach der Zusage an Windows höchstens auf eine gesperrte Datei (je Zugriff).
_WARTEZEIT_NACH_ZUSAGE_MS = 500


class _ErgebnisSpeichernMixin:
    """Speichern der Ergebnistabelle; wird von ErgebnisTab geerbt (siehe Moduldocstring)."""

    def _sammelspeichern_zuruecknehmen(self, geladen_vorher: list, status_geladen_vorher: list,
                                      dq_ohne_zeile_vorher: dict) -> None:
        """Rollt ein gescheitertes Sammelspeichern zurück und setzt die Tabelle auf den
        Stand davor: alle Eingaben gelten wieder als ungespeichert."""
        with contextlib.suppress(sqlite3.Error):
            self.conn.rollback()
        self._geladen_je_zeile = geladen_vorher
        self._status_geladen_je_zeile = status_geladen_vorher
        self._dq_ohne_zeile = dq_ohne_zeile_vorher
        for zeile in range(len(self._teilnehmer_je_zeile)):
            self._aktualisiere_zeilenstatus(zeile)

    def vor_dem_speichern_abgleichen(self, meldungen: bool = True) -> bool:
        """Vor dem Speichern aus einer anderen Ansicht: Dort kann eine Meldung inzwischen geändert, gelöscht,
        zurückgezogen oder disqualifiziert worden sein. Lädt dann neu wie bei der Rückkehr hierher, mit derselben
        Meldung „Eingaben verworfen“ (meldungen=False: nur Protokoll). False: nicht lesbar und gemeldet - dann
        nicht speichern, alle Eingaben stehen noch da."""
        stand = self._datenstand()
        if stand is not None and stand == self._geladener_datenstand:
            return True
        try:
            self.aktualisieren_eingaben_erhalten(meldungen)
        except sqlite3.Error as fehler:
            self._speichern_melden(fehler, [], 0, True, meldungen)
            return False
        return True

    def aus_anderer_ansicht_speichern(self, meldungen: bool = True) -> None:
        """alle_speichern nach vor_dem_speichern_abgleichen (Überblick, Terminwechsel, Beenden)."""
        if not self.vor_dem_speichern_abgleichen(meldungen):
            return
        if meldungen:
            self.alle_speichern()
        else:
            self.alle_speichern(meldungen=False)
        # Bleibt etwas offen, geht es meist gleich hierher; die Statuszeile soll dann noch sagen, was gespeichert ist.
        self._speichern_rest_meldung = self.status_label.text() if self.hat_ungespeicherte_aenderungen() else None

    def eingaben_stand(self) -> tuple:
        """Alle noch nicht gespeicherten Eingaben (Punkte und Status je ID, Disqualifikationen ohne Zeile, was keine
        ganze Zahl ist), zum Vergleichen (HauptFenster.closeEvent nach der Zusage an das System)."""
        werte, status = self._eingaben_je_id()
        return werte, status, {**self._dq_ohne_zeile, **self._dq_offen}, dict(self._unlesbar)

    def nach_zusage_speichern(self, verworfen: tuple | None) -> None:
        """Speichert nach der Zusage an Windows ohne Fenster, was seitdem eingegeben wurde. `verworfen`: Stand bei der
        Zusage (eingaben_stand); was davon noch offen ist, hat der Nutzer ausdrücklich verworfen und bleibt weg. Auf
        eine gesperrte Datei wird nur kurz gewartet, der Verlust steht dann im Protokoll."""
        if self.abgelehnte_eingabe() is not None and (verworfen is None or self._unlesbar != verworfen[3]):
            self.ablehnung_protokollieren()
        if not self.hat_ungespeicherte_aenderungen():
            return
        self._nicht_speichern = verworfen[:3] if verworfen else ({}, {}, {})
        wartezeit = self.conn.execute("PRAGMA busy_timeout").fetchone()[0]
        self.conn.execute(f"PRAGMA busy_timeout = {min(wartezeit, _WARTEZEIT_NACH_ZUSAGE_MS)}")
        try:
            self.aus_anderer_ansicht_speichern(meldungen=False)
        finally:
            self._nicht_speichern = ({}, {}, {})
            self.conn.execute(f"PRAGMA busy_timeout = {wartezeit}")

    @staticmethod
    def ablehnung_protokollieren() -> None:
        """Beim Sitzungsende ohne Fenster: eine abgelehnte Eingabe („45,“) ist nicht speicherbar."""
        meldung_protokollieren("Speichern beim Sitzungsende",
                               "1 Eingabe nicht übernommen (unzulässiges Zeichen), der bisherige Wert bleibt.")

    @staticmethod
    def _verworfene_protokollieren(anzahl: int) -> None:
        """Beim Sitzungsende ohne Fenster: nur die Anzahl, keine Namen (siehe alle_speichern)."""
        if anzahl:
            meldung_protokollieren(
                "Speichern beim Sitzungsende",
                f"Eingaben zu {anzahl} Teilnehmer(n) verworfen: Die Meldung ist inzwischen geändert, zurückgezogen, "
                "gelöscht oder disqualifiziert.")

    def alle_speichern(self, meldungen: bool = True) -> None:
        """Speichert alle geänderten Zeilen der Tabelle auf einmal (unabhängig vom
        aktuellen Filter - auch ausgeblendete Zeilen werden mitgespeichert). Bei mehr als
        _SAMMELSPEICHERN_UEBER_TEILNEHMER Teilnehmern in einer Transaktion (ganz oder gar
        nicht), sonst mit einem Commit je Ergebnis. Ein offenes Eingabefeld wird vorher
        übernommen (Strg+S, Knopf, Ansichtswechsel, Schließen). Mit meldungen=False (Sitzungsende
        ohne erlaubte Interaktion, OFFEN.md B5) erscheint kein Fenster; ins Absturzprotokoll
        gehen nur Anzahl und Art der Fehler, keine Teilnehmernamen (es landet in der kopierbaren
        Diagnose). Zuerst gehen alle Status-Änderungen (Disqualifiziert/Abbruch) zusammen in einer Transaktion
        in die Datenbank, danach die Punkte: Welche weiteren Starts eine Disqualifikation trifft, steht seit
        der Auswahl in der Tabelle (desktop_ergebnis_dq), hier wird nichts mehr übertragen oder gefragt."""
        self._zu_hoch_beim_speichern = False  # B9e: Hinweis „beim Richter nachfragen“ in der Meldung
        self.tabelle.offenen_editor_beenden()
        # UX-Test 2026-11, T3: gezählt werden Teilnehmer, nicht Disziplinen - „29 Ergebnis(se)“
        # bei 16 Teilnehmern wirkte wie doppelt gespeichert.
        gespeicherte_zeilen: set[int] = set()
        fehler: list[str] = self._dq_offen_nachholen()
        # Stand die Tabelle vor dem Speichern auf dem aktuellen Datenstand, entspricht sie
        # danach wieder der Datenbank - der nächste Ansichtswechsel muss dann nicht neu aufbauen.
        # Ausnahme: Sortierung nach einer Ergebnisspalte, die ein Neuaufbau neu anwenden würde.
        stand_vorher = self._datenstand()
        tabelle_war_aktuell = (
            stand_vorher is not None
            and stand_vorher == self._geladener_datenstand
            and self._sortierspalte in (None, *_SORTIERSPALTEN_AUS_STAMMDATEN)
        )
        gesammelt = len(self._teilnehmer_je_zeile) > _SAMMELSPEICHERN_UEBER_TEILNEHMER
        if gesammelt:
            # Für den Fehlerfall: dann gilt wieder der Stand vor dem Speichern.
            geladen_vorher = [dict(geladen) for geladen in self._geladen_je_zeile]
            status_geladen_vorher = list(self._status_geladen_je_zeile)
            dq_ohne_zeile_vorher = dict(self._dq_ohne_zeile)

        # Desktop-Prüfung 14.10.2026, Teil 3 Nr. 1: Ein Schreibfehler der Datenbank
        # (schreibgeschützt, gesperrt, Stick abgezogen) bricht beim ersten Mal ab - die
        # übrigen Eingaben bleiben als ungespeichert stehen, sodass die Nachfrage beim
        # Beenden bzw. Terminwechsel greift, statt dass eine Ausnahme sie überspringt.
        # Im Sammelmodus (siehe _SAMMELSPEICHERN_UEBER_TEILNEHMER) wird dabei alles
        # zurückgerollt, und alle Eingaben bleiben ungespeichert stehen.
        db_fehler: sqlite3.Error | None = None
        ohne_zeile = 0
        try:
            # Gelöschte Meldungen (zweites Programm) nähmen jedes Schreiben ohne Fehler an und zählten mit.
            # Ohne Änderung wird nicht gelesen: Speichern bei gesperrter Datei meldet dann keinen Fehler.
            if self._dq_ohne_zeile or any(map(self._zeile_ist_ungespeichert, range(len(self._teilnehmer_je_zeile)))):
                vorhanden = set(ergebnisse_je_teilnehmer(self.conn))
            else:
                vorhanden = {t["id"] for t in self._teilnehmer_je_zeile}
            fehler += [f"{self._wer_ohne_zeile.get(tid, 'Zurückgezogener Start')}: Die Disqualifikation oder ihre Rücknahme "
                       "entfällt, diese Meldung gibt es nicht mehr." for tid in self._dq_ohne_zeile if tid not in vorhanden]
            ohne_zeile = self._status_speichern(gesammelt, gespeicherte_zeilen, vorhanden)
            for row, t in enumerate(self._teilnehmer_je_zeile):
                if t["id"] not in vorhanden:
                    if self._zeile_ist_ungespeichert(row):
                        fehler.append(f"{t['nachname']}, {t['vorname']}: Diese Meldung gibt es nicht mehr. Bitte die "
                                      "Liste neu laden.")
                    continue
                self._zeile_speichern(row, t, gesammelt, gespeicherte_zeilen, fehler)
            if gesammelt:
                self.conn.commit()
        except sqlite3.Error as exc:
            db_fehler = exc
            if gesammelt:
                self._sammelspeichern_zuruecknehmen(geladen_vorher, status_geladen_vorher, dq_ohne_zeile_vorher)
                gespeicherte_zeilen.clear()
                ohne_zeile = 0
            else:
                for zeile in range(len(self._teilnehmer_je_zeile)):
                    self._aktualisiere_zeilenstatus(zeile)
        except BaseException:
            # Unerwarteter Fehler (kein Datenbankfehler): im Sammelmodus keine halbe
            # Transaktion offen lassen, die der nächste Commit einer anderen Aktion
            # festschreiben würde.
            if gesammelt:
                self._sammelspeichern_zuruecknehmen(geladen_vorher, status_geladen_vorher, dq_ohne_zeile_vorher)
            raise

        verworfen: list[str] = []
        if db_fehler is None:
            verworfen = self._unzulaessige_verdeckte_verwerfen(vorhanden)
            # Gemerkte getippte Punkte gelten nur bis zum Speichern; danach bringt eine Rücknahme den
            # gespeicherten Stand zurück. Nur halb ausgefüllte Disziplinen gesperrter Starts bleiben gemerkt.
            self._gesperrte_punkte = {row: p for row, p in self._gesperrte_punkte.items()
                                      if self._offene_verdeckte_punkte(row)}
        gespeichert = len(gespeicherte_zeilen) + ohne_zeile
        if tabelle_war_aktuell and db_fehler is None:
            stand_nachher = self._datenstand()
            # Eigene Commits ändern nur total_changes. Hat eine andere Verbindung während
            # des Speicherns geschrieben (data_version geändert), bleibt der alte Stand
            # gemerkt, und der nächste Ansichtswechsel baut neu auf.
            if stand_nachher is not None and stand_nachher[1] == stand_vorher[1]:
                self._geladener_datenstand = stand_nachher
        self._speichern_melden(db_fehler, fehler, gespeichert, gesammelt, meldungen)
        if meldungen:
            self._verworfene_melden(verworfen, "Eingaben")
        else:
            self._verworfene_protokollieren(len(verworfen))

    def _unzulaessige_verdeckte(self, row: int) -> dict[str, str]:
        """Disziplinen eines gesperrten Starts (disqualifiziert, nach alter PO Abbruch ohne Grund) mit einer Eingabe,
        die sich nicht speichern lässt („45,“, 65), samt Text für die Meldung. Er nennt auch einen gültigen Wert
        daneben, denn Suche und Anzeige gibt es nur zusammen. Nur halb ausgefüllte Disziplinen zählen nicht dazu."""
        if not self._punkte_gesperrt(self._status_der_zeile(row)):
            return {}
        tid, offen, texte = self._teilnehmer_je_zeile[row]["id"], self._offene_verdeckte_punkte(row), {}
        for disziplin, geladen in self._geladen_je_zeile[row].items():
            teile, unzulaessig = [], False
            for teil, maximum, spalte, alt, wert in zip(
                    ("Suche", "Anzeige"), (SUCHE_MAX, ANZEIGE_MAX), _ERGEBNIS_SPALTEN_JE_DISZIPLIN[disziplin],
                    geladen, offen.get(disziplin, geladen)):
                if (tid, spalte) in self._unlesbar:
                    teile.append(f"{teil} „{self._unlesbar[tid, spalte]}“ (keine ganze Zahl)")
                    unzulaessig = True
                elif wert is not None and wert > maximum:
                    teile.append(f"{teil} {wert} (höchstens {maximum})")
                    unzulaessig = True
                elif wert != alt:
                    teile.append(f"{teil} {'geleert' if wert is None else wert}")
            if unzulaessig:
                texte[disziplin] = f"{disziplin} {', '.join(teile)}"
        return texte

    def _unzulaessige_verdeckte_verwerfen(self, vorhanden: set[int]) -> list[str]:
        """Nach dem Speichern: Unzulässige Eingaben gesperrter Starts entfallen, an die Felder käme man nur über die
        Rücknahme heran. Liefert je Start einen Eintrag für „Eingaben verworfen“ (Marco 24.12.2026)."""
        eintraege = []
        for row, t in enumerate(self._teilnehmer_je_zeile):
            texte = self._unzulaessige_verdeckte(row)
            if not texte or t["id"] not in vorhanden or (
                    self._status_der_zeile(row) != self._status_geladen_je_zeile[row]):
                continue
            for disziplin in texte:
                self._gesperrte_punkte.get(row, {}).pop(disziplin, None)
                for spalte in _ERGEBNIS_SPALTEN_JE_DISZIPLIN[disziplin]:
                    self._unlesbar.pop((t["id"], spalte), None)
            self._aktualisiere_zeilenstatus(row)
            grund = "disqualifiziert" if self.dq_grund(row) is not None else "Abbruch ohne Grund"
            eintraege.append(f"{start_kurz(t)}: {'; '.join(texte.values())} – {grund}")
        return eintraege

    def _status_speichern(self, gesammelt: bool, gespeicherte_zeilen: set[int], vorhanden: set[int]) -> int:
        """Schreibt die geänderten Status aller Zeilen und der gemerkten Starts ohne Zeile in einer Transaktion
        (weitergeben=False: die Tabelle zeigt den Endstand schon), soweit es die Meldung noch gibt (`vorhanden`).
        Liefert die Zahl der Starts ohne Zeile."""
        self._dq_ohne_zeile = {tid: wert for tid, wert in self._dq_ohne_zeile.items() if tid in vorhanden}
        _werte, status_nicht, dq_nicht = self._nicht_speichern
        self._dq_ohne_zeile = {tid: wert for tid, wert in self._dq_ohne_zeile.items()
                               if tid not in dq_nicht or dq_nicht[tid] != wert}
        dq, abbruch = dict(self._dq_ohne_zeile), {}
        zeilen = []
        for row, t in enumerate(self._teilnehmer_je_zeile):
            neu, geladen = self._status_der_zeile(row), self._status_geladen_je_zeile[row]
            if neu == geladen or t["id"] not in vorhanden:
                continue
            dq_weg, abbruch_weg = status_nicht.get(t["id"], (UNVERAENDERT, UNVERAENDERT))
            if neu[0] not in (geladen[0], dq_weg):
                dq[t["id"]] = neu[0]
            if neu[1] not in (geladen[1], abbruch_weg):
                abbruch[t["id"]] = neu[1]
            if t["id"] in dq or t["id"] in abbruch:
                zeilen.append((row, neu))
        if not dq and not abbruch:
            return 0
        setze_status_mehrere(self.conn, dq, abbruch, weitergeben=False, commit=not gesammelt)
        for row, neu in zeilen:
            self._status_geladen_je_zeile[row] = neu
            gespeicherte_zeilen.add(row)
        ohne_zeile = len(self._dq_ohne_zeile)
        self._dq_ohne_zeile = {}
        return ohne_zeile

    def _zeile_speichern(
        self, row: int, t: dict, gesammelt: bool, gespeicherte_zeilen: set[int], fehler: list[str]
    ) -> None:
        """Speichert die geänderten Punkte einer Tabellenzeile. Datenbankfehler gehen an alle_speichern weiter."""
        self._punkte_der_zeile_speichern(row, t, self._punkte_zum_speichern(row), gesammelt, gespeicherte_zeilen, fehler)
        self._aktualisiere_zeilenstatus(row)

    def _punkte_zum_speichern(self, row: int) -> dict[str, tuple[int | None, int | None]]:
        """Disziplin -> (Suche, Anzeige), wie sie nach der Tabelle in die Datei sollen; noch nicht geprüft."""
        if self._punkte_gesperrt(self._status_der_zeile(row)):
            # Gesperrt (Disqualifiziert, nach alter PO Abbruch ohne Grund): Die Zellen sind geleert und werden
            # nicht ausgewertet, gespeicherte Punkte bleiben in der Datenbank. Vor dem Sperren getippte werden
            # mitgespeichert, aber nicht gewertet (Marco 23.12.2026); unzulässige verwirft alle_speichern danach.
            unzulaessig = self._unzulaessige_verdeckte(row)
            return {d: w for d, w in self._offene_verdeckte_punkte(row).items() if d not in unzulaessig}
        return {disziplin: (self._feldwert(suche), self._feldwert(anzeige))
                for disziplin, (suche, anzeige) in self._boxen_je_zeile[row].items()}

    def ergebnisse_nach_dem_speichern(self) -> dict[int, dict]:
        """Ergebniszeilen je Teilnehmer-ID, wie alle_speichern sie jetzt hinterließe; schreibt nichts. Für Rückfragen, die
        sagen, was nach „Speichern“ noch fehlt. Was das Speichern ablehnt (halb ausgefüllt, zu hoch, „45,“), bleibt
        wie in der Datei. Die Tabelle muss abgeglichen sein (vor_dem_speichern_abgleichen)."""
        self.tabelle.offenen_editor_beenden()
        ergebnisse = ergebnisse_je_teilnehmer(self.conn)
        for row, t in enumerate(self._teilnehmer_je_zeile):
            ergebnis = ergebnisse.get(t["id"])
            if ergebnis is None:
                continue
            neu, geladen = self._status_der_zeile(row), self._status_geladen_je_zeile[row]
            if neu[0] != geladen[0]:
                ergebnis.update(dq_spalten(neu[0]))
            if neu[1] != geladen[1]:
                ergebnis.update(abbruch_spalten(neu[1]))
            for disziplin, werte in self._punkte_zum_speichern(row).items():
                if (werte != self._geladen_je_zeile[row][disziplin] and pruefe_ergebnis_eingabe(*werte) is None
                        and (werte[0] or 0) <= SUCHE_MAX and (werte[1] or 0) <= ANZEIGE_MAX
                        and not any((t["id"], spalte) in self._unlesbar
                                    for spalte in _ERGEBNIS_SPALTEN_JE_DISZIPLIN[disziplin])):
                    ergebnis.update(zip(DISZIPLIN_SPALTEN[disziplin], werte))
        for tid, wert in self._dq_offen.items():  # holt alle_speichern zuerst nach
            for betroffen, dq in dq_vorschau(self.conn, {tid: wert}, stand=self._dq_stand()).nachher.items():
                if betroffen in ergebnisse:
                    ergebnisse[betroffen].update(dq_spalten(dq))
        return ergebnisse

    def _punkte_der_zeile_speichern(
        self, row: int, t: dict, werte: dict, gesammelt: bool, gespeicherte_zeilen: set[int], fehler: list[str]
    ) -> None:
        """Prüft und schreibt `werte` (Disziplin -> (Suche, Anzeige)), soweit sie vom geladenen Stand abweichen."""
        name = f"{t['nachname']}, {t['vorname']}"
        geladen = self._geladen_je_zeile[row]
        # Die Zellen eines gesperrten Starts sind leer: sagen, wie man an die Eingabe herankommt.
        zusatz = ""
        if row in self._gesperrte_punkte and werte:
            zusatz = (" Dieser Start ist disqualifiziert. Zum Berichtigen oder Verwerfen dort die Disqualifikation "
                      "zurücknehmen." if self.dq_grund(row) is not None else
                      " Bei diesem Start ist ein Abbruch ohne Grund eingetragen. Zum Berichtigen oder Verwerfen dort "
                      "„kein Abbruch“ oder einen Grund wählen.")
        for disziplin, (suche_wert, anzeige_wert) in werte.items():
            if (suche_wert, anzeige_wert) == geladen[disziplin]:
                continue  # unverändert - nichts zu tun
            if self._nicht_speichern[0].get(t["id"], {}).get(disziplin) == (suche_wert, anzeige_wert):
                continue  # ausdrücklich verworfen (nach_zusage_speichern)

            teile = (("Suche", suche_wert, SUCHE_MAX), ("Anzeige", anzeige_wert, ANZEIGE_MAX))
            # Neben „45,“ geänderte Punkte: Die Disziplin bleibt, wie sie gespeichert ist.
            keine_zahl = [f"{teil} „{self._unlesbar[t['id'], spalte]}“ ist keine ganze Zahl"
                          for (teil, _wert, _maximum), spalte in zip(teile, _ERGEBNIS_SPALTEN_JE_DISZIPLIN[disziplin])
                          if (t["id"], spalte) in self._unlesbar]

            if not keine_zahl and suche_wert is None and anzeige_wert is None:
                # Beide Felder wurden geleert - vorher eingetragenes Ergebnis wird
                # als gelöscht gespeichert (NULL in der DB), statt nur in der
                # Tabelle leer auszusehen, aber beim nächsten Laden wieder
                # aufzutauchen bzw. dauerhaft als "nicht gespeichert" markiert zu
                # bleiben.
                eintragen_ergebnis(self.conn, t["id"], disziplin, None, None, commit=not gesammelt)
                geladen[disziplin] = (None, None)
                gespeicherte_zeilen.add(row)
                continue

            # Codeprüfung 22.09., G6: gemeinsame Eingaberegel mit dem Web-Frontend
            # (db.pruefe_ergebnis_eingabe) statt eigener Prüfung - eine halb
            # ausgefüllte Disziplin wird weiterhin abgelehnt und bleibt ungespeichert.
            eingabe_fehler = pruefe_ergebnis_eingabe(suche_wert, anzeige_wert) if not keine_zahl else None
            zu_hoch = [
                f"{teil} höchstens {maximum} Punkte (eingegeben: {wert})"
                for teil, wert, maximum in teile
                if wert is not None and wert > maximum
            ]
            if keine_zahl or zu_hoch or eingabe_fehler is not None:
                # Beide Gründe nennen: Zu „65“ stand sonst nur, dass die Anzeige fehlt (UX-Test 24.12.2026).
                self._zu_hoch_beim_speichern |= bool(zu_hoch)
                gruende = [f"{', '.join(keine_zahl + zu_hoch)}."] if keine_zahl or zu_hoch else []
                gruende += [eingabe_fehler] if eingabe_fehler is not None else []
                fehler.append(f"{name} – {disziplin}: {' '.join(gruende)}{zusatz}")
                continue

            try:
                eintragen_ergebnis(
                    self.conn, t["id"], disziplin, suche_wert, anzeige_wert, commit=not gesammelt
                )
            except sqlite3.IntegrityError as exc:
                fehler.append(f"{name} – {disziplin}: {exc}")
                if gesammelt:
                    # eintragen_ergebnis hat die ganze offene Transaktion
                    # zurückgerollt (db._mit_rollback) - also Abbruch wie in alle_speichern.
                    raise
                continue

            geladen[disziplin] = (suche_wert, anzeige_wert)
            gespeicherte_zeilen.add(row)

    def _speichern_melden(
        self, db_fehler: sqlite3.Error | None, fehler: list[str], gespeichert: int, gesammelt: bool,
        meldungen: bool,
    ) -> None:
        """Statuszeile und Meldungen nach alle_speichern; ohne `meldungen` nur ins
        Absturzprotokoll."""
        abgelehnt = self.abgelehnte_eingabe()
        if db_fehler is not None:
            if gesammelt:
                self.status_label.setText("Speichern abgebrochen – nichts gespeichert.")
                einleitung = (
                    "Die Ergebnisse konnten nicht gespeichert werden. Es wurde nichts gespeichert, "
                    "alle Eingaben stehen weiter in der Tabelle."
                )
            else:
                self.status_label.setText(
                    f"Speichern abgebrochen – {gespeichert} Teilnehmer gespeichert, die übrigen nicht."
                )
                einleitung = (
                    "Die Ergebnisse konnten nicht (vollständig) gespeichert werden. Bereits gespeicherte "
                    "Zeilen bleiben erhalten, die übrigen Eingaben stehen weiter in der Tabelle."
                )
            if fehler:
                # Eine einzige Meldung (Desktop-Prüfung 14.10.2026): Eingabefehler, die vor dem
                # Abbruch auffielen, gehören mit hinein.
                einleitung += "\n\nAußerdem fehlerhafte Eingaben:\n" + "\n".join(fehler)
                if self._zu_hoch_beim_speichern:
                    einleitung += "\n\n" + _ZU_HOCH_HINWEIS
            if meldungen:
                _db_fehler_anzeigen(self, db_fehler, einleitung)
            else:
                fehler_protokollieren(db_fehler)
                meldung_protokollieren(
                    "Speichern beim Sitzungsende",
                    f"Speichern abgebrochen ({gespeichert} Teilnehmer gespeichert, {len(fehler)} fehlerhafte "
                    "Eingabe(n)); die übrigen Eingaben stehen weiter in der Tabelle.",
                )
        elif gespeichert:
            self.status_label.setText(f"{gespeichert} Teilnehmer gespeichert.")
        else:
            self.status_label.setText("Nichts gespeichert." if fehler or abgelehnt else "Keine Änderungen zu speichern.")
        if abgelehnt:
            # N8 (Verifikation B14): beim Speichern mit offenem Feld ging die Meldung sonst unter.
            self.status_label.setText(f"{abgelehnt} {self.status_label.text()}")
        if fehler and db_fehler is None:
            text = ("Folgende Zeilen konnten nicht gespeichert werden (übrige wurden gespeichert):\n\n"
                    + "\n".join(fehler))
            if self._zu_hoch_beim_speichern:
                # B9e (UX-Test 12/2026): Ein unmöglicher Wert steht meist schon so auf dem Richterzettel.
                text += "\n\n" + _ZU_HOCH_HINWEIS
            if meldungen:
                QMessageBox.warning(self, "Nicht alle Ergebnisse gespeichert", text)
            else:
                meldung_protokollieren(
                    "Speichern beim Sitzungsende",
                    f"{len(fehler)} Eingabe(n) nicht speicherbar (unvollständig, zu hoch oder Lesefehler); "
                    "sie stehen weiter in der Tabelle.",
                )
