"""Berichte mit statistischen Verfahren (Feature ``statistik``, D-340): Trends, Prognose, Muster, Preise.

Alle nur lesend und ohne gespeicherten Zustand. Grundlage ist dieselbe Wirkung einer Buchung wie in den übrigen
Berichten (``monatsbericht._laden``). Statistische Aussagen beruhen nur auf ganzen Monaten; der laufende Monat zählt
nicht mit (außer im „Bisher“ der Jahreshochrechnung). Die Verfahren stehen in ``statistik``; sie rechnen intern mit
Gleitkommazahlen, nach außen gehen ganze Cent und Promille.
"""

from __future__ import annotations

import datetime as dt
import math
import random
from collections import defaultdict
from fractions import Fraction

from . import sonderposten as sp
from . import statistik as st
from .auswertungen import (MONATE_JE_RHYTHMUS, _baum, _erster_monat, _fix_setzen, _heute, _konten_kurz,
                           _monatsreihe, _serien, _unkategorisiert)
from .buch import ApiFehler
from .monatsbericht import _Posten, _grenzen, _konten_waehlen, _laden, _monat_plus, _schluessel

ZEITRAEUME = (12, 24, 36, 60, 0)          # Monate; 0 = alles
PROGNOSE_TAGE = (30, 60, 90)
SIMULATIONEN = 500
TOP = 10


# ------------------------------------------------------------------ gemeinsame Hilfen
def _fenster(con, monate: int, h: dt.date) -> list[str]:
    """Ganze Monate bis zum Vormonat von *h*; höchstens *monate* (0 = alle seit der ersten Buchung)."""
    letzter = _monat_plus(h.year, h.month, -1)
    erster, _ = _erster_monat(con)
    if erster is None:
        return []
    e = (int(erster[:4]), int(erster[5:]))
    start = max(e, _monat_plus(*letzter, -(monate - 1))) if monate else e
    return _monatsreihe(start, letzter) if start <= letzter else []


def _posten_im_fenster(con, gewaehlt: list[int], konten: dict, reihe: list[str], modus: str = "ohne",
                       bis: dt.date | None = None) -> list[_Posten]:
    if not reihe:
        return []
    von = _grenzen(int(reihe[0][:4]), int(reihe[0][5:]))[0]
    ende = bis or _grenzen(int(reihe[-1][:4]), int(reihe[-1][5:]))[1]
    posten, _ = _laden(con, set(gewaehlt), konten, von, ende)
    posten, _ = sp.trennen(con, posten, modus)
    return posten


def _ausgaben_je_monat(posten: list[_Posten], reihe: list[str]) -> list[int]:
    index = {m: i for i, m in enumerate(reihe)}
    werte = [0] * len(reihe)
    for p in posten:
        i = index.get(_schluessel(p.datum))
        if i is not None:
            werte[i] += p.netto
    return werte


def _kategorie_reihen(posten: list[_Posten], reihe: list[str], konten: dict, extra: int | None
                      ) -> tuple[list[tuple[int, int]], dict[int, list[int]]]:
    """Ausgaben je Kategorie und Monat, Unterkategorien in den Eltern aufgerollt (Baumfolge, Reihen)."""
    index = {m: i for i, m in enumerate(reihe)}
    eigen: dict[int, list[int]] = defaultdict(lambda: [0] * len(reihe))
    for p in posten:
        i = index.get(_schluessel(p.datum))
        if i is None:
            continue
        for kid, w in p.teile:
            art = konten[kid]["art"]
            if art == "aufwand" or (kid == extra and w < 0):
                eigen[kid][i] += -w
    folge = _baum(konten, ("aufwand",), extra)
    summe = {i: list(eigen.get(i, [0] * len(reihe))) for i, _ in folge}
    for i, _ in reversed(folge):
        e = konten[i].get("eltern_id")
        if i != extra and e in summe:
            summe[e] = [a + b for a, b in zip(summe[e], summe[i])]
    return folge, summe


def _ganz(x: float) -> int:
    return int(round(x))


# ------------------------------------------------------------------ Trends
def _glatt(werte: list[int]) -> list[float | None]:
    """Zentrierter gleitender 2×12-Schnitt (klassische Zerlegung); an den Rändern ``None``."""
    n = len(werte)
    aus: list[float | None] = [None] * n
    for i in range(6, n - 6):
        aus[i] = (0.5 * werte[i - 6] + sum(werte[i - 5:i + 6]) + 0.5 * werte[i + 6]) / 12
    return aus


def _saison(werte: list[int], reihe: list[str], glatt: list[float | None]) -> list[float] | None:
    """Saisonfiguren je Kalendermonat (Median der Abweichungen vom gleitenden Schnitt, Summe 0); ab drei Jahren."""
    if len(werte) < st.SAISON_MONATE:
        return None
    je: dict[int, list[float]] = defaultdict(list)
    for i, g in enumerate(glatt):
        if g is not None:
            je[int(reihe[i][5:]) - 1].append(werte[i] - g)
    roh = [st.quantil(je[m], 0.5) if je[m] else 0.0 for m in range(12)]
    mitte = sum(roh) / 12
    return [r - mitte for r in roh]


