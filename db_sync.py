"""
Austausch zwischen einer SQLite-Termin-Datei (Desktop) und PostgreSQL (Web).

Aus db.py ausgelagert (11.11.2026, Schichtenaufteilung); db.py bleibt als Fassade und reicht alle
Namen weiter. Code unverändert. Siehe Architektur.md.
"""

from __future__ import annotations
import datetime
import sqlite3
import unicodedata
from collections import Counter
from collections.abc import Callable, Collection, Mapping
from contextlib import closing, suppress
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from db_disqualifikation import abbruch_spalten, ABBRUCH_OHNE_GRUND, dq_spalten, dq_uneinheitlich, setze_ergebnis_status
from db_ergebnisse import (
    eintragen_ergebnis,
    ergebnisse_je_teilnehmer,
    get_ergebnis,
    leistungsklasse_label,
    pruefe_notiz,
    pruefe_skizze,
    setze_notiz,
    setze_skizze,
    skizze_text,
    skizzen_spalten,
)
from shs_core import (
    ABBRUCH_GRUENDE_NUR_NEU,
    ALLE_ABBRUCH_CODES,
    DQ_GRUENDE,
    DQ_OHNE_GRUND,
    ergebnis_status_text,
    abbruch_code,
    abbruch_statustext,
    dq_code,
)
from db_stamm import (
    FELD_BEZEICHNUNGEN,
    meldung_aus_zeile,
    add_teilnehmer,
    get_teilnehmer,
    get_veranstaltung,
    lies_pruefungsdatum,
    list_teilnehmer,
    NeuerTeilnehmer,
    set_veranstaltung,
    speichere_disziplin_einzeln,
    speichere_standard_dauer,
    teilnehmer_maengel,
    VERANSTALTUNG_LAENGEN,
    zeitplan_disziplin_einzeln,
)
from db_verbindung import (
    DISZIPLIN_SPALTEN,
    NOTIZ_MAX,
    NOTIZ_SPALTEN,
    BEHAELTNIS_POSITIONEN,
    init_db,
    POSITION_SPALTEN,
    schreibsperre,
)
from db_web import (
    erstelle_termin_postgres,
    liste_termine_postgres,
    loesche_termin_postgres,
    oeffne_termin_postgres,
    TerminInfoPostgres,
    _setze_termin_suchpfad,
)
from web_beleg import Abweichend, abweichungen_lesen, aus_kopie_lesen
from db_web_basis import (
    basis_aus_stand,
    basis_lesen,
    basis_schreiben,
    basis_unberuehrt,
    basis_vorgerueckt,
    Basiszeile,
    bericht_merken,
    eigen_merken,
    entscheide,
    Entscheidung,
    gemerkte_berichte,
    letzter_bericht_zeilen,
    berichte_vergessen,
    ist_leer,
    termin_kennung,
    upload_vergessen,
    Vormerkung,
    web_id,
    WebWert,
    WERT_GRUPPEN,
    werte_je_gruppe,
    zusammengefuehrt,
)


# --- Austausch zwischen einer SQLite-Termin-Datei (Desktop) und einem PostgreSQL-
# Termin-Schema (Web) ---------------------------------------------------------
#
# Ein Termin wird ganz normal in der Desktop-Version angelegt/geplant (Teilnehmer,
# Zeitplan, ...) und erst VOR dem Prüfungstag als eigener PostgreSQL-Termin
# "veröffentlicht" (exportiere_termin_nach_postgres) - danach tragen mehrere Richter
# gleichzeitig über die Web-Oberfläche Ergebnisse ein. NACH der Prüfung werden diese
# Ergebnisse zurück in dieselbe SQLite-Datei geholt (importiere_ergebnisse_aus_postgres),
# damit PDF-Export/Auswertung/Zeitplan wie bisher in der Desktop-Version weiterlaufen -
# die PostgreSQL-Datenbank ist also nur für den Prüfungstag selbst "die Wahrheit", davor
# und danach bleibt es die SQLite-Datei. Siehe sync_termin.py für das Kommandozeilen-
# Werkzeug, das diese beiden Funktionen aufruft.
#
# Die eigentliche Kopierlogik (kopiere_termin_daten/importiere_ergebnisse_nach_startnummer)
# ist bewusst dialektunabhängig gehalten - sie arbeitet ausschließlich über bereits
# vorhandene, für beide Datenbanken getestete Funktionen (add_teilnehmer, eintragen_ergebnis,
# ...) bzw. portables SQL. Dadurch lässt sie sich, genau wie die übrige Kernlogik dieses
# Moduls, vollständig mit zwei SQLite-Verbindungen automatisiert testen, ohne dass dafür
# psycopg2 installiert sein müsste (siehe TestTerminSync in test_db.py) - nur die dünnen
# Wrapper-Funktionen exportiere_termin_nach_postgres/importiere_ergebnisse_aus_postgres
# selbst binden sich an eine echte PostgreSQL-Verbindung.


def kopiere_termin_daten(quelle_conn, ziel_conn) -> dict[int, int]:
    """Kopiert Veranstaltungsdaten und alle Teilnehmer (inkl. bereits vorhandener
    Ergebnisse, falls schon welche eingetragen waren) von quelle_conn nach ziel_conn.

    ziel_conn sollte auf ein leeres Schema/eine leere Datenbank zeigen (z. B. direkt nach
    erstelle_termin_postgres()) - vorhandene Teilnehmer dort werden NICHT gelöscht, die
    kopierten kommen einfach hinzu. Liefert die Zuordnung alte Teilnehmer-ID (in
    quelle_conn) -> neue Teilnehmer-ID (in ziel_conn).

    L6 (Lasttest 12/2026, Marco 16.12.2026): alles in EINER Transaktion mit einem Commit am Ende, ganz oder
    gar nicht. Vorher committete jeder Teilnehmer, jedes Ergebnis und jeder Status einzeln (1929 Commits bei
    1000 Meldungen). Bei einem Fehler wird die Transaktion in ziel_conn zurückgerollt und der Fehler
    weitergereicht; im Ziel bleibt dann nichts von diesem Aufruf."""
    try:
        id_zuordnung = _kopiere_termin_daten_ohne_commit(quelle_conn, ziel_conn)
        ziel_conn.commit()
    except BaseException:
        with suppress(Exception):
            ziel_conn.rollback()
        raise
    return id_zuordnung


class AngabenUnzulaessig(ValueError):
    """Ein Teilnehmer des Termins hat Angaben, die eine Meldung heute nicht mehr haben darf; der Text ist für den Nutzer
    bestimmt und nennt die Betroffenen (höchstens _BETROFFENE_MAX einzeln)."""


#: So viele Teilnehmer nennt AngabenUnzulaessig einzeln.
_BETROFFENE_MAX = 15


#: Textfelder der Termindaten, die ins Web gehen, mit ihrer Bezeichnung.
_TERMINFELDER = {feld: name for feld, (name, _hoechstens) in VERANSTALTUNG_LAENGEN.items()} | {
    "datum": "Datum", "zeitplan_start": "Beginn des Zeitplans", "angebotene_pruefungen": "Angebotene Prüfungen",
    "startnummer_bereiche": "Startnummern-Bereiche", "lr_abrechnung": "Abrechnung der Richter", "checkliste": "Checkliste",
    "checkliste_eigene": "Eigene Punkte der Checkliste"}


def _termin_maengel(veranstaltung: dict | None) -> list[str]:
    """Was an den Termindaten das Veröffentlichen verhindert. Felder, die nur in der Datei bleiben, zählen nicht."""
    werte = {feld: (veranstaltung or {}).get(feld) for feld in _TERMINFELDER}
    lang = [f"{name} ist zu lang (höchstens {hoechstens} Zeichen, hier {len(werte[feld])})"
            for feld, (name, hoechstens) in VERANSTALTUNG_LAENGEN.items() if isinstance(werte[feld], str) and len(werte[feld]) > hoechstens]
    return lang + _mit_unzulaessigem_zeichen({_TERMINFELDER[feld]: wert for feld, wert in werte.items()})


def _mit_unzulaessigem_zeichen(angaben: dict) -> list[str]:
    """Felder mit einem NUL-Zeichen: PostgreSQL nimmt es nicht an. Im Programm ist es nicht zu sehen."""
    return [f"{FELD_BEZEICHNUNGEN.get(feld, feld)} enthält ein unzulässiges, unsichtbares "
            "Zeichen (bitte leeren und neu eintippen)" for feld, wert in angaben.items() if isinstance(wert, str) and "\0" in wert]


def _notiz_maengel(ergebnis: dict | None) -> list[str]:
    """Was setze_notiz an den Notizen zum Bewertungsbogen ablehnt (Funktionstest 02.01.2027)."""
    maengel = []
    for disziplin, spalte in NOTIZ_SPALTEN.items():
        wert = (ergebnis or {}).get(spalte)
        if not wert:
            continue
        try:
            pruefe_notiz(wert)
        except ValueError as exc:
            maengel.append(f"{disziplin}: {str(exc).rstrip('.')}")
    return maengel + _mit_unzulaessigem_zeichen(
        {f"Notiz zu {d}": (ergebnis or {}).get(s) for d, s in NOTIZ_SPALTEN.items()})


def _angaben_pruefen(starter: list[tuple[dict, NeuerTeilnehmer]], ergebnisse: dict[int, dict | None], veranstaltung: dict | None) -> None:
    """Wirft AngabenUnzulaessig, bevor etwas geschrieben ist (QS-Prüfung 02.01.2027: Ein einziger überlanger Altwert, z. B. im
    Feld Telefon, verhinderte das Veröffentlichen, ohne den Teilnehmer zu nennen). Gekürzt wird nichts (Marco 02.01.2027)."""
    zeilen = [f"Termindaten: {mangel}" for mangel in _termin_maengel(veranstaltung)]
    for alt, neu in starter:
        maengel = [*teilnehmer_maengel(neu), *_mit_unzulaessigem_zeichen(vars(neu)), *_notiz_maengel(ergebnisse.get(alt["id"]))]
        if maengel:
            nummer = f"Nr. {_einzeilig(alt['startnummer'], 20)} " if alt.get("startnummer") is not None else ""
            zeilen.append(f"{nummer}{_teilnehmer_kurztext(alt)}: {'; '.join(maengel)}")
    if zeilen:
        rest = len(zeilen) - _BETROFFENE_MAX
        raise AngabenUnzulaessig(
            "Der Termin lässt sich so nicht veröffentlichen. Bitte diese Angaben im Programm ändern (Teilnehmer unter "
            "„Bearbeiten…“, Notizen unter „Ergebnisse eintragen“, Vereins- und Termindaten unter „Termindaten“) und dann noch einmal veröffentlichen:\n"
            + "\n".join(f"– {zeile}" for zeile in zeilen[:_BETROFFENE_MAX])
            + (f"\n… und {rest} weitere" if rest > 0 else ""))


def _kopiere_termin_daten_ohne_commit(quelle_conn, ziel_conn) -> dict[int, int]:
    """Der eigentliche Kopiervorgang von kopiere_termin_daten(), ohne Commit (jeder Schreibaufruf mit
    commit=False)."""
    veranstaltung = get_veranstaltung(quelle_conn)
    starter = [(alt, meldung_aus_zeile(alt)) for alt in list_teilnehmer(quelle_conn, nur_teilnehmende=True)]
    ergebnisse = {alt["id"]: get_ergebnis(quelle_conn, alt["id"]) for alt, _neu in starter}
    _angaben_pruefen(starter, ergebnisse, veranstaltung)
    if veranstaltung:
        set_veranstaltung(
            ziel_conn,
            verein=veranstaltung["verein"],
            datum=veranstaltung["datum"],
            ort=veranstaltung.get("ort"),
            vereins_nr=veranstaltung.get("vereins_nr"),
            pruefungsnummer=veranstaltung.get("pruefungsnummer"),
            wertungsrichter_1=veranstaltung.get("wertungsrichter_1"),
            wertungsrichter_2=veranstaltung.get("wertungsrichter_2"),
            wertungsrichter_3=veranstaltung.get("wertungsrichter_3"),
            wertungsrichter_4=veranstaltung.get("wertungsrichter_4"),
            wertungsrichter_5=veranstaltung.get("wertungsrichter_5"),
            pruefungsleiter=veranstaltung.get("pruefungsleiter"),
            pruefungsgebuehr_ed=veranstaltung.get("pruefungsgebuehr_ed"),
            pruefungsgebuehr_dk=veranstaltung.get("pruefungsgebuehr_dk"),
            zeitplan_start=veranstaltung.get("zeitplan_start"),
            verband=veranstaltung.get("verband"),
            meldestelle=veranstaltung.get("meldestelle"),
            angebotene_pruefungen=veranstaltung.get("angebotene_pruefungen"),
            startnummer_bereiche=veranstaltung.get("startnummer_bereiche"),
            dk_mindestabstand=veranstaltung.get("dk_mindestabstand"),
            startnummer_bereichsgroesse=veranstaltung.get("startnummer_bereichsgroesse"),
            lr_km_satz=veranstaltung.get("lr_km_satz"),
            lr_tagespauschale=veranstaltung.get("lr_tagespauschale"),
            lr_abrechnung=veranstaltung.get("lr_abrechnung"),
            checkliste=veranstaltung.get("checkliste"),
            checkliste_eigene=veranstaltung.get("checkliste_eigene"),
            commit=False,
        )
        speichere_standard_dauer(ziel_conn, veranstaltung.get("zeitplan_standard_dauer"), commit=False)
        speichere_disziplin_einzeln(ziel_conn, zeitplan_disziplin_einzeln(veranstaltung), commit=False)

    id_zuordnung: dict[int, int] = {}
    for alt, neu in starter:
        neue_id = add_teilnehmer(ziel_conn, neu, commit=False)
        id_zuordnung[alt["id"]] = neue_id

        alte_ergebnisse = ergebnisse[alt["id"]]
        if alte_ergebnisse:
            for disziplin, (spalte_suche, spalte_anzeige) in DISZIPLIN_SPALTEN.items():
                suche, anzeige = alte_ergebnisse[spalte_suche], alte_ergebnisse[spalte_anzeige]
                if suche is not None or anzeige is not None:
                    eintragen_ergebnis(ziel_conn, neue_id, disziplin, suche, anzeige, commit=False)
            # Disqualifikation/Abbruch (inkl. Grund) mitnehmen (Marco 18.11.2026): nach dem Export ist das
            # Web der führende Stand, ein hier fehlender Status würde sonst beim Zurückholen zurückgenommen.
            if alte_ergebnisse.get("disqualifiziert") or alte_ergebnisse.get("abbruch"):
                setze_ergebnis_status(
                    ziel_conn, neue_id, bool(alte_ergebnisse.get("disqualifiziert")),
                    bool(alte_ergebnisse.get("abbruch")), abbruch_grund=abbruch_code(alte_ergebnisse),
                    dq_grund=dq_code(alte_ergebnisse), weitergeben=False,  # Stand 1:1, ohne PO3-Weitergabe
                    commit=False,
                )
            # Notizen zum Bewertungsbogen mitnehmen (Marco 18.11.2026), aus demselben Grund wie der Status.
            for disziplin, spalte in NOTIZ_SPALTEN.items():
                if alte_ergebnisse.get(spalte):
                    setze_notiz(ziel_conn, neue_id, disziplin, alte_ergebnisse[spalte], commit=False)
            # Skizzen-Angaben (B21, Marco 05.12.2026) ebenso. Werte außerhalb der LK (Teilnehmer danach
            # umgestuft) werden nicht mitgenommen, damit das Veröffentlichen nicht scheitert. Vorher prüfen
            # statt den ValueError von setze_skizze abzufangen: Dessen _mit_rollback würde sonst die ganze
            # offene Transaktion (L6) zurückrollen.
            for disziplin in POSITION_SPALTEN:
                werte = [alte_ergebnisse.get(s) for s in skizzen_spalten(disziplin)]
                if any(w is not None for w in werte) and _skizze_gueltig(disziplin, alt["stufe"], werte):
                    setze_skizze(ziel_conn, neue_id, disziplin, *werte, commit=False)

    return id_zuordnung


def _skizze_gueltig(disziplin: str, stufe, werte: list) -> bool:
    """Passen die Skizzen-Angaben zur LK (pruefe_skizze)? Für kopiere_termin_daten (L6)."""
    try:
        pruefe_skizze(disziplin, stufe, *werte)
    except ValueError:
        return False
    return True

