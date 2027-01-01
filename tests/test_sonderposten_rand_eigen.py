"""Randfälle aus `tests/core/test_sonderposten.py` (dort zu viele für das Zeitbudget; Erwartungen unverändert)."""

# ruff: noqa: F811
from __future__ import annotations

from .core.test_sonderposten import GROSS, _get, welt  # noqa: F401 (Fixtures)


def test_vermoegen_nennt_die_wirkung_je_monat(welt):
    """D-364: Der Stand zählt alles; je Monat steht dabei, was Sonderposten daran bewegt haben (für den Verlauf)."""
    c, w = welt
    d = _get(c, "/api/berichte/vermoegen")
    assert d["netto"][-1] == 6 * (300_000 - 30_000) - GROSS
    je = dict(zip(d["monate"], d["sonderposten"], strict=True))
    assert je.pop("2026-06") == {"anzahl": 1, "betrag": -GROSS}
    assert set(map(str, je.values())) == {str({"anzahl": 0, "betrag": 0})}
    # Eine markierte Umbuchung zwischen Bestandskonten ändert das Vermögen nicht, eine künftige Buchung zählt noch nicht
    spar = c.post("/api/konten", json={"name": "Spar", "art": "sparkonto"}).json()["id"]
    neu = [c.post("/api/buchungen", json={"datum": tag, "verwendungszweck": "x", "splits": [
        {"konto_id": w["giro"], "betrag": -5_000}, {"konto_id": ziel, "betrag": 5_000}]}).json()["id"]
        for tag, ziel in (("2026-05-04", spar), ("2026-06-25", w["auto"]))]
    r = c.post("/api/buchungen/mehrfach/tags", json={"buchung_ids": neu, "hinzufuegen": [w["tag"]], "entfernen": []})
    assert r.status_code == 200, r.text
    assert _get(c, "/api/berichte/vermoegen")["sonderposten"] == d["sonderposten"]


def test_ohne_tag_und_tag_am_empfaenger(welt):
    c, w = welt
    # ein gleichnamiger Tag am Empfänger macht dessen Buchungen nicht zu Sonderposten
    r = c.patch(f"/api/empfaenger/{w['markt']}", json={"tag_ids": [w["tag"]]})
    assert r.status_code == 200, r.text
    d = _get(c, "/api/berichte/monat", monat="2026-06")
    assert d["ausgaben"] == 30_000 and d["sonderposten"]["anzahl"] == 1
    # Tag gelöscht: keine Sonderposten mehr, tag_id null
    assert c.delete(f"/api/tags/{w['tag']}").status_code in (200, 204)
    d = _get(c, "/api/berichte/monat", monat="2026-06")
    assert d["ausgaben"] == 30_000 + GROSS
    assert d["sonderposten"] == {"modus": "ohne", "tag_id": None, "anzahl": 0, "ausgaben": 0, "einnahmen": 0,
                                 "eintraege": []}
