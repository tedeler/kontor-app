"""Browser-Rauchtest (D-359): Ausgaben markieren, Erstattung erwarten, Marke im Kontoblatt, Eingang zuordnen.
Nur Mock-Modus, synthetische Daten."""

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
def test_erstattung_lebenslauf(tmp_path, browser, geraet):
    mobil = geraet is HANDY
    with server(tmp_path, daten=False, mail_abgleich=False) as (url, _), \
            seite(browser, url, erfolgsmeldung=False, **geraet) as page:
        giro = _post(url + "/api/konten", name="Giro", art="girokonto")["id"]
        reise = _post(url + "/api/konten", name="Reisekosten", art="aufwand")["id"]

        def buchen(datum, betrag, zweck):
            return _post(url + "/api/buchungen", datum=datum, verwendungszweck=zweck, splits=[
                {"konto_id": giro, "betrag": betrag}, {"konto_id": reise, "betrag": -betrag}])["id"]
        bahn, hotel = buchen("2024-06-10", -10000, "Bahnfahrt"), buchen("2024-06-11", -5000, "Hotel")

        page.goto(url + f"/konten/{giro}")
        bereit(page, "konto")
        if mobil:
            tid(page, f"buchung-{bahn}").dispatch_event("contextmenu", {"clientX": 100, "clientY": 200, "bubbles": True})
        else:
            tid(page, f"buchung-{bahn}").click()
            tid(page, f"buchung-{hotel}").click(modifiers=["Control"])
            tid(page, f"buchung-{hotel}").click(button="right")
        _bild(page, f"menue-{'handy' if mobil else 'desktop'}")
        tid(page, "km-erstattung").click()
        expect(tid(page, "erwartung-betrag")).to_have_value("100,00" if mobil else "150,00")
        expect(tid(page, "erwartung-kategorie")).to_have_value(f"unter-{reise}")
        expect(tid(page, "erwartung-richtung")).to_have_count(0)      # steht fest: Eingang
        tid(page, "erwartung-haendler").fill("Musterwerk GmbH")
        tid(page, "erwartung-datum").fill("2024-06-15")
        tid(page, "erwartung-frist").fill("2024-07-31")
        _bild(page, f"dialog-{'handy' if mobil else 'desktop'}")
        tid(page, "erwartung-ok").click()
        marke = tid(page, f"erstattung-marke-{bahn}")
        expect(marke).to_have_attribute("data-stand", "offen")
        _bild(page, f"blatt-{'handy' if mobil else 'desktop'}")
        (e,) = _get(url + "/api/erwartungen")["eintraege"]
        assert e["erstattung"]["auslage_ids"] == ([bahn] if mobil else [bahn, hotel])
        kat = next(k for k in _get(url + "/api/konten") if k["id"] == e["erstattung"]["kategorie_id"])
        assert (kat["name"], kat["eltern_id"]) == ("Erstattung", reise)

        # Der Eingang kommt; die Marke führt zur Erstattung, dort wird er zugeordnet
        eingang = buchen("2024-06-28", e["betrag"], "Musterwerk Reisekosten")
        marke.click()
        expect(tid(page, "erwartung-auslagen")).to_contain_text("Bahnfahrt")
        _bild(page, f"details-{'handy' if mobil else 'desktop'}")
        tid(page, f"kandidat-zuordnen-{eingang}").click()
        expect(tid(page, "erwartet-leer")).to_be_visible()
        page.goto(url + f"/konten/{giro}")
        bereit(page, "konto")
        expect(tid(page, f"erstattung-marke-{bahn}")).to_have_attribute("data-stand", "erstattet")

        # freier Eintrag ohne Ausgaben, etwa von Bekannten; Übersicht und Menü zeigen ihn auch ohne Mail-Abgleich
        page.goto(url + "/erwartet")
        bereit(page, "erwartet")
        expect(tid(page, "erwartet-abgleichen")).to_be_hidden()
        tid(page, "erwartet-neu").click()
        expect(tid(page, "erwartung-kategorie")).to_be_hidden()
        tid(page, "erwartung-richtung").select_option("eingang")
        expect(tid(page, "erwartung-kategorie")).to_be_visible()
        tid(page, "erwartung-haendler").fill("Erika Beispiel")
        tid(page, "erwartung-betrag").fill("25,00")
        tid(page, "erwartung-ok").click()
        expect(tid(page, "erwartet-tabelle")).to_contain_text("Erika Beispiel")
        _bild(page, f"liste-{'handy' if mobil else 'desktop'}")
        page.goto(url + "/")
        bereit(page, "uebersicht")
        expect(tid(page, "kachel-erwartet")).to_contain_text("1 offen")


