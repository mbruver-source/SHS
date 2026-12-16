"""
Austausch zwischen einer SQLite-Termin-Datei (Desktop) und PostgreSQL (Web).

Aus db.py ausgelagert (11.11.2026, Schichtenaufteilung); db.py bleibt als Fassade und reicht alle
Namen weiter. Code unverändert. Siehe Architektur.md.
"""

from __future__ import annotations
import sqlite3
from contextlib import suppress
from dataclasses import dataclass, field

from db_ergebnisse import (
    eintragen_ergebnis,
    get_ergebnis,
    leistungsklasse_label,
    pruefe_notiz,
    pruefe_skizze,
    setze_ergebnis_status,
    setze_notiz,
    setze_skizze,
    skizzen_spalten,
)
from shs_core import ABBRUCH_GRUENDE_NUR_NEU, ALLE_ABBRUCH_CODES, DQ_GRUENDE, abbruch_code, abbruch_statustext, dq_code
from db_stamm import (
    add_teilnehmer,
    get_veranstaltung,
    list_teilnehmer,
    NeuerTeilnehmer,
    set_veranstaltung,
)
from db_verbindung import (
    DISZIPLIN_SPALTEN,
    NOTIZ_SPALTEN,
    BEHAELTNIS_POSITIONEN,
    POSITION_SPALTEN,
)
from db_web import (
    erstelle_termin_postgres,
    liste_termine_postgres,
    loesche_termin_postgres,
    oeffne_termin_postgres,
    TerminInfoPostgres,
    _setze_termin_suchpfad,
)


# --- Austausch zwischen einer SQLite-Termin-Datei (Desktop) und einem PostgreSQL-
# Termin-Schema (Web) ---------------------------------------------------------
#
# Für die geplante V1 der Web-Version ("nur Ergebniseingabe", siehe Chatverlauf) wird ein
# Termin weiterhin ganz normal in der Desktop-Version angelegt/geplant (Teilnehmer,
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


def _kopiere_termin_daten_ohne_commit(quelle_conn, ziel_conn) -> dict[int, int]:
    """Der eigentliche Kopiervorgang von kopiere_termin_daten(), ohne Commit (jeder Schreibaufruf mit
    commit=False)."""
    veranstaltung = get_veranstaltung(quelle_conn)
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

    id_zuordnung: dict[int, int] = {}
    for alt in list_teilnehmer(quelle_conn, nur_teilnehmende=True):
        neu = NeuerTeilnehmer(
            nachname=alt["nachname"], vorname=alt["vorname"], rufname_hund=alt["rufname_hund"],
            art=alt["art"], stufe=alt["stufe"], disziplin=alt["disziplin"],
            verein=alt.get("verein"), zwingername=alt.get("zwingername"), geschlecht=alt.get("geschlecht"),
            schulterhoehe_cm=alt.get("schulterhoehe_cm"), chip_nr=alt.get("chip_nr"),
            startnummer=alt.get("startnummer"),
            gegenstand_1=alt.get("gegenstand_1"), gegenstand_2=alt.get("gegenstand_2"),
            gegenstand_3=alt.get("gegenstand_3"),
            gegenstand_1_disziplin=alt.get("gegenstand_1_disziplin"),
            gegenstand_2_disziplin=alt.get("gegenstand_2_disziplin"),
            gegenstand_3_disziplin=alt.get("gegenstand_3_disziplin"),
            bezahlt=bool(alt.get("bezahlt")),
            verband=alt.get("verband"), mitgliedsnummer=alt.get("mitgliedsnummer"), wurftag=alt.get("wurftag"),
            strasse=alt.get("strasse"), hausnummer=alt.get("hausnummer"), plz=alt.get("plz"), ort=alt.get("ort"),
            email=alt.get("email"), telefon=alt.get("telefon"),
            rasse=alt.get("rasse"), tollwutimpfung_bis=alt.get("tollwutimpfung_bis"),
            geburtsdatum=alt.get("geburtsdatum"),
            halter_vorname=alt.get("halter_vorname"), halter_nachname=alt.get("halter_nachname"),
            halter_strasse=alt.get("halter_strasse"), halter_hausnummer=alt.get("halter_hausnummer"),
            halter_plz=alt.get("halter_plz"), halter_ort=alt.get("halter_ort"),
            halter_mitgliedsverein=alt.get("halter_mitgliedsverein"),
            halter_mitgliedsnummer=alt.get("halter_mitgliedsnummer"), halter_lu_nr=alt.get("halter_lu_nr"),
        )
        neue_id = add_teilnehmer(ziel_conn, neu, commit=False)
        id_zuordnung[alt["id"]] = neue_id

        alte_ergebnisse = get_ergebnis(quelle_conn, alt["id"])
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

