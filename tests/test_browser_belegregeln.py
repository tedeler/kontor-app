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


def _axe(page, bereich=".dialog-huelle"):
    page.evaluate(resources.files("axe_playwright_python").joinpath("axe.min.js").read_text(encoding="utf-8"))
    assert not (maengel := page.evaluate(AXE.replace("axe.run(document", f"axe.run('{bereich}'"))), maengel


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
    # Noch einmal: Die Regel wählt nur die Rechnung, der Lieferschein fiele weg (D-382); mit „behalten“ ist nichts zu tun
    page.keyboard.press("L")
    expect(tid(page, "abgleich-liste")).to_have_attribute("data-geladen", "ja")
    expect(tid(page, "abgleich-anhaengen")).to_have_text("1 Anhang entfernen")
    tid(page, "abgleich-behalten").check()
    expect(tid(page, f"abgleich-wahl-{b3}-{rechnung}")).to_be_disabled()
    expect(tid(page, "abgleich-anhaengen")).to_be_disabled()
    tid(page, "abgleich-behalten").uncheck()
    expect(tid(page, f"abgleich-wahl-{b3}-{liefer}")).not_to_be_checked()


def test_andere_anhaenge_filter_und_massenauswahl(umgebung, tmp_path):  # noqa: F811
    """D-382: Andere Anhänge fallen weg, wenn man sie nicht behält; Filter sowie „Alle“ und „Keine“ für das Angezeigte."""
    url, page, konten, zweck = umgebung
    b3, b5 = zweck["Einkauf 3"], zweck["Einkauf 5"]
    rechnung, liefer = _einrichten(url, tmp_path, zweck)
    with httpx.Client(trust_env=False) as c:
        c.patch(f"{url}/api/buchungen/{b5}", json={"verwendungszweck": f"AMAZON {NR}"}).raise_for_status()
        for b, name in ((b3, "alt.pdf"), (b5, "bleibt.pdf")):
            c.post(f"{url}/api/dokumente", params={"buchung_id": b}, files={"datei": (name, PDF + name.encode(), "application/pdf")}).raise_for_status()
        belege = lambda b: [d["dateiname"] for d in c.get(f"{url}/api/buchungen/{b}").json().get("belege", [])]   # noqa: E731
        _oeffnen(page, url, konten["Giro"], b3)
        tid(page, f"buchung-{b5}").click(modifiers=["Control"])
        page.keyboard.press("L")
        expect(tid(page, "abgleich-liste")).to_have_attribute("data-geladen", "ja")
        knopf = tid(page, "abgleich-anhaengen")
        expect(knopf).to_have_text("2 anhängen, 2 entfernen")
        expect(tid(page, f"abgleich-weg-{b3}")).to_have_text("Wird entfernt: „alt.pdf“ (noch nicht in Paperless)")
        _bild(page, "abgleich-entfernen-desktop")
        _axe(page)
        tid(page, "abgleich-keine").click()
        expect(knopf).to_be_disabled()
        expect(tid(page, f"abgleich-weg-{b3}")).to_be_hidden()
        tid(page, "abgleich-filter").fill("amazon rechn")   # Korrespondent und Tag
        expect(tid(page, f"abgleich-dokument-{b3}-{liefer}")).to_be_hidden()
        tid(page, "abgleich-alle").click()
        expect(knopf).to_have_text("2 anhängen, 2 entfernen")
        tid(page, "abgleich-filter").fill("liefer")
        expect(tid(page, "abgleich-filter-stand")).to_contain_text("2 gewählte Dokumente sind gerade ausgefiltert")
        tid(page, "abgleich-filter").fill("gibt es nicht")
        expect(tid(page, f"abgleich-buchung-{b3}")).to_be_hidden()
        tid(page, "abgleich-filter").fill("")
        tid(page, f"abgleich-wahl-{b5}-{rechnung}").uncheck()   # ohne Wahl bleibt die Buchung, wie sie ist
        tid(page, "abgleich-behalten").check()
        expect(knopf).to_have_text("1 Dokument anhängen")
        tid(page, "abgleich-behalten").uncheck()
        expect(knopf).to_have_text("1 anhängen, 1 entfernen")
        knopf.click()
        expect(tid(page, "abgleich-dialog")).to_have_count(0)
        assert (belege(b3), belege(b5)) == (["Rechnung <b>"], ["bleibt.pdf"])
        page.keyboard.press("Control+z")
        expect(tid(page, "seite-konto")).to_have_attribute("data-ausstehend", "0")
        for _ in range(50):
            if belege(b3) == ["alt.pdf"]:
                break
            page.wait_for_timeout(100)
        assert belege(b3) == ["alt.pdf"]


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
    # Die Einstellungen führen zur Seite „Regeln“ (D-383); dort zurück zur Vorgabe
    page.goto(url + "/einstellungen?bereich=daten")
    tid(page, "paperless-regelwerk").click()
    expect(page).to_have_url(url + "/regeln")
    abschnitt = tid(page, "regeln-paperless")
    expect(abschnitt.locator("strong")).to_have_text(["Amazon-Bestellung", "Rechnungsnummer", "Meine", "Händler und Betrag"])
    tid(page, "regeln-paperless-bearbeiten").click()
    tid(page, "regelwerk-vorgabe").click()
    tid(page, "bestaetigen-dialog").get_by_role("button", name="Vorgabe wiederherstellen").click()
    expect(tid(page, "regelwerk-dialog")).to_have_count(0)
    with httpx.Client(trust_env=False) as c:
        assert c.get(f"{url}/api/paperless/regelwerk").json()["vorgabe"] is True
    expect(abschnitt.locator("strong")).to_have_text(["Amazon-Bestellung", "Rechnungsnummer", "Händler und Betrag"])


