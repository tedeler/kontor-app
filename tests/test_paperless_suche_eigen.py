"""Eigene Tests zu Suche, Vorschlägen und Vorschaubild der Auswahl aus Paperless (D-368, ``spec/api/paperless.md`` 8.3)."""

from __future__ import annotations

import pytest

from .core.test_paperless import PDF, _mock, _ok, c, p  # noqa: F401

BASIS = "http://paperless.example.invalid:8000/documents"


@pytest.mark.parametrize("eingabe", ["{basis}/{pid}/details", "https://anders.example.invalid/x/documents/{pid}", "{pid}", "#{pid}"])
def test_suche_versteht_link_und_nummer(p, eingabe):
    """In Paperless gefunden, Adresse kopiert, hier eingefügt: genau dieses Dokument steht oben."""
    m = _mock(p)
    m.anlegen("Anderes", PDF, "a.pdf")
    pid = m.anlegen("Kaufvertrag", PDF + b"x", "v.pdf")
    r = _ok(p.get("/api/paperless/dokumente", params={"suche": eingabe.format(basis=BASIS, pid=pid)}))
    assert [t["paperless_id"] for t in r["treffer"]] == [pid] and r["gesamt"] == 1


def test_nummer_ohne_dokument_sucht_als_text(p):
    pid = _mock(p).anlegen("Rechnung 4711", PDF, "a.pdf")
    r = _ok(p.get("/api/paperless/dokumente", params={"suche": "4711"}))
    assert [t["paperless_id"] for t in r["treffer"]] == [pid]
    assert _ok(p.get("/api/paperless/dokumente", params={"suche": f"{BASIS}/999/details"})) ["treffer"] == []


def test_treffer_mit_adresse_und_verknuepfung(p):
    pid = _mock(p).anlegen("Strom", PDF, "a.pdf")
    frage = {"suche": "strom & gas"}
    assert _ok(p.get("/api/paperless/dokumente", params=frage))["adresse"] == f"{BASIS}?query=strom%20%26%20gas"
    r = _ok(p.get("/api/paperless/dokumente"))
    assert r["adresse"] == BASIS
    assert (r["treffer"][0]["adresse"], r["treffer"][0]["buchungen"]) == (f"{BASIS}/{pid}/details", 0)
    _ok(p.post("/api/dokumente/aus-paperless", json={"paperless_id": pid, "buchung_ids": p.buchungen[:2]}), 201)
    assert _ok(p.get("/api/paperless/dokumente"))["treffer"][0]["buchungen"] == 2


def test_vorschlaege_zur_buchung(p):
    """Betrag schlägt Name, beides zusammen steht oben; bei Gleichstand das Dokument, das zeitlich näher liegt."""
    m = _mock(p)
    giro, kat = (next(k["id"] for k in _ok(p.get("/api/konten")) if k["name"] == n) for n in ("Giro", "Haushalt"))
    e = _ok(p.post("/api/empfaenger", json={"name": "Stadtwerke Musterstadt GmbH"}), 201)["id"]
    b = _ok(p.post("/api/buchungen", json={"datum": "2026-12-10", "empfaenger_id": e, "verwendungszweck": "Abschlag",
            "splits": [{"konto_id": giro, "betrag": -123_456}, {"konto_id": kat, "betrag": 123_456}]}), 201)["id"]
    name_nah = m.anlegen("Stadtwerke Info", PDF, "a.pdf", datum="2026-12-01")
    name_fern = m.anlegen("Stadtwerke Vertrag", PDF, "b.pdf", datum="2024-01-01")
    betrag = m.anlegen("Rechnung über 1.234,56 EUR", PDF, "c.pdf", datum="2026-11-20")
    beides = m.anlegen("Stadtwerke Rechnung 1234,56", PDF, "d.pdf", datum="2026-11-01")
    m.anlegen("Ganz anderes", PDF, "e.pdf", datum="2026-12-10")
    r = _ok(p.get("/api/paperless/vorschlaege", params={"buchung_id": b}))["treffer"]
    assert [(t["paperless_id"], t["gruende"]) for t in r] == [
        (beides, ["betrag", "empfaenger"]), (betrag, ["betrag"]), (name_nah, ["empfaenger"])]
    assert name_fern not in [t["paperless_id"] for t in r]
    # Was schon an der Buchung hängt, wird nicht noch einmal vorgeschlagen
    _ok(p.post("/api/dokumente/aus-paperless", json={"paperless_id": beides, "buchung_ids": [b]}), 201)
    assert beides not in [t["paperless_id"] for t in _ok(p.get("/api/paperless/vorschlaege", params={"buchung_id": b}))["treffer"]]
    assert p.get("/api/paperless/vorschlaege", params={"buchung_id": 99999}).status_code == 404
    assert p.get("/api/paperless/vorschlaege").status_code == 422


def test_vorschaubild(p):
    pid = _mock(p).anlegen("Strom", PDF, "a.pdf")
    r = p.get(f"/api/paperless/dokumente/{pid}/bild")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/")
    assert p.get("/api/paperless/dokumente/999/bild").status_code == 404