def exportiere_termin_nach_postgres(sqlite_conn: sqlite3.Connection, postgres_conn) -> TerminInfoPostgres:
    """Veröffentlicht einen bestehenden SQLite-Termin (Desktop) als neuen, eigenständigen
    PostgreSQL-Termin (eigenes Schema, siehe erstelle_termin_postgres) für die
    Mehrbenutzer-Ergebniserfassung am Prüfungstag - Veranstaltungsdaten und alle
    Teilnehmer (inkl. bereits vorhandener Ergebnisse) werden dabei übernommen. Der
    veröffentlichte Termin taucht danach in der Termin-Auswahl der Web-Oberfläche auf
    ('/termin-waehlen' in app_web.py, nach dem Login mit einem Benutzerkonto - siehe
    sync_termin.py).

    Der SQLite-Termin bleibt dabei unverändert (reiner Export, keine Rückwirkung) - erst
    nach der Prüfung holt importiere_ergebnisse_aus_postgres() die dort eingetragenen
    Ergebnisse zurück."""
    neuer_termin = erstelle_termin_postgres(postgres_conn)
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
    # "Nachname, Vorname" von Teilnehmern in der Quelle ohne Startnummer - können nicht
    # zugeordnet werden (Zuordnung erfolgt ausschließlich über die Startnummer, siehe
    # importiere_ergebnisse_nach_startnummer).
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

def _status_text(disqualifiziert: bool, abbruch: bool, grund, dq_grund=None) -> str:
    teile = []
    if disqualifiziert:
        teile.append("disqualifiziert" + (f" ({DQ_GRUENDE[dq_grund][0]})" if dq_grund in DQ_GRUENDE else ""))
    if abbruch:
        # ohne „(Teilbewertung)“, sonst doppelte Klammern (A6, Marco 16.12.2026)
        text = abbruch_statustext(grund) if grund in ALLE_ABBRUCH_CODES else None
        teile.append("Abbruch" + (f" ({text})" if text else ""))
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

def _teilnehmer_merkmale(t: dict) -> tuple:
    """Vergleichsschlüssel für importiere_ergebnisse_nach_startnummer(): Nachname, Rufname
    des Hundes, Art, Leistungsklasse und (nur ED) Disziplin - Groß-/Kleinschreibung und
    Leerzeichen am Rand werden ignoriert."""
    def norm(wert) -> str:
        return (wert or "").strip().casefold()

    return (
        norm(t.get("nachname")),
        norm(t.get("rufname_hund")),
        t.get("art"),
        t.get("stufe"),
        t.get("disziplin") if t.get("art") == "ED" else None,
    )

def _teilnehmer_kurztext(t: dict) -> str:
    return f"{t['nachname']}, {t['vorname']} ({t.get('rufname_hund') or '-'}, {leistungsklasse_label(t)})"

