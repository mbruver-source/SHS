"""Vorher/Nachher-Vergleich zum Umbau der Oberfläche (Einbauplan, Teil 3, Dezember 2026).

Grundlage ist die Liste aller Funktionen des Programms vor dem Umbau
(testdaten/funktionsliste.md, F001 bis F521). Jede Nummer steht hier in genau einer
Gruppe, sonst schlägt test_jede_funktion_ist_zugeordnet fehl:

- IN_ANSICHT: Bedienelement in einer Ansicht. Der Test klickt die Ansicht in der Seitenleiste an und prüft,
  dass das Element dort sichtbar ist und Knöpfe mit etwas verbunden sind.
- IM_FENSTER: Feld oder Knopf eines Fensters. Der Test baut das Fenster und prüft das Element darin.
- ANDERER_TEST: Verhalten (Kürzel, Rechtsklick, Rückfrage …), das ein benannter Test prüft.
- NICHT_AUTOMATISCH: ohne Test, mit Begründung.
- ENTFALLEN: mit Absicht weggefallen, mit Begründung.
- F361 bis F521 (Meldungen und Rückfragen): Methode und Titel müssen im Programm noch vorkommen.

Wird eine Ansicht umgebaut, ändert sich hier nur der Zugriff, nicht die Liste der Nummern."""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QMessageBox, QPushButton, QWidget

import db
import desktop_abrechnung
import desktop_container
import desktop_dialoge_planung as planung
import desktop_dialoge_teilnehmer as dialoge_teilnehmer
import desktop_dialoge_termin as dialoge_termin
import desktop_ergebnis_zellen
import desktop_gemeinsam
import desktop_hilfe
import desktop_programm
import desktop_web
from app import HauptFenster, StartDialog
from db import add_zeitplan_pruefungsblock, set_veranstaltung
from db_sicherung import auto_sicherung_erstellen, auto_sicherungen_zu_termin
from desktop_bausteine import AktionsLeiste, FussLeiste, MehrKnopf
from db_sync import ImportBericht
from desktop_seitenleiste import ANSICHTEN, ANSICHTEN_UNTEN
from gui_hilfen import *  # noqa: F401,F403
from test_gui_barrierefreiheit import _enter_festhalten, _enter_zaehlen, _taste

ORDNER = Path(__file__).resolve().parent
LISTE = ORDNER / "testdaten" / "funktionsliste.md"


@dataclass(frozen=True)
class Knopf:
    """Knopf, Kästchen oder Klappknopf mit dieser Beschriftung (mehrere = eine davon)."""

    texte: tuple[str, ...]


@dataclass(frozen=True)
class Hinweis:
    """Knopf nur mit Symbol, gesucht über den Anfang seines Hinweistextes."""

    text: str


@dataclass(frozen=True)
class Kuerzel:
    tasten: str


@dataclass(frozen=True)
class Text:
    """Label, das diesen Text enthält."""

    text: str


@dataclass(frozen=True)
class Menuepunkt:
    """Eintrag im Menü des Knopfs mit diesem Attributnamen."""

    knopf: str
    text: str


def k(*texte: str) -> Knopf:
    return Knopf(texte)


