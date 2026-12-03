"""``kontor-herstellen.py`` läuft ohne Kontor (Feature ``herstellen-skript``, D-343).

Eigener Interpreter mit ``-I -S``: ohne site-packages, also ohne installiertes Kontor und ohne Fremdpakete; nur die
Standardbibliothek. Dazu: Punkte aus einer anderen Kontor-Version (andere Spalten) werden klar abgelehnt, und das
abgelegte Skript wird ersetzt, wenn sich sein Text ändert.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import lzma
import sqlite3
import subprocess
import sys

from fastapi.testclient import TestClient

from kontor import herstellen_skript
from kontor import sicherungspunkte as sp
from kontor.app import create_app
from kontor.config import KontorConfig

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 11, 2, 10, 0, tzinfo=UTC)


def _instanz(tmp_path):
    config = KontorConfig(datenbank=tmp_path / "kontor.sqlite3", sicherung_verzeichnis=tmp_path / "sicherungen")
    c = TestClient(create_app(config))
    giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    kat = c.post("/api/konten", json={"name": "Miete", "art": "aufwand"}).json()["id"]
    c.post("/api/buchungen", json={"datum": "2026-11-01", "verwendungszweck": "Miete", "splits": [
        {"konto_id": giro, "betrag": -85000}, {"konto_id": kat, "betrag": 85000}]})
    k = sp.stunde(config, jetzt=T0)["punkt"]["kennung"]
    return config, c, k


def _laufen(skript, *args, cwd):
    return subprocess.run([sys.executable, "-I", "-S", str(skript), *args], cwd=cwd, capture_output=True, text=True,
                          timeout=60)


def test_ohne_kontor_und_ohne_fremdpakete(tmp_path):
    config, c, k = _instanz(tmp_path)
    skript = config.sicherungspunkte_verzeichnis / herstellen_skript.NAME
    arbeit = tmp_path / "arbeit"
    arbeit.mkdir()
    r = _laufen(skript, "--liste", cwd=arbeit)
    assert r.returncode == 0 and k in r.stdout, r.stderr
    r = _laufen(skript, "2026-11-02", cwd=arbeit)                    # letzter Punkt bis zu diesem Tag
    assert r.returncode == 0, r.stderr
    ziel = arbeit / "kontor-2026-11-02-1000.sqlite"
    assert ziel.is_file()
    r = c.post("/api/sicherung/einspielen", params={"trocken": "true"},
               files={"datei": (ziel.name, ziel.read_bytes(), "application/vnd.sqlite3")})
    assert r.status_code == 200 and r.json()["geaendert"] is False, r.text
    r = _laufen(skript, "2026-11-01", cwd=arbeit)                    # vor dem ersten Punkt
    assert r.returncode == 1 and "kein Punkt passt" in r.stderr


def test_punkt_mit_anderen_spalten_wird_abgelehnt(tmp_path):
    config, _, k = _instanz(tmp_path)
    ordner = config.sicherungspunkte_verzeichnis
    obj = json.loads(lzma.decompress(sp.punkt_daten(config, k)))
    obj["neu"]["konto"] = [z + [None] for z in obj["neu"]["konto"]]  # eine Spalte mehr (andere Version)
    neu = lzma.compress(json.dumps(obj).encode())
    sp.punkt_ersetzen(config, k, neu)                                # Eintrag im Monatsarchiv (D-345)
    idx = json.loads((ordner / "punkte.json").read_text())
    idx["punkte"][k]["datei_sha256"] = hashlib.sha256(neu).hexdigest()
    (ordner / "punkte.json").write_text(json.dumps(idx))
    r = _laufen(ordner / herstellen_skript.NAME, "-o", str(tmp_path / "x.sqlite"), cwd=tmp_path)
    assert r.returncode == 1 and "anderen Kontor-Version" in r.stderr
    assert not (tmp_path / "x.sqlite").exists()


def test_abgelegtes_skript_wird_ersetzt_wenn_es_sich_unterscheidet(tmp_path):
    config, _, _ = _instanz(tmp_path)
    skript = config.sicherungspunkte_verzeichnis / herstellen_skript.NAME
    skript.write_text("# alt\n")
    sp.von_hand(config, T0 + dt.timedelta(minutes=5), "Probe")       # speichert das Verzeichnis
    assert skript.read_bytes() == herstellen_skript.text(config)
    con = sqlite3.connect(":memory:")
    con.executescript(herstellen_skript.schema("echt")["ddl"])         # DDL der Vorlage ist gültiges SQL
