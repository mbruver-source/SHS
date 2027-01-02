"""
PDF-Ausgabe für das SHS-Prüfungsprogramm: Bewertungsbögen, Ergebnislisten, Statistik,
ausfüllbares Anmeldeformular.

Bewusste Entscheidung: reportlab statt weasyprint/xhtml2pdf.
Der ursprüngliche Plan (siehe Grobkonzept) war eine HTML/CSS-Vorlage über weasyprint.
weasyprint braucht unter Windows aber die native GTK3-Runtime (Cairo/Pango/GDK-Pixbuf) -
das müsste als zusätzlicher Installer-Baustein mitgeliefert werden und ist ein bekannter
Stolperstein bei der Weitergabe an einen PC, auf dem sonst nichts weiter installiert wird
(genau der Fall hier: ein Installer, der "einfach funktionieren" soll). reportlab ist reines
Python (nur die Wheels selbst enthalten kompilierten Code, keine separate Laufzeitumgebung),
lässt sich rückstandslos mit PyInstaller in eine einzelne .exe packen und - wichtig - ließ
sich hier in der Arbeitsumgebung tatsächlich installieren und testen (anders als PySide6).
Der Aufbau der Bewertungsbögen ist 1:1 aus den 12 hochgeladenen .odt-Serienbrief-Vorlagen
übernommen (Layout, Punktebänder, "Verleitungen"-Hinweise je Leistungsklasse/Disziplin).
Am 24.09.2026 an Marcos neue Vorlagen in pdf/ angeglichen: Positions-Skizzen je Disziplin
und feste DK-Seitenaufteilung (2 Seiten). Noten und Verleitungs-Hinweise blieben bewusst
unverändert (Details in Fortschritt.md).

Alle Funktionen erwarten eine bereits offene `sqlite3.Connection` (siehe db.py) und einen
Zielpfad, unter dem die PDF-Datei geschrieben wird.
"""

from __future__ import annotations

import math
import os
import re
import sqlite3
import sys
from datetime import datetime
from decimal import Decimal
from typing import NamedTuple
from xml.sax.saxutils import escape as _xml_escape

from reportlab.graphics.shapes import Drawing, Ellipse, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus.paragraph import Paragraph as _Absatz
from reportlab.platypus.tables import CellStyle
from reportlab.platypus import (
    HRFlowable,
    KeepInFrame,
    KeepTogether,
    PageBreak,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from db import (
    disziplinen_von,
    teilpunkte_je_disziplin,
    _GEGENSTAND_FELDER,
    ALLE_DISZIPLINEN,
    ANMELDEFORMULAR_HUENDIN,
    ANMELDEFORMULAR_KENNZEICHNUNG_CHIP,
    ANMELDEFORMULAR_KENNZEICHNUNG_TAETO,
    ANMELDEFORMULAR_PRUEFUNG_PRAEFIX,
    ANMELDEFORMULAR_RUEDE,
    ANMELDEFORMULAR_UNTERSCHRIFT_DATUM,
    ANMELDEFORMULAR_UNTERSCHRIFT_NAME,
    ANMELDEFORMULAR_VOLLJAEHRIG_JA,
    ANMELDEFORMULAR_VOLLJAEHRIG_NEIN,
    angebotene_pruefungen,
    anmeldeformular_gegenstand_feld,
    BEHAELTNIS_BEDARF_SPALTEN,
    BEHAELTNIS_BEDARF_TITEL,
    BEHAELTNIS_KLASSEN_SATZ,
    BEHAELTNIS_RECHNUNG_SAETZE,
    BEHAELTNIS_RECHNUNG_TITEL,
    behaeltnis_gesamt_text,
    behaeltnis_lk3_texte,
    BEHAELTNIS_POSITIONEN,
    DISZIPLIN_SPALTEN,
    LR_EINHEITEN_JE_ART,
    LR_EINHEITEN_PRO_RICHTER,
    mindestzahl_hinweis,
    NOTIZ_SPALTEN,
    KAMMER_SPALTE,
    POSITION_SPALTEN,
    verleitungen,
    berechne_auswertung,
    behaeltnis_bedarf_zeilentexte,
    berechne_behaeltnis_bedarf,
    berechne_teilnehmer_lk_uebersicht,
    berechne_zeitplan,
    datum_anzeige,
    datum_oder_none,
    dk_lk1_gegenstand,
    gegenstand_fuer_disziplin,
    verschiedene_gegenstaende,
    get_veranstaltung,
    ist_jugendlicher,
    leistungsklasse_label,
    lies_datum,
    lies_pruefungsdatum,
    list_teilnehmer,
    pruefung_bezeichnung,
    pruefung_nach_bezeichnung,
    pruefung_sortierschluessel,
    pruefungsgebuehr_fuer_art,
    sortiere_pruefungen,
    sortierschluessel_text,
    zeitplan_bezeichnung,
)
from lr_abrechnung import (
    abrechnungszeilen as lr_abrechnungszeilen,
    betrag_in_worten as lr_betrag_in_worten,
    euro_text as lr_euro_text,
    gebuehr_betrag,
    gebuehr_text,
    gesamtsumme as lr_gesamtsumme,
    km_satz_des_termins as lr_km_satz_des_termins,
    km_text as lr_km_text,
    pauschale_des_termins as lr_pauschale_des_termins,
    satz_text as lr_satz_text,
)
from shs_core import (
    teilbewertung_gilt,
    ABBRUCH_ABK,
    ABBRUCH_TEXT,
    DISQUALIFIZIERT_ABK,
    DISQUALIFIZIERT_TEXT,
    NICHT_BESTANDEN_ABK,
    abbruch_code,
    abbruch_eintrag,
    berechne_wertnote_dk,
    dq_code,
    dq_eintrag,
    gleichstand_satz,
    neue_po_gilt,
    platz_text,
    suchpunkte_entschieden,
)

# --- Schrift ------------------------------------------------------------------

# Desktop-Prüfung 14.10.2026 (Teil 6 Nr. 2, Marcos Entscheidung): Die Standardschrift
# Helvetica kennt nur westeuropäische Zeichen - „Paweł“ oder „Łódź“ erschienen als „■“. Deshalb
# DejaVu Sans, in der schmalen Form „Condensed“ (fast so breit wie Helvetica - mit der
# normalen Breite brachen Namen und Chip-Nummern in den Tabellen mitten im Wort um); Normal,
# Fett, Kursiv; Lizenz in fonts/LICENSE-DejaVu.txt; mitgeliefert im Ordner fonts/ (im Bundle
# über sys._MEIPASS). Fehlen die Dateien, bleibt es bei Helvetica.
# Ausnahme: Formularfelder des Anmeldeformulars - reportlab erlaubt dort nur Standardschriften.
_SCHRIFT_ORDNER = os.path.join(getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__)), "fonts")


def _schriften_registrieren() -> tuple[str, str, str]:
    dateien = {
        "DejaVuSans": "DejaVuSansCondensed.ttf",
        "DejaVuSans-Bold": "DejaVuSansCondensed-Bold.ttf",
        "DejaVuSans-Oblique": "DejaVuSansCondensed-Oblique.ttf",
    }
    try:
        for name, datei in dateien.items():
            pdfmetrics.registerFont(TTFont(name, os.path.join(_SCHRIFT_ORDNER, datei)))
    except Exception:  # noqa: BLE001 - TTFError/OSError: Schrift fehlt -> Standardschrift
        return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"
    # Fett-kursiv gibt es nicht (nicht mitgeliefert): erscheint fett und aufrecht - heute
    # nirgends benutzt.
    pdfmetrics.registerFontFamily("DejaVuSans", normal="DejaVuSans", bold="DejaVuSans-Bold",
                                  italic="DejaVuSans-Oblique", boldItalic="DejaVuSans-Bold")
    return "DejaVuSans", "DejaVuSans-Bold", "DejaVuSans-Oblique"


_SCHRIFT, _SCHRIFT_FETT, _SCHRIFT_KURSIV = _schriften_registrieren()
# Tabellenzellen mit reinem Text nutzen sonst die reportlab-Standardschrift. Gilt für den
# ganzen Prozess - reportlab-Tabellen gibt es nur hier.
CellStyle.fontname = _SCHRIFT

# --- Gemeinsame Stile -------------------------------------------------------

_STYLES = getSampleStyleSheet()
_SCHRIFT_ERSATZ = {"Helvetica": _SCHRIFT, "Helvetica-Bold": _SCHRIFT_FETT,
                   "Helvetica-Oblique": _SCHRIFT_KURSIV, "Helvetica-BoldOblique": _SCHRIFT_FETT}
for _stil in _STYLES.byName.values():
    if hasattr(_stil, "fontName"):
        _stil.fontName = _SCHRIFT_ERSATZ.get(_stil.fontName, _stil.fontName)
    # Zu lange Doppelnamen am vorhandenen Bindestrich umbrechen ("Müller-" / "Lüdenscheidt")
    # statt mitten im Wort (A6-Prüfung, Marco 01.11.2026). Steht hier, weil die Stile unten
    # die Werte ihres Elternstils beim Anlegen übernehmen.
    _stil.embeddedHyphenation = 1


class Paragraph(_Absatz):
    """Absatz, dessen Umbruch am Bindestrich (embeddedHyphenation) auch in schmalen Spalten stimmt (Funktionstest 02.01.2027):

    - reportlab merkt sich den Umbruch in den Textstücken und entfernt beim nächsten wrap() den Bindestrich, an dem getrennt
      wurde („Anna-Lena“ wurde „AnnaLena“). Tabellen rufen wrap() mehrmals auf; hier beginnt jeder Aufruf beim ganzen Text.
    - Ein Namensteil, der allein nicht in die Zeile passt, ragte nach dem Umbruch am Bindestrich in die Nachbarspalte. Dann
      wird wie bei Wörtern ohne Bindestrich mitten im Wort getrennt."""

    def wrap(self, availWidth, availHeight):
        if not hasattr(self, "_ganzer_text"):
            # Die Hälften eines über die Seite geteilten Absatzes können aus schon umbrochenen Stücken ohne `text` bestehen:
            # die bleiben, wie sie sind.
            ganz = all(hasattr(f, "text") for f in self.frags)
            self._ganzer_text = [f.clone() for f in self.frags] if ganz else None
            self._ganzer_stil = self.style
        if self._ganzer_text is not None:
            self.frags = [f.clone() for f in self._ganzer_text]
            stil = self.style = self._ganzer_stil
            platz = availWidth - stil.leftIndent - stil.rightIndent
            if stil.embeddedHyphenation and _breitester_namensteil(self.frags) > platz:
                self.style = stil.clone(stil.name, embeddedHyphenation=0)
        return super().wrap(availWidth, availHeight)


def _breitester_namensteil(stuecke) -> float:
    """Breite des längsten Teils mit Bindestrich davor oder dahinter („Mini-“, „Schokoladenkeks“), 0 ohne Bindestrich."""
    breiteste = breite = 0.0
    am_bindestrich = False
    for stueck in stuecke:
        if getattr(stueck, "lineBreak", False):
            breite, am_bindestrich = 0.0, False
        for teil in re.split(r"(\s|-)", stueck.text):
            if teil == "-":
                breiteste = max(breiteste, breite + stringWidth(teil, stueck.fontName, stueck.fontSize))
                breite, am_bindestrich = 0.0, True
            elif teil.isspace():
                breite, am_bindestrich = 0.0, False
            else:
                breite += stringWidth(teil, stueck.fontName, stueck.fontSize)
                if am_bindestrich:
                    breiteste = max(breiteste, breite)
    return breiteste


_TITEL = ParagraphStyle("SHSTitel", parent=_STYLES["Heading1"], fontSize=14, spaceAfter=2 * mm)
_LK_TITEL = ParagraphStyle("SHSLkTitel", parent=_STYLES["Heading1"], fontSize=20, spaceAfter=0)
_ABSCHNITT = ParagraphStyle("SHSAbschnitt", parent=_STYLES["Heading2"], fontSize=13, spaceBefore=4 * mm, spaceAfter=1 * mm, alignment=1)
_ABSCHNITT_LINKS = ParagraphStyle("SHSAbschnittLinks", parent=_STYLES["Heading2"], fontSize=12, spaceBefore=4 * mm, spaceAfter=1 * mm)
_HINWEIS = ParagraphStyle("SHSHinweis", parent=_STYLES["Normal"], fontSize=8, alignment=1, spaceAfter=2 * mm)
# PO6 (Marco 15.12.2026): Die Verleitungs-Hinweise der neuen PO sind länger (LK 3 zwei Zeilen); in kleinerer
# Schrift und mit weniger Abstand, damit der DK-Bogen bei genau zwei Seiten bleibt.
_HINWEIS_PO6 = ParagraphStyle("SHSHinweisPO6", parent=_HINWEIS, fontSize=7, leading=8, spaceAfter=1 * mm)
_TEXT = ParagraphStyle("SHSText", parent=_STYLES["Normal"], fontSize=9.5)
_TEXT_FETT = ParagraphStyle("SHSTextFett", parent=_STYLES["Normal"], fontSize=9.5, fontName=_SCHRIFT_FETT)
_STAT_TITEL = ParagraphStyle("SHSStatTitel", parent=_STYLES["Heading1"], fontSize=16, alignment=1, spaceAfter=0)
_STAT_KOPF_LABEL = ParagraphStyle("SHSStatKopfLabel", parent=_STYLES["Normal"], fontSize=9.5, fontName=_SCHRIFT_FETT)
_STAT_KOPF_WERT = ParagraphStyle("SHSStatKopfWert", parent=_STYLES["Normal"], fontSize=9.5)
# Nutzerwunsch (21.09., "Kosmetik"): die Spaltenüberschriften der Prädikat-Matrix
# (insbesondere "Behältnisstrecke"/"Flächensuche"/"Trümmerfeld") brachen bei der
# ursprünglichen Schriftgröße 7.5 mitten im Wort um, da die einzelnen ED-Spalten
# schmaler waren als das jeweils längste Wort. Entscheidung (Rückfrage beantwortet):
# Spalten verbreitern UND Kopfschrift leicht verkleinern (statt Wörter abzukürzen), siehe
# _stat_spalte_breite() unten - beides zusammen sorgt dafür, dass jede Überschrift
# einzeilig passt.
# Bewusst Helvetica-Bold: nur feste Texte (Disziplin, LK), und die Spaltenbreiten unten sind
# darauf abgestimmt - mit DejaVu würde die Matrix breiter als die Seite (Teil 6 Nr. 2).
_STAT_MATRIX_KOPF = ParagraphStyle("SHSStatMatrixKopf", parent=_STYLES["Normal"], fontSize=6.5, fontName="Helvetica-Bold", alignment=1, leading=8)
_STAT_MATRIX_ZELLE = ParagraphStyle("SHSStatMatrixZelle", parent=_STYLES["Normal"], fontSize=9, alignment=1)
# Namen in Ergebnislisten als Paragraph, damit lange Doppelnamen umbrechen statt in die
# Nachbarspalte zu ragen (Desktop-Prüfung 14.10.2026, Teil 6 Nr. 4).
_TABELLE_ZELLE = ParagraphStyle("SHSTabelleZelle", parent=_STYLES["Normal"], fontSize=9, leading=11)
_ZELLE_KLEIN_MITTIG = ParagraphStyle("SHSZelleKleinMittig", parent=_STYLES["Normal"], fontSize=7.5, leading=9, alignment=1)

_WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
_MONATE = [
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]


def _datum_lang(iso_datum: str | None) -> str:
    """Formatiert ein Datum im Format JJJJ-MM-TT als deutschen Langtext
    ("Sonntag, 27. April 2025") - wie im Original-Statistikbogen. Ist der Wert leer oder
    nicht als Datum erkennbar, wird er unverändert zurückgegeben statt einen Fehler
    auszulösen (z. B. falls jemand ein anderes Datumsformat eingetragen hat)."""
    try:
        d = lies_datum(iso_datum)
    except ValueError:
        return iso_datum
    if d is None:
        return ""
    return f"{_WOCHENTAGE[d.weekday()]}, {d.day}. {_MONATE[d.month - 1]} {d.year}"


def _datum_kurz(iso_datum: str | None) -> str:
    """Formatiert ein Datum im Format JJJJ-MM-TT kompakt als TT.MM.JJJJ - für Tabellen-
    spalten, in denen der ausgeschriebene Langtext (_datum_lang) zu breit wäre (siehe
    Impfpass-Spalte in erstelle_pruefungsleitung_uebersicht_pdf). Ist der Wert leer oder
    nicht als Datum erkennbar, wird er wie bei _datum_lang ohne Umformatierung übernommen.
    Das Ergebnis ist immer XML-maskiert (wie _p_wert), weil alle Aufrufer es in einen
    Paragraph einbetten."""
    return _xml_escape(datum_anzeige(iso_datum))


def _schriftgroesse_fuer_breite(
    text: str, max_breite_pt: float, start_groesse: float, min_groesse: float, font: str = _SCHRIFT,
) -> float:
    """Ermittelt die größte Schriftgröße (zwischen `min_groesse` und `start_groesse`, in
    0,5-Schritten), bei der `text` in genau EINER Zeile innerhalb `max_breite_pt` Punkt
    Platz findet - Grundlage für die automatische Schriftverkleinerung langer
    Vereinsnamen in der leeren Ergebnisliste und der Kopfangaben des Anmeldeformulars.
    Passt `text` auch bei `min_groesse` nicht (sehr langer Name), wird trotzdem
    `min_groesse` geliefert statt weiter zu schrumpfen; die Ergebnisliste bricht dann in der
    Zelle um (seit 01.11.2026, A6-Prüfung), statt eine unleserlich kleine Schrift zu nutzen.
    Die Etiketten haben eine eigene Regel (_etikett_verein_stil)."""
    groesse = start_groesse
    while groesse > min_groesse and stringWidth(text, font, groesse) > max_breite_pt:
        groesse -= 0.5
    return max(groesse, min_groesse)


# Welcher der drei Gegenstände (frei eingetragener Text) welcher Disziplin zugeordnet ist,
# wird seit Einführung der Gegenstand-Zuordnung (siehe NeuerTeilnehmer.gegenstand_N_disziplin
# in db.py) pro Teilnehmer frei gewählt statt fest nach Position angenommen - Nachschlagen
# über db.gegenstand_fuer_disziplin(). Gilt einheitlich für ED und DK. Die Feldnamen
# (_GEGENSTAND_FELDER) kommen aus db.py statt hier ein zweites Mal definiert zu werden
# (Codeprüfung 22.09., G14).

# "Verleitungen"-Hinweise je Leistungsklasse/Disziplin: für die alte PO 1:1 aus den 12 Original-Vorlagen
# (Klammer-Hinweise, db_verbindung.VERLEITUNGEN), ab der neuen PO (Prüfungsdatum ab 01.01.2027) der Wortlaut
# der VDH PO-SHS 12.1 bis 12.3 in der PDF-Fassung (db_verbindung.VERLEITUNGEN_2027_PDF, PO6: Eigengeruch-Anleitung
# der Behältnisstrecke gekürzt, damit DK-Seite 2 reicht; der Online-Bogen zeigt VERLEITUNGEN_2027 vollständig).
# Seit B21 (05.12.2026) zentral in db_verbindung; Auswahl nach dem Veranstaltungsdatum über
# db.verleitungen(neue_po, pdf=True) in _bewertungsabschnitt. Anzahl Behältnis-Positionen ebenfalls aus den Vorlagen.
_BEHAELTNIS_POSITIONEN = BEHAELTNIS_POSITIONEN  # zentral in db.py
_SUCHGEGENSTAENDE_TEXT = {1: "ein Suchgegenstand", 2: "zwei Suchgegenstände", 3: "drei Suchgegenstände"}


class _MitUeberschrift(KeepTogether):
    """Überschrift und was dazugehört, zuletzt eine Tabelle oder ein Absatz. Die Überschrift steht nie allein am
    Seitenende: Kopfzeile und zwei Zeilen der Tabelle bzw. drei Zeilen des Absatzes passen mit auf die Seite. Der Rest
    darf umbrechen. KeepTogether und keepWithNext halten dagegen alles zusammen; eine lange Tabelle rückte dann ganz
    auf die nächste Seite und ließ die vorige leer (Verifikation 24.12.2026).

    `ganz_bis`: Bis zu dieser Höhe bleibt trotzdem alles zusammen."""

    def __init__(self, *inhalt, ganz_bis: float = 0):
        super().__init__(list(inhalt))
        self._ganz_bis = ganz_bis

    def wrap(self, aW, aH):
        masse = super().wrap(aW, aH)
        if self._H > self._ganz_bis:
            letztes = self._content[-1]
            if isinstance(letztes, Table):
                self._H -= sum(letztes._rowHeights[letztes.repeatRows + 2:])
            else:
                self._H -= max(0, letztes.height - 3 * letztes.style.leading)
        return masse


def _wert(v) -> str:
    return "" if v in (None, "") else str(v)


def _jetzt() -> datetime:
    """Zeitpunkt für „Stand …“ in der Fußzeile; eigene Funktion, damit Tests ihn festlegen können."""
    return datetime.now()


class _ListenCanvas(rl_canvas.Canvas):
    """Fußzeile „Stand TT.MM.JJJJ HH:MM, Seite x von y“ für alle Listen (Frage 82, 24.12.2026), nicht für Bögen,
    Etiketten, Urkunden, Quittungen und das Anmeldeformular. Steht im unteren Seitenrand, der Platz für den Inhalt
    bleibt also gleich. Die Seiten werden erst beim Speichern geschrieben, weil vorher die Gesamtzahl fehlt."""

    _ABSTAND_UNTEN = 7 * mm
    _ABSTAND_RECHTS = 18 * mm

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._stand = _jetzt().strftime("%d.%m.%Y %H:%M")
        self._fertige_seiten: list[dict] = []

    def showPage(self):
        self._fertige_seiten.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        seiten = self._fertige_seiten
        for nummer, seite in enumerate(seiten, start=1):
            self.__dict__.update(seite)
            self.setFont(_SCHRIFT, 8)
            self.setFillColor(colors.black)
            self.drawRightString(self._pagesize[0] - self._ABSTAND_RECHTS, self._ABSTAND_UNTEN,
                                 f"Stand {self._stand}, Seite {nummer} von {len(seiten)}")
            super().showPage()
        super().save()


def _liste_bauen(story: list, pfad: str, seitengroesse=A4, oben: float = 16, seite: float = 18) -> None:
    """Schreibt eine Liste mit der Fußzeile „Stand …“; Ränder in mm. Abstand nach dem letzten Inhalt entfällt: Passte
    er nicht mehr auf die Seite, kam noch eine leere (bei genau 20 Startern in der leeren Ergebnisliste)."""
    while story and isinstance(story[-1], Spacer):
        story.pop()
    SimpleDocTemplate(
        pfad, pagesize=seitengroesse, topMargin=oben * mm, bottomMargin=oben * mm, leftMargin=seite * mm,
        rightMargin=seite * mm,
    ).build(story, canvasmaker=_ListenCanvas)


# Disqualifiziert/Abbruch: Abkürzung -> Anzeigetext (Codeprüfung 22.09., M3).
_STATUS_TEXT = {DISQUALIFIZIERT_ABK: DISQUALIFIZIERT_TEXT, ABBRUCH_ABK: ABBRUCH_TEXT}
_PLATZ_OHNE_RANG = {DISQUALIFIZIERT_ABK: "Disq.", ABBRUCH_ABK: "Abbr."}


