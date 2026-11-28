"""Core-Tests zum Feature „split-mehrfach“ (D-329, D-330).

1. ``POST /api/buchungen/mehrfach/splits``: Ein Split wird auf mehrere Buchungen mit gleichem Betrag angewendet.
   Jede Buchung behält ihren einzigen Split auf einem Bestandskonto; alle übrigen Splits werden durch ``teile``
   ersetzt. Atomar, genau eine Änderung ``mehrfach_splits``.
2. ``POST /api/buchungen/mehrfach/vorzeichen``: Bei jeder Buchung bekommen alle Splits das umgekehrte Vorzeichen.
   Atomar, genau eine Änderung ``mehrfach_vorzeichen``.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from kontor.app import create_app
from kontor.config import KontorConfig


@pytest.fixture(scope="module")
def welt(tmp_path_factory):
    """Ein Bestand für die ganze Datei (Zeitbudget der Core-Tests); jeder Test legt eigene Buchungen an."""
    c = TestClient(create_app(KontorConfig(datenbank=tmp_path_factory.mktemp("split_mehrfach") / "k.sqlite3")))
    k = {}
    for name, art in (("Giro", "girokonto"), ("Bar", "girokonto"), ("Versicherung", "aufwand"),
                      ("Haftpflicht", "aufwand"), ("Hausrat", "aufwand"), ("Gehalt", "ertrag")):
        k[name] = c.post("/api/konten", json={"name": name, "art": art}).json()["id"]
    k["Spar"] = c.post("/api/konten", json={"name": "Spar", "art": "sparkonto", "eltern_id": k["Giro"]}).json()["id"]
    emp = c.post("/api/empfaenger", json={"name": "DBK"}).json()["id"]

    def buchen(konto, betrag, gegen=None, datum="2026-03-01", status="bestaetigt"):
        r = c.post("/api/buchungen", json={
            "datum": datum, "empfaenger_id": emp, "verwendungszweck": "Beitrag", "status": status,
            "splits": [{"konto_id": k[konto], "betrag": -betrag, "memo": "bank"},
                       {"konto_id": k[gegen or "Versicherung"], "betrag": betrag}]})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    return c, k, buchen


def _splits(c, bid):
    b = c.get(f"/api/buchungen/{bid}").json()
    return sorted((s["konto_id"], s["betrag"], s["memo"]) for s in b["splits"])


def _letzte(c):
    return c.get("/api/aenderungen?limit=1").json()["eintraege"][0]


# ------------------------------------------------------------------ 1. Mehrfach-Split

def test_split_auf_mehrere_buchungen(welt):
    c, k, buchen = welt
    a = buchen("Giro", 3000, datum="2026-01-01")
    b = buchen("Giro", 3000, datum="2026-02-01")
    s = buchen("Spar", 3000, datum="2026-03-01")   # Unterkonto von Giro, gleicher Betrag
    teile = [{"konto_id": k["Haftpflicht"], "betrag": 1000, "memo": "HP"},
             {"konto_id": k["Hausrat"], "betrag": 2000}]
    # ohne Unterkonten hat die Sparbuchung keinen Split im Konto der Ansicht
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [s, a, b], "teile": teile, "konto_id": k["Giro"]})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "split_unmoeglich"
    assert r.json()["fehler"]["details"]["buchung_ids"] == [s]
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [s, a, b], "teile": teile, "konto_id": k["Giro"],
                                                       "unterkonten": True})
    assert r.status_code == 200, r.text
    assert r.json() == {"geaendert": sorted([a, b, s]), "anzahl": 3}
    for bid, konto in ((a, "Giro"), (b, "Giro"), (s, "Spar")):
        assert _splits(c, bid) == sorted([(k[konto], -3000, "bank"), (k["Haftpflicht"], 1000, "HP"),
                                          (k["Hausrat"], 2000, "")])
    letzte = _letzte(c)
    assert letzte["aktion"] == "mehrfach_splits"
    assert c.post(f"/api/aenderungen/{letzte['id']}/rueckgaengig").status_code == 200
    for bid, konto in ((a, "Giro"), (b, "Giro"), (s, "Spar")):
        assert _splits(c, bid) == sorted([(k[konto], -3000, "bank"), (k["Versicherung"], 3000, "")])


def test_split_einnahmen(welt):
    c, k, buchen = welt
    a = buchen("Giro", -5000, "Gehalt")
    b = buchen("Giro", -5000, "Gehalt")
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [a, b], "konto_id": k["Giro"], "teile": [
        {"konto_id": k["Gehalt"], "betrag": -6000}, {"konto_id": k["Versicherung"], "betrag": 1000}]})
    assert r.status_code == 200, r.text
    assert _splits(c, a) == sorted([(k["Giro"], 5000, "bank"), (k["Gehalt"], -6000, ""), (k["Versicherung"], 1000, "")])


def test_betrag_abweichend(welt):
    c, k, buchen = welt
    a = buchen("Giro", 3000)
    b = buchen("Giro", 3001)
    vorher = _splits(c, a)
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [a, b], "konto_id": k["Giro"], "teile": [
        {"konto_id": k["Haftpflicht"], "betrag": 1000}, {"konto_id": k["Hausrat"], "betrag": 2000}]})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "betrag_abweichend"
    assert r.json()["fehler"]["details"]["buchung_ids"] == [b]
    assert _splits(c, a) == vorher


def test_konten_und_kategorien_gleich(welt):
    """D-333: Fest bleibt der Split im Konto der Ansicht; Umbuchungen und Kategorien werden gleich behandelt."""
    c, k, buchen = welt
    a = buchen("Giro", 3000)
    u = buchen("Giro", 3000, "Bar")   # Umbuchung Giro → Bar: zwei Bestandssplits
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [a, u], "konto_id": k["Giro"], "teile": [
        {"konto_id": k["Bar"], "betrag": 1000}, {"konto_id": k["Hausrat"], "betrag": 2000}]})
    assert r.status_code == 200, r.text
    for bid in (a, u):
        assert _splits(c, bid) == sorted([(k["Giro"], -3000, "bank"), (k["Bar"], 1000, ""), (k["Hausrat"], 2000, "")])
    # aus Sicht einer Kategorie: ihr Split bleibt, Bank- und andere Seiten werden ersetzt
    x = buchen("Giro", 4000, "Haftpflicht")
    y = buchen("Bar", 4000, "Haftpflicht")
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [x, y], "konto_id": k["Haftpflicht"],
                                                       "teile": [{"konto_id": k["Giro"], "betrag": -4000}]})
    assert r.status_code == 200, r.text
    for bid in (x, y):
        assert _splits(c, bid) == sorted([(k["Haftpflicht"], 4000, ""), (k["Giro"], -4000, "")])
    # eine Buchung mit zwei Splits im Konto der Ansicht lässt sich nicht so splitten
    z = buchen("Giro", 3000, "Giro")
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [a, z], "konto_id": k["Giro"], "teile": [
        {"konto_id": k["Hausrat"], "betrag": 3000}]})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "split_unmoeglich"
    assert r.json()["fehler"]["details"]["buchung_ids"] == [z]


def test_prueffolge_und_sperre(welt):
    c, k, buchen = welt
    a = buchen("Giro", 3000)
    b = buchen("Giro", 3000)
    teile = [{"konto_id": k["Haftpflicht"], "betrag": 3000}]
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [a, 99999], "teile": teile, "konto_id": k["Giro"]})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "referenz_unbekannt"
    assert r.json()["fehler"]["details"]["buchung_ids"] == [99999]
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [a], "konto_id": k["Giro"], "teile": [{"konto_id": 99999, "betrag": 3000}]})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "referenz_unbekannt"
    assert c.patch(f"/api/buchungen/{b}", json={"status": "abgeglichen"}).status_code == 200
    r = c.post("/api/buchungen/mehrfach/splits", json={"buchung_ids": [a, b], "teile": teile, "konto_id": k["Giro"]})
    assert r.status_code == 409 and r.json()["fehler"]["code"] == "buchung_gesperrt"
    assert r.json()["fehler"]["details"]["buchung_ids"] == [b]
    assert _splits(c, a) == sorted([(k["Giro"], -3000, "bank"), (k["Versicherung"], 3000, "")])


@pytest.mark.parametrize("koerper", [
    {"buchung_ids": [], "teile": [{"konto_id": 1, "betrag": 1}]},
    {"buchung_ids": [1, 1], "teile": [{"konto_id": 1, "betrag": 1}]},
    {"buchung_ids": [1], "teile": []},
    {"buchung_ids": [1]},
    {"buchung_ids": [1], "teile": [{"konto_id": 1, "betrag": 1}]},   # D-333: konto_id Pflicht
])
def test_validierung(welt, koerper):
    c, _, _ = welt
    r = c.post("/api/buchungen/mehrfach/splits", json=koerper)
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "validierung"


# ------------------------------------------------------------------ 2. Vorzeichen umkehren

def test_vorzeichen_umkehren(welt):
    c, k, buchen = welt
    a = buchen("Giro", 3000)
    b = buchen("Giro", -5000, "Gehalt")
    r = c.post("/api/buchungen/mehrfach/vorzeichen", json={"buchung_ids": [b, a]})
    assert r.status_code == 200, r.text
    assert r.json() == {"geaendert": sorted([a, b]), "anzahl": 2}
    assert _splits(c, a) == sorted([(k["Giro"], 3000, "bank"), (k["Versicherung"], -3000, "")])
    assert _splits(c, b) == sorted([(k["Giro"], -5000, "bank"), (k["Gehalt"], 5000, "")])
    assert c.get(f"/api/buchungen/{a}").json()["status"] == "bestaetigt"
    letzte = _letzte(c)
    assert letzte["aktion"] == "mehrfach_vorzeichen"
    assert c.post(f"/api/aenderungen/{letzte['id']}/rueckgaengig").status_code == 200
    assert _splits(c, a) == sorted([(k["Giro"], -3000, "bank"), (k["Versicherung"], 3000, "")])


def test_vorzeichen_fehler(welt):
    c, k, buchen = welt
    a = buchen("Giro", 3000)
    b = buchen("Giro", 3000)
    r = c.post("/api/buchungen/mehrfach/vorzeichen", json={"buchung_ids": [a, 99999]})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "referenz_unbekannt"
    assert c.patch(f"/api/buchungen/{b}", json={"status": "abgeglichen"}).status_code == 200
    r = c.post("/api/buchungen/mehrfach/vorzeichen", json={"buchung_ids": [a, b]})
    assert r.status_code == 409 and r.json()["fehler"]["details"]["buchung_ids"] == [b]
    assert _splits(c, a) == sorted([(k["Giro"], -3000, "bank"), (k["Versicherung"], 3000, "")])
    for koerper in ({"buchung_ids": []}, {"buchung_ids": [a, a]}, {}):
        assert c.post("/api/buchungen/mehrfach/vorzeichen", json=koerper).status_code == 422


def test_oberflaeche_enthaelt_eintraege(auslieferung):
    konto = auslieferung.get("/oeffentlich/app/konto.js").text
    assert "km-vorzeichen" in konto and "/api/buchungen/mehrfach/vorzeichen" in konto
    ui = auslieferung.get("/oeffentlich/app/ui.js").text
    assert "/api/buchungen/mehrfach/splits" in ui