def _kontrolle(werte: list[int], bereinigt: list[float], saison_je: list[float], steigung: float, reihe: list[str]
               ) -> list[dict]:
    """Kontrollkarte: Erwartung aus dem Median der höchstens zwölf Vormonate (trend- und saisonbereinigt)."""
    n = len(werte)
    erwartet: list[float | None] = [None] * n
    for i in range(6, n):
        frueher = [bereinigt[j] - steigung * j for j in range(max(0, i - 12), i)]
        erwartet[i] = st.quantil(frueher, 0.5) + steigung * i + saison_je[i]
    rest = [werte[i] - e for i, e in enumerate(erwartet) if e is not None]
    if rest:
        med = st.quantil(rest, 0.5)
        sigma = 1.4826 * st.quantil([abs(r - med) for r in rest], 0.5)
    else:
        sigma = 0.0
    sigma = max(sigma, 0.01 * st.quantil([abs(w) for w in werte], 0.5), 100.0)
    aus = []
    for i, e in enumerate(erwartet):
        if e is None:
            aus.append({"monat": reihe[i], "wert": werte[i], "erwartet": None, "unten": None, "oben": None,
                        "status": None})
            continue
        abw = abs(werte[i] - e)
        status = "auffaellig" if abw > 3 * sigma else "hinweis" if abw > 2 * sigma else "normal"
        aus.append({"monat": reihe[i], "wert": werte[i], "erwartet": _ganz(e), "unten": _ganz(e - 2 * sigma),
                    "oben": _ganz(e + 2 * sigma), "status": status})
    return aus


def _trend_angaben(bereinigt: list[float], genug: bool, schnitt: int) -> tuple[dict, float]:
    _s, _z, p = st.mann_kendall([round(x, 6) for x in bereinigt])
    steigung = st.sen_steigung(bereinigt)
    s_ganz = _ganz(steigung)
    signifikant = (p < st.ALPHA) if genug else None
    return {"steigung": s_ganz, "je_jahr": _ganz(steigung * 12), "p_promille": _ganz(p * 1000),
            "signifikant": signifikant,
            "richtung": "steigend" if s_ganz > 0 else "fallend" if s_ganz < 0 else "gleich",
            "je_jahr_promille": _ganz(steigung * 12 * 1000 / schnitt) if schnitt > 0 else None}, steigung


def _analyse(werte: list[int], reihe: list[str], mit_detail: bool) -> dict:
    n = len(werte)
    genug = n >= st.MINDEST_MONATE
    glatt = _glatt(werte)
    saison = _saison(werte, reihe, glatt)
    saison_je = [saison[int(m[5:]) - 1] if saison else 0.0 for m in reihe]
    bereinigt = [werte[i] - saison_je[i] for i in range(n)]
    schnitt = sum(werte) // n if n else 0
    trend, steigung = _trend_angaben(bereinigt, genug, schnitt) if n >= 3 else (None, 0.0)
    segmente, brueche = _segmente(werte, bereinigt, reihe)
    kontrolle = _kontrolle(werte, bereinigt, saison_je, steigung, reihe) if n else []
    aus: dict = {"trend": trend, "brueche": brueche, "segmente": segmente, "kontrolle": kontrolle,
                 "saison_spanne": _ganz(max(saison) - min(saison)) if saison else None}
    if mit_detail:
        aus.update(_detail(werte, bereinigt, glatt, saison, steigung))
    return aus


def _segmente(werte: list[int], bereinigt: list[float], reihe: list[str]) -> tuple[list[dict], list[dict]]:
    """Abschnitte gleichen Niveaus (Mittel der Rohwerte) und die Brüche dazwischen."""
    if not werte:
        return [], []
    starts = st.brueche(bereinigt)
    grenzen = list(zip([0] + starts, starts + [len(werte)]))
    mittel = [_ganz(sum(werte[a:b]) / (b - a)) for a, b in grenzen]
    segmente = [{"von": reihe[a], "bis": reihe[b - 1], "mittel": mittel[i]} for i, (a, b) in enumerate(grenzen)]
    brueche = [{"monat": reihe[starts[k]], "vorher": mittel[k], "nachher": mittel[k + 1],
                "differenz": mittel[k + 1] - mittel[k]} for k in range(len(starts))]
    return segmente, brueche


def _detail(werte: list[int], bereinigt: list[float], glatt: list[float | None], saison: list[float] | None,
            steigung: float) -> dict:
    n = len(werte)
    mitte = st.quantil([bereinigt[i] - steigung * i for i in range(n)], 0.5)
    return {"werte": werte, "glatt": [None if g is None else _ganz(g) for g in glatt],
            "linie": [_ganz(mitte + steigung * i) for i in range(n)],
            "saison": [_ganz(x) for x in saison] if saison else None,
            "bereinigt": [_ganz(b) for b in bereinigt] if saison else None}


def _trend_zeile(kid: int, ebene: int, werte: list[int], reihe: list[str], konten: dict, extra: int | None) -> dict:
    a = _analyse(werte, reihe, False)
    letzter = a["brueche"][-1] if a["brueche"] else None
    letzte12 = set(reihe[-12:])
    return {"id": kid, "name": konten[kid]["name"], "ebene": ebene,
            "eltern_id": konten[kid].get("eltern_id") if ebene else None,
            "unkategorisiert": kid == extra, "summe_12": sum(werte[-12:]), "schnitt": sum(werte) // len(werte),
            "verlauf": werte, "trend": a["trend"], "saison_spanne": a["saison_spanne"],
            "bruch": ({k: letzter[k] for k in ("monat", "vorher", "nachher")} if letzter else None),
            "auffaellig": [x["monat"] for x in a["kontrolle"] if x["status"] == "auffaellig" and x["monat"] in letzte12]}


