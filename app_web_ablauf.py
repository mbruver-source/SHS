"""Was mehrere Seiten der Web-Version gemeinsam haben: gewählter Termin, Bestätigungsseite einer Disqualifikation, Schreiben
mit Konfliktschutz, Hinweise nach dem Speichern und Eingaben, die eine abgelaufene Anmeldung überstehen.

Teil der Web-Version; Reihenfolge und Überblick der Module stehen in app_web.py."""

from __future__ import annotations

import secrets
import time
from functools import wraps
from collections.abc import Collection
from urllib.parse import urlsplit

from flask import g, jsonify, redirect, render_template, request, session, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer
from markupsafe import Markup
from werkzeug.exceptions import HTTPException

import db
from app_web_regeln import (
    _AUCH_DQ_MAX, _AUCH_DQ_SCHLUESSEL, _DQ_ABBRECHEN, _DQ_ABGEBROCHEN_TEXT, _DQ_BESTAETIGT, _DQ_ENDE, _DQ_ERNEUT_TEXT,
    _DQ_GLEICHZEITIG_TEXT, _DQ_KENNUNG, _DQ_KENNUNGEN_MAX, _DQ_UMFANG, _DQ_VERSUCHE, _DQ_ZURUECK_SCHLUESSEL,
    _DqAbweichung, _DqFreigabe, _EIGEN, _EINGABEN_ANSICHTEN, _EINGABEN_MAX_BYTES, _EINGABEN_MAX_FELDER,
    _EINGABEN_MAX_ZEICHEN, _EINGABEN_SALZ, _EINGABEN_ZURUECK_TEXT, _Eingaben, _FILTER_FELD, _FREMD, _HAKEN_FELD,
    _HAKEN_TEXT, _KONFLIKT, _Konflikt, _NICHT_GEOEFFNET, _OHNE_HAKEN, _SCHREIBEN, _SeiteVerbraucht, _TERMIN_FELD,
    _TERMIN_GEWECHSELT_TEXT, _TERMIN_WECHSELN, _UEBERSPRINGEN, _WAHL_SCHLUESSEL, _WIEDER, _ZeilenFormular,
    _abbruch_ungueltig, _bleibt_offen, _disziplin_text_werte, _disziplin_unveraendert, _disziplinen_von, _dq_pruefwert,
    _dq_start_text, _dq_wert, _eingaben_anzeige, _eingaben_ausgepackt, _eingaben_lesen, _einheit_entscheiden,
    _extern_gesperrt, _feld_zu_text, _felder_weiterreichen, _geladen_aus_formular, _geladene_punkte, _einzelseite_altes_formular,
    _gesammelt_speichern, _gesperrt_konflikt_text, _offene_fuer_rueckfrage, _offener_status, _ohne_sperre_text,
    _paar_text, _punkte_gesperrt, _punkte_konflikt_text, _punkte_normal, _status_aktuell_text, _status_einheiten,
    _status_konflikt_text, _status_neu, _status_tupel, _vor_wann, _wert_entscheiden, _wert_zu_text, _zustand_status,
)
from app_web_basis import _aktueller_benutzer_oder_redirect, _postgres_verbindung, app


def _termin_setzen(schema_name: str | None) -> None:
    """Wählt einen Termin (None: keinen). Bei einem anderen als bisher gilt die Disziplinwahl nicht weiter."""
    if session.get("schema_name") != schema_name:
        session.pop(_WAHL_SCHLUESSEL, None)
    if schema_name is None:
        session.pop("schema_name", None)
    else:
        session["schema_name"] = schema_name


@app.context_processor
def _termin_kontext():
    return {"termin_feld": session.get("schema_name") or ""}


def _termin_abweichung(conn):
    """Hinweisseite zu einem nicht angenommenen Formular: Gibt es seinen Termin
    noch, zeigt ein Knopf die Eingaben dort wieder an."""
    termine = {t.schema_name: t for t in db.liste_termine_postgres(conn) if t.lesbar}
    return render_template(
        "termin_abweichung.html",
        formular_termin=termine.get(request.form.get(_TERMIN_FELD, "")),
        gewaehlter_termin=termine.get(session.get("schema_name") or ""),
        ziel_url=request.script_root + request.full_path, felder=_felder_weiterreichen(request.form),
    ), 409


def _nur_anzeigen_text() -> str | None:
    """Hinweistext, wenn das Formular nur mit seinen Eingaben wieder angezeigt und nichts gespeichert werden soll
    („Abbrechen“ auf der Bestätigungsseite, Rückkehr zum Termin des Formulars, g.dq_nur_anzeigen), sonst None."""
    if _TERMIN_WECHSELN in request.form:
        return _EINGABEN_ZURUECK_TEXT if request.form[_TERMIN_WECHSELN] == "anmeldung" else _TERMIN_GEWECHSELT_TEXT
    if _DQ_ABBRECHEN in request.form:
        return _DQ_ABGEBROCHEN_TEXT
    return g.get("dq_nur_anzeigen")


class _EineTransaktion:
    """Verbindung für das Absenden einer Bestätigungsseite: commit() der Datenfunktionen wirkt erst mit
    abschliessen(). `geschrieben` sagt, ob seit dem letzten Zurücknehmen etwas geschrieben wurde."""

    def __init__(self, conn):
        self._conn = conn
        self.geschrieben = self.zurueckgenommen = False

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def execute(self, sql, params=()):
        if not sql.lstrip().upper().startswith("SELECT"):
            self.geschrieben = True
        return self._conn.execute(sql, params)

    def commit(self):
        pass

    def rollback(self):
        self._conn.rollback()
        self.geschrieben, self.zurueckgenommen = False, True

    def ergebnisse_sperren(self):
        """db.ergebnisse_sperren für die umhüllte Verbindung: Die Hülle selbst erkennt es nicht als PostgreSQL."""
        db.ergebnisse_sperren(self._conn)

    def beanspruchen(self) -> bool:
        """Verbraucht die Kennung des Formulars; mit allem Weiteren gespeichert oder zurückgenommen."""
        self.zurueckgenommen = False
        return _dq_kennung_verbrauchen(self._conn)

    def abschliessen(self):
        if self.zurueckgenommen:
            raise RuntimeError("Speichern unvollständig: Eine Datenfunktion hat die Transaktion zurückgenommen.")
        self._conn.commit()


def _ist_bestaetigungsseite() -> bool:
    form = request.form
    return request.method == "POST" and _TERMIN_WECHSELN not in form and (
        _DQ_KENNUNG in form or _DQ_BESTAETIGT in form)