# Text = Attribut der Ansicht (Punkte erlaubt), sonst eine der Klassen oben; ein Tupel verlangt alles.
IN_ANSICHT: dict[str, dict[str, object]] = {
    "ueberblick": {
        # F007: Verein, Datum und Ort stehen in der Seitenleiste (test_gui_darstellung), die Zahlen hier.
        "F002": "checkliste_btn", "F007": ("kopf.unterzeile_label", "starts_kachel"), "F241": "checkliste_label",
    },
    "checkliste": {
        "F242": k("Kategorie hinzufügen…"), "F243": k("Alle Haken entfernen"), "F244": "checkliste_einblenden_btn",
        "F245": "checkliste_pdf_btn", "F246": "ablageort_btn", "F251": k("Punkt hinzufügen…"),
        "F249": Hinweis("Diesen Punkt ausblenden"), "F250": Hinweis("Diesen eigenen Punkt löschen"),
        "F252": k("Kategorie löschen"), "F253": k("Kategorie ausblenden"),
    },
    "termindaten": {"F240": "bearbeiten_btn"},
    "meldungen": {
        "F136": k("Anmeldeformulare (PDF) importieren…"), "F137": "leeres_formular_btn",
        "F138": k("Teilnehmerliste einlesen (Excel/CSV)…", "CSV-Datei einlesen…"),
        "F139": k("Leere CSV-Vorlage speichern…"), "F140": k("OMA-Export importieren…"),
        "F141": "_ki_umschalter",
    },
    "teilnehmer": {
        "F053": "tabelle", "F057": "filter_combo", "F058": "filter_startnummer", "F059": "filter_name",
        "F060": "filter_bezahlt", "F061": "hinzufuegen_btn", "F062": "bearbeiten_btn", "F063": "weitere_disziplin_btn",
        "F064": "loeschen_btn", "F066": "bezahlt_btn", "F067": "teilnahme_btn", "F068": "tauschen_btn",
        "F070": "vergeben_btn", "F071": "zuruecksetzen_btn", "F073": "_import_btn", "F074": "_liste_btn",
        "F075": "bewertungsbogen_btn", "F076": "rueckgaengig_btn", "F077": Kuerzel("Ctrl+Z"),
        "F078": "sicherung_holen_btn", "F079": "ablageort_btn", "F081": "startnummern_hinweis",
    },
    "bedarf": {
        "F224": "tabelle", "F225": "richter_kachel.wert_label", "F226": "behaeltnisse",
        "F228": "richterbedarf_btn", "F229": "ablageort_btn",
    },
    "zeitplan": {
        "F146": "zeitplan_start", "F147": k("Startzeit speichern"), "F148": "standard_dauer",
        "F149": "mindestabstand", "F150": k("Richter hinzufügen"), "F151": "verteilen_btn",
        "F152": k("Zeitplan (PDF)…"), "F153": "ablageort_btn", "F156": "_offene_starts_label",
        "F159": Hinweis("Spalte nach links"), "F160": Hinweis("Spalte nach rechts"), "F161": k("Umbenennen…"),
        "F162": k("Groß anzeigen"), "F163": k("Hoch"), "F164": k("Runter"), "F165": k("Bearbeiten…"),
        "F166": k("Entfernen"), "F167": k("Prüfungsblock hinzufügen…"), "F168": k("Pause hinzufügen…", "Pause…"),
        "F169": k("Richter löschen"),
    },
    "ergebnisse": {
        "F186": "filter_combo", "F187": "filter_name", "F188": "filter_name", "F198": "speichern_btn",
        "F199": Kuerzel("Ctrl+S"), "F200": Menuepunkt("aktionen_btn", "Liste neu laden"),
        "F201": "bewertungsbogen_btn", "F202": Menuepunkt("aktionen_btn", "Ordner mit Ausdrucken öffnen"),
    },
    "web": {"F316": "web_veroeffentlichen_btn", "F317": "web_holen_btn", "F318": "web_verbindung_btn"},
    "rangliste": {
        "F211": "karten_bereich", "F213": "filter_combo", "F214": "filter_name", "F215": "filter_name",
        "F216": "aktualisieren_btn", "F217": "drucken_btn", "F218": "stechen_btn", "F219": "bewertungsbogen_btn",
        "F220": "ablageort_btn", "F222": "hinweis_offen",
    },
    "ausdrucke": {
        # Die Knöpfe heißen alle „Erstellen“; die Namen daneben prüft test_export_tab_jeder_ausdruck_...
        "F282": "anmeldeformular_btn", "F283": "ergebnisliste_btn", "F284": "leere_ergebnisliste_btn",
        "F285": "etiketten_btn", "F286": "behaeltnis_etiketten_btn", "F287": "statistik_btn",
        "F288": "pruefungsleitung_btn", "F289": "chipliste_btn", "F290": "richterbedarf_btn",
        "F291": "abrechnung_btn", "F292": "checkliste_btn", "F293": "zeitplan_btn",
        "F294": "bewertungsboegen_btn", "F295": "teilnehmerliste_btn",
        "F296": "ohne_nachfrage_check", "F297": "ablageort_btn",
    },
    "abrechnung": {
        "F232": "tabelle", "F235": k("Quittung…"),
        "F236": "uebersicht_btn", "F237": "csv_btn", "F238": "ablageort_btn", "F239": "gesamt_label",
    },
    "sicherung": {
        "F308": k("Sicherung erstellen…"), "F311": k("Sicherung wiederherstellen…"), "F313": "ergebnisse_aus_kopie_btn",
    },
    "einstellungen": {
        "F003": ("version_label", "version_btn"),
        "F009": (k("Schiefer (Standard)"), k("Dunkel"), k("Hoher Kontrast")),
        "F010": (k("Normal"), k("Groß"), k("Sehr groß")), "F011": "sicherung_vor_loeschen_check",
        "F012": "ohne_nachfrage_check", "F015": "updates_btn", "F016": "version_btn",
    },
    "hilfe": {
        "F004": "demo_btn", "F006": "anzeige", "F013": "po_stand_btn", "F333": "suchfeld", "F334": k("Weiter"),
        "F336": "anzeige",
    },
}
# Bei Prüfungen bis bzw. ab diesem Stichtag ausgeblendet, sonst sichtbar.
NUR_NEUE_PO = {"F063"}
NUR_ALTE_PO = {"F218"}


def _je(erste: int, *attribute: str) -> dict[str, str]:
    return {f"F{erste + i:03d}": a for i, a in enumerate(attribute)}


def _teilnehmer_fenster(_conn, _pfad):
    return dialoge_teilnehmer.TeilnehmerDialog(None)


def _tauschen_fenster(conn, _pfad):
    alle = db.list_teilnehmer(conn)
    return dialoge_teilnehmer.StartnummerTauschenDialog(None, alle[0], alle[1:])


def _anderer_termin_fenster(_conn, pfad):
    andere = Path(pfad).with_name("anderer.sqlite")
    quelle = db.init_db(str(andere))
    set_veranstaltung(quelle, verein="Verein B", datum="2026-09-05")
    quelle.close()
    info = db.TerminInfo(str(andere), andere.name, "Verein B", None, None, "2026-09-05", 0, True)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(dialoge_termin, "liste_termine", lambda: [info])
        return dialoge_termin.TerminImportDialog(None, pfad)


def _kopien(conn, pfad):
    ordner = Path(pfad).with_name("Kopien")
    auto_sicherung_erstellen(conn, pfad, ordner=ordner, mindestabstand_sekunden=0)
    return auto_sicherungen_zu_termin(pfad, ordner=ordner)


@pytest.fixture
def deutsche_texte(qapp):
    """Beschriftet „OK“ und „Abbrechen“ wie im laufenden Programm."""
    vorher = list(desktop_gemeinsam._installierte_uebersetzer)
    desktop_gemeinsam.deutsche_qt_texte_laden(qapp)
    yield
    for uebersetzer in desktop_gemeinsam._installierte_uebersetzer[len(vorher):]:
        qapp.removeTranslator(uebersetzer)
    desktop_gemeinsam._installierte_uebersetzer[:] = vorher


