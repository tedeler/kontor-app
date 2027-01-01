"""Buchungen mit Paperless abgleichen (Feature ``belegregeln``, D-380, ``spec/api/paperless.md`` 9).

Ein geordnetes Regelwerk sagt, wie Kontor zu einer Buchung Dokumente in Paperless findet und welche davon es vorschlägt:

- ``wenn``: Ausdruck über die Buchung (``ausdruck.py``, Kontext ``regel``),
- ``muster`` und ``suche``: Regexp über Empfänger, Verwendungszweck und Notiz und der Suchtext daraus,
- ``dokumente`` und ``sonst``: Ausdruck über die gefundenen Dokumente (Kontext ``dokument``, hier) und was gilt, wenn keins passt.

Es gilt die erste Regel, die Dokumente auswählt. ``vorschlagen`` ändert nichts; angehängt wird erst mit ``zuordnen``. Das Regelwerk ist
eine Einstellung (``meta``, in der Sicherung enthalten). Abfragen an Paperless laufen nie in einer offenen Transaktion.
"""

from __future__ import annotations

import datetime as dt
import difflib
import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from . import ausdruck, buch, dokumente, paperless
from .ausdruck import AusdruckFehler
from .validierung import ApiFehler

META = "paperless_regelwerk"
MAX_REGELN, MAX_BEGRIFFE = 50, 5
PLATZHALTER = ("treffer", "empfänger", "stichwort", "betrag")
_PLATZ = re.compile(r"\{([^{}]*)\}")

VORGABE: list[dict] = [
    {"name": "Amazon-Bestellung", "aktiv": True, "wenn": 'empf.search(r"amazon|amzn") or vwz.search(r"amazon|amzn")',
     "muster": r"\d{3}-\d{7}-\d{7}", "suche": "{treffer}", "tage_vor": None, "tage_nach": None,
     "dokumente": '"Rechnung" in tags', "sonst": "alle"},
    {"name": "Rechnungsnummer", "aktiv": True, "wenn": r'vwz.search(r"rechnung|\b(re|rg)[ .-]*nr")',
     "muster": r"\b(?:rechnung(?:s(?:nummer|[ -]*nr))?|(?:re|rg)[ .-]*nr)[ .:#-]*([a-z0-9/-]*\d{4,}[a-z0-9/-]*)", "suche": "{treffer}",
     "tage_vor": None, "tage_nach": None, "dokumente": "betrag_passt", "sonst": "keine"},
    {"name": "Händler und Betrag", "aktiv": True, "wenn": 'empfänger != ""', "muster": None, "suche": "{stichwort}", "tage_vor": 90,
     "tage_nach": 30, "dokumente": "betrag_passt", "sonst": "keine"},
]


# ====================================================================================== Ausdrücke über Dokumente


@dataclass
class Dokument:
    """Was ein Ausdruck von einem Dokument sieht."""
    titel: str
    inhalt: str = ""
    dateiname: str = ""
    korrespondent: str = ""
    typ: str = ""
    tags: list[str] = field(default_factory=list)
    betrag_passt: bool = False


FELDER = {"titel": ("text", "Titel"), "inhalt": ("text", "Text des Dokuments"), "dateiname": ("text", "Dateiname"),
          "korrespondent": ("text", "Korrespondent"), "typ": ("text", "Dokumenttyp"), "tags": ("tags", "Tags in Paperless"),
          "betrag_passt": ("bool", "Betrag der Buchung steht im Dokument")}
Pruefung = Callable[[Dokument], bool]


def _falten(s: str) -> str:
    return ausdruck._falten(s, False, True)[0]


