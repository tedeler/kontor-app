"""Browsertest Kontoumsätze (D-381): Liste aus Paperless, Konto wählen, Vorschau, Einlesen, Rückgängig. Synthetische Daten."""

from __future__ import annotations

import datetime as dt
import os
import pathlib

import httpx
import pytest

from kontor.plugins.paperless import MockPaperless

from .core.kontoumsaetze_hilfen import DEPOT, GIRO, Umsaetze, beispiel
from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401 (Fixture)


def _bestand(url, config):
    with httpx.Client(base_url=url) as c:
        giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto", "iban": GIRO}).json()["id"]
        kat = c.post("/api/konten", json={"name": "Sparen", "art": "aufwand"}).json()["id"]
        b = c.post("/api/buchungen", json={"datum": "2026-01-02", "verwendungszweck": "Dauerauftrag", "splits": [
            {"konto_id": giro, "betrag": -50000}, {"konto_id": kat, "betrag": 50000}]}).raise_for_status().json()["id"]
        c.put("/api/paperless", json={"url": "http://paperless.example.invalid:8000/", "token": "x", "kontor_url": url}).raise_for_status()
    m = MockPaperless.fuer(config)
    m.anlegen("Smartbroker+ Kontoumsätze 2026 (0001)", beispiel().roh(), "a.csv", typ="text/csv", datum="2026-01-02")
    m.anlegen("Kontoumsätze kaputt", b"a;b\r\n1;2\r\n", "b.csv", typ="text/csv", datum="2025-01-02")
    m.anlegen("Smartbroker+ Kontoumsätze 2025 (0001)", Umsaetze(0).zeile(900, "2025-12-30", 10000).roh(), "c.csv", typ="text/csv", datum="2024-01-02")
    return b


@pytest.mark.parametrize("groesse", [DESKTOP, HANDY], ids=["desktop", "mobil"])
def test_kontoumsaetze_einlesen(tmp_path, browser, groesse):  # noqa: F811
    bilder = pathlib.Path(os.environ.get("KONTOR_TEST_BILDER", tmp_path))
    with server(tmp_path, daten=False, mock_heute=dt.date(2026, 12, 31)) as (url, config), seite(browser, url, **groesse) as page:
        gegen = _bestand(url, config)
        page.goto(url + "/import")
        tid(page, "import-kontoumsaetze").click()
        bereit(page, "kontoumsaetze")
        expect(tid(page, "kontoumsaetze-auszug-1")).to_have_attribute("data-stand", "neu")
        expect(tid(page, "kontoumsaetze-auszug-2")).to_have_attribute("data-stand", "ungueltig")
        expect(tid(page, "kontoumsaetze-wahl-2")).to_be_disabled()
        expect(tid(page, "kontoumsaetze-adressen").locator("fieldset")).to_have_count(1)
        expect(tid(page, "kontoumsaetze-adressen")).to_contain_text(DEPOT)
        tid(page, "kontoumsaetze-name-0").fill("Smartbroker")
        tid(page, "kontoumsaetze-vorschau").click()
        expect(tid(page, "kontoumsaetze-ergebnis")).to_have_attribute("data-trocken", "ja")
        expect(tid(page, "kontoumsaetze-zahl-neu")).to_have_text("4")
        expect(tid(page, "kontoumsaetze-kontostand")).to_have_attribute("data-gleich", "ja")
        # Die Überweisung trägt eine Kategorie von Hand und keine IBAN; nur die Einzahlung nennt das Girokonto
        zeile = tid(page, "kontoumsaetze-pruefen").locator("tbody tr")
        expect(zeile).to_have_count(1)
        expect(zeile).to_have_attribute("data-grund", "kategorie")
        expect(zeile.get_by_role("link")).to_have_attribute("href", f"/buchungen/{gegen}")
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=str(bilder / f"kontoumsaetze-{groesse['viewport']['width']}.png"), full_page=True)
        tid(page, "kontoumsaetze-einlesen").click()
        expect(tid(page, "kontoumsaetze-ergebnis")).to_have_attribute("data-trocken", "nein")
        expect(tid(page, "kontoumsaetze-auszug-1")).to_have_attribute("data-stand", "eingelesen")
        page.get_by_role("link", name="Zu „Smartbroker“").click()
        bereit(page, "konto")
        expect(tid(page, "buchungsliste-anzahl")).to_have_attribute("data-anzahl", "4")
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        tid(page, "kontoumsaetze-oeffnen").click()
        expect(tid(page, "seite-kontoumsaetze")).to_be_visible()
        page.keyboard.press("Control+z")
        expect(tid(page, "kontoumsaetze-auszug-1")).to_have_attribute("data-stand", "neu")
