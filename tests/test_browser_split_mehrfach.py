"""Browsertest zum Feature „split-mehrfach“ (D-329, D-330).

- Zwei markierte Buchungen gleichen Betrags: „Splitten…“ (Taste x) öffnet den Split-Dialog für beide, die Zeile
  des Bankkontos ist fest, Speichern teilt beide gleich auf.
- Mit ungleichem Betrag öffnet sich kein Dialog.
- Alt+Rechtsklick: „Vorzeichen umkehren“ kehrt die markierten Buchungen um.

Playwright mit Chrome headless gegen einen echten Server im Mock-Modus (synthetische Daten).
"""

from __future__ import annotations

import httpx
import pytest

from .test_browser import DESKTOP, bereit, browser, expect, seite, server, tid  # noqa: F401


def _api(url, methode, pfad, **kw):
    with httpx.Client(trust_env=False) as c:
        r = c.request(methode, url + pfad, **kw)
        assert r.status_code < 300, r.text
        return r.json() if r.content else None


def _warte(page, pruefung, text):
    for _ in range(100):
        if pruefung():
            return
        page.wait_for_timeout(100)
    raise AssertionError(text)


@pytest.fixture
def blatt(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        k = {}
        for name, art in (("Giro", "girokonto"), ("Versicherung", "aufwand"), ("Haftpflicht", "aufwand"),
                          ("Hausrat", "aufwand")):
            k[name] = _api(url, "POST", "/api/konten", json={"name": name, "art": art})["id"]
        emp = _api(url, "POST", "/api/empfaenger", json={"name": "DBK"})["id"]
        ids = []
        for datum, betrag in (("2026-01-02", 3000), ("2026-02-02", 3000), ("2026-03-02", 3100)):
            ids.append(_api(url, "POST", "/api/buchungen", json={
                "datum": datum, "empfaenger_id": emp, "verwendungszweck": "Beitrag",
                "splits": [{"konto_id": k["Giro"], "betrag": -betrag},
                           {"konto_id": k["Versicherung"], "betrag": betrag}]})["id"])
        page.goto(f"{url}/konten/{k['Giro']}")
        bereit(page, "konto")
        yield url, page, k, ids


def _splits(url, bid):
    return sorted((s["konto_id"], s["betrag"]) for s in _api(url, "GET", f"/api/buchungen/{bid}")["splits"])


def _zelle(page, bid):
    return tid(page, f"buchung-{bid}").locator('[data-feld="datum"]')


def test_split_fuer_zwei_buchungen(blatt):
    url, page, k, (a, b, c) = blatt
    # ungleicher Betrag: kein Dialog
    _zelle(page, a).click()
    _zelle(page, c).click(modifiers=["Control"])
    page.keyboard.press("x")
    page.wait_for_timeout(300)
    expect(tid(page, "split-dialog")).to_have_count(0)
    # gleicher Betrag
    _zelle(page, b).click()
    _zelle(page, a).click(modifiers=["Control"])
    page.keyboard.press("x")
    d = tid(page, "split-dialog")
    expect(d).to_be_visible()
    expect(tid(d, "split-mehrfach")).to_be_visible()
    expect(tid(d, "split-konto-0")).to_be_disabled()
    expect(tid(d, "split-betrag-0")).to_be_disabled()
    expect(tid(d, "split-entfernen-0")).to_have_count(0)
    _konto(d, 1, k["Haftpflicht"])
    tid(d, "split-betrag-1").fill("10,00")
    tid(d, "split-hinzufuegen").click()
    _konto(d, 2, k["Hausrat"])
    tid(d, "split-ausgleichen-2").click()
    tid(d, "split-speichern").click()
    expect(d).to_be_hidden()
    erwartet = sorted([(k["Giro"], -3000), (k["Haftpflicht"], 1000), (k["Hausrat"], 2000)])
    _warte(page, lambda: _splits(url, a) == erwartet and _splits(url, b) == erwartet, "nicht gesplittet")
    assert _splits(url, c) == sorted([(k["Giro"], -3100), (k["Versicherung"], 3100)])
    assert _api(url, "GET", "/api/aenderungen?limit=1")["eintraege"][0]["aktion"] == "mehrfach_splits"


def test_vorzeichen_umkehren(blatt):
    url, page, k, (a, b, c) = blatt
    _zelle(page, a).click()
    _zelle(page, c).click(modifiers=["Control"])
    # ohne Alt kein Eintrag
    _zelle(page, c).click(button="right")
    expect(tid(page, "km-splitten")).to_be_visible()
    expect(tid(page, "km-vorzeichen")).to_have_count(0)
    page.keyboard.press("Escape")
    page.keyboard.down("Alt")
    _zelle(page, c).click(button="right")
    page.keyboard.up("Alt")
    tid(page, "km-vorzeichen").click()
    _warte(page, lambda: _splits(url, a) == sorted([(k["Giro"], 3000), (k["Versicherung"], -3000)])
           and _splits(url, c) == sorted([(k["Giro"], 3100), (k["Versicherung"], -3100)]), "nicht umgekehrt")
    expect(page.get_by_test_id("seite-konto")).to_have_attribute("data-ausstehend", "0")
    assert _splits(url, b) == sorted([(k["Giro"], -3000), (k["Versicherung"], 3000)])
    assert _api(url, "GET", "/api/aenderungen?limit=1")["eintraege"][0]["aktion"] == "mehrfach_vorzeichen"


def test_umbuchung_und_kategorieansicht(blatt):
    """D-333: Fest bleibt der Split im Konto der Ansicht; Umbuchungen gehen wie Kategorien."""
    url, page, k, (a, b, c) = blatt
    bar = _api(url, "POST", "/api/konten", json={"name": "Bar", "art": "girokonto"})["id"]
    u = _api(url, "POST", "/api/buchungen", json={"datum": "2026-04-02", "verwendungszweck": "Abheben", "splits": [
        {"konto_id": k["Giro"], "betrag": -3000}, {"konto_id": bar, "betrag": 3000}]})["id"]
    page.reload()
    bereit(page, "konto")
    _zelle(page, a).click()
    _zelle(page, u).click(modifiers=["Control"])
    page.keyboard.press("x")
    d = tid(page, "split-dialog")
    expect(d).to_be_visible()
    expect(tid(d, "split-konto-0")).to_be_disabled()
    expect(tid(d, "split-konto-0")).to_have_value("Giro")
    _konto(d, 1, bar)
    tid(d, "split-speichern").click()
    expect(d).to_be_hidden()
    erwartet = sorted([(k["Giro"], -3000), (bar, 3000)])
    _warte(page, lambda: _splits(url, a) == erwartet and _splits(url, u) == erwartet, "nicht gesplittet")
    # Ansicht einer Kategorie: ihr Split bleibt fest
    page.goto(f"{url}/konten/{k['Versicherung']}")
    bereit(page, "konto")
    _zelle(page, b).click()
    _zelle(page, c).click(modifiers=["Control"])
    page.keyboard.press("x")
    page.wait_for_timeout(300)
    expect(tid(page, "split-dialog")).to_have_count(0)   # 30,00 € und 31,00 €


def _konto(d, i, konto_id):
    tid(d, f"split-konto-{i}").click()
    tid(d, f"split-konto-liste-{i}").get_by_test_id(f"split-option-{konto_id}").click()
    expect(tid(d, f"split-konto-{i}")).to_have_attribute("data-konto-id", str(konto_id))


def test_kontofeld_im_split_dialog(blatt):
    """D-336 (ersetzt D-334): ein Feld je Zeile; Tippen filtert die Liste, Gruppen Kategorien und Konten."""
    url, page, k, (a, b, c) = blatt
    _zelle(page, a).click()
    page.keyboard.press("x")
    d = tid(page, "split-dialog")
    expect(d).to_be_visible()
    feld = tid(d, "split-konto-1")
    expect(feld).to_have_value("Versicherung")
    feld.click()
    liste = tid(d, "split-konto-liste-1")
    expect(liste).to_be_visible()
    expect(liste.locator(".auswahl-gruppe")).to_have_text(["Kategorien", "Konten"])
    # Tippen filtert, der erste Treffer ist markiert, Enter wählt und springt zum Betrag
    feld.fill("haft")
    expect(liste.locator('[role="option"]')).to_have_text(["Haftpflicht"])
    feld.press("Enter")
    expect(feld).to_have_attribute("data-konto-id", str(k["Haftpflicht"]))
    expect(feld).to_have_value("Haftpflicht")
    expect(tid(d, "split-betrag-1")).to_be_focused()
    expect(liste).to_be_hidden()
    # Esc in der Liste stellt die Wahl wieder her und lässt den Dialog offen
    feld.click()
    feld.fill("haus")
    feld.press("Escape")
    expect(d).to_be_visible()
    expect(feld).to_have_value("Haftpflicht")
    # ↓ markiert den nächsten Treffer
    feld.fill("h")
    feld.press("ArrowDown")
    feld.press("Enter")
    expect(feld).to_have_attribute("data-konto-id", str(k["Hausrat"]))
    tid(d, "split-speichern").click()
    expect(d).to_be_hidden()
    _warte(page, lambda: _splits(url, a) == sorted([(k["Giro"], -3000), (k["Hausrat"], 3000)]), "nicht gespeichert")