class _Uebersetzer:
    """Rohbaum des gemeinsamen Parsers → Funktion über ``Dokument``; sammelt Fehler mit ihrer Stelle."""

    def __init__(self, quelle: str) -> None:
        self.q = quelle
        self.fehler: list[dict] = []

    def melden(self, n: dict, code: str, meldung: str) -> Pruefung:
        self.fehler.append(ausdruck._fehler(self.q, code, meldung, n["s"], n["e"]))
        return lambda d: False

    def feld(self, n: dict) -> str | None:
        name = n["name"].casefold() if n["k"] == "ident" else ""
        return name if name in FELDER else None

    def unbekannt(self, n: dict) -> Pruefung:
        if n["k"] != "ident":
            return self.melden(n, "operator_unpassend", "Hier wird ein Feld des Dokuments erwartet: " + ", ".join(FELDER) + ".")
        nahe = difflib.get_close_matches(n["name"].casefold(), list(FELDER), n=1, cutoff=0.6)
        return self.melden(n, "feld_unbekannt", f"Unbekanntes Feld „{n['name']}“."
                           + (f" Meinten Sie „{nahe[0]}“?" if nahe else " Es gibt: " + ", ".join(FELDER) + "."))

    def wahr(self, n: dict) -> Pruefung:
        k = n["k"]
        if k in ("und", "oder"):
            teile = [self.wahr(x) for x in n["teile"]]
            alle = all if k == "und" else any
            return lambda d: alle(t(d) for t in teile)
        if k == "nicht":
            x = self.wahr(n["x"])
            return lambda d: not x(d)
        if k == "bool":
            return lambda d, w=n["wert"]: w   # type: ignore[misc]
        if k == "methode":
            return self.methode(n)
        if k == "kette":
            return self.vergleich(n)
        if k == "ident":
            f = self.feld(n)
            if f == "betrag_passt":
                return lambda d: d.betrag_passt
            if f is None:
                return self.unbekannt(n)
            return self.melden(n, "kein_wahrheitswert", f"„{f}“ allein ist keine Bedingung, z. B. „\"Rechnung\" in {f}“.")
        return self.melden(n, "kein_wahrheitswert", "Dieser Teil ergibt keinen Wahrheitswert (True oder False).")

    @staticmethod
    def werte(f: str) -> Callable[[Dokument], list[str]]:
        return (lambda d: d.tags) if f == "tags" else (lambda d: [getattr(d, f)])

    def text(self, n: dict) -> str | None:
        if n["k"] == "str" and n["wert"]:
            return _falten(n["wert"])
        self.melden(n, "wert_ungueltig", "Text in Anführungszeichen erwartet.")
        return None

    def methode(self, n: dict) -> Pruefung:
        f = self.feld(n["obj"])
        if f is None:
            return self.unbekannt(n["obj"])
        if f == "betrag_passt" or n["name"] not in ausdruck.METHODEN or n["kwargs"]:
            return self.melden(n, "methode_unbekannt", "Erlaubt sind .startswith(\"…\"), .endswith(\"…\") und .search(r\"…\") an Texten und Tags.")
        t = self.text(n["args"][0]) if len(n["args"]) == 1 else None
        if t is None:
            return self.melden(n, "wert_ungueltig", f"„.{n['name']}()“ erwartet genau einen Text in Anführungszeichen.")
        werte = self.werte(f)
        if n["name"] != "search":
            return lambda d: any(getattr(_falten(w), n["name"])(t) for w in werte(d))
        a = n["args"][0]
        fehler = ausdruck.regex_pruefen(a["wert"])
        if fehler:
            return self.melden(a, fehler[0], fehler[2])
        muster = ausdruck._regex(ausdruck._muster_falten(a["wert"], True), False)
        return lambda d: any(muster.search(_falten(w)) is not None for w in werte(d))

    def vergleich(self, n: dict) -> Pruefung:
        (a, *rest), ops = n["terme"], n["ops"]
        b, op = rest[0], ops[0]
        if len(ops) > 1 or op not in ("in", "not in", "==", "!="):
            return self.melden(n, "operator_unpassend", "Erlaubt sind „==“, „!=“, „in“ und „not in“.")
        verneint = op in ("not in", "!=")
        if op in ("in", "not in") and a["k"] == "str":   # "Rechnung" in tags, "Muster" in inhalt
            treffer = self.enthalten(a, b)
        else:
            if a["k"] == "str":   # "Rechnung" == typ
                a, b = b, a
            treffer = self.gleich(a, b, op)
        return (lambda d: not treffer(d)) if verneint else treffer

    def enthalten(self, a: dict, b: dict) -> Pruefung:
        f, t = self.feld(b), self.text(a)
        if f is None:
            return self.unbekannt(b)
        if f == "betrag_passt":
            return self.melden(b, "operator_unpassend", "„betrag_passt“ steht allein.")
        if f == "tags":
            return lambda d: any(_falten(x) == t for x in d.tags)
        return lambda d: t is not None and t in _falten(getattr(d, f))

    def gleich(self, a: dict, b: dict, op: str) -> Pruefung:
        f = self.feld(a)
        if f is None:
            return self.unbekannt(a)
        if f == "betrag_passt" or (f == "tags" and op in ("==", "!=")):
            return self.melden(a, "operator_unpassend", "„betrag_passt“ steht allein." if f == "betrag_passt"
                               else "Tags prüfst du mit „\"Rechnung\" in tags“.")
        if op in ("==", "!=") and b["k"] == "str":
            soll = {_falten(b["wert"])}   # auch == ""
        else:
            liste = b.get("elemente") if b["k"] == "liste" and op in ("in", "not in") else [b] if op in ("in", "not in") else None
            if not liste:
                return self.melden(b, "wert_ungueltig", "Text in Anführungszeichen erwartet, bei „in“ auch mehrere: („A“, „B“).")
            soll = {t for x in liste if (t := self.text(x)) is not None}
        werte = self.werte(f)
        return lambda d: any(_falten(w) in soll for w in werte(d))


