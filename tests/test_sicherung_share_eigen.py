"""Sicherungspunkte auf dem Share (D-341): aus `tests/core` verschoben, dort zu langsam."""

# ruff: noqa: F811
from __future__ import annotations

from kontor import sicherungspunkte as sp

from .core.test_sicherung_share import T0, _instanz, a, inhalt, share, spiegeln  # noqa: F401 (Fixtures)


def test_frische_instanz_stellt_aus_dem_share_wieder_her(tmp_path, a, share):
    config, c, buchen = a
    buchen()
    buchen(4711, "Miete")
    k = sp.stunde(config, jetzt=T0)["punkt"]["kennung"]
    soll = inhalt(c)
    spiegeln(c)
    ablage_a = c.get("/api/sicherung/share").json()["ablage"]

    _, b = _instanz(tmp_path, "b")                                  # neu installiert, leer
    assert b.put("/api/sicherung/share", json={"art": "verzeichnis", "verzeichnis": str(share)}).status_code == 200
    ablagen = b.get("/api/sicherung/share/ablagen").json()["ablagen"]
    fremd = [x for x in ablagen if x["ablage"] == ablage_a]
    assert len(fremd) == 1 and fremd[0]["diese"] is False and fremd[0]["punkte"] == 1
    assert fremd[0]["neuester"] == "2026-11-02T10:00:00Z"
    pkt = b.get(f"/api/sicherung/share/ablagen/{ablage_a}/punkte").json()["punkte"]
    assert [x["kennung"] for x in pkt] == [k] and pkt[0]["anker"] is True

    pfad = f"/api/sicherung/share/ablagen/{ablage_a}/punkte/{k}/einspielen"
    assert b.post(pfad).json()["fehler"]["code"] == "bestaetigung_erforderlich"
    trocken = b.post(pfad + "?trocken=true")
    assert trocken.status_code == 200 and trocken.json()["trocken"] is True
    r = b.post(pfad + "?bestaetigt=true")
    assert r.status_code == 200, r.text
    assert inhalt(b) == soll
    eigene = b.get("/api/sicherung/punkte").json()["punkte"]
    assert any("aus_share" in x["marken"] and x["anker"] for x in eigene)
    datei = b.get(f"/api/sicherung/share/ablagen/{ablage_a}/punkte/{k}/datei")
    assert datei.status_code == 200 and datei.headers["content-type"] == "application/zip"
