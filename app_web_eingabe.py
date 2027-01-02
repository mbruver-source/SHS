"""Seiten der Richter: Teilnehmerliste, Seite je Teilnehmer, Ergebnistabelle, Online-Bewertungsbogen und Sammel-PDF.

Teil der Web-Version; Reihenfolge und Überblick der Module stehen in app_web.py."""

from __future__ import annotations

import io
from collections.abc import Collection

from flask import abort, redirect, render_template, request, send_file, session, url_for
from markupsafe import Markup
from werkzeug.utils import secure_filename

import db
from app_web_regeln import (
    _ABBRUCH_OHNE_GRUND, _BOEGEN_PDF_HINWEISE, _BOGEN_HERKUNFT_TEXT, _BOGEN_KAMMER_FELD, _BOGEN_NOTIZ_FELD,
    _BOGEN_NOTIZ_GELADEN, _BOGEN_POSITION_FELD, _BOGEN_SKIZZE_GELADEN, _DISZIPLIN_KURZ, _DQ_AUSWAHL,
    _DQ_HAEKCHEN_FEHLT_TEXT, _DqFreigabe, _GEZEIGT_FELD, _HAKEN_FELD, _HAKEN_TEXT, _KONFLIKT, _Konflikt, _LISTE_OFFEN,
    _NOTIZ_PASST_NIE, _PAAR_PASST_NIE, _RASTER_BESCHRIFTUNG, _SCHREIBEN, _TERMIN_FELD, _WAHL_SCHLUESSEL,
    _abbruch_auswahl, _abbruch_code, _abbruch_ungueltig_text, _anzahl, _bleibt_offen, _bogen_benutzt,
    _bogen_gespeichert_text, _bogen_sicht, _bogen_ziel, _bogen_zusammenfassung, _disziplin_text_werte, _disziplinen_von,
    _dk_teilbewertung, _einst_offen, _einzelseite_status_lesen, _einzelseite_status_text, _extern_gesperrt, _feld_roh,
    _feld_zu_text, _geladene_werte_aus_formular, _gesammelt_speichern, _gespeichert_text, _konflikt_erlaeuterungen,
    _listen_suche, _listen_zeilen, _naechste_disziplin, _naechster_offener, _naechster_start, _naechster_teilnehmer,
    _naechster_zusatz, _notiz_kurz, _notiz_text, _offene_fuer_rueckfrage, _offener_status, _paar_lesen,
    _pruefe_und_parse_formular, _punkte_gesperrt, _punkte_normal, _skizze_beschreiben, _skizze_geladen,
    _skizze_gespeichert, _skizze_text_fuer_formular, _sprungmarken, _starts_der_disziplin, _status_aktuell_text,
    _status_einheiten, _status_fehler, _status_neu, _status_passt_nie, _status_tupel, _tabelle_pruefen,
    _tabellen_fehlerfeld, _tabellen_fehlermeldung, _tabellen_konfliktmeldung, _tabellen_stand, _tabellen_teilnehmer,
    _tabellenzeile, _wert_entscheiden, _zaehlstand, _zeilen_aus_ergebnis, _zeilen_aus_formular, _zeilen_der_wahl,
    _zeilen_ids_aus_formular, _zeilen_zur_suche, _zuletzt_texte,
)
from app_web_basis import _login_erforderlich, app
from app_web_ablauf import (
    _OFFENE_DAVOR_SCHLUESSEL, _aenderung_merken, _disziplinwahl, _dq_folgen_merken, _dq_speichern,
    _letzter_start_hinweis, _mit_auch_dq_hinweis, _nur_anzeigen_text, _punkte_schreiben, _start_verweis,
    _status_einheiten_schreiben, _tabelle_schreiben, _tabellen_filter, _termin_erforderlich, _wieder_offen,
    _zeile_offene_texte, _zeile_wieder_offen, _zuletzt_geaendert_text,
)


@app.route("/disziplinwahl", methods=["POST"])
@_login_erforderlich
def disziplin_waehlen():
    """Merkt die Disziplinwahl (Feld `disziplinen`: die ganze neue Wahl mit Komma getrennt, leer = alle zeigen) und führt
    zurück zur Liste mit derselben Suche. Unbekannte Werte zählen nicht; bleibt nichts übrig, ändert sich nichts. Ohne
    _termin_erforderlich, weil es keine Eingaben zu retten gibt: Die Seite eines anderen Termins ändert nichts."""
    if request.form.get(_TERMIN_FELD, "") != (session.get("schema_name") or ""):
        return redirect(url_for("teilnehmerliste", termin="gewechselt"))
    roh = request.form.get("disziplinen")
    genannt = (roh or "").split(",")
    gewaehlt = [d for d in db.ALLE_DISZIPLINEN if d in genannt]
    if gewaehlt:
        session[_WAHL_SCHLUESSEL] = {"termin": session.get("schema_name"), "disziplinen": gewaehlt}
    elif roh == "":
        session.pop(_WAHL_SCHLUESSEL, None)
    return redirect(url_for("teilnehmerliste", q=_listen_suche(request.form) or None,
                            offen=1 if request.form.get("offen") == "1" else None))


@app.route("/teilnehmer")
@_termin_erforderlich
def teilnehmerliste(conn):
    veranstaltung = db.get_veranstaltung(conn)
    alle_zeilen = _listen_zeilen(conn)
    angebot, gewaehlt = _disziplinwahl(alle_zeilen)
    zeilen = _zeilen_der_wahl(alle_zeilen, gewaehlt)
    stand = _zaehlstand(zeilen)
    gespeichert = request.args.get("gespeichert", "")
    naechster = _naechster_offener(
        alle_zeilen, int(gespeichert) if gespeichert.isascii() and gespeichert.isdigit() and len(gespeichert) <= 9 else None,
        gewaehlt)
    meldung = _meldung_nach_einzelseite(conn)
    if meldung:
        meldung += _letzter_start_hinweis()
    meldung = _mit_auch_dq_hinweis(conn, meldung)
    suche = _listen_suche(request.args)
    zeilen = _zeilen_zur_suche(zeilen, suche)
    nur_offene = request.args.get("offen") == "1"  # W19: Filter „nur offene“
    if nur_offene:
        zeilen = [z for z in zeilen if z["status"]["art"] in _LISTE_OFFEN]
    # Treffer, die nur wegen der Disziplinwahl nicht dastehen (mit demselben Filter „Nur offene“).
    verdeckt = 0
    if suche and gewaehlt:
        treffer = [z for z in _zeilen_zur_suche(alle_zeilen, suche)
                   if not nur_offene or z["status"]["art"] in _LISTE_OFFEN]
        verdeckt = len({z["teilnehmer"]["id"] for z in treffer} - {z["teilnehmer"]["id"] for z in zeilen})
    # W25: „Termin wechseln“ bei nur einem Termin (termin_waehlen leitet dann mit ?termin=einzig hierher).
    hinweis = {"einzig": "Es ist nur ein Termin veröffentlicht.",
               "gewechselt": "Die Seite gehörte zu einem anderen Termin. Bitte tippe hier noch einmal an, was du richtest.",
               }.get(request.args.get("termin", ""))
    # Jeder Knopf schickt die ganze neue Wahl mit: Doppeltes Antippen oder eine ältere Seite kehrt nichts um.
    knoepfe = [{"text": _DISZIPLIN_KURZ[d], "gewaehlt": d in gewaehlt,
                "wert": ",".join(x for x in angebot if (x in gewaehlt) != (x == d))} for d in angebot]
    return render_template("teilnehmerliste.html", veranstaltung=veranstaltung, zeilen=zeilen,
                           suche=suche, nur_offene=nur_offene, stand=stand, meldung=meldung,
                           hinweis=hinweis, naechster=naechster, gewaehlt=gewaehlt, verdeckt=verdeckt,
                           wahl_knoepfe=knoepfe if len(angebot) > 1 else [], gesamt=len(alle_zeilen),
                           alle_disziplinen=db.ALLE_DISZIPLINEN, kurznamen=_DISZIPLIN_KURZ)


