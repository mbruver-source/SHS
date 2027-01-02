"""Regeln der Web-Version ohne Anfrage und Sitzung: Formularwerte lesen und prüfen, Punkte, Status, Konflikte beim
Speichern, Texte und Zeilen für die Seiten.

Teil der Web-Version; Reihenfolge und Überblick der Module stehen in app_web.py."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from collections.abc import Collection
from typing import NamedTuple

from markupsafe import Markup
from werkzeug.datastructures import MultiDict

import db


# --- Formulare zu einem Termin --------------------------------------------------------------------
#
# Eine neue Ansicht mit _termin_erforderlich und eigenem Formular braucht darin das versteckte Feld
# `termin` (_termin_kontext), sonst nimmt _termin_erforderlich das Formular nicht an.

_TERMIN_FELD = "termin"
_TERMIN_WECHSELN = "termin_wechseln"
_NICHT_GEOEFFNET = "termin_nicht_geoeffnet"  # Sitzung: Termin, dessen Öffnen eben gescheitert ist

_TERMIN_GEWECHSELT_TEXT = (
    "Der Termin wurde gewechselt. Es ist noch nichts gespeichert: Bitte prüfe deine Eingaben und speichere sie.")

# Neutral: Auf einer offen gebliebenen Seite kann sich auch jemand anderes anmelden.
_EINGABEN_ZURUECK_TEXT = (
    "Die Eingaben von vor der Anmeldung stehen wieder da. Es ist noch nichts gespeichert: Bitte prüfe sie und speichere sie.")


def _felder_weiterreichen(form) -> list[tuple[str, str]]:
    """Die Eingaben eines Formulars für versteckte Felder - ohne Token und ohne die Felder der
    Bestätigungsseiten, die nur für eine Anfrage gelten."""
    return [(name, wert) for name, wert in form.items(multi=True)
            if name not in ("csrf_token", _TERMIN_WECHSELN, _DQ_BESTAETIGT, _DQ_KENNUNG, _DQ_ABBRECHEN)
            and not name.startswith((_DQ_UMFANG, _DQ_ENDE))]


class _SeiteVerbraucht(Exception):
    """Die Bestätigungsseite gilt nicht mehr; es ist nichts gespeichert (siehe _bestaetigung_ausfuehren)."""


_LOESCHEN_STAND = "stand"


def _loeschen_pruefwert(*angaben) -> str:
    """Prüfwert der Angaben, auf die sich eine Rückfrage bezieht (Feld `stand`)."""
    return hashlib.sha256(json.dumps(angaben, sort_keys=True, default=str).encode()).hexdigest()


def _gekuerzt(text: str, hoechstens: int) -> str:
    """Für Rückmeldungen in der Sitzung: Ihr Cookie darf nicht zu groß werden, sonst verwirft ihn der Browser."""
    return text if len(text) <= hoechstens else text[:hoechstens - 1] + "…"


def _hochgeladene_termin_datei_speichern(datei) -> str:
    """Speichert eine per Formular hochgeladene .sqlite-Termin-Datei in eine temporäre
    Datei und liefert deren Pfad - der Aufrufer ist dafür verantwortlich, die Datei
    hinterher wieder zu löschen (os.remove), außer sie wird für einen Download in
    _ausstehende_downloads vorgemerkt."""
    fd, temp_pfad = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    try:
        datei.save(temp_pfad)
    except BaseException:
        # Schlägt das Speichern fehl (z. B. Platte voll), bleibt sonst eine leere
        # Temp-Datei liegen - der Aufrufer bekommt den Pfad ja nie zu sehen.
        try:
            os.remove(temp_pfad)
        except OSError:
            pass
        raise
    return temp_pfad


def _termin_datei_oeffnen(pfad: str) -> tuple[sqlite3.Connection, dict | None]:
    """(Verbindung, Veranstaltung) einer hochgeladenen Termin-Datei. sqlite3.Error, wenn es keine ist: auch bei einer
    fremden Datenbank mit gleichnamigen Tabellen, denen die Schlüsselspalten fehlen."""
    sqlite_conn = db.init_db(pfad)
    try:
        sqlite_conn.execute("SELECT id FROM teilnehmer LIMIT 1").fetchall()
        sqlite_conn.execute("SELECT teilnehmer_id FROM ergebnisse LIMIT 1").fetchall()
        return sqlite_conn, db.get_veranstaltung(sqlite_conn)
    except BaseException:
        sqlite_conn.close()
        raise


def _dublette_hinweis_pruefen(conn, veranstaltung: dict | None) -> str | None:
    """Prüft VOR dem eigentlichen Export, ob unter den bereits veröffentlichten Terminen
    schon einer mit demselben Verein+Datum existiert (QS-Fund 21.09.: bisher legte jeder
    Klick auf "Veröffentlichen" einen neuen, unabhängigen Termin an, auch wenn Verein+
    Datum bereits als veröffentlichter Termin vorhanden waren). Blockiert das
    Veröffentlichen selbst NICHT (ein Administrator könnte z. B. bewusst einen zweiten,
    korrigierten Stand hochladen wollen) - liefert stattdessen nur einen nicht
    blockierenden Hinweistext für die Erfolgsseite, oder None, falls keine Dublette
    gefunden wurde."""
    if not veranstaltung or not veranstaltung.get("verein") or not veranstaltung.get("datum"):
        return None
    for bestehender in db.liste_termine_postgres(conn):
        if bestehender.verein == veranstaltung["verein"] and bestehender.datum == veranstaltung["datum"]:
            return (
                f"Für „{veranstaltung['verein']}“ am {db.datum_anzeige(veranstaltung['datum'])} steht jetzt ein weiterer "
                "Termin im Web. Die Richter sehen beide. Sag ihnen, in welchem sie eintragen sollen."
            )
    return None


def _name_passt_zur_suche(teilnehmer: dict, suche: str) -> bool:
    """Suche nach Name oder Hund (Teilnehmerliste und Ergebnistabelle): jedes durch Leerzeichen
    getrennte Wort muss in Nachname, Vorname oder Hund vorkommen (Groß-/Kleinschreibung egal)."""
    woerter = suche.casefold().split()
    text = " ".join(
        str(teilnehmer[feld] or "") for feld in ("nachname", "vorname", "rufname_hund")
    ).casefold()
    return all(w in text for w in woerter)


def _listen_zeilen(conn) -> list[dict]:
    """Alle Starts des Termins mit Prüfung, Status und Disziplinen, wie sie die Teilnehmerliste zeigt; Reihenfolge wie
    in der Tabelle (nach Start-Nr., ohne Nummer am Ende)."""
    # "keine Teilnahme"-Teilnehmer (Nutzerwunsch 02.10.2026) werden schon beim
    # Veröffentlichen nicht übertragen - der Filter dort ist nur die Absicherung dafür.
    alle_teilnehmer = _tabellen_teilnehmer(conn, {"lk": "", "nr": "", "q": ""})
    ergebnis_je_id = db.ergebnisse_je_teilnehmer(conn)
    # W20 (UX-Test Web 12/2026): Teilbewertung nach einem Abbruch aus der Auswertung (eine Regel, wie der
    # Bogen), einmal je Aufruf berechnet - nur die Punkte, keine Plätze.
    teilbewertung_je_id = {int(e.id): e.wertnote.punkte for e in db.berechne_auswertung(conn)[0]
                           if e.wertnote.teilbewertung}
    return [
        {
            "teilnehmer": t,
            "label": db.leistungsklasse_label(t),
            "status": _listen_status(t, ergebnis_je_id.get(t["id"]) or {}, teilbewertung_je_id.get(t["id"])),
            "ergebnis": ergebnis_je_id.get(t["id"]) or {},  # für den Status in den gewählten Disziplinen
            # UX-Test Web 19.11.2026 (A1): Links zum Online-Bewertungsbogen je Disziplin.
            "disziplinen": _disziplinen_von(t),
        }
        for t in alle_teilnehmer
    ]


def _zaehlstand(zeilen: list[dict]) -> dict:
    """W19: Zählstand über die `zeilen` von _listen_zeilen (mit Disziplinwahl: _zeilen_der_wahl). „offen“ heißt: noch nicht fertig (Status offen
    oder teilweise), „angefangen“ davon die teilweisen. Abbruch und Disqualifikation zählen seit 25.12.2026 eigens,
    damit die Summe aufgeht."""
    arten = [z["status"]["art"] for z in zeilen]
    return {"gesamt": len(arten), "bewertet": arten.count("fertig"), "offen": sum(1 for a in arten if a in _LISTE_OFFEN),
            "angefangen": arten.count("teilweise"), "abbruch": arten.count("abbruch"), "dq": arten.count("dq")}


# --- Disziplinwahl der Richter (Marco 29.12.2026) ------------------------------------------------------
#
# In der Teilnehmerliste tippt der Richter an, was er richtet. Liste, Zählstand, „Nur offene“ und der Link zum nächsten
# offenen Start richten sich danach. Die Wahl steht in der Sitzung und gilt für ihren Termin, bis zum Abmelden oder
# Terminwechsel (_termin_setzen). Sie ändert nur die Anzeige: keine Rechte, kein Schreibweg, nicht die Ergebnistabelle.

_WAHL_SCHLUESSEL = "disziplinwahl"


def _zeilen_der_wahl(zeilen: list[dict], gewaehlt: Collection[str]) -> list[dict]:
    """Die Starts mit mindestens einer gewählten Disziplin, mit dem Status nur in den gewählten: Ein Dreikampf mit
    fertigem Trümmerfeld ist für den Richter im Trümmerfeld fertig. Ohne Wahl unverändert alle."""
    if not gewaehlt:
        return zeilen
    auswahl = []
    for z in zeilen:
        disziplinen = [d for d in z["disziplinen"] if d in gewaehlt]
        if disziplinen and disziplinen != z["disziplinen"] and z["status"]["art"] not in ("dq", "abbruch"):
            z = {**z, "status": _listen_status(z["teilnehmer"], z["ergebnis"], disziplinen=disziplinen)}
        if disziplinen:
            auswahl.append(z)
    return auswahl


def _naechster_offener(zeilen: list[dict], nach_id: int | None, gewaehlt: Collection[str] = ()) -> dict | None:
    """Nächster offener Start in der Reihenfolge von `zeilen` (_listen_zeilen), gesucht ab dem Start `nach_id` und
    nach dem letzten wieder von vorn, zuletzt dieser selbst; None, wenn keiner offen ist. Mit Disziplinwahl
    (`gewaehlt`) nur Starts, in denen eine gewählte Disziplin fehlt; `nach_id` muss selbst nicht dazugehören."""
    offen = {z["teilnehmer"]["id"] for z in _zeilen_der_wahl(zeilen, gewaehlt) if z["status"]["art"] in _LISTE_OFFEN}
    reihe = [z["teilnehmer"] for z in zeilen]
    position = next((i for i, t in enumerate(reihe) if t["id"] == nach_id), -1)
    return next((t for t in reihe[position + 1:] + reihe[:position + 1] if t["id"] in offen), None)


def _listen_suche(werte) -> str:
    """Suchtext der Teilnehmerliste aus Adresse oder Formular."""
    return (werte.get("q") or "").strip()[:80]


def _zeilen_zur_suche(zeilen: list[dict], suche: str) -> list[dict]:
    """Suche der Teilnehmerliste (Marco 10.11.2026, wie im Desktop-Programm): jedes Wort in Nachname, Vorname oder Hund.
    W18 (UX-Test Web 12/2026): eine reine Zahl sucht die Start-Nr. (der Prüfungsleiter ruft Nummern)."""
    if suche.isascii() and suche.isdigit():
        return [z for z in zeilen if z["teilnehmer"]["startnummer"] == int(suche)]
    return [z for z in zeilen if _name_passt_zur_suche(z["teilnehmer"], suche)] if suche else zeilen


#: Kurze Namen der Disziplinen für die Bogen-Knöpfe der Liste, wie in den Prüfungsbezeichnungen („Trümmer LK 1“).
_DISZIPLIN_KURZ = {d: db.pruefung_bezeichnung("ED", 1, d).removesuffix(" LK 1") for d in db.ALLE_DISZIPLINEN}

#: W19: Status-Arten der Teilnehmerliste, die als „offen“ zählen (Zählstand und Filter „nur offene“).
_LISTE_OFFEN = ("offen", "teilweise")


def _listen_status(teilnehmer: dict, ergebnis: dict, teilbewertung: int | None = None,
                   disziplinen: list[str] | None = None) -> dict:
    """Status eines Teilnehmers in der Teilnehmerliste (UX-Test Web 19.11.2026, B2, Marco: vier
    Stufen; vorher nur „offen“/„bewertet“, auch bei Disqualifikation und Abbruch). Liefert Text
    und Art (Name der CSS-Klasse status-<art>):
      - „disqualifiziert“ (dq) bzw. „Abbruch“ (abbruch) haben Vorrang,
      - „bewertet“ (fertig): alle Disziplinen mit Suche UND Anzeige,
      - „teilweise“ (teilweise): etwas eingetragen, aber nicht alles vollständig; beim Dreikampf mit
        Zähler „(n von 3)“ = vollständige Disziplinen (seit 20.11.2026 zählt auch eine angefangene
        Disziplin, z. B. nur die Suche, Marco nach der QS in U13),
      - „offen“ (offen): noch nichts eingetragen.
    PO5 (Marco 15.12.2026): ein Grund der Disqualifikation steht in Klammern dahinter.
    W20 (UX-Test Web 12/2026): „bewertet“ mit der Summe („bewertet: 182 Punkte“), ein Abbruch mit
    `teilbewertung` (Punkte laut db.berechne_auswertung) als „Abbruch: Teilbewertung n Punkte“; keine Plätze.
    Mit `disziplinen` (Disziplinwahl, _zeilen_der_wahl) zählt nur dieser Teil der Prüfung; ist er fertig, steht
    „Trümmerfeld gespeichert“ da wie im Bogen, keine Summe, weil die Prüfung noch nicht fertig sein muss."""
    if ergebnis.get("disqualifiziert"):
        return {"text": _dq_text(ergebnis), "art": "dq"}
    if ergebnis.get("abbruch"):
        text = "Abbruch" if teilbewertung is None else f"Abbruch: Teilbewertung {teilbewertung} Punkte"
        return {"text": text, "art": "abbruch"}
    nur_teil = disziplinen is not None
    disziplinen = disziplinen or _disziplinen_von(teilnehmer)
    fertig = sum(1 for d in disziplinen if db.disziplin_punkte(ergebnis, d) is not None)
    angefangen = any(ergebnis.get(spalte) is not None for d in disziplinen for spalte in db.DISZIPLIN_SPALTEN[d])
    if fertig == len(disziplinen) and nur_teil:
        return {"text": f"{' und '.join(disziplinen)} gespeichert", "art": "fertig"}
    if fertig == len(disziplinen):
        summe = sum(db.disziplin_punkte(ergebnis, d) for d in disziplinen)
        return {"text": f"bewertet: {summe} Punkte", "art": "fertig"}
    if angefangen:
        text = f"teilweise ({fertig} von {len(disziplinen)})" if len(disziplinen) > 1 else "teilweise"
        return {"text": text, "art": "teilweise"}
    return {"text": "offen", "art": "offen"}


# Umfang einer Disqualifikation ab der neuen PO (Marco 23.12.2026, db_disqualifikation): Eine Änderung kann
# weitere Starts mit treffen; davor steht die Bestätigungsseite (_dq_bestaetigen). Die IDs der so geänderten
# Starts merkt sich die Sitzung (nur Zahlen, an den Termin gebunden), bis die nächste Seite mit Meldung sie
# nennt - auch über die Weiterleitungen nach dem Speichern hinweg. Name und Startnummer kommen beim
# Anzeigen aus der Datenbank, nie Text aus Formular oder Adresse.
_AUCH_DQ_SCHLUESSEL = "auch_dq"
_AUCH_DQ_MAX = 50

#: Starts, deren Disqualifikation dabei mit zurückgenommen wurde.
_DQ_ZURUECK_SCHLUESSEL = "dq_zurueck"


def _dq_start_text(t: dict) -> str:
    """„Start-Nr. 12, Nachname, Vorname mit Hund (Trümmer LK 1)“ für Bestätigungsseite und Hinweise."""
    nummer = f"Start-Nr. {t['startnummer']}, " if t.get("startnummer") else ""
    hund = f" mit {t['rufname_hund']}" if t.get("rufname_hund") else ""
    zusatz = ", keine Teilnahme" if t.get("keine_teilnahme") else ""
    return f"{nummer}{t['nachname']}, {t['vorname']}{hund} ({db.leistungsklasse_label(t)}{zusatz})"


def _feld_zu_text(formular, name: str) -> str:
    return (formular.get(name) or "").strip()


def _disziplin_text_werte(formular, disziplin: str) -> tuple[str, str]:
    """Rohe (nicht geparste) Formulartexte einer Disziplin - gemeinsame Grundlage sowohl
    für die Validierung (_pruefe_und_parse_formular) als auch für den
    Lost-Update-Vergleich (siehe _geladene_werte_aus_formular/ergebnis_erfassen)."""
    return _feld_zu_text(formular, f"suche_{disziplin}"), _feld_zu_text(formular, f"anzeige_{disziplin}")


def _disziplin_unveraendert(formular, disziplin: str, geladene_werte: dict) -> bool:
    """True, wenn der Richter diese Disziplin seit dem Laden der Seite NICHT verändert hat
    (abgeschickter Text == versteckter "geladen_*"-Text) - Grundlage sowohl für den
    Lost-Update-Schutz beim Speichern (siehe ergebnis_erfassen) als auch für die
    Vollständigkeitsprüfung in _pruefe_und_parse_formular. Fehlt ein "geladen_*"-Feld,
    gilt die Disziplin als verändert (siehe _feld_roh)."""
    geladen = geladene_werte[disziplin]
    return None not in geladen and _disziplin_text_werte(formular, disziplin) == geladen


#: UX-Test Web 12/2026 (W7, Marco 16.12.2026): Zusatz zur Meldung „Bitte Suche UND Anzeige eintragen …“,
#: wenn ein Abbruch gewählt ist - ein fehlender Teil wird mit 0 eingetragen (historie/2026-11.md, R7).
_ABBRUCH_NULL_HINWEIS = "Keine Anzeige mehr? Dann 0 eintragen."


def _pruefe_und_parse_formular(
    formular, disziplinen: list[str], geladene_werte: dict | None = None, abbruch: bool = False
) -> tuple[dict, str | None]:
    """Parst und validiert die Formularfelder einer Ergebniserfassung. Liefert
    (Werte je Disziplin als {disziplin: (suche, anzeige)}, Fehlertext oder None).

    Codeprüfung 22.09., G6: zusätzlich die gemeinsame Regel "Suche UND Anzeige oder
    keins von beiden" (db.pruefe_ergebnis_eingabe, dieselbe wie in der Desktop-Version) -
    bisher speicherte das Web eine halb ausgefüllte Disziplin klaglos. Geprüft werden
    dabei NUR vom Richter veränderte Disziplinen (siehe _disziplin_unveraendert, dafür
    geladene_werte aus _geladene_werte_aus_formular): eine unveränderte Disziplin wird
    ohnehin nicht gespeichert (Lost-Update-Schutz), und ein bereits halb gespeicherter
    Altbestand (z. B. aus der Zeit vor dieser Prüfung) darf das Speichern der ANDEREN
    Disziplinen desselben Dreikampf-Teilnehmers nicht blockieren. Ohne geladene_werte
    (None) werden alle Disziplinen geprüft.

    Die Wertebereiche (0-60 Suchleistung, 0-40 Anzeigeleistung) werden hier bewusst
    VOR dem Speichern geprüft, nicht erst über die CHECK-Constraints der Datenbank
    abgefangen - eine fehlgeschlagene Anweisung würde bei PostgreSQL sonst die laufende
    Transaktion in einen Fehlerzustand versetzen (erst durch ROLLBACK wieder nutzbar).
    Da hier ohnehin für jede Anfrage eine frische Verbindung verwendet wird (siehe
    _postgres_verbindung) und der _PostgresConnection-Wrapper in db.py rollback()
    anbietet, wäre das zwar unkritisch, sauberer und mit besserer Fehlermeldung für die
    Richter ist aber, das erst gar nicht so weit kommen zu lassen."""
    werte: dict[str, tuple[int | None, int | None]] = {}
    for disziplin in disziplinen:
        suche_text, anzeige_text = _disziplin_text_werte(formular, disziplin)
        try:
            suche, anzeige = db.punkte_lesen(suche_text), db.punkte_lesen(anzeige_text)
        except ValueError:
            return {}, f"Bitte bei {disziplin} nur Zahlen eintragen."
        if suche is not None and not (0 <= suche <= db.SUCHE_MAX):
            return {}, f"Suchleistung {disziplin}: nur Werte von 0 bis {db.SUCHE_MAX} möglich."
        if anzeige is not None and not (0 <= anzeige <= db.ANZEIGE_MAX):
            return {}, f"Anzeigeleistung {disziplin}: nur Werte von 0 bis {db.ANZEIGE_MAX} möglich."
        if geladene_werte is None or not _disziplin_unveraendert(formular, disziplin, geladene_werte):
            unvollstaendig = db.pruefe_ergebnis_eingabe(suche, anzeige)
            if unvollstaendig is not None:
                zusatz = f" {_ABBRUCH_NULL_HINWEIS}" if abbruch else ""  # W7, `abbruch`: ein Abbruch ist gewählt
                return {}, f"{disziplin}: {unvollstaendig}{zusatz}"
        werte[disziplin] = (suche, anzeige)
    return werte, None


def _feld_roh(formular, name: str) -> str | None:
    """Wie _feld_zu_text, liefert aber None statt einer leeren Zeichenkette, wenn das
    Feld im Formular komplett FEHLT (nicht bloß leer ist) - wichtig für den
    Lost-Update-Vergleich in _geladene_werte_aus_formular unten: ein fehlendes
    "geladen_*"-Feld bedeutet "keine Information über den ursprünglich geladenen Stand
    vorhanden" und muss deshalb IMMER als "verändert" (also: speichern) behandelt werden
    - sicherer Standard, lieber einmal zu viel speichern als eine echte Eingabe
    stillschweigend verwerfen."""
    wert = formular.get(name)
    return None if wert is None else wert.strip()


def _geladene_werte_aus_formular(formular, disziplinen: list[str]) -> dict[str, tuple[str | None, str | None]]:
    """Liest die beim Laden der Seite (GET, siehe ergebnis_erfassen/_zeilen_aus_ergebnis)
    in versteckten Formularfeldern ("geladen_suche_<disziplin>"/"geladen_anzeige_
    <disziplin>", siehe templates/ergebnis_erfassen.html) mitgeschickten Werte je
    Disziplin aus - der zu diesem Zeitpunkt sichtbare DB-Stand. Dient als
    Vergleichsbasis gegen die gerade abgeschickten Formularwerte, um einen "Lost Update"
    bei gleichzeitiger Bearbeitung verschiedener Disziplinen desselben
    Dreikampf-Teilnehmers durch zwei Richter zu vermeiden (QS-Fund 21.09., siehe
    ergebnis_erfassen: ohne das überschrieb ein Richter beim Speichern IMMER alle drei
    Disziplinen mit dem bei ihm noch alten Stand, auch die von einem anderen Richter
    zwischenzeitlich geänderte). Hat die Seite neben einer offenen Eingabe einen fremden Stand gezeigt (_GEZEIGT_FELD),
    gilt dieser."""
    return {
        disziplin: _paar_lesen(_feld_roh(formular, f"{_GEZEIGT_FELD}{disziplin}")) or (
            _feld_roh(formular, f"geladen_suche_{disziplin}"), _feld_roh(formular, f"geladen_anzeige_{disziplin}"))
        for disziplin in disziplinen
    }


#: Vergleichsstand, der zu keinem gespeicherten Stand passt und deshalb immer einen Konflikt ergibt: je Teil eines Paares
#: bzw. als DQ-Teil, als Notiz ein Zeichen, das niemand eintippt. Für eine offene Eingabe, der der gespeicherte Stand
#: beim Wiederanzeigen gerade gleicht: Was danach gespeichert wird, stand nie daneben.
_PASST_NIE, _NOTIZ_PASST_NIE = "?", "\N{REPLACEMENT CHARACTER}"
_PAAR_PASST_NIE = (_PASST_NIE, _PASST_NIE)


def _paar_lesen(text: str | None) -> tuple[str, str] | None:
    """„41,21“ -> ("41", "21"); None, wenn der Text fehlt oder kaputt ist."""
    teile = tuple((text or "").split(","))
    if teile == _PAAR_PASST_NIE:
        return teile
    return teile if len(teile) == 2 and all(not w or (w.isascii() and w.isdigit()) for w in teile) else None


def _wert_zu_text(wert: int | None) -> str:
    return "" if wert is None else str(wert)


def _zeilen_aus_ergebnis(ergebnis: dict, disziplinen: list[str]) -> list[dict]:
    """Baut die Zeilen fürs Formular-Template beim erstmaligen Laden der Seite (GET) aus
    dem aktuellen DB-Stand auf - "suche"/"anzeige" (für die sichtbaren Eingabefelder)
    und "geladen_suche"/"geladen_anzeige" (für die versteckten Vergleichsfelder, siehe
    _geladene_werte_aus_formular) sind hier bewusst identisch: der "geladene" Stand ist
    genau der, der beim GET sichtbar war."""
    zeilen = []
    for disziplin in disziplinen:
        spalte_suche, spalte_anzeige = db.DISZIPLIN_SPALTEN[disziplin]
        suche_text = _wert_zu_text(ergebnis.get(spalte_suche))
        anzeige_text = _wert_zu_text(ergebnis.get(spalte_anzeige))
        zeilen.append({
            "disziplin": disziplin,
            "suche": suche_text, "anzeige": anzeige_text,
            "geladen_suche": suche_text, "geladen_anzeige": anzeige_text,
        })
    return zeilen


def _zeilen_aus_formular(formular, disziplinen: list[str]) -> list[dict]:
    """Baut die Zeilen fürs Formular-Template nach einem Validierungsfehler (POST) aus
    den GERADE ABGESCHICKTEN Werten auf, NICHT aus dem (ggf. davon abweichenden)
    DB-Stand - QS-Fund 21.09.: sonst gingen bei einem Fehler in einer Disziplin (z. B.
    Wert außerhalb 0-60) auch die korrekt eingegebenen Werte der übrigen Disziplinen
    derselben Absendung verloren. Die "geladen_*"-Felder werden dabei UNVERÄNDERT aus
    dem Formular übernommen (sie stammen aus dem ursprünglichen GET-Aufruf und müssen für
    den Lost-Update-Vergleich beim nächsten Speicherversuch weiterhin den ECHTEN
    ursprünglichen DB-Stand widerspiegeln, nicht die fehlerhafte Zwischeneingabe - siehe
    ergebnis_erfassen)."""
    geladene_werte = _geladene_werte_aus_formular(formular, disziplinen)
    zeilen = []
    for disziplin in disziplinen:
        suche_text, anzeige_text = _disziplin_text_werte(formular, disziplin)
        geladen_suche, geladen_anzeige = geladene_werte[disziplin]
        zeilen.append({
            "disziplin": disziplin,
            "suche": suche_text, "anzeige": anzeige_text,
            "geladen_suche": "" if geladen_suche is None else geladen_suche,
            "geladen_anzeige": "" if geladen_anzeige is None else geladen_anzeige,
        })
    return zeilen


# Offene Eingaben (Marco 24. und 25.12.2026, C7): Steht neben einer nicht gespeicherten Eingabe ein fremder Stand auf der
# Seite, trägt das Formular ihn in einem eigenen versteckten Feld gezeigt_*; die geladen_*-Felder behalten den Stand vom
# Laden. Ersetzt wird nur der gezeigte Stand. Fehlt das Feld oder ist es kaputt, gilt der geladene und es ist wieder ein
# Konflikt. Wird das Formular nur wieder angezeigt (Eingabefehler, „Abbrechen“, neue Anmeldung), bleiben die Eingaben
# offen; der fremde Stand kommt dabei immer frisch aus der Datenbank (_wieder_offen). Gleicht er gerade der eigenen
# Eingabe, steht nichts daneben: geladen_* behält den Stand vom Laden, gezeigt_* bekommt _PASST_NIE (_einst_offen).
_GEZEIGT_FELD = "gezeigt_"  # + Disziplin bzw. „status“ (Einzelseite), + ID (Tabelle, Bogen), + „notiz_“/„skizze_“ und ID


class _Konflikt(NamedTuple):
    """Was beim Speichern eines Starts offen blieb. `offen` sind die nicht gespeicherten Eingaben: {Disziplin bzw.
    db.BEREICH_STATUS: der im Konflikttext genannte aktuelle Stand}. Die Seite behält sie und nennt diesen Stand
    (_GEZEIGT_FELD): Erst ein erneutes Speichern ersetzt ihn, in der Tabelle nur mit dem Haken „Meinen Wert übernehmen“,
    und eine weitere fremde Änderung ist wieder ein Konflikt."""

    texte: list[str]  # was nicht gespeichert wurde
    offen: dict[str, tuple]
    weggefallen: str | None = None  # eigene Statuswahl, die nicht mehr im Formular steht (_weggefallene_wahl_text)
    # Listentext des stehen gebliebenen Abbruchgrunds, den ein erneutes Speichern ablehnt (_abbruch_fehler)
    abbruch_ungueltig: str | None = None
    ursachen: frozenset[str] = frozenset()  # _FREMD, _EIGEN, _OHNE_HAKEN, _WIEDER (für die Meldung über der Tabelle)
    dq_bleibt: bool = False  # das nächste Speichern behält die fremde Disqualifikation (_wieder_offen)


# Warum etwas offen blieb: jemand anderes hat den Stand geändert, die eigene Änderung an einem anderen Start hat ihn
# geändert (Folge einer Disqualifikation oder Rücknahme), der Haken der Konfliktzeile fehlt, oder das Formular wird nur
# wieder angezeigt.
_FREMD, _EIGEN, _OHNE_HAKEN, _WIEDER = "fremd", "eigen", "ohne Haken", "wieder angezeigt"


def _abbruch_ungueltig_text(konflikt: _Konflikt, ersetzen: str = "Erneutes Speichern") -> str | None:
    if konflikt.abbruch_ungueltig is None:
        return None
    return (f"Wähle beim Abbruch zuerst einen anderen Grund („{konflikt.abbruch_ungueltig}“ lässt sich nicht mehr "
            f"speichern). {ersetzen} ersetzt dann den aktuellen Stand.")


def _konflikt_erlaeuterungen(konflikt: _Konflikt, zurueck_ziel: str) -> list[str]:
    """Einzelseite und Bogen: wie es nach den Konflikttexten weitergeht."""
    texte = [konflikt.weggefallen] if konflikt.weggefallen else []
    if konflikt.offen:
        ersetzen = (_abbruch_ungueltig_text(konflikt)
                    or "Erneutes Speichern ersetzt damit den aktuellen Stand.")
        if konflikt.dq_bleibt:
            ersetzen = ("Erneutes Speichern behält die gespeicherte Disqualifikation"
                        + (" und ersetzt sonst den aktuellen Stand." if len(konflikt.offen) > 1 else "."))
        texte.append(f"Deine {'übrigen ' if konflikt.weggefallen else ''}nicht gespeicherten Eingaben stehen noch im "
                     f"Formular. {ersetzen} Soll er bleiben: ohne Speichern zurück {zurueck_ziel}.")
    return texte


def _offener_status(neu: tuple, geladen: tuple | None, aktuell: tuple, neue_po: bool, mit_haken: bool = False) -> _Konflikt:
    """Folgen eines Status-Konflikts für das Formular (ohne Konflikttext). Eine fremde Disqualifikation bleibt
    angehakt: Das nächste Speichern nähme sie sonst nebenbei zurück. In der Tabelle (`mit_haken`) verhindert das der
    Haken, dort bleibt die eigene Eingabe stehen."""
    if aktuell[0] and not neu[0] and not mit_haken:
        return _Konflikt([], {}, weggefallen=_weggefallene_wahl_text(neu, geladen, aktuell))
    return _Konflikt([], {db.BEREICH_STATUS: aktuell}, abbruch_ungueltig=_abbruch_ungueltig(neu, aktuell, neue_po))


def _abbruch_ungueltig(neu: tuple, aktuell: tuple, neue_po: bool) -> str | None:
    if not _abbruch_code_gueltig(neu[1]) or not _abbruch_fehler(neu[1], aktuell[1], neue_po):
        return None
    return "ohne Grund" if neu[1] == _ABBRUCH_OHNE_GRUND else db.abbruch_listentext(neu[1])


def _bleibt_offen(neu, geladen, gezeigt: bool, aktuell, auch_neue: bool = False) -> bool:
    """Steht im Formular eine eigene Eingabe neben einem anderen Stand, den ein Speichern nicht einfach ersetzen darf?
    `geladen` wie beim Speichern (None = unbekannt), `gezeigt`: Die Eingabe war schon offen. `auch_neue`: auch wenn der
    Konflikt noch nicht gemeldet ist; sonst meldet ihn erst das nächste Speichern."""
    if geladen is None or neu in (geladen, aktuell):
        return False
    return gezeigt or (auch_neue and geladen != aktuell)


def _einst_offen(neu, gezeigt) -> bool:
    """Eine beim Wiederanzeigen nicht mehr offene Eingabe, die vorher neben dem Stand `gezeigt` stand (None: nicht offen):
    Gleicht ihr der gespeicherte Stand nur gerade (True), oder hat der Benutzer den gezeigten übernommen (False)?"""
    return gezeigt is not None and neu != gezeigt


def _punkte_normal(paar: tuple[str, str]) -> tuple[str, str]:
    """Eingegebene Punkte wie gespeichert geschrieben („040“ -> „40“), Ungültiges unverändert."""
    return tuple((w.lstrip("0") or "0") if w.isascii() and w.isdigit() else w for w in paar)


def _offene_fuer_rueckfrage(start: dict, konflikt: _Konflikt, ersetzt: Collection[str], bleibt: str,
                            folge: bool = False) -> list[str]:
    """Offene Eingaben eines Starts für die Bestätigungsseite: `ersetzt` sind die Einheiten, die das Bestätigen speichert,
    `bleibt` steht bei den übrigen. `folge`: Die Änderung an einem anderen Start ändert den Status dieses Starts mit."""
    texte = []
    for einheit, stand in konflikt.offen.items():
        was, wert = (("Disqualifiziert/Abbruch", _status_stand_text(stand)) if einheit == db.BEREICH_STATUS
                     else (einheit, _paar_text(*stand) if einheit in db.ALLE_DISZIPLINEN else stand))
        gespeichert = f"gespeichert ist {wert}" if wert != _paar_text(None, None) else "noch keine Punkte gespeichert"
        texte.append(f"{_dq_start_text(start)}, {was}: {gespeichert} – "
                     + ("wird durch deine Eingabe ersetzt" if einheit in ersetzt
                        else bleibt.removeprefix("bleibt, ") + "; die Änderung oben gilt trotzdem"
                        if folge and einheit == db.BEREICH_STATUS else bleibt))
    return texte


def _weggefallene_wahl_text(neu: tuple, geladen: tuple | None, aktuell: tuple) -> str | None:
    """Nennt die eigene Statuswahl `neu` (ohne „Disqualifiziert“), die das Formular nach einem Konflikt mit der fremden
    Disqualifikation `aktuell` nicht mehr zeigt; None, wenn nichts weggefallen ist."""
    if neu[1] and neu[1] != aktuell[1]:
        grund = "Abbruch ohne Grund" if neu[1] == _ABBRUCH_OHNE_GRUND else f"Abbruch: {db.abbruch_statustext(neu[1])}"
        wahl = f"Deine Wahl „{grund}“"
    elif geladen and geladen[0]:
        wahl = "Deine Rücknahme der Disqualifikation"
    elif aktuell[1] and not neu[1]:
        wahl = "Deine Rücknahme des Abbruchs"
    else:
        return None
    return f"{wahl} steht nicht mehr im Formular, weil dort die gespeicherte Disqualifikation angehakt bleibt."


# --- Disqualifiziert/Abbruch auf der Seite je Teilnehmer ---------------------------------
#
# UX-Test Web 19.11.2026 (D1, Marco: B18 überholt). Gleiche Regeln wie in der Ergebnistabelle
# (gemeinsame Hilfen unten): ein Abbruch braucht einen Grund („ohne Grund“ nur als Altdatum),
# bei Disqualifiziert oder (nur nach alter PO) Abbruch ohne Grund werden die Punkte gespeichert, aber nicht
# gewertet, und der Status ist eine eigene Einheit mit Lost-Update-Schutz (_einheit_entscheiden). Der beim Laden
# sichtbare Stand steht im versteckten Feld geladen_status („0|“, „1|krankheit“ ...; PO5: mit
# Grund der Disqualifikation steht dessen Code statt der „1“, z. B. „sozialvertraeglichkeit|“).

def _einzelseite_status_text(dq: bool, abbruch: str, dq_grund: str = "") -> str:
    """Inhalt des versteckten Feldes geladen_status: „<DQ-Teil>|<Abbruchcode>“ (siehe _dq_teil)."""
    return f"{_dq_teil(dq, dq_grund)}|{abbruch}"


def _einzelseite_status_lesen(formular) -> dict | None:
    """Abgeschickter Status der Einzelseite oder None, wenn das Formular keinen Status trägt
    (weder geladen_status noch der gezeigte Stand). Ist geladen_status kaputt, passt geladen zu keinem Stand
    (_status_passt_nie)."""
    roh = _feld_roh(formular, "geladen_status")
    gezeigt = _status_lesen(_feld_roh(formular, f"{_GEZEIGT_FELD}status"))
    if roh is None and gezeigt is None:
        return None
    return {"dq": _feld_zu_text(formular, "dq") == "1", "abbruch": _feld_zu_text(formular, "abbruch"),
            "dq_grund": _feld_zu_text(formular, "dq_grund"), "gezeigt": gezeigt,
            "geladen": gezeigt or _status_lesen(roh) or (None if roh is None else _status_passt_nie()),
            "geladen_roh": roh or ""}


def _status_lesen(text: str | None) -> tuple[bool, str, str] | None:
    """Gegenstück zu _einzelseite_status_text als Status-Tupel (_status_tupel); None, wenn der Text fehlt oder kaputt ist."""
    dq_text, trenner, abbruch = (text or "").partition("|")
    dq_teil = (None, "") if dq_text == _PASST_NIE else _dq_teil_lesen(dq_text)
    if not trenner or dq_teil is None or not _abbruch_code_gueltig(abbruch):
        return None
    return dq_teil[0], abbruch, dq_teil[1]


def _status_passt_nie(abbruch: str = "") -> tuple[None, str, str]:
    """Status-Tupel zu _PASST_NIE; mit dem Abbruchgrund, der schon dasteht (sonst ließe _abbruch_fehler ihn nicht zu)."""
    return None, abbruch, ""


# Gemeinsame Regeln für Punkte, Disqualifiziert/Abbruch und Notiz: Ergebnistabelle (_tabelle_pruefen/
# _tabelle_schreiben), Online-Bogen (nutzt die Tabellen-Hilfen, dazu die Notiz) und Einzelseite
# (ergebnis_erfassen) nutzen dieselben Hilfen. Ein Status ist ein Tupel (Disqualifiziert, Abbruchcode,
# DQ-Grund), siehe _status_tupel. Jede Einheit (Punkte einer Disziplin, Status, Notiz) hat Lost-Update-Schutz über
# _einheit_entscheiden: unverändert oder schon so gespeichert → nichts tun; seit dem Laden von jemand
# anderem geändert → Konflikt (nichts überschreiben); sonst schreiben.

_UEBERSPRINGEN, _SCHREIBEN, _KONFLIKT = "überspringen", "schreiben", "konflikt"


def _einheit_entscheiden(unveraendert: bool, schon_gleich: bool, geladen_bekannt: bool, aktuell_wie_geladen: bool) -> str:
    """_UEBERSPRINGEN, _SCHREIBEN oder _KONFLIKT für eine Einheit (Punkte einer Disziplin, Status, Notiz)."""
    if unveraendert or schon_gleich:
        return _UEBERSPRINGEN
    if geladen_bekannt and not aktuell_wie_geladen:
        return _KONFLIKT
    return _SCHREIBEN


def _wert_entscheiden(neu, geladen, aktuell) -> str:
    """_einheit_entscheiden für eine Einheit, deren Wert direkt vergleichbar ist (Status-Paar, Notiz);
    `geladen` None heißt: beim Laden sichtbarer Stand unbekannt (dann zählt jede Eingabe als Änderung)."""
    return _einheit_entscheiden(
        unveraendert=geladen is not None and neu == geladen,
        schon_gleich=neu == aktuell,
        geladen_bekannt=geladen is not None,
        aktuell_wie_geladen=geladen is not None and aktuell == geladen,
    )


def _status_tupel(ergebnis: dict) -> tuple[bool, str, str]:
    """Gespeicherter Status als (Disqualifiziert, Abbruchcode, DQ-Grund): Abbruchcode siehe
    _abbruch_code, DQ-Grund ist der Code aus db.DQ_GRUENDE oder "" (PO5, Marco 15.12.2026; ohne
    Disqualifikation immer "")."""
    return bool(ergebnis.get("disqualifiziert")), _abbruch_code(ergebnis), db.dq_code(ergebnis) or ""


def _status_neu(dq: bool, abbruch: str, dq_grund: str) -> tuple[bool, str, str]:
    """Abgeschickter Status in der Form von _status_tupel: ohne Disqualifikation zählt ein
    gewählter Grund nicht (er wird auch nicht gespeichert, siehe db.setze_ergebnis_status)."""
    return dq, abbruch, dq_grund if dq else ""


def _punkte_gesperrt(dq: bool, abbruch: str, *_rest, neue_po: bool) -> bool:
    """Disqualifiziert oder (nach alter PO) ein Abbruch ohne Grund sperren die Punkte: Die Felder sind
    gesperrt, mitgeschickte gültige Punkte werden gespeichert, aber nicht gewertet (Marco 23.12.2026).
    Ab der neuen PO zählt auch ein Abbruch ohne Grund als Teilbewertung, die Punkte bleiben bearbeitbar
    (Marco 15.12.2026, wie db.berechne_auswertung). Weitere Teile eines Status-Tupels (DQ-Grund) spielen
    keine Rolle."""
    return db.punkte_gesperrt(dq, abbruch, neue_po)


def _abbruch_code_gueltig(abbruch: str) -> bool:
    """Darf dieser Abbruchcode in einem Formular oder geladenen Stand stehen? "" (kein Abbruch),
    „ohne Grund“ (Altdatum) oder ein Code der alten bzw. neuen PO (PO4: db.ALLE_ABBRUCH_CODES - ein
    gespeicherter Grund bleibt gültig, auch wenn das Veranstaltungsdatum später verlegt wurde)."""
    return not abbruch or abbruch == _ABBRUCH_OHNE_GRUND or abbruch in db.ALLE_ABBRUCH_CODES


def _dq_teil(dq: bool | None, dq_grund: str) -> str:
    """DQ-Teil eines geladen-Feldes: „0“, „1“ (disqualifiziert ohne Grund) oder der Code des Grundes
    (PO5). So bleibt das Format für Zeilen ohne Grund unverändert. None: _status_passt_nie."""
    if dq is None:
        return _PASST_NIE
    if not dq:
        return "0"
    return dq_grund if dq_grund in db.DQ_GRUENDE else "1"


def _dq_teil_lesen(teil: str) -> tuple[bool, str] | None:
    """Gegenstück zu _dq_teil: (Disqualifiziert, DQ-Grund) oder None, wenn der Teil kaputt ist."""
    if teil in ("0", "1"):
        return teil == "1", ""
    if teil in db.DQ_GRUENDE:
        return True, teil
    return None


def _abbruch_fehler(abbruch: str, geladen_abbruch: str | None, neue_po: bool) -> str | None:
    """Ein Abbruch braucht einen bekannten Grund; „ohne Grund“ nur, wenn es schon so geladen war
    (Altdatum). geladen_abbruch None: geladener Stand unbekannt.

    Funktionstest 12/2026 (F2): ein NEU gewählter Grund muss zur PO des Termins passen
    (db.abbruch_gruende), „Fehlverhalten“ also erst ab der neuen PO. Ein schon so geladener Grund
    bleibt gültig (gespeichert, bevor das Datum vor den Stichtag verlegt wurde), wie „ohne Grund“."""
    if not _abbruch_code_gueltig(abbruch):
        return "Unbekannter Abbruchgrund."
    if abbruch == _ABBRUCH_OHNE_GRUND and geladen_abbruch != _ABBRUCH_OHNE_GRUND:
        return "Ein Abbruch braucht einen Grund - bitte einen Grund wählen."
    if (abbruch and abbruch != _ABBRUCH_OHNE_GRUND and abbruch not in db.abbruch_gruende(neue_po)
            and abbruch != geladen_abbruch):
        return (f"Den Abbruchgrund „{db.abbruch_listentext(abbruch)}“ gibt es erst nach der neuen "
                f"Prüfungsordnung (Prüfungen ab {db.po_stichtag_text()}) - bitte einen anderen Grund wählen.")
    return None


_DQ_HAEKCHEN_FEHLT_TEXT = ("Ein Grund der Disqualifikation gilt nur zusammen mit „Disqualifiziert“ - bitte das Häkchen "
                           "setzen oder „ohne Grund“ wählen.")


def _status_fehler(dq: bool, abbruch: str, dq_grund: str, geladen: tuple | None, neue_po: bool) -> str | None:
    """Prüft einen abgeschickten Status (`geladen` wie _status_tupel oder None = unbekannt).
    PO5: der DQ-Grund muss "" oder ein Code aus db.DQ_GRUENDE sein. Ein NEU gewählter Grund ohne
    Häkchen bei „Disqualifiziert“ ist ein Fehler (sonst ginge die Absicht still verloren); stand der
    Grund schon so da und wurde nur das Häkchen entfernt, wird die Disqualifikation einfach
    zurückgenommen (die Auswahl lässt sich ohne JavaScript nicht mit zurücksetzen)."""
    fehler = _abbruch_fehler(abbruch, geladen[1] if geladen else None, neue_po)
    if fehler:
        return fehler
    if dq_grund and dq_grund not in db.DQ_GRUENDE:
        return "Unbekannter Grund der Disqualifikation."
    if dq_grund and not dq and (geladen is None or geladen[2] != dq_grund):
        return _DQ_HAEKCHEN_FEHLT_TEXT
    return None


class _DqAbweichung(Exception):
    """Beim Schreiben ergaben sich andere Folgen als bestätigt; es ist nichts gespeichert (siehe _dq_speichern)."""


class _DqFreigabe(NamedTuple):
    """Ergebnis von _dq_bestaetigen: `nur_hund` sind die Starts mit der Wahl „Nur Starts von <Hund>“,
    `pruefwert` (_dq_pruefwert) steht für genau die Änderungen, die geschrieben werden dürfen."""

    nur_hund: frozenset[int]
    pruefwert: str


def _status_konflikt_text(ergebnis: dict, geaendert: str) -> str:
    return (f"Disqualifiziert/Abbruch {geaendert} (aktuell: {_status_aktuell_text(ergebnis)}) - deine Änderung wurde "
            "nicht gespeichert.")


# --- Bestätigungsseite einer Disqualifikation (Marco 23.12.2026) ------------------------------------
#
# Trifft eine Änderung weitere Starts (nur Prüfungen ab der neuen PO), fragt der Server VOR jedem Schreiben
# nach - auch vor Punkten, Notiz und Skizze. Die Seite kommt ohne JavaScript aus: Sie führt alle Felder des
# Formulars versteckt mit (auch den gedrückten Knopf `bogen`/`weiter` und die geladen_*-Stände) und schickt
# sie an dieselbe Adresse zurück. Beim Bestätigen prüft der Server die Konflikte neu und rechnet die Liste
# neu aus; passt sie nicht mehr zur gezeigten (Prüfwert), fragt er noch einmal - auch dann, wenn sich der
# Datenstand erst zwischen dieser Prüfung und dem Schreiben ändert (_dq_speichern). Dazu
# _bestaetigung_ausfuehren. „Abbrechen“ zeigt das
# Formular mit allen Eingaben wieder, gespeichert ist nichts.

_DQ_ABBRECHEN = "dq_abbrechen"
_DQ_BESTAETIGT = "dq_bestaetigt"
_DQ_KENNUNG = "dq_kennung"  # gilt für genau eine Bestätigungsseite
_DQ_KENNUNGEN_MAX = 10  # so viele offene Bestätigungsseiten merkt sich die Sitzung
_DQ_UMFANG = "dq_umfang_"  # + ID des auslösenden Starts: „alle“ oder „hund“
_DQ_ENDE = "dq_ende_"  # + ID eines Starts, der „anders als eingegeben“ endet: angekündigter DQ-Wert ("" = frei)
_DQ_VERSUCHE = 5  # so oft prüft _dq_speichern neu, wenn andere gleichzeitig speichern
_DQ_ABGEBROCHEN_TEXT = "Abgebrochen: Mit diesem Schritt wurde nichts gespeichert. Deine Eingaben stehen noch da."

_DQ_ERNEUT_TEXT = (
    "Diese Bestätigung wurde schon einmal abgeschickt oder gilt nicht mehr. Mit diesem Schritt wurde nichts "
    "gespeichert. Deine Eingaben stehen noch da: Bitte prüfe sie und speichere bei Bedarf neu.")

_DQ_GLEICHZEITIG_TEXT = (
    "Während des Speicherns haben andere mehrmals etwas an den Disqualifikationen oder Teilnehmern geändert. Mit "
    "diesem Schritt wurde nichts gespeichert. Deine Eingaben stehen noch da: Bitte speichere noch einmal.")


def _dq_wert(status: tuple) -> str | None:
    """DQ-Wert der Datenschicht (None, db.DQ_OHNE_GRUND oder Code) zu einem Status wie _status_tupel."""
    dq, _abbruch, dq_grund = status
    return (dq_grund if dq_grund in db.DQ_GRUENDE else db.DQ_OHNE_GRUND) if dq else None


def _dq_pruefwert(plan: db.DqVorschau) -> str:
    """Kennung der gezeigten Liste, damit das Bestätigen nur für genau diese Folgen gilt."""
    inhalt = json.dumps([[tid, plan.vorher[tid], wert, tid in plan.weitere] for tid, wert in plan.nachher.items()]
                        + [[f.ausloeser, f.betroffen] for f in plan.faelle])
    return hashlib.sha256(inhalt.encode("utf-8")).hexdigest()


def _extern_gesperrt(geladen: tuple | None, aktuell: tuple, neue_po: bool) -> bool:
    """Hat jemand anderes die Zeile seit dem Laden disqualifiziert oder durch einen Abbruch ohne Grund
    gesperrt, sind Punkte aus dem alten Stand hinfällig (wie im Desktop: Eingaben verworfen)."""
    if geladen is None:
        return False
    return (aktuell[0] and not geladen[0]) or (
        _punkte_gesperrt(*aktuell, neue_po=neue_po) and not _punkte_gesperrt(*geladen, neue_po=neue_po))


def _ohne_sperre_text(disziplinen: list[str], dq: bool) -> str:
    """Hinweis, wenn Punkte nicht gespeichert wurden, weil der abgeschickte Status sie von der Wertung ausnehmen
    sollte (_punkte_gesperrt), der Start danach aber nicht gesperrt ist - etwa weil jemand anderes den Status
    inzwischen geändert hat. Gespeichert würden sie sofort gewertet. Neutral formuliert: Das Häkchen kann auch von
    jemand anderem stammen (beim Laden schon da oder nach einem Konflikt der Einzelseite stehen geblieben)."""
    wahl = "„Disqualifiziert“ angehakt" if dq else "„Abbruch ohne Grund“ gewählt"
    return (f"Die eingetragenen Punkte ({', '.join(disziplinen)}) wurden nicht gespeichert, weil im Formular {wahl} "
            "war. Bitte den aktuellen Stand prüfen.")


def _punkte_konflikt_text(disziplin: str, suche, anzeige, aktuelle_texte: tuple) -> str:
    """Hinweis, wenn die Punkte einer Disziplin nicht gespeichert wurden, weil sie inzwischen jemand
    anderes geändert hat; `aktuelle_texte` ist der aktuelle Stand als Texte (Suche, Anzeige)."""
    return (f"{disziplin} wurde inzwischen von jemand anderem geändert (aktuell Suche/Anzeige: {_paar_text(*aktuelle_texte)}) - "
            f"deine Eingabe {_paar_text(suche, anzeige)} wurde nicht gespeichert.")


def _paar_text(suche, anzeige) -> str:
    """Punkte einer Disziplin (Zahlen, Texte oder None) als „40/–“."""
    return "/".join("–" if wert in (None, "") else str(wert) for wert in (suche, anzeige))


def _gesperrt_konflikt_text(ergebnis: dict, eingaben: list[tuple]) -> str:
    """Funktionstest 12/2026 (F1): Hinweis, wenn Punkte nicht gespeichert wurden, weil jemand anderes
    den Start seit dem Laden gesperrt hat (_extern_gesperrt) - nennt den neuen Status statt geänderter
    Punkte. `ergebnis` ist der aktuelle Stand, `eingaben` die verworfenen (Disziplin, Suche, Anzeige)."""
    ihre = "; ".join(f"{d} {_wert_zu_text(s) or '–'}/{_wert_zu_text(a) or '–'}" for d, s, a in eingaben)
    return (f"Dieser Start wurde inzwischen von jemand anderem geändert (aktuell: {_tabellen_status_text(ergebnis)}) - "
            f"deine Punkte ({ihre}) wurden nicht gespeichert.")


# --- Ergebnistabelle (/ergebnisse) -----------------------------------------------------
#
# Marco 18.11.2026: die Ergebniserfassung als Tabelle wie im Desktop-Reiter „Ergebniserfassung“
# (desktop_ergebnis.py), zusätzlich zur Erfassung je Teilnehmer (/teilnehmer/<id>). Eine Zeile je
# teilnehmenden Teilnehmer, je Disziplin Suche und Anzeige, dazu „Disqualifiziert“, „Abbruch“
# (Grund aus db.abbruch_gruende, ab der neuen PO mit „Fehlverhalten“), der Grund einer
# Disqualifikation (PO5, db.DQ_GRUENDE) und der Status. Reine Formulartabelle ohne JavaScript (CSP
# script-src 'none'): alles prüft der Server.
#
# Speichern (POST, ein Formular, „Alle speichern“):
#   - Es werden nur die Zeilen gespeichert, die im Formular stehen (also die sichtbaren: der
#     Filter ist ein GET-Formular, die Filterwerte hängen an der Adresse des Speicher-Formulars).
#   - Gemeinsame Regeln mit der Einzelseite: _pruefe_und_parse_formular (Zahlen, 0-60/0-40,
#     Suche UND Anzeige), über _ZeilenFormular für die Feldnamen einer Zeile.
#   - Validierungsfehler in IRGENDEINER Zeile: es wird NICHTS gespeichert, die Seite wird aus den
#     abgeschickten Werten neu aufgebaut (alle Eingaben bleiben), die Fehler stehen an der Zeile.
#   - Lost-Update-Schutz je Zeile und Einheit (Punkte einer Disziplin, Status Disqualifiziert/
#     Abbruch): jede Zeile trägt ein verstecktes Feld geladen_<id> mit dem beim Laden sichtbaren
#     Stand. Unveränderte Einheiten werden nicht geschrieben. Eine geänderte Einheit, deren DB-
#     Stand inzwischen vom geladenen abweicht (anderer Richter), wird NICHT überschrieben: die
#     Zeile erscheint mit dem Hinweis „inzwischen von jemand anderem geändert“ und dem aktuellen
#     Wert, die eigene Eingabe bleibt im Feld, bis sie erneut gespeichert wird (_Konflikt); die
#     übrigen Einheiten und Zeilen sind gespeichert (die Meldung nennt beides).
#   - Haken je Konfliktzeile (Marco 25.12.2026): Offene Einheiten stehen mit dem genannten Stand in gezeigt_<id>
#     (_GEZEIGT_FELD). Sie werden nur mit dem Haken „Meinen Wert übernehmen“ (_HAKEN_FELD) gespeichert, sonst bleibt der
#     andere Stand und die Zeile offen. Ohne offene Einheit ist der Haken wirkungslos; er ersetzt weder die
#     Konfliktprüfung noch die Bestätigungsseite. Vorbelegt ist er nur nach „Abbrechen“ auf der Bestätigungsseite.
#   - Disqualifiziert oder (nur nach alter PO) Abbruch ohne Grund: Punkte, die im selben Schritt
#     eingetragen sind, werden geprüft und gespeichert, aber nicht gewertet (Marco 23.12.2026, wie im
#     Desktop); nach einer Rücknahme zählen sie wieder. Ein Abbruch braucht einen Grund. Siehe
#     _punkte_gesperrt.

_HAKEN_FELD = "uebernehmen_"  # + ID
_HAKEN_TEXT = "Meinen Wert übernehmen"
_STATUS_OHNE_HAKEN = (None, "", "")  # geladener Status, der zu keinem Stand passt: ergibt immer einen Konflikt
_TABELLE_MAX_FORMULARFELDER = 10000
_TABELLE_MAX_FORMULARBYTES = 4 * 1024 * 1024
_TABELLE_SAMMELSPEICHERN_UEBER = 200  # wie _SAMMELSPEICHERN_UEBER_TEILNEHMER im Desktop
_ABBRUCH_OHNE_GRUND = db.ABBRUCH_OHNE_GRUND


def _disziplinen_von(teilnehmer: dict) -> list[str]:
    return db.disziplinen_von(teilnehmer)


def _abbruch_code(ergebnis: dict) -> str:
    """"" (kein Abbruch), Code der alten oder neuen PO (aus abbruch_grund oder abbruch_grund_neu,
    db.abbruch_code) oder _ABBRUCH_OHNE_GRUND (Altdaten)."""
    if not ergebnis.get("abbruch"):
        return ""
    return db.abbruch_code(ergebnis) or _ABBRUCH_OHNE_GRUND


#: Auswahl des Grundes einer Disqualifikation (PO5, gilt unabhängig vom Datum): (Code, Listentext).
_DQ_AUSWAHL = [(code, texte[0]) for code, texte in db.DQ_GRUENDE.items()]


def _abbruch_auswahl(neue_po: bool, *gewaehlt: str) -> list[tuple[str, str]]:
    """Abbruchgründe der geltenden PO als (Code, Listentext) für die Auswahl (PO4). Ein gewählter oder
    gespeicherter Code, den diese PO nicht kennt (z. B. „Fehlverhalten“, nachdem das Datum vor den
    Stichtag verlegt wurde), kommt dazu - sonst zeigte die Auswahl „kein Abbruch“ und das nächste
    Speichern löschte den Abbruch still. Nur bekannte Codes, Texte immer aus der PO-Tabelle."""
    auswahl = [(code, texte[0]) for code, texte in db.abbruch_gruende(neue_po).items()]
    for code in gewaehlt:
        if code in db.ALLE_ABBRUCH_CODES and code not in dict(auswahl):
            auswahl.append((code, db.abbruch_listentext(code)))
    return auswahl


def _dq_text(ergebnis: dict) -> str:
    """„disqualifiziert“, mit Grund (PO5) z. B. „disqualifiziert: Sozialverträglichkeit“, wie im Desktop."""
    return db.ergebnis_status_text(db.dq_wert(ergebnis) or db.DQ_OHNE_GRUND, None)


def _tabellen_status_text(ergebnis: dict) -> str:
    """Status wie im Desktop (_gespeicherter_status_text); PO5: mit Grund der Disqualifikation."""
    if text := db.ergebnis_status_text(db.dq_wert(ergebnis), db.abbruch_wert(ergebnis)):
        return text
    if any(ergebnis.get(spalte) is not None for spalten in db.DISZIPLIN_SPALTEN.values() for spalte in spalten):
        return "gespeichert"
    return "noch kein Ergebnis"


def _status_stand_text(status: tuple) -> str:
    """Wie _tabellen_status_text, aber für ein Status-Tupel (_status_tupel) ohne Ergebniszeile."""
    dq, abbruch, _grund = status
    if dq:
        return f"disqualifiziert, {db.dq_wert_text(_dq_wert(status))}"
    if not abbruch:
        return "kein Abbruch, nicht disqualifiziert"
    return db.ergebnis_status_text(None, abbruch)


def _status_aktuell_text(ergebnis: dict) -> str:
    """Gespeicherter Status neben einer offenen Eingabe zu Disqualifiziert/Abbruch. Ohne beides steht das da und nicht,
    ob Punkte gespeichert sind."""
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        return _tabellen_status_text(ergebnis)
    return _status_stand_text((False, "", ""))


def _tabellen_stand(teilnehmer: dict, ergebnis: dict) -> str:
    """Status einer Zeile der Ergebnistabelle in den Worten von „Ergebnisse eintragen“ am PC
    (desktop_ergebnis._zeilenstatus_setzen): „offen“, „n Felder fehlen“, sonst wie _tabellen_status_text."""
    text = _tabellen_status_text(ergebnis)
    if text == "noch kein Ergebnis":
        return "offen"
    if text != "gespeichert":
        return text
    fehlend = sum(ergebnis.get(spalte) is None for d in _disziplinen_von(teilnehmer) for spalte in db.DISZIPLIN_SPALTEN[d])
    return "gespeichert" if not fehlend else "1 Feld fehlt" if fehlend == 1 else f"{fehlend} Felder fehlen"


def _ergebnis_zustand(teilnehmer: dict, ergebnis: dict) -> dict:
    """Der in der Tabelle sichtbare Stand einer Zeile aus der Datenbank: Punkte je Disziplin als
    Text, Disqualifiziert, Abbruchcode, DQ-Grund."""
    punkte = {}
    for disziplin in _disziplinen_von(teilnehmer):
        spalte_suche, spalte_anzeige = db.DISZIPLIN_SPALTEN[disziplin]
        punkte[disziplin] = (_wert_zu_text(ergebnis.get(spalte_suche)), _wert_zu_text(ergebnis.get(spalte_anzeige)))
    dq, abbruch, dq_grund = _status_tupel(ergebnis)
    return {"punkte": punkte, "dq": dq, "abbruch": abbruch, "dq_grund": dq_grund}


def _zustand_status(zustand: dict) -> tuple[bool, str, str]:
    """Status-Tupel (wie _status_tupel) aus einem Zustand von _ergebnis_zustand bzw. _geladen_lesen."""
    return zustand["dq"], zustand["abbruch"], zustand["dq_grund"]


def _geladen_text(teilnehmer: dict, zustand: dict) -> str:
    """Inhalt des versteckten Feldes geladen_<id>: "S,A" je Disziplin (Reihenfolge von
    _disziplinen_von), dann der DQ-Teil (0/1 oder Code des DQ-Grundes, _dq_teil) und der
    Abbruchcode, getrennt durch "|"."""
    punkte = [",".join(zustand["punkte"][d]) for d in _disziplinen_von(teilnehmer)]
    return "|".join([*punkte, _dq_teil(zustand["dq"], zustand["dq_grund"]), zustand["abbruch"]])


def _gezeigt_text(teilnehmer: dict, offen: dict[str, tuple]) -> str:
    """Inhalt des versteckten Feldes gezeigt_<id> (_GEZEIGT_FELD): wie _geladen_text, aber nur mit den offenen Einheiten;
    die übrigen Teile bleiben leer. Ohne offene Einheit leer."""
    if not offen:
        return ""
    status = offen.get(db.BEREICH_STATUS)
    return "|".join([*(",".join(offen.get(d, ())) for d in _disziplinen_von(teilnehmer)),
                     _einzelseite_status_text(*status) if status else "|"])


def _gezeigt_lesen(teilnehmer: dict, roh: str | None) -> dict[str, tuple]:
    """Gegenstück zu _gezeigt_text; fehlende und kaputte Teile gelten als nicht gezeigt."""
    teile = (roh or "").split("|")
    disziplinen = _disziplinen_von(teilnehmer)
    if len(teile) != len(disziplinen) + 2:
        return {}
    stand = {d: _paar_lesen(teil) for d, teil in zip(disziplinen, teile)}
    stand[db.BEREICH_STATUS] = _status_lesen("|".join(teile[-2:]))
    return {einheit: wert for einheit, wert in stand.items() if wert is not None}


def _geladen_lesen(teilnehmer: dict, roh: str | None) -> dict | None:
    """Gegenstück zu _geladen_text. None, wenn das Feld fehlt oder kaputt ist; was daraus folgt, entscheidet
    _geladen_aus_formular."""
    if roh is None:
        return None
    teile = roh.split("|")
    disziplinen = _disziplinen_von(teilnehmer)
    if len(teile) != len(disziplinen) + 2:
        return None
    punkte = {}
    for disziplin, teil in zip(disziplinen, teile):
        suche, trenner, anzeige = teil.partition(",")
        if not trenner:
            return None
        punkte[disziplin] = (suche.strip(), anzeige.strip())
    dq_teil, abbruch = _dq_teil_lesen(teile[-2]), teile[-1]
    if dq_teil is None or not _abbruch_code_gueltig(abbruch):
        return None
    return {"punkte": punkte, "dq": dq_teil[0], "abbruch": abbruch, "dq_grund": dq_teil[1]}


def _geladen_aus_formular(teilnehmer: dict, formular) -> dict | None:
    """Vergleichsstand einer Zeile (Tabelle, Bogen) wie _geladen_lesen, für die offenen Einheiten der auf der Seite
    gezeigte Stand; diese stehen in `offen`. Fehlt geladen_<id>, ist der Stand unbekannt (None); ist es da, aber kaputt,
    passt es zu keinem Stand und jede Eingabe ist ein Konflikt."""
    tid = teilnehmer["id"]
    geladen = _geladen_lesen(teilnehmer, _feld_roh(formular, f"geladen_{tid}"))
    gezeigt = _gezeigt_lesen(teilnehmer, _feld_roh(formular, f"{_GEZEIGT_FELD}{tid}"))
    if geladen is None:
        if not gezeigt and f"geladen_{tid}" not in formular:
            return None
        geladen = {"punkte": {d: _PAAR_PASST_NIE for d in _disziplinen_von(teilnehmer)}, "dq": None, "abbruch": "", "dq_grund": ""}
    return _zustand_mit(geladen, gezeigt) | {"offen": frozenset(gezeigt)}


def _zustand_mit(zustand: dict, einheiten: dict[str, tuple]) -> dict:
    """`zustand` (wie _ergebnis_zustand), in dem die genannten Einheiten ersetzt sind."""
    dq, abbruch, dq_grund = einheiten.get(db.BEREICH_STATUS, _zustand_status(zustand))
    return {"punkte": {d: einheiten.get(d, paar) for d, paar in zustand["punkte"].items()},
            "dq": dq, "abbruch": abbruch, "dq_grund": dq_grund}


class _ZeilenFormular:
    """Sicht auf die Felder EINER Tabellenzeile mit den Feldnamen der Einzelseite
    (suche_<Disziplin>, geladen_suche_<Disziplin> ...), damit _pruefe_und_parse_formular und die
    Lost-Update-Hilfen unverändert wiederverwendet werden: Eingabefelder heißen in der Tabelle
    <name>_<Teilnehmer-ID>, der geladene Stand kommt aus dem einen Feld geladen_<id>."""

    def __init__(self, formular, teilnehmer_id: int, geladen: dict | None):
        self._formular = formular
        self._id = teilnehmer_id
        self._geladen = geladen

    def get(self, name: str, default=None):
        if name.startswith(_GEZEIGT_FELD):  # steckt schon in `geladen` (_geladen_aus_formular)
            return default
        if name.startswith(("geladen_suche_", "geladen_anzeige_")):
            art, _, disziplin = name[len("geladen_"):].partition("_")
            if self._geladen is None or disziplin not in self._geladen["punkte"]:
                return default
            return self._geladen["punkte"][disziplin][0 if art == "suche" else 1]
        return self._formular.get(f"{name}_{self._id}", default)


def _tabellen_teilnehmer(conn, filter_: dict) -> list[dict]:
    """Teilnehmende Teilnehmer, die zum Filter passen, in der Reihenfolge der Tabelle: nach
    Startnummer aufsteigend (UX-Test Web 19.11.2026, C2, Marco; vorher nach Prüfung, dann
    Startnummer), ohne Startnummer am Ende und diese nach Prüfung und Name (Startnummern sind
    eindeutig)."""
    gefunden = []
    for t in db.list_teilnehmer(conn, nur_teilnehmende=True):
        if filter_["lk"] and db.leistungsklasse_label(t) != filter_["lk"]:
            continue
        if filter_["nr"] and str(t["startnummer"] or "") != filter_["nr"]:
            continue
        if filter_["q"] and not _name_passt_zur_suche(t, filter_["q"]):
            continue
        gefunden.append(t)
    gefunden.sort(key=lambda t: (
        t["startnummer"] is None, t["startnummer"] or 0,
        db.pruefung_sortierschluessel(db.leistungsklasse_label(t)), db.sortierschluessel_text(t["nachname"]),
    ))
    return gefunden


def _zeilen_ids_aus_formular(formular) -> list[int]:
    """Teilnehmer-IDs der abgeschickten Zeilen (aus den Feldern geladen_<id>), ohne Doppelte."""
    ids: dict[int, None] = {}
    for name in formular.keys():
        nummer = name[len("geladen_"):]
        if name.startswith("geladen_") and nummer.isascii() and nummer.isdigit() and len(nummer) <= 12:
            ids[int(nummer)] = None
    return list(ids)


def _tabelle_pruefen(formular, ids: list[int], teilnehmer_je_id: dict, neue_po: bool, *,
                     mit_haken: bool) -> tuple[dict, dict]:
    """Phase 1 des Speicherns: liest und prüft alle Zeilen. Liefert ({id: Plan}, {id: Fehlertext});
    gespeichert wird nur, wenn es keinen Fehler gibt. Die Punkte werden auch bei einem gesperrten Start
    (_punkte_gesperrt) geprüft. `neue_po`: gilt für den Termin die neue PO (für den Abbruchgrund). `ohne_haken` im Plan:
    die offenen Einheiten der Zeile, wenn der Haken „Meinen Wert übernehmen“ fehlt (`mit_haken`: nur in der Tabelle)."""
    plaene: dict[int, dict] = {}
    fehler: dict[int, str] = {}
    for tid in ids:
        t = teilnehmer_je_id[tid]
        disziplinen = _disziplinen_von(t)
        geladen = _geladen_aus_formular(t, formular)
        zeile = _ZeilenFormular(formular, tid, geladen)
        dq = _feld_zu_text(formular, f"dq_{tid}") == "1"
        abbruch = _feld_zu_text(formular, f"abbruch_{tid}")
        dq_grund = _feld_zu_text(formular, f"dq_grund_{tid}")
        ohne_haken = (geladen["offen"] if mit_haken and geladen is not None and _feld_zu_text(formular, f"{_HAKEN_FELD}{tid}") != "1"
                      else frozenset())
        status_geladen = None if geladen is None else _zustand_status(geladen)
        if db.BEREICH_STATUS in ohne_haken:
            # Ein stehen gebliebener Grund, der sich nicht mehr speichern lässt, hält die übrigen Zeilen nicht auf.
            status_geladen = (status_geladen[0], abbruch, status_geladen[2])
        status_fehler = _status_fehler(dq, abbruch, dq_grund, status_geladen, neue_po)
        if status_fehler:
            fehler[tid] = status_fehler
            continue
        geladene_werte = _geladene_werte_aus_formular(zeile, disziplinen)
        werte, text = _pruefe_und_parse_formular(zeile, disziplinen, geladene_werte, abbruch=bool(abbruch))
        if text is not None:
            fehler[tid] = text
            continue
        plaene[tid] = {"zeile": zeile, "geladen": geladen, "geladene_werte": geladene_werte,
                       "status": _status_neu(dq, abbruch, dq_grund), "werte": werte, "ohne_haken": ohne_haken}
    return plaene, fehler


def _status_einheiten(plaene: dict) -> dict[int, tuple[tuple, tuple | None]]:
    """{ID: (neuer Status, geladener Status)} aus den Plänen von _tabelle_pruefen. Ein offener Status ohne Haken bekommt
    _STATUS_OHNE_HAKEN: So schreibt ihn niemand, auch nicht nach der Bestätigungsseite."""
    einheiten = {}
    for tid, plan in plaene.items():
        geladen = None if plan["geladen"] is None else _zustand_status(plan["geladen"])
        if db.BEREICH_STATUS in plan["ohne_haken"] and plan["status"] != geladen:
            geladen = _STATUS_OHNE_HAKEN
        einheiten[tid] = plan["status"], geladen
    return einheiten


def _gesammelt_speichern(plaene: dict) -> bool:
    """Viele Zeilen: alles in EINER Transaktion speichern (ganz oder gar nicht)."""
    return len(plaene) > _TABELLE_SAMMELSPEICHERN_UEBER


def _tabellen_fehlerfeld(fehler: str | None, punkte: dict[str, tuple[str, str]]) -> str | None:
    """Name (ohne ID) des Feldes, das der Fehlertext einer Zeile meint: „suche_<Disziplin>“, „anzeige_<Disziplin>“,
    „abbruch“, „dq_grund“ oder „dq“ (das fehlende Häkchen) - Ziel der Sprungmarke und Markierung; None ohne Fehler
    oder wenn er keines dieser Felder meint."""
    if fehler is None:
        return None
    for disziplin, (suche, _anzeige) in punkte.items():
        if disziplin in fehler:
            # „Bitte Suche UND Anzeige eintragen“: das leere Feld
            anzeige_gemeint = fehler.startswith("Anzeigeleistung") or (not fehler.startswith("Suchleistung") and suche.isdigit())
            return f"{'anzeige' if anzeige_gemeint else 'suche'}_{disziplin}"
    if fehler == _DQ_HAEKCHEN_FEHLT_TEXT:
        return "dq"
    return "dq_grund" if "Disqualifi" in fehler else "abbruch" if "Abbruch" in fehler else None


def _tabellenzeile(t: dict, ergebnis: dict, formular=None, fehler: str | None = None, konflikt: list[str] | None = None,
                   offen: _Konflikt | None = None, wieder: bool = False, *, neue_po: bool, mit_haken: bool = False) -> dict:
    """Eine Tabellenzeile fürs Template, ohne `formular` ganz aus der Datenbank. Mit `formular` (dem abgeschickten) stammen
    die Einheiten aus `offen` von dort: Eingaben, Häkchen, Auswahl und in geladen_<id> der ursprünglich geladene Stand;
    der gezeigte steht in gezeigt_<id>. `wieder`: Das Formular wird nur wieder angezeigt (Eingabefehler, „Abbrechen“,
    neue Anmeldung), alle Eingaben und der geladene Stand kommen von dort (wie _zeilen_aus_formular). Status und
    Abbruch-Optionen zeigen immer den gespeicherten Stand. `neue_po`: Abbruchgründe und Sperre der Punkte nach der neuen PO.
    `gesperrt` (Punktefelder nur lesbar) gilt nur für gespeicherte Sperren und nicht für eine Zeile mit Fehler
    oder nicht gespeicherten Punkten: ohne JavaScript ließen sich die Punkte sonst nicht berichtigen.
    `mit_haken` (Tabelle): Eine Zeile mit offenen Einheiten bekommt den Haken."""
    zustand = _ergebnis_zustand(t, ergebnis)
    geladen = _geladen_text(t, zustand)
    dq, abbruch, dq_grund = _zustand_status(zustand)
    punkte = dict(zustand["punkte"])
    einheiten = offen.offen if offen is not None else {}
    gezeigt: dict[str, tuple] = {}
    einst_offen: dict[str, tuple] = {}
    haken_gesetzt = ungespeichert = False
    if formular is not None:
        zeile = _ZeilenFormular(formular, t["id"], None)
        roh = _feld_roh(formular, f"geladen_{t['id']}")
        urspruenglich, vorher = _geladen_lesen(t, roh), _geladen_aus_formular(t, formular)
        schon_gezeigt = _gezeigt_lesen(t, _feld_roh(formular, f"{_GEZEIGT_FELD}{t['id']}"))
        if wieder:
            einst_offen = {d: _PAAR_PASST_NIE for d in punkte if d not in einheiten and _einst_offen(
                _punkte_normal(_disziplin_text_werte(zeile, d)), schon_gezeigt.get(d))}
            status = _status_neu(_feld_zu_text(zeile, "dq") == "1", _feld_zu_text(zeile, "abbruch"), _feld_zu_text(zeile, "dq_grund"))
            if db.BEREICH_STATUS not in einheiten and _einst_offen(status, schon_gezeigt.get(db.BEREICH_STATUS)):
                einst_offen[db.BEREICH_STATUS] = _status_passt_nie(status[1])
        if urspruenglich is None and (wieder or einheiten):
            geladen = roh or ""
        elif wieder or einheiten:
            geladen = _geladen_text(t, _zustand_mit(vorher if wieder else zustand, {
                e: urspruenglich["punkte"].get(e, _zustand_status(urspruenglich)) for e in (*einheiten, *einst_offen)}))
        gezeigt = {**einheiten, **einst_offen}
        if offen is not None and offen.dq_bleibt:  # nicht als gezeigt führen: Speichern ergibt wieder einen Konflikt
            gezeigt.pop(db.BEREICH_STATUS)
            if db.BEREICH_STATUS in schon_gezeigt:
                gezeigt[db.BEREICH_STATUS] = schon_gezeigt[db.BEREICH_STATUS]
        # Vorbelegt nur nach „Abbrechen“, und nur wenn er noch genau den genannten Stand ersetzt.
        haken_gesetzt = (_DQ_ABBRECHEN in formular and _feld_zu_text(formular, f"{_HAKEN_FELD}{t['id']}") == "1"
                         and all(schon_gezeigt.get(e) == stand for e, stand in einheiten.items()))
        if wieder or db.BEREICH_STATUS in einheiten:
            dq = _feld_zu_text(formular, f"dq_{t['id']}") == "1"
            abbruch = _feld_zu_text(formular, f"abbruch_{t['id']}")
            dq_grund = _feld_zu_text(formular, f"dq_grund_{t['id']}")
        for disziplin in punkte:
            if wieder or disziplin in einheiten:
                punkte[disziplin] = _disziplin_text_werte(zeile, disziplin)
        ungespeichert = (_status_neu(dq, abbruch, dq_grund) != _zustand_status(zustand)
                         or any(_punkte_normal(paar) != zustand["punkte"][d] for d, paar in punkte.items()))
    if (db.BEREICH_STATUS in einheiten or db.BEREICH_STATUS in einst_offen) and not dq and fehler != _DQ_HAEKCHEN_FEHLT_TEXT:
        dq_grund = ""  # sonst verlangte das nächste Speichern das Häkchen dazu (_status_fehler)
    punkte_offen = any(d in einheiten for d in punkte)
    gesperrt = (fehler is None and not punkte_offen and _punkte_gesperrt(dq, abbruch, neue_po=neue_po)
                and _punkte_gesperrt(*_zustand_status(zustand), neue_po=neue_po))
    return {
        "id": t["id"],
        "teilnehmer": t,
        "label": db.leistungsklasse_label(t),
        "geladen": geladen,
        "gezeigt": _gezeigt_text(t, gezeigt),
        "punkte": [
            {"disziplin": d, "aktiv": d in punkte, "offen": d in einheiten,
             "suche": punkte[d][0] if d in punkte else "", "anzeige": punkte[d][1] if d in punkte else ""}
            for d in db.ALLE_DISZIPLINEN
        ],
        "dq": dq,
        "abbruch": abbruch,
        "dq_grund": dq_grund,
        "abbruch_gruende": _abbruch_auswahl(neue_po, abbruch, zustand["abbruch"]),
        "gesperrt": gesperrt,
        "punkte_offen": punkte_offen,
        "status_offen": db.BEREICH_STATUS in einheiten,
        "ungespeichert": ungespeichert,
        "haken": mit_haken and bool(einheiten),
        "haken_gesetzt": haken_gesetzt,
        # „ohne Grund“ gibt es nur als Altdatum und wird nur dann angeboten (wie im Desktop).
        "abbruch_ohne_grund": abbruch == _ABBRUCH_OHNE_GRUND or zustand["abbruch"] == _ABBRUCH_OHNE_GRUND,
        "status": _tabellen_stand(t, ergebnis),
        "status_aktuell": _status_aktuell_text(ergebnis),
        "fehler": fehler,
        "fehlerfeld": _tabellen_fehlerfeld(fehler, punkte),
        "konflikt": konflikt,
    }


def _letzter_sonntag(jahr: int, monat: int) -> int:
    """Tag des letzten Sonntags im Monat (für März und Oktober, je 31 Tage)."""
    return 31 - (datetime(jahr, monat, 31).weekday() + 1) % 7


def _deutsche_zeit(zeitpunkt: datetime) -> datetime:
    """Zeitpunkt (mit Zeitzone) in deutscher Zeit. Der Container läuft in UTC (Marco nach der QS in U13:
    sonst zeigte „am TT.MM.“ kurz nach Mitternacht den Vortag). Mit Zonendaten über zoneinfo; fehlen sie
    (schlankes Image, Windows ohne tzdata), nach der EU-Regel: Sommerzeit vom letzten Sonntag im März
    bis zum letzten Sonntag im Oktober, jeweils 01:00 UTC."""
    try:
        from zoneinfo import ZoneInfo
        return zeitpunkt.astimezone(ZoneInfo("Europe/Berlin"))
    except (ImportError, KeyError, OSError, ValueError):  # ZoneInfoNotFoundError ist ein KeyError
        return _deutsche_zeit_nach_eu_regel(zeitpunkt)


def _deutsche_zeit_nach_eu_regel(zeitpunkt: datetime) -> datetime:
    """Rückfall von _deutsche_zeit ohne Zonendaten: MEZ bzw. MESZ nach der EU-Regel (siehe dort)."""
    utc = zeitpunkt.astimezone(timezone.utc)
    beginn = datetime(utc.year, 3, _letzter_sonntag(utc.year, 3), 1, tzinfo=timezone.utc)
    ende = datetime(utc.year, 10, _letzter_sonntag(utc.year, 10), 1, tzinfo=timezone.utc)
    stunden = 2 if beginn <= utc < ende else 1
    return utc.astimezone(timezone(timedelta(hours=stunden)))


def _vor_wann(zeitpunkt_iso: str, jetzt: datetime | None = None) -> str:
    """„gerade eben“, „vor 5 Min.“, „vor 2 Std.“ oder „am 20.11.“ (Datum in deutscher Zeit) - relativ
    statt Uhrzeit, damit der Text auch ohne Zeitzonen-Kenntnis des Lesers stimmt."""
    try:
        zeitpunkt = datetime.fromisoformat(zeitpunkt_iso)
    except (TypeError, ValueError):
        return "?"
    if zeitpunkt.tzinfo is None:
        zeitpunkt = zeitpunkt.replace(tzinfo=timezone.utc)
    jetzt = jetzt or datetime.now(timezone.utc)
    sekunden = (jetzt - zeitpunkt).total_seconds()
    if sekunden < 60:
        return "gerade eben"
    if sekunden < 3600:
        return f"vor {int(sekunden // 60)} Min."
    if sekunden < 24 * 3600:
        return f"vor {int(sekunden // 3600)} Std."
    ortszeit = _deutsche_zeit(zeitpunkt)
    return f"am {ortszeit.day:02d}.{ortszeit.month:02d}."


def _zuletzt_texte(aenderungen: dict[str, tuple[str, str]] | None) -> tuple[str | None, str | None]:
    """(Kurztext der letzten Änderung, Einzelheiten je Bereich) für eine Tabellenzeile (nur Admins, B6)."""
    if not aenderungen:
        return None, None
    reihenfolge = list(db.ALLE_DISZIPLINEN) + [db.BEREICH_STATUS]
    eintraege = sorted(aenderungen.items(), key=lambda e: reihenfolge.index(e[0]) if e[0] in reihenfolge else 99)
    bereich, (name, zeit) = max(aenderungen.items(), key=lambda e: e[1][1])
    kurz = f"zuletzt {name}, {_vor_wann(zeit)} ({bereich})"
    einzeln = "; ".join(f"{b}: {n}, {_vor_wann(z)}" for b, (n, z) in eintraege)
    return kurz, einzeln


def _anzahl(anzahl: int, einzahl: str, mehrzahl: str) -> str:
    """„1 Zeile“ / „3 Zeilen“ - Zählwort passend zur Anzahl."""
    return f"{anzahl} {einzahl if anzahl == 1 else mehrzahl}"


def _gespeichert_text(anzahl: int) -> str:
    """UX-Test Web 19.11.2026 (B3): verständlich statt „n Zeile(n) gespeichert.“"""
    return f"Gespeichert: {anzahl} Teilnehmer."


def _sprungmarken(ids, sichtbare: list[dict], ziel: str) -> Markup:
    """„ Zur Zeile: Start-Nr. 5, Start-Nr. 32.“ - Links auf #<ziel>-<id> zu den genannten sichtbaren Zeilen in der
    Reihenfolge der Tabelle, ohne Startnummer mit dem Namen; leer, wenn keine davon zu sehen ist."""
    marken = [Markup('<a href="#{}-{}">{}</a>').format(
        ziel, t["id"], f"Start-Nr. {t['startnummer']}" if t.get("startnummer") else f"{t['nachname']}, {t['vorname']}")
        for t in sichtbare if t["id"] in ids]
    return Markup(" Zur Zeile: {}.").format(Markup(", ").join(marken)) if marken else Markup("")


def _tabellen_fehlermeldung(fehler_je_id: dict[int, str], sichtbare: list[dict]) -> Markup:
    """UX-Test Web 12/2026 (W2): obere Meldung bei Fehlerzeilen mit Sprungmarken (ohne Skript) zu jeder
    Fehlerzeile, in der Reihenfolge der Tabelle: „Start-Nr. 32“, ohne Startnummer der Name. Seit 25.12.2026 führen
    sie zum betroffenen Feld (#feld-<id>, _tabellen_fehlerfeld), am Handy lag es sonst seitlich außer Sicht.
    Gespeichert wird weiterhin nichts (W3: alles oder nichts)."""
    return Markup("Es wurde nichts gespeichert: {} mit Fehlern (rot markiert).{} Alle Eingaben stehen noch in "
                  "der Tabelle.").format(_anzahl(len(fehler_je_id), "Zeile", "Zeilen"),
                                         _sprungmarken(fehler_je_id, sichtbare, "feld"))


def _tabellen_konfliktmeldung(konflikte: dict[int, _Konflikt]) -> str:
    """Meldung über der Tabelle: wie viele Zeilen inzwischen geändert sind und wie vielen nur der Haken fehlt. „von jemand
    anderem“ steht nur da, wenn keine davon eine Folge der eigenen Änderung an einem anderen Start ist."""
    geaendert = [k.ursachen for k in konflikte.values() if k.ursachen not in ({_OHNE_HAKEN}, {_WIEDER})]
    ohne_haken = sum(k.ursachen == {_OHNE_HAKEN} for k in konflikte.values())
    wieder = sum(k.ursachen == {_WIEDER} for k in konflikte.values())
    saetze = []
    if geaendert:
        von = "" if any(_EIGEN in ursachen for ursachen in geaendert) else "von jemand anderem "
        saetze.append(f"Bei {_anzahl(len(geaendert), 'Teilnehmer', 'Teilnehmern')} wurde inzwischen {von}etwas geändert; "
                      "diese Werte wurden NICHT überschrieben (gelb markiert).")
    if ohne_haken:
        saetze.append(f"Bei {_anzahl(ohne_haken, 'Teilnehmer', 'Teilnehmern')} fehlt der Haken „{_HAKEN_TEXT}“: Deine "
                      "Eingabe ist dort nicht gespeichert (gelb markiert).")
    if wieder:
        saetze.append(f"{_anzahl(wieder, 'Zeile', 'Zeilen')} mit offenem Konflikt: Dort ist inzwischen etwas anderes "
                      "gespeichert (gelb markiert).")
    return " ".join(saetze)


def _bogen_ziel(wert: str | None, teilnehmer_je_id: dict) -> tuple[int, str] | None:
    """Wert des Knopfs „Bogen“ der Tabelle („<Teilnehmer-ID>:<Disziplin>“) -> (ID, Disziplin), nur
    für einen teilnehmenden Teilnehmer dieses Termins und eine seiner Disziplinen, sonst None."""
    tid_text, trenner, disziplin = (wert or "").partition(":")
    if not trenner or not (tid_text.isascii() and tid_text.isdigit()) or len(tid_text) > 12:
        return None
    t = teilnehmer_je_id.get(int(tid_text))
    if t is None or disziplin not in _disziplinen_von(t):
        return None
    return t["id"], disziplin


# --- Benutzte Bewertungsbögen als Sammel-PDF (/ergebnisse/boegen.pdf) --------------------
#
# Marco 18.11.2026: ein Knopf in der Ergebnistabelle lädt alle BENUTZTEN Bewertungsbögen (Papierlayout
# wie am Desktop, mit eingetragenen Punkten, Status und Notizen) als eine PDF. Benutzt heißt: der
# Teilnehmer hat mindestens einen Punktwert, Disqualifiziert/Abbruch oder eine Notiz. Der Filter der
# Tabelle (lk, nr, q) gilt unverändert; gedruckt wird der GESPEICHERTE Stand (nicht gespeicherte
# Eingaben der Tabelle fehlen). Reihenfolge nach Startnummer, ED 1 Blatt, Dreikampf 2 Seiten - außer ein
# teilweise bewerteter Dreikampf ohne Status: dann nur die Blätter der benutzten Disziplinen (UX-Test Web
# 19.11.2026, G1; pdf_export.erstelle_alle_bewertungsboegen_pdf, nur_benutzte_disziplinen).
# pdf_export (reportlab) wird erst beim Aufruf importiert, damit die Web-App auch ohne reportlab startet.

_BOEGEN_PDF_HINWEISE = {
    "keine": "Keine benutzten Bewertungsbögen: Für die gewählten Teilnehmer ist noch nichts eingetragen "
             "(weder Punkte noch Disqualifikation, Abbruch oder Notiz).",
    "fehler": "Die PDF konnte nicht erstellt werden. Bitte später noch einmal versuchen; "
              "bleibt der Fehler, bitte den Administrator informieren.",
}


def _bogen_benutzt(ergebnis: dict | None) -> bool:
    """Hat dieser Teilnehmer einen Eintrag, der einen Bogen lohnt: Punktwert, Disqualifiziert,
    Abbruch oder eine Notiz (Leerraum zählt nicht)?"""
    if not ergebnis:
        return False
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        return True
    if any(ergebnis.get(spalte) is not None for spalten in db.DISZIPLIN_SPALTEN.values() for spalte in spalten):
        return True
    if any(ergebnis.get(spalte) is not None for spalte in db.SKIZZEN_SPALTEN):  # Skizze, B21
        return True
    return any(_notiz_text(ergebnis.get(spalte)) for spalte in db.NOTIZ_SPALTEN.values())


# --- Online-Bewertungsbogen (/bewertungsbogen/<id>/<Disziplin>) -------------------------
#
# Marco 18.11.2026: ein ausfüllbarer Bogen je Disziplin, geöffnet über den Knopf „Bogen“ in der
# Ergebnistabelle (bei Dreikampf je Richter sein Blatt für seine Disziplin, bei ED nur die eigene).
# Layout wie der Papierbogen (pdf_export._bewertungsabschnitt), aber eine reine Formularseite
# ohne JavaScript (CSP script-src 'none'). Die Punkte landen in denselben Ergebnisspalten wie in
# der Tabelle; die Notiz zum Bogen (Position des Gegenstands, Besonderheiten) liegt je Disziplin
# in ergebnisse.notiz_* (db.NOTIZ_SPALTEN).
#
# Die Regeln der Tabelle gelten auch hier, weil der Bogen sie wiederverwendet: der Teilnehmer
# erscheint dafür als Einzeldisziplin-Teilnehmer der einen Disziplin (_bogen_sicht), und die Felder
# heißen wie in der Tabelle (suche_<Disziplin>_<id>, dq_<id>, abbruch_<id>, geladen_<id>) - so
# prüfen und schreiben _tabelle_pruefen/_tabelle_schreiben ausschließlich diese Disziplin, die
# anderen Disziplinen eines Dreikampf-Teilnehmers bleiben unangetastet. Dazu kommen die Notiz
# (Lost-Update-Schutz über geladen_notiz_<id>, bei Konflikt wird nichts überschrieben) und seit
# 19.11.2026 die Herkunft (?von=liste|teilnehmer, Rückweg über _bogen_ruecksprung). Seit 21.11.2026
# blättert „Speichern, nächster Start“ zur nächsten Startnummer derselben Disziplin
# (_naechster_start, _vorheriger_start_text, _letzter_start_hinweis).

_BOGEN_NOTIZ_FELD = "notiz_{}"
_BOGEN_NOTIZ_GELADEN = "geladen_notiz_{}"

# Skizze (B21, Marco 05.12.2026): Position des Gegenstands (3x3-Raster bzw. Behältnis-Nr.) und Kammer-Nr.
# als reine Formularfelder; geladen_skizze_<id> hält „Position,Kammer“ beim Laden (Lost-Update-Schutz).
_BOGEN_POSITION_FELD = "position_{}"
_BOGEN_KAMMER_FELD = "kammer_{}"
_BOGEN_SKIZZE_GELADEN = "geladen_skizze_{}"

#: Beschriftung der Felder des 3x3-Rasters (für Screenreader), zeilenweise von links oben.
_RASTER_BESCHRIFTUNG = (
    "oben links", "oben Mitte", "oben rechts",
    "Mitte links", "Mitte", "Mitte rechts",
    "unten links", "unten Mitte", "unten rechts",
)


def _bogen_sicht(teilnehmer: dict, disziplin: str) -> dict:
    """Der Teilnehmer, wie ihn die Tabellen-Hilfen für den Bogen sehen sollen: als Einzeldisziplin
    der einen Disziplin (so gibt _disziplinen_von nur sie zurück)."""
    return dict(teilnehmer, art="ED", disziplin=disziplin)


def _notiz_text(text: str | None) -> str:
    """Notiz in der Form, in der sie gespeichert und verglichen wird: einheitliche Zeilenenden
    (Browser schicken beim Absenden CRLF) und ohne Leerraum am Rand (wie db.setze_notiz)."""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _bogen_zusammenfassung(teilnehmer: dict, ergebnis: dict, disziplin: str) -> dict:
    """Gespeicherter Stand für die Anzeige unter dem Bogen: Gesamtpunktzahl der Disziplin (nur,
    wenn Suche UND Anzeige da sind), Status und die Wertnote nach shs_core. Bei ED ist das die
    Wertnote der Prüfung, bei DK braucht sie alle drei Disziplinen. Bei Disqualifiziert/Abbruch
    gibt es keine Wertnote aus den Punkten (wie in db.berechne_auswertung). Vollständigkeit und
    Wertnote kommen aus db (disziplin_punkte, wertnote_aus_punkten) - eine Regel für alle."""
    gesamt = db.disziplin_punkte(ergebnis, disziplin)
    wertnote = None
    hinweis = None
    if not (ergebnis.get("disqualifiziert") or ergebnis.get("abbruch")):
        wertnote = db.wertnote_aus_punkten(teilnehmer, ergebnis)
        if wertnote is None and teilnehmer["art"] != "ED":
            hinweis = ("Die Wertnote des Dreikampfs steht fest, sobald für alle drei Disziplinen "
                       "Suche und Anzeige eingetragen sind.")
    # Stand dieser Disziplin, nicht des ganzen Starts: nie „gespeichert“, solange hier etwas fehlt. Wie weit der
    # Dreikampf insgesamt ist, steht daneben (`fortschritt`). Disqualifikation und Abbruch gelten für die ganze Prüfung.
    fortschritt = None
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        status = schild = _tabellen_status_text(ergebnis)
    else:
        fehlend = sum(ergebnis.get(spalte) is None for spalte in db.DISZIPLIN_SPALTEN[disziplin])
        status, schild = (("gespeichert", f"{disziplin} gespeichert"), ("1 Feld fehlt", f"{disziplin}: 1 Feld fehlt"),
                          ("offen", f"{disziplin} noch offen"))[fehlend]
        disziplinen = _disziplinen_von(teilnehmer)
        if len(disziplinen) > 1:
            fertig = sum(db.disziplin_punkte(ergebnis, d) is not None for d in disziplinen)
            fortschritt = f"{fertig} von {len(disziplinen)} Disziplinen"
    # W12 (UX-Test Web 12/2026): `dq` - die Gesamtpunktzahl steht da, wird aber nicht gewertet.
    return {"gesamt": gesamt, "status": status, "schild": schild, "fortschritt": fortschritt, "wertnote": wertnote,
            "wertnote_hinweis": hinweis, "teilbewertung": None, "dq": bool(ergebnis.get("disqualifiziert"))}


def _bogen_gespeichert_text(teilnehmer: dict, ergebnis: dict, disziplin: str) -> str:
    """W17/W21 (UX-Test Web 12/2026): Bestätigung nach „Nur speichern“ mit Start-Nr., Gesamtpunktzahl
    und Status - am Tablet stehen beide sonst erst ganz unten."""
    nummer = f"Start-Nr. {teilnehmer['startnummer']}, " if teilnehmer.get("startnummer") else ""
    zusammenfassung = _bogen_zusammenfassung(teilnehmer, ergebnis, disziplin)
    teile = []
    if zusammenfassung["gesamt"] is not None:
        nicht_gewertet = " (wird nicht gewertet)" if zusammenfassung["dq"] else ""
        teile.append(f"Gesamtpunktzahl {disziplin}: {zusammenfassung['gesamt']}{nicht_gewertet}")
    teile.append(f"Status: {zusammenfassung['status']}")
    return f"Gespeichert: {nummer}{teilnehmer['nachname']}, {teilnehmer['vorname']}. {', '.join(teile)}."


def _dk_teilbewertung(conn, teilnehmer: dict, ergebnis: dict, neue_po: bool) -> dict | None:
    """Funktionstest 12/2026 (B5): Teilbewertung eines Dreikampfs nach einem Abbruch für die
    Zusammenfassung des Bogens, wie im PDF-Bogen (pdf_export, Zeile „Pkt. Trümmer … GESAMT“). Die
    Summe kommt aus db.berechne_auswertung (eine Regel: ob es eine Teilbewertung gibt und was zählt);
    je Disziplin nach der neuen PO die eingetragenen Teilpunkte („–“ ohne Eintrag), nach der alten PO
    nur vollständige Disziplinen. None ohne Teilbewertung (kein DK, kein Abbruch, disqualifiziert,
    alte PO ohne Grund)."""
    if teilnehmer["art"] != "DK" or not ergebnis.get("abbruch") or ergebnis.get("disqualifiziert"):
        return None
    fertig, _ausstehend = db.berechne_auswertung(conn)
    eintrag = next((e for e in fertig if e.id == str(teilnehmer["id"])), None)
    if eintrag is None or not eintrag.wertnote.teilbewertung:
        return None
    je_disziplin = [(d, "–" if p is None else str(p)) for d, p in db.teilpunkte_je_disziplin(ergebnis, neue_po).items()]
    return {"je_disziplin": je_disziplin, "gesamt": eintrag.wertnote.punkte}


def _notiz_kurz(notiz: str) -> str:
    einzeilig = " ".join(notiz.split())
    return "leer" if not notiz else f"„{einzeilig if len(einzeilig) <= 60 else einzeilig[:60].rstrip() + ' …'}“"


def _skizze_beschreiben(disziplin: str, werte: tuple) -> str:
    """(Position, Kammer) als Text für Meldungen, z. B. „Feld 9, unten rechts“ oder „Behältnis 3, Kammer 2“."""
    position, kammer = werte
    if disziplin != "Behältnisstrecke":
        return "keine Angabe" if position is None else f"Feld {position}, {_RASTER_BESCHRIFTUNG[position - 1]}"
    teile = [f"{was} {wert}" for was, wert in (("Behältnis", position), ("Kammer", kammer)) if wert is not None]
    return ", ".join(teile) or "keine Angabe"


def _skizze_gespeichert(ergebnis: dict, disziplin: str) -> tuple:
    """Gespeicherte Skizzen-Angabe der Disziplin als (Position, Kammer) (Kammer None außer Behältnis)."""
    werte = tuple(ergebnis.get(s) for s in db.skizzen_spalten(disziplin))
    return werte + (None,) * (2 - len(werte))


def _skizze_text_fuer_formular(werte: tuple) -> str:
    """(Position, Kammer) als Text des versteckten Feldes geladen_skizze_<id>, z. B. „3,“."""
    return ",".join("" if w is None else str(w) for w in werte)


def _skizze_geladen(roh: str | None, disziplin: str, stufe) -> tuple | None:
    """Liest geladen_skizze_<id> bzw. gezeigt_skizze_<id>; fehlt das Feld, None (= Stand unbekannt), ist es kaputt,
    _PAAR_PASST_NIE (= jede Eingabe ist ein Konflikt)."""
    if roh is None:
        return None
    try:
        return db.pruefe_skizze(disziplin, stufe, *roh.split(",")) if roh.count(",") == 1 else _PAAR_PASST_NIE
    except ValueError:
        return _PAAR_PASST_NIE


_BOGEN_HERKUNFT_TEXT = {"liste": "zur Teilnehmerliste", "teilnehmer": "zur Seite des Teilnehmers"}


def _starts_der_disziplin(conn, disziplin: str, filter_: dict) -> list[dict]:
    """Teilnehmende Starts mit dieser Disziplin in der Reihenfolge der Tabelle, innerhalb ihres Filters."""
    tabellen_filter = {schluessel: filter_.get(schluessel, "") for schluessel in ("lk", "nr", "q")}
    return [t for t in _tabellen_teilnehmer(conn, tabellen_filter) if disziplin in _disziplinen_von(t)]


def _naechste_disziplin(ergebnis: dict, disziplin: str, andere: list[str]) -> str | None:
    """Disziplin für den zweiten Knopf in der festen Leiste („Speichern, weiter mit …“): beim Dreikampf die nächste
    noch nicht vollständige nach `disziplin`, nach der letzten wieder von vorn. None, wenn keine fehlt oder der Start
    disqualifiziert bzw. abgebrochen ist; die Knöpfe unter der Leiste gibt es trotzdem."""
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        return None
    position = db.ALLE_DISZIPLINEN.index(disziplin)
    reihe = [*db.ALLE_DISZIPLINEN[position + 1:], *db.ALLE_DISZIPLINEN[:position]]
    return next((d for d in reihe if d in andere and db.disziplin_punkte(ergebnis, d) is None), None)


def _naechster_start(conn, teilnehmer_id: int, disziplin: str, filter_: dict) -> int | None:
    """ID des nächsten Starts derselben Disziplin für „Speichern, nächster Start“ (Marco
    21.11.2026): der nächste teilnehmende Teilnehmer in der Reihenfolge der Tabelle (nach
    Startnummer, ohne Startnummer am Ende), der diese Disziplin hat - bewertet oder nicht. Kam der
    Bogen aus einer gefilterten Tabelle (lk, nr, q in `filter_`), wird innerhalb dieses Filters
    geblättert (Marco 21.11.2026: „was der Richter gerade sieht“). None nach dem letzten."""
    reihe = [t["id"] for t in _starts_der_disziplin(conn, disziplin, filter_)]
    if teilnehmer_id not in reihe:
        return None
    position = reihe.index(teilnehmer_id)
    return reihe[position + 1] if position + 1 < len(reihe) else None


def _naechster_teilnehmer(conn, teilnehmer_id: int, disziplin: str, filter_: dict) -> dict | None:
    """Teilnehmer des nächsten Starts (für den Hinweis unter dem Hauptknopf), None beim letzten."""
    naechster = _naechster_start(conn, teilnehmer_id, disziplin, filter_)
    return db.get_teilnehmer(conn, naechster) if naechster is not None else None


def _naechster_zusatz(conn, naechster: dict | None, disziplin: str) -> str | None:
    """W8 (UX-Test Web 12/2026): Kennzeichnung hinter „Danach: …“, wenn der nächste Start schon erledigt ist -
    „disqualifiziert“, „Abbruch“ oder „Trümmerfeld schon eingetragen“ (Suche und Anzeige dieser Disziplin; der
    Dreikampf kann trotzdem erst teilweise bewertet sein)."""
    if naechster is None:
        return None
    ergebnis = db.get_ergebnis(conn, naechster["id"]) or {}
    if ergebnis.get("disqualifiziert"):
        return "disqualifiziert"
    if ergebnis.get("abbruch"):
        return "Abbruch"
    if db.disziplin_punkte(ergebnis, disziplin) is not None:
        return f"{disziplin} schon eingetragen"
    return None


# --- Nicht gespeicherte Eingaben nach abgelaufener Anmeldung ----------------------------------------
#
# Trifft ein Ergebnis-Formular auf eine abgelaufene Anmeldung, wird nichts gespeichert. Die Anmeldeseite nennt dann
# die geänderten Werte aus genau dieser Anfrage und nimmt sie signiert in einem versteckten Feld mit (nicht im
# Sitzungs-Cookie, nichts bleibt auf dem Server): je geändertem Start die Punkte- und Statusfelder samt geladenem Stand,
# Notiz und Skizze nur, wenn sie geändert sind. Das Feld ist signiert, nicht verschlüsselt. Der Suchfilter der Tabelle geht
# in eigenen Feldern daneben mit (_FILTER_FELD); er bestimmt nur, was die Seite danach zeigt. Nach der Anmeldung führt ein
# Knopf zurück zum selben Formular; dort stehen die Eingaben wieder, gespeichert wird erst mit dem Speichern-Knopf und den
# üblichen Prüfungen. Ohne Anmeldung liest dieser Weg nichts aus der Datenbank und nennt weder Termin noch Teilnehmer.

_EINGABEN_FELD = "eingaben"
_FILTER_FELD = "filter_"  # + lk, nr, q (_tabellen_filter)
_EINGABEN_SALZ = "shs-eingaben-v1"
_EINGABEN_MAX_ZEICHEN = 200_000  # vor und nach dem Verpacken

# Ohne gültige Anmeldung wird ein größeres Formular gar nicht erst gelesen bzw. ausgewertet.
_EINGABEN_MAX_BYTES = 500_000
_EINGABEN_MAX_FELDER = 10_000
_EINGABEN_MAX_WERTE = 40

#: Formulare mit Ergebnissen; nur zu ihnen führt der Weg zurück.
_EINGABEN_ANSICHTEN = ("ergebnis_erfassen", "bewertungsbogen", "ergebnistabelle")


class _Eingaben(NamedTuple):
    """Geänderte Eingaben eines Ergebnis-Formulars (_eingaben_lesen)."""

    werte: list[tuple[str, str]]  # (Beschriftung, eingegebener Wert)
    felder: list[tuple[str, str]]  # die Formularfelder dazu, mit denen sich das Formular wieder anzeigen lässt
    zeilen: dict[str, int]  # Teilnehmer-ID -> Nummer der Tabellenzeile


def _eingaben_lesen(ansicht: str, form, zeilen: dict[str, int] | None = None) -> _Eingaben:
    """Die gegenüber dem geladenen Stand geänderten Eingaben, nur aus dem Formular selbst. Die Tabelle nennt statt Namen
    die Zeile, sie stehen nicht im Formular; `zeilen` sind die schon vergebenen Nummern."""
    werte: list[tuple[str, str]] = []
    namen = [_TERMIN_FELD]
    punkte = [f"{art}_{d}" for d in db.ALLE_DISZIPLINEN for art in ("suche", "anzeige")]
    status = ["dq", "dq_grund", "abbruch"]

    def ergebnis(zeilen: dict[str, int]) -> _Eingaben:
        return _Eingaben(werte, [(name, form[name]) for name in namen if name in form], zeilen)

    def vergleichen(vorsatz: str, zeile, punkte_geladen: dict, status_geladen: tuple | None) -> None:
        for disziplin in db.ALLE_DISZIPLINEN:
            for nr, (art, name) in enumerate((("suche", "Suche"), ("anzeige", "Anzeige"))):
                wert = _feld_roh(zeile, f"{art}_{disziplin}")
                if wert is not None and wert != (punkte_geladen.get(disziplin) or ("", ""))[nr]:
                    werte.append((f"{vorsatz}{disziplin}, {name}", wert or "(leer)"))
        dq, abbruch, grund = (_feld_zu_text(zeile, "dq") == "1", _feld_zu_text(zeile, "abbruch"),
                              _feld_zu_text(zeile, "dq_grund"))
        vorher = status_geladen or (False, "", "")
        if (dq, grund) != (vorher[0], vorher[2]):
            text = db.DQ_GRUENDE[grund][0] if grund in db.DQ_GRUENDE else "ohne Grund"
            werte.append((f"{vorsatz}Disqualifiziert", f"{'ja' if dq else 'nein'}{f', {text}' if dq or grund else ''}"))
        if abbruch != vorher[1]:
            werte.append((f"{vorsatz}Abbruch", (db.abbruch_listentext(abbruch) or "ohne Grund") if abbruch else "kein Abbruch"))

    if ansicht == "ergebnis_erfassen":
        abgeschickt = _einzelseite_status_lesen(form)
        vergleichen("", form, {d: tuple(w or "" for w in paar) for d, paar in _geladene_werte_aus_formular(
            form, list(db.ALLE_DISZIPLINEN)).items()}, abgeschickt["geladen"] if abgeschickt else None)
        namen += [*punkte, *status, *(f"geladen_{name}" for name in punkte), "geladen_status",
                  *(f"{_GEZEIGT_FELD}{name}" for name in (*db.ALLE_DISZIPLINEN, "status"))]
        return ergebnis({})
    geaendert: dict[str, int] = {}
    for nummer, tid in enumerate(_zeilen_ids_aus_formular(form), 1):
        nummer = (zeilen or {}).get(str(tid), nummer)
        vorher_genannt = len(werte)
        disziplinen = [d for d in db.ALLE_DISZIPLINEN if f"suche_{d}_{tid}" in form]
        roh = form.get(f"geladen_{tid}") or ""
        art = "DK" if roh.count("|") > 2 else "ED"
        geladen = (_geladen_aus_formular({"id": tid, "art": art, "disziplin": disziplinen[0]}, form)
                   if disziplinen else None)
        vergleichen(f"Zeile {nummer}: " if ansicht == "ergebnistabelle" else "", _ZeilenFormular(form, tid, geladen),
                    geladen["punkte"] if geladen else {}, _zustand_status(geladen) if geladen else None)
        notiz = _notiz_text(form.get(_BOGEN_NOTIZ_FELD.format(tid)))
        gezeigt = f"{_GEZEIGT_FELD}notiz_{tid}"
        if notiz != _notiz_text(form.get(gezeigt if gezeigt in form else _BOGEN_NOTIZ_GELADEN.format(tid))):
            werte.append(("Notiz", notiz or "(leer)"))
            namen += [_BOGEN_NOTIZ_FELD.format(tid), _BOGEN_NOTIZ_GELADEN.format(tid), gezeigt]
        skizze = tuple(_feld_zu_text(form, feld.format(tid)) for feld in (_BOGEN_POSITION_FELD, _BOGEN_KAMMER_FELD))
        gezeigt = f"{_GEZEIGT_FELD}skizze_{tid}"
        vorher = ((form.get(gezeigt) or form.get(_BOGEN_SKIZZE_GELADEN.format(tid)) or "").split(",") + ["", ""])[:2]
        if skizze != tuple(vorher):
            werte.append(("Position des Gegenstands", " / Kammer ".join(teil for teil in skizze if teil) or "keine Angabe"))
            namen += [feld.format(tid) for feld in (_BOGEN_POSITION_FELD, _BOGEN_KAMMER_FELD, _BOGEN_SKIZZE_GELADEN)] + [gezeigt]
        if len(werte) > vorher_genannt:
            geaendert[str(tid)] = nummer
            namen += [f"{name}_{tid}" for name in ("geladen", _GEZEIGT_FELD.rstrip("_"), *punkte, *status)]
    return ergebnis(geaendert)


def _eingaben_anzeige(werte: list[tuple[str, str]]) -> dict:
    """Vorlagenwerte für die Liste der Eingaben: höchstens _EINGABEN_MAX_WERTE und die Zahl der weiteren."""
    return {"werte": werte[:_EINGABEN_MAX_WERTE], "weitere": max(0, len(werte) - _EINGABEN_MAX_WERTE)}


def _eingaben_ausgepackt(daten: dict) -> _Eingaben:
    return _eingaben_lesen(daten["ansicht"], MultiDict(daten["felder"]), daten.get("zeilen"))
