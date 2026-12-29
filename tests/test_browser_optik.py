"""Browsertests Feature ``optik`` (D-362): Startseite mit Vermögen, Monat und nächsten Zahlungen; Symbole."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401
from .test_browser_befund_korrekturen import _demo


def _get(adresse: str):
    with urllib.request.urlopen(adresse, timeout=30) as r:
        return json.load(r)


def _senden(adresse: str, daten: dict):
    anfrage = urllib.request.Request(adresse, json.dumps(daten).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(anfrage, timeout=30) as r:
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
    with server(tmp_path) as (url, _), seite(browser, url, **niedrig) as page:
        page.goto(url + "/")
        bereit(page, "uebersicht")
        page.locator('[data-testid^="uebersicht-konto-"] [data-feld="name"]', has_text="Giro").click()
        bereit(page, "konto")
        page.locator('[data-testid="buchungsliste"] .zeile').first.click(button="right")
        letzter = page.locator(".kontextmenue .menue-eintrag:visible").last
        letzter.scroll_into_view_if_needed()
        kasten = letzter.bounding_box()
        assert kasten["y"] >= 0 and kasten["y"] + kasten["height"] <= 560


def test_vermoegen_am_handy_als_monatsschritte(tmp_path, browser):  # noqa: F811
    """D-363: Am Handy zeigt die Karte je Monat die Veränderung statt der Linie; Antippen nennt den Betrag."""
    with _demo(tmp_path) as url:
        netto = _get(url + "/api/berichte/vermoegen")["netto"]
        soll = [b - a for a, b in zip(netto, netto[1:])][-12:]
        with seite(browser, url, person="Anna", **HANDY) as page:
            page.goto(url + "/")
            bereit(page, "uebersicht")
            karte = tid(page, "start-vermoegen")
            expect(karte).to_have_attribute("data-geladen", "ja")
            expect(karte.locator("svg[role=img]")).to_be_hidden()
            knoepfe = tid(page, "start-schritte").get_by_role("button")
            expect(knoepfe).to_have_count(12)
            assert [int(k.get_attribute("data-betrag")) for k in knoepfe.all()] == soll
            wert = tid(page, "start-schritt-betrag")
            expect(wert).to_have_attribute("data-betrag", str(soll[-1]))  # zuerst der laufende Monat
            expect(tid(page, "start-schritt-monat")).to_have_text("Dezember 2026 bisher")
            knoepfe.nth(4).tap()
            expect(knoepfe.nth(4)).to_have_attribute("aria-pressed", "true")
            expect(page.locator('[data-testid="start-schritte"] [aria-pressed="true"]')).to_have_count(1)
            expect(wert).to_have_attribute("data-betrag", str(soll[4]))
            expect(tid(page, "start-schritt-monat")).to_have_text("Mai 2026")
            # Gewinne über, Verluste unter der Nulllinie; nichts läuft in die Monatsbuchstaben
            null = tid(page, "start-schritte").locator(".start-schritte-null").bounding_box()["y"]
            for knopf, betrag in zip(knoepfe.all(), soll):
                b, k = knopf.locator(".start-schritt").bounding_box(), knopf.locator(".start-schritt-kurz").bounding_box()
                assert (b["y"] >= null - 1) if betrag < 0 else (b["y"] + b["height"] <= null + 2)
                assert b["y"] + b["height"] <= k["y"] + 1
                assert knopf.bounding_box()["width"] >= 24
            # zwischen den Balken bleibt Luft, und der letzte endet in der Karte
            balken = [k.locator(".start-schritt").bounding_box() for k in knoepfe.all()]
            assert all(b["x"] - (a["x"] + a["width"]) >= 3 for a, b in zip(balken, balken[1:]))
            farben = {k.locator(".start-schritt").evaluate("(e) => getComputedStyle(e).backgroundColor")
                      for k, betrag in zip(knoepfe.all(), soll) if betrag < 0}
            gewinn = knoepfe.nth(0).locator(".start-schritt").evaluate("(e) => getComputedStyle(e).backgroundColor")
            assert farben and gewinn not in farben  # Verluste haben eine eigene Farbe
            rahmen = tid(page, "start-schritte").bounding_box()
            assert balken[-1]["x"] + balken[-1]["width"] <= rahmen["x"] + rahmen["width"]
            karte.get_by_role("link", name="Vermögensbericht").tap()
            bereit(page, "berichte")
            assert page.url.endswith("/berichte?art=vermoegen")
        with seite(browser, url, person="Anna", **DESKTOP) as page:
            page.goto(url + "/")
            bereit(page, "uebersicht")
            expect(tid(page, "start-vermoegen").locator("svg[role=img]")).to_be_visible()
            expect(tid(page, "start-schritte")).to_be_hidden()


def test_verlauf_laesst_sonderposten_aus(tmp_path, browser):  # noqa: F811
    """D-364: Ein markierter Autokauf verändert weder Balken noch Linie; der Stand bleibt echt, ein Hinweis nennt ihn."""
    with _demo(tmp_path) as url:
        vorher = _get(url + "/api/berichte/vermoegen")["netto"]
        konten = {k["name"]: k["konto_id"] for k in _get(url + "/api/kontenuebersicht")["konten"]}
        kauf = _senden(url + "/api/buchungen", {"datum": "2026-08-12", "verwendungszweck": "Autokauf", "splits": [
            {"konto_id": konten["Girokonto"], "betrag": -2_499_000}, {"konto_id": konten["Unkategorisiert"], "betrag": 2_499_000}]})["id"]
        tag = _senden(url + "/api/tags", {"name": "Sonderposten"})["id"]
        _senden(url + "/api/buchungen/mehrfach/tags", {"buchung_ids": [kauf], "hinzufuegen": [tag], "entfernen": []})
        with seite(browser, url, person="Anna", **HANDY) as page:
            page.goto(url + "/")
            bereit(page, "uebersicht")
            expect(tid(page, "start-vermoegen")).to_have_attribute("data-geladen", "ja")
            expect(tid(page, "start-netto")).to_have_attribute("data-betrag", str(vorher[-1] - 2_499_000))
            knoepfe = tid(page, "start-schritte").get_by_role("button")
            assert [int(k.get_attribute("data-betrag")) for k in knoepfe.all()] == [b - a for a, b in zip(vorher, vorher[1:])][-12:]
            hinweis = page.locator('[data-testid="start-ohne-sonderposten"]:visible')
            expect(hinweis).to_have_count(1)
            expect(hinweis).to_contain_text("Ohne 1 Sonderposten")
            expect(hinweis).to_contain_text("24.990,00")
        with seite(browser, url, person="Anna", **DESKTOP) as page:
            page.goto(url + "/")
            bereit(page, "uebersicht")
            figur = tid(page, "start-vermoegen").locator("figure")
            # Die Linie endet beim echten Stand und läuft ohne Sprung darauf zu
            werte = figur.locator("polyline").get_attribute("data-werte").split(",")
            assert [int(w) for w in werte] == [w - 2_499_000 for w in vorher]
            expect(page.locator('[data-testid="start-ohne-sonderposten"]:visible')).to_have_count(1)


def _lang_druecken(page, ort):
    kasten = ort.bounding_box()
    punkt = {"x": kasten["x"] + kasten["width"] / 2, "y": kasten["y"] + kasten["height"] / 2}
    cdp = page.context.new_cdp_session(page)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [punkt]})
    page.wait_for_timeout(800)   # Dauer der Geste
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def test_monat_oeffnet_das_kontoblatt_mit_filter(tmp_path, browser):  # noqa: F811
    """D-366: Langes Drücken auf einen Monat bietet die bewegten Konten an; das Kontoblatt zeigt genau die Buchungen, aus
    denen der Balken besteht."""
    with _demo(tmp_path) as url:
        konten = {k["name"]: k["konto_id"] for k in _get(url + "/api/kontenuebersicht")["konten"]}
        kauf = _senden(url + "/api/buchungen", {"datum": "2026-08-12", "verwendungszweck": "Autokauf", "splits": [
            {"konto_id": konten["Girokonto"], "betrag": -2_499_000}, {"konto_id": konten["Unkategorisiert"], "betrag": 2_499_000}]})["id"]
        tag = _senden(url + "/api/tags", {"name": "Sonderposten"})["id"]
        _senden(url + "/api/buchungen/mehrfach/tags", {"buchung_ids": [kauf], "hinzufuegen": [tag], "entfernen": []})
        with seite(browser, url, person="Anna", **HANDY) as page:
            page.goto(url + "/")
            bereit(page, "uebersicht")
            expect(tid(page, "start-vermoegen")).to_have_attribute("data-geladen", "ja")
            august = tid(page, "start-schritte").get_by_role("button", name="August 2026")
            august.scroll_into_view_if_needed()
            soll = int(august.get_attribute("data-betrag"))
            _lang_druecken(page, august)
            menue = tid(page, "kontextmenue")
            expect(menue).to_be_visible()
            expect(tid(page, "start-schritt-monat")).to_have_text("August 2026")   # der Monat ist auch gewählt
            eintraege = menue.get_by_role("menuitem")
            expect(eintraege.first).to_be_visible()
            texte = eintraege.all_inner_texts()
            assert texte[0] == "Monatsbericht August 2026 öffnen"
            namen = [t.split(",")[0] for t in texte[1:]]
            assert "Girokonto" in namen and all("August 2026" in t for t in texte)
            eintraege.nth(1 + namen.index("Girokonto")).tap()
            bereit(page, "konto")
            adresse = urllib.parse.urlsplit(page.url)
            assert adresse.path == f"/konten/{konten['Girokonto']}"
            ausdruck = urllib.parse.parse_qs(adresse.query)["filter"][0]
            # Die angebotenen Konten ergeben mit diesem Filter zusammen den Balken; der Autokauf ist nicht dabei
            summe, ids = 0, set()
            for name in namen:
                r = _get(url + "/api/buchungen?" + urllib.parse.urlencode({"konto_id": konten[name], "filter": ausdruck, "pro_seite": 500}))
                assert r["gesamt"] == len(r["eintraege"]) > 0
                summe += sum(b["betrag"] for b in r["eintraege"])
                ids |= {b["id"] for b in r["eintraege"]}
            assert summe == soll and kauf not in ids
            # Monatsbericht des Monats; ein schon offener Bericht wechselt auf den zuletzt gewählten
            for name, monat in (("August 2026", "2026-08"), ("März 2026", "2026-03")):
                page.goto(url + "/")
                bereit(page, "uebersicht")
                balken = tid(page, "start-schritte").get_by_role("button", name=name)
                expect(balken).to_be_visible()
                _lang_druecken(page, balken)
                with page.expect_response(lambda r, m=monat: "/api/berichte/monat?" in r.url and f"monat={m}" in r.url):
                    tid(page, "start-monat-bericht").tap()
                bereit(page, "berichte")
                abfrage = urllib.parse.parse_qs(urllib.parse.urlsplit(page.url).query)
                assert (abfrage["art"], abfrage["monat"]) == (["monat"], [monat])
            # Antippen wählt weiter nur aus
            page.goto(url + "/")
            bereit(page, "uebersicht")
            tid(page, "start-schritte").get_by_role("button", name="Mai 2026").tap()
            expect(tid(page, "start-schritt-monat")).to_have_text("Mai 2026")
            expect(tid(page, "kontextmenue")).to_have_count(0)
        with seite(browser, url, person="Anna", **DESKTOP) as page:
            page.goto(url + "/")
            bereit(page, "uebersicht")
            bild = tid(page, "start-vermoegen").locator("svg[role=img]")
            kasten = bild.bounding_box()
            bild.click(button="right", position={"x": kasten["width"] - 2, "y": kasten["height"] / 2})
            expect(tid(page, "start-monat-bericht")).to_have_text("Monatsbericht Dezember 2026 öffnen")
            eintrag = tid(page, "kontextmenue").get_by_role("menuitem", name="Girokonto")
            expect(eintrag).to_contain_text("Dezember 2026")
            eintrag.click()
            bereit(page, "konto")
            assert "2026-12-01 .. heute" in urllib.parse.parse_qs(urllib.parse.urlsplit(page.url).query)["filter"][0]
