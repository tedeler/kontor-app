"""Browser-Rauchtest Feature `sperre-dicht` (D-351): Mit Sperr-PIN ist ohne Bestätigung des Servers nichts zu sehen.
Rückkehr ohne Netz: verdeckt statt aufgedeckt; ohne Netz über die Frist: Sperrseite; Neustart: verdeckt vom ersten
Zeichnen an. Handybreite. Server- und Browseruhr werden verstellt (keine Wartezeit). Synthetische Werte."""

from __future__ import annotations

import time

import pytest

from .test_browser import HANDY, bereit, browser, seite, server, tid  # noqa: F401 (Fixture)
from .test_browser_geraete_pin import PASSWORT, SICHTBARKEIT, ZURUECK

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect

APP_UNSICHTBAR = """() => {
  const app = document.querySelector("[data-testid=app]");
  return app.inert === true && getComputedStyle(app).visibility === "hidden";
}"""

# Zustand im Augenblick des Einlesens, bevor ein Modul der Anwendung läuft
ERSTES_BILD = """document.addEventListener("readystatechange", () => {
  if (document.readyState !== "interactive" || window.__erstesBild) return;
  const app = document.querySelector("[data-testid=app]");
  window.__erstesBild = { geraet: document.documentElement.dataset.geraet || null,
    sichtbar: app ? getComputedStyle(app).visibility : null };
});"""


def pin_tippen(page, pin):
    for z in pin:
        tid(page, f"geraet-sperre-taste-{z}").click()


def test_ohne_server_bleibt_kontor_verdeckt(tmp_path, browser, monkeypatch):  # noqa: F811
    from kontor import geraetesperre
    from kontor.anmeldung import passwort_setzen

    uhr = {"t": time.time()}
    monkeypatch.setattr(geraetesperre, "jetzt", lambda: uhr["t"])
    with server(tmp_path, anmeldung=True) as (url, config), seite(browser, url, **HANDY) as page:
        passwort_setzen(config, PASSWORT)
        page.clock.install()
        page.goto(url + "/einstellungen?bereich=sicherheit")
        tid(page, "anmeldung-passwort").fill(PASSWORT)
        tid(page, "anmeldung-passwort").press("Enter")
        bereit(page, "einstellungen")
        tid(page, "geraete-pin-neu").fill("4711")
        tid(page, "geraete-pin-wiederholen").fill("4711")
        tid(page, "geraete-pin-festlegen").click()
        expect(tid(page, "geraete-pin-status")).to_have_attribute("data-gesetzt", "ja")
        # Merker im Browser: nur „PIN vorhanden“ und Frist, nie die PIN
        assert page.evaluate("() => JSON.parse(localStorage.getItem('kontor.geraet'))") == {"pin": True, "frist": 300}

        # 1. Kurz weg, Rückkehr ohne Netz (Handy entsperrt, WLAN noch nicht da): verdeckt bleiben, nicht aufdecken
        page.evaluate(SICHTBARKEIT, "hidden")
        page.context.set_offline(True)
        assert page.evaluate(ZURUECK) is True
        expect(tid(page, "geraet-abdeckung-hinweis")).to_contain_text("Keine Verbindung")
        expect(tid(page, "geraet-sperre")).to_have_count(0)
        assert page.evaluate(APP_UNSICHTBAR) is True
        page.clock.fast_forward(5000)   # erneute Versuche ohne Netz decken nicht auf
        assert page.evaluate(APP_UNSICHTBAR) is True
        # Netz zurück, Server bestätigt „offen“: Seite wieder da
        page.context.set_offline(False)
        page.clock.fast_forward(5000)
        expect(tid(page, "geraet-abdeckung")).to_have_count(0)
        assert page.evaluate("() => document.querySelector('[data-testid=app]').inert") is False
        assert page.evaluate("() => document.documentElement.dataset.geraet || null") is None

        # 2. Sichtbar, aber ohne Netz länger als die Frist: Sperrseite ohne den Server zu fragen
        page.context.set_offline(True)
        page.clock.fast_forward("05:30")
        expect(tid(page, "geraet-sperre")).to_be_visible()
        assert page.evaluate(APP_UNSICHTBAR) is True
        pin_tippen(page, "4711")
        expect(tid(page, "geraet-sperre-fehler")).to_contain_text("Keine Verbindung")
        expect(tid(page, "geraet-sperre")).to_be_visible()
        page.context.set_offline(False)
        uhr["t"] += 400   # auch der Server hat inzwischen gesperrt
        pin_tippen(page, "4711")
        expect(tid(page, "geraet-sperre")).to_have_count(0)
        bereit(page, "einstellungen")
        assert page.evaluate("() => document.querySelector('[data-testid=app]').inert") is False

        # 3. Neustart: vom ersten Zeichnen an verdeckt, bevor ein Modul läuft oder der Server antwortet
        page.context.add_init_script(ERSTES_BILD)
        # Stylesheet hält an (lädt noch): verdeckt muss auch ohne app.css gelten
        page.route("**/oeffentlich/app.css", lambda route: (time.sleep(1.5), route.continue_()))
        uhr["t"] += 400
        page.reload()
        expect(tid(page, "geraet-sperre")).to_be_visible()
        assert page.evaluate("() => window.__erstesBild") == {"geraet": "verdeckt", "sichtbar": "hidden"}
        pin_tippen(page, "4711")
        expect(tid(page, "geraet-sperre")).to_have_count(0)
        bereit(page, "einstellungen")
        assert page.evaluate("() => getComputedStyle(document.querySelector('[data-testid=app]')).visibility") == "visible"


