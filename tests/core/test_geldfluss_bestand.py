"""Core-Tests zum Feature „geldfluss-bestand“ (D-339): Der Bericht „Geldfluss“ teilt „Übrig“ auf.

Was nach den Ausgaben übrig bleibt, geht teils auf Sparkonten und in die Tilgung von Krediten. Bisher stand alles unter
„Übrig“. Jetzt (``berichte.md`` 6, Geldfluss):

- Ziel ``tilgung`` („Tilgung“) = Summe der Splits auf Kreditkonten, Ziel ``sparen`` („Sparkonten“) = Summe der Splits auf
  Sparkonten, jeweils aus den Buchungen des Zeitraums mit einem Split auf einem gewählten Konto (auch Umbuchungen; ohne
  Buchungen mit neutralem Eigenkapital wie dem Anfangsbestand, ohne Sonderposten im Modus ``ohne``).
- Ist eine dieser Summen negativ, steht sie als Quelle: ``entsparen`` („Aus Sparkonten“) bzw. ``schulden`` („Neue
  Schulden“).
- ``uebrig`` („Übrig“) bzw. ``bestand`` („Aus dem Bestand“) gleicht wie bisher aus: Quellen und Ziele sind gleich groß.
- Die neuen Knoten tragen ``konten``: je beteiligtem Konto ``{id, name, betrag}`` (Betrag mit dem Vorzeichen des Knotens).
- ``einnahmen`` und ``ausgaben`` bleiben unverändert (nur Kategorien).
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from kontor.app import create_app
from kontor.config import KontorConfig


@pytest.fixture(scope="module")
def welt(tmp_path_factory):
    pfad = tmp_path_factory.mktemp("geldfluss")
    c = TestClient(create_app(KontorConfig(datenbank=pfad / "k.sqlite3", mock_modus=True,
                                           mock_heute=dt.date(2024, 6, 20), planer_starten=False)))

    def konto(name, art):
        r = c.post("/api/konten", json={"name": name, "art": art})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    k = {"giro": konto("Giro", "girokonto"), "spar": konto("Sparbuch", "sparkonto"), "kredit": konto("Autokredit", "kreditkonto"),
         "lohn": konto("Lohn", "ertrag"), "zins_ein": konto("Zinserträge", "ertrag"), "miete": konto("Miete", "aufwand"),
         "zins_aus": konto("Kreditzinsen", "aufwand"), "anfang": konto("Anfangsbestand", "eigenkapital")}

    def buchen(datum, *splits):
        r = c.post("/api/buchungen", json={"datum": datum, "verwendungszweck": "x",
                                           "splits": [{"konto_id": k[n], "betrag": b} for n, b in splits]})
        assert r.status_code == 201, r.text

    for m in (5, 6):
        buchen(f"2024-{m:02d}-01", ("giro", 300_000), ("lohn", -300_000))
        buchen(f"2024-{m:02d}-03", ("giro", -100_000), ("miete", 100_000))
    # Juni: Sparrate, Kreditrate mit Zinsanteil, Zinsen aufs Sparbuch, Anfangsbestand (neutral)
    buchen("2024-06-05", ("giro", -30_000), ("spar", 30_000))
    buchen("2024-06-06", ("giro", -12_000), ("kredit", 10_000), ("zins_aus", 2_000))
    buchen("2024-06-07", ("spar", 500), ("zins_ein", -500))
    buchen("2024-06-08", ("spar", 1_000_000), ("anfang", -1_000_000))
    # Mai: Geld vom Sparbuch geholt, Kauf auf Kredit
    buchen("2024-05-10", ("spar", -40_000), ("giro", 40_000))
    buchen("2024-05-11", ("kredit", -5_000), ("miete", 5_000))
    return c, k


def _fluss(c, **params):
    r = c.get("/api/berichte/geldfluss", params=params)
    assert r.status_code == 200, r.text
    b = r.json()
    assert sum(q["betrag"] for q in b["quellen"]) == sum(z["betrag"] for z in b["ziele"]) == b["summe"]
    return b


def _knoten(liste):
    return [(x["art"], x["name"], x["betrag"]) for x in liste if x["art"] not in ("kategorie", "gegenlaeufig")]


def test_uebrig_aufgeteilt_in_tilgung_sparen_und_rest(welt):
    c, k = welt
    b = _fluss(c, monat="2024-06")
    assert (b["einnahmen"], b["ausgaben"]) == (300_500, 102_000)
    assert _knoten(b["ziele"]) == [("tilgung", "Tilgung", 10_000), ("sparen", "Sparkonten", 30_500),
                                   ("uebrig", "Übrig", 300_500 - 102_000 - 10_000 - 30_500)]
    assert _knoten(b["quellen"]) == []
    tilgung = next(z for z in b["ziele"] if z["art"] == "tilgung")
    assert tilgung["id"] is None and tilgung["konten"] == [{"id": k["kredit"], "name": "Autokredit", "betrag": 10_000}]
    sparen = next(z for z in b["ziele"] if z["art"] == "sparen")
    assert sparen["konten"] == [{"id": k["spar"], "name": "Sparbuch", "betrag": 30_500}]


def test_entnahme_und_neue_schulden_als_quelle(welt):
    c, k = welt
    b = _fluss(c, monat="2024-05")
    assert (b["einnahmen"], b["ausgaben"]) == (300_000, 105_000)
    assert _knoten(b["quellen"]) == [("entsparen", "Aus Sparkonten", 40_000), ("schulden", "Neue Schulden", 5_000)]
    assert _knoten(b["ziele"]) == [("uebrig", "Übrig", 300_000 - 105_000 + 40_000 + 5_000)]
    assert next(q for q in b["quellen"] if q["art"] == "schulden")["konten"] == [{"id": k["kredit"], "name": "Autokredit", "betrag": 5_000}]


def test_nur_girokonto_gewaehlt(welt):
    c, k = welt
    b = _fluss(c, monat="2024-06", konto_id=k["giro"])
    assert (b["einnahmen"], b["ausgaben"]) == (300_000, 102_000)
    assert _knoten(b["ziele"]) == [("tilgung", "Tilgung", 10_000), ("sparen", "Sparkonten", 30_000), ("uebrig", "Übrig", 158_000)]


def test_nur_sparbuch_gewaehlt_das_geld_kommt_aus_dem_bestand(welt):
    c, k = welt
    b = _fluss(c, monat="2024-06", konto_id=k["spar"])
    assert (b["einnahmen"], b["ausgaben"]) == (500, 0)
    assert _knoten(b["ziele"]) == [("sparen", "Sparkonten", 30_500)]
    assert _knoten(b["quellen"]) == [("bestand", "Aus dem Bestand", 30_000)]


def test_jahr_saldiert_die_monate(welt):
    c, k = welt
    b = _fluss(c, jahr=2024)
    # Sparkonten: 30 500 − 40 000 = −9 500; Kredit: 10 000 − 5 000 = 5 000
    assert _knoten(b["quellen"]) == [("entsparen", "Aus Sparkonten", 9_500)]
    assert _knoten(b["ziele"]) == [("tilgung", "Tilgung", 5_000),
                                   ("uebrig", "Übrig", 600_500 - 207_000 + 9_500 - 5_000)]
