"""Browsertests Feature ``befund-korrekturen`` (D-361): Darstellungsfehler und Barrierefreiheit auf allen Seiten,
geprüft an den erfundenen Demodaten."""

from __future__ import annotations

import concurrent.futures
import contextlib
import datetime as dt
import io
from importlib import resources

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401

HEUTE = dt.date(2026, 12, 28)
SEITEN = {"/": "uebersicht", "/konten": "konten", "/kategorien": "kategorien", "/tags": "tags", "/empfaenger": "empfaenger",
          "/kredite": "kredite", "/erwartet": "erwartet", "/mail": "mail", "/berichte": "berichte",
          "/berichte?art=geldfluss": "berichte", "/regeln": "regeln", "/vorlagen": "vorlagen", "/dubletten": "dubletten",
          "/import": "import", "/paypal": "paypal", "/kontoumsaetze": "kontoumsaetze", "/sync": "sync", "/protokoll": "protokoll", "/einstellungen": "einstellungen",
          "/benachrichtigungen": "benachrichtigungen", "/konten/1": "konto"}
# region: der Mock-Hinweis steht bewusst außerhalb der Bereiche; label-content-name-mismatch: Symbolzeichen im Knopf
AXE = """async () => {
  const r = await axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'],
    rules: { region: { enabled: false }, 'label-content-name-mismatch': { enabled: false } } });
  return r.violations.map((v) => `${v.id}: ${v.nodes.length} × ${v.nodes[0].html.slice(0, 160)}`);
}"""


@contextlib.contextmanager
def _demo(tmp_path):
    from kontor import demodaten

    ordner = tmp_path / "demo"
    ordner.mkdir()
    # eigener Thread: Playwright hält in diesem schon eine Ereignisschleife, der Aufbau braucht seine eigene
    with contextlib.redirect_stdout(io.StringIO()), concurrent.futures.ThreadPoolExecutor(1) as pool:
        pool.submit(demodaten.aufbauen, ordner / "demo.sqlite3", ordner / "mock.json", heute=HEUTE).result()
    with server(tmp_path, daten=False, mock_heute=HEUTE, mock_datenbank=ordner / "demo.sqlite3",
                mock_daten=ordner / "mock.json", benutzer=["Anna", "Ben"]) as (url, _):
        yield url


def _rahmen(ort) -> dict:
    return ort.bounding_box()


def test_darstellung_und_barrierefreiheit(tmp_path, browser):  # noqa: F811
    axe = resources.files("axe_playwright_python").joinpath("axe.min.js").read_text(encoding="utf-8")
    with _demo(tmp_path) as url:
        with seite(browser, url, person="Anna", color_scheme="light", bypass_csp=True, **DESKTOP) as page:
            maengel = {}
            for pfad, name in SEITEN.items():
                page.goto(url + pfad)
                bereit(page, name)
                page.evaluate(axe)
                if gefunden := page.evaluate(AXE):
                    maengel[pfad] = gefunden
            assert not maengel, maengel

            # Zahlenspalten: Überschrift bündig mit den Werten
            for pfad, name, tabelle, spalte in [("/", "uebersicht", "uebersicht-tabelle", 2), ("/", "uebersicht", "uebersicht-tabelle", 3),
                                                ("/konten", "konten", "kontenbaum", 4), ("/tags", "tags", "tag-liste", 1),
                                                ("/empfaenger", "empfaenger", "empfaenger-liste", 4), ("/erwartet", "erwartet", "erwartet-tabelle", 4)]:
                page.goto(url + pfad)
                bereit(page, name)
                expect(tid(page, tabelle).locator("thead th").nth(spalte)).to_have_css("text-align", "right")

            # Benachrichtigungen: Abstand zwischen Titel und Zeitpunkt
            page.goto(url + "/benachrichtigungen")
            bereit(page, "benachrichtigungen")
            karte = page.locator('[data-testid^="benachrichtigung-"][data-gelesen]').first
            titel, zeit = _rahmen(karte.locator("strong")), _rahmen(karte.locator("[data-zeitpunkt]"))
            assert zeit["x"] - (titel["x"] + titel["width"]) >= 4

            # Geldfluss: Beschriftungen kleiner Posten überlagern sich nicht und bleiben im Bild
            page.goto(url + "/berichte?art=geldfluss&monat=2026-12")
            bereit(page, "berichte")
            expect(tid(page, "mb-fluss")).to_have_attribute("data-gezeichnet", "ja")
            bild = _rahmen(page.locator("svg.mb-fluss"))
            for anker in ("start", "end"):
                texte = sorted(page.locator(f'svg.mb-fluss text[text-anchor="{anker}"]').evaluate_all(
                    "(l) => l.map((e) => { const r = e.getBoundingClientRect(); return [r.top, r.bottom, e.textContent]; })"))
                for oben, unten in zip(texte, texte[1:]):
                    assert unten[0] >= oben[1] - 3, (oben, unten)
                assert texte[0][0] >= bild["y"] - 1 and texte[-1][1] <= bild["y"] + bild["height"] + 1

        with seite(browser, url, person="Anna", **HANDY) as page:
            # Empfänger: Name und Knöpfe überlagern sich nicht
            page.goto(url + "/empfaenger")
            bereit(page, "empfaenger")
            zeile = tid(page, "empfaenger-liste").locator("tr", has_text="AMAZON PAYMENTS").first
            name, aktion = zeile.locator('[data-mk="titel"]'), zeile.locator('[data-mk="aktion"]')
            assert _rahmen(name)["x"] + _rahmen(name)["width"] <= _rahmen(aktion)["x"] + 1
            # Geldfluss am Handy: ohne Diagramm auch keine Karte, die es erklärt; die Tabellen bleiben
            page.goto(url + "/berichte?art=geldfluss&monat=2026-12")
            bereit(page, "berichte")
            expect(tid(page, "mb-fluss-karte")).to_be_hidden()
            expect(tid(page, "mb-fluss-ziele")).to_be_visible()