def _kategorie_pruefen(konten: dict, kategorie_id: int | None, extra: int | None) -> None:
    if kategorie_id is None:
        return
    if kategorie_id not in konten or (konten[kategorie_id]["art"] != "aufwand" and kategorie_id != extra):
        raise ApiFehler(422, "kategorie_ungueltig", "Erwartet wird eine Ausgabenkategorie.",
                        {"kategorie_id": kategorie_id})


def trends(con, monate: int, konto_ids: list[int], heute: str, modus: str = "ohne",
           kategorie_id: int | None = None) -> dict:
    """``GET /api/berichte/trends``."""
    h = _heute(heute)
    gewaehlt, konten = _konten_waehlen(con, konto_ids)
    extra = _unkategorisiert(con)
    extra = extra if extra in konten else None
    _kategorie_pruefen(konten, kategorie_id, extra)
    reihe = _fenster(con, monate, h)
    posten = _posten_im_fenster(con, gewaehlt, konten, reihe, modus)
    folge, summen = _kategorie_reihen(posten, reihe, konten, extra)
    zeilen = [_trend_zeile(kid, ebene, summen[kid], reihe, konten, extra) for kid, ebene in folge if any(summen[kid])]
    gesamt = _ausgaben_je_monat(posten, reihe)
    werte = summen[kategorie_id] if kategorie_id is not None else gesamt
    detail = {"id": kategorie_id, "name": konten[kategorie_id]["name"] if kategorie_id is not None else "Alle Ausgaben",
              **(_analyse(werte, reihe, True) if reihe else {"werte": [], "trend": None})}
    return {"heute": heute, "zeitraum": monate, "monate": reihe, "mindest_monate": st.MINDEST_MONATE,
            "saison_monate": st.SAISON_MONATE, "genug": len(reihe) >= st.MINDEST_MONATE,
            "konten": _konten_kurz(gewaehlt, konten), "gesamt": {"verlauf": gesamt, "summe_12": sum(gesamt[-12:]),
                       "trend": _analyse(gesamt, reihe, False)["trend"] if reihe else None},
            "kategorien": zeilen, "detail": detail}


# ------------------------------------------------------------------ Prognose
def _variable_tage(con, gewaehlt: list[int], konten: dict, h: dt.date) -> dict[int, list[int]]:
    """Variable Ausgaben (ohne erkannte Serien) je Tag des letzten Jahres, nach Wochentag."""
    von = h - dt.timedelta(days=364)
    posten, _ = _laden(con, set(gewaehlt), konten, von, h)
    _fix_setzen(posten, _serien(con, set(gewaehlt), h, umbuchungen=True))
    je_tag: dict[dt.date, int] = defaultdict(int)
    for p in posten:
        if not p.fix:
            je_tag[p.datum] -= p.netto
    aus: dict[int, list[int]] = defaultdict(list)
    for n in range(365):
        d = von + dt.timedelta(days=n)
        aus[d.weekday()].append(je_tag.get(d, 0))
    return aus


def _faecher(start: int, tage: list[str], fest_je_tag: dict[str, int], variabel: dict[int, list[int]],
             rng: random.Random) -> list[list[int]]:
    pfade = []
    for _ in range(SIMULATIONEN):
        stand, pfad = start, [start]
        for d in tage[1:]:
            stand += fest_je_tag.get(d, 0) + rng.choice(variabel[dt.date.fromisoformat(d).weekday()])
            pfad.append(stand)
        pfade.append(pfad)
    return pfade


def _quantile(werte, qs=(0.1, 0.5, 0.9)) -> dict:
    return {f"p{int(q * 100)}": _ganz(st.quantil(werte, q)) for q in qs}


