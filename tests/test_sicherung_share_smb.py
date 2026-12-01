"""SMB-Spiegel der Sicherungspunkte gegen einen echten Samba-Server auf Loopback (Feature ``sicherung-smb``, D-341).

Braucht ``smbd`` und ``smbpasswd`` und Root-Rechte (Samba startet sonst nicht); fehlt etwas, wird übersprungen. Die
CI führt die Datei im Job „eigene“ mit ``sudo`` und ``KONTOR_TESTS_SMB_PFLICHT=1`` aus, damit ein Überspringen dort
ein Fehler ist. Passwort und Benutzer sind erfunden und gelten nur für diesen Server.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import pwd
import shutil
import socket
import subprocess
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from kontor import sicherungspunkte as sp
from kontor.app import create_app
from kontor.config import KontorConfig

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 11, 2, 10, 0, tzinfo=UTC)
BENUTZER = "kontortest"
PASSWORT = "Nur-fuer-den-Loopback-Test-1"


def _frei() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def samba(tmp_path_factory):
    fehlt = [p for p in ("smbd", "smbpasswd") if shutil.which(p) is None]
    grund = f"Samba fehlt ({', '.join(fehlt)})" if fehlt else ("Samba braucht Root" if os.geteuid() != 0 else None)
    if grund:
        if os.environ.get("KONTOR_TESTS_SMB_PFLICHT") == "1":
            pytest.fail(grund)
        pytest.skip(grund)
    basis = tmp_path_factory.mktemp("samba")
    freigabe = basis / "freigabe"
    for d in ("freigabe", "priv", "lock", "state", "cache", "log", "run"):
        (basis / d).mkdir(exist_ok=True)
    try:
        pwd.getpwnam(BENUTZER)
    except KeyError:
        subprocess.run(["useradd", "-M", "-s", "/usr/sbin/nologin", BENUTZER], check=True)
    port = _frei()
    conf = basis / "smb.conf"
    conf.write_text(f"""[global]
  smb ports = {port}
  interfaces = 127.0.0.1
  bind interfaces only = yes
  private dir = {basis}/priv
  lock directory = {basis}/lock
  state directory = {basis}/state
  cache directory = {basis}/cache
  pid directory = {basis}/run
  ncalrpc dir = {basis}/run/ncalrpc
  log file = {basis}/log/smbd.log
  disable spoolss = yes
  load printers = no
  server role = standalone server
  passdb backend = tdbsam:{basis}/priv/passdb.tdb
  map to guest = never
  server min protocol = SMB2_10
[Sicherung]
  path = {freigabe}
  read only = no
  valid users = {BENUTZER}
  force user = root