def exportiere_termin_nach_postgres(sqlite_conn: sqlite3.Connection, postgres_conn,
                                    upload_kennung: str | None = None) -> TerminInfoPostgres:
    """Veröffentlicht einen bestehenden SQLite-Termin (Desktop) als neuen, eigenständigen
    PostgreSQL-Termin (eigenes Schema, siehe erstelle_termin_postgres) für die
    Mehrbenutzer-Ergebniserfassung am Prüfungstag - Veranstaltungsdaten und alle
    Teilnehmer (inkl. bereits vorhandener Ergebnisse) werden dabei übernommen. Der
    veröffentlichte Termin taucht danach in der Termin-Auswahl der Web-Oberfläche auf
    ('/termin-waehlen' in app_web.py, nach dem Login mit einem Benutzerkonto - siehe
    sync_termin.py).

    Der SQLite-Termin bleibt dabei unverändert (reiner Export, keine Rückwirkung) - erst
    nach der Prüfung holt importiere_ergebnisse_aus_postgres() die dort eingetragenen
    Ergebnisse zurück.

    `upload_kennung`: zufälliger Wert des Desktop-Programms, an dem es genau diesen Termin wiedererkennt."""
    neuer_termin = erstelle_termin_postgres(postgres_conn, upload_kennung)
    # erstelle_termin_postgres() setzt den search_path am Ende bewusst zurück auf
    # "public" (siehe dortiger Kommentar) - ohne dieses erneute Umschalten würde
    # kopiere_termin_daten() alle Daten in die falschen (gemeinsam genutzten)
    # "public"-Tabellen schreiben statt in das neue Termin-Schema (in der echten CI
    # gefunden: IndexError beim anschließenden Import, weil das neue Schema leer
    # blieb, siehe Fortschritt.md).
    _setze_termin_suchpfad(postgres_conn, neuer_termin.schema_name)
    try:
        kopiere_termin_daten(sqlite_conn, postgres_conn)
    except Exception:
        # kopiere_termin_daten() schreibt seit L6 (Lasttest 12/2026) in einer Transaktion und
        # rollt sie bei einem Fehler selbst zurück; vorher committete es je Teilnehmer. Das neue
        # Schema hat erstelle_termin_postgres() aber schon committet. Deshalb weiterhin
        # KOMPENSIERENDE Bereinigung: den gerade erst angelegten, leeren bzw. (bei einem Fehler
        # im Commit selbst) unvollständigen Termin komplett wieder entfernen, statt ihn als
        # scheinbar vollständigen Termin in der Web-Terminauswahl stehen zu lassen (siehe Fund
        # "Postgres-Export nicht atomar", Codeprüfung 21.09.). Die ursprüngliche Exception
        # wird danach unverändert weitergereicht, damit der Aufrufer (sync_termin.py/
        # app_web.py) den Fehlschlag wie bisher meldet.
        #
        # rollback() ZUERST (Codeprüfung 22.09., M1): war die Ursache ein echter
        # PostgreSQL-Fehler, ist die laufende Transaktion abgebrochen und JEDER weitere
        # Befehl - auch schon das SET search_path - scheitert mit InFailedSqlTransaction;
        # die Bereinigung wäre dann nie gelaufen. rollback() und Bereinigung sind außerdem
        # abgesichert, damit ein Fehler dabei (z. B. Verbindung weg) nicht die
        # ursprüngliche Exception verdeckt.
        with suppress(Exception):
            postgres_conn.rollback()
            _setze_termin_suchpfad(postgres_conn, "public")
            loesche_termin_postgres(postgres_conn, neuer_termin.schema_name)
        raise
    postgres_conn.commit()
    # anzahl_teilnehmer/verein/ort/datum in erstelle_termin_postgres()s Rückgabe waren noch
    # leer/0 (vor dem Kopieren) - aktuellen Stand für die Rückgabe nachladen.
    _setze_termin_suchpfad(postgres_conn, "public")
    aktuelle = [t for t in liste_termine_postgres(postgres_conn) if t.schema_name == neuer_termin.schema_name]
    return aktuelle[0] if aktuelle else neuer_termin

@dataclass
class ImportBericht:
    """Ergebnis von importiere_ergebnisse_nach_startnummer()/importiere_ergebnisse_aus_postgres() -
    zur Anzeige/Protokollierung nach einem Import (siehe sync_termin.py)."""
    aktualisiert: int
    # "Nachname, Vorname" von Teilnehmern in der Quelle ohne Startnummer, die sich auch über Name, Hund
    # und Prüfung nicht eindeutig zuordnen ließen (siehe _zuordnung).
    ohne_startnummer_uebersprungen: list[str]
    # Startnummern aus der Quelle, zu denen es im Ziel keinen Teilnehmer mit derselben
    # Startnummer gibt (z. B. wenn ein Teilnehmer nach dem Export noch umbenannt/gelöscht
    # oder die Startnummer geändert wurde).
    nicht_gefunden: list[str]
    # "Nachname, Vorname" von Teilnehmern, bei denen eintragen_ergebnis() fehlgeschlagen ist
    # (z. B. eine defekte Zieldatenbank-Verbindung mittendrin im Import) - der Import bricht
    # dafür NICHT komplett ab (siehe importiere_ergebnisse_nach_startnummer unten), macht
    # stattdessen mit dem nächsten Teilnehmer weiter, analog zum bereits etablierten Muster
    # in importiere_teilnehmer_aus_csv(). Default leer, damit bestehende Aufrufstellen (die
    # dieses Feld nicht setzen) unverändert funktionieren.
    fehler: list[str] = field(default_factory=list)
    # Startnummer gefunden, aber offensichtlich ein ANDERER Teilnehmer (Nachname, Hund,
    # Art/LK/Disziplin weichen ab - z. B. Startnummern nach dem Veröffentlichen getauscht
    # oder falsche Termin-Datei hochgeladen). Ergebnis wird dann NICHT übernommen
    # (Codeprüfung 22.09., M2, Marcos Entscheidung), sondern hier mit beiden Namen gemeldet.
    abweichungen: list[str] = field(default_factory=list)
    # Disziplinen zuordenbarer Teilnehmer, die in der Web-Erfassung (Quelle) leer, in der
    # Termin-Datei (Ziel) aber bereits gefüllt sind - der Wert der Termin-Datei bleibt
    # dabei unverändert erhalten (Codeprüfung 22.09., G2, Marcos Entscheidung: Verhalten
    # beibehalten, aber sichtbar melden, damit ein im Web versehentlich nicht erfasstes
    # oder bewusst gelöschtes Ergebnis nicht unbemerkt bleibt).
    im_web_leer: list[str] = field(default_factory=list)
    # Teilnehmer, bei denen sich Disqualifikation/Abbruch (inkl. Grund) durch den Web-Stand geändert
    # hat (gesetzt oder zurückgenommen), je "Nr. N Nachname, Vorname: alt -> neu" (Marco 18.11.2026).
    status_geaendert: list[str] = field(default_factory=list)
    # UX-Test Web 19.11.2026 (E1, E2): zugeordnete Teilnehmer ohne jede Änderung (der Bericht nennt
    # „n geändert, m unverändert“) und Anzahl übernommener (neuer oder geänderter) Notizen; im Web
    # gelöschte Notizen zählen getrennt (QS U13), sonst hieße es „übernommen (sichtbar im PDF)“.
    unveraendert: int = 0
    notizen_uebernommen: int = 0
    notizen_geloescht: int = 0
    # B21 (Marco 05.12.2026): Disziplinen, deren Skizzen-Angabe (Position, Kammer) durch den Web-Stand
    # geändert wurde (gesetzt, geändert oder gelöscht).
    skizzen_uebernommen: int = 0
    # Skizzen-Angaben, die nicht zur LK in der Datei passen (Teilnehmer umgestuft) und deshalb verworfen
    # wurden, je "Nr. N Nachname, Vorname – Disziplin" (Marco 05.12.2026).
    skizzen_verworfen: list[str] = field(default_factory=list)
    # UX-Test Container 25.12.2026 (H2): je geändertem Teilnehmer eine Zeile „Nr. 4 Muster, Anna – Trümmerfeld:
    # 40/20 → 47/36“. `ersetzt`: mindestens ein in der Datei gespeicherter Wert wurde ersetzt oder entfernt;
    # `neu_eingetragen`: es kam nur etwas dazu.
    ersetzt: list[str] = field(default_factory=list)
    neu_eingetragen: list[str] = field(default_factory=list)
    # G1/T1: nicht zugeordnete Teilnehmer, für die im Web etwas eingetragen ist, mit Prüfung, Werten und Grund.
    # Steht hier etwas, ist der Web-Termin noch nicht vollständig geholt.
    nicht_zugeordnet: list[str] = field(default_factory=list)
    # Nicht zugeordnete Teilnehmer, für die im Web nichts eingetragen ist: Name und Grund.
    nicht_zugeordnet_leer: list[str] = field(default_factory=list)
    # Zugeordnet über Name, Hund und Prüfung, weil auf mindestens einer Seite die Startnummer fehlt.
    ohne_nummer_zugeordnet: int = 0
    # Nach Rückfrage im Programm zugeordnet, obwohl Nachname oder Hund abweicht (Berichtigung), und Zahl der nicht
    # zugeordneten, bei denen das Programm danach fragen würde (Browser-Weg: Hinweis).
    berichtigt: list[str] = field(default_factory=list)
    nachfrage_moeglich: int = 0
    # Vergleich mit dem zuletzt gesehenen Stand (Marco 25.12.2026), je „Nr. 4 Muster, Anna – Trümmerfeld: hier 40/20, im Web 47/36“:
    # auf beiden Seiten geändert (das Web gilt), nur hier geändert (der Wert hier bleibt), in zwei Web-Terminen verschieden
    # (nichts übernommen) und im Web gelöschte Punkte, die hier stehen bleiben.
    beide_geaendert: list[str] = field(default_factory=list)
    bleibt: list[str] = field(default_factory=list)
    widersprueche: list[str] = field(default_factory=list)
    im_web_geloescht: list[str] = field(default_factory=list)
    neu_geloescht: int = 0  # Teilnehmer, bei denen davon etwas seit dem letzten Holen gelöscht wurde
    im_web_anders: bool = False  # Nach dem Holen steht in einem bekannten Web-Termin noch etwas anderes als in der Datei
    # Ohne früheren Abgleich: Disqualifikation, Abbruch, Notiz oder Skizze steht nur hier und bleibt (Marco 26.12.2026).
    nur_hier: list[str] = field(default_factory=list)
    # Neue PO: Hund oder Hundeführer ist nach dem Holen nur bei einem Teil seiner Starts disqualifiziert (dq_uneinheitlich).
    dq_teilweise: list[str] = field(default_factory=list)
    # Im Web ist etwas für einen Start eingetragen, der in der Datei auf „keine Teilnahme“ steht.
    keine_teilnahme: list[str] = field(default_factory=list)
    # Zum Aufheben (letzter_bericht): (Teilnehmer-ID, Feld -> Zeilen) je Teilnehmer, zu dem etwas zu sagen war.
    je_start: list[tuple[int, dict[str, list[str]]]] = field(default_factory=list)
    # Teilnehmer aus dem Web, die es mit Name, Hund und Prüfung auch in der Datei gibt, gleich unter welcher Nummer.
    passende: int = 0

    @property
    def vollstaendig(self) -> bool:
        """Ist alles, was im Web eingetragen war, in der Datei angekommen? Eine verworfene Skizzen-Angabe zählt nicht:
        Sie passt nicht mehr zur Leistungsklasse und kommt auch beim nächsten Mal nicht an."""
        return not (self.nicht_zugeordnet or self.fehler or self.widersprueche)

    def _zum_pruefen(self) -> tuple[tuple[str, list[str]], ...]:
        return (
            ("Im Web und hier geändert. Es gilt der Wert der Richter:", self.beide_geaendert),
            ("In mehreren Web-Terminen steht Verschiedenes. Übernommen ist nichts davon. Trag hier den richtigen Wert ein und hol "
             "die Ergebnisse noch einmal. Das Programm fragt dann, ob dein Wert gilt:", self.widersprueche),
            ("Nicht übernommen, bitte von Hand nachtragen:", self.nicht_zugeordnet),
            ("Fehler beim Übernehmen, bitte diese Teilnehmer prüfen:", self.fehler),
            ("Eingetragen, obwohl hier „keine Teilnahme“ steht. Bitte prüfen:", self.keine_teilnahme),
            ("Nur bei einem Teil der Starts disqualifiziert. Eine Disqualifikation gilt für alle Starts des Hundes, wegen "
             "unsportlichen Verhaltens für alle Starts des Hundeführers. Geändert ist nichts. Bitte prüfen und bei Bedarf unter "
             "„Ergebnisse eintragen“ berichtigen:", self.dq_teilweise),
            ("Skizzen-Angabe verworfen, sie passt nicht zur Leistungsklasse:", self.skizzen_verworfen),
            ("Steht nur in deiner Datei und bleibt. Was vorher im Web stand, weiß das Programm nicht: Vielleicht hat ein Richter es "
             "dort entfernt. Dann lösch es hier selbst:", self.nur_hier))

    @property
    def zu_pruefen(self) -> int:
        """Zahl der Zeilen, die sich jemand ansehen soll; sie stehen in abschnitte() zuerst."""
        return sum(len(zeilen) for _titel, zeilen in self._zum_pruefen())

    def abschnitte(self) -> list[tuple[str, list[str]]]:
        """(Überschrift, Zeilen) für die Anzeige im Programm, im Browser und auf der Kommandozeile, nur was vorkam. Jede Änderung
        steht nur einmal da."""
        return [(titel, zeilen) for titel, zeilen in (
            *self._zum_pruefen(),
            ("Gespeicherte Werte ersetzt (vorher → jetzt):", self.ersetzt),
            ("Neu eingetragen:", self.neu_eingetragen),
            ("Von dir als derselbe Start bestätigt:", self.berichtigt),
            ("Im Web gelöscht, hier behalten:", self.im_web_geloescht),
            ("Hier geändert, dein Wert bleibt. Soll einer aus dem Web gelten, trag ihn hier ein:", self.bleibt),
            ("Im Web leer, in der Datei gefüllt. Der Wert der Datei bleibt:", self.im_web_leer),
            ("Nicht zugeordnet, im Web steht dort aber auch nichts Neues:", self.nicht_zugeordnet_leer),
        ) if zeilen]

def _status_text(disqualifiziert: bool, abbruch: bool, grund, dq_grund=None) -> str:
    teile = []
    if disqualifiziert:
        teile.append(ergebnis_status_text(dq_grund or DQ_OHNE_GRUND, None))
    if abbruch:
        teile.append(ergebnis_status_text(None, grund if grund in ALLE_ABBRUCH_CODES else ABBRUCH_OHNE_GRUND))
    return " und ".join(teile) or "ohne Status"

def _status_aus_ergebnis(ergebnis: dict):
    """Liest (disqualifiziert, abbruch, abbruch_grund, dq_grund) aus einem Ergebnis-dict. Fehlen die
    Schlüssel (ältere Server, kein Ergebnis), ist das Ergebnis None: der Status wird dann nicht angefasst.
    Der Abbruchgrund steht in abbruch_grund oder (PO4, Codes der neuen PO) abbruch_grund_neu. Fehlt der
    Schlüssel dq_grund (älterer Server), ist der vierte Wert DQ_GRUND_UNBEKANNT: der Grund der Datei
    bleibt dann. Ebenso ist der dritte Wert ABBRUCH_GRUND_UNBEKANNT bei einem Abbruch ohne Grund von
    einem Server ohne den Schlüssel abbruch_grund_neu. Ungültige Werte (Netzdaten) lösen ValueError aus."""
    if "disqualifiziert" not in ergebnis or "abbruch" not in ergebnis:
        return None
    werte = []
    for schluessel in ("disqualifiziert", "abbruch"):
        wert = ergebnis[schluessel]
        if wert is None:
            wert = 0
        if not isinstance(wert, (bool, int)) or wert not in (0, 1):
            raise ValueError(f"Ungültiger Wert für {schluessel}")
        werte.append(bool(wert))
    gruende = [ergebnis.get(s) for s in ("abbruch_grund", "abbruch_grund_neu") if ergebnis.get(s) is not None]
    if len(gruende) > 1 or any(not isinstance(g, str) or g not in ALLE_ABBRUCH_CODES or not werte[1] for g in gruende):
        raise ValueError("Ungültiger Abbruchgrund")
    if not gruende and werte[1] and "abbruch_grund_neu" not in ergebnis:
        # Älterer Server ohne abbruch_grund_neu: er kann einen Grund der neuen PO nicht kennen,
        # der Grund der Datei bleibt dann (Verifikation 15.12.2026, B1).
        gruende = [ABBRUCH_GRUND_UNBEKANNT]
    if "dq_grund" not in ergebnis:
        dq_grund = DQ_GRUND_UNBEKANNT
    else:
        dq_grund = ergebnis["dq_grund"]
        if dq_grund is not None and (not isinstance(dq_grund, str) or dq_grund not in DQ_GRUENDE or not werte[0]):
            raise ValueError("Ungültiger Grund der Disqualifikation")
    return werte[0], werte[1], (gruende[0] if gruende else None), dq_grund

