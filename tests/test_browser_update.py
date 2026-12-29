"""Browsertest Feature ``update-automatisch`` (D-365): Eine offene Seite bietet nach einem Update „Neu laden“ an."""

from __future__ import annotations

import json
import urllib.request

from .test_browser import DESKTOP, bereit, browser, expect, seite, server, tid  # noqa: F401


def test_offene_seite_bietet_neu_laden_an(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        with urllib.request.urlopen(url + "/api/update", timeout=30) as r:
            stand = json.load(r)
        with page.expect_response("**/api/update"):   # erst nach der Antwort ist „keine Meldung“ eine Aussage
            page.goto(url + "/")
        bereit(page, "uebersicht")
        page.wait_for_timeout(200)
        expect(tid(page, "meldung-neu-laden")).to_have_count(0)   # gleiche Version: keine Meldung
        antwort = {**stand, "version": "99.99"}
        page.route("**/api/update", lambda r: r.fulfill(json=antwort))
        page.reload()
        knopf = tid(page, "meldung-neu-laden")
        expect(knopf).to_be_visible()
        expect(tid(page, "meldung")).to_contain_text("Kontor wurde auf Version 99.99 aktualisiert.")
        tid(page, "version-knopf").click()   # fragt den Stand noch einmal ab
        expect(tid(page, "ueber-update")).to_be_visible()
        expect(knopf).to_have_count(1)
        expect(knopf).to_be_hidden()   # verdeckt keinen offenen Dialog
        tid(page, "ueber-schliessen").click()
        expect(knopf).to_be_visible()
        page.unroute("**/api/update")
        with page.expect_navigation():
            knopf.click()
        bereit(page, "uebersicht")
        expect(tid(page, "meldung-neu-laden")).to_have_count(0)
