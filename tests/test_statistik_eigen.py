"""Core-Tests zum Feature „statistik“ (D-340): vier Berichte mit statistischen Verfahren.

- ``trends``: je Kategorie Trend (Mann-Kendall-Test, Sen-Steigung), Strukturbrüche (PELT), Kontrollkarte und – ab
  drei Jahren – Saison; nur ganze Monate, Signifikanz erst ab ``mindest_monate`` (18) Monaten.
- ``prognose``: Kontostand als Fächer (Monte-Carlo, Tage aus der Vergangenheit gleichen Wochentags) mit Risiko unter
  einer Schwelle; Hochrechnung des laufenden Jahres mit Intervall (Holt-Winters bzw. Glättung).
- ``muster``: marginale Konsumquote (Regression, Jahresvergleich), rollierende Sparquote, Zahltag-Effekt,
  Wochentag × Monatsabschnitt, Konzentration (Lorenzkurve, Gini, Herfindahl der Einnahmen).
- ``preise``: Laufzeit von Verträgen (Kaplan-Meier) und persönliche Teuerung der Verträge (verketteter Index).

Die Testwelt: 24 ganze Monate 2024-07 … 2026-06, heute 2026-07-15. Lohn 3.000 €, ab 2025-07 3.400 €; Miete 800 €, ab
2025-07 950 € (Bruch); Lebensmittel steigen je Monat um genau 6 € (Trend, ohne Empfänger, also keine Serie);
Streaming 12,99 €, ab 2026-01 13,99 €; Zeitschrift 9,90 € nur zehn Monate (beendet); ein Einkauf von 3.000 € im Mai
2026 (Ausreißer).
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from kontor import statistik
from kontor.app import create_app
from kontor.config import KontorConfig

ERSTER = (2024, 7)
N = 24


def _monat(i: int) -> tuple[int, int]:
    j, m = ERSTER[0], ERSTER[1] + i
    return j + (m - 1) // 12, (m - 1) % 12 + 1


def _lohn(i):
    return 300_000 if i < 12 else 340_000


def _miete(i):
    return 80_000 if i < 12 else 95_000


def _lebensmittel(i):
    return 20_000 + 600 * i


def _streaming(i):
    return 1_299 if _monat(i) < (2026, 1) else 1_399


def _zeitschrift(i):
    return 990 if i < 10 else 0


def _einkauf(i):
    return 300_000 if _monat(i) == (2026, 5) else 0


def _ausgaben(i):
    return _miete(i) + _lebensmittel(i) + _streaming(i) + _zeitschrift(i) + _einkauf(i)


@pytest.fixture(scope="module")
def welt(tmp_path_factory):
    pfad = tmp_path_factory.mktemp("statistik")
    c = TestClient(create_app(KontorConfig(datenbank=pfad / "k.sqlite3", mock_modus=True,
                                           mock_heute=dt.date(2026, 7, 15), planer_starten=False)))

    def konto(name, art):
        r = c.post("/api/konten", json={"name": name, "art": art})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def empf(name):
        r = c.post("/api/empfaenger", json={"name": name})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    k = {"giro": konto("Giro", "girokonto"), "lohn": konto("Gehalt", "ertrag"), "miete": konto("Miete", "aufwand"),
         "leb": konto("Lebensmittel", "aufwand"), "abo": konto("Abos", "aufwand"), "kauf": konto("Einkäufe", "aufwand")}
    e = {"ag": empf("Arbeitgeber"), "vm": empf("Vermieter"), "st": empf("Streamingdienst"), "zs": empf("Verlag")}

    def buchen(datum, kat, betrag, empfaenger=None):
        d = {"datum": datum, "verwendungszweck": "x",
             "splits": [{"konto_id": k["giro"], "betrag": -betrag}, {"konto_id": k[kat], "betrag": betrag}]}
        if empfaenger:
            d["empfaenger_id"] = e[empfaenger]
        r = c.post("/api/buchungen", json=d)
        assert r.status_code == 201, r.text

    for i in range(N + 1):          # dazu der laufende Monat Juli 2026 bis zum 15.
        j, m = _monat(i)
        buchen(f"{j:04d}-{m:02d}-01", "lohn", -_lohn(min(i, N - 1)), "ag")
        buchen(f"{j:04d}-{m:02d}-03", "miete", _miete(min(i, N - 1)), "vm")
        buchen(f"{j:04d}-{m:02d}-10", "leb", _lebensmittel(i))
        buchen(f"{j:04d}-{m:02d}-15", "abo", _streaming(min(i, N - 1)), "st")
        if _zeitschrift(i):
            buchen(f"{j:04d}-{m:02d}-20", "abo", _zeitschrift(i), "zs")
        if _einkauf(i):
            buchen(f"{j:04d}-{m:02d}-12", "kauf", _einkauf(i))
    return c, k


def _get(c, name, **params):
    r = c.get(f"/api/berichte/{name}", params=params)
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ Verfahren (öffentliche Funktionen)
def test_mann_kendall_und_sen():
    s, _z, p = statistik.mann_kendall(list(range(20)))
    assert s == 190 and p < 0.001
    assert statistik.mann_kendall([5] * 20)[2] == 1.0
    assert statistik.sen_steigung([0, 2, 4, 6, 8, 10, 100]) == 2


def test_brueche_findet_stufe_und_keine_im_rauschen():
    assert statistik.brueche([10_000] * 8 + [50_000] * 8) == [8]
    assert statistik.brueche([10_000, 10_100, 9_900, 10_050, 9_950] * 4) == []


def test_kaplan_meier_und_gini():
    assert statistik.kaplan_meier([(5, True), (10, True), (10, False), (20, True)]) == [
        (0, 1000), (5, 750), (10, 500), (20, 0)]
    assert statistik.gini_promille([1, 1, 1, 1]) == 0
    assert statistik.gini_promille([0, 0, 0, 10]) == 750


def test_prognose_reihe_konstant():
    for p10, p50, p90 in statistik.prognose_reihe([1_000] * 36, 6):
        assert p10 == p50 == p90 == 1_000


# ------------------------------------------------------------------ trends
def test_trends_trend_bruch_und_kontrolle(welt):
    c, k = welt
    b = _get(c, "trends", monate="0")
    assert b["monate"][0] == "2024-07" and b["monate"][-1] == "2026-06" and len(b["monate"]) == N
    assert b["genug"] is True and b["mindest_monate"] == 18
    kat = {z["name"]: z for z in b["kategorien"]}
    leb = kat["Lebensmittel"]
    assert leb["trend"]["richtung"] == "steigend" and leb["trend"]["signifikant"] is True
    assert leb["trend"]["steigung"] == 600 and leb["trend"]["je_jahr"] == 7_200
    assert leb["summe_12"] == sum(_lebensmittel(i) for i in range(12, 24))
    assert kat["Miete"]["bruch"] == {"monat": "2025-07", "vorher": 80_000, "nachher": 95_000}
    assert leb["bruch"] is None
    # Detail: Gesamtausgaben, der Einkauf im Mai 2026 fällt aus dem Band
    d = b["detail"]
    assert d["id"] is None and d["werte"] == [_ausgaben(i) for i in range(N)]
    status = {x["monat"]: x["status"] for x in d["kontrolle"]}
    assert status["2026-05"] == "auffaellig"
    assert all(x["unten"] <= x["erwartet"] <= x["oben"] for x in d["kontrolle"] if x["erwartet"] is not None)
    assert d["saison"] is None          # weniger als drei Jahre: keine Saison


def test_trends_detail_kategorie_und_zu_wenig_daten(welt):
    c, k = welt
    d = _get(c, "trends", monate="0", kategorie_id=str(k["miete"]))["detail"]
    assert d["id"] == k["miete"] and d["name"] == "Miete"
    assert [(s["von"], s["bis"], s["mittel"]) for s in d["segmente"]] == [("2024-07", "2025-06", 80_000),
                                                                          ("2025-07", "2026-06", 95_000)]
    kurz = _get(c, "trends", monate="12")
    assert kurz["genug"] is False and len(kurz["monate"]) == 12
    leb = next(z for z in kurz["kategorien"] if z["name"] == "Lebensmittel")
    assert leb["trend"]["signifikant"] is None
    r = c.get("/api/berichte/trends", params={"kategorie_id": str(k["giro"])})
    assert r.status_code == 422


# ------------------------------------------------------------------ prognose
def test_prognose_faecher_und_risiko(welt):
    c, k = welt
    b = _get(c, "prognose", tage="30", schwelle="100000")
    v = b["verlauf"]
    assert len(v["tage"]) == 31 and v["tage"][0] == "2026-07-15"
    assert v["p10"][0] == v["p50"][0] == v["p90"][0] == b["start"]
    for i in range(31):
        assert v["p10"][i] <= v["p25"][i] <= v["p50"][i] <= v["p75"][i] <= v["p90"][i]
    r = b["risiko"]
    assert r["schwelle"] == 100_000 and 0 <= r["unter_promille"] <= 1000
    assert r["tiefststand"]["p10"] <= r["tiefststand"]["p50"] <= r["tiefststand"]["p90"]
    assert b == _get(c, "prognose", tage="30", schwelle="100000")      # reproduzierbar


def test_prognose_jahr(welt):
    c, k = welt
    j = _get(c, "prognose")["jahr"]
    assert j["jahr"] == 2026 and len(j["monate"]) == 12
    bisher = sum(_ausgaben(i) for i in range(18, 24)) + _miete(23) + _lebensmittel(24) + _streaming(23)
    assert j["bisher"] == bisher
    assert j["ist"][:6] == [_ausgaben(i) for i in range(18, 24)] and j["ist"][7] is None
    assert bisher <= j["unten"] <= j["erwartet"] <= j["oben"]
    assert j["vorjahr"] == sum(_ausgaben(i) for i in range(6, 18))
    assert {x["name"] for x in j["kategorien"]} >= {"Miete", "Lebensmittel", "Abos"}


# ------------------------------------------------------------------ muster
def test_muster_konsum_und_sparquote(welt):
    c, k = welt
    b = _get(c, "muster", monate="24")
    assert len(b["monate"]) == N
    jv = b["konsum"]["jahresvergleich"]
    ein_vor, ein = 12 * 300_000, 12 * 340_000
    aus_vor, aus = sum(_ausgaben(i) for i in range(12)), sum(_ausgaben(i) for i in range(12, 24))
    assert (jv["einnahmen_vorher"], jv["einnahmen"], jv["ausgaben_vorher"], jv["ausgaben"]) == (ein_vor, ein, aus_vor, aus)
    assert jv["quote_promille"] == (aus - aus_vor) * 1000 // (ein - ein_vor)
    assert len(b["konsum"]["punkte"]) == N
    sq = b["sparquote"]
    assert sq["rollierend"][:11] == [None] * 11
    assert sq["rollierend"][-1] == (ein - aus) * 1000 // ein
    assert sq["negativ"] == sum(1 for i in range(N) if _ausgaben(i) > _lohn(i))


def test_muster_zahltag_raster_konzentration(welt):
    c, k = welt
    b = _get(c, "muster", monate="24")
    z = b["zahltag"]
    assert z["quelle"]["name"] == "Arbeitgeber" and z["zyklen"] >= 20
    assert len(z["tage"]) >= 28 and z["tage"][0]["tag"] == 0
    r = b["raster"]
    assert len(r["werte"]) == 7 and all(len(zeile) == 4 for zeile in r["werte"])
    ko = b["konzentration"]
    assert 0 <= ko["gini_promille"] <= 1000 and ko["lorenz"][0] == [0, 0] and ko["lorenz"][-1] == [1000, 1000]
    assert ko["einnahmen"]["hhi_promille"] == 1000 and ko["einnahmen"]["effektiv_zehntel"] == 10


# ------------------------------------------------------------------ preise
def test_preise_laufzeit_und_teuerung(welt):
    c, k = welt
    b = _get(c, "preise")
    lz = b["laufzeiten"]
    assert lz["kurve"][0] == {"monate": 0, "ueberleben_promille": 1000}
    zs = next(v for v in lz["vertraege"] if v["empfaenger"]["name"] == "Verlag")
    assert zs["status"] == "beendet" and zs["monate"] == 9 and lz["beendet"] >= 1
    t = b["teuerung"]
    assert t["index"][0] == 10_000 and t["index"][-1] > 10_000 and len(t["index"]) == len(t["monate"])
    st = next(v for v in t["vertraege"] if v["empfaenger"]["name"] == "Streamingdienst")
    assert (st["vorher"], st["jetzt"], st["datum"]) == (1_299, 1_399, "2026-01-15")
    assert st["aenderung_promille"] == 100 * 1000 // 1_299


def test_unbekannte_parameter(welt):
    c, _ = welt
    for name in ("trends", "prognose", "muster", "preise"):
        assert c.get(f"/api/berichte/{name}", params={"quatsch": "1"}).status_code == 422
    assert c.get("/api/berichte/prognose", params={"tage": "45"}).status_code == 422