def uebersetzen(quelle: str) -> Pruefung:
    """Ausdruck über Dokumente; leer: jedes passt. Wirft ``AusdruckFehler``."""
    if not quelle.strip():
        return lambda d: True
    if len(quelle) > ausdruck.MAX_AUSDRUCK:
        raise AusdruckFehler([ausdruck._fehler(quelle, "zu_lang", f"Höchstens {ausdruck.MAX_AUSDRUCK} Zeichen.", 0, len(quelle))])
    u = _Uebersetzer(quelle)
    f = u.wahr(ausdruck._Parser(quelle, "regel").ganz())
    if u.fehler:
        raise AusdruckFehler(sorted(u.fehler, key=lambda x: (x["zeile"], x["spalte"])))
    return f


def sprache() -> dict:
    ops = {"text": ["==", "!=", "in", "not in", *ausdruck.METHODEN], "tags": ["in", "not in", *ausdruck.METHODEN], "bool": []}
    return {**ausdruck.sprache("regel"), "kontext": "dokument", "kwargs": [],
            "schluesselwoerter": {"logik": ["and", "or", "not", "in", "True", "False"]},
            "felder": [{"name": n, "kurz": None, "typ": t, "bezeichnung": b, "operatoren": ops[t], "werte": [], "nur_filter": False}
                       for n, (t, b) in FELDER.items()]}


def ausdruck_pruefen(quelle: str) -> dict:
    """Antwort von ``POST /api/ausdruck/pruefen`` im Kontext ``dokument``."""
    fehler: list[dict] = []
    try:
        uebersetzen(quelle)
    except AusdruckFehler as f:
        fehler = f.fehler
    return {"gueltig": not fehler, "fehler": fehler, "kanonisch": None if fehler else quelle.strip(), "baum": None, "baukasten_faehig": False,
            "hinweise": [], "datumsangaben": [], "freitext": [], "zusammenfassung": []}


# ====================================================================================== Regelwerk


@dataclass
class _Regel:
    d: dict
    wenn: dict          # Baum
    muster: Any | None
    dokumente: Pruefung


def _falsch(nr: int, feld: str, meldung: str, fehler: list[dict] | None = None) -> ApiFehler:
    return ApiFehler(422, "regelwerk_ungueltig", f"Regel {nr + 1}: {meldung}", {"regel": nr, "feld": feld, "meldung": meldung, "fehler": fehler or []})


def _regel(nr: int, d: dict, bez: ausdruck.Bezuege) -> _Regel:
    def versuchen(feld: str, f: Callable) -> Any:
        try:
            return f()
        except AusdruckFehler as x:
            raise _falsch(nr, feld, x.fehler[0]["meldung"], x.fehler) from None
    wenn = versuchen("wenn", lambda: ausdruck.uebersetzen(d["wenn"], "regel", bez).baum)
    muster = None
    if d["muster"] is not None:
        fehler = ausdruck.regex_pruefen(d["muster"])
        if fehler:
            raise _falsch(nr, "muster", fehler[2])
        muster = ausdruck._regex(d["muster"], False)
    for p in _PLATZ.findall(d["suche"]):
        if p not in PLATZHALTER:
            raise _falsch(nr, "suche", "Platzhalter gibt es nur als " + ", ".join(f"{{{x}}}" for x in PLATZHALTER) + ".")
        if p == "treffer" and muster is None:
            raise _falsch(nr, "suche", "{treffer} braucht einen regulären Ausdruck.")
    return _Regel(d, wenn, muster, versuchen("dokumente", lambda: uebersetzen(d["dokumente"])))


