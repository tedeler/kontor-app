"""Core-Tests zum Feature „kredit-bearbeiten“ (D-357): gebuchte Restschuld und Vorschau bis zum Ende des Plans.

- ``GET /api/kredite/stand`` liefert je Kredit die gebuchte Restschuld heute (App-Uhr) und am ``stand_datum``; reiner
  Lesezugriff. Der Kredit selbst trägt weiter nur seine Parameter (kredite.md 2).
- ``GET /api/berichte/vorschau`` nimmt die künftigen Raten aus dem Tilgungsplan: Schlussrate mit ihrem Betrag, danach
  nichts mehr – auch dann, wenn die bisherigen Raten als wiederkehrende Zahlung erkannt sind. Schon zugeordnete
  Fälligkeiten zählen nicht noch einmal.
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from kontor.app import create_app
from kontor.config import KontorConfig


@pytest.fixture
def c(tmp_path):
    return TestClient(create_app(KontorConfig(datenbank=tmp_path / "k.sqlite3", mock_modus=True,
                                              mock_heute=dt.date(2026, 5, 10))))


def _ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json() if r.content else None


def _welt(c, **mehr):
    """Kredit ohne Zins: 3.200 € am 31.12.2025, 500 € ab 01.02.2026 → sechs volle Raten, Schlussrate 200 € am 01.08."""
    k = {n: _ok(c.post("/api/konten", json={"name": n, "art": a}), 201)["id"]
         for n, a in (("Giro", "girokonto"), ("Darlehen", "kreditkonto"), ("Zinsen", "aufwand"), ("Offen", "aufwand"))}
    kr = _ok(c.post("/api/kredite", json={
        "name": "Autokredit", "konto_id": k["Darlehen"], "zahlungskonto_id": k["Giro"], "zins_konto_id": k["Zinsen"],
        "restschuld": 320_000, "stand_datum": "2025-12-31", "sollzins": 0, "rate": 50_000,
        "erste_faelligkeit": "2026-02-01",
        "bedingungen": [{"feld": "empfaenger", "operator": "enthaelt", "wert": "Musterbank"}], **mehr}), 201)
    return k, kr


def _raten(c, k, kr, *tage):
    emp = _ok(c.post("/api/empfaenger", json={"name": "Musterbank"}), 201)["id"]
    for t in tage:
        _ok(c.post("/api/buchungen", json={"datum": t, "empfaenger_id": emp, "splits": [
            {"konto_id": k["Giro"], "betrag": -50_000}, {"konto_id": k["Offen"], "betrag": 50_000}]}), 201)
    assert _ok(c.post(f"/api/kredite/{kr['id']}/zuordnen", json={}))["anzahl"] == len(tage)


def _vorschau(c, k):
    v = _ok(c.get("/api/berichte/vorschau", params={"tage": 90, "konto_id": k["Giro"]}))
    return [(e["datum"], e["betrag"], e["quelle"]) for e in v["ereignisse"]]


def test_gebuchte_restschuld(c):
    assert _ok(c.get("/api/kredite/stand")) == []
    k, kr = _welt(c)
    _raten(c, k, kr, "2026-02-01", "2026-03-02")
    # eine Buchung nach heute zählt nicht
    _ok(c.post("/api/buchungen", json={"datum": "2026-05-11", "splits": [
        {"konto_id": k["Giro"], "betrag": -700}, {"konto_id": k["Darlehen"], "betrag": 700}]}), 201)
    erwartet = {"kredit_id": kr["id"], "stichtag": "2026-05-10", "restschuld": 220_000, "restschuld_stand_datum": 320_000}
    n = len(_ok(c.get("/api/aenderungen"))["eintraege"])
    assert _ok(c.get("/api/kredite/stand")) == [erwartet]
    assert len(_ok(c.get("/api/aenderungen"))["eintraege"]) == n
    # geänderte Parameter buchen nichts: der Unterschied am Stichtag wird sichtbar
    _ok(c.patch(f"/api/kredite/{kr['id']}", json={"restschuld": 300_000}))
    assert _ok(c.get("/api/kredite/stand")) == [erwartet]


def test_vorschau_endet_mit_der_schlussrate(c):
    k, kr = _welt(c)
    # noch keine Buchung: Raten aus dem Plan, die Schlussrate mit ihrem Betrag, danach nichts
    erwartet = [("2026-06-01", -50_000, "kredit"), ("2026-07-01", -50_000, "kredit"), ("2026-08-01", -20_000, "kredit")]
    assert _vorschau(c, k) == erwartet
    # Raten als Serie erkannt und zugeordnet: weiter der Plan, nichts doppelt, keine Rate nach dem Ende
    _raten(c, k, kr, "2026-02-01", "2026-03-01", "2026-04-01", "2026-05-01")
    assert any(s["status"] == "aktiv" for s in _ok(c.get("/api/wiederkehrend"))["serien"])
    assert _vorschau(c, k) == erwartet
    # eine Sondertilgung im Plan verkürzt auch die Vorschau
    _ok(c.patch(f"/api/kredite/{kr['id']}", json={"sondertilgungen": [{"datum": "2026-05-20", "betrag": 70_000}]}))
    assert _vorschau(c, k) == [("2026-06-01", -50_000, "kredit")]


def test_vorschau_ohne_schon_bezahlte_und_ohne_inaktive_raten(c):
    k, kr = _welt(c, erste_faelligkeit="2026-02-12")
    _raten(c, k, kr, "2026-05-09")                         # Rate vom 12.05. kam drei Tage früher
    assert [d for d, _, _ in _vorschau(c, k)] == ["2026-06-12", "2026-07-12"]
    _ok(c.patch(f"/api/kredite/{kr['id']}", json={"aktiv": False}))
    assert _vorschau(c, k) == []