#: Marker in _status_aus_ergebnis: der Server kennt dq_grund nicht (ältere Version).
DQ_GRUND_UNBEKANNT = object()
#: Marker in _status_aus_ergebnis: Abbruch ohne Grund von einem Server, der abbruch_grund_neu nicht
#: kennt (ältere Version) - ein Grund der neuen PO in der Datei bleibt dann stehen.
ABBRUCH_GRUND_UNBEKANNT = object()

def _notizen_aus_ergebnis(ergebnis: dict) -> dict[str, str | None]:
    """Liest die Notizen (Disziplin -> geprüfter Text oder None) aus einem Ergebnis-dict. Nur Disziplinen,
    deren Schlüssel im dict steht, kommen vor (fehlt er - älterer Server - bleibt die Notiz der Datei
    unberührt). Ungültige Werte (Netzdaten: kein Text, zu lang) lösen ValueError aus."""
    return {d: pruefe_notiz(ergebnis[s]) for d, s in NOTIZ_SPALTEN.items() if s in ergebnis}

def _skizzen_aus_ergebnis(ergebnis: dict, stufe, ziel_ergebnis: dict) -> dict[str, tuple]:
    """Liest die Skizzen-Angaben (Disziplin -> geprüfte Werte in der Reihenfolge von skizzen_spalten)
    aus einem Ergebnis-dict (B21). Nur Disziplinen mit mindestens einem Schlüssel kommen vor; ein
    fehlender Schlüssel (älterer Server) übernimmt den Wert der Datei (`ziel_ergebnis`). Ungültige
    Werte (Netzdaten) lösen ValueError aus. Ausnahme (Marco 05.12.2026): Eine Behältnis-Angabe, die in
    einer höheren LK gültig wäre, aber nicht in der LK der Datei (Teilnehmer nach dem Veröffentlichen
    herabgestuft), wird nur verworfen; die übrigen Werte des Teilnehmers werden übernommen. Liefert
    (Disziplin -> Werte, verworfene Disziplinen)."""
    ergebnis_je_disziplin = {}
    verworfen: list[str] = []
    for disziplin in POSITION_SPALTEN:
        spalten = skizzen_spalten(disziplin)
        if not any(s in ergebnis for s in spalten):
            continue
        werte = [ergebnis[s] if s in ergebnis else ziel_ergebnis.get(s) for s in spalten]
        for w in werte:
            if w is not None and (isinstance(w, bool) or not isinstance(w, int)):
                raise ValueError("Ungültige Skizzen-Angabe")
        try:
            geprueft = pruefe_skizze(disziplin, stufe, *werte)
        except ValueError:
            hoechste_lk = max(BEHAELTNIS_POSITIONEN)
            pruefe_skizze(disziplin, hoechste_lk, *werte)  # auch in keiner LK gültig: echter Fehler
            verworfen.append(disziplin)
            continue
        ergebnis_je_disziplin[disziplin] = geprueft[: len(spalten)]
    return ergebnis_je_disziplin, verworfen

def _vergleichstext(wert) -> str:
    """Name oder Hund zum Vergleichen: Groß-/Kleinschreibung, Leerzeichen und die Art, wie ein Umlaut gespeichert ist, zählen nicht."""
    return " ".join(unicodedata.normalize("NFC", wert or "").casefold().split())

def _teilnehmer_merkmale(t: dict) -> tuple:
    """Vergleichsschlüssel für importiere_ergebnisse_nach_startnummer(): Nachname, Rufname
    des Hundes, Art, Leistungsklasse und (nur ED) Disziplin, verglichen wie in _starter_schluessel."""
    return (
        _vergleichstext(t.get("nachname")),
        _vergleichstext(t.get("rufname_hund")),
        t.get("art"),
        t.get("stufe"),
        t.get("disziplin") if t.get("art") == "ED" else None,
    )

#: Gelten für Python als sichtbar, sind es aber nicht: Braille- und Hangul-Leerzeichen; Zeichen, die nur das vorige verändern, entfallen
_LEERE_ZEICHEN = {**dict.fromkeys((0x115F, 0x1160, 0x2800, 0x3164, 0xFFA0, 0x1D159), " "),
                  **dict.fromkeys((0x034F, 0x17B4, 0x17B5, *range(0x180B, 0x1810), 0x16FE4, *range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0)))}

def _einzeilig(wert, hoechstens: int = 80) -> str:
    """Eine Angabe (vielleicht vom Server) für Meldungen und Berichte: eine Zeile, nur sichtbare Zeichen, höchstens so lang."""
    text = " ".join("".join(c if c.isprintable() else " " for c in str(wert).translate(_LEERE_ZEICHEN)).split())
    return text if len(text) <= hoechstens else text[:hoechstens - 1] + "…"

def termin_titel(verein, ort, datum) -> str:
    """„Verein, Ort, TT.MM.JJJJ“ für Meldungen, "" ohne Angaben. Die Datei und die Web-Version müssen denselben Titel ergeben. Gekürzt wird
    nur, was länger ist, als das Programm es zulässt."""
    tag = lies_pruefungsdatum(str(datum or ""))
    teile = [_einzeilig(wert or "", 200) for wert in (verein, ort)] + [f"{tag:%d.%m.%Y}" if tag else _einzeilig(datum or "", 20)]
    return ", ".join(t for t in teile if t)

def _name(t: dict, hoechstens: int = 80) -> str:
    return f"{_einzeilig(t['nachname'], hoechstens)}, {_einzeilig(t['vorname'], hoechstens)}"

def _teilnehmer_kurztext(t: dict, hoechstens: int = 80) -> str:
    """`hoechstens`: Zeichen je Angabe; mehr, wo zwei Teilnehmer einander gegenüberstehen."""
    return f"{_name(t, hoechstens)} ({_einzeilig(t.get('rufname_hund') or '-', hoechstens)}, {_einzeilig(leistungsklasse_label(t))})"

def _starter_schluessel(t: dict) -> tuple | None:
    """Nachname, Vorname, Hund und Prüfung für die Zuordnung ohne Startnummer. Groß-/Kleinschreibung und
    Leerzeichen zählen nicht. None, wenn eine Angabe fehlt: dann ist nichts eindeutig."""
    namen = [t.get(feld) for feld in ("nachname", "vorname", "rufname_hund")]
    disziplin = t.get("disziplin") if t.get("art") == "ED" else None
    pruefung = (t.get("art"), t.get("stufe"), disziplin)
    if not all(isinstance(n, str) and n.strip() for n in namen) or not all(
            isinstance(w, (str, int, type(None))) for w in pruefung):  # die Liste kommt aus dem Netz
        return None
    return *(_vergleichstext(n) for n in namen), *pruefung

def _zuordnung(quelle: list[dict], ziel: list[dict]) -> list[tuple[dict | None, str]]:
    """Ordnet jedem Teilnehmer aus `quelle` (Web) höchstens einen aus `ziel` (Termin-Datei) zu, in der Reihenfolge von
    `quelle`: (Teilnehmer, "nummer" oder "name") oder (None, Grund).

    Zuerst über die Startnummer, wenn auch Nachname, Hund und Prüfung passen (_teilnehmer_merkmale). Weicht dabei nur
    der Vorname ab, gilt er als berichtigt, außer eine der beiden Personen steht auch auf der anderen Seite: Dann sind
    die Nummern vertauscht. Danach (Marco 25.12.2026) über Nachname, Vorname, Hund und Prüfung, wenn die Nummer auf
    mindestens einer Seite fehlt und diese Angaben auf BEIDEN Seiten genau einmal vorkommen; gezählt werden alle, auch
    schon zugeordnete und „keine Teilnahme“. Zwei verschiedene Nummern bleiben eine Abweichung."""
    q_schluessel, z_schluessel = [_starter_schluessel(t) for t in quelle], [_starter_schluessel(t) for t in ziel]
    q_zahl, z_zahl = Counter(k for k in q_schluessel if k), Counter(k for k in z_schluessel if k)
    nach_nummer = {t["startnummer"]: (t, k) for t, k in zip(ziel, z_schluessel) if t.get("startnummer") is not None}
    nach_schluessel = {k: t for t, k in zip(ziel, z_schluessel) if k and z_zahl[k] == 1}
    ergebnis: list[tuple[dict | None, str]] = []
    for t, schluessel in zip(quelle, q_schluessel):
        nummer = t.get("startnummer")
        treffer, treffer_schluessel = nach_nummer.get(nummer, (None, None)) if nummer is not None else (None, None)
        if treffer is not None and _teilnehmer_merkmale(t) == _teilnehmer_merkmale(treffer) and (
                schluessel == treffer_schluessel or not (z_zahl[schluessel] or q_zahl[treffer_schluessel])):
            ergebnis.append((treffer, "nummer"))
        elif nummer is None:
            ergebnis.append((None, "keine Startnummer"))
        elif treffer is None:
            ergebnis.append((None, f"Startnummer {nummer} gibt es in dieser Datei nicht"))
        else:
            ergebnis.append((None, f"Startnummer {nummer} hat in dieser Datei {_teilnehmer_kurztext(treffer)}"))
    vergeben = {treffer["id"] for treffer, _art in ergebnis if treffer is not None}
    for i, (t, schluessel) in enumerate(zip(quelle, q_schluessel)):
        if ergebnis[i][0] is not None or schluessel is None:
            continue
        kandidat, grund = nach_schluessel.get(schluessel), ergebnis[i][1]
        if q_zahl[schluessel] > 1 or z_zahl[schluessel] > 1:
            ergebnis[i] = (None, f"{grund}, und Name, Hund und Prüfung gibt es mehrfach")
        elif kandidat is None or kandidat["id"] in vergeben:
            continue
        elif t.get("startnummer") is not None and kandidat.get("startnummer") is not None:
            ergebnis[i] = (None, f"{grund}; {_einzeilig(kandidat['nachname'])} hat hier die Startnummer {kandidat['startnummer']}")
        elif kandidat.get("keine_teilnahme"):
            ergebnis[i] = (None, f"{grund}; in dieser Datei steht „keine Teilnahme“")
        else:
            ergebnis[i] = (kandidat, "name")
    return ergebnis

def _schreibfehler(quelle: list[dict], ziel: list[dict], zuordnung) -> dict[int, tuple[dict, str]]:
    """Nicht zugeordnete Starts aus `quelle`, die wohl nur wegen eines berichtigten Schreibfehlers nicht passen (Marco
    25.12.2026): Index -> (Teilnehmer der Datei, "Nachname" oder "Hund"). Übernommen wird so einer nie ohne Ja.

    Startnummer, Vorname und Prüfung stimmen, genau eine der beiden Angaben weicht ab. Nicht, wenn der Start aus dem Web
    anderswo in der Datei steht oder der aus der Datei anderswo im Web (vertauschte Nummern), wenn eine Nummer im Web doppelt
    ist oder „keine Teilnahme“ gilt. Auch nicht, wenn beide Schreibweisen auf der jeweils anderen Seite bekannt sind (jemand hat
    seine zwei Hunde zwischen den Prüfungen getauscht) oder wenn für dieselbe Person bzw. denselben Hund in derselben Prüfung
    mehrere Starts ohne Gegenstück in Frage kommen (offen, welcher welcher ist)."""
    q_schluessel, z_schluessel = [_starter_schluessel(t) for t in quelle], [_starter_schluessel(t) for t in ziel]
    q_menge, z_menge = set(q_schluessel), set(z_schluessel)
    q_teams, z_teams = [{k[:3] for k in menge if k} for menge in (q_menge, z_menge)]  # Nachname, Vorname, Hund
    q_nummern = Counter(t.get("startnummer") for t in quelle)
    nach_nummer = {t["startnummer"]: (t, k) for t, k in zip(ziel, z_schluessel) if t.get("startnummer") is not None}
    # Starts ohne Gegenstück auf der anderen Seite, je einmal ohne den Nachnamen und ohne den Hund verglichen
    q_uebrig, z_uebrig = [Counter((i, k[:i] + k[i + 1:]) for k in schluessel if k and k not in andere for i in (0, 2))
                          for schluessel, andere in ((q_schluessel, z_menge), (z_schluessel, q_menge))]
    ergebnis = {}
    for index, (t, schluessel) in enumerate(zip(quelle, q_schluessel)):
        treffer, hier = nach_nummer.get(t.get("startnummer"), (None, None))
        if (zuordnung[index][0] is not None or treffer is None or not schluessel or not hier or treffer.get("keine_teilnahme")
                or q_nummern[t["startnummer"]] > 1 or schluessel in z_menge or hier in q_menge
                or (schluessel[:3] in z_teams and hier[:3] in q_teams)):
            continue
        anders = [i for i in range(len(schluessel)) if schluessel[i] != hier[i]]
        if anders in ([0], [2]):
            i = anders[0]
            gruppe = (i, schluessel[:i] + schluessel[i + 1:])
            if q_uebrig[gruppe] == z_uebrig[gruppe] == 1:
                ergebnis[index] = (treffer, "Nachname" if i == 0 else "Hund")
    return ergebnis

def _gegenueber(web, datei, text=_einzeilig) -> tuple[str, str]:
    """Zwei Angaben, die nebeneinander stehen: kurz, außer sie sähen dann gleich aus."""
    kurz = text(web, 80), text(datei, 80)
    return kurz if kurz[0] != kurz[1] else (text(web, NOTIZ_MAX), text(datei, NOTIZ_MAX))

def _punkte_text(suche, anzeige) -> str:
    return "/".join("-" if punkte is None else _einzeilig(punkte, 12) for punkte in (suche, anzeige))

def _stelle(vorher: str, jetzt: str) -> tuple[str, str] | None:
    """Wo sich zwei lange Notizen unterscheiden: die abweichenden Wörter mit dem Wort davor. None, wenn beide kurz sind oder in
    einer Zeile gleich aussehen."""
    texte = [_einzeilig(t, NOTIZ_MAX) for t in (vorher, jetzt)]
    a, b = (t.split() for t in texte)
    if a == b or max(map(len, texte)) <= 60:
        return None
    kurz = min(len(a), len(b))
    vorn = next((i for i in range(kurz) if a[i] != b[i]), kurz)
    hinten = next((i for i in range(kurz - vorn) if a[-1 - i] != b[-1 - i]), kurz - vorn)
    if not (vorn or hinten):
        return None  # ganz verschieden
    start = max(vorn - 1, 0)

    def teil(woerter: list[str]) -> str:
        ende = len(woerter) - hinten
        mitte = _einzeilig(" ".join(woerter[start:ende]), 120)
        return f"„{'… ' if start else ''}{mitte}{' …' if hinten else ''}“"
    return teil(a), teil(b)

def _notiz_text(notiz, hoechstens: int = NOTIZ_MAX) -> str:
    """Vollständig, denn zwei Notizen können sich erst am Ende unterscheiden; kürzer nur, wo keine andere danebensteht."""
    return f"„{_einzeilig(notiz, hoechstens)}“"

#: Zwei verschiedene Notizen, die in einer Zeile gleich aussehen
_NUR_ABSTAENDE = " (anders sind nur Zeilenumbrüche, Leerzeichen oder unsichtbare Zeichen)"

def eingetragene_werte(ergebnis: dict | None) -> list[str]:
    """Was in einem Ergebnis-dict steht, als kurze Texte („Trümmerfeld 40/20“, „disqualifiziert“ …); leer, wenn nichts
    eingetragen ist. Auch für ungeprüfte Werte aus dem Netz."""
    ergebnis = ergebnis or {}
    teile = []
    for disziplin, (suche, anzeige) in DISZIPLIN_SPALTEN.items():
        if ergebnis.get(suche) is not None or ergebnis.get(anzeige) is not None:
            teile.append(f"{disziplin} {_punkte_text(ergebnis.get(suche), ergebnis.get(anzeige))}")
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        try:
            teile.append(_status_text(*_status_aus_ergebnis(ergebnis)))
        except (TypeError, ValueError):
            teile.append("Disqualifikation oder Abbruch")
    teile.extend(f"Notiz {d}: {_notiz_text(ergebnis[s])}" for d, s in NOTIZ_SPALTEN.items() if ergebnis.get(s))
    # Mit der Position: Zwei Stände, die sich nur darin unterscheiden, sind nicht gleich.
    skizzen = {d: [ergebnis.get(s) for s in skizzen_spalten(d)] for d in POSITION_SPALTEN}
    teile.extend(f"Skizze {d}: {_einzeilig(skizze_text(d, *werte))}" for d, werte in skizzen.items() if any(w is not None for w in werte))
    return teile

def _mit_nummer(nummer, name: str) -> str:
    return name if nummer is None else f"Nr. {nummer} {name}"

