"""Core-Tests Feature `geraete-pin` (D-345, geraetesperre.md): Sperr-PIN je Gerät.

Neben dem Haushaltspasswort kann jedes Gerät eine vierstellige Sperr-PIN festlegen. War Kontor auf dem Gerät fünf
Minuten im Hintergrund (Handy gesperrt, andere App) oder fünf Minuten ohne Anfrage, sperrt der Server die Sitzung:
Daten gibt es erst nach der PIN. Fünf falsche PINs melden das Gerät ab; „PIN vergessen“ geht mit dem
Haushaltspasswort. Weitere Fälle (falsche PINs, PIN vergessen, Cookie gelöscht, andere Geräte, ohne Anmeldung) in
`tests/test_geraete_pin_eigen.py` (Zeitbudget der Core-Tests)."""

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
