"""Browsertests zum Feature „einnahmen-ausgaben“ (D-338): neu gestalteter Bericht „Einnahmen und Ausgaben“ und eigener
Bericht „Kontostand“. Erwartungswerte sind aus den angelegten Buchungen von Hand gerechnet."""

from __future__ import annotations

import datetime as dt

import httpx

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, server, tid  # noqa: F401


def _daten(url):
    c = httpx.Client(base_url=url)

    def konto(name, art, eltern=None):
        r = c.post("/api/konten", json={"name": name, "art": art, "eltern_id": eltern})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    k = {"giro": konto("Giro", "girokonto"), "spar": konto("Sparbuch", "sparkonto"), "kredit": konto("Autokredit", "kreditkonto"),
         "wohnen": konto("Wohnen", "aufwand"), "essen": konto("Essen", "aufwand"), "freizeit": konto("Freizeit", "aufwand"),
         "lohn": konto("Lohn", "ertrag")}
    k["miete"] = konto("Miete", "aufwand", k["wohnen"])
    k["strom"] = konto("Strom", "aufwand", k["wohnen"])

    def buchen(art, datum, betrag, kategorie, konto_id=None):
        r = c.post("/api/buchungen/erfassen", json={"art": art, "datum": datum, "konto_id": konto_id or k["giro"], "betrag": betrag,
                                                     "empfaenger_name": "Fiktiv", "kategorie_id": k[kategorie]})
        assert r.status_code == 201, r.text

    for m in range(1, 7):
        buchen("ausgabe", f"2024-{m:02d}-01", 80_000, "miete")
        buchen("einnahme", f"2024-{m:02d}-02", 250_000, "lohn")
        for t in (5, 12):
            buchen("ausgabe", f"2024-{m:02d}-{t:02d}", 4_000 + m * 100, "essen")
    for m in (5, 6):
        buchen("ausgabe", f"2024-{m:02d}-20", 5_000, "strom")
    buchen("ausgabe", "2024-05-25", 1_000, "freizeit")
    buchen("ausgabe", "2024-03-01", 30_000, "freizeit", konto_id=k["kredit"])
    return k


def _betrag(el):
    return int(el.locator("[data-betrag]").first.get_attribute("data-betrag"))


def test_kacheln_vergleich_kategorien_und_export(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False, mock_heute=dt.date(2024, 6, 15)) as (url, _), seite(browser, url, **DESKTOP) as page:
        k = _daten(url)
        fehler = []
        page.on("pageerror", lambda e: fehler.append(str(e)))
        page.goto(f"{url}/berichte?von=2024-05-01&bis=2024-05-31")
        bereit(page, "berichte")
        expect(tid(page, "mb-stand")).to_contain_text("Mai 2024")
        expect(tid(page, "mb-stand")).to_contain_text("Verglichen mit Apr 2024")
        ausgaben = 80_000 + 5_000 + 1_000 + 2 * 4_500
        assert _betrag(tid(page, "ea-kachel-einnahmen")) == 250_000
        assert _betrag(tid(page, "ea-kachel-ausgaben")) == ausgaben
        assert _betrag(tid(page, "ea-kachel-saldo")) == 250_000 - ausgaben
        # April: 80 000 + 2 · 4 400 = 88 800 → (95 000 − 88 800) / 88 800 = 7 % mehr
        expect(tid(page, "ea-delta-ausgaben")).to_have_text("▲ 7 % mehr als im Vorzeitraum")
        expect(tid(page, "ea-delta-ausgaben")).to_have_class("mb-delta mb-mehr")
        expect(tid(page, "ea-delta-einnahmen")).to_have_text("● wie im Vorzeitraum")
        expect(tid(page, "ea-kachel-offen")).to_have_count(0)                # nichts unkategorisiert

        # Kategorien: Wohnen enthält Miete und Strom; bei drei Hauptkategorien eingeklappt
        t = tid(page, "ea-ausgaben-tabelle")
        wohnen = tid(page, f"ea-ausgaben-tabelle-{k['wohnen']}")
        expect(wohnen).to_have_attribute("data-betrag", "85000")
        reihenfolge = t.locator("tbody tr.mb-ebene-0").evaluate_all("(z) => z.map((r) => Number(r.dataset.id))")
        assert reihenfolge == [k["wohnen"], k["essen"], k["freizeit"]]
        miete = tid(page, f"ea-ausgaben-tabelle-{k['miete']}")
        expect(miete).to_be_hidden()
        knopf = tid(page, f"ea-ausgaben-tabelle-auf-{k['wohnen']}")
        knopf.click()
        expect(knopf).to_have_attribute("aria-expanded", "true")
        expect(miete).to_be_visible()
        expect(miete).to_have_attribute("data-betrag", "80000")
        expect(tid(page, f"ea-ausgaben-tabelle-{k['strom']}")).to_be_visible()
        knopf.click()
        expect(miete).to_be_hidden()
        expect(wohnen).to_contain_text("▲ 50,00 €")                         # Strom kam im Mai dazu
        # nur eine Einnahmen-Kategorie
        expect(tid(page, "ea-einnahmen-tabelle").locator("tbody tr")).to_have_count(1)

        # Klick auf eine Zeile zeigt ihre Buchungen; Summe wie in der Tabelle
        wohnen.click()
        expect(tid(page, "mb-buchungen-dialog")).to_be_visible()
        expect(tid(page, "mb-dialog-summe")).to_have_text("2 Buchungen, zusammen 850,00 €.")
        tid(page, "mb-dialog-schliessen").click()
        tid(page, f"ea-einnahmen-tabelle-{k['lohn']}").click()
        expect(tid(page, "mb-dialog-summe")).to_have_text("1 Buchung, zusammen 2.500,00 €.")
        tid(page, "mb-dialog-schliessen").click()

        tid(page, "bericht-export").locator("summary").click()
        expect(tid(page, "export-csv")).to_have_attribute("href", "/api/export/buchungen.csv?von=2024-05-01&bis=2024-05-31")
        expect(tid(page, "export-pdf")).to_have_attribute("href", "/api/export/buchungen.pdf?von=2024-05-01&bis=2024-05-31")
        assert not fehler, fehler


