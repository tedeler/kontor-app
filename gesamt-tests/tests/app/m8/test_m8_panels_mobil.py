"""M8: Panels mit gespeichertem Layout (oberflaeche.md 15; K 5; E-141) und mobile Bedienung mit Gesten
(oberflaeche.md 16; K 5, K 14; E-145; T 19: lange Berührung und Wischgesten)."""

from __future__ import annotations

import json

import pytest

from tests.hilfen import m8
from tests.hilfen.m8 import (ausgewaehlt, lange_beruehrung, maus_ziehen_um, oeffnen, tid, tippen,
                             wischen, zeile)

pytestmark = pytest.mark.browser
expect = pytest.importorskip("playwright.sync_api", reason="Browsertests übersprungen: Playwright fehlt").expect


@pytest.fixture
def daten(starte_server):
    server = starte_server()
    erw, ids = m8.oberflaeche(server)
    return server, erw, ids


def _konto(seite, server, kid):
    oeffnen(seite, server, f"/konten/{kid}", seitenname="konto")
    reihen = m8.rest_liste(server.api, kid)
    m8.warte_liste(seite, reihen)
    return reihen


def _breite(seite, p) -> float:
    return tid(seite, f"panel-{p}").bounding_box()["width"]


def _layout(seite):
    roh = seite.evaluate("() => localStorage.getItem('kontor.layout')")
    return json.loads(roh) if roh else None


def _pruefe_trenner(seite, p):
    g = tid(seite, f"panel-groesse-{p}")
    expect(g).to_have_attribute("role", "separator")
    expect(g).to_have_attribute("aria-orientation", "vertical")
    expect(g).to_have_attribute("aria-valuemin", "160")
    expect(g).to_have_attribute("aria-valuemax", "600")
    wert = int(g.get_attribute("aria-valuenow"))
    assert abs(wert - _breite(seite, p)) <= 1, (wert, _breite(seite, p))
    return wert


# ------------------------------------------------------------------ Panels (15)
def test_vorgaben(daten, neue_seite):
    """D-265: nur noch das Panel „Einzelheiten“ (rechts, 320 px); die Liste steht links davon."""
    server, erw, ids = daten
    seite = neue_seite(server)
    _konto(seite, server, ids.konto[erw["m8"]["konten"]["giro"]])
    expect(tid(seite, "panel-kategorien")).to_have_count(0)
    panel = tid(seite, "panel-details")
    expect(panel).to_have_attribute("data-bereich", "rechts")
    expect(panel).to_have_attribute("data-eingeklappt", "nein")
    assert abs(_breite(seite, "details") - 320) <= 1, _breite(seite, "details")
    assert _pruefe_trenner(seite, "details") == 320
    expect(tid(seite, "bereich-rechts").get_by_test_id("panel-details")).to_be_visible()
    liste = tid(seite, "buchungsliste").bounding_box()
    assert liste["x"] < panel.bounding_box()["x"]


def test_groesse_aendern_und_speichern(daten, neue_seite):
    """D-265: geprüft am Griff der Einzelheiten (rechts angedockt: nach links ziehen = breiter)."""
    server, erw, ids = daten
    seite = neue_seite(server)
    _konto(seite, server, ids.konto[erw["m8"]["konten"]["giro"]])
    maus_ziehen_um(seite, tid(seite, "panel-groesse-details"), -80)
    m8.warte_bis(lambda: abs(_breite(seite, "details") - 400) <= 2, text="rechtes Panel 400 px")
    maus_ziehen_um(seite, tid(seite, "panel-groesse-details"), 1000)       # Untergrenze
    m8.warte_bis(lambda: abs(_breite(seite, "details") - 160) <= 2, text="rechtes Panel 160 px")
    maus_ziehen_um(seite, tid(seite, "panel-groesse-details"), -100)
    m8.warte_bis(lambda: abs(_breite(seite, "details") - 260) <= 2, text="rechtes Panel 260 px")
    d = _pruefe_trenner(seite, "details")
    lay = _layout(seite)
    assert lay["version"] == 1
    assert lay["panels"]["details"]["breite"] == d
    seite.reload()
    m8.warte_geladen(seite, "konto")
    assert abs(_breite(seite, "details") - d) <= 1


