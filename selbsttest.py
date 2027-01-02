"""Selbsttest der fertigen Anwendung: `SHS-Pruefungsprogramm.exe --selbsttest [protokoll]`
(T1, mit Marco abgestimmt am 03.10.2026).

Prüft ohne sichtbares Fenster (Qt "offscreen") in einem temporären Ordner, ob alle
gebündelten Teile der ausgelieferten EXE funktionieren - genau das, was die Python-Tests
nicht abdecken können: fehlt in build.spec ein Modul, eine Schrift oder ein Qt-Plugin, sind
die Tests grün, die EXE scheitert aber erst beim Nutzer.

Die CI (build-installer.yml) startet damit die frisch gebaute EXE und zusätzlich die per
Installer still installierte EXE. Der Schalter bleibt auch in der ausgelieferten Version und
hilft bei der Fehlersuche beim Nutzer. Er berührt keine echten Termine: alles passiert in
einem Temp-Ordner, der danach gelöscht wird.

Ergebnis: Exit-Code 0 (alles OK) bzw. 1, dazu eine Protokolldatei (die EXE hat keine
Konsole) - Standard: %TEMP%\\shs_selbsttest.log, unter macOS/Linux im eigenen Benutzerordner
(~/shs_selbsttest.log; der gemeinsame Temp-Ordner /tmp ist dafür ungeeignet, Sicherheitskorrektur
P-1). Unter macOS und Linux startet die CI damit die .app bzw. das AppImage und das installierte
.deb-Paket (immer mit ausdrücklichem Pfad).
"""
from __future__ import annotations

import faulthandler
import os
import shutil
import sys
import tempfile
import traceback
from dataclasses import dataclass
from functools import partial
from pathlib import Path


SELBSTTEST_ZEITGRENZE_S = 300


def fuehre_selbsttest_aus(protokoll_pfad: str | None = None) -> int:
    if protokoll_pfad:
        protokoll = Path(protokoll_pfad)
    elif os.name == "nt":
        protokoll = Path(tempfile.gettempdir()) / "shs_selbsttest.log"  # der Windows-Temp-Ordner gehört dem Benutzer
    else:
        try:
            protokoll = Path.home() / "shs_selbsttest.log"  # /tmp wäre für alle Benutzer beschreibbar (P-1)
        except (RuntimeError, OSError):  # kein Benutzerordner ermittelbar
            protokoll = Path(tempfile.gettempdir()) / "shs_selbsttest.log"
    zeilen: list[str] = []
    fehler = 0

    def schritt(name, funktion):
        nonlocal fehler
        try:
            ergebnis = funktion()
            zeilen.append(f"OK      {name}" + (f" ({ergebnis})" if ergebnis else ""))
        except Exception:  # noqa: BLE001 - jeder Fehler soll im Protokoll landen
            fehler += 1
            zeilen.append(f"FEHLER  {name}\n" + traceback.format_exc())

    ordner = Path(tempfile.mkdtemp(prefix="shs_selbsttest_"))
    # Harter Absturz (z. B. Qt fatal): faulthandler schreibt dann wenigstens den Stapel ins
    # Protokoll; die CI scheitert ohnehin am Exit-Code ungleich 0.
    absturz_datei = None
    faulthandler_vorher = faulthandler.is_enabled()
    try:
        protokoll.parent.mkdir(parents=True, exist_ok=True)
        absturz_datei = open(protokoll, "w", encoding="utf-8")
        absturz_datei.write("Selbsttest läuft - steht nur das hier, ist das Programm abgestürzt.\n")
        absturz_datei.flush()
        faulthandler.enable(file=absturz_datei)
        # Desktop-Prüfung 14.10.2026 (Teil 8 Nr. 7): hängt ein Schritt (z. B. eine modale Box
        # offscreen), beendet faulthandler den Test nach SELBSTTEST_ZEITGRENZE_S mit Stapel im
        # Protokoll, statt die CI bis zu ihrer eigenen Grenze warten zu lassen.
        faulthandler.dump_traceback_later(SELBSTTEST_ZEITGRENZE_S, exit=True, file=absturz_datei)
    except OSError:
        absturz_datei = None
    try:
        from version import VERSION

        zeilen.append(f"SHS-Prüfungsprogramm {VERSION} - Selbsttest in {ordner}")
        _ablauf(schritt, ordner)
    except Exception:  # noqa: BLE001 - z. B. ein fehlendes Modul schon beim Import
        fehler += 1
        zeilen.append("FEHLER  Start\n" + traceback.format_exc())
    finally:
        if absturz_datei is not None:
            faulthandler.cancel_dump_traceback_later()
            faulthandler.disable()
            absturz_datei.close()
            if faulthandler_vorher and sys.stderr is not None:  # z. B. unter pytest
                faulthandler.enable()
        shutil.rmtree(ordner, ignore_errors=True)

    zeilen.append("ERGEBNIS: " + ("alles OK" if fehler == 0 else f"{fehler} Fehler"))
    text = "\n".join(zeilen) + "\n"
    try:
        protokoll.write_text(text, encoding="utf-8")
    except OSError:
        pass
    if sys.stdout is not None:  # die EXE (console=False) hat keine Konsole
        try:
            sys.stdout.write(text)
        except Exception:  # noqa: BLE001
            pass
    return 0 if fehler == 0 else 1