""")
    subprocess.run(["smbpasswd", "-c", str(conf), "-s", "-a", BENUTZER], input=f"{PASSWORT}\n{PASSWORT}\n",
                   text=True, check=True, capture_output=True)
    # eigene Sitzung: smbd beendet beim Herunterfahren seine Prozessgruppe, sonst auch pytest
    proc = subprocess.Popen(["smbd", "-s", str(conf), "-F", "--no-process-group"], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        for _ in range(100):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        else:
            pytest.fail("smbd ist nicht gestartet")
        yield {"port": port, "freigabe": freigabe}
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def _instanz(tmp_path, name):
    basis = tmp_path / name
    basis.mkdir()
    config = KontorConfig(datenbank=basis / "kontor.sqlite3", sicherung_verzeichnis=basis / "sicherungen",
                          geheimnis_schluessel_datei=basis / "schluessel")
    return config, TestClient(create_app(config))


def _smb(samba, **mehr) -> dict:
    return dict({"art": "smb", "server": "127.0.0.1", "port": samba["port"], "freigabe": "Sicherung",
                 "pfad": "kontor", "benutzer": BENUTZER, "passwort": PASSWORT}, **mehr)


def _inhalt(c) -> str:
    with zipfile.ZipFile(io.BytesIO(c.get("/api/sicherung").content)) as z:
        return json.loads(z.read("manifest.json"))["inhalt_sha256"]


def _buchen(c):
    giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    kat = c.post("/api/konten", json={"name": "Miete", "art": "aufwand"}).json()["id"]
    r = c.post("/api/buchungen", json={"datum": "2026-11-01", "verwendungszweck": "Miete November", "splits": [
        {"konto_id": giro, "betrag": -85000}, {"konto_id": kat, "betrag": 85000}]})
    assert r.status_code == 201


def test_verbindung_pruefen_mit_fehlerfaellen(samba, tmp_path):
    (samba["freigabe"] / "kontor").mkdir(exist_ok=True)
    _, c = _instanz(tmp_path, "p")
    assert c.post("/api/sicherung/share/pruefen", json=_smb(samba)).json() == {"ok": True, "fehler": None}
    falsch = c.post("/api/sicherung/share/pruefen", json=_smb(samba, passwort="falsch-falsch"))
    assert falsch.json()["fehler"]["code"] == "share_anmeldung"
    assert "falsch-falsch" not in falsch.text
    assert c.post("/api/sicherung/share/pruefen",
                  json=_smb(samba, freigabe="Gibtsnicht")).json()["fehler"]["code"] == "share_freigabe"
    assert c.post("/api/sicherung/share/pruefen",
                  json=_smb(samba, port=_frei())).json()["fehler"]["code"] == "share_nicht_erreichbar"
    # ein fehlender Unterordner in der Freigabe wird angelegt
    assert c.post("/api/sicherung/share/pruefen", json=_smb(samba, pfad="neu/unten")).json()["ok"] is True
    assert (samba["freigabe"] / "neu" / "unten" / "kontor-sicherung").is_dir()


def test_spiegeln_und_wiederherstellen_ueber_smb(samba, tmp_path):
    (samba["freigabe"] / "kontor").mkdir(exist_ok=True)
    config, a = _instanz(tmp_path, "a")
    assert a.put("/api/sicherung/share", json=_smb(samba)).status_code == 200
    _buchen(a)
    k = sp.stunde(config, jetzt=T0)["punkt"]["kennung"]
    soll = _inhalt(a)
    stand = a.post("/api/sicherung/share/spiegeln").json()
    assert stand["fehler"] is None and stand["ausstehend"] == 0
    ablage = a.get("/api/sicherung/share").json()["ablage"]
    ordner = samba["freigabe"] / "kontor" / "kontor-sicherung" / "echt" / ablage
    datei = sp.datei_pfad(config, k).name
    assert (ordner / datei).read_bytes() == sp.datei_pfad(config, k).read_bytes()
    assert not [p for p in ordner.iterdir() if p.name.startswith(".neu-")]

    _, b = _instanz(tmp_path, "b")
    assert b.put("/api/sicherung/share", json=_smb(samba)).status_code == 200
    ablagen = b.get("/api/sicherung/share/ablagen").json()["ablagen"]
    assert [x["ablage"] for x in ablagen if not x["diese"]] == [ablage]
    r = b.post(f"/api/sicherung/share/ablagen/{ablage}/punkte/{k}/einspielen?bestaetigt=true")
    assert r.status_code == 200, r.text
    assert _inhalt(b) == soll


def test_falsches_passwort_haelt_lokale_punkte_nicht_auf(samba, tmp_path):
    config, c = _instanz(tmp_path, "f")
    assert c.put("/api/sicherung/share", json=_smb(samba, passwort="falsch-falsch")).status_code == 200
    _buchen(c)
    assert sp.stunde(config, jetzt=T0)["neu"] is True
    stand = c.post("/api/sicherung/share/spiegeln").json()
    assert stand["fehler"]["code"] == "share_anmeldung" and stand["ausstehend"] == 1
    assert "falsch-falsch" not in json.dumps(stand) + c.get("/api/sicherung/share").text
