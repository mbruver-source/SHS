"""Kurzvorstellung des SHS-Prüfungsprogramms als PDF (Folien 16:9) erzeugen.

Nachbau der Vorstellung vom 23.11.2026 (damals ohne Skript), aktualisiert auf die neue Prüfungsordnung
ab 01.01.2027 (Marco 16.12.2026). Aufruf:

    python tools/vorstellung_pdf.py [Zielordner]

Die Datei heißt SHS-Pruefungsprogramm-Vorstellung_PO-2027.pdf; Bilder kommen aus docs/bilder, die Schrift
aus docs/assets/schrift.
"""
from __future__ import annotations

import sys
from pathlib import Path

from reportlab.lib.colors import Color, white
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from version import VERSION  # noqa: E402

#: Erste Version, die die neue Prüfungsordnung vollständig umsetzt (Website und Handbuch nennen dieselbe).
PO_AB_VERSION = "1.0.67"

DATEINAME = "SHS-Pruefungsprogramm-Vorstellung_PO-2027.pdf"
B, H = 960, 540
SEITEN = 7

DUNKEL = Color(42 / 255, 47 / 255, 52 / 255)
GELB = Color(1, 212 / 255, 59 / 255)
HELL = Color(237 / 255, 239 / 255, 235 / 255)
LINK = Color(50 / 255, 107 / 255, 174 / 255)
GRAU = Color(110 / 255, 114 / 255, 118 / 255)
TEXT = Color(30 / 255, 32 / 255, 34 / 255)
HELLTEXT = Color(205 / 255, 209 / 255, 212 / 255)

SEITE = "https://shs-pruefungsprogramm.de/"
RELEASE = "https://github.com/mbruver-source/SHS/releases/latest"
REPO_URL = "https://github.com/mbruver-source/SHS"

BILDER = REPO / "docs" / "bilder"
SYMBOL = REPO / "docs" / "favicon.png"


def _schriften() -> None:
    ordner = REPO / "docs" / "assets" / "schrift"
    for name, datei in (("R", "Regular"), ("S", "SemiBold"), ("F", "Bold")):
        pdfmetrics.registerFont(TTFont(name, str(ordner / f"AtkinsonHyperlegibleNext-{datei}.ttf")))