def _status_abkuerzung(ergebnis: dict | None) -> str | None:
    """DISQUALIFIZIERT_ABK/ABBRUCH_ABK, falls der Ergebnis-Datensatz entsprechend markiert
    ist, sonst None - gleiche Priorität wie in db.berechne_auswertung()."""
    if not ergebnis:
        return None
    if ergebnis.get("disqualifiziert"):
        return DISQUALIFIZIERT_ABK
    if ergebnis.get("abbruch"):
        return ABBRUCH_ABK
    return None


def _neue_po(veranstaltung: dict | None) -> bool:
    """PO4 (PO_01012027.md): gilt für diese Veranstaltung die neue PO? Unlesbares Datum: nein. Liest auch die
    Altformen wie die Auswertung (lies_pruefungsdatum, Funktionstest 16.12.2026, N1)."""
    return neue_po_gilt(lies_pruefungsdatum(veranstaltung.get("datum") if veranstaltung else None))


def _abbruch_grund_text(ergebnis: dict | None, neue_po: bool = False) -> str | None:
    """R7 (Marco 01.11.2026): Eintrag laut PO ("Abbruch wegen …") bei einem Abbruch mit
    Grund (Teilbewertung), sonst None - dann gilt _status_text wie bisher. PO4: ab der neuen PO
    deren Einträge, auch für den neuen Grund „Fehlverhalten“ (abbruch_grund_neu)."""
    if not ergebnis or not teilbewertung_gilt(ergebnis, neue_po):
        return None
    code = abbruch_code(ergebnis)
    return abbruch_eintrag(code, neue_po) if code else ABBRUCH_TEXT


def _status_text(ergebnis: dict | None, status_abk: str, neue_po: bool = False) -> str:
    """Anzeigetext des Status: bei einer Disqualifikation mit Grund (PO5) der Eintrag laut der PO,
    die am Prüfungsdatum gilt (shs_core.dq_eintrag), sonst _STATUS_TEXT."""
    dq = dq_code(ergebnis) if status_abk == DISQUALIFIZIERT_ABK else None
    return dq_eintrag(dq, neue_po) if dq else _STATUS_TEXT[status_abk]


def _teil_text(ergebnis: dict, disziplin: str) -> str:
    """R7: Punkte einer Disziplin bei Teilbewertung - auch nur teilweise erfasst (leeres Feld
    zählt 0); "-", wenn für die Disziplin gar nichts eingetragen ist."""
    s_spalte, a_spalte = DISZIPLIN_SPALTEN[disziplin]
    suche, anzeige = ergebnis.get(s_spalte), ergebnis.get(a_spalte)
    if suche is None and anzeige is None:
        return "-"
    return str((suche or 0) + (anzeige or 0))


def _p_wert(v) -> str:
    """Wie _wert(), aber zusätzlich XML-escaped (& < >) - für alle Werte, die in einen
    reportlab-Paragraph eingebettet werden. Paragraph() parst seinen Text als kleine
    Mini-Auszeichnungssprache (<b>, <i>, <br/> ...); ohne dieses Escaping ließ z. B. ein
    Zwingername mit einem einzelnen '<' (frei eingegebener Text, kein von uns kontrolliertes
    Format) den kompletten PDF-Export mit einem ValueError abbrechen - bei "alle
    Bewertungsbögen" sogar für ALLE Teilnehmer auf einmal, nicht nur den betroffenen
    (QS-Review 19./20.09., per Reproduktion bestätigt).
    Bewusst NICHT in _wert() selbst eingebaut: _wert() wird auch für reine Tabellenzellen-
    Strings (kein Paragraph, kein Markup-Parsing) verwendet - dort würde ein Escaping
    Sonderzeichen wie '&' sichtbar als "&amp;" im PDF anzeigen statt sie normal darzustellen."""
    return _xml_escape(_wert(v))


def _euro_text(wert: str | None) -> str:
    """Formatiert eine hinterlegte Prüfungsgebühr (z. B. "12,00") mit Euro-Zeichen, oder
    "", wenn (noch) keine hinterlegt ist. Das Ergebnis ist XML-maskiert (wie _p_wert),
    weil die Gebühr in einen Paragraph geht."""
    return _xml_escape(gebuehr_text(wert))


def _wertungsnoten_tabelle_ed() -> Table:
    """Die kleine Punkte-Band-Tabelle (SUCHE/ANZEIGE/von 100 P.) - identisch auf jedem
    Bewertungsbogen, unabhängig von Leistungsklasse."""
    daten = [
        ["Wertungsnoten", "V = mind. 96%", "SG = 95–90%", "G = 89–80%", "B = 79–70%", "n.B. = 69–0%"],
        ["SUCHE", "60 – 58", "57 – 54", "53 – 48", "47 – 42", "41 – 0"],
        # ANZEIGE "V" ab 39 statt 38 (Codeprüfung 22.09., G10, Marcos Entscheidung): 96 %
        # von 40 sind aufgerundet 39 - 38 war aus der Original-Vorlage übernommen.
        ["ANZEIGE", "40 – 39", "38 – 36", "35 – 32", "31 – 28", "27 – 0"],
        ["von 100 P", "100 – 96", "95 – 90", "89 – 80", "79 – 70", "69 – 0"],
    ]
    tabelle = Table(daten, colWidths=[28 * mm] + [26.4 * mm] * 5)
    tabelle.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
        ("BACKGROUND", (0, 3), (-1, 3), colors.whitesmoke),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
        ("FONTNAME", (0, 3), (0, 3), _SCHRIFT_FETT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return tabelle


def _wertungsnoten_tabelle_dk() -> Table:
    """Die abschließende Gesamt-Prädikat-Tabelle (0-300 Punkte) am Ende eines DK-Bogens."""
    daten = [
        ["Prädikat", "V", "SG", "G", "B", "n.B."],
        ["von 300 P", "300 – 286", "285 – 270", "269 – 240", "239 – 210", "209 – 0"],
    ]
    tabelle = Table(daten, colWidths=[28 * mm] + [26.4 * mm] * 5)
    tabelle.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return tabelle


def _stammdaten_tabelle(t: dict) -> Table:
    hund = _p_wert(t["zwingername"])
    rufname = _p_wert(t["rufname_hund"])
    hund_text = f"{hund}, Rufname: „{rufname}“" if hund else f"Rufname: „{rufname}“"
    daten = [
        [Paragraph("Name HF:", _TEXT), Paragraph(f"{_p_wert(t['nachname'])}, {_p_wert(t['vorname'])}", _TEXT),
         Paragraph("Name Hund:", _TEXT), Paragraph(hund_text, _TEXT)],
        [Paragraph("Verein:", _TEXT), Paragraph(_p_wert(t["verein"]), _TEXT),
         Paragraph("Chip-Nr.:", _TEXT), Paragraph(_p_wert(t["chip_nr"]), _TEXT)],
        [Paragraph("Widerristhöhe:", _TEXT), Paragraph(f"{_p_wert(t['schulterhoehe_cm'])} cm" if t["schulterhoehe_cm"] else "", _TEXT),
         Paragraph("Geschlecht:", _TEXT), Paragraph(_p_wert(t["geschlecht"]), _TEXT)],
    ]
    # 28 mm: "Widerristhöhe:" braucht in DejaVu samt Polster gut 26 mm, bei 26 mm rutschte der
    # Doppelpunkt in eine eigene Zeile (A6-Prüfung, Marco 01.11.2026).
    tabelle = Table(daten, colWidths=[28 * mm, 60 * mm, 24 * mm, 58 * mm])
    tabelle.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
    ]))
    return tabelle


# Positions-Skizzen zum Einzeichnen des Verstecks - nachgebaut nach den neuen Vorlagen in
# pdf/ (Nutzerwunsch 24.09.): Trümmerfeld = Quadrat, Flächensuche = Rechteck mit grauem
# Mittelstreifen, Behältnisstrecke = gezeichnete, nummerierte Behälter (6/8/10 je LK).

# B21 (Marco 05.12.2026): Ist im Online-Bogen eine Position angegeben, wird sie in der Skizze markiert:
# Trümmerfeld und Fläche bekommen ein dünnes graues 3x3-Raster mit einem Kreuz im Feld (1-9 zeilenweise von
# links oben, wie im Web), beim Behältnis wird das Behältnis eingekreist. Ohne Angabe bleibt die Skizze leer
# wie bisher; die Größe der Zeichnung ändert sich nie (DK-Seite 2 ist knapp).
_SKIZZE_RASTER_FARBE = colors.Color(0.65, 0.65, 0.65)


def _raster_markieren(zeichnung: Drawing, x0: float, y0: float, breite: float, hoehe: float, feld) -> None:
    """Zeichnet das 3x3-Raster und ein Kreuz im Feld `feld` (1-9); andere Werte zeichnen nichts."""
    if not isinstance(feld, int) or isinstance(feld, bool) or not 1 <= feld <= 9:
        return
    zb, zh = breite / 3, hoehe / 3
    for i in (1, 2):
        zeichnung.add(Line(x0 + i * zb, y0, x0 + i * zb, y0 + hoehe, strokeWidth=0.4,
                           strokeColor=_SKIZZE_RASTER_FARBE, strokeDashArray=[2, 2]))
        zeichnung.add(Line(x0, y0 + i * zh, x0 + breite, y0 + i * zh, strokeWidth=0.4,
                           strokeColor=_SKIZZE_RASTER_FARBE, strokeDashArray=[2, 2]))
    zeile, spalte = divmod(feld - 1, 3)
    links, oben = x0 + spalte * zb, y0 + hoehe - zeile * zh
    rand = min(zb, zh) * 0.2
    for (xa, ya, xb, yb) in ((links + rand, oben - rand, links + zb - rand, oben - zh + rand),
                             (links + rand, oben - zh + rand, links + zb - rand, oben - rand)):
        zeichnung.add(Line(xa, ya, xb, yb, strokeWidth=1.6, strokeColor=colors.black))


def _skizze_truemmerfeld(feld: int | None = None) -> Drawing:
    seite = 34 * mm
    zeichnung = Drawing(seite + 2, seite + 2)
    zeichnung.add(Rect(1, 1, seite, seite, strokeWidth=1, fillColor=None))
    _raster_markieren(zeichnung, 1, 1, seite, seite, feld)
    return zeichnung


def _skizze_flaeche(feld: int | None = None) -> Drawing:
    # 24 mm hoch: damit passt DK-Seite 2 (Fläche + Behältnis + Gesamt) auch bei LK 2/3 mit
    # Verleitungs-Hinweisen noch auf eine A4-Seite.
    breite, hoehe, streifen = 70 * mm, 24 * mm, 3 * mm
    zeichnung = Drawing(breite + 2, hoehe + 2)
    zeichnung.add(Rect(1, 1, breite, hoehe, strokeWidth=1, fillColor=None))
    zeichnung.add(Rect(1, 1 + (hoehe - streifen) / 2, breite, streifen, strokeWidth=0, fillColor=colors.grey))
    _raster_markieren(zeichnung, 1, 1, breite, hoehe, feld)
    return zeichnung


def _skizze_behaeltnisse(anzahl: int, markiert: int | None = None) -> Drawing:
    """Zeichnet `anzahl` stilisierte Zylinder (Rechteck + Ellipse als Deckel) mit fetter
    Nummer - Ersatz für die frühere Textdarstellung "[1] [2] ...". 9 mm je Behälter,
    damit auch die 10 Behälter von LK 3 in die 100-mm-Spalte passen."""
    breite, hoehe, abstand, deckel = 8 * mm, 11 * mm, 1 * mm, 1.2 * mm
    zeichnung = Drawing(anzahl * (breite + abstand), hoehe + deckel + 2)
    for i in range(anzahl):
        x = i * (breite + abstand) + 1
        zeichnung.add(Rect(x, 1, breite, hoehe, rx=1.5 * mm, ry=1.5 * mm, strokeWidth=0.8, fillColor=colors.white))
        zeichnung.add(Ellipse(x + breite / 2, 1 + hoehe, breite / 2, deckel, strokeWidth=0.8, fillColor=colors.white))
        zeichnung.add(String(x + breite / 2, 1 + hoehe / 2 - 4, str(i + 1),
                             fontName=_SCHRIFT_FETT, fontSize=11, textAnchor="middle"))
        if markiert == i + 1:  # B21: angegebenes Behältnis eingekreist (Kreis um die Nummer)
            zeichnung.add(Ellipse(x + breite / 2, 1 + hoehe / 2, breite / 2 - 0.6, hoehe / 2 - 1.2,
                                  strokeWidth=1.8, strokeColor=colors.black, fillColor=None))
    return zeichnung


# Notiz zum Bewertungsbogen (Marco 18.11.2026, Online-Bogen im Web; die Notiz kommt über
# „Ergebnisse der Richter holen“ in die Datei): erscheint nur, wenn eine Notiz da ist, klein gesetzt in
# der rechten Spalte der Positionszeile (unter „Zu suchender Gegenstand“/Gesamtpunktzahl, neben
# der Skizze). Nur dort ist Platz, ohne dass die feste 2-Seiten-Aufteilung des Dreikampf-Bogens
# kippt: DK-Seite 2 hat kaum Reserve (ein zusätzlicher Kasten in voller Breite schob sie im
# ungünstigsten Fall auf eine 3. Seite). Es werden höchstens _NOTIZ_MAX_ZEILEN Zeilen gesetzt und nie
# mehr, als die Spalte unter dem übrigen Inhalt frei hat (mindestens 1); längere Notizen enden auf
# „…“, dazu steht - sobald Platz für eine zweite Zeile ist - der Hinweis auf die volle Notiz im Web.
_NOTIZ_MAX_ZEILEN = 4
_NOTIZ_SCHRIFTGROESSE = 7
_NOTIZ_ABSTAND = 1.5 * mm
_NOTIZ_BREITE = 60 * mm  # Spalte 70 mm abzüglich Polster, Spielraum für den fetten „Notiz:“
_NOTIZ_STIL = ParagraphStyle("SHSNotiz", parent=_STYLES["Normal"], fontSize=_NOTIZ_SCHRIFTGROESSE, leading=8.5)


def _notiz_bereinigen(notiz: str | None) -> str:
    """Notiz für den Druck: einheitliche Zeilenenden, Tabulator als Leerzeichen, übrige
    Steuerzeichen entfallen; nur Leerraum -> ""."""
    if not isinstance(notiz, str):
        return ""
    text = notiz.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    return "".join(z for z in text if z == "\n" or (z.isprintable() or z == " ")).strip()


def _notiz_zeilen(text: str, schrift: str, groesse: float, breite: float, max_zeilen: int) -> tuple[list[str], bool]:
    """Bricht `text` selbst um (Wörter, zu lange Wörter zeichenweise; Leerzeilen entfallen) und
    liefert höchstens `max_zeilen` Zeilen; die letzte endet bei Kürzung auf „…“. Zweiter Wert:
    wurde gekürzt. Selbst umbrechen statt dem Paragraph zu überlassen, damit die Zeilenzahl
    sicher feststeht (auch bei einem 500 Zeichen langen Wort ohne Leerzeichen)."""
    zeilen: list[str] = []
    for absatz in text.split("\n"):
        aktuell = ""
        for wort in absatz.split():
            while stringWidth(wort, schrift, groesse) > breite:
                # Wort länger als eine Zeile: so viele Zeichen, wie passen (mindestens eins).
                n = len(wort)
                while n > 1 and stringWidth(wort[:n], schrift, groesse) > breite:
                    n -= 1
                if aktuell:
                    zeilen.append(aktuell)
                    aktuell = ""
                zeilen.append(wort[:n])
                wort = wort[n:]
            kandidat = f"{aktuell} {wort}" if aktuell else wort
            if aktuell and stringWidth(kandidat, schrift, groesse) > breite:
                zeilen.append(aktuell)
                aktuell = wort
            else:
                aktuell = kandidat
        if aktuell:
            zeilen.append(aktuell)
    gekuerzt = len(zeilen) > max_zeilen
    if gekuerzt:
        zeilen = zeilen[:max_zeilen]
        letzte = zeilen[-1]
        while letzte and stringWidth(letzte + "…", schrift, groesse) > breite:
            letzte = letzte[:-1]
        zeilen[-1] = letzte.rstrip() + "…"
    return zeilen, gekuerzt


def _notiz_block(notiz: str | None, freie_hoehe: float) -> list:
    """Die Notiz als Flowables für die rechte Spalte der Positionszeile (siehe oben); leere Liste,
    wenn keine Notiz da ist. `freie_hoehe` (pt) ist der Platz unter dem übrigen Inhalt der Spalte
    bis zur Unterkante der (höheren) Skizzen-Spalte: so viele Zeilen (mindestens 1, höchstens
    _NOTIZ_MAX_ZEILEN) werden gesetzt, die Zeile ändert ihre Höhe nicht."""
    text = _notiz_bereinigen(notiz)
    if not text:
        return []
    platz = int((freie_hoehe - _NOTIZ_ABSTAND) // _NOTIZ_STIL.leading)
    max_zeilen = max(1, min(_NOTIZ_MAX_ZEILEN, platz))
    # „Notiz: “ gehört zur ersten Zeile (fett gesetzt, deshalb der Spielraum in _NOTIZ_BREITE).
    gesamt = "Notiz: " + text
    zeilen, gekuerzt = _notiz_zeilen(gesamt, _SCHRIFT, _NOTIZ_SCHRIFTGROESSE, _NOTIZ_BREITE, max_zeilen)
    if gekuerzt and max_zeilen >= 2:
        # Letzte Zeile für den Hinweis freihalten.
        zeilen, _ = _notiz_zeilen(gesamt, _SCHRIFT, _NOTIZ_SCHRIFTGROESSE, _NOTIZ_BREITE, max_zeilen - 1)
        if not zeilen[-1].endswith("…"):
            zeilen[-1] += "…"
    html = [_xml_escape(z) for z in zeilen]  # erst kürzen, dann maskieren (nie mitten in „&amp;“ trennen)
    if html[0].startswith("Notiz:"):
        html[0] = "<b>Notiz:</b>" + html[0][len("Notiz:"):]
    inhalt = "<br/>".join(html)
    if gekuerzt and max_zeilen >= 2:
        inhalt += "<br/><i>(gekürzt, vollständig im Web)</i>"
    return [Spacer(1, _NOTIZ_ABSTAND), Paragraph(inhalt, _NOTIZ_STIL)]


def _spaltenhoehe(elemente: list, breite: float) -> float:
    """Gesamthöhe der Flowables einer Tabellenspalte bei der gegebenen Inhaltsbreite."""
    return sum(e.wrap(breite, 10000 * mm)[1] for e in elemente)


def _gegenstand_eine_zeile(gegenstand: str, nummer: str) -> tuple[str, float, bool]:
    """(Text, Schriftgröße, gekürzt?) des Gegenstands für die Zeile unter den Behältnissen."""
    platz = 100 * mm - 12 - stringWidth("Gegenstand:     Kammer-Nr.: ", _SCHRIFT, _TEXT.fontSize)
    platz -= stringWidth(nummer, _SCHRIFT_FETT, _TEXT.fontSize) + 2
    ganz = " ".join(gegenstand.split())
    groesse = next((g for g in (_TEXT.fontSize, 8.5, 7.5, 6.5) if stringWidth(ganz, _SCHRIFT, g) <= platz), 6.5)
    kurz = ganz
    while stringWidth(kurz if kurz == ganz else kurz + "…", _SCHRIFT, groesse) > platz:
        kurz = kurz[:-1]
    return (ganz, groesse, False) if kurz == ganz else (kurz.rstrip() + "…", groesse, True)


def _kammer_text(kammer: int | None) -> str:
    return str(kammer) if isinstance(kammer, int) else "......."


def _gegenstand_im_behaeltnis(gegenstand: str | None, kammer: int | None) -> Paragraph:
    """Zeile „Gegenstand: … Kammer-Nr.: …“ unter den Behältnissen, immer genau eine Zeile hoch, damit der Bogen bei seinen
    Seiten bleibt: Ein langer Gegenstand wird kleiner gedruckt und erst dann mit „…“ gekürzt; ganz steht er dann oben auf
    dem Bogen (Marco 29.12.2026). Ohne Gegenstand oder Kammer bleiben Punkte zum Ausfüllen von Hand."""
    nummer = _kammer_text(kammer)
    text = "....................."
    if gegenstand and gegenstand.strip():
        zeile, groesse, _gekuerzt = _gegenstand_eine_zeile(gegenstand, nummer)
        text = f'<font size="{groesse}">{_xml_escape(zeile)}</font>'
    return Paragraph(f"Gegenstand: {text}&nbsp;&nbsp;&nbsp; Kammer-Nr.: " + (f"<b>{nummer}</b>" if isinstance(kammer, int) else nummer), _TEXT)


def _bewertungsabschnitt(disziplin: str, stufe: int, suche: int | None, anzeige: int | None, gegenstand: str | None,
                         mit_wertungsnoten: bool = True, notiz: str | None = None,
                         position: int | None = None, kammer: int | None = None, neue_po: bool = False) -> list:
    """Baut den kompletten "Bewertung <Disziplin>"-Block: Überschrift, ggf. Verleitungs-
    Hinweis, die beiden Bewertungsfelder (Suche/Anzeige) und die Positions-/Gesamtpunktzahl-
    Zeile mit der Positions-Skizze der Disziplin. `mit_wertungsnoten=False` lässt die
    Punkte-Band-Tabelle am Ende weg (DK-Seite 2: nur einmal unter der Behältnisstrecke,
    wie in der Vorlage). `notiz` (nur wenn vorhanden): kleiner Text „Notiz:“ in der rechten Spalte
    der Positionszeile, siehe _notiz_block; ohne Notiz bleibt der Abschnitt unverändert. `position`/`kammer`
    (B21): Angabe der Skizze aus dem Online-Bogen, markiert in der Skizze; ohne Angabe unverändert.
    `neue_po` (PO6): Verleitungs-Hinweis nach der neuen PO in der PDF-Fassung (VERLEITUNGEN_2027_PDF über
    verleitungen(neue_po, pdf=True)), in 7 Punkt (_HINWEIS_PO6). `gegenstand`: der dieser
    Disziplin zugeordnete, bei der Behältnisstrecke neben der Kammer-Nr. (Marco 25.12.2026: immer vordrucken)."""
    elemente: list = [Paragraph(f"Bewertung {_p_wert(disziplin)}", _ABSCHNITT)]
    hinweis = verleitungen(neue_po, pdf=True)[(disziplin, stufe)]
    if hinweis:
        elemente.append(Paragraph(_xml_escape(hinweis), _HINWEIS_PO6 if neue_po else _HINWEIS))

    kopf = Table(
        [["Suchleistung des Hundes (max. 60 P.)", "Anzeigeleistung des Hundes (max. 40 P.)"]],
        colWidths=[85 * mm, 85 * mm],
    )
    kopf.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
    ]))
    elemente.append(kopf)

    # Nutzerwunsch (21.09.): "Bei ED LK 1 Trümmerfeld ist das Feld zum eintragen doch
    # etwas schmal. Gerne etwas größer + Trennstrich zw. Suchleistung + Anzeige."
    # Betrifft technisch alle Disziplinen gleichermaßen (dieselbe Vorlage wird für
    # Trümmerfeld/Flächensuche/Behältnisstrecke gemeinsam genutzt, siehe Docstring oben) -
    # eigene Einschätzung: die Vergrößerung + der Trennstrich gelten daher einheitlich für
    # alle drei, nicht nur für Trümmerfeld. Höhe von 22mm auf 30mm vergrößert (mehr Platz
    # zum handschriftlichen Einzeichnen der Suchfläche); als zwei Zellen (statt einer
    # durchgehenden) angelegt, exakt so breit wie die Suchleistung/Anzeige-Kopfzeile
    # darüber (je 85mm) - GRID zeichnet dadurch automatisch eine durchgehende
    # Trennlinie genau zwischen beiden Bereichen.
    freiflaeche = Table([["", ""]], colWidths=[85 * mm, 85 * mm], rowHeights=[30 * mm])
    freiflaeche.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    elemente.append(freiflaeche)

    punktzahl = Table(
        [[Paragraph(f"<i>Punktzahl:</i> {_p_wert(suche)}", _TEXT), Paragraph(f"<i>Punktzahl:</i> {_p_wert(anzeige)}", _TEXT)]],
        colWidths=[85 * mm, 85 * mm],
    )
    punktzahl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 2 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2 * mm),
        ("LINEABOVE", (0, 0), (-1, 0), 1.2, colors.black),
    ]))
    elemente.append(punktzahl)

    gesamt = None if (suche is None or anzeige is None) else suche + anzeige
    gesamt_label = {
        "Trümmerfeld": "Trümmerfeldsuche:",
        "Flächensuche": "Flächensuche:",
        "Behältnisstrecke": "Behältnis:",
    }[disziplin]

    if disziplin == "Behältnisstrecke":
        links = [
            Paragraph("<b>Position Gegenstand im Behältnis-Nr.:</b>", _TEXT),
            Spacer(1, 1.5 * mm),
            _skizze_behaeltnisse(_BEHAELTNIS_POSITIONEN[stufe], position),
            Spacer(1, 2 * mm),
            _gegenstand_im_behaeltnis(gegenstand, kammer),
        ]
    else:
        skizze = _skizze_truemmerfeld(position) if disziplin == "Trümmerfeld" else _skizze_flaeche(position)
        links = [Paragraph("<b>Position Gegenstand:</b>", _TEXT), Spacer(1, 1.5 * mm), skizze]
    gesamt_feld = Table(
        [[Paragraph(f"<b>Gesamtpunktzahl<br/>{gesamt_label}</b>", _TEXT), Paragraph(_p_wert(gesamt), _TEXT_FETT)]],
        colWidths=[45 * mm, 25 * mm],
    )
    gesamt_feld.setStyle(TableStyle([("GRID", (1, 0), (1, 0), 0.8, colors.black), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    if disziplin == "Behältnisstrecke":
        rechts = [gesamt_feld]
    else:
        # "Zu suchender Gegenstand" rechts neben der Skizze (wie in der Vorlage): dort ist
        # neben der hohen Skizze Platz frei, ein langer, umbrechender Gegenstand macht den
        # Block dadurch nicht höher - wichtig, damit DK-Seite 2 nicht überläuft
        # (Verifikation 24.09.).
        rechts = [
            Paragraph(f"Zu suchender Gegenstand: {_p_wert(gegenstand) or '.....................'}", _TEXT),
            Spacer(1, 3 * mm),
            gesamt_feld,
        ]

    # Notiz (nur wenn vorhanden) in der rechten Spalte: nur der Platz bis zur Unterkante der linken
    # Spalte (Skizze) ist frei, die Höhe der Zeile bleibt so unverändert. Zellenbreiten: Spalte minus
    # je 6 pt Standard-Polster der Tabelle.
    if _notiz_bereinigen(notiz):
        frei = _spaltenhoehe(links, 100 * mm - 12) - _spaltenhoehe(rechts, 70 * mm - 12)
        rechts = rechts + _notiz_block(notiz, frei)
    fuss = Table([[links, rechts]], colWidths=[100 * mm, 70 * mm])
    fuss.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3 * mm)]))
    elemente.append(fuss)
    if mit_wertungsnoten:
        elemente.append(Spacer(1, 2 * mm))
        elemente.append(_wertungsnoten_tabelle_ed())

    return elemente


