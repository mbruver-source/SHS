"""
Ansicht „Termindaten“ der Desktop-Oberfläche: Verein, Ort, Datum und die übrigen Angaben zur
Veranstaltung in zwei Karten. Geändert werden sie im Fenster „Veranstaltungsdaten bearbeiten“
(desktop_dialoge_termin.VeranstaltungsDialog).

Bewusst KEIN `import app` (siehe desktop_programm.py): gemeinsame Helfer liegen in
desktop_gemeinsam.py.
"""

from __future__ import annotations

from collections import Counter

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from db import (
    ALLE_PRUEFUNGEN,
    angebotene_pruefungen,
    get_veranstaltung,
    lies_pruefungsdatum,
    list_teilnehmer,
    neue_po_gilt,
    pruefungs_kuerzel,
    startnummer_bereiche,
)
from desktop_bausteine import AnsichtsKopf, FussLeiste, Karte, RollBereich, SpaltenReihe, UmbruchLabel, trennlinie
from desktop_dialoge import VeranstaltungsDialog
from desktop_gemeinsam import _aktualisiere_veranstaltung_feld, _ausfuehren, kopf_unterzeile, kurzer_hinweis
from desktop_richterabgleich import NurImZeitplanHinweis, NurInTermindatenHinweis
from desktop_startnummern import vergebene_nummern
from lr_abrechnung import gebuehr_text
from shs_core import po_stichtag_text

_FEHLT = "noch nicht eingetragen"


class _AngabenKarte(Karte):
    """Karte mit je einer Zeile „Bezeichnung, Wert“. Werte stammen aus der Termin-Datei: reiner Text (S-1)."""

    def __init__(self, titel: str, *bezeichnungen: str):
        super().__init__(titel)
        self._werte: dict[str, UmbruchLabel] = {}
        raster = QGridLayout()
        raster.setHorizontalSpacing(16)
        raster.setVerticalSpacing(7)
        raster.setColumnStretch(1, 1)
        for nr, bezeichnung in enumerate(bezeichnungen):
            raster.addWidget(trennlinie(), 2 * nr, 0, 1, 2)
            name = QLabel(bezeichnung)
            name.setObjectName("leise")
            wert = UmbruchLabel()
            raster.addWidget(name, 2 * nr + 1, 0, Qt.AlignTop)
            raster.addWidget(wert, 2 * nr + 1, 1)
            self._werte[bezeichnung] = wert
        self.inhalt.addLayout(raster)
        self.inhalt.addStretch()

    def setzen(self, bezeichnung: str, wert, fehlt: str = _FEHLT) -> None:
        label = self._werte[bezeichnung]
        text = str(wert or "").strip()
        # Eingetragenes halbfett, Fehlendes leise - gelb wäre zu viel: Die meisten Angaben sind freiwillig.
        name = "zeilenTitel" if text else "leise"
        if label.objectName() != name:
            label.setObjectName(name)
            label.style().unpolish(label)
            label.style().polish(label)
        label.setText(text or fehlt)

    def wert(self, bezeichnung: str) -> str:
        return self._werte[bezeichnung].text()