class Folien:
    """Hilfen zum Zeichnen; y-Werte von oben gemessen."""

    def __init__(self, pfad: Path):
        self.c = canvas.Canvas(str(pfad), pagesize=(B, H))
        self.c.setTitle("SHS-Prüfungsprogramm – Kurzvorstellung (PO ab 01.01.2027)")
        self.c.setAuthor("Marco Bruver")
        self.c.setSubject("Kostenlose Software für die Prüfungsleitung im Spürhundsport")
        self.nr = 0

    # --- Grundformen -------------------------------------------------------------------------
    def rechteck(self, x, y, b, h, farbe, radius=0):
        self.c.setFillColor(farbe)
        if radius:
            self.c.roundRect(x, H - y - h, b, h, radius, stroke=0, fill=1)
        else:
            self.c.rect(x, H - y - h, b, h, stroke=0, fill=1)

    def text(self, x, y, s, schrift="R", groesse=13, farbe=TEXT, rechts=False):
        self.c.setFont(schrift, groesse)
        self.c.setFillColor(farbe)
        if rechts:
            self.c.drawRightString(x, H - y, s)
        else:
            self.c.drawString(x, H - y, s)
        return pdfmetrics.stringWidth(s, schrift, groesse)

    def link(self, x, y, b, h, url):
        self.c.linkURL(url, (x, H - y - h, x + b, H - y), relative=0)

    def bild(self, pfad, x, y, b, rahmen=True):
        img = ImageReader(str(pfad))
        bw, bh = img.getSize()
        h = b * bh / bw
        if rahmen:
            self.rechteck(x - 1, y - 1, b + 2, h + 2, Color(0.8, 0.81, 0.8))
        self.c.drawImage(img, x, H - y - h, b, h, mask="auto")
        return h

    def symbol(self, x, y, groesse):
        self.c.saveState()
        p = self.c.beginPath()
        p.roundRect(x, H - y - groesse, groesse, groesse, groesse * 0.16)
        self.c.clipPath(p, stroke=0, fill=0)
        self.c.drawImage(ImageReader(str(SYMBOL)), x, H - y - groesse, groesse, groesse, mask="auto")
        self.c.restoreState()

    def punktliste(self, x, y, zeilen, abstand=29, groesse=13.5):
        """zeilen: Liste von Texten; ein Text mit "\n" läuft eingerückt in der nächsten Zeile weiter."""
        for eintrag in zeilen:
            teile = eintrag.split("\n")
            self.c.setFillColor(GELB)
            self.c.circle(x + 4, H - y + 4.5, 4, stroke=0, fill=1)
            for teil in teile:
                self.text(x + 18, y, teil, groesse=groesse)
                y += abstand
        return y

    def linkblock(self, x, y, titel, url, anzeige, beschreibung=""):
        w = self.text(x, y, titel, "S", 14.5, LINK)
        self.c.setStrokeColor(LINK)
        self.c.setLineWidth(0.8)
        self.c.line(x, H - y - 2.5, x + w, H - y - 2.5)
        self.text(x, y + 15, anzeige, groesse=9.5, farbe=GRAU)
        if beschreibung:
            self.text(x, y + 30, beschreibung, groesse=11.5)
        self.link(x - 2, y - 16, max(w, 300) + 4, 36, url)

    # --- Seiten ------------------------------------------------------------------------------
    def neue_seite(self, titel=None):
        if self.nr:
            self.c.showPage()
        self.nr += 1
        if titel is None:
            return
        self.rechteck(0, 0, B, H, HELL)
        self.rechteck(0, 0, B, 70, DUNKEL)
        self.rechteck(0, 70, B, 4, GELB)
        self.symbol(32, 12, 46)
        self.text(96, 46, titel, "F", 24, white)
        fuss = "SHS-Prüfungsprogramm  ·  https://shs-pruefungsprogramm.de/"
        self.text(30, 524, fuss, groesse=9, farbe=GRAU)
        self.link(30, 512, 300, 16, SEITE)
        self.text(930, 524, f"{self.nr} / {SEITEN}", groesse=9, farbe=GRAU, rechts=True)

    def speichern(self):
        self.c.save()