@dataclass(frozen=True)
class _Aenderung:
    """Ein Wert, den der Web-Stand in der Datei ändert. `alt` ist "", wenn dort noch nichts stand."""

    art: str  # „punkte“, „status“, „notiz“ oder „skizze“
    bezeichnung: str  # „Trümmerfeld“, „Notiz Trümmerfeld“ …; "" beim Status
    alt: str
    neu: str
    ersetzt: bool  # ein in der Datei gespeicherter Wert geht verloren
    argumente: tuple  # für die Schreibfunktion, nach conn und Teilnehmer-ID
    vorher: tuple  # die bisherigen Werte im Original
    zusatz: str = ""  # bei langen Notizen: was anders ist

    def __str__(self) -> str:
        wechsel = f"{self.alt} → {self.neu}" if self.alt else self.neu
        return (f"{self.bezeichnung}: {wechsel}" if self.bezeichnung else wechsel) + self.zusatz

    def schreiben(self, conn, teilnehmer_id: int) -> None:
        """Ohne Commit: Alle Werte eines Teilnehmers und ihre Basis gehören zusammen."""
        if self.art == "status":
            # weitergeben=False: der Web-Stand gilt 1:1, auch eine dort je Start
            # zurückgenommene PO3-DQ (Verifikation 15.12.2026, A1).
            dq, abbruch, grund, dq_grund = self.argumente
            setze_ergebnis_status(conn, teilnehmer_id, dq, abbruch, abbruch_grund=grund, dq_grund=dq_grund,
                                  weitergeben=False, commit=False)
        else:
            {"punkte": eintragen_ergebnis, "notiz": setze_notiz, "skizze": setze_skizze}[self.art](
                conn, teilnehmer_id, *self.argumente, commit=False)

def _aenderungen(ergebnis: dict, ziel_teilnehmer: dict, ziel_ergebnis: dict,
                 loeschen=()) -> tuple[list[_Aenderung], list[str], list[str]]:
    """Was der Web-Stand `ergebnis` an diesem Teilnehmer ändern würde, ohne zu schreiben: (Änderungen, „im Web leer“ je
    Disziplin, Disziplinen mit verworfener Skizze). `loeschen`: Disziplinen, deren Punkte wegsollen, wenn sie leer sind.
    Ungültige Netzdaten lösen ValueError aus."""
    status = _status_aus_ergebnis(ergebnis)
    notizen = _notizen_aus_ergebnis(ergebnis)
    skizzen, verworfen = _skizzen_aus_ergebnis(ergebnis, ziel_teilnehmer.get("stufe"), ziel_ergebnis)
    aenderungen: list[_Aenderung] = []
    im_web_leer: list[str] = []
    for disziplin, spalten in DISZIPLIN_SPALTEN.items():
        neu, alt = tuple(ergebnis.get(s) for s in spalten), tuple(ziel_ergebnis.get(s) for s in spalten)
        if any(p is not None and type(p) is not int for p in neu):  # auch kein bool
            raise ValueError(f"Ungültige Punkte ({disziplin})")
        hatte_wert = alt != (None, None)
        if neu == (None, None) and hatte_wert and disziplin in loeschen:
            aenderungen.append(_Aenderung("punkte", disziplin, _punkte_text(*alt), "gelöscht", True, (disziplin, *neu), alt))
        elif neu == (None, None):
            # Codeprüfung 22.09., G2: im Web leer, in der Datei gefüllt - der Wert bleibt und wird gemeldet.
            if hatte_wert:
                im_web_leer.append(f"{disziplin}: in der Web-Erfassung leer, in der Termin-Datei {_punkte_text(*alt)} (beibehalten)")
        elif neu != alt:
            aenderungen.append(_Aenderung("punkte", disziplin, _punkte_text(*alt) if hatte_wert else "", _punkte_text(*neu),
                                          hatte_wert, (disziplin, *neu), alt))
    # Disqualifikation/Abbruch: `ergebnis` ersetzt den Stand der Datei (setzen UND zurücknehmen; Marco 18.11.2026). Was ohne
    # Basis nur in der Datei steht, hat _abgleichen vorher eingesetzt oder weggelassen, ebenso bei Notiz und Skizze.
    if status is not None:
        neu_dq, neu_abbruch, neu_grund, neu_dq_grund = status
        neu_grund = neu_grund if neu_abbruch else None
        alt = (bool(ziel_ergebnis.get("disqualifiziert")), bool(ziel_ergebnis.get("abbruch")), abbruch_code(ziel_ergebnis),
               dq_code(ziel_ergebnis))
        if neu_grund is ABBRUCH_GRUND_UNBEKANNT:
            neu_grund = alt[2] if alt[1] and alt[2] in ABBRUCH_GRUENDE_NUR_NEU else None
        if neu_dq_grund is DQ_GRUND_UNBEKANNT:
            neu_dq_grund = alt[3]
        neu = (neu_dq, neu_abbruch, neu_grund, neu_dq_grund if neu_dq else None)
        if alt != neu:
            aenderungen.append(_Aenderung("status", "", _status_text(*alt), _status_text(*neu), alt[0] or alt[1], neu, alt))
    # Notizen zum Bewertungsbogen: der Web-Stand führt (auch leer = gelöscht).
    for disziplin, neu_notiz in notizen.items():
        alt_notiz = ziel_ergebnis.get(NOTIZ_SPALTEN[disziplin]) or None
        if neu_notiz != alt_notiz:
            stelle = _stelle(alt_notiz, neu_notiz) if alt_notiz and neu_notiz else None
            aenderungen.append(_Aenderung(
                "notiz", f"Notiz {disziplin}", _notiz_text(alt_notiz) if alt_notiz else "",
                "gelöscht" if not neu_notiz else _neben((alt_notiz,), (neu_notiz,)) if alt_notiz else _notiz_text(neu_notiz, 80), alt_notiz is not None, (disziplin, neu_notiz), (alt_notiz,),
                f" (anders ist: {stelle[0]} → {stelle[1]})" if stelle else ""))
    # Skizze (B21): der Web-Stand führt wie bei den Notizen.
    for disziplin, neu_werte in skizzen.items():
        alt_werte = tuple(ziel_ergebnis.get(s) for s in skizzen_spalten(disziplin))
        if neu_werte != alt_werte:
            hatte_wert = any(w is not None for w in alt_werte)
            aenderungen.append(_Aenderung(
                "skizze", f"Skizze {disziplin}", _einzeilig(skizze_text(disziplin, *alt_werte)) if hatte_wert else "",
                "gelöscht" if ist_leer(neu_werte) else _einzeilig(skizze_text(disziplin, *neu_werte)), hatte_wert,
                (disziplin, *neu_werte), alt_werte))
    return aenderungen, im_web_leer, verworfen

@dataclass(frozen=True)
class WebStand:
    """Alles, was gerade in einem Web-Termin steht. `kennung`: siehe termin_kennung; None bei einem älteren Server, dann gibt es
    keine Vergleichsbasis. `name` unterscheidet im Bericht mehrere Termine."""

    paare: tuple[tuple[dict, dict], ...]
    kennung: str | None = None
    name: str = ""
    ungueltig: tuple[str, ...] = ()


def web_stand(teilnehmer_liste, kennung: str | None = None, name: str = "") -> WebStand:
    """Aus der Liste des Web-Servers. ValueError, wenn sie keine ist."""
    paare, ungueltig = _paare_aus_liste(teilnehmer_liste)
    return WebStand(tuple(paare), kennung, name, tuple(ungueltig))


@dataclass(frozen=True)
class _Beitrag:
    """Ein Teilnehmer eines Web-Termins mit der Basis, die zu ihm und seinem Gegenstück in der Datei gehört."""

    stand: WebStand
    teilnehmer: dict
    ergebnis: dict
    nummer: int | None  # ID im Web; None ohne Basis
    zeile: Basiszeile | None


@dataclass
class _Abgleich:
    """Was das Holen an einem Teilnehmer der Datei ändert. `offen`: Gruppen, über die nicht entschieden ist; ihre Basis bleibt."""

    aenderungen: list[_Aenderung]
    leer: list[str]
    nur_hier: list[str]
    verworfen: list[str]
    entscheidungen: dict[str, Entscheidung]
    hier: dict[str, tuple]
    offen: set[str]


def _gruppe_text(gruppe: str) -> str:
    art, _, disziplin = gruppe.partition(":")
    return {"punkte": disziplin, "dq": "Disqualifikation", "abbruch": "Abbruch", "notiz": f"Notiz {disziplin}",
            "skizze": f"Skizze {disziplin}"}[art]


def _wert_text(gruppe: str, wert: tuple) -> str:
    art, _, disziplin = gruppe.partition(":")
    if art in ("dq", "abbruch"):
        if not wert[0]:
            return "nein"
        grund = DQ_GRUENDE[wert[1]][0] if art == "dq" and wert[1] in DQ_GRUENDE else abbruch_statustext(wert[1]) if (
            art == "abbruch" and wert[1] in ALLE_ABBRUCH_CODES) else None
        return f"ja ({grund})" if grund else "ja"
    if ist_leer(wert):
        return "nichts"
    if art == "punkte":
        return _punkte_text(*wert)
    return _notiz_text(wert[0]) if art == "notiz" else _einzeilig(skizze_text(disziplin, *wert))


def _neben(anderer: tuple, notiz: tuple) -> str:
    """Eine Notiz, die neben einer anderen steht; sehen beide gleich aus, mit dem Grund."""
    text = _notiz_text(notiz[0])
    return text + _NUR_ABSTAENDE if notiz != anderer and text == _notiz_text(anderer[0]) else text


def _hier_text(gruppe: str, hier: tuple, im_web) -> str:
    """Der Wert der Datei, der neben diesen Werten aus dem Web steht."""
    if gruppe.startswith("notiz:") and not ist_leer(hier):
        return next((t for w in im_web if not ist_leer(w) and (t := _neben(w, hier)) != _notiz_text(hier[0])), _notiz_text(hier[0]))
    return _wert_text(gruppe, hier)


def _stelle_text(gruppe: str, hier: tuple, web: tuple, vorher: bool = False) -> str:
    """Bei langen Notizen hinter beiden Fassungen: „ (anders ist: hier „… gut“, im Web „… sehr gut“)“."""
    stelle = _stelle(hier[0], web[0]) if gruppe.startswith("notiz:") and not ist_leer(hier) and not ist_leer(web) else None
    return f" (anders ist: {'vorher ' if vorher else ''}hier {stelle[0]}, im Web {stelle[1]})" if stelle else ""


def _spalten_zum_wert(gruppe: str, wert: tuple) -> dict:
    if gruppe == "dq":
        return dq_spalten((wert[1] or DQ_OHNE_GRUND) if wert[0] else None)
    if gruppe == "abbruch":
        return abbruch_spalten((wert[1] or ABBRUCH_OHNE_GRUND) if wert[0] else None)
    return dict(zip(WERT_GRUPPEN[gruppe], wert))


def _nur_hier_text(gruppe: str, wert: tuple, web: tuple | None = None) -> str:
    """`web`: was im Web dazu steht, wenn dort nur ein Teil fehlt."""
    mit_web = web is not None and not ist_leer(web)
    nur_notiz = gruppe.startswith("notiz:") and not mit_web and not ist_leer(wert)
    text = f"{_gruppe_text(gruppe)}: {_notiz_text(wert[0], 80) if nur_notiz else _wert_text(gruppe, wert)}"
    if mit_web:
        text += f" (im Web: {_wert_text(gruppe, web)})"
    return text + (
        ". Die Position lässt sich nur im Web löschen: neu veröffentlichen, dort löschen, noch einmal holen"
        if gruppe.startswith("skizze:") else "")


def _leer_im_ergebnis(ergebnis: dict, gruppe: str) -> bool:
    """Sagt dieses (geprüfte) Ergebnis aus dem Web, dass hier nichts eingetragen ist? Auch ohne die Spalten neuerer Versionen."""
    if gruppe in ("dq", "abbruch"):
        return "disqualifiziert" in ergebnis and "abbruch" in ergebnis and not ergebnis[WERT_GRUPPEN[gruppe][0]]
    werte = [ergebnis[s] for s in WERT_GRUPPEN[gruppe] if s in ergebnis]
    return bool(werte) and all(w is None or (isinstance(w, str) and not w.strip()) for w in werte)


def _ohne_basis(ergebnis: dict, hier: dict[str, tuple]) -> tuple[dict, list[str]]:
    """(Ergebnis aus dem Web, in dem nichts mehr fehlt, was hier steht; Texte dazu). Punkte behandelt _aenderungen."""
    ergebnis, texte = dict(ergebnis), []
    for gruppe, spalten in WERT_GRUPPEN.items():
        if gruppe.startswith("punkte:") or ist_leer(hier[gruppe]):
            continue
        if _leer_im_ergebnis(ergebnis, gruppe):
            texte.append(_nur_hier_text(gruppe, hier[gruppe]))
            if gruppe in ("dq", "abbruch"):  # beide Status werden zusammen geschrieben
                ergebnis.update(_spalten_zum_wert(gruppe, hier[gruppe]))
            else:
                for spalte in spalten:
                    ergebnis.pop(spalte, None)
            continue
        if not ({"disqualifiziert", "abbruch"} if gruppe in ("dq", "abbruch") else set(spalten)) & ergebnis.keys():
            continue
        im_web = werte_je_gruppe({**dict.fromkeys(spalten), **ergebnis})[gruppe]
        wert = zusammengefuehrt(gruppe, hier[gruppe], im_web)
        if wert != im_web:
            if all(s in ergebnis for s, w in _spalten_zum_wert(gruppe, hier[gruppe]).items() if w is not None):
                # Sonst kennt eine ältere Web-Version die Angabe nicht: Dort konnte sie niemand entfernen.
                texte.append(_nur_hier_text(gruppe, wert, im_web))
            ergebnis.update(_spalten_zum_wert(gruppe, wert))
    return ergebnis, texte


def _abgleichen(beitraege: list[_Beitrag], ziel: dict, ziel_ergebnis: dict, loeschen=(), hier_gilt=()) -> _Abgleich:
    """Entscheidet je Wert, was gilt (db_web_basis.entscheide). `loeschen`: Disziplinen, deren im Web gelöschte Punkte nach
    Rückfrage auch hier wegsollen; `hier_gilt`: Gruppen, für die nach Rückfrage der Wert der Datei gilt, obwohl sich die
    Web-Termine widersprechen. Ungültige Netzdaten lösen ValueError aus."""
    for b in beitraege:
        _aenderungen(b.ergebnis, ziel, ziel_ergebnis)  # prüft
    hier = werte_je_gruppe({**{s: None for spalten in WERT_GRUPPEN.values() for s in spalten}, **ziel_ergebnis})
    if len(beitraege) == 1 and beitraege[0].zeile is None:  # ohne Basis: Das Web gilt, aber was dort leer ist, löscht nichts
        ergebnis, nur_hier = _ohne_basis(beitraege[0].ergebnis, hier)
        aenderungen, leer, verworfen = _aenderungen(ergebnis, ziel, ziel_ergebnis)
        return _Abgleich(aenderungen, leer, nur_hier, verworfen, {}, hier, {f"skizze:{d}" for d in verworfen})
    im_web = [werte_je_gruppe(b.ergebnis) for b in beitraege]
    entscheidungen: dict[str, Entscheidung] = {}
    wirksam: dict = {}  # was nach dem Holen in der Datei stehen soll, in der Form eines Ergebnisses
    leer, nur_hier, offen = [], [], set()
    for gruppe in WERT_GRUPPEN:
        web = [WebWert(w[gruppe], b.zeile.werte.get(gruppe) if b.zeile else None, b.stand.name,
                       b.zeile.behalten.get(gruppe) if b.zeile else None)
               for b, w in zip(beitraege, im_web) if gruppe in w]
        if web:
            e = entscheide(gruppe, hier[gruppe], web)
            if e.art == "widerspruch" and gruppe in hier_gilt:
                e = Entscheidung("bleibt", im_web=tuple(w for w in e.im_web if w.web != hier[gruppe]))
            entscheidungen[gruppe] = e
    for gruppe in WERT_GRUPPEN:
        art, _, disziplin = gruppe.partition(":")
        wert, e = hier[gruppe], entscheidungen.get(gruppe)
        if e is not None:
            if e.uebernehmen:
                wert = e.wert
                if all(w.basis is None for w in e.im_web):
                    wert = zusammengefuehrt(gruppe, hier[gruppe], wert)
                    if wert != e.wert:
                        nur_hier.append(_nur_hier_text(gruppe, wert, e.wert))
            elif e.art == "geloescht" and disziplin in loeschen:
                wert = (None, None)
            elif e.art in ("geloescht", "widerspruch"):
                offen.add(gruppe)
            elif e.art == "leer" and art != "punkte":
                nur_hier.append(_nur_hier_text(gruppe, wert))
            elif e.art == "leer":
                leer.append(f"{disziplin}: in der Web-Erfassung leer, in der Termin-Datei {_punkte_text(*wert)} (beibehalten)")
        if wert != hier[gruppe] or art in ("punkte", "dq", "abbruch"):  # Notiz und Skizze fehlen, wenn sie bleiben
            wirksam.update(_spalten_zum_wert(gruppe, wert))
    aenderungen, _leer, verworfen = _aenderungen(wirksam, ziel, ziel_ergebnis, loeschen)
    return _Abgleich(aenderungen, leer, nur_hier, verworfen, entscheidungen, hier, offen | {f"skizze:{d}" for d in verworfen})


