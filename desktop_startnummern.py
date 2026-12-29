"""
Texte rund um Startnummern und ihre Bereiche (UX-Test 25.12.2026): Was kommt beim Vergeben heraus, welche schon
vergebenen Nummern passen nicht zu den Bereichen, und warum springen die Nummern. Gemeinsam für die Vergabe
(desktop_import_meldungen.py) und die Veranstaltungsdaten (desktop_dialoge_termin.py). Nur Text, keine Fenster.
Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

from collections.abc import Iterable

from db import (
    ALLE_PRUEFUNGEN,
    get_veranstaltung,
    list_teilnehmer,
    pruefung_nach_kuerzel,
    pruefungs_kuerzel,
    startnummer_bereiche,
    teilnehmer_ohne_startnummer,
    vergebene_startnummern,
)

Bereiche = dict[str, tuple[int, int]]

#: Warum nach Nr. 9 die 61 kommt
NUMMERN_SPRINGEN = "Jede Prüfung hat ihren eigenen Nummernblock, deshalb springen die Nummern."


def _bezeichnung(kuerzel: str) -> str:
    pruefung = pruefung_nach_kuerzel(kuerzel)
    return pruefung.bezeichnung if pruefung is not None else kuerzel


def vergebene_nummern(conn) -> list[tuple[str, int]]:
    """(Prüfungskürzel, Startnummer) aller Teilnehmenden mit Nummer, nach Nummer sortiert."""
    return sorted(((pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"]), t["startnummer"])
                   for t in list_teilnehmer(conn, nur_teilnehmende=True) if t["startnummer"] is not None),
                  key=lambda eintrag: eintrag[1])


def ausserhalb_satz(nummern: Iterable[tuple[str, int]], bereiche: Bereiche) -> str:
    """Satz mit Beispiel, wenn schon vergebene Nummern nicht zum Bereich ihrer Prüfung passen; sonst ""."""
    fremd = [(kuerzel, nummer) for kuerzel, nummer in nummern
             if kuerzel in bereiche and not bereiche[kuerzel][0] <= nummer <= bereiche[kuerzel][1]]
    if not fremd:
        return ""
    kuerzel, nummer = fremd[0]
    von, bis = bereiche[kuerzel]
    beispiel = f"Nr. {nummer} ({_bezeichnung(kuerzel)} hat {von} bis {bis})"
    if len(fremd) == 1:
        satz = f"Eine schon vergebene Nummer passt nicht zu ihrer Prüfung und bleibt trotzdem so: {beispiel}."
    else:
        satz = (f"{len(fremd)} schon vergebene Nummern passen nicht zu ihrer Prüfung und bleiben trotzdem so, z. B. "
                f"{beispiel}.")
    return (f"{satz} Sollen alle Nummern zu ihrer Prüfung passen, nimm unter „Teilnehmer“ erst „Weitere Aktionen“ → "
            "„Alle Startnummern zurücksetzen…“ und vergib sie dann neu.")


def _nummern_text(nummern: list[int]) -> str:
    """[61, 62, 63, 66] -> „61 bis 63, 66“"""
    gruppen: list[list[int]] = []
    for nummer in nummern:
        if gruppen and nummer == gruppen[-1][-1] + 1:
            gruppen[-1].append(nummer)
        else:
            gruppen.append([nummer])
    return ", ".join(f"{g[0]} bis {g[-1]}" if len(g) > 2 else ", ".join(map(str, g)) for g in gruppen)


def vergeben_satz(nummern: Iterable[int]) -> str:
    """Nach einem abgebrochenen Vorgang, der vorher Nummern vergeben hat: Sie bleiben, und wie es zurück geht."""
    nummern = sorted(nummern)
    vorne, _komma, hinten = _nummern_text(nummern).rpartition(", ")
    return (f"Die {'Startnummer' if len(nummern) == 1 else 'Startnummern'} {f'{vorne} und {hinten}' if vorne else hinten} "
            f"{'ist' if len(nummern) == 1 else 'sind'} vergeben, zurück geht es unter „Teilnehmer“ mit „Rückgängig“.")


def neue_nummern(conn, pruefung: str | None = None, bereiche: Bereiche | None = None) -> dict[str, list[int]]:
    """Welche Nummern db.fehlende_startnummern_vergeben je Prüfung vergeben würde, ohne etwas zu ändern: die
    kleinsten freien im Bereich. Prüfungen ohne Bereich oder ohne freie Nummer fehlen."""
    bereiche, vergeben = bereiche or startnummer_bereiche(get_veranstaltung(conn)), vergebene_startnummern(conn)
    offen: dict[str, int] = {}
    for t in teilnehmer_ohne_startnummer(conn, pruefung):
        kuerzel = pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"])
        offen[kuerzel] = offen.get(kuerzel, 0) + 1
    ergebnis = {}
    for p in ALLE_PRUEFUNGEN:
        if p.kuerzel in offen and p.kuerzel in bereiche:
            von, bis = bereiche[p.kuerzel]
            frei = [n for n in range(von, bis + 1) if n not in vergeben][:offen[p.kuerzel]]
            if frei:
                ergebnis[p.kuerzel] = frei
    return ergebnis


def vergabe_hinweis(conn, pruefung: str | None = None, bereiche: Bereiche | None = None) -> str:
    """Satz zu alten Nummern außerhalb ihres Bereichs, wenn eine der Prüfungen betroffen ist, die jetzt neue Nummern bekämen; sonst
    "". Gezählt werden dann alle solchen Nummern wie in bereiche_vorschau (UX-Test 27.12.2026: erst 4, im nächsten Fenster eine)."""
    bereiche = bereiche or startnummer_bereiche(get_veranstaltung(conn))
    neu, alle = neue_nummern(conn, pruefung, bereiche), vergebene_nummern(conn)
    betroffen = [e for e in alle if e[0] in neu]
    return ausserhalb_satz(betroffen if pruefung else alle, bereiche) if ausserhalb_satz(betroffen, bereiche) else ""


def nummern_zeilen(neu: dict[str, list[int]]) -> str:
    """„Trümmerfeld LK 1: 61 bis 63“ je Prüfung"""
    return "\n".join(f"{_bezeichnung(kuerzel)}: {_nummern_text(nummern)}" for kuerzel, nummern in neu.items())


def vergabe_vorschau(conn, pruefung: str | None = None, zusatz: str = "") -> str:
    """Text der Rückfrage vor dem Vergeben: neue Nummern je Prüfung, warum sie springen, was nicht dazu passt, dann
    `zusatz`. "" = es gibt keine Nummer zu vergeben."""
    neu = neue_nummern(conn, pruefung)
    if not neu:
        return ""
    hinweis = vergabe_hinweis(conn, pruefung)
    absaetze = [f"Diese Startnummern werden vergeben:\n{nummern_zeilen(neu)}", _leer_ausgehen_satz(conn, neu, pruefung),
                NUMMERN_SPRINGEN if len(neu) > 1 or hinweis else "", hinweis, zusatz, "Jetzt vergeben?"]
    return "\n\n".join(a for a in absaetze if a)


def _leer_ausgehen_satz(conn, neu: dict[str, list[int]], pruefung: str | None) -> str:
    """Wie viele Starts trotz Vergabe ohne Nummer bleiben, weil ihr Bereich nicht reicht oder fehlt; sonst ""."""
    leer: dict[str, int] = {}
    for t in teilnehmer_ohne_startnummer(conn, pruefung):
        kuerzel = pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"])
        leer[kuerzel] = leer.get(kuerzel, 0) + 1
    leer = {k: n - len(neu.get(k, ())) for k, n in leer.items() if n > len(neu.get(k, ()))}
    if not leer:
        return ""
    zahl = sum(leer.values())
    bereiche = startnummer_bereiche(get_veranstaltung(conn))
    gruende = "\n".join(f"{_bezeichnung(k)}: {n}, " + ("der Bereich reicht nicht" if k in bereiche else "kein Bereich")
                        for k, n in leer.items())
    return f"{zahl} {'Start bekommt' if zahl == 1 else 'Starts bekommen'} keine Nummer:\n{gruende}"


def bereiche_vorschau(bereiche: Bereiche, nummern: Iterable[tuple[str, int]]) -> str:
    """Text vor dem Übernehmen von „Bereiche automatisch festlegen“; `nummern` wie aus vergebene_nummern(). Die Liste
    hat bis zu zwölf Zeilen und steht deshalb zuletzt, sonst wäre der Hinweis bei „Sehr groß“ erst nach dem Rollen zu
    sehen."""
    zeilen = "\n".join(f"{_bezeichnung(kuerzel)}: {von} bis {bis}" for kuerzel, (von, bis) in bereiche.items())
    absaetze = [ausserhalb_satz(nummern, bereiche), NUMMERN_SPRINGEN if len(bereiche) > 1 else "",
                f"So werden die Startnummern aufgeteilt:\n{zeilen}"]
    return "\n\n".join(a for a in absaetze if a)
