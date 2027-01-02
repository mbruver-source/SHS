"""
Der Weg zur Web-Version auf diesem Rechner (Ansicht „Richter am Handy“), ohne Qt: Was gilt gerade wirklich, und was ist der eine
nächste Schritt? Marco 25.12.2026: Vorbereitet wird einmal zu Hause mit Internet, am Prüfungstag bleibt nur „Starten“.

`gesamtstand` liefert die Zeile ganz oben mit genau einem Knopf, `vorbereitung` und `pruefungstag` die Schritte darunter. Alle drei
rechnen nur mit der zuletzt gelesenen Lage (desktop_container.Lage) und dem `Umfeld`; sie rufen weder Podman noch Windows auf.

Dass die Richter eintragen können, sagt das Programm nur, wenn `eintragen` alle Bedingungen einzeln bestätigt. Was sich nicht
feststellen ließ (None), heißt „Unklar“, nie „bereit“.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace

from container_voraussetzungen import nicht_anlegbar

GESAMT_LADEN = "etwa 1,3 GB"


@dataclass(frozen=True)
class Vorbereitet:
    """Was beim letzten Mal zu sehen war, als die Web-Version lief. Gilt nur für die Programmversion, mit der es gelesen wurde."""
    version: str = ""
    am: str = ""  # TT.MM.JJJJ
    admin: bool = False
    richter: int = 0
    probiert: bool = False  # „Alles ausprobieren“ war erfolgreich
    netz: bool = False  # Handys freigegeben
    bestaetigt: bool = False  # `netz` beruht auf der Bestätigung des Nutzers, Windows war nicht zu lesen

    @classmethod
    def lesen(cls, text: str, version: str | None) -> Vorbereitet:
        """`version` None: gleich für welche."""
        try:
            d = json.loads(text)
            v = cls(str(d["version"]), str(d["am"]), bool(d["admin"]), int(d["richter"]), bool(d.get("probiert")), bool(d.get("netz")),
                    bool(d.get("bestaetigt")))
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
            return cls()
        return v if version is None or v.version == version else cls()

    def als_text(self) -> str:
        return json.dumps(self.__dict__)


@dataclass(frozen=True)
class Umfeld:
    """Was die Lage nicht weiß."""
    version: str
    port_netz: int = 5443
    pruefungstag: bool = False
    vorbei: bool = False  # der Prüfungstag des geöffneten Termins liegt zurück
    termin: bool = True  # eine Termin-Datei ist geöffnet
    veroeffentlicht: bool | None = False  # der geöffnete Termin steht in der Web-Version auf diesem Rechner; None: nicht bekannt
    verbindung: str = "keine"  # keine | eigen
    benutzer: bool = False  # der Benutzername in der Verbindung ist eingetragen
    eigener: str = ""  # gemerkte Version des Containers, "" = keiner
    vorbereitet: Vorbereitet = field(default_factory=Vorbereitet)
    antwortet: bool | None = None  # meldete sich die eigene Adresse beim letzten Nachsehen?
    alles_gesehen: bool = False  # Seit dem letzten Nachsehen kann niemand mehr etwas eingetragen haben
    offen: tuple[str, ...] = ()  # nicht geholt, gehört zum geöffneten Termin
    offen_andere: tuple[str, ...] = ()  # nicht geholt aus anderen Terminen, dafür ist deren Datei zu öffnen
    unklar: tuple[str, ...] = ()  # die aus `offen` und `offen_andere`, bei denen nur nicht feststeht, ob alles geholt ist
    unklar_grund: str = ""  # warum, und was zu tun ist
    anders_bestaetigt: bool = False  # Im Web steht noch etwas anderes als in der Datei, das hat der Nutzer beim Stoppen oder Schließen bestätigt
    anders: int = 0  # Bei so vielen Starts steht im Web noch etwas anderes, obwohl alles geholt ist (nur am PC geändert, noch nicht bestätigt)
    alle_da: bool = False  # jeder Start des geöffneten Termins hat ein Ergebnis, er ist heute, und kein anderer von heute ist im Web
    adresse_neu: bool = False  # andere Adresse als beim letzten Mal
    begonnen: bool = False  # das Einrichten ist angefangen, zum Beispiel vor einem Neustart
    folgetag: str = ""  # Gestern war Prüfung, vielleicht geht sie heute weiter: „hier“ (geöffneter Termin) oder „anderer“
    heute_anderer: bool = False  # Heute ist Prüfung, aber in einem anderen Termin der Web-Version als dem geöffneten
    tage_bekannt: bool = True  # False: Sie läuft vielleicht, und ob heute oder gestern Prüfung ist, lässt sich nicht sicher sagen
    bestaetigt: str = ""  # TT.MM.JJJJ: Der Nutzer hat am Handy getestet, dass der Zugriff geht. Zählt nur, wenn Windows nichts sagt
    passwort_falsch: bool = False  # die Web-Version nimmt das gespeicherte Passwort nicht an
    frueher: Vorbereitet = field(default_factory=Vorbereitet)  # wie `vorbereitet`, gleich für welche Version: Aktualisieren behält die Zugänge
    geaendert: bool = False  # Teilnehmer, Startnummern oder Prüfungen sind seit dem Veröffentlichen anders
    ohne_nummer: int = 0  # Starts des geöffneten Termins ohne Startnummer
    richter_im_termin: int = 0
    tag: str = ""  # TT.MM.JJJJ des Termins, um den es geht, wenn keiner geöffnet ist
    vorgang: str = ""  # Titel des laufenden Auftrags an der eigenen Web-Version
    fehlen: tuple[str, ...] = ()  # weitere Termine desselben Tages (ohne geöffneten: alle), die nicht oder mit altem Stand im Web stehen
    drin: tuple[str, ...] = ()  # nur ohne geöffneten Termin: Termine dieses Tages, die mit dem letzten Stand im Web stehen
    abweichung: tuple[str, str] | None = None  # (Titel, Text): Beim Öffnen des Programms fiel auf, dass etwas fehlt


@dataclass(frozen=True)
class Gesamtstand:
    art: str  # bereit | offen | ruhig | unklar
    titel: str
    text: str
    knopf: str
    aktion: str
    adresse: bool = False  # die Adresse für die Handys zeigen
    schild: tuple[str, ...] = ()  # (Text, Art), wenn die `art` allein etwas anderes sagen würde als der Titel


@dataclass(frozen=True)
class Bedingung:
    """Eine von allen, damit die Richter eintragen können. `fehlt` und `unklar` sagen, was dann zu tun ist."""
    name: str
    erfuellt: bool | None
    fehlt: Gesamtstand
    unklar: Gesamtstand | None = None


@dataclass(frozen=True)
class Schritt:
    kennung: str
    titel: str
    text: str
    stand: str  # fertig | jetzt | offen
    knopf: str = ""
    aktion: str = ""


VEROEFFENTLICHEN = "Für die Richter veröffentlichen…"
OEFFNEN_UND_VEROEFFENTLICHEN = "Termin öffnen und veröffentlichen…"
HOLEN = "Ergebnisse der Richter holen…"
OEFFNEN_UND_HOLEN = "Termin öffnen und Ergebnisse holen…"
TERMIN_OEFFNEN = "Termin öffnen…"
AUS = "Die Web-Version ist aus"
FEHLT_TERMIN = "Es fehlt noch: Termin veröffentlichen"
NOCH_EINMAL = "Es fehlt noch: Termin noch einmal veröffentlichen"
_SCHILD_AUS, _SCHILD_LAEUFT, _SCHILD_ALT = ("aus", "fehlt"), ("läuft", "fertig"), ("läuft, ältere Version", "fehlt")
_SCHILD_HOLEN, _SCHILD_UNKLAR = ("nicht geholt", "fehlt"), ("unklar", "fehlt")
#: Welcher Schritt zum Hauptknopf gehört; nur er ist „jetzt dran“.
SCHRITT_ZU = {**dict.fromkeys(("einrichten", "aktualisieren", "staende", "admin", "verbinden", "benutzer", "anmelden"), "einrichten"),
              "freigeben": "freigeben", "zugaenge": "zugaenge", "starten": "starten", "veroeffentlichen": "veroeffentlichen", "holen": "holen",
              "stoppen": "stoppen", "probe": "probe"}
#: Vorher braucht sie noch niemand, und sie lenkt vom nächsten Schritt ab.
MIT_ADRESSE = ("veroeffentlichen", "holen", "kopieren", "stoppen", "anmelden", "probe")
WLAN = "WLAN prüfen"
ANTWORT = "Die Web-Version muss antworten"
TERMIN = "Termin veröffentlichen"
PAPIER = "Sonst mit den Papierbögen weitermachen und die Punkte unter „Ergebnisse eintragen“ eintippen."


def ist_veraltet(stand) -> bool:
    """Ein Container ist da und passt nicht zum Programm, ist aber auch nicht neuer."""
    return bool(stand and stand.generation and stand.generation.container and not stand.aktuell and not stand.neuer_als_programm)


def _alt(lage, u: Umfeld) -> bool:
    """Wie `ist_veraltet`, auch solange die Podman-Maschine nicht läuft."""
    if lage is not None and lage.stand is not None:
        return ist_veraltet(lage.stand)
    return bool(u.eigener) and u.eigener != u.version


def startbar(lage, u: Umfeld) -> bool:
    """„Starten“ genügt, um die Web-Version zu starten: Sie ist da, passt zum Programm, ist aus, und nichts steht im Weg."""
    if lage is None:
        return not _alt(lage, u) and not u.antwortet
    if _stumm(lage) or blockiert(lage) is not None:
        return False
    if lage.stand is None:  # die Podman-Maschine ist aus, zum Beispiel nach einem Neustart
        return bool(u.eigener) and not _alt(lage, u)
    return lage.zustand in ("gestoppt", "teilweise") and lage.stand.aktuell and not lage.stand.konflikt


def _nummern(u: Umfeld) -> str:
    if not u.ohne_nummer:
        return ""
    return (" 1 Start hat noch keine Startnummer." if u.ohne_nummer == 1 else f" {u.ohne_nummer} Starts haben noch keine Startnummer.") + (
        " Beim Veröffentlichen kannst du gleich die nächsten freien Nummern nehmen.")


def veroeffentlichen(u: Umfeld) -> Gesamtstand:
    """Der Schritt, ohne den kein Richter etwas eintragen kann, egal was sonst schon bereit ist."""
    heute = u.pruefungstag or u.vorbei
    if u.termin:
        text = (("Lädt eine Kopie des Termins in die Web-Version auf diesem Rechner. Erst danach können die Richter eintragen." if heute else
                 "Das geht schon zu Hause. Kommen später noch Meldungen dazu, veröffentlichst du einfach noch einmal.") + _nummern(u))
    else:
        text = ("" if heute else "Das geht schon zu Hause. ") + _welcher(u)
    return Gesamtstand("offen", FEHLT_TERMIN, text, VEROEFFENTLICHEN if u.termin else OEFFNEN_UND_VEROEFFENTLICHEN, "veroeffentlichen")


def _welcher(u: Umfeld) -> str:
    """Ohne geöffneten Termin: Welche Datei ist dran? Bei mehreren am selben Tag mit Namen."""
    if len(u.fehlen) + len(u.drin) > 1:
        return ((f"Am {u.tag} gibt es mehrere Termine." if u.tag else "Bei mehreren Terminen fehlt das Datum.")
                + f" Es {'fehlt' if len(u.fehlen) == 1 else 'fehlen'}: {'; '.join(u.fehlen)}."
                + (f" Schon veröffentlicht: {'; '.join(u.drin)}." if u.drin else ""))
    if u.fehlen and not u.tag:
        return f"Das Programm öffnet dafür den Termin „{u.fehlen[0]}“."
    return f"Das Programm öffnet dafür den Termin vom {u.tag}." if u.tag else "Dafür brauchst du einen Termin."


GEAENDERT_SATZ = "Seit dem Veröffentlichen haben sich Teilnehmer, Startnummern oder Prüfungen geändert. "


def _noch_einmal(u: Umfeld) -> Gesamtstand:
    return Gesamtstand("offen", NOCH_EINMAL, GEAENDERT_SATZ + "Die Richter sehen noch den alten Stand, bitte noch einmal veröffentlichen."
                       + (_nummern(u) if u.termin else f" {_welcher(u)}"), VEROEFFENTLICHEN if u.termin else OEFFNEN_UND_VEROEFFENTLICHEN, "veroeffentlichen")


def _fehlt_im_web(u: Umfeld) -> Gesamtstand:
    """Der Termin steht nicht oder mit altem Stand im Web."""
    return _noch_einmal(u) if u.veroeffentlicht else veroeffentlichen(u)


def _nachmeldung(oben: Gesamtstand, u: Umfeld) -> Gesamtstand:
    """Am Prüfungstag, und die Richter können eintragen: Kam nach dem Veröffentlichen noch jemand dazu, steht das vorn. Holen bleibt unter
    „Am Prüfungstag“, und das Veröffentlichen holt vorher selbst."""
    if not u.geaendert:
        return oben
    return replace(_noch_einmal(u), text=_noch_einmal(u).text + " Was schon veröffentlicht ist, können die Richter weiter eintragen. " + oben.text,
                   adresse=True, schild=_SCHILD_LAEUFT)


def _am_selben_tag(u: Umfeld) -> str:
    """Zusatz zum geöffneten Termin: Ein zweiter vom selben Tag steht nicht (so) in der Web-Version."""
    return (f" Am selben Tag ist auch {'; '.join(u.fehlen)}. {'Der steht' if len(u.fehlen) == 1 else 'Die stehen'} noch nicht oder mit altem Stand in "
            "der Web-Version. Zum Veröffentlichen bitte dessen Datei öffnen.") if u.termin and u.fehlen else ""


def _dazu(u: Umfeld) -> str:
    """`_am_selben_tag` nach einem Satz ohne Punkt, selbst auch ohne (so stehen sie in Überblick und Startfenster)."""
    return f".{_am_selben_tag(u)}".rstrip(".")


def vielleicht_im_einsatz(lage, u: Umfeld) -> bool:
    """Die eine Antwort auf „Trägt vielleicht gerade jemand ein?“. Heute oder gestern ist Prüfung, oder es ist nicht bekannt: Dann rät das
    Programm nirgends zum Stoppen oder Aktualisieren und wählt „Stoppen“ nicht vor."""
    return laeuft_vielleicht(lage, u.antwortet) and pruefung_moeglich(u)


def pruefung_moeglich(u: Umfeld) -> bool:
    return bool(u.pruefungstag or u.folgetag or u.heute_anderer or not u.tage_bekannt)


#: Statt „kannst du stoppen“, wenn das Programm nicht weiß, ob gerade Prüfung ist
_TAG_UNBEKANNT = "Nicht bei jedem Termin ist der Prüfungstag bekannt. Tragen die Richter noch ein, bitte weiterlaufen lassen."


def adressen(lage, u: Umfeld) -> list[str]:
    """Für die Handys, nur wenn sie dort wirklich herankommen; sonst leer."""
    if lage is None or _laeuft(lage, u) is not True or not _freigegeben(lage, u):
        return []
    return [f"https://{a}:{u.port_netz}" for a in lage.fakten.adressen_im_netz()]


def blockiert(lage):
    """Die erste fehlende Voraussetzung; was „Starten“ miterledigt, zählt nicht."""
    for p in lage.punkte:
        if p.zustand == "fehlt" and p.aktion != "maschine_starten" and not (
                p.kennung == "internet" and lage.stand and lage.stand.generation):
            return p
    return None


def _stumm(lage) -> bool:
    return lage.stand is None and lage.fakten.podman_stumm


def _laeuft(lage, u: Umfeld) -> bool | None:
    if lage is None:
        return None
    if _stumm(lage):
        return True if u.antwortet else None
    return lage.zustand == "laeuft"


def laeuft_vielleicht(lage, antwortet: bool | None) -> bool:
    """Für den Überblick, wie es `gesamtstand` sieht: Es zählt, was Podman sagt; ohne Podman nur, ob sich die Adresse meldet."""
    return antwortet is not False if lage is None or _stumm(lage) else lage.zustand == "laeuft"


def nicht_lesbar(fakten) -> bool:
    """Windows sagt nichts zur Firewall-Regel oder zur Weiterleitung, und was es sagt, stimmt. Alles andere weiß das Programm selbst."""
    return "unklar" in (fakten.firewall, fakten.weiterleitung) and all(x in ("ok", "unklar") for x in (fakten.firewall, fakten.weiterleitung))


def bestaetigung(lage, u: Umfeld) -> str:
    """Das Datum, wenn die Freigabe gerade nur durch den Nutzer bestätigt ist, sonst "". Was das Programm selbst lesen kann, geht immer vor."""
    return u.bestaetigt if (nicht_lesbar(lage.fakten) if lage is not None else u.vorbereitet.bestaetigt) else ""


def _freigegeben(lage, u: Umfeld) -> bool | None:
    return True if lage.fakten.netz_frei or bestaetigung(lage, u) else None if nicht_lesbar(lage.fakten) else False


def _anlegbar(lage, u: Umfeld) -> bool:
    """„Freigeben…“ hilft: Es fehlt wirklich etwas, und es gibt nachweislich keine fremde Weiterleitung."""
    return _freigegeben(lage, u) is False and lage.fakten.weiterleitung in ("fehlt", "ok")


def _frueher_frei(u: Umfeld) -> bool:
    """Vor dem ersten Lesen: War der Zugriff zuletzt frei? Eine eigene Bestätigung zählt nur, solange sie gilt."""
    return u.vorbereitet.netz and (not u.vorbereitet.bestaetigt or bool(u.bestaetigt))


def richter_konten(lage, u: Umfeld) -> int | None:
    """None: nicht bekannt."""
    if lage is not None and lage.richter is not None:
        return lage.richter
    return u.vorbereitet.richter if u.vorbereitet.version else None


def bedingungen(lage, u: Umfeld) -> list[Bedingung]:
    """Alles, was gelten muss, damit die Richter jetzt eintragen können, in der Reihenfolge, in der man es erledigt."""
    G, f = Gesamtstand, lage.fakten
    stumm = _stumm(lage)
    v = u.vorbereitet
    admin, konten = lage.admin, lage.richter
    if stumm:  # Podman zählt gerade nicht. Was beim letzten Mal da war, ist noch da; was fehlte, kann dazugekommen sein.
        admin, konten = (v.version and v.admin) or None, (v.version and v.richter) or None
    netz_text = next((p.text for p in lage.punkte if p.kennung == "netz"), "")
    netz = True if f.adressen_im_netz() else None if f.netze is None else False
    ohne_konten = G("unklar", "Unklar, ob die Richter eintragen können", "Die Konten der Web-Version ließen sich gerade nicht lesen. Bitte an einem "
                    "Handy nachsehen, ob sich ein Richter anmelden kann. " + PAPIER, "Neu prüfen", "pruefen", True)
    antwort = G("unklar", "Unklar, ob die Richter eintragen können", "Ob die Web-Version antwortet, ist noch nicht geprüft.", "Neu prüfen", "pruefen")
    return [
        Bedingung("Web-Version starten", _laeuft(lage, u), G(
            "offen", "Noch nicht bereit: Web-Version starten", "„Starten“ erledigt alles Nötige und zeigt danach die Adresse für die Richter. Internet "
            "braucht es dafür nicht.", "Starten", "starten")),
        Bedingung(ANTWORT, u.antwortet, G(
            "offen", "Noch nicht bereit: Die Web-Version antwortet nicht", "Sie läuft, meldet sich aber nicht. Bitte kurz warten und „Neu prüfen“. "
            "Hilft das nicht: unter „Mehr“ stoppen und dann wieder starten. Es geht nichts verloren." + (f" {PAPIER}" if u.pruefungstag else ""),
            "Neu prüfen", "pruefen"), antwort),
        Bedingung("Administrator-Konto anlegen", admin, G(
            "offen", "Noch nicht bereit: Administrator-Konto anlegen", "Mit diesem Konto lädt das Programm Termine hoch, und du legst damit die "
            "Zugänge der Richter an.", "Konto anlegen…", "admin"), ohne_konten),
        Bedingung("Programm verbinden", u.verbindung == "eigen", G(
            "offen", "Noch nicht bereit: Programm verbinden", "Das Programm ist noch nicht mit dieser Web-Version verbunden.",
            "Verbinden…", "verbinden")),
        Bedingung("Konto wählen", u.benutzer, G(
            "offen", "Noch nicht bereit: Konto wählen", "Es gibt mehrere Administrator-Konten. Bitte das wählen, mit dem das Programm "
            "arbeiten soll.", "Konto wählen…", "benutzer")),
        Bedingung("Handys freigeben", _freigegeben(lage, u), G(
            "offen", "Noch nicht bereit: Handys freigeben", netz_text, *(
                ("Freigeben…", "freigeben") if _anlegbar(lage, u) else ("Neu prüfen", "pruefen"))), G(
            "unklar", "Unklar, ob die Handys herankommen", "Ob die Handys freigegeben sind, ließ sich nicht prüfen. Bitte an einem Handy nachsehen, ob "
            "die Seite aufgeht. Geht sie auf, kannst du das unten bei „Handys freigeben“ bestätigen.", "Neu prüfen", "pruefen")),
        Bedingung(WLAN, netz, G(
            "offen", "Noch nicht bereit: WLAN auf „Privat“ stellen", "Windows behandelt dieses WLAN als öffentlich und lässt keine Handys "
            "heran. Vertraust du diesem Netz, zum Beispiel im eigenen oder einem fremden Vereinsheim: im Fenster, das sich gleich öffnet, auf die "
            "Eigenschaften der Verbindung klicken und „Privates Netzwerk“ wählen. Dann hierher zurück. Bei einem fremden Netz mit vielen Gästen "
            "nimmst du besser den Hotspot eines Handys.", "Windows-Einstellungen öffnen", "netz_windows") if f.netze else G(
            "offen", "Noch nicht bereit: Mit dem WLAN verbinden", "Dieser Rechner ist mit keinem Netz verbunden. Rechner und Handys müssen im "
            "selben WLAN sein. Internet braucht es dafür nicht, ein Handy-Hotspot genügt.", "Neu prüfen", "pruefen"), G(
            "unklar", "Unklar, ob die Handys herankommen", "Das Netz ließ sich nicht prüfen. Bitte an einem Handy nachsehen, ob die Seite aufgeht.",
            "Neu prüfen", "pruefen")),
        Bedingung("Zugänge für die Richter anlegen", None if konten is None else konten > 0, G(
            "offen", "Noch nicht bereit: Zugänge für die Richter anlegen", "Jeder Richter braucht einen Benutzernamen und ein Passwort. Die legst "
            "du im Browser an.", "Zugänge anlegen…", "zugaenge"), ohne_konten),
        Bedingung(TERMIN, u.veroeffentlicht, veroeffentlichen(u), G(
            "unklar", "Unklar, ob der Termin in der Web-Version steht", "Die Termine der Web-Version ließen sich gerade nicht lesen. Bitte an einem "
            "Handy nachsehen, ob dieser Termin da ist.", "Neu prüfen", "pruefen", True)),
    ]


def eintragen(lage, u: Umfeld) -> tuple[bool | None, Bedingung | None]:
    """Können die Richter jetzt eintragen? True nur, wenn jede Bedingung bestätigt ist. Sonst dazu, woran es liegt: das Erste, was
    sicher fehlt, oder das Erste, was unklar ist (dann None)."""
    return _urteil(bedingungen(lage, u))


def _urteil(alle: list[Bedingung]) -> tuple[bool | None, Bedingung | None]:
    for b in alle:
        if b.erfuellt is not True and b.erfuellt is not None:
            return False, b
    unklar = next((b for b in alle if b.erfuellt is None), None)
    return (None, unklar) if unklar else (True, None)


def handys(lage, u: Umfeld) -> bool | None:
    """Kommen die Handys jetzt an die Web-Version heran? None: unbekannt."""
    werte = [b.erfuellt for b in bedingungen(lage, u) if b.name in (
        "Web-Version starten", ANTWORT, "Handys freigeben", WLAN)]
    return False if False in werte else None if None in werte else True


def netz_hinweis(lage, u: Umfeld) -> str:
    """Wie `netz_grund` in der Vorbereitung: Ohne Freigabe fehlt etwas. Das WLAN zählt dagegen erst am Prüfungsort."""
    grund = netz_grund(lage, u)
    return grund + " Das zählt erst am Prüfungsort: „Starten“ prüft es dort und sagt, was zu tun ist." if grund and _freigegeben(lage, u) else grund


def netz_grund(lage, u: Umfeld) -> str:
    """Warum die Handys im Moment nicht herankommen; "" wenn sie es können."""
    f = lage.fakten
    if f.weiterleitung in ("fremd", "gemischt"):
        return ("Für die Adresse der Handys gibt es auf diesem Rechner schon eine andere Weiterleitung. Das Programm ändert sie nicht; bitte die "
                "Person fragen, die sie eingerichtet hat.")
    if nicht_anlegbar(f):
        return nicht_anlegbar(f)
    if not _freigegeben(lage, u):
        return ("Ob die Handys freigegeben sind, ließ sich nicht prüfen. Unter „Einzelheiten“ „Neu prüfen“ wählen. Bleibt es dabei: an einem Handy "
                "testen und bei „Handys freigeben“ bestätigen." if nicht_lesbar(f) else
                "Die Firewall-Regel für die Handys wurde verändert. „Freigeben…“ stellt sie wieder richtig ein." if f.firewall == "anders" else
                "Die Handys sind noch nicht freigegeben, so kommen sie nirgends heran.")
    if f.adressen_im_netz():
        return ""
    return ("Das Netz ließ sich gerade nicht prüfen." if f.netze is None else
            "Dieser Rechner ist gerade mit keinem Netz verbunden, deshalb kommen im Moment keine Handys heran." if not f.netze else
            "Dieser Rechner hat im WLAN noch keine Adresse, deshalb kommen im Moment keine Handys heran." if any(n.kategorie == 1 for n in f.netze) else
            "Das Netz hier ist nicht als „Privat“ eingestellt, deshalb kommen im Moment keine Handys heran.")


def fehlt_zur_vorbereitung(lage, u: Umfeld) -> list[str]:
    """Was an der Web-Version selbst vor dem Prüfungstag noch zu tun ist, für „Alles ausprobieren“. Auch bei gestopptem Container."""
    fehlt = []
    eigener = lage.stand.version if lage and lage.stand and lage.stand.generation and lage.stand.generation.container else (
        "" if lage and lage.stand else u.eigener)
    if not eigener:
        return ["Web-Version einrichten"]
    alt = lage and ist_veraltet(lage.stand) or eigener != u.version
    if alt:
        fehlt.append("Web-Version aktualisieren")
    admin = lage.admin if lage and lage.admin is not None else u.vorbereitet.admin
    if not admin and alt and (lage is None or lage.admin is None):
        pass  # Konten und Zugänge bleiben beim Aktualisieren, danach liest das Programm sie wieder
    elif not admin:
        fehlt.append("Administrator-Konto prüfen (dafür einmal starten)" if lage is None or lage.admin is None else "Administrator-Konto anlegen")
    elif u.verbindung != "eigen" or not u.benutzer:
        fehlt.append("Programm mit der Web-Version verbinden")
    if not (_freigegeben(lage, u) if lage is not None else _frueher_frei(u)):
        fehlt.append("Handys freigeben" if (not u.vorbereitet.netz if lage is None else _freigegeben(lage, u) is False) else "Freigabe der Handys prüfen")
    if admin and not richter_konten(lage, u):
        fehlt.append("Zugänge für die Richter anlegen")
    return fehlt


def noch_offen(lage, u: Umfeld) -> list[str]:
    """Alles vor dem Prüfungstag: die Web-Version selbst, einmal ausprobieren (vorher hat das Programm nicht alles geprüft) und der
    veröffentlichte Termin. Nur wenn nichts davon fehlt, genügt am Prüfungstag „Starten“."""
    fehlt = _technik_offen(lage, u)
    if u.veroeffentlicht is None:
        return [*fehlt, "nachsehen, ob der Termin veröffentlicht ist"]
    return fehlt if u.veroeffentlicht and not u.geaendert else [*fehlt, "Termin noch einmal veröffentlichen" if u.veroeffentlicht else TERMIN]


def _technik_offen(lage, u: Umfeld) -> list[str]:
    return fehlt_zur_vorbereitung(lage, u) or ([] if u.vorbereitet.probiert else ["einmal alles ausprobieren"])


def _nicht_geholt(u: Umfeld) -> str:
    """Hinweis am Ende eines Texts; "" wenn alles geholt ist."""
    teile = []
    for alle, woher, danach in ((u.offen, "", ""), (u.offen_andere, " aus einem anderen Termin" if u.termin else "", _ZUM_HOLEN)):
        sicher, unklar = _getrennt(u, alle)
        teile += [f" Noch nicht geholt{woher}: {'; '.join(sicher)}.{danach}"] if sicher else []
        teile += [f" {UNKLAR_GEHOLT}{woher}: {'; '.join(unklar)}. {u.unklar_grund}{danach}"] if unklar else []
    return "".join(teile)


def _getrennt(u: Umfeld, alle: tuple[str, ...]) -> tuple[list[str], list[str]]:
    """(sicher nicht geholt, unklar)."""
    return [t for t in alle if t not in u.unklar], [t for t in alle if t in u.unklar]


def _offen_oben(u: Umfeld, davor: str = "", danach: str = "") -> tuple[str, str, tuple[str, ...]]:
    """(Titel, Text, Schild), wenn es zuerst um das Holen geht: Nur wo sicher etwas fehlt, steht „noch nicht geholt“. `davor` und `danach`: vor
    dem Titel und nach der Aufzählung."""
    sicher, unklar = _getrennt(u, u.offen)
    dazu = _nicht_geholt(replace(u, offen=tuple(unklar) if sicher else ()))
    if sicher:
        return (f"{davor}, Ergebnisse noch nicht geholt" if davor else "Ergebnisse der Richter noch nicht geholt",
                f"Offen bei: {'; '.join(sicher)}.{danach}{dazu}", _SCHILD_HOLEN)
    return (f"{davor}, {UNKLAR_GEHOLT[0].lower()}{UNKLAR_GEHOLT[1:]}" if davor else UNKLAR_GEHOLT,
            f"Das gilt für: {'; '.join(unklar)}. {u.unklar_grund}{danach}{dazu}", _SCHILD_UNKLAR)


def offen_kurz(u: Umfeld, titel: tuple[str, ...]) -> tuple[str, str]:
    """(Titel, Text ohne Punkt) für Überblick und Startfenster zu diesen offenen Terminen."""
    sicher, unklar = _getrennt(u, titel)
    zusatz = f"{'; '.join(unklar)}. {u.unklar_grund}".rstrip(". ") if unklar else ""
    if not sicher:
        return KURZ_UNKLAR, zusatz
    return KURZ_OFFEN, "; ".join(sicher) + (f". {UNKLAR_GEHOLT}: {zusatz}" if unklar else "")


def anders_satz(starts: int) -> str:
    """Alles ist geholt, und die Datei behält absichtlich andere Werte: überall derselbe Satz, "" wenn es keine gibt."""
    return f"Bei {'1 Start' if starts == 1 else f'{starts} Starts'} steht im Web etwas anderes als in deiner Datei." if starts else ""


_ZUM_HOLEN = " Zum Holen dessen Datei öffnen."
UNKLAR_GEHOLT = "Unklar, ob alles geholt ist"
KURZ_OFFEN, KURZ_UNKLAR = "Ergebnisse der Richter sind noch nicht geholt", "Unklar, ob alle Ergebnisse der Richter geholt sind"


def _alle_eintragungen(u: Umfeld) -> str:
    """„geholt“ gilt nie für das, was der Nutzer nur bestätigt hat."""
    return "alle anderen Eintragungen der Richter" if u.anders_bestaetigt else "alle Eintragungen der Richter"

#: Der geöffnete Termin ist nicht der von gestern; der steht nur in der Web-Version.
_GESTERN_ANDERER = "Gestern war Prüfung in einem anderen Termin. Geht sie heute weiter, bitte dessen Datei öffnen."
_HEUTE_ANDERER = "Heute ist Prüfung in einem anderen Termin. Zum Veröffentlichen und Holen bitte dessen Datei öffnen."


def _ohne_termin(lage, u: Umfeld) -> tuple[bool | None, Bedingung | None]:
    """Wie `eintragen`, wenn die Prüfung in einem anderen Termin der Web-Version ist: Der geöffnete zählt nicht."""
    return _urteil([b for b in bedingungen(lage, u) if b.name != TERMIN])


def _grund(lage, u: Umfeld, koennen: bool | None, b: Bedingung | None) -> str:
    """Was die Richter aufhält oder unklar ist, als Zusatz mit Leerzeichen davor; "" wenn nichts."""
    if koennen:
        return ""
    if koennen is None:
        return f" {b.unklar.text}"
    if b.name == ANTWORT and ist_veraltet(lage.stand):  # gestoppt ließe sie sich nicht wieder starten
        return " Sie meldet sich aber nicht. Bitte kurz warten und „Neu prüfen“."
    if b.name not in (WLAN, "Handys freigeben"):
        return f" {b.fehlt.text}"
    return f" {netz_grund(lage, u)}" + (
        " Wie du das änderst, steht unter „Einzelheiten“." if b.name == WLAN and lage.fakten.netze else "")


def _anderer(lage, u: Umfeld) -> str:
    """Die Prüfung von heute oder gestern in einem anderen Termin, und was die Richter dabei aufhält; "" wenn es keine gibt."""
    if u.heute_anderer:
        return _HEUTE_ANDERER + _grund(lage, u, *_ohne_termin(lage, u))
    if u.folgetag == "anderer" and not u.pruefungstag:
        return _GESTERN_ANDERER + _grund(lage, u, *_ohne_termin(lage, u))
    return ""


def _heute_weiter(lage, u: Umfeld) -> str:
    """Zusatz, wenn oben etwas anderes als nächster Schritt steht: Kommen die Richter heute heran, am zweiten Tag oder zu einer Prüfung in
    einem anderen Termin?"""
    if u.folgetag != "hier" or u.heute_anderer:
        return f" {_anderer(lage, u)}".rstrip()
    koennen, b = eintragen(lage, u)
    if koennen:
        return " Gestern war Prüfung. Geht sie heute weiter, tragen die Richter einfach weiter ein."
    return f" Gestern war Prüfung. Geht sie heute weiter:{_grund(lage, u, koennen, b)}"


def schild(oben: Gesamtstand, lage, u: Umfeld) -> tuple[str, ...]:
    """(Text, Art) des Schilds neben dem Titel; es sagt dasselbe wie er."""
    if oben.schild:
        return oben.schild
    fest = {"bereit": ("bereit", "fertig"), "offen": ("noch nicht bereit", "fehlt"), "unklar": ("unklar", "fehlt")}.get(oben.art)
    if fest:
        return fest
    zustand = lage.zustand if lage is not None else ""
    return (_SCHILD_LAEUFT if zustand == "laeuft" or lage is None and u.eigener and u.antwortet else
            _SCHILD_AUS[:1] if lage is None and oben.titel == AUS else ("noch nicht geprüft",) if lage is None else
            ("aus",) if zustand in ("gestoppt", "teilweise") or lage.stand is None and u.eigener else ("nicht eingerichtet",))


def nur_termin_fehlt(lage, u: Umfeld) -> bool:
    """Die Web-Version ist fertig vorbereitet, nur der Termin steht noch nicht (oder mit altem Stand) darin."""
    return u.veroeffentlicht is not None and not (u.veroeffentlicht and not u.geaendert) and not _technik_offen(lage, u)


def _kurz_veroeffentlichen(oben: Gesamtstand, u: Umfeld) -> Gesamtstand:
    if not u.termin:  # an einer älteren Web-Version steht oben, dass sie jetzt nicht zu aktualisieren ist
        return replace(oben, titel=NOCH_EINMAL if u.veroeffentlicht else FEHLT_TERMIN, text=oben.text.rstrip(". "))
    nochmal = u.veroeffentlicht is not False
    return Gesamtstand("offen", "Termin noch einmal veröffentlichen" if nochmal else TERMIN, ((
        GEAENDERT_SATZ + "Bitte noch einmal veröffentlichen, sonst fehlt das auf den Handys. Was schon veröffentlicht ist, können die Richter weiter "
        "eintragen." if nochmal and laeuft_schon(oben) else GEAENDERT_SATZ + "Bitte noch einmal veröffentlichen." if nochmal else
        "Vorher können die Richter nicht am Handy eintragen.") + _nummern(u) + _am_selben_tag(u)).rstrip("."), "Veröffentlichen…", "veroeffentlichen")


def laeuft_schon(oben: Gesamtstand) -> bool:
    """Nur dieser Teil des Termins fehlt noch, die Richter tragen schon ein (`_nachmeldung`)."""
    return oben.titel == NOCH_EINMAL and oben.adresse


#: Schritte der Vorbereitung. Überblick und Startfenster nennen dann alles, was noch fehlt, statt nur des nächsten.
_VORBEREITEN = ("starten", "probe", "admin", "verbinden", "benutzer", "freigeben", "zugaenge")


def _kurz_wlan(oben: Gesamtstand) -> Gesamtstand:
    """Die ganze Anleitung steht hinter „Ansehen“, dort ist auch der Knopf zu den Windows-Einstellungen."""
    return replace(oben, titel="Die Handys der Richter kommen noch nicht heran", knopf="Ansehen", aktion="ansehen",
                   text="Windows behandelt dieses WLAN als öffentlich. „Ansehen“ zeigt, wie du das änderst")


def _kurz_titel(titel: str) -> str:
    """Ohne die Ansicht drumherum muss dabeistehen, worum es geht."""
    if titel.startswith(("Noch nicht", "Fast bereit")):
        return f"Web-Version {titel[0].lower()}{titel[1:]}"
    return titel if any(w in titel for w in ("Web-Version", "Richter", "Handys", "Ergebnisse")) else f"Web-Version: {titel}"


def _kurz_vorher(lage, u: Umfeld, oben: Gesamtstand) -> Gesamtstand | None:
    """Vor dem Prüfungstag; None: Es gilt dasselbe wie sonst."""
    G, fehlt = Gesamtstand, noch_offen(lage, u)
    if oben.titel.startswith(BEREIT):
        return G("bereit", "Web-Version ist bereit für den Prüfungstag", (
            "Dann genügt „Starten“" if u.termin else f"Der Termin vom {u.tag} ist veröffentlicht. Am Prüfungstag genügt „Starten“") + _dazu(u),
                 "Ansehen", "ansehen")
    if oben.titel == KOENNEN:
        return G("bereit", KURZ_KOENNEN, ("Vorher am besten einmal alles ausprobieren" if _technik_offen(lage, u) else
                                          "Alles ist vorbereitet, der Termin ist veröffentlicht") + _dazu(u), "Ansehen", "ansehen")
    if fehlt and (oben.aktion in _VORBEREITEN or oben.titel == NICHT_GEPRUEFT or lage is None and oben.titel == LAEUFT and not u.folgetag):
        return G("offen", "Web-Version für die Richter vorbereiten", "Es fehlt noch: " + ", ".join(fehlt), "Weiter…", "einrichten")
    return None


def kurz(lage, u: Umfeld) -> Gesamtstand:
    """`gesamtstand` in den Worten von Überblick und Startfenster: dasselbe Urteil, dieselbe Aktion. Die Fenster entscheiden nur noch, ob und wo
    es steht, und rechnen nichts nach (Prüfung 9, 27.12.2026). `schild` ist dort nicht zu sehen."""
    oben, G = gesamtstand(lage, u), Gesamtstand
    if u.vorgang:
        return G("ruhig", oben.titel, "Bitte kurz warten", "Ansehen", "ansehen")
    vorher = _kurz_vorher(lage, u, oben) if not u.pruefungstag and not u.vorbei and (u.termin or u.tag or _technik_offen(lage, u)) else None
    if vorher is not None:
        return vorher
    stumm = "Podman antwortet gerade nicht, bitte den Rechner nicht neu starten. " if lage is not None and _stumm(lage) else ""
    if oben.titel == NICHT_GEPRUEFT or lage is None and u.antwortet is None and oben.aktion == "starten":  # nicht behaupten, sie sei aus
        return G("ruhig", "Web-Version für die Richter", "Ob sie schon läuft, ist noch nicht geprüft", "Ansehen", "ansehen")
    if oben.aktion == "starten":
        return G("offen", "Web-Version starten, damit die Richter eintragen können", (
            "Heute ist Prüfung in einem anderen Termin. " if u.heute_anderer else "") + "Sie läuft gerade nicht. Dafür braucht es kein Internet",
                 "Starten…", "starten") if u.pruefungstag else G(
            "ruhig", AUS, "Geht die Prüfung heute weiter, sie bitte wieder starten" if u.folgetag else "Zum Starten braucht es kein Internet",
            "Starten…", "starten")
    if oben.aktion == "netz_windows":
        return _kurz_wlan(oben)
    if oben.titel in _FERTIG and oben.aktion == "pruefen":
        return G("bereit", KURZ_ALLES_FERTIG, f"Alles {'andere ' if u.anders_bestaetigt else ''}ist geholt, und die Web-Version ist aus. Dafür ist heute "
                 "nichts mehr zu tun", "Ansehen", "ansehen")
    if oben.titel in _FERTIG and u.alle_da:
        return G("bereit", KURZ_FERTIG_BESTAETIGT if u.anders_bestaetigt else KURZ_FERTIG, stumm + "Sind die Richter fertig, kannst du die Web-Version stoppen", "Ansehen", "ansehen")
    if oben.aktion == "veroeffentlichen":
        neu = _kurz_veroeffentlichen(oben, u)
        return neu if "Podman" in neu.text else replace(neu, text=stumm + neu.text)
    if oben.aktion == "holen" and u.offen:
        return G("offen", *offen_kurz(u, u.offen), "Holen…", "holen")
    if oben.titel in (KOENNEN, KOENNEN_WEITER, LAEUFT_VEROEFFENTLICHT):
        # „Nicht hier eintippen“ gilt nur dem geöffneten Termin. Ist ein anderer dran, geht es darum, dessen Datei zu öffnen.
        anderer = _HEUTE_ANDERER if u.heute_anderer else _GESTERN_ANDERER if u.folgetag == "anderer" and not u.pruefungstag else ""
        if anderer:
            return G("bereit", oben.titel, stumm + anderer.rstrip("."), "Ansehen", "ansehen")
        return G("bereit", oben.titel if oben.titel != KOENNEN else KURZ_KOENNEN, stumm + NICHT_EINTIPPEN + _dazu(u), "Ansehen", "ansehen")
    if oben.aktion == "holen":
        return G(oben.art, oben.titel, oben.text.rstrip(". "), "Holen…", "holen")
    return G(oben.art, _kurz_titel(oben.titel), oben.text.rstrip(". "), "Ansehen", "ansehen")


def kurz_eintragen(lage, u: Umfeld) -> Gesamtstand | None:
    """Neben „noch einmal veröffentlichen“ am Prüfungstag: Der Rest läuft, und geholt wird wie sonst. None, wenn das nicht so ist."""
    if u.vorgang or not laeuft_schon(gesamtstand(lage, u)):
        return None
    return Gesamtstand("bereit", KURZ_KOENNEN, "Das gilt für alles, was schon veröffentlicht ist. Das bitte nicht zusätzlich hier eintippen. Was sie "
                       "eintragen, holst du in „Richter am Handy“", "Ansehen", "ansehen")


def fehlt_den_richtern(lage, u: Umfeld) -> list[str]:
    """Alles, was die Richter heute nachweislich am Eintragen hindert, in den Worten der Titel ganz oben: „Termin veröffentlichen“."""
    return [TERMIN if b.name == TERMIN else re.sub(r"^Noch nicht bereit: ", "", b.fehlt.titel) for b in bedingungen(lage, u)
            if b.erfuellt is not None and not b.erfuellt and not (u.heute_anderer and b.name == TERMIN)]  # dann zählt der geöffnete Termin nicht


def koennen_eintragen(lage, u: Umfeld) -> bool | None:
    """Wie `eintragen`, auch wenn die Prüfung von heute in einem anderen Termin der Web-Version ist."""
    return (_ohne_termin if u.heute_anderer else eintragen)(lage, u)[0]


def beim_beenden(sicher: bool, moeglich: bool, unbekannt: bool, fertig: str, offen: bool, holen: bool,
                 bestaetigt: bool = False, alle_da: bool = False) -> tuple[str, bool]:
    """(Rat, „Weiterlaufen lassen“ vorgewählt?) für die Frage beim Schließen. `sicher`: Heute fehlen noch Ergebnisse. `moeglich`: Gestern war
    Prüfung. `unbekannt`: Nicht bei jedem Termin ist der Tag bekannt. `fertig`: was über eine Prüfung von heute zu sagen ist, "" ohne. `bestaetigt`: Nicht
    alles ist geholt, aber der Nutzer hat den Unterschied schon bestätigt. `alle_da`: Jeder Start von heute hat ein Ergebnis."""
    if sicher:
        return "Rat: weiterlaufen lassen.", True
    if moeglich:
        return "Rat: im Zweifel weiterlaufen lassen.", True
    if fertig and not offen:
        return fertig, not alle_da
    if offen:
        return "Rat: " + ("erst holen oder " if holen else "") + "weiterlaufen lassen.", True
    if unbekannt:
        return "Nicht bei jedem Termin ist der Prüfungstag bekannt.\n\nRat: im Zweifel weiterlaufen lassen.", True
    return f"Rat: stoppen. Gerade ist keine Prüfung, und es ist alles {'andere ' if bestaetigt else ''}geholt.", False


def fehlt_auf_den_handys(u: Umfeld) -> str:
    """Für die Frage beim Schließen am Prüfungstag: was die Richter noch nicht oder nur mit altem Stand sehen. "" wenn nichts."""
    if not u.pruefungstag or not u.veroeffentlicht:
        return ""
    return ((GEAENDERT_SATZ + "Die Richter sehen noch den alten Stand." if u.geaendert else "")
            + (_am_selben_tag(u) if u.termin else f" {_welcher(u)}" if u.geaendert and u.fehlen and len(u.fehlen) + len(u.drin) > 1 else "")).strip()


def _nur_ohne_tag_offen(u: Umfeld) -> bool:
    """Kein Termin ist geöffnet, kein kommender Prüfungstag bekannt, und es liegen Ergebnisse im Web: Die Prüfung war wahrscheinlich schon."""
    return not u.termin and not u.tag and bool(u.offen or u.offen_andere)


def gesamtstand(lage, u: Umfeld) -> Gesamtstand:
    if u.vorgang:
        return Gesamtstand("ruhig", u.vorgang, "Bitte warten, das Programm arbeitet.", "Neu prüfen", "pruefen", schild=("in Arbeit",))
    if _nur_ohne_tag_offen(u):  # dann ist das der Termin, um den es geht, wie am Prüfungstag
        u = replace(u, offen=u.offen_andere, offen_andere=())
    oben, am = _gesamtstand(lage, u), bestaetigung(lage, u)
    if u.eigener and oben.titel != AUS:
        oben = replace(oben, text=oben.text.rstrip() + _am_selben_tag(u))
    anderer = _HEUTE_ANDERER if u.heute_anderer else _GESTERN_ANDERER if u.folgetag == "anderer" and not u.pruefungstag else ""
    if anderer and u.eigener and anderer not in oben.text:
        oben = replace(oben, text=f"{oben.text.rstrip()} {anderer}")
    # Neben „steht im Web etwas anderes“ (unten) darf nicht fehlen, was gar nicht geholt ist (Prüfung 15).
    # Gesucht wird der ganze Satz: Der Titel allein kann auch in einem anderen stehen, etwa „Am selben Tag ist auch …“ (Prüfung 16).
    if u.anders and u.eigener and oben.art != "offen":
        oben = replace(oben, text=oben.text.rstrip() + "".join(
            satz for satz in (_nicht_geholt(replace(u, offen_andere=())), _nicht_geholt(replace(u, offen=())))
            if satz.removesuffix(_ZUM_HOLEN).strip() not in oben.text))
    if _HEUTE_ANDERER in oben.text:  # sagt schon, dass zum Holen dessen Datei zu öffnen ist
        oben = replace(oben, text=oben.text.replace(_ZUM_HOLEN, ""))
    if oben.knopf == HOLEN and u.termin and not u.offen and (
            u.heute_anderer or not u.pruefungstag and u.folgetag != "hier" and (u.folgetag or u.offen_andere)):
        oben = replace(oben, knopf=TERMIN_OEFFNEN, aktion="termin")  # zu holen ist etwas aus dem anderen, nicht aus dem geöffneten
    elif anderer and anderer in oben.text and u.termin and oben.aktion == "pruefen" and oben.titel in (LAEUFT, NICHT_AKTUALISIEREN) and (
            lage is None or _ohne_termin(lage, u)[0]):
        oben = replace(oben, knopf=TERMIN_OEFFNEN, aktion="termin")  # Es läuft alles, und der Text bittet nur darum, dessen Datei zu öffnen.
    if u.anders and u.eigener and oben.art != "offen":  # sonst geht der nächste Schritt vor
        oben = replace(oben, text=f"{oben.text.rstrip()} {anders_satz(u.anders)}")
    if u.anders_bestaetigt and u.eigener and any(x in oben.text for x in (_ANDERES_GEHOLT, _alle_eintragungen(u))):
        oben = replace(oben, text=f"{oben.text.rstrip()} {BESTAETIGT_SATZ}")
    if am and oben.titel.startswith(("Bereit für den Prüfungstag", "Die Richter können")):
        oben = replace(oben, text=f"{oben.text} Zugriff der Handys: von dir bestätigt am {am}.")
    return replace(oben, knopf=OEFFNEN_UND_HOLEN) if oben.knopf == HOLEN and not u.termin else oben


#: Titel, an denen auch `kurz` und die Anzeige erkennen, dass die Richter eintragen können.
KOENNEN, KOENNEN_WEITER = "Die Richter können eintragen", "Die Richter können weiter eintragen"
LAEUFT_VEROEFFENTLICHT = "Die Web-Version läuft, der Termin ist veröffentlicht"
NICHT_GEPRUEFT = "Die Web-Version ist eingerichtet"
BEREIT = "Bereit für den Prüfungstag"
FERTIG, FERTIG_BESTAETIGT = "Alles geholt", "Nichts mehr zu holen"
_FERTIG = (FERTIG, FERTIG_BESTAETIGT)
KURZ_FERTIG, KURZ_FERTIG_BESTAETIGT = "Alle Ergebnisse der Richter sind geholt", "Von den Richtern ist nichts mehr zu holen"
#: Gilt auch, wenn nach dem Bestätigen wieder alles gleich ist (Prüfung 19).
BESTAETIGT_SATZ = "Unterschiede zwischen dem Web und deiner Datei hast du bestätigt."
KURZ_ALLES_FERTIG = "Alle Starts haben ein Ergebnis"
#: Am Prüfungstag, wenn jeder Start ein Ergebnis hat, in der Ansicht und beim Schließen
ALLE_DA = "Alle Starts haben ein Ergebnis, und alles ist geholt. Sind die Richter fertig, kannst du stoppen."
#: Dasselbe, nachdem die Web-Version gestoppt ist (Nachprobe 28.12.2026, N2)
ALLES_FERTIG = ("Alle Starts haben ein Ergebnis, alles ist geholt, und die Web-Version ist aus. Für heute ist hier nichts mehr zu tun. Soll doch noch "
                "jemand am Handy eintragen, wähle unten „Starten“.")
_ANDERES_GEHOLT = "alles andere ist geholt"
LAEUFT = "Die Web-Version läuft"
NICHT_AKTUALISIEREN = "Heute nicht mehr aktualisieren"
KURZ_KOENNEN = "Die Richter können am Handy eintragen"
NICHT_EINTIPPEN = "Bitte nicht zusätzlich hier eintippen. Was sie eintragen, holst du in „Richter am Handy“"


def _nur_adresse(u: Umfeld) -> Gesamtstand:
    """Podman ist noch nicht gelesen; bekannt sind die Adresse, die Merker und, was zuletzt in der Web-Version stand."""
    G, rest = Gesamtstand, _nicht_geholt(u)
    if u.antwortet is False and (u.pruefungstag or u.vorbei):
        return _gestoppt(None, u)
    if not u.antwortet and not u.offen:
        if not u.pruefungstag and not u.vorbei and nur_termin_fehlt(None, u):  # ob sie läuft, ist dafür gleich: Das Programm startet sie bei Bedarf
            return replace(_fehlt_im_web(u), text=_fehlt_im_web(u).text + rest)
        if not noch_offen(None, u) and not u.pruefungstag and not u.vorbei:
            return G("ruhig", BEREIT, f"Zuletzt geprüft am {u.vorbereitet.am}, der Termin ist veröffentlicht. Am "
                     "Prüfungstag hier nur auf „Starten“ klicken." + rest, "Starten", "starten")
        return G("ruhig", NICHT_GEPRUEFT, "Ob sie gerade läuft, ist noch nicht geprüft." + rest, "Starten", "starten")
    if u.offen:
        titel, text, schild_offen = _offen_oben(u)
        return G("offen", titel, text, HOLEN, "holen", schild=schild_offen)
    if u.heute_anderer or u.folgetag == "anderer":
        return G("ruhig", "Die Web-Version läuft", (_HEUTE_ANDERER if u.heute_anderer else _GESTERN_ANDERER) + rest, "Neu prüfen", "pruefen")
    if u.veroeffentlicht is False and not (u.vorbei and not u.folgetag):
        return replace(veroeffentlichen(u), text=veroeffentlichen(u).text + rest)
    if u.veroeffentlicht is None and (u.pruefungstag or u.folgetag):
        return G("unklar", "Unklar, ob der Termin in der Web-Version steht", "Die Web-Version läuft. Ob dieser Termin darin steht, ist noch nicht geprüft."
                 + rest, "Neu prüfen", "pruefen")
    if u.veroeffentlicht and (u.pruefungstag or u.folgetag):
        oben = G("ruhig", LAEUFT_VEROEFFENTLICHT, _geaendert_am_folgetag(u) + "Zwischendurch und am Ende die Ergebnisse holen." + rest, HOLEN, "holen")
        # Ob die Richter gerade eintragen können, ist ohne die Lage nicht bekannt.
        return replace(_noch_einmal(u), text=f"{_noch_einmal(u).text} {oben.text}", schild=_SCHILD_LAEUFT) if u.pruefungstag and u.geaendert else oben
    if u.veroeffentlicht and u.geaendert and not u.vorbei:
        return replace(_noch_einmal(u), text=_noch_einmal(u).text + rest)
    stoppen = f" {_TAG_UNBEKANNT}" if pruefung_moeglich(u) else " Wird sie gerade nicht gebraucht, kannst du sie stoppen."
    if not u.vorbei and not noch_offen(None, u):
        return G("ruhig", BEREIT, f"Zuletzt geprüft am {u.vorbereitet.am}, der Termin ist veröffentlicht. Die Web-Version läuft gerade.{stoppen}" + rest,
                 "Neu prüfen", "pruefen")
    return G("ruhig", LAEUFT, stoppen.strip() + rest, "Neu prüfen", "pruefen")


def _geaendert_am_folgetag(u: Umfeld) -> str:
    return GEAENDERT_SATZ + "Geht die Prüfung heute weiter, bitte noch einmal veröffentlichen. " if (
        u.geaendert and u.folgetag == "hier" and not u.pruefungstag) else ""


def _gesamtstand(lage, u: Umfeld) -> Gesamtstand:
    """Der eine Satz zum Stand der Web-Version samt dem einen Knopf dazu. Die Stufen stehen in der Reihenfolge, in der sie
    gelten: Die erste, die etwas zu sagen hat, entscheidet; jede spätere darf sich darauf verlassen."""
    if lage is None:
        return _ohne_messung(u)
    return (_podman_stumm(lage, u) or _nicht_bereit(lage, u) or _nicht_gestartet(lage, u)
            or _laufend(lage, u))


def _noch_einrichten(u: Umfeld) -> tuple[str, str, str]:
    """(Titel, Knopf, Aktion), solange das Einrichten nicht fertig ist."""
    if u.begonnen:
        return "Noch nicht fertig eingerichtet", "Weiter einrichten…", "einrichten"
    return "Noch nicht eingerichtet", "Einrichten…", "einrichten"


def _ohne_messung(u: Umfeld) -> Gesamtstand:
    """Die Lage wurde noch nicht geprüft: nur, was das Programm sich gemerkt hat."""
    G = Gesamtstand
    offen, *einrichten = _noch_einrichten(u)
    if u.eigener and u.abweichung is not None:
        return G("offen", u.abweichung[0], u.abweichung[1] + ".", "Neu prüfen", "pruefen")
    if u.eigener and u.eigener == u.version:
        return _nur_adresse(u)
    if u.eigener:
        return G("ruhig", "Noch nicht geprüft", "Die Web-Version wurde für eine andere Programmversion eingerichtet.", "Neu prüfen", "pruefen")
    return G("ruhig", offen, "Die Richter können ihre Punkte am Handy eintragen. Dafür läuft die Web-Version auf diesem "
             "Rechner. Sie bleibt auf diesem Rechner und im WLAN des Vereins, nicht im Internet.", *einrichten)


def _podman_stumm(lage, u: Umfeld) -> Gesamtstand | None:
    """Podman antwortet nicht. Meldet sich die Web-Version trotzdem, geht die Prüfung weiter."""
    if not (_stumm(lage) and (u.eigener or lage.fakten.container_unklar)):
        return None
    G = Gesamtstand
    if u.antwortet:
        podman = ("Die Web-Version antwortet. Nur das Hilfsprogramm Podman, mit dem sie sich starten und stoppen lässt, antwortet gerade nicht. "
                  "Bitte den Rechner jetzt nicht neu starten. ")
        koennen, b = eintragen(lage, u)
        if koennen:
            oben = G("unklar", KOENNEN_WEITER, podman + _geaendert_am_folgetag(u) + "Veröffentlichen und Holen gehen trotzdem."
                     + _nicht_geholt(u), HOLEN, "holen", schild=_SCHILD_LAEUFT)
            return oben if u.vorbei or u.heute_anderer else _nachmeldung(oben, u)
        if koennen is None:
            return replace(b.unklar, text=podman + b.unklar.text)
        if u.vorbei or b.fehlt.aktion == "veroeffentlichen" and not (u.pruefungstag and not u.heute_anderer):
            return G("unklar", "Podman antwortet nicht", podman + "Zum Stoppen bitte später neu prüfen." + _nicht_geholt(u) + _heute_weiter(lage, u), *(
                (HOLEN, "holen") if u.offen else ("Neu prüfen", "pruefen")), schild=_SCHILD_LAEUFT)
        return replace(b.fehlt, text=podman + b.fehlt.text)
    if u.pruefungstag or u.antwortet is None:
        return G("unklar", "Unklar. Die Richter können vielleicht weiter eintragen", "Das Hilfsprogramm Podman antwortet gerade nicht. Bitte an "
                 "einem Handy nachsehen, ob die Seite noch geht. Geht sie, einfach weitermachen. " + PAPIER, "Neu prüfen", "pruefen")
    return G("unklar", "Unklar, ob die Web-Version läuft", "Das Hilfsprogramm Podman antwortet nicht, und die Web-Version ist nicht zu erreichen. "
             "Hilft „Neu prüfen“ nicht, den Rechner neu starten. Es geht nichts verloren.", "Neu prüfen", "pruefen")


def _nicht_bereit(lage, u: Umfeld) -> Gesamtstand | None:
    """Am Rechner fehlt etwas (WSL, Podman, Maschine) oder ist im Weg (Anschluss belegt)."""
    p = None if lage.zustand == "laeuft" else blockiert(lage)
    if p is None:
        return None
    G = Gesamtstand
    offen, *einrichten = _noch_einrichten(u)
    if p.kennung == "port":
        return G("offen", "Noch nicht bereit: Der Anschluss ist belegt", p.text, "Neu prüfen", "pruefen")
    if p.kennung == "wsl" and lage.fakten.neustart_noetig:
        return G("offen", "Noch nicht bereit: Rechner neu starten", "Der erste Teil ist installiert. Bitte neu starten (Start → Ein/Aus → „Neu "
                 "starten“, nicht „Herunterfahren“). Danach hier weitermachen, das Programm erinnert dich beim Öffnen daran.",
                 "Weiter einrichten…", "einrichten")
    if p.kennung in ("wsl", "podman", "maschine") and p.aktion:
        return G("ruhig", offen, (
            "Das Programm macht an derselben Stelle weiter" if u.begonnen else f"Das Programm lädt und installiert alles Nötige, zusammen {GESAMT_LADEN},")
                 + " und fragt vor jedem Schritt. Am besten zu Hause mit gutem Internet. Die Web-Version bleibt auf diesem Rechner und im WLAN des "
                 "Vereins, nicht im Internet.", *einrichten)
    return G("offen", f"Noch nicht bereit: {p.titel}", p.text, "Neu prüfen", "pruefen")


def _nicht_gestartet(lage, u: Umfeld) -> Gesamtstand | None:
    """Der Rechner ist so weit, aber die Web-Version fehlt, steht still oder passt nicht zu diesem Programm. None: Die
    passende Web-Version läuft."""
    G = Gesamtstand
    offen, *einrichten = _noch_einrichten(u)
    stand = lage.stand
    if stand and stand.konflikt:
        return G("offen", "Zwei Stände: Bitte entscheiden", "Die frühere Web-Version lief nach dem Aktualisieren noch einmal. In beiden Ständen kann "
                 "etwas eingetragen sein. Es wurde nichts gelöscht.", "Stand wählen…", "staende")
    if stand and stand.neuer_als_programm:
        return G("offen", "Noch nicht bereit: Programm aktualisieren", f"Die Web-Version {stand.version} ist neuer als dieses Programm ({u.version}). "
                 "Bitte unter „Einstellungen“ nach Updates suchen. Die Daten bleiben unverändert.", "Neu prüfen", "pruefen")
    if ist_veraltet(stand):
        unterschied = (f"Die Web-Version {stand.version or 'unbekannt'} gehört nicht zu diesem Programm ({u.version})" if stand.version != u.version
                       else "Die Web-Version wurde mit anderen Einstellungen eingerichtet")
        abraten = _nicht_jetzt_aktualisieren(lage, u, f"{unterschied}, läuft aber.") if lage.zustand == "laeuft" else None
        if abraten is not None:
            return abraten
        return G("offen", "Noch nicht bereit: Web-Version aktualisieren", unterschied + (
            ", läuft aber noch." if stand.irgendetwas_laeuft else " und startet deshalb nicht.")
            + " Das Aktualisieren braucht einmal Internet (etwa 300 MB). Ist hier keins, genügt der Hotspot eines Handys." + (
                f" {PAPIER}" if u.pruefungstag else "") + _nicht_geholt(u), "Aktualisieren…", "aktualisieren")
    if stand is None:  # Podman und Maschine sind da, die Maschine läuft nur nicht: der Normalfall nach einem Neustart
        if not u.eigener:
            return G("ruhig", offen, "Podman ist schon da. Es fehlt noch die Web-Version selbst.", *einrichten)
        if u.eigener != u.version:
            return G("offen", "Noch nicht bereit: Web-Version aktualisieren", f"Die Web-Version ({u.eigener}) gehört nicht zu diesem Programm "
                     f"({u.version}). Das Aktualisieren braucht einmal Internet (etwa 300 MB). Ist hier keins, genügt der Hotspot eines Handys."
                     + _nicht_geholt(u), "Aktualisieren…", "einrichten")
        return _gestoppt(lage, u)
    if stand.generation is None:
        return G("ruhig", offen, "Es fehlt noch die Web-Version selbst. Sie bleibt auf diesem Rechner und im WLAN des Vereins, "
                 "nicht im Internet.", *einrichten)
    if lage.zustand == "unvollstaendig":
        return G("offen", "Noch nicht fertig eingerichtet", (f"Die Daten sind noch da, {'vielleicht' if set(u.offen + u.offen_andere) <= set(u.unklar) else 'auch'} nicht geholte Ergebnisse: "
                 + "; ".join(u.offen + u.offen_andere)
                 + ". Zum Holen bitte wieder einrichten." if u.offen or u.offen_andere else "Es geht an derselben Stelle weiter. Vorhandene Daten bleiben erhalten."),
                 "Weiter einrichten…", "einrichten")
    if lage.zustand in ("gestoppt", "teilweise"):
        return _gestoppt(lage, u)
    return None


def _laufend(lage, u: Umfeld) -> Gesamtstand:
    """Die passende Web-Version läuft: Können die Richter eintragen, und was ist als Nächstes zu tun?"""
    neu = "Die Adresse ist neu, weil dieser Rechner in einem anderen WLAN ist. " if u.adresse_neu else ""
    anlass = _laufend_an_anderem_tag(lage, u, neu)
    if anlass is not None:
        return anlass
    G = Gesamtstand
    # Vor dem Prüfungstag hält das WLAN die Vorbereitung nicht auf; dann steht es nur als Hinweis dabei.
    alle = [b for b in bedingungen(lage, u) if u.pruefungstag or b.name != WLAN]
    koennen, b = _urteil(alle)
    if koennen is False and b.fehlt.aktion == "veroeffentlichen" or koennen and u.geaendert and not u.pruefungstag:
        return _vorbereitet(lage, u, neu, alle)
    if koennen is False:
        return b.fehlt
    if koennen is None:
        return b.unklar
    if not u.pruefungstag and not lage.fakten.adressen_im_netz():
        return _vorbereitet(lage, u, neu, alle)
    if not u.pruefungstag and not u.tage_bekannt:
        neu += _TAG_UNBEKANNT + " "
    elif not u.pruefungstag and not _technik_offen(lage, u):
        neu += "Bis zum Prüfungstag kannst du die Web-Version stoppen, dann genügt „Starten“. "
    if _heute_fertig(u):
        return G("bereit", *(FERTIG_BESTAETIGT, f"{neu}{ALLE_DA}".replace("alles ist geholt", _ANDERES_GEHOLT)) if u.anders_bestaetigt else (
            FERTIG, f"{neu}{ALLE_DA}"), "Stoppen…", "stoppen", schild=_SCHILD_LAEUFT)
    return _nachmeldung(G("bereit", KOENNEN, neu + "Am Ende die Ergebnisse holen." + (
        " Das gespeicherte Passwort des Programms gilt nicht mehr, beim Holen fragt es danach." if u.passwort_falsch else "")
             + _nicht_geholt(u), *((HOLEN, "holen") if u.pruefungstag or u.offen else ("Adresse kopieren", "kopieren"))), u)


def _laufend_an_anderem_tag(lage, u: Umfeld, neu: str) -> Gesamtstand | None:
    """Die Web-Version läuft, aber heute geht es nicht (nur) um die Prüfung des geöffneten Termins: Sie ist vorbei, war
    gestern, oder heute ist die eines anderen Termins. None: wie gewohnt weiter."""
    G = Gesamtstand
    if u.offen and (u.vorbei or _nur_ohne_tag_offen(u)):
        if u.verbindung == "eigen" and u.benutzer:
            titel, text, schild_offen = _offen_oben(replace(u, offen_andere=()), danach=_heute_weiter(lage, u))
            return G("offen", titel, text, HOLEN, "holen", schild=schild_offen)
    elif u.heute_anderer:
        koennen, b = _ohne_termin(lage, u)
        if koennen:
            return G("ruhig", "Die Web-Version läuft", neu + _HEUTE_ANDERER + _nicht_geholt(u), *(
                (HOLEN, "holen") if u.offen else ("Neu prüfen", "pruefen")), True)
        oben = b.unklar if koennen is None else b.fehlt
        return replace(oben, text=f"{_HEUTE_ANDERER} {oben.text}" + _nicht_geholt(u))
    elif u.folgetag == "hier":
        return _folgetag(lage, u, neu)
    elif u.folgetag and not u.pruefungstag:
        return G("ruhig", "Die Web-Version läuft", _anderer(lage, u) + _nicht_geholt(u), "Neu prüfen", "pruefen", True)
    elif u.vorbei and u.veroeffentlicht is not None and not u.tage_bekannt:
        return G("ruhig", LAEUFT, (f"Die Prüfung ist vorbei, und {_alle_eintragungen(u)} sind geholt. " if u.veroeffentlicht and not u.offen_andere
                                   else "Die Prüfung des geöffneten Termins ist vorbei. ") + _TAG_UNBEKANNT + _nicht_geholt(u), "Neu prüfen", "pruefen", True)
    elif u.vorbei and u.veroeffentlicht is not None:
        return G("ruhig", *((FERTIG_BESTAETIGT if u.anders_bestaetigt else FERTIG, f"Die Prüfung ist vorbei, und {_alle_eintragungen(u)} sind geholt. "
                             "Die Web-Version wird nicht mehr gebraucht.") if u.veroeffentlicht and not u.offen_andere else
                            ("Die Prüfung ist vorbei", "Die Web-Version wird für diesen Termin nicht mehr gebraucht." + _nicht_geholt(u))),
                 "Stoppen…", "stoppen")
    return None


def _nicht_jetzt_aktualisieren(lage, u: Umfeld, laeuft_aber: str) -> Gesamtstand | None:
    """Eine ältere Web-Version läuft. Vom Aktualisieren rät das Programm ab, solange dort eine Prüfung von heute oder gestern stehen kann,
    auch in einem anderen Termin (Marco 26.12.2026). Nur wenn das ausgeschlossen ist: None. „Mehr“ → „Aktualisieren…“ geht immer."""
    G, titel, spaeter = Gesamtstand, NICHT_AKTUALISIEREN, " Bitte erst nach der Prüfung und nach dem Holen aktualisieren."
    if not vielleicht_im_einsatz(lage, u):
        return None
    hier = u.pruefungstag or u.folgetag == "hier"
    if u.heute_anderer or u.folgetag == "anderer" and not hier:
        return G("unklar", titel, f"{laeuft_aber} {_anderer(lage, replace(u, pruefungstag=u.heute_anderer))}{spaeter}" + _nicht_geholt(u),
                 "Neu prüfen", "pruefen", schild=_SCHILD_ALT)
    if hier:
        koennen, b = eintragen(lage, u)
        knopf = (HOLEN, "holen") if koennen else ("Neu prüfen", "pruefen") if koennen is None else (b.fehlt.knopf, b.fehlt.aktion)
        satz = ("Solange sie läuft, können die Richter weiter eintragen." if koennen else
                "Ob die Richter gerade eintragen können, ist unklar. Bitte an einem Handy nachsehen." if koennen is None else
                f"Damit die Richter eintragen können, fehlt noch: {b.name}.")
        if koennen is False and b.name == TERMIN:
            satz = ("Der geöffnete Termin ist dort noch nicht veröffentlicht, oder das Programm erkennt ihn nicht wieder, zum Beispiel nach dem "
                    "Umbenennen der Datei." if u.termin else "Der Termin ist dort noch nicht veröffentlicht.")
            if not u.termin and len(u.fehlen) + len(u.drin) > 1:
                satz = _welcher(u)
            if not u.pruefungstag:
                knopf = ("Neu prüfen", "pruefen")
        elif koennen and u.geaendert and u.pruefungstag:
            satz = GEAENDERT_SATZ + "Bitte noch einmal veröffentlichen. Was schon veröffentlicht ist, können die Richter weiter eintragen."
            knopf = _noch_einmal(u).knopf, "veroeffentlichen"
        elif koennen:
            satz = _geaendert_am_folgetag(u) + satz
        gestern = "" if u.pruefungstag else "Gestern war Prüfung, vielleicht geht sie heute weiter. "
        return G("unklar", titel, f"{laeuft_aber} {gestern}{satz}{spaeter}" + _nicht_geholt(u), *knopf, schild=_SCHILD_ALT)
    return G("unklar", "Unklar, ob heute noch eingetragen wird", f"{laeuft_aber} Ob darin eine Prüfung von heute oder gestern steht, ließ sich "
             "nicht feststellen. Tragen die Richter noch ein, bitte erst danach aktualisieren. Wird sie gerade nicht gebraucht: „Mehr“ → "
             "„Aktualisieren…“." + _nicht_geholt(u), "Neu prüfen", "pruefen", schild=_SCHILD_ALT)


def _vorbereitet(lage, u: Umfeld, neu: str, alle: list[Bedingung]) -> Gesamtstand:
    """Alles andere stimmt, nur der geöffnete Termin steht noch nicht in der Web-Version, oder es ist keiner geöffnet; vor dem
    Prüfungstag auch: Nur das WLAN fehlt."""
    G, rest = Gesamtstand, _nicht_geholt(u)
    unklar = next((b.unklar for b in alle if b.erfuellt is None), None)
    if unklar:  # vorher klären: „bereit“ wäre geraten
        return unklar
    if not u.pruefungstag and netz_hinweis(lage, u):
        rest = " " + netz_hinweis(lage, u) + rest
    if u.passwort_falsch:
        return G("offen", "Noch nicht bereit: Passwort eingeben", "Die Web-Version nimmt das gespeicherte Passwort des Programms nicht an. Kennst du es "
                 "nicht mehr: „Mehr“ → „Administrator-Passwort zurücksetzen…“.", "Passwort eingeben…", "anmelden")
    if u.pruefungstag:
        return replace(_fehlt_im_web(u), text=neu + _fehlt_im_web(u).text + rest)
    if _technik_offen(lage, u):
        return G("offen", "Fast bereit: Einmal alles ausprobieren", neu + "Das Programm prüft jeden Punkt und sagt, ob noch etwas fehlt." + rest,
                 "Ausprobieren…", "probe")
    if not u.veroeffentlicht or u.geaendert:
        return replace(_fehlt_im_web(u), text=neu + _fehlt_im_web(u).text + rest)
    if not u.tage_bekannt:
        return G("bereit", BEREIT, neu + "Alles ist eingerichtet, und der Termin ist veröffentlicht. Die Web-Version läuft gerade. " + _TAG_UNBEKANNT + rest,
                 "Neu prüfen", "pruefen")
    return G("bereit", BEREIT, neu + "Alles ist eingerichtet, und der Termin ist veröffentlicht. Bis dahin kannst du die "
             "Web-Version stoppen. Am Prüfungstag genügt „Starten“." + rest, "Stoppen…", "stoppen")


def _folgetag(lage, u: Umfeld, neu: str) -> Gesamtstand:
    """Gestern war Prüfung, und alles ist geholt. Das Programm weiß nicht, ob sie heute weitergeht (zweitägige Prüfung), deshalb steht
    hier weder „nicht mehr gebraucht“ noch „Stoppen…“ als nächster Schritt."""
    G = Gesamtstand
    koennen, b = eintragen(lage, u)
    if koennen is None:
        return b.unklar
    if koennen:
        fertig = "Ist sie fertig, kannst du die Web-Version unter „Mehr“ stoppen." if u.tage_bekannt else _TAG_UNBEKANNT
        return G("bereit", KOENNEN, neu + _geaendert_am_folgetag(u) + f"Gestern war Prüfung. Geht sie heute weiter, tragen die Richter einfach weiter ein. {fertig}" + (
                     " Das gespeicherte Passwort des Programms gilt nicht mehr, beim Holen fragt es danach." if u.passwort_falsch else "")
                 + _nicht_geholt(u), HOLEN, "holen")
    return G("ruhig", "Die Web-Version läuft", f"Gestern war Prüfung. Geht sie heute weiter, fehlt noch: {b.name}. {b.fehlt.text}" + _nicht_geholt(u),
             b.fehlt.knopf, b.fehlt.aktion)


def _heute_fertig(u: Umfeld) -> bool:
    """Heute war Prüfung, jeder Start hat ein Ergebnis, und alles davon steht in der Datei."""
    return u.pruefungstag and u.alle_da and not (u.offen or u.offen_andere or u.geaendert or u.fehlen)


def _fertig_und_aus(lage, u: Umfeld) -> bool:
    """Dazu ist sie aus, und seit dem letzten Nachsehen kann niemand mehr etwas eingetragen haben. Im Zweifel nicht: Dann bleibt „Starten“ dran."""
    aus = u.antwortet is False if lage is None else not _stumm(lage) and (lage.stand is None or lage.zustand == "gestoppt")
    return aus and _heute_fertig(u) and u.veroeffentlicht is True and u.alles_gesehen


def _gestoppt(lage, u: Umfeld) -> Gesamtstand:
    """Zuerst immer, dass sie aus ist. `lage` None: Nur die Adresse antwortet nicht."""
    G, rest = Gesamtstand, _nicht_geholt(u)
    if _fertig_und_aus(lage, u):
        return G("bereit", *(FERTIG_BESTAETIGT, ALLES_FERTIG.replace("alles ist geholt", _ANDERES_GEHOLT)) if u.anders_bestaetigt else (FERTIG, ALLES_FERTIG),
                 "Neu prüfen", "pruefen", schild=("fertig", "fertig"))
    if u.pruefungstag:  # auch wenn von früher noch etwas offen ist: Heute sollen die Richter eintragen
        return G("offen", AUS, "So können die Richter nicht eintragen. „Starten“ erledigt alles Nötige und zeigt danach die Adresse für die Richter. "
                 "Internet braucht es dafür nicht." + rest, "Starten", "starten", schild=_SCHILD_AUS)
    if u.offen:
        return G("offen", *_offen_oben(u, AUS, " Zum Holen startet das Programm sie wieder.")[:2], HOLEN, "holen", schild=_SCHILD_AUS)
    if u.vorbei:
        weiter = " Geht die Prüfung heute weiter, die Web-Version bitte wieder starten." if u.folgetag == "hier" else ""
        if u.veroeffentlicht and not u.alles_gesehen:
            return G("unklar", AUS, "Vielleicht ist noch nicht alles geholt: Sie lief nach dem letzten Nachsehen weiter, und die Richter können noch "
                     f"etwas eingetragen haben. Bitte noch einmal holen, dafür startet das Programm sie wieder.{weiter}" + rest, HOLEN, "holen",
                     schild=_SCHILD_AUS)
        if u.folgetag == "hier":
            return G("ruhig", AUS, "Gestern war Prüfung" + (
                f", und beim Stoppen waren {_alle_eintragungen(u)} geholt" if u.veroeffentlicht and not u.offen_andere else "")
                     + ". Geht sie heute weiter, hier auf „Starten“ klicken." + rest, "Starten", "starten")
        if u.veroeffentlicht and not u.offen_andere:
            return G("ruhig", AUS, f"Die Prüfung ist vorbei, und beim Stoppen waren {_alle_eintragungen(u)} geholt.", "Starten", "starten")
        return G("ruhig", AUS, "Die Prüfung des geöffneten Termins ist vorbei." + rest, "Starten", "starten")
    if fehlt_zur_vorbereitung(lage, u):
        return G("offen", f"{AUS}, Vorbereitung noch nicht fertig", "Es fehlt noch: " + ", ".join(noch_offen(lage, u)) + ". Dafür bitte starten."
                 + rest, "Starten", "starten")
    if _technik_offen(lage, u):
        return G("offen", "Fast bereit: Einmal alles ausprobieren", f"{AUS}. „Ausprobieren“ startet sie, prüft jeden Punkt und "
                 "sagt, ob noch etwas fehlt." + rest, "Ausprobieren…", "probe")
    if u.veroeffentlicht is None:
        return G("unklar", "Unklar, ob der Termin in der Web-Version steht", f"{AUS}. Zum Nachsehen bitte starten." + rest, "Starten", "starten")
    if not u.veroeffentlicht or u.geaendert:
        return replace(_fehlt_im_web(u), text=f"{_fehlt_im_web(u).text} {AUS}, das Programm startet sie dafür." + rest)
    return G("bereit", BEREIT, f"Alles ist geprüft, zuletzt am {u.vorbereitet.am}, und der Termin ist veröffentlicht. {AUS}. Am "
             "Prüfungstag hier nur auf „Starten“ klicken, das geht ohne Internet." + rest, "Starten", "starten")


def _reihe(eintraege: list[tuple[str, str, str, bool, str, str]]) -> list[Schritt]:
    """Der erste nicht fertige ist „jetzt“ dran."""
    schritte, jetzt = [], True
    for kennung, titel, text, fertig, knopf, aktion in eintraege:
        schritte.append(Schritt(kennung, titel, text, "fertig" if fertig else "jetzt" if jetzt else "offen", knopf, aktion))
        jetzt = jetzt and fertig
    return schritte


def vorbereitung(lage, u: Umfeld) -> list[Schritt]:
    """Phase 1, einmal zu Hause mit Internet. Nach einem Programm-Update ist der erste Schritt wieder offen."""
    fehlt = fehlt_zur_vorbereitung(lage, u)
    laeuft = lage is not None and lage.zustand == "laeuft"
    da = not any(x.startswith(("Web-Version", "Administrator", "Programm")) for x in fehlt)
    alt, konten = _alt(lage, u), richter_konten(lage, u)
    if alt and konten is None and u.frueher.version:
        konten = u.frueher.richter
    da_web = lage is not None and lage.stand is not None and lage.stand.generation
    freigabe = ("freigeben", "Handys freigeben", "Windows lässt die Handys im WLAN an die Web-Version heran, und nur dort.",
                bool(_freigegeben(lage, u)) if lage is not None else _frueher_frei(u),
                "Freigeben…" if da_web and _anlegbar(lage, u) else "", "freigeben")
    if bestaetigung(lage, u):
        freigabe = (*freigabe[:2], f"Von dir bestätigt am {bestaetigung(lage, u)}. Das Programm selbst kann die Freigabe hier nicht prüfen.", True,
                    "Zurücknehmen" if da_web else "", "freigabe_zuruecknehmen")
    elif da_web and lage.fakten.weiterleitung in ("fremd", "gemischt"):
        # Ohne Knopf: Eine fremde Weiterleitung ändert das Programm nicht. Der allgemeine Text klänge hier wie erledigt.
        freigabe = (*freigabe[:2], "Geht hier nicht: Auf diesem Rechner gibt es schon eine andere Weiterleitung für diesen Port. Bitte die Person "
                    "fragen, die sie eingerichtet hat.", False, "", "freigeben")
    elif da_web and nicht_anlegbar(lage.fakten):
        freigabe = (*freigabe[:2], nicht_anlegbar(lage.fakten), False, "", "freigeben")
    elif da_web and nicht_lesbar(lage.fakten):
        freigabe = (*freigabe[:2], "Ob die Handys freigegeben sind, sagt Windows gerade nicht. Geht die Seite an einem Handy auf, kannst du das selbst "
                    "bestätigen.", False, "Bestätigen…" if laeuft else "", "freigabe_bestaetigen")
    zugaenge = "1 Zugang ist angelegt." if konten == 1 else f"{konten} Zugänge sind angelegt."
    if konten and konten < u.richter_im_termin:
        zugaenge = (f"{'1 Zugang' if konten == 1 else f'{konten} Zugänge'} angelegt, im Termin stehen {u.richter_im_termin} Richter. Am besten bekommt "
                    "jeder einen eigenen.")
    schritte = [
        ("einrichten", "Aktualisieren (etwa 300 MB)", "Konten, Zugänge und Termine bleiben.", False, "", "") if alt else
        ("einrichten", "Web-Version einrichten", f"Laden, installieren und dein Administrator-Konto anlegen, zusammen {GESAMT_LADEN}.", da, "", ""),
        freigabe,
        ("zugaenge", "Zugänge für die Richter anlegen", zugaenge if konten else "Vorhandene Zugänge bleiben beim Aktualisieren." if alt else
         "Öffnet die Seite im Browser. Dort je Richter einen Namen und ein Passwort eintragen, Rolle „Nur Eintragen“.",
         bool(konten), "Zugänge öffnen…" if konten else "Zugänge anlegen…", "zugaenge" if laeuft and lage.admin is not False else ""),
        ("probe", "Alles ausprobieren", "Startet die Web-Version, prüft jeden Punkt und sagt, ob noch etwas fehlt.", u.vorbereitet.probiert and not fehlt,
         "Ausprobieren…" if da else "", "probe"),
    ]
    if not u.pruefungstag and not u.vorbei:  # sonst steht er bei „Am Prüfungstag“
        oben = _noch_einmal(u) if u.geaendert else veroeffentlichen(u)
        fertig = u.veroeffentlicht is True and not u.geaendert
        schritte.append(("veroeffentlichen", TERMIN, "Veröffentlicht." if fertig else
                         "Ob dieser Termin schon in der Web-Version steht, ließ sich gerade nicht prüfen." if u.veroeffentlicht is None else
                         _GEAENDERT + _nummern(u) if u.geaendert else oben.text, fertig, oben.knopf if da and not fertig else "", "veroeffentlichen"))
    return _reihe(schritte)


_GEAENDERT = "Seitdem geändert, bitte noch einmal veröffentlichen."


def pruefungstag(lage, u: Umfeld) -> list[Schritt]:
    """Phase 2."""
    laeuft = lage is not None and (lage.zustand == "laeuft" or _stumm(lage) and bool(u.antwortet))
    veroeffentlicht, alt = u.veroeffentlicht is True, _alt(lage, u)
    geholt = veroeffentlicht and u.vorbei and u.folgetag != "hier" and not u.offen and u.alles_gesehen or _fertig_und_aus(lage, u)
    schritte = [
        # Geht „Starten“ gerade nicht (Port belegt, Podman antwortet nicht), steht der Grund oben, und hier fehlt der Knopf.
        ("starten", "Starten", "Geht erst nach dem Aktualisieren, danach auch ohne Internet." if alt and not laeuft else
         "Erledigt alles Nötige in einem Schritt und zeigt die Adresse für die Richter. Ohne Internet.", laeuft,
         "Starten" if startbar(lage, u) else "", "starten"),
        ("holen", "Ergebnisse der Richter holen", "Übernimmt die Eintragungen in deine Datei, beliebig oft. Haben beide geändert, gilt der Wert der "
         "Richter. Vorher legt das Programm eine Kopie an.", geholt,
         (HOLEN if u.termin else OEFFNEN_UND_HOLEN) if u.veroeffentlicht is not False or u.offen else "", "holen"),
        ("stoppen", "Stoppen", "Erst, wenn alle fertig sind. Es geht nichts verloren.", geholt and not laeuft,
         "Stoppen…" if laeuft and not _stumm(lage) else "", "stoppen"),
    ]
    if u.pruefungstag or u.vorbei or veroeffentlicht:
        schritte.insert(1, ("veroeffentlichen", "Für die Richter veröffentlichen", _GEAENDERT.replace("Seitdem", "Veröffentlicht, aber seitdem") + _nummern(u)
                            if veroeffentlicht and u.geaendert else
                            "Veröffentlicht. Hast du Teilnehmer, Startnummern oder Prüfungen danach geändert, wähle es noch einmal."
                            if veroeffentlicht else "Ob dieser Termin schon in der Web-Version steht, ließ sich gerade nicht prüfen."
                            if u.veroeffentlicht is None else "Lädt eine Kopie des Termins in die Web-Version. Deine Datei bleibt unverändert."
                            + _nummern(u), veroeffentlicht and not u.geaendert, veroeffentlichen(u).knopf
                            if veroeffentlicht or not u.vorbei or u.folgetag == "hier" else "", "veroeffentlichen"))
    return _reihe(schritte)