IM_FENSTER: dict[str, tuple[object, dict[str, object]]] = {
    "Teilnehmer": (_teilnehmer_fenster, {
        **_je(85, "nachname", "vorname", "geburtsdatum", "verein", "verband", "mitgliedsnummer", "strasse",
              "hausnummer", "plz", "ort", "email", "telefon", "zwingername", "rufname_hund", "rasse", "geschlecht",
              "schulterhoehe", "chip_nr", "wurftag", "tollwutimpfung_bis", "startnummer", "startnummer_unbekannt",
              "pruefung_auswahl", "art", "stufe", "disziplin"),
        "F111": ("gegenstand_1", "gegenstand_1_disziplin"), "F112": ("gegenstand_2", "gegenstand_2_disziplin"),
        "F113": ("gegenstand_3", "gegenstand_3_disziplin"),
        **_je(114, "bezahlt", "halter_weicht_ab", "halter_vorname", "halter_nachname", "halter_strasse",
              "halter_hausnummer", "halter_plz", "halter_ort", "halter_mitgliedsverein", "halter_mitgliedsnummer",
              "halter_lu_nr"),
        "F125": ("startnummer_hinweis", "web_hinweis", "pruefung_hinweis", "gegenstand_hinweis"),
        "F128": (k("Speichern"), k("Abbrechen")),
    }),
    "Startnummer tauschen": (_tauschen_fenster, {"F129": ("partner_combo", k("OK"), k("Abbrechen"))}),
    "Aus anderem Termin": (_anderer_termin_fenster, {
        "F130": "termin_combo", "F131": ("teilnehmer_liste", k("Alle auswählen"), k("Keine auswählen"))}),
    "Aus Sicherung": (lambda conn, p: dialoge_termin.SicherungTeilnehmerDialog(None, conn, _kopien(conn, p)), {
        "F132": "kopie_combo", "F133": ("teilnehmer_liste", k("Alle auswählen"), k("Keine auswählen"))}),
    "Ergebnisse aus Kopie": (lambda conn, p: dialoge_termin.ErgebnisseSicherungDialog(None, conn, _kopien(conn, p)), {
        "F134": "kopie_combo", "F135": ("baum", k("Alle auswählen"), k("Keine auswählen"))}),
    "Prüfungsblock": (lambda _c, _p: planung.PruefungsblockDialog(None), {
        **_je(172, "art", "stufe", "disziplin", "dauer_minuten"), "F176": (k("OK"), k("Abbrechen"))}),
    "Pause": (lambda _c, _p: planung.PauseDialog(None, neu=True), {
        "F177": "dauer_minuten", "F178": "bezeichnung", "F179": ("fuer_alle", "uhrzeit"), "F180": "genau",
        "F181": (k("OK"), k("Abbrechen"))}),
    "Automatisch verteilen": (lambda _c, _p: planung.VerteilenDialog(None), {
        "F182": ("mit_pause", "uhrzeit"), "F183": "dauer_minuten", "F184": "pause_genau",
        "F185": (k("OK", "Verteilen"), k("Abbrechen"))}),
    "Notiz": (lambda _c, _p: desktop_ergebnis_zellen._NotizDialog(None, "Notiz", ""), {
        "F207": ("feld", "zaehler", k("OK"), k("Abbrechen"))}),
    "Sätze ändern": (lambda _c, _p: desktop_abrechnung.SaetzeDialog(None), {
        "F230": "km_satz_feld", "F231": "pauschale_feld"}),
    "Neuer Termin": (lambda _c, _p: dialoge_termin.VeranstaltungsDialog(None), {
        **_je(255, "verein", "vereins_nr", "ort", "datum", "pruefungsnummer", "pruefungsleiter"),
        **_je(262, "wertungsrichter_1", "wertungsrichter_2", "wertungsrichter_3", "wertungsrichter_4",
              "wertungsrichter_5", "pruefungsgebuehr_ed", "pruefungsgebuehr_dk", "verband", "meldestelle"),
        "F272": "standard_groesse", "F273": "standard_uebernehmen_btn", "F274": "automatisch_btn",
        "F278": "pfad_feld", "F279": "durchsuchen_btn", "F280": "po_hinweis", "F281": (k("OK"), k("Abbrechen"))}),
    "Bewertungsbögen": (lambda _c, _p: planung.BewertungsbogenAuswahlDialog(None, ["DK LK 1"]), {
        "F299": "liste", "F300": (k("Alle auswählen"), k("Keine auswählen")),
        "F301": ("je_disziplin", k("OK"), k("Abbrechen"))}),
    "Etiketten Behältnisse": (lambda _c, _p: planung.BehaeltnisEtikettenDialog(None), {
        "F302": ("bogen", "papier"), "F303": ("breite", "hoehe", "rand_links", "rand_oben"),
        "F304": ("hinweis", k("OK"), k("Abbrechen"))}),
    "Sicherung erstellen": (lambda _c, _p: dialoge_termin.SicherungErstellenDialog(None), {
        "F309": ("passwort_checkbox", Text("Passwort wiederholen:"), k("OK"), k("Abbrechen"))}),
    "Web-Verbindung": (
        lambda _c, _p: desktop_web.WebVerbindungsDialog(None, desktop_web.WebEinstellungen()), {
            **_je(319, "adresse_feld", "benutzer_feld", "passwort_feld", "merken_check", "fingerabdruck_label",
                  "fingerabdruck_btn", "test_btn", "vergessen_btn"),
            "F327": (k("OK"), k("Abbrechen"))}),
    "Web-Passwort": (lambda _c, _p: desktop_web._PasswortDialog(None, "helfer", "https://beispiel.invalid"), {
        "F328": (Text("Passwort für"), k("OK"), k("Abbrechen"))}),
    "Hilfe": (lambda _c, _p: desktop_hilfe.HilfeDialog(None), {"F338": k("Schließen")}),
    "Version": (lambda _c, _p: desktop_programm.VersionDialog(None), {
        "F339": "_updates_btn", "F340": "_download_btn", "F341": k("Download-Seite im Browser öffnen"),
        "F342": k("Lizenzen anzeigen"), "F343": k("Diagnose kopieren"), "F344": k("Protokoll-Ordner öffnen"),
        "F345": k("Schließen")}),
    "Lizenzen": (lambda _c, _p: desktop_programm.LizenzDialog(None), {"F346": ("text_feld", k("Schließen"))}),
    "Startfenster": (lambda _c, _p: StartDialog(), {
        "F036": "tabelle", "F038": "suche_feld", "F040": "neu_btn", "F041": "oeffnen_btn", "F042": "loeschen_btn",
        "F043": k("Andere Termin-Datei öffnen…"), "F044": k("Demoprüfung"),
        "F045": "einstellungen_btn", "F046": "einstellungen_btn", "F047": "hilfe_btn", "F048": "hilfe_btn",
        "F049": "einstellungen_btn", "F050": "einstellungen_btn", "F051": Text("Neue Termine werden standardmäßig")}),
}

