"""Entwicklungstests für „tastatur-vollstaendig“ (D-370): Jeder Befehl ist ohne Maus erreichbar."""

from __future__ import annotations

import re

import httpx

from kontor.plugins.paperless import MockPaperless

from .test_browser import DESKTOP, bereit, browser, expect, seite, server, tid  # noqa: F401
from .test_browser_dokumente import seite as seite_mit_pdf
from .test_browser_tabs import _daten, _get
from .test_dokumente_eigen import PDF


def _blatt(page, url, konten, bid):
    """Kontoblatt öffnen und die Buchung nur mit der Tastatur markieren."""
    page.goto(f"{url}/konten/{konten['Giro']}")
    bereit(page, "konto")
    page.keyboard.press("d")
    for _ in range(40):
        if page.evaluate("() => document.activeElement.dataset.id") == str(bid):
            page.keyboard.press("Space")   # Zeile markieren
            if tid(page, f"buchung-{bid}").get_attribute("aria-selected") != "true":
                page.keyboard.press("Space")
            return
        page.keyboard.press("ArrowDown")
    raise AssertionError("Buchung mit der Tastatur nicht erreicht")


def _stand(url):
    konten = {k["name"]: k["id"] for k in _get(url + "/api/konten")}
    zweck = {b["verwendungszweck"]: b["id"] for b in _get(url + "/api/buchungen", konto_id=konten["Giro"], pro_seite=200)["eintraege"]}
    return konten, zweck


def test_aus_paperless_anhaengen_und_ansehen_nur_mit_der_tastatur(tmp_path, browser):  # noqa: F811
    _daten(tmp_path)
    with server(tmp_path, daten=False) as (url, _), seite_mit_pdf(browser, url, **DESKTOP) as page:
        konten, zweck = _stand(url)
        bid = zweck["Einkauf 7"]
        with httpx.Client(trust_env=False) as c:
            c.put(f"{url}/api/paperless", json={"url": "http://paperless.example.invalid", "token": "t", "kontor_url": url})
            c.get(f"{url}/api/paperless/dokumente")   # legt den Mock-Bestand an
        mock = MockPaperless(next(tmp_path.glob("*.paperless-mock")))
        for i in range(3):
            mock.anlegen(f"Rechnung {i}", PDF + str(i).encode(), f"r{i}.pdf")
        ziel = mock.anlegen("Kaufvertrag", PDF + b"x", "v.pdf")
        _blatt(page, url, konten, bid)
        page.keyboard.press("l")
        expect(tid(page, "paperless-suche")).to_be_focused()
        expect(tid(page, "paperless-liste").locator(".paperless-waehlen")).to_have_count(4)
        # Pfeile führen vom Suchfeld durch die Dokumente und zurück
        treffer = page.locator(".paperless-waehlen")
        page.keyboard.press("ArrowDown")
        expect(treffer.nth(0)).to_be_focused()
        page.keyboard.press("ArrowDown")
        expect(treffer.nth(1)).to_be_focused()
        page.keyboard.press("ArrowUp")
        page.keyboard.press("ArrowUp")
        expect(tid(page, "paperless-suche")).to_be_focused()
        # Eingabe wartet auf das Ergebnis der Suche und verknüpft noch nichts
        page.keyboard.type("kaufv")
        page.keyboard.press("Enter")
        expect(tid(page, f"paperless-dokument-{ziel}")).to_be_focused()
        expect(tid(page, "paperless-auswahl-dialog")).to_be_visible()
        page.keyboard.press("Enter")
        expect(tid(page, "paperless-auswahl-dialog")).to_have_count(0)
        expect(tid(page, f"beleg-marke-{bid}")).to_be_visible()
        expect(tid(page, "seite-konto")).to_have_attribute("data-ausstehend", "0")
        page.keyboard.press("i")
        expect(tid(page, "dokument-betrachter")).to_be_visible()