def _bestaetigung_ausfuehren(conn, ansicht):
    """Führt `ansicht(conn)` für eine abgeschickte Bestätigungsseite aus: einmal in einer
    Transaktion mit dem Verbrauch ihrer Kennung. Gilt sie nicht (mehr), wird nichts gespeichert: Wäre auch nichts
    zu ändern, antwortet die Ansicht wie sonst; sonst fragt sie neu oder zeigt die Eingaben mit einem Hinweis."""
    sitzung = dict(session)

    def zuruecknehmen():
        transaktion.rollback()
        session.clear()
        session.update(sitzung)

    transaktion = _EineTransaktion(conn)
    try:
        if transaktion.beanspruchen():
            g.dq_seite_gilt = True
            try:
                antwort = app.make_response(ansicht(transaktion))
                transaktion.abschliessen()
                return antwort
            except _SeiteVerbraucht:
                zuruecknehmen()
                db.oeffne_termin_postgres(conn, session["schema_name"])
        g.dq_seite_gilt = False
        antwort = app.make_response(ansicht(transaktion))
        if _DQ_ABBRECHEN in request.form or g.get("dq_gefragt") or (
                antwort.status_code == 302 and not transaktion.geschrieben):
            conn.rollback()
            return antwort
        zuruecknehmen()
        db.oeffne_termin_postgres(conn, session["schema_name"])
        g.dq_nur_anzeigen = _DQ_ERNEUT_TEXT
        antwort = app.make_response(ansicht(transaktion))
        conn.rollback()
        return antwort
    except BaseException:
        zuruecknehmen()
        raise