def test_groesse_per_tastatur(daten, neue_seite):
    server, erw, ids = daten
    seite = neue_seite(server)
    _konto(seite, server, ids.konto[erw["m8"]["konten"]["giro"]])
    # D-265: das Panel Kategorien gibt es nicht mehr; geprüft wird der Griff der Einzelheiten (rechts angedockt)
    g = tid(seite, "panel-groesse-details")
    g.focus()
    seite.keyboard.press("ArrowLeft")
    seite.keyboard.press("ArrowLeft")
    expect(g).to_have_attribute("aria-valuenow", "352")
    seite.keyboard.press("ArrowRight")
    expect(g).to_have_attribute("aria-valuenow", "336")
    seite.keyboard.press("Home")
    expect(g).to_have_attribute("aria-valuenow", "160")
    seite.keyboard.press("ArrowRight")
    expect(g).to_have_attribute("aria-valuenow", "160")
    seite.keyboard.press("End")
    expect(g).to_have_attribute("aria-valuenow", "600")


def test_einklappen_und_speichern(daten, neue_seite):
    server, erw, ids = daten
    seite = neue_seite(server)
    _konto(seite, server, ids.konto[erw["m8"]["konten"]["giro"]])
    knopf = tid(seite, "panel-einklappen-details")
    expect(knopf).to_have_attribute("aria-expanded", "true")
    knopf.click()
    expect(tid(seite, "panel-details")).to_have_attribute("data-eingeklappt", "ja")
    expect(knopf).to_have_attribute("aria-expanded", "false")
    assert _breite(seite, "details") <= 48
    assert _layout(seite)["panels"]["details"]["eingeklappt"] is True
    seite.reload()
    m8.warte_geladen(seite, "konto")
    expect(tid(seite, "panel-details")).to_have_attribute("data-eingeklappt", "ja")
    tid(seite, "panel-einklappen-details").click()
    expect(tid(seite, "panel-details")).to_have_attribute("data-eingeklappt", "nein")
    assert abs(_breite(seite, "details") - 320) <= 1, "Breite bleibt beim Einklappen erhalten"


def test_verschieben_per_knopf(daten, neue_seite):
    """D-266: der Knopf im Kopf der Einzelheiten wechselt zwischen rechts und unten; der Ort bleibt gemerkt.
    (Vorher: Ziehen des Panelkopfs in eine Ablage und Panel Kategorien, entfallen mit D-265/D-266.)"""
    server, erw, ids = daten
    seite = neue_seite(server)
    _konto(seite, server, ids.konto[erw["m8"]["konten"]["giro"]])
    knopf = tid(seite, "panel-verschieben-details")
    expect(knopf).to_have_attribute("data-ziel", "unten")
    knopf.click()
    expect(tid(seite, "panel-details")).to_have_attribute("data-bereich", "unten")
    liste = tid(seite, "buchungsliste").bounding_box()
    assert tid(seite, "panel-details").bounding_box()["y"] > liste["y"], "unten = unter der Liste"
    assert _layout(seite)["panels"]["details"]["bereich"] == "unten"
    seite.reload()
    m8.warte_geladen(seite, "konto")
    expect(tid(seite, "panel-details")).to_have_attribute("data-bereich", "unten")
    tid(seite, "panel-verschieben-details").click()
    expect(tid(seite, "panel-details")).to_have_attribute("data-bereich", "rechts")
    seite.reload()
    m8.warte_geladen(seite, "konto")
    expect(tid(seite, "panel-details")).to_have_attribute("data-bereich", "rechts")


def test_falsch_gespeichertes_layout_und_zuruecksetzen(daten, neue_seite):
    server, erw, ids = daten
    seite = neue_seite(server)
    giro = ids.konto[erw["m8"]["konten"]["giro"]]
    _konto(seite, server, giro)
    seite.evaluate("() => localStorage.setItem('kontor.layout', '{kaputt')")
    seite.reload()
    m8.warte_geladen(seite, "konto")
    expect(tid(seite, "panel-details")).to_have_attribute("data-bereich", "rechts")   # Vorgabe (D-265)
    tid(seite, "panel-verschieben-details").click()
    expect(tid(seite, "panel-details")).to_have_attribute("data-bereich", "unten")
    tid(seite, "panel-einklappen-details").click()
    oeffnen(seite, server, "/einstellungen", seitenname="einstellungen")
    tid(seite, "layout-zuruecksetzen").click()
    m8.warte_bis(lambda: _layout(seite) is None or _layout(seite)["panels"]["details"]["bereich"] == "rechts")
    _konto(seite, server, giro)
    expect(tid(seite, "panel-details")).to_have_attribute("data-bereich", "rechts")
    expect(tid(seite, "panel-details")).to_have_attribute("data-eingeklappt", "nein")


def test_mobil_kein_andocken_layout_bleibt(daten, neue_seite):
    server, erw, ids = daten
    seite = neue_seite(server)
    giro = ids.konto[erw["m8"]["konten"]["giro"]]
    _konto(seite, server, giro)
    tid(seite, "panel-verschieben-details").click()   # D-265/D-266: Einzelheiten nach unten (kein Panel Kategorien)
    gespeichert = _layout(seite)
    seite.set_viewport_size({"width": 390, "height": 844})
    expect(tid(seite, "app")).to_have_attribute("data-layout", "mobil")
    expect(tid(seite, "panel-details")).to_be_hidden()
    assert _layout(seite) == gespeichert


