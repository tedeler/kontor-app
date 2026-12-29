"""Browser-Rauchtest Feature `datenschutz-modus` (D-367): Knopf in der Kopfzeile, verschwommene Werte ohne echte Zahl im
Dokument, Antippen fragt nach der Sperr-PIN, zweite PIN auf der Sperrseite. Handybreite, synthetische Werte."""

from __future__ import annotations

import time

import pytest

from .test_browser import HANDY, bereit, browser, seite, server, tid  # noqa: F401 (Fixture)

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect
PASSWORT = "Synthetisch-Haushalt-2026"
GEHALT = 312_345

ANLEGEN = """async (gehalt) => {
  const pruefe = (r) => { if (!r.id) throw new Error(JSON.stringify(r)); return r.id; };
  const csrf = (await (await fetch("/api/anmeldung")).json()).csrf_token;
  const ruf = async (pfad, koerper) => pruefe(await (await fetch(pfad, { method: "POST", body: JSON.stringify(koerper),
    headers: { "Content-Type": "application/json", "X-Kontor-CSRF": csrf } })).json());
  const giro = await ruf("/api/konten", { name: "Privat-Giro", art: "girokonto" });
  const lohn = await ruf("/api/konten", { name: "Privat-Gehalt", art: "ertrag" });
  const essen = await ruf("/api/konten", { name: "Privat-Essen", art: "aufwand" });
  const buche = (betrag, gegen, zweck) => ruf("/api/buchungen", { datum: "2026-02-03", verwendungszweck: zweck,
    splits: [{ konto_id: giro, betrag }, { konto_id: gegen, betrag: -betrag }] });
  await buche(gehalt, lohn, "Lohn");
  await buche(-4210, essen, "Markt");
  return giro;
}"""


def _tippen(page, pin):
    for z in pin:
        tid(page, f"geraet-sperre-taste-{z}").click()


def _pin(page, art, pin):
    for feld in ("neu", "wiederholen"):
        tid(page, f"{art}-{feld}").fill(pin)
    tid(page, f"{art}-festlegen").click()
    expect(tid(page, f"{art}-status")).to_have_attribute("data-gesetzt", "ja")


def test_datenschutzmodus(tmp_path, browser, monkeypatch):  # noqa: F811
    from kontor import geraetesperre
    from kontor.anmeldung import passwort_setzen

    uhr = {"t": time.time()}
    monkeypatch.setattr(geraetesperre, "jetzt", lambda: uhr["t"])
    with server(tmp_path, anmeldung=True) as (url, config), seite(browser, url, **HANDY) as page:
        passwort_setzen(config, PASSWORT)
        modus = page.locator("html")
        page.goto(url + "/")
        tid(page, "anmeldung-passwort").fill(PASSWORT)
        tid(page, "anmeldung-passwort").press("Enter")
        bereit(page, "uebersicht")
        giro = page.evaluate(ANLEGEN, GEHALT)

        # Ohne Sperr-PIN führt der Knopf zu den Einstellungen: sonst gäbe es keinen Rückweg
        tid(page, "datenschutz-knopf").click()
        bereit(page, "einstellungen")
        expect(modus).to_have_attribute("data-datenschutz", "nein")
        expect(tid(page, "datenschutz-pin-festlegen")).to_be_disabled()
        _pin(page, "geraete-pin", "4711")
        _pin(page, "datenschutz-pin", "0815")

        # Knopf: sofort um, ohne PIN
        page.goto(f"{url}/konten/{giro}")
        bereit(page, "konto")
        expect(page.locator(f"[data-feld=betrag][data-betrag='{GEHALT}']")).to_be_visible()
        tid(page, "datenschutz-knopf").click()
        expect(modus).to_have_attribute("data-datenschutz", "ja")
        bereit(page, "konto")
        verdeckt = page.locator("[data-feld=betrag].geschuetzt")
        expect(verdeckt).to_have_count(1)
        expect(page.locator("[data-feld=betrag][data-betrag='-4210']")).to_be_visible()
        inhalt = page.content()
        assert str(GEHALT) not in inhalt and "3.123,45" not in inhalt      # nichts zum Entschärfen im Dokument

        # Antippen fragt nach der Sperr-PIN; die Datenschutz-PIN genügt nicht, Zurück bleibt im Modus
        verdeckt.click()
        expect(tid(page, "geraet-sperre")).to_contain_text("Volle Anzeige")
        _tippen(page, "0815")
        expect(tid(page, "geraet-sperre-fehler")).to_contain_text("Datenschutz-PIN")
        tid(page, "geraet-sperre-zurueck").click()
        expect(tid(page, "geraet-sperre")).to_have_count(0)
        expect(modus).to_have_attribute("data-datenschutz", "ja")
        expect(verdeckt).to_be_visible()

        # Nach Betrag sortieren verriete die Reihenfolge der Gehälter: Rückfrage, danach gilt die bisherige Sortierung
        page.goto(f"{url}/konten/{giro}")
        bereit(page, "konto")
        tid(page, "spalte-betrag").click()
        expect(tid(page, "geraet-sperre-grund")).to_contain_text("Beträgen")
        tid(page, "geraet-sperre-zurueck").click()
        expect(tid(page, "geraet-sperre")).to_have_count(0)
        assert "betrag" not in page.url
        expect(verdeckt).to_be_visible()

        # Ganze Bereiche: Platzhalter statt Bericht
        page.goto(url + "/berichte?art=vermoegen")
        tid(page, "geschuetzt-flaeche").click()
        _tippen(page, "4711")
        expect(modus).to_have_attribute("data-datenschutz", "nein")
        expect(tid(page, "mb-kachel-netto")).to_be_visible()

        # Sperrseite: die eingegebene PIN entscheidet
        uhr["t"] += 400
        page.reload()
        expect(tid(page, "geraet-sperre")).to_contain_text("Kontor ist gesperrt")
        _tippen(page, "0815")
        expect(tid(page, "geschuetzt-flaeche")).to_be_visible()
        expect(modus).to_have_attribute("data-datenschutz", "ja")

        # Sperrt das Gerät, während die Frage nach der vollen Anzeige offen ist, führt Zurück nicht daran vorbei
        tid(page, "datenschutz-knopf").click()
        uhr["t"] += 400
        tid(page, "geraet-sperre-zurueck").click()
        expect(tid(page, "geraet-sperre")).to_contain_text("Kontor ist gesperrt")
        _tippen(page, "4711")
        expect(modus).to_have_attribute("data-datenschutz", "nein")
        expect(tid(page, "mb-kachel-netto")).to_be_visible()
