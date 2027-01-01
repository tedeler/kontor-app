"""Core-Tests zum Feature „abstimmung-ausgleich“ (D-376): Die Abstimmung bucht eine Differenz auf ausdrücklichen Wunsch aus.

- ``ausgleichen: true`` bucht die Differenz zum Stichtag gegen „Korrekturen“ und stimmt ab, beides in einer Änderung.
- Ohne diese Angabe bleibt es dabei: Bei einer Differenz ändert sich nichts. ``trocken`` ändert nie etwas.
- Einnahmen und Ausgaben in den Berichten bleiben unverändert.
"""

from __future__ import annotations

import pytest


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json() if r.content else None


@pytest.fixture
def c(mock_client):
    c = mock_client
    c.konto = _ok(c.post("/api/konten", json={"name": "Geldbörse", "art": "girokonto"}), 201)["id"]
    c.kat = _ok(c.post("/api/konten", json={"name": "Essen", "art": "aufwand"}), 201)["id"]
    for datum, betrag in (("2026-03-05", -1000), ("2026-04-05", -700)):
        _ok(c.post("/api/buchungen", json={"datum": datum, "splits": [{"konto_id": c.konto, "betrag": betrag},
                                                                     {"konto_id": c.kat, "betrag": -betrag}]}), 201)
    return c


def _abstimmen(c, saldo, **mehr):
    return _ok(c.post("/api/abstimmungen", json={"konto_id": c.konto, "stichtag": "2026-03-31", "saldo": saldo, **mehr}))


def _buchungen(c):
    return _ok(c.get("/api/buchungen", params={"pro_seite": 500}))["eintraege"]


def _bericht(c):
    r = _ok(c.get("/api/berichte/monat", params={"monat": "2026-03"}))
    return r["ausgaben"], r["einnahmen"]


@pytest.mark.parametrize("saldo", [7600, -5000])
def test_differenz_wird_ausgebucht_und_abgestimmt(c, saldo):
    vorher, bericht = _buchungen(c), _bericht(c)
    e = _abstimmen(c, saldo, ausgleichen=True)
    assert (e["berechneter_saldo"], e["differenz"], e["abgestimmt"], e["anzahl_splits"]) == (-1000, saldo + 1000, True, 2)
    b = _ok(c.get(f"/api/buchungen/{e['ausgleich_buchung_id']}"))
    assert (b["datum"], b["status"], b["abgestimmt"]) == ("2026-03-31", "bestaetigt", True)
    gegen = next(s["konto_id"] for s in b["splits"] if s["konto_id"] != c.konto)
    assert {s["konto_id"]: s["betrag"] for s in b["splits"]} == {c.konto: saldo + 1000, gegen: -saldo - 1000}
    assert _ok(c.get(f"/api/konten/{gegen}"))["name"] == "Korrekturen" and _bericht(c) == bericht
    assert _abstimmen(c, saldo, trocken=True)["stimmt"]
    (a, *_) = _ok(c.get("/api/aenderungen"))["eintraege"]   # Buchung und Abstimmung sind eine Änderung
    _ok(c.post(f"/api/aenderungen/{a['id']}/rueckgaengig"))
    assert _buchungen(c) == vorher and _ok(c.get("/api/abstimmungen")) == []


def test_ohne_wunsch_trocken_oder_ohne_differenz_keine_buchung(c):
    vorher = _buchungen(c)
    assert not _abstimmen(c, 7600)["abgestimmt"]
    e = _abstimmen(c, 7600, ausgleichen=True, trocken=True)
    assert (e["abgestimmt"], e["ausgleich_buchung_id"]) == (False, None) and _buchungen(c) == vorher
    e = _abstimmen(c, -1000, ausgleichen=True)
    assert (e["abgestimmt"], e["ausgleich_buchung_id"]) == (True, None) and len(_buchungen(c)) == 2