def _offscreen_verfuegbar() -> bool:
    """Ist das Qt-Plugin "offscreen" vorhanden (in der EXE hängt das vom PyInstaller-Hook
    ab)? Sonst bleibt es bei der normalen Plattform des Systems - ein kurz sichtbares Fenster
    ist besser als ein Abbruch, weil Qt die erzwungene Plattform nicht findet."""
    try:
        from PySide6.QtCore import QLibraryInfo

        ordner = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)) / "platforms"
        return any(ordner.glob("*offscreen*"))
    except Exception:  # noqa: BLE001
        return False


def _ablauf(schritt, ordner: Path) -> None:
    if "QT_QPA_PLATFORM" not in os.environ and _offscreen_verfuegbar():
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

    import db
    # Auch ohne eigenen Gebrauch hier: Fehlt eines davon im Bundle, meldet das Protokoll einen „Start“-Fehler.
    import db_import  # noqa: F401
    import db_sicherung  # noqa: F401
    import pdf_export  # noqa: F401

    pfad = ordner / "2026-11-14_Selbsttest.sqlite"
    conn = db.init_db(str(pfad))
    try:
        umgebung = _Umgebung(ordner, pfad, conn)
        for name, funktion in _SCHRITTE:
            schritt(name, partial(funktion, umgebung))
    finally:
        conn.close()  # sonst lässt sich der Temp-Ordner unter Windows nicht löschen


@dataclass
class _Umgebung:
    """Was die Schritte gemeinsam brauchen: der Temp-Ordner und die Termin-Datei darin."""
    ordner: Path
    pfad: Path
    conn: object
    ed: int = 0  # Teilnehmer aus _termin_anlegen: Einzeldisziplin
    abbr: int = 0  # und einer mit Abbruch


# Die Schritte: Jeder gibt einen kurzen Text fürs Protokoll zurück oder löst eine Ausnahme aus. Die Programmteile werden erst
# im Schritt importiert, damit ein fehlendes Modul nur ihn scheitern lässt.


