"""
Speichern der Ergebniserfassung (seit 11.11.2026 aus desktop_ergebnis.py ausgelagert,
Methoden unverändert): Alle speichern mit Einzel- und Sammel-Commit, Zurücknehmen eines
gescheiterten Sammelspeicherns, Meldungen. Als Mixin von ErgebnisTab, weil die Methoden auf
die Tabellenzustände des Reiters zugreifen. Bewusst KEIN `import app`.
"""

from __future__ import annotations

import contextlib
import sqlite3

from PySide6.QtWidgets import (
    QMessageBox,
)

from db import (
    eintragen_ergebnis,
    get_ergebnis,
    get_teilnehmer,
    pruefe_ergebnis_eingabe,
    setze_ergebnis_status,
    weitere_starts_des_hundes,
)
from shs_core import (
    ALLE_ABBRUCH_CODES,
    ANZEIGE_MAX,
    DQ_GRUENDE,
    SUCHE_MAX,
)
from desktop_ergebnis_zellen import (
    _SORTIERSPALTEN_AUS_STAMMDATEN,
)
from desktop_gemeinsam import (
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


def _start_name(t: dict) -> str:
    """„Nr. 12 Vorname Nachname (Disziplin)“ für die PO3-Hinweise nach dem Speichern."""
    nummer = t.get("startnummer")
    name = (f"Nr. {nummer} " if nummer is not None else "") + f"{t['vorname']} {t['nachname']}"
    if t.get("art") == "DK":
        return name + " (DK)"
    return name + (f" ({t['disziplin']})" if t.get("disziplin") else "")


class _ErgebnisSpeichernMixin:
    """Speichern der Ergebnistabelle; wird von ErgebnisTab geerbt (siehe Moduldocstring)."""

    def _sammelspeichern_zuruecknehmen(self, geladen_vorher: list, status_geladen_vorher: list) -> None:
        """Rollt ein gescheitertes Sammelspeichern zurück und setzt die Tabelle auf den
        Stand davor: alle Eingaben gelten wieder als ungespeichert."""
        with contextlib.suppress(sqlite3.Error):
            self.conn.rollback()
        self._auch_disqualifiziert = []  # PO3: zurückgerollt, die Zeilen bleiben ungespeichert stehen
        self._zurueckgezogen_noch_dq = []
        self._teilnehmend_noch_dq = []
        self._dq_zurueckgenommen = []
        self._geladen_je_zeile = geladen_vorher
        self._status_geladen_je_zeile = status_geladen_vorher
        # PO3: Zellen, in die dieser Lauf die DQ eines anderen Starts geschrieben hat, wieder auf den
        # Stand davor (sonst stünde dort eine DQ als ungespeicherte Eingabe, die niemand gemacht hat).
        # Rückwärts, falls eine Zeile mehrfach überschrieben wurde; der älteste Stand gilt.
        for zeile, grund_vorher, punkte_vorher in reversed(self._po3_ueberschrieben):
            with self._intern():
                self._status_boxen_je_zeile[zeile][0].setGrund(grund_vorher)
                sperren = self._punkte_gesperrt(self._status_der_zeile(zeile))
                self._punkteeingabe_sperren(zeile, sperren)
                if not sperren:
                    for disziplin, (suche_text, anzeige_text) in punkte_vorher.items():
                        suche_feld, anzeige_feld = self._boxen_je_zeile[zeile][disziplin]
                        suche_feld.setText(suche_text)
                        anzeige_feld.setText(anzeige_text)
        self._po3_ueberschrieben = []
        for zeile in range(len(self._teilnehmer_je_zeile)):
            self._aktualisiere_zeilenstatus(zeile)

    def alle_speichern(self, meldungen: bool = True, dq_meldung: bool = True) -> None:
        """Speichert alle geänderten Zeilen der Tabelle auf einmal (unabhängig vom
        aktuellen Filter - auch ausgeblendete Zeilen werden mitgespeichert). Bei mehr als
        _SAMMELSPEICHERN_UEBER_TEILNEHMER Teilnehmern in einer Transaktion (ganz oder gar
        nicht), sonst mit einem Commit je Ergebnis. Ein offenes Eingabefeld wird vorher
        übernommen (Strg+S, Knopf, Reiterwechsel, Schließen). Mit meldungen=False (Sitzungsende
        ohne erlaubte Interaktion, OFFEN.md B5) erscheint kein Fenster; ins Absturzprotokoll
        gehen nur Anzahl und Art der Fehler, keine Teilnehmernamen (es landet in der kopierbaren
        Diagnose). Die PO3-Hinweise (Übertrag einer DQ, nach einer Rücknahme weiter disqualifizierte
        Starts) erscheinen mit `meldungen` zusätzlich als Meldung (UX-Test 12/2026, B4/A1); die Demo
        schaltet das mit dq_meldung=False ab, sie erklärt den Übertrag selbst."""
        self._verworfen_meldung = None
        self._auch_disqualifiziert = []
        self._zurueckgezogen_noch_dq: list[str] = []
        # A1 (UX-Test 12/2026): teilnehmende Starts, die nach einer Rücknahme disqualifiziert bleiben, und die
        # IDs der Starts, deren DQ dieses Speichern zurückgenommen hat (ausgewertet erst nach allen Zeilen).
        self._teilnehmend_noch_dq: list[str] = []
        self._dq_zurueckgenommen: list[int] = []
        self._zu_hoch_beim_speichern = False  # B9e: Hinweis „beim Richter nachfragen“ in der Meldung
        # PO3: (Zeile, DQ-Grund vorher, Punktetexte vorher) je von _weitere_starts_disqualifiziert
        # überschriebener Zelle - für das Zurücknehmen eines gescheiterten Sammelspeicherns.
        self._po3_ueberschrieben: list[tuple[int, str | None, dict[str, tuple[str, str]]]] = []
        self.tabelle.offenen_editor_beenden()
        # UX-Test 2026-11, T3: gezählt werden Teilnehmer, nicht Disziplinen - „29 Ergebnis(se)“
        # bei 16 Teilnehmern wirkte wie doppelt gespeichert.
        gespeicherte_zeilen: set[int] = set()
        fehler: list[str] = []
        # Stand die Tabelle vor dem Speichern auf dem aktuellen Datenstand, entspricht sie
        # danach wieder der Datenbank - der nächste Tabwechsel muss dann nicht neu aufbauen.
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

        # Desktop-Prüfung 14.10.2026, Teil 3 Nr. 1: Ein Schreibfehler der Datenbank
        # (schreibgeschützt, gesperrt, Stick abgezogen) bricht beim ersten Mal ab - die
        # übrigen Eingaben bleiben als ungespeichert stehen, sodass die Nachfrage beim
        # Beenden bzw. Terminwechsel greift, statt dass eine Ausnahme sie überspringt.
        # Im Sammelmodus (siehe _SAMMELSPEICHERN_UEBER_TEILNEHMER) wird dabei alles
        # zurückgerollt, und alle Eingaben bleiben ungespeichert stehen.
        db_fehler: sqlite3.Error | None = None
        try:
            for row, t in enumerate(self._teilnehmer_je_zeile):
                self._zeile_speichern(row, t, gesammelt, gespeicherte_zeilen, fehler)
            if gesammelt:
                self.conn.commit()
        except sqlite3.Error as exc:
            db_fehler = exc
            if gesammelt:
                self._sammelspeichern_zuruecknehmen(geladen_vorher, status_geladen_vorher)
                gespeicherte_zeilen.clear()
            else:
                self._aktualisiere_zeilenstatus(row)
        except BaseException:
            # Unerwarteter Fehler (kein Datenbankfehler): im Sammelmodus keine halbe
            # Transaktion offen lassen, die der nächste Commit einer anderen Aktion
            # festschreiben würde.
            if gesammelt:
                self._sammelspeichern_zuruecknehmen(geladen_vorher, status_geladen_vorher)
            raise

        if db_fehler is None:
            self._noch_disqualifiziert_ermitteln()
            # B4: Gemerkte getippte Punkte gelten nur bis zum Speichern; danach bringt eine Rücknahme den
            # gespeicherten Stand zurück.
            self._gesperrte_punkte.clear()
        elif not gesammelt:
            # Ohne Sammelmodus bleiben die Zeilen vor dem Fehler gespeichert, ihre Rücknahmen also auch
            # (Verifikation A1). Ist die Datenbank gar nicht mehr lesbar, entfällt nur dieser Hinweis.
            try:
                self._noch_disqualifiziert_ermitteln()
            except sqlite3.Error:
                pass
        gespeichert = len(gespeicherte_zeilen)
        if tabelle_war_aktuell and db_fehler is None:
            stand_nachher = self._datenstand()
            # Eigene Commits ändern nur total_changes. Hat eine andere Verbindung während
            # des Speicherns geschrieben (data_version geändert), bleibt der alte Stand
            # gemerkt, und der nächste Tabwechsel baut neu auf.
            if stand_nachher is not None and stand_nachher[1] == stand_vorher[1]:
                self._geladener_datenstand = stand_nachher
        self._speichern_melden(db_fehler, fehler, gespeichert, gesammelt, meldungen, dq_meldung)

    def _zeile_speichern(
        self, row: int, t: dict, gesammelt: bool, gespeicherte_zeilen: set[int], fehler: list[str]
    ) -> None:
        """Speichert eine Tabellenzeile: geänderte Punkte je Disziplin und den Status
        (Disqualifiziert/Abbruch). Datenbankfehler gehen an alle_speichern weiter."""
        status_wert = self._status_der_zeile(row)
        if not self._punkte_gesperrt(status_wert):
            self._punkte_der_zeile_speichern(row, t, gesammelt, gespeicherte_zeilen, fehler)
        # Ist die Zeile gesperrt (Disqualifiziert/Abbruch), werden die (geleerten)
        # Punkte-Felder beim Speichern bewusst NICHT ausgewertet: eine ggf. weiterhin
        # in der DB stehende Punktzahl bleibt unangetastet (siehe
        # db.setze_ergebnis_status()-Docstring) - vorher wurden hier fälschlich beide
        # Felder als "geleert" erkannt und die echten Punkte dauerhaft gelöscht.

        if status_wert != self._status_geladen_je_zeile[row]:
            dq, abbruch = status_wert
            dq_vorher = self._status_geladen_je_zeile[row][0]
            weitere = setze_ergebnis_status(
                self.conn, t["id"], dq is not None, abbruch is not None,
                # PO4/PO5: Codes beider PO (auch „fehlverhalten“) und der DQ-Grund; „ohne_grund“ -> None.
                abbruch_grund=abbruch if abbruch in ALLE_ABBRUCH_CODES else None,
                dq_grund=dq if dq in DQ_GRUENDE else None,
                commit=not gesammelt,
            )
            self._status_geladen_je_zeile[row] = status_wert
            gespeicherte_zeilen.add(row)
            if weitere:
                self._weitere_starts_disqualifiziert(weitere, dq)
            if self._neue_po and dq is None and dq_vorher is not None:
                self._dq_zurueckgenommen.append(t["id"])

        self._aktualisiere_zeilenstatus(row)

    def _noch_disqualifiziert_ermitteln(self) -> None:
        """A1 (UX-Test 12/2026, Marco 16.12.2026; wie app_web._noch_disqualifiziert_text): Nach dem Speichern
        die weiteren Starts der Hunde, deren DQ eben zurückgenommen wurde, die weiter disqualifiziert sind - die
        Rücknahme gilt je Start (PO3, C47). Erst nach allen Zeilen, aus der Datenbank: Eine spätere Zeile desselben
        Speicherns kann den anderen Start ebenfalls zurückgenommen oder den eigenen neu disqualifiziert haben.
        Zurückgezogene Starts („keine Teilnahme“, seit N2 ebenfalls disqualifiziert) stehen nicht in der Tabelle
        und bekommen einen eigenen Hinweis (Verifikation 16.12.2026)."""
        gesehen: set[int] = set()
        for teilnehmer_id in dict.fromkeys(self._dq_zurueckgenommen):
            if (get_ergebnis(self.conn, teilnehmer_id) or {}).get("disqualifiziert"):
                continue  # im selben Speichern wieder disqualifiziert
            for tid in weitere_starts_des_hundes(self.conn, teilnehmer_id, nur_teilnehmende=False):
                if tid in gesehen or not (get_ergebnis(self.conn, tid) or {}).get("disqualifiziert"):
                    continue
                weitere = get_teilnehmer(self.conn, tid)
                if not weitere:
                    continue
                gesehen.add(tid)
                ziel = self._zurueckgezogen_noch_dq if weitere.get("keine_teilnahme") else self._teilnehmend_noch_dq
                ziel.append(_start_name(weitere))

    def _weitere_starts_disqualifiziert(self, teilnehmer_ids: list[int], dq: str | None) -> None:
        """PO3 (neue PO 13, Marco 15.12.2026): setze_ergebnis_status hat weitere Starts desselben
        Hundes mit disqualifiziert. Ihre Zeilen zeigen das sofort als gespeichert (eigene Commits
        ändern data_version nicht, es folgt also kein Neuaufbau); ungespeicherte Punkte dieser
        Zeilen verfallen wie bei jeder Disqualifikation. Eine spätere Zeile desselben Hundes
        nimmt die DQ beim Weiterspeichern so nicht wieder zurück."""
        for tid in teilnehmer_ids:
            zeile = self.zeile_von(tid)
            if zeile is None:
                continue
            dq_geladen, abbruch_geladen = self._status_geladen_je_zeile[zeile]
            dq_angezeigt = self._status_boxen_je_zeile[zeile][0].grund()
            self._status_geladen_je_zeile[zeile] = (dq, abbruch_geladen)
            if dq_angezeigt is not None and dq_angezeigt != dq_geladen:
                # Noch ungespeicherte eigene Disqualifikation dieser (späteren) Zeile: bleibt stehen,
                # die Zeile speichert sie gleich selbst (und gibt ihren Grund an die übrigen Starts weiter).
                self._status_umgeschaltet(zeile)
                continue
            if dq_angezeigt is None and dq_geladen is not None:
                # Noch ungespeicherte Rücknahme dieser Zeile: bleibt stehen (Verifikation 15.12.2026,
                # B2); die Zeile gilt als ungespeichert und nimmt die DQ beim Speichern selbst zurück.
                self._status_umgeschaltet(zeile)
                continue
            if dq_angezeigt is None:
                # Nur wer bisher nicht als disqualifiziert dastand, kommt in den Hinweis.
                self._auch_disqualifiziert.append(_start_name(self._teilnehmer_je_zeile[zeile]))
            # Der eben mit disqualifizierte Start hat den Grund des auslösenden Starts; die Zeile zeigt ihn.
            self._po3_ueberschrieben.append((zeile, dq_angezeigt, {
                disziplin: (suche_feld.text(), anzeige_feld.text())
                for disziplin, (suche_feld, anzeige_feld) in self._boxen_je_zeile[zeile].items()
            }))
            with self._intern():
                self._status_boxen_je_zeile[zeile][0].setGrund(dq)
            self._status_umgeschaltet(zeile)

    def _punkte_der_zeile_speichern(
        self, row: int, t: dict, gesammelt: bool, gespeicherte_zeilen: set[int], fehler: list[str]
    ) -> None:
        name = f"{t['nachname']}, {t['vorname']}"
        geladen = self._geladen_je_zeile[row]
        for disziplin, (suche_feld, anzeige_feld) in self._boxen_je_zeile[row].items():
            suche_wert, anzeige_wert = self._feldwert(suche_feld), self._feldwert(anzeige_feld)
            if (suche_wert, anzeige_wert) == geladen[disziplin]:
                continue  # unverändert - nichts zu tun

            if suche_wert is None and anzeige_wert is None:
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
            eingabe_fehler = pruefe_ergebnis_eingabe(suche_wert, anzeige_wert)
            if eingabe_fehler is not None:
                fehler.append(f"{name} – {disziplin}: {eingabe_fehler}")
                continue
            zu_hoch = [
                f"{teil} höchstens {maximum} Punkte (eingegeben: {wert})"
                for teil, wert, maximum in (
                    ("Suche", suche_wert, SUCHE_MAX), ("Anzeige", anzeige_wert, ANZEIGE_MAX)
                )
                if wert > maximum
            ]
            if zu_hoch:
                self._zu_hoch_beim_speichern = True
                fehler.append(f"{name} – {disziplin}: " + ", ".join(zu_hoch))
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
        meldungen: bool, dq_meldung: bool = True,
    ) -> None:
        """Statuszeile und Meldungen nach alle_speichern; ohne `meldungen` nur ins
        Absturzprotokoll."""
        # Im Sammelmodus sind die PO3-Listen nach einem Fehler leer (_sammelspeichern_zuruecknehmen).
        po3_saetze = self._po3_hinweise()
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
            if po3_saetze and dq_meldung:
                # Bereits gespeicherte Zeilen: ihr Übertrag bzw. ihre Rücknahme gilt (Verifikation A1/B4).
                einleitung += "\n\nZur Disqualifikation (gespeicherte Zeilen):\n" + "\n\n".join(po3_saetze)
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
        elif not fehler:
            self.status_label.setText("Keine Änderungen zu speichern.")
        if self._verworfen_meldung is not None:
            # N8 (Verifikation B14): beim Speichern mit offenem Feld ging die Meldung sonst unter.
            self.status_label.setText(f"{self._verworfen_meldung} {self.status_label.text()}")
        if po3_saetze:
            self.status_label.setText(" ".join([self.status_label.text(), *po3_saetze]))
        # B4 (UX-Test 12/2026): Der Übertrag einer DQ (und A1: weiter disqualifizierte Starts nach einer
        # Rücknahme) stand nur in der Statuszeile und ging neben einer Fehlermeldung unter - jetzt auch als
        # Meldung, bei Eingabefehlern im selben Fenster wie diese.
        po3_meldung = "\n\n".join(po3_saetze) if (meldungen and dq_meldung and db_fehler is None) else ""

        if fehler and db_fehler is None:
            text = ("Folgende Zeilen konnten nicht gespeichert werden (übrige wurden gespeichert):\n\n"
                    + "\n".join(fehler))
            if self._zu_hoch_beim_speichern:
                # B9e (UX-Test 12/2026): Ein unmöglicher Wert steht meist schon so auf dem Richterzettel.
                text += "\n\n" + _ZU_HOCH_HINWEIS
            if po3_meldung:
                text += "\n\nZur Disqualifikation:\n" + po3_meldung
                po3_meldung = ""
            if meldungen:
                QMessageBox.warning(self, "Nicht alle Ergebnisse gespeichert", text)
            else:
                meldung_protokollieren(
                    "Speichern beim Sitzungsende",
                    f"{len(fehler)} Eingabe(n) nicht speicherbar (unvollständig oder zu hoch); "
                    "sie stehen weiter in der Tabelle.",
                )
        if po3_meldung:
            QMessageBox.information(self, "Disqualifikation", po3_meldung)

    def _po3_hinweise(self) -> list[str]:
        """Sätze zur PO3 nach dem Speichern (Statuszeile und Meldung): mit disqualifizierte Starts und Starts,
        die nach einer Rücknahme disqualifiziert bleiben (A1, wie im Web)."""
        saetze = []
        if self._auch_disqualifiziert:
            # PO3: Die DQ gilt ab der neuen PO für alle Starts des Hundes.
            saetze.append("Auch disqualifiziert (gleicher Hund): "
                          + ", ".join(dict.fromkeys(self._auch_disqualifiziert)) + ".")
        if self._teilnehmend_noch_dq:
            saetze.append("Weiter disqualifiziert (gleicher Hund): "
                          + ", ".join(dict.fromkeys(self._teilnehmend_noch_dq))
                          + ". Die Rücknahme gilt nur für diesen Start; bei Bedarf dort einzeln zurücknehmen.")
        if self._zurueckgezogen_noch_dq:
            saetze.append("Weiter disqualifiziert (zurückgezogene Meldung desselben Hundes): "
                          + ", ".join(dict.fromkeys(self._zurueckgezogen_noch_dq))
                          + ". Bei Bedarf „Keine Teilnahme“ aufheben und dort zurücknehmen.")
        return saetze