def _meldung_nach_einzelseite(conn) -> str | None:
    """Bestätigung in der Teilnehmerliste nach dem Speichern auf der Einzelseite (UX-Test Web
    19.11.2026, B2: vorher kam man ohne jede Rückmeldung zurück zur Liste). Die Einzelseite leitet
    mit ?gespeichert=<id>&aenderung=0|1 hierher; unbekannte oder ungültige Werte zeigen nichts."""
    wert = request.args.get("gespeichert", "")
    if not (wert.isascii() and wert.isdigit()) or len(wert) > 9:  # riesige Zahlen: OverflowError in SQLite
        return None
    teilnehmer = db.get_teilnehmer(conn, int(wert))
    if teilnehmer is None or teilnehmer.get("keine_teilnahme"):
        return None
    # W21 (UX-Test Web 12/2026): mit Start-Nr., wie nach „Speichern, nächster Start“ im Bogen.
    nummer = f"Start-Nr. {teilnehmer['startnummer']}, " if teilnehmer.get("startnummer") else ""
    name = f"{nummer}{teilnehmer['nachname']}, {teilnehmer['vorname']}"
    if request.args.get("aenderung") == "0":
        return f"Keine Änderungen zu speichern ({name})."
    return f"Gespeichert: {name}."


def _einzelseite_speichern(conn, teilnehmer_id: int, form, status_einheit: dict, werte: dict,
                           geladene_werte: dict, aktuell_ergebnis: dict, freigabe: _DqFreigabe) -> tuple[bool, _Konflikt]:
    """Schreibt die geprüften Eingaben der Einzelseite; liefert (etwas geschrieben, was offen blieb).

    Punkte je Disziplin (QS-Fund 21.09.): Bei einem Dreikampf wurden früher IMMER alle drei
    Disziplinen aus dem beim Laden sichtbaren Stand gespeichert - bearbeiteten zwei Richter
    gleichzeitig verschiedene Disziplinen desselben Hundes, überschrieb der später speichernde die
    Eintragung des anderen still. Deshalb je Disziplin: abgeschickter Wert == geladener (versteckter
    geladen_*-)Wert → diese Disziplin wurde nicht bearbeitet, nichts schreiben. Hat jemand anderes eine bearbeitete
    Disziplin inzwischen geändert, wird sie nicht überschrieben, sondern als Konflikt gemeldet (C7, Marco 24.12.2026).

    Status (seit 19.11.2026, UX-Test Web D1): mit denselben Hilfen wie die Tabelle
    (_status_einheiten_schreiben, _extern_gesperrt); `status_einheit` ist {ID: (neu, geladen)} oder leer,
    `aktuell_ergebnis` die aktuelle Ergebniszeile, `freigabe` siehe _dq_bestaetigen. Hat
    jemand anderes die Zeile inzwischen gesperrt, werden Punkte aus dem alten Stand nicht geschrieben, sondern als Konflikt gemeldet."""
    geschrieben = extern_gesperrt = ohne_sperre = dq_gewaehlt = False
    status = _Konflikt([], {})
    if status_einheit:
        neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
        status_neu, status_geladen = status_einheit[teilnehmer_id]
        dq_gewaehlt = status_neu[0]
        geschriebene, konflikte, plan = _status_einheiten_schreiben(
            conn, status_einheit, {teilnehmer_id: aktuell_ergebnis}, freigabe)
        _dq_folgen_merken(plan)
        geschrieben = teilnehmer_id in geschriebene
        status_aktuell = _status_tupel(aktuell_ergebnis)
        if konflikte:
            status = _offener_status(status_neu, status_geladen, status_aktuell, neue_po)._replace(
                texte=list(konflikte.values()))
        extern_gesperrt = _extern_gesperrt(status_geladen, status_aktuell, neue_po)
        ohne_sperre = _punkte_gesperrt(*status_neu, neue_po=neue_po) and not _punkte_gesperrt(
            *_status_tupel(db.get_ergebnis(conn, teilnehmer_id) or {}), neue_po=neue_po)
    punkte_geschrieben, punkte = _punkte_schreiben(
        conn, teilnehmer_id, form, werte, geladene_werte, lambda: db.get_ergebnis(conn, teilnehmer_id) or {}, dq_gewaehlt,
        extern_gesperrt=extern_gesperrt, ohne_sperre=ohne_sperre)
    return geschrieben or punkte_geschrieben, status._replace(
        texte=status.texte + punkte.texte, offen={**status.offen, **punkte.offen})


