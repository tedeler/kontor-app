"""Entwicklungstests für das Feature „kommentare“ (D-354): Kommentare an Buchungen im Kontoblatt – Marke links vor
dem Verwendungszweck, Fenster über Taste ``c``, Marke, Kontextmenü und Mehrfachauswahl, Einzelheiten, Handy.
Playwright mit Chrome headless gegen einen echten Server im Mock-Modus (synthetische Daten).
"""

from __future__ import annotations

import os
import urllib.parse

import httpx

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401

BILDER = os.environ.get("KONTOR_TEST_BILDER")   # gesetzt: Bildschirmfotos zur Sichtprüfung dorthin


def _welt(url):
    with httpx.Client(trust_env=False) as c:
        giro = c.post(url + "/api/konten", json={"name": "Giro KM", "art": "girokonto"}).json()["id"]
        lm = c.post(url + "/api/konten", json={"name": "Haushalt KM", "art": "aufwand"}).json()["id"]
        markt = c.post(url + "/api/empfaenger", json={"name": "Elektromarkt KM"}).json()["id"]
        ids = []
        for tag, betrag, zweck in ((3, 49_900, "Waschmaschine Bestellnr 4711"), (5, 2_350, "Kabel und Stecker")):
            r = c.post(url + "/api/buchungen", json={
                "datum": f"2026-12-{tag:02d}", "verwendungszweck": zweck, "empfaenger_id": markt,
                "splits": [{"konto_id": giro, "betrag": -betrag}, {"konto_id": lm, "betrag": betrag}]})
            assert r.status_code == 201, r.text
            ids.append(r.json()["id"])
    return giro, ids


def _kommentare(url, bid):
    with httpx.Client(trust_env=False) as c:
        return c.get(f"{url}/api/buchungen/{bid}").json().get("kommentare", [])


def _warte(page, url, bid, soll):
    for _ in range(60):
        if [(k["person"], k["text"]) for k in _kommentare(url, bid)] == soll:
            return
        page.wait_for_timeout(100)
    assert [(k["person"], k["text"]) for k in _kommentare(url, bid)] == soll


def _foto(page, name):
    if BILDER:
        page.screenshot(path=os.path.join(BILDER, name))