def _startnummer_box(t: dict) -> Table:
    """Kasten "Start-Nr." wie oben rechts auf Seite 1 (auch auf Seite 2 und den
    Disziplin-Blättern, damit jedes lose Blatt eindeutig zuzuordnen ist; Rückmeldung 10.11.2026)."""
    return Table([["Start-Nr.", _wert(t["startnummer"])]], colWidths=[22 * mm, 22 * mm],
                 style=TableStyle([("GRID", (0, 0), (-1, -1), 0.8, colors.black), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))


def _dk_folgeseiten_kopf(t: dict) -> Table:
    """Kopfzeile der DK-Seite 2 ("LK x  HF: ...  Hund: ...  Start-Nr."), wie in der Vorlage -
    damit die zweite Seite auch lose eindeutig einem Team zugeordnet werden kann."""
    hund = _p_wert(t["zwingername"])
    rufname = _p_wert(t["rufname_hund"])
    hund_text = f"{hund}, Rufname: „{rufname}“" if hund else f"Rufname: „{rufname}“"
    # HF und Hund untereinander über die volle Breite: beide Zeilen passen in die Höhe des
    # großen "LK x", lange Namen brechen so praktisch nie um und schieben Seite 2 nicht
    # auf eine dritte Seite (Verifikation 24.09.).
    kopf = Table(
        [[Paragraph(f"LK {_p_wert(t['stufe'])}", _LK_TITEL),
          [Paragraph(f"<b>HF:</b> {_p_wert(t['nachname'])}, {_p_wert(t['vorname'])}", _TEXT),
           Paragraph(f"<b>Hund:</b> {hund_text}", _TEXT)],
          _startnummer_box(t)]],
        colWidths=[25 * mm, 101 * mm, 44 * mm],
    )
    kopf.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return kopf


def _bewertungsbogen_story(t: dict, ergebnis: dict | None, veranstaltung: dict | None,
                           nur_disziplin: str | None = None) -> list:
    """Baut den vollständigen Bewertungsbogen (als reportlab-"Story") für einen
    Teilnehmer - je nach Art (ED/DK) mit einem bzw. drei Bewertungsabschnitten.

    `nur_disziplin` (nur DK, Wunsch 10.11.2026): baut stattdessen EIN Blatt für diese eine
    Disziplin - Kopf wie Seite 1, ein Bewertungsabschnitt mit Wertungsnoten-Tabelle unten,
    ohne GESAMT-Zeile -, damit jeder Richter seinen Stapel bekommt."""
    story: list = []

    kopf = Table(
        [[Paragraph("Bewertungsbogen SHS – Spürhundsport", _TITEL),
          _startnummer_box(t)]],
        colWidths=[124 * mm, 46 * mm],
    )
    kopf.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(kopf)

    if t["art"] == "DK":
        lk_zeile = Table(
            [[Paragraph(f"LK {_p_wert(t['stufe'])}", _LK_TITEL),
              Paragraph(f"<b>{_SUCHGEGENSTAENDE_TEXT[t['stufe']]}</b><br/><b>Dreikampf:</b> Trümmer, Fläche, Behältnisstrecke", _TEXT)]],
            colWidths=[30 * mm, 140 * mm],
        )
        story.append(lk_zeile)
    else:
        story.append(Paragraph(f"ED - LK {_p_wert(t['stufe'])}", _LK_TITEL))
        story.append(Paragraph(f"<b>Einzeldisziplin: {_p_wert(t['disziplin'])} – ein Suchgegenstand</b>", _TEXT))
        # Der Dreikampf listet seine Gegenstände immer oben auf, die übrigen Disziplinen drucken sie im Block umbrochen.
        if t["disziplin"] == "Behältnisstrecke" and (gegenstand := (gegenstand_fuer_disziplin(t, "Behältnisstrecke") or "").strip()):
            if _gegenstand_eine_zeile(gegenstand, _kammer_text(ergebnis.get(KAMMER_SPALTE) if ergebnis else None))[2]:
                story.append(Paragraph(f"zu suchender Gegenstand: {_p_wert(gegenstand)}", _TEXT))

    story.append(Spacer(1, 3 * mm))
    story.append(_stammdaten_tabelle(t))

    disziplinen = disziplinen_von(t)

    if t["art"] == "DK":
        # Listet alle drei Gegenstände (nach Position 1-3, wie erfasst) auf - die konkrete
        # Disziplin-Zuordnung erscheint dabei nur, wenn der Gegenstand tatsächlich einer
        # Disziplin zugeordnet ist ("frei" = keine Zuordnung = keine Klammerangabe).
        # LK 1 hat einen Gegenstand für alle drei Disziplinen (Frage 80/81, 24.12.2026): eine Zeile ohne Klammer.
        # Sind mehrere verschiedene erfasst, stehen alle da - nichts still weglassen.
        if t["stufe"] == 1 and len(verschiedene_gegenstaende(t)) <= 1:
            story.append(Paragraph(f"1. zu suchender Gegenstand: {_p_wert(dk_lk1_gegenstand(t)) or '.....'}", _TEXT))
        else:
            for i, feld in enumerate(_GEGENSTAND_FELDER, start=1):
                zugeordnete_disziplin = t.get(f"{feld}_disziplin")
                zusatz = f" ({_p_wert(zugeordnete_disziplin)})" if zugeordnete_disziplin else ""
                story.append(Paragraph(f"{i}. zu suchender Gegenstand: {_p_wert(t[feld]) or '.....'}{zusatz}", _TEXT))
        story.append(Spacer(1, 2 * mm))

    neue_po = _neue_po(veranstaltung)  # PO6: Verleitungs-Hinweise nach dem Veranstaltungsdatum
    einzelpunkte: dict[str, tuple[int | None, int | None]] = {}
    for disziplin in disziplinen:
        s_spalte, a_spalte = DISZIPLIN_SPALTEN[disziplin]
        einzelpunkte[disziplin] = (
            ergebnis[s_spalte] if ergebnis else None,
            ergebnis[a_spalte] if ergebnis else None,
        )

    def abschnitt(disziplin: str, mit_wertungsnoten: bool = True) -> list:
        # Zu dieser Disziplin gehört nur der Gegenstand, der ihr auch tatsächlich
        # zugeordnet ist (siehe gegenstand_fuer_disziplin) - gilt einheitlich für ED und DK.
        suche, anzeige = einzelpunkte[disziplin]
        # Notiz der Disziplin (Web-Bogen); .get, weil ältere Dateien/Aufrufer die Spalte nicht kennen.
        notiz = ergebnis.get(NOTIZ_SPALTEN[disziplin]) if ergebnis else None
        # Skizze (B21) ebenso mit .get; die Kammer gibt es nur bei der Behältnisstrecke.
        position = ergebnis.get(POSITION_SPALTEN[disziplin]) if ergebnis else None
        kammer = ergebnis.get(KAMMER_SPALTE) if ergebnis and disziplin == "Behältnisstrecke" else None
        return _bewertungsabschnitt(
            disziplin, t["stufe"], suche, anzeige, gegenstand_fuer_disziplin(t, disziplin), mit_wertungsnoten,
            notiz=notiz, position=position, kammer=kammer, neue_po=neue_po,
        )

    verein = veranstaltung["verein"] if veranstaltung else ""
    datum = _datum_kurz(veranstaltung["datum"]) if veranstaltung else ""
    fusszeile = [
        Spacer(1, 4 * mm),
        Paragraph(f"austragender Verein: {_p_wert(verein)} &nbsp;&nbsp;&nbsp; Datum: {datum}", _TEXT),
    ]

    status_abk = _status_abkuerzung(ergebnis)
    if t["art"] == "DK" and nur_disziplin is not None:
        story.append(KeepTogether(abschnitt(nur_disziplin)))
        story.extend(fusszeile)
        return story
    if t["art"] == "DK":
        # Feste Seitenaufteilung wie in der Vorlage (Nutzerwunsch 24.09.): Seite 1 =
        # Stammdaten + Trümmerfeld + Fußzeile, Seite 2 = Kopfzeile "LK x HF/Hund" +
        # Flächensuche + Behältnisstrecke + Gesamt. Ein DK-Bogen hat damit immer genau
        # 2 Seiten - beim beidseitigen Druck des Sammel-PDFs steht so nie ein anderes Team
        # auf der Rückseite.
        # Passt eine Seite nicht (sehr lange Angaben, Notizen), wird sie etwas verkleinert statt eine weitere zu beginnen.
        seite_1 = [*story, *abschnitt("Trümmerfeld"), *fusszeile]
        story = [KeepInFrame(0, 0, seite_1, mode="shrink"), PageBreak()]
        seite_2 = [_dk_folgeseiten_kopf(t), *abschnitt("Flächensuche", mit_wertungsnoten=False),
                   *abschnitt("Behältnisstrecke"), Spacer(1, 3 * mm)]
        vollstaendig = all(einzelpunkte[d][0] is not None and einzelpunkte[d][1] is not None for d in ALLE_DISZIPLINEN)
        gesamt_zeile = ["Pkt. Trümmer", "Pkt. Fläche", "Pkt. Behältnis", "GESAMT"]
        werte_zeile = [
            _wert(sum(einzelpunkte[d]) if None not in einzelpunkte[d] else None) for d in ALLE_DISZIPLINEN
        ]
        grund_text = _abbruch_grund_text(ergebnis, _neue_po(veranstaltung))
        if grund_text is not None and _neue_po(veranstaltung):
            werte_zeile = ["-" if p is None else str(p) for p in teilpunkte_je_disziplin(ergebnis, True).values()]
        if grund_text is not None:
            # R7: Teilbewertung - Summe der eingetragenen Punkte und Eintrag laut PO.
            summe = sum(v or 0 for d in ALLE_DISZIPLINEN for v in einzelpunkte[d])
            werte_zeile.append(Paragraph(f"{summe} ({status_abk})<br/>{grund_text}", _ZELLE_KLEIN_MITTIG))
        elif status_abk is not None:
            # Disqualifiziert/Abbruch (Codeprüfung 22.09., M3): keine aus Punkten berechnete
            # Wertnote - wie in berechne_auswertung(). Die Einzelpunkte oben bleiben als
            # Dokumentation der Richterbewertung bewusst stehen (Marcos Entscheidung).
            werte_zeile.append(Paragraph(f"{_p_wert(_status_text(ergebnis, status_abk, _neue_po(veranstaltung)))} ({status_abk})",
                                         _ZELLE_KLEIN_MITTIG))
        elif vollstaendig:
            gesamt = sum(sum(einzelpunkte[d]) for d in ALLE_DISZIPLINEN)
            wertnote = berechne_wertnote_dk(
                sum(einzelpunkte["Trümmerfeld"]), sum(einzelpunkte["Flächensuche"]), sum(einzelpunkte["Behältnisstrecke"])
            )
            werte_zeile.append(f"{gesamt}  ({wertnote.abkuerzung})")
        else:
            werte_zeile.append("")
        # Mit Status steht rechts der ganze Grund: breitere Spalte, damit er in eine Zeile passt (Funktionstest 02.01.2027).
        breiten = [42.5 * mm] * 4 if status_abk is None else [27 * mm] * 3 + [89 * mm]
        gesamt_tabelle = Table([gesamt_zeile, werte_zeile], colWidths=breiten)
        gesamt_tabelle.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            # R7: Die GESAMT-Zelle mit Abbruchgrund ist mehrzeilig - Nachbarwerte mittig.
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        seite_2 += [gesamt_tabelle, Spacer(1, 2 * mm), _wertungsnoten_tabelle_dk()]
        story.append(KeepInFrame(0, 0, seite_2, mode="shrink"))
        return story

    story.append(KeepTogether(abschnitt(t["disziplin"])))
    if status_abk is not None:
        # ED bei Disqualifiziert/Abbruch (Marcos Entscheidung 22.09., Nachtrag zu M3): die
        # Gesamtpunktzahl der Disziplin oben bleibt wie beim DK-Bogen als Dokumentation
        # stehen, darunter derselbe Status wie im DK-GESAMT-Feld - sonst sähe der Bogen
        # wie ein normal bewerteter aus.
        story.append(Spacer(1, 3 * mm))
        grund_text = _abbruch_grund_text(ergebnis, _neue_po(veranstaltung))
        if grund_text is not None:  # R7: Teilbewertung
            summe = sum(v or 0 for v in einzelpunkte[t["disziplin"]])
            status_inhalt = f"{summe} Punkte – {grund_text} ({status_abk})"
        else:
            status_inhalt = f"{_status_text(ergebnis, status_abk, _neue_po(veranstaltung))} ({status_abk})"
        status_tabelle = Table(
            [["ERGEBNIS", status_inhalt]],
            colWidths=[42.5 * mm, 127.5 * mm],
        )
        status_tabelle.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
            ("BACKGROUND", (0, 0), (0, 0), colors.whitesmoke),
            ("FONTNAME", (0, 0), (-1, -1), _SCHRIFT_FETT),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ]))
        story.append(status_tabelle)

    story.extend(fusszeile)
    return story


def erstelle_bewertungsbogen_pdf(conn: sqlite3.Connection, teilnehmer_id: int, pfad: str,
                                 je_disziplin: bool = False) -> None:
    """Erzeugt den Bewertungsbogen für genau einen Teilnehmer als eigene PDF-Datei.

    `je_disziplin` (Wunsch 10.11.2026, nur Dreikampf): statt des 2-Seiten-Bogens drei Blätter
    (Trümmerfeld, Flächensuche, Behältnisstrecke) wie in der Sammel-PDF; bei ED ohne Wirkung."""
    t = next(x for x in list_teilnehmer(conn) if x["id"] == teilnehmer_id)
    ergebnis_row = conn.execute("SELECT * FROM ergebnisse WHERE teilnehmer_id = ?", (teilnehmer_id,)).fetchone()
    veranstaltung = get_veranstaltung(conn)
    ergebnis = dict(ergebnis_row) if ergebnis_row else None

    dokument = SimpleDocTemplate(pfad, pagesize=A4, topMargin=14 * mm, bottomMargin=14 * mm, leftMargin=20 * mm, rightMargin=20 * mm)
    if je_disziplin and t["art"] == "DK":
        story: list = []
        for i, disziplin in enumerate(ALLE_DISZIPLINEN):
            if i > 0:
                story.append(PageBreak())
            story.extend(_bewertungsbogen_story(t, ergebnis, veranstaltung, nur_disziplin=disziplin))
        dokument.build(story)
    else:
        dokument.build(_bewertungsbogen_story(t, ergebnis, veranstaltung))


def _disziplin_benutzt(ergebnis: dict | None, disziplin: str) -> bool:
    """Hat die Disziplin eine Eintragung (Suche, Anzeige, Skizzen-Angabe oder Notiz mit Inhalt)?"""
    if not ergebnis:
        return False
    if any(ergebnis.get(spalte) is not None for spalte in DISZIPLIN_SPALTEN[disziplin]):
        return True
    skizze = (POSITION_SPALTEN[disziplin],) + ((KAMMER_SPALTE,) if disziplin == "Behältnisstrecke" else ())
    if any(ergebnis.get(spalte) is not None for spalte in skizze):
        return True
    return bool((ergebnis.get(NOTIZ_SPALTEN[disziplin]) or "").strip())


