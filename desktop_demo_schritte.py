"""
Die Schritte und Aktionen der geführten Demoprüfung (seit 11.11.2026 aus desktop_demo.py
ausgelagert, Methoden unverändert): _schritte_aufbauen liefert die Schrittliste, die
_aktionen_* die vorgeführten Handgriffe. Als Mixin von DemoTour, weil die Aktionen auf deren
Zustand zugreifen (self.fenster, self._markieren …). Bewusst KEIN `import app`.
"""

from __future__ import annotations

import os
import random
from typing import Callable

from PySide6.QtWidgets import (
    QDialog,
)

import demo_daten
import pdf_export
from db import (
    NeuerTeilnehmer,
    add_teilnehmer,
    angebotene_pruefungen,
    berechne_auswertung,
    fehlende_startnummern_vergeben,
    get_veranstaltung,
    list_zeitplan_richter,
    pruefung_nach_kuerzel,
    pruefung_sortierschluessel,
    pruefungs_kuerzel,
    set_veranstaltung,
    setze_stechen_sieger,
    startnummer_bereiche,
    vergebene_startnummern,
    zeitplan_richter_aus_veranstaltung_anlegen,
)
from desktop_demo_panel import DemoSchritt, _lebt
from desktop_dialoge import TeilnehmerDialog, VeranstaltungsDialog
from desktop_gemeinsam import (
    _ABBRUCH_SPALTE,
    _DQ_SPALTE,
    _ERGEBNIS_SPALTEN_JE_DISZIPLIN,
    _aktualisiere_veranstaltung_feld,
    _ausdrucke_ordner,
    _export_dateiname,
    _pfad_anzeige,
)
from shs_core import DQ_GRUENDE, DQ_GRUND_HUNDEFUEHRER, po_stichtag_text, stechen_gruppen


class DemoFehler(Exception):
    """Ein Schritt ließ sich nicht vorführen (z. B. weil im Dialog etwas geändert wurde) -
    der Text erscheint im Erklärfenster."""


