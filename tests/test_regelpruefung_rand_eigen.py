"""Randfälle aus `tests/core/test_regelpruefung.py` (dort zu viele für das Zeitbudget; Erwartungen unverändert)."""

# ruff: noqa: F811
from __future__ import annotations

from .core.test_regelpruefung import (  # noqa: F401 (Fixtures)
    auto,
    automatische,
    pruefung,
)


def test_zu_wenige_zuordnungen(auto):
    c, buchen, umhaengen, _kat, _emp = auto
    ids = [buchen("Frischekorb", "Lebensmittel", 10 + i) for i in range(5)]
    (r,) = automatische(c)
    umhaengen(ids[0], "Drogerie")
    p = pruefung(c)
    assert set(p) == {r["id"]}
    assert p[r["id"]]["grund"] == "anzahl"
    assert "4" in p[r["id"]]["hinweis"] and "Lebensmittel" in p[r["id"]]["hinweis"]


def test_anteil_unter_95_prozent(auto):
    c, buchen, umhaengen, _kat, _emp = auto
    ids = [buchen("Frischekorb", "Lebensmittel", 10 + i) for i in range(20)]
    (r,) = automatische(c)
    umhaengen(ids[0], "Drogerie")          # 19 von 20 = 95 %: noch stimmig
    assert pruefung(c) == {}
    umhaengen(ids[1], "Drogerie")          # 18 von 20 = 90 %
    p = pruefung(c)[r["id"]]
    assert p["grund"] == "anteil" and "90 %" in p["hinweis"]


def test_fenster_der_letzten_zwoelf_monate(auto):
    c, buchen, _u, _kat, _emp = auto
    for i in range(20):
        buchen("Frischekorb", "Lebensmittel", 800 + i)   # alt, außerhalb des Fensters
    (r,) = automatische(c)
    for i in range(3):
        buchen("Frischekorb", "Lebensmittel", 10 + i)
    buchen("Frischekorb", "Drogerie", 5)                 # gesamt 23 von 24 (≥ 95 %), im Fenster 3 von 4
    p = pruefung(c)[r["id"]]
    assert p["grund"] == "fenster" and "75 %" in p["hinweis"]


def test_bearbeitete_kategorie_zaehlt(auto):
    c, buchen, umhaengen, kat, _emp = auto
    ids = [buchen("Frischekorb", "Lebensmittel", 10 + i) for i in range(5)]
    (r,) = automatische(c)
    for b in ids:
        umhaengen(b, "Drogerie")
    assert set(pruefung(c)) == {r["id"]}
    assert c.patch(f"/api/regeln/{r['id']}", json={"kategorie_id": kat["Drogerie"]}).status_code == 200
    assert pruefung(c) == {}


def test_deaktivierte_automatische_regel_verhindert_neue(auto):
    c, buchen, _u, _kat, _emp = auto
    for i in range(5):
        buchen("Frischekorb", "Lebensmittel", 10 + i)
    (r,) = automatische(c)
    assert c.patch(f"/api/regeln/{r['id']}", json={"aktiv": False}).status_code == 200
    buchen("Frischekorb", "Lebensmittel", 3)
    assert [x["id"] for x in automatische(c)] == [r["id"]]
