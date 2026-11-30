"""Core-Tests zum Feature „einnahmen-ausgaben“ (D-338): neu gestalteter Bericht „Einnahmen und Ausgaben“ und eigener
Bericht „Kontostand“. Die Schnittstellen bleiben rückwärtskompatibel und bekommen dazu:

- Parameter ``zeitraum`` (``monat``, ``vormonat``, ``30tage``, ``12monate``, ``jahr``, ``vorjahr``, ``gesamt``; Grenzen
  wie bei der Kategorienübersicht, ``berichte.md`` 9) an ``/api/berichte/einnahmen-ausgaben`` und
  ``/api/berichte/kontostand``; zusammen mit ``von`` oder ``bis`` → 422 ``validierung``.
- ``intervall=auto``: höchstens 62 Tage → ``woche``, höchstens 1 100 Tage → ``monat``, sonst ``jahr``; die Antwort
  nennt das gewählte Intervall.
- Antwortfelder ``zeitraum`` (Vorgabe oder ``null``) und ``heute`` (App-Uhr).
- ``vergleich=ja`` (nur Einnahmen/Ausgaben): Feld ``vergleich`` mit dem gleich langen Zeitraum davor – bei ganzen
  Monaten um die Zahl der Monate verschoben, sonst um die Zahl der Tage; reicht der Zeitraum über heute hinaus, endet
  der Vergleich am entsprechend verschobenen heutigen Tag. ``gesamt`` hat keinen Vergleich (``null``). Ohne den
  Parameter fehlt das Feld.
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from kontor.app import create_app
from kontor.config import KontorConfig

EA = "/api/berichte/einnahmen-ausgaben"


@pytest.fixture(scope="module")
def welt(tmp_path_factory):
    pfad = tmp_path_factory.mktemp("ea")
    c = TestClient(create_app(KontorConfig(datenbank=pfad / "k.sqlite3", mock_modus=True,
                                           mock_heute=dt.date(2026, 11, 20), planer_starten=False)))

    def konto(name, art, eltern=None):
        r = c.post("/api/konten", json={"name": name, "art": art, "eltern_id": eltern})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    k = {"giro": konto("Giro", "girokonto"), "spar": konto("Spar", "sparkonto"), "wohnen": konto("Wohnen", "aufwand"),
         "lm": konto("Lebensmittel", "aufwand"), "gehalt": konto("Gehalt", "ertrag"), "zins": konto("Zinsen", "ertrag")}
    k["miete"] = konto("Miete", "aufwand", k["wohnen"])

    def buchen(datum, von, nach, betrag, zweck="x"):
        r = c.post("/api/buchungen", json={"datum": datum, "verwendungszweck": zweck, "splits": [
            {"konto_id": k[von], "betrag": -betrag}, {"konto_id": k[nach], "betrag": betrag}]})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    for j, m in [(2026, m) for m in range(1, 12)]:      # Zeitbudget: 2025 bleibt leer (Vorjahresvergleich mit 0)
        buchen(f"{j}-{m:02d}-01", "gehalt", "giro", 300_000, "Gehalt")
        buchen(f"{j}-{m:02d}-03", "giro", "miete", 100_000, "Miete")
        buchen(f"{j}-{m:02d}-05", "giro", "lm", 10_000 + m * 100, "Markt")
    buchen("2026-10-25", "giro", "lm", 7_777, "nach dem 20.")
    buchen("2026-03-08", "zins", "spar", 1_234, "Zinsen")
    buchen("2026-03-12", "giro", "spar", 50_000, "Sparen")     # Umbuchung: zählt nie
    return c, k


def _ea(c, **params):
    r = c.get(EA, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _fehler(c, pfad, **params):
    r = c.get(pfad, params=params)
    assert r.status_code == 422, r.text
    return r.json()["fehler"]["code"]


@pytest.mark.parametrize("zeitraum, von, bis", [
    ("monat", "2026-11-01", "2026-11-30"), ("vormonat", "2026-10-01", "2026-10-31"),
    ("30tage", "2026-10-22", "2026-11-20"), ("12monate", "2025-12-01", "2026-11-30"),
    ("jahr", "2026-01-01", "2026-12-31"), ("vorjahr", "2025-01-01", "2025-12-31")])
def test_zeitraum_vorgaben(welt, zeitraum, von, bis):
    c, _k = welt
    b = _ea(c, zeitraum=zeitraum)
    assert (b["zeitraum"], b["von"], b["bis"], b["heute"]) == (zeitraum, von, bis, "2026-11-20")
    s = c.get("/api/berichte/kontostand", params={"zeitraum": zeitraum}).json()
    assert (s["zeitraum"], s["von"], s["bis"], s["heute"]) == (zeitraum, von, bis, "2026-11-20")


def test_zeitraum_gesamt_wie_ohne_angabe(welt):
    c, _k = welt
    b = _ea(c, zeitraum="gesamt")
    ohne = _ea(c)
    assert (b["zeitraum"], ohne["zeitraum"]) == ("gesamt", None)
    assert (b["von"], b["bis"], b["gesamt"]) == (ohne["von"], ohne["bis"], ohne["gesamt"]) == ("2026-01-01", "2026-11-20", ohne["gesamt"])
    assert "vergleich" not in ohne and ohne["heute"] == "2026-11-20"


def test_fehlerhafte_parameter(welt):
    c, _k = welt
    for pfad in (EA, "/api/berichte/kontostand"):
        assert _fehler(c, pfad, zeitraum="quartal") == "validierung"
        assert _fehler(c, pfad, zeitraum="monat", von="2026-01-01") == "validierung"
        assert _fehler(c, pfad, zeitraum="monat", bis="2026-01-01") == "validierung"
        assert _fehler(c, pfad, intervall="stunde") == "validierung"
    assert _fehler(c, EA, vergleich="vielleicht") == "validierung"


@pytest.mark.parametrize("params, intervall", [
    ({"zeitraum": "monat"}, "woche"), ({"von": "2026-01-01", "bis": "2026-03-03"}, "woche"),
    ({"von": "2026-01-01", "bis": "2026-03-04"}, "monat"), ({"zeitraum": "12monate"}, "monat"),
    ({"zeitraum": "gesamt"}, "monat"), ({"von": "2023-01-01", "bis": "2026-01-04"}, "monat"),
    ({"von": "2023-01-01", "bis": "2026-01-05"}, "jahr")])
def test_intervall_auto(welt, params, intervall):
    c, _k = welt
    b = _ea(c, intervall="auto", **params)
    assert b["intervall"] == intervall
    assert b["perioden"][0]["von"] == b["von"] and b["perioden"][-1]["bis"] == b["bis"]
    s = c.get("/api/berichte/kontostand", params={"intervall": "auto", **params}).json()
    assert s["intervall"] == intervall


def test_ohne_intervall_bleibt_monat(welt):
    c, _k = welt
    assert _ea(c, zeitraum="monat")["intervall"] == "monat"


def _vergleich_soll(c, von, bis, **params):
    """Der Vergleich muss genau dem Bericht über den Vergleichszeitraum entsprechen."""
    b = _ea(c, von=von, bis=bis, **params)
    return {"von": von, "bis": bis, "gesamt": b["gesamt"],
            "kategorien": [{"kategorie_id": z["kategorie_id"], "summe": z["summe"]} for z in b["kategorien"]]}


def test_vergleich_ganze_monate(welt):
    c, k = welt
    b = _ea(c, von="2026-07-01", bis="2026-09-30", vergleich="ja")
    assert b["vergleich"] == _vergleich_soll(c, "2026-04-01", "2026-06-30")
    assert b["vergleich"]["gesamt"]["einnahmen"] == 900_000
    v = _ea(c, von="2026-01-01", bis="2026-03-31", vergleich="ja")["vergleich"]
    assert (v["von"], v["bis"], v["gesamt"]["ausgaben"], v["kategorien"]) == ("2025-10-01", "2025-12-31", 0, [])


def test_vergleich_monatsende_angepasst(welt):
    c, _k = welt
    b = _ea(c, von="2026-03-01", bis="2026-03-31", vergleich="ja")
    assert (b["vergleich"]["von"], b["vergleich"]["bis"]) == ("2026-02-01", "2026-02-28")


def test_vergleich_laufender_zeitraum_bis_zum_gleichen_tag(welt):
    c, k = welt
    b = _ea(c, zeitraum="monat", vergleich="ja")
    assert b["vergleich"] == _vergleich_soll(c, "2026-10-01", "2026-10-20")
    assert b["vergleich"]["gesamt"]["ausgaben"] == 100_000 + 11_000      # ohne die Buchung vom 25.10.
    v = _ea(c, zeitraum="12monate", vergleich="ja")["vergleich"]
    assert (v["von"], v["bis"]) == ("2024-12-01", "2025-11-20")
    v = _ea(c, von="2026-11-15", bis="2026-11-24", vergleich="ja")["vergleich"]
    assert (v["von"], v["bis"]) == ("2026-11-05", "2026-11-10")


def test_vergleich_nach_tagen(welt):
    c, k = welt
    b = _ea(c, von="2026-03-10", bis="2026-03-19", vergleich="ja")
    assert b["vergleich"] == _vergleich_soll(c, "2026-02-28", "2026-03-09")
    assert {z["kategorie_id"] for z in b["vergleich"]["kategorien"]} == {k["miete"], k["lm"], k["gehalt"], k["zins"]}


def test_vergleich_mit_konten_und_ohne_gesamt(welt):
    c, k = welt
    b = _ea(c, von="2026-03-01", bis="2026-03-31", konto_id=k["spar"], vergleich="ja")
    assert b["vergleich"] == _vergleich_soll(c, "2026-02-01", "2026-02-28", konto_id=k["spar"])
    assert b["gesamt"]["einnahmen"] == 1_234 and b["vergleich"]["gesamt"]["einnahmen"] == 0
    assert _ea(c, zeitraum="gesamt", vergleich="ja")["vergleich"] is None
    assert "vergleich" not in _ea(c, zeitraum="monat", vergleich="nein")


def test_vergleich_ohne_sonderposten(tmp_path):
    c = TestClient(create_app(KontorConfig(datenbank=tmp_path / "k.sqlite3", mock_modus=True,
                                           mock_heute=dt.date(2026, 6, 20), planer_starten=False)))
    giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    auto = c.post("/api/konten", json={"name": "Auto", "art": "aufwand"}).json()["id"]
    ids = [c.post("/api/buchungen", json={"datum": d, "splits": [{"konto_id": giro, "betrag": -n}, {"konto_id": auto, "betrag": n}]}).json()["id"]
           for d, n in (("2026-04-10", 2_000_000), ("2026-04-11", 5_000))]
    tag = c.post("/api/tags", json={"name": "Sonderposten"}).json()["id"]
    assert c.post("/api/buchungen/mehrfach/tags", json={"buchung_ids": ids[:1], "hinzufuegen": [tag], "entfernen": []}).status_code == 200
    v = _ea(c, zeitraum="monat", vergleich="ja")["vergleich"]
    assert (v["von"], v["bis"], v["gesamt"]["ausgaben"]) == ("2026-05-01", "2026-05-20", 0)
    v = _ea(c, von="2026-05-01", bis="2026-05-31", vergleich="ja")["vergleich"]
    assert v["gesamt"]["ausgaben"] == 5_000
    v = _ea(c, von="2026-05-01", bis="2026-05-31", vergleich="ja", sonderposten="mit")["vergleich"]
    assert v["gesamt"]["ausgaben"] == 2_005_000