class _DemoSchritteMixin:
    """Schrittliste und Aktionen der Demo; wird von DemoTour geerbt (siehe Moduldocstring)."""

    # --- Die einzelnen Schritte ----------------------------------------------

    def _schritte_aufbauen(self) -> list[DemoSchritt]:
        zurueck = (
            "Danach bist du wieder in deinem vorherigen Termin."
            if not self.eigenes_fenster else "Danach siehst du wieder den Startbildschirm."
        )
        return [
            DemoSchritt(
                "Willkommen zur Demoprüfung",
                # B5/B8 (UX-Test 12/2026): Die Wahl der PO steht am Anfang, nicht im letzten Absatz.
                self._po_satz() +
                "Die Demo spielt einen kompletten Prüfungstag einmal vor: vom Anlegen des "
                "Termins über Teilnehmer, Zeitplan und Ergebnisse bis zur Ergebnisliste.\n\n"
                "Das Programm klickt und tippt selbst. Ist ein Schritt fertig, geht es nach einer "
                "Lesezeit (je nach Textlänge) von allein weiter – oder du drückst „Weiter“. Wer selbst "
                "bestimmen will, nimmt den Haken bei „Automatisch weiter“ heraus. „Schritt zurück“ "
                "nimmt ab Schritt 4 den letzten Schritt zurück und spielt ihn noch einmal ab (bis "
                "dahin zeigt „Vorheriger Text“ die Erklärung davor). Ein farbiger "
                "Rahmen zeigt jeweils, wo gerade gearbeitet wird. Wer es eilig hat: „Weiter“ "
                "füllt einen laufenden Schritt sofort fertig aus.\n\n"
                "Alle Namen und Daten sind erfunden. Der Demo-Termin liegt in einem "
                "temporären Ordner und wird am Ende gelöscht – deine echten Termine bleiben "
                "unberührt. „Beenden“ bricht jederzeit ab.",
                self._aktionen_willkommen,
            ),
            DemoSchritt(
                "1. Neuen Termin anlegen",
                "Jede Prüfung beginnt mit einem Termin. Im Startbildschirm öffnet „Neuen "
                "Termin anlegen…“ dieses Fenster.\n\n"
                "Pflicht sind nur Verein und Datum – daraus entsteht der Dateiname. Richter "
                "und Prüfungsleiter erscheinen später im Zeitplan und auf den Ausdrucken. "
                "Verband und Meldestelle stehen im Kopf des Anmeldeformulars.\n\n"
                "„Angebotene Prüfungen“ legt fest, was die Teilnehmer auf dem Anmeldeformular "
                "ankreuzen können. Die Startnummern-Bereiche sorgen dafür, dass man jeder "
                "Nummer ansieht, zu welcher Prüfung sie gehört.\n\n"
                "Normalerweise liegt die Termin-Datei im Termine-Ordner – die Demo nutzt "
                "einen temporären Ordner.",
                self._aktionen_termin_dialog,
            ),
            DemoSchritt(
                "2. Termin gespeichert",
                "Mit OK prüft das Programm die Angaben und legt den Termin an. Ein Termin ist "
                "genau eine Datei – darin steht alles: Teilnehmer, Zeitplan und Ergebnisse.\n\n"
                "Links siehst du jetzt das Menü mit allen Ansichten, durch die die Demo geht. "
                "„Datensicherung“ und „Richter am Handy“ hat sie gesperrt, weil beide mit deinen "
                "echten Terminen arbeiten.",
                self._aktionen_termin_speichern,
            ),
            DemoSchritt(
                "3. Einen Teilnehmer erfassen",
                "Unter „Teilnehmer“ öffnet „Teilnehmer hinzufügen…“ (oder Strg+N von jeder "
                "Ansicht aus) die Erfassungsmaske.\n\n"
                f"Wichtig ist das Feld „Prüfung“: „{pruefung_nach_kuerzel('ED1-Trümmerfeld').bezeichnung}“ "
                "ist eine Einzeldisziplin (ED: Trümmerfeld, Flächensuche oder Behältnisstrecke), "
                f"„{pruefung_nach_kuerzel('DK1').bezeichnung}“ der Dreikampf (DK) aus allen drei. LK ist die "
                "Leistungsklasse. Bei ED gibt es genau einen Suchgegenstand.\n\n"
                "Die Startnummer bleibt hier bewusst offen – sie wird gleich für alle "
                "gemeinsam vergeben.",
                self._aktionen_teilnehmer_dialog,
            ),
            DemoSchritt(
                "4. Weitere Meldungen",
                "Die übrigen Meldungen kommen dazu. In der Praxis tippt man sie selten ab: "
                "Meist kommen sie über das ausfüllbare Anmeldeformular (eine PDF-Datei) oder eine "
                "Tabelle (CSV-Datei, z. B. aus Excel) – beides liest „Meldungen einlesen“ ein.\n\n"
                "Achte auf die Spalte „Anmerkungen“: Bei Hugo Hansen fehlt die Chip-Nummer. "
                "Solche orangefarbenen Warnungen sollten vor dem Prüfungstag geklärt sein."
                + ("" if not self.neue_po else
                   "\n\nNach der neuen Prüfungsordnung darf ein Hund einen Dreikampf oder bis zu zwei "
                   "verschiedene Einzeldisziplinen laufen: Ilka Iversen meldet ihren Hund Ida im "
                   "Trümmerfeld und in der Flächensuche. Das Programm erkennt denselben Hund an der "
                   "gleichen Chip-Nummer."),
                self._aktionen_weitere_teilnehmer,
            ),
            DemoSchritt(
                "5. Startnummern vergeben",
                "„Fehlende Startnummern vergeben…“ verteilt die Nummern auf einen Schlag: je "
                "Prüfung lückenlos aus dem im Termin hinterlegten Bereich, innerhalb der "
                "Prüfung nach Namen sortiert.\n\n"
                "Bereits vergebene Nummern ändert das Programm nie – kommen später Meldungen "
                "dazu, einfach erneut drücken.",
                self._aktionen_startnummern,
            ),
            DemoSchritt(
                "6. Wer hat bezahlt?",
                "„Als bezahlt markieren“ setzt den Zahlungsstatus für alle markierten "
                "Teilnehmer, ohne die Erfassungsmaske zu öffnen – praktisch am Anmeldetisch.\n\n"
                "Mit dem Filter „Gebühr“ siehst du sofort, wer noch offen ist: hier Hugo "
                "Hansen. Das Suchfeld findet jeden Teilnehmer nach Name, Hund oder Startnummer, "
                "und ein Rechtsklick auf eine Zeile zeigt die Aktionen der Knöpfe.",
                self._aktionen_bezahlt,
            ),
            DemoSchritt(
                "7. Zeitplan",
                "Der „Zeitplan“ legt für jeden Richter aus den Termindaten eine Spalte "
                "an. „Automatisch verteilen…“ macht daraus einen ausgewogenen Vorschlag.\n\n"
                "Dreikampf-Teams laufen dabei nie gleichzeitig bei zwei Richtern und halten "
                "den Mindestabstand ein. Der Vorschlag lässt sich danach von Hand ändern, "
                "Start- und Endzeiten rechnet das Programm selbst. „Offene Starts“ rechts oder "
                "die Zeile unter den Spalten zeigt, ob jede Prüfung eingeplant ist."
                + ("" if not self.neue_po else
                   " Nach der neuen Prüfungsordnung gilt das auch für die beiden Einzeldisziplinen "
                   "eines Hundes (hier Ida): Sie liegen nie gleichzeitig.")
                + ("" if demo_daten.zeitplan_start(self._heute) is None else
                   f"\n\nDie Demo spielt an einem Freitag. Nach der neuen Prüfungsordnung beginnt eine "
                   f"Freitagsprüfung frühestens um {demo_daten.zeitplan_start(self._heute)} Uhr, deshalb steht "
                   f"im Feld „Zeitplan-Start“ diese Uhrzeit statt 09:00."),
                self._aktionen_zeitplan,
            ),
            DemoSchritt(
                "8. Ergebnisse eintragen",
                "Am Prüfungstag kommen die Punkte unter „Ergebnisse eintragen“: je Disziplin die "
                "Suchleistung (0–60) und die Anzeigeleistung (0–40). Beim Dreikampf stehen "
                "alle drei Disziplinen nebeneinander in einer Zeile.\n\n"
                "Startnummer eintippen, Enter, dann die Punkte: Enter springt ins nächste Feld und nach dem "
                "letzten zurück in die Suche. Anklicken und lostippen geht auch, Entf leert die Zelle.\n\n"
                "Gelbe Zeilen sind noch nicht gespeichert.",
                self._aktionen_ergebnisse,
            ),
            DemoSchritt(
                "9. Disqualifikation",
                # Knapp halten: Der längste Schritt bestimmt die Breite des Erklärfensters (breite_festlegen). Die
                # Gründe stehen in den Listen der Tabelle.
                "Wird ein Team disqualifiziert, wählt man in der Spalte „Disqualifiziert“ (Klick oder Leertaste) den "
                "Grund oder „ohne Grund“. Das Programm leert und sperrt dann die Punkte; stehen schon welche darin, "
                "fragt es vorher nach."
                + ("" if self._mit_stechen else
                   f" Ab {po_stichtag_text()} gilt die Disqualifikation für alle Starts des Hundes, bei "
                   "unsportlichem Verhalten für alle Starts des Hundeführers.")
                + f" In der Demo wird {self._frieda_satz()}.\n\n"
                "Bricht ein Team ab, wählt man den Grund in der Spalte „Abbruch“. Die bis dahin erreichten Punkte "
                "bleiben eintragbar und zählen als Teilbewertung.\n\n"
                "In beiden Fällen gibt es keine Wertnote und keinen Platz, das Team zählt aber bei den Startern mit."
                + ("" if not self.neue_po else
                   "\n\nIda wird im Trümmerfeld disqualifiziert, das gilt auch für ihre Flächensuche. Lena Lorenz "
                   "bricht im Dreikampf ab.\n\n"
                   "Felix Fischer startet auch mit Fiete. Deshalb fragt das Programm: „Alle disqualifizieren“ (so in "
                   "der Demo) oder „Nur Starts von Frieda“. Beim nächsten Schritt schließt sich das Fenster von selbst."),
                self._aktionen_disqualifikation,
            ),
            DemoSchritt(
                "10. Speichern",
                "Erst der Knopf „… Änderungen speichern“ (oder Strg+S) schreibt die Eingaben in die "
                "Termin-Datei – die gelbe Markierung verschwindet.\n\n"
                "Vergisst man es doch einmal, fragt das Programm beim Wechsel der Ansicht nach. "
                "Beim Schließen des Programms speichert es automatisch.\n\n"
                "Notizen aus dem Online-Bewertungsbogen zeigt die Tabelle als kleines Symbol an der "
                "Disziplin (bei Greta Gerdes im Trümmerfeld): Halte die Maus darauf, um sie zu lesen. Mit "
                "Doppelklick auf das Symbol oder Rechtsklick änderst du sie.",
                self._aktionen_speichern,
            ),
            DemoSchritt(
                "11. Rangliste",
                "Die Rangliste rechnet Wertnoten und Plätze je Leistungsklasse selbst aus. "
                "ED (höchstens 100 Punkte): ab 96 Vorzüglich, ab 90 Sehr Gut, ab 80 Gut, ab "
                "70 Befriedigend. Dreikampf (höchstens 300): ab 286, 270, 240 bzw. 210 – und "
                "in jeder Disziplin mindestens 70 Punkte.\n\n"
                "Darunter heißt es „nicht Bestanden“ (rot, ohne Platz). "
                + ("Anna Albers und Ben Brandt sind mit je 96 Punkten gleichauf auf Platz 1 – dort "
                   "steht „Stechen offen“." if self._mit_stechen else
                   "Anna Albers und Ben Brandt haben je 96 Punkte; Anna Albers hat die höhere "
                   "Suchleistung (58 zu 57) und ist deshalb 1. In der Flächensuche LK 1 haben Daniel "
                   "Dietrich und Jonas Jansen gleiche Punkte und gleiche Suchleistung – sie teilen sich "
                   "Platz 1. Lena Lorenz steht mit ihrer Teilbewertung ohne Platz da."),
                self._aktionen_auswertung,
            ),
            DemoSchritt(
                "12. Stechen",
                (
                    "Bei Gleichstand auf Platz 1 entscheidet ein Stechen auf dem Platz. Das "
                    "Ergebnis trägt man mit „Stechen-Sieger festlegen…“ ein: Der Sieger wird 1., "
                    "die anderen werden 2.\n\n"
                    "In der Demo gewinnt Anna Albers."
                    if self._mit_stechen else
                    f"Für Prüfungen ab dem {po_stichtag_text()} entfällt das Stechen. Bei gleicher "
                    "Endpunktzahl entscheidet die bessere Suchleistung (im Dreikampf die Summe "
                    "der drei Suchleistungen), auf jedem Platz. Erst wenn auch sie gleich ist, "
                    "teilen sich die Teams den Platz. Die Rangliste nennt das unter der Tabelle."
                ),
                self._aktionen_stechen,
            ),
            DemoSchritt(
                "13. Ergebnisliste als PDF",
                "Unter „Ausdrucke“ liegen alle PDFs und Listen: Ergebnisliste, Etiketten "
                "(auch für die Behältnisse, mit einstellbarer Größe), Statistik, Bewertungsbögen "
                "(beim Dreikampf wahlweise ein Blatt je Disziplin), Zeitplan und mehr. Neben jedem „Erstellen“ "
                "steht kurz, wozu; bleibt die Maus auf der Zeile, erscheinen "
                "Einzelheiten.\n\n"
                # B1 (UX-Test 12/2026): Ab Werk wird ohne Nachfrage gespeichert (Marco 12.11.2026).
                # Knapp halten: Der längste Schritt bestimmt die Breite des Erklärfensters (breite_festlegen).
                "Ab Werk speichert das Programm jede Datei ohne Nachfrage im Ablageort, dem Ordner "
                "„Ausdrucke“ neben dem Termin („Ablageort öffnen“); wer selbst wählen will, nimmt den "
                "Haken „Dateien ohne Nachfrage …“ heraus (hier oder in den „Einstellungen“). Die Demo "
                "zeigt kurz „Richter & Behältnisse“ und erzeugt die Ergebnisliste und den Bewertungsbogen von "
                f"{self._bogen_teilnehmer()[1]} – „PDFs öffnen“ zeigt beide. Auch sie werden am Ende "
                "gelöscht (noch im PDF-Programm geöffnet: beim nächsten Programmstart)."
                + ("" if not self.neue_po else
                   " Neue PO: Die Bewertungsbögen zeigen die neuen Verleitungen, bei Lena Lorenz die "
                   "Teilpunkte; die Anzahl Behältnisse steht unter „Richter & Behältnisse“."),
                self._aktionen_pdf,
                hinweis_muster=self._pdf_hinweis(),
            ),
            DemoSchritt(
                "14. Abrechnung der Leistungsrichter",
                "Unter „Richter abrechnen“ steht je Richter eine Zeile mit den "
                "Namen aus den Veranstaltungsdaten. Du trägst die gefahrenen Kilometer (hin und "
                "zurück) ein; Fahrtkosten und Summe rechnet das Programm aus den Sätzen des "
                "Termins (Vergütung je km und Tagespauschale), die sich über „Sätze ändern…“ "
                "und in der Tabelle je Richter ändern lassen.\n\n"
                "„Übersicht als PDF…“ erzeugt die Gesamtabrechnung, „Quittung…“ je "
                "Richter eine Quittung, und „Als CSV speichern…“ liefert die Beträge für ein "
                "Vereinstool mit Ein- und Ausgaben.",
                self._aktionen_abrechnung,
            ),
            DemoSchritt(
                "15. Checkliste zum Prüfungstermin",
                "Damit am Prüfungstag nichts vergessen wird, gibt es eine "
                "Checkliste, gegliedert in Kategorien (zum Beispiel vor, während und nach der "
                "Prüfung). Erledigtes hakst du ab; oben steht, wie viele Punkte schon erledigt "
                "sind.\n\n"
                "Eigene Kategorien und Punkte lassen sich hinzufügen, nicht benötigte "
                "Schritte ausblenden (über „Liste anpassen“). Der „Überblick“ zeigt den Stand und "
                "die nächsten offenen Punkte.",
                self._aktionen_checkliste,
            ),
            DemoSchritt(
                "16. Richter am Tablet",
                "Bei größeren Prüfungen müssen die Ergebnisse nicht am Rechner der "
                "Prüfungsleitung eingetippt werden: Der Termin lässt sich im Web "
                "veröffentlichen, die Richter tragen ihre Punkte dann am Tablet oder Handy "
                "im Browser ein, und die Ergebnisse werden anschließend in den Termin "
                "übernommen.\n\n"
                "Im Web gibt es dafür eine Ergebnistabelle wie hier unter „Ergebnisse eintragen“, "
                "auch mit Disqualifikation und Abbruch; beides kommt beim Zurückholen mit.\n\n"
                "Veröffentlichen und Zurückholen gehen direkt aus dem Programm: unter "
                "„Richter am Handy“ mit „Für die Richter "
                "veröffentlichen…“ und „Ergebnisse der Richter holen…“ "
                "(verschlüsselt, mit dem Administrator-Konto der Web-Version). In der Demo "
                "ist diese Ansicht gesperrt.\n\n"
                "Wie das geht, steht im Handbuch in den Kapiteln „Für Richter: Ergebnisse im "
                "Browser eintragen“ und „Für die Prüfungsleitung: Termin im Web "
                "veröffentlichen“.",
                self._aktionen_nichts_markieren,
            ),
            DemoSchritt(
                "17. Demo-Termin löschen",
                "Das war ein kompletter Prüfungstag.\n\n"
                "Mit „Fertig“ wird der Demo-Termin samt Ergebnisliste und Bewertungsbogen gelöscht (eine "
                "noch im PDF-Programm geöffnete Datei beim nächsten Programmstart). " + zurueck + "\n\n"
                "Echte Termine löschst du im Startbildschirm über „Löschen…“ – vorher am "
                "besten unter „Datensicherung“ eine Sicherung erstellen.",
                self._aktionen_nichts_markieren,
            ),
        ]

    # --- Neue PO (Marco 16.12.2026) -------------------------------------------

    def _demo_teilnehmer(self) -> list[dict]:
        return demo_daten.teilnehmer(self.neue_po)

    def _demo_pruefungen(self) -> dict[str, tuple[int, int]]:
        return demo_daten.pruefungen(self.neue_po)

    def _po_satz(self) -> str:
        """Absatz zur Prüfungsordnung der Demo am Anfang der Einführung (B5/B8, UX-Test 12/2026: vorher
        stand die Wahl im letzten Absatz, während der Countdown schon lief). Solange die Wahl offen ist,
        läuft kein Countdown (DemoTour._countdown_starten)."""
        if self._neue_po_waehlbar:
            return ("Zuerst die Wahl der Prüfungsordnung: „Weiter“ spielt eine Prüfung heute nach der "
                    "bisherigen Prüfungsordnung (PO). „Neue PO vorführen“ spielt stattdessen eine Prüfung nach der "
                    f"neuen Prüfungsordnung (ab {po_stichtag_text()}) – mit einem Hund in zwei Einzeldisziplinen, einer "
                    "Disqualifikation für mehrere Starts, einem Abbruch mit Teilpunkten, einem geteilten Platz und "
                    "der Behältnisstrecke in Leistungsklasse 3. Bis du gewählt hast, geht die Demo nicht von allein "
                    "weiter.\n\n")
        if self.neue_po:
            return (f"Die Demo spielt eine Prüfung am {self._heute.strftime('%d.%m.%Y')} nach der neuen "
                    "Prüfungsordnung – mit einem Hund in zwei Einzeldisziplinen, einer Disqualifikation für "
                    "mehrere Starts, einem Abbruch mit Teilpunkten, einem geteilten Platz und der "
                    "Behältnisstrecke in Leistungsklasse 3.\n\n")
        return ""

    @staticmethod
    def _frieda_satz() -> str:
        """„Felix Fischer mit Frieda … disqualifiziert“ samt Grund (B8, UX-Test 12/2026: Frieda stand ohne
        Erklärung als disqualifiziert da)."""
        (eintrag,) = [t for t in demo_daten.TEILNEHMER if t.get("status") == "dq"]
        d = eintrag["daten"]
        grund = DQ_GRUENDE[eintrag["grund"]][0]
        return (f"{d['vorname']} {d['nachname']} mit {d['rufname_hund']} ({d['disziplin']} LK {d['stufe']}) "
                f"disqualifiziert, Grund: „{grund}“")

    def _aktionen_willkommen(self) -> list[Callable[[], None]]:
        def anbieten() -> None:
            self._markieren(None)
            if self._neue_po_waehlbar:
                self._panel.extra("Neue PO vorführen", self._neue_po_vorfuehren)

        return [anbieten]

    def _aktionen_nichts_markieren(self) -> list[Callable[[], None]]:
        return [lambda: self._markieren(None)]

    def _aktionen_termin_dialog(self) -> list[Callable[[], None]]:
        dialog = VeranstaltungsDialog(self._fenster)
        # Speicherort fest auf den Temp-Ordner - der automatische Vorschlag würde sonst in
        # den Termine-Ordner zeigen. Gespeichert wird ohnehin in self.pfad (siehe unten).
        dialog._pfad_manuell_geaendert = True
        dialog.pfad_feld.setText(_pfad_anzeige(self.pfad))
        dialog.pfad_feld.setReadOnly(True)
        dialog.pfad_pruefen = False  # der Demo-Termin existiert schon (siehe _starten)
        # V4: Das Demo-Datum ist fest gewählt; auch nach Mitternacht oder in Tests mit fester Uhr keine
        # Rückfrage „Datum in der Vergangenheit“ (Verifikation 16.12.2026).
        dialog.vergangenheit_pruefen = False
        dialog.durchsuchen_btn.setEnabled(False)  # gespeichert wird immer im Demo-Ordner (Teil 10 Nr. 11)
        self._dialog_zeigen(dialog)

        werte = demo_daten.VERANSTALTUNG
        aktionen = [
            *self._eintragen(dialog.verein, werte["verein"]),
            *self._eintragen(dialog.vereins_nr, werte["vereins_nr"]),
            *self._eintragen(dialog.ort, werte["ort"]),
            *self._eintragen(dialog.datum, self._heute.strftime("%d.%m.%Y")),
            *self._eintragen(dialog.pruefungsnummer, werte["pruefungsnummer"]),
            *self._eintragen(dialog.pruefungsleiter, werte["pruefungsleiter"]),
            *self._eintragen(dialog.wertungsrichter_1, werte["wertungsrichter_1"]),
            *self._eintragen(dialog.wertungsrichter_2, werte["wertungsrichter_2"]),
            *self._eintragen(dialog.verband, werte["verband"]),
            *self._eintragen(dialog.meldestelle, werte["meldestelle"]),
        ]
        pruefungen = self._demo_pruefungen()
        for kuerzel in pruefungen:
            aktionen += self._eintragen(dialog.pruefung_checkboxen[kuerzel], True)
        for kuerzel, (von, bis) in pruefungen.items():
            _beschriftung, von_feld, bis_feld = dialog.bereich_felder[kuerzel]
            aktionen += self._eintragen(von_feld, str(von))
            aktionen += self._eintragen(bis_feld, str(bis))
        aktionen.append(self._markieren_aktion(self._dialog_ok_knopf))
        return aktionen

    def _aktionen_termin_speichern(self) -> list[Callable[[], None]]:
        def speichern() -> None:
            dialog = self._dialog
            if not _lebt(dialog) or not isinstance(dialog, VeranstaltungsDialog):
                raise DemoFehler("Das Fenster „Neuen Termin anlegen“ ist nicht mehr offen.")
            # Dieselbe Prüfung wie beim Klick auf OK (zeigt bei vollständigen Angaben
            # keine Rückfrage).
            dialog._pruefen_und_akzeptieren()
            if dialog.result() != QDialog.Accepted:
                raise DemoFehler(
                    "Die Angaben im Fenster „Neuen Termin anlegen“ wurden verändert und sind "
                    "nicht vollständig – die Demo kann hier nicht weitermachen."
                )
            # Verifikation 04.10.2026, Befund 5: Wurden während Schritt 1 im eigenen Termin
            # noch Ergebnisse eingetippt, wie beim Terminwechsel nachfragen statt sie beim
            # Umschalten auf den Demo-Termin stillschweigend zu verwerfen.
            frage = "Trotzdem mit der Demoprüfung weitermachen"
            if not self.eigenes_fenster and not (
                    self._fenster._ungespeicherte_ergebnisse_klaeren(frage) and self._fenster.abrechnung_klaeren(frage)):
                raise DemoFehler(
                    "Die Demo hält hier an: In deinem Termin gibt es noch nicht gespeicherte "
                    "Ergebnisse oder eine nicht übernommene Eingabe. Nach „Beenden“ bist du wieder "
                    "in deinem Termin und kannst sie speichern oder korrigieren."
                )
            if not self.eigenes_fenster and not self._fenster.loeschen_endgueltig(
                    "Demoprüfung nach dem Löschen", "Bis zum Umschalten auf den Demo-Termin",
                    f"{frage}?"):
                raise DemoFehler(
                    "Die Demo hält hier an: In deinem Termin lässt sich das Löschen noch zurücknehmen. Nach "
                    "„Beenden“ bist du wieder dort und holst die Meldungen unter „Teilnehmer“ mit „Rückgängig“ zurück."
                )
            set_veranstaltung(self.conn, **dialog.veranstaltung_werte())
            self._dialog_schliessen()
            self._fenster._termin_setzen(self.conn, self.pfad, demo=True)
            self._fenster.rahmen.oeffnen("teilnehmer", rueckfrage=False)
            self._markieren(self._fenster.rahmen.seitenleiste)

        return [speichern]

    def _aktionen_teilnehmer_dialog(self) -> list[Callable[[], None]]:
        fenster = self._fenster
        tab = fenster.teilnehmer_tab
        self._ansicht_zeigen("teilnehmer")

        def oeffnen() -> None:
            self._markieren(tab.hinzufuegen_btn)

        def dialog_zeigen() -> None:
            # Dieselben Angaben wie TeilnehmerTab._teilnehmer_hinzufuegen. Seit UX-Test 2026-11
            # (T14) mit `angebotene`, damit die Demo die Zeile „… – wird angeboten“ zeigt.
            veranstaltung = get_veranstaltung(self.conn)
            dialog = TeilnehmerDialog(
                tab,
                vergebene_nummern=vergebene_startnummern(self.conn),
                namen_je_startnummer={},
                bereiche=startnummer_bereiche(veranstaltung),
                angebotene={p.kuerzel for p in angebotene_pruefungen(veranstaltung)},
                stichtag=(veranstaltung or {}).get("datum"),
            )
            self._dialog_zeigen(dialog)
            daten = demo_daten.TEILNEHMER[0]["daten"]
            # UX-Test 2026-11, T5: die Prüfung über die Auswahl „Prüfung“ wählen; ist sie (nach
            # eigener Änderung der Veranstaltungsdaten) nicht angeboten, wie bisher Art/LK/Disziplin.
            kuerzel = pruefungs_kuerzel(daten["art"], daten["stufe"], daten["disziplin"])
            if dialog.pruefung_auswahl.findData(kuerzel) >= 0:
                pruefung = self._eintragen(dialog.pruefung_auswahl, pruefung_nach_kuerzel(kuerzel).bezeichnung)
            else:
                pruefung = [
                    *self._eintragen(dialog.pruefung_auswahl, dialog.pruefung_auswahl.itemText(
                        dialog.pruefung_auswahl.count() - 1)),  # „andere Prüfung …“ blendet die Felder ein
                    *self._eintragen(dialog.art, daten["art"]),
                    *self._eintragen(dialog.stufe, str(daten["stufe"])),
                    *self._eintragen(dialog.disziplin, daten["disziplin"]),
                ]
            self._offen[:0] = [
                *self._eintragen(dialog.nachname, daten["nachname"]),
                *self._eintragen(dialog.vorname, daten["vorname"]),
                *self._eintragen(dialog.verein, daten["verein"]),
                *self._eintragen(dialog.rufname_hund, daten["rufname_hund"]),
                *self._eintragen(dialog.chip_nr, daten["chip_nr"]),
                *pruefung,
                *self._eintragen(dialog.gegenstand_1, daten["gegenstand_1"]),
                self._markieren_aktion(self._dialog_ok_knopf),
            ]

        return [oeffnen, dialog_zeigen]

    def _aktionen_weitere_teilnehmer(self) -> list[Callable[[], None]]:
        tab = self._fenster.teilnehmer_tab
        self._ansicht_zeigen("teilnehmer")
        demo = demo_daten.TEILNEHMER[0]["daten"]

        def ersten_speichern() -> None:
            dialog = self._dialog
            if _lebt(dialog) and isinstance(dialog, TeilnehmerDialog):
                # Eigene Eingaben im Demo-Dialog sind erlaubt - geprüft wird wie beim echten
                # OK (Desktop-Prüfung 14.10.2026, Teil 10 Nr. 3).
                dialog._pruefen_und_akzeptieren()
                if dialog.result() != QDialog.Accepted:
                    raise DemoFehler(
                        "Die Angaben im Fenster „Teilnehmer erfassen“ lassen sich so nicht "
                        "übernehmen (siehe Meldung) – die Demo kann hier nicht weitermachen."
                    )
                neu = dialog.ergebnis()
                if (neu.art, neu.stufe, neu.disziplin) != (demo["art"], demo["stufe"], demo.get("disziplin")):
                    raise DemoFehler(
                        "Die Prüfung im Fenster „Teilnehmer erfassen“ wurde geändert – für die "
                        "weiteren Schritte muss sie bleiben, wie die Demo sie eingetragen hat."
                    )
            else:  # Dialog ist nicht mehr da (z. B. nach „Schritt zurück“ aus Schritt 5) - mit den Demodaten weiter
                neu = NeuerTeilnehmer(**demo)
            self._dialog_schliessen()
            # Immer unter dem Demonamen merken - spätere Schritte suchen ihn darunter.
            self._ids[demo_daten.schluessel(self._demo_teilnehmer()[0])] = add_teilnehmer(self.conn, neu)
            tab.aktualisieren()
            self._markieren(tab.tabelle)

        def anlegen(eintrag: dict) -> Callable[[], None]:
            def aktion() -> None:
                self._ids[demo_daten.schluessel(eintrag)] = add_teilnehmer(self.conn, NeuerTeilnehmer(**eintrag["daten"]))
                tab.aktualisieren()
            return aktion

        return [ersten_speichern] + [anlegen(t) for t in self._demo_teilnehmer()[1:]]

    def _aktionen_startnummern(self) -> list[Callable[[], None]]:
        self._ansicht_zeigen("teilnehmer")  # Teil 10 Nr. 4
        tab = self._fenster.teilnehmer_tab

        def vergeben() -> None:
            # Direkt statt über den Knopf - der zeigt danach ein Meldungsfenster.
            ergebnis = fehlende_startnummern_vergeben(self.conn)
            tab.aktualisieren()
            self._panel.hinweis(f"{len(ergebnis.vergeben)} Startnummern vergeben.")
            self._markieren(tab.tabelle)

        return [lambda: self._markieren(tab.vergeben_btn), vergeben]

    def _aktionen_bezahlt(self) -> list[Callable[[], None]]:
        self._ansicht_zeigen("teilnehmer")  # Teil 10 Nr. 4
        tab = self._fenster.teilnehmer_tab

        def markieren_und_umschalten() -> None:
            bezahlt = {tid for name, tid in self._ids.items() if name != demo_daten.NICHT_BEZAHLT}
            tab._auswahl_wiederherstellen(bezahlt)
            self._markieren(tab.bezahlt_btn)

        def umschalten() -> None:
            tab._bezahlt_umschalten()
            tab.tabelle.clearSelection()
            self._markieren(tab.tabelle)

        return [
            markieren_und_umschalten,
            umschalten,
            *self._eintragen(tab.filter_bezahlt, "Nicht bezahlt"),
        ]

    def _aktionen_zeitplan(self) -> list[Callable[[], None]]:
        fenster = self._fenster
        fenster.teilnehmer_tab.filter_bezahlt.setCurrentText("Alle")
        tab = fenster.zeitplan_tab

        # Funktionstest 12/2026, N3: an einem Freitag nach der neuen PO erst um 12:00 beginnen (PO 8.2),
        # sonst zeigte die Demo ihren eigenen Freitag-Hinweis. Gespeichert, bevor die Ansicht erscheint,
        # damit der Hinweis nicht kurz aufblitzt; danach wird das Feld markiert.
        start = demo_daten.zeitplan_start(self._heute)

        def zeigen() -> None:
            if start is not None:
                _aktualisiere_veranstaltung_feld(self.conn, zeitplan_start=start)
            zeitplan_richter_aus_veranstaltung_anlegen(self.conn)
            self._ansicht_zeigen("zeitplan")
            tab.aktualisieren()
            self._markieren(tab.verteilen_btn)

        def verteilen() -> None:
            # Direkt statt über den Knopf - der öffnet den Dialog „Automatisch verteilen“ (T1).
            if not list_zeitplan_richter(self.conn):
                raise DemoFehler("Im Zeitplan sind keine Richter angelegt.")
            if not tab.verteilen_ohne_rueckfrage():
                raise DemoFehler("Der Zeitplan-Vorschlag ließ sich nicht erstellen.")

        if start is None:
            return [zeigen, verteilen]

        def start_zeigen() -> None:
            tab.zeitplan_start.setText(start)  # falls der Anwender das Feld zwischendurch geändert hat
            if not tab._start_uebernehmen(still=True):
                raise DemoFehler("Die Startzeit des Zeitplans ließ sich nicht speichern.")
            self._markieren(tab.zeitplan_start)

        return [zeigen, start_zeigen, lambda: self._markieren(tab.verteilen_btn), verteilen]

    def _aktionen_ergebnisse(self) -> list[Callable[[], None]]:
        self._ansicht_zeigen("ergebnisse")
        aktionen: list[Callable[[], None]] = []
        for eintrag in self._demo_teilnehmer():
            nachname = demo_daten.schluessel(eintrag)
            for disziplin, (suche, anzeige) in eintrag.get("ergebnis", {}).items():
                for index, wert in ((0, suche), (1, anzeige)):
                    aktionen += self._punkte_eintragen(nachname, disziplin, index, wert)
        return aktionen

    def _punkte_eintragen(self, nachname: str, disziplin: str, index: int, wert: int) -> list[Callable[[], None]]:
        """Tippt eine Punktzahl Ziffer für Ziffer. Das Feld wird jedes Mal frisch gesucht -
        baut der Anwender die Tabelle zwischendurch neu auf („Liste neu laden“), sind
        die alten Felder weg."""
        tab = self._fenster.ergebnis_tab
        feldname = ("suche", "anzeige")[index]

        def zeile() -> int:
            row = tab.zeile_von(self._ids[nachname])
            if row is None or disziplin not in tab.erfassbare_disziplinen(row):
                raise DemoFehler(f"Die Zeile von {nachname.split()[0]} ist unter „Ergebnisse eintragen“ nicht zu finden.")
            return row

        def eintragen(text: str) -> None:
            tab.punkte_eintragen(zeile(), disziplin, **{feldname: text})

        def fokus() -> None:
            tab.zeile_zeigen(zeile())
            self._ergebniszelle_markieren(self._ids[nachname], _ERGEBNIS_SPALTEN_JE_DISZIPLIN[disziplin][index])
            eintragen("")
        fokus.pause_ms = self.PAUSE_MS // 3

        text = str(wert)
        aktionen: list[Callable[[], None]] = [fokus]
        for laenge in range(1, len(text) + 1):
            taste = (lambda teil=text[:laenge]: eintragen(teil))
            taste.pause_ms = random.randint(*self.TASTE_MS)
            aktionen.append(taste)
        aktionen[-1].pause_ms = self.PAUSE_MS // 2
        return aktionen

    def _aktionen_disqualifikation(self) -> list[Callable[[], None]]:
        self._ansicht_zeigen("ergebnisse")  # Teil 10 Nr. 4
        def setzen(eintrag: dict) -> Callable[[], None]:
            def aktion() -> None:
                name = demo_daten.schluessel(eintrag)
                tab = self._fenster.ergebnis_tab
                row = tab.zeile_von(self._ids[name])
                if row is None:
                    raise DemoFehler(f"Die Zeile von {eintrag['daten']['nachname']} ist unter "
                                     "„Ergebnisse eintragen“ nicht zu finden.")
                tab.zeile_zeigen(row)
                wert = eintrag.get("grund") or True
                if eintrag["status"] == "dq":
                    # Die Rückfrage nur zeigen (nicht modal): _schritt_zeigen, „Schritt zurück“ und beenden
                    # schließen sie, der Ablauf wartet nie auf eine Antwort (Marco 23.12.2026).
                    fenster = tab.dq_rueckfrage_zum_zeigen(row, wert) if zeigt_fenster(eintrag) else None
                    self._ergebniszelle_markieren(self._ids[name], _DQ_SPALTE)
                    tab.status_setzen(row, dq=wert)
                    if fenster is not None:
                        self._dialog_zeigen(fenster)
                else:
                    self._ergebniszelle_markieren(self._ids[name], _ABBRUCH_SPALTE)
                    tab.status_setzen(row, abbruch=wert)
            return aktion

        def zeigt_fenster(eintrag: dict) -> bool:
            return self.neue_po and eintrag.get("grund") == DQ_GRUND_HUNDEFUEHRER

        # Der Fall mit dem Fenster zuletzt: Es bleibt bis zum nächsten Schritt stehen.
        faelle = [t for t in self._demo_teilnehmer() if t.get("status") in ("dq", "abbruch")]
        return [setzen(t) for t in sorted(faelle, key=zeigt_fenster)]

    def _aktionen_speichern(self) -> list[Callable[[], None]]:
        self._ansicht_zeigen("ergebnisse")  # Teil 10 Nr. 4
        tab = self._fenster.ergebnis_tab

        def speichern() -> None:
            tab.alle_speichern()
            if tab.hat_ungespeicherte_aenderungen():
                raise DemoFehler("Nicht alle Ergebnisse ließen sich speichern (siehe Meldung).")
            # Notiz und Skizze wie aus dem Online-Bewertungsbogen zurückgeholt (B20/B21): die Tabelle
            # zeigt danach das Notiz-Symbol, der Bewertungsbogen (Schritt 13) die markierte Skizze.
            for eintrag in self._demo_teilnehmer():
                if "notizen" in eintrag or "skizze" in eintrag:
                    demo_daten.online_bogen_angaben_setzen(self.conn, eintrag, self._ids[demo_daten.schluessel(eintrag)])
            tab.aktualisieren()
            self._markieren(tab.tabelle)

        return [lambda: self._markieren(tab.speichern_btn), speichern]

    def _aktionen_auswertung(self) -> list[Callable[[], None]]:
        tab = self._fenster.auswertung_tab

        def zeigen() -> None:
            self._ansicht_zeigen("rangliste")
            self._markieren(tab.karten_bereich)

        return [zeigen]

    def _aktionen_stechen(self) -> list[Callable[[], None]]:
        self._ansicht_zeigen("rangliste")  # Teil 10 Nr. 4
        tab = self._fenster.auswertung_tab

        def festlegen() -> None:
            # Direkt statt über den Knopf - der fragt den Sieger in einem Dialog ab.
            fertig, _ausstehend = berechne_auswertung(self.conn)
            sieger = self._ids.get(demo_daten.STECHEN_SIEGER)
            # Wie in der Auswertung je Leistungsklasse (shs_core.stechen_gruppen), Teil 10 Nr. 10.
            gruppe = next(
                ([int(t.id) for t in g] for g in stechen_gruppen(fertig, pruefung_sortierschluessel).values()
                 if any(int(t.id) == sieger and t.stechen == "offen" for t in g)),
                [],
            )
            if not gruppe:
                raise DemoFehler("In der Rangliste ist kein offenes Stechen zu finden.")
            setze_stechen_sieger(self.conn, sieger, gruppe)
            tab.aktualisieren()
            self._markieren(tab.karten_bereich)

        if not self._mit_stechen:  # PO1: neue PO, nichts festzulegen
            return [lambda: self._markieren(tab.karten_bereich)]
        return [lambda: self._markieren(tab.stechen_btn), festlegen]

    def _bogen_teilnehmer(self) -> tuple[str, str]:
        """(Schlüssel, „Vorname Nachname“) des Teilnehmers, dessen Bewertungsbogen Schritt 13 zeigt: nach der
        neuen PO Lena Lorenz (Teilbewertung), sonst Greta Gerdes (Notiz und Skizze)."""
        name = "Lorenz" if self.neue_po else "Gerdes"
        (eintrag,) = [t for t in self._demo_teilnehmer() if demo_daten.schluessel(t) == name]
        return name, f"{eintrag['daten']['vorname']} {eintrag['daten']['nachname']}"

    def _pdf_hinweis(self) -> str:
        """Eine Zeile mit dem Ordner statt zwei Pfaden: Das Erklärfenster bleibt so niedriger."""
        return (f"Gespeichert unter: {_pfad_anzeige(_ausdrucke_ordner(self.pfad))} (Ergebnisliste, Bewertungsbogen "
                f"{self._bogen_teilnehmer()[1]})")

    def _aktionen_pdf(self) -> list[Callable[[], None]]:
        tab = self._fenster.export_tab

        def uebersicht() -> None:
            # B8 (UX-Test 12/2026): Übersicht und ein Bewertungsbogen wurden nur erwähnt.
            uebersicht_tab = self._fenster.teilnehmer_uebersicht_tab
            self._ansicht_zeigen("bedarf")
            uebersicht_tab.aktualisieren()
            self._markieren(uebersicht_tab.behaeltnisse if self.neue_po else uebersicht_tab.tabelle)

        uebersicht.pause_ms = self.PAUSE_MS * 4  # kurz stehen lassen

        def zeigen() -> None:
            self._ansicht_zeigen("ausdrucke")
            self._markieren(tab.ergebnisliste_btn)

        def erzeugen() -> None:
            # Direkt statt über den Knopf - der fragt nach dem Speicherort und zeigt danach
            # ein Meldungsfenster.
            ordner = _ausdrucke_ordner(self.pfad)
            os.makedirs(ordner, exist_ok=True)
            ziel = os.path.join(ordner, _export_dateiname(self.conn, "Ergebnisliste"))
            pdf_export.erstelle_ergebnisliste_pdf(self.conn, ziel)
            self.pdf_pfad = ziel
            schluessel = self._bogen_teilnehmer()[0]
            bogen = os.path.join(ordner, f"Bewertungsbogen_{schluessel}.pdf")
            pdf_export.erstelle_bewertungsbogen_pdf(self.conn, self._ids[schluessel], bogen)
            self.bogen_pfad = bogen
            self._panel.hinweis(self._pdf_hinweis())
            self._panel.extra("PDFs öffnen", lambda: (self._pdf_oeffnen(ziel), self._pdf_oeffnen(bogen)))

        return [uebersicht, zeigen, erzeugen]

    def _aktionen_abrechnung(self) -> list[Callable[[], None]]:
        tab = self._fenster.abrechnung_tab

        def zeigen() -> None:
            self._ansicht_zeigen("abrechnung")
            tab.aktualisieren()  # die Richternamen stehen erst seit dem Anlegen des Termins fest
            self._markieren(tab.tabelle)

        return [zeigen, lambda: self._markieren(tab.uebersicht_btn)]

    def _aktionen_checkliste(self) -> list[Callable[[], None]]:
        tab = self._fenster.checkliste_ansicht

        def zeigen() -> None:
            self._ansicht_zeigen("checkliste")
            tab.zur_checkliste()
            self._markieren(tab._checkliste_bildlauf)

        return [zeigen]
