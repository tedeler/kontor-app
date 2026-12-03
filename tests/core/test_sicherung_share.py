"""Core-Tests zum Feature „sicherung-smb“ (spec/api/sicherungspunkte.md 9, D-341).

- Ein Share (SMB oder eingehängtes Verzeichnis) wird als Betriebszustand eingerichtet; das Passwort liegt nur im
  Geheimnisspeicher und erscheint in keiner Antwort.
- Jeder Sicherungspunkt wird zusätzlich auf den Share gespiegelt, in einen eigenen Ordner je Ablage
  (``kontor-sicherung/<modus>/<ablage>/``). Ausgedünnte Punkte verschwinden auch dort; fremde Ablagen bleiben
  unberührt.
- Ist der Share nicht erreichbar, laufen die lokalen Punkte weiter; der Stand nennt den Fehler und die Zahl der
  ausstehenden Punkte, der nächste Lauf holt nach.
- Aus dem Share lässt sich ein Punkt einspielen, auch in einer frisch installierten Instanz und auch dann, wenn die
  lokale Datei fehlt. Eine beschädigte Datei auf dem Share ändert nichts.

Die Tests benutzen die Art ``verzeichnis`` (kein Netz); SMB selbst prüft ``tests/test_sicherung_share_smb.py``
gegen einen Samba-Server auf Loopback.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from kontor import sicherungspunkte as sp
from kontor.app import create_app
from kontor.config import KontorConfig

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 11, 2, 10, 0, tzinfo=UTC)


def _instanz(tmp_path, name: str):
    basis = tmp_path / name
    basis.mkdir()
    config = KontorConfig(datenbank=basis / "kontor.sqlite3", sicherung_verzeichnis=basis / "sicherungen",
                          geheimnis_schluessel_datei=basis / "schluessel")
    c = TestClient(create_app(config))
    return config, c


def _buchen_fn(c):
    giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    kat = c.post("/api/konten", json={"name": "Lebensmittel", "art": "aufwand"}).json()["id"]

    def buchen(betrag=1234, zweck="Einkauf"):
        r = c.post("/api/buchungen", json={"datum": "2026-11-01", "verwendungszweck": zweck, "splits": [
            {"konto_id": giro, "betrag": -betrag}, {"konto_id": kat, "betrag": betrag}]})
        assert r.status_code == 201, r.text
        return r.json()["id"]
    return buchen


@pytest.fixture
def share(tmp_path):
    p = tmp_path / "share"
    p.mkdir()
    return p


@pytest.fixture
def a(tmp_path, share):
    """Instanz A mit eingerichtetem Share (Art ``verzeichnis``)."""
    config, c = _instanz(tmp_path, "a")
    r = c.put("/api/sicherung/share", json={"art": "verzeichnis", "verzeichnis": str(share)})
    assert r.status_code == 200, r.text
    return config, c, _buchen_fn(c)


def inhalt(c) -> str:
    r = c.get("/api/sicherung")
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        return json.loads(z.read("manifest.json"))["inhalt_sha256"]


def spiegeln(c) -> dict:
    r = c.post("/api/sicherung/share/spiegeln")
    assert r.status_code == 200, r.text
    return r.json()


def ablage_ordner(share, c):
    eigene = c.get("/api/sicherung/share").json()["ablage"]
    return share / "kontor-sicherung" / "echt" / eigene


# ------------------------------------------------------------------------------------------------ Einrichten


def test_ohne_share_nichts_eingerichtet(tmp_path):
    _, c = _instanz(tmp_path, "x")
    r = c.get("/api/sicherung/share")
    assert r.status_code == 200 and r.json()["eingerichtet"] is False
    assert c.post("/api/sicherung/share/spiegeln").json()["fehler"]["code"] == "share_nicht_eingerichtet"
    assert c.get("/api/sicherung/punkte").json()["share"]["eingerichtet"] is False


def test_smb_einrichten_passwort_nur_im_geheimnisspeicher(tmp_path):
    _, c = _instanz(tmp_path, "x")
    r = c.put("/api/sicherung/share", json={"art": "smb", "server": "nas.example.invalid", "freigabe": "Sicherung",
                                            "pfad": "kontor/haushalt", "benutzer": "kontor",
                                            "passwort": "Pw-nur-Test-17"})
    assert r.status_code == 200, r.text
    d = c.get("/api/sicherung/share").json()
    assert d["eingerichtet"] is True and d["art"] == "smb" and d["port"] == 445
    assert d["passwort_gesetzt"] is True and d["verschluesseln"] is True
    assert d["ziel"] == r"\\nas.example.invalid\Sicherung\kontor\haushalt"
    assert "Pw-nur-Test-17" not in r.text + json.dumps(d) + c.get("/api/sicherung/punkte").text
    namen = [e["name"] for e in c.get("/api/geheimnisse").json()["eintraege"]]
    assert "share-passwort" in namen
    # ohne Passwort im Körper bleibt das gespeicherte
    r = c.put("/api/sicherung/share", json={"art": "smb", "server": "nas.example.invalid", "freigabe": "Sicherung"})
    assert r.status_code == 200 and c.get("/api/sicherung/share").json()["passwort_gesetzt"] is True
    # entfernen: Einstellung und Passwort weg
    assert c.delete("/api/sicherung/share").status_code == 204
    assert c.get("/api/sicherung/share").json()["eingerichtet"] is False
    assert "share-passwort" not in [e["name"] for e in c.get("/api/geheimnisse").json()["eintraege"]]


UNGUELTIG = [
    {"art": "smb", "server": "nas/x", "freigabe": "S"},
    {"art": "smb", "server": "nas", "freigabe": ""},
    {"art": "smb", "server": "nas", "freigabe": "S", "pfad": "a/../b"},
    {"art": "smb", "server": "nas", "freigabe": "S", "port": 0},
    {"art": "verzeichnis", "verzeichnis": "relativ/pfad"},
    {"art": "ftp", "server": "nas"},
]


def test_ungueltige_einstellungen(tmp_path):
    _, c = _instanz(tmp_path, "x")
    for koerper in UNGUELTIG:
        koerper = dict(koerper, passwort="Pw-nur-Test-17") if koerper.get("art") == "smb" else koerper
        r = c.put("/api/sicherung/share", json=koerper)
        assert r.status_code == 422, (koerper, r.text)
        assert "Pw-nur-Test-17" not in r.text
        assert c.get("/api/sicherung/share").json()["eingerichtet"] is False


# --------------------------------------------------------------------------------------------------- Spiegeln


def test_punkte_werden_gespiegelt(a, share):
    config, c, buchen = a
    buchen()
    p1 = sp.stunde(config, jetzt=T0)["punkt"]["kennung"]
    buchen(500)
    p2 = sp.stunde(config, jetzt=T0 + dt.timedelta(hours=1))["punkt"]["kennung"]
    stand = spiegeln(c)
    assert stand["fehler"] is None and stand["ausstehend"] == 0 and stand["zuletzt_gespiegelt"] is not None
    ordner = ablage_ordner(share, c)
    assert (ordner / "punkte.json").is_file() and (ordner / "ablage.json").is_file()
    lokal = config.sicherungspunkte_verzeichnis
    for k in (p1, p2):
        datei = sp.datei_pfad(config, k).name
        assert (ordner / datei).read_bytes() == (lokal / datei).read_bytes()
    liste = c.get("/api/sicherung/punkte").json()
    assert liste["share"] == dict(liste["share"], eingerichtet=True, ausstehend=0, fehler=None)
    assert all(x["auf_share"] for x in liste["punkte"])


def test_stundenlauf_spiegelt_neue_punkte_selbst(a, share):
    config, c, buchen = a
    buchen()
    uhr = [T0]
    lauf = sp.Stundenlauf(config, lambda: uhr[0])
    assert lauf.einmal()["neu"] is True
    k = c.get("/api/sicherung/punkte").json()["punkte"][0]["kennung"]
    assert (ablage_ordner(share, c) / sp.datei_pfad(config, k).name).is_file()
    # Punkt von Hand zwischen zwei Stunden: der nächste Takt spiegelt ihn, ohne einen Stundenpunkt anzulegen
    buchen(77)
    meta, neu = sp.von_hand(config, T0 + dt.timedelta(minutes=10), "Vor Umbau")
    assert neu is True
    uhr[0] = T0 + dt.timedelta(minutes=11)
    assert lauf.einmal() is None
    assert (ablage_ordner(share, c) / sp.datei_pfad(config, meta["kennung"]).name).is_file()


def test_ausduennen_entfernt_auch_auf_dem_share_fremde_ablagen_bleiben(a, share):
    config, c, buchen = a
    fremd = share / "kontor-sicherung" / "echt" / "fremdeablage0001"
    fremd.mkdir(parents=True)
    (fremd / "x.kpunkt").write_bytes(b"fremd")
    for i in range(4):
        buchen(100 + i)
        sp.stunde(config, jetzt=T0 + dt.timedelta(hours=i), ausduennen=False)
    spiegeln(c)

    def eintraege(ordner):                                       # D-348: Punkte als Einträge der Monatsarchive
        aus = set()
        for archiv in ordner.glob("punkte-*.zip"):
            with zipfile.ZipFile(archiv) as z:
                aus |= set(z.namelist())
        return aus
    vorher = eintraege(ablage_ordner(share, c))
    assert len(vorher) == 4
    sp.ausduennen(config, jetzt=T0 + dt.timedelta(days=5))       # nur der letzte Punkt des Tages bleibt
    spiegeln(c)
    nachher = eintraege(ablage_ordner(share, c))
    assert nachher == eintraege(config.sicherungspunkte_verzeichnis) and len(nachher) < 4
    assert (fremd / "x.kpunkt").read_bytes() == b"fremd"


def test_share_nicht_erreichbar_lokal_geht_weiter_spaeter_nachgeholt(tmp_path):
    config, c = _instanz(tmp_path, "a")
    weg = tmp_path / "noch-nicht-eingehaengt"
    assert c.put("/api/sicherung/share", json={"art": "verzeichnis", "verzeichnis": str(weg)}).status_code == 200
    buchen = _buchen_fn(c)
    buchen()
    assert sp.stunde(config, jetzt=T0)["neu"] is True               # lokal unbeeinflusst
    r = c.post("/api/sicherung/share/spiegeln")
    assert r.status_code == 200
    stand = r.json()
    assert stand["fehler"]["code"] == "share_nicht_erreichbar" and stand["ausstehend"] == 1
    assert stand["fehler"]["seit"] is not None
    assert c.get("/api/sicherung/punkte").json()["share"]["ausstehend"] == 1
    assert not weg.exists()                                         # nichts angelegt, wo nichts eingehängt ist
    weg.mkdir()
    stand = spiegeln(c)
    assert stand["fehler"] is None and stand["ausstehend"] == 0


# ------------------------------------------------------------------------------------- Wiederherstellen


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


def test_lokale_datei_fehlt_einspielen_aus_dem_share(a, share):
    config, c, buchen = a
    buchen()
    k = sp.stunde(config, jetzt=T0)["punkt"]["kennung"]
    soll = inhalt(c)
    spiegeln(c)
    buchen(999)
    sp.datei_pfad(config, k).unlink()                                # lokaler Datenträger hat die Datei verloren
    ablage = c.get("/api/sicherung/share").json()["ablage"]
    r = c.post(f"/api/sicherung/share/ablagen/{ablage}/punkte/{k}/einspielen?bestaetigt=true")
    assert r.status_code == 200, r.text
    assert inhalt(c) == soll


def test_beschaedigte_datei_auf_dem_share_aendert_nichts(a, share):
    config, c, buchen = a
    buchen()
    k = sp.stunde(config, jetzt=T0)["punkt"]["kennung"]
    spiegeln(c)
    buchen(999)
    vorher = inhalt(c)
    datei = ablage_ordner(share, c) / sp.datei_pfad(config, k).name
    datei.write_bytes(datei.read_bytes()[:-20] + b"x" * 20)
    ablage = c.get("/api/sicherung/share").json()["ablage"]
    r = c.post(f"/api/sicherung/share/ablagen/{ablage}/punkte/{k}/einspielen?bestaetigt=true")
    assert r.status_code == 409 and r.json()["fehler"]["code"] == "punkt_nicht_herstellbar"
    assert inhalt(c) == vorher


def test_unbekannte_ablage_und_punkt(a):
    _, c, _ = a
    assert c.get("/api/sicherung/share/ablagen/gibtesnicht0000/punkte").status_code == 404
    assert c.get("/api/sicherung/share/ablagen/..%2F..%2Fetc/punkte").status_code == 404