@app.route("/teilnehmer/<int:teilnehmer_id>", methods=["GET", "POST"])
@_termin_erforderlich
def ergebnis_erfassen(conn, teilnehmer_id):
    """GET zeigt die Erfassungsseite (vorbelegt mit dem aktuellen DB-Stand), POST prüft und
    speichert (_einzelseite_speichern). Die Seite trägt je Disziplin versteckte "geladen_*"-Felder
    und geladen_status mit dem beim GET sichtbaren Stand (siehe _zeilen_aus_ergebnis/
    templates/ergebnis_erfassen.html) - Grundlage für den Lost-Update-Schutz. Bei Eingabefehlern
    zeigt die Seite die abgeschickten Werte, bei Konflikten den Hinweis, die nicht gespeicherten Eingaben und
    sonst den aktuellen Stand."""
    teilnehmer = db.get_teilnehmer(conn, teilnehmer_id)
    if teilnehmer is None or teilnehmer.get("keine_teilnahme"):
        abort(404)
    disziplinen = db.disziplinen_von(teilnehmer)

    fehler = None
    konflikt = None
    meldung = None
    status_formular = None  # abgeschickter Status (dq, abbruch, geladen) bei Neuaufbau, sonst None
    offen: dict[str, tuple] = {}  # nicht gespeicherte Eingaben nach einem Konflikt, siehe _Konflikt
    erlaeuterungen: list[str] = []
    if request.method == "POST":
        form = request.form
        # UX-Test Web 19.11.2026 (D1, B18 überholt): Disqualifiziert und Abbruch auch hier. Ein
        # Formular ohne das versteckte Feld geladen_status (ältere Seite, Skript) lässt den Status
        # unberührt.
        status = _einzelseite_status_lesen(form)
        if status is not None:
            fehler = _status_fehler(status["dq"], status["abbruch"], status["dq_grund"], status["geladen"],
                                    db.neue_po_gilt_fuer_veranstaltung(conn))
        geladene_werte = _geladene_werte_aus_formular(form, disziplinen)
        werte = {}
        if fehler is None:  # auch bei „Disqualifiziert“: gespeichert, aber nicht gewertet (Marco 23.12.2026)
            werte, fehler = _pruefe_und_parse_formular(form, disziplinen, geladene_werte,
                                                       abbruch=bool(status and status["abbruch"]))
        status_einheit = {} if status is None else {
            teilnehmer_id: (_status_neu(status["dq"], status["abbruch"], status["dq_grund"]), status["geladen"])}
        nur_anzeigen = _nur_anzeigen_text()

        def wieder_offen(ergebnis: dict, auch_neue: bool = False) -> _Konflikt:
            schon_offen = [d for d in disziplinen if _paar_lesen(_feld_roh(form, f"{_GEZEIGT_FELD}{d}"))]
            return _wieder_offen(
                conn, teilnehmer_id, {d: _disziplin_text_werte(form, d) for d in disziplinen}, geladene_werte,
                status_einheit.get(teilnehmer_id),
                schon_offen + ([db.BEREICH_STATUS] if status and status["gezeigt"] else []), ergebnis,
                db.neue_po_gilt_fuer_veranstaltung(conn), auch_neue=auch_neue)

        def offene_texte(stand: dict[int, dict], _folgen: Collection[int]) -> list[str]:
            ergebnis = stand.get(teilnehmer_id) or {}
            offene = wieder_offen(ergebnis, auch_neue=True)
            ersetzt = [d for d in offene.offen if (status["geladen"] if d == db.BEREICH_STATUS else geladene_werte[d])
                       == offene.offen[d]]
            return _offene_fuer_rueckfrage(teilnehmer, offene, ersetzt, "bleibt, deine Eingabe wird nicht gespeichert")

        if fehler is None and nur_anzeigen is None:
            seite, gespeichert = _dq_speichern(
                conn, status_einheit, url_for("ergebnis_erfassen", teilnehmer_id=teilnehmer_id),
                lambda stand, freigabe: _einzelseite_speichern(
                    conn, teilnehmer_id, form, status_einheit, werte, geladene_werte,
                    stand.get(teilnehmer_id) or {}, freigabe), offene_texte)
            if seite is not None:
                return seite
            geschrieben, offen_geblieben = gespeichert
            wieder = False
            if not offen_geblieben.texte:
                # UX-Test Web 19.11.2026 (A1): „Bewertungsbogen … öffnen“ speichert zuerst die
                # Eingaben dieser Seite (sonst gingen sie verloren) und öffnet dann den Bogen.
                bogen = form.get("bogen")
                if bogen in disziplinen:
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=bogen,
                                            von="teilnehmer"))
                return redirect(url_for("teilnehmerliste", gespeichert=teilnehmer_id, aenderung=int(geschrieben)))
            # Konflikt: Nicht gespeicherte Eingaben bleiben stehen, alles andere zeigt den aktuellen Stand.
            konflikt = offen_geblieben.texte
            if geschrieben:
                meldung = "Die übrigen Eingaben wurden gespeichert."
            meldung = _mit_auch_dq_hinweis(conn, meldung)
            zeilen = _zeilen_aus_ergebnis(db.get_ergebnis(conn, teilnehmer_id) or {}, disziplinen)
            if db.BEREICH_STATUS in offen_geblieben.offen:
                dq_neu, abbruch_neu, grund_neu = status_einheit[teilnehmer_id][0]
                status_formular = {**status, "dq": dq_neu, "abbruch": abbruch_neu, "dq_grund": grund_neu}
        else:
            # Fehlerfall oder nur anzeigen (z. B. „Abbrechen“ auf der Bestätigungsseite): Seite mit den gerade abgeschickten
            # (nicht den gespeicherten) Werten neu aufbauen, siehe _zeilen_aus_formular.
            offen_geblieben = wieder_offen(db.get_ergebnis(conn, teilnehmer_id) or {})
            konflikt = ([] if fehler else [nur_anzeigen]) + offen_geblieben.texte
            zeilen = _zeilen_aus_formular(form, disziplinen)
            status_formular, wieder = status, True
        offen = offen_geblieben.offen
        erlaeuterungen = _konflikt_erlaeuterungen(offen_geblieben, _BOGEN_HERKUNFT_TEXT["liste"])
        for zeile in zeilen:
            disziplin = zeile["disziplin"]
            if disziplin in offen:
                zeile["suche"], zeile["anzeige"] = _disziplin_text_werte(form, disziplin)
                zeile["geladen_suche"], zeile["geladen_anzeige"] = (
                    _feld_zu_text(form, f"geladen_{art}_{disziplin}") for art in ("suche", "anzeige"))
                zeile["gezeigt"] = ",".join(offen[disziplin])
            elif wieder and _einst_offen(_punkte_normal((zeile["suche"], zeile["anzeige"])),
                                         _paar_lesen(_feld_roh(form, f"{_GEZEIGT_FELD}{disziplin}"))):
                zeile["geladen_suche"], zeile["geladen_anzeige"] = (
                    _feld_zu_text(form, f"geladen_{art}_{disziplin}") for art in ("suche", "anzeige"))
                zeile["gezeigt"] = ",".join(_PAAR_PASST_NIE)
        if status_formular is not None:
            gezeigt = status["gezeigt"] if offen_geblieben.dq_bleibt else offen.get(db.BEREICH_STATUS)
            if db.BEREICH_STATUS in offen and not status_formular["dq"] and fehler != _DQ_HAEKCHEN_FEHLT_TEXT:
                status_formular = {**status_formular, "dq_grund": ""}  # wie in _tabellenzeile
            if db.BEREICH_STATUS not in offen and _einst_offen(
                    _status_neu(status["dq"], status["abbruch"], status["dq_grund"]), status["gezeigt"]):
                status_formular = {**status, "dq_grund": status["dq_grund"] if status["dq"] else ""}
                gezeigt = _status_passt_nie(status["abbruch"])
            elif db.BEREICH_STATUS not in offen and status["geladen"] is not None:
                status_formular = {**status, "geladen_roh": _einzelseite_status_text(*status["geladen"])}
            status_formular["gezeigt"] = gezeigt and _einzelseite_status_text(*gezeigt)
    else:
        zeilen = _zeilen_aus_ergebnis(db.get_ergebnis(conn, teilnehmer_id) or {}, disziplinen)
        # Rückweg aus dem Bewertungsbogen („Speichern und zurück zur Seite des Teilnehmers“, Marco nach
        # der QS in U13): Bestätigung wie in Liste und Tabelle; andere Werte zeigen nichts.
        meldung = {"1": "Bewertungsbogen gespeichert.",
                   "0": "Keine Änderungen im Bewertungsbogen zu speichern."}.get(request.args.get("gespeichert", ""))
        if meldung:
            meldung += _letzter_start_hinweis()
        meldung = _mit_auch_dq_hinweis(conn, meldung)

    ergebnis = db.get_ergebnis(conn, teilnehmer_id) or {}
    gespeicherter_abbruch = _abbruch_code(ergebnis)
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
    if status_formular is not None:
        dq, abbruch, dq_grund = status_formular["dq"], status_formular["abbruch"], status_formular["dq_grund"]
        geladen_status = status_formular["geladen_roh"]
    else:
        dq, abbruch, dq_grund = _status_tupel(ergebnis)
        geladen_status = _einzelseite_status_text(dq, abbruch, dq_grund)
    # Nur nach dem Speichern (Rückweg vom Bogen): Weg zum nächsten offenen Start, aber nicht zu diesem selbst.
    naechster = None
    if meldung and request.method == "GET":
        listen_zeilen = _listen_zeilen(conn)
        naechster = _naechster_offener(listen_zeilen, teilnehmer_id, _disziplinwahl(listen_zeilen)[1])
        if naechster and naechster["id"] == teilnehmer_id:
            naechster = None

    return render_template(
        "ergebnis_erfassen.html",
        # Kopfbalken mit Verein, Datum und Ort wie in der Teilnehmerliste (Erscheinungsbild
        # „Beagle“, Marco 01.11.2026) - die Seite, auf der die Richter am Tablet arbeiten.
        veranstaltung=db.get_veranstaltung(conn),
        teilnehmer=teilnehmer,
        label=db.leistungsklasse_label(teilnehmer),
        zeilen=zeilen,
        fehler=fehler,
        konflikt=konflikt,
        erlaeuterungen=erlaeuterungen,
        fehlerfeld=_tabellen_fehlerfeld(fehler, {z["disziplin"]: (z["suche"], z["anzeige"]) for z in zeilen}),
        meldung=meldung,
        naechster=naechster,
        dq=dq,
        abbruch=abbruch,
        dq_grund=dq_grund,
        dq_gruende=_DQ_AUSWAHL,
        neue_po=neue_po,
        geladen_status=geladen_status,
        gezeigt_status=status_formular and status_formular["gezeigt"],
        abbruch_gruende=_abbruch_auswahl(neue_po, abbruch, gespeicherter_abbruch),
        # „ohne Grund“ gibt es nur als Altdatum und wird nur dann angeboten (wie in der Tabelle).
        abbruch_ohne_grund=_ABBRUCH_OHNE_GRUND in (abbruch, gespeicherter_abbruch),
        gesperrt=_punkte_gesperrt(dq, abbruch, neue_po=neue_po),
        offen=offen,
        status_offen=db.BEREICH_STATUS in offen,
        # Nach einem Fehler oder mit nicht gespeicherten Punkten sind die Felder trotz Sperre offen.
        punkte_offen=fehler is not None or any(d in offen for d in disziplinen),
        stand_text=_tabellen_stand(teilnehmer, ergebnis),
        status_aktuell=_status_aktuell_text(ergebnis),
        suche_max=db.SUCHE_MAX,
        anzeige_max=db.ANZEIGE_MAX,
    )