def erstelle_alle_bewertungsboegen_pdf(
    conn: sqlite3.Connection, pfad, erlaubte_labels: set[str] | None = None,
    je_disziplin: bool = False, teilnehmer_ids: set[int] | None = None,
    nur_benutzte_disziplinen: bool = False,
) -> int:
    """Erzeugt EINE Sammel-PDF mit dem Bewertungsbogen jedes Teilnehmers (sortiert nach
    Startnummer, wie die Teilnehmerliste) - praktisch zum Ausdrucken für alle Richter auf
    einmal. Gibt die Anzahl enthaltener Bögen zurück.

    `erlaubte_labels` (Nutzerwunsch 21.09.: "Das PDF enthält jetzt alle LK + Disziplinen.
    Auf einmal ein Doppelseitiger Druck führt dann dazu, dass ich bei den ED auf der
    Rückseite ein anderes Team habe. [...] ggf. auch nur Auswählbar, welche LK/Disziplin
    ich gedruckt haben will?") schränkt die Sammel-PDF optional auf die genannten Art/LK-
    Labels ein (wie leistungsklasse_label() sie liefert, z. B. "DK LK 1", "Trümmer LK 2"
    - siehe BewertungsbogenAuswahlDialog in desktop_dialoge.py). None
    (Standard) bedeutet ALLE Teilnehmer; ein leeres Set bedeutet keine (der Dialog lässt OK
    dann gar nicht zu, Desktop-Prüfung 14.10.2026, Teil 6 Nr. 6).

    `je_disziplin` (Wunsch 10.11.2026): Dreikampf-Teilnehmer bekommen statt des 2-Seiten-
    Bogens drei Blätter (Trümmerfeld, Flächensuche, Behältnisstrecke), nach Disziplin
    sortiert - erst alle Trümmer-Blätter nach Startnummer, dann alle Fläche, dann alle
    Behältnis -, damit jeder Richter seinen Stapel bekommt. Einzeldisziplinen (ED) bleiben
    unverändert und stehen vorweg. Die Rückgabe zählt die Teilnehmer, nicht die Blätter.

    `teilnehmer_ids` (Web, 18.11.2026: „Benutzte Bögen als PDF“): schränkt zusätzlich auf diese
    Teilnehmer-IDs ein; die Reihenfolge bleibt die der Teilnehmerliste. None = alle, ein leeres
    Set = keiner (dann steht nur der Hinweis „Keine Teilnehmer erfasst.“ im PDF).

    `nur_benutzte_disziplinen` (Web, UX-Test 19.11.2026, G1: „leere Seiten“ im Sammel-PDF): Ein TEILWEISE
    bewerteter Dreikampf ohne Status bekommt nur die Blätter der Disziplinen mit Eintragung (Suche,
    Anzeige oder Notiz), je Teilnehmer in Disziplin-Reihenfolge. Den ganzen 2-Seiten-Bogen bekommt er,
    wenn Disqualifiziert oder Abbruch gesetzt ist oder alle Disziplinen eingetragen sind (nur dort
    stehen Status, Teilsumme, GESAMT und Wertnote) und wenn gar keine Disziplin benutzt ist.
    Einzeldisziplinen unverändert. Hat Vorrang vor `je_disziplin`.

    `pfad` darf auch ein Datei-Objekt (z. B. io.BytesIO) sein, wie bei reportlab üblich."""
    teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)
    if erlaubte_labels is not None:
        teilnehmer = [t for t in teilnehmer if leistungsklasse_label(t) in erlaubte_labels]
    if teilnehmer_ids is not None:
        teilnehmer = [t for t in teilnehmer if t["id"] in teilnehmer_ids]
    veranstaltung = get_veranstaltung(conn)
    ergebnis_rows = {r["teilnehmer_id"]: dict(r) for r in conn.execute("SELECT * FROM ergebnisse").fetchall()}

    dokument = SimpleDocTemplate(pfad, pagesize=A4, topMargin=14 * mm, bottomMargin=14 * mm, leftMargin=20 * mm, rightMargin=20 * mm)
    # Blätter als (Teilnehmer, Disziplin oder None) in Druckreihenfolge.
    blaetter: list[tuple[dict, str | None]] = []
    if nur_benutzte_disziplinen:
        for t in teilnehmer:
            if t["art"] != "DK":
                blaetter.append((t, None))
                continue
            ergebnis = ergebnis_rows.get(t["id"]) or {}
            benutzt = [d for d in ALLE_DISZIPLINEN if _disziplin_benutzt(ergebnis, d)]
            # Der ganze Bogen, wenn er mehr zeigt als die Einzelblätter: Status (Disqualifiziert/
            # Abbruch mit Grund und Teilsumme) und GESAMT/Wertnote stehen nur dort.
            ganzer_bogen = (not benutzt or len(benutzt) == len(ALLE_DISZIPLINEN)
                            or ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"))
            if ganzer_bogen:
                blaetter.append((t, None))
            else:
                blaetter.extend((t, d) for d in benutzt)
    elif je_disziplin:
        blaetter = [(t, None) for t in teilnehmer if t["art"] != "DK"]
        for disziplin in ALLE_DISZIPLINEN:
            blaetter.extend((t, disziplin) for t in teilnehmer if t["art"] == "DK")
    else:
        blaetter = [(t, None) for t in teilnehmer]
    story: list = []
    for i, (t, disziplin) in enumerate(blaetter):
        if i > 0:
            story.append(PageBreak())
        story.extend(_bewertungsbogen_story(t, ergebnis_rows.get(t["id"]), veranstaltung, nur_disziplin=disziplin))
    if not story:
        story = [Paragraph("Keine Teilnehmer erfasst.", _TEXT)]
    dokument.build(story)
    return len(teilnehmer)


# --- Etiketten für die Behältnisse (Gegenstände einsammeln) ------------------

def _text_passend(text: str, schrift: str, groesse: float, max_breite: float, min_groesse: float = 6) -> tuple[str, float]:
    """Verkleinert die Schrift schrittweise, bis der Text in `max_breite` passt; reicht auch
    die Mindestgröße nicht, wird er mit "…" gekürzt (die Etikettengröße ist fest)."""
    while stringWidth(text, schrift, groesse) > max_breite and groesse > min_groesse:
        groesse -= 0.5
    while stringWidth(text, schrift, groesse) > max_breite and len(text) > 1:
        text = text[:-2] + "…"
    return text, groesse


def behaeltnis_etiketten_teilnehmer(conn: sqlite3.Connection) -> list[dict]:
    """Teilnehmer mit Behältnisstrecke (DK und ED Behältnisstrecke), nach Startnummer."""
    return [t for t in list_teilnehmer(conn, nur_teilnehmende=True)
            if t["art"] == "DK" or t["disziplin"] == "Behältnisstrecke"]


def erstelle_behaeltnis_etiketten_pdf(
    conn: sqlite3.Connection, pfad: str, breite_mm: float = 70, hoehe_mm: float = 37,
    rand_links_mm: float = 0, rand_oben_mm: float = 0, schnittlinien: bool = False,
) -> int:
    """Etiketten zum Beschriften der Behältnisse, in die die Gegenstände eingesammelt werden
    (Wunsch 10.11.2026): ein Etikett je Hund mit Startnummer, Name, Hund, Prüfung/Disziplin
    und dem Gegenstand der Behältnisstrecke. Gibt die Anzahl der Etiketten zurück.

    Die Größe der Klebefelder ist einstellbar (`breite_mm` x `hoehe_mm`); Spalten und Zeilen
    ergeben sich aus der A4-Seite abzüglich der Ränder. Etikettenbogen (Standard): die Felder
    sitzen auf dem Raster des Bogens, ohne Linien. `schnittlinien=True` für normales Papier:
    gestrichelter Rahmen um jedes Etikett zum Ausschneiden."""
    seite_b, seite_h = A4
    b, h = breite_mm * mm, hoehe_mm * mm
    links, oben = rand_links_mm * mm, rand_oben_mm * mm
    spalten = int((seite_b - links + 0.01) // b)
    zeilen = int((seite_h - oben + 0.01) // h)
    if spalten < 1 or zeilen < 1:
        raise ValueError("Das Etikett ist größer als die Seite (Breite/Höhe/Rand prüfen).")

    teilnehmer = behaeltnis_etiketten_teilnehmer(conn)
    c = rl_canvas.Canvas(pfad, pagesize=A4)
    pro_seite = spalten * zeilen
    for i, t in enumerate(teilnehmer):
        if i and i % pro_seite == 0:
            c.showPage()
        platz = i % pro_seite
        x = links + (platz % spalten) * b
        y = seite_h - oben - (platz // spalten + 1) * h
        if schnittlinien:
            c.saveState()
            c.setDash(2, 2)
            c.setLineWidth(0.6)
            c.setStrokeColor(colors.grey)
            c.rect(x, y, b, h)
            c.restoreState()
        innen = min(2.5 * mm, b / 10, h / 10)
        voll = b - 2 * innen
        gegenstand = gegenstand_fuer_disziplin(t, "Behältnisstrecke") or (t["gegenstand_1"] if t["art"] == "ED" else None)
        # Bei ED nennt das Label die Disziplin schon ("Behältnisse LK 1"), bei DK nicht.
        pruefung = _wert(leistungsklasse_label(t)) + (" – Behältnis" if t["art"] == "DK" else "")
        hund = f"Hund: {_wert(t['rufname_hund'])}"
        # Die Reihenfolge ist die Wichtigkeit: der Gegenstand ist der Zweck des Etiketts und
        # steht deshalb gleich unter der Startnummer. Auf niedrigen Etiketten (< 28 mm) teilen
        # sich Hund und Prüfung eine Zeile.
        zeilen_text = [
            (f"Nr. {_wert(t['startnummer'])}", _SCHRIFT_FETT, 20),
            (f"Gegenstand: {_wert(gegenstand) or '..............'}", _SCHRIFT_FETT, 11),
            (f"{_wert(t['nachname'])}, {_wert(t['vorname'])}", _SCHRIFT_FETT, 11),
        ]
        if hoehe_mm < 28:
            zeilen_text.append((f"{hund} · {pruefung}", _SCHRIFT, 9))
        else:
            zeilen_text += [(hund, _SCHRIFT, 10), (pruefung, _SCHRIFT, 9)]
        # Alle Schriftgrößen gemeinsam an die Etikettenhöhe anpassen, damit keine Zeile wegfällt.
        bedarf = sum(g * 1.3 for _t, _s, g in zeilen_text)
        faktor = min(1.0, (h - 2 * innen) / bedarf)
        text_y = y + h - innen
        for text, schrift, groesse in zeilen_text:
            groesse = max(groesse * faktor, 5.5)
            text, groesse = _text_passend(text, schrift, groesse, voll, min_groesse=5)
            text_y -= groesse * 1.05
            c.setFont(schrift, groesse)
            c.drawString(x + innen, text_y, text)
            text_y -= groesse * 0.25
    if not teilnehmer:
        c.setFont(_SCHRIFT, 10)
        c.drawString(20 * mm, seite_h - 20 * mm, "Keine Teilnehmer mit Behältnisstrecke erfasst.")
    c.save()
    return len(teilnehmer)


# --- Ergebnisliste -----------------------------------------------------------

def _gleichstand_hinweise(gruppe: list, startnummer_je_id: dict) -> list[str]:
    """Marco 15.12.2026 (neue PO 15.3): Sätze unter der Tabelle einer Leistungsklasse, wenn sich
    Bestandene einen Platz teilen (gleiche Punkte und gleiche Suchpunkte) oder die Suchpunkte über
    die Reihenfolge entschieden haben - Wortlaut wie der Hinweis unter der Auswertung am Bildschirm, der
    ebenfalls jeden geteilten Platz nennt (Marco 16.12.2026). Text bereits maskiert."""
    def name(t) -> str:
        nachname, _, vorname = t.name.partition(", ")
        text = _p_wert(f"{vorname} {nachname}".strip())
        nummer = startnummer_je_id.get(t.id)
        return text + (f" (Nr. {_p_wert(nummer)})" if nummer is not None else "")

    plaetze: dict[int, list] = {}
    for t in gruppe:
        if t.bestanden and t.platzierung is not None:
            plaetze.setdefault(t.platzierung, []).append(t)
    saetze = [
        gleichstand_satz(platz, ", ".join(name(t) for t in teams), teams[0].gesamtpunkte, teams[0].suchpunkte)
        for platz, teams in sorted(plaetze.items()) if len(teams) > 1
    ]
    for gruppen in suchpunkte_entschieden(gruppe).values():
        teile = []
        for g in gruppen:
            je_platz: dict = {}
            for t in g:
                je_platz.setdefault(t.platzierung, []).append(t)
            teile.append(" vor ".join(" und ".join(name(t) for t in teams) + f" (Suche {teams[0].suchpunkte})"
                                      for teams in je_platz.values()))
        saetze.append("Bei gleicher Punktzahl entschied die Suchleistung: " + "; ".join(teile) + ".")
    return saetze


#: Spalten der Ergebnisliste: Platz, Start-Nr., Name, Hund, Gesamtpunkte, Wertnote (B9b, Marco 16.12.2026).
#: Zusammen 169 mm, das passt in den Rahmen (174 mm Satzbreite abzüglich 2 x 6 pt Innenabstand). Die Wertnote
#: braucht 36 mm, damit „Hundes/Hundeführers“ im Abbruch- bzw. DQ-Eintrag nicht mitten im Wort bricht; Platz
#: bricht „(Stechen offen)“ in eine zweite Zeile um.
ERGEBNISLISTE_SPALTEN = [22 * mm, 18 * mm, 40 * mm, 26 * mm, 27 * mm, 36 * mm]
#: Kennzeichnung der Gesamtpunkte bei Abbruch mit Teilbewertung (B9e, Marco 16.12.2026).
ERGEBNISLISTE_TEILBEWERTUNG = "(Teilbewertung)"


def erstelle_ergebnisliste_pdf(conn: sqlite3.Connection, pfad: str, leistungsklasse: str | None = None) -> None:
    """Gerankte Ergebnisliste je Leistungsklasse (Platzierung, Startnummer, Name, Hund,
    Gesamtpunkte, Wertnote) - "nicht Bestanden"-Teilnehmer erscheinen ohne Platzzahl,
    zählen aber weiterhin bei "von X Startern" mit (siehe shs_core.berechne_rangliste).

    `leistungsklasse` (Label wie "Fläche LK 1", siehe leistungsklasse_label)
    beschränkt die Liste auf diese eine Leistungsklasse - genutzt vom Druck-Button im
    Auswertungs-Tab, der den dort gesetzten Art/LK-Filter übernimmt (Nutzerwunsch 23.09.).
    Die Platzierungen ändern sich dadurch nicht, sie gelten ohnehin je Leistungsklasse.

    Fehlen in den gedruckten Prüfungen noch Ergebnisse, steht oben „Zwischenstand“ (UX-Test 12/2026)."""
    veranstaltung = get_veranstaltung(conn)
    fertig, ausstehend = berechne_auswertung(conn)
    teilnehmer_je_id = {str(t["id"]): t for t in list_teilnehmer(conn)}
    startnummer_je_id = {tid: t["startnummer"] for tid, t in teilnehmer_je_id.items()}
    neue_po = _neue_po(veranstaltung)  # Gleichstand-Hinweise nur nach der PO ab 01.01.2027

    story: list = []
    titel = "Ergebnisliste"
    if veranstaltung:
        titel += f" – {_p_wert(veranstaltung['verein'])} ({_datum_kurz(veranstaltung['datum'])})"
    story.append(Paragraph(titel, _TITEL))
    # Kopf mit Verein (im Titel) und Richtern aus den Termindaten (Marco 24.12.2026); ohne Richter keine leere Zeile.
    richter = [" ".join(_wert((veranstaltung or {}).get(f"wertungsrichter_{n}")).split()) for n in range(1, 6)]
    if any(richter):
        story.append(Paragraph(f"Richter: {', '.join(_p_wert(name) for name in richter if name)}", _TEXT))

    leistungsklassen = sortiere_pruefungen({t.leistungsklasse for t in fertig}
                                           | {leistungsklasse_label(t) for t in ausstehend})
    if leistungsklasse is not None:
        leistungsklassen = [lk for lk in leistungsklassen if lk == leistungsklasse]
    fehlen = sum(leistungsklasse_label(t) in leistungsklassen for t in ausstehend)
    if fehlen:
        story.append(Paragraph("Zwischenstand – " + (
            "es fehlt noch 1 Ergebnis" if fehlen == 1 else f"es fehlen noch {fehlen} Ergebnisse"), _TEXT_FETT))
    story.append(Spacer(1, 2 * mm))
    if not leistungsklassen:
        story.append(Paragraph("Keine Teilnehmer erfasst.", _TEXT))

    for lk in leistungsklassen:
        ueberschrift = Paragraph(_p_wert(lk), _ABSCHNITT)
        gruppe = sorted(
            (t for t in fertig if t.leistungsklasse == lk),
            key=lambda t: (t.platzierung is None, t.platzierung or 0),
        )
        # B9b (UX-Test 12/2026, Marco 16.12.2026): Spalte „Hund“ (Rufname) nach dem Namen - ein
        # Hundeführer mit zwei Hunden steht sonst zweimal ohne Unterschied in der Liste.
        daten = [["Platz", "Start-Nr.", "Name", "Hund", "Gesamtpunkte", "Wertnote"]]
        for t in gruppe:
            # S1 (03.10.2026): "(Stechen offen)" / "(nach Stechen)" über shs_core.platz_text.
            # UX-Test 02.10.2026, K3: ohne Platz "nB" nur bei echtem Nichtbestehen.
            platz = platz_text(t) or _PLATZ_OHNE_RANG.get(t.wertnote.abkuerzung, NICHT_BESTANDEN_ABK)
            # Bei Disqualifiziert/Abbruch "–" statt einer irreführenden "0" (wie im
            # Auswertungs-Tab der Desktop-App).
            # R7: bei Teilbewertung (Abbruch mit Grund) die Summe der Teilpunkte.
            if t.wertnote.teilbewertung:
                # B9e (Marco 16.12.2026): als Teilbewertung kennzeichnen, klein in einer zweiten Zeile, damit es
                # in die Spalte passt.
                punkte = Paragraph(f"{t.gesamtpunkte}<br/><font size='8'>{ERGEBNISLISTE_TEILBEWERTUNG}</font>",
                                   _TABELLE_ZELLE)
                wertnote_text = Paragraph(_p_wert(f"{t.wertnote.notentext} ({t.wertnote.abkuerzung})"), _TABELLE_ZELLE)
            else:
                punkte = "–" if t.wertnote.abkuerzung in _STATUS_TEXT else str(t.gesamtpunkte)
                # PO5: der DQ-Grund laut PO kann lang sein - umbrechen wie bei der Teilbewertung.
                wertnote_text = Paragraph(_p_wert(f"{t.wertnote.notentext} ({t.wertnote.abkuerzung})"), _TABELLE_ZELLE)
            rufname = (teilnehmer_je_id.get(t.id) or {}).get("rufname_hund")
            # Platz als Paragraph: „12. von 120 (Stechen offen)“ bricht in der schmaleren Spalte um.
            daten.append([Paragraph(_p_wert(platz), _TABELLE_ZELLE), _wert(startnummer_je_id.get(t.id)),
                          Paragraph(_p_wert(t.name), _TABELLE_ZELLE), Paragraph(_p_wert(rufname), _TABELLE_ZELLE),
                          punkte, wertnote_text])
        if len(daten) > 1:
            tabelle = Table(daten, colWidths=ERGEBNISLISTE_SPALTEN, repeatRows=1)
            tabelle.setStyle(TableStyle([
                # Alle Zellen oben ausgerichtet, auch wenn Name, Hund oder Wertnote umbrechen.
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]))
            story.append(_MitUeberschrift(ueberschrift, tabelle))
            if neue_po:
                hinweise = _gleichstand_hinweise(gruppe, startnummer_je_id)
                if hinweise:
                    story.append(Spacer(1, 1 * mm))
                    story.extend(Paragraph(f"<i>{satz}</i>", _HINWEIS) for satz in hinweise)
        offene = [t for t in ausstehend if leistungsklasse_label(t) == lk]
        if offene:
            # UX-Test 02.10.2026, K2: "Vorname Nachname; …" (siehe AuswertungTab).
            namen = "; ".join(f"{_p_wert(t['vorname'])} {_p_wert(t['nachname'])}" for t in offene)
            abstand = Spacer(1, 1 * mm)
            hinweis = Paragraph(f"<i>Noch ohne vollständiges Ergebnis: {namen}</i>", _HINWEIS)
            story.extend([abstand, hinweis] if gruppe else [_MitUeberschrift(ueberschrift, abstand, hinweis)])
            if gruppe:
                # UX-Test 02.10.2026, K9: "von x" erklären, solange noch jemand offen ist.
                story.append(Paragraph(
                    f"<i>„von {len(gruppe)}“ in der Platz-Spalte zählt nur Starter mit vollständigem "
                    f"Ergebnis – {len(offene)} noch offen.</i>", _HINWEIS,
                ))
        story.append(Spacer(1, 3 * mm))

    _liste_bauen(story, pfad)


# Physische Etikettengröße wie vom Verein vorgegeben: Lang = 17 cm, Hoch ursprünglich
# 2 cm (je Teilnehmer EIN zweizeiliges Etikett dieser Größe, siehe
# erstelle_ergebnisliste_etiketten_pdf unten). Die Spaltenbreiten müssen sich exakt zu
# ETIKETT_BREITE_MM aufsummieren und die beiden Zeilenhöhen exakt zu ETIKETT_HOEHE_MM -
# vorher waren es (ungewollt) rund 17,8 cm Breite und eine von reportlab automatisch
# bestimmte, deutlich kleinere Höhe als die vorgegebene.
#
# Nutzerwunsch (21.09.): "fast ein bisschen zu Hoch - 1-2mm - ist aber bei anderen
# Sparten auch - reinpassen tut es". Entscheidung (Rückfrage beantwortet): trotzdem um
# 2mm verkleinert (18mm statt 20mm) - vorsichtig gewählt am oberen Ende der genannten
# Spanne, da Marco bestätigt hat, dass aktuell noch alles hineinpasst (siehe TOPPADDING/
# BOTTOMPADDING unten: bei 18mm bleiben je Zeile weiterhin gut 2,5mm Luft über dem
# tatsächlichen Platzbedarf des Texts - rechnerisch geprüft, siehe test_pdf_export.py).
#
# Weil die Zeilenhöhe FEST ist (statt sich wie vorher automatisch an den Inhalt
# anzupassen), müssen die Felder mit bekanntem Wertebereich auf einer Zeile bleiben, sonst
# würde umgebrochener Text optisch mit der Zeile darunter überlappen: die Spaltenbreiten
# unten sind bewusst so gewählt, dass die Punktzahl-Felder (max. "Trümmer: 100" bzw.
# "Behältnis: 100"/"Gesamt: 300") UND das Art/LK-Feld (max. "Behältnisse LK 3" - siehe
# db.pruefung_bezeichnung) garantiert einzeilig bleiben (mit echten Etiketten/Testdaten
# geprüft). Frei eingegebener Vereinsname/Teilnehmername kann bei ungewöhnlich langen
# Werten weiterhin umbrechen - das war schon vorher so und lässt sich bei Freitext nicht
# generell ausschließen.
ETIKETT_BREITE_MM = 170
ETIKETT_HOEHE_MM = 18
_ETIKETT_SPALTEN = [30 * mm, 29 * mm, 24 * mm, 21 * mm, 25 * mm, 23 * mm, 18 * mm]
# math.isclose statt "==": Summe von sieben einzeln mit dem (nicht exakt binär
# darstellbaren) Faktor "mm" multiplizierten Werten kann durch Gleitkomma-Rundung um
# einen verschwindend kleinen Bruchteil von der direkt berechneten Summe abweichen.
assert math.isclose(sum(_ETIKETT_SPALTEN), ETIKETT_BREITE_MM * mm)
_ETIKETT_ZEILEN = [ETIKETT_HOEHE_MM / 2 * mm, ETIKETT_HOEHE_MM / 2 * mm]
_ETIKETT_TEXT = ParagraphStyle("SHSEtikettText", parent=_STYLES["Normal"], fontSize=8.5, leading=10)
# Bewusst Helvetica-Bold: feste Texte (Disziplin + Punkte), Spalten auf einzeilig abgestimmt (Teil 6 Nr. 2).
_ETIKETT_FELD = ParagraphStyle("SHSEtikettFeld", parent=_STYLES["Normal"], fontSize=8.5, fontName="Helvetica-Bold", leading=10)
# "Gesamt: DISQ"/"Gesamt: ABBR" ist in 8,5 pt breiter als das Gesamt-Feld (Codeprüfung
# 22.09., M3) - nur dieser Fall bekommt eine kleinere Schrift (Marcos Entscheidung).
_ETIKETT_FELD_STATUS = ParagraphStyle("SHSEtikettFeldStatus", parent=_ETIKETT_FELD, fontSize=7)
_ETIKETT_SHR = ParagraphStyle("SHSEtikettSHR", parent=_STYLES["Normal"], fontSize=7.5, leading=8, alignment=1)
#: Kopf des Stempelfelds: „SH-R“ aus der Vereinsvorlage, darunter klein erklärt (B9e, UX-Test 12/2026,
#: Marco 16.12.2026: Fachwörter erklären). Der Rest des Felds bleibt für Stempel und Unterschrift frei.
ETIKETT_SHR_TEXT = "SH-R<br/><font size='5.5'>(Richter)</font>"


def _etikett_verein_stil(verein: str) -> ParagraphStyle:
    """Stil für den austragenden Verein links oben im Etikett, höchstens zweizeilig: Ein
    langer Name brauchte drei Zeilen und ragte über die feste Etikettenhöhe bis an die
    Schnittlinie (A6-Prüfung, Marco 01.11.2026). Die Schrift wird deshalb in 0,5-pt-Schritten
    bis 6,5 pt verkleinert, bis der Name in zwei Zeilen passt. Reicht auch das nicht (sehr
    lange Namen), bleibt es bei 6,5 pt und drei Zeilen - die passen noch in die Etikettenhöhe;
    erst ein noch längerer Name könnte wieder an die Schnittlinie reichen. `verein` ist
    bereits maskiert."""
    breite = _ETIKETT_SPALTEN[0] - 12  # Standard-Zellinnenabstand 6 pt links und rechts
    groesse = _ETIKETT_TEXT.fontSize
    while True:
        stil = ParagraphStyle("SHSEtikettVerein", parent=_ETIKETT_TEXT, fontSize=groesse,
                              leading=groesse * _ETIKETT_TEXT.leading / _ETIKETT_TEXT.fontSize)
        _breite, hoehe = Paragraph(verein, stil).wrap(breite, 1000)
        if hoehe <= 2 * stil.leading + 0.01 or groesse <= 6.5:
            return stil
        groesse -= 0.5


def _etikett_art_lk_text(t: dict) -> str:
    # Seit N5 dieselbe kurze Bezeichnung wie überall („Behältnisse LK 3“) - sie passt auch in
    # die feste Zeilenhöhe des Etiketts (vorher eigene Kurzform „ED LK 3 Behältnis“).
    return _p_wert(leistungsklasse_label(t))


def _disziplin_gesamt_text(ergebnis: dict, disziplin: str) -> str:
    """Punktsumme (Suche+Anzeige) einer einzelnen Disziplin als Text, oder "-", wenn für
    diese Disziplin (noch) kein Ergebnis erfasst ist - z. B. bei ED grundsätzlich für die
    beiden nicht geprüften Disziplinen."""
    s_spalte, a_spalte = DISZIPLIN_SPALTEN[disziplin]
    suche, anzeige = ergebnis.get(s_spalte), ergebnis.get(a_spalte)
    if suche is None or anzeige is None:
        return "-"
    return str(suche + anzeige)


def erstelle_ergebnisliste_etiketten_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Ergebnisliste als Etiketten zum Ausschneiden - EIN zweizeiliges Etikett je
    Teilnehmer, ganz ohne Seitentitel/Spaltenköpfe: Zeile 1 zeigt austragenden Verein,
    Art/Leistungsklasse, die Punktzahlen je Disziplin (Trümmer/Fläche/Behältnis), die
    Gesamtpunktzahl sowie ein Feld "SH-R", Zeile 2 Datum sowie Name, (eigener) Verein und
    Rufname des Hundes. Zwischen den Etiketten eine gestrichelte Linie als Schnittkante.
    Layout/Feldauswahl nach Vorlage aus der Originaldatei (Tabellenblatt "Druck_LU").
    Gedacht zum Bedrucken von Klebe-/Etikettenpapier, das danach zeilenweise
    auseinandergeschnitten wird.

    Jedes einzelne Etikett ist exakt ETIKETT_BREITE_MM x ETIKETT_HOEHE_MM groß (aktuell
    17 x 1,8 cm, siehe dort) - die gestrichelte Schnittlinie zwischen zwei Etiketten kommt
    beim Ausschneiden zusätzlich oben drauf, ist also nicht Teil der Etikettenhöhe.

    Das Feld "SH-R" bleibt bewusst leer - es ist ein Platzhalter, den der Spürhundesport-
    Richter später von Hand abstempelt und unterschreibt.

    Auch Teilnehmer ohne vollständiges Ergebnis erhalten ein Etikett (z.B. um es schon
    vorab mit Namen/Verein zu beschriften); die Punktzahl-Felder bleiben dort dann leer
    zum späteren handschriftlichen Nachtragen, statt Werte zu zeigen."""
    veranstaltung = get_veranstaltung(conn)
    austragender_verein = _p_wert(veranstaltung["verein"]) if veranstaltung else ""
    verein_stil = _etikett_verein_stil(austragender_verein)
    datum = _datum_kurz(veranstaltung["datum"]) if veranstaltung else ""

    fertig, _ausstehend = berechne_auswertung(conn)
    fertig_je_id = {erg.id: erg for erg in fertig}
    ergebnis_je_id = {str(r["teilnehmer_id"]): dict(r) for r in conn.execute("SELECT * FROM ergebnisse").fetchall()}
    alle_teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)

    def sortier_schluessel(t):
        erg = fertig_je_id.get(str(t["id"]))
        platzierung = erg.platzierung if erg is not None else None
        return (pruefung_sortierschluessel(leistungsklasse_label(t)), erg is None, platzierung is None,
                platzierung or 0, t["startnummer"] or 0)

    gruppe = sorted(alle_teilnehmer, key=sortier_schluessel)

    story: list = []
    for i, t in enumerate(gruppe):
        erg = fertig_je_id.get(str(t["id"]))
        ergebnis = ergebnis_je_id.get(str(t["id"]), {})

        # UX-Test 02.10.2026, K5: leere Angaben (z. B. Verein) weglassen statt ", ,".
        name_info = ", ".join(
            _p_wert(t[feld]) for feld in ("nachname", "vorname", "verein", "rufname_hund") if t[feld]
        )

        gesamt_stil = _ETIKETT_FELD
        if erg is not None and erg.wertnote.teilbewertung:
            # R7: Abbruch mit Grund - Teilpunkte je Disziplin; im Gesamtfeld bleibt
            # "ABBR" (mit Summe wäre es im 7-pt-Feld zu breit, siehe Test "einzeilig").
            truemmer_text = f"Trümmer: {_teil_text(ergebnis, 'Trümmerfeld')}"
            flaeche_text = f"Fläche: {_teil_text(ergebnis, 'Flächensuche')}"
            behaeltnis_text = f"Behältnis: {_teil_text(ergebnis, 'Behältnisstrecke')}"
            gesamt_text = f"Gesamt: {ABBRUCH_ABK}"
            gesamt_stil = _ETIKETT_FELD_STATUS
        elif erg is not None and erg.wertnote.abkuerzung in _STATUS_TEXT:
            # Disqualifiziert/Abbruch (Codeprüfung 22.09., M3, Marcos Entscheidung): keine
            # Punkte auf dem offiziellen Etikett, nur der Status statt "Gesamt: 0".
            truemmer_text = "Trümmer: -"
            flaeche_text = "Fläche: -"
            behaeltnis_text = "Behältnis: -"
            gesamt_text = f"Gesamt: {erg.wertnote.abkuerzung}"
            gesamt_stil = _ETIKETT_FELD_STATUS
        elif erg is not None:
            truemmer_text = f"Trümmer: {_disziplin_gesamt_text(ergebnis, 'Trümmerfeld')}"
            flaeche_text = f"Fläche: {_disziplin_gesamt_text(ergebnis, 'Flächensuche')}"
            behaeltnis_text = f"Behältnis: {_disziplin_gesamt_text(ergebnis, 'Behältnisstrecke')}"
            gesamt_text = f"Gesamt: {erg.gesamtpunkte}"
            if erg.platzierung is None:
                # UX-Test 02.10.2026, K5: nicht bestanden auf dem Etikett kennzeichnen.
                gesamt_text += f" {NICHT_BESTANDEN_ABK}"  # "(nB)" wäre zu breit fürs Feld
                gesamt_stil = _ETIKETT_FELD_STATUS
        else:
            # Noch kein vollständiges Ergebnis - Felder bleiben leer zum Nachtragen.
            truemmer_text = "Trümmer:"
            flaeche_text = "Fläche:"
            behaeltnis_text = "Behältnis:"
            gesamt_text = "Gesamt:"

        daten = [
            [
                Paragraph(austragender_verein, verein_stil),
                Paragraph(_etikett_art_lk_text(t), _ETIKETT_TEXT),
                Paragraph(truemmer_text, _ETIKETT_FELD),
                Paragraph(flaeche_text, _ETIKETT_FELD),
                Paragraph(behaeltnis_text, _ETIKETT_FELD),
                Paragraph(gesamt_text, gesamt_stil),
                Paragraph(ETIKETT_SHR_TEXT, _ETIKETT_SHR),
            ],
            [Paragraph(datum, _ETIKETT_TEXT), Paragraph(name_info, _ETIKETT_TEXT), "", "", "", "", ""],
        ]
        etikett = Table(daten, colWidths=_ETIKETT_SPALTEN, rowHeights=_ETIKETT_ZEILEN)
        etikett.setStyle(TableStyle([
            ("SPAN", (1, 1), (5, 1)),
            ("SPAN", (6, 0), (6, 1)),
            ("GRID", (2, 0), (5, 0), 0.6, colors.black),
            ("BOX", (6, 0), (6, 1), 0.6, colors.black),
            ("VALIGN", (0, 0), (5, -1), "MIDDLE"),
            ("VALIGN", (6, 0), (6, 1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 1.5 * mm),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5 * mm),
            ("LEFTPADDING", (2, 0), (5, 0), 2 * mm),
        ]))
        story.append(etikett)
        if i < len(gruppe) - 1:
            story.append(HRFlowable(
                width="100%", thickness=0.6, color=colors.grey, dash=(2, 2),
                spaceBefore=1 * mm, spaceAfter=1 * mm,
            ))
    # Bewusst KEIN Hinweistext bei fehlenden/leeren Daten - dieses Dokument enthält
    # ausschließlich die reinen Etikett-Zeilen zum Ausschneiden, keinerlei Beschriftung.
    if not story:
        # Fuzzing 29.11.2026: ohne Teilnehmer entstand eine PDF mit 0 Seiten (PDF-Programme
        # melden einen Fehler); jetzt eine leere Seite wie bei den anderen Listen.
        story.append(Spacer(1, 1))

    SimpleDocTemplate(pfad, pagesize=A4, topMargin=10 * mm, bottomMargin=10 * mm, leftMargin=15 * mm, rightMargin=15 * mm).build(story)


#: Spalten des leeren Vordrucks: Platz, Start-Nr., Name, Hund, Verein, Gesamtpunkte, Wertnote (Hund wie in der
#: Ergebnisliste, B9b, Marco 16.12.2026). Zusammen 169 mm wie ERGEBNISLISTE_SPALTEN.
LEERE_ERGEBNISLISTE_SPALTEN = [14 * mm, 18 * mm, 32 * mm, 24 * mm, 32 * mm, 28 * mm, 21 * mm]


def erstelle_leere_ergebnisliste_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Ergebnisliste als leeres Formular zum handschriftlichen Ausfüllen - z. B. um sie
    vor Ort während der Prüfung papierbasiert zu führen und die Werte erst anschließend
    in die Software zu übernehmen. Zeigt je Leistungsklasse alle gemeldeten Teilnehmer
    sortiert nach Startnummer (Name/Verein bereits aus den Stammdaten vorausgefüllt);
    die Spalten Platz/Gesamtpunkte/Wertnote bleiben bewusst leer - auch für Teilnehmer,
    die bereits ein digitales Ergebnis haben, denn der Sinn dieses Formulars ist gerade
    die papierbasierte Erfassung unabhängig vom aktuellen Datenbankstand."""
    veranstaltung = get_veranstaltung(conn)
    teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)

    story: list = []
    titel = "Ergebnisliste – Formular zum Ausfüllen"
    if veranstaltung:
        titel += f" – {_p_wert(veranstaltung['verein'])} ({_datum_kurz(veranstaltung['datum'])})"
    story.append(Paragraph(titel, _TITEL))
    story.append(Paragraph(
        "Start-Nr., Name, Hund und Verein sind vorausgefüllt. Platz, Gesamtpunkte und Wertnote "
        "bitte von Hand eintragen.",
        _HINWEIS,
    ))
    story.append(Spacer(1, 2 * mm))

    if not teilnehmer:
        story.append(Paragraph("Keine Teilnehmer erfasst.", _TEXT))

    labels = sortiere_pruefungen({leistungsklasse_label(t) for t in teilnehmer})
    for label in labels:
        gruppe = sorted(
            (t for t in teilnehmer if leistungsklasse_label(t) == label),
            key=lambda t: (t["startnummer"] is None, t["startnummer"] or 0),
        )
        verein_spalte_breite = LEERE_ERGEBNISLISTE_SPALTEN[4]
        # Nutzerwunsch (21.09., Screenshot DK LK2/LK3): lange Vereinsnamen ragten bei
        # fester Schriftgröße 9 in die Nachbarspalte "Gesamtpunkte" hinein. Seit der
        # breiteren DejaVu-Schrift wurden schon übliche Namen winzig und sehr lange liefen
        # bei der Mindestgröße weiter über (A6-Prüfung, Marco 01.11.2026: kombiniert). Darum:
        # erst bis 7,5 pt verkleinern, was dann noch nicht in eine Zeile passt, bricht in der
        # Zelle um (Paragraph). Die übrigen Spalten bleiben bei Schriftgröße 9.
        _VEREIN_PADDING_PT = 12  # Standard-Zellinnenabstand (6pt links + 6pt rechts)
        daten = [["Platz", "Start-Nr.", "Name", "Hund", "Verein", "Gesamtpunkte", "Wertnote"]]
        for t in gruppe:
            name = Paragraph(f"{_p_wert(t['nachname'])}, {_p_wert(t['vorname'])}", _TABELLE_ZELLE)
            hund = Paragraph(_p_wert(t["rufname_hund"]), _TABELLE_ZELLE)
            verein = ""
            if t["verein"]:
                groesse = _schriftgroesse_fuer_breite(
                    _wert(t["verein"]), verein_spalte_breite - _VEREIN_PADDING_PT, start_groesse=9, min_groesse=7.5,
                )
                stil = ParagraphStyle("SHSVereinZelle", parent=_TABELLE_ZELLE, fontSize=groesse,
                                      leading=groesse * 1.2)
                verein = Paragraph(_p_wert(t["verein"]), stil)
            daten.append(["", _wert(t["startnummer"]), name, hund, verein, "", ""])
        tabelle = Table(daten, colWidths=LEERE_ERGEBNISLISTE_SPALTEN, repeatRows=1)
        tabelle.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            # Extra Innenabstand in den Datenzeilen, damit von Hand genug Platz zum
            # Schreiben bleibt (reine Kopfzeile bleibt kompakt).
            ("TOPPADDING", (0, 1), (-1, -1), 3.5 * mm),
            ("BOTTOMPADDING", (0, 1), (-1, -1), 3.5 * mm),
        ]))
        story.append(_MitUeberschrift(Paragraph(_p_wert(label), _ABSCHNITT), tabelle))
        story.append(Spacer(1, 4 * mm))

    _liste_bauen(story, pfad)