ANDERER_TEST: dict[str, str] = {
    # Rahmen
    "F001": "test_gui_seitenleiste.test_anderer_termin_ist_eine_aktion",
    "F005": "test_gui_demo.test_demo_knopf_holt_erklaerfenster_zurueck",
    "F008": "test_gui_darstellung.test_beagle_zaehler_haengt_am_kopfbild_des_hauptfensters",
    "F014": "test_gui_darstellung.test_f1_oeffnet_hilfe_bei_der_aktuellen_ansicht",
    "F017": "test_gui_termin.test_hauptfenster_kuerzel_und_startdialog_suche_sortierung",
    "F018": "test_gui_termin.test_hauptfenster_kuerzel_und_startdialog_suche_sortierung",
    "F019": "test_gui_seitenleiste.test_strg_ziffern_oeffnen_die_ersten_neun_ansichten",
    "F020": "test_gui_seitenleiste.test_strg_tab_laeuft_durch_die_ansichten",
    "F022": "test_gui_seitenleiste.test_pfeile_verschieben_nur_den_rahmen",
    "F023": "test_gui_seitenleiste.test_abbrechen_der_rueckfrage_behaelt_ansicht_und_markierung",
    "F024": "test_gui_web.test_rueckfrage_ungespeichert_nennt_den_richtigen_vorgang",
    "F025": "test_gui_termin.test_schliessen_speichert_automatisch_bei_ungespeicherten_aenderungen",
    "F026": "test_gui_termin.test_beenden_fragt_nach_loeschen_solange_rueckgaengig_offen",
    "F027": "test_gui_termin.test_sitzungsende_speichert_automatisch_und_erlaubt_beenden",
    "F028": "test_gui_termin.test_hauptfenster_auto_sicherung_nur_im_echten_lauf",
    "F029": "test_gui_termin.test_hauptfenster_sicherung_beim_beenden_ohne_abstand_und_hinweis",
    "F030": "test_gui_termin.test_zweitstart_fragt_nach",
    "F031": "test_gui_seitenleiste.test_fenster_startet_immer_maximiert",
    "F032": "test_gui_termin.test_terminwechsel_abgebrochen_entfernt_eben_angelegten_termin",
    "F033": "test_gui_seitenleiste.test_ansichten_laden_erst_beim_oeffnen",
    "F034": "test_gui_darstellung.test_teilnehmerzahl_stimmt_nach_dem_ansichtswechsel",
    "F035": "test_gui_ergebnis.test_ergebnistabelle_schrift_nie_unter_11_pt",
    "F037": "test_gui_termin.test_startdialog_suche_und_sortierung",
    "F039": "test_gui_termin.test_hauptfenster_kuerzel_und_startdialog_suche_sortierung",
    "F052": "test_gui_termin.test_startdialog_schleife_zeigt_nach_demo_wieder_den_startdialog",
    # Teilnehmer
    "F054": "test_gui_teilnehmer.test_fehlende_startnummern_knopf_doppelklick_und_tausch_ohne_nummer",
    "F055": "test_gui_teilnehmer.test_sortierung_bleibt_nach_aktualisieren_erhalten",
    "F056": "test_gui_teilnehmer.test_mehrfachmarkierung_bezahlt_und_keine_teilnahme",
    "F065": "test_gui_teilnehmer.test_entf_in_teilnehmerliste_loescht_nach_rueckfrage",
    "F069": "test_gui_teilnehmer.test_mehrere_markierte_loeschen_und_zwei_markierte_tauschen",
    "F072": "test_gui_teilnehmer.test_vergabe_nach_import_ignoriert_filter",
    "F080": "test_gui_teilnehmer.test_rechtsklickmenue_der_teilnehmerliste_spiegelt_die_knoepfe",
    "F082": "test_gui_teilnehmer.test_hunde_markierung_nennt_dieselbe_pruefung_mehrfach",
    "F083": "test_gui_teilnehmer.test_gegenstand_offen_ist_dezent_und_entfaellt_bei_keine_teilnahme",
    "F126": "test_gui_ummeldung.test_ummeldung_vergibt_freie_nummer_im_neuen_bereich_ohne_bereichsfrage",
    "F127": "test_gui_teilnehmer.test_geladener_teilnehmer_sperrt_vergebene_disziplinen",
    "F142": "test_gui_teilnehmer.test_formular_import_tab_prompt_kopieren_setzt_zwischenablage",
    "F143": "test_gui_teilnehmer.test_formular_import_tab_anmeldeformulare_importieren_zeigt_zusammenfassung",
    "F145": "test_gui_teilnehmer.test_import_dialog_startet_in_downloads_und_merkt_ordner",
    # Zeitplan
    "F154": "test_gui_zeitplan.test_zeitplan_freitag_hinweis_vor_zwoelf_uhr",
    "F170": "test_gui_zeitplan.test_zeitplan_bloecke_lassen_sich_ziehen",
    # Ergebnisse
    "F189": "test_gui_ergebnis.test_ergebnis_lostippen_ersetzt_wert_und_enter_geht_ins_naechste_feld",
    "F190": "test_gui_ergebnis.test_ergebnis_zu_hoch_schon_beim_tippen",
    "F191": "test_gui_ergebnis.test_ergebnis_tab_springt_nur_durch_bedienbare_zellen",
    "F192": "test_gui_ergebnis.test_ergebnis_entf_leert_die_markierte_punktezelle",
    "F193": "test_gui_ergebnis.test_ergebnis_dq_mit_grund_speichert_grund",
    "F194": "test_gui_ergebnis.test_ergebnis_abbruch_mit_grund_laesst_punkte_offen_und_speichert",
    "F195": "test_gui_ergebnis.test_ergebnis_disqualifiziert_sperrt_und_leert_punkteeingabe",
    "F196": "test_gui_ergebnis.test_komma_hinter_einstelligem_wert_wird_nicht_uebernommen",
    "F197": "test_gui_ergebnis.test_ergebnis_zu_hoch_schon_beim_tippen",
    "F203": "test_gui_ergebnis.test_ergebnis_zeigt_hund_und_sortiert_danach",
    "F205": "test_gui_ergebnis.test_notiz_kontextmenue_erscheint_im_menue",
    "F206": "test_gui_ergebnis.test_notiz_doppelklick_auf_symbol_oeffnet_dialog_sonst_punktefeld",
    "F208": "test_gui_ergebnis.test_ergebnis_status_nennt_dq_und_abbruch",
    "F209": "test_gui_ergebnis.test_dq_unsportlich_fragt_bei_der_auswahl",
    # Rangliste, Abrechnung, Checkliste, Termindaten
    "F212": "test_gui_auswertung.test_auswertung_und_startdialog_sortierung_per_spaltenklick",
    "F233": "test_gui_verwaltung.test_abrechnung_tab_saetze_sind_je_zeile_vorbelegt",
    "F234": "test_gui_verwaltung.test_abrechnung_tab_saetze_aenderbar",
    "F247": "test_gui_verwaltung.test_verwaltung_checkliste_kategorien_offen_bis_alles_erledigt",
    "F261": "test_gui_termin.test_a8_richter_und_angebot_aus_anderem_termin",
    "F275": "test_gui_termin.test_veranstaltungsdialog_bereiche_automatisch_festlegen",
    "F276": "test_gui_termin.test_veranstaltungsdialog_bereiche_automatisch_festlegen",
    "F305": "test_gui_auswertung.test_bewertungsbogen_direktexport_dreikampf_fragt_nach_der_form",
    "F307": "test_gui_teilnehmer.test_ohne_nachfrage_speichert_direkt_und_ueberschreibt_nie",
    # Sicherung und Web
    "F310": "test_gui_termin.test_sicherung_fragt_bei_termin_ausserhalb_des_ordners",
    "F312": "test_gui_termin.test_wiederherstellen_konflikt_rueckfrage_entscheidet_ueber_zieldateien",
    "F314": "test_gui_seitenleiste.test_demo_sperrt_sicherung_und_web_mit_begruendung",
    "F329": "test_gui_web.test_hochladen_ist_nicht_abbrechbar",
    "F330": "test_gui_web.test_holen_abbruch_bei_der_terminwahl",
    "F331": "test_gui_web.test_bericht_text_nennt_alle_gruppen",
    "F332": "test_gui_web.test_passwort_im_speicher_wird_bei_401_und_terminwechsel_vergessen",
    "F335": "test_gui_seitenleiste.test_strg_f_springt_in_der_hilfe_ins_suchfeld",
    "F337": "test_gui_seitenleiste.test_jede_ansicht_hat_einen_hilfe_abschnitt",
    # Demo und gemeinsame Fenster
    "F347": "test_gui_demo.test_demo_enter_in_der_einfuehrung_ist_weiter",
    "F348": "test_gui_demo.test_demo_ruht_waehrend_der_beenden_rueckfrage",
    "F349": "test_gui_demo.test_demopruefung_endet_beim_schliessen_des_fensters",
    "F350": "test_gui_demo.test_demo_automatisch_weiter_abschaltbar",
    "F351": "test_gui_demo.test_demo_vorheriger_text_haelt_an_und_kehrt_zurueck",
    "F352": "test_gui_demo.test_demo_schritt_zurueck_spielt_den_vorigen_schritt_neu_ab",
    "F353": "test_gui_demo.test_neue_po_vorfuehren_verlauf_fokus_und_nur_in_der_einfuehrung",
    "F354": "test_gui_demo.test_demo_pdf_oeffnen_haelt_den_countdown_an",
    "F355": "test_gui_demo.test_demopruefung_kompletter_durchlauf_aus_hauptfenster",
    "F356": "test_gui_seitenleiste.test_demo_sperrt_sicherung_und_web_mit_begruendung",
    "F357": "test_gui_demo.test_demopruefung_kompletter_durchlauf_aus_hauptfenster",
    "F358": "test_gui_darstellung.test_fehlerfenster_kopieren_schliesst_nicht_und_fuellt_zwischenablage",
    "F360": "test_gui_teilnehmer.test_startnummern_rueckfrage_nur_bei_neuen_ohne_nummer_und_einzahl",
}

