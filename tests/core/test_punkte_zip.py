"""Core-Tests zum Feature „punkte-zip“ (sicherungspunkte.md 11, D-345).

- Die Sicherungspunkte liegen in einem ZIP-Archiv je Monat (``punkte-JJJJ-MM.zip``, Monat des Zeitpunkts, UTC),
  nicht mehr als einzelne Dateien. Jeder Punkt ist ein Eintrag mit eigener Prüfsumme.
- Ausdünnen entfernt die Einträge auch aus dem Archiv; ein leeres Archiv verschwindet.
- Einzeldateien einer früheren Version werden beim nächsten Lauf geprüft in die Archive übernommen und dann gelöscht.
- Der alte Aufruf ``python -m kontor.sicherung --verzeichnis …`` schreibt keine volle ZIP-Sicherung mehr, legt nur
  einen Punkt an und räumt die alten ``kontor-sicherung-<modus>-…zip`` dieses Modus weg, sobald ein geprüfter Punkt
  existiert.
"""

from __future__ import annotations

import datetime as dt
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from kontor import sicherung
from kontor import sicherungspunkte as sp
from kontor.app import create_app
from kontor.config import KontorConfig

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 11, 30, 21, 0, tzinfo=UTC)
SICHTBAR = {"punkte.json", "kontor-herstellen.py", "zustand.json.gz"}


@pytest.fixture
def umgebung(tmp_path):
    config = KontorConfig(datenbank=tmp_path / "kontor.sqlite3", sicherung_verzeichnis=tmp_path / "sicherungen")
    c = TestClient(create_app(config))
    giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    kat = c.post("/api/konten", json={"name": "Miete", "art": "aufwand"}).json()["id"]

    def buchen(betrag):
        r = c.post("/api/buchungen", json={"datum": "2026-11-01", "verwendungszweck": f"B{betrag}", "splits": [
            {"konto_id": giro, "betrag": -betrag}, {"konto_id": kat, "betrag": betrag}]})
        assert r.status_code == 201
    return config, c, buchen


def dateien(ordner) -> set[str]:
    return {p.name for p in ordner.iterdir() if not p.name.startswith(".")}


def eintraege(pfad) -> set[str]:
    with zipfile.ZipFile(pfad) as z:
        return set(z.namelist())


def test_monatsarchive_ausduennen_und_herstellen(umgebung):
    config, c, buchen = umgebung
    kennungen = []
    for i in range(4):                                               # 30.11. 21:00 … 01.12. 00:00
        buchen(100 + i)
        kennungen.append(sp.stunde(config, jetzt=T0 + dt.timedelta(hours=i), ausduennen=False)["punkt"]["kennung"])
    ordner = config.sicherungspunkte_verzeichnis
    assert dateien(ordner) == SICHTBAR | {"punkte-2026-11.zip", "punkte-2026-12.zip"}
    nov, dez = ordner / "punkte-2026-11.zip", ordner / "punkte-2026-12.zip"
    assert len(eintraege(nov)) == 3 and len(eintraege(dez)) == 1
    for k in kennungen:
        assert sp.herstellen_pruefen(config, k)
    r = c.get(f"/api/sicherung/punkte/{kennungen[1]}/datei")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    # Ausdünnen (nur der letzte Punkt je Tag bleibt): Einträge verschwinden aus dem Archiv, Kette bleibt herstellbar
    sp.ausduennen(config, jetzt=T0 + dt.timedelta(days=5))
    behalten = set(sp.Ablage(config).punkte)
    assert len(behalten) == 2
    namen = {m["datei"] for m in sp.Ablage(config).punkte.values()}
    assert eintraege(nov) | eintraege(dez) == namen
    for k in behalten:
        assert sp.herstellen_pruefen(config, k)
    assert not list(ordner.glob("*.kpunkt"))


def test_leeres_archiv_verschwindet(umgebung):
    config, _, buchen = umgebung
    buchen(1)
    sp.stunde(config, jetzt=T0, ausduennen=False)                    # November
    buchen(2)
    sp.stunde(config, jetzt=T0 + dt.timedelta(hours=3), ausduennen=False)   # Dezember (Differenz auf November)
    # ein später Lauf: der Novemberpunkt wird zum Anker zusammengefasst und wandert nicht, der Dezember bleibt
    sp.ausduennen(config, jetzt=T0 + dt.timedelta(days=400))
    ordner = config.sicherungspunkte_verzeichnis
    for archiv in ordner.glob("punkte-*.zip"):
        assert eintraege(archiv), archiv.name                        # kein leeres Archiv
    namen = {m["datei"] for m in sp.Ablage(config).punkte.values()}
    assert set().union(*(eintraege(a) for a in ordner.glob("punkte-*.zip"))) == namen


def test_einzeldateien_einer_frueheren_version_werden_uebernommen(umgebung):
    config, c, buchen = umgebung
    buchen(1)
    k1 = sp.stunde(config, jetzt=T0, ausduennen=False)["punkt"]["kennung"]
    buchen(2)
    k2 = sp.stunde(config, jetzt=T0 + dt.timedelta(hours=1), ausduennen=False)["punkt"]["kennung"]
    ordner = config.sicherungspunkte_verzeichnis
    # Zustand wie vor D-345 herstellen: Einträge als Einzeldateien, ohne „archiv“ im Verzeichnis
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
    assert sp.herstellen_pruefen(config, k2)                         # alte Form bleibt lesbar
    buchen(3)
    k3 = sp.stunde(config, jetzt=T0 + dt.timedelta(hours=2), ausduennen=False)["punkt"]["kennung"]
    assert dateien(ordner) == SICHTBAR | {"punkte-2026-11.zip"}
    for k in (k1, k2, k3):
        assert sp.herstellen_pruefen(config, k)


def test_alter_aufruf_schreibt_keine_volle_sicherung_mehr(tmp_path, umgebung, capsys, monkeypatch):
    config, _, buchen = umgebung
    buchen(1)
    ziel = config.sicherung_verzeichnis
    ziel.mkdir(exist_ok=True)
    alt = ["kontor-sicherung-echt-20261101T000000Z.zip", "kontor-sicherung-echt-20261102T000000Z.zip"]
    fremd = ["kontor-sicherung-mock-20261101T000000Z.zip", "notizen.txt"]
    for n in alt + fremd:
        (ziel / n).write_bytes(b"x")
    monkeypatch.setattr(KontorConfig, "fuer_werkzeug", classmethod(lambda cls, *a, **k: config))
    assert sicherung.main(["--verzeichnis", str(ziel), "--behalten", "14"]) == 0
    assert sorted(p.name for p in ziel.iterdir() if p.is_file()) == sorted(fremd)
    punkte = sp.Ablage(config).punkte
    assert len(punkte) == 1 and next(iter(punkte.values()))["anker"] is True
    assert str(config.sicherungspunkte_verzeichnis) in capsys.readouterr().out
