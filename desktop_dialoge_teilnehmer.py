"""
Teilnehmer-Dialog und Startnummern tauschen.

Aus desktop_dialoge.py ausgelagert (11.11.2026), Code unverändert; desktop_dialoge.py bleibt als
Fassade. Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations
import re
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
import pdf_export
from db import (
    ALLE_DISZIPLINEN,
    ALLE_PRUEFUNGEN,
    angebotene_pruefungen,
    chip_ziffern_falsch,
    get_veranstaltung,
    list_teilnehmer,
    neue_po_gilt_fuer_veranstaltung,
    startnummer_bereiche,
    vergebene_startnummern,
    DISZIPLIN_SPALTEN,
    FELD_LAENGEN,
    NeuerTeilnehmer,
    SCHULTERHOEHE_MAX,
    abbruch_code,
    anders_gefuehrt,
    datum_anzeige,
    datum_oder_none,
    lies_pruefungsdatum,
    gleicher_hund,
    hund_alter_in_monaten,
    leistungsklasse_label,
    MINDESTALTER_HUND_MONATE,
    normalisiere_datum,
    pruefung_nach_kuerzel,
    pruefungs_kuerzel,
)
from desktop_bausteine import LaengenHinweis, UmbruchLabel, als_hauptknopf, enter_loest_knopf_aus, link_knopf
from desktop_darstellung import _farbe
from desktop_gemeinsam import symbol_setzen, zugaengliche_namen_setzen
from desktop_gemeinsam import (
    _ja_nein,
    _gegenstand_zeile,
    _GEGENSTAND_ZUORDNUNG_FREI,
    _GESCHLECHT_UNBEKANNT,
    _startnummer_zeile,
    _zuordnung_oder_none,
)
from desktop_dialoge_basis import (
    _groesse_auf_bildschirm_begrenzen,
    _scrollflaeche,
    _speichern_vor_dem_schliessen,
    _wert,
    VerwerfenRueckfrage,
)
# QS 16.12.2026: _heute für die Ummeldefrist (PO 6.1) kommt aus shs_core; Tests ersetzen es hier im Modul.
from shs_core import UMMELDUNG_FRIST_TAGE, heute as _heute, ummeldung_zu_spaet


# UX-Test 02.10.2026, U3 (Rubrik ux_test_2026_10): Startgröße der Teilnehmer-Maske und
# Mindestbreite ihrer Textfelder links.
_TEILNEHMER_DIALOG_GROESSE = (1040, 720)


_MINDESTBREITE_TEXTFELD = 170


#: UX-Test 2026-11, T5: letzter Eintrag der Auswahl „Prüfung“ - blendet Art/LK/Disziplin ein.
_ANDERE_PRUEFUNG = "andere Prüfung …"
#: Erster Eintrag, solange die Prüfung aus einem Anmeldeformular fehlt (Marco 24.12.2026, Frage 70)
_PRUEFUNG_WAEHLEN = "Bitte wählen …"


#: Sätze zu Web-Ergebnissen beim Prüfungswechsel (Wortlaut Marco 23.12.2026).
_WEB_NUR_GLEICHE_PRUEFUNG = ("Der Termin steht im Web: Ergebnisse dieses Teams werden von dort nur übernommen, wenn die "
                             "Prüfung hier und im Web dieselbe ist.")
#: Was Richter zwischen Holen und Veröffentlichen eintragen, fehlt danach ohne Meldung (Verifikation 23.12.2026).
_WEB_REIHENFOLGE = ("erst die Ergebnisse aus dem Web holen, dann die Prüfung ändern und danach neu veröffentlichen. "
                    "Bis dahin dürfen die Richter nichts eintragen.")


def _disziplinen(kuerzel: str) -> list[str]:
    """Die in einer Prüfung gewerteten Disziplinen; ohne bekannte Einzeldisziplin alle."""
    pruefung = pruefung_nach_kuerzel(kuerzel)
    return [pruefung.disziplin] if pruefung and pruefung.disziplin else list(DISZIPLIN_SPALTEN)


def _folge_des_wechsels(ergebnis: dict, bisher: list[str], disziplinen: list[str], name: str, neue_po: bool) -> str:
    """Was ein Wechsel aus einer Prüfung mit den Disziplinen `bisher` in die Prüfung `name` (mit `disziplinen`) für
    ein schon bewertetes Team bedeutet, nach der gespeicherten Ergebniszeile: Status, nicht mehr gewertete und noch
    fehlende Disziplinen. Was schon vorher nicht zählte, wird nicht genannt: Punkte aus einer noch früheren Prüfung,
    bei Disqualifikation und (bisherige PO) bei Abbruch ohne Grund alle Punkte (siehe berechne_auswertung)."""
    ohne_wertung = ergebnis.get("disqualifiziert") or (
        ergebnis.get("abbruch") and abbruch_code(ergebnis) is None and not neue_po)
    entfaellt = [] if ohne_wertung else [
        d for d in bisher
        if d not in disziplinen and any(ergebnis.get(s) is not None for s in DISZIPLIN_SPALTEN.get(d, ()))]
    fehlt = [d for d in disziplinen if any(ergebnis.get(s) is None for s in DISZIPLIN_SPALTEN[d])]
    saetze = []
    if ergebnis.get("disqualifiziert"):
        saetze.append(f"Die Disqualifikation gilt auch für „{name}“.")
    elif ergebnis.get("abbruch"):
        saetze.append(f"Der Abbruch gilt auch für „{name}“.")
    if entfaellt:
        saetze.append(f"Für „{name}“ zählt nicht mehr: {', '.join(entfaellt)}.")
    if fehlt and not (ergebnis.get("disqualifiziert") or ergebnis.get("abbruch")):
        saetze.append(f"Für „{name}“ fehlen noch Punkte: {', '.join(fehlt)}. Bis dahin gilt das Team als nicht "
                      "fertig bewertet.")
    return " ".join(saetze) or f"Sie zählen dann für „{name}“."


# UX-Test 2026-11, T6: Trennzeichen, die bei ED auf mehrere Gegenstände in einem Feld deuten.
# Klammerzusätze wie „Ball (rot, klein)“ zählen nicht (_KLAMMERZUSATZ wird vorher entfernt).
_MEHRERE_GEGENSTAENDE = re.compile(r"[,;/+&]|\s(und|oder|sowie|u\.)\s", re.IGNORECASE)


_KLAMMERZUSATZ = re.compile(r"\([^)]*\)")


def erfassen_argumente(conn) -> dict:
    """Was der TeilnehmerDialog für eine neue Meldung über den Termin wissen muss."""
    veranstaltung, meldungen = get_veranstaltung(conn), list_teilnehmer(conn)
    return dict(
        vergebene_nummern=vergebene_startnummern(conn),
        namen_je_startnummer={t["startnummer"]: f"{t['nachname']}, {t['vorname']}" for t in meldungen
                              if t["startnummer"] is not None},
        bereiche=startnummer_bereiche(veranstaltung),
        angebotene={p.kuerzel for p in angebotene_pruefungen(veranstaltung)},
        stichtag=(veranstaltung or {}).get("datum"),
        # Funktionstest 16.12.2026 (F5): Rückfrage, wenn derselbe Hund in der Prüfung schon gemeldet ist.
        andere_meldungen=meldungen,
        neue_po=neue_po_gilt_fuer_veranstaltung(conn),
    )


class TeilnehmerDialog(VerwerfenRueckfrage, QDialog):
    """Formular zum Erfassen und Bearbeiten eines Teilnehmers."""

    def __init__(
        self, parent=None, vorhandener: dict | None = None, vergebene_nummern: set[int] | None = None,
        namen_je_startnummer: dict[int, str] | None = None,
        bereiche: dict[str, tuple[int, int]] | None = None,
        speichern=None,
        angebotene: set[str] | None = None,
        stichtag: str | None = None,
        andere_meldungen: list[dict] | None = None,
        hat_ergebnisse: bool = False,
        ergebnis: dict | None = None,
        im_web: bool = False,
        neue_po: bool = False,
        vorlage: dict | None = None,
        mit_naechstem: bool = False,
        zuletzt: str = "",
        anmeldung=None,
        titel: str | None = None,
    ):
        super().__init__(parent)
        # „Speichern und nächster“ (nur mit `mit_naechstem`): Der Aufrufer öffnet danach ein neues Fenster und
        # reicht in `zuletzt` weiter, was gerade gespeichert wurde.
        self.naechster = False
        self._mit_naechstem = mit_naechstem
        self._zuletzt = zuletzt
        # UX-Test 12/2026 (A4, Marco 16.12.2026): `vorlage` = vorhandene Meldung, aus der eine neue Meldung für
        # denselben Hund entsteht (Personen- und Hundedaten vorbelegt, Prüfung und Gegenstand neu). Nur bei einer
        # Neuanlage; Startnummer, Bezahlt und Gegenstände übernimmt sie nicht.
        if vorhandener:
            vorlage = None
        # Marco 24.12.2026 (Frage 70): `anmeldung` = Formular ohne angekreuzte Prüfung (db_import.AnmeldungOhnePruefung).
        # Alles Gelesene ist vorbelegt, die Prüfung steht auf „Bitte wählen“, bis der Nutzer sie wählt.
        self._pruefung_offen = anmeldung is not None
        self._formular_gegenstaende: dict[int, list[str]] = anmeldung.gegenstaende if anmeldung else {}
        self._vorgeschlagene_gegenstaende = ["", "", ""]
        self.setWindowTitle(titel or "Teilnehmer bearbeiten" if titel or vorhandener
                            else "Weitere Disziplin für diesen Hund" if vorlage else "Teilnehmer erfassen")
        # A5: Prüfungsordnung ab 01.01.2027 (Dreikampf und Einzeldisziplin für denselben Hund nur nach Rückfrage).
        self._neue_po = neue_po
        # Marco 16.12.2026: Hat der Teilnehmer schon gespeicherte Ergebnisse, bekommt er bei einer Ummeldung keine
        # neue Nummer von selbst (Ergebnisse im Web werden über die Startnummer zugeordnet), nur einen Hinweis.
        self._hat_ergebnisse = hat_ergebnisse
        # Gespeicherte Ergebniszeile (get_ergebnis) für den Wortlaut der Rückfrage „Schon bewertet“ (Marco 23.12.2026).
        self._ergebnis_gespeichert = ergebnis
        self._im_web = im_web  # steuert web_hinweis und den Zusatz in _wechsel_mit_ergebnissen_pruefen
        # Funktionstest 16.12.2026 (F5): die übrigen Meldungen des Termins (ohne diese), damit
        # dieselbe Meldung eines Hundes nicht ohne Rückfrage ein zweites Mal entsteht.
        self._andere_meldungen = andere_meldungen or []
        self._keine_teilnahme = bool((vorhandener or {}).get("keine_teilnahme"))
        # Funktionstest 16.12.2026 (V3): bei einem Wechsel der Prüfung automatisch gesetzte Nummer.
        self._umgemeldete_nummer: int | None = None
        # Kürzel der im Termin angebotenen Prüfungen (leer/None: keine Rückfrage), Teil 2 Nr. 13.
        self._angebotene = angebotene or set()
        # Prüfungsdatum des Termins (JJJJ-MM-TT) als Bezug für die Zukunftsprüfung von
        # Geburtsdatum/Wurftag; fehlt oder ist es nicht lesbar, gilt das heutige Datum.
        self._stichtag = stichtag
        self._wurftag_gespeichert: str | None = None  # beim Bearbeiten: schon gespeicherter Wurftag (R10)
        self._stufe_gespeichert: int | None = None  # beim Bearbeiten: gespeicherte Leistungsklasse (PO 6.1)
        # Rückruf speichern(dialog), siehe _speichern_vor_dem_schliessen.
        self._speichern = speichern
        # Bereits vergebene Startnummern (beim Bearbeiten ohne die eigene) - für
        # die Dubletten-Prüfung beim Speichern.
        self._vergebene_nummern = vergebene_nummern or set()
        # Nur für die Warnmeldung bei doppelter Startnummer: wer hat sie schon (Name), damit
        # der Hinweis konkret wird statt nur "ist bereits vergeben" zu sagen.
        self._namen_je_startnummer = namen_je_startnummer or {}
        # UX-Test 02.10.2026, U1: Startnummern-Bereiche je Prüfung (db.startnummer_bereiche)
        # für den Vorschlag beim Entfernen des Hakens "steht noch nicht fest".
        self._bereiche = bereiche or {}
        # Vorschlag nur für Teilnehmer ohne eigene Nummer - eine vorhandene Nummer wird beim
        # Hin- und Herschalten des Hakens nicht durch einen Vorschlag ersetzt.
        self._ohne_eigene_nummer = vorhandener is None or vorhandener.get("startnummer") is None
        self._vorschlag_aktiv = False  # erst nach dem Aufbau, siehe Ende von __init__
        self._letzter_vorschlag: int | None = None

        # Zeilen „Gegenstand 2/3“ (R5) - vor dem Layout-Aufbau noch leer; die Auswahllisten
        # rufen _gegenstand_felder_aktualisieren schon in _felder_erstellen auf.
        self._gegenstand_zeilen: list[QWidget] = []
        self.klapp: dict[str, QPushButton] = {}  # Titel → Umschalter, siehe _klappbereich
        self._klapp_felder: dict[str, list[QWidget]] = {}
        self._klapp_formular: dict[str, QFormLayout] = {}
        self._felder_erstellen()
        self._layout_aufbauen()

        self._art_geaendert(self.art.currentText())
        if vorhandener:
            self._vorbelegung_uebernehmen(vorhandener)
            # Die Vorbelegung setzt auch die gespeicherte Zuordnung von Gegenstand 1 -
            # bei ED danach wieder fest auf die ED-Disziplin stellen.
            self._gegenstand_felder_aktualisieren()
        else:
            # UX-Test 02.10.2026, U1 (Marco): kein Startnummer-Vorschlag bei der Neuanlage -
            # Nummern werden gesammelt ("Fehlende Startnummern vergeben…") oder bewusst
            # einzeln vergeben.
            self.startnummer_unbekannt.setChecked(True)
            # UX-Test 03.11.2026, X12 (Marco: vorbelegen + markieren): mit der ersten im
            # Termin angebotenen Prüfung beginnen statt immer mit ED/1/Trümmerfeld.
            erste = next((p for p in ALLE_PRUEFUNGEN if p.kuerzel in self._angebotene), None)
            if anmeldung:
                self._person_und_hund_uebernehmen(vars(anmeldung.teilnehmer))
                self._wurftag_gespeichert = None  # anders als bei einer vorhandenen Meldung noch nie geprüft
                self._formular_gegenstaende_eintragen()
                self.art.setCurrentText("DK")  # zeigt alle gelesenen Gegenstände, solange die Prüfung offen ist
                erste = None
            if vorlage:
                self._person_und_hund_uebernehmen(vorlage)
                erste = self._weitere_disziplin_vorschlag(vorlage) or erste
            if erste is not None:
                self.art.setCurrentText(erste.art)
                self.stufe.setCurrentText(str(erste.stufe))
                if erste.disziplin:
                    self.disziplin.setCurrentText(erste.disziplin)
        self._laengen_begrenzen()

        # Stand beim Öffnen (X11: Bereichs-Rückfrage nur nach einer Änderung).
        self._gespeicherte_nummer_und_pruefung = (
            (vorhandener.get("startnummer"), self._gewaehlte_pruefung()) if vorhandener else None
        )
        self._gespeicherter_gegenstand_1 = self.gegenstand_1.text().strip() if vorhandener else None
        # F5: Prüfung und Hund beim Öffnen - beim Bearbeiten fragt die Doppel-Prüfung nur nach einer Änderung.
        self._gespeicherte_meldung = (
            (self._gewaehlte_pruefung(), self._hund_eingabe_merkmale()) if vorhandener else None
        )
        self._pruefung_auswahl_fuellen()
        for auswahl in (self.art, self.stufe, self.disziplin):
            auswahl.currentTextChanged.connect(self._pruefung_hinweis_aktualisieren)
            auswahl.currentTextChanged.connect(self._pruefung_auswahl_nachfuehren)
        self._pruefung_hinweis_aktualisieren()
        self._halter_sichtbarkeit_aktualisieren(self.halter_weicht_ab.isChecked())
        self._startnummer_verfuegbarkeit_aktualisieren(self.startnummer_unbekannt.isChecked())
        self._vorschlag_aktiv = True
        # Ändert sich danach die Prüfung, den (noch unveränderten) Vorschlag mitziehen.
        for auswahl in (self.art, self.stufe, self.disziplin):
            auswahl.currentTextChanged.connect(self._vorschlag_nachfuehren)
            auswahl.currentTextChanged.connect(self._nummer_fuer_neue_pruefung)
            auswahl.currentTextChanged.connect(self._web_hinweis_nachfuehren)
        for knopf in self.klapp.values():  # nichts Ausgefülltes verstecken
            knopf.setChecked(self._ausgefuellt(knopf) > 0)
        self._beim_oeffnen = self._eingaben()
        (self.pruefung_auswahl if self._pruefung_offen else self.nachname).setFocus()  # Teil 2 Nr. 6

    def _felder_erstellen(self) -> None:
        """Legt alle Eingabe-Widgets als Attribute an (noch ohne Layout/Vorbelegung -
        siehe _layout_aufbauen/_vorbelegung_uebernehmen)."""
        self._stammfelder_erstellen()
        self._pruefungsfelder_erstellen()
        self._halterfelder_erstellen()

    def _stammfelder_erstellen(self) -> None:
        """Hundeführer, Hund, Anschrift, Kontakt und Startnummer."""
        self.nachname = QLineEdit()
        self.vorname = QLineEdit()
        # Nutzerwunsch (21.09., Rückmeldung "Statistik/Jugendliche"): Geburtsdatum des
        # Hundeführers/der Hundeführerin, um Jugendliche (unter 18 Jahre am Prüfungstag)
        # in der Statistik-PDF gesondert auszuweisen (siehe db.ist_jugendlicher()).
        # Gleiche freie Text-Konvention wie die übrigen Datumsfelder im Projekt
        # (wurftag/tollwutimpfung_bis) statt eines QDateEdit-Widgets - im Projekt gibt es
        # bislang an keiner Stelle ein echtes Datumsauswahl-Widget als Vorbild.
        self.geburtsdatum = QLineEdit()
        self.geburtsdatum.setPlaceholderText("TT.MM.JJJJ")
        self.verein = QLineEdit()
        self.verband = QLineEdit()
        self.mitgliedsnummer = QLineEdit()
        self.zwingername = QLineEdit()
        self.rufname_hund = QLineEdit()
        self.geschlecht = QComboBox()
        # Codeprüfung 22.09., G4: leerer erster Eintrag, damit neue Teilnehmer ohne
        # Angabe starten statt still auf "Hündin" (siehe _GESCHLECHT_UNBEKANNT).
        self.geschlecht.addItems([_GESCHLECHT_UNBEKANNT, "Hündin", "Rüde"])
        self.schulterhoehe = QSpinBox()
        self.schulterhoehe.setRange(0, SCHULTERHOEHE_MAX)
        self.chip_nr = QLineEdit()
        self.chip_nr.setPlaceholderText("15 Ziffern")
        self.chip_hinweis = QLabel("")
        self.chip_hinweis.setTextFormat(Qt.PlainText)
        self.chip_hinweis.setWordWrap(True)
        self.rasse = QLineEdit()
        self.wurftag = QLineEdit()
        self.wurftag.setPlaceholderText("TT.MM.JJJJ")
        self.tollwutimpfung_bis = QLineEdit()
        self.tollwutimpfung_bis.setPlaceholderText("TT.MM.JJJJ")
        self.impf_hinweis = QLabel("")
        self.impf_hinweis.setTextFormat(Qt.PlainText)
        self.impf_hinweis.setWordWrap(True)
        self.strasse = QLineEdit()
        self.hausnummer = QLineEdit()
        self.plz = QLineEdit()
        self.ort = QLineEdit()
        self.email = QLineEdit()
        self.telefon = QLineEdit()
        self.startnummer = QSpinBox()
        self.startnummer.setRange(1, 999)
        # Nutzerwunsch (20.09., Anmerkung zum Programm): "Vergabe der Startnummern als
        # Pflichtfeld finde ich hier noch nicht so gut, ich weiß ggf. nicht was alles an
        # Meldungen kommt" - die Startnummer kann jetzt offen gelassen werden (startnummer
        # bleibt dann NULL, wie von db.py ohnehin schon unterstützt) und später nachgetragen
        # werden.
        self.startnummer_unbekannt = QCheckBox("Startnummer steht noch nicht fest")
        self.startnummer_unbekannt.toggled.connect(self._startnummer_verfuegbarkeit_aktualisieren)
        # Funktionstest 16.12.2026 (V3): sagt, dass beim Wechsel der Prüfung eine neue Nummer gesetzt wurde.
        self.startnummer_hinweis = QLabel("")
        self.startnummer_hinweis.setTextFormat(Qt.PlainText)
        self.startnummer_hinweis.setWordWrap(True)
        self.web_hinweis = QLabel("")  # Marco 23.12.2026, siehe _web_hinweis_nachfuehren
        self.web_hinweis.setTextFormat(Qt.PlainText)
        self.web_hinweis.setWordWrap(True)

    def _pruefungsfelder_erstellen(self) -> None:
        """Prüfung, Art/Leistungsklasse/Disziplin, Gegenstände und Bezahlt."""
        # UX-Test 2026-11, T5 (Marco 04.11.2026, ersetzt R2): eine Auswahl „Prüfung“ mit den im
        # Termin angebotenen Prüfungen in der Schreibweise des Anmeldeformulars. Art/LK/Disziplin
        # bleiben die Grundlage; sichtbar nur über „andere Prüfung …“ bzw. ohne Angebot.
        self.pruefung_auswahl = QComboBox()

        self.art = QComboBox()
        self.art.addItems(["ED", "DK"])
        self.art.currentTextChanged.connect(self._art_geaendert)

        self.stufe = QComboBox()
        self.stufe.addItems(["1", "2", "3"])

        self.disziplin = QComboBox()
        self.disziplin.addItems(ALLE_DISZIPLINEN)
        self.disziplin.currentTextChanged.connect(self._gegenstand_felder_aktualisieren)

        # Je Gegenstand ein Freitextfeld PLUS eine Zuordnung, für welche Disziplin er
        # gesucht wird ("frei" = keiner bestimmten Disziplin zugeordnet - bewusst OHNE
        # Vorbelegung auf eine der drei Disziplinen, siehe _gegenstand_zeile unten).
        self.gegenstand_1 = QLineEdit()
        self.gegenstand_2 = QLineEdit()
        self.gegenstand_3 = QLineEdit()
        self.gegenstand_1_disziplin = QComboBox()
        self.gegenstand_2_disziplin = QComboBox()
        self.gegenstand_3_disziplin = QComboBox()
        for zuordnung in (self.gegenstand_1_disziplin, self.gegenstand_2_disziplin, self.gegenstand_3_disziplin):
            zuordnung.addItem(_GEGENSTAND_ZUORDNUNG_FREI)
            zuordnung.addItems(ALLE_DISZIPLINEN)
            # Rückmeldung 10.11.2026: eine schon vergebene Disziplin ist bei den anderen
            # Gegenständen ausgegraut und nicht wählbar.
            zuordnung.currentTextChanged.connect(self._vergebene_disziplinen_sperren)

        # UX-Test 03.11.2026, X12: Klartext, welche Prüfung Art/LK/Disziplin ergeben und ob der
        # Termin sie anbietet; X4: warum Gegenstand 2/3 bei ED fehlen (seit R5 ausgeblendet).
        self.pruefung_hinweis = QLabel("")
        self.pruefung_hinweis.setTextFormat(Qt.PlainText)
        self.pruefung_hinweis.setWordWrap(True)
        self.gegenstand_hinweis = QLabel("Bei einer Einzeldisziplin gibt es nur einen Gegenstand.")
        self.gegenstand_hinweis.setTextFormat(Qt.PlainText)
        self.gegenstand_hinweis.setWordWrap(True)

        self.bezahlt = QCheckBox("Prüfungsgebühr bezahlt")

    def _halterfelder_erstellen(self) -> None:
        """Felder des abweichenden Halters."""
        # Nutzerwunsch (20.09., Anmerkung zum Programm): Halter (Hundeeigentümer) und
        # Hundeführer (der/die oben mit Nachname/Vorname erfasste Person) können laut
        # Meldeformular abweichen - auf dem Formular ein eigener Abschnitt "falls
        # abweichend von Teilnehmer". Deshalb hier bewusst NUR bei Bedarf sichtbar (per
        # Checkbox), statt für jeden Teilnehmer 9 zusätzliche, meist leere Felder
        # anzuzeigen - im Normalfall (Halter = Hundeführer) bleibt der komplette Block
        # verborgen und alle halter_*-Felder in der Datenbank NULL.
        self.halter_weicht_ab = QCheckBox("Halter weicht vom Hundeführer ab")
        self.halter_weicht_ab.toggled.connect(self._halter_sichtbarkeit_aktualisieren)
        self.halter_vorname = QLineEdit()
        self.halter_nachname = QLineEdit()
        self.halter_strasse = QLineEdit()
        self.halter_hausnummer = QLineEdit()
        self.halter_plz = QLineEdit()
        self.halter_ort = QLineEdit()
        self.halter_mitgliedsverein = QLineEdit()
        self.halter_mitgliedsnummer = QLineEdit()
        self.halter_lu_nr = QLineEdit()

    def _laengen_begrenzen(self) -> None:
        """Sicherheitskorrektur I-5: dieselben Obergrenzen wie beim Import (db.FELD_LAENGEN). Erst
        nach der Vorbelegung gesetzt, und ein Feld mit einem schon vorhandenen, längeren Altwert
        bleibt unbegrenzt: QLineEdit.setMaxLength würde den Wert sonst still kürzen."""
        for feld, hoechstens in FELD_LAENGEN.items():
            eingabe = getattr(self, feld, None)
            if isinstance(eingabe, QLineEdit) and len(eingabe.text()) <= hoechstens:
                eingabe.setMaxLength(hoechstens)
                LaengenHinweis(eingabe)

    def _layout_aufbauen(self) -> None:
        """Ordnet die in _felder_erstellen angelegten Widgets in Formularen/Gruppen an und
        setzt das Dialog-Layout (Gesamtinhalt scrollbar, siehe Kommentare unten)."""
        # Namen für Bildschirmleser: diese Felder stehen in Zeilen ohne eigenes Beschriftungsfeld
        # (Startnummer neben der Checkbox, Gegenstand neben der Zuordnung).
        zugaengliche_namen_setzen(self, {
            "startnummer": "Startnummer",
            "gegenstand_1": "Gegenstand 1", "gegenstand_1_disziplin": "Gegenstand 1 gesucht in Disziplin",
            "gegenstand_2": "Gegenstand 2", "gegenstand_2_disziplin": "Gegenstand 2 gesucht in Disziplin",
            "gegenstand_3": "Gegenstand 3", "gegenstand_3_disziplin": "Gegenstand 3 gesucht in Disziplin",
        })
        # Zwei Spalten nebeneinander statt einer langen Liste untereinander - bei allen
        # Feldern (inkl. der neuen Verwaltungs-/Kontaktfelder) ging das Fenster sonst in
        # der Höhe über den Bildschirm hinaus, ohne dass sich der Dialog scrollen ließ.
        # Links: Angaben zu Hundeführer/Verein/Anschrift/Kontakt (der/die Meldende).
        # Rechts: Angaben zu Hund und Prüfungsmeldung. Siehe auch Mockup-Absprache mit
        # Marco. Ein möglicher abweichender Halter bekommt einen eigenen, dritten Block
        # darunter (siehe _gruppe_halter_aufbauen) statt hier mit hineinzumischen.
        gruppe_links = self._gruppe_hundefuehrer()
        gruppe_rechts = self._gruppe_hund_pruefung()

        # CI-Fund (21.09., echter Nutzertest): OHNE Stretch-Faktoren bekommt die linke
        # Spalte (weniger/kürzere Pflichtfelder) von QHBoxLayout viel zu wenig Platz
        # zugeteilt, sobald die rechte Spalte (mehr/breitere Felder wie das Datumsfeld
        # "Tollwutimpfung gültig bis") ihren natürlichen Platzbedarf einfordert - die
        # Eingabefelder links liefen dadurch sichtbar ab ("uver" statt "Bruver"). Mit
        # gleichem Stretch-Faktor (1:1) bekommen beide Spalten unabhängig von ihrem
        # jeweiligen Inhalt die Hälfte der verfügbaren Breite.
        # UX-Test 02.10.2026, U3: trotz 1:1-Aufteilung blieben die linken Felder bei der
        # alten Startgröße nur ~45 px breit ("uster" statt "Muster"), weil die rechte
        # Spalte ihren Mindestplatz zuerst bekommt. Mindestbreite für die Textfelder links -
        # notfalls scrollt der Dialog waagerecht, statt Eingaben abzuschneiden.
        for feld in gruppe_links.findChildren(QLineEdit):
            feld.setMinimumWidth(_MINDESTBREITE_TEXTFELD)
        self._spalten = QBoxLayout(QBoxLayout.LeftToRight)
        self._spalten.addWidget(gruppe_links, 1)
        self._spalten.addWidget(gruppe_rechts, 1)
        self._gruppen = (gruppe_links, gruppe_rechts)

        self._gruppe_halter_aufbauen()

        self.buttons = buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        speichern_btn = buttons.button(QDialogButtonBox.Ok)
        speichern_btn.setText("Speichern")
        als_hauptknopf(speichern_btn)
        speichern_btn.setDefault(True)
        buttons.accepted.connect(self._pruefen_und_akzeptieren)
        buttons.rejected.connect(self._abbrechen)
        # Marco 24.12.2026 (Frage 21): Strg+S wirkt wie ein Klick auf „Speichern“, auch aus einem Feld heraus.
        speichern_btn.setToolTip("Tastenkürzel: Strg+S")
        self._speichern_kuerzel = QShortcut(QKeySequence.Save, self)
        self._speichern_kuerzel.setAutoRepeat(False)
        self._speichern_kuerzel.activated.connect(self._speichern_klicken)
        if self._mit_naechstem:
            self.naechster_btn = buttons.addButton("Speichern und nächster", QDialogButtonBox.ActionRole)
            self.naechster_btn.setToolTip("Speichert und öffnet gleich ein leeres Fenster für den nächsten Teilnehmer")
            self.naechster_btn.clicked.connect(self._speichern_und_naechster)
        # Bei Schrift „Sehr groß“ passen Text und Knöpfe nicht nebeneinander, deshalb eine eigene Zeile.
        self.fuss_label = UmbruchLabel(" · ".join(filter(None, (self._zuletzt, "* Pflichtangabe"))), name="leise")

        # CI-Fund (21.09., echter Nutzertest): mit aufgeklapptem Halter-Block (siehe
        # gruppe_halter oben) reichte die feste Startgröße nicht mehr aus - der Block war
        # nicht komplett einsehbar und OK/Abbrechen lagen außerhalb des Bildschirms, ohne
        # Möglichkeit zu scrollen. Deshalb jetzt der komplette Formularinhalt (beide Spalten
        # + Halter-Block) in einem QScrollArea (Muster wie bereits in TerminZeitplanTab
        # verwendet) - nur OK/Abbrechen bleiben fest am unteren Rand, immer erreichbar,
        # unabhängig von Fenstergröße oder aufgeklapptem Halter-Block.
        inhalt_layout = QVBoxLayout()
        inhalt_layout.addLayout(self._spalten)
        inhalt_layout.addWidget(self.halter_weicht_ab)
        inhalt_layout.addWidget(self.gruppe_halter)
        inhalt_layout.addStretch()
        inhalt_container = QWidget()
        inhalt_container.setLayout(inhalt_layout)

        inhalt_scroll = _scrollflaeche(inhalt_container)

        layout = QVBoxLayout(self)
        layout.addWidget(inhalt_scroll, 1)
        layout.addWidget(self.fuss_label)
        layout.addWidget(buttons)
        self._inhalt_scroll = inhalt_scroll
        enter_loest_knopf_aus(self)  # „Speichern“ bleibt der einzige dunkle Knopf, Enter auf einem Umschalter klappt um

        # Bewusst gewählte Startgröße statt automatischer (zu hoher) Größe durch die vielen
        # Felder, bei großer Schrift mindestens so breit wie das Formular (Nachtest 2, N2) -
        # passt dadurch auch auf kleinere Bildschirme (der Inhalt scrollt bei Bedarf, siehe
        # oben, statt abgeschnitten zu werden). Der Dialog bleibt frei in der Größe änderbar
        # UND auch maximierbar (CI-Fund 21.09.: QDialog zeigt standardmäßig keinen
        # Maximieren-Button, obwohl der Nutzer bei vielen Feldern/aufgeklapptem Halter-Block
        # mehr Platz braucht als die Startgröße bietet).
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint)
        # UX-Test 02.10.2026, U3: größere Startgröße (vorher 780x640), begrenzt auf den
        # verfügbaren Bildschirm, damit OK/Abbrechen auch auf kleinen Laptops sichtbar bleiben.
        _groesse_auf_bildschirm_begrenzen(self, *_TEILNEHMER_DIALOG_GROESSE, inhalt=inhalt_container)

    def _klappbereich(self, formular: QFormLayout, titel: str, zeilen) -> None:
        """Seltener gebrauchte Zeilen hinter einem Umschalter im selben Formular (Entwurf 12/2026). Zugeklappt nennt
        er, wie viele davon ausgefüllt sind."""
        knopf = link_knopf(titel)
        knopf.setCheckable(True)
        links = QHBoxLayout()
        links.addWidget(knopf)
        links.addStretch()
        formular.addRow(links)
        for beschriftung, feld in zeilen:
            formular.addRow(beschriftung, feld)
        self.klapp[titel] = knopf
        self._klapp_felder[titel] = [feld for _beschriftung, feld in zeilen]
        self._klapp_formular[titel] = formular
        self._klappbereiche_zeigen()
        # Methoden statt Lambdas: Ein Lambda mit `self` hielte das geschlossene Fenster im Speicher.
        knopf.toggled.connect(self._umgeklappt)

    def _klappbereiche_zeigen(self) -> None:
        """Zeilen, Pfeil und Beschriftung jedes Klappbereichs passend zu seinem Umschalter."""
        for titel, knopf in self.klapp.items():
            offen = knopf.isChecked()
            for feld in self._klapp_felder[titel]:
                self._klapp_formular[titel].setRowVisible(feld, offen)
            symbol_setzen(knopf, "chevron-down" if offen else "chevron-right")
            anzahl = self._ausgefuellt(knopf)
            knopf.setText(titel if offen or not anzahl else f"{titel} ({anzahl} ausgefüllt)")

    def _umgeklappt(self) -> None:
        self._klappbereiche_zeigen()
        # Erst nach dem Neuberechnen: Ein neuer senkrechter Rollbalken nimmt den Spalten Breite.
        QTimer.singleShot(0, self, self._spalten_anordnen)

    def _ausgefuellt(self, knopf: QPushButton) -> int:
        """Anzahl der ausgefüllten Felder im Klappbereich dieses Umschalters."""
        titel = next(t for t, k in self.klapp.items() if k is knopf)
        leer = ("", 0, _GESCHLECHT_UNBEKANNT)
        return sum(_wert(feld) not in leer for feld in self._klapp_felder[titel])

    def _zum_feld(self, feld: QWidget) -> None:
        """Bringt ein beanstandetes Feld in den Blick: Klappbereich auf, hinrollen, Fokus."""
        for titel, felder in self._klapp_felder.items():
            if feld in felder:
                self.klapp[titel].setChecked(True)
        feld.setFocus()
        # Ein gerade aufgeklapptes Feld hat seinen Platz erst, wenn das Layout neu berechnet ist.
        QTimer.singleShot(0, self, lambda: self._inhalt_scroll.ensureWidgetVisible(feld))

    def _zur_pruefung(self, feld: QWidget) -> None:
        """Wie _zum_feld für Art oder LK. Mit angebotenen Prüfungen sind sie meist ausgeblendet, dann zur Auswahl
        „Prüfung“ - auf einem unsichtbaren Feld käme Getipptes nirgends an (UX-Test 25.12.2026)."""
        self._zum_feld(feld if feld.isVisible() else self.pruefung_auswahl)

    def _gruppe_hundefuehrer(self) -> QGroupBox:
        """Linke Spalte: Hundeführer und Kontakt."""
        form_links = QFormLayout()
        form_links.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form_links.addRow("Nachname*", self.nachname)
        form_links.addRow("Vorname*", self.vorname)
        form_links.addRow("Verein", self.verein)
        form_links.addRow("Telefonnummer", self.telefon)
        form_links.addRow("E-Mail", self.email)
        self._klappbereich(form_links, "Anschrift, Geburtsdatum, Mitgliedsnummer", (
            ("Straße", self.strasse), ("Hausnummer", self.hausnummer), ("PLZ", self.plz), ("Ort", self.ort),
            ("Geburtsdatum (TT.MM.JJJJ)", self.geburtsdatum), ("Mitgliedsnummer", self.mitgliedsnummer),
            ("Verband", self.verband)))

        gruppe_links = QGroupBox("Hundeführer && Kontakt")
        gruppe_links.setLayout(form_links)
        return gruppe_links

    def _gruppe_hund_pruefung(self) -> QGroupBox:
        """Rechte Spalte: Hund und Prüfungsmeldung (setzt _gegenstand_zeilen und _form_rechts)."""
        form_rechts = QFormLayout()
        form_rechts.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form_rechts.addRow("Rufname Hund*", self.rufname_hund)
        form_rechts.addRow("Chip-Nr.", self.chip_nr)
        form_rechts.addRow("", self.chip_hinweis)
        self._form_rechts = form_rechts
        self.chip_nr.textChanged.connect(self._chip_hinweis_nachfuehren)
        self._chip_hinweis_nachfuehren("")
        form_rechts.addRow("Prüfung*", self.pruefung_auswahl)
        form_rechts.addRow("Art*", self.art)
        form_rechts.addRow("Leistungsklasse*", self.stufe)
        form_rechts.addRow("Disziplin (nur bei ED)", self.disziplin)
        form_rechts.addRow("", self.pruefung_hinweis)
        # Hinweise stehen unter den Prüfungsfeldern, sonst rückt das gerade bediente Feld weg (Verifikation 23.12.2026).
        form_rechts.addRow("", self.web_hinweis)
        form_rechts.setRowVisible(self.web_hinweis, False)
        form_rechts.addRow("Startnummer", _startnummer_zeile(self.startnummer, self.startnummer_unbekannt))
        form_rechts.addRow("", self.startnummer_hinweis)
        form_rechts.setRowVisible(self.startnummer_hinweis, False)
        form_rechts.addRow("Tollwutimpfung gültig bis (TT.MM.JJJJ)", self.tollwutimpfung_bis)
        form_rechts.addRow("", self.impf_hinweis)
        self.tollwutimpfung_bis.textChanged.connect(self._impf_hinweis_nachfuehren)
        self._impf_hinweis_nachfuehren("")
        form_rechts.addRow("Gegenstand 1", _gegenstand_zeile(self.gegenstand_1, self.gegenstand_1_disziplin))
        form_rechts.addRow("", self.gegenstand_hinweis)
        # Marcos Entscheidung R5 (UX-Test 03.11.2026, X4): bei ED ausgeblendet statt nur gesperrt.
        self._gegenstand_zeilen = [
            _gegenstand_zeile(self.gegenstand_2, self.gegenstand_2_disziplin),
            _gegenstand_zeile(self.gegenstand_3, self.gegenstand_3_disziplin),
        ]
        form_rechts.addRow("Gegenstand 2", self._gegenstand_zeilen[0])
        form_rechts.addRow("Gegenstand 3", self._gegenstand_zeilen[1])
        self._klappbereich(form_rechts, "Rasse, Zwingername, Geschlecht, Wurftag, Größe", (
            ("Rasse", self.rasse), ("Zwingername", self.zwingername), ("Geschlecht", self.geschlecht),
            ("Wurftag (TT.MM.JJJJ)", self.wurftag), ("Widerristhöhe (cm)", self.schulterhoehe)))
        form_rechts.addRow("", self.bezahlt)

        gruppe_rechts = QGroupBox("Hund && Prüfung")
        gruppe_rechts.setLayout(form_rechts)
        return gruppe_rechts

    def _chip_hinweis_nachfuehren(self, text: str) -> None:
        """Marco 24.12.2026 (Frage 71): nur ein Hinweis, keine Sperre. Schon beim Tippen, damit beim Verlassen des Felds
        nichts verrutscht, was gerade angeklickt wird."""
        ziffern = chip_ziffern_falsch(text)
        self.chip_hinweis.setText(f"{ziffern} statt 15 Ziffern, bitte prüfen" if ziffern else "")
        self.chip_hinweis.setStyleSheet(f"color: {_farbe('warnung').name()};")
        self._form_rechts.setRowVisible(self.chip_hinweis, bool(ziffern))

    def _impf_hinweis_nachfuehren(self, text: str) -> None:
        """UX-Test 24.12.2026: Eine am Prüfungstag abgelaufene Tollwutimpfung wurde erst in der Übersicht für die
        Prüfungsleitung rot. Dieselbe Prüfung wie dort; ein fehlendes oder halb getipptes Datum meldet das Feld nicht."""
        abgelaufen = datum_oder_none(text) is not None and pdf_export.impfung_hervorheben(text, self._stichtag)
        tag = lies_pruefungsdatum(self._stichtag)
        self.impf_hinweis.setText(f"Am Prüfungstag ({tag:%d.%m.%Y}) abgelaufen, bitte prüfen" if abgelaufen else "")
        self.impf_hinweis.setStyleSheet(f"color: {_farbe('warnung').name()};")
        self._form_rechts.setRowVisible(self.impf_hinweis, abgelaufen)

    def _gruppe_halter_aufbauen(self) -> None:
        """Dritter Block: abweichender Halter (setzt gruppe_halter, anfangs ausgeblendet)."""
        form_halter = QFormLayout()
        form_halter.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form_halter.addRow("Vorname", self.halter_vorname)
        form_halter.addRow("Name", self.halter_nachname)
        form_halter.addRow("Straße", self.halter_strasse)
        form_halter.addRow("Hausnummer", self.halter_hausnummer)
        form_halter.addRow("PLZ", self.halter_plz)
        form_halter.addRow("Ort", self.halter_ort)
        form_halter.addRow("Mitgliedsverein", self.halter_mitgliedsverein)
        form_halter.addRow("Mitgl.-Nr.", self.halter_mitgliedsnummer)
        form_halter.addRow("LU-Nr.", self.halter_lu_nr)

        self.gruppe_halter = QGroupBox("Halter (falls abweichend vom Hundeführer)")
        self.gruppe_halter.setLayout(form_halter)
        self.gruppe_halter.setVisible(False)  # nur bei Bedarf eingeblendet, siehe _layout_aufbauen

    def _weitere_disziplin_vorschlag(self, vorlage: dict):
        """A4: die Einzeldisziplin, die für die weitere Meldung vorgewählt wird - die erste (in der Reihenfolge des
        Formulars) angebotene, deren Disziplin der Hund noch nicht läuft, bevorzugt in der LK der Vorlage; None,
        wenn keine passt (dann gilt die erste angebotene Prüfung)."""
        belegt = {t.get("disziplin") for t in self._andere_meldungen if gleicher_hund(vorlage, t)}
        belegt.add(vorlage.get("disziplin"))
        frei = [p for p in ALLE_PRUEFUNGEN if p.art == "ED" and p.disziplin not in belegt
                and (not self._angebotene or p.kuerzel in self._angebotene)]
        return next((p for p in frei if p.stufe == vorlage.get("stufe")), frei[0] if frei else None)

    def _person_und_hund_uebernehmen(self, vorlage: dict) -> None:
        """A4: Personen-, Hunde- und Halterdaten einer vorhandenen Meldung in die Felder (ohne Prüfung, Startnummer,
        Gegenstände und Bezahlt)."""
        for feld, spalte in (
            (self.nachname, "nachname"), (self.vorname, "vorname"), (self.verein, "verein"),
            (self.verband, "verband"), (self.mitgliedsnummer, "mitgliedsnummer"), (self.strasse, "strasse"),
            (self.hausnummer, "hausnummer"), (self.plz, "plz"), (self.ort, "ort"), (self.email, "email"),
            (self.telefon, "telefon"), (self.zwingername, "zwingername"), (self.rufname_hund, "rufname_hund"),
            (self.chip_nr, "chip_nr"), (self.rasse, "rasse"),
            (self.halter_vorname, "halter_vorname"), (self.halter_nachname, "halter_nachname"),
            (self.halter_strasse, "halter_strasse"), (self.halter_hausnummer, "halter_hausnummer"),
            (self.halter_plz, "halter_plz"), (self.halter_ort, "halter_ort"),
            (self.halter_mitgliedsverein, "halter_mitgliedsverein"),
            (self.halter_mitgliedsnummer, "halter_mitgliedsnummer"), (self.halter_lu_nr, "halter_lu_nr"),
        ):
            feld.setText(vorlage.get(spalte) or "")
        for feld, spalte in ((self.geburtsdatum, "geburtsdatum"), (self.wurftag, "wurftag"),
                             (self.tollwutimpfung_bis, "tollwutimpfung_bis")):
            feld.setText(datum_anzeige(vorlage.get(spalte)))
        self.geschlecht.setCurrentText(vorlage.get("geschlecht") or _GESCHLECHT_UNBEKANNT)
        self.schulterhoehe.setValue(vorlage.get("schulterhoehe_cm") or 0)
        self.halter_weicht_ab.setChecked(any(vorlage.get(s) for s in (
            "halter_vorname", "halter_nachname", "halter_strasse", "halter_hausnummer", "halter_plz", "halter_ort",
            "halter_mitgliedsverein", "halter_mitgliedsnummer", "halter_lu_nr")))
        # Der Wurftag ist schon bei der ersten Meldung geprüft (R10): nicht noch einmal „Hund zu jung“ fragen.
        self._wurftag_gespeichert = vorlage.get("wurftag")

    def _vorbelegung_uebernehmen(self, vorhandener: dict) -> None:
        """Übernimmt beim Bearbeiten eines vorhandenen Teilnehmers dessen Werte in die
        zuvor per _felder_erstellen angelegten Eingabefelder."""
        self.nachname.setText(vorhandener["nachname"])
        self.vorname.setText(vorhandener["vorname"])
        self.geburtsdatum.setText(datum_anzeige(vorhandener["geburtsdatum"]))
        self.verein.setText(vorhandener["verein"] or "")
        self.verband.setText(vorhandener["verband"] or "")
        self.mitgliedsnummer.setText(vorhandener["mitgliedsnummer"] or "")
        self.strasse.setText(vorhandener["strasse"] or "")
        self.hausnummer.setText(vorhandener["hausnummer"] or "")
        self.plz.setText(vorhandener["plz"] or "")
        self.ort.setText(vorhandener["ort"] or "")
        self.email.setText(vorhandener["email"] or "")
        self.telefon.setText(vorhandener["telefon"] or "")
        self.zwingername.setText(vorhandener["zwingername"] or "")
        self.rufname_hund.setText(vorhandener["rufname_hund"])
        # Codeprüfung 22.09., G4: geschlecht NULL bleibt bewusst auf "–" stehen.
        self.geschlecht.setCurrentText(vorhandener["geschlecht"] or _GESCHLECHT_UNBEKANNT)
        self.schulterhoehe.setValue(vorhandener["schulterhoehe_cm"] or 0)
        self.chip_nr.setText(vorhandener["chip_nr"] or "")
        self.rasse.setText(vorhandener["rasse"] or "")
        self.wurftag.setText(datum_anzeige(vorhandener["wurftag"]))
        self._wurftag_gespeichert = vorhandener["wurftag"]
        self.tollwutimpfung_bis.setText(datum_anzeige(vorhandener["tollwutimpfung_bis"]))
        if vorhandener["startnummer"] is not None:
            self.startnummer.setValue(vorhandener["startnummer"])
        else:
            self.startnummer_unbekannt.setChecked(True)
        self.art.setCurrentText(vorhandener["art"])
        self.stufe.setCurrentText(str(vorhandener["stufe"]))
        self._stufe_gespeichert = vorhandener["stufe"]
        if vorhandener["disziplin"]:
            self.disziplin.setCurrentText(vorhandener["disziplin"])
        self.gegenstand_1.setText(vorhandener["gegenstand_1"] or "")
        self.gegenstand_2.setText(vorhandener["gegenstand_2"] or "")
        self.gegenstand_3.setText(vorhandener["gegenstand_3"] or "")
        # Altdaten bei ED (Abstimmung 23.09.: ED hat nur Gegenstand 1): Steht der einzige
        # Gegenstand in Feld 2 oder 3, ihn nach Feld 1 holen, statt ihn in einem
        # (seit R5 ausgeblendeten) Feld zu verstecken.
        if vorhandener["art"] == "ED" and not self.gegenstand_1.text():
            for feld in (self.gegenstand_2, self.gegenstand_3):
                if feld.text():
                    self.gegenstand_1.setText(feld.text())
                    feld.clear()
                    break
        self.gegenstand_1_disziplin.setCurrentText(vorhandener["gegenstand_1_disziplin"] or _GEGENSTAND_ZUORDNUNG_FREI)
        self.gegenstand_2_disziplin.setCurrentText(vorhandener["gegenstand_2_disziplin"] or _GEGENSTAND_ZUORDNUNG_FREI)
        self.gegenstand_3_disziplin.setCurrentText(vorhandener["gegenstand_3_disziplin"] or _GEGENSTAND_ZUORDNUNG_FREI)
        self.bezahlt.setChecked(bool(vorhandener["bezahlt"]))
        # Ein Halter-Datensatz gilt als "abweichend" hinterlegt, sobald mindestens
        # eines der halter_*-Felder gesetzt ist - dann Block gleich aufklappen, statt
        # bereits erfasste Angaben hinter der Checkbox zu verstecken.
        halter_felder = {
            "halter_vorname": self.halter_vorname, "halter_nachname": self.halter_nachname,
            "halter_strasse": self.halter_strasse, "halter_hausnummer": self.halter_hausnummer,
            "halter_plz": self.halter_plz, "halter_ort": self.halter_ort,
            "halter_mitgliedsverein": self.halter_mitgliedsverein,
            "halter_mitgliedsnummer": self.halter_mitgliedsnummer, "halter_lu_nr": self.halter_lu_nr,
        }
        for spalte, feld in halter_felder.items():
            feld.setText(vorhandener[spalte] or "")
        self.halter_weicht_ab.setChecked(any(vorhandener[spalte] for spalte in halter_felder))

    def _halter_sichtbarkeit_aktualisieren(self, abweichend: bool) -> None:
        self.gruppe_halter.setVisible(abweichend)

    def _startnummer_verfuegbarkeit_aktualisieren(self, unbekannt: bool) -> None:
        self.startnummer.setEnabled(not unbekannt)
        if not unbekannt and self._vorschlag_aktiv and self._ohne_eigene_nummer:
            self._letzter_vorschlag = self._startnummer_vorschlag()
            self.startnummer.setValue(self._letzter_vorschlag)

    def _vorschlag_nachfuehren(self, _text: str = "") -> None:
        """Neue Prüfung gewählt: Steht im Feld noch der zuletzt vorgeschlagene Wert (also
        nicht von Hand geändert), den Vorschlag für die neue Prüfung übernehmen."""
        if (
            not self.startnummer_unbekannt.isChecked() and self._ohne_eigene_nummer
            and self._letzter_vorschlag is not None and self.startnummer.value() == self._letzter_vorschlag
        ):
            self._letzter_vorschlag = self._startnummer_vorschlag()
            self.startnummer.setValue(self._letzter_vorschlag)

    def _startnummer_vorschlag(self) -> int:
        """Kleinste freie Nummer im Bereich der gewählten Prüfung (UX-Test U1, statt
        immer "1"); ohne Bereich bzw. bei vollem Bereich die kleinste freie insgesamt."""
        bereich = self._bereiche.get(self._gewaehlte_pruefung())
        if bereich is not None:
            frei = next((n for n in range(bereich[0], bereich[1] + 1) if n not in self._vergebene_nummern), None)
            if frei is not None:
                return frei
        n = 1
        while n in self._vergebene_nummern:
            n += 1
        return n

    def _nummer_fuer_neue_pruefung(self, _text: str = "") -> None:
        """Funktionstest 16.12.2026 (V3): Beim Bearbeiten bekommt ein Teilnehmer, der in eine andere Prüfung wechselt
        (Ummeldung), die kleinste freie Nummer im Bereich der neuen Prüfung, wenn seine bisherige Nummer dort nicht
        hineinpasst - statt der Rückfrage „Startnummer außerhalb des Bereichs“. Nur solange im Feld noch die
        gespeicherte bzw. zuletzt so gesetzte Nummer steht; zurück in der alten Prüfung gilt wieder die alte Nummer.
        Ohne Bereich oder bei vollem Bereich bleibt die Nummer (dann fragt die Bereichs-Prüfung wie bisher)."""
        if self._gespeicherte_nummer_und_pruefung is None:
            return
        alte_nummer, alte_pruefung = self._gespeicherte_nummer_und_pruefung
        if (alte_nummer is None or self.startnummer_unbekannt.isChecked()
                or self.startnummer.value() not in (alte_nummer, self._umgemeldete_nummer)):
            return
        kuerzel = self._gewaehlte_pruefung()
        bereich = self._bereiche.get(kuerzel)
        ausserhalb = (kuerzel != alte_pruefung and bereich is not None
                      and not bereich[0] <= alte_nummer <= bereich[1])
        neu = alte_nummer
        if ausserhalb and not self._hat_ergebnisse:
            neu = next((n for n in range(bereich[0], bereich[1] + 1) if n not in self._vergebene_nummern),
                       alte_nummer)
        self._umgemeldete_nummer = neu if neu != alte_nummer else None
        self.startnummer.setValue(neu)
        pruefung = pruefung_nach_kuerzel(kuerzel)
        name = pruefung.bezeichnung if pruefung else kuerzel
        if self._umgemeldete_nummer is not None:
            # UX-Test 12/2026 (B9e): „im Web veröffentlicht“ verstand niemand - gemeint ist die Ergebniserfassung
            # der Richter im Browser. Marco 23.12.2026: Die bisherige Nummer zu behalten reicht nicht, beim Holen
            # muss auch die Prüfung gleich sein. Ist der Termin sicher im Web, sagt das schon web_hinweis.
            hinweis = (f"Neue Startnummer {neu} aus dem Bereich {bereich[0]}–{bereich[1]} für „{name}“ "
                       f"(bisher {alte_nummer}).")
            if not self._im_web:
                hinweis += (" Nur falls die Richter schon im Browser Ergebnisse erfassen (Termin im Web "
                            f"veröffentlicht): {_WEB_REIHENFOLGE}")
        elif ausserhalb and self._hat_ergebnisse:
            hinweis = (f"Startnummer {alte_nummer} bleibt, weil schon Ergebnisse gespeichert sind; sie liegt "
                       f"außerhalb des Bereichs {bereich[0]}–{bereich[1]} für „{name}“.")
        else:
            hinweis = ""
        self.startnummer_hinweis.setText(hinweis)
        self._form_rechts.setRowVisible(self.startnummer_hinweis, bool(hinweis))

    def _web_hinweis_nachfuehren(self, _text: str = "") -> None:
        """Marco 23.12.2026: Steht der Termin im Web, sagt der Dialog bei jeder geänderten Prüfung, dass Ergebnisse
        von dort nur bei gleicher Prüfung übernommen werden - auch wenn in der Datei noch keine stehen."""
        gespeichert = self._gespeicherte_nummer_und_pruefung
        zeigen = self._im_web and gespeichert is not None and self._gewaehlte_pruefung() != gespeichert[1]
        self.web_hinweis.setText(f"{_WEB_NUR_GLEICHE_PRUEFUNG} Deshalb {_WEB_REIHENFOLGE}" if zeigen else "")
        self._form_rechts.setRowVisible(self.web_hinweis, zeigen)

    def _hund_eingabe_merkmale(self) -> dict:
        """Die Angaben, an denen gleicher_hund einen Hund erkennt (Hundeführer, Rufname, Kennzeichnung)."""
        return {
            "nachname": self.nachname.text().strip(), "vorname": self.vorname.text().strip(),
            "rufname_hund": self.rufname_hund.text().strip(), "chip_nr": self.chip_nr.text().strip(),
        }

    def _art_geaendert(self, art: str) -> None:
        # Disziplin ist nur bei Einzeldisziplin (ED) relevant/erlaubt
        self.disziplin.setEnabled(art == "ED")
        self._gegenstand_felder_aktualisieren()

    def _vergebene_disziplinen_sperren(self, *_args) -> None:
        """Eine Disziplin, die bei einem Gegenstand gewählt ist, ist in den Auswahlen der
        anderen beiden Gegenstände ausgegraut und nicht wählbar ("frei" bleibt immer
        wählbar). Bei ED (nur ein Gegenstand, feste Zuordnung) gibt es nichts zu sperren.
        Die Prüfung "doppelt vergeben" beim Speichern bleibt als Sicherung bestehen."""
        combos = (self.gegenstand_1_disziplin, self.gegenstand_2_disziplin, self.gegenstand_3_disziplin)
        ist_ed = self.art.currentText() == "ED"
        for combo in combos:
            vergeben = set() if ist_ed else {
                andere.currentText() for andere in combos
                if andere is not combo and andere.currentText() != _GEGENSTAND_ZUORDNUNG_FREI
            }
            modell = combo.model()
            gesperrt_farbe = QBrush(_farbe("TEXT_DISABLED"))
            kursiv = QFont(combo.font())
            kursiv.setItalic(True)
            for index in range(combo.count()):
                item = modell.item(index)
                if item is None:
                    continue
                frei = combo.itemText(index) not in vergeben
                item.setEnabled(frei)
                # Mit dem Stylesheet zeichnet Qt gesperrte Einträge der Auswahlliste nicht
                # von selbst abgesetzt (Marco 10.11.2026): Farbe, Kursivschrift und Hinweis.
                if frei:
                    item.setData(None, Qt.ForegroundRole)
                    item.setData(None, Qt.FontRole)
                    item.setToolTip("")
                else:
                    item.setForeground(gesperrt_farbe)
                    item.setFont(kursiv)
                    item.setToolTip("Schon bei einem anderen Gegenstand gewählt")

    def _gegenstand_felder_aktualisieren(self, *_args) -> None:
        """Abstimmung mit Marco (23.09.): ED hat nur eine Suchdisziplin und damit
        unabhängig von der Leistungsklasse genau einen Gegenstand. Bei ED ist daher nur
        Gegenstand 1 eingabebereit, sein "gesucht in" folgt fest der gewählten
        ED-Disziplin (automatische Zuordnung); Gegenstand 2/3 sind ausgeblendet (R5). Bei DK
        sind alle drei Felder samt Zuordnung frei wählbar."""
        ist_ed = self.art.currentText() == "ED"
        for widget in (
            self.gegenstand_2, self.gegenstand_2_disziplin,
            self.gegenstand_3, self.gegenstand_3_disziplin,
        ):
            widget.setEnabled(not ist_ed)
            # UX-Test 03.11.2026, X4: gesperrt ohne Erklärung - jetzt mit Grund.
            widget.setToolTip("Bei einer Einzeldisziplin gibt es nur einen Gegenstand." if ist_ed else "")
        self.gegenstand_hinweis.setVisible(ist_ed)
        # R5: Zeilen „Gegenstand 2/3“ samt Beschriftung bei ED ausblenden (vor dem Layout-Aufbau
        # gibt es sie noch nicht).
        for zeile in self._gegenstand_zeilen:
            self._form_rechts.setRowVisible(zeile, not ist_ed)
        self.gegenstand_1_disziplin.setEnabled(not ist_ed)
        if ist_ed:
            self.gegenstand_1_disziplin.setCurrentText(self.disziplin.currentText())
        elif getattr(self, "_gegenstand_1_fest_zugeordnet", False):
            # Wechsel ED -> DK: die nur automatisch gesetzte ED-Zuordnung nicht als
            # scheinbar bewusste DK-Zuordnung stehen lassen, sondern wieder auf "frei".
            self.gegenstand_1_disziplin.setCurrentText(_GEGENSTAND_ZUORDNUNG_FREI)
        self._gegenstand_1_fest_zugeordnet = ist_ed
        self._vergebene_disziplinen_sperren()

    def _pruefung_auswahl_fuellen(self) -> None:
        """T5: angebotene Prüfungen plus „andere Prüfung …“; ohne Angebot im Termin entfällt die
        Auswahl, und Art/LK/Disziplin stehen wie bisher da."""
        for p in ALLE_PRUEFUNGEN:
            if p.kuerzel in self._angebotene:
                self.pruefung_auswahl.addItem(p.bezeichnung, p.kuerzel)
        self.pruefung_auswahl.addItem(_ANDERE_PRUEFUNG, None)
        if self._pruefung_offen:
            self.pruefung_auswahl.insertItem(0, _PRUEFUNG_WAEHLEN, _PRUEFUNG_WAEHLEN)
            self.pruefung_auswahl.setCurrentIndex(0)
        self._form_rechts.setRowVisible(self.pruefung_auswahl, bool(self._angebotene))
        self._pruefung_auswahl_nachfuehren()
        # Beim Bearbeiten einer nicht angebotenen Prüfung steht gleich „andere Prüfung …“ da.
        self._pruefung_details_zeigen(not self._angebotene or self.pruefung_auswahl.currentData() is None)
        self.pruefung_auswahl.currentIndexChanged.connect(self._pruefung_auswahl_geaendert)

    def _pruefung_details_zeigen(self, sichtbar: bool) -> None:
        # Die Hinweiszeile nur zusammen mit Art/LK/Disziplin - sonst wiederholte sie die
        # Auswahl darüber (Verifikation B8).
        for feld in (self.art, self.stufe, self.disziplin, self.pruefung_hinweis):
            self._form_rechts.setRowVisible(feld, sichtbar)

    def _pruefung_auswahl_geaendert(self, _index: int) -> None:
        kuerzel = self.pruefung_auswahl.currentData()
        self._pruefung_offen = kuerzel == _PRUEFUNG_WAEHLEN
        if self._pruefung_offen:
            self._pruefung_details_zeigen(False)
            return
        pruefung = pruefung_nach_kuerzel(kuerzel) if kuerzel else None
        if pruefung is None:  # „andere Prüfung …“
            self._pruefung_details_zeigen(True)
            return
        self.art.setCurrentText(pruefung.art)
        self.stufe.setCurrentText(str(pruefung.stufe))
        if pruefung.disziplin:
            self.disziplin.setCurrentText(pruefung.disziplin)
        self._formular_gegenstaende_eintragen(pruefung.stufe)
        self._pruefung_details_zeigen(False)

    def _formular_gegenstaende_eintragen(self, stufe: int | None = None) -> None:
        """Die Gegenstände aus dem Block der LK `stufe` im Formular; ist der leer oder die Prüfung noch offen, aus dem
        ersten ausgefüllten Block. Von Hand Geändertes bleibt stehen."""
        block = self._formular_gegenstaende.get(stufe) or next(iter(self._formular_gegenstaende.values()), None)
        if block is None:
            return
        neu = [*block, "", "", ""][:3]
        for i, feld in enumerate((self.gegenstand_1, self.gegenstand_2, self.gegenstand_3)):
            if feld.text() == self._vorgeschlagene_gegenstaende[i]:
                feld.setText(neu[i])
        self._vorgeschlagene_gegenstaende = neu

    def _pruefung_auswahl_nachfuehren(self, *_args) -> None:
        """Art/LK/Disziplin geändert (auch von außen, z. B. Vorbelegung): die passende
        angebotene Prüfung bzw. „andere Prüfung …“ zeigen, ohne die Felder umzuschalten."""
        if self._pruefung_offen:
            return
        index = self.pruefung_auswahl.findData(self._gewaehlte_pruefung())
        if index < 0:
            index = self.pruefung_auswahl.count() - 1
            self._pruefung_details_zeigen(True)  # nicht angeboten: Felder sichtbar lassen
        if index != self.pruefung_auswahl.currentIndex():
            self.pruefung_auswahl.blockSignals(True)
            self.pruefung_auswahl.setCurrentIndex(index)
            self.pruefung_auswahl.blockSignals(False)

    def _gewaehlte_pruefung(self) -> str:
        art = self.art.currentText()
        return pruefungs_kuerzel(art, int(self.stufe.currentText()), self.disziplin.currentText() if art == "ED" else None)

    def _pruefung_hinweis_aktualisieren(self, *_args) -> None:
        """UX-Test 03.11.2026, X12: zeigt die gewählte Prüfung im Klartext und ob der Termin
        sie anbietet (ohne hinterlegtes Angebot nur den Namen)."""
        kuerzel = self._gewaehlte_pruefung()
        pruefung = pruefung_nach_kuerzel(kuerzel)
        name = pruefung.bezeichnung if pruefung else kuerzel
        if not self._angebotene:
            text, farbe = f"Prüfung: {name}", "gedaempft"
        elif kuerzel in self._angebotene:
            text, farbe = f"Prüfung: {name} – wird angeboten", "ok"
        else:
            text, farbe = f"Prüfung: {name} – in diesem Termin NICHT angeboten", "fehler"
        self.pruefung_hinweis.setText(text)
        self.pruefung_hinweis.setStyleSheet(f"color: {_farbe(farbe).name()};")

    # Die Prüfungen laufen der Reihe nach; jede liefert True, wenn der Dialog weitermachen
    # darf, und False, wenn sie ihn mit einer Meldung/Rückfrage offen gehalten hat.

    def _pflichtfelder_pruefen(self) -> bool:
        pflicht = ((self.nachname, "Nachname"), (self.vorname, "Vorname"), (self.rufname_hund, "Rufname Hund"))
        leer = [(feld, name) for feld, name in pflicht if not feld.text().strip()]
        if not leer:
            return True
        # UX-Test 03.11.2026, X15: nur die fehlenden Felder nennen.
        namen = [name for _feld, name in leer]
        text = (f"Bitte noch „{namen[0]}“ ausfüllen." if len(namen) == 1
                else "Bitte noch ausfüllen: " + ", ".join(f"„{n}“" for n in namen) + ".")
        QMessageBox.warning(self, "Fehlende Angaben", text)
        self._zum_feld(leer[0][0])
        return False

    def _pruefung_gewaehlt_pruefen(self) -> bool:
        if not self._pruefung_offen:
            return True
        QMessageBox.warning(self, "Fehlende Angaben", "Bitte noch die Prüfung wählen.")
        self._zum_feld(self.pruefung_auswahl)
        return False

    def _datumsfelder_pruefen(self) -> bool:
        # Codeprüfung 22.09. (M5): Datumsfelder prüfen, bevor ergebnis() sie umwandelt -
        # TT.MM.JJJJ und JJJJ-MM-TT sind erlaubt, alles andere bleibt im Dialog stehen.
        for bezeichnung, feld in (
            ("Geburtsdatum", self.geburtsdatum), ("Wurftag", self.wurftag),
            ("Tollwutimpfung gültig bis", self.tollwutimpfung_bis),
        ):
            try:
                normalisiere_datum(feld.text())
            except ValueError as fehler:
                QMessageBox.warning(self, "Ungültiges Datum", f"{bezeichnung}: {fehler}")
                self._zum_feld(feld)
                return False
        return True

    def _zukunftsdaten_pruefen(self) -> bool:
        # Desktop-Prüfung 14.10.2026 (Teil 2 Nr. 12): Tippfehler wie 2085 statt 2005 ergäben
        # ein negatives Alter (und zählten in der Statistik als jugendlich) - Rückfrage.
        pruefungstag = lies_pruefungsdatum(self._stichtag)  # auch Altformen (Funktionstest 16.12.2026, N1)
        grenze = pruefungstag.isoformat() if pruefungstag else _heute().isoformat()
        bezug = "nach dem Prüfungsdatum" if pruefungstag else "in der Zukunft"
        for bezeichnung, feld in (("Geburtsdatum", self.geburtsdatum), ("Wurftag", self.wurftag)):
            wert = normalisiere_datum(feld.text())
            if wert and wert > grenze:
                if not _ja_nein(
                    self, "Datum in der Zukunft",
                    f"{bezeichnung} {datum_anzeige(wert)} liegt {bezug}. Trotzdem speichern?",
                ):
                    self._zum_feld(feld)
                    return False
        return True

    def _hundealter_pruefen(self) -> bool:
        """R10 (PO: Hund am Prüfungstag mindestens 15 Monate alt): Rückfrage mit Vorgabe „Nein“, keine Sperre.
        Nur mit lesbarem Wurftag und Prüfungsdatum, nicht bei einem Wurftag nach dem Prüfungstag (das fragt
        schon die Zukunftsprüfung) und beim Bearbeiten nicht, wenn der Wurftag unverändert ist."""
        wurftag = normalisiere_datum(self.wurftag.text())
        if not wurftag or wurftag == self._wurftag_gespeichert:
            return True
        monate = hund_alter_in_monaten(wurftag, self._stichtag)
        if monate is None or not 0 <= monate < MINDESTALTER_HUND_MONATE:
            return True
        if _ja_nein(
            self, "Hund zu jung",
            f"Der Hund wäre am Prüfungstag erst {monate} Monate alt (Wurftag {datum_anzeige(wurftag)}). Nach der "
            f"Prüfungsordnung müssen Hunde mindestens {MINDESTALTER_HUND_MONATE} Monate alt sein. Trotzdem speichern?",
        ):
            return True
        self._zum_feld(self.wurftag)
        return False

    def _ummeldung_pruefen(self) -> bool:
        """Neue PO 6.1 (Marco 15.12.2026): Wechsel der Leistungsklasse eines bestehenden Teilnehmers
        weniger als UMMELDUNG_FRIST_TAGE Tage vor der Prüfung (auch am Prüfungstag und danach) nur
        nach Rückfrage mit Vorgabe „Nein“, keine Sperre. Nur ab der neuen PO und mit lesbarem
        Prüfungsdatum; neu angelegte Teilnehmer nicht."""
        if self._stufe_gespeichert is None or int(self.stufe.currentText()) == self._stufe_gespeichert:
            return True
        if not ummeldung_zu_spaet(lies_pruefungsdatum(self._stichtag), _heute()):
            return True
        # UX-Test 12/2026 (A9, Marco 16.12.2026): Frist mit Fundstelle und wer entscheidet.
        if _ja_nein(
            self, "Ummeldung zu spät",
            f"Ummeldung weniger als {UMMELDUNG_FRIST_TAGE} Tage vor der Prüfung (PO 6.1). Ob sie noch "
            "angenommen wird, entscheidet die Prüfungsleitung. Trotzdem ändern?",
        ):
            return True
        self._zur_pruefung(self.stufe)
        return False

    def _wechsel_mit_ergebnissen_pruefen(self, kuerzel: str, name: str) -> bool:
        """Marco 23.12.2026: Wechsel der Prüfung eines schon bewerteten Teams nur nach Rückfrage mit Vorgabe „Nein“,
        keine Sperre. Die Punkte bleiben gespeichert, gewertet wird aber nur, was zur neuen Prüfung gehört; die Frage
        nennt die Folge nach dem gespeicherten Stand (_folge_des_wechsels)."""
        if not self._hat_ergebnisse or self._gespeicherte_nummer_und_pruefung is None:
            return True
        if kuerzel == self._gespeicherte_nummer_und_pruefung[1]:
            return True
        bisher = _disziplinen(self._gespeicherte_nummer_und_pruefung[1])
        neu = _disziplinen(kuerzel)
        folge = _folge_des_wechsels(self._ergebnis_gespeichert or {}, bisher, neu, name, self._neue_po)
        # Die Web-Kopie behält ihre Prüfung, db_sync übernimmt für abweichende Teilnehmer nichts. Beim Zurückwechseln
        # stimmen beide wieder überein, deshalb kein „nicht mehr“.
        web = f"{_WEB_NUR_GLEICHE_PRUEFUNG}\n\n" if self._im_web else ""
        if _ja_nein(
            self, "Schon bewertet",
            "Für dieses Team sind schon Ergebnisse eingetragen. Sie bleiben gespeichert.\n\n"
            f"{folge}\n\n{web}Prüfung trotzdem ändern?",
        ):
            return True
        self._zur_pruefung(self.art)
        return False

    def _startnummer_frei_pruefen(self) -> bool:
        if self.startnummer_unbekannt.isChecked() or self.startnummer.value() not in self._vergebene_nummern:
            return True
        nummer = self.startnummer.value()
        inhaber = self._namen_je_startnummer.get(nummer)
        zusatz = f" (aktuell: {inhaber})" if inhaber else ""
        QMessageBox.warning(
            self, "Startnummer bereits vergeben",
            f"Die Startnummer {nummer} ist bereits einem anderen Teilnehmer zugeteilt{zusatz}.\n\n"
            "Bitte eine andere Startnummer wählen, das Häkchen „Startnummer steht noch nicht "
            "fest“ setzen, oder die beiden Startnummern anschließend über „Startnummer "
            "tauschen…“ in der Teilnehmerliste direkt miteinander tauschen.",
        )
        self._zum_feld(self.startnummer)
        return False

    def _pruefung_angeboten_pruefen(self, kuerzel: str, name: str) -> bool:
        # Teil 2 Nr. 13 (Marcos Entscheidung): nicht angebotene Prüfung nur nach Rückfrage.
        if not self._angebotene or kuerzel in self._angebotene:
            return True
        if _ja_nein(
            self, "Prüfung nicht angeboten",
            f"„{name}“ wird in diesem Termin nicht angeboten (Veranstaltungsdaten). Trotzdem speichern?",
        ):
            return True
        self._zur_pruefung(self.stufe)
        return False

    def _startnummernbereich_pruefen(self, kuerzel: str, name: str) -> bool:
        # UX-Test 03.11.2026, X11: Nummer außerhalb des Bereichs der gewählten Prüfung nur nach
        # Rückfrage (Hinweis, keine Sperre - Bereiche sind eine Ordnungshilfe). Beim Bearbeiten
        # nur, wenn sich Nummer oder Prüfung geändert haben - sonst käme sie bei jeder
        # Adressänderung wieder (Verifikation A3, Befund 5).
        bereich = self._bereiche.get(kuerzel)
        nummer = None if self.startnummer_unbekannt.isChecked() else self.startnummer.value()
        geaendert = (nummer, kuerzel) != self._gespeicherte_nummer_und_pruefung
        if nummer is None or bereich is None or not geaendert or bereich[0] <= nummer <= bereich[1]:
            return True
        if _ja_nein(
            self, "Startnummer außerhalb des Bereichs",
            f"Die Startnummer {nummer} liegt außerhalb des Bereichs {bereich[0]}–{bereich[1]} "
            f"für „{name}“. Trotzdem speichern?",
        ):
            return True
        self._zum_feld(self.startnummer)
        return False

    def _ed_gegenstaende_pruefen(self, kuerzel: str) -> bool:
        """Bei ED: verworfene Gegenstände 2/3 und mehrere Gegenstände in Feld 1 nur nach
        Rückfrage (Vorgabe „Nein“)."""
        if self.art.currentText() != "ED":
            return True
        if self.gegenstand_2.text().strip() or self.gegenstand_3.text().strip():
            # Seit R5 sind die Felder bei ED ausgeblendet - die verworfenen Texte deshalb
            # nennen (Verifikation A3b/A5b, Befund 3).
            verworfen = "\n".join(
                f"Gegenstand {nummer}: {feld.text().strip()}"
                for nummer, feld in ((2, self.gegenstand_2), (3, self.gegenstand_3)) if feld.text().strip()
            )
            if not _ja_nein(
                self, "Nur ein Gegenstand bei ED",
                "Bei einer Einzeldisziplin (ED) gibt es nur einen Gegenstand. Diese Einträge "
                f"werden nicht gespeichert:\n\n{verworfen}\n\nTrotzdem speichern?",
            ):
                self._zum_feld(self.gegenstand_1)
                return False
        # UX-Test 2026-11, T6: „Schlüsselbund, Socke“ in Gegenstand 1 wurde bei ED ohne Nachfrage
        # angenommen. Rückfrage nur nach einer Änderung (wie X11), Vorgabe Nein.
        # Auch nach einem Wechsel der Prüfung (z. B. DK → ED), nicht nur nach geändertem Text.
        gegenstand = self.gegenstand_1.text().strip()
        gespeichert = (self._gespeicherter_gegenstand_1,
                       self._gespeicherte_nummer_und_pruefung and self._gespeicherte_nummer_und_pruefung[1])
        if ((gegenstand, kuerzel) != gespeichert
                and _MEHRERE_GEGENSTAENDE.search(_KLAMMERZUSATZ.sub("", gegenstand))):
            if not _ja_nein(
                self, "Mehrere Gegenstände bei ED?",
                f"„{gegenstand}“ sieht nach mehreren Gegenständen aus. Bei einer Einzeldisziplin "
                # R-B16 (Marco 05.11.2026): sagen, was mit dem zweiten Gegenstand geschieht.
                "(ED) gibt es nur einen Gegenstand – einen weiteren bitte mit dem Teilnehmer "
                "klären.\n\nTrotzdem so speichern?",
            ):
                self._zum_feld(self.gegenstand_1)
                return False
        return True

    def _gegenstand_zuordnung_pruefen(self) -> bool:
        # QS-Review (19./20.09.): Jede Disziplin darf nur EINEM der drei Gegenstand-Felder
        # zugeordnet sein - sonst würde gegenstand_fuer_disziplin() (db.py) für diese
        # Disziplin nur den ersten der beiden Treffer liefern und der zweite Gegenstand
        # spurlos verschwinden (z.B. auf dem Bewertungsbogen). Das ist unabhängig von der
        # Leistungsklasse: dass DERSELBE Gegenstand für mehrere Disziplinen gesucht wird
        # (z.B. LK1: 1 Gegenstand in allen 3 Disziplinen, LK2: 1 Gegenstand in bis zu 2
        # Disziplinen), bildet man ab, indem man den GLEICHEN Text in mehrere Gegenstand-
        # Felder einträgt, jedes davon mit einer ANDEREN Disziplin-Zuordnung - das bleibt
        # hier ausdrücklich erlaubt und wird von dieser Prüfung nicht angerührt. Verboten ist
        # nur, dieselbe Disziplin zweimal zu vergeben (siehe Absprache mit Marco).
        # Bei ED greift die Prüfung nicht: dort zählt nur Gegenstand 1 mit fester
        # Zuordnung, Gegenstand 2/3 werden gar nicht gespeichert (Abstimmung 23.09.).
        if self.art.currentText() == "ED":
            return True
        # Teil 2 Nr. 4: nur Gegenstände mit Text zählen - wie in db.gegenstand_fuer_disziplin.
        vergebene_disziplinen = [
            zuordnung.currentText() for text_feld, zuordnung in (
                (self.gegenstand_1, self.gegenstand_1_disziplin),
                (self.gegenstand_2, self.gegenstand_2_disziplin),
                (self.gegenstand_3, self.gegenstand_3_disziplin),
            )
            if text_feld.text().strip() and zuordnung.currentText() != _GEGENSTAND_ZUORDNUNG_FREI
        ]
        doppelt_vergeben = sorted({d for d in vergebene_disziplinen if vergebene_disziplinen.count(d) > 1})
        if not doppelt_vergeben:
            return True
        QMessageBox.warning(
            self, "Gegenstand-Zuordnung doppelt vergeben",
            "Zwei der drei Gegenstände sind derselben Disziplin zugeordnet: "
            f"{', '.join(doppelt_vergeben)}.\n\n"
            "Jede Disziplin darf nur einem der drei Gegenstand-Felder zugeordnet werden. "
            "Soll derselbe Gegenstand in mehreren Disziplinen gesucht werden, bitte den "
            "gleichen Text in mehrere Gegenstand-Felder eintragen und dort jeweils eine "
            "andere Disziplin zuordnen.",
        )
        # Zum zweiten Feld mit derselben Disziplin, dort lässt sie sich ändern.
        self._zum_feld([zuordnung for text_feld, zuordnung in (
            (self.gegenstand_1, self.gegenstand_1_disziplin), (self.gegenstand_2, self.gegenstand_2_disziplin),
            (self.gegenstand_3, self.gegenstand_3_disziplin),
        ) if text_feld.text().strip() and zuordnung.currentText() == doppelt_vergeben[0]][1])
        return False

    def _doppelte_meldung_pruefen(self, kuerzel: str, name: str) -> bool:
        """Funktionstest 16.12.2026 (F5): Ist derselbe Hund (gleicher_hund: Kennzeichnung, sonst Hundeführer +
        Rufname) in dieser Prüfung schon gemeldet, nur nach Rückfrage (Vorgabe „Nein“) speichern - der Import
        überspringt solche Meldungen ohnehin. Bei einem neuen Teilnehmer, dessen Hund in derselben Art/Disziplin
        mit anderer Leistungsklasse gemeldet ist, auf das Bearbeiten der bestehenden Meldung (Ummeldung) hinweisen.
        Beim Bearbeiten nur nach einer Änderung von Prüfung oder Hund."""
        eingabe = self._hund_eingabe_merkmale()
        if not self._andere_meldungen or (kuerzel, eingabe) == self._gespeicherte_meldung:
            return True
        fremde = anders_gefuehrt(eingabe, self._andere_meldungen) if self._neue_po else []
        if fremde and not self._anderer_hundefuehrer_bestaetigt(eingabe, fremde, name):
            return False
        gleiche = [t for t in self._andere_meldungen if gleicher_hund(eingabe, t)]

        def gemeldet(t: dict) -> str:
            # Aus der bestehenden Meldung: Bei gleicher Kennzeichnung kann der Hundeführer ein anderer sein.
            person = " ".join(teil for teil in (t.get("vorname"), t.get("nachname")) if teil)
            return (t.get("rufname_hund") or "Der Hund") + (f" ({person})" if person else "")

        doppelt = [t for t in gleiche if pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"]) == kuerzel]
        art = self.art.currentText()
        disziplin = self.disziplin.currentText() if art == "ED" else None
        andere_lk = [t for t in gleiche if t["art"] == art and (t["disziplin"] or None) == disziplin
                     and t["stufe"] != int(self.stufe.currentText())]
        if doppelt:
            nummer = doppelt[0].get("startnummer")
            mit_nummer = f" (Start-Nr. {nummer})" if nummer is not None else ""
            titel = "Schon gemeldet"
            frage = (f"{gemeldet(doppelt[0])} ist in „{name}“ schon gemeldet{mit_nummer}. Eine zweite Meldung in "
                     "derselben Prüfung bekäme eine eigene Startnummer.\n\nTrotzdem noch einmal speichern?")
        elif andere_lk and self._gespeicherte_meldung is None:
            bisher = pruefung_nach_kuerzel(pruefungs_kuerzel(andere_lk[0]["art"], andere_lk[0]["stufe"],
                                                              andere_lk[0]["disziplin"]))
            bisher_name = bisher.bezeichnung if bisher else f"LK {andere_lk[0]['stufe']}"
            titel = "Ummeldung?"
            frage = (f"{gemeldet(andere_lk[0])} ist schon in „{bisher_name}“ gemeldet. Für eine Ummeldung nach "
                     f"„{name}“ bitte die bestehende Meldung ändern („Bearbeiten…“), statt eine zweite anzulegen.\n\n"
                     "Trotzdem zusätzlich anlegen?")
        elif mischung := self._dreikampf_und_einzeldisziplin(gleiche, art):
            # UX-Test 12/2026 (A5, Marco 16.12.2026): von Hand eine Rückfrage wie die Hinweise beim Import - vorher
            # wurde ohne Meldung gespeichert („Ich dachte, dann ist das erlaubt.“).
            andere = pruefung_nach_kuerzel(pruefungs_kuerzel(mischung["art"], mischung["stufe"], mischung["disziplin"]))
            andere_name = andere.bezeichnung if andere else leistungsklasse_label(mischung)
            titel = "Laut PO nicht zulässig"
            frage = (f"{gemeldet(mischung)} ist schon in „{andere_name}“ gemeldet. Dreikampf und Einzeldisziplin für "
                     "denselben Hund sind laut Prüfungsordnung nicht zulässig (je Hund ein Dreikampf oder bis zu zwei "
                     "verschiedene Einzeldisziplinen).\n\nTrotzdem speichern?")
        else:
            return True
        if _ja_nein(self, titel, frage):
            return True
        self._zum_feld(self.rufname_hund)
        return False

    def _anderer_hundefuehrer_bestaetigt(self, eingabe: dict, fremde: list[dict], name: str) -> bool:
        """Neue PO 6.1 (Marco 23.12.2026): Derselbe Hund (Chip- oder Tätowiernummer) ist schon bei einem anderen
        Hundeführer gemeldet - Rückfrage mit beiden Meldungen, Vorgabe „Nein“, keine Sperre. Beim Bearbeiten nur, wenn
        das erst durch die Änderung entsteht; nicht für eine Meldung mit „keine Teilnahme“."""
        bisher = [] if self._gespeicherte_meldung is None else anders_gefuehrt(self._gespeicherte_meldung[1], fremde)
        if self._keine_teilnahme or len(bisher) == len(fremde):
            return True

        def zeile(t: dict, pruefung: str) -> str:
            nummer = f", Start-Nr. {t['startnummer']}" if t.get("startnummer") is not None else ""
            return f"{t.get('rufname_hund') or 'Hund'} mit {t.get('vorname')} {t.get('nachname')} ({pruefung}{nummer})"

        if _ja_nein(
            self, "Hund mit anderem Hundeführer gemeldet",
            "Laut Prüfungsordnung (6.1) darf ein Hund an einem Prüfungstag nur von einem Hundeführer vorgeführt "
            "werden. Diese Chip- oder Tätowiernummer ist bei mehreren Hundeführern eingetragen:\n\n"
            f"• Diese Meldung: {zeile(eingabe, name)}\n"
            + "\n".join(f"• Schon gemeldet: {zeile(t, leistungsklasse_label(t))}" for t in fremde)
            + "\n\nTrotzdem speichern?",
        ):
            return True
        self._zum_feld(self.chip_nr)
        return False

    def _dreikampf_und_einzeldisziplin(self, gleiche: list[dict], art: str) -> dict | None:
        """A5: eine andere teilnehmende Meldung desselben Hundes, die mit der eingegebenen Dreikampf und
        Einzeldisziplin mischt - nur nach der neuen PO (6.1), sonst None."""
        if not self._neue_po:
            return None
        return next((t for t in gleiche if not t.get("keine_teilnahme") and t.get("art") in ("DK", "ED")
                     and t["art"] != art), None)

    def _eingaben(self, ohne: tuple = ()) -> list:
        """„pruefung_auswahl“ zählt nicht: Sie zeigt nur Art/LK/Disziplin an."""
        return super()._eingaben((self.pruefung_auswahl, *ohne))

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self.isVisible():  # vor dem Anzeigen hat der Rollbereich noch nicht seine Breite
            self._spalten_anordnen()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._spalten_anordnen()

    def _spalten_anordnen(self) -> None:
        """Zwei Spalten, solange die Breite reicht, sonst untereinander statt waagerechtem Rollen."""
        noetig = sum(g.minimumSizeHint().width() for g in self._gruppen) + self._spalten.spacing() + 24
        richtung = (QBoxLayout.LeftToRight if noetig <= self._inhalt_scroll.viewport().width()
                    else QBoxLayout.TopToBottom)
        if self._spalten.direction() != richtung:
            self._spalten.setDirection(richtung)

    def _speichern_klicken(self) -> None:
        """Wie der Mausklick: Erst nimmt der Knopf dem Feld den Fokus (ein Zahlenfeld übernimmt dabei, was gerade
        getippt ist), dann löst er aus; gesperrt (Demoprüfung) passiert nichts."""
        knopf = self.buttons.button(QDialogButtonBox.Ok)
        if knopf.isEnabled():
            knopf.setFocus()
            knopf.click()

    def _speichern_und_naechster(self) -> None:
        self._pruefen_und_akzeptieren(naechster=True)

    def _pruefen_und_akzeptieren(self, naechster: bool = False) -> None:
        if not (self._pflichtfelder_pruefen() and self._pruefung_gewaehlt_pruefen() and self._datumsfelder_pruefen()
                and self._zukunftsdaten_pruefen() and self._hundealter_pruefen()
                and self._startnummer_frei_pruefen()):
            return
        kuerzel = self._gewaehlte_pruefung()
        pruefung = pruefung_nach_kuerzel(kuerzel)
        name = pruefung.bezeichnung if pruefung else kuerzel
        # Die Rückfragen ohne Eingabefehler (doppelte Meldung, Ummeldung, schon bewertet) zuletzt: ein „Ja“ gefolgt
        # von einer anderen gescheiterten Prüfung fragte sonst beim nächsten Speichern noch einmal (Verifikation 15.12. und
        # 16.12.2026).
        if not (self._pruefung_angeboten_pruefen(kuerzel, name)
                and self._startnummernbereich_pruefen(kuerzel, name)
                and self._ed_gegenstaende_pruefen(kuerzel)
                and self._gegenstand_zuordnung_pruefen()
                and self._doppelte_meldung_pruefen(kuerzel, name)
                and self._ummeldung_pruefen()
                and self._wechsel_mit_ergebnissen_pruefen(kuerzel, name)):
            return
        if not _speichern_vor_dem_schliessen(self, self._speichern):
            return
        self.naechster = naechster
        self.accept()

    def _gegenstaende_ergebnis(self) -> dict:
        if self.art.currentText() == "ED":
            text = self.gegenstand_1.text().strip() or None
            return dict(
                gegenstand_1=text,
                gegenstand_1_disziplin=self.disziplin.currentText() if text else None,
                gegenstand_2=None, gegenstand_2_disziplin=None,
                gegenstand_3=None, gegenstand_3_disziplin=None,
            )
        return dict(
            gegenstand_1=self.gegenstand_1.text().strip() or None,
            gegenstand_2=self.gegenstand_2.text().strip() or None,
            gegenstand_3=self.gegenstand_3.text().strip() or None,
            gegenstand_1_disziplin=_zuordnung_oder_none(self.gegenstand_1_disziplin) if self.gegenstand_1.text().strip() else None,
            gegenstand_2_disziplin=_zuordnung_oder_none(self.gegenstand_2_disziplin) if self.gegenstand_2.text().strip() else None,
            gegenstand_3_disziplin=_zuordnung_oder_none(self.gegenstand_3_disziplin) if self.gegenstand_3.text().strip() else None,
        )

    def ergebnis(self) -> NeuerTeilnehmer:
        return NeuerTeilnehmer(
            nachname=self.nachname.text().strip(),
            vorname=self.vorname.text().strip(),
            rufname_hund=self.rufname_hund.text().strip(),
            art=self.art.currentText(),
            stufe=int(self.stufe.currentText()),
            disziplin=self.disziplin.currentText() if self.art.currentText() == "ED" else None,
            verein=self.verein.text().strip() or None,
            zwingername=self.zwingername.text().strip() or None,
            geschlecht=(
                None if self.geschlecht.currentText() == _GESCHLECHT_UNBEKANNT
                else self.geschlecht.currentText()
            ),
            schulterhoehe_cm=self.schulterhoehe.value() or None,
            chip_nr=self.chip_nr.text().strip() or None,
            rasse=self.rasse.text().strip() or None,
            tollwutimpfung_bis=normalisiere_datum(self.tollwutimpfung_bis.text()),
            geburtsdatum=normalisiere_datum(self.geburtsdatum.text()),
            startnummer=None if self.startnummer_unbekannt.isChecked() else self.startnummer.value(),
            # Bei ED nur Gegenstand 1, automatisch der ED-Disziplin zugeordnet (23.09.).
            **self._gegenstaende_ergebnis(),
            bezahlt=self.bezahlt.isChecked(),
            verband=self.verband.text().strip() or None,
            mitgliedsnummer=self.mitgliedsnummer.text().strip() or None,
            wurftag=normalisiere_datum(self.wurftag.text()),
            strasse=self.strasse.text().strip() or None,
            hausnummer=self.hausnummer.text().strip() or None,
            plz=self.plz.text().strip() or None,
            ort=self.ort.text().strip() or None,
            email=self.email.text().strip() or None,
            telefon=self.telefon.text().strip() or None,
            # Nur übernehmen, wenn die Checkbox aktiv ist - so bleibt ein versehentlich
            # eingetragener und dann per Checkbox wieder verworfener Halter-Text nicht
            # trotzdem in der Datenbank hängen (siehe _halter_sichtbarkeit_aktualisieren).
            halter_vorname=self.halter_vorname.text().strip() or None if self.halter_weicht_ab.isChecked() else None,
            halter_nachname=self.halter_nachname.text().strip() or None if self.halter_weicht_ab.isChecked() else None,
            halter_strasse=self.halter_strasse.text().strip() or None if self.halter_weicht_ab.isChecked() else None,
            halter_hausnummer=self.halter_hausnummer.text().strip() or None if self.halter_weicht_ab.isChecked() else None,
            halter_plz=self.halter_plz.text().strip() or None if self.halter_weicht_ab.isChecked() else None,
            halter_ort=self.halter_ort.text().strip() or None if self.halter_weicht_ab.isChecked() else None,
            halter_mitgliedsverein=(
                self.halter_mitgliedsverein.text().strip() or None if self.halter_weicht_ab.isChecked() else None
            ),
            halter_mitgliedsnummer=(
                self.halter_mitgliedsnummer.text().strip() or None if self.halter_weicht_ab.isChecked() else None
            ),
            halter_lu_nr=self.halter_lu_nr.text().strip() or None if self.halter_weicht_ab.isChecked() else None,
        )


class StartnummerTauschenDialog(QDialog):
    """Tauscht die Startnummer eines Teilnehmers mit der eines anderen - löst gezielt das
    in der Anmerkung vom 20.09. geschilderte Problem, dass man eine gewünschte, bereits
    vergebene Startnummer bisher erst manuell an anderer Stelle 'freimachen' musste,
    bevor man sie neu vergeben konnte. Führt selbst keine Feldprüfung durch - die eigentliche
    Vertauschung übernimmt db.tausche_startnummern() atomar."""

    def __init__(self, parent, teilnehmer: dict, andere_teilnehmer: list[dict]):
        super().__init__(parent)
        self.setWindowTitle("Startnummer tauschen")
        eigene_nummer = teilnehmer["startnummer"]
        eigene_anzeige = str(eigene_nummer) if eigene_nummer is not None else "keine"
        hinweis = QLabel(
            f"Startnummer von {teilnehmer['nachname']}, {teilnehmer['vorname']} "
            f"(aktuell: {eigene_anzeige}) tauschen mit:"
        )
        hinweis.setTextFormat(Qt.PlainText)  # S-1: Name nie als HTML deuten
        hinweis.setWordWrap(True)

        self.partner_combo = QComboBox()
        for t in sorted(andere_teilnehmer, key=lambda t: (t["startnummer"] is None, t["startnummer"] or 0)):
            nummer_anzeige = str(t["startnummer"]) if t["startnummer"] is not None else "keine"
            self.partner_combo.addItem(
                f"{t['nachname']}, {t['vorname']} (Start-Nr. {nummer_anzeige})", t["id"]
            )
        # UX-Test 03.11.2026, X9: kein Partner vorausgewählt - Enter tauschte sonst mit dem
        # erstbesten Teilnehmer der Liste. „OK“ erst nach einer Wahl.
        self.partner_combo.setPlaceholderText("– bitte Partner wählen –")
        self.partner_combo.setCurrentIndex(-1)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        ok_btn = buttons.button(QDialogButtonBox.Ok)
        ok_btn.setEnabled(False)
        self.partner_combo.currentIndexChanged.connect(lambda i: ok_btn.setEnabled(i >= 0))

        layout = QVBoxLayout(self)
        layout.addWidget(hinweis)
        layout.addWidget(self.partner_combo)
        layout.addWidget(buttons)
        enter_loest_knopf_aus(self)

    def ausgewaehlte_partner_id(self) -> int | None:
        return self.partner_combo.currentData()
