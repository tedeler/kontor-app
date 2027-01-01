"""Browsertest zur Abstimmung mit Differenz (D-376): erst die Differenz, dann auf Wunsch ausbuchen und abstimmen."""

from __future__ import annotations

import httpx
import pytest

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401 (Fixture)


@pytest.mark.parametrize("groesse", [DESKTOP, HANDY], ids=["desktop", "mobil"])
def test_differenz_ausbuchen(tmp_path, browser, groesse):  # noqa: F811
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **groesse) as page:
        with httpx.Client(base_url=url) as c:
            k = c.post("/api/konten", json={"name": "PayPal", "art": "girokonto"}).json()["id"]
            page.goto(url + "/konten")
            bereit(page, "konten")
            tid(page, f"kontenbaum-abstimmen-{k}").click()
            tid(page, "abstimmung-stichtag").fill("2026-12-31")
            tid(page, "abstimmung-saldo").fill("76")
            expect(tid(page, "abstimmung-ausgleich")).to_be_hidden()
            tid(page, "abstimmung-speichern").click()
            expect(tid(page, "dialog-fehler")).to_contain_text("Differenz 76,00")
            expect(tid(page, "abstimmung-ausgleichen")).to_be_visible()
            tid(page, "abstimmung-dialog").screenshot(path=str(tmp_path / "dialog.png"))
            tid(page, "abstimmung-saldo").fill("77")   # geänderte Angaben: erst wieder die Differenz zeigen
            expect(tid(page, "abstimmung-ausgleich")).to_be_hidden()
            tid(page, "abstimmung-pruefen").click()
            tid(page, "abstimmung-ausgleichen").click()
            expect(tid(page, "abstimmung-dialog")).to_be_hidden()
            (a,) = c.get("/api/abstimmungen").json()
            assert (a["konto_id"], a["saldo"]) == (k, 7700)