def _termin_anlegen(u: _Umgebung) -> str:
    import db

    db.set_veranstaltung(
        u.conn, verein="Selbsttest-Verein", datum="2026-11-14", ort="Teststadt",
        verband="TEST", meldestelle="Test\nTestweg 1",
        angebotene_pruefungen=db.pruefungen_als_text([p.kuerzel for p in db.ALLE_PRUEFUNGEN]),
    )
    ed = db.add_teilnehmer(u.conn, db.NeuerTeilnehmer(
        nachname="Test", vorname="Erika", rufname_hund="Bello", art="ED", stufe=1,
        disziplin="Trümmerfeld", startnummer=1, gegenstand_1="Leder"))
    dk = db.add_teilnehmer(u.conn, db.NeuerTeilnehmer(
        nachname="Probe", vorname="Max", rufname_hund="Luna", art="DK", stufe=1, startnummer=2))
    db.eintragen_ergebnis(u.conn, ed, "Trümmerfeld", 58, 38)
    for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
        db.eintragen_ergebnis(u.conn, dk, disziplin, 55, 35)
    # R7: ein Abbruch mit Grund (Teilbewertung), damit die PDFs unten auch diesen Zweig
    # erzeugen (Vor-Build-Verifikation 1.0.55, Befund 8).
    abbr = db.add_teilnehmer(u.conn, db.NeuerTeilnehmer(
        nachname="Abbruch", vorname="Anke", rufname_hund="Kira", art="DK", stufe=1, startnummer=3))
    db.eintragen_ergebnis(u.conn, abbr, "Trümmerfeld", 50, 30)
    db.setze_ergebnis_status(u.conn, abbr, False, True, abbruch_grund="verletzung_hf")
    richter = [db.add_zeitplan_richter(u.conn, "Richter A"), db.add_zeitplan_richter(u.conn, "Richter B")]
    db.automatische_zeitplan_verteilung(u.conn, richter, 10)
    fertig, _ = db.berechne_auswertung(u.conn)
    noten = sorted(t.wertnote.abkuerzung for t in fertig)
    if noten != ["ABBR", "SG", "V"]:
        raise AssertionError(f"unerwartete Wertnoten {noten}")
    u.ed = ed
    u.abbr = abbr
    return "3 Teilnehmer, Auswertung V/SG/ABBR"


def _pdfs(u: _Umgebung) -> str:
    import pdf_export

    ausgaben = {
        "Ergebnisliste": lambda p: pdf_export.erstelle_ergebnisliste_pdf(u.conn, p),
        "Etiketten": lambda p: pdf_export.erstelle_ergebnisliste_etiketten_pdf(u.conn, p),
        "Bewertungsbogen": lambda p: pdf_export.erstelle_bewertungsbogen_pdf(u.conn, u.ed, p),
        "Bewertungsbogen Abbruch": lambda p: pdf_export.erstelle_bewertungsbogen_pdf(u.conn, u.abbr, p),
        "Statistik": lambda p: pdf_export.erstelle_statistik_pdf(u.conn, p),
        "Zeitplan": lambda p: pdf_export.erstelle_zeitplan_pdf(u.conn, p),
        "Anmeldeformular": lambda p: pdf_export.erstelle_anmeldeformular_pdf(u.conn, p),
    }
    for name, erzeugen in ausgaben.items():
        ziel = u.ordner / f"{name}.pdf"
        erzeugen(str(ziel))
        if ziel.stat().st_size < 500:
            raise AssertionError(f"{name}.pdf ist leer")
    return f"{len(ausgaben)} PDFs"


def _anmeldeformular_einlesen(u: _Umgebung) -> str:
    import db_import
    import pdf_export

    formular = str(u.ordner / "Anmeldeformular einlesen.pdf")
    pdf_export.erstelle_anmeldeformular_pdf(u.conn, formular)
    # Leeres Formular: muss sauber als "keine Prüfung angekreuzt" abgelehnt werden -
    # beweist, dass pypdf in der EXE funktioniert.
    ergebnis = db_import.importiere_anmeldeformular_pdf(u.conn, [formular])
    # Auch ein fehlendes pypdf ergäbe genau eine Fehlerzeile, deshalb zählt der Wortlaut.
    if ergebnis.importiert != 0 or len(ergebnis.fehler) != 1 or "keine Prüfung angekreuzt" not in str(ergebnis.fehler[0]):
        raise AssertionError(f"unerwartetes Ergebnis {ergebnis}")
    return "pypdf"


def _csv_hin_und_zurueck(u: _Umgebung) -> str:
    import db_import

    ziel = u.ordner / "liste.csv"
    db_import.exportiere_teilnehmer_csv(u.conn, str(ziel))
    ergebnis = db_import.importiere_teilnehmer_aus_csv(u.conn, str(ziel))
    if ergebnis.importiert != 0 or len(ergebnis.uebersprungen) != 3:
        raise AssertionError(f"unerwartetes Ergebnis {ergebnis}")
    return "Export + Doppel-Erkennung"