NICHT_AUTOMATISCH: dict[str, str] = {
    "F084": "Statuszeile: Label, zeigt nur nach einer Aktion Text",
    "F144": "Statuszeile: Label, zeigt nur nach einer Aktion Text",
    "F155": "Übernahme der Richter beim ersten Anzeigen: Ablauf ohne Bedienelement",
    "F157": "Hinweis nur ohne Richter; die Prüfung hier braucht welche",
    "F158": "rote Markierung: Farbe, am Bild zu prüfen",
    "F171": "Statuszeile: Label, zeigt nur nach einer Aktion Text",
    "F204": "Rechtsklickmenü der Ergebnisse: wartet modal; der Aufbau ist bei Teilnehmer geprüft (F080)",
    "F210": "Status- und Hinweiszeilen: Label, zeigen nur nach einer Aktion Text",
    "F221": "Rechtsklickmenü der Rangliste: wartet modal; der Aufbau ist bei Teilnehmer geprüft (F080)",
    "F223": "Statuszeile: Label, zeigt nur nach einer Aktion Text",
    "F227": "Hinweis zur Mindestzahl erscheint nur bei zu wenigen Meldungen",
    "F248": "Haken je Punkt stehen in zugeklappten Kategorien; Speichern prüft test_gui_verwaltung",
    "F254": "Statuszeile: Label, zeigt nur nach einer Aktion Text",
    "F271": "ein Haken je Prüfung: erst mit gültigem Datum aufgebaut, siehe Tests des Termin-Fensters",
    "F277": "Zeilen der Bereiche folgen den Haken: Ablauf im Fenster",
    "F298": "Kurztexte und Statuszeile: siehe test_export_tab_jeder_ausdruck_mit_name_kurztext_und_tooltip",
    "F306": "Meldung nach dem Speichern: in allen Tests ersetzt, weil sie modal wartet",
    "F315": "Statuszeile: Label, zeigt nur nach einer Aktion Text",
    "F359": "Meldung mit Listen: in den Tests ersetzt, weil sie modal wartet",
}

