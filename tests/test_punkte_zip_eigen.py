"""Übergang zu den Monatsarchiven (Feature ``punkte-zip``, D-345) mit dem Share (D-341) und dem Skript (D-343).

- Eine Ablage aus Einzeldateien (wie sie Version 1.04 gespiegelt hat) bleibt auf dem Share lesbar: Kontor spielt
  ihre Punkte ein, das Skript stellt sie her.
- Nach dem Umpacken verschwinden die Einzeldateien auch vom Share; dort liegen dann nur noch die Monatsarchive.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import runpy
import shutil
import zipfile

from fastapi.testclient import TestClient

from kontor import sicherungspunkte as sp
from kontor.app import create_app
from kontor.config import KontorConfig

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 11, 30, 22, 0, tzinfo=UTC)


def _instanz(tmp_path, name, share):
    basis = tmp_path / name
    basis.mkdir()
    config = KontorConfig(datenbank=basis / "kontor.sqlite3", sicherung_verzeichnis=basis / "sicherungen")
    c = TestClient(create_app(config))
    assert c.put("/api/sicherung/share", json={"art": "verzeichnis", "verzeichnis": str(share)}).status_code == 200
    return config, c


def _buchen(c, n):
    giro = c.post("/api/konten", json={"name": f"Giro {n}", "art": "girokonto"}).json()["id"]
    kat = c.post("/api/konten", json={"name": f"Miete {n}", "art": "aufwand"}).json()["id"]
    c.post("/api/buchungen", json={"datum": "2026-11-01", "verwendungszweck": f"B{n}", "splits": [
        {"konto_id": giro, "betrag": -n}, {"konto_id": kat, "betrag": n}]})


def _inhalt(c):
    with zipfile.ZipFile(io.BytesIO(c.get("/api/sicherung").content)) as z:
        return json.loads(z.read("manifest.json"))["inhalt_sha256"]


def _als_einzeldateien(ordner):
    """Ablage in die Form vor D-345 bringen (Einzeldateien, kein ``archiv``)."""
    idx = json.loads((ordner / "punkte.json").read_text())
    for archiv in list(ordner.glob("punkte-*.zip")):
        with zipfile.ZipFile(archiv) as z:
            for name in z.namelist():
                (ordner / name).write_bytes(z.read(name))
        archiv.unlink()
    for m in idx["punkte"].values():
        m.pop("archiv", None)
    idx.pop("archive", None)
    (ordner / "punkte.json").write_text(json.dumps(idx))


def test_alte_ablage_auf_dem_share_und_uebergang(tmp_path):
    share = tmp_path / "share"
    share.mkdir()
    config, a = _instanz(tmp_path, "a", share)
    _buchen(a, 1)
    sp.stunde(config, jetzt=T0, ausduennen=False)
    _buchen(a, 2)
    k2 = sp.stunde(config, jetzt=T0 + dt.timedelta(hours=1), ausduennen=False)["punkt"]["kennung"]
    soll = _inhalt(a)
    lokal = config.sicherungspunkte_verzeichnis
    _als_einzeldateien(lokal)
    assert a.post("/api/sicherung/share/spiegeln").json()["fehler"] is None      # wie Version 1.04 gespiegelt
    ablage = a.get("/api/sicherung/share").json()["ablage"]
    ordner = share / "kontor-sicherung" / "echt" / ablage
    assert len(list(ordner.glob("*.kpunkt"))) == 2 and not list(ordner.glob("punkte-*.zip"))

    # alte Ablage: eine frische Instanz spielt den Punkt ein, das Skript (auf einer Kopie) stellt ihn her
    _, b = _instanz(tmp_path, "b", share)
    r = b.post(f"/api/sicherung/share/ablagen/{ablage}/punkte/{k2}/einspielen", params={"bestaetigt": "true"})
    assert r.status_code == 200, r.text
    assert _inhalt(b) == soll
    kopie = shutil.copytree(ordner, tmp_path / "kopie")
    main = runpy.run_path(str(kopie / "kontor-herstellen.py"), run_name="kontor_herstellen")["main"]
    assert main([k2, "-o", str(tmp_path / "alt.sqlite")]) == 0

    # Übergang: der nächste Lauf packt um, der Spiegel räumt die Einzeldateien auf dem Share weg
    _buchen(a, 3)
    sp.stunde(config, jetzt=T0 + dt.timedelta(hours=2), ausduennen=False)
    assert not list(lokal.glob("*.kpunkt"))
    stand = a.post("/api/sicherung/share/spiegeln").json()
    assert stand["fehler"] is None and stand["ausstehend"] == 0
    assert not list(ordner.glob("*.kpunkt"))
    assert sorted(p.name for p in ordner.glob("punkte-*.zip")) == ["punkte-2026-11.zip", "punkte-2026-12.zip"]
    for archiv in ordner.glob("punkte-*.zip"):
        assert archiv.read_bytes() == (lokal / archiv.name).read_bytes()
    assert all(p["auf_share"] for p in a.get("/api/sicherung/punkte").json()["punkte"])