def test_kommentieren_im_kontoblatt(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        giro, (b1, b2) = _welt(url)
        page.goto(f"{url}/konten/{giro}")
        bereit(page, "konto")
        expect(tid(page, f"kommentar-marke-{b1}")).to_have_count(0)
        # Taste c auf der fokussierten Buchung
        tid(page, f"buchung-{b1}").locator('[data-feld="datum"]').click()
        page.keyboard.press("c")
        dlg = tid(page, "kommentar-dialog")
        expect(dlg).to_be_visible()
        expect(tid(dlg, "kommentar-text")).to_be_focused()
        expect(tid(dlg, "kommentar-speichern")).to_be_disabled()
        page.keyboard.type("Garantie bis 12/2028, Rechnung im Ordner")
        page.keyboard.press("Control+Enter")
        expect(dlg).to_have_count(0)
        _warte(page, url, b1, [("Torsten", "Garantie bis 12/2028, Rechnung im Ordner")])
        expect(tid(page, "seite-konto")).to_have_attribute("data-ausstehend", "0")
        # Marke links vor dem Verwendungszweck, Text beim Zeigen
        zelle = tid(page, f"buchung-{b1}").locator('[data-feld="verwendungszweck"]')
        marke = tid(page, f"kommentar-marke-{b1}")
        expect(marke).to_be_visible()
        expect(marke).to_have_attribute("title", "Torsten, " + marke.get_attribute("title").split(", ", 1)[1])
        assert "Garantie bis 12/2028" in marke.get_attribute("title")
        expect(zelle.locator(".zelle-text")).to_have_text("Waschmaschine Bestellnr 4711")
        # D-356: genau ein Kommentar – Desktop: Marke mit Text als zweite Zeile unter dem Verwendungszweck
        vorschau = tid(page, f"kommentar-vorschau-{b1}")
        expect(vorschau).to_be_visible()
        expect(vorschau).to_have_text("Garantie bis 12/2028, Rechnung im Ordner")
        text_box = zelle.locator(".zelle-text").bounding_box()
        assert marke.bounding_box()["y"] >= text_box["y"] + text_box["height"] - 1
        expect(tid(page, f"kommentar-marke-{b2}")).to_have_count(0)
        _foto(page, "kommentar-kontoblatt.png")
        # Einzelheiten zeigen den Kommentar
        expect(tid(page, "dk-kommentare")).to_contain_text("Garantie bis 12/2028")
        # Klick auf die Marke öffnet die Kommentare; zweiter Kommentar
        marke.click()
        dlg = tid(page, "kommentar-dialog")
        expect(dlg.locator(".kommentar")).to_have_count(1)
        _foto(page, "kommentar-fenster.png")
        tid(dlg, "kommentar-text").fill("Gerät zurückgeschickt")
        tid(dlg, "kommentar-speichern").click()
        _warte(page, url, b1, [("Torsten", "Garantie bis 12/2028, Rechnung im Ordner"),
                               ("Torsten", "Gerät zurückgeschickt")])
        expect(marke).to_have_attribute("data-anzahl", "2")
        expect(tid(page, f"kommentar-vorschau-{b1}")).to_have_count(0)
        # ab zwei Kommentaren: nur 💬 mit Anzahl links vor dem Verwendungszweck. Erst nach dem Neuladen messen, und beide
        # Stellen in einem Zug: Dazwischen neu gezeichnete Zeilen haben keine Lage.
        expect(tid(page, "seite-konto")).to_have_attribute("data-ausstehend", "0")
        assert zelle.evaluate("""(z) => z.querySelector('[data-testid^="kommentar-marke-"]').getBoundingClientRect().x
                              < z.querySelector(".zelle-text").getBoundingClientRect().x""")
        # Bearbeiten
        erster = _kommentare(url, b1)[0]["id"]
        expect(tid(page, "seite-konto")).to_have_attribute("data-ausstehend", "0")
        tid(page, f"kommentar-marke-{b1}").click()
        dlg = tid(page, "kommentar-dialog")
        tid(dlg, f"kommentar-bearbeiten-{erster}").click()
        tid(dlg, f"kommentar-aendern-text-{erster}").fill("Garantie bis 12/2029")
        tid(dlg, f"kommentar-aendern-speichern-{erster}").click()
        _warte(page, url, b1, [("Torsten", "Garantie bis 12/2029"), ("Torsten", "Gerät zurückgeschickt")])
        # Löschen
        expect(tid(page, "seite-konto")).to_have_attribute("data-ausstehend", "0")
        tid(page, f"kommentar-marke-{b1}").click()
        tid(tid(page, "kommentar-dialog"), f"kommentar-loeschen-{erster}").click()
        _warte(page, url, b1, [("Torsten", "Gerät zurückgeschickt")])
        expect(tid(page, f"kommentar-marke-{b1}")).to_have_attribute("data-anzahl", "1")
        # Mehrere markierte Buchungen über das Kontextmenü
        expect(tid(page, "seite-konto")).to_have_attribute("data-ausstehend", "0")
        tid(page, f"buchung-{b1}").locator('[data-feld="datum"]').click()
        tid(page, f"buchung-{b2}").locator('[data-feld="datum"]').click(modifiers=["Control"])
        tid(page, f"buchung-{b2}").click(button="right")
        tid(page, "km-kommentar").click()
        dlg = tid(page, "kommentar-dialog")
        expect(dlg).to_contain_text("Kommentar an 2 Buchungen")
        tid(dlg, "kommentar-text").fill("Weihnachten")
        tid(dlg, "kommentar-speichern").click()
        _warte(page, url, b2, [("Torsten", "Weihnachten")])
        _warte(page, url, b1, [("Torsten", "Gerät zurückgeschickt"), ("Torsten", "Weihnachten")])
        expect(tid(page, f"kommentar-marke-{b2}")).to_be_visible()
        # Filter nach Kommentar
        page.goto(f"{url}/konten/{giro}?filter=" + urllib.parse.quote('"zurück" in kommentar'))
        bereit(page, "konto")
        expect(tid(page, f"buchung-{b1}")).to_be_visible()
        expect(tid(page, f"buchung-{b2}")).to_have_count(0)


def test_handy_marke_beim_empfaenger(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **HANDY) as page:
        giro, (b1, _b2) = _welt(url)
        with httpx.Client(trust_env=False) as c:
            assert c.post(f"{url}/api/buchungen/{b1}/kommentare",
                          json={"text": "Reklamation läuft", "person": "Tina"}).status_code == 201
        page.goto(f"{url}/konten/{giro}")
        bereit(page, "konto")
        marke = tid(page, f"kommentar-marke-{b1}")
        expect(marke).to_be_visible()
        expect(tid(page, f"buchung-{b1}").locator('[data-feld="empfaenger"]').locator(".kommentar-marke")).to_have_count(1)
        expect(tid(page, f"kommentar-vorschau-{b1}")).to_have_text("Reklamation läuft")   # D-356
        _foto(page, "kommentar-handy.png")
        marke.tap()
        dlg = tid(page, "kommentar-dialog")
        expect(dlg).to_contain_text("Reklamation läuft")
        expect(dlg).to_contain_text("Tina")