def _sicherung(u: _Umgebung) -> str:
    import db
    import db_sicherung

    u.conn.commit()
    termine = u.ordner / "termine"
    termine.mkdir()
    shutil.copy(u.pfad, termine / u.pfad.name)
    zip_pfad = u.ordner / "sicherung.zip"
    db_sicherung.sicherung_erstellen(str(zip_pfad), passwort="Selbsttest-1", ordner=termine)
    ziel = u.ordner / "wiederhergestellt"
    ziel.mkdir()
    db_sicherung.sicherung_wiederherstellen(
        str(zip_pfad), {u.pfad.name: u.pfad.name}, passwort="Selbsttest-1", ordner=ziel
    )
    kopie = db.init_db(str(ziel / u.pfad.name))
    try:
        if len(db.list_teilnehmer(kopie)) != 3:
            raise AssertionError("Sicherung unvollständig")
    finally:
        kopie.close()
    return "mit Passwort (pyzipper)"


def _oberflaeche(u: _Umgebung) -> str:
    from PySide6.QtWidgets import QApplication

    import app
    import desktop_container

    desktop_container.AUTOMATISCH = False  # der Selbsttest ruft kein Podman auf
    qapp = QApplication.instance() or QApplication(sys.argv[:1])
    app.deutsche_qt_texte_laden(qapp)
    app._darstellung_anwenden(qapp)
    fenster = app.HauptFenster(u.conn, str(u.pfad))
    try:
        fenster.show()
        schluessel_liste = fenster.rahmen.schluessel()
        for schluessel in schluessel_liste:
            if not fenster.rahmen.oeffnen(schluessel, rueckfrage=False):
                raise AssertionError(f"Ansicht „{schluessel}“ lässt sich nicht öffnen")
            qapp.processEvents()
    finally:
        fenster.hide()
        fenster.deleteLater()
        qapp.processEvents()
    return f"{len(schluessel_liste)} Ansichten, Plattform {qapp.platformName()}"


def _symbol(u: _Umgebung) -> str:
    # Fehlt symbol/programmsymbol.png im Bundle (build.spec, datas), zeigt das System nur
    # sein Standardsymbol - das soll beim Build auffallen, nicht beim Nutzer.
    from PySide6.QtWidgets import QApplication

    from desktop_gemeinsam import programmsymbol, programmsymbol_pfad

    QApplication.instance() or QApplication(sys.argv[:1])
    if programmsymbol().isNull():
        raise AssertionError(f"Programmsymbol fehlt: {programmsymbol_pfad()}")
    return "symbol/programmsymbol.png"


def _symbole(u: _Umgebung) -> str:
    # Erscheinungsbild „Beagle“ (Marco 01.11.2026): fehlen symbole/*.svg im Bundle
    # (build.spec, datas) oder QtSvg, zeigen die Knöpfe nur Text - das soll beim Build
    # auffallen, gerade unter macOS/Linux, wo PyInstaller Qt-Module anders einsammelt.
    from PySide6.QtWidgets import QApplication

    from desktop_gemeinsam import SYMBOL_NAMEN, symbol, symbol_pfad

    QApplication.instance() or QApplication(sys.argv[:1])
    fehlend = [name for name in SYMBOL_NAMEN if symbol(name, "#000000").pixmap(16, 16).isNull()]
    if fehlend:
        raise AssertionError("Symbole fehlen: " + ", ".join(symbol_pfad(name) for name in fehlend))
    return f"{len(SYMBOL_NAMEN)} Symbole (QtSvg)"


def _programmschrift(u: _Umgebung) -> str:
    # Erscheinungsbild „Schiefer und Signal“ (Marco 21.11.2026): fehlt schrift/ im Bundle
    # (build.spec, datas), zeigt das Programm still die Systemschrift - das soll beim Build
    # auffallen.
    import desktop_darstellung

    fehlend = [datei for datei in desktop_darstellung._PROGRAMMSCHRIFT_DATEIEN
               if not os.path.isfile(desktop_darstellung.programmschrift_pfad(datei))]
    if fehlend:
        raise AssertionError("Schriftdateien fehlen: " + ", ".join(fehlend))
    if not desktop_darstellung._programmschrift_laden():
        raise AssertionError(f"Schrift {desktop_darstellung.PROGRAMMSCHRIFT} lässt sich nicht laden")
    return desktop_darstellung.PROGRAMMSCHRIFT