@dataclass(frozen=True)
class Berichtigung:
    """Ein Start, der im Web und in der Datei bis auf Nachname oder Hund gleich ist (_schreibfehler), samt dem, was die
    Übernahme ändert. Gleich nur bei genau denselben Angaben und Werten: Bestätigt ist, was der Nutzer gesehen hat."""

    feld: str  # „Nachname“ oder „Hund“
    web: tuple  # Startnummer, Nachname, Vorname, Hund, Art, LK, Disziplin
    datei: tuple
    ziel_id: int
    aenderungen: tuple[_Aenderung, ...]
    werte: tuple[str, ...]  # alles, was im Web eingetragen ist
    bekannt: bool = False  # schon beim letzten Holen bestätigt

    @property
    def paar(self) -> tuple:
        """Die beiden Starts ohne Werte: Dafür gilt ein Ja auch beim nächsten Holen."""
        return self.web, self.datei

    @property
    def abweichung(self) -> str:
        stelle = 1 if self.feld == "Nachname" else 3
        web, hier = _gegenueber(self.web[stelle], self.datei[stelle])
        return f"Im Web {self.feld} „{web}“, hier „{hier}“"


@dataclass(frozen=True)
class Loeschung:
    """Punkte, die ein Richter im Web seit dem letzten Holen gelöscht hat und die in der Datei noch stehen. Gelöscht werden sie
    hier nur nach einem Ja (Marco 25.12.2026)."""

    ziel_id: int
    wer: str
    disziplin: str
    punkte: tuple

    @property
    def text(self) -> str:
        return f"{self.wer} – {self.disziplin}: im Web gelöscht, hier {_punkte_text(*self.punkte)}"


@dataclass(frozen=True)
class Widerspruch:
    """In mehreren Web-Terminen steht Verschiedenes, und in der Datei steht ein Wert. Aus den Werten allein ist nicht zu sehen, ob
    ihn jemand nach dem Vergleich eingetragen hat oder ob er nur aus dem einen Termin kam. Deshalb gilt er erst nach einem Ja."""

    ziel_id: int
    wer: str
    gruppe: str
    hier: tuple
    im_web: tuple[tuple[str, tuple], ...]  # (Name des Termins, Wert)

    @property
    def was(self) -> str:
        return _gruppe_text(self.gruppe)

    @property
    def hinweis(self) -> str:
        return SKIZZE_NUR_IM_WEB if self.gruppe.startswith("skizze:") else ""

    @property
    def text(self) -> str:
        return (f"{self.wer} – {self.was}: {_widerspruch_text(self.gruppe, self.im_web)}, "
                f"hier {_hier_text(self.gruppe, self.hier, [w for _name, w in self.im_web])}")


#: Für die Position des Gegenstands gibt es am PC keine Eingabe; ein Widerspruch endet, wenn überall dasselbe steht.
SKIZZE_NUR_IM_WEB = "Die Position lässt sich nur im Web ändern. Trag sie dort in den genannten Terminen gleich ein."


def _widerspruch_text(gruppe: str, im_web) -> str:
    """„im Web 40/20 (veröffentlicht …) und 47/36 (veröffentlicht …)“"""
    return "im Web " + " und ".join(sorted({
        _wert_text(gruppe, wert) + (f" ({name})" if name else "") for name, wert in im_web}))


def _angaben(t: dict) -> tuple:
    return tuple(t.get(f) for f in ("startnummer", "nachname", "vorname", "rufname_hund", "art", "stufe", "disziplin"))


class _Zuordner:
    """Ordnet die Teilnehmer aller Web-Termine denen der Datei zu und findet zu jedem seine Basis. Schreibt nichts."""

    def __init__(self, ziel_conn, staende: list[WebStand]):
        self.conn, self.staende = ziel_conn, staende
        self.ziel_liste = list_teilnehmer(ziel_conn)
        self.nach_id = {t["id"]: t for t in self.ziel_liste}
        self.basis = basis_lesen(ziel_conn) if any(s.kennung for s in staende) else {}
        zahlen = [Counter(web_id(e) for _t, e in s.paare) for s in staende]
        self.nummern = {id(s): {n for n, zahl in z.items() if n is not None and zahl == 1 and s.kennung} for s, z in zip(staende, zahlen)}
        #: je Stand: Index -> Berichtigung
        self.berichtigungen: list[dict[int, Berichtigung]] = []
        self.zuordnungen = []
        for stand in staende:
            teilnehmer = [t for t, _ergebnis in stand.paare]
            zuordnung = _zuordnung(teilnehmer, self.ziel_liste)
            self.zuordnungen.append(zuordnung)
            self.berichtigungen.append(self._berichtigungen(stand, _schreibfehler(teilnehmer, self.ziel_liste, zuordnung)))

    def beitrag(self, stand: WebStand, index: int, ziel_id: int | None) -> _Beitrag:
        """`ziel_id` None: nicht zugeordnet, die Basis zählt dann ohne Vergleich mit dem Teilnehmer der Datei."""
        teilnehmer, ergebnis = stand.paare[index]
        nummer = web_id(ergebnis)
        if nummer not in self.nummern[id(stand)]:  # ältere Server, oder dieselbe ID zweimal
            nummer = None
        zeile = self.basis.get(stand.kennung, {}).get(nummer) if nummer is not None else None
        if zeile is not None and ziel_id is not None and zeile.teilnehmer_id != ziel_id:
            zeile = None
        return _Beitrag(stand, teilnehmer, ergebnis, nummer, zeile)

    def ziel_ergebnis(self, ziel_id: int) -> dict:
        return get_ergebnis(self.conn, ziel_id) or {}

    def _berichtigungen(self, stand: WebStand, kandidaten) -> dict[int, Berichtigung]:
        """Ohne Starts, für die im Web nichts oder etwas Ungültiges eingetragen ist."""
        ergebnis = {}
        for index, (ziel, feld) in kandidaten.items():
            b = self.beitrag(stand, index, ziel["id"])
            werte_im_web = eingetragene_werte(b.ergebnis)
            if not werte_im_web and b.zeile is None:
                continue
            paar = _angaben(b.teilnehmer), _angaben(ziel)
            with suppress(ValueError):
                abgleich = _abgleichen([b], ziel, self.ziel_ergebnis(ziel["id"]))
                ergebnis[index] = Berichtigung(feld, *paar, ziel["id"], tuple(abgleich.aenderungen), tuple(werte_im_web),
                                               b.zeile is not None and b.zeile.paar == paar)
        return ergebnis

    def nichts_neues(self, b: _Beitrag) -> bool:
        """Im Web steht noch genau das, was die Basis sagt: Es ist in der Datei angekommen oder kam von dort."""
        return basis_unberuehrt({b.nummer: b.zeile} if b.zeile else None, [b.ergebnis])

    def starts(self, bestaetigt=()):
        """(Teilnehmer der Datei, Beiträge, Arten der Zuordnung, Berichtigungen dazu) je Teilnehmer mit etwas im Web, dann die
        nicht zugeordneten als (Beitrag, Grund, Berichtigung oder None)."""
        starts: dict[int, tuple[dict, list, list, list]] = {}
        ohne = []
        for stand, zuordnung, berichtigungen in zip(self.staende, self.zuordnungen, self.berichtigungen):
            for index, (ziel, art) in enumerate(zuordnung):
                b = berichtigungen.get(index)
                if b is not None and (not b.aenderungen or b.bekannt or b in bestaetigt):
                    ziel, art = self.nach_id[b.ziel_id], "berichtigt"
                if ziel is None:
                    ohne.append((self.beitrag(stand, index, None), art, b))
                    continue
                _ziel, beitraege, arten, dazu = starts.setdefault(ziel["id"], (ziel, [], [], []))
                beitraege.append(self.beitrag(stand, index, ziel["id"]))
                arten.append(art)
                dazu.append(b)
        return list(starts.values()), ohne


def _anzeige_name(ziel: dict, beitraege: list[_Beitrag], zusatz: bool = True) -> str:
    """„Nr. 4 Muster, Anna“ aus der Datei: Dort sucht man danach. Fehlt die Nummer, hilft die aus dem Web. Heißt der Start im
    Web anders, steht das dabei."""
    nummer = ziel.get("startnummer") or next((b.teilnehmer.get("startnummer") for b in beitraege), None)
    anders = next((b.teilnehmer for b in beitraege
                   if [_vergleichstext(b.teilnehmer.get(f)) for f in ("nachname", "vorname")]
                   != [_vergleichstext(ziel.get(f)) for f in ("nachname", "vorname")]), None)
    if anders is None or not zusatz:
        return _mit_nummer(nummer, _name(ziel))
    dort, hier = _gegenueber(anders, ziel, _name)
    return f"{_mit_nummer(nummer, hier)} (im Web: {dort})"


def _loeschungen(ziel: dict, wer: str, abgleich: _Abgleich) -> list[Loeschung]:
    return [Loeschung(ziel["id"], wer, gruppe.partition(":")[2], abgleich.hier[gruppe])
            for gruppe, e in abgleich.entscheidungen.items() if e.art == "geloescht"]


def _widersprueche(ziel: dict, wer: str, abgleich: _Abgleich) -> list[Widerspruch]:
    """Nur wo in der Datei etwas steht; „keine Disqualifikation“ und „kein Abbruch“ sind auch eine Antwort."""
    return [Widerspruch(ziel["id"], wer, gruppe, abgleich.hier[gruppe], tuple(sorted(((w.termin, w.web) for w in e.im_web), key=str)))
            for gruppe, e in abgleich.entscheidungen.items()
            if e.art == "widerspruch" and (gruppe in ("dq", "abbruch") or not ist_leer(abgleich.hier[gruppe]))]


def ohne_vergleich(ziel_conn, staende: list[WebStand]) -> list[str]:
    """Teilnehmer, zu denen in einem sonst bekannten Web-Termin die Basis fehlt (z. B. weil sie sich beim Veröffentlichen nicht
    unterscheiden ließen) und deren Werte hier das Holen deshalb überschreibt. Schreibt nichts."""
    zuordner = _Zuordner(ziel_conn, staende)
    namen = []
    for ziel, beitraege, _arten, _dazu in zuordner.starts()[0]:
        if any(b.zeile is None and b.stand.kennung in zuordner.basis for b in beitraege):
            with suppress(ValueError):
                if any(a.ersetzt for a in _abgleichen(beitraege, ziel, zuordner.ziel_ergebnis(ziel["id"])).aenderungen):
                    namen.append(_anzeige_name(ziel, beitraege))
    return namen


def teilnehmer_vergleichen(ziel_conn, stand: WebStand) -> tuple[int, list[str]]:
    """(Wie viele Teilnehmer dieses Web-Termins stehen in der Datei; die anderen, zum Anzeigen). Gehört der Termin zu einer
    früheren Prüfung aus derselben, weiterverwendeten Datei, fehlen hier meist einige oder alle. Wer nur als berichtigt
    zugeordnet ist (anderer Nachname oder Hund, auch nach einem Ja des Nutzers), zählt zu den anderen. Schreibt nichts."""
    zuordner = _Zuordner(ziel_conn, [stand])
    starts, ohne = zuordner.starts()
    andere = [b for _ziel, beitraege, arten, _dazu in starts for b, art in zip(beitraege, arten) if art == "berichtigt"]
    andere += [b for b, _grund, _frage in ohne if not _steht_hier(zuordner, b)]
    fremd = [_mit_nummer(b.teilnehmer.get("startnummer"), _teilnehmer_kurztext(b.teilnehmer)) for b in andere]
    return len(stand.paare) - len(fremd), [*fremd, *stand.ungueltig]


def _steht_hier(zuordner: _Zuordner, beitrag: _Beitrag) -> bool:
    """Nur die Startnummern sind inzwischen anders vergeben, die Werte sind da."""
    def wer(t):
        return _vergleichstext(t.get("vorname")), _teilnehmer_merkmale(t)

    gleich = [t for t in zuordner.ziel_liste if wer(t) == wer(beitrag.teilnehmer)]
    if len(gleich) != 1:
        return False
    hier = werte_je_gruppe(zuordner.ziel_ergebnis(gleich[0]["id"]))
    return all(ist_leer(wert) or wert == hier.get(gruppe) for gruppe, wert in werte_je_gruppe(beitrag.ergebnis).items())


def nur_im_web(ziel_conn, staende: list[WebStand]) -> list[str]:
    """Alles aus unterschiede_zum_web in einer Liste."""
    return [zeile for zeilen in unterschiede_zum_web(ziel_conn, staende) for zeile in zeilen]


def nicht_in_der_datei(ziel_conn, stand: WebStand, neuere: Collection[str] = ()) -> list[Abweichung]:
    """Was in diesem Web-Termin steht und in der Datei fehlt oder anders lautet. Nur wenn das leer ist, gilt er als geholt (Marco 27.12.2026):
    Die Vergleichsbasis allein sieht nicht, dass jemand den alten Wert aus einer Kopie zurückgeholt hat. Ohne verworfene Skizzen-Angaben
    (ImportBericht.vollstaendig). `neuere`: Kennungen der Web-Termine, die sicher später veröffentlicht sind; was von dort geholt wurde und
    den Wert aus diesem hier ersetzt hat, fehlt (`_ueberholt`)."""
    return _nach_ueberholt(ziel_conn, stand, neuere)[0]


def _nach_ueberholt(conn, stand: WebStand, neuere: Collection[str]) -> tuple[list[Abweichung], list[Abweichung]]:
    """Was in diesem Web-Termin anders steht, und getrennt davon die Werte, die ein Richter in einem neueren Web-Termin berichtigt hat (Marco
    27.12.2026: Die letzte Änderung zählt). Das nur, wenn feststeht, dass der Wert der Datei von dort geholt wurde und genau diesen hier
    ersetzt hat, dieser seither unverändert ist und nichts aus einer Kopie zurückkam."""
    alle = [a for teil in abweichungen_zum_web(conn, [stand]) for a in teil if not a.verworfen]
    if not alle:
        return [], []
    ueberholt = ueberholte_werte(conn, stand.kennung, neuere)
    ja = [ueberholt(a.ziel_id, a.gruppe, a.wert) for a in alle]
    return [a for a, weg in zip(alle, ja) if not weg], [a for a, weg in zip(alle, ja) if weg]


def ueberholte_werte(conn, kennung: str, neuere: Collection[str]) -> Callable[[int | None, str, object], bool]:
    """Sagt zu (Teilnehmer der Datei, Wertgruppe, Wert) aus dem Web-Termin `kennung`, ob ihn nachweislich ein Wert aus einem der `neuere`
    ersetzt hat, der jetzt in der Datei steht (Bedingungen: `_nach_ueberholt`). Liest nur beim Aufruf dieser Funktion aus der Datei."""
    if not neuere or not kennung or (aus_kopie := aus_kopie_lesen(conn)) is None:
        return lambda _ziel_id, _gruppe, _wert: False
    basis, ergebnisse = basis_lesen(conn), ergebnisse_je_teilnehmer(conn)
    seine = basis.get(kennung, {}).values()
    spaeter = [z for k in neuere if k != kennung for z in basis.get(k, {}).values()]

    def ueberholt(ziel_id: int | None, gruppe: str, wert) -> bool:
        if ziel_id is None or ziel_id in aus_kopie:
            return False
        hier = werte_je_gruppe({**dict.fromkeys(s for spalten in WERT_GRUPPEN.values() for s in spalten), **(ergebnisse.get(ziel_id) or {})})[gruppe]
        return (not ist_leer(hier) and [z.werte.get(gruppe) for z in seine if z.teilnehmer_id == ziel_id] == [wert]
                and any(z.teilnehmer_id == ziel_id and z.werte.get(gruppe) == hier and gruppe in z.geholt
                        and z.geholt[gruppe][0] == hier and wert in z.geholt[gruppe][1] for z in spaeter))

    return ueberholt


def bewusst_abweichend(conn, stand: WebStand, neuere: Collection[str] = ()) -> list[Abweichend] | None:
    """Ist aus diesem Web-Termin alles geholt, und steht hier nur deshalb etwas anderes, weil es am PC geändert wurde? Dann diese Werte des
    Web-Termins ([]: alles gleich). None, wenn das Holen noch etwas änderte, fragte oder offen ließe, etwas davon keinem Teilnehmer der Datei
    gehört oder der Wert der Datei aus einer Kopie zurückgekommen sein kann."""
    anders = nicht_in_der_datei(conn, stand, neuere)
    if stand.ungueltig or anders and not holen_vorschau(conn, [stand]).nichts_neues:
        return None
    aus_kopie = aus_kopie_lesen(conn) if anders else frozenset()
    if aus_kopie is None or any(a.ziel_id is None or a.ziel_id in aus_kopie for a in anders):
        return None
    return [(a.ziel_id, a.gruppe, a.wert) for a in anders]