ENTFALLEN: dict[str, str] = {
    "F021": "Alt+A, Alt+E, Alt+H öffneten die Menüzeile, die es nicht mehr gibt",
}

_ERSTE_MELDUNG = 361
_KLASSE_NEU = {"VerwaltungTab": "ChecklisteAnsicht"}
#: Mit dem Umbau umbenannte Titel (alt: neu).
_TITEL_NEU = {"Teilnehmerliste einlesen": "CSV-Datei einlesen",
              # UX-Test 25.12.2026: ohne Fachwort im Titel; die Frage nach dem Einlesen steht in der Abschlussmeldung.
              "Keine Startnummern-Bereiche": "Startnummern vergeben", "Startnummern fehlen": "Import abgeschlossen",
              # UX-Test Container 25.12.2026: der Hinweis des Servers steht in derselben Meldung (dann als Warnung).
              "Ins Web veröffentlicht - bitte beachten": "Veröffentlicht", "Ins Web veröffentlicht": "Veröffentlicht",
              "Ergebnisse aus Web holen": "Ergebnisse der Richter holen"}


def _zeilen_der_liste() -> dict[str, list[str]]:
    zeilen = {}
    for zeile in LISTE.read_text(encoding="utf-8").splitlines():
        if re.match(r"\| F\d{3} \|", zeile):
            spalten = [s.strip() for s in zeile.strip().strip("|").split(" | ")]
            zeilen[spalten[0]] = spalten
    return zeilen


FUNKTIONEN = _zeilen_der_liste()


def _gruppen() -> list[dict]:
    return [*IN_ANSICHT.values(), *(felder for _bau, felder in IM_FENSTER.values()), ANDERER_TEST, NICHT_AUTOMATISCH,
            ENTFALLEN, {nr: "" for nr in FUNKTIONEN if int(nr[1:]) >= _ERSTE_MELDUNG}]


def _finden(inhalt: QWidget, zugriff) -> QWidget:
    if isinstance(zugriff, str):
        ziel = inhalt
        for name in zugriff.split("."):
            ziel = getattr(ziel, name)
        return ziel
    if isinstance(zugriff, Text):
        treffer = [w for w in inhalt.findChildren(QLabel) if zugriff.text in w.text()]
    elif isinstance(zugriff, Hinweis):
        treffer = [w for w in inhalt.findChildren(QAbstractButton) if w.toolTip().startswith(zugriff.text)]
    else:
        treffer = [w for w in inhalt.findChildren(QAbstractButton)
                   if w.text().replace("&&", "\0").replace("&", "").replace("\0", "&").strip() in zugriff.texte]
    assert treffer, f"{zugriff} fehlt"
    return next((w for w in treffer if w.isVisible()), treffer[0])


def _verbunden(knopf: QAbstractButton) -> bool:
    gruppe = knopf.group()
    return (any(knopf.receivers(signal) > 0 for signal in ("2clicked(bool)", "2toggled(bool)"))
            or gruppe is not None and gruppe.receivers("2buttonClicked(QAbstractButton*)") > 0)