def _lizenztexte(u: _Umgebung) -> str:
    # OFFEN B14 (Marco 01.11.2026): das Lizenzfenster zeigt LICENSE und
    # THIRD_PARTY_LICENSES.txt - fehlen sie im Bundle (build.spec, datas), soll das beim
    # Build auffallen. THIRD_PARTY_LICENSES.txt entsteht erst beim Bauen; im
    # Quellcode-Ordner (Tests, `python app.py --selbsttest`) gibt es dafür nur einen Hinweis.
    from desktop_gemeinsam import bundle_pfad

    gebuendelt = getattr(sys, "frozen", False)
    hinweise = []
    for name in ("LICENSE", "THIRD_PARTY_LICENSES.txt"):
        pfad = bundle_pfad(name)
        if os.path.isfile(pfad) and os.path.getsize(pfad) > 0:
            continue
        if name == "THIRD_PARTY_LICENSES.txt" and not gebuendelt:
            hinweise.append(f"HINWEIS: {name} fehlt (nur in der gebauten Fassung)")
            continue
        raise AssertionError(f"Lizenztext fehlt oder ist leer: {pfad}")
    return "; ".join(hinweise) or "LICENSE, THIRD_PARTY_LICENSES.txt"


def _containerdatei(u: _Umgebung) -> str:
    # Ohne Caddyfile im Bundle (build.spec, datas) scheitert „Container auf diesem Rechner“ erst beim Nutzer.
    import desktop_container

    r = desktop_container.rahmen()
    if "reverse_proxy" not in r.caddyfile:
        raise AssertionError("Caddyfile fehlt oder ist unvollständig")
    return r.web_image


def _diagnose(u: _Umgebung) -> str:
    # diagnose_text fängt fehlende Angaben selbst ab ("(unbekannt)") - im Bundle soll ein
    # fehlendes Modul trotzdem auffallen.
    from desktop_gemeinsam import diagnose_text

    text = diagnose_text("Selbsttest")
    if "(unbekannt)" in text:
        raise AssertionError("Diagnose unvollständig:\n" + text)
    return f"{len(text.splitlines())} Zeilen"


def _zertifikate(u: _Umgebung) -> str:
    # Teil 8 Nr. 5: ohne CA-Zertifikate (etwa ein Bundle ohne certifi) scheitert die
    # Update-Prüfung per HTTPS. Bewusst nur ein Hinweis, kein Fehler - die Prüfung am
    # echten Mac steht noch aus.
    import ssl

    anzahl = ssl.create_default_context().cert_store_stats().get("x509_ca", 0)
    return f"{anzahl} CA-Zertifikate" if anzahl else "HINWEIS: keine CA-Zertifikate gefunden"


def _pdf_schrift(u: _Umgebung) -> str:
    import pdf_export

    # Teil 6 Nr. 2: fehlt fonts/ im Bundle, fiele pdf_export still auf Helvetica zurück.
    if pdf_export._SCHRIFT != "DejaVuSans":
        raise AssertionError(f"PDF-Schrift fehlt: {pdf_export._SCHRIFT_ORDNER}")
    return "DejaVu Sans"


# In dieser Reihenfolge; die Schritte nach dem ersten brauchen die dort angelegten Teilnehmer.
_SCHRITTE = (
    ("Termin, Teilnehmer, Ergebnisse, Zeitplan", _termin_anlegen),
    ("PDF-Ausgaben (reportlab)", _pdfs),
    ("Anmeldeformular einlesen (pypdf)", _anmeldeformular_einlesen),
    ("Teilnehmerliste CSV", _csv_hin_und_zurueck),
    ("Datensicherung erstellen und wiederherstellen", _sicherung),
    ("Oberfläche mit allen Ansichten (PySide6)", _oberflaeche),
    ("Programmsymbol", _symbol),
    ("Symbole", _symbole),
    ("Schrift der Oberfläche", _programmschrift),
    ("Lizenztexte", _lizenztexte),
    ("Container-Verwaltung", _containerdatei),
    ("Diagnose kopieren (Fehlermeldung)", _diagnose),
    ("Zertifikate für die Update-Prüfung (HTTPS)", _zertifikate),
    ("PDF-Schrift (Sonderzeichen)", _pdf_schrift),
)