# --- Statistik -----------------------------------------------------------
#
# Layout nach Vorlage aus der Originaldatei (Tabellenblatt "HSVRM Statistik/Sportbeitrag"):
# Kopf-Angaben zum Termin (Verein, Vereins-Nr., Prüfungsnummer, Prüfungstag,
# Richter 1-5, Prüfungsleiter), darunter eine Kreuztabelle "Prädikat" mit einer
# Spalte je Art/Leistungsklasse (Dreikampf LK1-3, sowie je Einzeldisziplin LK1-3) und
# einer Zeile je Prädikat (V/SG/G/B/nB) mit der jeweiligen Teilnehmerzahl. Bewusst OHNE
# das Vereinslogo der Vorlage (oben links) - das ist vereinsspezifisch und nicht Teil
# der eigentlichen Auswertung.

# Schlüssel ist die Prüfungsbezeichnung (leistungsklasse_label, N5), die Überschrift folgt
# weiter der Vorlage des Verbands.
_STAT_SPALTEN: list[tuple[str, str]] = (
    [(pruefung_bezeichnung("DK", stufe, None), f"LK {stufe}") for stufe in (1, 2, 3)]
    + [
        (pruefung_bezeichnung("ED", stufe, disziplin), f"{disziplin}<br/>LK {stufe}")
        for disziplin in ("Trümmerfeld", "Behältnisstrecke", "Flächensuche")
        for stufe in (1, 2, 3)
    ]
)
# Nutzerwunsch (21.09.): zwei zusätzliche Zeilen "Disqualifikation"/"Abbruch", die wie
# die bestehenden Prädikat-Zeilen zählen - db.berechne_auswertung() gibt DQ/Abbruch-
# Teilnehmern bereits eine Platzhalter-Wertnote mit abkuerzung=DISQUALIFIZIERT_ABK/
# ABBRUCH_ABK (siehe shs_core), _statistik_praedikat_matrix() unten muss dafür nicht
# geändert werden - die Zählung läuft rein über diese beiden Listen.
_PRAEDIKAT_REIHENFOLGE = ["V", "SG", "G", "B", "nB", DISQUALIFIZIERT_ABK, ABBRUCH_ABK]
_PRAEDIKAT_TEXT = {
    "V": "Vorzüglich", "SG": "Sehr Gut", "G": "Gut", "B": "Befriedigend", "nB": "nicht Bestanden",
    DISQUALIFIZIERT_ABK: "Disqualifikation", ABBRUCH_ABK: "Abbruch",
}

# Spaltenbreiten der Prädikat-Matrix (Nutzerwunsch 21.09., siehe _STAT_MATRIX_KOPF oben):
# je knapp genug bemessen, dass das jeweils längste Wort der Spaltenüberschrift bei
# Schriftgröße 6.5 (Helvetica-Bold) einzeilig hineinpasst (Textbreite + Standard-
# Zellinnenabstand 6pt links/rechts), aber nicht großzügiger - die Gesamtbreite muss auf
# die nutzbare Seitenbreite (A4 quer, 267mm bei 15mm Rand) passen. Die DK-Spalten
# brauchen dafür deutlich weniger Platz ("LK 1"/"LK 2"/"LK 3") als die ED-Spalten (volle
# Disziplinnamen) - deshalb bewusst unterschiedliche Breiten statt einer für alle 12
# Spalten gemeinsamen Breite wie zuvor.
_STAT_SPALTE_BREITE_LABEL = 30 * mm
_STAT_SPALTE_BREITE_DK = 14 * mm
_STAT_SPALTE_BREITEN_ED = {
    "Trümmerfeld": 19 * mm,
    "Behältnisstrecke": 23 * mm,
    "Flächensuche": 20 * mm,
}


def _stat_spalte_breite(spalte_key: str) -> float:
    """Liefert die passende Spaltenbreite zu einem _STAT_SPALTEN-Schlüssel (Prüfungs-
    bezeichnung wie „DK LK 1“ oder „Trümmer LK 2“, siehe db.pruefung_bezeichnung)."""
    pruefung = pruefung_nach_bezeichnung(spalte_key)
    if pruefung is None or pruefung.art == "DK":
        return _STAT_SPALTE_BREITE_DK
    if pruefung.disziplin in _STAT_SPALTE_BREITEN_ED:
        return _STAT_SPALTE_BREITEN_ED[pruefung.disziplin]
    return _STAT_SPALTE_BREITE_DK  # Fallback, sollte bei den heutigen 6 Kombinationen nie eintreten


def _statistik_kopftabelle(veranstaltung: dict | None) -> Table:
    v = veranstaltung or {}

    def zelle(label: str, wert) -> list:
        return [Paragraph(label, _STAT_KOPF_LABEL), Paragraph(_p_wert(wert), _STAT_KOPF_WERT)]

    daten = [
        zelle("Verein:", v.get("verein")) + zelle("Vereins-Nr.:", v.get("vereins_nr")),
        zelle("Prüfungsnummer:", v.get("pruefungsnummer")) + zelle("Prüfungstag:", _datum_lang(v.get("datum"))),
        zelle("Richter 1:", v.get("wertungsrichter_1")) + zelle("Prüfungsleiter:", v.get("pruefungsleiter")),
        # Richter 3-5 (Nutzerwunsch 20.09., vorher nur 1/2): rechte Spalte bleibt
        # für Prüfungsleiter reserviert, daher hier zu zweit statt gepaart mit ihm.
        zelle("Richter 2:", v.get("wertungsrichter_2")) + zelle("Richter 3:", v.get("wertungsrichter_3")),
        zelle("Richter 4:", v.get("wertungsrichter_4")) + zelle("Richter 5:", v.get("wertungsrichter_5")),
    ]
    tabelle = Table(daten, colWidths=[42 * mm, 68 * mm, 42 * mm, 68 * mm])
    tabelle.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5 * mm),
    ]))
    return tabelle


def _statistik_praedikat_matrix(fertig) -> Table:
    zaehler = {(spalte_key, abk): 0 for spalte_key, _ in _STAT_SPALTEN for abk in _PRAEDIKAT_REIHENFOLGE}
    for t in fertig:
        schluessel = (t.leistungsklasse, t.wertnote.abkuerzung)
        if schluessel in zaehler:
            zaehler[schluessel] += 1

    zeile_gruppen = [""] + [""] * len(_STAT_SPALTEN)
    zeile_gruppen[1] = Paragraph("Dreikampf", _STAT_MATRIX_KOPF)
    zeile_gruppen[4] = Paragraph("Einzeldisziplin", _STAT_MATRIX_KOPF)

    zeile_unterkopf = [Paragraph("Prädikat", _STAT_MATRIX_KOPF)] + [
        Paragraph(header, _STAT_MATRIX_KOPF) for _, header in _STAT_SPALTEN
    ]

    daten = [zeile_gruppen, zeile_unterkopf]
    for abk in _PRAEDIKAT_REIHENFOLGE:
        zeile = [Paragraph(f"{_PRAEDIKAT_TEXT[abk]} ({abk})", _STAT_MATRIX_KOPF)]
        zeile += [Paragraph(str(zaehler[(spalte_key, abk)]), _STAT_MATRIX_ZELLE) for spalte_key, _ in _STAT_SPALTEN]
        daten.append(zeile)

    spalten_breiten = [_STAT_SPALTE_BREITE_LABEL] + [_stat_spalte_breite(spalte_key) for spalte_key, _ in _STAT_SPALTEN]
    tabelle = Table(daten, colWidths=spalten_breiten, repeatRows=2)
    tabelle.setStyle(TableStyle([
        ("GRID", (0, 1), (-1, -1), 0.5, colors.black),
        ("SPAN", (1, 0), (3, 0)),
        ("SPAN", (4, 0), (12, 0)),
        ("BOX", (1, 0), (3, 0), 0.5, colors.black),
        ("BOX", (4, 0), (12, 0), 0.5, colors.black),
        ("BACKGROUND", (0, 1), (-1, 1), colors.whitesmoke),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5 * mm),
    ]))
    return tabelle


def _statistik_jugendliche_tabelle(fertig, teilnehmer_je_id: dict, pruefungsdatum: str | None) -> Table:
    """Zusatztabelle 'Jugendliche' (Nutzerwunsch 21.09., Rückmeldung 'Statistik/
    Jugendliche': '(bei uns im Verband müssen Jugendliche gesondert ausgewiesen werden -
    weiß nicht ob das bei euch auch ist?)'. Entscheidung (Rückfrage beantwortet): jetzt
    als generelles Feature umgesetzt, nicht verbandsspezifisch konfigurierbar;
    Alterskriterium unter 18 Jahre, Stichtag Prüfungsdatum - siehe db.ist_jugendlicher().
    Zählt - unabhängig vom erreichten Prädikat - wie viele der vollständig bewerteten
    Teilnehmer je Art/Leistungsklasse-Spalte (dieselben Spalten wie die Prädikat-Matrix
    oben, gleiche Breiten) zum Prüfungstag noch minderjährig waren. Lehnt sich bewusst an
    die Prädikat-Matrix an, nur mit einer einzigen Datenzeile statt einer je Prädikat -
    eigene Einschätzung, da eine zusätzliche Zeile INNERHALB der Prädikat-Matrix die dort
    gezählten Prädikate verfälscht hätte (Jugendliche verteilen sich auf alle Prädikate,
    sind keine eigene Prädikats-Kategorie)."""
    zaehler = {spalte_key: 0 for spalte_key, _ in _STAT_SPALTEN}
    for t in fertig:
        alt_teilnehmer = teilnehmer_je_id.get(t.id)
        if alt_teilnehmer and ist_jugendlicher(alt_teilnehmer.get("geburtsdatum"), pruefungsdatum):
            if t.leistungsklasse in zaehler:
                zaehler[t.leistungsklasse] += 1

    zeile_unterkopf = [Paragraph("Jugendliche<br/>(u18)", _STAT_MATRIX_KOPF)] + [
        Paragraph(header, _STAT_MATRIX_KOPF) for _, header in _STAT_SPALTEN
    ]
    zeile_werte = [Paragraph("Anzahl", _STAT_MATRIX_KOPF)] + [
        Paragraph(str(zaehler[spalte_key]), _STAT_MATRIX_ZELLE) for spalte_key, _ in _STAT_SPALTEN
    ]

    spalten_breiten = [_STAT_SPALTE_BREITE_LABEL] + [_stat_spalte_breite(spalte_key) for spalte_key, _ in _STAT_SPALTEN]
    tabelle = Table([zeile_unterkopf, zeile_werte], colWidths=spalten_breiten)
    tabelle.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
        ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5 * mm),
    ]))
    return tabelle


