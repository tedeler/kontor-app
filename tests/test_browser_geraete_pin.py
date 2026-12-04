"""Browser-Rauchtest Feature `geraete-pin` (D-345): Sperr-PIN in den Einstellungen festlegen, nach fünf Minuten im
Hintergrund die Sperrseite, falsche und richtige PIN, „PIN vergessen“ mit dem Haushaltspasswort. Handybreite.
Die Uhr der Gerätesperre wird verstellt (keine Wartezeit). Synthetische Werte."""

from __future__ import annotations

import time

import pytest

from .test_browser import HANDY, bereit, browser, seite, server, tid  # noqa: F401 (Fixture)

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect
PASSWORT = "Synthetisch-Haushalt-2026"

SICHTBARKEIT = """(zustand) => {
  Object.defineProperty(document, "visibilityState", { value: zustand, configurable: true });
  document.dispatchEvent(new Event("visibilitychange"));
}"""


def test_sperr_pin_auf_dem_handy(tmp_path, browser, monkeypatch):  # noqa: F811
    from kontor import geraetesperre
    from kontor.anmeldung import passwort_setzen

    uhr = {"t": time.time()}
    monkeypatch.setattr(geraetesperre, "jetzt", lambda: uhr["t"])
    with server(tmp_path, anmeldung=True) as (url, config), seite(browser, url, **HANDY) as page:
        passwort_setzen(config, PASSWORT)
        page.goto(url + "/einstellungen?bereich=sicherheit")
        tid(page, "anmeldung-passwort").fill(PASSWORT)
        tid(page, "anmeldung-passwort").press("Enter")
        bereit(page, "einstellungen")
        expect(tid(page, "geraete-pin-status")).to_have_attribute("data-gesetzt", "nein")
        tid(page, "geraete-pin-neu").fill("1234")
        tid(page, "geraete-pin-wiederholen").fill("1235")
        tid(page, "geraete-pin-festlegen").click()
        expect(page.get_by_text("stimmen nicht überein")).to_be_visible()
        tid(page, "geraete-pin-neu").fill("4711")
        tid(page, "geraete-pin-wiederholen").fill("4711")
        tid(page, "geraete-pin-festlegen").click()
        expect(tid(page, "geraete-pin-status")).to_have_attribute("data-gesetzt", "ja")

        # Handy gesperrt, sechs Minuten später wieder da: Sperrseite deckt alles ab
        page.evaluate(SICHTBARKEIT, "hidden")
        page.wait_for_timeout(200)
        uhr["t"] += 360
        page.evaluate(SICHTBARKEIT, "visible")
        expect(tid(page, "geraet-sperre")).to_be_visible()
        assert page.evaluate("() => document.querySelector('[data-testid=app]').inert") is True
        # Handy: keine Bildschirmtastatur nötig, das eigene Ziffernfeld tippt (D-346)
        # Kein Eingabefeld im Fokus, sonst blendet das Handy die Systemtastatur ein (D-349)
        assert page.evaluate("() => document.activeElement.tagName") == "H1"
        assert page.locator("[data-testid=geraet-sperre-form] input").count() == 0
        for z in "1112":
            tid(page, f"geraet-sperre-taste-{z}").click()
        expect(tid(page, "geraet-sperre-fehler")).to_contain_text("Noch 4 Versuche")
        expect(tid(page, "geraet-sperre-pin")).to_have_attribute("data-laenge", "0")
        for z in "479":
            tid(page, f"geraet-sperre-taste-{z}").click()
        tid(page, "geraet-sperre-loeschen").click()
        for z in "11":
            tid(page, f"geraet-sperre-taste-{z}").click()
        expect(tid(page, "geraet-sperre")).to_have_count(0)
        bereit(page, "einstellungen")

        # Kurz weg (zwei Minuten): keine Sperrseite
        page.evaluate(SICHTBARKEIT, "hidden")
        page.wait_for_timeout(200)
        uhr["t"] += 120
        page.evaluate(SICHTBARKEIT, "visible")
        page.wait_for_timeout(300)
        expect(tid(page, "geraet-sperre")).to_have_count(0)

        # Neu laden nach fünf Minuten ohne Anfrage: Sperrseite vor allem anderen; PIN vergessen
        uhr["t"] += 400
        page.reload()
        expect(tid(page, "geraet-sperre")).to_be_visible()
        tid(page, "geraet-sperre-vergessen").click()
        tid(page, "geraet-sperre-passwort").fill(PASSWORT)
        tid(page, "geraet-sperre-neue-pin").fill("2580")
        tid(page, "geraet-sperre-vergessen-ok").click()
        expect(tid(page, "geraet-sperre")).to_have_count(0)
        bereit(page, "einstellungen")
        uhr["t"] += 400
        page.reload()
        expect(tid(page, "geraet-sperre")).to_be_visible()
        page.keyboard.type("2580")   # echte Tastatur (Rechner) tippt ohne Eingabefeld
        expect(tid(page, "geraet-sperre")).to_have_count(0)
        bereit(page, "einstellungen")