@app.route("/ergebnisse", methods=["GET", "POST"])
@_termin_erforderlich
def ergebnistabelle(conn):
    """GET zeigt die Ergebnistabelle (Filter per Adresse: lk, nr, q), POST speichert sie (siehe
    Abschnittskommentar oben für die Regeln)."""
    filter_ = _tabellen_filter()
    alle_lk = db.alle_leistungsklassen(conn)
    if filter_["lk"] not in alle_lk:
        filter_["lk"] = ""
    meldung = None
    meldung_warnung = False
    hinweis = None
    fehlermeldung = None
    fehler_je_id: dict[int, str] = {}
    konflikte: dict[int, _Konflikt] = {}
    formular = None
    ids: list[int] = []
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)

    if request.method == "POST":
        # Maßgeblich sind alle teilnehmenden Teilnehmer dieses Termins, nicht nur die sichtbaren:
        # eine abgeschickte ID, die es hier nicht (mehr) gibt, wird ignoriert.
        teilnehmer_je_id = {t["id"]: t for t in db.list_teilnehmer(conn, nur_teilnehmende=True)}
        abgeschickt = _zeilen_ids_aus_formular(request.form)
        ids = [tid for tid in abgeschickt if tid in teilnehmer_je_id]
        ignoriert = len(abgeschickt) - len(ids)
        plaene, fehler_je_id = _tabelle_pruefen(request.form, ids, teilnehmer_je_id, neue_po, mit_haken=True)
        nur_anzeigen = _nur_anzeigen_text()
        if fehler_je_id:
            # Der Text mit den Sprungmarken zu den Fehlerzeilen (W2) entsteht unten, wenn die Reihenfolge der
            # sichtbaren Zeilen feststeht.
            formular = request.form
        elif nur_anzeigen is not None:
            formular = request.form
            hinweis = nur_anzeigen
        else:
            seite, geschrieben = _dq_speichern(
                conn, _status_einheiten(plaene),
                url_for("ergebnistabelle", _anchor="meldung", **{k: v for k, v in filter_.items() if v}),
                lambda stand, freigabe: _tabelle_schreiben(conn, plaene, stand, freigabe, mit_haken=True),
                lambda stand, folgen: [text for tid in ids for text in _zeile_offene_texte(
                    conn, teilnehmer_je_id[tid], request.form, stand.get(tid) or {}, neue_po, mit_haken=True, folge=tid in folgen)],
                gesammelt=_gesammelt_speichern(plaene))
            if seite is not None:
                return seite
            gespeichert, konflikte = geschrieben
            if not konflikte and not ignoriert:
                # UX-Test Web 19.11.2026 (C3): „Bogen“ ist ein Absendeknopf dieses Formulars - erst
                # speichern, dann den Bogen öffnen (vorher gingen nicht gespeicherte Eingaben verloren).
                bogen = _bogen_ziel(request.form.get("bogen"), teilnehmer_je_id)
                if bogen is not None:
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=bogen[0], disziplin=bogen[1],
                                            **{k: v for k, v in filter_.items() if v}))
                # UX-Test Web 25.12.2026: zurück an die letzte geänderte Zeile statt an den Anfang der Tabelle; ohne
                # Änderung behält der Browser den Anker #meldung des Formulars.
                letzte = [tid for tid in ids if tid in gespeichert][-1:]
                return redirect(url_for("ergebnistabelle", gespeichert=len(gespeichert),
                                        _anchor=f"zeile-{letzte[0]}" if letzte else None,
                                        **{k: v for k, v in filter_.items() if v}))
            # Funktionstest 12/2026 (B4): statt „Gespeichert: 0 Teilnehmer.“ - mit Konflikten wurde
            # durchaus etwas geändert, nur nicht gespeichert.
            if gespeichert:
                teile = [_gespeichert_text(len(gespeichert))]
            else:
                teile = ["Nichts gespeichert." if konflikte else "Keine Änderungen zu speichern."]
                meldung_warnung = bool(konflikte)  # W5: gelb statt grün, wenn wirklich nichts gespeichert wurde
            if ignoriert:
                teile.append(f"{_anzahl(ignoriert, 'Zeile', 'Zeilen')} gehören nicht (mehr) zu diesem Termin und wurden ignoriert.")
            meldung = " ".join(teile)
    else:
        try:
            anzahl = int(request.args.get("gespeichert", ""))
        except ValueError:
            anzahl = None
        if anzahl is not None and 0 <= anzahl <= 100000:
            meldung = (_gespeichert_text(anzahl) if anzahl else "Keine Änderungen zu speichern.") \
                + _letzter_start_hinweis()
        # Rückmeldung von /ergebnisse/boegen.pdf: nur feste Texte zu festen Codes, nie Text aus der Adresse.
        boegen_hinweis = _BOEGEN_PDF_HINWEISE.get(request.args.get("boegen", ""))
        if boegen_hinweis is not None:
            # „keine benutzten Bögen“ ist nur ein Hinweis (neutral), nur ein echter Fehler wird rot gezeigt.
            if request.args.get("boegen") == "keine":
                hinweis = boegen_hinweis
            else:
                fehlermeldung = boegen_hinweis
    meldung = _mit_auch_dq_hinweis(conn, meldung)

    ergebnis_je_id = db.ergebnisse_je_teilnehmer(conn)
    if formular is not None:  # nur wieder angezeigt: Offene Konflikte bleiben offen
        for tid in ids:
            konflikt = _zeile_wieder_offen(conn, teilnehmer_je_id[tid], formular, ergebnis_je_id.get(tid) or {}, neue_po,
                                           mit_haken=True)
            if konflikt.offen:
                konflikte[tid] = konflikt
    # UX-Test Web 19.11.2026 (B6): nur Admins sehen, welches Konto wann zuletzt eingetragen hat.
    aenderungen = db.aenderungen_lesen(conn) if session.get("ist_admin") else {}
    sichtbare = _tabellen_teilnehmer(conn, filter_)
    # Zeilen mit nicht gespeicherten Eingaben bleiben da, auch wenn der Start inzwischen nicht mehr zum Filter passt.
    schon_sichtbar = {t["id"] for t in sichtbare}
    sichtbare += [teilnehmer_je_id[tid] for tid in ids if (formular is not None or tid in konflikte)
                  and tid not in schon_sichtbar]
    zeilen = []
    for t in sichtbare:
        wieder = formular is not None and f"geladen_{t['id']}" in formular
        konflikt = konflikte.get(t["id"])
        zeilen.append(_tabellenzeile(
            t, ergebnis_je_id.get(t["id"]) or {}, request.form if konflikt or wieder else None,
            fehler=fehler_je_id.get(t["id"]), konflikt=konflikt and [
                *konflikt.texte, *filter(None, (_abbruch_ungueltig_text(konflikt, "Haken setzen und speichern"),))],
            offen=konflikt, wieder=wieder, neue_po=neue_po, mit_haken=True,
        ))
        zeilen[-1]["zuletzt"], zeilen[-1]["zuletzt_einzeln"] = _zuletzt_texte(aenderungen.get(t["id"]))
        # Der Knopf „Bogen“ je aktiver Disziplin ist seit UX-Test Web 19.11.2026 (C3) ein Absendeknopf
        # (siehe _bogen_ziel); der Filter hängt an der Adresse des Speicher-Formulars.
    if konflikte:  # wie bei Fehlern: Sprungmarken zu den gelben Zeilen
        weiter = Markup("")
        kopf = Markup("{}{}{}").format(
            _tabellen_konfliktmeldung(konflikte), " Der Bewertungsbogen wurde deshalb nicht geöffnet - bitte erst prüfen."
            if request.form.get("bogen") and formular is None else "", _sprungmarken(konflikte, sichtbare, "zeile"))
        if any(k.offen for k in konflikte.values()):
            weiter = Markup(
                '<p class="weiter">Deine nicht gespeicherten Eingaben stehen noch in den markierten Feldern. Haken „{}“ '
                'setzen und speichern ersetzt den aktuellen Stand; ohne Haken bleibt er. Eingaben verwerfen: '
                '<a href="{}">Tabelle neu öffnen</a>.</p>').format(
                    _HAKEN_TEXT, url_for("ergebnistabelle", **{k: v for k, v in filter_.items() if v}))
        fehlermeldung = kopf + weiter
    if fehler_je_id:
        fehlermeldung = _tabellen_fehlermeldung(fehler_je_id, sichtbare)
        if konflikte:
            fehlermeldung += Markup('<p class="weiter">{}</p>').format(kopf) + weiter
    if formular is not None and any(
            z["haken"] and not z["haken_gesetzt"] and f"{_HAKEN_FELD}{z['id']}" in request.form for z in zeilen):
        neu_setzen = f" Den Haken „{_HAKEN_TEXT}“ bitte neu setzen."
        if fehler_je_id:
            fehlermeldung += neu_setzen
        else:
            hinweis = f"{hinweis or ''}{neu_setzen}".strip()

    return render_template(
        "ergebnis_tabelle.html",
        veranstaltung=db.get_veranstaltung(conn),
        zeilen=zeilen,
        disziplinen=list(db.ALLE_DISZIPLINEN),
        filter=filter_,
        alle_lk=alle_lk,
        dq_gruende=_DQ_AUSWAHL,
        neue_po=neue_po,
        suche_max=db.SUCHE_MAX,
        anzeige_max=db.ANZEIGE_MAX,
        meldung=meldung,
        meldung_warnung=meldung_warnung,
        hinweis=hinweis,
        fehlermeldung=fehlermeldung,
        ist_konflikt=bool(konflikte) and not fehler_je_id,
        offene_zeilen=[z["id"] for z in zeilen if z["haken"]],
        speichern_url=url_for("ergebnistabelle", **{k: v for k, v in filter_.items() if v}),
        boegen_pdf_url=url_for("ergebnis_boegen_pdf", **{k: v for k, v in filter_.items() if v}),
    )


