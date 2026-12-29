"""
Meldungen und Abläufe rund um Importe der Desktop-Oberfläche (seit 11.11.2026 aus
desktop_teilnehmer.py ausgelagert, Code unverändert): Abschlussmeldungen nach CSV-, OMA-,
Formular- und Termin-Import, Rückfrage zur Startnummernvergabe, Datenbankfehler beim Import.
Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

import sqlite3
import unicodedata

from PySide6.QtCore import (
    QRect,
    Qt,
)
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMessageBox,
)

from db import (
    MAX_HUNDE_JE_HUNDEFUEHRER,
    chip_schluessel,
    chip_ziffern_falsch,
    dq_hinweis_zeilen,
    get_veranstaltung,
    gleicher_hund,
    hund_schluessel,
    hund_und_hundefuehrer_text,
    hunde_gruppieren,
    hunde_in_mehreren_pruefungen,
    hunde_mit_mehreren_hundefuehrern,
    hundefuehrer_mit_zu_vielen_hunden,
    leistungsklasse_label,
    list_teilnehmer,
    fehlende_startnummern_vergeben,
    neue_po_gilt_fuer_veranstaltung,
    teilnehmer_ohne_startnummer,
    pruefung_nach_kuerzel,
    pruefungs_kuerzel,
    startnummer_bereiche,
    StartnummernVergabe,
)
from db_import import (
    DK_UND_ED_RAT,
    LISTEN_ENDUNGEN,
    importiere_teilnehmer_aus_csv,
    rat_bei_ablehnung,
)
from desktop_dialoge_basis import RollMeldung
from desktop_gemeinsam import (
    _wartecursor,
    _klartext_fehler,
    _db_fehler_anzeigen,
    _import_ordner_merken,
    _import_startordner,
    _ausfuehren,
)
from desktop_startnummern import vergabe_hinweis, vergabe_vorschau


def _pruefung_bezeichnung(kuerzel: str) -> str:
    """Bezeichnung einer Prüfung wie im Filter „Prüfung“ (seit N5 überall dieselbe)."""
    pruefung = pruefung_nach_kuerzel(kuerzel)
    return pruefung.bezeichnung if pruefung is not None else kuerzel


def _person_schluessel(t: dict) -> tuple[str, str]:
    """Hundeführer wie in db.hundefuehrer_mit_zu_vielen_hunden (ohne Groß-/Kleinschreibung, Leerraum, Unicode)."""
    return tuple(" ".join(unicodedata.normalize("NFC", t.get(feld) or "").split()).casefold()
                 for feld in ("nachname", "vorname"))


def _hunde_regel(neue_po: bool) -> str:
    return ("je Hund ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen, keine Mischung" if neue_po
            else "jeder Hund startet nur in einer Prüfung")


def _mehrfach_starts(teilnehmer: list[dict], gruppen: list[list[dict]] | None = None,
                     ) -> tuple[dict[int, str], dict[int, str]]:
    """UX-Test 12/2026 (A11, Marco 16.12.2026): Tooltips für das Info-Symbol in der Teilnehmerliste als
    ({Teilnehmer-ID: Text} für Hunde mit mehreren Starts, {Teilnehmer-ID: Text} für Hundeführer mit mehreren
    Hunden). Hunde erkennt hunde_gruppieren wie überall (Kennzeichnung, sonst Hundeführer + Rufname); `gruppen`
    ist dessen Ergebnis, falls schon berechnet. Übergeben werden die teilnehmenden Teilnehmer. Kein Urteil, ob das
    erlaubt ist - das zeigt das Warndreieck (_hunde_verstoesse)."""
    if gruppen is None:
        gruppen = hunde_gruppieren(teilnehmer)

    def start(t: dict) -> str:
        nummer = f" (Start-Nr. {t['startnummer']})" if t.get("startnummer") is not None else ""
        return leistungsklasse_label(t) + nummer

    hund: dict[int, str] = {}
    hunde_je_person: dict[tuple[str, str], list[list[dict]]] = {}
    for gruppe in gruppen:
        if len(gruppe) > 1:
            for t in gruppe:
                hund[t["id"]] = ("Derselbe Hund startet auch in "
                                 + ", ".join(start(andere) for andere in gruppe if andere is not t) + ".")
        for person in dict.fromkeys(_person_schluessel(t) for t in gruppe):
            hunde_je_person.setdefault(person, []).append(gruppe)
    fuehrer: dict[int, str] = {}
    for person, hunde in hunde_je_person.items():
        if len(hunde) < 2:
            continue
        namen = ", ".join(next((" ".join((t.get("rufname_hund") or "").split()) for t in g
                                if (t.get("rufname_hund") or "").strip()), "ohne Rufname") for g in hunde)
        # Eine Hundegruppe kann Meldungen mehrerer Hundeführer enthalten (gleicher Chip) - Name und Zeilen nur
        # von dieser Person (Verifikation 16.12.2026).
        eigene = [t for g in hunde for t in g if _person_schluessel(t) == person]
        erste = eigene[0]
        text = (f"{(erste.get('vorname') or '').strip()} {(erste.get('nachname') or '').strip()} führt "
                f"{len(hunde)} Hunde: {namen}.")
        for t in eigene:
            fuehrer[t["id"]] = text
    return hund, fuehrer


def _hunde_verstoesse(teilnehmer: list[dict], neue_po: bool,
                      gruppen: list[list[dict]] | None = None) -> tuple[dict[int, str], dict[int, str]]:
    """Funktionstest 16.12.2026 (V1): welche Meldungen der Hinweis unter der Teilnehmerliste (db.hunde_hinweis)
    meint, als ({Teilnehmer-ID: Grund} zu oft gemeldeter Hunde, {Teilnehmer-ID: Grund} der Hundeführer mit mehr als
    MAX_HUNDE_JE_HUNDEFUEHRER Hunden). Dieselben Regeln wie dort: hunde_gruppieren erkennt die Hunde,
    hunde_in_mehreren_pruefungen bzw. hundefuehrer_mit_zu_vielen_hunden urteilen je Hund bzw. je Hundeführer.
    Übergeben werden die teilnehmenden Teilnehmer; `gruppen` ist hunde_gruppieren(teilnehmer), falls schon berechnet."""
    hund: dict[int, str] = {}
    for gruppe in (hunde_gruppieren(teilnehmer) if gruppen is None else gruppen):
        if not hunde_in_mehreren_pruefungen(gruppe, neue_po):
            continue
        pruefungen = [leistungsklasse_label(t) for t in gruppe]
        doppelt = " – dieselbe Prüfung mehrfach" if len(set(pruefungen)) < len(pruefungen) else ""
        grund = (f"Prüfungsordnung: {_hunde_regel(neue_po)}. Dieser Hund ist {len(gruppe)}-mal gemeldet: "
                 f"{', '.join(pruefungen)}{doppelt}.")
        for t in gruppe:
            hund[t["id"]] = grund
    fuehrer: dict[int, str] = {}
    je_person: dict[tuple[str, str], list[dict]] = {}
    for t in teilnehmer:
        je_person.setdefault(_person_schluessel(t), []).append(t)
    for meldungen in je_person.values():
        zu_viele = hundefuehrer_mit_zu_vielen_hunden(meldungen)
        if zu_viele:
            name, anzahl = zu_viele[0]
            grund = (f"Prüfungsordnung: höchstens {MAX_HUNDE_JE_HUNDEFUEHRER} Hunde je Hundeführer. "
                     f"{name} ist mit {anzahl} Hunden gemeldet.")
            for t in meldungen:
                fuehrer[t["id"]] = grund
    return hund, fuehrer


def _hundefuehrer_verstoesse(teilnehmer: list[dict], neue_po: bool) -> dict[int, str]:
    """{Teilnehmer-ID: Grund} der Hunde, die bei mehreren Hundeführern gemeldet sind (neue PO 6.1, Marco 23.12.2026);
    leer nach alter PO. Eigene Funktion neben _hunde_verstoesse, weil diese Hunde nicht zu oft gemeldet sein müssen."""
    if not neue_po:
        return {}
    return {t["id"]: "Prüfungsordnung: Ein Hund darf an einem Prüfungstag nur von einem Hundeführer vorgeführt werden. "
                     f"Mit mehreren gemeldet: {hund_und_hundefuehrer_text(gruppe)}."
            for gruppe in hunde_mit_mehreren_hundefuehrern(teilnehmer) for t in gruppe}


class _HundeIndex:
    """Lasttest 12/2026 (L1): Meldungen einmal nach Kennzeichnung (chip_schluessel) und Hundeführer + Rufname
    (hund_schluessel) nachschlagbar, statt jede neue Meldung mit allen vorhandenen zu vergleichen. Liefert dieselben
    Meldungen wie eine Schleife mit gleicher_hund bzw. gleichem hund_schluessel, in der Reihenfolge der Liste."""

    def __init__(self, meldungen: list[dict]):
        self.merkmale = {id(t): (chip_schluessel(t), hund_schluessel(t)) for t in meldungen}
        self._position = {id(t): i for i, t in enumerate(meldungen)}
        self._je_chip: dict[str, list[dict]] = {}
        self._je_name: dict[tuple, list[dict]] = {}
        self._je_name_ohne_chip: dict[tuple, list[dict]] = {}
        for t in meldungen:
            chip, name = self.merkmale[id(t)]
            if chip:
                self._je_chip.setdefault(chip, []).append(t)
            if name is not None:
                self._je_name.setdefault(name, []).append(t)
                if not chip:
                    self._je_name_ohne_chip.setdefault(name, []).append(t)

    @staticmethod
    def _merkmale_von(t: dict) -> tuple:
        return chip_schluessel(t), hund_schluessel(t)

    def gleicher_hund(self, t: dict) -> list[dict]:
        """Die Meldungen, für die gleicher_hund(t, meldung) gilt (Kennzeichnung bei beiden entscheidet allein, sonst
        Hundeführer + Rufname), in Listenreihenfolge."""
        chip, name = self.merkmale.get(id(t)) or self._merkmale_von(t)
        if chip:
            treffer = list(self._je_chip.get(chip, ()))
            if name is not None:
                treffer += self._je_name_ohne_chip.get(name, ())
        elif name is not None:
            treffer = list(self._je_name.get(name, ()))
        else:
            return []
        return sorted(treffer, key=lambda m: self._position[id(m)])

    def gleicher_name(self, t: dict) -> list[dict]:
        """Die Meldungen mit demselben hund_schluessel (Hundeführer + Rufname) wie t, in Listenreihenfolge."""
        _chip, name = self.merkmale.get(id(t)) or self._merkmale_von(t)
        return list(self._je_name.get(name, ())) if name is not None else []


def _hunde_hinweise_nach_import(conn, importiert: int) -> list[tuple[str, list[str]]]:
    """Funktionstest 16.12.2026 (V2, V3): Abschnitte für die Abschlussmeldung eines Imports - neue Meldungen eines
    schon gemeldeten Hundes (mögliche Ummeldung oder doppelte Meldung) und neue Verstöße gegen die Regeln des
    Hinweises unter der Teilnehmerliste. Die neuen Meldungen sind die `importiert` zuletzt angelegten (höchste IDs:
    der Import legt nur neue Teilnehmer an). Ein Lesefehler lässt nur die Hinweise weg."""
    if conn is None or not importiert:
        return []
    try:
        alle = list_teilnehmer(conn)
        neue_po = neue_po_gilt_fuer_veranstaltung(conn)
    except sqlite3.Error:
        return []
    neue_ids = set(sorted(t["id"] for t in alle)[-importiert:])
    teilnehmend = [t for t in alle if not t.get("keine_teilnahme")]
    neue = [t for t in teilnehmend if t["id"] in neue_ids]
    alte = [t for t in teilnehmend if t["id"] not in neue_ids]

    def hund(t):
        return f"{t['rufname_hund']} ({t['vorname']} {t['nachname']})"

    # L1: einmal nachschlagbar statt jede neue mit allen vorhandenen Meldungen zu vergleichen (vorher quadratisch).
    alte_index = _HundeIndex(alte)
    alle_index = _HundeIndex(teilnehmend)
    schon_gemeldet, ummeldung_ids = [], set()
    for t in neue:
        kuerzel = pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"])
        for alt in alte_index.gleicher_hund(t):
            gleiche_pruefung = pruefungs_kuerzel(alt["art"], alt["stufe"], alt["disziplin"]) == kuerzel
            andere_lk = alt["art"] == t["art"] and (alt["disziplin"] or None) == (t["disziplin"] or None)
            if gleiche_pruefung or andere_lk:
                schon_gemeldet.append(f"{hund(t)}: neu {leistungsklasse_label(t)}, schon gemeldet in "
                                      f"{leistungsklasse_label(alt)}")
                ummeldung_ids.add(t["id"])
                break
    # Marco 16.12.2026: Ein neuer Hund mit Namen und Hundeführer eines schon gemeldeten, aber anderer Chip-Nr. wird
    # als eigener Hund angelegt - die Meldung nennt ihn, damit ein Tippfehler im Chip auffällt.
    gleicher_name = []
    for t in neue:
        andere = [alt for alt in alle_index.gleicher_name(t) if alt["id"] != t["id"] and not gleicher_hund(t, alt)]
        if andere:
            gleicher_name.append(f"{hund(t)}, Chip {(t.get('chip_nr') or '').strip()}: auch gemeldet mit Chip "
                                 f"{(andere[0].get('chip_nr') or '').strip()} ({leistungsklasse_label(andere[0])})")
    hund_verstoesse, _fuehrer = _hunde_verstoesse(teilnehmend, neue_po)
    zu_oft = []
    for gruppe in hunde_gruppieren(teilnehmend):
        neu_in_gruppe = {t["id"] for t in gruppe} & neue_ids
        if neu_in_gruppe and not neu_in_gruppe <= ummeldung_ids and gruppe[0]["id"] in hund_verstoesse:
            rufname, fuehrer, _n = hunde_in_mehreren_pruefungen(gruppe, neue_po)[0]
            zu_oft.append(f"{rufname} ({fuehrer}): {', '.join(leistungsklasse_label(t) for t in gruppe)}")
    je_person: dict[tuple[str, str], list[dict]] = {}
    for t in teilnehmend:
        je_person.setdefault(_person_schluessel(t), []).append(t)
    zu_viele_hunde = [
        f"{name}: {anzahl} Hunde"
        for meldungen in je_person.values() if any(t["id"] in neue_ids for t in meldungen)
        for name, anzahl in hundefuehrer_mit_zu_vielen_hunden(meldungen)
    ]
    return [
        # Marco 16.12.2026: die alte Meldung bearbeiten statt löschen - „bezahlt“ bleibt. Erst die neue löschen,
        # sonst fragt der Dialog beim Ändern „Schon gemeldet“ (Verifikation 16.12.2026).
        ("Derselbe Hund war schon gemeldet – mögliche Ummeldung oder doppelte Meldung. Bei einer Ummeldung "
         "unter „Teilnehmer“ erst die neu eingelesene Meldung löschen, dann die alte auf die neue Prüfung "
         "ändern:",
         schon_gemeldet),
        ("Gleicher Hundename beim selben Hundeführer, aber andere Chip-Nr. – als eigener Hund angelegt "
         "(bitte die Chip-Nr. prüfen):", gleicher_name),
        (f"Öfter gemeldet als erlaubt ({_hunde_regel(neue_po)}):", zu_oft),
        (f"Mehr als {MAX_HUNDE_JE_HUNDEFUEHRER} Hunde je Hundeführer gemeldet:", zu_viele_hunde),
    ]


def _nennt_doppelmeldung(hunde_abschnitte: list[tuple[str, list[str]]]) -> bool:
    """Nennen die Abschnitte aus _hunde_hinweise_nach_import einen schon oder zu oft gemeldeten Hund?"""
    if not hunde_abschnitte:
        return False
    schon_gemeldet, _gleicher_name, zu_oft, _zu_viele_hunde = (e for _titel, e in hunde_abschnitte)
    return bool(schon_gemeldet or zu_oft)


def _termindaten_ansicht(parent):
    """Die Ansicht „Termindaten“ des Hauptfensters; None ohne Hauptfenster oder wenn sie gerade gesperrt ist."""
    rahmen = getattr(parent.window(), "rahmen", None) if parent is not None else None
    if rahmen is None or rahmen.ist_gesperrt("termindaten"):
        return None
    return rahmen.ansicht("termindaten")


def _bereiche_fehlen_melden(parent, titel: str, text: str) -> None:
    """Meldung, dass Startnummern-Bereiche fehlen, mit dem Weg dorthin als Knopf (UX-Test 24.12.2026: Sie nannte ihn
    nur und hatte allein „OK“)."""
    ansicht = _termindaten_ansicht(parent)
    if ansicht is None:
        QMessageBox.information(parent, titel, text)
        return
    box = QMessageBox(parent)
    box.setTextFormat(Qt.PlainText)
    box.setIcon(QMessageBox.Information)
    box.setWindowTitle(titel)
    box.setText(text)
    festlegen_btn = box.addButton("Startnummern-Bereiche festlegen…", QMessageBox.ActionRole)
    box.setEscapeButton(box.addButton(QMessageBox.Ok))
    box.setDefaultButton(festlegen_btn)
    _ausfuehren(box)
    if box.clickedButton() is festlegen_btn:
        ansicht.bereiche_bearbeiten()


def _loeschen_verlust(parent) -> str:
    """Wen das Vergeben endgültig löschen würde (TeilnehmerTab.loeschen_verlust_text). "" = niemanden, auch in
    „Meldungen einlesen“: Dort lässt das Vergeben „Löschen rückgängig“ stehen."""
    text = getattr(parent, "loeschen_verlust_text", None)
    return text("nach dem Vergeben") if text is not None else ""


def _fehlende_startnummern_vergeben_mit_meldung(
    parent, conn, pruefung: str | None = None, bezeichnung: str | None = None, *, verlust_geklaert: bool = False
) -> StartnummernVergabe | None:
    """UX-Test 02.10.2026, U1: Sammelvergabe (db.fehlende_startnummern_vergeben) mit
    verständlicher Abschlussmeldung - wer hat eine Nummer bekommen, wer nicht und warum.
    Mit `pruefung`/`bezeichnung` nur für diese Prüfung (Filter „Prüfung“, Marco 09.10.2026).
    Liefert die Vergabe (für „Rückgängig“ in der Ansicht „Teilnehmer“) oder None, wenn es keine gab.
    UX-Test 25.12.2026: Hat der Nutzer die Bereiche gerade erst festgelegt, geht die Vergabe danach weiter; gefragt
    wird dann vorher, ebenso, wenn alte Nummern nicht zu ihrem Bereich passen oder ein Gelöschter danach nicht mehr
    mit aktuellem Stand zurückzuholen wäre (Vorgabe dann „Abbrechen“). `verlust_geklaert`: Danach hat schon die Meldung
    nach dem Einlesen gefragt."""
    fragen = False
    verlust = "" if verlust_geklaert else _loeschen_verlust(parent)
    if not startnummer_bereiche(get_veranstaltung(conn)):
        _bereiche_fehlen_melden(
            parent, "Startnummern vergeben",
            "Leg zuerst fest, welche Nummern jede Prüfung bekommt, z. B. DK LK 1: 1 bis 20. Das nennt das Programm "
            "Startnummern-Bereiche. Sie stehen unter „Termindaten“ → „Veranstaltungsdaten bearbeiten…“.\n\n"
            "Danach werden die Startnummern vergeben.",
        )
        if not startnummer_bereiche(get_veranstaltung(conn)):
            return None
        fragen = True
    if (fragen or verlust or vergabe_hinweis(conn, pruefung)) and (vorschau := vergabe_vorschau(conn, pruefung, verlust)):
        frage = RollMeldung(parent, "Startnummern vergeben", vorschau, [("nein", "Abbrechen"), ("ja", "Vergeben")], abbruch="nein",
                            vorgabe="nein" if verlust else None)
        _ausfuehren(frage)
        if frage.gewaehlt != "ja":
            return None
    try:
        ergebnis = fehlende_startnummern_vergeben(conn, pruefung)
    except sqlite3.Error as exc:
        _db_fehler_anzeigen(parent, exc)
        return None

    def namen(liste):
        return [f"{t['vorname']} {t['nachname']} – {leistungsklasse_label(t)}" for t in liste]

    wo = f" in „{bezeichnung}“" if bezeichnung else ""
    _meldung_mit_listen(parent, "Startnummern vergeben", f"{len(ergebnis.vergeben)} Startnummer(n){wo} vergeben.", [
        ("Keine Nummer, weil für die Prüfung kein Bereich eingetragen ist:", namen(ergebnis.ohne_bereich)),
        ("Keine Nummer, weil der Bereich der Prüfung voll ist:", namen(ergebnis.bereich_voll)),
    ])
    return ergebnis


def _passt_ohne_rollen(parent, text: str) -> bool:
    """Bleibt eine QMessageBox mit diesem Text sicher unter der Bildschirmhöhe? Sie bricht je nach Schrift ab etwa
    60 Zeichen um; für Titel, Knöpfe und Ränder bleibt die halbe Höhe."""
    bildschirm = (parent.screen() if parent is not None else None) or QApplication.primaryScreen()
    metrik = QFontMetrics(QApplication.font())
    bereich = QRect(0, 0, 60 * metrik.averageCharWidth(), 1)
    return metrik.boundingRect(bereich, Qt.TextWordWrap, text).height() <= bildschirm.availableGeometry().height() / 2


def _meldungstext_voll(einleitung: str, abschnitte: list[tuple[str, list[str]]]) -> str:
    """Der Text einer _meldung_mit_listen-Meldung (leere Abschnitte entfallen)."""
    return einleitung + "".join(
        f"\n\n{ueberschrift}\n" + "\n".join(eintraege) for ueberschrift, eintraege in abschnitte if eintraege
    )


def _meldung_mit_listen(parent, titel: str, einleitung: str, abschnitte: list[tuple[str, list[str]]],
                        warnung: bool = False, kopieren: bool = False, ergaenzen: bool = False,
                        startnummern: str = "", erst_klaeren: bool = False) -> str:
    """Informationsmeldung aus `einleitung` und Abschnitten (Überschrift, Einträge); leere
    Abschnitte entfallen. UX-Test 03.11.2026, X10: `warnung` zeigt das Warnsymbol statt „i“, `kopieren` einen Knopf
    „Meldung kopieren und schließen“ - die Liste war nach „OK“ sonst nirgends mehr nachzulesen.
    UX-Test 24.12.2026: Langer Text rollt in einer RollMeldung und steht dort ganz (vorher höchstens 15 Einträge je
    Liste, der Rest unter „Details“, und bei mehreren Listen trotzdem höher als der Bildschirm).
    `ergaenzen`: dazu „Später“ und „Jetzt ergänzen…“. `startnummern` (UX-Test 25.12.2026, vorher eine zweite Meldung):
    Frage am Ende der Meldung, dazu „Später“ und „Startnummern vergeben…“; mit `erst_klaeren` ist „Später“ die
    Vorgabe. Liefert die Kennung des gewählten Knopfs: ok, kopieren, ergaenzen oder vergeben."""
    text = _meldungstext_voll(einleitung, abschnitte)
    if not (warnung or kopieren or startnummern) and _passt_ohne_rollen(parent, text):
        QMessageBox.information(parent, titel, text)
        return "ok"
    knoepfe = [("kopieren", "Meldung kopieren und schließen")] if kopieren else []
    if ergaenzen:
        knoepfe += [("ok", "Später"), ("ergaenzen", "Jetzt ergänzen…")]
    elif startnummern:
        knoepfe += [("ok", "Später"), ("vergeben", "Startnummern vergeben…")]
    else:
        knoepfe += [("ok", "OK")]
    meldung = RollMeldung(parent, titel, f"{text}\n\n{startnummern}" if startnummern else text, knoepfe, abbruch="ok",
                          warnung=warnung, vorgabe="ok" if startnummern and erst_klaeren else None)
    _ausfuehren(meldung)
    if meldung.gewaehlt == "kopieren":
        QApplication.clipboard().setText(text)
    return meldung.gewaehlt


#: UX-Test 03.11.2026, X10: was mit abgelehnten Meldungen zu tun ist (vorher fehlte der Rat).
_RAT_BEI_ABLEHNUNG = ("Abgelehnte Meldungen: beim Teilnehmer nachfragen und von Hand erfassen "
                      "(„Teilnehmer hinzufügen…“) oder korrigiert erneut einlesen – bereits "
                      "übernommene Meldungen werden dabei nicht doppelt angelegt. Ist die ganze "
                      "Datei betroffen, die Datei prüfen und erneut einlesen. Mit dem Kopier-Knopf "
                      "lässt sich alles z. B. in eine E-Mail einfügen; nachlesbar bleibt es "
                      "in „Meldungen einlesen“ unter „Letzter Import“.")


def _letzten_import_zeigen(parent, text: str) -> None:
    """UX-Test 2026-11, T2: Die Abschlussmeldung eines Imports bleibt in der Ansicht
    „Meldungen einlesen“ unter „Letzter Import“ nachlesbar - nach „OK“ (oder Enter) war die
    Ablehnungsliste sonst weg. Gilt auch für Importe aus der Ansicht „Teilnehmer“."""
    # Kein isinstance(parent, FormularImportTab): die Ansicht liegt in desktop_formular.py, das
    # dieses Modul importiert (sonst ein Importkreis).
    if hasattr(parent, "letzten_import_zeigen"):
        tab = parent
    else:
        tab = getattr(parent.window(), "formular_import_tab", None) if parent is not None else None
    if tab is not None:
        tab.letzten_import_zeigen(text)


def _anzahl(n: int, einzahl: str, mehrzahl: str) -> str:
    return f"{n} {einzahl if n == 1 else mehrzahl}"


def _import_einleitung(ergebnis, gelesen_einheit: tuple[str, str]) -> str:
    """UX-Test 12/2026 (B2, Marco 16.12.2026): erste Zeile „4 Formulare gelesen, 4 Meldungen angelegt.“ - vorher
    „… Teilnehmer importiert.“, das bei zwei Meldungen aus einem Formular und einer Ablehnung täuschte."""
    angelegt = _anzahl(ergebnis.importiert, "Meldung", "Meldungen") + " angelegt."
    gelesen = getattr(ergebnis, "gelesen", None)
    if gelesen is None:
        return angelegt[0].upper() + angelegt[1:]
    return f"{_anzahl(gelesen, *gelesen_einheit)} gelesen, {angelegt}"


def _neue_meldungen_text(conn, importiert: int) -> list[str]:
    """B2: die neu angelegten Meldungen je Hund, z. B. „Paul (Sven Sommer): Trümmer LK 2, Fläche LK 2“ - wer jetzt
    drin ist, stand vorher nicht in der Meldung. Die neuen sind die `importiert` zuletzt angelegten (höchste IDs,
    wie in _hunde_hinweise_nach_import). Ein Lesefehler lässt die Liste nur weg."""
    if conn is None or not importiert:
        return []
    try:
        alle = list_teilnehmer(conn)
    except sqlite3.Error:
        return []
    neue_ids = set(sorted(t["id"] for t in alle)[-importiert:])
    neue = sorted((t for t in alle if t["id"] in neue_ids), key=lambda t: t["id"])
    je_hund: dict[tuple, list[dict]] = {}
    for t in neue:
        schluessel = chip_schluessel(t) or hund_schluessel(t) or ("id", t["id"])
        je_hund.setdefault((_person_schluessel(t), schluessel), []).append(t)
    return [f"{gruppe[0]['rufname_hund']} ({gruppe[0]['vorname']} {gruppe[0]['nachname']}): "
            + ", ".join(leistungsklasse_label(t) for t in gruppe) for gruppe in je_hund.values()]


def _hundefuehrer_abschnitt(conn, importiert: int) -> tuple[str, list[str]]:
    """Neue PO 6.1 (Marco 23.12.2026): Hunde mit einer neu eingelesenen Meldung, die bei mehreren Hundeführern gemeldet
    sind, gesammelt für die Abschlussmeldung (nur Hinweis; neu = die `importiert` höchsten IDs wie oben)."""
    zeilen: list[str] = []
    if conn is not None and importiert:
        try:
            if neue_po_gilt_fuer_veranstaltung(conn):
                alle = list_teilnehmer(conn)
                neue_ids = set(sorted(t["id"] for t in alle)[-importiert:])
                zeilen = [
                    f"{hund_und_hundefuehrer_text(gruppe)}: "
                    + ", ".join(f"{leistungsklasse_label(t)} mit {t['vorname']} {t['nachname']}" for t in gruppe)
                    for gruppe in hunde_mit_mehreren_hundefuehrern([t for t in alle if not t.get("keine_teilnahme")])
                    if any(t["id"] in neue_ids for t in gruppe)]
        except sqlite3.Error:
            pass  # nur der Hinweis entfällt, der Import ist gespeichert
    return ("Derselbe Hund (gleiche Chip- oder Tätowiernummer) ist bei mehreren Hundeführern gemeldet. Nach der "
            "Prüfungsordnung darf ihn an einem Prüfungstag nur einer vorführen. Bitte klären:", zeilen)


def _dq_abschnitt(conn, importiert: int) -> tuple[str, list[str]]:
    """Marco 23.12.2026: neu eingelesene Starts eines schon disqualifizierten Hundes oder Hundeführers gesammelt in
    der Abschlussmeldung (nur Hinweis; neu = die `importiert` höchsten IDs wie oben)."""
    zeilen: list[str] = []
    if conn is not None and importiert:
        try:
            neue_ids = sorted(t["id"] for t in list_teilnehmer(conn))[-importiert:]
            zeilen = dq_hinweis_zeilen(conn, neue_ids)
        except sqlite3.Error:
            pass  # nur der Hinweis entfällt, der Import ist gespeichert
    return ("Hund oder Hundeführer ist schon disqualifiziert – die neuen Starts sind es nicht automatisch. Bitte "
            "prüfen und bei Bedarf unter „Ergebnisse eintragen“ disqualifizieren:", zeilen)


def _chip_hinweise(conn, importiert: int) -> list[str]:
    """Marco 24.12.2026 (Frage 71): neu eingelesene Chip-Nummern, die nicht 15 Ziffern haben, in einer Zeile (nur
    Hinweis; neu = die `importiert` höchsten IDs wie oben)."""
    if conn is None or not importiert:
        return []
    try:
        neue = sorted(list_teilnehmer(conn), key=lambda t: t["id"])[-importiert:]
    except sqlite3.Error:
        return []  # nur der Hinweis entfällt, der Import ist gespeichert
    hunde = list(dict.fromkeys(f"{t['rufname_hund']} ({t['vorname']} {t['nachname']})"
                               for t in neue if chip_ziffern_falsch(t["chip_nr"])))
    if not hunde:
        return []
    weitere = f" und {len(hunde) - 5} weitere" if len(hunde) > 5 else ""
    return [f"Die Chip-Nr. hat nicht 15 Ziffern, bitte prüfen (unter „Teilnehmer“ mit „Angaben prüfen“): "
            f"{', '.join(hunde[:5])}{weitere}"]


def _import_ergebnis_melden(parent, ergebnis, fehler_ueberschrift: str = "Zeile(n) übersprungen:",
                            conn=None, gelesen_einheit: tuple[str, str] = ("Zeile", "Zeilen"),
                            ergaenzen=None, vorher_ohne: set[int] | None = None) -> StartnummernVergabe | None:
    """Abschlussmeldung eines Imports, siehe _import_auswerten. Fehlt in Anmeldungen nur die Prüfung,
    bietet sie „Jetzt ergänzen…“ an: `ergaenzen(anmeldungen)` liefert die, die offen geblieben sind, und die IDs der
    angelegten Meldungen; `ergebnis` und „Letzter Import“ stimmen danach wieder.
    Fehlen Startnummern (_startnummern_nach_import_anbieten), fragt die letzte Meldung gleich danach. Liefert die
    Vergabe, wenn es eine gab."""
    conn = conn if conn is not None else getattr(parent, "conn", None)
    argumente = parent, ergebnis, fehler_ueberschrift, conn, gelesen_einheit
    einleitung, abschnitte, warnung, kopieren, doppelmeldung = _import_auswerten(*argumente)
    _letzten_import_zeigen(parent, _meldungstext_voll(einleitung, abschnitte))

    def startnummern() -> str:
        if conn is None or not ergebnis.importiert:
            return ""
        return _startnummern_nach_import_anbieten(parent, conn, vorher_ohne, doppelmeldung)

    offene = ergebnis.ohne_pruefung if ergaenzen is not None else []
    # Solange Anmeldungen zu ergänzen sind, nur die Frage danach; die nach den Nummern kommt am Schluss einmal. Wer mit
    # „Später“ oder „Meldung kopieren und schließen“ aufhört, sieht sie nicht mehr, deshalb steht der Weg hier schon.
    satz = _starts_ohne_nummer_satz(conn, vorher_ohne) if offene and conn is not None and ergebnis.importiert else ""
    klaeren = " Kläre zuerst, was oben zu doppelt gemeldeten Hunden steht." if doppelmeldung else ""
    zeilen = [f"{satz}{klaeren} Du vergibst sie {_VERGEBEN_UNTER}."] if satz else []
    gewaehlt = _meldung_mit_listen(parent, "Import abgeschlossen", einleitung,
                                   [*abschnitte, ("Startnummern:", zeilen)], warnung=warnung,
                                   kopieren=kopieren, ergaenzen=bool(offene),
                                   startnummern="" if offene else startnummern(),
                                   erst_klaeren=doppelmeldung or bool(_loeschen_verlust(parent)))
    if gewaehlt == "ergaenzen":
        uebrig, neue_ids = ergaenzen(offene)
        ergebnis.ohne_pruefung = uebrig
        ergebnis.importiert += len(neue_ids)
        einleitung, abschnitte, _warnung, _kopieren, doppelmeldung = _import_auswerten(*argumente)
        _letzten_import_zeigen(parent, _meldungstext_voll(einleitung, abschnitte))
        frage = startnummern()
        if uebrig or frage:
            gewaehlt = _meldung_mit_listen(
                parent, "Angaben ergänzen",
                f"{len(offene) - len(uebrig)} von {_anzahl(len(offene), 'Anmeldung', 'Anmeldungen')} ergänzt.",
                [("Nicht ergänzt und deshalb nicht angelegt:", _ohne_pruefung_zeilen(uebrig)),
                 ("Was tun?", [_OHNE_PRUEFUNG_SPAETER] if uebrig else [])],
                startnummern=frage, erst_klaeren=doppelmeldung or bool(_loeschen_verlust(parent)))
    if gewaehlt != "vergeben":
        return None
    return _fehlende_startnummern_vergeben_mit_meldung(parent, conn, verlust_geklaert=True)


_OHNE_PRUEFUNG_SPAETER = "Liest du dieselbe Datei später noch einmal ein, kannst du die Prüfung dann ergänzen."


def _ohne_pruefung_zeilen(anmeldungen) -> list[str]:
    return [f"{a.datei} – {a.wer}" for a in anmeldungen]


def _import_auswerten(parent, ergebnis, fehler_ueberschrift: str, conn,
                      gelesen_einheit: tuple[str, str]) -> tuple[str, list[tuple[str, list[str]]], bool, bool, bool]:
    """Gemeinsame Abschlussmeldung für CSV-, OMA- und Anmeldeformular-Import (Teil 5 Nr. 5). Mit der Termin-
    Verbindung (`conn`, sonst die der Ansicht `parent`) nennt sie auch Hinweise zu den neuen Meldungen
    (Funktionstest 16.12.2026, V2/V3: schon gemeldeter Hund, zu viele Meldungen oder Hunde) und die neu
    angelegten Meldungen mit Hund und Hundeführer (B2). `gelesen_einheit`: Ein- und Mehrzahl des Gelesenen für
    die erste Zeile („Formular“/„Formulare“ beim Anmeldeformular). Liefert Einleitung, Abschnitte, ob gewarnt wird, ob
    sich die Meldung kopieren lässt, und True, wenn sie eine Doppel- oder
    Mehrfachmeldung desselben Hundes nennt (A2, Marco 16.12.2026: mögliche Ummeldung, öfter gemeldet als erlaubt,
    Dreikampf + Einzeldisziplin - dann fragt die Startnummernvergabe mit Vorgabe „Nein“). Gleicher Hundename mit
    anderer Chip-Nr. und zu viele Hunde je Hundeführer betreffen verschiedene Hunde und zählen nicht."""
    if conn is None:
        conn = getattr(parent, "conn", None)
    hunde_abschnitte = _hunde_hinweise_nach_import(conn, ergebnis.importiert)
    fuehrer_abschnitt = _hundefuehrer_abschnitt(conn, ergebnis.importiert)
    dq_abschnitt = _dq_abschnitt(conn, ergebnis.importiert)
    hat_hunde_hinweis = bool(fuehrer_abschnitt[1] or dq_abschnitt[1]) or any(eintraege for _titel, eintraege in hunde_abschnitte)
    doppelmeldung = _nennt_doppelmeldung(hunde_abschnitte) or any(DK_UND_ED_RAT in h for h in ergebnis.hinweise)
    einleitung = _import_einleitung(ergebnis, gelesen_einheit)
    fehler_wer = getattr(ergebnis, "fehler_wer", None) or {}

    def mit_wer(index: int, fehler: str) -> str:
        # B2: beim Formular steht vor dem Grund nur der Dateiname - Hund und Hundeführer dazu.
        wer = fehler_wer.get(index)
        if not wer or ": " not in fehler:
            return fehler
        datei, grund = fehler.split(": ", 1)
        return f"{datei} – {wer}: {grund}"

    abschnitte = [
        ("Angelegt:", _neue_meldungen_text(conn, ergebnis.importiert)),
        (f"Noch nicht angelegt, bei {_anzahl(len(ergebnis.ohne_pruefung), 'Anmeldung', 'Anmeldungen')} fehlt nur die "
         "Prüfung (bitte erfragen):", _ohne_pruefung_zeilen(ergebnis.ohne_pruefung)),
        # UX-Nachtest 03.10.2026, N1: bereits vorhandene Meldungen werden nicht doppelt angelegt.
        (f"{len(ergebnis.uebersprungen)} Meldung(en) bereits vorhanden, nicht erneut angelegt:",
         ergebnis.uebersprungen),
        # Nachtest 2 (N12): unter jedem abgelehnten Eintrag ein Rat passend zum Grund.
        (f"{len(ergebnis.fehler)} {fehler_ueberschrift}",
         [f"{mit_wer(i, fehler)}\n   → {rat}" if (rat := rat_bei_ablehnung(fehler)) else mit_wer(i, fehler)
          for i, fehler in enumerate(ergebnis.fehler)]),
        ("Was tun?", [_RAT_BEI_ABLEHNUNG] if ergebnis.fehler else []),
        *hunde_abschnitte,
        fuehrer_abschnitt,
        dq_abschnitt,
        ("Hinweis:", [*ergebnis.hinweise, *_chip_hinweise(conn, ergebnis.importiert)]),
    ]
    offen = bool(ergebnis.ohne_pruefung)
    return (einleitung, abschnitte, bool(ergebnis.fehler) or hat_hunde_hinweis or offen,
            bool(ergebnis.fehler or ergebnis.uebersprungen) or hat_hunde_hinweis or offen, doppelmeldung)


_NICHTS_ZU_TAUSCHEN = ("Beide Teilnehmer haben noch keine Startnummer. Startnummern vergibst du "
                       "mit „Fehlende Startnummern vergeben…“ oder über „Bearbeiten…“.")


def _teilnehmerzahl(conn) -> int | None:
    try:
        return len(list_teilnehmer(conn))
    except sqlite3.Error:
        return None


def _ohne_startnummer_ids(conn) -> set[int] | None:
    """IDs der Teilnehmenden ohne Startnummer - vor einem Import gemerkt, damit die Rückfrage
    danach nur kommt, wenn der Import selbst neue Teilnehmer ohne Nummer gebracht hat."""
    try:
        return {t["id"] for t in teilnehmer_ohne_startnummer(conn)}
    except sqlite3.Error:
        return None


def _startnummern_nach_import_anbieten(parent, conn, vorher_ohne: set[int] | None = None,
                                       doppelmeldung_offen: bool = False) -> str:
    """Frage am Ende der Abschlussmeldung, ob die fehlenden Startnummern gleich vergeben werden sollen; "" = nichts
    anzubieten. UX-Test 02.10.2026, U1: Nach einem Import fehlen sie meist. Gezählt werden bewusst alle Prüfungen,
    auch wenn in der Ansicht "Teilnehmer" ein Filter „Prüfung“ gesetzt ist (Marco 09.10.2026). UX-Test 03.11.2026
    (X10/L-B): nur, wenn der Import neue Starts ohne Nummer gebracht hat (`vorher_ohne`).
    UX-Test 12/2026 (A2, Marco 16.12.2026): Hat die Abschlussmeldung eine Doppel- oder Mehrfachmeldung desselben
    Hundes genannt (`doppelmeldung_offen`), ist „Später“ die Vorgabe - sonst nummerierte Enter genau die
    Doppelmeldungen. UX-Test 25.12.2026: Teil der Abschlussmeldung statt eines zweiten Fensters.
    Würde das Vergeben ein Löschen endgültig machen (_loeschen_verlust), steht das dabei; auch dann „Später“."""
    text = _starts_ohne_nummer_satz(conn, vorher_ohne)
    if not text:
        return ""
    verlust = f"\n\n{verlust}" if (verlust := _loeschen_verlust(parent)) else ""
    if doppelmeldung_offen:
        return (f"{text} Kläre zuerst, was oben zu doppelt gemeldeten Hunden steht. Die Nummern vergibst du danach "
                f"{_VERGEBEN_UNTER}.{verlust}")
    return (f"{text} Jetzt vergeben? Schon vergebene Nummern bleiben, wie sie sind. Später vergibst du die fehlenden "
            f"{_VERGEBEN_UNTER}.{verlust}")


_VERGEBEN_UNTER = "unter „Teilnehmer“ mit „Fehlende Startnummern vergeben…“"


def _starts_ohne_nummer_satz(conn, vorher_ohne: set[int] | None = None) -> str:
    """„2 Starts haben noch keine Startnummer.“; "" = keiner oder keiner davon neu (`vorher_ohne`: IDs vor dem
    Import)."""
    try:
        ohne = teilnehmer_ohne_startnummer(conn)
    except sqlite3.Error:
        return ""  # nur der Satz entfällt, der Import ist gespeichert
    if not ohne or (vorher_ohne is not None and all(t["id"] in vorher_ohne for t in ohne)):
        return ""
    return f"{len(ohne)} {'Start hat' if len(ohne) == 1 else 'Starts haben'} noch keine Startnummer."


def _import_db_fehler_melden(parent, exc: sqlite3.Error, conn=None, vorher: int | None = None,
                             einleitung: str = "Der Import wurde abgebrochen.") -> None:
    """Schreibfehler der Termin-Datei mitten in einem Import (Desktop-Prüfung 14.10.2026):
    die bis dahin übernommenen Teilnehmer bleiben gespeichert (Commit je Zeile). Mit `conn`
    und `vorher` (Teilnehmerzahl vor dem Import) nennt die Meldung, wie viele es sind (aus A4)."""
    nachher = _teilnehmerzahl(conn) if conn is not None and vorher is not None else None
    if nachher is not None:
        n = nachher - vorher
        anzahl = (f"{n} Teilnehmer wurde bis dahin übernommen und bleibt gespeichert" if n == 1 else
                  f"{n} Teilnehmer wurden bis dahin übernommen und bleiben gespeichert")
    else:
        anzahl = "Bereits übernommene Teilnehmer bleiben gespeichert"
    _db_fehler_anzeigen(
        parent, exc, f"{einleitung} {anzahl} - bitte die Teilnehmerliste prüfen, bevor die Datei "
        "erneut eingelesen wird.",
    )


def _teilnehmerliste_importieren(parent, conn) -> StartnummernVergabe | None:
    """Teilnehmerliste (CSV-Datei) einlesen - gemeinsam für die Ansicht "Meldungen einlesen"
    und den Knopf in der Ansicht "Teilnehmer" (UX-Test 02.10.2026, U10). Liefert die Startnummern-Vergabe danach,
    wenn es eine gab."""
    pfad, _ = QFileDialog.getOpenFileName(parent, "CSV-Datei einlesen", _import_startordner(),
                                          f"CSV- oder Textdatei ({LISTEN_ENDUNGEN})")
    if not pfad:
        return None
    _import_ordner_merken(pfad)
    vorher = _teilnehmerzahl(conn)
    vorher_ohne = _ohne_startnummer_ids(conn)
    try:
        with _wartecursor():
            ergebnis = importiere_teilnehmer_aus_csv(conn, pfad)
    except OSError as exc:
        QMessageBox.warning(parent, "Import fehlgeschlagen",
                            f"Die Datei konnte nicht gelesen werden.\n\n{_klartext_fehler(exc)}")
        return None
    except sqlite3.Error as exc:
        _import_db_fehler_melden(parent, exc, conn, vorher)
        return None
    if ergebnis.abbruch:
        QMessageBox.warning(parent, "Import nicht möglich", ergebnis.abbruch)
        return None
    return _import_ergebnis_melden(parent, ergebnis, conn=conn, vorher_ohne=vorher_ohne)