def _ueber_baustein_erreichbar(widget: QWidget) -> bool:
    """Seltenes steht im Menü eines sichtbaren „Mehr“-Knopfs, die Knöpfe zur gewählten Zeile erscheinen in der
    Fußleiste erst mit der Auswahl (desktop_bausteine). Einzeln ausgeblendete Knöpfe zählen nicht."""
    eltern = widget.parentWidget()
    # Ein Knopf, der bei genug Platz offen steht, gehört nicht zum „Mehr“-Knopf, ist aber dessen Eintrag.
    mehr = next((m for m in widget.window().findChildren(MehrKnopf) if widget in m.knoepfe()), None)
    if mehr is not None:
        return mehr.isVisible() or _ueber_baustein_erreichbar(mehr)
    if isinstance(eltern, AktionsLeiste) and not widget.isHidden():
        fuss = eltern.parentWidget()
        return isinstance(fuss, FussLeiste) and fuss.isVisible()
    return False


def _element_pruefen(inhalt: QWidget, zugriff) -> str:
    """"" = in Ordnung, sonst der Mangel."""
    if isinstance(zugriff, Kuerzel):
        tasten = QKeySequence(zugriff.tasten)
        return "" if any(q.key() == tasten and q.isEnabled() for q in inhalt.findChildren(QShortcut)) else "Kürzel fehlt"
    if isinstance(zugriff, Menuepunkt):
        knopf = getattr(inhalt, zugriff.knopf)
        aktion = next((a for a in knopf.menu().actions() if a.text() == zugriff.text), None)
        assert aktion is not None, f"{zugriff} fehlt"
        if not (knopf.isVisible() and knopf.isEnabled() and aktion.isVisible() and aktion.isEnabled()):
            return "nicht erreichbar"
        return "" if aktion.receivers("2triggered(bool)") else "ohne Funktion"
    widget = _finden(inhalt, zugriff)
    if not widget.isVisible() and not _ueber_baustein_erreichbar(widget):
        return "nicht sichtbar"
    if isinstance(widget, QAbstractButton) and not _verbunden(widget):
        return "ohne Funktion"
    return ""


def test_jede_funktion_ist_zugeordnet():
    assert list(FUNKTIONEN) == [f"F{i:03d}" for i in range(1, 522)]
    zugeordnet = [nr for gruppe in _gruppen() for nr in gruppe]
    doppelt = sorted({nr for nr in zugeordnet if zugeordnet.count(nr) > 1})
    assert (sorted(set(FUNKTIONEN) - set(zugeordnet)), doppelt, sorted(set(zugeordnet) - set(FUNKTIONEN))) == ([], [], [])
    assert set(IN_ANSICHT) == {a.schluessel for a in (*ANSICHTEN, *ANSICHTEN_UNTEN)}


def _termin_fuellen(conn, datum: str) -> None:
    set_veranstaltung(conn, verein="Hundesportverein Musterstadt", ort="Musterstadt", datum=datum,
                      wertungsrichter_1="Richterin A")
    for nummer, stufe in ((11, "1"), (12, "1"), (None, "2")):
        _teilnehmer_anlegen(conn, nachname=f"Muster{nummer}", startnummer=nummer, art="DK", stufe=stufe, disziplin=None)
    richter = db.add_zeitplan_richter(conn, "Richterin A")
    add_zeitplan_pruefungsblock(conn, richter, "DK", 1, "Trümmerfeld", 10)


@pytest.mark.parametrize("datum, ausgeblendet", [("2026-10-10", NUR_NEUE_PO), ("2027-03-13", NUR_ALTE_PO)])
def test_bedienelemente_ueber_die_seitenleiste_erreichbar(qtbot, conn, termin, monkeypatch, datum, ausgeblendet):
    _termin_fuellen(conn, datum)
    desktop_container._merken("weg", "server")  # beim Weg „auf diesem Rechner“ (Windows) heißen die Knöpfe anders (test_gui_container)
    fenster = HauptFenster(conn, termin[1])
    qtbot.addWidget(fenster)
    fenster.resize(1366, 768)
    fenster.show()
    # Checkliste mit je einer eigenen Kategorie und einem eigenen Punkt, alles aufgeklappt.
    antworten = iter(("Eigene Kategorie", "Eigener Punkt"))
    monkeypatch.setattr("desktop_checkliste._text_abfragen", lambda *a, **kw: (next(antworten), True))
    checkliste = fenster.checkliste_ansicht
    checkliste._checkliste_kategorie_hinzufuegen()
    knopf_leiste = fenster.rahmen.seitenleiste.knopf
    maengel = []
    for schluessel, felder in IN_ANSICHT.items():
        qtbot.mouseClick(knopf_leiste(schluessel), Qt.LeftButton)
        assert fenster.rahmen.aktueller_schluessel() == schluessel
        inhalt = fenster.rahmen.ansicht(schluessel)
        if schluessel == "checkliste":
            _checkliste_vorbereiten(inhalt)
        for nr, zugriffe in felder.items():
            for zugriff in zugriffe if isinstance(zugriffe, tuple) else (zugriffe,):
                mangel = _element_pruefen(inhalt, zugriff)
                if nr in ausgeblendet:
                    mangel = "" if mangel == "nicht sichtbar" else "sollte ausgeblendet sein"
                if mangel:
                    maengel.append(f"{nr} {schluessel}: {zugriff} {mangel}")
    assert not maengel, "\n".join(maengel)