@app.route("/ergebnisse/boegen.pdf")
@_termin_erforderlich
def ergebnis_boegen_pdf(conn):
    """Sammel-PDF der benutzten Bewertungsbögen (siehe Abschnittskommentar oben). Ohne passende
    Teilnehmer und bei einem Fehler beim Erzeugen geht es mit einem festen Hinweis zurück zur
    Tabelle (kein 500, nichts Internes)."""
    filter_ = _tabellen_filter()
    if filter_["lk"] not in db.alle_leistungsklassen(conn):
        filter_["lk"] = ""  # wie die Tabelle: ein unbekannter Filterwert zeigt dort (und hier) alle
    zurueck = {k: v for k, v in filter_.items() if v}
    ergebnis_je_id = db.ergebnisse_je_teilnehmer(conn)
    ids = {t["id"] for t in _tabellen_teilnehmer(conn, filter_) if _bogen_benutzt(ergebnis_je_id.get(t["id"]))}
    if not ids:
        return redirect(url_for("ergebnistabelle", boegen="keine", **zurueck))
    try:
        import pdf_export  # erst hier: braucht reportlab (siehe oben)
        puffer = io.BytesIO()
        # UX-Test Web 19.11.2026 (G1): beim Dreikampf nur die Blätter benutzter Disziplinen
        pdf_export.erstelle_alle_bewertungsboegen_pdf(conn, puffer, teilnehmer_ids=ids, nur_benutzte_disziplinen=True)
        daten = puffer.getvalue()
        veranstaltung = db.get_veranstaltung(conn) or {}
    except Exception:  # noqa: BLE001 - jeder Fehler (auch fehlendes reportlab) -> feste Meldung
        app.logger.exception("Sammel-PDF der Bewertungsbögen konnte nicht erstellt werden")
        return redirect(url_for("ergebnistabelle", boegen="fehler", **zurueck))
    name = secure_filename(f"Bewertungsboegen_{veranstaltung.get('verein') or ''}_{veranstaltung.get('datum') or ''}")
    name = (name.strip("._") or "Bewertungsboegen") + ".pdf"
    antwort = send_file(io.BytesIO(daten), mimetype="application/pdf", as_attachment=True, download_name=name)
    # send_file setzt selbst Cache-Control (no-cache); der globale Header greift nur per setdefault.
    antwort.headers["Cache-Control"] = "no-store"
    return antwort


def _weitere_dq_starts(conn, teilnehmer_id: int, disziplin: str) -> list[Markup]:
    """W13 (UX-Test Web 12/2026, Marco: beim Anzeigen ermitteln, kein neues Feld): die weiteren teilnehmenden
    Starts, für die die Disqualifikation dieses Starts auch gilt (db.gemeinsam_disqualifiziert), als Links zu
    ihrem Bogen. Welcher Start sie ausgelöst hat, ist nicht gespeichert - der Hinweis steht bei allen."""
    starts = (db.get_teilnehmer(conn, tid) for tid in db.gemeinsam_disqualifiziert(conn, teilnehmer_id))
    return [_start_verweis(t, disziplin) for t in starts if t is not None and not t.get("keine_teilnahme")]