def nur_noch_unterschiede(conn, stand: WebStand, genannt: Collection[str]) -> bool:
    """Nach einem Holen ohne Fehler: Bleibt aus diesem Web-Termin nur übrig, was auch ein weiteres Holen nicht übernehmen könnte, ohne Frage und ohne
    Änderung (andere Werte in der Datei, Teilnehmer nicht darin)? Nur, wenn jeder Eintrag ohne Teilnehmer mit Name und Werten in `genannt` steht,
    den Zeilen für den Nutzer. Im Zweifel nein."""
    if stand.ungueltig or (vorschau := holen_vorschau(conn, [stand])).neu:
        return False
    zuordner = _Zuordner(conn, [stand])
    ohne = [b for b, _grund, _frage in zuordner.starts()[1] if eingetragene_werte(b.ergebnis)]
    return vorschau.ungeklaert == sum(not zuordner.nichts_neues(b) for b in ohne) and all(
        any(zeile.startswith(_ohne_teilnehmer_text(b)) for zeile in genannt) for b in ohne)


def _ohne_teilnehmer_text(beitrag: _Beitrag) -> str:
    """„Nr. 4 Muster, Anna (Rex, DK LK 1): Trümmerfeld 40/20“ zu einem Eintrag, zu dem es in der Datei keinen Teilnehmer gibt."""
    wer = _mit_nummer(beitrag.teilnehmer.get("startnummer"), _teilnehmer_kurztext(beitrag.teilnehmer))
    werte = eingetragene_werte(beitrag.ergebnis)
    return f"{wer}: {', '.join(werte)}" if werte else wer


class BekannteAbweichung(NamedTuple):
    ziel_id: int
    wer: tuple  # (Startnummer, Nachname, Vorname) in der Datei
    gruppe: str
    werte: tuple  # (im Web, in der Datei)
    text: str  # „Nr. 4 Muster, Anna – Trümmerfeld: im Web 47/36, hier 40/20“


def bekannte_abweichungen(conn, alle: Mapping[tuple[str, str], Collection[Abweichend]] | None = None) -> dict[
        tuple[str, str], list[BekannteAbweichung]]:
    """(Kennung der Datenbank, Schema des Web-Termins) -> was beim letzten Holen absichtlich anders blieb und es jetzt noch ist. Trägt jemand
    den Wert aus dem Web von Hand ein, fehlt er hier. `alle`: diese statt der in der Datei vermerkten. Wirft bei einer nicht lesbaren Datei."""
    if not (alle := abweichungen_lesen(conn) if alle is None else alle):
        return {}
    ergebnisse, starts, gefunden = ergebnisse_je_teilnehmer(conn), {t["id"]: t for t in list_teilnehmer(conn)}, {}
    leer = dict.fromkeys(s for spalten in WERT_GRUPPEN.values() for s in spalten)
    for schluessel, werte in alle.items():
        for ziel_id, gruppe, web in werte:
            hier = werte_je_gruppe({**leer, **(ergebnisse.get(ziel_id) or {})})[gruppe]
            if (t := starts.get(ziel_id)) is None or zusammengefuehrt(gruppe, hier, web) == hier:
                continue
            gefunden.setdefault(schluessel, []).append(BekannteAbweichung(
                ziel_id, (t.get("startnummer"), t["nachname"], t.get("vorname") or ""), gruppe, (web, hier),
                f"{_mit_nummer(t.get('startnummer'), _name(t))} – {_beide_werte(gruppe, web, hier)}"))
    return gefunden


def _beide_werte(gruppe: str, web: tuple, hier: tuple) -> str:
    """Beide Werte in einer Zeile. Notizen vollständig, denn sie können sich erst am Ende unterscheiden; alles andere ist kurz."""
    kurz = NOTIZ_MAX + 100 if gruppe.startswith("notiz:") else 80
    return (f"{_gruppe_text(gruppe)}: im Web {_einzeilig(_wert_text(gruppe, web), kurz)}, hier {_einzeilig(_hier_text(gruppe, hier, [web]), kurz)}"
            + _stelle_text(gruppe, hier, web))


def nur_am_pc_geaendert(conn, kennung: str) -> Callable[[int | None, str, object], bool]:
    """Sagt zu (Teilnehmer der Datei, Wertgruppe, Wert im Web), ob genau dieser Wert schon einmal aus dem Web-Termin `kennung` geholt war: Steht
    in der Datei jetzt etwas anderes, wurde es danach am PC geändert. Im Zweifel nein, auch wenn der Wert der Datei aus einer Kopie stammen kann.
    Dass die Basis denselben Wert nennt, genügt nicht: Vielleicht hat das Holen ihn gesehen und nicht übernommen."""
    if not kennung or (aus_kopie := aus_kopie_lesen(conn)) is None:
        return lambda _ziel_id, _gruppe, _wert: False
    seine = list(basis_lesen(conn).get(kennung, {}).values())

    def nur_hier(ziel_id: int | None, gruppe: str, wert) -> bool:
        zeilen = [z for z in seine if z.teilnehmer_id == ziel_id]
        return (ziel_id is not None and ziel_id not in aus_kopie and len(zeilen) == 1 and zeilen[0].werte.get(gruppe) == wert
                and gruppe in zeilen[0].geholt and zeilen[0].geholt[gruppe][0] == wert)

    return nur_hier


class Unterschied(NamedTuple):
    art: str  # „anders“: steht in beiden, „fehlt“: nur im Web, „nur_hier“: nur in der Datei
    gruppe: str
    text: str
    werte: tuple  # (im Web, in der Datei)
    stelle: str = ""  # bei langen Notizen: wo sie sich unterscheiden


def nebeneinander(u: Unterschied) -> str | None:
    """„Trümmerfeld: im Web 40/20, hier 54/28“, ungekürzt; None, wenn die beiden Angaben so gleich aussehen, obwohl sie es nicht sind."""
    web, hier = _wert_text(u.gruppe, u.werte[0]), _hier_text(u.gruppe, u.werte[1], [u.werte[0]])
    return None if web == hier and not u.stelle else f"{_gruppe_text(u.gruppe)}: im Web {web}, hier {hier}{u.stelle}"


def unterschiede(im_web: dict | None, hier: dict | None) -> list[Unterschied] | None:
    """Je Wert, der im Web und in der Datei nicht gleich ist; None, wenn sich etwas davon nicht vergleichen lässt. Ergänzt die Datei den Wert
    aus dem Web nur (zum Beispiel um den Grund), ist er gleich."""
    leer = dict.fromkeys(s for spalten in WERT_GRUPPEN.values() for s in spalten)
    gefunden = []
    try:
        web, datei = werte_je_gruppe({**leer, **(im_web or {})}), werte_je_gruppe({**leer, **(hier or {})})
        for g, w in web.items():
            d = datei[g]
            if ist_leer(w) and ist_leer(d) or not ist_leer(w) and zusammengefuehrt(g, d, w) == d:
                continue
            gefunden.append(Unterschied(
                "nur_hier" if ist_leer(w) else "fehlt" if ist_leer(d) else "anders", g,
                _beide_werte(g, w, d), (w, d), _stelle_text(g, d, w)))
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None
    return gefunden


@dataclass(frozen=True)
class Abweichung:
    """Ein Wert aus einem Web-Termin, der in der Datei fehlt oder anders lautet. `text` ist der Stand beim Vergleichen; was in der
    Datei steht, kann sich danach noch ändern (abweichungen_text)."""

    text: str
    anfang: str = ""  # „Nr. 4 Muster, Anna – Trümmerfeld: im Web 47/36“
    ziel_id: int | None = None  # None: keinem Teilnehmer der Datei zugeordnet
    gruppe: str = ""
    wert: tuple = ()
    verworfen: bool = False  # Skizzen-Angabe, die nicht zur LK in der Datei passt: Sie kommt nie an


def _verworfen(ergebnis: dict, ziel: dict, gruppe: str) -> bool:
    try:
        return gruppe.partition(":")[2] in _skizzen_aus_ergebnis(ergebnis, ziel.get("stufe"), {})[1]
    except ValueError:
        return False


def abweichungen_text(conn, abweichungen: list[Abweichung]) -> list[str]:
    """Je Abweichung eine Zeile mit dem Wert, der JETZT in der Datei steht; ohne solche, die inzwischen auch dort steht."""
    ergebnisse, zeilen = ergebnisse_je_teilnehmer(conn), []
    for a in abweichungen:
        if a.ziel_id is None:
            zeilen.append(a.text)
            continue
        hier = werte_je_gruppe({**dict.fromkeys(s for spalten in WERT_GRUPPEN.values() for s in spalten),
                                **(ergebnisse.get(a.ziel_id) or {})})[a.gruppe]
        if zusammengefuehrt(a.gruppe, hier, a.wert) != hier:
            zeilen.append(f"{a.anfang}, hier {_hier_text(a.gruppe, hier, [a.wert])}{_stelle_text(a.gruppe, hier, a.wert)}")
    return list(dict.fromkeys(zeilen))


def unterschiede_zum_web(ziel_conn, staende: list[WebStand], auch_geholt: list[WebStand] = (),
                         geklaert=()) -> tuple[list[str], list[str]]:
    """Die Texte aus abweichungen_zum_web."""
    offen, abgeloest = abweichungen_zum_web(ziel_conn, staende, auch_geholt, geklaert)
    return [a.text for a in offen], [a.text for a in abgeloest]


def abweichungen_zum_web(ziel_conn, staende: list[WebStand], auch_geholt: list[WebStand] = (),
                         geklaert=()) -> tuple[list[Abweichung], list[Abweichung]]:
    """Was in diesen Web-Terminen eingetragen ist und in der Datei fehlt oder anders lautet, gleich warum. Der zweite Teil: Der
    Wert der Datei steht in einem anderen der Termine oder in einem von `auch_geholt` (über die sonst nichts gesagt wird). Fragt
    absichtlich nicht nach der Vergleichsbasis: Das ist die letzte Prüfung, bevor ein Web-Termin gelöscht wird. `geklaert`: mit Ja
    beantwortete Widersprüche aus genau diesen Ständen; sie fehlen, wenn dort derselbe Web-Wert und derselbe Wert der Datei zu
    sehen war. Schreibt nichts."""
    zuordner = _Zuordner(ziel_conn, [*staende, *auch_geholt])
    starts, ohne = zuordner.starts()
    zeilen, abgeloest = [], []
    for ziel, beitraege, _arten, _dazu in starts:
        hier = werte_je_gruppe({**{s: None for spalten in WERT_GRUPPEN.values() for s in spalten}, **zuordner.ziel_ergebnis(ziel["id"])})
        im_web = [werte_je_gruppe(b.ergebnis) for b in beitraege]
        for b, werte in zip(beitraege, im_web):
            if not any(b.stand is s for s in staende):
                continue
            for gruppe, wert in werte.items():
                # Steht hier nur mehr als dort (etwa zusätzlich ein Grund), ginge nichts verloren.
                if not ist_leer(wert) and zusammengefuehrt(gruppe, hier[gruppe], wert) != hier[gruppe]:
                    if any((w.ziel_id, w.gruppe, w.hier) == (ziel["id"], gruppe, hier[gruppe]) and (b.stand.name, wert) in w.im_web
                           for w in geklaert):
                        continue
                    woanders = not ist_leer(hier[gruppe]) and any(w.get(gruppe) == hier[gruppe] for w in im_web)
                    anfang = (f"{_anzeige_name(ziel, beitraege)} – {_gruppe_text(gruppe)}: "
                              f"{_widerspruch_text(gruppe, [(b.stand.name, wert)])}")
                    (abgeloest if woanders else zeilen).append(Abweichung(
                        f"{anfang}, hier {_hier_text(gruppe, hier[gruppe], [wert])}{_stelle_text(gruppe, hier[gruppe], wert)}", anfang, ziel["id"], gruppe, wert,
                        gruppe.startswith("skizze:") and _verworfen(b.ergebnis, ziel, gruppe)))

    for beitrag, grund, _frage in ohne:
        if any(beitrag.stand is s for s in staende) and eingetragene_werte(beitrag.ergebnis) and not _steht_hier(zuordner, beitrag):
            zeilen.append(Abweichung(f"{_ohne_teilnehmer_text(beitrag)} – {grund}"))
    return zeilen, abgeloest


def status_nur_hier(ziel_conn, staende: list[WebStand]) -> list[str]:
    """Disqualifikation, Abbruch und Grund, die in der Datei stehen und in diesen Web-Terminen nicht (abweichungen_zum_web nennt nur,
    was im Web steht). Verloren geht daran nichts. Schreibt nichts."""
    zuordner = _Zuordner(ziel_conn, staende)
    zeilen = []
    for ziel, beitraege, _arten, _dazu in zuordner.starts()[0]:
        hier = werte_je_gruppe({**{s: None for spalten in WERT_GRUPPEN.values() for s in spalten}, **zuordner.ziel_ergebnis(ziel["id"])})
        for b in beitraege:
            im_web = werte_je_gruppe(b.ergebnis)
            for gruppe in ("dq", "abbruch"):
                wert = im_web.get(gruppe, hier[gruppe])
                if wert != hier[gruppe] and zusammengefuehrt(gruppe, hier[gruppe], wert) == hier[gruppe]:
                    zeilen.append(f"{_anzeige_name(ziel, beitraege)} – {_gruppe_text(gruppe)}: "
                                  f"{_widerspruch_text(gruppe, [(b.stand.name, wert)])}, hier {_wert_text(gruppe, hier[gruppe])}")
    return list(dict.fromkeys(zeilen))


@dataclass(frozen=True)
class Holvorschau:
    """Was das Holen täte, in Teilnehmern. `neu`: Es ändert sich etwas in der Datei, oder das Programm fragt danach. `ungeklaert`: Im
    Web steht etwas, das nicht ankommt. `ersetzt`: Davon wird mindestens ein Wert der Datei ersetzt oder gelöscht, `beide` auf
    beiden Seiten geändert, `bleibt`: nur hier geändert, `fragen`: danach wird noch gefragt. `entfernt`: Seit dem letzten Holen wurden im
    Web Punkte gelöscht, die hier inzwischen anders lauten und deshalb ohne Frage bleiben; auch das ist neu."""

    neu: int = 0
    ungeklaert: int = 0
    ersetzt: int = 0
    beide: int = 0
    bleibt: int = 0
    fragen: int = 0
    passend: int = 0
    entfernt: int = 0
    #: Teilnehmer-ID -> was das Holen dort ersetzt, einträgt oder fragt (_plan_zum_start); unter None, was zu keinem Teilnehmer passt
    plan: dict = field(default_factory=dict, compare=False, repr=False)
    #: „Nr. 4 Muster, Anna – Trümmerfeld: 46/36 → 48/36“: jeder Wert der Datei, den das Holen ohne weitere Frage ersetzt. `eigene`: Er
    #: wurde seit dem letzten Abgleich am PC geändert oder geleert; `vielleicht_eigene`: Das lässt sich nicht sagen; `ersetzungen`: der Rest
    ersetzungen: list = field(default_factory=list, compare=False, repr=False)
    eigene: list = field(default_factory=list, compare=False, repr=False)
    vielleicht_eigene: list = field(default_factory=list, compare=False, repr=False)

    def gleich(self, andere: Holvorschau) -> bool:
        """Täte das Holen noch dasselbe, auch mit denselben Werten? Was nur hier geändert ist und bleibt, zählt nicht."""
        return (self.plan, self.neu, self.ungeklaert, self.entfernt, self.nichts_neues) == (
            andere.plan, andere.neu, andere.ungeklaert, andere.entfernt, andere.nichts_neues)

    @property
    def nichts_neues(self) -> bool:
        """Steht fest, dass das Holen genau dieser Stände nichts ändert und nichts offen lässt?"""
        return self.passend > 0 and not (self.neu or self.ungeklaert)


class DateiGeaendert(Exception):
    """Das Holen täte inzwischen etwas anderes als die gezeigte Holvorschau. Geschrieben ist nichts."""


def _plan_zum_start(ziel: dict, a: _Abgleich) -> str:
    """Was das Holen an einem Teilnehmer täte, zum Vergleichen; "", wenn nichts."""
    beide = any(e.art == "beide" for e in a.entscheidungen.values())
    fragen = [*_loeschungen(ziel, "", a), *_widersprueche(ziel, "", a)]
    return repr((a.aenderungen, fragen, beide)) if a.aenderungen or fragen else ""


def _liste_dazu(a: _Abgleich, x: _Aenderung) -> str | None:
    """In welcher Liste der Holvorschau diese Änderung steht; None, wenn dabei nichts aus der Datei verloren geht."""
    gruppen = ("dq", "abbruch") if x.art == "status" else (f"{x.art}:{x.argumente[0]}",)
    dazu = [(a.hier[g], e) for g in gruppen if (e := a.entscheidungen.get(g)) is not None and e.uebernehmen]
    if any(e.art == "beide" for _hier, e in dazu):
        return "eigene"
    if not x.ersetzt:
        return None
    # Nie abgeglichen, oder er blieb stehen, als ein Richter ihn löschte: weil er hier geändert war oder weil der Nutzer es so wollte.
    unklar = any(not ist_leer(hier) and (all(w.basis is None for w in e.im_web) or any(w.behalten == hier for w in e.im_web)) for hier, e in dazu)
    return "vielleicht_eigene" if unklar or not a.entscheidungen else "ersetzungen"