def erstelle_statistik_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Statistik-PDF nach der Original-Vorlage: Kopf-Angaben zum Termin (Verein,
    Vereins-Nr., Prüfungsnummer, Prüfungstag, Richter 1-5, Prüfungsleiter) sowie
    eine Kreuztabelle, die für jede Art/Leistungsklasse-Kombination zählt, wie viele
    Teilnehmer welches Prädikat (V/SG/G/B/nB) erreicht haben. Nur vollständig erfasste
    Ergebnisse fließen in die Zählung ein. Darunter (Nutzerwunsch 21.09.) eine gesonderte
    kleine Tabelle, wie viele dieser Teilnehmer je Spalte zum Prüfungsdatum noch
    Jugendliche (unter 18 Jahre) waren - siehe _statistik_jugendliche_tabelle()."""
    veranstaltung = get_veranstaltung(conn)
    fertig, ausstehend = berechne_auswertung(conn)
    teilnehmer_je_id = {str(t["id"]): t for t in list_teilnehmer(conn)}
    pruefungsdatum = veranstaltung.get("datum") if veranstaltung else None

    story: list = [
        Paragraph("Spürhundsport (SHS) – Statistik / Sportbeitrag", _STAT_TITEL),
        Spacer(1, 4 * mm),
        _statistik_kopftabelle(veranstaltung),
        Spacer(1, 5 * mm),
        _statistik_praedikat_matrix(fertig),
        Spacer(1, 5 * mm),
        Paragraph("Jugendliche (unter 18 Jahre am Prüfungstag):", _STAT_KOPF_LABEL),
        Spacer(1, 1.5 * mm),
        _statistik_jugendliche_tabelle(fertig, teilnehmer_je_id, pruefungsdatum),
    ]
    if ausstehend:
        # 24.12.2026: offene Starts fehlen in beiden Tabellen - nennen statt still weglassen (wie die Ergebnisliste).
        anzahl = f"{len(ausstehend)} {'Start' if len(ausstehend) == 1 else 'Starts'}"
        story += [Spacer(1, 2 * mm),
                  Paragraph(f"<i>Noch ohne vollständiges Ergebnis und nicht mitgezählt: {anzahl}.</i>", _HINWEIS)]

    _liste_bauen(story, pfad, landscape(A4), oben=12, seite=15)


# --- Übersicht für Prüfungsleitung ----------------------------------------
#
# Layout nach Vorlage aus der Originaldatei ("Übersicht für Prüfungsleitung"): eine Zeile
# je Teilnehmer mit Stammdaten und der Prüfungsgebühr. "bezahlt?" wird aus dem digital
# gepflegten Bezahlt-Status befüllt (siehe db.setze_bezahlt/app.TeilnehmerTab).
#
# Nutzerwunsch (21.09.): "Vielleicht kannst ja im Programm das mit dem Impfpass auch noch
# ergänzen? Dann hätte man alles digital." Entscheidung (Rückfrage beantwortet): kein
# bloßes Ja/Nein-Häkchen, sondern ein DATUM je Teilnehmer/Hund. Bewusst KEIN neues,
# separates Datenbankfeld dafür angelegt: das bereits bestehende Teilnehmerfeld
# `tollwutimpfung_bis` ("Tollwutimpfung gültig bis", siehe TeilnehmerDialog/
# _TEILNEHMER_NEUE_SPALTEN in db.py) IST inhaltlich genau das, was am Prüfungstag als
# "Impfpass kontrolliert" geprüft wird (Tollwut ist die für den Start relevante Pflicht-
# impfung) - ein zweites Feld hätte nur Doppelpflege riskiert. Die Spalte "Kontrolle
# Impfpass erledigt?" zeigt daher jetzt direkt dieses Datum statt eines leeren
# Ankreuzfelds; ist das Datum vor dem Prüfungstag abgelaufen (oder ganz leer), wird die
# Zelle rot/fett hervorgehoben, damit es der Prüfungsleitung sofort auffällt.
#
# "Abgabe Sportbeitrag" wurde auf Wunsch des Nutzers ("berechnet unser Verband anhand der
# im Portal erfassten Starterzahl selbst [...] Könnte man aus der Übersicht raus lassen")
# ersatzlos entfernt.

_UEBERSICHT_KOPF = ParagraphStyle(
    "SHSUebersichtKopf", parent=_STYLES["Normal"], fontSize=8, fontName=_SCHRIFT_FETT, leading=9.5,
)
_UEBERSICHT_ZELLE = ParagraphStyle("SHSUebersichtZelle", parent=_STYLES["Normal"], fontSize=8.5, leading=10)
_UEBERSICHT_ZELLE_ROT = ParagraphStyle(
    "SHSUebersichtZelleRot", parent=_UEBERSICHT_ZELLE, textColor=colors.red, fontName=_SCHRIFT_FETT,
)


def impfung_hervorheben(impfung_bis: str | None, pruefungsdatum: str | None) -> bool:
    """True, wenn die Impfpass-Zelle rot hervorgehoben werden soll: Impfung vor dem
    Prüfungstag abgelaufen, oder kein bzw. ein nicht lesbares Impfdatum (unbekannt =
    ungeprüft). Echter Datumsvergleich statt Stringvergleich (Codeprüfung 22.09., M5):
    ein Altbestand in TT.MM.JJJJ wurde vorher falsch einsortiert."""
    impfung = datum_oder_none(impfung_bis)
    pruefung = lies_pruefungsdatum(pruefungsdatum)  # auch Altformen wie „1.1.27“ (Funktionstest 16.12.2026, N1)
    return impfung is None or (pruefung is not None and impfung < pruefung)


def _gebuehren_summen(teilnehmer: list[dict], veranstaltung: dict | None) -> list:
    """Bezahlte, offene und alle Gebühren unter der Übersicht (UX-Test 12/2026). Bei „Keine Teilnahme“ zählt eine bezahlte
    Gebühr mit („Bezahlt ist bezahlt“, Marco 25.12.2026), eine nicht bezahlte weder als offen noch in „Gesamt“. Je
    Start gilt die Gebühr der Spalte „Prüfungsgebühr“; steht dort kein Betrag, zählt der Start nur als Start, und eine
    Zeile sagt das."""
    abgesagt = [t for t in teilnehmer if t.get("keine_teilnahme")]
    betraege = {t["id"]: gebuehr_betrag(pruefungsgebuehr_fuer_art(veranstaltung, t["art"])) for t in teilnehmer}
    teilnehmer = [t for t in teilnehmer if t["bezahlt"] or not t.get("keine_teilnahme")]

    def summe(starts: list[dict]) -> str:
        werte = [betraege[t["id"]] for t in starts if betraege[t["id"]] is not None]
        unbekannt = not werte and (starts or all(betrag is None for betrag in betraege.values()))
        return "–" if unbekannt else lr_euro_text(sum(werte, Decimal(0)))

    zeilen = [("Bezahlt", [t for t in teilnehmer if t["bezahlt"]]), ("Offen", [t for t in teilnehmer if not t["bezahlt"]]),
              ("Gesamt", teilnehmer)]
    tabelle = Table([["Gebühren", "Starts", "Betrag"]] + [[name, str(len(starts)), summe(starts)] for name, starts in zeilen],
                    colWidths=[62 * mm, 20 * mm, 32 * mm], hAlign="LEFT")
    tabelle.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
        ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
        ("FONTNAME", (0, 3), (-1, 3), _SCHRIFT_FETT),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]))
    saetze = []
    if bezahlt_abgesagt := [t for t in abgesagt if t["bezahlt"]]:
        anzahl = f"{len(bezahlt_abgesagt)} {'Absage' if len(bezahlt_abgesagt) == 1 else 'Absagen'}"
        betrag = summe(bezahlt_abgesagt)
        saetze.append(f"Unter „Bezahlt“ und „Gesamt“ sind {betrag} von {anzahl}." if betrag != "–"
                      else f"„Bezahlt“ und „Gesamt“ zählen {anzahl} mit.")
    if len(bezahlt_abgesagt) < len(abgesagt):
        saetze.append("Nicht bezahlte Absagen zählen nicht mit.")
    ohne = sum(betraege[t["id"]] is None for t in teilnehmer)
    if ohne:
        saetze.append(f"Ohne Betrag gezählt: {ohne} {'Start' if ohne == 1 else 'Starts'}, weil in den Termindaten keine "
                      "Gebühr als Zahl steht.")
    return [Spacer(1, 4 * mm), KeepTogether([tabelle, *(Paragraph(satz, _UEBERSICHT_ZELLE) for satz in saetze)])]


def erstelle_pruefungsleitung_uebersicht_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Übersicht für die Prüfungsleitung: Start-Nr./Nachname/Vorname/Verein/Hund/Chip-Nr./
    Leistungsklasse aus den Stammdaten, dazu die Prüfungsgebühr (aus den
    Veranstaltungsdaten, je nach Art ED/DK unterschiedlich), die Spalte "bezahlt?" (aus
    dem in der Teilnehmerliste gepflegten Bezahlt-Status) sowie - seit 21.09. digital
    statt Ankreuzfeld - "Impfpass gültig bis" (aus dem Stammdatenfeld
    `tollwutimpfung_bis`, siehe Modulkommentar oben), rot hervorgehoben bei fehlendem
    oder zum Prüfungstag bereits abgelaufenem Datum. Sortiert nach Nachname/Vorname. Darunter die Summen der
    Gebühren (_gebuehren_summen)."""
    veranstaltung = get_veranstaltung(conn)
    teilnehmer = sorted(
        list_teilnehmer(conn),
        key=lambda t: (sortierschluessel_text(t["nachname"]), sortierschluessel_text(t["vorname"])),
    )
    pruefungsdatum = veranstaltung.get("datum") if veranstaltung else None

    story: list = []
    titel = "Übersicht für Prüfungsleitung"
    if veranstaltung:
        titel += f" – {_p_wert(veranstaltung['verein'])} ({_datum_kurz(veranstaltung['datum'])})"
    story.append(Paragraph(titel, _TITEL))
    story.append(Paragraph(
        "Rot hervorgehobene „Impfpass gültig bis“-Einträge sind zum Prüfungstag "
        "abgelaufen oder noch nicht hinterlegt.",
        _HINWEIS,
    ))
    story.append(Spacer(1, 2 * mm))

    if not teilnehmer:
        story.append(Paragraph("Keine Teilnehmer erfasst.", _TEXT))
    else:
        kopf_texte = [
            "Start-\nNr.", "Nachname", "Vorname", "Verein", "Hund", "Chip-Nr.", "Leistungs-\nklasse",
            "Prüfungs-\ngebühr", "bezahlt?", "Impfpass\ngültig bis",
        ]
        daten = [[Paragraph(k.replace("\n", "<br/>"), _UEBERSICHT_KOPF) for k in kopf_texte]]
        for t in teilnehmer:
            gebuehr = _euro_text(pruefungsgebuehr_fuer_art(veranstaltung, t["art"]))
            impfung_iso = t["tollwutimpfung_bis"]
            lk_text = _p_wert(leistungsklasse_label(t))
            if t.get("keine_teilnahme"):
                # Nutzerwunsch 02.10.2026: nicht erschienene Teilnehmer bleiben hier (eine
                # bezahlte Gebühr zählt mit), aber mit sichtbarem Vermerk.
                lk_text += "<br/><i>keine Teilnahme</i>"
            impfung_stil = (
                _UEBERSICHT_ZELLE_ROT if impfung_hervorheben(impfung_iso, pruefungsdatum) else _UEBERSICHT_ZELLE
            )
            daten.append([
                Paragraph(_p_wert(t["startnummer"]), _UEBERSICHT_ZELLE),
                Paragraph(_p_wert(t["nachname"]), _UEBERSICHT_ZELLE),
                Paragraph(_p_wert(t["vorname"]), _UEBERSICHT_ZELLE),
                Paragraph(_p_wert(t["verein"]), _UEBERSICHT_ZELLE),
                Paragraph(_p_wert(t["rufname_hund"]), _UEBERSICHT_ZELLE),
                Paragraph(_p_wert(t["chip_nr"]), _UEBERSICHT_ZELLE),
                Paragraph(lk_text, _UEBERSICHT_ZELLE),
                Paragraph(gebuehr, _UEBERSICHT_ZELLE),
                Paragraph("Ja" if t["bezahlt"] else "", _UEBERSICHT_ZELLE),
                Paragraph(_datum_kurz(impfung_iso) or "–", impfung_stil),
            ])
        spalten = [14 * mm, 36 * mm, 24 * mm, 36 * mm, 24 * mm, 31 * mm, 34 * mm, 20 * mm, 20 * mm, 22 * mm]
        tabelle = Table(daten, colWidths=spalten, repeatRows=1, hAlign="LEFT")
        tabelle.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, 0), 1.5 * mm),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 1.5 * mm),
            ("TOPPADDING", (0, 1), (-1, -1), 2.5 * mm),
            ("BOTTOMPADDING", (0, 1), (-1, -1), 2.5 * mm),
        ]))
        story.append(tabelle)
        story.extend(_gebuehren_summen(teilnehmer, veranstaltung))

    _liste_bauen(story, pfad, landscape(A4), oben=12, seite=15)


# --- Chipnummernliste -------------------------------------------------------
#
# Nutzerwunsch (21.09.): die Chip-Nr. steht zwar schon auf jedem Bewertungsbogen und als
# eigene Spalte in der "Übersicht für Prüfungsleitung"-PDF - Marco bekommt aber weiterhin
# von anderen Vereinsmitgliedern Nachfragen danach. Deshalb ein eigener, bewusst
# kompakter Export nur mit Start-Nr./Name/Hund/Chip-Nr. (der Hund-Rufname zusätzlich zur
# Eindeutigkeit, falls zwei Teilnehmer denselben Nachnamen haben), sortiert nach
# Startnummer statt wie die Übersicht für Prüfungsleitung nach Name - Anwendungsfall ist
# der Abgleich am Prüfungstag, z.B. an einer Chip-Scanner-Station, wo die Startnummer die
# naheliegendere Sortierung ist. Rechts ein leeres Kästchen je Start zum Abhaken bei der
# Identitätskontrolle (Marco 27.12.2026); gezeichnet statt als Schriftzeichen, damit es nicht von der Schrift abhängt.

_CHIPLISTE_KOPF = ParagraphStyle(
    "SHSChiplisteKopf", parent=_STYLES["Normal"], fontSize=9.5, fontName=_SCHRIFT_FETT, leading=11,
)
_CHIPLISTE_ZELLE = ParagraphStyle("SHSChiplisteZelle", parent=_STYLES["Normal"], fontSize=10, leading=12)
_CHIPLISTE_KASTEN = 5 * mm
#: Start-Nr., Name, Hund, Chip-Nr., Geprüft (174 mm, volle Satzbreite)
CHIPLISTE_SPALTEN = [20 * mm, 56 * mm, 40 * mm, 38 * mm, 20 * mm]


def _chipliste_kaestchen() -> Table:
    return Table([[""]], colWidths=[_CHIPLISTE_KASTEN], rowHeights=[_CHIPLISTE_KASTEN],
                 style=[("BOX", (0, 0), (-1, -1), 0.8, colors.black)])


def erstelle_chipnummernliste_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Kompakter Export nur mit Start-Nr./Name/Hund/Chip-Nr. und einem Kästchen „Geprüft“, sortiert nach
    Startnummer - siehe Modulkommentar oben."""
    veranstaltung = get_veranstaltung(conn)
    teilnehmer = sorted(
        list_teilnehmer(conn, nur_teilnehmende=True), key=lambda t: (t["startnummer"] is None, t["startnummer"])
    )

    story: list = []
    titel = "Chipnummernliste"
    if veranstaltung:
        titel += f" – {_p_wert(veranstaltung['verein'])} ({_datum_kurz(veranstaltung['datum'])})"
    story.append(Paragraph(titel, _TITEL))
    story.append(Spacer(1, 2 * mm))

    if not teilnehmer:
        story.append(Paragraph("Keine Teilnehmer erfasst.", _TEXT))
    else:
        kopf_texte = ["Start-Nr.", "Name", "Hund", "Chip-Nr.", "Geprüft"]
        daten = [[Paragraph(k, _CHIPLISTE_KOPF) for k in kopf_texte]]
        for t in teilnehmer:
            daten.append([
                Paragraph(_p_wert(t["startnummer"]), _CHIPLISTE_ZELLE),
                Paragraph(_p_wert(f"{t['nachname']}, {t['vorname']}"), _CHIPLISTE_ZELLE),
                Paragraph(_p_wert(t["rufname_hund"]), _CHIPLISTE_ZELLE),
                Paragraph(_p_wert(t["chip_nr"]), _CHIPLISTE_ZELLE),
                _chipliste_kaestchen(),
            ])
        tabelle = Table(daten, colWidths=CHIPLISTE_SPALTEN, repeatRows=1)
        tabelle.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 2 * mm),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2 * mm),
        ]))
        story.append(tabelle)

    _liste_bauen(story, pfad)


# --- Richter-Bedarf -----------------------------------------------
#
# Berechnung nach Vorgabe des Vereins: 1 Einzeldisziplin (ED) = 1 Suche, 1 Dreikampf
# (DK) = 3 Suchen (ein Dreikampf-Teilnehmer bindet einen Richter für alle drei
# Disziplinen). Ein Richter darf höchstens 36 Suchen an einem Prüfungstag
# richten - die benötigte Richterzahl ergibt sich aus allen Suchen, aufgerundet.
# Konstanten LR_EINHEITEN_JE_ART/LR_EINHEITEN_PRO_RICHTER zentral in db.py (single source
# of truth, auch für db.berechne_teilnehmer_lk_uebersicht() - den GUI-Reiter "Übersicht
# Teilnehmer und LK" in app.py).

#: Spalten der Aufschlüsselung der Behältnisse (174 mm, volle Satzbreite), Reihenfolge wie
#: BEHAELTNIS_BEDARF_SPALTEN; die erste trägt den Fall der LK 3 („LK 3, separat, unterschiedliche Suchgegenstände“).
BEHAELTNIS_BEDARF_PDF_SPALTEN = [76.5 * mm, 14.5 * mm, 12 * mm, 29.5 * mm, 20.5 * mm, 21 * mm]
_BEHAELTNIS_ZAHL = ParagraphStyle("SHSBehaeltnisZahl", parent=_STYLES["Normal"], fontSize=18, leading=22,
                                  alignment=1, fontName=_SCHRIFT_FETT)
_BEHAELTNIS_KLASSE = ParagraphStyle("SHSBehaeltnisKlasse", parent=_STYLES["Normal"], fontSize=9.5, alignment=1)
_BEHAELTNIS_KLEIN = ParagraphStyle("SHSBehaeltnisKlein", parent=_STYLES["Normal"], fontSize=8, leading=10)


def _behaeltnis_abschnitt(bedarf: dict) -> list:
    """„Vorgeschlagene Anzahl Behältnisse“ (Marco 23.12.2026): Zahl je Klasse groß, LK 3 als Spanne mit
    den drei Fällen, Aufschlüsselung und ganz unten klein die Gesamtzahl. Inhalt und Texte wie
    desktop_behaeltnisse.BehaeltnisBedarfWidget."""
    def zahl(klasse: dict) -> str:
        if klasse["von"] == klasse["bis"]:
            return str(klasse["von"])
        return f'{klasse["von"]} <font size="11" name="{_SCHRIFT}">bis</font> {klasse["bis"]}'

    zahlen = Table([[Paragraph(k["bezeichnung"], _BEHAELTNIS_KLASSE) for k in bedarf["klassen"]],
                    [Paragraph(zahl(k), _BEHAELTNIS_ZAHL) for k in bedarf["klassen"]]], colWidths=[58 * mm] * 3)
    zahlen.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
        ("LINEAFTER", (0, 0), (1, -1), 0.5, colors.grey),
        ("TOPPADDING", (0, 1), (-1, 1), 0),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 2 * mm),
    ]))
    teile = [Paragraph(BEHAELTNIS_BEDARF_TITEL, _ABSCHNITT_LINKS), zahlen, Spacer(1, 2 * mm),
             Paragraph(BEHAELTNIS_KLASSEN_SATZ, _TEXT)]
    faelle = [z for z in bedarf["zeilen"] if z["fall"]]
    if faelle:
        texte = behaeltnis_lk3_texte(bedarf["neue_po"])
        liste = Table([[z["fall"], str(z["gesamt"])] for z in faelle], colWidths=[150 * mm, 24 * mm])
        liste.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("FONTSIZE", (0, 0), (-1, -1), 9.5),
            ("FONTNAME", (0, 0), (0, -1), _SCHRIFT),
            ("FONTNAME", (1, 0), (1, -1), _SCHRIFT_FETT),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ]))
        teile += [Spacer(1, 3 * mm), Paragraph(texte["titel"], _TEXT_FETT), Spacer(1, 1 * mm), liste,
                  Spacer(1, 1.5 * mm), Paragraph(texte["hinweis"], _TEXT)]
    rechnung = Table([BEHAELTNIS_BEDARF_SPALTEN] + [behaeltnis_bedarf_zeilentexte(z) for z in bedarf["zeilen"]],
                     colWidths=BEHAELTNIS_BEDARF_PDF_SPALTEN)
    rechnung.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
        ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
    ]))
    teile += [Spacer(1, 4 * mm), Paragraph(BEHAELTNIS_RECHNUNG_TITEL, _TEXT_FETT), Spacer(1, 1 * mm), rechnung,
              Spacer(1, 1.5 * mm)]
    teile += [Paragraph(satz, _BEHAELTNIS_KLEIN) for satz in BEHAELTNIS_RECHNUNG_SAETZE]
    return teile + [Spacer(1, 3 * mm), Paragraph(behaeltnis_gesamt_text(bedarf), _BEHAELTNIS_KLEIN)]


def erstelle_leistungsrichter_bedarf_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Übersicht zur Berechnung der benötigten Richter: zeigt je Prüfung die Starts und die
    einzelnen Suchen (1 ED = 1 Suche, 1 DK = 3 Suchen), darunter alle Suchen zusammen und die
    (aufgerundete) Anzahl benötigter Richter bei höchstens 36 Suchen je Richter. Wörter wie in der
    Ansicht „Richter & Behältnisse“ (desktop_bedarf.py, Marco 24.12.2026). Darunter die
    vorgeschlagene Anzahl Behältnisse (_behaeltnis_abschnitt)."""
    veranstaltung = get_veranstaltung(conn)
    teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)

    story: list = []
    titel = "Richter-Bedarf"
    if veranstaltung:
        titel += f" – {_p_wert(veranstaltung['verein'])} ({_datum_kurz(veranstaltung['datum'])})"
    story.append(Paragraph(titel, _TITEL))
    story.append(Paragraph(
        "Eine Einzeldisziplin (ED) ist eine Suche, ein Dreikampf (DK) sind drei. Ein "
        f"Richter darf höchstens {LR_EINHEITEN_PRO_RICHTER} einzelne Suchen an einem "
        "Prüfungstag richten.",
        _HINWEIS,
    ))
    story.append(Spacer(1, 2 * mm))

    gesamt_einheiten = 0
    if not teilnehmer:
        story.append(Paragraph("Keine Starts erfasst.", _TEXT))
    else:
        labels = sortiere_pruefungen({leistungsklasse_label(t) for t in teilnehmer})
        daten = [["Prüfung", "Starts", "Suchen je Start", "Suchen"]]
        for label in labels:
            gruppe = [t for t in teilnehmer if leistungsklasse_label(t) == label]
            einheiten_je_teilnehmer = LR_EINHEITEN_JE_ART[gruppe[0]["art"]]
            summe = len(gruppe) * einheiten_je_teilnehmer
            gesamt_einheiten += summe
            daten.append([label, str(len(gruppe)), str(einheiten_je_teilnehmer), str(summe)])

        # C13: zusammen 174 mm (Satzbreite), vorher 185 mm und damit im Seitenrand.
        tabelle = Table(daten, colWidths=[70 * mm, 27 * mm, 43 * mm, 34 * mm], repeatRows=1)
        tabelle.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
            ("FONTSIZE", (0, 0), (-1, -1), 9.5),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ("TOPPADDING", (0, 0), (-1, -1), 2 * mm),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2 * mm),
        ]))
        story.append(tabelle)

    richter_benoetigt = math.ceil(gesamt_einheiten / LR_EINHEITEN_PRO_RICHTER) if gesamt_einheiten else 0
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph(
        f"Einzelne Suchen: {gesamt_einheiten} (höchstens {LR_EINHEITEN_PRO_RICHTER} je Richter)", _TEXT_FETT))
    story.append(Paragraph(f"Richter mindestens nötig: {richter_benoetigt}", _TEXT_FETT))
    hinweis = mindestzahl_hinweis(berechne_teilnehmer_lk_uebersicht(conn))  # R18
    if hinweis:
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(hinweis, _TEXT))

    # Behältnisse - derselbe Inhalt wie in der Anzeige (desktop_behaeltnisse.py), auch ohne
    # Teilnehmer (dann mit Nullen). KeepTogether: Zahl und Erklärung nie auf zwei Seiten getrennt.
    story.append(Spacer(1, 8 * mm))
    story.append(KeepTogether(_behaeltnis_abschnitt(berechne_behaeltnis_bedarf(conn))))

    _liste_bauen(story, pfad)


