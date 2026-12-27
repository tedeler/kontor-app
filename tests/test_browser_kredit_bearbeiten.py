"""Browser-Rauchtest (D-357): Kredit anlegen mit Zinsmethode und Sondertilgung, bearbeiten, vorhandene Raten zuordnen,
gebuchte Restschuld, deaktivieren und löschen. Nur Mock-Modus, synthetische Daten."""

from __future__ import annotations

import os

import httpx
import pytest

from .test_browser import DESKTOP, HANDY, bereit, browser, seite, server, tid  # noqa: F401 (Fixture)
from .test_browser_tabs import _get

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect


def _post(adresse, **koerper):
    with httpx.Client(trust_env=False) as c:
        r = c.post(adresse, json=koerper)
    assert r.status_code in (200, 201), r.text
    return r.json()


def _bild(page, name):
    if os.environ.get("KONTOR_BILDER"):
        page.screenshot(path=f"{os.environ['KONTOR_BILDER']}/{name}.png")


@pytest.mark.parametrize("geraet", [DESKTOP, HANDY], ids=["desktop", "handy"])
def test_kredit_lebenslauf(tmp_path, browser, geraet):
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, erfolgsmeldung=False, **geraet) as page:
        k = {n: _post(url + "/api/konten", name=n, art=a)["id"] for n, a in (
            ("Giro", "girokonto"), ("Darlehen", "kreditkonto"), ("Zinsen", "aufwand"), ("Offen", "aufwand"))}
        emp = _post(url + "/api/empfaenger", name="Musterbank")["id"]
        for t in ("2024-02-01", "2024-03-01"):
            _post(url + "/api/buchungen", datum=t, empfaenger_id=emp, verwendungszweck="Darlehen 4711", splits=[
                {"konto_id": k["Giro"], "betrag": -50_000}, {"konto_id": k["Offen"], "betrag": 50_000}])

        # Anlegen: fehlende Angaben nennt der Dialog, ohne etwas zu senden
        page.goto(url + "/kredite")
        bereit(page, "kredite")
        tid(page, "kredit-anlegen").click()
        d = tid(page, "kredit-dialog")
        tid(page, "kredit-name").fill("Baufinanzierung")
        tid(page, "kredit-speichern").click()
        expect(tid(page, "dialog-fehler")).to_contain_text("Restschuld")
        assert _get(url + "/api/kredite") == []
        tid(page, "kredit-konto").select_option(str(k["Darlehen"]))
        tid(page, "kredit-zahlungskonto").select_option(str(k["Giro"]))
        tid(page, "kredit-zinskonto").select_option(str(k["Zinsen"]))
        tid(page, "kredit-restschuld").fill("10.000,00")
        tid(page, "kredit-stand").fill("2024-01-01")
        tid(page, "kredit-sollzins").fill("3,6")
        tid(page, "kredit-zinsmethode").select_option("act/360")
        tid(page, "kredit-rate").fill("500")
        tid(page, "kredit-erste").fill("2024-02-01")
        tid(page, "kredit-bedingungen").get_by_label("Text", exact=True).fill("Musterbank")
        tid(page, "kredit-sondertilgungen-neu").click()
        tid(page, "kredit-sondertilgungen").get_by_label("Datum").fill("2024-07-15")
        tid(page, "kredit-sondertilgungen").get_by_label("Betrag (€)").fill("1.000")
        expect(d).not_to_contain_text("null")
        _bild(page, "dialog-" + ("handy" if geraet is HANDY else "desktop"))
        tid(page, "kredit-speichern").click()
        expect(d).to_have_count(0)
        kr = _get(url + "/api/kredite")[0]
        assert kr["zinsmethode"] == "act/360" and kr["sollzins"] == 36_000
        assert kr["sondertilgungen"] == [{"datum": "2024-07-15", "betrag": 100_000}]
        assert kr["bedingungen"] == [{"feld": "empfaenger", "operator": "enthaelt", "wert": "Musterbank"}]

        # Raten zuordnen: Probelauf zeigt sie, danach sinkt die gebuchte Restschuld
        tid(page, f"kredit-{kr['id']}").click()
        bereit(page, "kredit")
        heute = tid(page, "kredit-restschuld-heute")
        expect(heute).to_have_attribute("data-betrag", "1000000")
        expect(tid(page, "kredit-abweichung")).to_have_count(0)
        tid(page, "kredit-zuordnen").click()
        expect(tid(page, "kredit-zuordnen-liste").locator("tbody tr")).to_have_count(2)
        assert _get(url + f"/api/kredite/{kr['id']}")["zuordnungen"] == []
        _bild(page, "zuordnen-" + ("handy" if geraet is HANDY else "desktop"))
        tid(page, "kredit-zuordnen-ok").click()
        expect(tid(page, "kredit-zuordnen-dialog")).to_have_count(0)
        stand = _get(url + "/api/kredite/stand")[0]["restschuld"]
        assert stand < 910_000
        expect(heute).to_have_attribute("data-betrag", str(stand))
        tid(page, "kredit-zuordnen").click()
        expect(tid(page, "kredit-zuordnen-leer")).to_be_visible()
        page.keyboard.press("Escape")

        # Bearbeiten: Werte vorbelegt, Konto fest; geänderte Restschuld bucht nichts, die Seite weist darauf hin
        tid(page, "kredit-bearbeiten").click()
        expect(tid(page, "kredit-konto")).to_be_disabled()
        expect(tid(page, "kredit-sollzins")).to_have_value("3,6")
        expect(tid(page, "kredit-restschuld")).to_have_value("10000,00")
        expect(tid(page, "kredit-zinsmethode")).to_have_value("act/360")
        tid(page, "kredit-restschuld").fill("9.000")
        tid(page, "kredit-sondertilgungen").get_by_label("Sondertilgungen: Zeile entfernen").click()
        tid(page, "kredit-bedingungen-neu").click()
        neu = tid(page, "kredit-bedingungen").locator(".bk-zeile").nth(1)
        neu.get_by_label("Feld").select_option("verwendungszweck")
        neu.get_by_label("Text", exact=True).fill("4711")
        tid(page, "kredit-aktiv").uncheck()
        tid(page, "kredit-speichern").click()
        expect(d).to_have_count(0)
        expect(tid(page, "kredit-abweichung").locator('[data-betrag="1000000"]')).to_be_visible()
        expect(tid(page, "kredit-inaktiv")).to_be_visible()
        neu_kr = _get(url + f"/api/kredite/{kr['id']}")
        assert (neu_kr["restschuld"], neu_kr["sondertilgungen"], neu_kr["aktiv"]) == (900_000, [], False)
        assert neu_kr["bedingungen"][1] == {"feld": "verwendungszweck", "operator": "enthaelt", "wert": "4711"}
        assert len(neu_kr["zuordnungen"]) == 2 and _get(url + "/api/kredite/stand")[0]["restschuld"] == stand
        _bild(page, "seite-" + ("handy" if geraet is HANDY else "desktop"))
        breite = page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
        assert breite[0] <= breite[1], breite

        # Löschen mit Rückfrage; Buchungen bleiben, Rückgängig stellt den Kredit wieder her
        tid(page, "kredit-loeschen").click()
        tid(page, "bestaetigen-nein").click()
        assert len(_get(url + "/api/kredite")) == 1
        tid(page, "kredit-loeschen").click()
        tid(page, "bestaetigen-ja").click()
        bereit(page, "kredite")
        expect(page).to_have_url(url + "/kredite")
        expect(tid(page, f"kredit-{kr['id']}")).to_have_count(0)
        assert _get(url + "/api/kredite") == []
        tid(page, "rueckgaengig-knopf").click()
        z = tid(page, f"kredit-{kr['id']}")
        expect(z).to_have_attribute("data-aktiv", "nein")
        expect(z.locator('[data-feld="restschuld"]')).to_have_attribute("data-betrag", str(stand))