def regelwerk(con) -> dict:
    r = con.execute("SELECT wert FROM meta WHERE schluessel = ?", (META,)).fetchone()
    eigene = json.loads(r[0]) if r is not None else []
    return {"vorgabe": not eigene, "regeln": eigene or [dict(x) for x in VORGABE]}


def speichern(con, regeln: list[dict]) -> dict:
    """Ersetzt das ganze Regelwerk; eine leere Liste stellt die Vorgabe wieder her."""
    sauber = [{**x, "muster": x["muster"] or None, "dokumente": x["dokumente"].strip()} for x in regeln]
    bez = ausdruck.Bezuege.laden(con)
    for i, x in enumerate(sauber):
        _regel(i, x, bez)
    if sauber:
        con.execute("INSERT INTO meta (schluessel, wert) VALUES (?, ?) ON CONFLICT(schluessel) DO UPDATE SET wert = excluded.wert",
                    (META, json.dumps(sauber, ensure_ascii=False)))
    else:
        con.execute("DELETE FROM meta WHERE schluessel = ?", (META,))
    return regelwerk(con)


def wert_gueltig(wert: Any) -> bool:
    """Prüfung des gespeicherten Werts aus einer Sicherung: Form, nicht Bezüge (Konten können umbenannt sein)."""
    form = {"name": str, "aktiv": bool, "wenn": str, "muster": (str, type(None)), "suche": str, "tage_vor": (int, type(None)),
            "tage_nach": (int, type(None)), "dokumente": str, "sonst": str}
    try:
        regeln = json.loads(wert)
    except ValueError:
        return False
    return (isinstance(regeln, list) and 1 <= len(regeln) <= MAX_REGELN and all(
        isinstance(x, dict) and set(x) == set(form) and all(isinstance(x[k], t) for k, t in form.items())   # type: ignore[arg-type]
        and x["sonst"] in ("alle", "keine") for x in regeln))


# ====================================================================================== Suchen und auswählen


@dataclass
class _Buchung:
    sicht: ausdruck.Sicht
    betrag: int
    schon: set[int]


@dataclass
class Auftrag:
    """Alles, was die Abfrage von Paperless aus der Datenbank braucht."""
    buchungen: dict[int, _Buchung]
    regeln: list[_Regel]
    heute: dt.date


def vorbereiten(con, ids: list[int], heute: dt.date) -> Auftrag:
    buchungen = {b["id"]: b for b in buch.buchungen_laden(con, ids)}
    fehlend = [i for i in ids if i not in buchungen]
    if fehlend:
        raise ApiFehler(422, "referenz_unbekannt", "Unbekannte Buchungen.", {"buchung_ids": fehlend})
    bez = ausdruck.Bezuege.laden(con)
    regeln = [_regel(i, x, bez) for i, x in enumerate(regelwerk(con)["regeln"]) if x["aktiv"]]
    art_von = buch.kontoarten(con)
    aus = {}
    for i in ids:
        b = buchungen[i]
        s = ausdruck.sicht_aus_buchung(b, art_von)
        aus[i] = _Buchung(s, s.betrag or max((abs(x["betrag"]) for x in b["splits"]), default=0),
                          {r[0] for r in con.execute("SELECT p.paperless_id FROM dokument_buchung d JOIN dokument_paperless p"
                                                     " ON p.dokument_id = d.dokument_id WHERE d.buchung_id = ?", (i,))})
    return Auftrag(aus, regeln, heute)


def _betraege(cent: int) -> list[str]:
    euro, rest = divmod(cent, 100)
    return [f"{euro},{rest:02d}", f"{euro:,}".replace(",", ".") + f",{rest:02d}"] if cent else []