def _risiko(pfade: list[list[int]], tage_liste: list[str], p10: list[int], schwelle: int, ereignisse: list[dict]) -> dict:
    minima = [min(p[1:]) if len(p) > 1 else p[0] for p in pfade]
    eingang = _naechstes_gehalt(ereignisse)
    vor_eingang = None
    if eingang:
        bis = tage_liste.index(eingang["datum"]) if eingang["datum"] in tage_liste else len(tage_liste)
        vor_eingang = {"datum": eingang["datum"], "empfaenger": eingang["empfaenger"],
                       "unter_promille": sum(1 for p in pfade if bis > 1 and min(p[1:bis]) < schwelle)
                       * 1000 // SIMULATIONEN}
    return {"schwelle": schwelle, "unter_promille": sum(1 for m in minima if m < schwelle) * 1000 // SIMULATIONEN,
            "tiefststand": _quantile(minima), "ende": _quantile([p[-1] for p in pfade]), "vor_eingang": vor_eingang,
            "erster_tag_p10": next((tage_liste[i] for i, w in enumerate(p10) if w < schwelle), None)}


def _naechstes_gehalt(ereignisse: list[dict]) -> dict | None:
    """Der nächste große Eingang (mindestens halb so groß wie der größte erwartete Eingang), meist das Gehalt."""
    ein = [e for e in ereignisse if e["art"] == "einnahme"]
    if not ein:
        return None
    groesster = max(e["betrag"] for e in ein)
    return next(e for e in ein if e["betrag"] * 2 >= groesster)


def _jahr_prognose(werte_hist: list[int], laufend: int, anteil_rest: Fraction, schritte: int, saat: str
                   ) -> tuple[list[list[float]], list[float]]:
    """Simulierte Monatswerte von laufendem Monat bis Dezember; der laufende Monat = bisher + Rest der Prognose."""
    pfade = st.prognose_pfade(werte_hist, schritte, 400, saat)
    aus, summen = [], []
    for p in pfade:
        werte = [max(0.0, w) for w in p]
        werte[0] = laufend + werte[0] * float(anteil_rest)
        aus.append(werte)
        summen.append(sum(werte))
    return aus, summen


def _jahr_eintrag(werte_hist: list[int], ist: list[int], laufend: int, anteil, schritte, saat, vorjahr) -> dict:
    bisher = sum(ist) + laufend
    _, summen = _jahr_prognose(werte_hist, laufend, anteil, schritte, saat)
    voll = [s + bisher - laufend for s in summen]
    q = _quantile(voll)
    return {"bisher": bisher, "erwartet": max(q["p50"], bisher), "unten": max(q["p10"], bisher),
            "oben": max(q["p90"], bisher), "vorjahr": vorjahr}


def prognose(con, tage: int, schwelle: int, konto_ids: list[int], heute: str) -> dict:
    """``GET /api/berichte/prognose``."""
    from .auswertungen import vorschau
    h = _heute(heute)
    v = vorschau(con, tage, konto_ids, heute)
    gewaehlt = [k["id"] for k in v["konten"]]
    _, konten = _konten_waehlen(con, gewaehlt)
    fest_je_tag: dict[str, int] = defaultdict(int)
    for e in v["ereignisse"]:
        fest_je_tag[e["datum"]] += e["betrag"]
    tage_liste = v["verlauf"]["tage"]
    rng = random.Random(f"kontor-prognose-{heute}-{tage}-{','.join(map(str, gewaehlt))}")
    pfade = _faecher(v["start"], tage_liste, fest_je_tag, _variable_tage(con, gewaehlt, konten, h), rng)
    verlauf: dict = {"tage": tage_liste, "fest": v["verlauf"]["fest"]}
    for q in (0.1, 0.25, 0.5, 0.75, 0.9):
        verlauf[f"p{int(q * 100)}"] = [_ganz(st.quantil([p[i] for p in pfade], q)) for i in range(len(tage_liste))]
    return {"heute": heute, "tage": tage, "konten": v["konten"], "start": v["start"], "simulationen": SIMULATIONEN,
            "verlauf": verlauf, "risiko": _risiko(pfade, tage_liste, verlauf["p10"], schwelle, v["ereignisse"]),
            "ereignisse": v["ereignisse"],
            "jahr": _jahr(con, gewaehlt, konten, h)}


def _jahr(con, gewaehlt: list[int], konten: dict, h: dt.date) -> dict:
    reihe_hist = _fenster(con, 0, h)
    posten = _posten_im_fenster(con, gewaehlt, konten, reihe_hist + [_schluessel(h)], bis=h)
    reihe_alle = reihe_hist + [_schluessel(h)]
    gesamt = _ausgaben_je_monat(posten, reihe_alle)
    ein = [0] * len(reihe_alle)
    idx = {m: i for i, m in enumerate(reihe_alle)}
    for p in posten:
        if p.art == "einnahme":
            ein[idx[_schluessel(p.datum)]] += p.betrag
    monate = [f"{h.year:04d}-{m:02d}" for m in range(1, 13)]
    schritte = 13 - h.month
    tage_monat = _grenzen(h.year, h.month)[1].day
    anteil = Fraction(tage_monat - h.day, tage_monat)

    def eintrag(werte_alle: list[int], saat: str) -> tuple[dict, list[int | None]]:
        hist = werte_alle[:-1]
        ist = [hist[idx[m]] if m in idx and idx[m] < len(hist) else None for m in monate[:h.month - 1]]
        ist_voll = [w if w is not None else 0 for w in ist]
        vorjahr = sum(hist[idx[m]] for m in idx if m.startswith(f"{h.year - 1:04d}-") and idx[m] < len(hist))
        e = _jahr_eintrag(hist, ist_voll, werte_alle[-1], anteil, schritte, saat, vorjahr)
        return e, ist + [None] * (12 - len(ist))

    haupt, ist = eintrag(gesamt, f"jahr-{h.isoformat()}-gesamt")
    pfade, _ = _jahr_prognose(gesamt[:-1], gesamt[-1], anteil, schritte, f"jahr-{h.isoformat()}-gesamt")
    band = {f"p{q}": [None] * (h.month - 1) + [_ganz(st.quantil([p[i] for p in pfade], q / 100)) for i in range(schritte)]
            for q in (10, 50, 90)}
    extra = _unkategorisiert(con)
    folge, summen = _kategorie_reihen(posten, reihe_alle, konten, extra if extra in konten else None)
    kategorien = []
    for kid, ebene in folge:
        if ebene or not any(summen[kid]):
            continue
        e, _ = eintrag(summen[kid], f"jahr-{h.isoformat()}-{kid}")
        kategorien.append({"id": kid, "name": konten[kid]["name"], **e})
    kategorien.sort(key=lambda x: (-x["erwartet"], x["name"]))
    einnahmen, _ = eintrag(ein, f"jahr-{h.isoformat()}-einnahmen")
    return {"jahr": h.year, "monate": monate, "ist": ist, "laufend": {"monat": _schluessel(h), "bisher": gesamt[-1]},
            **haupt, **band, "einnahmen": einnahmen, "kategorien": kategorien,
            "methode": "holt_winters" if len(gesamt) - 1 >= 24 else "glaettung", "basis_monate": len(gesamt) - 1}


# ------------------------------------------------------------------ Muster
def _t_quantil(df: int, z: float = 1.6449) -> float:
    """Quantil der t-Verteilung (Cornish-Fisher-Näherung)."""
    if df <= 0:
        return float("inf")
    return z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df ** 2)


