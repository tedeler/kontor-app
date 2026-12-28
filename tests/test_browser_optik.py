"""Browsertests Feature ``optik`` (D-362): Startseite mit Vermögen, Monat und nächsten Zahlungen; Symbole."""

from __future__ import annotations

import json
import urllib.request

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401
from .test_browser_befund_korrekturen import _demo


def _get(adresse: str):
    with urllib.request.urlopen(adresse, timeout=30) as r:
        return json.load(r)


def test_startseite_zeigt_vermoegen_monat_und_naechste_zahlungen(tmp_path, browser):  # noqa: F811
    with _demo(tmp_path) as url:
        soll = _get(url + "/api/kontenuebersicht")
        monat = _get(url + "/api/kategorien/uebersicht?zeitraum=monat")["summen"]
        offen = next(k for k in soll["konten"] if k["name"] == "Unkategorisiert")
        for geraet in (DESKTOP, HANDY):
            with seite(browser, url, person="Anna", **geraet) as page:
                page.goto(url + "/")
                bereit(page, "uebersicht")
                stand = tid(page, "start-vermoegen")
                expect(stand).to_have_attribute("data-geladen", "ja")
                expect(tid(page, "start-netto")).to_have_attribute("data-betrag", str(soll["summe_bestand"]))
                expect(stand.locator("svg[role=img]")).to_have_attribute("aria-label", "Vermögen abzüglich Schulden, Januar 2025 bis Dezember 2026")
                expect(tid(page, "start-einnahmen")).to_have_attribute("data-betrag", str(monat["einnahmen"]))
                expect(tid(page, "start-ausgaben")).to_have_attribute("data-betrag", str(monat["ausgaben"]))
                expect(tid(page, "start-naechste").locator("li")).to_have_count(5)
                expect(tid(page, "start-offen")).to_contain_text(str(offen["anzahl_buchungen"]))
                expect(tid(page, "start-offen")).to_have_attribute("href", f"/konten/{offen['konto_id']}")
                # nichts läuft seitlich über
                assert page.evaluate("() => { const e = document.querySelector('#hauptbereich'); return e.scrollWidth - e.clientWidth; }") <= 1
                # jeder Eintrag der Navigation trägt ein Symbol, das Vorleser übergehen
                links = page.locator("#navigation a:not(.zweig-link)")
                assert links.count() == links.locator('.sym[aria-hidden="true"]').count() >= 16
        with seite(browser, url, person="Anna", **DESKTOP) as page:
            page.goto(url + "/")
            bereit(page, "uebersicht")
            tid(page, "start-vermoegen").get_by_role("link").click()
            bereit(page, "berichte")
            assert page.url.endswith("/berichte?art=vermoegen")


def test_startseite_ohne_buchungen_bleibt_schlicht(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        page.goto(url + "/")
        bereit(page, "uebersicht")
        expect(tid(page, "start-leer")).to_contain_text("Konto anlegen")
        for karte in ("start-vermoegen", "start-monat", "start-naechste"):
            expect(tid(page, karte)).to_have_count(0)


def test_kontextmenue_bleibt_in_niedrigen_fenstern_erreichbar(tmp_path, browser):  # noqa: F811
    """D-362: Das lange Menü einer Buchung ragte unter 740 px Höhe unten hinaus und ließ sich nicht scrollen."""
    niedrig = {**DESKTOP, "viewport": {"width": 1200, "height": 560}}
    with server(tmp_path) as (url, _), seite(browser, url, person="Klaus", **niedrig) as page:
        page.goto(url + "/")
        bereit(page, "uebersicht")
        page.locator('[data-testid^="uebersicht-konto-"] [data-feld="name"]', has_text="Giro").click()
        bereit(page, "konto")
        page.locator('[data-testid="buchungsliste"] .zeile').first.click(button="right")
        letzter = page.locator(".kontextmenue .menue-eintrag:visible").last
        letzter.scroll_into_view_if_needed()
        kasten = letzter.bounding_box()
        assert kasten["y"] >= 0 and kasten["y"] + kasten["height"] <= 560