def _termin_erforderlich(view):
    """Decorator für alle Ansichten, die zusätzlich zum Login (siehe _login_erforderlich)
    einen ausgewählten Termin voraussetzen (siehe termin_waehlen() unten) - wechselt die
    Verbindung vorab auf dessen Schema (siehe db.oeffne_termin_postgres()) und reicht conn
    als ersten Parameter durch, damit die Ansichten selbst ganz normal die
    db.py-Funktionen aufrufen können.

    QS-Fund (21.09.): löschte ein Administrator einen Termin, während ein anderer Nutzer
    noch mit dessen schema_name in der Session unterwegs war, scheiterte
    db.oeffne_termin_postgres() (Schema existiert nicht mehr) bisher mit einer
    unbehandelten Exception (rohe 500-Fehlerseite) statt einer sauberen Weiterleitung -
    deshalb jetzt in try/except, das die veraltete Session-Auswahl entfernt und zur
    Terminauswahl zurückschickt (ein abgeschicktes Formular bekommt stattdessen die Meldung,
    dass nichts gespeichert wurde)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        ok, antwort = _aktueller_benutzer_oder_redirect()
        if not ok:
            return antwort
        schema_name = session.get("schema_name")
        conn = _postgres_verbindung()
        if request.method == "POST":
            formular_termin = request.form.get(_TERMIN_FELD, "")
            if formular_termin != schema_name and _TERMIN_WECHSELN in request.form and formular_termin in {
                    t.schema_name for t in db.liste_termine_postgres(conn) if t.lesbar}:
                # Bewusst gewählt (Knopf auf der Hinweisseite); die Ansicht zeigt nur an (_nur_anzeigen_text).
                schema_name = formular_termin
                _termin_setzen(schema_name)
            if not schema_name or formular_termin != schema_name:
                return _termin_abweichung(conn)
        elif not schema_name:
            return redirect(url_for("termin_waehlen"))
        try:
            db.oeffne_termin_postgres(conn, schema_name)
        except Exception:
            app.logger.exception("Termin %s lässt sich nicht öffnen", schema_name)
            _termin_setzen(None)
            session[_NICHT_GEOEFFNET] = schema_name  # sonst schickte termin_waehlen gleich wieder hierher
            if request.method == "POST":
                conn.rollback()
                return _termin_abweichung(conn)
            return redirect(url_for("termin_waehlen"))
        try:
            if _ist_bestaetigungsseite():
                return _bestaetigung_ausfuehren(conn, lambda c: view(c, *args, **kwargs))
            return view(conn, *args, **kwargs)
        except _DqAbweichung:
            # Andere haben bei jedem Versuch dazwischen gespeichert (_dq_speichern): das Formular mit den
            # Eingaben und einem Hinweis zeigen, gespeichert ist nichts.
            conn.rollback()
            db.oeffne_termin_postgres(conn, schema_name)
            g.dq_nur_anzeigen = _DQ_GLEICHZEITIG_TEXT
            return view(conn, *args, **kwargs)
    return wrapper


def _disziplinwahl(zeilen: list[dict]) -> tuple[list[str], list[str]]:
    """(angebotene, gewählte) Disziplinen zu allen Starts des Termins (`zeilen` von _listen_zeilen). Gewählt ist nichts,
    wenn die Wahl nichts einschränkt: keine, oder alle angebotenen (dazu zählt auch ein Termin mit nur einer Disziplin)."""
    angebot = [d for d in db.ALLE_DISZIPLINEN if any(d in z["disziplinen"] for z in zeilen)]
    gemerkt = session.get(_WAHL_SCHLUESSEL)
    if not isinstance(gemerkt, dict) or gemerkt.get("termin") != session.get("schema_name"):
        return angebot, []
    disziplinen = gemerkt.get("disziplinen")
    gewaehlt = [d for d in angebot if isinstance(disziplinen, list) and d in disziplinen]
    return angebot, gewaehlt if len(gewaehlt) < len(angebot) else []


def _auch_dq_merken(ids: list[int], schluessel: str = _AUCH_DQ_SCHLUESSEL) -> None:
    """Merkt die IDs mit disqualifizierter Starts für _mit_auch_dq_hinweis (mit
    schluessel=_DQ_ZURUECK_SCHLUESSEL die der mit zurückgenommenen Disqualifikationen)."""
    if not ids:
        return
    gemerkt = session.get(schluessel)
    bisher = gemerkt["ids"] if isinstance(gemerkt, dict) and gemerkt.get("termin") == session.get("schema_name") else []
    neu = [i for i in bisher if isinstance(i, int)] + [i for i in ids if i not in bisher]
    session[schluessel] = {"termin": session.get("schema_name"), "ids": neu[:_AUCH_DQ_MAX]}


def _gemerkte_ids(schluessel: str) -> list[int]:
    """Holt (und vergisst) die für den aktuellen Termin gemerkten IDs unter `schluessel`."""
    gemerkt = session.pop(schluessel, None)
    if not isinstance(gemerkt, dict) or gemerkt.get("termin") != session.get("schema_name"):
        return []
    return [tid for tid in gemerkt.get("ids") or [] if isinstance(tid, int)]


def _dq_folgen_merken(plan: db.DqVorschau | None) -> None:
    """Merkt nach dem erfolgreichen Schreiben (nach dem Commit), welche weiteren Starts der Plan geändert hat."""
    if plan is None:
        return
    _auch_dq_merken([tid for tid in plan.weitere if plan.vorher[tid] is None and plan.nachher[tid] is not None])
    _auch_dq_merken([tid for tid in plan.weitere if plan.nachher[tid] is None], _DQ_ZURUECK_SCHLUESSEL)


def _start_verweis(t: dict, bevorzugt: str | None = None) -> Markup:
    """W13/W14 (UX-Test Web 12/2026): „Start-Nr. N“ (ohne Startnummer „Nachname, Vorname“) als Link zum
    Bewertungsbogen dieses Starts - Disziplin `bevorzugt`, wenn der Start sie hat, sonst seine erste
    (Dreikampf: Trümmerfeld). Ein zurückgezogener Start („keine Teilnahme“) hat keinen Bogen: dann nur
    Text. Alle Teile werden maskiert (Markup.format)."""
    text = f"Start-Nr. {t['startnummer']}" if t.get("startnummer") else f"{t['nachname']}, {t['vorname']}"
    if t.get("keine_teilnahme"):
        return Markup("{}").format(text)
    disziplinen = _disziplinen_von(t)
    disziplin = bevorzugt if bevorzugt in disziplinen else disziplinen[0]
    return Markup('<a href="{}">{}</a>').format(
        url_for("bewertungsbogen", teilnehmer_id=t["id"], disziplin=disziplin), text)


def _mit_auch_dq_hinweis(conn, meldung: str | None) -> str | None:
    """Hängt an `meldung` an, welche weiteren Starts beim letzten Speichern mit disqualifiziert bzw. mit
    zurückgenommen wurden (_dq_folgen_merken), und vergisst sie dabei."""
    hinweise = [meldung] if meldung else []
    for schluessel, text in ((_AUCH_DQ_SCHLUESSEL, "Auch disqualifiziert"),
                             (_DQ_ZURUECK_SCHLUESSEL, "Disqualifikation auch zurückgenommen")):
        starts = [db.get_teilnehmer(conn, tid) for tid in _gemerkte_ids(schluessel)]
        namen = [_dq_start_text(t) for t in starts if t is not None]
        if namen:
            hinweise.append(f"{text}: {'; '.join(namen)}.")
    return " ".join(hinweise) if hinweise else None


def _wieder_offen(conn, teilnehmer_id: int, eingaben: dict[str, tuple[str, str]], geladene_werte: dict,
                  status: tuple[tuple, tuple | None] | None, gezeigt: Collection[str], ergebnis: dict, neue_po: bool, *,
                  mit_haken: bool = False, auch_neue: bool = False) -> _Konflikt:
    """Offene Eingaben eines Starts, dessen Formular nur wieder angezeigt wird (Eingabefehler, „Abbrechen“, neue
    Anmeldung) oder dessen Bestätigungsseite entsteht. `eingaben` sind die Punkte je Disziplin als Text, `status` (neu,
    geladen) oder None, `gezeigt` die schon offenen Einheiten, `ergebnis` der frisch gelesene Stand, `auch_neue` siehe
    _bleibt_offen. Eine fremde Disqualifikation, die noch nicht auf der Seite stand, nimmt auf Einzelseite und Bogen
    auch das nächste Speichern nicht zurück (`dq_bleibt`, wie _offener_status)."""
    texte: list[str] = []
    offen: dict[str, tuple] = {}
    ungueltig, dq_bleibt = None, False
    if status is not None:
        neu, geladen = status
        aktuell = _status_tupel(ergebnis)
        if _bleibt_offen(neu, geladen, db.BEREICH_STATUS in gezeigt, aktuell, auch_neue):
            offen[db.BEREICH_STATUS] = aktuell
            dq_bleibt = aktuell[0] and not neu[0] and geladen != aktuell and not mit_haken
            ungueltig = _abbruch_ungueltig(neu, aktuell, neue_po)
            texte.append(f"Disqualifiziert/Abbruch: Deine Änderung ist nicht gespeichert (aktuell: "
                         f"{_status_aktuell_text(ergebnis)})."
                         + (" Der Haken nimmt die Disqualifikation zurück." if mit_haken and aktuell[0] and not neu[0] else "")
                         + _zuletzt_geaendert_text(conn, teilnehmer_id, db.BEREICH_STATUS))
    for disziplin, eingabe in eingaben.items():
        aktuell = tuple(_wert_zu_text(ergebnis.get(spalte)) for spalte in db.DISZIPLIN_SPALTEN[disziplin])
        geladen = None if None in geladene_werte[disziplin] else geladene_werte[disziplin]
        if _bleibt_offen(_punkte_normal(eingabe), geladen, disziplin in gezeigt, aktuell, auch_neue):
            offen[disziplin] = aktuell
            texte.append(f"{disziplin}: Deine Eingabe {_paar_text(*eingabe)} ist nicht gespeichert (aktuell Suche/Anzeige: "
                         f"{_paar_text(*aktuell)})." + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
    return _Konflikt(texte, offen, abbruch_ungueltig=ungueltig, ursachen=frozenset({_WIEDER} if offen else ()),
                     dq_bleibt=dq_bleibt)


def _punkte_schreiben(conn, teilnehmer_id: int, form, werte: dict, geladene_werte: dict, lesen, dq_gewaehlt: bool, *,
                      extern_gesperrt: bool, ohne_sperre: bool, ohne_haken: Collection[str] = (),
                      commit: bool = True) -> tuple[bool, _Konflikt]:
    """Schreibt die geprüften Punkte eines Starts je Disziplin als eigene Einheit mit Lost-Update-Schutz
    (_einheit_entscheiden); liefert (etwas geschrieben, was offen blieb). `lesen()` gibt die aktuelle Ergebniszeile.
    `extern_gesperrt` (_extern_gesperrt) und `ohne_sperre` (_ohne_sperre_text): Punkte nicht speichern, sondern
    nennen. `ohne_haken`: offene Disziplinen einer Konfliktzeile ohne Haken, sie werden nie geschrieben. Gemeinsam für
    Einzelseite, Tabelle und Bogen."""
    geschrieben = False
    ursachen: set[str] = set()
    texte: list[str] = []
    offen: dict[str, tuple] = {}
    verworfen: list[tuple] = []  # F1: wegen fremder Sperre nicht gespeicherte Punkte
    ohne_sperre_disziplinen: list[str] = []
    bleiben: list[str] = []  # Stand neben den wegen einer Sperre nicht gespeicherten Punkten
    for disziplin, (suche, anzeige) in werte.items():
        ergebnis = lesen()
        aktuell = tuple(ergebnis.get(spalte) for spalte in db.DISZIPLIN_SPALTEN[disziplin])
        aktuelle_texte = tuple(map(_wert_zu_text, aktuell))
        entscheidung = _einheit_entscheiden(
            unveraendert=_disziplin_unveraendert(form, disziplin, geladene_werte),
            schon_gleich=(suche, anzeige) == aktuell,
            geladen_bekannt=None not in geladene_werte[disziplin],
            aktuell_wie_geladen=aktuelle_texte == geladene_werte[disziplin],
        )
        if entscheidung == _UEBERSPRINGEN:
            continue
        if entscheidung == _SCHREIBEN and disziplin in ohne_haken:
            offen[disziplin] = aktuelle_texte
            ursachen.add(_OHNE_HAKEN)
            texte.append(f"{disziplin}: Deine Eingabe {_paar_text(suche, anzeige)} ist nicht gespeichert, der Haken "
                         f"„{_HAKEN_TEXT}“ fehlt (aktuell Suche/Anzeige: {_paar_text(*aktuelle_texte)}).")
            continue
        if entscheidung == _SCHREIBEN and not extern_gesperrt and not ohne_sperre:
            db.eintragen_ergebnis(conn, teilnehmer_id, disziplin, suche, anzeige, commit=commit)
            _aenderung_merken(conn, teilnehmer_id, disziplin, commit=commit)
            geschrieben = True
            continue
        offen[disziplin] = aktuelle_texte
        if extern_gesperrt:
            verworfen.append((disziplin, suche, anzeige))
            ursachen.add(_FREMD)
        elif ohne_sperre and entscheidung != _KONFLIKT:
            ohne_sperre_disziplinen.append(disziplin)
        if entscheidung != _KONFLIKT and any(aktuelle_texte):
            bleiben.append(f"{disziplin} {_paar_text(*aktuelle_texte)}")
        # Auch neben einer Sperre: Fremde Punkte, die ein erneutes Speichern ersetzt, nennt die Meldung immer.
        if entscheidung == _KONFLIKT:
            ursachen.add(_FREMD)
            texte.append(_punkte_konflikt_text(disziplin, suche, anzeige, aktuelle_texte)
                         + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
    if verworfen:
        texte.append(_gesperrt_konflikt_text(lesen(), verworfen)
                     + _zuletzt_geaendert_text(conn, teilnehmer_id, db.BEREICH_STATUS))
    if ohne_sperre_disziplinen:
        texte.append(_ohne_sperre_text(ohne_sperre_disziplinen, dq_gewaehlt))
    if bleiben:
        texte.append(f"Gespeichert sind weiter die Punkte: {', '.join(bleiben)}.")
    return geschrieben, _Konflikt(texte, offen, ursachen=frozenset(ursachen))


def _aenderung_merken(conn, teilnehmer_id: int, bereich: str, commit: bool = True) -> None:
    """Merkt das angemeldete Web-Konto und den Zeitpunkt einer Änderung (UX-Test Web 19.11.2026, B6;
    Anzeige nur für Admins in der Ergebnistabelle). Nach dem eigentlichen Schreiben aufrufen, mit
    demselben `commit` (beim Sammelspeichern ganz oder gar nicht)."""
    db.aenderung_merken(conn, teilnehmer_id, bereich, session.get("benutzername") or "?", commit=commit)


def _status_einheiten_schreiben(
    conn, einheiten: dict[int, tuple[tuple, tuple | None]], ergebnis_je_id: dict[int, dict], freigabe: _DqFreigabe,
    commit: bool = True,
) -> tuple[set[int], dict[int, str], db.DqVorschau | None]:
    """Schreibt die Status ({ID: (neu, geladen)}, Tupel wie _status_tupel) aller Zeilen eines Speicherns mit
    allen Folgen für weitere Starts (db.setze_status_mehrere) in EINER Transaktion, jede Zeile als eigene
    Einheit mit Lost-Update-Schutz. `ergebnis_je_id` ist der aktuelle DB-Stand, `freigabe` kommt von
    _dq_bestaetigen: Ergibt der Datenstand beim Schreiben andere Folgen, wird alles zurückgenommen und
    _DqAbweichung ausgelöst. Liefert (IDs mit geschriebenem Status, {ID: Konflikttext}, geschriebener Plan). Mit
    commit=False (Sammelspeichern) committet der Aufrufer; den Plan gibt er erst danach an _dq_folgen_merken,
    damit die Seite nach einem gescheiterten Speichern keine Folgen nennt."""
    dq: dict[int, str | None] = {}
    abbruch: dict[int, str | None] = {}
    konflikte: dict[int, str] = {}
    for tid, (neu, geladen) in einheiten.items():
        ergebnis = ergebnis_je_id.get(tid) or {}
        entscheidung = _status_entscheiden(tid, neu, geladen, _status_tupel(ergebnis))
        if entscheidung == _SCHREIBEN:
            dq[tid], abbruch[tid] = _dq_wert(neu), neu[1] or None
        elif entscheidung == _KONFLIKT:
            konflikte[tid] = (_status_konflikt_text(ergebnis, "wurde inzwischen von jemand anderem geändert")
                              + _zuletzt_geaendert_text(conn, tid, db.BEREICH_STATUS))
    if not dq:
        return set(), konflikte, None
    plan = db.setze_status_mehrere(conn, dq, abbruch, nur_hund=freigabe.nur_hund, commit=False)
    if _dq_pruefwert(plan) != freigabe.pruefwert:
        conn.rollback()
        raise _DqAbweichung
    for tid in sorted({*dq, *plan.nachher}):
        _aenderung_merken(conn, tid, db.BEREICH_STATUS, commit=False)
    if commit:
        conn.commit()
    return set(dq), konflikte, plan


def _dq_kennungen_offen() -> list[str]:
    """Die Kennungen „<Zeit>.<Zufall>“ der Bestätigungsseiten, die diese Sitzung zuletzt gezeigt hat und die nicht älter
    als eine Sitzung sind."""
    grenze = time.time() - app.permanent_session_lifetime.total_seconds()
    return [k for k in session.get("dq_kennungen", [])
            if k.partition(".")[0].isdecimal() and int(k.partition(".")[0]) >= grenze]


def _dq_kennung_neu() -> str:
    """Kennung für eine neue Bestätigungsseite; die Sitzung merkt sie sich."""
    kennung = f"{int(time.time())}.{secrets.token_urlsafe(9)}"
    session["dq_kennungen"] = [*_dq_kennungen_offen(), kennung][-_DQ_KENNUNGEN_MAX:]
    return kennung


def _dq_kennung_verbrauchen(conn) -> bool:
    """Gehört das Formular zu einer Bestätigungsseite dieser Sitzung, die noch gilt? Danach gilt sie nicht mehr;
    maßgeblich ist die Datenbank (db.bestaetigung_verbrauchen, ohne Commit). Aufbewahrt wird doppelt so lange,
    wie eine Kennung gilt."""
    kennung = request.form.get(_DQ_KENNUNG)
    return kennung in _dq_kennungen_offen() and db.bestaetigung_verbrauchen(
        conn, kennung, 2 * app.permanent_session_lifetime)


def _status_entscheiden(tid: int, neu: tuple, geladen: tuple | None, aktuell: tuple) -> str:
    """_wert_entscheiden für den Status eines Starts. Steht schon der Stand da, den die Bestätigungsseite für einen
    „anders als eingegeben“ endenden Start angekündigt hat, ist nichts mehr zu tun: Sonst meldete ein doppelt
    abgeschicktes Formular einen Konflikt mit sich selbst. Gilt die Seite noch und ist der Stand der geladene, ist noch
    nichts geschehen: Der Start gehört dann weiter zur bestätigten Liste."""
    ende = request.form.get(f"{_DQ_ENDE}{tid}")
    erledigt = not g.get("dq_seite_gilt") or aktuell != geladen
    if ende is not None and erledigt and aktuell == (bool(ende), neu[1], ende if ende in db.DQ_GRUENDE else ""):
        return _UEBERSPRINGEN
    return _wert_entscheiden(neu, geladen, aktuell)


def _dq_bestaetigen(conn, einheiten: dict[int, tuple[tuple, tuple | None]], ergebnis_je_id: dict[int, dict],
                    ziel_url: str, seite_gilt: bool, offene_texte) -> tuple[str | None, _DqFreigabe | None]:
    """Vor dem Speichern aufrufen: Liefert (Bestätigungsseite, None), wenn die Status-Änderungen weitere Starts
    treffen und das Formular sie noch nicht (oder für eine andere Liste) bestätigt, sonst (None, Freigabe
    für _status_einheiten_schreiben). `einheiten` wie in
    _status_einheiten_schreiben, `ergebnis_je_id` der Stand ALLER Starts; Zeilen mit Konflikt werden
    nicht geschrieben und zählen nicht. `seite_gilt`: siehe _bestaetigung_ausfuehren. `offene_texte(ergebnis_je_id,
    folgen)` nennt die offenen Konflikte des Formulars (_offene_fuer_rueckfrage); `folgen`: IDs der mitgeänderten Starts."""
    wuensche = {tid: _dq_wert(neu) for tid, (neu, geladen) in einheiten.items()
                if _status_entscheiden(tid, neu, geladen, _status_tupel(ergebnis_je_id.get(tid) or {})) == _SCHREIBEN}
    # Konfliktprüfung, gezeigte Liste und Freigabe zu „Nur Starts von …“ rechnen mit demselben Stand.
    stand = {tid: db.dq_wert(ergebnis) for tid, ergebnis in ergebnis_je_id.items()}
    plan = db.dq_vorschau(conn, wuensche, stand=stand)
    if not plan.weitere:
        return None, _DqFreigabe(frozenset(), _dq_pruefwert(plan))
    form, pruefwert = request.form, _dq_pruefwert(plan)
    wahl = {fall: form.get(f"{_DQ_UMFANG}{fall.ausloeser[0]}") for fall in plan.faelle}
    if seite_gilt and form.get(_DQ_BESTAETIGT) == pruefwert and all(w in ("alle", "hund") for w in wahl.values()):
        nur_hund = frozenset(tid for fall, w in wahl.items() if w == "hund" for tid in fall.ausloeser)
        if nur_hund:
            plan = db.dq_vorschau(conn, wuensche, stand=stand, nur_hund=nur_hund)
        return None, _DqFreigabe(nur_hund, _dq_pruefwert(plan))

    starts = {t["id"]: t for t in db.list_teilnehmer(conn)}
    punkte_spalten = [spalte for spalten in db.DISZIPLIN_SPALTEN.values() for spalte in spalten]
    ergebnisse = db.ergebnisse_je_teilnehmer(conn)

    def eintraege(quelle: db.DqVorschau, ids) -> dict[str, list[dict]]:
        listen = {"gesetzt": [], "geaendert": [], "frei": []}
        for tid in ids:
            neu = quelle.nachher[tid]
            listen["frei" if neu is None else "gesetzt" if quelle.vorher[tid] is None else "geaendert"].append({
                "name": _dq_start_text(starts[tid]), "grund": db.dq_wert_text(neu),
                "punkte": any(ergebnisse[tid].get(s) is not None for s in punkte_spalten),
                "abweichend": tid in quelle.weitere and tid in wuensche,
            })
        return listen

    # Mit Wahl („Alle“ oder „Nur Starts von <Hund>“) stehen in den Listen nur die Folgen, die auf jeden Fall eintreten;
    # was von der Wahl abhängt, steht getrennt (UX-Test Web 25.12.2026).
    wenig = plan if not plan.faelle else db.dq_vorschau(
        conn, wuensche, stand=stand, nur_hund=[tid for fall in plan.faelle for tid in fall.ausloeser])
    sicher = [tid for tid, neu in plan.nachher.items() if tid in wenig.nachher and wenig.nachher[tid] == neu]
    immer = eintraege(plan, sicher)
    nur_alle = eintraege(plan, [tid for tid in plan.nachher if tid not in sicher])
    nur_dieser_hund = eintraege(wenig, [tid for tid in wenig.nachher if tid not in sicher])
    gesetzt, geaendert, frei = (immer[art] + nur_alle[art] for art in ("gesetzt", "geaendert", "frei"))
    faelle = [{"feld": f"{_DQ_UMFANG}{fall.ausloeser[0]}",
               "person": f"{starts[fall.ausloeser[0]]['vorname']} {starts[fall.ausloeser[0]]['nachname']}",
               "hund": starts[fall.ausloeser[0]]["rufname_hund"] or "diesem Hund",
               "nummern": ", ".join(_dq_start_text(starts[tid]) for tid in fall.betroffen)}
              for fall in plan.faelle]
    # Eine einzige Änderung: „Alle“ und „Nur Starts von <Hund>“ als Knöpfe, sonst die Wahl je Fall.
    als_knoepfe = len(faelle) == 1 and sum(
        wert != db.dq_wert(ergebnis_je_id.get(tid)) for tid, wert in wuensche.items()) == 1
    # Überschrift nach Eingabe und Folgen: Eine Rücknahme heißt nicht „Disqualifikation bestätigen“.
    geaendert_auf = {wert for tid, wert in wuensche.items() if wert != stand.get(tid)}
    ruecknahme = None in geaendert_auf or bool(frei)
    disqualifikation = bool(geaendert_auf - {None} or gesetzt or geaendert)
    titel = ("Änderungen bestätigen" if ruecknahme and disqualifikation
             else "Rücknahme bestätigen" if ruecknahme else "Disqualifikation bestätigen")
    if faelle and not als_knoepfe:  # der Knopf speichert mehr als die Auswahl, wenn auch etwas zurückgenommen wird
        knopf = "Alles so speichern" if ruecknahme else "Auswahl übernehmen"
    elif not frei and not geaendert:
        knopf = "Alle disqualifizieren"
    elif not gesetzt and not geaendert:
        knopf = "Alle zurücknehmen"
    else:
        knopf = "Alles so speichern"
    felder = _felder_weiterreichen(form) + [
        (f"{_DQ_ENDE}{tid}", wert or "") for tid, wert in plan.nachher.items() if tid in plan.weitere and tid in wuensche]
    return render_template(
        "dq_bestaetigen.html", veranstaltung=db.get_veranstaltung(conn),
        ziel_url=ziel_url, felder=felder, pruefwert=pruefwert, kennung=_dq_kennung_neu(),
        erneut=_DQ_BESTAETIGT in form,
        titel=titel, immer=immer, nur_alle=nur_alle, nur_dieser_hund=nur_dieser_hund,
        bleiben=[f"{_dq_start_text(starts[tid])}: {db.dq_wert_text(db.dq_wert(ergebnisse[tid]))}"
                 for tid in plan.bleiben],
        faelle=faelle, knopf=knopf, als_knoepfe=als_knoepfe, offene=offene_texte(ergebnis_je_id, set(plan.weitere)),
    ), None


def _dq_speichern(conn, einheiten: dict[int, tuple[tuple, tuple | None]], ziel_url: str, schreiben, offene_texte,
                  gesammelt: bool = False):
    """Fragt bei Bedarf nach (_dq_bestaetigen) und speichert: liefert (Bestätigungsseite, None) oder (None,
    Ergebnis von `schreiben(stand, freigabe)`). `stand`: Ergebniszeilen aller Starts je ID. `offene_texte`: siehe
    _dq_bestaetigen.
    Hat jemand anderes genau zwischen Prüfung und Schreiben etwas geändert, beginnt beides von vorn: Dann
    erscheint die Bestätigungsseite mit der neuen Liste bzw. die übliche Konfliktmeldung. Nach _DQ_VERSUCHE
    Versuchen zeigt _termin_erforderlich das Formular mit den Eingaben und einem Hinweis.
    Wird alles in EINER Transaktion geschrieben (`gesammelt` oder Bestätigungsseite), sperrt jeder Versuch die
    Ergebniszeilen vor dem Lesen: Was andere bis dahin speichern, steht im Stand und ergibt einen Konflikt."""
    for versuch in range(_DQ_VERSUCHE):
        if isinstance(conn, _EineTransaktion):
            conn.ergebnisse_sperren()
        elif gesammelt:
            db.ergebnisse_sperren(conn)
        stand = db.ergebnisse_je_teilnehmer(conn)
        seite, freigabe = _dq_bestaetigen(conn, einheiten, stand, ziel_url, bool(g.get("dq_seite_gilt")), offene_texte)
        if seite is not None:
            g.dq_gefragt = True
            return seite, None
        try:
            return None, schreiben(stand, freigabe)
        except _DqAbweichung:
            if versuch == _DQ_VERSUCHE - 1:
                raise
            # Das Zurücknehmen hat bei PostgreSQL auch die Wahl des Termin-Schemas zurückgenommen.
            db.oeffne_termin_postgres(conn, session["schema_name"])
            if g.get("dq_seite_gilt") and not conn.beanspruchen():  # auch der Verbrauch ist zurückgenommen
                raise _SeiteVerbraucht


def _zuletzt_geaendert_text(conn, teilnehmer_id: int, bereich: str) -> str:
    """UX-Test Web 12/2026 (W16): Zusatz zu einem Konflikttext, wer den Bereich (Disziplin bzw.
    db.BEREICH_STATUS) zuletzt und wann geändert hat - „ Zuletzt geändert: helfer, vor 2 Min.“. Den
    Benutzernamen sehen wie in der Ergebnistabelle (B6) nur Administratoren, die Zeit alle. Leer, wenn
    nichts gemerkt ist. Nur im seltenen Konfliktfall gelesen."""
    eintrag = (db.aenderungen_lesen(conn).get(teilnehmer_id) or {}).get(bereich)
    if not eintrag:
        return ""
    name, zeit = eintrag
    wer = f"{name}, " if session.get("ist_admin") else ""
    return f" Zuletzt geändert: {wer}{_vor_wann(zeit)}."


def _zeile_wieder_offen(conn, teilnehmer: dict, formular, ergebnis: dict, neue_po: bool, *, mit_haken: bool,
                        auch_neue: bool = False) -> _Konflikt:
    """_wieder_offen für eine abgeschickte Zeile der Tabelle bzw. den Bogen."""
    tid, disziplinen = teilnehmer["id"], _disziplinen_von(teilnehmer)
    geladen = _geladen_aus_formular(teilnehmer, formular)
    zeile = _ZeilenFormular(formular, tid)
    status = _status_neu(_feld_zu_text(zeile, "dq") == "1", _feld_zu_text(zeile, "abbruch"), _feld_zu_text(zeile, "dq_grund"))
    return _wieder_offen(
        conn, tid, {d: _disziplin_text_werte(zeile, d) for d in disziplinen}, _geladene_punkte(geladen, disziplinen),
        (status, geladen and _zustand_status(geladen)), geladen["offen"] if geladen else (), ergebnis, neue_po,
        mit_haken=mit_haken, auch_neue=auch_neue)


def _zeile_offene_texte(conn, teilnehmer: dict, formular, ergebnis: dict, neue_po: bool, *, mit_haken: bool,
                         folge: bool = False) -> list[str]:
    """Offene Konflikte einer Zeile bzw. des Bogens für die Bestätigungsseite (_offene_fuer_rueckfrage)."""
    konflikt = _zeile_wieder_offen(conn, teilnehmer, formular, ergebnis, neue_po, mit_haken=mit_haken, auch_neue=True)
    if not konflikt.offen:
        return []
    ohne_haken = mit_haken and _feld_zu_text(formular, f"{_HAKEN_FELD}{teilnehmer['id']}") != "1"
    geladen = _geladen_aus_formular(teilnehmer, formular)
    ersetzt = [] if ohne_haken else [
        einheit for einheit, stand in konflikt.offen.items() if (einheit in geladen["offen"] or not mit_haken)
        and geladen["punkte"].get(einheit, _zustand_status(geladen)) == stand]
    return _offene_fuer_rueckfrage(teilnehmer, konflikt, ersetzt,
                                   f"bleibt, der Haken „{_HAKEN_TEXT}“ fehlt" if ohne_haken
                                   else "bleibt, deine Eingabe wird nicht gespeichert", folge)


def _tabellen_filter(quelle=None, vorsatz: str = "") -> dict:
    """Filter aus der Adresse (GET und, über die Adresse des Speicher-Formulars, auch POST) oder aus den Feldern
    `vorsatz`<Name> eines Formulars."""
    quelle = request.args if quelle is None else quelle
    return {name: (quelle.get(vorsatz + name) or "").strip()[:laenge] for name, laenge in (("lk", 80), ("nr", 10), ("q", 80))}


def _tabelle_schreiben(conn, plaene: dict, ergebnis_je_id: dict,
                       freigabe: _DqFreigabe, *, mit_haken: bool) -> tuple[set, dict[int, _Konflikt]]:
    """Phase 2: Konfliktprüfung gegen den aktuellen DB-Stand und Schreiben. Liefert (IDs der
    Zeilen mit geschriebenen Werten, {id: was offen blieb}). Zuerst alle Status zusammen
    (_status_einheiten_schreiben, unabhängig von der Reihenfolge der Zeilen), dann die Punkte. Ab
    _TABELLE_SAMMELSPEICHERN_UEBER Zeilen alles in EINER Transaktion (ganz oder gar nicht; die Ergebniszeilen
    sperrt _dq_speichern vor dem Lesen, eine feste Reihenfolge der Zeilen gibt es hier nicht), sonst die
    Status in einer und die Punkte mit einem Commit je Wert. Punkte eines Starts, den dieses Speichern
    (mit) disqualifiziert, werden gespeichert und nur nicht gewertet; endet ein als disqualifiziert
    abgeschickter Start ohne Sperre, werden sie nicht gespeichert, sondern genannt (_ohne_sperre_text).
    `mit_haken`: Konfliktzeilen bekommen den Haken „Meinen Wert übernehmen“ (Tabelle, nicht Bogen).
    Ein einzelner Start (Seite je Teilnehmer, Bogen, Tabelle mit nur einer Zeile) wird vor jedem Schreiben von Punkten neu gelesen: Was jemand während
    dieses Speicherns einträgt, ist so noch ein Konflikt. Bei vielen Zeilen gilt der Stand vom Anfang (B19)."""
    gesammelt = _gesammelt_speichern(plaene)
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
    einheiten = _status_einheiten(plaene)
    gespeichert, status_konflikte, dq_plan = _status_einheiten_schreiben(
        conn, einheiten, ergebnis_je_id, freigabe, commit=not gesammelt)
    konflikte: dict[int, _Konflikt] = {}
    gesperrt = {tid for tid, plan in plaene.items() if _punkte_gesperrt(*plan["status"], neue_po=neue_po)}
    mitbetroffen = set(dq_plan.nachher) if dq_plan is not None else set()
    danach = db.ergebnisse_je_teilnehmer(conn) if gesperrt or mitbetroffen & set(status_konflikte) else {}
    ohne_sperre = {tid for tid in gesperrt
                   if not _punkte_gesperrt(*_status_tupel(danach.get(tid) or {}), neue_po=neue_po)}
    for tid, plan in plaene.items():
        ergebnis = ergebnis_je_id.get(tid) or {}
        status_neu, status_aktuell = plan["status"], _status_tupel(ergebnis)
        status_geladen = None if plan["geladen"] is None else _zustand_status(plan["geladen"])
        status = _Konflikt([], {})
        if tid in status_konflikte:
            text, ursache, stand = status_konflikte[tid], _FREMD, ergebnis
            if tid in mitbetroffen:  # Folge der eigenen Änderung an einem anderen Start: es gilt der Stand danach
                stand, ursache = danach.get(tid) or {}, _EIGEN
                text = _status_konflikt_text(stand, "wurde inzwischen geändert")
            elif db.BEREICH_STATUS in plan["ohne_haken"] and status_aktuell == status_geladen:
                ursache = _OHNE_HAKEN
                text = (f"Disqualifiziert/Abbruch: Deine Änderung ist nicht gespeichert, der Haken „{_HAKEN_TEXT}“ fehlt "
                        f"(aktuell: {_status_aktuell_text(ergebnis)}).")
            if _status_tupel(stand) != status_neu:
                if mit_haken and _status_tupel(stand)[0] and not status_neu[0]:
                    text += " Der Haken nimmt die Disqualifikation zurück."
                status = _offener_status(status_neu, status_geladen, _status_tupel(stand), neue_po, mit_haken)._replace(
                    texte=[text], ursachen=frozenset({ursache}))
        geschrieben, punkte = _punkte_schreiben(
            conn, tid, plan["zeile"], plan["werte"], plan["geladene_werte"],
            (lambda tid=tid: db.get_ergebnis(conn, tid) or {}) if len(plaene) == 1 else (lambda stand=ergebnis: stand), status_neu[0],
            extern_gesperrt=_extern_gesperrt(status_geladen, status_aktuell, neue_po), ohne_sperre=tid in ohne_sperre,
            ohne_haken=plan["ohne_haken"], commit=not gesammelt)
        if geschrieben:
            gespeichert.add(tid)
        if status.texte or punkte.texte:
            # Ohne eigene Ursache: nur Punkte, die wegen des Hakens „Disqualifiziert“ liegen blieben (ohne_sperre).
            ursachen = status.ursachen | punkte.ursachen or {_EIGEN if tid in mitbetroffen else _FREMD}
            konflikte[tid] = status._replace(texte=status.texte + punkte.texte, offen={**status.offen, **punkte.offen},
                                             ursachen=frozenset(ursachen))
    if gesammelt:
        conn.commit()
    _dq_folgen_merken(dq_plan)
    return gespeichert, konflikte


#: Sitzung: Text zu den noch offenen Starts vor dem letzten, für die Seite nach der Weiterleitung.
_OFFENE_DAVOR_SCHLUESSEL = "offene_davor"


def _letzter_start_hinweis() -> str:
    """Zusatz zur Bestätigung, wenn „Speichern, nächster Start“ beim letzten Start der Disziplin
    zurückgeführt hat (?letzter=1); sonst leer. Sind davor noch Starts offen, steht das dabei (_offene_davor_merken)."""
    if request.args.get("letzter") != "1":
        return ""
    gemerkt = session.pop(_OFFENE_DAVOR_SCHLUESSEL, None) or {}
    offene = gemerkt.get("text", "") if gemerkt.get("termin") == session.get("schema_name") else ""
    return f" Das war der letzte Start in dieser Disziplin.{offene}"


def _api_fehler(text: str, status: int, **kopfzeilen):
    antwort = jsonify({"fehler": text})
    antwort.status_code = status
    for name, wert in kopfzeilen.items():
        antwort.headers[name.replace("_", "-")] = wert
    return antwort


#: Fehlerseiten: Überschrift und Erklärung je Statuscode, nur feste Texte.
_FEHLERTEXTE = {
    400: ("Das hat nicht geklappt", "Die Anfrage war unvollständig oder nicht mehr gültig. Es wurde nichts gespeichert."),
    403: ("Kein Zugriff", "Dein Konto darf diese Seite nicht öffnen."),
    404: ("Seite nicht gefunden", "Diese Seite gibt es nicht oder nicht mehr."),
    405: ("Seite nicht gefunden", "Diese Adresse lässt sich nicht direkt öffnen."),
    413: ("Zu viele Daten", "Die Datei oder das Formular ist zu groß. Es wurde nichts gespeichert."),
    500: ("Fehler im Programm", "Beim Bearbeiten ist ein Fehler aufgetreten. Bitte nachsehen, ob deine Eingaben gespeichert "
                                "sind. Bleibt der Fehler, bitte den Administrator informieren."),
}


def _anfrage_von_eigener_seite() -> bool:
    """Hat nachweislich eine Seite dieser Anwendung das Formular abgeschickt? Ohne Angabe des Browsers: nein."""
    herkunft = request.headers.get("Sec-Fetch-Site")
    if herkunft is not None:
        return herkunft == "same-origin"
    try:
        return urlsplit(request.headers.get("Origin", "")).netloc == request.host
    except ValueError:  # keine gültige Adresse
        return False


def _eingaben_verpacken(eingaben: _Eingaben) -> str | None:
    """Ansicht und geänderte Eingaben der aktuellen Anfrage als signierter Text; None, wenn er zu groß würde."""
    if sum(len(name) + len(wert) for name, wert in eingaben.felder) > _EINGABEN_MAX_ZEICHEN:
        return None
    text = URLSafeTimedSerializer(app.secret_key, salt=_EINGABEN_SALZ).dumps({
        "ansicht": request.endpoint, "teile": request.view_args or {},
        "filter": {"von": request.args["von"][:20]} if "von" in request.args else {},
        "felder": eingaben.felder, "zeilen": eingaben.zeilen})
    return text if len(text) <= _EINGABEN_MAX_ZEICHEN else None


def _eingaben_auspacken(text: str) -> dict | None:
    """Gegenstück zu _eingaben_verpacken; None, wenn der Text fehlt, verändert oder älter als eine Sitzung ist."""
    if not text or len(text) > _EINGABEN_MAX_ZEICHEN:
        return None
    try:
        daten = URLSafeTimedSerializer(app.secret_key, salt=_EINGABEN_SALZ).loads(
            text, max_age=int(app.config["PERMANENT_SESSION_LIFETIME"].total_seconds()))
    except BadSignature:
        return None
    daten["felder"] = [(name, wert) for name, wert in daten["felder"]]
    return daten


def _anmeldeseite_mit_eingaben(eingaben: str | None, werte: list[tuple[str, str]], filter_: dict, fehler: str | None = None,
                               benutzername: str = "") -> str:
    return render_template("login.html", fehler=fehler, abgemeldet=False, benutzername=benutzername, abgelaufen=True,
                           eingaben=eingaben, filterfelder=[(_FILTER_FELD + name, wert) for name, wert in filter_.items() if wert],
                           **_eingaben_anzeige(werte))


def _eingaben_zurueck(conn, daten: dict, filter_: dict) -> str:
    """Seite nach der Anmeldung: Der Knopf zeigt das Formular zum Termin der Eingaben wieder an (ohne zu speichern), mit
    dem Suchfilter von vorher."""
    formular_termin = dict(daten["felder"]).get(_TERMIN_FELD, "")
    termin = next((t for t in db.liste_termine_postgres(conn) if t.schema_name == formular_termin and t.lesbar), None)
    return render_template(
        "eingaben_zurueck.html", termin=termin, felder=daten["felder"],
        **_eingaben_anzeige(_eingaben_ausgepackt(daten).werte),
        ziel_url=url_for(daten["ansicht"], **{**{name: wert for name, wert in filter_.items() if wert}, **daten["filter"],
                                              **daten["teile"]}))


def _fehlerseite(fehler: HTTPException):
    """Fehlerseite wie die übrigen Seiten, ohne Datenbank; Statuscode und Kopfzeilen (z. B. Allow) bleiben die der
    Ausnahme. Codes ohne eigenen Text und Ausnahmen mit eigener Antwort gibt der Handler unverändert weiter."""
    if fehler.response is not None or fehler.code not in _FEHLERTEXTE:
        return fehler
    titel, text = _FEHLERTEXTE[fehler.code]
    werte, seite = [], None
    if fehler.code == 403 and g.get("formular_veraltet"):  # Formular ohne gültiges Token (_csrf_pruefen)
        # Eingaben nur bis zu einer festen Größe auswerten.
        if (request.endpoint in _EINGABEN_ANSICHTEN and (request.content_length or 0) <= _EINGABEN_MAX_BYTES
                and _anfrage_von_eigener_seite()
                and sum(len(liste) for _, liste in request.form.lists()) <= _EINGABEN_MAX_FELDER):
            form = request.form
            if request.endpoint == "ergebnis_erfassen":
                form = _einzelseite_altes_formular(form, request.view_args["teilnehmer_id"], [
                    d for d in db.ALLE_DISZIPLINEN if f"suche_{d}" in form])
            eingaben = _eingaben_lesen(request.endpoint, form)
            werte = eingaben.werte
        if session.get("benutzername"):
            titel, text = "Nicht gespeichert", ("Diese Seite war veraltet. Es wurde nichts gespeichert. Bitte die Seite neu "
                                                "öffnen und die Eingaben wiederholen.")
        else:
            titel, text = "Nicht gespeichert", ("Deine Anmeldung ist abgelaufen. Es wurde nichts gespeichert. Bitte neu "
                                                "anmelden und die Eingaben wiederholen.")
            if werte:
                seite = _anmeldeseite_mit_eingaben(_eingaben_verpacken(eingaben), werte, _tabellen_filter())
    antwort = fehler.get_response()
    antwort.data = seite or render_template("fehlerseite.html", titel=titel, text=text, **_eingaben_anzeige(werte))
    antwort.content_type = "text/html; charset=utf-8"
    return antwort


@app.errorhandler(HTTPException)
def _http_fehler(fehler):
    """Unter /api/ immer JSON {"fehler": ...} statt der HTML-Fehlerseite; für alle übrigen
    Pfade eine Seite im Aussehen der Web-Oberfläche (_fehlerseite)."""
    if not request.path.startswith("/api/"):
        try:
            return _fehlerseite(fehler)
        except Exception:  # die Fehlerseite selbst darf nie scheitern
            app.logger.exception("Fehlerseite ließ sich nicht erstellen")
            titel, text = _FEHLERTEXTE.get(fehler.code, _FEHLERTEXTE[500])
            antwort = HTTPException.get_response(fehler)
            antwort.data = (f'<!DOCTYPE html><html lang="de"><meta charset="utf-8"><title>{titel}</title>'
                            f'<h1>{titel}</h1><p>{text}</p><p><a href="/">Zur Startseite</a></p></html>')
            antwort.content_type = "text/html; charset=utf-8"
            return antwort
    texte = {
        400: "Ungültige Anfrage.",
        401: "Anmeldung erforderlich.",
        403: "Keine Berechtigung.",
        404: "Nicht gefunden.",
        405: "Methode nicht erlaubt.",
        413: "Die Datei ist zu groß.",
    }
    antwort = _api_fehler(texte.get(fehler.code, "Anfrage fehlgeschlagen."), fehler.code or 500)
    erlaubt = fehler.get_response().headers.get("Allow")
    if erlaubt:
        antwort.headers["Allow"] = erlaubt
    return antwort