def test_zeitraum_waehlen_und_blaettern(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False, mock_heute=dt.date(2024, 6, 15)) as (url, _), seite(browser, url, **DESKTOP) as page:
        _daten(url)
        page.goto(f"{url}/berichte")
        bereit(page, "berichte")
        expect(tid(page, "bericht-zeitraum")).to_have_value("12monate")
        expect(tid(page, "mb-stand")).to_contain_text("Jul 2023 – Jun 2024 (Stand 15.06.2024)")
        expect(tid(page, "bericht-vor")).to_be_disabled()
        expect(tid(page, "bericht-ea-diagramm")).to_have_attribute("data-perioden", "12")
        tid(page, "bericht-zeitraum").select_option("vormonat")
        bereit(page, "berichte")
        assert page.url.endswith("/berichte?art=uebersicht&zeitraum=vormonat"), page.url
        expect(tid(page, "mb-stand")).to_contain_text("Mai 2024.")
        expect(tid(page, "bericht-ea-diagramm")).to_have_attribute("data-perioden", "5")   # automatisch: Wochen
        tid(page, "bericht-zurueck").click()
        bereit(page, "berichte")
        assert "von=2024-04-01&bis=2024-04-30" in page.url
        expect(tid(page, "bericht-zeitraum")).to_have_value("eigen")
        expect(tid(page, "bericht-von")).to_have_value("2024-04-01")
        tid(page, "bericht-vor").click()
        bereit(page, "berichte")
        assert "von=2024-05-01&bis=2024-05-31" in page.url
        tid(page, "bericht-intervall-jahr").click()
        bereit(page, "berichte")
        assert "intervall=jahr" in page.url
        expect(tid(page, "bericht-ea-diagramm")).to_have_count(0)            # eine Periode: kein Diagramm, aber ein Hinweis
        expect(tid(page, "ea-verlauf-leer")).to_contain_text("nur ein Jahr")
        tid(page, "bericht-zeitraum").select_option("jahr")
        bereit(page, "berichte")
        expect(tid(page, "bericht-ea-diagramm")).to_have_count(0)
        tid(page, "bericht-intervall-auto").click()                         # die Einteilung bleibt wählbar
        bereit(page, "berichte")
        assert "intervall" not in page.url
        expect(tid(page, "bericht-ea-diagramm")).to_have_attribute("data-perioden", "12")
        tid(page, "ea-zahlen").locator("summary").click()
        tid(page, "bericht-ea-zeile-2").click()
        bereit(page, "berichte")
        assert "von=2024-03-01&bis=2024-03-31" in page.url
        assert _betrag(tid(page, "ea-kachel-ausgaben")) == 80_000 + 2 * 4_300 + 30_000    # Kredit zählt (alle Konten)


def test_kontostand_vorgabe_ohne_kredite(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False, mock_heute=dt.date(2024, 6, 15)) as (url, _), seite(browser, url, **DESKTOP) as page:
        k = _daten(url)
        page.goto(f"{url}/berichte?art=kontostand&zeitraum=jahr")
        bereit(page, "berichte")
        kopf = tid(page, "bericht-tabelle").locator("thead th")
        expect(kopf).to_have_text(["Stichtag", "Giro", "Sparbuch", "Summe"])
        expect(tid(page, "bericht-diagramm")).to_have_attribute("data-reihen", "2")
        giro = 6 * (250_000 - 80_000 - 2 * 4_000) - 2 * 100 * sum(range(1, 7)) - 10_000 - 1_000
        assert _betrag(tid(page, "ks-kachel-ende")) == giro
        tid(page, "mb-konten").locator("summary").click()
        tid(page, f"mb-konto-{k['kredit']}").check()
        bereit(page, "berichte")
        expect(kopf).to_have_text(["Stichtag", "Giro", "Sparbuch", "Autokredit", "Summe"])
        assert "konto=" in page.url


def test_handy_ohne_waagerechtes_rollen(tmp_path, browser):  # noqa: F811
    with server(tmp_path, daten=False, mock_heute=dt.date(2024, 6, 15)) as (url, _), seite(browser, url, **HANDY) as page:
        _daten(url)
        fehler = []
        page.on("pageerror", lambda e: fehler.append(str(e)))
        for adresse in ("/berichte", "/berichte?von=2024-05-01&bis=2024-05-31", "/berichte?art=kontostand"):
            page.goto(url + adresse)
            bereit(page, "berichte")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), adresse
            ueber = page.evaluate("[...document.querySelectorAll('.mb-karte')].filter(el => el.scrollWidth > el.clientWidth + 1)"
                                  ".map(el => el.dataset.testid)")
            assert not ueber, f"{adresse}: {ueber} läuft über"
        assert not fehler, fehler
