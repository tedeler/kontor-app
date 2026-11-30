"""Browsertest zum Feature „geldfluss-bestand“ (D-339): Sparrate als eigener Posten im Geldfluss."""

from __future__ import annotations

import datetime as dt

from .test_browser import DESKTOP, bereit, browser, expect, seite, server, tid  # noqa: F401
from .test_browser_monatsbericht import _daten


def test_sparkonten_eigener_posten(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False, mock_heute=dt.date(2024, 6, 15)) as (url, _), seite(browser, url, **DESKTOP) as page:
        _daten(url)
        page.goto(f"{url}/berichte?art=geldfluss&monat=2024-06")
        bereit(page, "berichte")
        expect(tid(page, "mb-fluss")).to_have_attribute("data-gezeichnet", "ja")
        # Juni: Sparrate 500,00 € aufs Sparbuch, 25,00 € vom Sparbuch bezahlt → 475,00 €
        zeile = tid(page, "mb-fluss-ziele-sparen")
        expect(zeile).to_contain_text("Sparkonten")
        expect(zeile).to_contain_text("Sparbuch 475,00 €")
        expect(tid(page, "mb-fluss-ziele-uebrig")).to_be_visible()
        expect(tid(page, "mb-kachel-saldo")).to_contain_text("davon 475,00 € auf Sparkonten")
        expect(page.locator(".mb-fluss text", has_text="Sparkonten")).to_have_count(1)