def holen_vorschau(ziel_conn, staende: list[WebStand]) -> Holvorschau:
    """Rechnet wie importiere_web_staende ohne Antworten, schreibt aber nichts."""
    zuordner = _Zuordner(ziel_conn, staende)
    starts, ohne = zuordner.starts()
    zahl: Counter = Counter(passend=len(starts), ungeklaert=sum(len(s.ungueltig) for s in staende))
    plan: dict = {}
    listen: dict[str, list[str]] = {"eigene": [], "vielleicht_eigene": [], "ersetzungen": []}
    for ziel, beitraege, _arten, _dazu in starts:
        try:
            a = _abgleichen(beitraege, ziel, zuordner.ziel_ergebnis(ziel["id"]))
        except ValueError:
            zahl["ungeklaert"] += 1
            continue
        arten = {e.art for e in a.entscheidungen.values()}
        frage = "geloescht" in arten or bool(_widersprueche(ziel, "", a))
        entfernt = any(e.art == "behalten" and e.neu for e in a.entscheidungen.values())
        if text := _plan_zum_start(ziel, a):
            plan[ziel["id"]] = text
        for x in a.aenderungen:
            if (liste := _liste_dazu(a, x)) is not None:
                listen[liste].append(f"{_mit_nummer(ziel.get('startnummer'), _name(ziel))} – {replace(x, alt=x.alt or 'leer')}")
        zahl.update(neu=bool(a.aenderungen) or frage or entfernt, ungeklaert="widerspruch" in arten and not frage, fragen=frage, entfernt=entfernt,
                    ersetzt=any(x.ersetzt for x in a.aenderungen), beide="beide" in arten, bleibt=bool(arten & {"bleibt", "behalten"}))
    for beitrag, _grund, frage in ohne:
        if frage is not None:
            zahl.update(neu=1, fragen=1, ersetzt=any(x.ersetzt for x in frage.aenderungen))
            plan[None] = sorted([*plan.get(None, []), repr(frage)])
        elif eingetragene_werte(beitrag.ergebnis) and not zuordner.nichts_neues(beitrag):
            zahl["ungeklaert"] += 1
    return Holvorschau(**zahl, plan=plan, **listen)


def offene_fragen(ziel_conn, staende: list[WebStand]) -> list[Berichtigung | Loeschung | Widerspruch]:
    """Wonach das Programm vor dem Übernehmen fragt. Schreibt nichts."""
    zuordner = _Zuordner(ziel_conn, staende)
    fragen: list[Berichtigung | Loeschung | Widerspruch] = [
        b for je_stand in zuordner.berichtigungen for b in je_stand.values() if b.aenderungen and not b.bekannt]
    for ziel, beitraege, _arten, _dazu in zuordner.starts()[0]:
        with suppress(ValueError):
            abgleich = _abgleichen(beitraege, ziel, zuordner.ziel_ergebnis(ziel["id"]))
            wer = _anzeige_name(ziel, beitraege)
            fragen += [*_loeschungen(ziel, wer, abgleich), *_widersprueche(ziel, wer, abgleich)]
    return fragen


def moegliche_berichtigungen(ziel_conn, teilnehmer_liste) -> list[Berichtigung]:
    """Starts der Web-Liste, die nur wegen eines Schreibfehlers nicht passen (`aenderungen` leer: Der Web-Stand steht schon
    in der Datei, dann gibt es nichts zu fragen). Schreibt nichts."""
    return list(_Zuordner(ziel_conn, [web_stand(teilnehmer_liste)]).berichtigungen[0].values())


def importiere_ergebnisse_nach_startnummer(quelle_conn, ziel_conn, kennung: str | None = None) -> ImportBericht:
    """Überträgt die Ergebnisse aller Teilnehmer in quelle_conn auf die Teilnehmer in ziel_conn. Zuordnung über die
    Startnummer statt über die interne ID, da beide Datenbanken beim Export unabhängig
    voneinander vergebene IDs bekommen haben (siehe kopiere_termin_daten oben). Fehlt die
    Nummer auf einer Seite, zählen Name, Hund und Prüfung, wenn sie eindeutig sind (siehe
    _zuordnung).

    Je Wert gilt, wo etwas geändert wurde, bei beiden Seiten das Web (Marco 25.12.2026), siehe db_web_basis.entscheide. Ohne `kennung` oder für einen Termin,
    den das Programm noch nicht gesehen hat, gibt es keine Basis: Dann gilt, was in der Quelle eingetragen ist. Was dort leer ist,
    bleibt im Ziel stehen und wird gemeldet (Punkte: Codeprüfung 22.09., G2; Disqualifikation, Abbruch, Notiz und Skizze: Marco
    26.12.2026). Eine Rücknahme in der Quelle kommt also nur mit Basis an.

    Alles zu einem Teilnehmer wird zusammen mit seiner Basis in einer Transaktion gespeichert. Scheitert das, bleibt
    er, wie er war, steht unter `fehler`, und der Import macht mit dem nächsten weiter.

    Plausibilitätsprüfung (Codeprüfung 22.09., M2): passt der Teilnehmer mit derselben
    Startnummer im Ziel nicht zur Quelle (siehe _teilnehmer_merkmale), wird NICHTS
    übertragen - sonst landeten Ergebnisse nach einem Startnummerntausch oder bei einer
    falschen Datei still beim falschen Teilnehmer. Meldung im `abweichungen`-Feld."""
    return importiere_web_staende(ziel_conn, [WebStand(
        tuple((t, get_ergebnis(quelle_conn, t["id"]) or {}) for t in list_teilnehmer(quelle_conn)), kennung)])


#: Höchstens so viele Zeilen je Abschnitt, Zeichen je Zeile und Zeichen insgesamt zeigt ein nachgeholter Bericht. Eine echte Prüfung bleibt weit darunter
#: (200 Starts, zehnmal geholt: 2000 Zeilen üblicher Länge; bei lauter sehr langen Notizen rund 960); der Rest wird gezählt. Die Abschnitte kommen in der Reihenfolge von
#: _JE_START dran, das Wichtigste zuerst.
_BERICHT_ZEILEN, _BERICHT_ZEICHEN, _BERICHT_GESAMT = 5000, 4000, 1_000_000


def gekuerzt(zeilen: list[str], hoechstens: int) -> list[str]:
    """Höchstens so viele Zeilen, dann „und 12 weitere“."""
    return zeilen if len(zeilen) <= hoechstens else [*zeilen[:hoechstens], f"und {len(zeilen) - hoechstens} weitere"]


def _dq_teilweise(conn) -> list[str]:
    return [_einzeilig(zeile, _BERICHT_ZEICHEN) for zeile in dq_uneinheitlich(conn)]


def _bericht_aus_zeilen(conn, berichte) -> ImportBericht | None:
    """Aus gemerkte_berichte() oder letzter_bericht_zeilen()."""
    if not berichte:
        return None
    ganz = ImportBericht(aktualisiert=0, ohne_startnummer_uebersprungen=[], nicht_gefunden=[], je_start=berichte)
    for _teilnehmer_id, teil in berichte:
        ganz.aktualisiert += bool(teil.get("aktualisiert"))
        ganz.neu_geloescht += bool(teil.get("neu_geloescht"))
        for feld in _MIT_ZEILEN:
            getattr(ganz, feld).extend(teil.get(feld, []))
    platz = _BERICHT_GESAMT
    for feld in _MIT_ZEILEN:  # aus der Datei, also vielleicht von anderswo: wie eine Angabe vom Server
        alle, zeilen = getattr(ganz, feld), []
        for zeile in alle[:_BERICHT_ZEILEN]:
            text = _einzeilig(zeile[:_BERICHT_ZEICHEN], _BERICHT_ZEICHEN)
            if len(zeile) > _BERICHT_ZEICHEN:
                text = text[:_BERICHT_ZEICHEN - 1] + "…"
            if len(text) > platz:
                platz = 0  # auch für die weiteren Abschnitte: Dort steht dann nur noch die Zahl
                break
            platz -= len(text)
            zeilen.append(text)
        if weitere := len(alle) - len(zeilen):
            zeilen.append(f"und {weitere} weitere")
        setattr(ganz, feld, zeilen)
    with suppress(sqlite3.Error):  # nur ein Hinweis; alles andere muss trotzdem zu sehen sein
        ganz.dq_teilweise = _dq_teilweise(conn)  # nicht gemerkt: Es zählt, was jetzt in der Datei steht
    return ganz


def offener_bericht(conn) -> ImportBericht | None:
    """Was ein früheres Holen übernommen hat, ohne dass der Bericht dazu zu sehen war (Programm beendet, Fehler mittendrin)."""
    return _bericht_aus_zeilen(conn, gemerkte_berichte(conn))


def bericht_gesehen(conn, bericht: ImportBericht) -> None:
    """Der Bericht war zu sehen und lässt sich mit letzter_bericht() noch einmal ansehen. Hat er nichts geändert,
    bleibt der letzte, der etwas geändert hat: Offenes nennt jedes weitere Holen wieder, die übernommenen Werte nicht."""
    if not bericht.aktualisiert and any(teil.get("aktualisiert") for _tid, teil in letzter_bericht_zeilen(conn)):
        berichte_vergessen(conn)
        return
    allgemein = {feld: getattr(bericht, feld) for feld in _ALLGEMEIN if getattr(bericht, feld)}
    berichte_vergessen(conn, [*((tid, zeilen) for tid, zeilen in bericht.je_start if tid),
                              (0, {**allgemein, "zeit": [f"{datetime.datetime.now():%d.%m.%Y, %H:%M}"]})])


def letzter_bericht(conn) -> tuple[ImportBericht, str] | None:
    """Der Bericht, der zuletzt zu sehen war, und wann („27.12.2026, 14:20“)."""
    zeilen = letzter_bericht_zeilen(conn)
    bericht = _bericht_aus_zeilen(conn, zeilen)
    return None if bericht is None else (
        bericht, _einzeilig(next((t for tid, teil in zeilen if not tid for t in teil.get("zeit", [])), ""), 20))


def importiere_web_staende(ziel_conn, staende: list[WebStand], bestaetigt=(), abgelehnt=(), merken: bool = False,
                           gezeigt: Holvorschau | None = None, daneben: list[WebStand] = (),
                           neuere: Mapping[str, Collection[str]] | None = None) -> ImportBericht:
    """Kernlogik des Holens, auch aus mehreren Web-Terminen zugleich (dann ist ihre Reihenfolge ohne Bedeutung).
    `bestaetigt` und `abgelehnt`: beantwortete offene_fragen(); hat sich seither etwas geändert, gilt die Antwort nicht.
    Unbeantwortetes wird nicht übernommen und steht im Bericht. `merken`: Der Bericht bleibt in der Datei, bis berichte_vergessen()
    sagt, dass er zu sehen war. `gezeigt`: Täte das Holen inzwischen etwas anderes, schreibt es nichts (DateiGeaendert). `daneben`: weitere
    bekannte Web-Termine, aus denen nichts übernommen wird; steht dort ein anderer Wert als in der Datei, nennt ihn der Bericht. `neuere`: Kennung eines Web-Termins ->
    die später veröffentlichten; was von dort geholt ist, hat den älteren Wert überholt (nicht_in_der_datei)."""
    if gezeigt is not None and not holen_vorschau(ziel_conn, staende).gleich(gezeigt):
        raise DateiGeaendert
    plan = None if gezeigt is None else gezeigt.plan
    zuordner = _Zuordner(ziel_conn, staende)
    starts, ohne = zuordner.starts(bestaetigt)
    bericht = ImportBericht(aktualisiert=0, ohne_startnummer_uebersprungen=[], nicht_gefunden=[])
    schluessel = {_starter_schluessel(t) for t in zuordner.ziel_liste} - {None}
    bericht.passende = sum(_starter_schluessel(t) in schluessel for s in staende for t, _ergebnis in s.paare)
    woanders: dict[int | None, dict[str, list[tuple]]] = {}
    # Auch aus den Ständen, aus denen geholt wird: Steht der Wert der Datei in einem anderen davon, ändert das Holen nichts, und der Bericht
    # sagte sonst nichts dazu.
    geholt: dict[int | None, dict[str, list[tuple]]] = {}
    ueberholt: dict[int | None, dict[str, list[tuple]]] = {}
    for ziele, dort in ((woanders, daneben), (geholt, staende)):
        for s in dort:
            for wohin, teil in zip((ziele, ueberholt), _nach_ueberholt(ziel_conn, s, (neuere or {}).get(s.kennung, ()))):
                for a in teil:
                    wohin.setdefault(a.ziel_id, {}).setdefault(a.gruppe, []).append(a.wert)
    for beitrag, grund, frage in ohne:
        _ohne_gegenstueck(bericht, zuordner, beitrag, grund, frage)
    for ziel, beitraege, arten, berichtigungen in starts:
        berichtigt = [b for b in berichtigungen if b is not None and b.aenderungen]
        bericht.berichtigt += [f"{_anzeige_name(ziel, beitraege, zusatz=False)}: {b.abweichung}" for b in berichtigt]
        bericht.ohne_nummer_zugeordnet += "name" in arten
        # Nur aus Gleichheit der Werte zugeordnet, ohne Ja: Dann steht nicht fest, dass es derselbe Start ist.
        paare = [None if b is not None and not (b.aenderungen or b.bekannt) else (_angaben(x.teilnehmer), _angaben(ziel))
                 for x, b in zip(beitraege, berichtigungen)]
        _start_einarbeiten(bericht, zuordner, ziel, beitraege, paare, set(bestaetigt), set(abgelehnt), merken,
                           None if plan is None or berichtigt else plan.get(ziel["id"], ""), woanders.get(ziel["id"], {}), geholt.get(ziel["id"], {}), ueberholt.get(ziel["id"], {}))
    bericht.fehler.extend(f"{u}" for s in staende for u in s.ungueltig)
    bericht.dq_teilweise = _dq_teilweise(ziel_conn)
    return bericht


def _ohne_gegenstueck(bericht: ImportBericht, zuordner: _Zuordner, beitrag: _Beitrag, grund: str, frage) -> None:
    """Ein Teilnehmer aus dem Web, der keinem der Datei zugeordnet ist, für den Bericht."""
    teilnehmer = beitrag.teilnehmer
    startnummer = teilnehmer.get("startnummer")
    treffer = next((t for t in zuordner.ziel_liste if t.get("startnummer") == startnummer), None) if (
        startnummer is not None) else None
    if startnummer is None:
        bericht.ohne_startnummer_uebersprungen.append(_name(teilnehmer))
    elif treffer is None:
        bericht.nicht_gefunden.append(str(startnummer))
    else:
        dort, hier = _gegenueber(teilnehmer, treffer, _teilnehmer_kurztext)
        bericht.abweichungen.append(f"Nr. {startnummer}: Web {dort} ≠ Termin-Datei {hier}")
    bericht.nachfrage_moeglich += frage is not None
    neu = eingetragene_werte(beitrag.ergebnis) and not zuordner.nichts_neues(beitrag)
    (bericht.nicht_zugeordnet if neu else bericht.nicht_zugeordnet_leer).append(f"{_ohne_teilnehmer_text(beitrag)} – {grund}")