class TermindatenAnsicht(QWidget):
    """Zeigt alle Angaben des Termins; geändert werden sie im VeranstaltungsDialog."""

    eigener_titel = True  # siehe AnsichtsKopf

    # Nach dem Speichern - das Hauptfenster aktualisiert Fenstertitel, Seitenleiste und Überblick.
    veranstaltung_geaendert = Signal()

    def __init__(self, conn, parent=None):
        super().__init__(parent)
        self.conn = conn

        self.bearbeiten_btn = QPushButton("Veranstaltungsdaten bearbeiten…")
        self.bearbeiten_btn.clicked.connect(self._veranstaltung_bearbeiten)
        self.kopf = AnsichtsKopf("Termindaten", haupt=self.bearbeiten_btn)

        # Kurz mit Hilfe-Symbol, der volle Text im Tooltip (Marco 01.11.2026).
        hinweis = kurzer_hinweis(
            "Verein, Ort, Datum, Richter, Gebühren, angebotene Prüfungen und Startnummern-"
            "Bereiche – erscheinen in den PDFs und im Anmeldeformular.",
            "Über „Veranstaltungsdaten bearbeiten…“ lassen sich Verein, Ort und Datum "
            "sowie Vereins-Nr., Prüfungsnummer, Richter 1-5, Prüfungsleiter und die "
            "Prüfungsgebühr ED/DK nachtragen bzw. ändern - sie erscheinen im Kopf der "
            "Statistik-PDF bzw. in der Übersicht für Prüfungsleitung (siehe "
            "„Ausdrucke“) und stehen oft erst kurz vor dem Prüfungstag fest. Verband, "
            "Meldestelle und die angebotenen Prüfungen bestimmen Kopf und Ankreuzfelder des "
            "Anmeldeformulars (Ansicht „Ausdrucke“), die Startnummern-Bereiche die Vergabe der "
            "Startnummern.",
        )

        self.veranstaltung_karte = _AngabenKarte(
            "Veranstaltung", "Verein", "Vereins-Nr.", "Datum", "Prüfungsordnung", "Ort", "Prüfungsnummer",
            "Prüfungsleiter", "Verband", "Meldestelle")
        self.pruefungen_karte = _AngabenKarte(
            "Richter und Prüfungen", "Richter", "Gebühr Einzeldisziplin", "Gebühr Dreikampf",
            "Angebotene Prüfungen", "Startnummern-Bereiche")
        self.fuss = FussLeiste("Fehlendes lässt sich jederzeit mit „Veranstaltungsdaten bearbeiten…“ nachtragen.")
        self.status_label = self.fuss.status_label

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.kopf)
        layout.addWidget(hinweis)
        self.nur_im_zeitplan = NurImZeitplanHinweis(conn)
        self.nur_in_termindaten = NurInTermindatenHinweis(conn)
        for zeile in (self.nur_im_zeitplan, self.nur_in_termindaten):
            zeile.uebernommen.connect(self._richter_uebernommen)
        layout.addWidget(RollBereich(self.nur_im_zeitplan, self.nur_in_termindaten,
                                     SpaltenReihe(self.veranstaltung_karte, self.pruefungen_karte)), 1)
        layout.addWidget(self.fuss)
        self.aktualisieren()

    def aktualisieren(self) -> None:
        """Liest die Angaben frisch aus der Datenbank."""
        v = get_veranstaltung(self.conn) or {}
        karte = self.veranstaltung_karte
        for bezeichnung, spalte in (
            ("Verein", "verein"), ("Vereins-Nr.", "vereins_nr"), ("Ort", "ort"), ("Prüfungsnummer", "pruefungsnummer"),
            ("Prüfungsleiter", "pruefungsleiter"), ("Verband", "verband"), ("Meldestelle", "meldestelle"),
        ):
            karte.setzen(bezeichnung, v.get(spalte))
        karte.setzen("Datum", kopf_unterzeile(v.get("datum"), None, None))
        karte.setzen("Prüfungsordnung", self._pruefungsordnung(v.get("datum")), "richtet sich nach dem Datum")

        karte = self.pruefungen_karte
        richter = [str(v[f"wertungsrichter_{n}"]) for n in range(1, 6) if v.get(f"wertungsrichter_{n}")]
        karte.setzen("Richter", "\n".join(richter))
        for bezeichnung, spalte in (("Gebühr Einzeldisziplin", "pruefungsgebuehr_ed"),
                                    ("Gebühr Dreikampf", "pruefungsgebuehr_dk")):
            karte.setzen(bezeichnung, gebuehr_text(v.get(spalte)))
        # Feste Leerzeichen: „DK LK 1“ bricht nicht mitten in der Bezeichnung um.
        karte.setzen("Angebotene Prüfungen",
                     ", ".join(p.bezeichnung.replace(" ", "\u00a0") for p in angebotene_pruefungen(v)),
                     "noch keine angehakt")
        bereiche = startnummer_bereiche(v)
        karte.setzen("Startnummern-Bereiche", "\n".join(
            f"{p.bezeichnung}: {bereiche[p.kuerzel][0]} bis {bereiche[p.kuerzel][1]}"
            for p in ALLE_PRUEFUNGEN if p.kuerzel in bereiche), "keine festgelegt")
        self.nur_im_zeitplan.aktualisieren()
        self.nur_in_termindaten.aktualisieren()

    def _richter_uebernommen(self, meldung: str) -> None:
        """Nach „Übernehmen“ in einem der Hinweise; der Knopf verschwindet mit ihm, der Fokus braucht einen Platz."""
        self.aktualisieren()
        self.bearbeiten_btn.setFocus()
        self.fuss.melden(meldung)
        self.veranstaltung_geaendert.emit()

    @staticmethod
    def _pruefungsordnung(datum) -> str:
        """Welche Prüfungsordnung zum Prüfungsdatum gilt; leer ohne lesbares Datum."""
        tag = lies_pruefungsdatum(datum)
        if tag is None:
            return ""
        return (f"neue, ab {po_stichtag_text()}" if neue_po_gilt(tag) else f"bisherige, bis {po_stichtag_text(-1)}")

    def bereiche_bearbeiten(self) -> None:
        """Öffnet die Veranstaltungsdaten gleich bei den Startnummern-Bereichen (Sprung aus der Meldung, dass sie
        fehlen)."""
        self._veranstaltung_bearbeiten(bereiche=True)

    def _veranstaltung_bearbeiten(self, _an: bool = False, bereiche: bool = False) -> None:
        self.fuss.meldung_weg()  # sonst stünde nach „Abbrechen“ noch das „gespeichert“ vom letzten Mal da
        aktuell = get_veranstaltung(self.conn) or {}
        # Über den gemeinsamen Helfer statt direkt set_veranstaltung, damit das vom
        # Zeitplan-Tab gepflegte Feld zeitplan_start dabei erhalten bleibt (dieser Dialog
        # hat dafür bewusst kein eigenes Feld, siehe ZeitplanTab). Gespeichert wird im
        # Dialog vor dem Schließen (Desktop-Prüfung 14.10.2026, Teil 2 Nr. 1).
        dialog = VeranstaltungsDialog(
            self, vorbelegung=aktuell, bearbeiten=True,
            speichern=lambda d: _aktualisiere_veranstaltung_feld(self.conn, **d.veranstaltung_werte()),
            starts=Counter(pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"])
                           for t in list_teilnehmer(self.conn, nur_teilnehmende=True)),
            nummern=vergebene_nummern(self.conn),
        )
        if bereiche:
            dialog.bereiche_zeigen()
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        self.aktualisieren()
        self.fuss.melden("Veranstaltungsdaten gespeichert.")
        self.veranstaltung_geaendert.emit()
