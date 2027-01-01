"""Verrechnungskonto aus CSV in Paperless (Feature ``kontoumsaetze-csv``, D-381, ``kontoumsaetze.md``).

Je Konto und Kalenderjahr eine Datei; ein neuer Export ersetzt sie als neue Dateiversion. Jeder Umsatz wird einmal gebucht, erkannt an
seiner ``umsatz_id``, gegen „Unkategorisiert“: Kategorien, Bestände und Kurse führt das Einlesen nicht. Steht die Gegenseite einer Ein-
oder Auszahlung schon auf einem anderen Bestandskonto, entsteht eine Umbuchung, wenn die IBAN es belegt und beide Seiten nur diese eine
Möglichkeit haben. Alles andere wird normal gebucht und genannt.

Die Kennung eines Umsatzes ist ``<quelle>:<Ziffern>``; die Quelle wählt der Export (D-384).

Fehlertexte nennen nie Werte aus der Datei, nur Spalten und Zeilennummern.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
from collections import defaultdict
from dataclasses import dataclass

from . import auszug, buch, kontonamen, pflege
from .auszug import AuszugFehler
from .buch import BESTAND
from .text import iban_gueltig
from .validierung import ApiFehler

# Vorsätze der Kennungen anderer Herkunft; jeder andere Vorsatz gehört zu einem Auszug (D-384)
ANDERE = ("alf", "bank", "gnc", "kmy", "kontor", "paypal", "saldo")
_QUELLE = rf"(?!(?:{'|'.join(ANDERE)}):)[a-z][a-z0-9+-]{{0,39}}"
# dasselbe in SQL, für die Tabelle ``buchung_extern x``
_FREMD_SQL = "substr(x.extern_id, 1, instr(x.extern_id, ':') - 1) NOT IN (" + ", ".join(f"'{a}'" for a in ANDERE) + ")"
UMSATZ_SQL = f"(x.extern_id GLOB '[a-z]*:[0-9]*' AND {_FREMD_SQL})"
ANFANG_SQL = f"(x.extern_id GLOB '[a-z]*:anfang:*' AND {_FREMD_SQL})"
SPALTEN = ("umsatz_id", "iban", "buchungstag", "valuta", "betrag", "waehrung", "art", "gegenpartei_name", "gegenpartei_iban",
           "verwendungszweck", "isin", "wkn", "wertpapier", "saldo")
TAGE = 5   # Abstand der beiden Seiten einer Umbuchung
TRENNER = " · "
_BETRAG = re.compile(r"(-?)([0-9]{1,12}),([0-9]{2})")
_DATUM = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_KENNUNG = re.compile(_QUELLE + r":[0-9]{1,40}")
_EIGENE = re.compile(_QUELLE + r":(?:[0-9]|anfang:)")
_FORM = {"umsatz_id": "keine Kennung der Form <quelle>:<Ziffern>", "betrag": "kein Betrag der Form 1234,56",
         "saldo": "kein Betrag der Form 1234,56", "buchungstag": "kein Tag der Form JJJJ-MM-TT", "valuta": "kein Tag der Form JJJJ-MM-TT",
         "iban": "keine gültige IBAN", "gegenpartei_iban": "keine gültige IBAN"}


def ist_umsatz(extern_id: str) -> bool:
    """Stammt die Kennung aus einem Auszug (Umsatz oder Anfangsbestand)?"""
    return _EIGENE.match(extern_id) is not None


@dataclass
class Umsatz:
    kennung: str
    datum: str
    betrag: int         # Cent
    art: str
    gegenpartei: str
    gegen_iban: str | None
    zweck: str
    isin: str
    wkn: str
    wertpapier: str
    saldo: int | None   # danach

    @property
    def empfaenger(self) -> str:
        return (self.gegenpartei or self.wertpapier)[:200]

    @property
    def text(self) -> str:
        """Jeder Teil einmal; der Verwendungszweck besteht selbst schon aus Teilen."""
        aus: dict[str, str] = {}
        for teil in (self.art, self.wertpapier, *self.zweck.split(TRENNER), self.isin):
            if teil.strip():
                aus.setdefault(teil.strip().casefold(), teil.strip())
        return TRENNER.join(aus.values())[:10000]


@dataclass
class Auszug:
    iban: str
    umsaetze: list[Umsatz]
    luecken: int        # Zeilen, an denen der Saldo nicht zur vorigen Zeile passt

    @property
    def von(self) -> str:
        return self.umsaetze[0].datum

    @property
    def bis(self) -> str:
        return self.umsaetze[-1].datum

    @property
    def vorher(self) -> int | None:
        u = self.umsaetze[0]
        return None if u.saldo is None else u.saldo - u.betrag


# ================================================================ Lesen


def _falsch(zeile: int, spalte: str, was: str) -> AuszugFehler:
    return AuszugFehler(f"Zeile {zeile}: „{spalte}“ {was}.")


def _cent(text: str) -> int | None:
    m = _BETRAG.fullmatch(text)
    if m is None:
        return None
    wert = int(m[2]) * 100 + int(m[3])
    return -wert if m[1] else wert


def _tag(text: str) -> str | None:
    try:
        return dt.date.fromisoformat(text).isoformat() if _DATUM.fullmatch(text) else None
    except ValueError:
        return None


def _iban(text: str) -> str | None:
    return text if iban_gueltig(text) else None


_LESEN = {"umsatz_id": lambda t: t if _KENNUNG.fullmatch(t) else None, "betrag": _cent, "saldo": _cent, "buchungstag": _tag, "valuta": _tag,
          "iban": _iban, "gegenpartei_iban": _iban}
_FREIWILLIG = ("valuta", "gegenpartei_name", "gegenpartei_iban", "isin", "wkn", "wertpapier", "saldo")


def _zeilen(roh: bytes) -> list[tuple[int, dict[str, str]]]:
    """Zeilennummer (der ersten Textzeile) und Felder nach Spaltennamen."""
    try:
        leser = csv.reader(io.StringIO(roh.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
        kopf = [k.strip() for k in next(leser, [])]
        fehlend = [s for s in SPALTEN if s not in kopf]
        if fehlend:
            raise AuszugFehler("Es fehlen Spalten der Kontoumsätze: " + ", ".join(fehlend) + ".")
        aus = []
        nr = leser.line_num + 1
        for z in leser:
            if len(z) != len(kopf):
                raise AuszugFehler(f"Zeile {nr} hat eine andere Zahl von Feldern als die Kopfzeile.")
            aus.append((nr, {k: " ".join(w.split()) for k, w in zip(kopf, z) if k in SPALTEN}))
            nr = leser.line_num + 1
        return aus
    except UnicodeDecodeError:
        raise AuszugFehler("Die Datei ist nicht als UTF-8 gespeichert.") from None
    except csv.Error:
        raise AuszugFehler(f"Die Datei ist ab Zeile {leser.line_num} keine lesbare CSV.") from None


def _umsatz(nr: int, z: dict[str, str]) -> Umsatz:
    w: dict = {}
    for spalte in SPALTEN:
        text = z[spalte]
        if not text and spalte in _FREIWILLIG:
            w[spalte] = None
        elif not text:
            raise _falsch(nr, spalte, "ist leer")
        else:
            w[spalte] = _LESEN.get(spalte, str)(text)
            if w[spalte] is None:
                raise _falsch(nr, spalte, "ist " + _FORM[spalte])
    if w["waehrung"] != "EUR":
        raise _falsch(nr, "waehrung", "ist nicht EUR")
    return Umsatz(w["umsatz_id"], w["buchungstag"], w["betrag"], w["art"], w["gegenpartei_name"] or "", w["gegenpartei_iban"],
                  w["verwendungszweck"], w["isin"] or "", w["wkn"] or "", w["wertpapier"] or "", w["saldo"])


def lesen(roh: bytes) -> Auszug:
    """Datei zerlegen und prüfen; maßgeblich ist die Kopfzeile."""
    umsaetze: list[Umsatz] = []
    gesehen: set[str] = set()
    iban = ""
    luecken = 0
    for nr, z in _zeilen(roh):
        u = _umsatz(nr, z)
        vor = umsaetze[-1] if umsaetze else None
        iban = iban or z["iban"]
        if z["iban"] != iban:
            raise _falsch(nr, "iban", "nennt ein anderes Konto als die Zeilen davor")
        if u.kennung in gesehen:
            raise _falsch(nr, "umsatz_id", "kommt in der Datei schon vor")
        if vor is not None and u.datum < vor.datum:
            raise _falsch(nr, "buchungstag", "liegt vor dem Tag der vorigen Zeile (älteste zuerst)")
        if vor is not None and (u.saldo is None) != (vor.saldo is None):
            raise _falsch(nr, "saldo", "ist nur in einem Teil der Zeilen gefüllt")
        luecken += vor is not None and _bricht(vor, u)
        gesehen.add(u.kennung)
        umsaetze.append(u)
    if not umsaetze:
        raise AuszugFehler("Die Datei enthält keine Umsätze.")
    return Auszug(iban, umsaetze, luecken)


def _bricht(vor: Umsatz, u: Umsatz) -> bool:
    return vor.saldo is not None and u.saldo is not None and u.saldo != vor.saldo + u.betrag


def _jahreswechsel(auszuege: list[Auszug]) -> list[Auszug]:
    """Auszüge, deren erster Saldo nicht an den letzten des Vorjahres (selbes Konto) anschließt."""
    letzte: dict[tuple[str, int], Auszug] = {}
    for a in sorted(auszuege, key=lambda a: a.bis):
        letzte[a.iban, int(a.bis[:4])] = a
    return [a for a in auszuege if (v := letzte.get((a.iban, int(a.von[:4]) - 1))) is not None and _bricht(v.umsaetze[-1], a.umsaetze[0])]


# ================================================================ Übersicht


def konten(con) -> list[dict]:
    """Konten, die aus Auszügen gefüllt werden: einziges Bestandskonto einer Buchung mit einer solchen Kennung."""
    ph = buch._platzhalter(len(BESTAND))
    return [dict(r) for r in con.execute(
        "SELECT k.id AS konto_id, k.name, k.iban FROM konto k WHERE k.iban IS NOT NULL AND k.id IN ("
        " SELECT MIN(s.konto_id) FROM split s JOIN konto x ON x.id = s.konto_id WHERE x.art IN (" + ph + ")"
        " AND s.buchung_id IN (SELECT x.buchung_id FROM buchung_extern x WHERE " + UMSATZ_SQL + " OR " + ANFANG_SQL + ")"
        " GROUP BY s.buchung_id HAVING COUNT(DISTINCT s.konto_id) = 1) ORDER BY k.id", tuple(BESTAND))]


def _freie_konten(con) -> list[dict]:
    """Bestandskonten ohne IBAN, die ein Auszug füllen könnte (kein PayPal-Konto, kein Darlehenskonto)."""
    return [dict(r) for r in con.execute(
        f"SELECT id AS konto_id, name FROM konto WHERE art IN ({buch._platzhalter(len(BESTAND))}) AND iban IS NULL AND NOT geschlossen"
        " AND COALESCE(extern_id, '') NOT LIKE 'paypal:konto:%' AND id NOT IN (SELECT konto_id FROM kredit)"
        " AND id NOT IN (SELECT konto_id FROM sync_konto_zustand) ORDER BY name, id", tuple(BESTAND))]


def sicht(con, eingerichtet: bool) -> dict:
    return {"konten": konten(con), "frei": _freie_konten(con), "paperless": eingerichtet}


def _konto_zu(con, iban: str) -> int | None:
    r = con.execute("SELECT id FROM konto WHERE iban = ?", (iban,)).fetchone()
    return None if r is None else r["id"]


def _mit_bankabruf(con, iban: str) -> bool:
    """Kennt der Bankabruf dieses Konto? Dann kämen seine Umsätze doppelt."""
    return con.execute("SELECT 1 FROM sync_konto_zustand WHERE iban = ? OR konto_id = ?", (iban, _konto_zu(con, iban))).fetchone() is not None \
        or con.execute("SELECT 1 FROM buchung_extern WHERE extern_id >= ? AND extern_id < ?", (f"bank:{iban}:", f"bank:{iban};")).fetchone() is not None


def auszuege_sicht(con, dateien: list[dict]) -> list[dict]:
    """Alle Dateien mit ihrem Stand, abgeleitet aus dem Buchbestand."""
    gelesen: dict[int, Auszug] = {}
    fehler: dict[int, str] = {}
    for d in dateien:
        try:
            if d["roh"] is None:
                raise AuszugFehler(d["fehler"])
            gelesen[d["paperless_id"]] = lesen(d["roh"])
        except AuszugFehler as f:
            fehler[d["paperless_id"]] = str(f)
    wechsel = {id(a) for a in _jahreswechsel(list(gelesen.values()))}
    gebucht = auszug.gebuchte(con, [u.kennung for a in gelesen.values() for u in a.umsaetze])
    aus = []
    for d in dateien:
        zeile = {k: d[k] for k in ("paperless_id", "titel", "datum")} | {
            "stand": "ungueltig", "hinweis": fehler.get(d["paperless_id"]), "von": None, "bis": None, "umsaetze": 0, "neu": 0, "iban": None,
            "konto_id": None, "bankabruf": False}
        a = gelesen.get(d["paperless_id"])
        if a is not None:
            neu = sum(u.kennung not in gebucht for u in a.umsaetze)
            zeile |= {"stand": auszug.stand(neu, len(a.umsaetze)), "hinweis": _hinweis(a, id(a) in wechsel), "von": a.von, "bis": a.bis,
                      "umsaetze": len(a.umsaetze), "neu": neu, "iban": a.iban, "konto_id": _konto_zu(con, a.iban),
                      "bankabruf": _mit_bankabruf(con, a.iban)}
        aus.append(zeile)
    return aus


def _hinweis(a: Auszug, wechsel: bool) -> str | None:
    teile = []
    if a.luecken:
        teile.append(f"An {a.luecken} {'Stelle' if a.luecken == 1 else 'Stellen'} passt der Saldo nicht zur vorigen Zeile; vielleicht fehlen Umsätze.")
    if wechsel:
        teile.append("Der Anfang schließt nicht an den letzten Saldo des Vorjahres an.")
    return " ".join(teile) or None


# ================================================================ Einlesen


def _konten_holen(con, ibans: list[str], wahl: list[dict]) -> dict[str, int]:
    """IBAN → Konto. Für unbekannte gilt ``wahl``: ein neues Konto (``name``) oder ein vorhandenes ohne IBAN (``konto_id``)."""
    gewaehlt = {w["iban"]: w for w in wahl}
    aus: dict[str, int] = {}
    for iban in ibans:
        if _mit_bankabruf(con, iban):
            raise ApiFehler(409, "kontoumsaetze_bankabruf", "Dieses Konto füllt schon der Bankabruf; seine Umsätze kämen doppelt.")
        kid = _konto_zu(con, iban)
        if kid is None:
            w = gewaehlt.get(iban)
            if w is None:
                raise ApiFehler(409, "kontoumsaetze_iban_unbekannt", "Zu einem Auszug gibt es noch kein Konto. Bitte das Konto dafür wählen.")
            if "name" in w:
                name = kontonamen.freier_name(con, w["name"], "girokonto", None)
                kid = buch.konto_anlegen(con, {"name": name, "art": "girokonto", "iban": iban})["id"]
            else:
                kid = w["konto_id"]
                if kid not in {k["konto_id"] for k in _freie_konten(con)}:
                    raise ApiFehler(409, "kontoumsaetze_konto_falsch", "Das gewählte Konto muss ein offenes Bestandskonto ohne IBAN sein.")
                buch.konto_aendern(con, kid, {"iban": iban})
        aus[iban] = kid
    return aus


class _Lauf:
    """Die Auszüge eines Kontos, älteste zuerst."""

    def __init__(self, con, konto: int, auszuege: list[Auszug]) -> None:
        self.con, self.konto, self.auszuege = con, konto, auszuege
        self.umsaetze = {u.kennung: u for a in auszuege for u in a.umsaetze}
        self.gebucht = auszug.gebuchte(con, self.umsaetze)
        self.neue = sorted((u for k, u in self.umsaetze.items() if k not in self.gebucht), key=lambda u: u.datum)
        self.umgebucht = 0

    def buchen(self, quellen: set[int]) -> None:
        """Neue Umsätze buchen. Was von Hand schon auf dieses Konto umgebucht ist, bekommt nur die Kennung."""
        schon = self._schon_umgebucht(quellen) if self.neue else {}
        unk = buch.unkategorisiert_id(self.con) if self.neue else 0
        for u in self.neue:
            if u.kennung in schon:
                self.con.execute("INSERT INTO buchung_extern (buchung_id, extern_id) VALUES (?, ?)", (schon[u.kennung], u.kennung))
                self.gebucht[u.kennung] = schon[u.kennung]
                self.umgebucht += 1
                continue
            self.gebucht[u.kennung] = buch.buchung_einfuegen(
                self.con, u.datum, buch.empfaenger_bestimmen(self.con, u.empfaenger) if u.empfaenger else None, u.text, "importiert",
                [{"konto_id": self.konto, "betrag": u.betrag}, {"konto_id": unk, "betrag": -u.betrag}], (), [u.kennung], gegen_iban=u.gegen_iban)

    def _schon_umgebucht(self, quellen: set[int]) -> dict[str, int]:
        """Umbuchungen auf dieses Konto, deren Seite hier noch kein Umsatz belegt (Betrag gleich, höchstens ``TAGE`` entfernt). Für den
        Kontostand ist gleich, welche von mehreren gleichen es ist; es gilt die nächstgelegene."""
        art_von = buch.kontoarten(self.con)
        vergeben = set(self.gebucht.values())
        ids = [r["buchung_id"] for r in self.con.execute("SELECT DISTINCT buchung_id FROM split WHERE konto_id = ?", (self.konto,))
               if r["buchung_id"] not in vergeben]
        frei: dict[int, list[tuple[dt.date, int]]] = defaultdict(list)
        for teil in buch._stueckweise(ids):
            for b in buch.buchungen_laden(self.con, teil, art_von=art_von):
                andere = {s["konto_id"] for s in b["splits"]} - {self.konto}
                belegt = sum(ist_umsatz(x) for x in b["extern_ids"])
                # Zwischen zwei Konten mit Auszügen trägt die Umbuchung zwei Kennungen; eine davon gehört der anderen Seite
                if andere and all(art_von[k] in BESTAND for k in andere) and belegt <= len(andere & quellen) and belegt < 2:
                    frei[sum(s["betrag"] for s in b["splits"] if s["konto_id"] == self.konto)].append((dt.date.fromisoformat(b["datum"]), b["id"]))
        aus = {}
        for u in self.neue:
            tag = dt.date.fromisoformat(u.datum)
            nah = min(frei[u.betrag], key=lambda x: (abs((x[0] - tag).days), x), default=None)
            if nah is not None and abs((nah[0] - tag).days) <= TAGE:
                frei[u.betrag].remove(nah)
                aus[u.kennung] = nah[1]
        return aus

    def andere(self) -> int:
        """Buchungen auf dem Konto, die aus keinem Auszug stammen."""
        return self.con.execute(
            "SELECT COUNT(DISTINCT s.buchung_id) FROM split s WHERE s.konto_id = ? AND NOT EXISTS (SELECT 1 FROM buchung_extern x"
            f" WHERE x.buchung_id = s.buchung_id AND ({UMSATZ_SQL} OR {ANFANG_SQL}))", (self.konto,)).fetchone()[0]

    def anfang_setzen(self) -> str:
        """Stand vor der ältesten Zeile als Anfangsbestand; ein älterer Auszug ersetzt ihn. Ergebnis: was geschehen ist."""
        erster = self.auszuege[0]
        r = self.con.execute(f"SELECT x.buchung_id FROM buchung_extern x WHERE {ANFANG_SQL} AND substr(x.extern_id, instr(x.extern_id, ':')) = ?",
                             (f":anfang:{erster.iban}",)).fetchone()
        alt = None if r is None else buch.buchung_lesen(self.con, r["buchung_id"])
        if (alt is not None and erster.von >= alt["datum"]) or self._gibt_aeltere(erster.von):
            return "unveraendert"
        if alt is not None and buch.ist_gesperrt(alt):
            return "gesperrt"
        if alt is not None:
            buch.buchung_entfernen(self.con, alt["id"])
        if erster.vorher is None:
            return "ohne_saldo"
        if alt is None and self.andere():
            return "andere"
        if alt is None and not erster.vorher:
            return "unnoetig"
        auszug.anfang_buchen(self.con, self.konto, erster.von, erster.vorher, "Anfangsbestand",
                            f"{erster.umsaetze[0].kennung.split(':')[0]}:anfang:{erster.iban}")
        return "gesetzt" if alt is None else "ersetzt"

    def _gibt_aeltere(self, tag: str) -> bool:
        """Gibt es ältere Umsätze aus einem Auszug, der jetzt nicht dabei ist?"""
        jetzt = set(self.gebucht.values())
        return any(r["id"] not in jetzt for r in self.con.execute(
            "SELECT b.id FROM buchung b JOIN split s ON s.buchung_id = b.id JOIN buchung_extern x ON x.buchung_id = b.id WHERE s.konto_id = ?"
            f" AND b.datum < ? AND {UMSATZ_SQL}",
            (self.konto, tag)))

    def kontostand(self) -> dict | None:
        """Letzter Saldo gegen den Stand in Kontor am selben Tag. Umbuchungen tragen den Tag der anderen Bank: Die Umsätze der gewählten
        Dateien zählen deshalb immer mit, und ein fremder Umsatz aus den letzten Tagen der Datei gehört in die des Folgejahres."""
        letzter = max(self.auszuege, key=lambda a: a.bis)
        if letzter.umsaetze[-1].saldo is None:
            return None
        eigene = set(self.gebucht.values())
        ende = (dt.date.fromisoformat(letzter.bis) - dt.timedelta(days=TAGE)).isoformat()
        spaeter = {r["buchung_id"] for r in self.con.execute(
            "SELECT x.buchung_id FROM buchung_extern x JOIN buchung b ON b.id = x.buchung_id WHERE b.datum BETWEEN ? AND ?"
            f" AND {UMSATZ_SQL}",
            (max(ende, letzter.von), letzter.bis))} - eigene
        kontor = sum(r["betrag"] for r in self.con.execute(
            "SELECT s.buchung_id, s.betrag, b.datum FROM split s JOIN buchung b ON b.id = s.buchung_id WHERE s.konto_id = ?", (self.konto,))
            if r["buchung_id"] in eigene or (r["datum"] <= letzter.bis and r["buchung_id"] not in spaeter))
        return {"auszug": letzter.umsaetze[-1].saldo, "kontor": kontor}


# ---------------------------------------------------------------- Umbuchungen


def _kandidaten(con, betraege: set[int], von: str, bis: str) -> list[dict]:
    """Mögliche Seiten einer Umbuchung in der Form von ``pflege._passen``: Buchungen mit genau einem Bestandskonto. ``sperre`` sagt, warum
    eine nicht angetastet wird: ``gesperrt`` oder ``kategorie`` (von Hand zugeordnet; automatisch vergebene zählen nicht)."""
    ids = [r["buchung_id"] for r in con.execute(
        f"SELECT DISTINCT s.buchung_id FROM buchung b JOIN split s ON s.buchung_id = b.id JOIN konto k ON k.id = s.konto_id"
        f" WHERE b.datum BETWEEN ? AND ? AND k.art IN ({buch._platzhalter(len(BESTAND))})"
        " AND b.id NOT IN (SELECT buchung_id FROM kredit_zuordnung) ORDER BY s.buchung_id", (von, bis, *BESTAND))]
    art_von = buch.kontoarten(con)
    unk = buch.unkategorisiert_id(con)
    iban = {r["id"]: r["iban"] for r in con.execute("SELECT id, iban FROM konto")}
    aus = []
    for teil in buch._stueckweise(ids):
        for b in buch.buchungen_laden(con, teil, art_von=art_von):
            bank = [s for s in b["splits"] if art_von[s["konto_id"]] in BESTAND]
            if len(bank) != 1 or abs(bank[0]["betrag"]) not in betraege:
                continue
            gegen = [s for s in b["splits"] if s is not bank[0]]
            frei = len(gegen) == 1 and (gegen[0]["konto_id"] == unk or b["vorschlag"] is not None or b["status"] == "vorlaeufig")
            aus.append({"id": b["id"], "datum": dt.date.fromisoformat(b["datum"]), "konto": bank[0]["konto_id"], "betrag": bank[0]["betrag"],
                        "gegen_iban": b["gegen_iban"], "iban": iban[bank[0]["konto_id"]],
                        "sperre": "gesperrt" if buch.ist_gesperrt(b) else None if frei else "kategorie"})
    return aus


def _ohne_nachweis(x: dict, y: dict) -> bool:
    """Betrag, Tage und Konto passen, und keine Seite nennt eine fremde IBAN."""
    return (x["konto"] != y["konto"] and x["betrag"] == -y["betrag"] and abs((x["datum"] - y["datum"]).days) <= TAGE
            and x["gegen_iban"] in (None, y["iban"]) and y["gegen_iban"] in (None, x["iban"]))


def _umbuchen(con, laeufe: list[_Lauf]) -> tuple[int, list[dict]]:
    """Neue Ein- und Auszahlungen mit ihrer Gegenseite zusammenführen; dazu, was möglich wäre, aber offen bleibt."""
    von = {lauf.gebucht[u.kennung]: (lauf, u) for lauf in laeufe for u in lauf.neue if u.betrag and not (u.isin or u.wkn)}
    if not von:
        return 0, []
    rand = dt.timedelta(days=2 * TAGE)   # auch die Möglichkeiten der Gegenseite
    tage = [dt.date.fromisoformat(u.datum) for _, u in von.values()]
    kandidaten = {k["id"]: k for k in _kandidaten(con, {abs(u.betrag) for _, u in von.values()}, (min(tage) - rand).isoformat(),
                                                  (max(tage) + rand).isoformat())}
    wertpapiere = {lauf.gebucht[u.kennung] for lauf in laeufe for u in lauf.umsaetze.values() if u.isin or u.wkn}
    nach_betrag: dict[int, list[dict]] = defaultdict(list)
    for k in kandidaten.values():
        if k["id"] not in wertpapiere:
            nach_betrag[k["betrag"]].append(k)
    partner = {i: [y["id"] for y in nach_betrag[-k["betrag"]] if pflege._passen(k, y, TAGE)] for i, k in kandidaten.items()}
    paare: dict[int, int] = {}
    pruefen = []
    for i, (lauf, u) in von.items():
        x = kandidaten.get(i)
        if x is None or i in paare:   # schon von Hand umgebucht bzw. als Gegenseite eines anderen Auszugs vergeben
            continue
        moeglich = partner[i]
        if len(moeglich) == 1 and partner[moeglich[0]] == [i]:
            grund = kandidaten[moeglich[0]]["sperre"]
            if grund is None:
                paare[i], paare[moeglich[0]] = moeglich[0], i
                continue
        elif moeglich:
            grund = "mehrere"
        else:
            moeglich = [y["id"] for y in nach_betrag[-x["betrag"]] if _ohne_nachweis(x, y)]
            if not moeglich:
                continue
            grund = "iban"
        pruefen.append({"konto_id": lauf.konto, "datum": u.datum, "betrag": u.betrag, "name": u.empfaenger or None, "grund": grund,
                        "buchung_id": moeglich[0] if len(moeglich) == 1 and moeglich[0] not in von else None})
    fertig = sorted({(min(a, b), max(a, b)) for a, b in paare.items()})
    for bleibt, geht in fertig:
        pflege._zusammenfuehren(con, bleibt, geht)
        for i in {bleibt, geht} & set(von):
            lauf, u = von[i]
            lauf.gebucht[u.kennung] = bleibt
            lauf.umgebucht += 1
    buch.vorschlag_abgelehnt(con, [b for b, _ in fertig])   # die automatische Kategorie ist weg, also nicht mehr „vorläufig“
    return len(fertig), sorted(pruefen, key=lambda p: p["datum"])


def _ausfuehren(con, auszuege: list[Auszug], wahl: list[dict]) -> dict:
    zu = _konten_holen(con, sorted({a.iban for a in auszuege}), wahl)
    je: dict[int, list[Auszug]] = defaultdict(list)
    for a in auszuege:
        je[zu[a.iban]].append(a)
    laeufe = [_Lauf(con, k, je[k]) for k in sorted(je)]
    quellen = {k["konto_id"] for k in konten(con)} | set(je)
    for lauf in laeufe:
        lauf.buchen(quellen)
    schon = sum(x.umgebucht for x in laeufe)
    umbuchungen, pruefen = _umbuchen(con, laeufe)
    wechsel = [zu[a.iban] for a in _jahreswechsel(auszuege)]
    zeilen = []
    for x in laeufe:
        k = buch.konto_lesen(con, x.konto)
        zeilen.append({"konto_id": x.konto, "name": k["name"], "iban": k["iban"], "umsaetze_neu": len(x.neue), "anfang": x.anfang_setzen(),
                       "luecken": sum(a.luecken for a in x.auszuege) + wechsel.count(x.konto), "andere": x.andere(), "kontostand": x.kontostand()})
    namen = {z["konto_id"]: z["name"] for z in zeilen}
    return {"umsaetze_neu": sum(len(x.neue) for x in laeufe), "umsaetze_vorhanden": sum(len(x.umsaetze) - len(x.neue) for x in laeufe),
            "umbuchungen": schon + umbuchungen, "pruefen": [{**p, "konto": namen[p["konto_id"]]} for p in pruefen], "konten": zeilen}


def einlesen(con, dateien: list[dict], wahl: list[dict], trocken: bool, zeitpunkt: str) -> dict:
    """Auszüge einlesen: eine Transaktion, eine Änderung. ``trocken`` rechnet alles durch und rollt es zurück."""
    auszuege = auszug.alle_lesen(dateien, lesen, "kontoumsaetze_csv_ungueltig")
    return auszug.ausfuehren(con, "import_kontoumsaetze", zeitpunkt, trocken, lambda: _ausfuehren(con, auszuege, wahl), ("pruefen", "konten"))


__all__ = ["Auszug", "AuszugFehler", "Umsatz", "auszuege_sicht", "einlesen", "ist_umsatz", "konten", "lesen", "sicht"]