# --- Abrechnung Leistungsrichter ---------------------------------------------
#
# Marco 09.11.2026: Übersicht über Fahrtkosten und Tagespauschale je Leistungsrichter und
# eine Quittung je Richter (Rechnung und Betrag in Worten: lr_abrechnung.py).

_QUITTUNG_TITEL = ParagraphStyle("SHSQuittungTitel", parent=_STYLES["Heading1"], fontSize=24, spaceAfter=6 * mm)
_QUITTUNG_TEXT = ParagraphStyle("SHSQuittungText", parent=_STYLES["Normal"], fontSize=12, leading=16)
# Bezeichnungen links: gleiche Größe und Zeilenhöhe wie der Text daneben (gleiche Grundlinie)
_QUITTUNG_LABEL = ParagraphStyle("SHSQuittungLabel", parent=_QUITTUNG_TEXT, fontName=_SCHRIFT_FETT)
_QUITTUNG_UNTERSCHRIFT = ParagraphStyle("SHSQuittungUnterschrift", parent=_STYLES["Normal"], fontSize=10, leading=13)


def _abrechnung_kopf(veranstaltung: dict | None) -> str:
    if not veranstaltung:
        return ""
    return f"{_p_wert(veranstaltung.get('verein'))} ({_datum_kurz(veranstaltung.get('datum'))})"


def erstelle_abrechnung_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Übersicht der Abrechnung der Leistungsrichter: je Richter Kilometer, Fahrtkosten,
    Tagespauschale und Summe, darunter die Gesamtsumme."""
    veranstaltung = get_veranstaltung(conn)
    zeilen = lr_abrechnungszeilen(veranstaltung)
    story: list = [Paragraph(f"Abrechnung Leistungsrichter – {_abrechnung_kopf(veranstaltung)}", _TITEL)]
    story.append(Paragraph(
        f"Vergütung {lr_satz_text(lr_km_satz_des_termins(veranstaltung))} € je Kilometer, "
        f"Tagespauschale {lr_euro_text(lr_pauschale_des_termins(veranstaltung))} je Leistungsrichter "
        "(abweichende Sätze einzelner Richter sind in der Zeile angegeben).",
        _HINWEIS,
    ))
    story.append(Spacer(1, 2 * mm))
    if not zeilen:
        story.append(Paragraph("Keine Leistungsrichter eingetragen.", _TEXT))
    else:
        daten = [["Leistungsrichter", "km", "Satz je km", "Fahrtkosten", "Tagespauschale", "Summe"]]
        for z in zeilen:
            daten.append([
                Paragraph(_p_wert(z.name), _TEXT), lr_km_text(z.km), f"{lr_satz_text(z.km_satz)} €",
                lr_euro_text(z.fahrtkosten), lr_euro_text(z.pauschale), lr_euro_text(z.summe),
            ])
        daten.append(["Gesamt", "", "", "", "", lr_euro_text(lr_gesamtsumme(zeilen))])
        tabelle = Table(daten, colWidths=[58 * mm, 18 * mm, 22 * mm, 26 * mm, 28 * mm, 22 * mm], repeatRows=1)
        tabelle.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
            ("FONTNAME", (0, -1), (-1, -1), _SCHRIFT_FETT),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 2 * mm),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2 * mm),
        ]))
        story.append(tabelle)
    _liste_bauen(story, pfad)


def erstelle_checkliste_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Checkliste zum Prüfungstermin zum Ausdrucken (Marco 10.11.2026, UI-Abgleich): alle
    Kategorien mit ihren Punkten (feste, eigene; Ausgeblendetes entfällt), erledigte Punkte
    mit „[x]“, offene mit „[ ]“, dazu der Stand je Kategorie."""
    import checkliste

    veranstaltung = get_veranstaltung(conn)
    erledigt = checkliste.erledigte(veranstaltung)
    kategorien = checkliste.struktur(veranstaltung)
    alle = checkliste.alle_kennungen(kategorien)
    story: list = [Paragraph(f"Checkliste zum Prüfungstermin – {_abrechnung_kopf(veranstaltung)}", _TITEL)]
    story.append(Paragraph(f"{len([k for k in alle if k in erledigt])} von {len(alle)} Punkten erledigt.", _HINWEIS))
    for kat in kategorien:
        if not kat.punkte:
            continue
        zeilen = [["[x]" if p.kennung in erledigt else "[ ]", Paragraph(_p_wert(p.text), _TEXT)] for p in kat.punkte]
        erledigte_zahl = sum(1 for p in kat.punkte if p.kennung in erledigt)
        tabelle = Table(zeilen, colWidths=[12 * mm, 158 * mm])
        tabelle.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (0, -1), _SCHRIFT_FETT),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 1 * mm),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1 * mm),
        ]))
        # Übliche Kategorien bleiben ganz zusammen, nur sehr lange (viele eigene Punkte) brechen um.
        story.append(_MitUeberschrift(
            Paragraph(f"{_p_wert(kat.titel)} ({erledigte_zahl}/{len(kat.punkte)})", _ABSCHNITT_LINKS),
            tabelle, ganz_bis=A4[1] / 2,
        ))
    if len(story) == 2:
        story.append(Paragraph("Die Checkliste ist leer.", _TEXT))
    _liste_bauen(story, pfad)


def erstelle_quittungen_pdf(conn: sqlite3.Connection, pfad: str, nummer: int | None = None) -> None:
    """Quittung(en) der Leistungsrichter, jede auf einer eigenen Seite (Betrag, Betrag in
    Worten, Zahlender, Zweck, Ort/Datum, Unterschrift des Empfängers). Mit `nummer` (Position
    1-5) nur die Quittung dieses Richters - der Desktop erzeugt sie je Richter einzeln."""
    veranstaltung = get_veranstaltung(conn) or {}
    zeilen = lr_abrechnungszeilen(veranstaltung)
    if nummer is not None:
        zeilen = [z for z in zeilen if z.nummer == nummer]
    story: list = []
    if not zeilen:
        story.append(Paragraph("Keine Leistungsrichter eingetragen.", _TEXT))
    for index, z in enumerate(zeilen):
        if index:
            story.append(PageBreak())
        ort = veranstaltung.get("ort") or ""
        zweck = (
            f"Leistungsrichter bei der Prüfung am {_datum_kurz(veranstaltung.get('datum'))}"
            + (f" in {_p_wert(ort)}" if ort else "")
            + f": Fahrtkosten {lr_km_text(z.km)} km × {lr_satz_text(z.km_satz)} € = {lr_euro_text(z.fahrtkosten)}, "
            f"Tagespauschale {lr_euro_text(z.pauschale)}"
        )
        zeilen_tabelle = Table([
            [Paragraph("Betrag:", _QUITTUNG_LABEL), Paragraph(f"<b>{lr_euro_text(z.summe)}</b>", _QUITTUNG_TEXT)],
            [Paragraph("in Worten:", _QUITTUNG_LABEL), Paragraph(_p_wert(lr_betrag_in_worten(z.summe)), _QUITTUNG_TEXT)],
            [Paragraph("von:", _QUITTUNG_LABEL), Paragraph(_p_wert(veranstaltung.get("verein")), _QUITTUNG_TEXT)],
            [Paragraph("für:", _QUITTUNG_LABEL), Paragraph(zweck, _QUITTUNG_TEXT)],
            [Paragraph("Empfänger:", _QUITTUNG_LABEL), Paragraph(_p_wert(z.name), _QUITTUNG_TEXT)],
        ], colWidths=[36 * mm, 138 * mm])
        zeilen_tabelle.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (1, 0), (1, -1), 0.5, colors.grey),
            ("LEFTPADDING", (0, 0), (0, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 3 * mm),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
        ]))
        story.append(Paragraph("Quittung", _QUITTUNG_TITEL))
        story.append(zeilen_tabelle)
        story.append(Spacer(1, 6 * mm))
        story.append(Paragraph("Den Betrag habe ich dankend erhalten.", _QUITTUNG_TEXT))
        story.append(Spacer(1, 25 * mm))
        unterschrift = Table([
            ["", "", ""],  # Ort, Datum und Unterschrift trägt der Empfänger von Hand ein
            [Paragraph("Ort, Datum", _QUITTUNG_UNTERSCHRIFT), "", Paragraph("Unterschrift des Empfängers", _QUITTUNG_UNTERSCHRIFT)],
        ], colWidths=[70 * mm, 24 * mm, 80 * mm])
        unterschrift.setStyle(TableStyle([
            ("LINEBELOW", (0, 0), (0, 0), 0.5, colors.black),
            ("LINEBELOW", (2, 0), (2, 0), 0.5, colors.black),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, 0), 8 * mm),
            ("TOPPADDING", (0, 1), (-1, 1), 1 * mm),
        ]))
        story.append(unterschrift)
    SimpleDocTemplate(
        pfad, pagesize=A4,
        topMargin=25 * mm, bottomMargin=16 * mm, leftMargin=18 * mm, rightMargin=18 * mm,
    ).build(story)


# --- Zeitplan --------------------------------------------------------------
#
# Layout eigens entworfen (das Original hatte für den Zeitplan keine Berechnungslogik,
# siehe Fortschritt.md - es wurde dort nur eine von Hand geplante Liste eingelesen und
# angezeigt): eine Seite je Richter mit einer Zeile je Teilnehmer bzw. je Pause,
# jeweils mit Start-/Endzeit (siehe db.berechne_zeitplan). Jede Art/Leistungsklasse-
# Kombination (ED LK 1-3, DK LK 1-3) bekommt eine EIGENE, feste Farbe (unabhängig von der
# Disziplin) als schnelle visuelle Orientierung für den Richter - z. B. damit alle drei
# Disziplin-Blöcke eines Dreikampf-Teilnehmers derselben Leistungsklasse durchgehend
# gleich eingefärbt bleiben, statt je nach Disziplin zu wechseln.

_ZEITPLAN_ZEILE = ParagraphStyle("SHSZeitplanZeile", parent=_STYLES["Normal"], fontSize=9, leading=11)
_ZEITPLAN_ZEIT = ParagraphStyle("SHSZeitplanZeit", parent=_STYLES["Normal"], fontSize=9.5, fontName=_SCHRIFT_FETT, leading=11)
_ZEITPLAN_PAUSE_TEXT = ParagraphStyle("SHSZeitplanPauseText", parent=_STYLES["Normal"], fontSize=9, fontName=_SCHRIFT_KURSIV, leading=11)

#: Feste Farbe je Art/Leistungsklasse-Kombination - es gibt höchstens sechs (ED/DK × LK
#: 1-3, siehe CHECK-Constraints in db.SCHEMA), daher reicht eine feste Zuordnung ohne
#: dynamische Farbvergabe; dieselbe Leistungsklasse sieht dadurch in jedem Export gleich
#: aus, unabhängig davon, welche Leistungsklassen im jeweiligen Termin sonst vorkommen.
_ZEITPLAN_FARBE_JE_LK = {
    ("ED", 1): colors.HexColor("#d9ead3"),   # grün
    ("ED", 2): colors.HexColor("#fff2cc"),   # gelb
    ("ED", 3): colors.HexColor("#cfe2f3"),   # blau
    ("DK", 1): colors.HexColor("#f4cccc"),   # rot
    ("DK", 2): colors.HexColor("#d9d2e9"),   # lila
    ("DK", 3): colors.HexColor("#fce5cd"),   # orange
}
_ZEITPLAN_PAUSE_FARBE = colors.HexColor("#eeeeee")


def _zeitplan_zeile_farbe(zeile: dict):
    if zeile["typ"] == "pause":
        return _ZEITPLAN_PAUSE_FARBE
    return _ZEITPLAN_FARBE_JE_LK[(zeile["art"], zeile["stufe"])]


def _zeitplan_richter_tabelle(plan: dict) -> Table:
    daten = [["Uhrzeit", "Art / LK / Disziplin", "Start-Nr.", "Name", "Hund"]]
    stil = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
        ("FONTNAME", (0, 0), (-1, 0), _SCHRIFT_FETT),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 1.8 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8 * mm),
    ]
    for i, zeile in enumerate(plan["zeilen"], start=1):
        zeit_text = f"{zeile['start'].strftime('%H:%M')} – {zeile['ende'].strftime('%H:%M')}"
        art_text = (_p_wert(zeitplan_bezeichnung(zeile.get("art"), zeile.get("stufe"), zeile.get("disziplin")))
                    if zeile["typ"] != "pause" else "")
        if zeile.get("fortsetzung"):  # eine feste Pause hat den Block unterbrochen (Marco 25.12.2026)
            art_text += f'<br/><font name="{_SCHRIFT_KURSIV}">Fortsetzung nach der Pause</font>'
        if zeile["typ"] == "pause":
            daten.append([
                Paragraph(zeit_text, _ZEITPLAN_ZEIT),
                Paragraph(_p_wert(zeile["bezeichnung"]), _ZEITPLAN_PAUSE_TEXT),
                "", "", "",
            ])
            stil.append(("SPAN", (1, i), (4, i)))
        elif zeile["teilnehmer"] is None:
            # Bereits angelegter Prüfungsblock, für den (noch) kein passender Teilnehmer
            # gemeldet ist - erscheint trotzdem als Zeile, statt spurlos zu fehlen.
            daten.append([
                Paragraph(zeit_text, _ZEITPLAN_ZEIT),
                Paragraph(art_text, _ZEITPLAN_ZEILE),
                Paragraph("(noch keine Teilnehmer gemeldet)", _ZEITPLAN_PAUSE_TEXT),
                "", "",
            ])
            stil.append(("SPAN", (2, i), (4, i)))
        else:
            t = zeile["teilnehmer"]
            daten.append([
                Paragraph(zeit_text, _ZEITPLAN_ZEIT),
                Paragraph(art_text, _ZEITPLAN_ZEILE),
                Paragraph(_p_wert(t["startnummer"]), _ZEITPLAN_ZEILE),
                Paragraph(f"{_p_wert(t['nachname'])}, {_p_wert(t['vorname'])}", _ZEITPLAN_ZEILE),
                Paragraph(_p_wert(t["rufname_hund"]), _ZEITPLAN_ZEILE),
            ])
        stil.append(("BACKGROUND", (0, i), (-1, i), _zeitplan_zeile_farbe(zeile)))

    tabelle = Table(daten, colWidths=[28 * mm, 55 * mm, 20 * mm, 55 * mm, 42 * mm], repeatRows=1)
    tabelle.setStyle(TableStyle(stil))
    return tabelle