def test_antrag_als_datei_und_aus_paperless(tmp_path, browser):
    from kontor.plugins.paperless import MockPaperless

    from .test_dokumente_eigen import PDF
    antrag = tmp_path / "Antrag.pdf"
    antrag.write_bytes(PDF)
    with server(tmp_path, daten=False, mail_abgleich=False) as (url, _), \
            seite(browser, url, erfolgsmeldung=False, **DESKTOP) as page:
        giro = _post(url + "/api/konten", name="Giro", art="girokonto")["id"]
        reise = _post(url + "/api/konten", name="Reisekosten", art="aufwand")["id"]
        with httpx.Client(trust_env=False) as c:
            r = c.put(url + "/api/paperless", json={"url": "http://paperless.example.invalid", "token": "t",
                                                    "kontor_url": "https://kontor.example.invalid"})
            assert r.status_code == 200, r.text
            c.post(url + "/api/paperless/abgleich")
        pid = MockPaperless(next(tmp_path.glob("**/*.paperless-mock"))).anlegen("Reisekostenantrag", PDF + b"x", "r.pdf")

        # beim Anlegen: eine Datei und ein Dokument aus Paperless
        page.goto(url + "/erwartet")
        bereit(page, "erwartet")
        tid(page, "erwartet-neu").click()
        tid(page, "erwartung-richtung").select_option("eingang")
        tid(page, "erwartung-haendler").fill("Musterwerk GmbH")
        tid(page, "erwartung-betrag").fill("100,00")
        tid(page, "erwartung-datum").fill("2024-06-15")
        tid(page, "erwartung-unterlagen-datei").set_input_files(str(antrag))
        tid(page, "erwartung-aus-paperless").click()
        tid(page, f"paperless-dokument-{pid}").click()
        expect(tid(page, "erwartung-aus-paperless-liste")).to_contain_text("Reisekostenantrag")
        _bild(page, "antrag-dialog")
        tid(page, "erwartung-ok").click()
        expect(tid(page, "erwartet-tabelle").locator(".sym-klammer")).to_have_count(1)
        # Die Klammer steht schon nach der Datei da; das Dokument aus Paperless folgt als zweite Anfrage
        expect(tid(page, "erwartet-tabelle").get_by_role("img", name="2 Unterlage(n)")).to_be_visible()
        (e,) = _get(url + "/api/erwartungen")["eintraege"]

        # Einzelheiten: beide Unterlagen; der Link aus Paperless führt zur Erstattung
        page.goto(f"{url}/paperless/{pid}")
        tid(page, f"paperless-zur-erwartung-{e['id']}").click()
        expect(tid(page, "erwartung-unterlagen")).to_have_attribute("data-anzahl", "2")
        with page.expect_file_chooser() as wahl:
            tid(page, "erwartung-dokument-anhaengen").click()
        zweite = tmp_path / "Beleg.pdf"
        zweite.write_bytes(PDF + b"y")
        wahl.value.set_files(str(zweite))
        expect(tid(page, "erwartung-unterlagen")).to_have_attribute("data-anzahl", "3")
        _bild(page, "antrag-details")
        beleg = next(d["id"] for d in _get(url + f"/api/erwartungen/{e['id']}")["belege"] if d["dateiname"] == "Beleg.pdf")
        tid(page, f"erwartung-dokument-entfernen-{beleg}").click()
        expect(tid(page, "erwartung-unterlagen")).to_have_attribute("data-anzahl", "2")

        # Zuordnen: beide hängen an der Buchung
        b = _post(url + "/api/buchungen", datum="2024-06-28", verwendungszweck="Musterwerk", splits=[
            {"konto_id": giro, "betrag": 10000}, {"konto_id": reise, "betrag": -10000}])["id"]
        page.goto(url + f"/erwartet?id={e['id']}")
        tid(page, f"kandidat-zuordnen-{b}").click()
        expect(tid(page, "erwartet-leer")).to_be_visible()
        assert len(_get(url + f"/api/buchungen/{b}")["belege"]) == 2
        page.goto(url + f"/konten/{giro}")
        bereit(page, "konto")
        expect(tid(page, f"beleg-marke-{b}")).to_have_attribute("data-anzahl", "2")
