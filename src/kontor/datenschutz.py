"""Datenschutzmodus (Feature ``datenschutz-modus``, D-367, ``datenschutz.md``): Kontor ohne Kontostände und Einnahmen.

Der Zustand hängt am Gerät (``geraetesperre``). Im Modus gilt eine Positivliste: ``FREIGABEN`` nennt jeden Endpunkt, der
antworten darf, samt Prüfung vorher und Schwärzung nachher. Alles andere beantwortet die Hülle der Endpunkte in ``app.py``
mit 403 ``datenschutz_gesperrt`` – auch künftige Endpunkte, bis sie hier geprüft und eingetragen sind.

Geschützte Beträge erscheinen in Antworten als ``VERDECKT`` (ein Text, damit niemand versehentlich damit rechnet). Verdeckt ist
eine Buchung, wenn sie das eigene Vermögen erhöht oder eine Ertrags- oder Eigenkapitalkategorie berührt.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, NamedTuple

from . import ausdruck, buch
from .validierung import ApiFehler

VERDECKT = "verdeckt"
_BETRAG_IM_TEXT = re.compile(r"[-+−]?\d[\d.]*(?:,\d{2}(?!\d)|(?:,\d{1,2})?(?=\s*(?:€|EUR\b|Euro\b)))", re.IGNORECASE)
# Aktionen, die der Modus zulässt und deshalb auch zurücknehmen darf (``rueckgaengig`` = Wiederholen)
_ZURUECKNEHMBAR = {"kategorie_setzen", "mehrfach_kategorie", "mehrfach_tags", "kommentar_anlegen", "mehrfach_kommentar", "kette_bilden", "kette_loesen",
                   "kommentar_aendern", "mehrfach_aendern", "buchung_aendern", "vorschlag_entscheiden",
                   "mehrfach_vorschlag", "tag_anlegen", "regel_automatisch", "rueckgaengig"}


class Anfrage(NamedTuple):
    """Was die Prüfungen von einer Anfrage sehen."""
    pfad: dict[str, Any]
    abfrage: Any        # Starlette-QueryParams
    koerper: dict
    seit: int           # letzte Änderung des Buchbestands beim Eintritt in den Modus


class Freigabe(NamedTuple):
    nachher: Callable[[Any, Any], Any]
    vorher: Callable[[Any, Anfrage], None] | None = None


def gesperrt(meldung: str = "Im Datenschutzmodus gesperrt. Mit der Sperr-PIN öffnet sich die volle Anzeige.") -> ApiFehler:
    return ApiFehler(403, "datenschutz_gesperrt", meldung, {})


# ------------------------------------------------------------------ Schwärzen
def text_schwaerzen(x: Any) -> Any:
    """Ersetzt Geldbeträge in allen Texten einer Antwort."""
    if isinstance(x, str):
        return _BETRAG_IM_TEXT.sub("•••", x)
    if isinstance(x, list):
        return [text_schwaerzen(v) for v in x]
    if isinstance(x, dict):
        return {k: text_schwaerzen(v) for k, v in x.items()}
    return x


def _verdecken(d: dict, *felder: str) -> None:
    for f in felder:
        w = d.get(f)
        if isinstance(w, list):
            d[f] = [VERDECKT] * len(w)
        elif f in d and w is not None:
            d[f] = VERDECKT


def _ohne_aenderung(con, x: Any) -> Any:
    return x


def _nur_texte(con, x: Any) -> Any:
    return text_schwaerzen(x)


def _arten(con) -> dict[int, str]:
    """Kontoarten; „Unkategorisiert“ zählt eigens, weil dort auch offene Ausgaben liegen."""
    arten = dict(buch.kontoarten(con))
    r = con.execute("SELECT id FROM konto WHERE extern_id = ?", (buch.UNKATEGORISIERT,)).fetchone()
    if r is not None:
        arten[r["id"]] = "offen"
    return arten


def ist_verdeckt(b: dict, arten: dict[int, str]) -> bool:
    if any(arten.get(s["konto_id"]) in ("ertrag", "eigenkapital") for s in b["splits"]):
        return True
    return sum(s["betrag"] for s in b["splits"] if arten.get(s["konto_id"]) in buch.BESTAND) > 0


def _buchungen(con, x: Any) -> Any:
    """Schwärzt jede Buchung (erkennbar an ``splits``), gleich wie tief sie in der Antwort steckt."""
    arten = _arten(con)

    def gehe(v: Any) -> Any:
        if isinstance(v, list):
            return [gehe(y) for y in v]
        if not isinstance(v, dict):
            return v
        if isinstance(v.get("splits"), list):
            if "rest" in (v.get("kette") or {}):   # D-377: kann aus einer verdeckten Buchung stammen
                v = {**v, "kette": dict(v["kette"])}
                _verdecken(v["kette"], "rest")
            if not ist_verdeckt(v, arten):
                return v
            v = text_schwaerzen(v)
            _verdecken(v, "betrag")
            for s in v["splits"]:
                _verdecken(s, "betrag")
            return v
        return {k: gehe(y) for k, y in v.items()}
    return gehe(x)


def _liste(con, x: dict) -> dict:
    x = _buchungen(con, x)
    _verdecken(x, "summe", "salden")
    return x


def _suche(con, x: dict) -> dict:
    return {**_buchungen(con, x), "konten": text_schwaerzen(x["konten"])}


def _kontenuebersicht(con, x: dict) -> dict:
    for k in x["konten"]:
        if k["art"] != "aufwand":
            _verdecken(k, "saldo", "saldo_gesamt")
    _verdecken(x, "summe_bestand", "summe_gesamt")
    return x


def _kategorien(con, x: dict) -> dict:
    arten = buch.kontoarten(con)
    for k in x["kategorien"]:
        if arten.get(k["id"]) != "aufwand":
            _verdecken(k, "summe", "eigen", "verlauf")
    _verdecken(x["summen"], "einnahmen")
    _verdecken(x["unkategorisiert"], "summe")
    return x


def _erwartungen(con, x: dict) -> dict:
    def eintrag(e: dict) -> dict:
        if e.get("richtung") != "ausgabe":
            e = text_schwaerzen(e)
            _verdecken(e, "betrag", "gesamt", "guthaben", "offen_betrag", "vorzeichen_betrag")
            if isinstance(e.get("erstattung"), dict):
                e["erstattung"] = {k: VERDECKT if isinstance(v, int) and "betrag" in k else v
                                   for k, v in e["erstattung"].items()}
        return e
    if "eintraege" in x:
        x["eintraege"] = [eintrag(e) for e in x["eintraege"]]
        _verdecken(x, "summe_offen")
        return x
    return eintrag(x)


def _sync(con, x: Any) -> Any:
    def gehe(v: Any) -> None:
        for y in v.values() if isinstance(v, dict) else v if isinstance(v, list) else ():
            gehe(y)
        if isinstance(v, dict) and isinstance(v.get("saldo_abgleich"), dict):
            _verdecken(v["saldo_abgleich"], "bank_saldo", "kontor_saldo", "differenz")
    gehe(x)
    return text_schwaerzen(x)


def _aenderungen(con, x: Any) -> Any:
    """Änderungsprotokoll ohne Einzelheiten: Vorher und Nachher tragen ganze Buchungen, Kredite und Regeln."""
    if isinstance(x, list):
        return [_aenderungen(con, y) for y in x]
    if isinstance(x, dict):
        if "aktion" in x and "eintraege" in x:
            return {**text_schwaerzen({k: v for k, v in x.items() if k != "eintraege"}), "eintraege": []}
        return {k: _aenderungen(con, v) for k, v in x.items()}
    return x


def _monat(con, x: dict) -> dict:
    """Monatsbericht: Ausgaben ja, Einnahmen, Überschuss, Erstattungen und Kontostand nein."""
    _verdecken(x, "einnahmen")
    _verdecken(x["kennzahlen"], "einnahmen", "saldo", "sparquote_promille", "erstattungen", "ausgaben_brutto")
    for m in x["monate"]:
        _verdecken(m, "einnahmen")
    _verdecken(x["sonderposten"], "einnahmen")
    for e in x["sonderposten"]["eintraege"]:
        if e.get("art") == "einnahme":
            _verdecken(e, "betrag")
            e["verwendungszweck"] = text_schwaerzen(e.get("verwendungszweck"))
    x["kontostand"] = {"anfang": VERDECKT, "ende": VERDECKT, "tage": [], "werte": [], "tiefststand": None}
    return x


# ------------------------------------------------------------------ Prüfen vor der Ausführung
def _liste_pruefen(con, a: Anfrage) -> None:
    """Betrag als Filter oder Sortierung verriete verdeckte Beträge durch Ausprobieren."""
    q = a.abfrage
    if "betrag_min" in q or "betrag_max" in q or (q.get("sortierung") or "").lstrip("-") == "betrag":
        raise gesperrt("Nach Beträgen filtern und sortieren geht im Datenschutzmodus nicht.")

    def nennt_betrag(baum: Any) -> bool:
        if isinstance(baum, dict):
            return (baum.get("t") == "feld" and baum.get("name") == "betrag") or any(map(nennt_betrag, baum.values()))
        return isinstance(baum, list) and any(map(nennt_betrag, baum))
    for text in q.getlist("filter"):
        if text and nennt_betrag(ausdruck.filter_baum(con, text)):
            raise gesperrt("Nach Beträgen filtern und sortieren geht im Datenschutzmodus nicht.")


def _ids(a: Anfrage) -> list[int]:
    if "buchung_id" in a.pfad:
        return [a.pfad["buchung_id"]]
    ids = a.koerper.get("buchung_ids")
    return [i for i in ids if type(i) is int and abs(i) < 2 ** 63] if isinstance(ids, list) else []


def _verdeckte_bleiben(con, ids: list[int], arten: dict[int, str]) -> None:
    """Verdeckte Buchungen dürfen Ausgaben-Kategorien weder betreten noch verlassen: Deren Summe ist lesbar, die Differenz wäre
    der Betrag."""
    for b in buch.buchungen_laden(con, ids):
        if ist_verdeckt(b, arten) and any(arten.get(s["konto_id"]) == "aufwand" for s in b["splits"]):
            raise gesperrt("Diese Zuordnung würde einen verdeckten Betrag verraten. Dafür ist die volle Anzeige nötig.")


def _kategorie_pruefen(con, a: Anfrage) -> None:
    arten, ids, ziel = _arten(con), _ids(a), a.koerper.get("kategorie_id")
    art = arten.get(ziel) if type(ziel) is int else None
    if art is None:
        return   # unbekannt oder ungültig: der Endpunkt meldet es
    if art not in buch.KATEGORIEARTEN:
        raise gesperrt("Umbuchungen ändern Kontostände. Dafür ist die volle Anzeige nötig.")
    if art == "aufwand" and any(ist_verdeckt(b, arten) for b in buch.buchungen_laden(con, ids)):
        raise gesperrt("Eingänge lassen sich hier nur Einnahme-Kategorien zuordnen. Sonst ist die volle Anzeige nötig.")
    _verdeckte_bleiben(con, ids, arten)


def _vorschlag_pruefen(con, a: Anfrage) -> None:
    if a.koerper.get("aktion") != "annehmen":   # Annehmen lässt die Kategorie stehen, Ablehnen stellt die alte her
        _verdeckte_bleiben(con, _ids(a), _arten(con))


def _nur_felder(*erlaubt: str) -> Callable[[Any, Anfrage], None]:
    def pruefen(con, a: Anfrage) -> None:
        if set(a.koerper) - set(erlaubt):
            raise gesperrt("Im Datenschutzmodus lassen sich nur Kategorie, Tags, Kommentare und Status ändern.")
    return pruefen


def _ruecknahme_pruefen(con, a: Anfrage) -> None:
    """Nur Änderungen seit dem Eintritt in den Modus; ältere könnten Kontostände oder Zuordnungen verschieben."""
    ids = [a.pfad["aenderung_id"]] if "aenderung_id" in a.pfad else a.koerper.get("aenderung_ids")
    if not isinstance(ids, list) or not ids or any(type(i) is not int or i <= a.seit or i >= 2 ** 63 for i in ids):
        raise gesperrt("Zurücknehmen lassen sich hier nur Änderungen aus dem Datenschutzmodus.")
    for i in ids:
        r = con.execute("SELECT aktion FROM aenderung WHERE id = ?", (i,)).fetchone()
        if r is not None and r["aktion"] not in _ZURUECKNEHMBAR:
            raise gesperrt("Zurücknehmen lassen sich hier nur Änderungen aus dem Datenschutzmodus.")


# ------------------------------------------------------------------ Positivliste
_FREI = Freigabe(_ohne_aenderung)
_TEXTE = Freigabe(_nur_texte)
_B = "/api/buchungen/{buchung_id:int}"
FREIGABEN: dict[tuple[str, str], Freigabe] = {
    # Betrieb der Oberfläche, ohne Beträge
    **{("GET", p): _FREI for p in (
        "/api/status", "/api/bestand/stand", "/api/version", "/api/benutzer", "/api/update", "/api/geraet",
        "/api/anmeldung", "/api/tags", "/api/empfaenger", "/api/empfaenger/anzahlen",
        "/api/empfaenger/{empfaenger_id:int}/konten", "/api/ausdruck/sprache", "/api/geheimnisse/schutz",
        "/api/mail/abruf/stand", "/api/wiederkehrend/einstellungen")},
    **{("POST", p): _FREI for p in (
        "/api/geraet/entsperren", "/api/geraet/pin/vergessen", "/api/geraet/hintergrund", "/api/geraet/vordergrund",
        "/api/geraet/datenschutz", "/api/anmeldung/abmelden", "/api/ausdruck/pruefen", "/api/tags")},
    # Lesen mit Schwärzung
    **{("GET", p): _TEXTE for p in ("/api/konten", "/api/konten/{konto_id:int}", "/api/kategorien",
                                    "/api/benachrichtigungen", _B + "/dokumente")},
    ("POST", "/api/benachrichtigungen/{benachrichtigung_id:int}/gelesen"): _TEXTE,
    ("GET", "/api/kontenuebersicht"): Freigabe(_kontenuebersicht),
    ("GET", "/api/kategorien/uebersicht"): Freigabe(_kategorien),
    ("GET", "/api/buchungen"): Freigabe(_liste, _liste_pruefen),
    ("GET", _B): Freigabe(_buchungen),
    ("GET", "/api/suche"): Freigabe(_suche),
    ("GET", "/api/dubletten"): Freigabe(_buchungen),
    ("GET", "/api/erwartungen"): Freigabe(_erwartungen),
    ("GET", "/api/erwartungen/{erwartung_id:int}"): Freigabe(_erwartungen),
    ("GET", "/api/sync/status"): Freigabe(_sync),
    ("GET", "/api/aenderungen"): Freigabe(_aenderungen),
    ("GET", "/api/berichte/monat"): Freigabe(_monat),
    ("GET", "/api/berichte/preise"): _FREI,
    ("GET", "/api/berichte/trends"): _FREI,
    # Zuordnen
    ("PUT", _B + "/kategorie"): Freigabe(_buchungen, _kategorie_pruefen),
    ("POST", "/api/buchungen/mehrfach/kategorie"): Freigabe(_buchungen, _kategorie_pruefen),
    ("POST", "/api/buchungen/mehrfach/tags"): Freigabe(_buchungen),
    ("PATCH", _B): Freigabe(_buchungen, _nur_felder("status", "tag_ids")),
    ("POST", "/api/buchungen/mehrfach/aendern"): Freigabe(_buchungen, _nur_felder("buchung_ids", "status")),
    ("POST", _B + "/vorschlag"): Freigabe(_buchungen, _vorschlag_pruefen),
    ("POST", "/api/buchungen/mehrfach/vorschlag"): Freigabe(_buchungen, _vorschlag_pruefen),
    ("POST", _B + "/kommentare"): Freigabe(_buchungen),
    ("POST", "/api/buchungen/mehrfach/kommentar"): Freigabe(_buchungen),
    ("PATCH", "/api/kommentare/{kommentar_id:int}"): Freigabe(_buchungen),
    ("POST", "/api/buchungen/mehrfach/verketten"): _FREI,   # D-377: nur IDs
    ("POST", "/api/buchungen/mehrfach/kette-loesen"): _FREI,
    ("POST", "/api/aenderungen/rueckgaengig"): Freigabe(_aenderungen, _ruecknahme_pruefen),
    ("POST", "/api/aenderungen/{aenderung_id:int}/rueckgaengig"): Freigabe(_aenderungen, _ruecknahme_pruefen),
}


def vorher(con, methode: str, vorlage: str, a: Anfrage) -> None:
    f = FREIGABEN.get((methode, vorlage))
    if f is None:
        raise gesperrt()
    if f.vorher is not None:
        f.vorher(con, a)


def nachher(con, methode: str, vorlage: str, ergebnis: Any) -> Any:
    return FREIGABEN[(methode, vorlage)].nachher(con, ergebnis)


__all__ = ["FREIGABEN", "VERDECKT", "Anfrage", "gesperrt", "ist_verdeckt", "nachher", "text_schwaerzen", "vorher"]