def erstelle_zeitplan_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Zeitplan-PDF: eine Seite je Richter mit der vollständigen, zeilenweise
    berechneten Abfolge (siehe db.berechne_zeitplan) aus Prüfungsblöcken (eine Zeile je
    Teilnehmer, mit Start-/Endzeit) und Pausen - farblich nach Art/Leistungsklasse
    unterschieden (jede der sechs möglichen Kombinationen ED/DK × LK 1-3 hat eine feste,
    eigene Farbe, siehe _ZEITPLAN_FARBE_JE_LK). Richter ohne Einträge fehlen (Nachtest 2,
    N7: ein leerer „Richter 4“ stand sonst als eigene Seite darin); hat keiner Einträge,
    enthält die PDF nur einen entsprechenden Hinweis statt einer leeren Seite."""
    veranstaltung = get_veranstaltung(conn)
    alle_plaene = berechne_zeitplan(conn)
    plaene = [plan for plan in alle_plaene if plan["zeilen"]]

    story: list = []
    if not plaene:
        titel = "Zeitplan"
        if veranstaltung:
            titel += f" – {_p_wert(veranstaltung['verein'])} ({_datum_kurz(veranstaltung['datum'])})"
        story.append(Paragraph(titel, _TITEL))
        hinweis = ("Noch keine Prüfungsblöcke/Pausen eingeplant." if alle_plaene
                   else "Es sind noch keine Richter/Zeitplan-Einträge angelegt.")
        story.append(Paragraph(hinweis, _TEXT))
    else:
        for i, plan in enumerate(plaene):
            if i > 0:
                story.append(PageBreak())
            titel = f"Zeitplan – {_p_wert(plan['richter'])}"
            if veranstaltung:
                titel += f" ({_p_wert(veranstaltung['verein'])}, {_datum_kurz(veranstaltung['datum'])})"
            story.append(Paragraph(titel, _TITEL))
            story.append(Spacer(1, 2 * mm))
            story.append(_zeitplan_richter_tabelle(plan))

    _liste_bauen(story, pfad, oben=14, seite=16)


# --- Anmeldeformular (ausfüllbares PDF) --------------------------------------
# Nutzerwunsch 28.09.2026: Das bisherige Word-Anmeldeformular wird durch ein vom Programm je
# Termin erzeugtes, ausfüllbares PDF ersetzt. Der Kopf (Veranstalter, Verband, Meldestelle,
# Datum) ist fest eingedruckt, ankreuzbar sind nur die für den Termin angebotenen Prüfungen
# (Veranstaltungsdaten im Reiter "Verwaltung"). Die Teilnehmer füllen es z. B. in Acrobat
# Reader oder im Browser aus; das zurückgeschickte PDF liest der Reiter "Formular-Import"
# direkt ein (db_import.importiere_anmeldeformular_pdf).
# Bewusst mit reportlab.pdfgen.canvas statt wie die übrigen Berichte mit platypus: platypus
# kennt keine Formularfelder, canvas.acroForm setzt Textfelder und Kästchen an feste
# Koordinaten - und das Formular ist ohnehin ein festes Einseiten-Layout ohne Umbruch.
# Die Feldnamen stammen ausschließlich aus db.py (ANMELDEFORMULAR_*), damit Erzeugung und
# Import nie auseinanderlaufen.

_AF_RAND = 16 * mm
_AF_BREITE = A4[0] - 2 * _AF_RAND
_AF_SPALTEN_ABSTAND = 8 * mm
_AF_SPALTE = (_AF_BREITE - _AF_SPALTEN_ABSTAND) / 2
_AF_FELD_HOEHE = 14
_AF_ZEILE = 18      # Abstand zweier Eingabezeilen
_AF_KREUZ = 10      # Kantenlänge der Ankreuzkästchen
_AF_LUECKE = 6      # Abstand zwischen zwei Feldern/Kästchen derselben Zeile
_AF_SCHRIFT = 9     # ganzzahlig, reportlab schreibt die Feld-Schriftgröße als %d
_AF_MELDESTELLE_MAX_ZEILEN = 7  # darüber wird gekürzt (Schrift bliebe sonst unter ~6,5 pt)
_AF_FELD_HINTERGRUND = colors.HexColor("#eef3fb")
_AF_FELD_RAHMEN = colors.HexColor("#7f8fa9")

#: Neue PO 6.1 (Marco 15.12.2026): neben „Bitte ankreuzen!“ im Formular ab dem 01.01.2027.
AF_PRUEFUNGEN_HINWEIS_2027 = "Je Hund bis zu zwei Einzeldisziplinen oder einen Dreikampf ankreuzen."
#: Ab dem 01.01.2027 statt des U11-Hinweises über den Gegenstandsfeldern, auch wenn nur LK 1
#: angeboten ist (Marco 16.12.2026). Zwei Zeilen mit Beispiel (B7, UX-Test 12/2026, Marco
#: 16.12.2026): die erste steht rechts neben der Überschrift „Gegenstände“, die zweite an der Stelle
#: des bisherigen einzeiligen Hinweises - das Formular wird dadurch nicht höher.
AF_GEGENSTAENDE_HINWEIS_2027 = (
    "Je Einzeldisziplin ein Gegenstand; zwei Einzeldisziplinen derselben LK: 1. Feld für die obere, "
    "2. Feld für die untere.",
    "Dreikampf: LK 1 ein Gegenstand für alle drei Disziplinen (nur das 1. Feld), LK 2 zwei, "
    "LK 3 drei Gegenstände.",
)
#: Abstand der ersten Hinweiszeile vom linken Rand: hinter der Überschrift „Gegenstände“ (fett, 10 pt).
AF_GEGENSTAENDE_HINWEIS_X = stringWidth("Gegenstände", _SCHRIFT_FETT, 10) + 8
#: Titel des Anmeldeformulars (B7, Marco 16.12.2026; vorher „Anmeldeformular SHS-Wettkampf“ aus der
#: Word-Vorlage des Vereins).
AF_TITEL = "Anmeldung zur Prüfung (VDH PO-SHS)"


def _af_gegenstand_felder(stufe: int, neue_po: bool) -> int:
    """Gegenstandsfelder im Block der LK `stufe`: so viele, wie die LK Gegenstände hat. Ab der neuen
    PO hat LK 1 ein zweites Feld für die zweite Einzeldisziplin (Marco 16.12.2026); dieselbe Regel
    liest der Import (db_import._formular_gegenstaende)."""
    return max(stufe, 2) if neue_po else stufe

_AF_ERKLAERUNG = [
    "Mir ist bekannt, dass die Teilnahme ohne gültige Tollwutschutzimpfung des Hundes nicht "
    "erlaubt ist und die Teilnahme auf eigene Rechnung und Gefahr erfolgt.",
    "Der Hund ist haftpflichtversichert und – soweit von einer Landeshundeordnung betroffen – "
    "liegt eine Haltererlaubnis vor.",
    "Ich akzeptiere die derzeit gültige Prüfungsordnung Spürhundsport des VDH.",
    "Ich verpflichte mich, nach Eingang einer Meldebestätigung das in der Ausschreibung "
    "genannte Startgeld zu zahlen.",
    "Ich erkläre mich einverstanden, dass meine hier aufgeführten persönlichen Daten im Rahmen "
    "der Prüfung verwendet werden (Kommunikation des Ausrichters, Erfassung in "
    "Auswertesoftware, Übergabe der Prüfungsunterlagen an die Statistik führende Stelle bzw. "
    "den Wertungsrichter und übergeordnete Verbände).",
]
_AF_ERKLAERUNG_FETT = (
    "Mit meiner Unterschrift bestätige ich, dass ich Kenntnis von der "
    "Tierschutz-Hundeverordnung habe und diese beachte."
)
_AF_ERKLAERUNG_STIL = ParagraphStyle(
    "SHSAnmeldeErklaerung", parent=_STYLES["Normal"], fontName=_SCHRIFT, fontSize=8, leading=9.8,
)


class _Feld(NamedTuple):
    """Beschriftetes Textfeld einer Formularzeile; `breite` None = restliche Spaltenbreite."""
    label: str
    name: str
    breite: float | None = None
    hinweis: str | None = None  # Tooltip, v. a. für Felder ohne eigene Beschriftung


class _Kreuz(NamedTuple):
    """Beschriftung mit dahinterliegendem Ankreuzkästchen."""
    label: str
    name: str


class _Text(NamedTuple):
    """Reiner Text innerhalb einer Formularzeile (z. B. die Einheit "cm")."""
    text: str


def _af_textbreite(text: str, fett: bool = False) -> float:
    return stringWidth(text, _SCHRIFT_FETT if fett else _SCHRIFT, _AF_SCHRIFT)


def _af_hart_umbrechen(zeilen: list[str], max_breite_pt: float) -> list[str]:
    """Bricht Zeilen zusätzlich zeichenweise um, die auch nach simpleSplit noch zu breit
    sind - simpleSplit trennt nur an Leerzeichen, ein einzelnes sehr langes Wort (lange
    E-Mail-Adresse, URL) liefe sonst über den Kopfkasten des Anmeldeformulars hinaus
    (zweite Verifikation 28.09.2026, N2)."""
    ergebnis: list[str] = []
    for zeile in zeilen:
        while stringWidth(zeile, _SCHRIFT, _AF_SCHRIFT) > max_breite_pt and len(zeile) > 1:
            laenge = len(zeile) - 1
            while laenge > 1 and stringWidth(zeile[:laenge], _SCHRIFT, _AF_SCHRIFT) > max_breite_pt:
                laenge -= 1
            ergebnis.append(zeile[:laenge])
            zeile = zeile[laenge:]
        ergebnis.append(zeile)
    return ergebnis


def _af_label_breite(label: str) -> float:
    return _af_textbreite(label) + 6 if label else 0


def _af_platzbedarf(segment) -> float:
    """Mindestbreite eines Zeilensegments (für die Restbreite eines `_Feld` ohne Breite)."""
    if isinstance(segment, _Text):
        return _af_textbreite(segment.text)
    if isinstance(segment, _Kreuz):
        return _af_label_breite(segment.label) + _AF_KREUZ
    return _af_label_breite(segment.label) + (segment.breite or 0)


class _AnmeldeformularZeichner:
    """Zeichnet das Anmeldeformular von oben nach unten auf eine A4-Seite; `self.y` ist
    jeweils die Oberkante der nächsten Zeile."""

    def __init__(self, c: rl_canvas.Canvas):
        self.c = c
        self.y = A4[1] - 10 * mm

    # -- Grundbausteine --

    def text(self, x: float, y: float, text: str, groesse: float = _AF_SCHRIFT, fett: bool = False) -> None:
        self.c.setFont(_SCHRIFT_FETT if fett else _SCHRIFT, groesse)
        self.c.drawString(x, y, text)

    def textfeld(self, name: str, x: float, y_unten: float, breite: float, hinweis: str) -> None:
        self.c.acroForm.textfield(
            name=name, tooltip=hinweis, x=x, y=y_unten, width=breite, height=_AF_FELD_HOEHE,
            fontName="Helvetica", fontSize=_AF_SCHRIFT, textColor=colors.black,
            fillColor=_AF_FELD_HINTERGRUND, borderColor=_AF_FELD_RAHMEN, borderWidth=0.5,
            fieldFlags="", maxlen=None,
        )

    def kreuz(self, name: str, x: float, y_unten: float, hinweis: str) -> None:
        # fieldFlags="" statt reportlab-Standard "required": sonst markieren manche
        # Viewer jedes nicht angekreuzte Kästchen als Pflichtfeld.
        self.c.acroForm.checkbox(
            name=name, tooltip=hinweis, x=x, y=y_unten, size=_AF_KREUZ, buttonStyle="cross",
            textColor=colors.black, fillColor=_AF_FELD_HINTERGRUND, borderColor=_AF_FELD_RAHMEN,
            borderWidth=0.5, fieldFlags="",
        )

    def ueberschrift(self, titel: str, abstand_oben: float = 7, zusatz: str | None = None) -> None:
        """Abschnittsüberschrift mit Linie; `zusatz` steht klein auf derselben Grundlinie rechts daneben
        (B7: erste Zeile des Gegenstands-Hinweises, AF_GEGENSTAENDE_HINWEIS_X passt zu 10 pt fett)."""
        self.y -= abstand_oben
        self.text(_AF_RAND, self.y - 10, titel, groesse=10, fett=True)
        if zusatz:
            self.text(_AF_RAND + AF_GEGENSTAENDE_HINWEIS_X, self.y - 10, zusatz, groesse=_AF_SCHRIFT - 1)
        self.c.setStrokeColor(colors.grey)
        self.c.setLineWidth(0.4)
        self.c.line(_AF_RAND, self.y - 13.5, _AF_RAND + _AF_BREITE, self.y - 13.5)
        self.c.setStrokeColor(colors.black)
        self.y -= 18

    # -- Formularzeilen --

    def _spalte(self, x: float, breite: float, segmente: list, label_breite: float) -> None:
        """Eine Spalte der aktuellen Zeile. `label_breite` ist die Breite der Beschriftung
        des ersten Felds, damit die Felder eines Abschnitts bündig untereinander stehen."""
        y_feld = self.y - _AF_FELD_HOEHE
        y_text = y_feld + 4  # Grundlinie der Beschriftung, mittig zur Feldhöhe
        cursor = x
        for i, segment in enumerate(segmente):
            if isinstance(segment, _Text):
                self.text(cursor, y_text, segment.text)
                cursor += _af_textbreite(segment.text) + _AF_LUECKE
                continue
            if segment.label:
                self.text(cursor, y_text, segment.label)
            label_breite_hier = _af_label_breite(segment.label)
            if i == 0 and isinstance(segment, _Feld):
                label_breite_hier = max(label_breite_hier, label_breite)
            cursor += label_breite_hier
            hinweis = segment.label.rstrip(": ")
            if isinstance(segment, _Kreuz):
                self.kreuz(segment.name, cursor, y_feld + (_AF_FELD_HOEHE - _AF_KREUZ) / 2, hinweis)
                cursor += _AF_KREUZ + 2 * _AF_LUECKE
                continue
            feld_breite = segment.breite
            if feld_breite is None:
                rest = sum(_af_platzbedarf(s) + _AF_LUECKE for s in segmente[i + 1:])
                feld_breite = x + breite - cursor - rest
            self.textfeld(segment.name, cursor, y_feld, feld_breite, segment.hinweis or hinweis)
            cursor += feld_breite + _AF_LUECKE

    def abschnitt(self, titel: str, zeilen: list[tuple]) -> None:
        """Abschnitt mit Überschrift und Eingabezeilen. Jede Zeile ist (links, rechts) für
        zwei Spalten (rechts darf leer sein) oder (ganze_breite,) für eine durchgehende Zeile."""
        self.ueberschrift(titel)

        def label_spalte(index: int) -> float:
            breiten = [
                _af_label_breite(z[index][0].label) for z in zeilen
                if len(z) == 2 and z[index] and isinstance(z[index][0], _Feld)
            ]
            return max(breiten, default=0)

        label_links, label_rechts = label_spalte(0), label_spalte(1)
        for zeile in zeilen:
            if len(zeile) == 1:
                self._spalte(_AF_RAND, _AF_BREITE, zeile[0], 0)
            else:
                links, rechts = zeile
                self._spalte(_AF_RAND, _AF_SPALTE, links, label_links)
                self._spalte(_AF_RAND + _AF_SPALTE + _AF_SPALTEN_ABSTAND, _AF_SPALTE, rechts, label_rechts)
            self.y -= _AF_ZEILE

    # -- Feste Formularteile --

    def titel_und_kopf(self, veranstaltung: dict) -> None:
        titel = AF_TITEL
        self.text(_AF_RAND, self.y - 16, titel, groesse=17, fett=True)
        self.c.setLineWidth(1)
        self.c.line(_AF_RAND, self.y - 19, _AF_RAND + stringWidth(titel, _SCHRIFT_FETT, 17), self.y - 19)
        self.y -= 30

        # Kopfkasten: links Veranstalter/Meldestelle, rechts Verband/Datum - nur Text,
        # keine Felder (kommt aus den Veranstaltungsdaten).
        innen = 5
        x_rechts = _AF_RAND + _AF_BREITE * 0.62
        label_links = _af_textbreite("Meldestelle:", fett=True) + 6
        label_rechts = _af_textbreite("Verband:", fett=True) + 6
        wert_x_links = _AF_RAND + innen + label_links
        wert_breite_links = x_rechts - innen - wert_x_links
        wert_x_rechts = x_rechts + innen + label_rechts
        wert_breite_rechts = _AF_RAND + _AF_BREITE - innen - wert_x_rechts

        meldestelle: list[str] = []
        for absatz in (veranstaltung.get("meldestelle") or "").strip().splitlines():
            meldestelle += _af_hart_umbrechen(
                simpleSplit(absatz.strip(), _SCHRIFT, _AF_SCHRIFT, wert_breite_links) or [""],
                wert_breite_links,
            )
        # Bis 5 Zeilen in normaler Größe; eine noch längere Meldestelle wird enger und
        # kleiner gesetzt, damit das Formular sicher auf EINE Seite passt. Höchstens
        # _AF_MELDESTELLE_MAX_ZEILEN Zeilen (danach "…"), sonst würde die Schrift ohne
        # Untergrenze unleserlich klein (Verifikation 28.09.2026, Befund 7b).
        if len(meldestelle) > _AF_MELDESTELLE_MAX_ZEILEN:
            meldestelle = meldestelle[:_AF_MELDESTELLE_MAX_ZEILEN]
            # Zweite Verifikation 28.09.2026, N3: so weit kürzen, dass " …" noch in die
            # Breite passt, statt über den Kasten hinauszuragen.
            letzte = meldestelle[-1].rstrip()
            while letzte and stringWidth(letzte + " …", _SCHRIFT, _AF_SCHRIFT) > wert_breite_links:
                letzte = letzte[:-1].rstrip()
            meldestelle[-1] = letzte + " …"
        zeilenabstand = min(11, 5 * 11 / max(len(meldestelle), 1))
        meldestelle_groesse = min(_AF_SCHRIFT, zeilenabstand * 0.82)
        hoehe_oben = 18
        # UX-Test 02.10.2026, K6: Ort unter dem Datum - braucht eine zweite Zeile rechts.
        ort = (veranstaltung.get("ort") or "").strip()
        hoehe_unten = max(29 if ort else 18, len(meldestelle) * zeilenabstand + 7)
        oben = self.y
        unten = oben - hoehe_oben - hoehe_unten

        self.c.setLineWidth(0.7)
        self.c.rect(_AF_RAND, unten, _AF_BREITE, hoehe_oben + hoehe_unten)
        self.c.line(_AF_RAND, oben - hoehe_oben, _AF_RAND + _AF_BREITE, oben - hoehe_oben)
        self.c.line(x_rechts, unten, x_rechts, oben)

        def wert(x: float, y: float, text: str, max_breite: float) -> None:
            groesse = _schriftgroesse_fuer_breite(text, max_breite, _AF_SCHRIFT + 1, 7)
            if stringWidth(text, _SCHRIFT, groesse) > max_breite:
                # Passt auch bei 7 pt nicht: mit „…“ kürzen statt über Kasten und Seitenrand zu laufen
                # (Durchsicht 28.11.2026, B2).
                text = text.rstrip()
                while text and stringWidth(text + "…", _SCHRIFT, groesse) > max_breite:
                    text = text[:-1].rstrip()
                text += "…"
            self.text(x, y, text, groesse=groesse)

        y1 = oben - 12.5
        self.text(_AF_RAND + innen, y1, "Veranstalter:", fett=True)
        wert(wert_x_links, y1, veranstaltung.get("verein") or "", wert_breite_links)
        self.text(x_rechts + innen, y1, "Verband:", fett=True)
        wert(wert_x_rechts, y1, veranstaltung.get("verband") or "", wert_breite_rechts)

        y2 = oben - hoehe_oben - 12.5
        self.text(_AF_RAND + innen, y2, "Meldestelle:", fett=True)
        for i, zeile in enumerate(meldestelle):
            self.text(wert_x_links, y2 - i * zeilenabstand, zeile, groesse=meldestelle_groesse)
        self.text(x_rechts + innen, y2, "Datum:", fett=True)
        wert(wert_x_rechts, y2, datum_anzeige(veranstaltung.get("datum")), wert_breite_rechts)
        if ort:
            self.text(x_rechts + innen, y2 - 11, "Ort:", fett=True)
            wert(wert_x_rechts, y2 - 11, ort, wert_breite_rechts)
        self.y = unten

    def pruefungen(self, angebot: list, neue_po: bool = False) -> None:
        """"Bitte ankreuzen!"-Kasten: je Art/Disziplin eine Reihe, je Leistungsklasse eine
        Spalte (wie im bisherigen Word-Formular), nicht angebotene Prüfungen fehlen. Ab der neuen
        PO (6.1, Marco 15.12.2026) steht rechts daneben, was je Hund angekreuzt werden darf -
        in derselben Zeile, damit das Formular nicht höher wird."""
        self.y -= 12
        self.text(_AF_RAND, self.y - 9, "Bitte ankreuzen!", fett=True)
        if neue_po:
            self.text(_AF_RAND + _af_textbreite("Bitte ankreuzen!", fett=True) + 8, self.y - 9,
                      AF_PRUEFUNGEN_HINWEIS_2027)
        self.y -= 13
        reihen: list[tuple] = []
        for p in angebot:
            if (p.art, p.disziplin) not in reihen:
                reihen.append((p.art, p.disziplin))
        innen = 6
        reihen_abstand = 17
        spalten_breite = (_AF_BREITE - 2 * innen) / 3
        label_breite = max(_af_textbreite(f"{p.bezeichnung}:") for p in angebot) + 8
        hoehe = len(reihen) * reihen_abstand + 5
        self.c.setLineWidth(0.7)
        self.c.rect(_AF_RAND, self.y - hoehe, _AF_BREITE, hoehe)
        for r, reihe in enumerate(reihen):
            y_kreuz = self.y - (r + 1) * reihen_abstand
            for p in angebot:
                if (p.art, p.disziplin) != reihe:
                    continue
                x = _AF_RAND + innen + (p.stufe - 1) * spalten_breite
                self.text(x, y_kreuz + 2, f"{p.bezeichnung}:")
                self.kreuz(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + p.kuerzel, x + label_breite, y_kreuz, p.bezeichnung)
        self.y -= hoehe

    def gegenstaende(self, stufen: list[int], neue_po: bool = False) -> None:
        """Je angebotener Leistungsklasse so viele Gegenstands-Felder, wie die LK
        Gegenstände hat (LK 1: eins, LK 2: zwei, LK 3: drei); ab der neuen PO hat LK 1 zwei
        (_af_gegenstand_felder). Die Felder stehen in denselben drei Spalten wie bisher, das
        zweite LK-1-Feld macht das Formular also nicht höher."""
        # B7: ab der neuen PO steht die erste Hinweiszeile rechts neben der Überschrift (über der Linie).
        self.ueberschrift("Gegenstände", zusatz=AF_GEGENSTAENDE_HINWEIS_2027[0] if neue_po else None)
        if neue_po or max(stufen, default=1) >= 2:
            # UX-Test 02.10.2026, U11: bei Einzeldisziplin gibt es nur einen Gegenstand. Ab der neuen
            # PO darf ein Hund zwei Einzeldisziplinen laufen; der Import ordnet bei derselben LK den
            # zweiten Gegenstand der zweiten Disziplin zu (Marco 15.12.2026). Weil dann auch LK 1 zwei
            # Felder hat, steht der Hinweis ab der neuen PO immer da (Marco 16.12.2026).
            self.text(
                _AF_RAND, self.y - 8,
                AF_GEGENSTAENDE_HINWEIS_2027[1] if neue_po else
                "Bei Einzeldisziplin (Trümmer, Behältnisse, Fläche) nur den ersten Gegenstand angeben – "
                "mehrere Gegenstände nur beim Dreikampf (DK).",
                groesse=_AF_SCHRIFT - 1,
            )
            self.y -= 12
        label_breite = _af_label_breite("LK 3:") + 4
        feld_breite = (_AF_BREITE - label_breite - 2 * _AF_LUECKE) / 3
        for stufe in stufen:
            segmente = [
                _Feld(f"LK {stufe}:" if n == 1 else "", anmeldeformular_gegenstand_feld(stufe, n), feld_breite,
                      f"Gegenstand {n} für LK {stufe}")
                for n in range(1, _af_gegenstand_felder(stufe, neue_po) + 1)
            ]
            self._spalte(_AF_RAND, _AF_BREITE, segmente, label_breite)
            self.y -= _AF_ZEILE

    def erklaerung_und_unterschrift(self) -> None:
        self.y -= 6
        titel = "Erklärung des Teilnehmers:"
        self.text(_AF_RAND, self.y - 9, titel, fett=True)
        self.c.setLineWidth(0.6)
        self.c.line(_AF_RAND, self.y - 11, _AF_RAND + _af_textbreite(titel, fett=True), self.y - 11)
        self.y -= 13
        text = "<br/>".join(_xml_escape(s) for s in _AF_ERKLAERUNG)
        text += f"<br/><b>{_xml_escape(_AF_ERKLAERUNG_FETT)}</b>"
        absatz = Paragraph(text, _AF_ERKLAERUNG_STIL)
        _, hoehe = absatz.wrapOn(self.c, _AF_BREITE, A4[1])
        absatz.drawOn(self.c, _AF_RAND, self.y - hoehe)
        self.y -= hoehe + 18

        y_linie = self.y - _AF_FELD_HOEHE
        self.text(_AF_RAND, y_linie + 4, "Datum:")
        self.textfeld(ANMELDEFORMULAR_UNTERSCHRIFT_DATUM, _AF_RAND + _af_label_breite("Datum:"), y_linie, 32 * mm, "Datum")
        x_unterschrift = _AF_RAND + _AF_BREITE * 0.48
        self.c.setLineWidth(0.6)
        self.c.line(x_unterschrift, y_linie, _AF_RAND + _AF_BREITE, y_linie)
        # Marco 27.12.2026: Der eingetippte Name genügt, niemand muss zum Unterschreiben ausdrucken.
        self.textfeld(ANMELDEFORMULAR_UNTERSCHRIFT_NAME, x_unterschrift, y_linie, _AF_BREITE * 0.52,
                      "Unterschrift: Der eingetippte Name genügt")
        self.text(x_unterschrift, y_linie - 9, "Unterschrift des Teilnehmers (Name eintippen genügt) /", groesse=7.5)
        self.text(x_unterschrift, y_linie - 18, "bei Minderjährigen Unterschrift eines Erziehungsberechtigten", groesse=7.5)
        self.y = y_linie - 18


def erstelle_anmeldeformular_pdf(conn: sqlite3.Connection, pfad: str) -> None:
    """Ausfüllbares Anmeldeformular (eine A4-Seite) für den geöffneten Termin, siehe
    Kommentar oben. Ohne hinterlegte angebotene Prüfungen gibt es nichts anzukreuzen -
    dann ValueError mit einem für den Nutzer verständlichen Hinweis."""
    veranstaltung = get_veranstaltung(conn) or {}
    angebot = angebotene_pruefungen(veranstaltung)
    if not angebot:
        raise ValueError("Bitte zuerst in den Veranstaltungsdaten die angebotenen Prüfungen auswählen.")

    c = rl_canvas.Canvas(pfad, pagesize=A4)
    c.setTitle(AF_TITEL)
    if veranstaltung.get("verein"):
        c.setAuthor(veranstaltung["verein"])
    z = _AnmeldeformularZeichner(c)
    z.titel_und_kopf(veranstaltung)
    neue_po = _neue_po(veranstaltung)
    z.pruefungen(angebot, neue_po)
    z.gegenstaende(sorted({p.stufe for p in angebot}), neue_po)

    def adresse(praefix: str) -> tuple:
        return (
            [_Feld("Straße / Nr.:", f"{praefix}strasse"), _Feld("", f"{praefix}hausnummer", 14 * mm, "Hausnummer")],
            [_Feld("PLZ / Wohnort:", f"{praefix}plz", 16 * mm, "PLZ"), _Feld("", f"{praefix}ort", None, "Wohnort")],
        )

    z.abschnitt("Hundeführer", [  # B7 (Marco 16.12.2026), vorher „Wettkampfteilnehmer“
        ([_Feld("Vorname:", "vorname")], [_Feld("Name:", "nachname")]),
        adresse(""),
        ([_Feld("Mitgl.-Nr.:", "mitgliedsnummer")], [_Feld("Telefonnummer:", "telefon")]),
        ([_Feld("E-Mail:", "email")], [_Feld("Mitgliedsverein:", "verein")]),
        ([_Feld("Verband:", "verband")], []),
        ([
            _Text("Am Prüfungstag habe ich das 18. Lebensjahr vollendet:"),
            _Kreuz("Ja", ANMELDEFORMULAR_VOLLJAEHRIG_JA),
            _Kreuz("Nein", ANMELDEFORMULAR_VOLLJAEHRIG_NEIN),
        ],),
    ])
    z.abschnitt("Falls abweichend von Teilnehmer – Angaben des Hundeeigentümers", [
        ([_Feld("Vorname:", "halter_vorname")], [_Feld("Name:", "halter_nachname")]),
        adresse("halter_"),
        ([_Feld("Mitgl.-Nr.:", "halter_mitgliedsnummer")], [_Feld("Mitgliedsverein:", "halter_mitgliedsverein")]),
        ([_Feld("LU-Nr.:", "halter_lu_nr")], []),
    ])
    z.abschnitt("Angaben zum Hund", [
        ([_Feld("Zuchtbuchname:", "zwingername")], [_Feld("Rufname des Hundes:", "rufname_hund")]),
        ([_Feld("Rasse:", "rasse")], [_Feld("Wurfdatum:", "wurftag", hinweis="Wurfdatum (TT.MM.JJJJ)")]),
        (
            [_Feld("Größe in cm:", "schulterhoehe_cm", 18 * mm, "Größe in cm"), _Text("cm")],
            [_Feld("Tollwutimpfung gültig bis:", "tollwutimpfung_bis",
                   hinweis="Tollwutimpfung gültig bis (TT.MM.JJJJ)")],
        ),
        (
            [
                _Kreuz("Chip-Nr.:", ANMELDEFORMULAR_KENNZEICHNUNG_CHIP),
                _Kreuz("Täto-Nr.:", ANMELDEFORMULAR_KENNZEICHNUNG_TAETO),
                _Feld("", "kennzeichnung_nr", None, "Chip- bzw. Täto-Nummer"),
            ],
            [_Kreuz("Hündin:", ANMELDEFORMULAR_HUENDIN), _Kreuz("Rüde:", ANMELDEFORMULAR_RUEDE)],
        ),
    ])
    z.erklaerung_und_unterschrift()
    c.showPage()
    c.save()
