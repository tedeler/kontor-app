"""Core-Tests Feature ``befund-korrekturen`` (D-361): ``openapi.yaml`` nennt genau die Endpunkte der Anwendung, und die
dort bisher fehlenden Endpunkte antworten in der beschriebenen Form."""

from __future__ import annotations

import pathlib
import re

import pytest
import yaml
from jsonschema import Draft202012Validator

OPENAPI = pathlib.Path(__file__).resolve().parents[2] / "spec" / "api" / "openapi.yaml"
METHODEN = {"get", "post", "put", "patch", "delete"}


@pytest.fixture(scope="module")
def dok() -> dict:
    return yaml.load(OPENAPI.read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


def _ohne_namen(pfad: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", pfad)


def test_openapi_nennt_genau_die_endpunkte_der_anwendung(client, dok):
    spezifiziert = {(m.upper(), _ohne_namen(p)) for p, ops in dok["paths"].items() for m in ops if m in METHODEN}
    vorhanden = {(m, _ohne_namen(r.path)) for r in client.app.routes
                 for m in getattr(r, "methods", None) or () if m != "HEAD" and r.path.startswith("/api/")}
    assert len(vorhanden) > 200
    assert vorhanden - spezifiziert == set(), "fehlt in openapi.yaml"
    assert spezifiziert - vorhanden == set(), "fehlt in der Anwendung"


def _pruefen(dok: dict, methode: str, pfad: str, antwort) -> None:
    beschrieben = dok["paths"][pfad][methode]["responses"][str(antwort.status_code)]
    if "$ref" in beschrieben:
        beschrieben = dok["components"]["responses"][beschrieben["$ref"].split("/")[-1]]
    schema = beschrieben["content"]["application/json"]["schema"]
    fehler = list(Draft202012Validator({**schema, "components": dok["components"]}).iter_errors(antwort.json()))
    assert not fehler, fehler


@pytest.mark.parametrize("pfad, abfrage, status", [
    ("/api/bestand/stand", "", 200), ("/api/update", "", 200), ("/api/mail/abruf/stand", "", 200),
    ("/api/kategorien/uebersicht", "?zeitraum=gesamt", 200), ("/api/kategorien/uebersicht", "?zeitraum=nie", 422),
    ("/api/export/nachweis/angaben", "", 422), ("/api/export/nachweis.pdf", "", 422)])
def test_lesende_endpunkte_wie_beschrieben(mock_client, dok, pfad, abfrage, status):
    r = mock_client.get(pfad + abfrage)
    assert r.status_code == status
    _pruefen(dok, "get", pfad, r)


def test_uebrige_endpunkte_wie_beschrieben(mock_client, dok):
    giro = mock_client.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    spar = mock_client.post("/api/konten", json={"name": "Sparen", "art": "sparkonto"}).json()["id"]
    essen = mock_client.post("/api/konten", json={"name": "Essen", "art": "aufwand"}).json()["id"]
    b = mock_client.post("/api/buchungen", json={"datum": "2024-05-02", "verwendungszweck": "Einkauf", "splits": [
        {"konto_id": giro, "betrag": -500}, {"konto_id": essen, "betrag": 500}]}).json()["id"]

    r = mock_client.get(f"/api/buchungen/{b}/gegenbuchungen?konto_id={spar}")
    assert r.status_code == 200, r.text
    _pruefen(dok, "get", "/api/buchungen/{buchung_id}/gegenbuchungen", r)
    r = mock_client.get(f"/api/buchungen/{b}/gegenbuchungen")
    assert r.status_code == 422
    _pruefen(dok, "get", "/api/buchungen/{buchung_id}/gegenbuchungen", r)

    r = mock_client.get(f"/api/export/nachweis/angaben?konto_id={giro}")
    assert r.status_code == 200
    _pruefen(dok, "get", "/api/export/nachweis/angaben", r)
    r = mock_client.get(f"/api/export/nachweis.pdf?konto_id={giro}&buchung_id={b}")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert "application/pdf" in dok["paths"]["/api/export/nachweis.pdf"]["get"]["responses"]["200"]["content"]

    for pfad, koerper, status in [("/api/update/pruefen", None, 409), ("/api/update/installieren", {"version": "9.99"}, 409),
                                  ("/api/update/installieren", {}, 422)]:
        r = mock_client.post(pfad, json=koerper) if koerper is not None else mock_client.post(pfad)
        assert r.status_code == status
        _pruefen(dok, "post", pfad, r)
    r = mock_client.post("/api/mail/nachrichten/999/inhalt")
    assert r.status_code == 404
    _pruefen(dok, "post", "/api/mail/nachrichten/{nachricht_id}/inhalt", r)