def importiere_ergebnisse_nach_startnummer(quelle_conn, ziel_conn) -> ImportBericht:
    """Kernlogik: überträgt für jeden Teilnehmer in quelle_conn mit gesetzter Startnummer
    die dort eingetragenen Ergebnisse auf den Teilnehmer mit DERSELBEN Startnummer in
    ziel_conn. Zuordnung über die Startnummer statt über die interne ID, da beide
    Datenbanken beim Export unabhängig voneinander vergebene IDs bekommen haben (siehe
    kopiere_termin_daten oben) - die Startnummer ist das einzige beiden Seiten gemeinsame,
    eindeutige Merkmal. Überschreibt dabei die Ergebnisse im Ziel vollständig mit dem
    Stand der Quelle (nach der Prüfung gilt die Web-Erfassung als maßgeblich).

    eintragen_ergebnis() committet pro Teilnehmer einzeln (siehe dortiger Kommentar) - ein
    Fehler bei einem einzelnen Teilnehmer (z. B. ein zwischenzeitlicher DB-Fehler) bricht
    den Import für die übrigen Teilnehmer deshalb NICHT ab, analog zum bereits etablierten
    Muster in importiere_teilnehmer_aus_csv(): der Name landet stattdessen im `fehler`-Feld
    des zurückgegebenen ImportBericht, der Import macht mit dem nächsten Teilnehmer weiter.

    Plausibilitätsprüfung (Codeprüfung 22.09., M2): passt der Teilnehmer mit derselben
    Startnummer im Ziel nicht zur Quelle (siehe _teilnehmer_merkmale), wird NICHTS
    übertragen - sonst landeten Ergebnisse nach einem Startnummerntausch oder bei einer
    falschen Datei still beim falschen Teilnehmer. Meldung im `abweichungen`-Feld.

    Ausnahme vom vollständigen Überschreiben: eine in der Quelle komplett leere Disziplin
    (Suche UND Anzeige None) wird nicht übertragen, ein Wert im Ziel bleibt also erhalten -
    solche Fälle landen seit Codeprüfung 22.09., G2 im `im_web_leer`-Feld.

    Disqualifikation und Abbruch (mit Grund) werden ebenfalls übernommen und ersetzen den Stand der
    Termin-Datei (setzen und zurücknehmen); Änderungen stehen im `status_geaendert`-Feld."""
    return _ergebnisse_einarbeiten(
        ((t, None) for t in list_teilnehmer(quelle_conn)), ziel_conn, quelle_conn=quelle_conn,
    )