def _checkliste_vorbereiten(ansicht) -> None:
    """Klappt alles auf, legt einen eigenen Punkt an und blendet einen vorgegebenen aus."""
    def aufklappen():
        for kopf in ansicht.findChildren(QAbstractButton):
            if type(kopf).__name__ == "QToolButton" and kopf.isCheckable() and not kopf.isChecked():
                kopf.click()
        QApplication.processEvents()  # neu eingebaute Felder werden erst in der Ereignisschleife sichtbar
    ansicht.anpassen_btn.click()
    aufklappen()
    next(b for b in reversed(ansicht.findChildren(QAbstractButton)) if b.text() == "Punkt hinzufügen…"
         and b.isVisible()).click()
    aufklappen()
    ausblenden = _finden(ansicht, Hinweis("Diesen Punkt ausblenden"))
    with pytest.MonkeyPatch.context() as mp:
        rueckfragen_beantworten(mp, QMessageBox.Yes)
        ausblenden.click()
    aufklappen()


@pytest.mark.parametrize("name", IM_FENSTER)
def test_felder_der_fenster_vorhanden(qtbot, termin, deutsche_texte, name):
    conn, pfad = termin
    _termin_fuellen(conn, "2026-10-10")
    bau, felder = IM_FENSTER[name]
    fenster = bau(conn, pfad)
    qtbot.addWidget(fenster)
    maengel = []
    for nr, zugriffe in felder.items():
        for zugriff in zugriffe if isinstance(zugriffe, tuple) else (zugriffe,):
            widget = _finden(fenster, zugriff)
            if not fenster.isAncestorOf(widget):
                maengel.append(f"{nr}: {zugriff} liegt nicht im Fenster")
    assert maengel == []


@pytest.mark.parametrize("name", [n for n in IM_FENSTER if n != "Notiz"] + ["Web-Bericht", "Nachfrage beim Holen"])
def test_enter_loest_in_jedem_fenster_den_fokussierten_knopf_aus(qtbot, termin, deutsche_texte, name):
    """Überall dasselbe (enter_loest_knopf_aus): dunkel ist höchstens ein Knopf, egal wo der Fokus steht, und
    Enter löst genau den fokussierten aus, auch gehalten nur einmal. „Notiz“ hat nur „OK“ und „Abbrechen“ und
    gehört zu den Ergebnissen."""
    conn, pfad = termin
    _termin_fuellen(conn, "2026-10-10")
    bau = IM_FENSTER[name][0] if name in IM_FENSTER else {
        "Web-Bericht": lambda _c, _p: desktop_web.WebBerichtDialog(None, ImportBericht(1, [], [], [])),
        "Nachfrage beim Holen": lambda _c, _p: desktop_web.FragenDialog(None, []),
    }[name]
    fenster = bau(conn, pfad)
    qtbot.addWidget(fenster)
    with qtbot.waitActive(fenster):
        fenster.show()
        fenster.activateWindow()
    knoepfe = [k for k in fenster.findChildren(QPushButton) if k.isVisible() and k.isEnabled()]
    standard = [k for k in knoepfe if k.isDefault()]
    assert knoepfe and len(standard) <= 1
    ausgeloest = _enter_zaehlen(knoepfe)
    for knopf in knoepfe:
        knopf.setFocus(Qt.TabFocusReason)
        assert [k for k in knoepfe if k.isDefault()] == standard, knopf.text()
        ausgeloest.clear()
        qtbot.keyClick(knopf, Qt.Key_Return)
        assert ausgeloest == [knopf], knopf.text()
        if knopf not in standard:  # den Hauptknopf löst Qt selbst beim Drücken aus
            ausgeloest.clear()
            _enter_festhalten(fenster)
            assert ausgeloest == [], knopf.text()
            _taste(fenster, QEvent.KeyRelease)
            assert ausgeloest == [knopf], knopf.text()


@pytest.mark.parametrize("nr", ANDERER_TEST)
def test_genannter_test_gibt_es(nr):
    datei, name = ANDERER_TEST[nr].split(".")
    assert f"\ndef {name}(" in (ORDNER / f"{datei}.py").read_text(encoding="utf-8")


def _module() -> list:
    import importlib

    namen = ["app", *(p.stem for p in sorted(ORDNER.glob("desktop_*.py")))]
    return [importlib.import_module(n) for n in namen]


def _methode_vorhanden(module: list, name: str) -> bool:
    klasse, _, methode = name.rpartition(".")
    if not klasse:
        return any(inspect.isfunction(getattr(m, methode, None)) for m in module)
    klasse = _KLASSE_NEU.get(klasse, klasse)
    return any(hasattr(getattr(m, klasse, None), methode) for m in module)


def _titel(beschreibung: str) -> str:
    """Erster Titel in „…“; zusammengesetzte Titel liefern nur ihren festen Anfang."""
    titel = re.search(r"„([^“]+)“", beschreibung)[1]
    titel = "" if titel.startswith("(Titel") else re.split(r" / |…| \(oder Titel", titel)[0]
    return _TITEL_NEU.get(titel, titel)


def test_meldungen_und_rueckfragen_noch_vorhanden():
    module = _module()
    quelltext = "\n".join(inspect.getsource(m) for m in module)
    ohne = []
    for nr, (_nr, beschreibung, _fundstelle, methode, *_rest) in FUNKTIONEN.items():
        if int(nr[1:]) < _ERSTE_MELDUNG:
            continue
        if not _methode_vorhanden(module, methode):
            ohne.append(f"{nr}: {methode} fehlt")
        if _titel(beschreibung) not in quelltext:
            ohne.append(f"{nr}: Titel „{_titel(beschreibung)}“ fehlt")
    assert ohne == []