def _betrag_im_text(cent: int, text: str) -> bool:
    """Betrag als eigene Zahl, deutsch oder englisch geschrieben."""
    formen = _betraege(cent)
    formen += [f.translate(str.maketrans(",.", ".,")) for f in formen]
    return any(re.search(rf"(?<![\d.,]){re.escape(f)}(?![\d]|[.,]\d)", text) for f in dict.fromkeys(formen))


def _treffer(r: _Regel, s: ausdruck.Sicht) -> list[str]:
    """Fundstellen des Regexp: erste Gruppe, sonst alles. Banken brechen Nummern um, deshalb ersatzweise ohne Leerraum."""
    teile = [t for t in (s.empfaenger, s.verwendungszweck, s.notiz) if t]
    for texte in (teile, [re.sub(r"\s", "", t) for t in teile]):
        funde = [(m.group(1) if m.re.groups and m.group(1) is not None else m.group(0)).strip() for t in texte for m in r.muster.finditer(t)]   # type: ignore[union-attr]
        if any(funde):
            return [f for f in dict.fromkeys(funde) if f]
    return []


def _begriffe(r: _Regel, b: _Buchung) -> list[str]:
    woerter = [w for w in re.findall(r"[^\W\d_]{4,}", b.sicht.empfaenger or "") if w.casefold() not in paperless._KEIN_NAME]
    werte = {"empfänger": (b.sicht.empfaenger or "").strip(), "stichwort": woerter[0] if woerter else "", "betrag": next(iter(_betraege(b.betrag)), "")}
    noetig = set(_PLATZ.findall(r.d["suche"]))
    if any(not werte[p] for p in noetig - {"treffer"}):
        return []
    aus = []
    for t in _treffer(r, b.sicht) if r.muster is not None else [""]:
        aus.append(_PLATZ.sub(lambda m, t=t: {**werte, "treffer": t}[m.group(1)], r.d["suche"]).strip())   # type: ignore[misc]
    return [a for a in dict.fromkeys(aus) if a][:MAX_BEGRIFFE]


def _zeitraum(r: _Regel, datum: str) -> tuple[str | None, str | None]:
    tag = dt.date.fromisoformat(datum)
    vor, nach = r.d["tage_vor"], r.d["tage_nach"]
    return (None if vor is None else (tag - dt.timedelta(days=vor)).isoformat(),
            None if nach is None else (tag + dt.timedelta(days=nach)).isoformat())


def _anwenden(r: _Regel, b: _Buchung, suchen: Callable) -> dict:
    begriffe = _begriffe(r, b)
    gefunden: dict[int, dict] = {}
    gekuerzt = False
    for begriff in begriffe:
        treffer, mehr = suchen(begriff, *_zeitraum(r, b.sicht.datum or ""))
        gekuerzt |= mehr
        gefunden |= {t["paperless_id"]: t for t in treffer}
    passend = {i for i, t in gefunden.items() if r.dokumente(Dokument(
        t["titel"], t["inhalt"], t["dateiname"], t["korrespondent"] or "", t["typ"] or "", t["tags"], _betrag_im_text(b.betrag, t["inhalt"])))}
    gewaehlt = passend or (set(gefunden) if r.d["sonst"] == "alle" else set())
    grund = None if gewaehlt - b.schon else "schon_alle" if gewaehlt else "nichts_passt" if gefunden else "nichts_gefunden" if begriffe else "kein_begriff"
    tag = dt.date.fromisoformat(b.sicht.datum or "")

    def rang(t: dict) -> tuple:
        return t["paperless_id"] not in gewaehlt, abs((dt.date.fromisoformat(t["datum"]) - tag).days) if t["datum"] else 10_000, -t["paperless_id"]
    return {"regel": r.d["name"], "begriffe": begriffe, "grund": grund, "gekuerzt": gekuerzt, "dokumente": [
        {**{k: t[k] for k in ("paperless_id", "titel", "datum", "korrespondent", "typ", "tags")}, "schon": t["paperless_id"] in b.schon,
         "gewaehlt": t["paperless_id"] in gewaehlt} for t in sorted(gefunden.values(), key=rang)]}


_RANG = ("schon_alle", "nichts_passt", "nichts_gefunden", "kein_begriff")


