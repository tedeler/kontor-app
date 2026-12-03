"""Core-Test Feature `entsperren-sitzung` (D-344, geheimnisschutz.md 12): Nach einem Neustart (Update) entsperrt
eine noch gültige Anmeldung den Schutz der Geheimnisse selbst; die gemerkte Bank-PIN steht ohne Eingabe bereit.
Die übrigen Fälle (u. a. „Sperren“ über den Neustart) stehen in `tests/test_entsperren_sitzung_eigen.py`
(Zeitbudget der Core-Tests: scrypt ist teuer)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from kontor import anmeldung
from kontor.app import create_app
from kontor.config import KontorConfig

PW = "ein-langes-testpasswort-1"
H = {"Origin": "http://testserver"}


def _neustart(pfad, alt=None) -> TestClient:
    c = TestClient(create_app(KontorConfig(datenbank=pfad / "k.sqlite3", mock_modus=False, planer_starten=False,
                                           anmeldung=True)))
    if alt is not None:
        c.cookies = alt.cookies   # das Gerät bleibt über das Update angemeldet
    return c


def test_angemeldetes_geraet_braucht_nach_update_keine_pin(tmp_path):
    a = _neustart(tmp_path)
    anmeldung.passwort_setzen(a.app.state.config, PW)
    k = {**H, "X-Kontor-CSRF": a.post("/api/anmeldung", headers=H, json={"passwort": PW}).json()["csrf_token"]}
    assert a.post("/api/geheimnisse/schutz", headers=k, json={"passwort": PW}).status_code == 200
    assert a.put("/api/sync/pin/gemerkt", headers=k, json={"pin": "fiktive-pin-12345"}).status_code == 204

    a = _neustart(tmp_path, a)
    assert a.get("/api/sync/status").json()["pin_vorhanden"] is True
    assert a.get("/api/geheimnisse/schutz").json()["entsperrt"] is True