# ------------------------------------------------------------------ mobil (16)
def test_kompakte_liste_und_details(daten, neue_seite):
    server, erw, ids = daten
    api = server.api
    seite = neue_seite(server, "handy")
    giro = ids.konto[erw["m8"]["konten"]["giro"]]
    r = _konto(seite, server, giro)
    expect(tid(seite, "buchungsliste")).to_have_attribute("data-kompakt", "ja")
    for bid in r[:10]:
        z = zeile(seite, bid)
        assert z.bounding_box()["height"] >= 44 - 0.5
        for feld in ("datum", "betrag", "kategorie"):
            expect(z.locator(f'[data-feld="{feld}"]')).to_be_visible()
        b = api.buchung_lesen(bid)
        if b["empfaenger"]:
            expect(z.locator('[data-feld="empfaenger"]')).to_be_visible()
    seite.wait_for_timeout(m8.LISTE_RUHE_MS)   # Gestenbedingung (D-281)
    m8.doppeltipp(seite, zeile(seite, r[0]).locator('[data-feld="betrag"]'))   # D-278: Doppeltipp öffnet
    d = tid(seite, "panel-details")
    expect(d).to_be_visible()
    expect(d).to_have_attribute("role", "dialog")
    for s in api.buchung_lesen(r[0])["splits"]:
        expect(d.get_by_test_id(f"details-split-{s['id']}")).to_be_visible()
    tid(seite, "details-schliessen").click()
    expect(d).to_be_hidden()


def test_wischen_rechts_bestaetigt(daten, neue_seite):
    """D-278 (oberflaeche.md 43, löst 36.4.1 ab): nach rechts wischen bestätigt als die gewählte Person, ohne Auswahl.
    Der Auswahlmodus beginnt über „Mehrfachauswahl“; darin schaltet Tippen um, die Leiste steht unten."""
    server, erw, ids = daten
    api = server.api
    seite = neue_seite(server, "handy")
    r = _konto(seite, server, ids.konto[erw["m8"]["konten"]["giro"]])
    # eine offene Buchung mit Kategorie (ohne Kategorie fragt der Wisch zuerst danach, D-260)
    offen = [bid for bid in r if api.buchung_lesen(bid)["status"] in ("importiert", "vorlaeufig")
             and api.buchung_lesen(bid)["kategorie_id"] is not None]
    assert offen, "Testdaten ohne offene Buchung mit Kategorie"
    wischen(seite, zeile(seite, offen[0]), "rechts")
    m8.warte_bis(lambda: api.buchung_lesen(offen[0])["status"] == "bestaetigt", text="bestätigt")
    assert any(t["name"].endswith("-Bestätigt") for t in api.buchung_lesen(offen[0])["tags"])
    assert ausgewaehlt(seite) == set()
    expect(tid(seite, "seite-konto")).to_have_attribute("data-ausstehend", "0")
    rueck = tid(seite, "wisch-rueckgaengig")   # 43 Nr. 1: drei Sekunden über der Zeile
    expect(rueck).to_be_hidden(timeout=8000)
    andere = [bid for bid in r if bid != offen[0]]
    # Auswahlmodus ausdrücklich (D-281)
    m8.auswahl_starten_mobil(seite, zeile(seite, andere[0]))
    expect(tid(seite, "mehrfach-leiste")).to_be_visible()
    seite.wait_for_timeout(m8.LISTE_RUHE_MS)
    tippen(seite, zeile(seite, andere[4]).locator('[data-feld="datum"]'))
    expect(zeile(seite, andere[4])).to_have_attribute("aria-selected", "true")
    tippen(seite, zeile(seite, andere[0]).locator('[data-feld="datum"]'))
    expect(zeile(seite, andere[0])).to_have_attribute("aria-selected", "false")
    assert ausgewaehlt(seite) == {andere[4]}
    expect(tid(seite, "auswahl-anzahl")).to_have_attribute("data-anzahl", "1")
    leiste = tid(seite, "mehrfach-leiste").bounding_box()
    assert leiste["y"] + leiste["height"] >= seite.viewport_size["height"] - 2, "Leiste am unteren Rand"