def erzeuge(ziel: Path) -> Path:
    _schriften()
    pfad = ziel / DATEINAME
    f = Folien(pfad)

    # 1 Titel
    f.neue_seite()
    f.rechteck(0, 0, B, H, DUNKEL)
    f.rechteck(0, 0, 14, H, GELB)
    f.symbol(72, 76, 104)
    f.text(70, 258, "SHS-Prüfungsprogramm", "F", 40, white)
    f.text(70, 298, "Kostenlose Software für die Prüfungsleitung im Spürhundsport", groesse=19, farbe=white)
    f.text(70, 330, "Von der Meldung bis zur Rangliste – Nachfolger der bisherigen LibreOffice-Datei.",
           groesse=13.5, farbe=HELLTEXT)
    f.text(70, 354, "Windows (macOS und Linux als Vorschau) · keine Administratorrechte · Daten bleiben lokal",
           groesse=13.5, farbe=HELLTEXT)
    # PO-Hinweis
    f.rechteck(70, 374, 560, 40, Color(1, 1, 1, alpha=0.08), radius=6)
    f.rechteck(70, 374, 5, 40, GELB)
    f.text(86, 392, "Neue Prüfungsordnung (VDH PO-SHS) ab 01.01.2027", "S", 14, GELB)
    f.text(86, 408, f"Im Programm ab Version {PO_AB_VERSION} – Umschaltung automatisch über das Prüfungsdatum",
           groesse=11.5, farbe=HELLTEXT)
    f.rechteck(70, 430, 400, 50, GELB, radius=6)
    f.text(92, 461, "Zur Programmseite  »", "F", 18, DUNKEL)
    f.link(70, 430, 400, 50, SEITE)
    f.text(70, 500, "https://shs-pruefungsprogramm.de/", groesse=10.5, farbe=HELLTEXT)
    f.link(70, 488, 330, 16, SEITE)
    f.text(920, 510, f"Stand: Dezember 2026 · aktuelle Version {VERSION}", groesse=9.5, farbe=HELLTEXT,
           rechts=True)

    # 2 Was das Programm kann
    f.neue_seite("Was das Programm kann")
    f.punktliste(48, 118, [
        "Termine anlegen, öffnen, nach Abschluss löschen",
        "Teilnehmer mit Startnummer und Zahlungsstatus",
        "PDF-Anmeldeformular zum Ausfüllen – Rücklauf\nwird automatisch eingelesen",
        "Import aus CSV-Datei und OMA-Export",
        "Zeitplan je Leistungsrichter, Prüfung auf\nÜberschneidungen (Dreikampf, Hund mit zwei Starts)",
        "Ergebnisse, Wertnoten, Rangliste je LK",
        "Abrechnung der Leistungsrichter",
        "PDF-Druck: Bewertungsbögen, Ergebnisliste,\nEtiketten, Statistik, Zeitplan",
        "Bisherige und neue PO – wählt selbst nach dem Datum",
        "Datensicherung (optional verschlüsselt), Demoprüfung",
    ], abstand=27.5, groesse=13.5)
    h = f.bild(BILDER / "handbuch_teilnehmer.png", 470, 120, 460)
    f.text(470, 120 + h + 22, "Teilnehmerverwaltung (Beispieldaten)", groesse=10.5, farbe=GRAU)

    # 3 Neue Prüfungsordnung
    f.neue_seite("Neue Prüfungsordnung ab 01.01.2027")
    schild = f"Im Programm ab Version {PO_AB_VERSION}"
    sb = pdfmetrics.stringWidth(schild, "F", 13) + 28
    f.rechteck(920 - sb, 20, sb, 30, GELB, radius=6)
    f.text(934 - sb, 40, schild, "F", 13, DUNKEL)
    f.rechteck(40, 96, 880, 50, white, radius=8)
    f.rechteck(40, 96, 6, 50, GELB)
    f.text(60, 118, "Das Programm kennt beide Fassungen und wählt selbst nach dem Prüfungsdatum des Termins:",
           "S", 13, TEXT)
    f.text(60, 136, "bis 31.12.2026 die bisherige PO, ab 01.01.2027 die neue VDH PO-SHS. "
           "Welche gilt, zeigt „Hilfe » PO Stand“.", groesse=12, farbe=TEXT)
    y = f.punktliste(48, 178, [
        "Zwei Einzeldisziplinen oder ein Dreikampf je Hund (keine Mischung)",
        "Derselbe Hund wird an Chip- oder Tätowiernummer erkannt",
        "Disqualifikation gilt für alle Starts des Hundes,\nbei unsportlichem Verhalten für alle Starts des Hundeführers",
        "Jeder Abbruch endet mit einer Teilbewertung – neuer Grund „Fehlverhalten“",
        "Kein Stechen: bei Gleichstand entscheiden die Suchpunkte",
        "Freitagsprüfungen ab 12:00 Uhr, Ummeldung bis 6 Tage vorher",
        "Bewertungsbogen mit den neuen Verleitungen, Anzahl Behältnisse LK 3",
    ], abstand=27, groesse=13)
    f.rechteck(40, 384, 880, 104, DUNKEL, radius=8)
    f.text(62, 412, "Vor der ersten Prüfung 2027 bitte aktualisieren", "F", 16, GELB)
    f.text(62, 436, f"Alle PCs mit denselben Terminen auf mindestens Version {PO_AB_VERSION} – ältere Versionen",
           groesse=12, farbe=white)
    f.text(62, 453, "setzen die neue PO nicht oder nicht ganz um. Web-Server (Container) ebenso aktualisieren,",
           groesse=12, farbe=white)
    f.text(62, 470, "Anmeldeformulare für 2027 neu erzeugen. Einzelheiten: Benutzerhandbuch, Abschnitt "
           "„Neue Prüfungsordnung“.", groesse=12, farbe=white)
    f.link(40, 384, 880, 104, SEITE + "handbuch.html#neue-prüfungsordnung-ab-01012027")

    # 4 Ablauf
    f.neue_seite("Ablauf in sechs Schritten")
    schritte = ["Termin\nanlegen", "Teilnehmer\nerfassen", "Zeitplan", "Ergebnisse", "Auswertung",
                "Drucken\n/ Export"]
    for i, s in enumerate(schritte):
        x = 40 + i * 149
        f.rechteck(x, 104, 134, 70, white, radius=8)
        f.c.setFillColor(GELB)
        f.c.circle(x + 24, H - 139, 13.5, stroke=0, fill=1)
        f.text(x + 24 - pdfmetrics.stringWidth(str(i + 1), "S", 14) / 2, 144, str(i + 1), "S", 14, DUNKEL)
        zeilen = s.split("\n")
        for j, z in enumerate(zeilen):
            f.text(x + 46, 143 - (len(zeilen) - 1) * 8.5 + j * 17, z, "S", 13.5)
    h = f.bild(BILDER / "handbuch_zeitplan.png", 40, 190, 480)
    f.text(40, 190 + h + 22, "Zeitplan je Leistungsrichter", groesse=10.5, farbe=GRAU)
    f.text(590, 210, "Zum Ausprobieren:", "S", 15)
    for k, z in enumerate(["Die eingebaute „Demoprüfung“ führt", "einen kompletten Prüfungstag mit",
                           "erfundenen Daten vor – wahlweise", "nach der neuen PO."]):
        f.text(590, 236 + k * 20, z, groesse=13)
    for k, z in enumerate(["Optional: Web-Version zur Ergebnis-", "erfassung auf mehreren Geräten",
                           "im Browser (technische Einrichtung", "nötig, läuft als Container)."]):
        f.text(590, 334 + k * 20, z, groesse=13)

    # 5 Herunterladen
    f.neue_seite("Herunterladen und installieren")
    f.rechteck(40, 100, 430, 60, GELB, radius=8)
    f.text(62, 137, "Download – aktuelle Version  »", "F", 21, DUNKEL)
    f.link(40, 100, 430, 60, RELEASE)
    f.text(40, 178, "github.com/mbruver-source/SHS/releases/latest", groesse=10, farbe=GRAU)
    f.text(40, 211, "Dort die passende Datei wählen:", "S", 13)
    f.punktliste(48, 240, ["Windows:  SHS-Pruefungsprogramm-Setup-….exe",
                           "macOS:  ….dmg (Apple Silicon oder Intel) – Vorschau",
                           "Linux:  ….AppImage oder ….deb – Vorschau"], abstand=24.5, groesse=12)
    f.text(40, 318, "Installation unter Windows:", "S", 13)
    f.punktliste(48, 347, ["Setup-Datei ausführen – keine Zusatzsoftware nötig",
                           "Warnung „Windows hat den PC geschützt“: „Weitere\nInformationen“ » „Trotzdem ausführen“ (nur beim 1. Mal)",
                           "Updates: im Programm Knopf „Version …“ »\n„Nach Updates suchen“; Termine bleiben erhalten"],
                 abstand=22.5, groesse=12)
    f.bild(BILDER / "handbuch_smartscreen_2.png", 600, 100, 300)
    f.linkblock(600, 412, "Kurzanleitung Installation (PDF)", SEITE + "INSTALLATION_KURZ.pdf",
                "shs-pruefungsprogramm.de/INSTALLATION_KURZ.pdf")

    # 6 Anleitungen
    f.neue_seite("Anleitungen und Hilfe")
    links = [
        ("Programmseite", SEITE, "shs-pruefungsprogramm.de/", "Überblick, Screenshots, Download"),
        ("Benutzerhandbuch (online)", SEITE + "handbuch.html", "shs-pruefungsprogramm.de/handbuch.html",
         "Alle Funktionen Schritt für Schritt"),
        ("Benutzerhandbuch (PDF)", SEITE + "HANDBUCH.pdf", "shs-pruefungsprogramm.de/HANDBUCH.pdf",
         "Zum Ausdrucken oder Offline-Lesen"),
        ("Kurzanleitung Installation (PDF)", SEITE + "INSTALLATION_KURZ.pdf",
         "shs-pruefungsprogramm.de/INSTALLATION_KURZ.pdf", "Download und Installation auf einen Blick"),
        ("Neue Prüfungsordnung ab 01.01.2027", SEITE + "handbuch.html#neue-prüfungsordnung-ab-01012027",
         "Benutzerhandbuch, Übersichtsabschnitt", "Was sich ändert, Gründe, Abzüge"),
        ("Umstieg von der LibreOffice-Datei", SEITE + "umstieg.html", "shs-pruefungsprogramm.de/umstieg.html",
         "So übernehmen Sie Ihre bisherigen Daten"),
        ("Behältnisse", SEITE + "behaeltnisse/", "shs-pruefungsprogramm.de/behaeltnisse/",
         "Übersicht der Behältnisse"),
        ("Beispiel-Teilnehmerliste (CSV)", SEITE + "beispiel_teilnehmer.csv",
         "shs-pruefungsprogramm.de/beispiel_teilnehmer.csv", "Vorlage für den Import"),
        ("Einrichtung der Web-Version", REPO_URL + "/blob/main/README_CONTAINER.md",
         "github.com/mbruver-source/SHS/blob/main/README_CONTAINER.md", "Für technisch Versierte"),
    ]
    for i, (titel, url, anzeige, text) in enumerate(links):
        spalte, zeile = (0, i) if i < 5 else (1, i - 5)
        f.linkblock(40 + spalte * 460, 118 + zeile * 76, titel, url, anzeige, text)

    # 7 Rückmeldung
    f.neue_seite("Rückmeldung, Datenschutz, Rechtliches")
    f.rechteck(40, 100, 880, 160, white, radius=8)
    f.linkblock(64, 136, "Fehler melden oder Idee einreichen", REPO_URL + "/issues/new/choose",
                "github.com/mbruver-source/SHS/issues/new/choose",
                "Keine echten Teilnehmerdaten angeben (GitHub-Konto nötig).")
    f.linkblock(500, 136, "Sicherheitslücke melden", REPO_URL + "/blob/main/.github/SECURITY.md",
                "github.com/mbruver-source/SHS/blob/main/.github/SECURITY.md", "Bitte nicht als öffentliches Issue.")
    f.linkblock(64, 211, "Quellcode (frei, MIT-Lizenz)", REPO_URL, "github.com/mbruver-source/SHS")
    f.linkblock(500, 211, "Alle Versionen / Änderungen", REPO_URL + "/releases", "github.com/mbruver-source/SHS/releases")
    f.text(40, 300, "Datenschutz", "S", 14)
    f.text(40, 322, "Alle Daten bleiben auf dem eigenen Rechner. Nur die Update-Prüfung fragt – auf Klick – bei "
           "GitHub nach.", groesse=12)
    for i, (titel, url) in enumerate([("Datenschutzerklärung", SEITE + "datenschutz.html"),
                                      ("Impressum", SEITE + "impressum.html"),
                                      ("Lizenz (MIT)", REPO_URL + "/blob/main/LICENSE"),
                                      ("Code-Signing-Richtlinie", REPO_URL + "/blob/main/CODE_SIGNING_POLICY.md")]):
        x = 40 + i * 230
        w = f.text(x, 370, titel, "S", 13.5, LINK)
        f.c.setStrokeColor(LINK)
        f.c.line(x, H - 372.5, x + w, H - 372.5)
        f.link(x - 2, 356, w + 4, 20, url)
    f.rechteck(40, 420, 880, 70, DUNKEL, radius=8)
    f.text(64, 450, "Einfach ausprobieren: Die Demoprüfung führt einen ganzen Prüfungstag vor.", "F", 18, white)
    f.text(64, 474, "Download: github.com/mbruver-source/SHS/releases/latest", "S", 12.5, GELB)
    f.link(40, 420, 880, 70, RELEASE)

    f.speichern()
    return pfad


if __name__ == "__main__":
    ziel = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO
    ziel.mkdir(parents=True, exist_ok=True)
    print(erzeuge(ziel))