def vorschlagen(client, a: Auftrag) -> list[dict]:
    """Je Buchung das Ergebnis der ersten Regel, die etwas auswählt; sonst das aussagekräftigste der übrigen."""
    gemerkt: dict[tuple, tuple[list[dict], bool]] = {}

    def suchen(*frage) -> tuple[list[dict], bool]:
        if frage not in gemerkt:
            gemerkt[frage] = client.belege_suchen(*frage)
        return gemerkt[frage]
    aus = []
    auswerter = ausdruck.Auswerter(a.heute)
    for bid, b in a.buchungen.items():
        bestes: dict = {"regel": None, "begriffe": [], "grund": "keine_regel", "gekuerzt": False, "dokumente": []}
        for r in a.regeln:
            if not auswerter.wahr(r.wenn, b.sicht):
                continue
            z = _anwenden(r, b, suchen)
            if z["grund"] in (None, "schon_alle"):
                bestes = z
                break
            if bestes["grund"] == "keine_regel" or _RANG.index(z["grund"]) < _RANG.index(bestes["grund"]):
                bestes = z
        aus.append({"buchung_id": bid, "datum": b.sicht.datum, "empfaenger": b.sicht.empfaenger, "verwendungszweck": b.sicht.verwendungszweck,
                    "betrag": b.sicht.regelbetrag, **bestes})
    return aus


def adressen_ergaenzen(con, zeilen: list[dict]) -> dict:
    """Adressen der Dokumente und was schon an den Buchungen hängt (D-382)."""
    belege = dokumente.belege_je_buchung(con, [z["buchung_id"] for z in zeilen])
    return {"buchungen": [{**z, "dokumente": paperless.treffer_ergaenzen(con, z["dokumente"]), "anhaenge": [
        {"id": d["id"], "dateiname": d["dateiname"], "paperless_id": d.get("paperless_id")} for d in belege.get(z["buchung_id"], [])]} for z in zeilen]}


# ====================================================================================== Anhängen


def zuordnung_pruefen(con, zuordnungen: list[dict]) -> set[int]:
    """Unbekannte Buchungen ablehnen; liefert die Dokumente, zu denen es noch keinen Verweis gibt."""
    ids = sorted({z["buchung_id"] for z in zuordnungen})
    vorhanden = {r[0] for r in con.execute("SELECT id FROM buchung WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(ids),))}
    if set(ids) - vorhanden:
        raise ApiFehler(422, "referenz_unbekannt", "Unbekannte Buchungen.", {"buchung_ids": [i for i in ids if i not in vorhanden]})
    pids = {p for z in zuordnungen for p in z["paperless_ids"]}
    return pids - {r[0] for r in con.execute("SELECT paperless_id FROM dokument_paperless")}


def angaben_holen(client, pids: Iterable[int]) -> dict[int, dict]:
    return {p: client.dokument(p) for p in sorted(pids)}


def zuordnen(con, zuordnungen: list[dict], angaben: dict[int, dict], zeitpunkt: str) -> dict:
    """Alles in einer Änderung (in ``protokolliert``). ``entfernen`` löst andere Anhänge nur von dieser Buchung (D-382); in Paperless bleibt
    jedes Dokument."""
    je: dict[int, set[int]] = {}
    for z in zuordnungen:
        for p in z["paperless_ids"]:
            je.setdefault(p, set()).add(z["buchung_id"])
    leer = {"titel": "", "mime_typ": "application/octet-stream", "groesse": 0}   # Verweis besteht schon, die Angaben zählen nicht
    for p, ids in sorted(je.items()):
        paperless.verweis_anlegen(con, p, angaben.get(p, leer), sorted(ids), zeitpunkt)
    entfernt = 0
    for z in zuordnungen:
        bleibt = {r[0] for r in con.execute("SELECT dokument_id FROM dokument_paperless WHERE paperless_id IN (SELECT value FROM json_each(?))",
                                            (json.dumps(z["paperless_ids"]),))}
        for d in set(z.get("entfernen") or ()) - bleibt:
            entfernt += con.execute("DELETE FROM dokument_buchung WHERE dokument_id = ? AND buchung_id = ?", (buch.sichere_id(d), z["buchung_id"])).rowcount
    return {"buchungen": len({z["buchung_id"] for z in zuordnungen}), "dokumente": len(je), "entfernt": entfernt}
