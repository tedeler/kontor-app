"""Browsertest der Berichte mit statistischen Verfahren (D-340): Trends, Prognose, Muster, Preise laden und zeichnen,
Wahl einer Kategorie und der Schwelle landen in der Adresse, auf dem Handy kein waagerechtes Rollen."""

from __future__ import annotations

import datetime as dt

import httpx

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401

DIAGRAMME = {"trends": ("mb-trend-verlauf",), "prognose": ("mb-prognose-faecher", "mb-prognose-jahr"),
             "muster": ("mb-muster-konsum", "mb-muster-sparquote", "mb-muster-zahltag", "mb-muster-lorenz"),
             "preise": ("mb-preise-index", "mb-preise-laufzeit")}


def _daten(url):
    """24 Monate (2024-07 … 2026-06) und der halbe Juli 2026: Gehalt, Miete mit Sprung, steigende Lebensmittel, Abo."""
    c = httpx.Client(base_url=url)

    def konto(name, art):
        return c.post("/api/konten", json={"name": name, "art": art}).json()["id"]

    giro = konto("Giro", "girokonto")
    miete, essen, abo, lohn = (konto("Miete", "aufwand"), konto("Lebensmittel", "aufwand"), konto("Abos", "aufwand"),
                               konto("Lohn", "ertrag"))
    kategorien = {"miete": miete, "essen": essen}

    def buchen(art, datum, betrag, name, kategorie):
        r = c.post("/api/buchungen/erfassen", json={"art": art, "datum": datum, "konto_id": giro, "betrag": betrag,
                                                     "empfaenger_name": name, "kategorie_id": kategorie})
        assert r.status_code == 201, r.text

    for i in range(25):
        j, m = 2024 + (6 + i) // 12, (6 + i) % 12 + 1
        buchen("einnahme", f"{j}-{m:02d}-01", 300_000, "Arbeitgeber (fiktiv)", lohn)
        buchen("ausgabe", f"{j}-{m:02d}-03", 80_000 if i < 12 else 95_000, "Vermieter (fiktiv)", miete)
        buchen("ausgabe", f"{j}-{m:02d}-05", 15_000 + 500 * i, f"Markt {i % 3} (fiktiv)", essen)
        buchen("ausgabe", f"{j}-{m:02d}-15", 1_299 if (j, m) < (2026, 1) else 1_399, "Streaming (fiktiv)", abo)
    return kategorien


def test_statistik_berichte(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False, mock_heute=dt.date(2026, 7, 15)) as (url, _), seite(browser, url, **DESKTOP) as page:
        kat = _daten(url)
        fehler = []
        page.on("pageerror", lambda e: fehler.append(str(e)))
        for name, diagramme in DIAGRAMME.items():
            page.goto(f"{url}/berichte?art={name}")
            bereit(page, "berichte")
            expect(tid(page, "mb-kacheln").first).to_be_visible()
            for d in diagramme:
                expect(tid(page, d)).to_have_attribute("data-gezeichnet", "ja")
        # Trends: Klick auf eine Kategorie zeigt ihren Verlauf
        page.goto(f"{url}/berichte?art=trends")
        bereit(page, "berichte")
        tid(page, f"mb-trend-{kat['miete']}").click()
        bereit(page, "berichte")
        assert f"kategorie={kat['miete']}" in page.url
        expect(tid(page, "mb-trend-detail").locator("h2, h3").first).to_contain_text("Miete")
        expect(tid(page, "mb-trend-brueche")).to_contain_text("Juli 2025")
        tid(page, "mb-trend-alle").click()
        bereit(page, "berichte")
        assert "kategorie=" not in page.url
        # Prognose: Schwelle in Euro
        page.goto(f"{url}/berichte?art=prognose")
        bereit(page, "berichte")
        tid(page, "mb-schwelle").fill("1.000")
        tid(page, "mb-schwelle").press("Enter")
        bereit(page, "berichte")
        assert "schwelle=100000" in page.url
        expect(tid(page, "mb-kachel-risiko")).to_contain_text("1.000,00 €")
        assert not fehler, fehler


def test_statistik_handy(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False, mock_heute=dt.date(2026, 7, 15)) as (url, _), seite(browser, url, **HANDY) as page:
        _daten(url)
        for name in DIAGRAMME:
            page.goto(f"{url}/berichte?art={name}")
            bereit(page, "berichte")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), name
            ueber = page.evaluate(
                "[...document.querySelectorAll('.mb-karte')].filter(el => el.scrollWidth > el.clientWidth + 1)"
                ".map(el => el.dataset.testid)")
            assert not ueber, f"{name}: {ueber} läuft über"
