"""Browsertest PayPal-Auszüge (D-372): Anleitung, Liste aus Paperless, Vorschau, Einlesen, Rückgängig. Synthetische Daten."""

from __future__ import annotations

import datetime as dt

import httpx
import pytest

from kontor.plugins.paperless import MockPaperless

from .core.paypal_hilfen import ICH, Auszug
from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401 (Fixture)


def _bestand(url, config):
    with httpx.Client(base_url=url) as c:
        giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
        kat = c.post("/api/konten", json={"name": "Kleidung", "art": "aufwand"}).json()["id"]
        pp = c.post("/api/empfaenger", json={"name": "PayPal Europe"}).json()["id"]
        c.post("/api/buchungen", json={"datum": "2026-03-05", "empfaenger_id": pp, "verwendungszweck": "PP.1234.PP . LADEN, Ihr Einkauf bei LADEN",
                                       "splits": [{"konto_id": giro, "betrag": -4200}, {"konto_id": kat, "betrag": 4200}]}).raise_for_status()
        c.put("/api/paperless", json={"url": "http://paperless.example.invalid:8000/", "token": "x", "kontor_url": url}).raise_for_status()
    m = MockPaperless.fuer(config)
    roh = Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH", artikel=["Hose"]).kauf(20, "2026-03-09", 999, "Buchladen").roh()
    zwei = Auszug(500, "du@example.invalid").zeile(30, "2026-03-04", "T0006", -100, "Kiosk").roh()
    m.anlegen("2026_PayPal_Auszug", roh, "a.csv", "PayPal", typ="text/csv", datum="2026-01-02")
    m.anlegen("PayPal alt", b"a,b\n1,2\n", "b.csv", typ="text/csv", datum="2025-01-02")
    m.anlegen("PayPal von du", zwei, "c.csv", typ="text/csv", datum="2024-01-02")


@pytest.mark.parametrize("groesse", [DESKTOP, HANDY], ids=["desktop", "mobil"])
def test_auszug_einlesen(tmp_path, browser, groesse):  # noqa: F811
    with server(tmp_path, daten=False, mock_heute=dt.date(2026, 12, 31)) as (url, config), seite(browser, url, **groesse) as page:
        page.goto(url + "/paypal")
        bereit(page, "paypal")
        expect(tid(page, "paypal-auszuege")).to_contain_text("Paperless einrichten")
        _bestand(url, config)
        page.goto(url + "/paypal")
        bereit(page, "paypal")
        expect(tid(page, "paypal-anleitung")).to_have_attribute("open", "")
        expect(tid(page, "paypal-auszug-1")).to_have_attribute("data-stand", "neu")
        expect(tid(page, "paypal-auszug-2")).to_have_attribute("data-stand", "ungueltig")
        expect(tid(page, "paypal-wahl-1")).to_be_checked()
        expect(tid(page, "paypal-wahl-2")).to_be_disabled()
        expect(tid(page, "paypal-auszug-1")).to_contain_text(ICH)
        tid(page, "paypal-name-1").fill("PayPal Anna")
        expect(tid(page, "paypal-name-0")).to_have_value("PayPal du")
        tid(page, "paypal-vorschau").click()
        expect(tid(page, "paypal-ergebnis")).to_have_attribute("data-trocken", "ja")
        expect(tid(page, "paypal-zahl-zahlungen")).to_have_text("3")
        expect(tid(page, "paypal-zahl-umbuchungen")).to_have_text("1")
        expect(tid(page, "paypal-offen").locator("tbody tr")).to_have_count(1)
        expect(page.locator('[data-testid="paypal-kontostand"][data-gleich="nein"]')).to_contain_text("genau die fehlenden Bankbuchungen (1)")
        assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
        tid(page, "paypal-ergebnis").screenshot(path=str(tmp_path / "vorschau.png"))
        tid(page, "paypal-einlesen").click()
        expect(tid(page, "paypal-ergebnis")).to_have_attribute("data-trocken", "nein")
        expect(tid(page, "paypal-auszug-1")).to_have_attribute("data-stand", "eingelesen")
        expect(tid(page, "paypal-kontostand")).to_have_count(2)
        expect(page.locator('[data-testid="paypal-kontostand"][data-gleich="ja"]')).to_have_count(1)
        expect(tid(page, "paypal-adressen").locator("fieldset")).to_have_count(0)
        tid(page, "paypal-ergebnis").screenshot(path=str(tmp_path / "ergebnis.png"))
        page.get_by_role("link", name="Zu „PayPal Anna“").click()
        bereit(page, "konto")
        expect(tid(page, "buchungsliste-anzahl")).to_have_attribute("data-anzahl", "3")
        tid(page, "paypal-oeffnen").click()
        expect(tid(page, "seite-paypal")).to_be_visible()
        page.keyboard.press("Control+z")
        expect(tid(page, "paypal-auszug-1")).to_have_attribute("data-stand", "neu")
