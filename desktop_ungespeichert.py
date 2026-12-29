"""
Noch nicht gespeicherte Ergebnisse vor Vorgängen, die nur den gespeicherten Stand ausgeben: Hochladen, Sichern,
Drucken (seit 24.12.2026; der UX-Test fand Sicherungen und Ausdrucke, in denen Eingaben ohne Hinweis fehlten).
Die Rückfrage selbst stellt das Hauptfenster (HauptFenster._ungespeicherte_ergebnisse_klaeren).
Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

from typing import NamedTuple


class Vorgang(NamedTuple):
    """Texte der Rückfrage. Ohne Speichern geht dabei nichts verloren, die Änderungen bleiben in der Tabelle."""

    knopf: str  # zweiter Knopf neben „Speichern“ und „Abbrechen“
    speichern: str  # was „Speichern“ außer dem Speichern tut
    ohne: str  # was der zweite Knopf tut
    fehlen: str  # wo die Änderungen dann fehlen
    trotzdem: str | None  # Frage, wenn nur eine abgelehnte Eingabe („45,“) offen ist; None: nach ihr nicht fragen
    zudem: str = ""  # was dann noch fehlt (desktop_rangliste.ergebnisliste_klaeren), damit kein zweites Fenster fragt


VEROEFFENTLICHEN = Vorgang("Ohne diese Änderungen veröffentlichen", "veröffentlicht sie mit",
                           "lädt nur den gespeicherten Stand hoch", "werden nicht mit veröffentlicht", None)
SICHERN = Vorgang("Ohne diese Änderungen sichern", "sichert sie mit", "sichert nur den gespeicherten Stand",
                  "fehlen in der Sicherung", "Ohne diese Eingabe sichern")
ERSTELLEN = Vorgang("Ohne diese Änderungen erstellen", "erstellt den Ausdruck damit",
                    "druckt nur den gespeicherten Stand", "fehlen im Ausdruck", "Ohne diese Eingabe erstellen")


def ergebnisse_klaeren(ansicht, vorgang: Vorgang, teilnehmer_id: int | None = None) -> bool:
    """Vor `vorgang` fragen, wenn unter „Ergebnisse eintragen“ etwas offen ist; mit `teilnehmer_id` nur, wenn es
    diesen Start betrifft. False = abbrechen. Ohne Hauptfenster (Startbildschirm, einzelne Ansicht) nichts zu fragen."""
    fenster = ansicht.window()
    klaeren = getattr(fenster, "_ungespeicherte_ergebnisse_klaeren", None)
    if klaeren is None or (teilnehmer_id is not None and not fenster.ergebnis_tab.offen_bei(teilnehmer_id)):
        return True
    return klaeren(vorgang.trotzdem or "Trotzdem fortfahren", vorgang=vorgang)


def eingaben_offen(ansicht) -> bool:
    """Würde ergebnisse_klaeren jetzt fragen?"""
    ergebnis_tab = getattr(ansicht.window(), "ergebnis_tab", None)
    return ergebnis_tab is not None and bool(
        ergebnis_tab.hat_ungespeicherte_aenderungen() or ergebnis_tab.abgelehnte_eingabe())


def ungespeichert_text(ergebnis_tab, wo: str = "hier") -> str:
    """„2 Ergebnisse sind noch nicht gespeichert und fehlen hier.“ oder "", wenn alles gespeichert ist."""
    anzahl = ergebnis_tab.anzahl_ungespeichert() if ergebnis_tab is not None else 0
    if not anzahl:
        return ""
    if anzahl == 1:
        return f"1 Ergebnis ist noch nicht gespeichert und fehlt {wo}."
    return f"{anzahl} Ergebnisse sind noch nicht gespeichert und fehlen {wo}."


def fehlt_text(ansicht, wo: str) -> str:
    """Wie ungespeichert_text, dazu eine abgelehnte Eingabe; für die Meldung nach dem Vorgang."""
    ergebnis_tab = getattr(ansicht.window(), "ergebnis_tab", None)
    if ergebnis_tab is None:
        return ""
    abgelehnt = ergebnis_tab.abgelehnte_eingabe()
    return "\n".join(teil for teil in (ungespeichert_text(ergebnis_tab, wo), abgelehnt) if teil)


def ergebnisse_speichern(ergebnis_tab) -> None:
    """Drückt den Knopf in „Ergebnisse eintragen“, samt dessen Rückfragen und Meldungen; vorher gleicht die
    Ansicht ihre Tabelle mit inzwischen geänderten Meldungen ab."""
    if ergebnis_tab.vor_dem_speichern_abgleichen():
        ergebnis_tab.speichern_btn.click()
