"""Entwicklungstests für das Feature „verkettung“ (D-377): Ketten zusammengehöriger Buchungen im Kontoblatt – Klammer und Rest,
Verketten und Lösen mit Taste und Menü, Kettensymbol mit Sprung bei anderer Sortierung, Filter „Ohne Partner“, Handy.
Playwright mit Chrome headless gegen einen echten Server im Mock-Modus (synthetische Daten).
"""

from __future__ import annotations

import os

import httpx

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401
from .test_browser_optik import _lang_druecken

BILDER = os.environ.get("KONTOR_TEST_BILDER")   # gesetzt: Bildschirmfotos zur Sichtprüfung dorthin
ZEILEN = ((1, -5_000, "Buchladen KT"), (3, -12_990, "Schuhhaus KT"), (5, 5_000, "Einzug"), (8, 10_000, "Einzug"),
          (9, -1_500, "Blumen KT"), (11, 1_500, "Einzug"))


def _welt(url, verkettet=()):
    with httpx.Client(trust_env=False) as c:
        giro = c.post(url + "/api/konten", json={"name": "Zahldienst KT", "art": "girokonto"}).json()["id"]
        zweit = c.post(url + "/api/konten", json={"name": "Bank KT", "art": "girokonto"}).json()["id"]
        kat = c.post(url + "/api/konten", json={"name": "Einkauf KT", "art": "aufwand"}).json()["id"]
        emp = {n: c.post(url + "/api/empfaenger", json={"name": n}).json()["id"] for n in {z[2] for z in ZEILEN}}
        ids = []
        for tag, betrag, name in ZEILEN:
            r = c.post(url + "/api/buchungen", json={
                "datum": f"2026-12-{tag:02d}", "verwendungszweck": f"{name} am {tag}.", "empfaenger_id": emp[name], "status": "bestaetigt",
                "splits": [{"konto_id": giro, "betrag": betrag}, {"konto_id": zweit if betrag > 0 else kat, "betrag": -betrag}]})
            assert r.status_code == 201, r.text
            ids.append(r.json()["id"])
        for paar in verkettet:
            r = c.post(url + "/api/buchungen/mehrfach/verketten", json={"buchung_ids": [ids[i] for i in paar]})
            assert r.status_code == 200, r.text
    return giro, zweit, ids


def _folge(page):
    return page.locator(".buchungsliste .zeile").evaluate_all("zs => zs.map(z => Number(z.dataset.id))")


def _foto(page, name):
    if BILDER:
        page.screenshot(path=os.path.join(BILDER, name))


def _datum(page, b, **mehr):
    tid(page, f"buchung-{b}").locator('[data-feld="datum"]').click(**mehr)


def _fertig(page):
    expect(tid(page, "seite-konto")).to_have_attribute("data-ausstehend", "0")


def test_verketten_und_loesen_mit_der_tastatur(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        giro, _zweit, (b1, b2, b3, b4, b5, b6) = _welt(url)
        page.goto(f"{url}/konten/{giro}")
        bereit(page, "konto")
        assert _folge(page) == [b6, b5, b4, b3, b2, b1]
        expect(tid(page, "filter-ohne-partner")).to_be_hidden()
        _datum(page, b1)
        page.keyboard.press("y")   # eine allein geht nicht
        expect(page.get_by_text("Dafür mindestens zwei Buchungen markieren.")).to_be_visible()
        _datum(page, b3, modifiers=["Control"])
        page.keyboard.press("y")
        # die Zahlung vom 1. rückt direkt unter ihren Einzug vom 5.
        expect(tid(page, f"kette-marke-{b3}")).to_have_text("ausgeglichen")
        _fertig(page)
        assert _folge(page) == [b6, b5, b4, b3, b1, b2]
        expect(page.locator(".kette-klammer")).to_have_count(2)
        # mit Rest, über das Kontextmenü
        _datum(page, b2)
        _datum(page, b4, modifiers=["Control"])
        tid(page, f"buchung-{b4}").click(button="right")
        tid(page, "km-verketten").click()
        expect(tid(page, f"kette-marke-{b4}")).to_contain_text("29,90")
        _fertig(page)
        assert _folge(page) == [b6, b5, b4, b2, b3, b1]
        # Partner leuchten mit, der Klick auf den Rest wählt beide
        _datum(page, b2)
        expect(tid(page, f"buchung-{b4}")).to_have_attribute("data-kette-partner", "")
        _foto(page, "kette-desktop.png")
        tid(page, f"kette-marke-{b4}").click()
        expect(tid(page, f"buchung-{b2}")).to_have_attribute("aria-selected", "true")
        # Filter „Ohne Partner“
        tid(page, "filter-ohne-partner").click()
        expect(page.locator(".buchungsliste .zeile")).to_have_count(2)
        expect(tid(page, "filter-ohne-partner")).to_have_attribute("aria-pressed", "true")
        tid(page, "filter-ohne-partner").click()
        expect(page.locator(".buchungsliste .zeile")).to_have_count(6)
        # lösen
        _datum(page, b4)
        page.keyboard.press("Shift+Y")
        expect(tid(page, f"kette-marke-{b4}")).to_have_count(0)
        _fertig(page)
        assert _folge(page) == [b6, b5, b4, b3, b1, b2]


def test_symbol_springt_zum_partner(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        giro, zweit, (b1, b2, b3, b4, b5, b6) = _welt(url, verkettet=[(0, 2), (1, 3), (4, 5)])
        page.goto(f"{url}/konten/{giro}?sortierung=betrag")
        bereit(page, "konto")
        expect(page.locator(".kette-klammer")).to_have_count(2)   # -15 und 15 stehen auch nach Betrag beieinander
        marke = tid(page, f"kette-marke-{b1}")
        expect(marke).to_have_attribute("data-fehlen", "1")
        _foto(page, "kette-sortiert.png")
        marke.click()
        expect(tid(page, f"buchung-{b3}")).to_have_attribute("aria-selected", "true")
        # Einzelheiten nennen den Partner; von dort geht es zurück
        expect(tid(page, "dk-kette-rest")).to_have_text("ausgeglichen")
        tid(page, f"kette-partner-{b1}").click()
        expect(tid(page, f"buchung-{b1}")).to_have_attribute("aria-selected", "true")
        # im Blatt des anderen Kontos führt das Symbol zur Zahlung
        page.goto(f"{url}/konten/{zweit}")
        bereit(page, "konto")
        tid(page, f"kette-marke-{b3}").click()
        page.wait_for_url(f"**/konten/{giro}*")
        expect(tid(page, f"buchung-{b1}")).to_have_attribute("aria-selected", "true")


def test_handy(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **HANDY) as page:
        giro, _zweit, (b1, b2, b3, b4, b5, b6) = _welt(url, verkettet=[(0, 2), (1, 3)])
        page.goto(f"{url}/konten/{giro}")
        bereit(page, "konto")
        expect(tid(page, f"kette-marke-{b3}")).to_have_text("ausgeglichen")
        expect(page.locator(".kette-klammer")).to_have_count(4)
        _foto(page, "kette-handy.png")
        _lang_druecken(page, tid(page, f"buchung-{b5}"))
        tid(page, "km-auswahl").click()
        tid(page, f"buchung-{b6}").click()
        _foto(page, "kette-handy-auswahl.png")
        tid(page, "mehrfach-mehr").click()
        tid(page, "km-verketten").click()
        expect(tid(page, f"kette-marke-{b6}")).to_have_text("ausgeglichen")
