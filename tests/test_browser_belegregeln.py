"""Browsertests zum Feature „belegregeln“ (D-380): Zuordnungsliste, Anhängen, Regelwerk bearbeiten."""

from __future__ import annotations

import os
import pathlib
from importlib import resources

import httpx
from kontor.plugins.paperless import MockPaperless

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, tid  # noqa: F401
from .test_browser_befund_korrekturen import AXE
from .test_browser_dokumente import _oeffnen, umgebung  # noqa: F401
from .test_dokumente_eigen import PDF

NR = "302-1234567-7654321"


def _bild(page, name):
    if ordner := os.environ.get("KONTOR_TEST_BILDER"):
        page.screenshot(path=str(pathlib.Path(ordner) / f"{name}.png"))


def _axe(page):
    page.evaluate(resources.files("axe_playwright_python").joinpath("axe.min.js").read_text(encoding="utf-8"))
    assert not (maengel := page.evaluate(AXE.replace("axe.run(document", "axe.run('.dialog-huelle'"))), maengel


def _einrichten(url, tmp_path, zweck):
    with httpx.Client(trust_env=False) as c:
        c.put(f"{url}/api/paperless", json={"url": "http://paperless.example.invalid", "token": "t", "kontor_url": url}).raise_for_status()
        for name in ("Einkauf 3", "Einkauf 5"):
            c.patch(f"{url}/api/buchungen/{zweck[name]}", json={"verwendungszweck": f"AMAZON {NR if name == 'Einkauf 3' else 'ohne'}"}).raise_for_status()
    m = MockPaperless(next(tmp_path.glob("*.paperless-mock"))) if list(tmp_path.glob("*.paperless-mock")) else None
    if m is None:
        with httpx.Client(trust_env=False) as c:
            c.get(f"{url}/api/paperless/dokumente").raise_for_status()
        m = MockPaperless(next(tmp_path.glob("*.paperless-mock")))
    return (m.anlegen("Rechnung <b>", PDF, "r.pdf", korrespondent="Amazon", tags=["Rechnung"], text=NR, datum="2026-12-01"),
            m.anlegen("Lieferschein", PDF + b"2", "l.pdf", text=NR))


def test_liste_pruefen_und_anhaengen(umgebung, tmp_path):  # noqa: F811
    url, page, konten, zweck = umgebung
    b3, b5 = zweck["Einkauf 3"], zweck["Einkauf 5"]
    rechnung, liefer = _einrichten(url, tmp_path, zweck)
    _oeffnen(page, url, konten["Giro"], b3)
    tid(page, f"buchung-{b5}").click(modifiers=["Control"])
    page.keyboard.press("L")
    expect(tid(page, "abgleich-liste")).to_have_attribute("data-geladen", "ja")
    expect(tid(page, "abgleich-stand")).to_contain_text("1 von 2 Buchungen")
    expect(tid(page, f"abgleich-wahl-{b3}-{rechnung}")).to_be_checked()
    expect(tid(page, f"abgleich-wahl-{b3}-{liefer}")).not_to_be_checked()
    expect(tid(page, f"abgleich-dokument-{b3}-{rechnung}")).to_contain_text("Rechnung <b>")
    expect(tid(page, f"abgleich-ansehen-{b3}-{rechnung}")).to_have_attribute("href", f"http://paperless.example.invalid/documents/{rechnung}/details")
    expect(tid(page, f"abgleich-grund-{b5}")).to_contain_text("steht nichts")
    _bild(page, "abgleich-desktop")
    _axe(page)
    tid(page, f"abgleich-wahl-{b3}-{liefer}").check()
    expect(tid(page, "abgleich-anhaengen")).to_have_text("2 Dokumente anhängen")
    tid(page, "abgleich-anhaengen").click()
    expect(tid(page, "abgleich-dialog")).to_have_count(0)
    expect(tid(page, f"beleg-marke-{b3}")).to_be_visible()
    # Noch einmal: hängt schon, nichts zu tun
    page.keyboard.press("L")
    expect(tid(page, "abgleich-liste")).to_have_attribute("data-geladen", "ja")
    expect(tid(page, f"abgleich-wahl-{b3}-{rechnung}")).to_be_disabled()
    expect(tid(page, "abgleich-anhaengen")).to_be_disabled()


