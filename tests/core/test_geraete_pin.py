"""Core-Tests Feature `geraete-pin` (D-345, geraetesperre.md): Sperr-PIN je Gerät.

Neben dem Haushaltspasswort kann jedes Gerät eine vierstellige Sperr-PIN festlegen. War Kontor auf dem Gerät fünf
Minuten im Hintergrund (Handy gesperrt, andere App) oder fünf Minuten ohne Anfrage, sperrt der Server die Sitzung:
Daten gibt es erst nach der PIN. Fünf falsche PINs melden das Gerät ab; „PIN vergessen“ geht mit dem
Haushaltspasswort. Weitere Fälle in `tests/test_geraete_pin_eigen.py`."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from kontor import anmeldung, geraetesperre
from kontor.app import create_app
from kontor.config import KontorConfig

PW = "ein-langes-testpasswort-1"
H = {"Origin": "http://testserver"}


class Uhr:
    def __init__(self, start: float) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def uhr(monkeypatch):
    import time
    u = Uhr(time.time())
    monkeypatch.setattr(geraetesperre, "jetzt", u)
    return u


def _neu(pfad, anmeldung_an=True) -> TestClient:
    return TestClient(create_app(KontorConfig(datenbank=pfad / "k.sqlite3", mock_modus=True, planer_starten=False,
                                              anmeldung=anmeldung_an)))


def _anmelden(c: TestClient, passwort: str = PW) -> dict:
    r = c.post("/api/anmeldung", headers=H, json={"passwort": passwort})
    assert r.status_code == 200, r.text
    return {**H, "X-Kontor-CSRF": r.json()["csrf_token"]}


@pytest.fixture
def geraet(tmp_path, uhr):
    c = _neu(tmp_path)
    anmeldung.passwort_setzen(c.app.state.config, PW)
    k = _anmelden(c)
    return c, k, uhr


def _code(r) -> str:
    return r.json()["fehler"]["code"]


def test_ohne_pin_bleibt_alles_wie_bisher(geraet):
    c, _, uhr = geraet
    assert c.get("/api/geraet").json() == {"verfuegbar": True, "pin_gesetzt": False, "gesperrt": False,
                                           "versuche_uebrig": 5, "sperre_nach_sekunden": 300}
    uhr.t += 3600
    assert c.get("/api/konten").status_code == 200


def test_pin_festlegen_und_sperre_nach_fuenf_minuten(geraet):
    c, k, uhr = geraet
    for falsch in ("123", "12345", "abcd", "12 4", ""):
        r = c.put("/api/geraet/pin", headers=k, json={"pin": falsch})
        assert r.status_code == 422, falsch
        assert falsch not in r.text or falsch == ""
    r = c.put("/api/geraet/pin", headers=k, json={"pin": "4711"})
    assert r.status_code == 200 and r.json()["pin_gesetzt"] is True and "4711" not in r.text
    assert "kontor_geraet=" in r.headers.get("set-cookie", "")

    uhr.t += 299                                     # knapp unter fünf Minuten: offen
    assert c.get("/api/konten").status_code == 200
    uhr.t += 299                                     # Aktivität zählt neu
    assert c.get("/api/konten").status_code == 200
    uhr.t += 300                                     # fünf Minuten ohne Anfrage: gesperrt
    r = c.get("/api/konten")
    assert r.status_code == 423 and _code(r) == "geraet_gesperrt"
    assert c.post("/api/konten", headers=k, json={"name": "X", "art": "aufwand"}).status_code == 423
    assert c.get("/api/geraet").json()["gesperrt"] is True
    assert c.get("/").status_code == 200             # die Hülle lädt, damit die Sperrseite erscheint

    r = c.post("/api/geraet/entsperren", headers=k, json={"pin": "4711"})
    assert r.status_code == 200 and r.json()["gesperrt"] is False
    assert c.get("/api/konten").status_code == 200


def test_hintergrund_sperrt_auch_wenn_weiter_abgefragt_wird(geraet):
    c, k, uhr = geraet
    c.put("/api/geraet/pin", headers=k, json={"pin": "0815"})
    assert c.post("/api/geraet/hintergrund", headers=k).status_code == 204
    for _ in range(4):                               # gedrosselte Abfragen im Hintergrund halten nicht offen
        uhr.t += 60
        assert c.get("/api/benachrichtigungen").status_code == 200
    uhr.t += 61
    assert c.get("/api/benachrichtigungen").status_code == 423
    # Kurz im Hintergrund: Rückkehr ohne PIN
    c.post("/api/geraet/entsperren", headers=k, json={"pin": "0815"})
    c.post("/api/geraet/hintergrund", headers=k)
    uhr.t += 120
    r = c.post("/api/geraet/vordergrund", headers=k)
    assert r.status_code == 200 and r.json()["gesperrt"] is False
    uhr.t += 240                                     # zählt ab der Rückkehr nicht mehr als Hintergrund
    assert c.get("/api/konten").status_code == 200


def test_fuenf_falsche_pins_melden_ab_und_passwort_hilft(geraet):
    c, k, uhr = geraet
    c.put("/api/geraet/pin", headers=k, json={"pin": "2468"})
    uhr.t += 301
    for rest in (4, 3, 2, 1):
        r = c.post("/api/geraet/entsperren", headers=k, json={"pin": "1111"})
        assert r.status_code == 403 and _code(r) == "pin_falsch"
        assert r.json()["fehler"]["details"]["versuche_uebrig"] == rest
        assert "1111" not in r.text
    r = c.post("/api/geraet/entsperren", headers=k, json={"pin": "1111"})
    assert r.status_code == 401 and _code(r) == "geraet_abgemeldet"
    assert c.get("/api/konten").status_code == 401
    # Neu anmelden mit dem Haushaltspasswort: offen, PIN bleibt eingerichtet
    k = _anmelden(c)
    assert c.get("/api/geraet").json()["gesperrt"] is False
    assert c.get("/api/geraet").json()["pin_gesetzt"] is True
    uhr.t += 301
    assert c.get("/api/konten").status_code == 423
    assert c.post("/api/geraet/entsperren", headers=k, json={"pin": "2468"}).status_code == 200


def test_pin_vergessen_mit_haushaltspasswort(geraet):
    c, k, uhr = geraet
    c.put("/api/geraet/pin", headers=k, json={"pin": "1357"})
    uhr.t += 301
    r = c.post("/api/geraet/pin/vergessen", headers=k, json={"passwort": "falsch-falsch-falsch", "pin": "9999"})
    assert r.status_code == 403 and _code(r) == "anmeldung_fehlgeschlagen"
    assert c.get("/api/konten").status_code == 423
    r = c.post("/api/geraet/pin/vergessen", headers=k, json={"passwort": PW, "pin": "9999"})
    assert r.status_code == 200 and r.json()["gesperrt"] is False
    assert c.get("/api/konten").status_code == 200
    uhr.t += 301
    assert c.post("/api/geraet/entsperren", headers=k, json={"pin": "1357"}).status_code == 403
    assert c.post("/api/geraet/entsperren", headers=k, json={"pin": "9999"}).status_code == 200


def test_geraetecookie_loeschen_umgeht_die_sperre_nicht(geraet):
    c, k, uhr = geraet
    c.put("/api/geraet/pin", headers=k, json={"pin": "4711"})
    c.cookies.delete("kontor_geraet")
    uhr.t += 301
    assert c.get("/api/konten").status_code == 423


def test_andere_geraete_bleiben_unberuehrt_und_pin_entfernen(geraet):
    c, k, uhr = geraet
    c.put("/api/geraet/pin", headers=k, json={"pin": "4711"})
    b = TestClient(c.app)
    kb = _anmelden(b)
    uhr.t += 301
    assert c.get("/api/konten").status_code == 423
    assert b.get("/api/konten").status_code == 200   # zweites Gerät ohne eigene PIN
    assert b.get("/api/geraet").json()["pin_gesetzt"] is False
    c.post("/api/geraet/entsperren", headers=k, json={"pin": "4711"})
    assert c.delete("/api/geraet/pin", headers=k).json()["pin_gesetzt"] is False
    uhr.t += 3600
    assert c.get("/api/konten").status_code == 200
    assert kb


def test_ohne_anmeldung_nicht_verfuegbar(tmp_path):
    c = _neu(tmp_path, anmeldung_an=False)
    assert c.get("/api/geraet").json()["verfuegbar"] is False
    r = c.put("/api/geraet/pin", json={"pin": "4711"})
    assert r.status_code == 409 and _code(r) == "anmeldung_abgeschaltet"