def test_uebrige_befehle_im_kontoblatt(tmp_path, browser):  # noqa: F811
    _daten(tmp_path)
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        konten, zweck = _stand(url)
        bid = zweck["Einkauf 7"]
        _blatt(page, url, konten, bid)
        page.keyboard.press("i")
        expect(tid(page, "meldungen")).to_contain_text("hat keine Dokumente")
        page.keyboard.press("o")
        menue = tid(page, "kontextmenue")
        expect(menue).to_be_visible()
        expect(tid(page, "km-verschieben")).to_have_count(0)
        page.keyboard.press("Escape")
        page.keyboard.press("O")
        expect(tid(page, "km-verschieben")).to_be_visible()
        page.keyboard.press("Escape")
        for taste, dialog in (("K", "verschieben-dialog"), ("r", "erwartung-dialog")):
            page.keyboard.press(taste)
            expect(tid(page, dialog)).to_be_visible()
            page.keyboard.press("Escape")
            expect(tid(page, dialog)).to_have_count(0)
        page.keyboard.press("V")
        expect(tid(page, "seite-konto")).to_have_attribute("data-ausstehend", "0")
        assert _get(f"{url}/api/buchungen/{bid}")["splits"][0]["betrag"] in (700, -700)
        assert next(s["betrag"] for s in _get(f"{url}/api/buchungen/{bid}")["splits"] if s["konto_id"] == konten["Giro"]) == 700
        # Spalten: ausblenden und Breite ändern
        page.keyboard.press("v")
        page.keyboard.press("a")
        expect(tid(page, "km-spalte-tags")).to_be_visible()
        page.keyboard.press("Escape")
        page.keyboard.press("v")
        page.keyboard.press("b")
        trenner = tid(page, "spalte-trenner-datum")
        expect(trenner).to_be_focused()
        vorher = float(trenner.get_attribute("aria-valuenow"))
        page.keyboard.press("ArrowRight")
        assert float(trenner.get_attribute("aria-valuenow")) > vorher
        page.keyboard.press("ArrowDown")
        expect(tid(page, "spalte-trenner-empfaenger")).to_be_focused()
        page.keyboard.press("Escape")
        expect(tid(page, f"buchung-{bid}")).to_be_focused()
        # Filter als Regel: ohne Filter ein Hinweis, mit Filter der Editor
        page.keyboard.press("f")
        page.keyboard.press("r")
        expect(tid(page, "meldungen")).to_contain_text("Erst einen Filter")
        page.keyboard.press("f")
        page.keyboard.press("z")
        expect(tid(page, "filter-ausdruck")).to_have_value(re.compile("vwz"))
        page.keyboard.press("f")
        page.keyboard.press("r")
        expect(tid(page, "regel-dialog")).to_be_visible()


def test_menue_auf_anderen_seiten_und_monat_im_verlauf(tmp_path, browser):  # noqa: F811
    _daten(tmp_path)
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        menue = tid(page, "kontextmenue")
        for pfad, name in (("/konten", "konten"), ("/kategorien", "kategorien")):
            page.goto(url + pfad)
            bereit(page, name)
            page.keyboard.press("o")   # ohne Fokus in der Liste: erst dorthin
            page.keyboard.press("o")
            expect(menue).to_be_visible()
            page.keyboard.press("Escape")
            expect(menue).to_have_count(0)
        page.goto(url + "/")
        regler = page.locator('.start-verlauf [role="slider"]')
        expect(regler).to_be_visible()
        page.keyboard.press("w")
        page.keyboard.press("v")
        expect(regler).to_be_focused()
        letzter = regler.get_attribute("aria-valuetext")
        page.keyboard.press("ArrowLeft")
        monat = regler.get_attribute("aria-valuetext")
        assert monat != letzter
        page.keyboard.press("Enter")
        expect(tid(page, "start-monat-bericht")).to_contain_text(monat.split(":")[0])
        page.keyboard.press("Enter")
        expect(page).to_have_url(re.compile(r"/berichte\?art=monat&monat="))


def test_befehlspalette_kennt_berichte_kopfleiste_und_die_seite(tmp_path, browser):  # noqa: F811
    with server(tmp_path) as (url, _), seite(browser, url, **DESKTOP) as page:
        page.goto(url + "/kategorien")
        bereit(page, "kategorien")

        def befehl(text):
            page.keyboard.press("Control+k")
            expect(tid(page, "befehlspalette-eingabe")).to_be_focused()
            page.keyboard.type(text)
            page.keyboard.press("Enter")
        befehl("Auf dieser Seite: Kategorie anlegen")
        expect(page.locator('[role="dialog"]')).to_have_count(1)
        page.keyboard.press("Escape")
        befehl("Tastaturhilfe")
        expect(tid(page, "tastatur-hilfe")).to_be_visible()
        page.keyboard.press("Escape")
        befehl("Über Kontor")
        expect(tid(page, "ueber-schliessen")).to_be_focused()
        page.keyboard.press("Escape")
        befehl("Benutzer wechseln")
        expect(tid(page, "person-dialog")).to_be_visible()
        page.keyboard.press("Escape")
        befehl("Bericht: Geldfluss")
        expect(page).to_have_url(re.compile("art=geldfluss"))


NUR_MAUS = """() => {
  const F = 'a[href], button, input, select, textarea, summary, label, [tabindex], [role="option"], [role="menuitem"]';
  const zeiger = (el) => getComputedStyle(el).cursor === 'pointer';
  return [...document.querySelectorAll('#hauptbereich *')].filter((el) => el.getClientRects().length && zeiger(el)
    && !zeiger(el.parentElement) && !el.closest(F)).map((el) => el.outerHTML.slice(0, 120));
}"""


def test_nichts_anklickbares_ohne_tastatur(tmp_path, browser):  # noqa: F811
    """Alles mit Zeigefinger-Cursor ist ein Bedienelement, das den Fokus bekommen kann, oder liegt in einem."""
    _daten(tmp_path)
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        konten, _z = _stand(url)
        for pfad in ("/", "/konten", "/kategorien", "/tags", "/erwartet", "/empfaenger", "/regeln", "/protokoll", "/sicherung", "/einstellungen",
                     "/suche?q=Einkauf", f"/konten/{konten['Giro']}", "/berichte", "/berichte?art=monat&monat=2024-01",
                     "/berichte?art=jahr&jahr=2024", "/berichte?art=vermoegen", "/berichte?art=empfaenger"):
            page.goto(url + pfad)
            page.wait_for_load_state("networkidle")
            assert page.evaluate(NUR_MAUS) == [], pfad