def test_regelwerk_bearbeiten(umgebung, tmp_path):  # noqa: F811
    url, page, konten, zweck = umgebung
    b3 = zweck["Einkauf 3"]
    rechnung, liefer = _einrichten(url, tmp_path, zweck)
    _oeffnen(page, url, konten["Giro"], b3)
    page.keyboard.press("L")
    tid(page, "abgleich-regelwerk").click()
    erste = tid(page, "regelwerk-regel").first
    erste.locator("summary").click()
    feld = erste.locator('[data-testid="regelwerk-dokumente"]')
    feld.fill('"Rechnung" in tag')
    expect(erste.locator('[data-testid="regelwerk-dokumente-fehler"]')).to_contain_text("Meinten Sie „tags“")
    _bild(page, "regelwerk-desktop")
    _axe(page)
    tid(page, "regelwerk-speichern").click()
    expect(erste.locator('[data-testid="regelwerk-regel-fehler"]')).to_contain_text("Unbekanntes Feld")
    expect(feld).to_be_focused()
    feld.fill('not "Rechnung" in tags')
    tid(page, "regelwerk-neu").click()
    neue = tid(page, "regelwerk-regel").last
    neue.locator('[data-testid="regelwerk-name"]').fill("Meine")
    neue.locator('[data-testid="regelwerk-wenn"]').fill("True")
    neue.locator('[data-testid="regelwerk-hoch"]').click()
    tid(page, "regelwerk-speichern").click()
    expect(tid(page, "regelwerk-dialog")).to_have_count(0)
    # Die Liste wird mit dem neuen Regelwerk neu aufgebaut
    expect(tid(page, f"abgleich-wahl-{b3}-{liefer}")).to_be_checked()
    expect(tid(page, f"abgleich-wahl-{b3}-{rechnung}")).not_to_be_checked()
    with httpx.Client(trust_env=False) as c:
        assert [r["name"] for r in c.get(f"{url}/api/paperless/regelwerk").json()["regeln"]] == ["Amazon-Bestellung", "Rechnungsnummer", "Meine", "Händler und Betrag"]
    # aus den Einstellungen, zurück zur Vorgabe
    page.goto(url + "/einstellungen?bereich=daten")
    tid(page, "paperless-regelwerk").click()
    tid(page, "regelwerk-vorgabe").click()
    tid(page, "bestaetigen-dialog").get_by_role("button", name="Vorgabe wiederherstellen").click()
    expect(tid(page, "regelwerk-dialog")).to_have_count(0)
    with httpx.Client(trust_env=False) as c:
        assert c.get(f"{url}/api/paperless/regelwerk").json()["vorgabe"] is True


def test_am_handy_ohne_ueberlauf(umgebung, browser, tmp_path):  # noqa: F811
    url, _, konten, zweck = umgebung
    b3 = zweck["Einkauf 3"]
    _einrichten(url, tmp_path, zweck)
    with seite(browser, url, **HANDY) as page:
        page.goto(f"{url}/konten/{konten['Giro']}?buchung={b3}")
        bereit(page, "konto")
        page.evaluate("document.activeElement.blur()")
        page.locator(f'[data-testid="buchung-{b3}"]').click(button="right")
        tid(page, "km-paperless-abgleich").tap()
        expect(tid(page, "abgleich-liste")).to_have_attribute("data-geladen", "ja")
        _bild(page, "abgleich-handy")
        passt = "t => { const d = document.querySelector(`[data-testid=\"${t}\"]`); return d.scrollWidth <= d.clientWidth + 1; }"
        assert page.evaluate(passt, "abgleich-dialog")
        tid(page, "abgleich-regelwerk").tap()
        tid(page, "regelwerk-regel").first.locator("summary").tap()
        _bild(page, "regelwerk-handy")
        assert page.evaluate(passt, "regelwerk-dialog")
