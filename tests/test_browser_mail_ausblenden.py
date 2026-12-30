"""Browsertests zum Ausblenden der Mail-Funktionen ohne Postfach (D-369): Wer keine Mails abruft, sieht sie nirgends;
mit dem ersten Postfach sind sie ohne Neuladen wieder da."""

from __future__ import annotations

import httpx
import pytest

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401
from .test_browser_dokumente import _oeffnen

ADRESSE = "haushalt.eins@example.invalid"


@pytest.fixture
def welt(tmp_path):
    with server(tmp_path) as (url, _), httpx.Client(base_url=url, trust_env=False, timeout=60) as c:
        giro = next(k["id"] for k in c.get("/api/konten").json() if k["name"] == "Giro")
        b = next(b["id"] for b in c.get(f"/api/buchungen?konto_id={giro}&pro_seite=100").json()["eintraege"]
                 if b["verwendungszweck"] == "Einkauf 3")
        yield url, c, giro, b


def _anlegen(c) -> int:
    r = c.post("/api/mail/postfaecher", json={"adresse": ADRESSE})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _palette(page) -> list[str]:
    page.keyboard.press("Control+k")
    expect(tid(page, "befehlspalette")).to_be_visible()
    ids = tid(page, "befehlspalette-liste").locator('[role="option"]').evaluate_all("els => els.map(e => e.dataset.testid)")
    page.keyboard.press("Escape")
    return ids


def _kontextmenue(page, b) -> list[str]:
    tid(page, f"buchung-{b}").click(button="right")
    ids = tid(page, "kontextmenue").locator('[role="menuitem"]').evaluate_all("els => els.map(e => e.dataset.testid)")
    page.keyboard.press("Escape")
    return ids


@pytest.mark.parametrize("postfach", [False, True])
def test_mail_ueberall_nur_mit_postfach(welt, browser, postfach):  # noqa: F811
    url, c, giro, b = welt
    if postfach:
        _anlegen(c)
    with seite(browser, url, **DESKTOP) as page:
        _oeffnen(page, url, giro, b)
        # Bezugspunkte zuerst: Was nicht von Mails lebt, bleibt in beiden Fällen
        expect(tid(page, "navlink-erwartet")).to_be_visible()
        expect(tid(page, "dokument-anhaengen")).to_be_visible()
        expect(tid(page, "dokument-paperless")).to_be_visible()
        expect(tid(page, "navlink-mail")).to_be_visible(visible=postfach)
        expect(tid(page, "dokument-mail")).to_have_count(int(postfach))
        palette, menue = _palette(page), _kontextmenue(page, b)
        assert any("gehe-erwartet" in x for x in palette) and any("gehe-mail" in x for x in palette) is postfach
        assert "km-dokument-anhaengen" in menue and ("km-dokument-mail" in menue) is postfach
        # Tastenkürzel ⇧M: Auswahl bzw. ein Hinweis, nie ein leeres Fenster
        page.keyboard.press("Shift+M")
        if postfach:
            expect(tid(page, "mail-auswahl-dialog")).to_be_visible()
        else:
            expect(tid(page, "meldung").last).to_contain_text("Kein Postfach eingerichtet")
            expect(tid(page, "mail-auswahl-dialog")).to_have_count(0)


def test_erscheint_und_verschwindet_mit_dem_postfach(welt, browser):  # noqa: F811
    """Anlegen, Löschen und Rückgängig wirken sofort auf die Navigation, ohne die Seite neu zu laden."""
    url, c, _, _ = welt
    with seite(browser, url, **DESKTOP) as page:
        page.goto(url + "/einstellungen?bereich=mail")
        bereit(page, "einstellungen")
        page.evaluate("window.__geladen = 1")
        link = tid(page, "navlink-mail")
        expect(link).to_be_hidden()
        tid(page, "postfach-neu-adresse").fill(ADRESSE)
        tid(page, "postfach-neu-anlegen").click()
        expect(link).to_be_visible()
        pid = c.get("/api/mail/postfaecher").json()[0]["id"]
        page.locator(f'a[href="/mail/postfaecher/{pid}"]').first.click()
        tid(page, "postfach-loeschen").click()
        tid(page, "bestaetigen-ja").click()
        expect(link).to_be_hidden()
        page.keyboard.press("Control+z")
        expect(link).to_be_visible()
        assert page.evaluate("window.__geladen") == 1


def test_adresse_bleibt_erreichbar_und_erklaert_sich(welt, browser):  # noqa: F811
    """Ein altes Lesezeichen auf /mail führt nicht ins Leere, sondern zeigt den Weg zu den Einstellungen."""
    url, _, _, _ = welt
    with seite(browser, url, **HANDY) as page:
        page.goto(url + "/mail")
        bereit(page, "mail")
        expect(tid(page, "mail-leer")).to_contain_text("Kein Postfach eingerichtet")
        tid(page, "menue-knopf").click()
        expect(tid(page, "navlink-erwartet")).to_be_visible()
        expect(tid(page, "navlink-mail")).to_be_hidden()
        page.keyboard.press("Escape")
        tid(page, "mail-leer").get_by_role("link", name="Postfach einrichten").tap()
        bereit(page, "einstellungen")
        assert page.url.endswith("/einstellungen?bereich=mail")
