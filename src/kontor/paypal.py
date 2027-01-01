"""PayPal-Konto aus CSV-Auszügen in Paperless (Feature ``paypal-konto``, D-372, ``paypal.md``).

Gelesen wird der Aktivitätenbericht von PayPal. Zu welchem PayPal-Konto er gehört, sagt die eigene E-Mail-Adresse darin; die
Adressen stehen in der Kennung des Kontos (``KONTO`` + Adressen). Jede Zahlung wird eine Buchung auf diesem Konto, erkannt an
``paypal:<Transaktionscode>``. Einzüge vom Bankkonto und Abbuchungen dorthin gehören zu einer Buchung des Girokontos: Diese wird
zur Umbuchung und gleicht die Zahlung aus; übrig bleibt der PayPal-Stand (D-375). Was an ihr hing, geht auf die Zahlung über.
Fehlt die Bankbuchung, entsteht keine Ersatzbuchung. Kategorien vergibt das Einlesen nie selbst. Der Stand eines Auszugs wird
immer aus dem Buchbestand abgeleitet.

Fehlertexte nennen nie Werte aus der Datei, nur Spalten und Zeilennummern.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from . import anbieter, buch, ketten, kontonamen, pflege, protokoll
from .buch import BESTAND
from .validierung import ApiFehler

KONTO = "paypal:konto:"     # dahinter die eigenen Adressen, mit Leerzeichen getrennt
ANFANG = "paypal:anfang:"
ANFANGSSALDEN = "alf:anfangssalden"   # dasselbe technische Konto wie beim ALF-BanCo-Import
PRAEFIX = "paypal:"
PFLICHT = ("Datum", "Name", "Währung", "Netto", "Transaktionscode", "Zugehöriger Transaktionscode", "Guthaben",
           "Transaktionsereigniscode", "Auswirkung auf Guthaben", "Absender E-Mail-Adresse", "Empfänger E-Mail-Adresse")
TAGE_VOR, TAGE_NACH = 3, 10   # Bankbuchung so viele Tage vor bzw. nach der Bewegung bei PayPal
TAGE_REFERENZ = 30            # mit übereinstimmender Bankreferenz
TEXT_MAX = 500
_BETRAG = re.compile(r"([+-]?)(\d{1,3}(?:\.\d{3})+|\d{1,10}),(\d{2})")
_DATUM = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})")
_ADRESSE = re.compile(r"[^\s@]{1,100}@[^\s@]{1,150}")
_BANKTEXT = re.compile(r"paypal|pp\.\d{4}\.pp")
_REFERENZ = re.compile(r"\d{10,}/pp\.\d{4}\.pp", re.IGNORECASE)   # so beginnt der Verwendungszweck einer Lastschrift von PayPal


class AuszugFehler(Exception):
    """Die Datei ist kein lesbarer Auszug; der Text ist für die Oberfläche bestimmt."""


@dataclass
class Bewegung:
    code: str
    datum: str
    art: str            # Transaktionsereigniscode
    name: str
    betrag: int         # Netto in Cent
    waehrung: str
    guthaben: int       # danach
    zu: str             # zugehöriger Transaktionscode
    referenz: str       # Bankreferenz
    hinweis: str
    rechnung: str
    artikel: list[str] = field(default_factory=list)

    @property
    def bank(self) -> bool:
        """Bewegung zwischen PayPal und dem Bankkonto (T03xx Einzug, T04xx Abbuchung)."""
        return self.art[:3] in ("T03", "T04")

    @property
    def text(self) -> str:
        teile = [*dict.fromkeys(self.artikel), self.hinweis]
        if self.rechnung:
            teile.append(f"Rechnung {self.rechnung}")
        return " · ".join(t for t in teile if t)[:TEXT_MAX]


@dataclass
class Auszug:
    bewegungen: list[Bewegung]
    luecken: int        # Zeilen, an denen das Guthaben nicht zur vorigen Zeile passt
    vorher: int         # Guthaben in Euro vor der ersten und nach der letzten Zeile
    nachher: int
    adresse: str        # eigene E-Mail-Adresse bei PayPal, klein geschrieben

    @property
    def von(self) -> str:
        return self.bewegungen[0].datum

    @property
    def bis(self) -> str:
        return self.bewegungen[-1].datum


# ================================================================ Lesen


def _cent(text: str, zeile: int, spalte: str) -> int:
    m = _BETRAG.fullmatch(re.sub(r"\s", "", text).replace("\u2212", "-"))
    if m is None:
        raise AuszugFehler(f"Zeile {zeile}: „{spalte}“ ist kein Betrag der Form 1.234,56.")
    wert = int(m[2].replace(".", "")) * 100 + int(m[3])
    return -wert if m[1] == "-" else wert


def _tag(text: str, zeile: int) -> str:
    m = _DATUM.fullmatch(text)
    try:
        return dt.date(int(m[3]), int(m[2]), int(m[1])).isoformat() if m else _tag_fehlt(zeile)
    except ValueError:
        return _tag_fehlt(zeile)


def _tag_fehlt(zeile: int) -> str:
    raise AuszugFehler(f"Zeile {zeile}: „Datum“ ist kein Tag der Form TT.MM.JJJJ.")


def _tabelle(roh: bytes) -> tuple[list[str], list[list[str]]]:
    try:
        text = roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = roh.decode("cp1252", "replace")
    kopfzeile = text.split("\n", 1)[0]
    try:
        zeilen = list(csv.reader(io.StringIO(text, newline=""), delimiter=max(",;\t", key=kopfzeile.count)))
    except csv.Error:
        raise AuszugFehler("Die Datei ist keine lesbare CSV.") from None
    kopf = [k.strip() for k in zeilen[0]] if zeilen else []
    fehlend = [s for s in PFLICHT if s not in kopf]
    if fehlend:
        raise AuszugFehler("Es fehlen Spalten des Aktivitätenberichts: " + ", ".join(fehlend) + ".")
    return kopf, zeilen[1:]


def lesen(roh: bytes) -> Auszug:
    """Auszug zerlegen. Bewegungen sind die Zeilen mit Auswirkung auf das Guthaben; Zeilen ohne sie (Warenkorbartikel, Memo)
    tragen nur die Artikel zu der Bewegung mit demselben Code bei."""
    kopf, zeilen = _tabelle(roh)
    spalte = {k: i for i, k in reversed(list(enumerate(kopf)))}   # „Rechnungsnummer“ steht zweimal da; die erste gilt
    bewegungen: list[Bewegung] = []
    artikel: dict[str, list[str]] = defaultdict(list)
    luecken = 0
    stand: dict[str, int] = {}
    vorher = nachher = None
    adressen: Counter[str] = Counter()
    for nr, z in enumerate(zeilen, 2):
        if not any(f.strip() for f in z):
            continue
        if len(z) != len(kopf):
            raise AuszugFehler(f"Zeile {nr} hat eine andere Zahl von Feldern als die Kopfzeile.")

        def w(name: str, z: list[str] = z) -> str:
            return " ".join(z[spalte[name]].split()) if name in spalte else ""
        code = w("Transaktionscode")
        if code and (a := w("Artikelbezeichnung") or w("Betreff")):
            artikel[code].append(a)
        if w("Auswirkung auf Guthaben") not in ("Soll", "Haben"):
            continue
        if not re.fullmatch(r"[0-9A-Za-z-]{5,40}", code):
            raise AuszugFehler(f"Zeile {nr}: „Transaktionscode“ fehlt oder ist ungültig.")
        b = Bewegung(code, _tag(w("Datum"), nr), w("Transaktionsereigniscode"), w("Name")[:200], _cent(w("Netto"), nr, "Netto"),
                     w("Währung"), _cent(w("Guthaben"), nr, "Guthaben"), w("Zugehöriger Transaktionscode"), w("Bankreferenz"),
                     w("Hinweis"), w("Rechnungsnummer"))
        # Die eigene Seite: Absender, wenn Geld abgeht, sonst Empfänger
        adressen[w("Absender E-Mail-Adresse" if w("Auswirkung auf Guthaben") == "Soll" else "Empfänger E-Mail-Adresse").casefold()] += 1
        davor = b.guthaben - b.betrag
        luecken += stand.get(b.waehrung, davor) != davor
        stand[b.waehrung] = b.guthaben
        if b.waehrung == "EUR":
            vorher, nachher = davor if vorher is None else vorher, b.guthaben
        bewegungen.append(b)
    if not bewegungen:
        raise AuszugFehler("Der Auszug enthält keine Zahlungen.")
    for b in bewegungen:
        b.artikel = artikel[b.code]
    if bewegungen[0].datum > bewegungen[-1].datum:
        raise AuszugFehler("Die Zeilen stehen nicht in zeitlicher Reihenfolge (älteste zuerst).")
    return Auszug(bewegungen, luecken, vorher or 0, nachher or 0, _eigene_adresse(adressen))


def _eigene_adresse(adressen: Counter[str]) -> str:
    """Die Adresse, die bei mehr als der Hälfte aller Bewegungen auf der eigenen Seite steht."""
    (adresse, n), = adressen.most_common(1)
    if 2 * n <= adressen.total() or not _ADRESSE.fullmatch(adresse):
        raise AuszugFehler("Die eigene E-Mail-Adresse ist nicht eindeutig zu erkennen (Spalten „Absender E-Mail-Adresse“ und "
                           "„Empfänger E-Mail-Adresse“).")
    return adresse


# ================================================================ Was gebucht wird


@dataclass
class _Plan:
    zahlungen: dict[str, Bewegung]
    bank: dict[str, Bewegung]
    uebergangen: int
    vertritt: dict[str, str]     # Zahlung in Fremdwährung → Umrechnung in Euro, die an ihrer Stelle gebucht wird
    einbehalten: int             # Summe der noch offenen Einbehaltungen


def _planen(bewegungen: Iterable[Bewegung], gebucht: Callable[[str], bool]) -> _Plan:
    alle = {b.code: b for b in bewegungen}
    plan = _Plan({}, {}, 0, {}, 0)
    zurueck = {b.zu for b in alle.values() if b.art == "T1105"}
    # Von der Bank zurückgewiesene Bewegungen: beide Zeilen heben sich auf, bei der Bank kam nichts an
    nichtig: set[str] = set()
    for b in alle.values():
        u = alle.get(b.zu)
        if b.art in ("T1100", "T1101") and u is not None and u.bank and u.betrag == -b.betrag and not gebucht(u.code):
            nichtig |= {b.code, u.code}
    for b in alle.values():
        if b.art[:3] == "T15" and b.code not in zurueck:
            plan.einbehalten += b.betrag if b.waehrung == "EUR" else 0
        if b.art[:3] == "T15" or b.art == "T1105" or b.code in nichtig or b.waehrung != "EUR":
            plan.uebergangen += 1
        elif b.bank:
            plan.bank[b.code] = b
        else:
            u = alle.get(b.zu)
            if b.art[:3] == "T02" and u is not None and u.waehrung != "EUR":
                plan.vertritt[u.code] = b.code
                b.name, b.artikel, b.hinweis, b.rechnung = b.name or u.name, u.artikel, u.hinweis, u.rechnung
            plan.zahlungen[b.code] = b
    return plan


def _gebuchte(con, codes: Iterable[str]) -> dict[str, int]:
    aus: dict[str, int] = {}
    kennungen = sorted({PRAEFIX + c for c in codes})
    for i in range(0, len(kennungen), 500):
        teil = kennungen[i:i + 500]
        for r in con.execute(f"SELECT extern_id, buchung_id FROM buchung_extern WHERE extern_id IN ({buch._platzhalter(len(teil))})", teil):
            aus[r["extern_id"][len(PRAEFIX):]] = r["buchung_id"]
    return aus


def konten(con) -> list[dict]:
    """Die PayPal-Konten mit den Adressen, an denen ihre Auszüge erkannt werden."""
    return [{"konto_id": r["id"], "name": r["name"], "adressen": r["extern_id"][len(KONTO):].split()} for r in con.execute(
        "SELECT id, name, extern_id FROM konto WHERE extern_id LIKE 'paypal:konto:%' ORDER BY id")]


def _je_adresse(con) -> dict[str, int]:
    return {a: k["konto_id"] for k in konten(con) for a in k["adressen"]}


def sicht(con, eingerichtet: bool) -> dict:
    return {"konten": konten(con), "paperless": eingerichtet}


def _unkategorisiert(con) -> int | None:
    r = con.execute("SELECT id FROM konto WHERE extern_id = ?", (buch.UNKATEGORISIERT,)).fetchone()
    return None if r is None else r["id"]


def _wartende(con, gebucht: dict[str, int], codes: Iterable[str]) -> dict[str, int]:
    """Ersatzbuchungen gegen „Unkategorisiert“ für fehlende Bankbuchungen, wie Version 1.30 sie anlegte (vor D-375)."""
    unk = _unkategorisiert(con)
    offen = {c: gebucht[c] for c in codes if c in gebucht}
    je = {b["id"]: b for b in buch.buchungen_laden(con, sorted(set(offen.values())))}
    return {c: i for c, i in offen.items() if not buch.ist_gesperrt(je[i]) and any(s["konto_id"] == unk for s in je[i]["splits"])}


def auszug_sicht(con, datei: dict) -> dict:
    """Ein Auszug aus Paperless mit seinem Stand, abgeleitet aus dem Buchbestand."""
    aus = {k: datei[k] for k in ("paperless_id", "titel", "datum")}
    aus |= {"stand": "ungueltig", "hinweis": None, "von": None, "bis": None, "zahlungen": 0, "neu": 0, "offen": 0,
            "adresse": None, "konto_id": None}
    if datei["roh"] is None:
        return {**aus, "hinweis": datei["fehler"]}
    try:
        a = lesen(datei["roh"])
    except AuszugFehler as f:
        return {**aus, "hinweis": str(f)}
    gebucht = _gebuchte(con, [b.code for b in a.bewegungen])
    plan = _planen(a.bewegungen, gebucht.__contains__)
    wartend = _wartende(con, gebucht, plan.bank)
    codes = list(plan.zahlungen or plan.bank)   # ob eine Bankbuchung fehlt, sagt „offen“
    fehlen = sum(c not in gebucht for c in codes)
    stand = "eingelesen" if not fehlen else "neu" if fehlen == len(codes) else "teilweise"
    return {**aus, "von": a.von, "bis": a.bis, "zahlungen": len(plan.zahlungen), "neu": sum(c not in gebucht for c in plan.zahlungen),
            "offen": 0 if stand == "neu" else sum(c not in gebucht or c in wartend for c in plan.bank), "stand": stand,
            "hinweis": _luecken_text(a.luecken), "adresse": a.adresse, "konto_id": _je_adresse(con).get(a.adresse)}


def _luecken_text(n: int) -> str | None:
    return f"An {n} Stellen passt das Guthaben nicht zur vorigen Zeile; der Auszug ist vielleicht unvollständig." if n else None


# ================================================================ Bankbuchungen finden


@dataclass
class _Bankbuchung:
    id: int
    datum: dt.date
    betrag: int
    text: str


def _bankbuchungen(con, von: dt.date, bis: dt.date) -> list[_Bankbuchung]:
    """Buchungen mit PayPal, die noch keine Umbuchung sind: genau ein Split auf einem Bestandskonto, keine Kreditrate."""
    ids: dict[int, _Bankbuchung] = {}
    for r in con.execute(
            "SELECT b.id, b.datum, b.verwendungszweck, e.name, s.betrag, x.extern_id, u.verwendungszweck AS bankzweck, u.empfaenger"
            " FROM split s JOIN konto k ON k.id = s.konto_id JOIN buchung b ON b.id = s.buchung_id"
            " LEFT JOIN empfaenger e ON e.id = b.empfaenger_id LEFT JOIN buchung_extern x ON x.buchung_id = b.id"
            " LEFT JOIN bank_umsatz u ON u.kennung = x.extern_id"
            f" WHERE k.art IN ({buch._platzhalter(len(BESTAND))}) AND COALESCE(k.extern_id, '') NOT LIKE 'paypal:konto:%'"
            " AND b.datum BETWEEN ? AND ? AND b.id NOT IN (SELECT buchung_id FROM kredit_zuordnung) ORDER BY b.datum, b.id",
            (*BESTAND, von.isoformat(), bis.isoformat())):
        text = " ".join(str(r[s] or "") for s in ("name", "verwendungszweck", "empfaenger", "bankzweck", "extern_id"))
        if r["id"] in ids:
            ids[r["id"]].text += " " + text
        else:
            ids[r["id"]] = _Bankbuchung(r["id"], dt.date.fromisoformat(r["datum"]), r["betrag"], text)
    treffer = {i: k for i, k in ids.items() if _BANKTEXT.search(k.text.casefold())}
    art_von = buch.kontoarten(con)
    return [treffer[b["id"]] for b in buch.buchungen_laden(con, list(treffer), art_von=art_von)
            if sum(art_von[s["konto_id"]] in BESTAND for s in b["splits"]) == 1]


def _passt_referenz(b: Bewegung, text: str) -> bool | None:
    """D-378: Die Bankreferenz des Auszugs steht im Text der Bankbuchung: True. Steht dort erkennbar eine andere: False. Nennt eine
    Seite keine: None – dann entscheiden Betrag, Zeit und Händler."""
    if len(b.referenz) < 8:
        return None
    kompakt = re.sub(r"\s", "", text)
    if b.referenz in kompakt:
        return True
    return False if b.referenz.isdigit() and _REFERENZ.search(kompakt) else None


def _texte(con, ids: Iterable[int]) -> dict[int, str]:
    """Verwendungszweck der Buchungen, auch in der Fassung der Bank."""
    aus: dict[int, str] = defaultdict(str)
    for r in con.execute(
            "SELECT b.id, b.verwendungszweck, u.verwendungszweck AS bankzweck FROM buchung b LEFT JOIN buchung_extern x ON x.buchung_id = b.id"
            " LEFT JOIN bank_umsatz u ON u.kennung = x.extern_id WHERE b.id IN (SELECT value FROM json_each(?))", (json.dumps(list(ids)),)):
        aus[r["id"]] += f" {r['verwendungszweck']} {r['bankzweck'] or ''}"
    return aus


def _falsche_loesen(con, lauf: _Lauf) -> None:
    """Früher nur nach dem Betrag gemerkte Bankbuchungen, deren Text eine andere Bankreferenz nennt, wieder freigeben: Sie stehen
    danach wie von Hand umgebuchte ohne Kennung da und werden neu zugeordnet."""
    gemerkt = {c: lauf.gebucht[c] for c in lauf.plan.bank if c in lauf.gebucht}
    texte = _texte(con, gemerkt.values())
    falsch = {c: i for c, i in gemerkt.items() if _passt_referenz(lauf.plan.bank[c], texte[i]) is False}
    for c in falsch:
        con.execute("DELETE FROM buchung_extern WHERE extern_id = ?", (PRAEFIX + c,))
        del lauf.gebucht[c]
    if falsch:
        ketten.loesen(con, sorted(set(falsch.values())))


def _von_hand_umgebucht(con, bank: list[Bewegung], konto_von: dict[str, int]) -> dict[str, int]:
    """Bankbuchungen, die der Anwender schon auf das PayPal-Konto gebucht hat (D-242): Code → Buchung. Sie brauchen nur die Kennung.
    Liegt eine nach ihrer Bankreferenz auf dem falschen PayPal-Konto, kommt sie auf das richtige (D-379); gesperrte bleiben."""
    je: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for r in con.execute(
            "SELECT b.id, b.datum, s.id AS split_id, s.konto_id, s.betrag, b.status = 'abgeglichen' OR EXISTS (SELECT 1 FROM split g"
            " WHERE g.buchung_id = b.id AND g.abstimmung_id IS NOT NULL) AS gesperrt FROM buchung b JOIN split s ON s.buchung_id = b.id JOIN konto k ON k.id = s.konto_id"
            " WHERE k.extern_id LIKE 'paypal:konto:%' AND b.id NOT IN (SELECT buchung_id FROM buchung_extern WHERE extern_id LIKE 'paypal:%')"
            " AND EXISTS (SELECT 1 FROM split t JOIN konto l ON l.id = t.konto_id WHERE t.buchung_id = b.id AND t.konto_id <> s.konto_id"
            f" AND l.art IN ({buch._platzhalter(len(BESTAND))})) ORDER BY b.datum, b.id", tuple(BESTAND)):
        je[r["betrag"]].append(r)
    texte = _texte(con, [r["id"] for liste in je.values() for r in liste])
    paare: dict[str, int] = {}
    for passt in (True, None):   # erst über die Bankreferenz, dann nach Betrag und Zeit
        for b in bank:
            liste, konto = je[b.betrag], konto_von[b.code]
            tag = dt.date.fromisoformat(b.datum)
            r = next((r for r in liste if b.code not in paare and _passt_referenz(b, texte[r["id"]]) is passt
                      and (r["konto_id"] == konto or passt and not r["gesperrt"])
                      and -TAGE_VOR <= (dt.date.fromisoformat(r["datum"]) - tag).days <= TAGE_REFERENZ), None)
            if r is not None:
                if r["konto_id"] != konto:
                    con.execute("UPDATE split SET konto_id = ? WHERE id = ?", (konto, r["split_id"]))
                paare[b.code] = r["id"]
                liste.remove(r)
    return paare


def _abstand(b: Bewegung, k: _Bankbuchung) -> int:
    return (k.datum - dt.date.fromisoformat(b.datum)).days


def _ueber_referenz(bank: list[Bewegung], kandidaten: list[_Bankbuchung]) -> list[tuple[str, int]]:
    aus: dict[int, str] = {}
    for b in bank:
        t = [k.id for k in kandidaten if k.id not in aus and k.betrag == -b.betrag and abs(_abstand(b, k)) <= TAGE_REFERENZ
             and _passt_referenz(b, k.text)]
        if len(t) == 1:
            aus[t[0]] = b.code
    return [(c, i) for i, c in aus.items()]


def _zuordnen(bank: list[Bewegung], namen: dict[str, tuple[int, str]], kandidaten: list[_Bankbuchung],
              mehrere_konten: bool) -> tuple[dict[str, int], dict[str, str], set[str]]:
    """Code → Bankbuchung, der Grund für alles, was offen bleibt, und die Codes, bei denen mehrere gepasst hätten. Erst Bankreferenz,
    dann Betrag, Zeitfenster und Händler, dann Betrag und Zeitfenster, zuerst das Eindeutige. ``namen``: PayPal-Konto und Händler.
    Bei mehreren PayPal-Konten genügt der Betrag nur, wenn es keinen Händler gibt: Die Bankbuchung kann zum anderen gehören."""
    paare: dict[str, int] = {}
    offen = {b.code: b for b in bank}
    frei = {k.id: k for k in kandidaten}

    def verbinden(code: str, kid: int) -> None:
        paare[code] = kid
        del offen[code], frei[kid]

    for code, kid in _ueber_referenz(bank, kandidaten):
        verbinden(code, kid)
    moeglich = {b.code: [k.id for k in frei.values() if k.betrag == -b.betrag and -TAGE_VOR <= _abstand(b, k) <= TAGE_NACH
                         and _passt_referenz(b, k.text) is not False]
                for b in offen.values()}
    mit_namen = {c: [i for i in ids if anbieter.name_in_teilen(namen[c][1], frei[i].text)] for c, ids in moeglich.items()}
    nur_betrag = {c: [] if mehrere_konten and namen[c][1] else ids for c, ids in moeglich.items()}
    weiter = True
    while weiter:
        weiter = False
        for kanten in (mit_namen, nur_betrag):
            hin = {c: [i for i in kanten[c] if i in frei] for c in offen}
            her: dict[int, list[str]] = defaultdict(list)
            for c, ids in hin.items():
                for i in ids:
                    her[i].append(c)
            for c, ids in hin.items():
                if len(ids) == 1 and her[ids[0]] == [c]:
                    verbinden(c, ids[0])
                    weiter = True
            if not weiter:
                weiter = _gleiche(hin, her, namen, verbinden)
            if weiter:
                break
    eindeutig = set(paare)
    for kanten in (mit_namen, nur_betrag):
        _der_reihe_nach(kanten, offen, frei, namen, verbinden)
    return paare, {c: _grund([i for i in moeglich[c] if i in frei], mit_namen[c], nur_betrag[c]) for c in offen}, set(paare) - eindeutig


def _der_reihe_nach(kanten: dict[str, list[int]], offen: dict[str, Bewegung], frei: dict[int, _Bankbuchung],
                    namen: dict[str, tuple[int, str]], verbinden: Callable) -> None:
    """Für den Kontostand ist gleich, welche von mehreren passenden Bankbuchungen zu welcher Zahlung gehört (D-375). Nur wo zwei
    PayPal-Konten um zu wenige Bankbuchungen streiten, wird nicht geraten."""
    hin = {c: [i for i in kanten[c] if i in frei] for c in offen}
    gesperrt = {c for codes, ids in _gruppen(hin) if len(codes) > len(ids) and len({namen[c][0] for c in codes}) > 1 for c in codes}
    for c, ids in hin.items():   # nach Datum; die Bankbuchungen ebenso
        kid = next((i for i in ids if i in frei), None)
        if kid is not None and c not in gesperrt:
            verbinden(c, kid)


def _gruppen(hin: dict[str, list[int]]) -> list[tuple[set[str], set[int]]]:
    """Bewegungen und Bankbuchungen, die über gemeinsame Möglichkeiten zusammenhängen."""
    gruppen: list[tuple[set[str], set[int]]] = []
    for c, ids in hin.items():
        codes, buchungen = {c}, set(ids)
        rest = []
        for g in gruppen:
            if g[1] & buchungen:
                codes |= g[0]
                buchungen |= g[1]
            else:
                rest.append(g)
        gruppen = [*rest, (codes, buchungen)]
    return gruppen


def _grund(moeglich: list[int], mit_namen: list[int], nur_betrag: list[int]) -> str:
    if not moeglich:
        return "keine"
    return "mehrere" if nur_betrag or any(i in moeglich for i in mit_namen) else "haendler"


def _gleiche(hin: dict[str, list[int]], her: dict[int, list[str]], namen: dict[str, tuple[int, str]], verbinden: Callable) -> bool:
    """Gleich viele Bewegungen und Bankbuchungen, die alle zueinander passen, beim selben Händler: der Reihe nach."""
    for c, ids in hin.items():
        gruppe = her[ids[0]] if ids else []
        if len(ids) < 2 or len(gruppe) != len(ids) or len({namen[x] for x in gruppe}) != 1:
            continue
        if all(hin[x] == ids for x in gruppe) and all(her[i] == gruppe for i in ids):
            for x, i in zip(list(gruppe), list(ids)):   # beide Listen stehen schon in zeitlicher Folge
                verbinden(x, i)
            return True
    return False


# ================================================================ Einlesen


class _Probe(Exception):
    """Beendet einen Probelauf; die Transaktion wird zurückgerollt."""


class _Lauf:
    """Die Auszüge eines PayPal-Kontos."""

    def __init__(self, con, konto: int, auszuege: list[Auszug], personen: tuple[str, ...]) -> None:
        self.con, self.konto, self.auszuege = con, konto, auszuege
        bewegungen = [b for a in auszuege for b in a.bewegungen]
        self.gebucht = _gebuchte(con, [b.code for b in bewegungen])
        self.plan = _planen(bewegungen, self.gebucht.__contains__)
        self.vorhanden = sum(c in self.gebucht for c in self.plan.zahlungen)
        self.bisher = _aeltester_tag(con, konto)
        self.neue: list[int] = []
        self.unk = buch.unkategorisiert_id(con)
        self.art_von = buch.kontoarten(con)
        self.bestaetigungen = {pflege.personentag(n).casefold() for n in personen}

    def einfuegen(self, b: Bewegung, name: str, text: str) -> int:
        bid = buch.buchung_einfuegen(
            self.con, b.datum, buch.empfaenger_bestimmen(self.con, name) if name else None, text, "importiert",
            [{"konto_id": self.konto, "betrag": b.betrag}, {"konto_id": self.unk, "betrag": -b.betrag}], (), [PRAEFIX + b.code])
        self.gebucht[b.code] = bid
        return bid

    def zahlungen_buchen(self) -> None:
        self.neue = [self.einfuegen(b, b.name, b.text) for c, b in self.plan.zahlungen.items() if c not in self.gebucht]

    def zahlung_zu(self, b: Bewegung) -> str | None:
        """Code der Zahlung, für die vom Bankkonto eingezogen bzw. deren Geld dorthin abgebucht wurde."""
        z = self.plan.vertritt.get(b.zu, b.zu)
        p = self.plan.zahlungen.get(z)
        if p is not None and p.betrag * b.betrag < 0:
            return z
        gleich = [c for c, x in self.plan.zahlungen.items() if b.zu and x.zu == b.zu and x.betrag == -b.betrag]
        if len(gleich) == 1:
            return gleich[0]
        if p is None and z in self.gebucht:   # Zahlung aus einem früher eingelesenen Auszug
            return z
        return None

    def verketten(self) -> None:
        """D-377: jede Zahlung mit ihren Bankbuchungen verbinden, auch früher eingelesene."""
        gruppen: dict[int, set[int]] = {}
        for c, b in self.plan.bank.items():
            z = self.zahlung_zu(b) if c in self.gebucht else None
            if z in self.gebucht and self.gebucht[z] != self.gebucht[c]:
                gruppen.setdefault(self.gebucht[z], {self.gebucht[z]}).add(self.gebucht[c])
        ketten.ergaenzen(self.con, gruppen)

    def haendler(self, code: str | None) -> str:
        if code is None:
            return ""
        if code in self.plan.zahlungen:
            return self.plan.zahlungen[code].name
        e = buch.buchung_lesen(self.con, self.gebucht[code])["empfaenger"]
        return e["name"] if e else ""

    def merken(self, b: Bewegung, kid: int) -> None:
        self.con.execute("INSERT INTO buchung_extern (buchung_id, extern_id) VALUES (?, ?)", (kid, PRAEFIX + b.code))
        self.gebucht[b.code] = kid

    def umbuchen(self, b: Bewegung, kid: int, ziel: str | None, unsicher: bool) -> str | None:
        """Bankbuchung ``kid`` zur Umbuchung machen; der Grund, wenn das nicht geht (dann ist nichts geändert). ``unsicher``: Auch
        eine andere hätte gepasst; dann geht nur die Kategorie mit, als vorläufig."""
        k = buch.buchung_lesen(self.con, kid)
        if buch.ist_gesperrt(k):
            return "gesperrt"
        z = None if ziel is None else buch.buchung_lesen(self.con, self.gebucht[ziel])
        if z is not None and buch.ist_gesperrt(z):
            z = None
        gegen = [s for s in k["splits"] if self.art_von[s["konto_id"]] not in BESTAND]
        zugeordnet = any(s["konto_id"] != self.unk for s in gegen)
        von_hand = zugeordnet and k["vorschlag"] is None and k["status"] != "vorlaeufig"
        if z is None:
            if von_hand or k["tags"] or k["belege"] or k.get("kommentare"):
                return "angaben"   # nichts verlieren: ohne Zahlung gibt es keinen Ort für diese Angaben
        elif zugeordnet and not (z["status"] == "bestaetigt" and z["kategorie_id"] is not None):
            neu = self._teile(z, gegen)
            if neu is None:
                return "angaben"
            self._kategorien_setzen(z["id"], k, neu, unsicher)
        if z is not None and not unsicher:
            self._angaben_verschieben(k, z["id"])
        self.con.execute("DELETE FROM vorschlag WHERE buchung_id = ?", (kid,))
        self.con.executemany("DELETE FROM split WHERE id = ?", [(s["id"],) for s in gegen])
        self.con.execute("INSERT INTO split (buchung_id, position, konto_id, betrag, memo) VALUES (?, ?, ?, ?, '')",
                         (kid, len(k["splits"]), self.konto, b.betrag))
        self.merken(b, kid)
        buch.von_hand_zugeordnet(self.con, [kid])
        return None

    def _teile(self, z: dict, gegen: list[dict]) -> list[dict] | None:
        """Gegensplits der Lastschrift für die Zahlung. Kam nur ein Teil von der Bank (Rest aus Guthaben), gilt eine einzelne
        Kategorie für alles; bei einer Aufteilung bleibt der Rest unkategorisiert."""
        if any(self.art_von[s["konto_id"]] in BESTAND and s["konto_id"] != self.konto for s in z["splits"]):
            return None
        eigen = [s for s in z["splits"] if s["konto_id"] == self.konto]
        soll = -sum(s["betrag"] for s in eigen)
        teile = [{"konto_id": s["konto_id"], "betrag": s["betrag"], "memo": s["memo"]} for s in gegen]
        rest = soll - sum(t["betrag"] for t in teile)
        if rest and len(teile) == 1:
            teile[0]["betrag"] = soll
        elif rest:
            if rest * soll < 0:
                return None
            teile.append({"konto_id": self.unk, "betrag": rest, "memo": ""})
        return eigen + teile

    def _kategorien_setzen(self, zid: int, k: dict, splits: list[dict], unsicher: bool) -> None:
        buch.splits_schreiben(self.con, zid, splits)
        self.con.execute("DELETE FROM vorschlag WHERE buchung_id = ?", (zid,))
        self.con.execute("UPDATE vorschlag SET buchung_id = ? WHERE buchung_id = ?", (zid, k["id"]))
        self.con.execute("UPDATE buchung SET status = ? WHERE id = ?", ("importiert" if unsicher else k["status"], zid))
        buch.automatisch_zugeordnet(self.con, [zid] if unsicher else [])

    def _angaben_verschieben(self, k: dict, zid: int) -> None:
        kid = k["id"]
        self.con.execute("INSERT OR IGNORE INTO buchung_tag (buchung_id, tag_id) SELECT ?, tag_id FROM buchung_tag"
                         " WHERE buchung_id = ?", (zid, kid))
        # Die Bestätigung einer Person gilt für beide Buchungen, alle anderen Tags nur für die Zahlung
        self.con.executemany("DELETE FROM buchung_tag WHERE buchung_id = ? AND tag_id = ?",
                             [(kid, t["id"]) for t in k["tags"] if t["name"].casefold() not in self.bestaetigungen])
        self.con.execute("UPDATE buchung_kommentar SET buchung_id = ? WHERE buchung_id = ?", (zid, kid))
        self.con.execute("INSERT OR IGNORE INTO dokument_buchung (dokument_id, buchung_id) SELECT dokument_id, ? FROM dokument_buchung"
                         " WHERE buchung_id = ?", (zid, kid))
        self.con.execute("DELETE FROM dokument_buchung WHERE buchung_id = ?", (kid,))
        self.con.execute("UPDATE OR IGNORE bestellmail SET buchung_id = ? WHERE buchung_id = ?", (zid, kid))
        for r in self.con.execute("SELECT id, buchung_ids FROM erwartung WHERE buchung_ids <> '[]'").fetchall():
            ids = json.loads(r["buchung_ids"])
            if kid in ids:
                self.con.execute("UPDATE erwartung SET buchung_ids = ? WHERE id = ?",
                                 (json.dumps(sorted({zid if i == kid else i for i in ids})), r["id"]))


def _bank_abgleichen(con, laeufe: list[_Lauf]) -> dict:
    """Die Bankbewegungen aller PayPal-Konten zusammen zuordnen: So nimmt keines dem anderen eine Lastschrift weg."""
    von: dict[str, _Lauf] = {}
    for lauf in laeufe:
        _falsche_loesen(con, lauf)
        for c, i in _wartende(con, lauf.gebucht, lauf.plan.bank).items():
            buch.buchung_entfernen(con, i)
            del lauf.gebucht[c]
        von |= {c: lauf for c in lauf.plan.bank if c not in lauf.gebucht}
    bank = sorted((lauf.plan.bank[c] for c, lauf in von.items()), key=lambda b: b.datum)
    schon = _von_hand_umgebucht(con, bank, {c: lauf.konto for c, lauf in von.items()}) if bank else {}
    for b in bank:
        if b.code in schon:
            von[b.code].merken(b, schon[b.code])
    bank = [b for b in bank if b.code not in schon]
    ziele = {b.code: von[b.code].zahlung_zu(b) for b in bank}
    namen = {c: (von[c].konto, von[c].haendler(z)) for c, z in ziele.items()}
    zeiten = [(dt.date.fromisoformat(a.von), dt.date.fromisoformat(a.bis)) for lauf in laeufe for a in lauf.auszuege]
    rand = dt.timedelta(days=TAGE_REFERENZ)
    kandidaten = _bankbuchungen(con, min(v for v, _ in zeiten) - rand, max(b for _, b in zeiten) + rand)
    paare, gruende, unsicher = _zuordnen(bank, namen, kandidaten, len(konten(con)) > 1)
    umbuchungen, offen = len(schon), []
    for b in bank:
        lauf = von[b.code]
        if b.code in paare:
            grund = lauf.umbuchen(b, paare[b.code], ziele[b.code], b.code in unsicher)
            if grund is None:
                umbuchungen += 1
                continue
            gruende[b.code] = grund
        offen.append({"konto_id": lauf.konto, "datum": b.datum, "betrag": b.betrag, "name": namen[b.code][1] or None,
                      "grund": gruende[b.code]})
    # Am Anfang eines Auszugs gehören Bankbuchungen noch zu Zahlungen davor
    anlauf, belegt = dt.timedelta(days=TAGE_NACH), set(paare.values())
    uebrig = [k for k in kandidaten if k.id not in belegt and any(v + anlauf <= k.datum <= b for v, b in zeiten)]
    return {"umbuchungen": umbuchungen, "zu_pruefen": sum(c in von[c].gebucht for c in unsicher), "offen": offen,
            "bank_uebrig": [{"buchung_id": k.id, "datum": k.datum.isoformat(), "betrag": k.betrag} for k in uebrig]}


def _konten_holen(con, auszuege: list[Auszug], wahl: list[dict]) -> dict[str, int]:
    """Adresse → PayPal-Konto. Für unbekannte Adressen gilt ``wahl``: ein neues Konto (``name``) oder ein vorhandenes PayPal-Konto
    (``konto_id``), das die Adresse dazubekommt."""
    bekannt = _je_adresse(con)
    gewaehlt = {w["adresse"].strip().casefold(): w for w in wahl}
    for a in auszuege:
        if a.adresse in bekannt:
            continue
        w = gewaehlt.get(a.adresse)
        if w is None:
            raise ApiFehler(409, "paypal_adresse_unbekannt", "Ein Auszug gehört zu einer neuen PayPal-Adresse. "
                            "Bitte das Konto dafür wählen.")
        if "name" in w:
            name = kontonamen.freier_name(con, w["name"], "girokonto", None)
            bekannt[a.adresse] = buch.konto_anlegen(con, {"name": name, "art": "girokonto"}, KONTO + a.adresse)["id"]
        else:
            if w["konto_id"] not in {k["konto_id"] for k in konten(con)}:
                raise ApiFehler(409, "paypal_konto_falsch", "Das gewählte Konto ist kein PayPal-Konto.")
            con.execute("UPDATE konto SET extern_id = extern_id || ' ' || ? WHERE id = ?", (a.adresse, w["konto_id"]))
            bekannt[a.adresse] = w["konto_id"]
    return bekannt


def _aeltester_tag(con, pp: int) -> str | None:
    return con.execute("SELECT MIN(b.datum) FROM buchung b WHERE b.id IN (SELECT x.buchung_id FROM buchung_extern x"
                       " WHERE x.extern_id LIKE 'paypal:%') AND b.id IN (SELECT buchung_id FROM split WHERE konto_id = ?)",
                       (pp,)).fetchone()[0]


def _anfang_setzen(con, pp: int, erster: Auszug, bisher: str | None) -> None:
    """Guthaben vor der ältesten Zeile als Anfangsbestand; ein älterer Auszug ersetzt ihn."""
    if bisher is not None and erster.von >= bisher:
        return
    r = con.execute("SELECT buchung_id FROM buchung_extern WHERE extern_id LIKE 'paypal:anfang:%'"
                    " AND buchung_id IN (SELECT buchung_id FROM split WHERE konto_id = ?)", (pp,)).fetchone()
    if r is not None:
        buch.buchung_entfernen(con, r["buchung_id"])
    if erster.vorher:
        gegen = buch.technisches_konto(con, "Anfangssalden", ANFANGSSALDEN)
        buch.buchung_einfuegen(con, erster.von, None, "Anfangsbestand PayPal", "bestaetigt", [
            {"konto_id": pp, "betrag": erster.vorher}, {"konto_id": gegen, "betrag": -erster.vorher}], (),
            [ANFANG + erster.adresse])


def _kontostand(con, pp: int, letzter: Auszug, gebucht: dict[str, int], einbehalten: int) -> dict | None:
    """Guthaben laut Auszug gegen den Stand in Kontor; nicht vergleichbar, wenn jüngere Zahlungen schon gebucht sind."""
    bekannt = set(gebucht.values())
    for r in con.execute("SELECT b.id FROM buchung b JOIN buchung_extern x ON x.buchung_id = b.id"
                         " WHERE x.extern_id LIKE 'paypal:%' AND b.datum > ?"
                         " AND b.id IN (SELECT buchung_id FROM split WHERE konto_id = ?)", (letzter.bis, pp)):
        if r["id"] not in bekannt:
            return None
    kontor = con.execute("SELECT COALESCE(SUM(betrag), 0) FROM split WHERE konto_id = ?", (pp,)).fetchone()[0]
    return {"paypal": letzter.nachher - einbehalten, "kontor": kontor}


def _ausfuehren(con, auszuege: list[Auszug], wahl: list[dict], personen: tuple[str, ...]) -> dict:
    zu = _konten_holen(con, auszuege, wahl)
    je: dict[int, list[Auszug]] = defaultdict(list)
    for a in auszuege:
        je[zu[a.adresse]].append(a)
    laeufe = [_Lauf(con, k, je[k], personen) for k in sorted(je)]
    for lauf in laeufe:
        lauf.zahlungen_buchen()
    neue = [i for lauf in laeufe for i in lauf.neue]
    bank = _bank_abgleichen(con, laeufe)
    for lauf in laeufe:
        lauf.verketten()
        _anfang_setzen(con, lauf.konto, lauf.auszuege[0], lauf.bisher)
    ohne = {r["buchung_id"] for r in con.execute("SELECT buchung_id FROM split WHERE konto_id = ?", (buch.unkategorisiert_id(con),))}
    namen = {k["konto_id"]: k["name"] for k in konten(con)}
    return {"zahlungen_neu": len(neue), "zahlungen_vorhanden": sum(x.vorhanden for x in laeufe), **bank,
            "uebergangen": sum(x.plan.uebergangen for x in laeufe), "ohne_kategorie": sum(i in ohne for i in neue),
            "offen": [{**o, "konto": namen[o["konto_id"]]} for o in bank["offen"]],
            "konten": [{"konto_id": x.konto, "name": namen[x.konto], "zahlungen_neu": len(x.neue),
                        "kontostand": _kontostand(con, x.konto, x.auszuege[-1], x.gebucht, x.plan.einbehalten)} for x in laeufe]}


def einlesen(con, dateien: list[dict], wahl: list[dict], trocken: bool, zeitpunkt: str, personen: tuple[str, ...] = ()) -> dict:
    """Auszüge einlesen: eine Transaktion, eine Änderung. ``trocken`` rechnet alles durch und rollt es zurück."""
    auszuege = []
    for d in dateien:
        try:
            if d["roh"] is None:
                raise AuszugFehler(d["fehler"])
            auszuege.append(lesen(d["roh"]))
        except AuszugFehler as f:
            raise ApiFehler(422, "paypal_csv_ungueltig", f"„{d['titel']}“: {f}", {"paperless_id": d["paperless_id"]}) from None
    auszuege.sort(key=lambda a: (a.von, a.bis))
    ergebnis: dict = {}
    k = None
    try:
        with protokoll.protokolliert(con, "import", "import_paypal", zeitpunkt) as k:
            ergebnis = _ausfuehren(con, auszuege, wahl, personen)
            if trocken:
                raise _Probe
    except _Probe:   # IDs des Probelaufs gibt es nicht mehr
        gibt_es = {k["konto_id"] for k in konten(con)}
        for z in (*ergebnis["offen"], *ergebnis["konten"]):
            z["konto_id"] = z["konto_id"] if z["konto_id"] in gibt_es else None
    return {"trocken": trocken, "aenderung_id": None if k is None else k.aenderung_id, **ergebnis}


__all__ = ["AuszugFehler", "Auszug", "Bewegung", "auszug_sicht", "einlesen", "konten", "lesen", "sicht"]