def _konsum(ein: list[int], aus: list[int], reihe: list[str]) -> dict:
    n = len(reihe)
    punkte = [{"monat": reihe[i], "einnahmen": ein[i], "ausgaben": aus[i]} for i in range(n)]
    ergebnis: dict = {"punkte": punkte, "n": n, "steigung_promille": None, "unten_promille": None,
                      "oben_promille": None, "r2_promille": None, "jahresvergleich": None}
    if n >= 3:
        me, ma = sum(ein) / n, sum(aus) / n
        sxx = sum((e - me) ** 2 for e in ein)
        if sxx > 0:
            b = sum((ein[i] - me) * (aus[i] - ma) for i in range(n)) / sxx
            a = ma - b * me
            sse = sum((aus[i] - a - b * ein[i]) ** 2 for i in range(n))
            syy = sum((x - ma) ** 2 for x in aus)
            se = math.sqrt(sse / (n - 2) / sxx) if n > 2 else 0.0
            t = _t_quantil(n - 2)
            ergebnis.update({"steigung_promille": _ganz(b * 1000), "unten_promille": _ganz((b - t * se) * 1000),
                             "oben_promille": _ganz((b + t * se) * 1000), "achse_cent": _ganz(a),
                             "r2_promille": _ganz((1 - sse / syy) * 1000) if syy > 0 else None})
    if n >= 24:
        ev, e1, av, a1 = sum(ein[-24:-12]), sum(ein[-12:]), sum(aus[-24:-12]), sum(aus[-12:])
        ergebnis["jahresvergleich"] = {
            "einnahmen_vorher": ev, "einnahmen": e1, "ausgaben_vorher": av, "ausgaben": a1,
            "mehr_einnahmen": e1 - ev, "mehr_ausgaben": a1 - av,
            "quote_promille": (a1 - av) * 1000 // (e1 - ev) if e1 - ev > 0 else None,
            "von": reihe[-24], "bis": reihe[-1]}
    return ergebnis