def test_regelwerk_auf_der_seite_regeln(umgebung, browser, tmp_path):  # noqa: F811
    """D-383: Das Regelwerk steht unter „Regeln“, auch ohne Buchungsregeln; ohne Paperless fehlt es."""
    url, page, _, zweck = umgebung
    page.goto(url + "/regeln")
    expect(tid(page, "seite-regeln")).to_contain_text("Noch keine Regeln")
    expect(tid(page, "regeln-paperless")).to_have_count(0)
    _einrichten(url, tmp_path, zweck)
    page.goto(url + "/regeln")
    expect(tid(page, "regeln-paperless")).to_contain_text("Noch nicht angepasst")
    _bild(page, "regeln-desktop")
    _axe(page, "main")
    page.set_viewport_size({"width": 1000, "height": 800})   # schmal: Knöpfe unter dem Inhalt, Ausdrücke behalten Platz
    breite = "e => e.getBoundingClientRect().width"
    assert tid(page, "regeln-paperless-regel-1").locator(".regel-inhalt").evaluate(breite) > 500
    page.set_viewport_size({"width": 1280, "height": 800})
    # „Bearbeiten“ einer Regel klappt genau diese auf; nach dem Speichern steht der neue Stand da
    tid(page, "regeln-paperless-regel-2").get_by_role("button").click()
    karten = tid(page, "regelwerk-regel")
    name = karten.nth(1).locator('[data-testid="regelwerk-name"]')
    expect(name).to_be_focused()
    assert karten.evaluate_all("l => l.map((k) => k.open)") == [False, True, False]
    name.fill("Nummer der Rechnung")
    karten.nth(1).locator('[data-testid="regelwerk-aktiv"]').uncheck()
    tid(page, "regelwerk-speichern").click()
    expect(tid(page, "regelwerk-dialog")).to_have_count(0)
    zweite = tid(page, "regeln-paperless-regel-2")
    expect(zweite).to_contain_text("Nummer der Rechnung")
    expect(zweite).to_contain_text("ausgeschaltet")
    expect(tid(page, "regeln-paperless")).not_to_contain_text("Noch nicht angepasst")
    with seite(browser, url, **HANDY) as handy:
        handy.goto(url + "/regeln")
        expect(tid(handy, "regeln-paperless")).to_be_visible()
        _bild(handy, "regeln-handy")
        assert handy.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")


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