def _ergebnisse_einarbeiten(quelle_paare, ziel_conn, quelle_conn=None) -> ImportBericht:
    """Gemeinsame Kernlogik von importiere_ergebnisse_nach_startnummer (Quelle = Datenbank) und
    importiere_ergebnisse_aus_liste (Quelle = vom Web-Server gelieferte Liste, Marco 18.11.2026).
    `quelle_paare` liefert (Teilnehmer-dict, Ergebnis-dict oder None); ist das Ergebnis None und
    `quelle_conn` gesetzt, wird es erst hier (je Teilnehmer, wie bisher) aus der Quelle gelesen."""
    ziel_nach_startnummer = {
        t["startnummer"]: t for t in list_teilnehmer(ziel_conn) if t.get("startnummer") is not None
    }
    aktualisiert = 0
    ohne_startnummer: list[str] = []
    nicht_gefunden: list[str] = []
    fehler: list[str] = []
    abweichungen: list[str] = []
    im_web_leer: list[str] = []
    status_geaendert: list[str] = []
    skizzen_verworfen: list[str] = []
    unveraendert = 0
    notizen_uebernommen = 0
    notizen_geloescht = 0
    skizzen_uebernommen = 0
    for quelle_teilnehmer, quelle_ergebnis in quelle_paare:
        startnummer = quelle_teilnehmer.get("startnummer")
        name = f"{quelle_teilnehmer['nachname']}, {quelle_teilnehmer['vorname']}"
        if startnummer is None:
            ohne_startnummer.append(name)
            continue
        ziel_teilnehmer = ziel_nach_startnummer.get(startnummer)
        if ziel_teilnehmer is None:
            nicht_gefunden.append(str(startnummer))
            continue
        if _teilnehmer_merkmale(quelle_teilnehmer) != _teilnehmer_merkmale(ziel_teilnehmer):
            abweichungen.append(
                f"Nr. {startnummer}: Web {_teilnehmer_kurztext(quelle_teilnehmer)} ≠ "
                f"Termin-Datei {_teilnehmer_kurztext(ziel_teilnehmer)}"
            )
            continue
        ziel_id = ziel_teilnehmer["id"]
        if quelle_ergebnis is None and quelle_conn is not None:
            quelle_ergebnis = get_ergebnis(quelle_conn, quelle_teilnehmer["id"])
        ergebnis = quelle_ergebnis or {}
        # Codeprüfung 22.09., G2: Stand der Termin-Datei VOR dem Übertragen, um Disziplinen
        # zu melden, die im Web leer sind, im Ziel aber einen (beibehaltenen) Wert haben.
        ziel_ergebnis = get_ergebnis(ziel_conn, ziel_id) or {}
        hat_wert = False
        try:
            status = _status_aus_ergebnis(ergebnis)  # vor dem Schreiben: ungültige Netzdaten ändern nichts
            notizen = _notizen_aus_ergebnis(ergebnis)
            skizzen, verworfen = _skizzen_aus_ergebnis(ergebnis, ziel_teilnehmer.get("stufe"), ziel_ergebnis)
        except ValueError:
            fehler.append(name)
            continue
        try:
            for disziplin, (spalte_suche, spalte_anzeige) in DISZIPLIN_SPALTEN.items():
                suche, anzeige = ergebnis.get(spalte_suche), ergebnis.get(spalte_anzeige)
                ziel_suche = ziel_ergebnis.get(spalte_suche)
                ziel_anzeige = ziel_ergebnis.get(spalte_anzeige)
                if suche is not None or anzeige is not None:
                    # Nur bei einer Änderung schreiben und zählen („aktualisiert“ = wirklich geändert).
                    if (suche, anzeige) != (ziel_suche, ziel_anzeige):
                        eintragen_ergebnis(ziel_conn, ziel_id, disziplin, suche, anzeige)
                        hat_wert = True
                else:
                    if ziel_suche is not None or ziel_anzeige is not None:
                        im_web_leer.append(
                            f"Nr. {startnummer} {name} – {disziplin}: in der Web-Erfassung "
                            f"leer, in der Termin-Datei "
                            f"{'-' if ziel_suche is None else ziel_suche}/"
                            f"{'-' if ziel_anzeige is None else ziel_anzeige} (beibehalten)"
                        )
            # Disqualifikation/Abbruch: der Web-Stand ersetzt den der Datei (setzen UND zurücknehmen),
            # nur bei einer Änderung wird geschrieben und gemeldet (Marco 18.11.2026).
            if status is not None:
                neu_dq, neu_abbruch, neu_grund, neu_dq_grund = status
                neu_grund = neu_grund if neu_abbruch else None
                alt_dq, alt_abbruch = bool(ziel_ergebnis.get("disqualifiziert")), bool(ziel_ergebnis.get("abbruch"))
                alt_grund = abbruch_code(ziel_ergebnis)
                alt_dq_grund = dq_code(ziel_ergebnis)
                if neu_grund is ABBRUCH_GRUND_UNBEKANNT:
                    neu_grund = alt_grund if alt_abbruch and alt_grund in ABBRUCH_GRUENDE_NUR_NEU else None
                if neu_dq_grund is DQ_GRUND_UNBEKANNT:
                    neu_dq_grund = alt_dq_grund
                neu_dq_grund = neu_dq_grund if neu_dq else None
                if (alt_dq, alt_abbruch, alt_grund, alt_dq_grund) != (neu_dq, neu_abbruch, neu_grund, neu_dq_grund):
                    # weitergeben=False: der Web-Stand gilt 1:1, auch eine dort je Start
                    # zurückgenommene PO3-DQ (Verifikation 15.12.2026, A1).
                    setze_ergebnis_status(ziel_conn, ziel_id, neu_dq, neu_abbruch, abbruch_grund=neu_grund,
                                          dq_grund=neu_dq_grund, weitergeben=False)
                    status_geaendert.append(
                        f"Nr. {startnummer} {name}: {_status_text(alt_dq, alt_abbruch, alt_grund, alt_dq_grund)} → "
                        f"{_status_text(neu_dq, neu_abbruch, neu_grund, neu_dq_grund)}")
                    hat_wert = True
            # Notizen zum Bewertungsbogen: der Web-Stand führt (auch leer = gelöscht); nur Änderungen
            # werden geschrieben, zählen in `aktualisiert` mit und (UX-Test Web 19.11.2026, E1) in
            # `notizen_uebernommen` bzw. (im Web gelöscht, QS U13) `notizen_geloescht`, damit der Bericht sie nennt.
            notizen_hier = geloescht_hier = 0
            for disziplin, neu_notiz in notizen.items():
                if neu_notiz != (ziel_ergebnis.get(NOTIZ_SPALTEN[disziplin]) or None):
                    setze_notiz(ziel_conn, ziel_id, disziplin, neu_notiz)
                    hat_wert = True
                    if neu_notiz:
                        notizen_hier += 1
                    else:
                        geloescht_hier += 1
            # Skizze (B21): der Web-Stand führt wie bei den Notizen; nur Änderungen werden geschrieben.
            skizzen_hier = 0
            for disziplin, neu_werte in skizzen.items():
                alt_werte = tuple(ziel_ergebnis.get(s) for s in skizzen_spalten(disziplin))
                if neu_werte != alt_werte:
                    setze_skizze(ziel_conn, ziel_id, disziplin, *neu_werte)
                    hat_wert = True
                    skizzen_hier += 1
        except Exception:
            fehler.append(name)
            continue
        notizen_uebernommen += notizen_hier
        notizen_geloescht += geloescht_hier
        skizzen_uebernommen += skizzen_hier
        skizzen_verworfen.extend(f"Nr. {startnummer} {name} – {d}" for d in verworfen)
        if hat_wert:
            aktualisiert += 1
        else:
            unveraendert += 1
    return ImportBericht(
        aktualisiert=aktualisiert,
        ohne_startnummer_uebersprungen=ohne_startnummer,
        nicht_gefunden=nicht_gefunden,
        fehler=fehler,
        abweichungen=abweichungen,
        im_web_leer=im_web_leer,
        status_geaendert=status_geaendert,
        unveraendert=unveraendert,
        notizen_uebernommen=notizen_uebernommen,
        notizen_geloescht=notizen_geloescht,
        skizzen_uebernommen=skizzen_uebernommen,
        skizzen_verworfen=skizzen_verworfen,
    )