def _sparquote(ein: list[int], aus: list[int]) -> dict:
    n = len(ein)
    monatlich = [(ein[i] - aus[i]) * 1000 // ein[i] if ein[i] > 0 else None for i in range(n)]
    rollierend: list[int | None] = []
    for i in range(n):
        if i < 11:
            rollierend.append(None)
            continue
        e, a = sum(ein[i - 11:i + 1]), sum(aus[i - 11:i + 1])
        rollierend.append((e - a) * 1000 // e if e > 0 else None)
    da = [x for x in monatlich if x is not None]
    return {"monatlich": monatlich, "rollierend": rollierend,
            "median_promille": _ganz(st.quantil(da, 0.5)) if da else None,
            "unteres_quartil": _ganz(st.quantil(da, 0.25)) if da else None,
            "oberes_quartil": _ganz(st.quantil(da, 0.75)) if da else None,
            "negativ": sum(1 for i in range(n) if ein[i] - aus[i] < 0)}


def _zahltage(posten: list[_Posten]) -> tuple[dict | None, list[dt.date]]:
    """Haupteinnahmequelle (größte Summe je Empfänger) und ihre Eingangstage (je Monat der erste große)."""
    je: dict[int, int] = defaultdict(int)
    for p in posten:
        if p.art == "einnahme" and p.empfaenger_id is not None:
            je[p.empfaenger_id] += p.betrag
    if not je:
        return None, []
    eid = max(je, key=lambda x: (je[x], -x))
    betraege = [p.betrag for p in posten if p.art == "einnahme" and p.empfaenger_id == eid]
    grenze = st.quantil(betraege, 0.5) / 2
    tage: dict[str, dt.date] = {}
    name = None
    for p in posten:
        if p.art == "einnahme" and p.empfaenger_id == eid and p.betrag >= grenze:
            tage.setdefault(_schluessel(p.datum), p.datum)
            name = p.empfaenger
    return {"id": eid, "name": name}, sorted(tage.values())


def _variabel_je_tag(posten: list[_Posten]) -> dict[dt.date, int]:
    aus: dict[dt.date, int] = defaultdict(int)
    for p in posten:
        if not p.fix and p.art in ("ausgabe", "erstattung"):
            aus[p.datum] += p.netto
    return aus


def _tag_zeile(t: int, w: list[int]) -> dict:
    """Mittel und 95-%-Intervall (Normalnäherung) der Ausgaben am Tag *t* nach dem Eingang."""
    m = sum(w) / len(w)
    sd = math.sqrt(sum((x - m) ** 2 for x in w) / (len(w) - 1)) if len(w) > 1 else 0.0
    rand = 1.96 * sd / math.sqrt(len(w))
    return {"tag": t, "schnitt": _ganz(m), "unten": _ganz(m - rand), "oben": _ganz(m + rand), "n": len(w)}


def _tageszeilen(zyklen: list[list[int]]) -> list[dict]:
    """Je Tag seit dem Eingang, solange mindestens die Hälfte der Zyklen so lang ist."""
    zeilen = []
    for t in range(max(len(z) for z in zyklen)):
        w = [z[t] for z in zyklen if len(z) > t]
        if len(w) * 2 < len(zyklen):
            break
        zeilen.append(_tag_zeile(t, w))
    return zeilen


def _zahltag(posten: list[_Posten]) -> dict | None:
    quelle, tage = _zahltage(posten)
    if quelle is None or len(tage) < 4:
        return None
    variabel = _variabel_je_tag(posten)
    zyklen = [[variabel.get(a + dt.timedelta(days=t), 0) for t in range((b - a).days)] for a, b in zip(tage, tage[1:])]
    lang = [z for z in zyklen if len(z) > 7]
    frueh = [sum(z[:7]) / 7 for z in lang]
    spaet = [sum(z[7:]) / (len(z) - 7) for z in lang]
    f = sum(frueh) / len(frueh) if frueh else 0.0
    s = sum(spaet) / len(spaet) if spaet else 0.0
    diff = [a - b for a, b in zip(frueh, spaet)]
    p_wert = _vorzeichen_test(diff)
    return {"quelle": quelle, "zyklen": len(zyklen), "tage": _tageszeilen(zyklen), "frueh_schnitt": _ganz(f),
            "spaet_schnitt": _ganz(s), "verhaeltnis_promille": _ganz(f * 1000 / s) if s > 0 else None,
            "p_promille": _ganz(p_wert * 1000), "signifikant": (p_wert < st.ALPHA) if len(diff) >= 6 else None,
            "frueh_tage": 7}


def _vorzeichen_test(diff: list[float], runden: int = 2000) -> float:
    """Permutationstest mit Vorzeichenwechsel (gepaart, zweiseitig) auf den Mittelwert der Differenzen."""
    if not diff:
        return 1.0
    beob = abs(sum(diff))
    rng = random.Random("kontor-zahltag")
    treffer = sum(1 for _ in range(runden) if abs(sum(d if rng.random() < 0.5 else -d for d in diff)) >= beob - 1e-9)
    return (treffer + 1) / (runden + 1)


ABSCHNITTE = ((1, 7), (8, 14), (15, 21), (22, 31))


def _spalte(tag: int) -> int:
    return next(i for i, (a, b) in enumerate(ABSCHNITTE) if a <= tag <= b)


def _kalendertage(reihe: list[str]) -> list[list[int]]:
    """Zahl der Kalendertage im Zeitraum je Wochentag und Abschnitt."""
    tage = [[0] * 4 for _ in range(7)]
    for m in reihe:
        von, bis = _grenzen(int(m[:4]), int(m[5:]))
        for n in range((bis - von).days + 1):
            d = von + dt.timedelta(days=n)
            tage[d.weekday()][_spalte(d.day)] += 1
    return tage


def _raster(posten: list[_Posten], reihe: list[str]) -> dict:
    summe = [[0] * 4 for _ in range(7)]
    tage = _kalendertage(reihe)
    for d, n in _variabel_je_tag(posten).items():
        summe[d.weekday()][_spalte(d.day)] += n
    return {"spalten": [f"{a}.–{b}." for a, b in ABSCHNITTE],
            "werte": [[summe[w][s] // max(1, tage[w][s]) for s in range(4)] for w in range(7)],
            "wochentage": [sum(summe[w]) // max(1, sum(tage[w])) for w in range(7)]}


def _lorenz(betraege: list[int]) -> list[list[int]]:
    x = sorted(betraege)
    n, gesamt = len(x), sum(x)
    if not n or gesamt <= 0:
        return [[0, 0], [1000, 1000]]
    punkte = sorted({0, n} | {n * k // 40 for k in range(41)})
    kum = [0]
    for v in x:
        kum.append(kum[-1] + v)
    return [[i * 1000 // n, kum[i] * 1000 // gesamt] for i in punkte]


def _je_empfaenger(posten: list[_Posten]) -> tuple[list[tuple], dict]:
    je: dict = defaultdict(int)
    namen: dict = {}
    for p in posten:
        je[p.empfaenger_id] += p.betrag
        namen[p.empfaenger_id] = p.empfaenger
    return sorted(je.items(), key=lambda x: (-x[1], namen[x[0]] or "")), namen


def _empf(eid, namen: dict) -> dict | None:
    return {"id": eid, "name": namen[eid]} if eid is not None else None


def _quellen(posten: list[_Posten]) -> dict:
    """Einnahmequellen nach Empfänger mit Herfindahl-Index (Summe der quadrierten Anteile)."""
    rang, namen = _je_empfaenger([p for p in posten if p.art == "einnahme"])
    gesamt = sum(v for _, v in rang)
    if gesamt <= 0:
        return {"hhi_promille": None, "effektiv_zehntel": None, "quellen": []}
    hhi = sum((Fraction(v, gesamt) ** 2 for _, v in rang), Fraction(0))
    return {"hhi_promille": int(hhi * 1000), "effektiv_zehntel": _ganz(float(10 / hhi)),
            "quellen": [{"empfaenger": _empf(k, namen), "summe": v, "anteil_promille": v * 1000 // gesamt}
                        for k, v in rang[:TOP]]}


def _konzentration(posten: list[_Posten]) -> dict:
    ausgaben = [p for p in posten if p.art == "ausgabe"]
    betraege = [p.betrag for p in ausgaben]
    gesamt = sum(betraege)
    oben = sorted(betraege, reverse=True)[:max(1, len(betraege) // 5)]
    rang, namen = _je_empfaenger(ausgaben)
    kum, top = 0, []
    for eid, s in rang[:TOP]:
        kum += s
        top.append({"empfaenger": _empf(eid, namen), "summe": s, "anteil_promille": s * 1000 // gesamt,
                    "kumuliert_promille": kum * 1000 // gesamt})
    return {"anzahl": len(betraege), "summe": gesamt, "lorenz": _lorenz(betraege),
            "gini_promille": st.gini_promille(betraege),
            "top20_promille": sum(oben) * 1000 // gesamt if gesamt else None,
            "anteil_empfaenger_80": _anteil_fuer(rang, gesamt, 800),
            "empfaenger_top": top, "empfaenger_anzahl": len(rang), "einnahmen": _quellen(posten)}


def _anteil_fuer(rang: list, gesamt: int, ziel_promille: int) -> int | None:
    """Wie viele Empfänger (Anzahl) zusammen *ziel_promille* der Ausgaben ausmachen."""
    if gesamt <= 0:
        return None
    kum = 0
    for i, (_, s) in enumerate(rang):
        kum += s
        if kum * 1000 >= ziel_promille * gesamt:
            return i + 1
    return len(rang)


def muster(con, monate: int, konto_ids: list[int], heute: str, modus: str = "ohne") -> dict:
    """``GET /api/berichte/muster``."""
    h = _heute(heute)
    gewaehlt, konten = _konten_waehlen(con, konto_ids)
    reihe = _fenster(con, monate, h)
    posten = _posten_im_fenster(con, gewaehlt, konten, reihe, modus)
    if reihe:
        _fix_setzen(posten, _serien(con, set(gewaehlt), h))
    aus = _ausgaben_je_monat(posten, reihe)
    index = {m: i for i, m in enumerate(reihe)}
    ein = [0] * len(reihe)
    for p in posten:
        if p.art == "einnahme":
            ein[index[_schluessel(p.datum)]] += p.betrag
    letzte12 = set(reihe[-12:])
    return {"heute": heute, "zeitraum": monate, "monate": reihe, "konten": _konten_kurz(gewaehlt, konten),
            "konsum": _konsum(ein, aus, reihe), "sparquote": _sparquote(ein, aus),
            "zahltag": _zahltag(posten), "raster": _raster(posten, reihe),
            "konzentration": _konzentration([p for p in posten if _schluessel(p.datum) in letzte12]),
            "konzentration_von": reihe[-12] if len(reihe) >= 12 else (reihe[0] if reihe else None)}


# ------------------------------------------------------------------ Preise und Laufzeiten
def _monate_zwischen(a: str, b: str) -> int:
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7]) - (1 if int(b[8:10]) < int(a[8:10]) else 0)


def _plus_tage(datum: str, tage: int) -> str:
    return (dt.date.fromisoformat(datum) + dt.timedelta(days=tage)).isoformat()


def _laufzeiten(serien: list[dict], heute: str, erster: str | None) -> dict:
    daten, liste = [], []
    for s in serien:
        beendet = s["status"] == "beendet"
        monate = max(0, _monate_zwischen(s["erste"], s["letzte"] if beendet else heute))
        daten.append((monate, beendet))
        liste.append({"schluessel": s["schluessel"], "empfaenger": s["empfaenger"], "status": s["status"],
                      "rhythmus": s["rhythmus"], "erste": s["erste"], "letzte": s["letzte"], "monate": monate,
                      "betrag": -s["betrag"], "konto_id": s["konto_id"],
                      # beginnt in den ersten fünf Wochen der Daten: der Vertrag kann älter sein (links zensiert)
                      "ab_beginn": erster is not None and s["erste"] <= _plus_tage(erster, 35)})
    kurve = st.kaplan_meier(daten)

    def ueberleben(t: int) -> int:
        return [s for zeit, s in kurve if zeit <= t][-1]

    for v in liste:
        v["ueberleben_promille"] = ueberleben(v["monate"]) if v["status"] != "beendet" else None
    liste.sort(key=lambda v: (v["status"] == "beendet", -v["monate"], v["empfaenger"]["name"]))
    median = next((t for t, s in kurve if s <= 500), None)
    return {"kurve": [{"monate": t, "ueberleben_promille": s} for t, s in kurve], "median_monate": median,
            "beendet": sum(1 for _, e in daten if e), "laufend": sum(1 for _, e in daten if not e),
            "laengste": max((t for t, _ in daten), default=0), "vertraege": liste}


def _preis_am(zahlungen: list[tuple[int, str, int]], bis: str) -> int | None:
    preis = None
    for _, d, b in zahlungen:
        if d > bis:
            break
        preis = abs(b)
    return preis


def festpreis(s: dict) -> bool:
    """Vertrag mit festem Preis: Mindestens die Hälfte aufeinanderfolgender Zahlungen ist gleich hoch."""
    z = s["_zahlungen"]
    paare = len(z) - 1
    return paare >= 1 and 2 * sum(1 for i in range(1, len(z)) if z[i][2] == z[i - 1][2]) >= paare


def _index_glied(serien: list[dict], bis_vorher: str, bis: str, monat: str) -> Fraction | None:
    """Verhältnis der Jahreskosten zu neuen und alten Preisen über die Verträge mit beiden Preisen."""
    oben = unten = 0
    for s in serien:
        if s["status"] == "beendet" and s["letzte"] < monat:
            continue
        p0, p1 = _preis_am(s["_zahlungen"], bis_vorher), _preis_am(s["_zahlungen"], bis)
        if p0 is None or p1 is None:
            continue
        menge = 12 // MONATE_JE_RHYTHMUS[s["rhythmus"]]
        oben += menge * p1
        unten += menge * p0
    return Fraction(oben, unten) if unten else None


def _preisindex(serien: list[dict], reihe: list[str]) -> list[int]:
    ende = {m: _grenzen(int(m[:4]), int(m[5:]))[1].isoformat() for m in reihe}
    index = [Fraction(10_000)]
    for vorher, m in zip(reihe, reihe[1:]):
        glied = _index_glied(serien, ende[vorher], ende[m], m)
        index.append(index[-1] * glied if glied is not None else index[-1])
    return [int(round(i)) for i in index]


def _preisaenderung(s: dict, seit: str) -> dict | None:
    """Letzte Preisänderung eines Vertrags nach *seit*."""
    z = s["_zahlungen"]
    wechsel = [(z[i][1], abs(z[i - 1][2]), abs(z[i][2])) for i in range(1, len(z)) if z[i][2] != z[i - 1][2]]
    if not wechsel or wechsel[-1][0] <= seit:
        return None
    datum, vorher, jetzt = wechsel[-1]
    menge = 12 // MONATE_JE_RHYTHMUS[s["rhythmus"]]
    return {"schluessel": s["schluessel"], "empfaenger": s["empfaenger"], "rhythmus": s["rhythmus"],
            "status": s["status"], "datum": datum, "vorher": vorher, "jetzt": jetzt,
            "aenderung_promille": (jetzt - vorher) * 1000 // vorher if vorher else None,
            "je_jahr": (jetzt - vorher) * menge}


def _vor_einem_jahr(h: dt.date) -> dt.date:
    return h.replace(year=h.year - 1, day=min(h.day, 28)) if (h.month, h.day) == (2, 29) else h.replace(year=h.year - 1)


def _teuerung(alle: list[dict], h: dt.date) -> dict:
    serien = [s for s in alle if festpreis(s)]
    ohne = sum(1 for s in alle if s["status"] != "beendet" and not festpreis(s))
    erste = min((s["erste"] for s in serien), default=None)
    if erste is None:
        return {"monate": [], "index": [], "rate_12_promille": None, "vertraege": [], "anzahl": 0,
                "ohne_festpreis": ohne, "mehr_je_jahr": 0}
    reihe = _monatsreihe(max((int(erste[:4]), int(erste[5:7])), _monat_plus(h.year, h.month, -35)), (h.year, h.month))
    werte = _preisindex(serien, reihe)
    seit = _vor_einem_jahr(h).isoformat()
    geaendert = [a for a in (_preisaenderung(s, seit) for s in serien) if a is not None]
    geaendert.sort(key=lambda v: (-abs(v["je_jahr"]), v["empfaenger"]["name"]))
    return {"monate": reihe, "index": werte,
            "rate_12_promille": (werte[-1] * 1000 // werte[-13] - 1000) if len(werte) >= 13 else None,
            "vertraege": geaendert, "anzahl": sum(1 for s in serien if s["status"] != "beendet"),
            "ohne_festpreis": ohne, "mehr_je_jahr": sum(v["je_jahr"] for v in geaendert)}


def preise(con, konto_ids: list[int], heute: str) -> dict:
    """``GET /api/berichte/preise``."""
    h = _heute(heute)
    gewaehlt, konten = _konten_waehlen(con, konto_ids)
    serien = [s for s in _serien(con, set(gewaehlt), h) if s["richtung"] == "ausgabe"]
    return {"heute": heute, "konten": _konten_kurz(gewaehlt, konten), "laufzeiten": _laufzeiten(serien, heute, con.execute("SELECT MIN(datum) AS d FROM buchung").fetchone()["d"]),
            "teuerung": _teuerung(serien, h)}


# ------------------------------------------------------------------ Parameter der Endpunkte
def _zeitraum(q, werte: tuple[int, ...], vorgabe: int) -> int:
    w = q.auswahl("monate", tuple(str(x) for x in werte))
    return int(w) if w is not None else vorgabe


def _tage(q) -> int:
    w = q.auswahl("tage", tuple(str(x) for x in PROGNOSE_TAGE))
    return int(w) if w is not None else 60


#: Name → (Funktion, erlaubte Parameter, Leser der Argumente nach ``con``)
BERICHTE = {
    "trends": (trends, ("monate", "konto_id", "sonderposten", "kategorie_id"),
               lambda q, h: (_zeitraum(q, ZEITRAEUME, 36), q.ganzzahlen("konto_id"), h, sp.modus_lesen(q),
                             q.ganzzahl("kategorie_id", 1))),
    "prognose": (prognose, ("tage", "schwelle", "konto_id"),
                 lambda q, h: (_tage(q), q.ganzzahl("schwelle", -10**12, 10**12) or 0, q.ganzzahlen("konto_id"), h)),
    "muster": (muster, ("monate", "konto_id", "sonderposten"),
               lambda q, h: (_zeitraum(q, ZEITRAEUME, 24), q.ganzzahlen("konto_id"), h, sp.modus_lesen(q))),
    "preise": (preise, ("konto_id",), lambda q, h: (q.ganzzahlen("konto_id"), h)),
}

__all__ = ["BERICHTE"]
