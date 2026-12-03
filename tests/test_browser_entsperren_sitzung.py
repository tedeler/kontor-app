"""Browser-Rauchtest Feature `entsperren-sitzung` (D-344, geheimnisschutz.md 12): Nach einem Neustart (Update)
ruft ein angemeldet gebliebenes Gerät ohne PIN-Eingabe ab; ist Kontor ausdrücklich gesperrt und die PIN gemerkt,
fragt der Abruf nach dem Entsperren statt nach der PIN. Synthetische Werte."""

from __future__ import annotations

import json
import pathlib
import shutil

import pytest

from .test_browser import (  # noqa: F401 (Fixture)
    HANDY,
    bereit,
    browser,
    seite,
    server,
    tid,
)

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect
PASSWORT = "Synthetisch-Haushalt-2026"
MOCK = pathlib.Path(__file__).resolve().parents[1] / "gesamt-tests" / "fixtures" / "mock" / "sync_daten_pin.json"


def _mit_cookie(page, url, token):
    page.context.add_cookies([{"name": "kontor_sitzung", "value": token, "url": url}])
    page.goto(url + "/")
    bereit(page, "uebersicht")


def test_neustart_ohne_pin_und_gesperrt_mit_entsperren(tmp_path, browser):  # noqa: F811
    from kontor.anmeldung import passwort_setzen

    daten = tmp_path / "mock.json"
    shutil.copy(MOCK, daten)
    pin = json.loads(daten.read_text(encoding="utf-8"))["bank"]["pin"]
    kw = {"anmeldung": True, "mock_daten": daten}
    # Einrichten: anmelden, Schutz ein, PIN merken
    with server(tmp_path, **kw) as (url, config), seite(browser, url, **HANDY) as page:
        passwort_setzen(config, PASSWORT)
        page.goto(url + "/")
        tid(page, "anmeldung-passwort").fill(PASSWORT)
        tid(page, "anmeldung-passwort").press("Enter")
        bereit(page, "uebersicht")
        csrf = page.request.get(url + "/api/anmeldung").json()["csrf_token"]
        k = {"X-Kontor-CSRF": csrf, "Origin": url}
        assert page.request.post(url + "/api/geheimnisse/schutz", headers=k, data={"passwort": PASSWORT}).ok
        assert page.request.put(url + "/api/sync/pin/gemerkt", headers=k, data={"pin": pin}).status == 204
        token = next(c["value"] for c in page.context.cookies() if c["name"] == "kontor_sitzung")
    # Update = Neustart; das Handy ist noch angemeldet: Abruf ohne PIN-Dialog
    with server(tmp_path, daten=False, **kw) as (url, _), seite(browser, url, **HANDY) as page:
        _mit_cookie(page, url, token)
        tid(page, "sync-starten").click()
        expect(page.get_by_text("Synchronisation erfolgreich")).to_be_visible()
        expect(tid(page, "pin-dialog")).to_have_count(0)
        expect(tid(page, "entsperren-dialog")).to_have_count(0)
        csrf = page.request.get(url + "/api/anmeldung").json()["csrf_token"]
        assert page.request.post(url + "/api/geheimnisse/sperren",
                                 headers={"X-Kontor-CSRF": csrf, "Origin": url}).json()["gesperrt"] is True
    # Ausdrücklich gesperrt und neu gestartet: Entsperren statt PIN, danach Abruf
    with server(tmp_path, daten=False, **kw) as (url, _), seite(browser, url, **HANDY) as page:
        _mit_cookie(page, url, token)
        expect(tid(page, "sperr-leiste")).to_be_visible()
        tid(page, "sync-starten").click()
        expect(tid(page, "entsperren-dialog")).to_be_visible()
        expect(tid(page, "pin-dialog")).to_have_count(0)
        tid(page, "entsperren-passwort").fill(PASSWORT)
        tid(page, "entsperren-passwort").press("Enter")
        expect(page.get_by_text("Synchronisation erfolgreich")).to_be_visible()
        expect(tid(page, "pin-dialog")).to_have_count(0)
