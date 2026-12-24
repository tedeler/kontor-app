"""Browser-Rauchtest des Shares auf der Seite Sicherungspunkte (Feature ``sicherung-smb``, D-341): einrichten
(Art ``verzeichnis``, Verbindung prüfen, speichern), Stand in der Kachel, Marke je Punkt, Wiederherstellen aus dem
Share mit Probelauf und Einspielen; dazu das SMB-Formular ohne Passwortanzeige. Desktop und Handy."""

from __future__ import annotations

import pytest

from .test_browser import DESKTOP, HANDY, bereit, browser, seite, server, tid  # noqa: F401 (Fixture)

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect


def _server(tmp_path):
    return server(tmp_path, sicherung_verzeichnis=tmp_path / "sicherungen",
                  geheimnis_schluessel_datei=tmp_path / "schluessel")


def test_share_einrichten_und_wiederherstellen(tmp_path, browser):
    share = tmp_path / "nas"
    share.mkdir()
    with _server(tmp_path) as (url, _), seite(browser, url, **DESKTOP) as page:
        page.goto(url + "/sicherung")
        bereit(page, "sicherung")
        kachel = tid(page, "sicherung-share")
        expect(kachel).to_contain_text("Kein Share eingerichtet")
        expect(tid(page, "sp-herstellen-hinweis")).to_contain_text("kontor-herstellen.py")   # D-343
        tid(page, "share-einrichten").click()
        dlg = tid(page, "share-dialog")
        expect(tid(dlg, "share-server")).to_be_visible()                  # SMB ist die Vorgabe
        tid(dlg, "share-art-verzeichnis").check()
        expect(tid(dlg, "share-server")).to_be_hidden()
        tid(dlg, "share-verzeichnis").fill(str(tmp_path / "fehlt"))
        tid(dlg, "share-pruefen").click()
        expect(tid(dlg, "share-pruefung").locator("[data-ok]")).to_have_attribute("data-ok", "nein")
        tid(dlg, "share-verzeichnis").fill(str(share))
        tid(dlg, "share-pruefen").click()
        expect(tid(dlg, "share-pruefung").locator("[data-ok]")).to_have_attribute("data-ok", "ja")
        tid(dlg, "share-speichern").click()
        expect(dlg).to_be_hidden()
        expect(tid(page, "share-ziel")).to_have_text(str(share))
        # ein Punkt von Hand wird übertragen und trägt die Marke „auf dem Share“
        tid(page, "sicherung-anlegen").click()
        tid(page, "punkt-anlegen-name").fill("Vor dem Umbau")
        tid(page, "punkt-anlegen-ok").click()
        tid(page, "share-spiegeln").click()
        expect(tid(page, "sicherung-share")).to_have_attribute("data-zustand", "ok")
        expect(page.locator('[data-testid^="punkt-share-"]')).to_have_count(1)
        page.screenshot(path=str(tmp_path / "seite.png"), full_page=True)
        # wiederherstellen: diese Installation mit einem Punkt; Einspielen nach Rückfrage
        tid(page, "share-wiederherstellen").click()
        w = tid(page, "share-wiederherstellen-dialog")
        expect(tid(w, "share-ablagen")).to_have_attribute("data-geladen", "ja")
        expect(w.locator(".share-ablage")).to_have_count(1)
        expect(w.locator(".share-ablage")).to_contain_text("Diese Installation")
        expect(w.locator('[data-testid^="share-punkt-"]')).to_have_count(1)
        w.locator('[data-testid^="share-einspielen-"]').click()
        expect(tid(w, "share-wirkung")).to_contain_text("entspricht dem aktuellen Bestand")
        page.screenshot(path=str(tmp_path / "wiederherstellen.png"))


def test_wiederherstellen_auf_dem_handy_lesbar(tmp_path, browser):
    """Die Bezeichnung eines Punkts darf im schmalen Fenster nicht buchstabenweise umbrechen."""
    share = tmp_path / "nas"
    share.mkdir()
    schmal = {**HANDY, "viewport": {"width": 360, "height": 800}}
    with _server(tmp_path) as (url, _), seite(browser, url, **schmal) as page:
        page.goto(url + "/sicherung")
        bereit(page, "sicherung")
        tid(page, "share-einrichten").click()
        dlg = tid(page, "share-dialog")
        tid(dlg, "share-art-verzeichnis").check()
        tid(dlg, "share-verzeichnis").fill(str(share))
        tid(dlg, "share-speichern").click()
        expect(dlg).to_be_hidden()
        tid(page, "sicherung-anlegen").click()
        tid(page, "punkt-anlegen-ok").click()
        tid(page, "share-spiegeln").click()
        expect(tid(page, "sicherung-share")).to_have_attribute("data-zustand", "ok")
        tid(page, "share-wiederherstellen").click()
        w = tid(page, "share-wiederherstellen-dialog")
        zeile = w.locator('[data-testid^="share-punkt-"]').first
        expect(zeile).to_be_visible()
        while tid(page, "meldung-schliessen").count():                    # Meldungen verdecken sonst das Fenster
            tid(page, "meldung-schliessen").first.click()
        page.screenshot(path=str(tmp_path / "wiederherstellen-handy.png"))
        titel = zeile.locator(".pr-titel").bounding_box()
        zeit = zeile.locator(".pr-zeit").bounding_box()
        assert titel["height"] < 50 and titel["width"] > 100, titel      # höchstens zwei Zeilen, nicht ein Buchstabe breit
        assert abs(titel["y"] - zeit["y"]) < 12, (titel, zeit)             # Zeit und Bezeichnung nebeneinander
        fenster = w.bounding_box()
        for k in zeile.locator(".pr-aktion").all():
            b = k.bounding_box()
            assert b["x"] >= fenster["x"] and b["x"] + b["width"] <= fenster["x"] + fenster["width"], b
        assert zeile.bounding_box()["height"] < 130


def test_smb_formular_zeigt_kein_passwort(tmp_path, browser):
    with _server(tmp_path) as (url, config), seite(browser, url, **HANDY) as page:
        from fastapi.testclient import TestClient

        from kontor.app import create_app

        r = TestClient(create_app(config)).put("/api/sicherung/share", json={"art": "smb", "server": "nas.example.invalid",
                                                     "freigabe": "Sicherung", "benutzer": "kontor",
                                                     "passwort": "Nur-Test-Passwort-9"})
        assert r.status_code == 200
        page.goto(url + "/sicherung")
        bereit(page, "sicherung")
        expect(tid(page, "share-ziel")).to_have_text(r"\\nas.example.invalid\Sicherung")
        tid(page, "share-einrichten").click()
        dlg = tid(page, "share-dialog")
        expect(tid(dlg, "share-freigabe")).to_have_value("Sicherung")
        expect(tid(dlg, "share-passwort")).to_have_value("")
        expect(tid(dlg, "share-passwort")).to_have_attribute("placeholder", "gespeichert – leer lassen, um es zu behalten")
        assert "Nur-Test-Passwort-9" not in page.content()
        page.screenshot(path=str(tmp_path / "handy.png"), full_page=True)
