"""Core-Tests zum Feature „herstellen-skript“ (sicherungspunkte.md 10, D-343).

- Kontor legt ``kontor-herstellen.py`` in den Ordner der Sicherungspunkte und in den Ordner der Ablage auf dem Share.
- Das Skript (nur Python-Standardbibliothek) listet die Punkte und erzeugt aus einem Punkt eine SQLite-Datei. Es
  prüft dabei Prüfsummen und Prüfwerte und schreibt bei einem Fehler nichts.
- Die SQLite-Datei ist eine gültige Wiederherstellungsdatei: Kontor spielt sie unter „Sicherung einspielen“ ein wie
  eine ZIP-Sicherung. Eine veränderte Datei lehnt Kontor ab.

Das Skript läuft hier im selben Prozess (``runpy``), damit die Tests schnell bleiben; dass es ohne installiertes Kontor
läuft, prüft ``tests/test_herstellen_skript_eigen.py`` in einem eigenen Interpreter mit ``-I -S``.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import runpy
import shutil
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient

from kontor import sicherungspunkte as sp
from kontor.app import create_app
from kontor.config import KontorConfig

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 11, 2, 10, 0, tzinfo=UTC)
SKRIPT = "kontor-herstellen.py"
PDF = b"%PDF-1.4\n" + bytes(range(256)) * 4 + b"\n%%EOF\n"


def _instanz(tmp_path, name: str):
    basis = tmp_path / name
    basis.mkdir()
    config = KontorConfig(datenbank=basis / "kontor.sqlite3", sicherung_verzeichnis=basis / "sicherungen")
    return config, TestClient(create_app(config))


def inhalt(c) -> str:
    with zipfile.ZipFile(io.BytesIO(c.get("/api/sicherung").content)) as z:
        return json.loads(z.read("manifest.json"))["inhalt_sha256"]


def skript(pfad):
    """``main`` des abgelegten Skripts (im selben Prozess geladen)."""
    return runpy.run_path(str(pfad), run_name="kontor_herstellen")["main"]


def einspielen(c, daten: bytes, **params):
    return c.post("/api/sicherung/einspielen", params=params,
                  files={"datei": ("kontor.sqlite", daten, "application/vnd.sqlite3")})


@pytest.fixture(scope="module")
def a(tmp_path_factory, share):
    """Instanz A mit Share, Anker um 10:00 (mit Beleg) und Differenzpunkt um 11:00 (einmal je Modul; die Tests
    ändern Instanz und Punkte nicht)."""
    config, c = _instanz(tmp_path_factory.mktemp("a"), "a")
    assert c.put("/api/sicherung/share", json={"art": "verzeichnis", "verzeichnis": str(share)}).status_code == 200
    giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    kat = c.post("/api/konten", json={"name": "Miete", "art": "aufwand"}).json()["id"]

    def buchen(betrag, zweck):
        r = c.post("/api/buchungen", json={"datum": "2026-11-01", "verwendungszweck": zweck, "splits": [
            {"konto_id": giro, "betrag": -betrag}, {"konto_id": kat, "betrag": betrag}]})
        assert r.status_code == 201
        return r.json()["id"]

    b1 = buchen(85000, "Miete November")
    r = c.post("/api/dokumente", params={"buchung_id": b1}, files={"datei": ("beleg.pdf", PDF, "application/pdf")})
    assert r.status_code == 201, r.text
    k1 = sp.stunde(config, jetzt=T0)["punkt"]["kennung"]
    soll1 = inhalt(c)
    buchen(1999, "Strom")
    k2 = sp.stunde(config, jetzt=T0 + dt.timedelta(hours=1))["punkt"]["kennung"]
    soll2 = inhalt(c)
    assert sp.Ablage(config).punkte[k2]["anker"] is False
    return {"config": config, "c": c, "k1": k1, "k2": k2, "soll1": soll1, "soll2": soll2}


@pytest.fixture(scope="module")
def share(tmp_path_factory):
    return tmp_path_factory.mktemp("share")


def test_skript_liegt_lokal_und_auf_dem_share_und_listet_punkte(a, share, capsys):
    ordner = a["config"].sicherungspunkte_verzeichnis
    assert (ordner / SKRIPT).is_file()
    assert a["c"].post("/api/sicherung/share/spiegeln").json()["fehler"] is None
    ablage = a["c"].get("/api/sicherung/share").json()["ablage"]
    auf_share = share / "kontor-sicherung" / "echt" / ablage / SKRIPT
    assert auf_share.read_bytes() == (ordner / SKRIPT).read_bytes()
    assert skript(auf_share)(["--liste"]) == 0
    aus = capsys.readouterr().out
    assert a["k1"] in aus and a["k2"] in aus


def test_sqlite_ist_gueltige_wiederherstellungsdatei(tmp_path, a):
    main = skript(a["config"].sicherungspunkte_verzeichnis / SKRIPT)
    alt, neu = tmp_path / "alt.sqlite", tmp_path / "neu.sqlite"
    assert main([a["k1"], "-o", str(alt)]) == 0                  # älterer Punkt (Anker)
    assert main(["-o", str(neu)]) == 0                           # Vorgabe: neuester Punkt (Differenz)
    con = sqlite3.connect(neu)
    zwecke = sorted(r[0] for r in con.execute("SELECT verwendungszweck FROM buchung"))
    assert zwecke == ["Miete November", "Strom"]
    assert con.execute("SELECT inhalt FROM dokument_inhalt").fetchone()[0] == PDF
    manifest = dict(con.execute("SELECT schluessel, wert FROM kontor_manifest"))
    assert manifest["punkt"] == a["k2"] and manifest["erstellt"] == "2026-11-02T11:00:00Z"
    con.close()

    _, b = _instanz(tmp_path, "b")                                # frisch installiert
    probe = einspielen(b, neu.read_bytes(), trocken="true")
    assert probe.status_code == 200 and probe.json()["geaendert"] is True, probe.text
    assert einspielen(b, neu.read_bytes()).json()["fehler"]["code"] == "bestaetigung_erforderlich"
    assert einspielen(b, neu.read_bytes(), bestaetigt="true").status_code == 200
    assert inhalt(b) == a["soll2"]
    assert einspielen(b, alt.read_bytes(), bestaetigt="true").status_code == 200
    assert inhalt(b) == a["soll1"]


def test_beschaedigter_punkt_keine_datei(tmp_path, a, capsys):
    ordner = shutil.copytree(a["config"].sicherungspunkte_verzeichnis, tmp_path / "kopie")
    datei = ordner / sp.datei_pfad(a["config"], a["k1"]).name      # der Anker: auch k2 baut darauf auf
    datei.write_bytes(datei.read_bytes()[:-10] + b"x" * 10)
    ziel = tmp_path / "x.sqlite"
    assert skript(ordner / SKRIPT)([a["k2"], "-o", str(ziel)]) != 0
    assert not ziel.exists() and not list(tmp_path.glob("x.sqlite*"))
    assert "nicht herstellbar" in capsys.readouterr().err


def test_kontor_lehnt_veraenderte_sqlite_ab(tmp_path, a):
    ziel = tmp_path / "k.sqlite"
    assert skript(a["config"].sicherungspunkte_verzeichnis / SKRIPT)(["-o", str(ziel)]) == 0
    con = sqlite3.connect(ziel)
    con.execute("UPDATE buchung SET verwendungszweck = 'Miete Dezember' WHERE verwendungszweck = 'Miete November'")
    con.commit()
    con.close()
    r = einspielen(a["c"], ziel.read_bytes(), trocken="true")
    assert r.status_code == 422 and r.json()["fehler"]["details"] == {"grund": "inhalt_pruefsumme"}
    # eine SQLite-Datei ohne Manifest ist keine Wiederherstellungsdatei
    leer = sqlite3.connect(":memory:")
    leer.execute("CREATE TABLE x (a)")
    r = einspielen(a["c"], leer.serialize(), trocken="true")
    assert r.status_code == 422 and r.json()["fehler"]["details"] == {"grund": "manifest_ungueltig"}