def _bogen_notiz_schreiben(conn, teilnehmer_id: int, disziplin: str, neu: str, geladen_roh: str | None,
                           ergebnis: dict) -> tuple[bool, str | None]:
    """Speichert die Notiz, wenn sie verändert wurde und niemand sie inzwischen anders geändert
    hat (gleiche Regel wie _einheit_entscheiden). Liefert (geschrieben, Konflikttext)."""
    aktuell = _notiz_text(ergebnis.get(db.NOTIZ_SPALTEN[disziplin]))
    geladen = None if geladen_roh is None else _notiz_text(geladen_roh)
    entscheidung = _wert_entscheiden(neu, geladen, aktuell)
    if entscheidung == _SCHREIBEN:
        try:
            db.setze_notiz(conn, teilnehmer_id, disziplin, neu)
        except ValueError as fehler:
            return False, f"Die Notiz wurde nicht gespeichert: {fehler}"
        _aenderung_merken(conn, teilnehmer_id, disziplin)
        return True, None
    if entscheidung == _KONFLIKT:
        return False, (f"Die Notiz wurde inzwischen von jemand anderem geändert (aktuell: {_notiz_kurz(aktuell)}) - deine Notiz wurde "
                       "nicht gespeichert." + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
    return False, None


def _bogen_skizze_schreiben(conn, teilnehmer_id: int, disziplin: str, neu: tuple, geladen: tuple | None,
                            ergebnis: dict) -> tuple[bool, str | None]:
    """Speichert die Skizzen-Angabe wie _bogen_notiz_schreiben (gleiche Lost-Update-Regel)."""
    entscheidung = _wert_entscheiden(neu, geladen, _skizze_gespeichert(ergebnis, disziplin))
    if entscheidung == _SCHREIBEN:
        try:
            db.setze_skizze(conn, teilnehmer_id, disziplin, *neu)
        except ValueError as fehler:
            return False, (f"Die Position des Gegenstands ({_skizze_beschreiben(disziplin, neu)}) wurde nicht "
                           f"gespeichert: {fehler}")
        _aenderung_merken(conn, teilnehmer_id, disziplin)
        return True, None
    if entscheidung == _KONFLIKT:
        jetzt = _skizze_beschreiben(disziplin, _skizze_gespeichert(ergebnis, disziplin))
        return False, (f"Die Position des Gegenstands wurde inzwischen von jemand anderem geändert (aktuell: {jetzt}) - deine "
                       f"Angabe ({_skizze_beschreiben(disziplin, neu)}) wurde nicht gespeichert." + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
    return False, None


def _bogen_ruecksprung(von: str | None, teilnehmer_id: int, filter_: dict,
                       geschrieben: bool | None = None, letzter: bool = False) -> str:
    """Ziel von „Speichern und zurück …“ (mit `geschrieben` für die Bestätigung dort) bzw. von
    „Abbrechen / Zurück“ (geschrieben None): Teilnehmerliste, Seite des Teilnehmers oder die Zeile
    in der Tabelle (nur dort mit den Tabellenfiltern). `letzter` hängt ?letzter=1 an: „Speichern,
    nächster Start“ beim letzten Start der Disziplin (Hinweis dort, _letzter_start_hinweis)."""
    zusatz = {"letzter": 1} if letzter else {}
    if von == "liste":
        if geschrieben is None:
            return url_for("teilnehmerliste")
        return url_for("teilnehmerliste", gespeichert=teilnehmer_id, aenderung=int(geschrieben), **zusatz)
    bestaetigung = {} if geschrieben is None else {"gespeichert": int(geschrieben), **zusatz}
    if von == "teilnehmer":
        return url_for("ergebnis_erfassen", teilnehmer_id=teilnehmer_id, **bestaetigung)
    return url_for("ergebnistabelle", _anchor=f"zeile-{teilnehmer_id}", **bestaetigung, **filter_)


_OFFENE_DAVOR_MAX = 10


def _offene_davor_merken(conn, teilnehmer_id: int, disziplin: str, filter_: dict) -> None:
    """Merkt beim Speichern des letzten Starts der Disziplin, welche davor in ihr noch keine vollständigen Punkte
    haben (disqualifizierte und abgebrochene sind erledigt). Nur Startnummern, keine Namen in der Sitzung."""
    session.pop(_OFFENE_DAVOR_SCHLUESSEL, None)
    ergebnisse = db.ergebnisse_je_teilnehmer(conn)
    offene = []
    for t in _starts_der_disziplin(conn, disziplin, filter_):
        if t["id"] == teilnehmer_id:
            break
        ergebnis = ergebnisse.get(t["id"]) or {}
        if not (ergebnis.get("disqualifiziert") or ergebnis.get("abbruch")
                or db.disziplin_punkte(ergebnis, disziplin) is not None):
            offene.append(f"Start-Nr. {t['startnummer']}" if t["startnummer"] else "ohne Nummer")
    if offene:
        nummern = ", ".join(offene[:_OFFENE_DAVOR_MAX]).replace(", Start-Nr. ", ", ") + (" …" if len(offene) > _OFFENE_DAVOR_MAX else "")
        session[_OFFENE_DAVOR_SCHLUESSEL] = {
            "termin": session.get("schema_name"),
            "text": f" Davor {'ist' if len(offene) == 1 else 'sind'} noch {_anzahl(len(offene), 'Start', 'Starts')} "
                    f"offen ({nummern})."}


def _vorheriger_start_text(conn) -> str | None:
    """Bestätigung auf dem Bogen nach „Speichern, nächster Start“ (?vorher=<id>&gespeichert=0|1):
    nennt, wer gerade gespeichert wurde - der Bogen zeigt ja schon den nächsten Start. Ungültige
    Werte zeigen nichts Eigenes."""
    wert = request.args.get("vorher", "")
    if not (wert.isascii() and wert.isdigit()) or len(wert) > 9:
        return None
    vorher = db.get_teilnehmer(conn, int(wert))
    if vorher is None or vorher.get("keine_teilnahme"):
        return None
    nummer = f"Start-Nr. {vorher['startnummer']}, " if vorher.get("startnummer") else ""
    name = f"{nummer}{vorher['nachname']}, {vorher['vorname']}"
    if request.args.get("gespeichert") == "0":
        return f"Keine Änderungen zu speichern ({name}). Weiter mit dem nächsten Start."
    return f"Gespeichert: {name}. Weiter mit dem nächsten Start."


@app.route("/bewertungsbogen/<int:teilnehmer_id>/<disziplin>", methods=["GET", "POST"])
@_termin_erforderlich
def bewertungsbogen(conn, teilnehmer_id, disziplin):
    """GET zeigt den Bogen einer Disziplin (vorbelegt mit dem gespeicherten Stand), POST speichert
    (siehe Abschnittskommentar oben). 404 für unbekannte oder nicht teilnehmende Teilnehmer und
    für eine Disziplin, die nicht zur Prüfung des Teilnehmers gehört. Knöpfe (Feld `weiter`):
    - „Speichern, nächster Start“ (naechster, Hauptknopf seit 21.11.2026) öffnet den Bogen derselben
      Disziplin für die nächste Startnummer (_naechster_start, bei gefilterter Tabelle innerhalb des
      Filters) mit ?vorher=<id>; nach dem letzten wie „Speichern und zurück …“, mit ?letzter=1;
    - „Nur speichern“ (bogen) bleibt auf dem Bogen (und zeigt Gesamtpunktzahl und Wertnote);
    - „Speichern und zurück …“ (tabelle) geht dorthin, woher der Bogen geöffnet wurde: mit
      ?von=liste zur Teilnehmerliste, mit ?von=teilnehmer zur Seite je Teilnehmer, sonst zur Zeile in
      der Tabelle; dann hängt der Filter der Tabelle (lk, nr, q) an der Adresse (auf den beiden
      anderen Wegen nicht).
    Bei Fehler oder Konflikt bleibt der Bogen stehen, egal welcher Knopf."""
    teilnehmer = db.get_teilnehmer(conn, teilnehmer_id)
    if teilnehmer is None or teilnehmer.get("keine_teilnahme") or disziplin not in _disziplinen_von(teilnehmer):
        abort(404)
    sicht = _bogen_sicht(teilnehmer, disziplin)
    filter_ = {k: v for k, v in _tabellen_filter().items() if v}
    # UX-Test Web 19.11.2026 (aus U1): Herkunft des Bogens (?von=liste bzw. ?von=teilnehmer), damit
    # „zurück“ dorthin führt statt immer in die Tabelle. Nur feste Werte, sonst die Tabelle.
    von = request.args.get("von") if request.args.get("von") in _BOGEN_HERKUNFT_TEXT else None
    if von:
        filter_ = {"von": von}  # die Tabellenfilter gelten auf diesen Wegen nicht
    notiz_feld = _BOGEN_NOTIZ_FELD.format(teilnehmer_id)
    notiz_geladen_feld = _BOGEN_NOTIZ_GELADEN.format(teilnehmer_id)
    position_feld = _BOGEN_POSITION_FELD.format(teilnehmer_id)
    kammer_feld = _BOGEN_KAMMER_FELD.format(teilnehmer_id)
    skizze_geladen_feld = _BOGEN_SKIZZE_GELADEN.format(teilnehmer_id)

    fehler = None
    konflikt = None
    fehlerfeld = None  # betroffenes Feld außerhalb der Tabellen-Hilfen: „notiz“ oder „position“
    formular = None
    meldung = None
    offen: dict[str, tuple] | None = None  # nicht gespeicherte Punkte und Status nach einem Konflikt, siehe _Konflikt
    notiz_offen: str | None = None  # ebenso Notiz und Skizze: der in der Meldung genannte Stand
    skizze_offen: tuple | None = None
    offen_geblieben: _Konflikt | None = None
    erlaeuterungen: list[str] = []
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
    # W8 (UX-Test Web 12/2026): die anderen Disziplinen desselben Dreikampf-Starts.
    andere_disziplinen = [d for d in _disziplinen_von(teilnehmer) if d != disziplin]
    if request.method == "POST":
        form = request.form
        plaene, fehler_je_id = _tabelle_pruefen(form, [teilnehmer_id], {teilnehmer_id: sicht}, neue_po, mit_haken=False)
        fehler = fehler_je_id.get(teilnehmer_id)
        nur_anzeigen = _nur_anzeigen_text()
        notiz_neu = _notiz_text(form.get(notiz_feld)) if notiz_feld in form else None
        if fehler is None and notiz_neu is not None and len(notiz_neu) > db.NOTIZ_MAX:
            fehler = f"Die Notiz ist zu lang: höchstens {db.NOTIZ_MAX} Zeichen sind möglich."
            fehlerfeld = "notiz"
        # Skizze (B21): nur, wenn das Formular die Felder schickt; Server-seitig geprüft (Bereich je LK).
        skizze_neu = None
        # Nur wenn ALLE Felder der Skizze ankommen (Behältnis: Position und Kammer); ein unvollständiges
        # Formular lässt die gespeicherte Angabe unangetastet, statt einen fehlenden Teil zu löschen.
        skizze_felder = [position_feld] + ([kammer_feld] if disziplin == "Behältnisstrecke" else [])
        if all(f in form for f in skizze_felder):
            try:
                skizze_neu = db.pruefe_skizze(disziplin, teilnehmer["stufe"], form.get(position_feld),
                                              form.get(kammer_feld) if disziplin == "Behältnisstrecke" else None)
            except ValueError as skizzen_fehler:
                if fehler is None:
                    fehler, fehlerfeld = f"Position des Gegenstands: {skizzen_fehler}", "position"
        # Notiz und Skizze: Vergleichsstand ist der neben einer offenen Eingabe gezeigte, sonst der geladene.
        notiz_gezeigt = _feld_roh(form, f"{_GEZEIGT_FELD}notiz_{teilnehmer_id}")
        notiz_vergleich = form.get(notiz_geladen_feld) if notiz_gezeigt is None else notiz_gezeigt
        skizze_gezeigt = _skizze_geladen(_feld_roh(form, f"{_GEZEIGT_FELD}skizze_{teilnehmer_id}"), disziplin, teilnehmer["stufe"])
        skizze_vergleich = skizze_gezeigt or _skizze_geladen(form.get(skizze_geladen_feld), disziplin, teilnehmer["stufe"])

        def wieder_offen(ergebnis: dict, auch_neue: bool = False) -> tuple[_Konflikt, str | None, tuple | None]:
            """Offene Eingaben des wieder angezeigten Bogens; dazu der Stand von Notiz und Skizze, wenn sie offen sind."""
            konflikt = _zeile_wieder_offen(conn, sicht, form, ergebnis, neue_po, mit_haken=False)
            texte, notiz_stand, skizze_stand = list(konflikt.texte), None, None
            aktuell = _notiz_text(ergebnis.get(db.NOTIZ_SPALTEN[disziplin]))
            if notiz_neu is not None and notiz_vergleich is not None and _bleibt_offen(
                    notiz_neu, _notiz_text(notiz_vergleich), notiz_gezeigt is not None, aktuell, auch_neue):
                notiz_stand = aktuell
                texte.append(f"Deine Notiz ist nicht gespeichert (aktuell: {_notiz_kurz(aktuell)})."
                             + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
            aktuell = _skizze_gespeichert(ergebnis, disziplin)
            if skizze_neu is not None and _bleibt_offen(
                    skizze_neu, skizze_vergleich, skizze_gezeigt is not None, aktuell, auch_neue):
                skizze_stand = aktuell
                texte.append(f"Position des Gegenstands: Deine Angabe ({_skizze_beschreiben(disziplin, skizze_neu)}) ist nicht "
                             f"gespeichert (aktuell: {_skizze_beschreiben(disziplin, aktuell)})."
                             + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
            return konflikt._replace(texte=texte), notiz_stand, skizze_stand

        def offene_texte(stand: dict[int, dict], _folgen: Collection[int]) -> list[str]:
            ergebnis = stand.get(teilnehmer_id) or {}
            _, notiz_stand, skizze_stand = wieder_offen(ergebnis, auch_neue=True)
            weitere = {"Notiz": (notiz_stand and _notiz_kurz(notiz_stand), notiz_stand == _notiz_text(notiz_vergleich)),
                       "Position des Gegenstands": (skizze_stand and _skizze_beschreiben(disziplin, skizze_stand),
                                                    skizze_stand == skizze_vergleich)}
            if notiz_stand == "":
                weitere["Notiz"] = (_notiz_kurz(""), weitere["Notiz"][1])
            weitere = {name: wert for name, wert in weitere.items() if wert[0]}
            return _zeile_offene_texte(conn, sicht, form, ergebnis, neue_po, mit_haken=False) + _offene_fuer_rueckfrage(
                teilnehmer, _Konflikt([], {name: text for name, (text, _) in weitere.items()}),
                [name for name, (_, ersetzt) in weitere.items() if ersetzt], "bleibt, deine Eingabe wird nicht gespeichert")

        offen_geblieben = _Konflikt([], {})
        if fehler is not None or nur_anzeigen is not None:
            formular = form  # nichts gespeichert, alle Eingaben bleiben stehen
            offen_geblieben, notiz_offen, skizze_offen = wieder_offen(db.get_ergebnis(conn, teilnehmer_id) or {})
            konflikt_texte = ([] if fehler is not None else [nur_anzeigen]) + offen_geblieben.texte
        else:
            seite, tabelle_geschrieben = _dq_speichern(
                conn, _status_einheiten(plaene),
                url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=disziplin, **filter_),
                lambda stand, freigabe: _tabelle_schreiben(conn, plaene, stand, freigabe, mit_haken=False),
                offene_texte)
            if seite is not None:
                return seite
            gespeichert, konflikte = tabelle_geschrieben
            offen_geblieben = konflikte.get(teilnehmer_id) or _Konflikt([], {})
            konflikt_texte = list(offen_geblieben.texte)
            geschrieben = teilnehmer_id in gespeichert
            if notiz_neu is not None:
                stand = db.get_ergebnis(conn, teilnehmer_id) or {}
                notiz_geschrieben, notiz_konflikt = _bogen_notiz_schreiben(
                    conn, teilnehmer_id, disziplin, notiz_neu, notiz_vergleich, stand)
                geschrieben = geschrieben or notiz_geschrieben
                if notiz_konflikt:
                    konflikt_texte.append(notiz_konflikt)
                    notiz_offen = _notiz_text(stand.get(db.NOTIZ_SPALTEN[disziplin]))
            if skizze_neu is not None:
                stand = db.get_ergebnis(conn, teilnehmer_id) or {}
                skizze_geschrieben, skizze_konflikt = _bogen_skizze_schreiben(
                    conn, teilnehmer_id, disziplin, skizze_neu, skizze_vergleich, stand)
                geschrieben = geschrieben or skizze_geschrieben
                if skizze_konflikt:
                    konflikt_texte.append(skizze_konflikt)
                    skizze_offen = _skizze_gespeichert(stand, disziplin)
            if not konflikt_texte:
                if form.get("weiter") == "tabelle":  # „Speichern und zurück …“
                    return redirect(_bogen_ruecksprung(von, teilnehmer_id, filter_, geschrieben))
                if form.get("weiter") == "naechster":  # „Speichern, nächster Start“ (Marco 21.11.2026)
                    naechster = _naechster_start(conn, teilnehmer_id, disziplin, filter_)
                    if naechster is None:  # letzter Start: zurück, woher der Bogen kam
                        _offene_davor_merken(conn, teilnehmer_id, disziplin, filter_)
                        return redirect(_bogen_ruecksprung(von, teilnehmer_id, filter_, geschrieben, letzter=True))
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=naechster, disziplin=disziplin,
                                            vorher=teilnehmer_id, gespeichert=int(geschrieben), **filter_))
                ziel = (form.get("weiter") or "").removeprefix("disziplin:")
                if (form.get("weiter") or "").startswith("disziplin:") and ziel in andere_disziplinen:
                    # W8: „Speichern, weiter mit <Disziplin>“ - erst speichern (wie „Bogen“ in der Tabelle, C3).
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=ziel,
                                            gespeichert=int(geschrieben), aus=disziplin, **filter_))
                return redirect(url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=disziplin,
                                        gespeichert=int(geschrieben), **filter_))
            if geschrieben:
                meldung = "Die übrigen Eingaben wurden gespeichert."
        # Wie auf der Einzelseite: Nicht gespeicherte Eingaben bleiben stehen; nach dem Speichern zeigt alles andere den
        # aktuellen Stand.
        konflikt, offen = konflikt_texte or None, offen_geblieben.offen
        erlaeuterungen = _konflikt_erlaeuterungen(
            offen_geblieben._replace(offen={**offen, **{name: stand for name, stand in (
                ("notiz", notiz_offen), ("skizze", skizze_offen)) if stand is not None}}),
            _BOGEN_HERKUNFT_TEXT.get(von, "zur Tabelle"))
    else:
        gespeichert_arg = request.args.get("gespeichert")
        aus = request.args.get("aus")
        if gespeichert_arg in ("0", "1"):
            meldung = _vorheriger_start_text(conn)
            if meldung is None and aus in andere_disziplinen:  # W8: aus einer anderen Disziplin gewechselt
                meldung = (f"Gespeichert: {aus}." if gespeichert_arg == "1"
                           else f"Keine Änderungen zu speichern ({aus}).")
            elif meldung is None:
                meldung = (_bogen_gespeichert_text(teilnehmer, db.get_ergebnis(conn, teilnehmer_id) or {}, disziplin)
                           if gespeichert_arg == "1" else "Keine Änderungen zu speichern.")
    meldung = _mit_auch_dq_hinweis(conn, meldung)

    ergebnis = db.get_ergebnis(conn, teilnehmer_id) or {}
    zeile = _tabellenzeile(sicht, ergebnis, request.form if request.method == "POST" else None, fehler=fehler,
                           konflikt=konflikt, offen=offen_geblieben, wieder=formular is not None, neue_po=neue_po)
    gespeicherte_notiz = _notiz_text(ergebnis.get(db.NOTIZ_SPALTEN[disziplin]))
    notiz_im_formular, skizze_im_formular = notiz_offen, skizze_offen  # Inhalt der Felder gezeigt_*
    if formular is not None and notiz_feld in formular:  # nach der Anmeldung fehlt eine unveränderte Notiz (_eingaben_lesen)
        notiz = (formular.get(notiz_feld) or "")
        if notiz_offen is None and _einst_offen(notiz_neu, notiz_gezeigt and _notiz_text(notiz_gezeigt)):
            notiz_im_formular = _NOTIZ_PASST_NIE
        notiz_geladen = _feld_roh(formular, notiz_geladen_feld) if notiz_im_formular is not None else notiz_vergleich
    else:
        notiz = notiz_geladen = gespeicherte_notiz
        if notiz_offen is not None:
            notiz, notiz_geladen = notiz_neu, _feld_roh(form, notiz_geladen_feld)
    # Skizze (B21): bei einem Fehler bleiben die Eingaben stehen, sonst der gespeicherte Stand.
    skizze_gespeichert = _skizze_gespeichert(ergebnis, disziplin)
    if formular is not None and skizze_geladen_feld in formular:
        skizze_wahl = (formular.get(position_feld) or "", formular.get(kammer_feld) or "")
        if skizze_offen is None and skizze_neu is not None and _einst_offen(skizze_neu, skizze_gezeigt):
            skizze_im_formular = _PAAR_PASST_NIE
        skizze_geladen = (_feld_roh(formular, skizze_geladen_feld) or "" if skizze_im_formular is not None or skizze_vergleich is None
                          else _skizze_text_fuer_formular(skizze_vergleich))
    else:
        skizze_wahl = tuple("" if w is None else str(w) for w in skizze_gespeichert)
        skizze_geladen = _skizze_text_fuer_formular(skizze_gespeichert)
        if skizze_offen is not None:
            skizze_wahl = (form.get(position_feld) or "", form.get(kammer_feld) or "")
            skizze_geladen = _feld_roh(form, skizze_geladen_feld) or ""
    hoechst_position, hoechst_kammer = db.skizze_hoechstwerte(disziplin, teilnehmer["stufe"])
    naechster = _naechster_teilnehmer(conn, teilnehmer_id, disziplin, filter_)

    return render_template(
        "bewertungsbogen.html",
        veranstaltung=db.get_veranstaltung(conn),
        teilnehmer=teilnehmer,
        label=db.leistungsklasse_label(teilnehmer),
        disziplin=disziplin,
        gegenstand=db.gegenstand_fuer_disziplin(teilnehmer, disziplin),
        zeile=zeile,
        punkte=next(p for p in zeile["punkte"] if p["disziplin"] == disziplin),
        notiz=notiz,
        notiz_geladen=notiz_geladen,
        notiz_max=db.NOTIZ_MAX,
        erlaeuterungen=erlaeuterungen,
        offen=offen or {},
        notiz_offen=notiz_offen,
        skizze_offen=None if skizze_offen is None else _skizze_beschreiben(disziplin, skizze_offen),
        notiz_gezeigt=notiz_im_formular,
        skizze_gezeigt=None if skizze_im_formular is None else _skizze_text_fuer_formular(skizze_im_formular),
        fehlerfeld=fehlerfeld or zeile["fehlerfeld"],
        # Das PDF enthält nur benutzte Bögen und lässt sich über die Start-Nr. auf diesen Start eingrenzen.
        pdf_url=(url_for("ergebnis_boegen_pdf", nr=teilnehmer["startnummer"])
                 if teilnehmer.get("startnummer") and _bogen_benutzt(ergebnis) else None),
        # PO6: die Aufzählungspunkte der neuen PO einzeln, Wortlaut und Reihenfolge unverändert
        verleitungen=(db.verleitungen(neue_po).get((disziplin, teilnehmer["stufe"])) or "").split(" • "),
        skizze_position=skizze_wahl[0],
        skizze_kammer=skizze_wahl[1],
        skizze_geladen=skizze_geladen,
        positionen=range(1, hoechst_position + 1),
        kammern=range(1, hoechst_kammer + 1) if hoechst_kammer else None,
        raster_beschriftung=_RASTER_BESCHRIFTUNG,
        zusammenfassung=dict(_bogen_zusammenfassung(teilnehmer, ergebnis, disziplin),
                             teilbewertung=_dk_teilbewertung(conn, teilnehmer, ergebnis, neue_po)),
        dq_gruende=_DQ_AUSWAHL,
        neue_po=neue_po,
        suche_max=db.SUCHE_MAX,
        anzeige_max=db.ANZEIGE_MAX,
        meldung=meldung,
        speichern_url=url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=disziplin, **filter_),
        # Wer nach „Speichern, nächster Start“ kommt (Persona Heinz, 21.11.2026); None beim letzten.
        naechster=naechster,
        naechster_zusatz=_naechster_zusatz(conn, naechster, disziplin),
        andere_disziplinen=andere_disziplinen,
        naechste_disziplin=_naechste_disziplin(ergebnis, disziplin, andere_disziplinen),
        weitere_dq=_weitere_dq_starts(conn, teilnehmer_id, disziplin),
        tabelle_url=_bogen_ruecksprung(von, teilnehmer_id, filter_),
        zurueck_ziel=_BOGEN_HERKUNFT_TEXT.get(von, "zur Tabelle"),
    )