def test_spaete_antwort_zaehlt_ab_dem_absenden(tmp_path, browser):  # noqa: F811
    """D-374: Eine Antwort, die erst nach einem Zeitsprung (Ruhezustand) ankommt, belegt nur den Stand beim Absenden."""
    with server(tmp_path) as (url, _), seite(browser, url, **HANDY) as page:
        page.clock.install()
        page.goto(url + "/einstellungen")
        bereit(page, "einstellungen")
        angehalten = []
        page.route("**/api/**", lambda route: route.abort())   # die laufenden Abfragen der Seite wären zu Recht frisch
        page.route("**/api/benutzer", lambda route: angehalten.append(route))
        with page.expect_request("**/api/benutzer"):
            gesendet = page.evaluate("""async () => {
              const k = await import("/oeffentlich/app/kern.js");
              const t = Date.now();
              window.__antwort = k.api("GET", "/api/benutzer").then(() => k.serverKontakt.zeit);
              return t;
            }""")
        page.clock.pause_at(gesendet / 1000 + 330)
        kontakt = page.evaluate("async () => (await import('/oeffentlich/app/kern.js')).serverKontakt.zeit")
        while not angehalten:
            page.wait_for_timeout(20)
        angehalten[0].continue_()
        assert page.evaluate("() => window.__antwort") <= max(gesendet + 1000, kontakt)


def test_spaete_bestaetigung_oeffnet_die_sperrseite_nicht(tmp_path, browser):  # noqa: F811
    """D-374: „Nicht gesperrt“ auf eine Anfrage, die länger als die Frist zurückliegt, deckt nichts auf."""
    from kontor.anmeldung import passwort_setzen

    with server(tmp_path, anmeldung=True) as (url, config), seite(browser, url, **HANDY) as page:
        passwort_setzen(config, PASSWORT)
        page.clock.install()
        page.goto(url + "/einstellungen?bereich=sicherheit")
        tid(page, "anmeldung-passwort").fill(PASSWORT)
        tid(page, "anmeldung-passwort").press("Enter")
        bereit(page, "einstellungen")
        for feld in ("geraete-pin-neu", "geraete-pin-wiederholen"):
            tid(page, feld).fill("4711")
        tid(page, "geraete-pin-festlegen").click()
        expect(tid(page, "geraete-pin-status")).to_have_attribute("data-gesetzt", "ja")
        angehalten = []
        page.route("**/api/geraet/vordergrund", lambda route: angehalten.append(route))
        page.evaluate(SICHTBARKEIT, "hidden")
        with page.expect_request("**/api/geraet/vordergrund"):
            page.evaluate(ZURUECK)
        page.clock.fast_forward("05:30")
        expect(tid(page, "geraet-sperre")).to_be_visible()
        while not angehalten:
            page.wait_for_timeout(20)
        with page.expect_response("**/api/geraet/vordergrund"):
            angehalten[0].fulfill(json={"verfuegbar": True, "pin_gesetzt": True, "gesperrt": False, "sperre_nach_sekunden": 300})
        page.evaluate("() => new Promise((r) => requestAnimationFrame(() => r()))")
        expect(tid(page, "geraet-sperre")).to_be_visible()
        assert page.evaluate(APP_UNSICHTBAR) is True