def _start_einarbeiten(bericht: ImportBericht, zuordner: _Zuordner, ziel: dict, beitraege: list[_Beitrag], paare: list,
                       bestaetigt: set, abgelehnt: set, merken: bool, plan: str | None = None,
                       woanders: dict[str, list[tuple]] | None = None, geholt: dict[str, list[tuple]] | None = None,
                       ueberholt: dict[str, list[tuple]] | None = None) -> None:
    """Ein Teilnehmer der Datei: entscheiden, Werte und Basis zusammen speichern, berichten. `plan` (_plan_zum_start): Ergibt sich etwas
    anderes, oder ändert sich der Teilnehmer noch vor dem Schreiben, bleibt er, wie er ist, und steht im Bericht."""
    conn, ziel_id = zuordner.conn, ziel["id"]
    wer = _anzeige_name(ziel, beitraege)
    inzwischen = f"{_name(ziel)}: hat sich währenddessen in deiner Datei geändert, nichts übernommen. Hol die Ergebnisse noch einmal."
    try:
        ziel_ergebnis = zuordner.ziel_ergebnis(ziel_id)
        a = _abgleichen(beitraege, ziel, ziel_ergebnis)
        if plan is not None and _plan_zum_start(ziel, a) != plan:
            bericht.fehler.append(inzwischen)
            return
        fragen = _loeschungen(ziel, wer, a)
        ja = {f.disziplin for f in fragen if f in bestaetigt}
        hier_gilt = {w.gruppe for w in _widersprueche(ziel, wer, a) if w in bestaetigt}
        if ja or hier_gilt:
            a = _abgleichen(beitraege, ziel, ziel_ergebnis, ja, hier_gilt)
        behalten = [f for f in fragen if f.disziplin not in ja]
        # Ein Nein gilt für diesen Stand: Das Programm fragt erst wieder, wenn sich im Web etwas ändert.
        nein = {f"punkte:{f.disziplin}" for f in behalten if f in abgelehnt}
        offen = a.offen - nein
        vermerk = {g: a.hier[g] for g, e in a.entscheidungen.items() if e.art == "behalten" or g in nein}
        basis: dict[str, dict[int, Basiszeile]] = {}
        for b, paar in zip(beitraege, paare):
            if b.nummer is not None:
                gesehen = {g: w for g, w in werte_je_gruppe(b.ergebnis).items() if g not in offen}
                von_hier = {g: (gesehen[g], a.hier[g]) for g, e in a.entscheidungen.items()
                            if e.uebernehmen and gesehen.get(g) == e.wert != a.hier[g] and (b.zeile is None or b.zeile.werte.get(g) != e.wert)}
                neu = basis_vorgerueckt(b.zeile, ziel_id, gesehen, paar, vermerk, von_hier)
                if neu != b.zeile:
                    basis.setdefault(b.stand.kennung, {})[b.nummer] = neu
    except ValueError:  # ungültige Netzdaten ändern nichts
        bericht.fehler.append(_name(ziel))
        return
    try:
        if a.aenderungen or basis:
            schreibsperre(conn)  # Verglichen und geschrieben wird derselbe Stand, auch wenn ein zweites Programmfenster offen ist
            if (get_teilnehmer(conn, ziel_id), zuordner.ziel_ergebnis(ziel_id)) != (ziel, ziel_ergebnis):
                conn.rollback()
                bericht.fehler.append(inzwischen)
                return
        for aenderung in a.aenderungen:
            aenderung.schreiben(conn, ziel_id)
        for kennung, zeilen in basis.items():
            basis_schreiben(conn, kennung, zeilen)
        teil = _bericht_zum_start(ziel, wer, beitraege, a, behalten, woanders or {}, geholt or {}, ueberholt or {})
        texte = {feld: zeilen for feld in _JE_START if (zeilen := getattr(teil, feld))}
        teile = {**texte, "aktualisiert": ["ja"] * teil.aktualisiert, "neu_geloescht": ["ja"] * teil.neu_geloescht}
        if merken and texte and (a.aenderungen or basis):  # sonst nennt es das nächste Holen noch einmal
            bericht_merken(conn, ziel_id, teile)
        if a.aenderungen or basis:
            conn.commit()
    except Exception:
        with suppress(Exception):
            conn.rollback()
        bericht.fehler.append(_name(ziel))
        return
    if texte or teil.aktualisiert:
        bericht.je_start.append((ziel_id, teile))
    for feld in (*_JE_START, "status_geaendert", *_ZAEHLER):
        setattr(bericht, feld, getattr(bericht, feld) + getattr(teil, feld))


#: Felder des ImportBerichts, die _bericht_zum_start füllt und die zu sehen sind (ImportBericht.abschnitte).
_JE_START = ("beide_geaendert", "widersprueche", "keine_teilnahme", "skizzen_verworfen", "nur_hier", "ersetzt", "neu_eingetragen",
             "im_web_geloescht", "bleibt", "im_web_leer")
#: Was zu keinem Teilnehmer der Datei gehört oder nicht zu ihm kam, und beides zusammen, das Wichtigste zuerst
_ALLGEMEIN = ("nicht_zugeordnet", "fehler", "berichtigt", "nicht_zugeordnet_leer")
_MIT_ZEILEN = ("nicht_zugeordnet", "fehler", *_JE_START, "berichtigt", "nicht_zugeordnet_leer")
_ZAEHLER = ("aktualisiert", "unveraendert", "notizen_uebernommen", "notizen_geloescht", "skizzen_uebernommen", "neu_geloescht")


def _bericht_zum_start(ziel: dict, wer: str, beitraege: list[_Beitrag], a: _Abgleich, behalten: list[Loeschung],
                       woanders: dict[str, list[tuple]], geholt: dict[str, list[tuple]],
                       ueberholt: dict[str, list[tuple]]) -> ImportBericht:
    """Was über einen Teilnehmer zu sagen ist. `behalten`: im Web gelöschte Punkte, die hier stehen bleiben. `woanders`: Gruppe -> andere
    Werte als in der Datei, die in Web-Terminen stehen, aus denen gerade nicht geholt wird. `geholt`: ebenso aus denen, aus denen geholt wird.
    `ueberholt`: Werte, die ein Richter in einem neueren Web-Termin berichtigt hat; über sie ist nichts zu sagen."""
    bericht = ImportBericht(aktualisiert=0, ohne_startnummer_uebersprungen=[], nicht_gefunden=[])
    # „Im Web nichts“ stimmt dann nicht: Diese Werte stehen mit beiden Seiten unter `bleibt`.
    schon = {g for x in a.aenderungen for g in _gruppen(x)} | {g for g, e in a.entscheidungen.items() if e.art == "widerspruch"}
    gleich = {g for g, e in a.entscheidungen.items() if e.art == "gleich"}
    woanders = {g: [*woanders.get(g, ()), *(geholt.get(g, ()) if g in gleich else ())] for g in (*woanders, *(g for g in geholt if g in gleich))
                if g not in schon}
    ohne = tuple(f"{_gruppe_text(g)}:" for g in woanders)
    if a.aenderungen:
        bericht.aktualisiert += 1
        # Was auf beiden Seiten geändert war, steht schon mit beiden Werten unter `beide_geaendert`.
        sonst = [x for x in a.aenderungen if not _nur_beide(x, a.entscheidungen)]
        ersetzt = any(x.ersetzt for x in sonst)
        if sonst and (ersetzt or not ziel.get("keine_teilnahme")):  # neu bei „keine Teilnahme“: steht unten unter `keine_teilnahme`
            (bericht.ersetzt if ersetzt else bericht.neu_eingetragen).append(
                f"{wer} – {'; '.join(map(str, sonst))}")
    else:
        bericht.unveraendert += 1
    for x in a.aenderungen:
        if x.art == "status":
            bericht.status_geaendert.append(f"{wer}: {x}")
        elif x.art == "notiz":  # im Web gelöschte zählen getrennt (QS U13)
            bericht.notizen_uebernommen += bool(x.argumente[1])
            bericht.notizen_geloescht += not x.argumente[1]
        elif x.art == "skizze":
            bericht.skizzen_uebernommen += 1
    bericht.im_web_leer += [f"{wer} – {text}" for text in a.leer if not text.startswith(ohne)]
    bericht.nur_hier += [f"{wer} – {text}" for text in a.nur_hier if not text.startswith(ohne)]
    bericht.skizzen_verworfen += [f"{wer} – {d}" for d in a.verworfen]
    bericht.im_web_geloescht += [f.text for f in behalten]
    bericht.neu_geloescht = int(bool(behalten) or any(e.art == "behalten" and e.neu for e in a.entscheidungen.values()))
    if ziel.get("keine_teilnahme") and (werte := [w for b in beitraege for w in eingetragene_werte(b.ergebnis)]):
        bericht.keine_teilnahme.append(f"{wer}: {', '.join(dict.fromkeys(werte))}")
    for gruppe, e in a.entscheidungen.items():
        if e.art == "bleibt" and gruppe in ueberholt:
            e = replace(e, im_web=tuple(w for w in e.im_web if w.web not in ueberholt[gruppe]))
            if not e.im_web:
                continue
        was, hier = f"{wer} – {_gruppe_text(gruppe)}", _hier_text(gruppe, a.hier[gruppe], [w.web for w in e.im_web])
        dort = " und ".join(sorted({_wert_text(gruppe, w.web) for w in e.im_web}))
        if e.art == "widerspruch":
            bericht.widersprueche.append(f"{was}: {_widerspruch_text(gruppe, ((w.termin, w.web) for w in e.im_web))}, hier {hier}"
                                         + (f". {SKIZZE_NUR_IM_WEB}" if gruppe.startswith("skizze:") else ""))
        elif e.art == "behalten":
            bericht.im_web_geloescht.append(f"{was}: im Web gelöscht, hier " + (f"steht inzwischen {hier}, bleibt" if e.neu else hier))
        elif e.art in ("beide", "bleibt") and gruppe not in woanders:
            beide = e.art == "beide"
            stellen = {_stelle_text(gruppe, a.hier[gruppe], w.web, beide) for w in e.im_web}
            (bericht.beide_geaendert if beide else bericht.bleibt).append(
                f"{was}: {'vorher ' if beide else ''}hier {hier}, im Web {dort}{stellen.pop() if len(stellen) == 1 else ''}")
    for gruppe, werte in woanders.items():
        hier, e = a.hier[gruppe], a.entscheidungen.get(gruppe)
        werte = [w for w in dict.fromkeys([*werte, *(w.web for w in (e.im_web if e else ()))]) if not ist_leer(w)]
        stelle = _stelle_text(gruppe, hier, werte[0]) if len(werte) == 1 else ""
        bericht.bleibt.append(f"{wer} – {_gruppe_text(gruppe)}: hier {_hier_text(gruppe, hier, werte)}, im Web "
                              + " und ".join(sorted({_wert_text(gruppe, w) for w in werte})) + stelle)
    return bericht


def _gruppen(aenderung: _Aenderung) -> tuple[str, ...]:
    return ("dq", "abbruch") if aenderung.art == "status" else (f"{aenderung.art}:{aenderung.argumente[0]}",)


def _nur_beide(aenderung: _Aenderung, entscheidungen: dict[str, Entscheidung]) -> bool:
    """Geht die Änderung ganz auf Werte zurück, die im Web und hier geändert waren?"""
    arten = {entscheidungen[g].art for g in _gruppen(aenderung) if g in entscheidungen and entscheidungen[g].uebernehmen}
    return arten == {"beide"}


_TEILNEHMER_PFLICHTFELDER = ("nachname", "vorname", "art", "stufe", "disziplin")


def _passt_in_die_datei(wert) -> bool:
    """Eine einzelne Angabe, die SQLite speichern kann: keine Liste, keine Zahl über 64 Bit."""
    return isinstance(wert, (str, float, bool, type(None))) or (isinstance(wert, int) and -2 ** 63 <= wert < 2 ** 63)


def _eintrag_brauchbar(eintrag) -> bool:
    """Hat ein Eintrag der Web-Liste die Form, mit der alles Weitere rechnet? Ob die Werte zulässig sind, prüft das Einarbeiten."""
    if not isinstance(eintrag, dict) or any(f not in eintrag for f in _TEILNEHMER_PFLICHTFELDER):
        return False
    ergebnis, startnummer, stufe = eintrag.get("ergebnis"), eintrag.get("startnummer"), eintrag["stufe"]
    return (isinstance(ergebnis, (dict, type(None)))
            and all(isinstance(eintrag.get(f), (str, type(None))) for f in ("nachname", "vorname", "rufname_hund", "art", "disziplin"))
            and all(type(zahl) in (int, type(None)) and _passt_in_die_datei(zahl)
                    for zahl in (startnummer, stufe, (ergebnis or {}).get("teilnehmer_id")))
            and all(_passt_in_die_datei((ergebnis or {}).get(s)) for spalten in WERT_GRUPPEN.values() for s in spalten))


def _paare_aus_liste(teilnehmer_liste) -> tuple[list[tuple[dict, dict]], list[str]]:
    """(Teilnehmer, Ergebnis) aus der Liste des Web-Servers und die ungültigen Einträge."""
    if not isinstance(teilnehmer_liste, (list, tuple)):
        raise ValueError("Die Ergebnisliste hat ein unerwartetes Format.")
    ungueltig: list[str] = []
    paare = []
    for nummer, eintrag in enumerate(teilnehmer_liste, start=1):
        if not _eintrag_brauchbar(eintrag):
            mit_namen = isinstance(eintrag, dict) and all(isinstance(eintrag.get(f), str)
                                                          for f in ("nachname", "vorname", "rufname_hund"))
            ungueltig.append(_name(eintrag) if mit_namen else f"Eintrag {nummer} der Web-Liste")
            continue
        paare.append((eintrag, eintrag.get("ergebnis") or {}))
    return paare, ungueltig

def importiere_ergebnisse_aus_liste(ziel_conn, teilnehmer_liste, bestaetigt=(), kennung: str | None = None) -> ImportBericht:
    """Arbeitet eine vom Web-Server gelieferte Teilnehmerliste (je Eintrag die Teilnehmerfelder wie
    list_teilnehmer plus „ergebnis“ wie get_ergebnis, oder None) in ziel_conn ein - dieselbe Logik und dieselben
    Schutzprüfungen wie importiere_ergebnisse_nach_startnummer.

    Die Liste kommt aus dem Netz und wird deshalb geprüft: ein Eintrag, der kein dict ist oder dem
    Pflichtfelder fehlen, wird als Fehler gemeldet, statt den Import abzubrechen."""
    return importiere_web_staende(ziel_conn, [web_stand(teilnehmer_liste, kennung)], bestaetigt)

def importiere_ergebnisse_aus_postgres(postgres_conn, schema_name: str, sqlite_conn: sqlite3.Connection) -> ImportBericht:
    """Holt nach der Prüfung die über die Web-Oberfläche eingetragenen Ergebnisse aus dem
    angegebenen PostgreSQL-Termin-Schema zurück in die lokale SQLite-Termin-Datei (siehe
    sync_termin.py) - Gegenstück zu exportiere_termin_nach_postgres(). Nachfragen kann dieser Weg nicht: Was das Programm
    fragen würde, bleibt hier unverändert und steht im Bericht."""
    kennung = _kennung_im_web(postgres_conn, schema_name)
    oeffne_termin_postgres(postgres_conn, schema_name)
    return importiere_ergebnisse_nach_startnummer(postgres_conn, sqlite_conn, kennung)


def _kennung_im_web(postgres_conn, schema_name: str) -> str | None:
    return next((termin_kennung(t) for t in liste_termine_postgres(postgres_conn) if t.schema_name == schema_name), None)


def hochgeladener_stand(conn) -> list[tuple[int, tuple, dict[str, tuple]]]:
    """(Teilnehmer-ID, Angaben, Werte je Gruppe), genau wie sie beim Veröffentlichen dieser Datei im Web ankommen."""
    return kopie_zum_hochladen(conn, ":memory:")


def kopie_zum_hochladen(conn, pfad: str) -> list[tuple[int, tuple, dict[str, tuple]]]:
    """Legt unter `pfad` eine neue Termin-Datei nur mit dem an, was der Server übernimmt (kopiere_termin_daten), und liefert
    ihren hochgeladener_stand. Alles andere bleibt auf diesem Rechner."""
    with closing(init_db(pfad)) as web:
        ids = {neu: alt for alt, neu in kopiere_termin_daten(conn, web).items()}
        ergebnisse = ergebnisse_je_teilnehmer(web)
        return [(ids[t["id"]], _angaben(t), werte_je_gruppe(ergebnisse.get(t["id"]))) for t in list_teilnehmer(web)]


def basis_nach_upload(conn, upload: Vormerkung, stand: WebStand, upload_kennung: str | None) -> bool:
    """Der hochgeladene Termin steht im Web: Sein hochgeladener Stand wird zur Basis, die Vormerkung ist erledigt.
    `upload_kennung` steht laut Server an dem Termin. Ist es nicht die der Vormerkung oder fehlt sie (älterer Server), ist nicht
    belegt, dass dieses Hochladen ihn angelegt hat: dann False, und nichts wird geändert."""
    if not upload_kennung or upload_kennung != upload.kennung or not stand.kennung or stand.ungueltig:
        return False
    _hochgeladenes_merken(conn, upload.stand, stand)
    upload_vergessen(conn, upload.id)
    return True


def _hochgeladenes_merken(conn, hochgeladen, stand: WebStand) -> None:
    zeilen = basis_aus_stand(hochgeladen, ((_angaben(t), ergebnis) for t, ergebnis in stand.paare))
    try:
        basis_schreiben(conn, stand.kennung, zeilen)
        eigen_merken(conn, stand.kennung)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def basis_nach_export(sqlite_conn: sqlite3.Connection, postgres_conn, termin: TerminInfoPostgres) -> None:
    """Wie basis_nach_upload für das Veröffentlichen ohne Desktop (sync_termin.py), das den neuen Termin selbst angelegt hat."""
    stand = hochgeladener_stand(sqlite_conn)
    kennung = _kennung_im_web(postgres_conn, termin.schema_name)
    oeffne_termin_postgres(postgres_conn, termin.schema_name)
    paare = tuple((t, get_ergebnis(postgres_conn, t["id"]) or {}) for t in list_teilnehmer(postgres_conn))
    if kennung:
        _hochgeladenes_merken(sqlite_conn, stand, WebStand(paare, kennung))