def test_wischen_links_setzt_kategorie_und_rueckgaengig(daten, neue_seite):
    server, erw, ids = daten
    api = server.api
    seite = neue_seite(server, "handy")
    r = _konto(seite, server, ids.konto[erw["m8"]["konten"]["giro"]])
    mobil = ids.konto[erw["m8"]["konten"]["mobilitaet"]]
    # nach der bekannten Wahrheit kategorisierbare Zeilen, nicht nach Listenposition (W-007, datenmodell.md 3.2)
    (einzeln,) = m8.kategorisierbare(erw, ids, r, ohne=(mobil,))
    paar = m8.kategorisierbare(erw, ids, r, 2, ohne=(mobil,), ab=r.index(einzeln) + 1)
    vorher = api.buchung_lesen(einzeln)
    wischen(seite, zeile(seite, einzeln), "links")
    expect(tid(seite, "kategorie-auswahl")).to_be_visible()
    tippen(seite, tid(seite, f"kategorie-option-{mobil}"))
    m8.warte_bis(lambda: api.buchung_lesen(einzeln)["kategorie_id"] == mobil)
    expect(zeile(seite, einzeln).locator('[data-feld="kategorie"]')).to_have_attribute("data-kategorie-id",
                                                                                        str(mobil))
    # D-290: die Zeile zeigt die Kategorie sofort; erst wenn Anfrage und Neuladen abgeschlossen sind, stehen die
    # Zeilen still (das Neuladen kann sie neu zeichnen, hier fällt ein Verdacht an anderen Buchungen weg)
    expect(tid(seite, "seite-konto")).to_have_attribute("data-ausstehend", "0")
    # Auswahlmodus (D-278: über das Kontextmenü, weitere Zeilen durch Tippen), dann Wischen nach links auf eine
    # ausgewählte Zeile: wirkt auf die Auswahl
    m8.auswahl_starten_mobil(seite, zeile(seite, paar[0]))
    tippen(seite, zeile(seite, paar[1]))
    wischen(seite, zeile(seite, paar[1]), "links")
    tippen(seite, tid(seite, f"kategorie-option-{mobil}"))
    m8.warte_bis(lambda: all(api.buchung_lesen(b)["kategorie_id"] == mobil for b in paar))
    # Rückgängig ohne Tastatur: Kopfzeile
    tippen(seite, tid(seite, "rueckgaengig-knopf"))
    m8.warte_bis(lambda: all(api.buchung_lesen(b)["kategorie_id"] != mobil for b in paar))
    assert api.buchung_lesen(einzeln)["kategorie_id"] == mobil
    assert vorher["kategorie_id"] != mobil


def test_mehrfachbearbeitung_mobil(daten, neue_seite):
    server, erw, ids = daten
    api = server.api
    seite = neue_seite(server, "handy")
    r = _konto(seite, server, ids.konto[erw["m8"]["konten"]["giro"]])
    m8.auswahl_starten_mobil(seite, zeile(seite, r[0]))   # D-278/D-281: Auswahl über „Mehrfachauswahl“
    for bid in r[1:3]:
        seite.wait_for_timeout(m8.LISTE_RUHE_MS)
        tippen(seite, zeile(seite, bid).locator('[data-feld="datum"]'))
    m8.warte_bis(lambda: ausgewaehlt(seite) == set(r[:3]), text="drei ausgewählt")
    tippen(seite, tid(seite, "mehrfach-tags"))
    tid(seite, "tag-auswahl-name").fill("Urlaub")
    tippen(seite, tid(seite, "tag-auswahl-hinzufuegen"))
    urlaub = ids.tag["kmy:G000001"]
    m8.warte_bis(lambda: all(urlaub in [t["id"] for t in api.buchung_lesen(b)["tags"]] for b in r[:3]))


def test_kategorie_verschieben_mobil(daten, neue_seite):
    server, erw, ids = daten
    api = server.api
    seite = neue_seite(server, "handy")
    oeffnen(seite, server, "/kategorien", seitenname="kategorien")
    kino = ids.konto[erw["m8"]["konten"]["kino"]]
    lange_beruehrung(seite, tid(seite, f"kategorie-{kino}"))
    tippen(seite, tid(seite, "km-konto-verschieben"))
    tippen(seite, tid(seite, "ziel-option-wurzel"))
    m8.warte_bis(lambda: next(k for k in api.konten() if k["id"] == kino)["eltern_id"] is None)
    expect(tid(seite, f"kategorie-{kino}")).to_have_attribute("aria-level", "1")


def test_kurzes_wischen_und_scrollen_ohne_wirkung(daten, neue_seite):
    server, erw, ids = daten
    seite = neue_seite(server, "handy")
    r = _konto(seite, server, ids.konto[erw["m8"]["konten"]["giro"]])
    wischen(seite, zeile(seite, r[1]), "rechts", weite=40)        # unter 80 px: keine Geste
    expect(tid(seite, "kategorie-auswahl")).to_have_count(0)
    assert ausgewaehlt(seite) == set()