_TEILNEHMER_PFLICHTFELDER = ("nachname", "vorname", "art", "stufe", "disziplin")


def importiere_ergebnisse_aus_liste(ziel_conn, teilnehmer_liste) -> ImportBericht:
    """Arbeitet eine vom Web-Server gelieferte Teilnehmerliste (je Eintrag die Teilnehmerfelder wie
    list_teilnehmer plus „ergebnis“ wie get_ergebnis, oder None) per Startnummer in ziel_conn ein -
    dieselbe Logik und dieselben Schutzprüfungen wie importiere_ergebnisse_nach_startnummer
    (Startnummer-Zuordnung, Plausibilität, leere Web-Disziplinen bleiben unverändert).

    Die Liste kommt aus dem Netz und wird deshalb geprüft: ein Eintrag, der kein dict ist oder dem
    Pflichtfelder fehlen, wird als Fehler gemeldet, statt den Import abzubrechen."""
    if not isinstance(teilnehmer_liste, (list, tuple)):
        raise ValueError("Die Ergebnisliste hat ein unerwartetes Format.")
    ungueltig: list[str] = []
    paare = []
    for nummer, eintrag in enumerate(teilnehmer_liste, start=1):
        if (not isinstance(eintrag, dict) or any(f not in eintrag for f in _TEILNEHMER_PFLICHTFELDER)
                or not isinstance(eintrag.get("ergebnis"), (dict, type(None)))
                or any(not isinstance(eintrag.get(f), (str, type(None)))
                       for f in ("nachname", "vorname", "rufname_hund"))
                or isinstance(eintrag.get("startnummer"), bool)
                or not isinstance(eintrag.get("startnummer"), (int, type(None)))):
            ungueltig.append(f"Eintrag {nummer} der Web-Liste")
            continue
        paare.append((eintrag, eintrag.get("ergebnis") or {}))
    bericht = _ergebnisse_einarbeiten(paare, ziel_conn)
    bericht.fehler.extend(ungueltig)
    return bericht

def importiere_ergebnisse_aus_postgres(postgres_conn, schema_name: str, sqlite_conn: sqlite3.Connection) -> ImportBericht:
    """Holt nach der Prüfung die über die Web-Oberfläche eingetragenen Ergebnisse aus dem
    angegebenen PostgreSQL-Termin-Schema zurück in die lokale SQLite-Termin-Datei (siehe
    sync_termin.py) - Gegenstück zu exportiere_termin_nach_postgres()."""
    oeffne_termin_postgres(postgres_conn, schema_name)
    return importiere_ergebnisse_nach_startnummer(postgres_conn, sqlite_conn)
