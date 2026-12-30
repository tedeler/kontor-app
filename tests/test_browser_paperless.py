"""Browsertests zum Feature „paperless“ (D-357): Einrichten, Übertragen, Auswahl aus Paperless, Link zurück zur Buchung."""

from __future__ import annotations

import re

import httpx
import pytest

from kontor.plugins.paperless import MockPaperless, PaperlessFehler

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, seite, tid  # noqa: F401
from .test_browser_befund_korrekturen import AXE
from .test_browser_dokumente import _oeffnen, umgebung  # noqa: F401
from .test_dokumente_eigen import PDF


def test_einrichten_uebertragen_verknuepfen_und_zurueck(umgebung, tmp_path):  # noqa: F811
    url, page, konten, zweck = umgebung
    bid, bid2 = zweck["Einkauf 3"], zweck["Einkauf 5"]
    with httpx.Client(trust_env=False) as c:
        c.post(f"{url}/api/dokumente?buchung_id={bid}", files={"datei": ("Rechnung.pdf", PDF, "application/pdf")})
    _oeffnen(page, url, konten["Giro"], bid)
    expect(page.get_by_text("noch in Kontor")).to_be_visible()
    # Einrichten: Rückfrage, weil schon Dokumente in Kontor liegen
    page.goto(url + "/einstellungen?bereich=daten")
    expect(tid(page, "paperless-stand")).to_contain_text("1 Dokument liegt noch in Kontor")
    tid(page, "paperless-einrichten").click()
    tid(page, "paperless-url").fill("http://paperless.example.invalid")
    tid(page, "paperless-token").fill("t")
    tid(page, "paperless-pruefen").click()
    expect(tid(page, "paperless-pruefung").locator("[data-ok=ja]")).to_be_visible()
    tid(page, "paperless-speichern").click()
    page.get_by_role("button", name="Speichern und übertragen").click()
    tid(page, "paperless-abgleich").click()
    expect(tid(page, "paperless")).to_have_attribute("data-zustand", "ok")
    # Betrachter zeigt den Inhalt aus Paperless
    _oeffnen(page, url, konten["Giro"], bid)
    expect(page.get_by_text("noch in Kontor")).to_have_count(0)
    tid(page, f"beleg-marke-{bid}").click()
    expect(tid(page, "betrachter-pdf")).to_be_visible()
    expect(tid(page, "betrachter-paperless")).to_have_attribute("href", re.compile(r"/api/dokumente/\d+/paperless"))
    tid(page, "betrachter-schliessen").click()
    # Vorhandenes Dokument verknüpfen
    mock = MockPaperless(next(tmp_path.glob("*.paperless-mock")))
    pid = mock.anlegen("Kaufvertrag <b>", PDF + b"x", "v.pdf", korrespondent="Autohaus")
    _oeffnen(page, url, konten["Giro"], bid2)
    tid(page, "dokument-paperless").click()
    tid(page, "paperless-suche").fill("kaufv")
    tid(page, f"paperless-dokument-{pid}").click()
    expect(tid(page, "details-dokumente")).to_have_attribute("data-anzahl", "1")
    expect(tid(page, "details-dokumente")).to_contain_text("Kaufvertrag <b>")
    # Link aus Paperless: genau eine Buchung → direkt im Kontoblatt
    page.goto(f"{url}/paperless/{pid}")
    expect(page).to_have_url(re.compile(rf"/konten/{konten['Giro']}"))
    expect(tid(page, f"buchung-{bid2}")).to_have_attribute("aria-selected", "true")
    # In Paperless gelöscht: lesbarer Fehler statt leerem Rahmen
    with mock._con() as con:
        con.execute("DELETE FROM dokument WHERE id = ?", (pid,))
    tid(page, f"beleg-marke-{bid2}").click()
    expect(tid(page, "betrachter-fehler")).to_contain_text("nicht (mehr)")


def test_ausfall_nennt_nummer_link_und_erneut_versuchen(umgebung, monkeypatch):  # noqa: F811
    """D-368: Ist Paperless weg, zeigt der Betrachter Nummer und Adresse; kommt es zurück, reicht ein Klick."""
    url, page, konten, zweck = umgebung
    bid = zweck["Einkauf 3"]
    with httpx.Client(trust_env=False) as c:
        c.post(f"{url}/api/dokumente?buchung_id={bid}", files={"datei": ("Rechnung.pdf", PDF, "application/pdf")})
        c.put(f"{url}/api/paperless", json={"url": "http://paperless.example.invalid", "token": "t", "kontor_url": url})
        c.post(f"{url}/api/paperless/abgleich")
        pid = c.get(f"{url}/api/buchungen/{bid}/dokumente").json()["eintraege"][0]["paperless_id"]

    def aus(self, *a, **k):
        raise PaperlessFehler("paperless_nicht_erreichbar")
    with monkeypatch.context() as m:
        m.setattr(MockPaperless, "inhalt", aus)
        _oeffnen(page, url, konten["Giro"], bid)
        tid(page, f"beleg-marke-{bid}").click()
        fehler = tid(page, "betrachter-fehler")
        expect(fehler).to_contain_text("Paperless ist nicht erreichbar.")
        expect(tid(page, "betrachter-fehler-nummer")).to_have_text(str(pid))
        adresse = f"http://paperless.example.invalid/documents/{pid}/details"
        expect(tid(page, "betrachter-fehler-link")).to_have_attribute("href", adresse)
        expect(tid(page, "betrachter-fehler-link")).to_have_text(adresse)
        tid(page, "betrachter-fehler-kopieren").click()
        expect(tid(page, "meldung").last).to_contain_text(f"{pid} kopiert")
        tid(page, "betrachter-erneut").click()   # noch immer weg
        expect(fehler).to_be_visible()
    tid(page, "betrachter-erneut").click()
    expect(tid(page, "betrachter-pdf")).to_be_visible()
    expect(fehler).to_have_count(0)
    expect(tid(page, "betrachter-paperless")).to_have_text(f"In Paperless öffnen (Nr. {pid})")


@pytest.fixture
def verbunden(umgebung, tmp_path):  # noqa: F811
    """Kontor mit eingerichtetem Paperless (Mock) und einer Buchung über 7,00 € für die Stadtwerke."""
    url, page, konten, zweck = umgebung
    with httpx.Client(base_url=url, trust_env=False) as c:
        assert c.put("/api/paperless", json={"url": "http://paperless.example.invalid", "token": "t",
                                             "kontor_url": "http://alt.example.invalid"}).status_code == 200
        assert c.get("/api/paperless/dokumente").status_code == 200   # legt die Datei des Mocks an
        bid = zweck["Einkauf 7"]
        e = c.post("/api/empfaenger", json={"name": "Stadtwerke Musterstadt"}).json()["id"]
        assert c.patch(f"/api/buchungen/{bid}", json={"empfaenger_id": e}).status_code == 200
        yield url, page, konten, bid, c, MockPaperless(next(tmp_path.glob("*.paperless-mock")))


def test_auswahl_mit_vorschlag_link_und_ansehen(verbunden):
    """D-368: Das passende Dokument steht oben; der Weg über Paperless und zurück geht mit Kopieren und Einfügen."""
    url, page, konten, bid, c, m = verbunden
    passt = m.anlegen("Stadtwerke Rechnung 7,00 EUR", PDF, "a.pdf", datum="2024-01-05")
    name = m.anlegen("Stadtwerke Vertrag", PDF, "b.pdf", datum="2024-01-06")
    fremd = m.anlegen("Kaufvertrag", PDF + b"x", "c.pdf", datum="2020-01-01")
    _oeffnen(page, url, konten["Giro"], bid)
    tid(page, "dokument-paperless").click()
    vor = tid(page, "paperless-vorschlaege")
    expect(vor.get_by_role("listitem")).to_have_count(2)
    expect(vor.get_by_role("listitem").first).to_contain_text("Betrag passt")
    expect(vor.get_by_role("listitem").first).to_contain_text("Empfänger passt")
    expect(tid(page, f"paperless-vorschlag-dokument-{name}")).not_to_contain_text("Betrag passt")
    # Links nach Paperless: Dokument und Suche, jeweils in einem neuen Tab
    ansehen = tid(page, f"paperless-vorschlag-ansehen-{passt}")
    expect(ansehen).to_have_attribute("href", f"http://paperless.example.invalid/documents/{passt}/details")
    expect(ansehen).to_have_attribute("target", "_blank")
    dort = tid(page, "paperless-dort-suchen")
    expect(dort).to_have_attribute("href", "http://paperless.example.invalid/documents")
    tid(page, "paperless-suche").fill("strom")
    expect(dort).to_have_attribute("href", "http://paperless.example.invalid/documents?query=strom")
    expect(vor).to_be_hidden()   # beim Suchen zählt nur die Suche
    expect(tid(page, "paperless-liste")).to_contain_text("Kein passendes Dokument")
    # Adresse aus Paperless eingefügt: genau dieses Dokument
    tid(page, "paperless-suche").fill(f"http://paperless.example.invalid/documents/{fremd}/details")
    expect(tid(page, "paperless-liste").get_by_role("listitem")).to_have_count(1)
    expect(tid(page, f"paperless-dokument-{fremd}")).to_contain_text("Kaufvertrag")
    tid(page, "paperless-suche").fill("")
    expect(vor).to_be_visible()
    # Mit der Tastatur wählen
    tid(page, f"paperless-vorschlag-dokument-{passt}").focus()
    page.keyboard.press("Enter")
    expect(tid(page, "paperless-auswahl-dialog")).to_have_count(0)
    expect(tid(page, "details-dokumente")).to_contain_text("Stadtwerke Rechnung 7,00 EUR")
    tid(page, "dokument-paperless").click()
    expect(tid(page, f"paperless-dokument-{passt}")).to_contain_text("hängt an 1 Buchung")
    expect(tid(page, f"paperless-vorschlag-dokument-{passt}")).to_have_count(0)


def test_auswahl_und_ladefehler_barrierefrei(verbunden, browser):  # noqa: F811
    from importlib import resources
    axe = resources.files("axe_playwright_python").joinpath("axe.min.js").read_text(encoding="utf-8")
    url, _, konten, bid, c, m = verbunden
    m.anlegen("Stadtwerke 7,00", PDF, "a.pdf", datum="2024-01-05")
    zu = m.anlegen("Gesperrt", PDF + b"z", "b.pdf")
    c.post("/api/dokumente/aus-paperless", json={"paperless_id": zu, "buchung_ids": [bid]})
    m.schalten(f"gesperrt:{zu}", True)
    with seite(browser, url, bypass_csp=True, **DESKTOP) as page:
        _oeffnen(page, url, konten["Giro"], bid)
        tid(page, "dokument-paperless").click()
        expect(tid(page, "paperless-vorschlaege")).to_be_visible()
        page.evaluate(axe)
        assert not (maengel := page.evaluate(AXE.replace("axe.run(document", "axe.run('.dialog-huelle'"))), maengel
        tid(page, "paperless-abbrechen").click()
        tid(page, f"beleg-marke-{bid}").click()
        expect(tid(page, "betrachter-fehler")).to_contain_text("Gib ihm die Rechte am Dokument")
        expect(tid(page, "betrachter-fehler-nummer")).to_have_text(str(zu))
        assert not (maengel := page.evaluate(AXE.replace("axe.run(document", "axe.run('.dialog-huelle'"))), maengel


def test_umzug_von_kontor_stellt_alle_links_um(verbunden, browser):  # noqa: F811
    """D-368: Unter der neuen Adresse geöffnet, genügt ein Knopf; unter der alten erscheint er nicht."""
    url, page, _, bid, c, m = verbunden
    pids = [m.anlegen(f"Beleg {i}", PDF + bytes([65 + i]), "a.pdf") for i in range(3)]
    for pid in pids:
        assert c.post("/api/dokumente/aus-paperless", json={"paperless_id": pid, "buchung_ids": [bid]}).status_code == 201
    c.post("/api/paperless/abgleich")
    assert m.felder(pids[0]) == {"Kontor": f"http://alt.example.invalid/paperless/{pids[0]}"}
    neu = url.replace("127.0.0.1", "kontor.localhost")   # zweiter Name desselben Servers
    with seite(browser, neu, **DESKTOP) as dort:
        dort.goto(neu + "/einstellungen?bereich=daten")
        kasten = tid(dort, "paperless-umzug")
        expect(kasten).to_contain_text("http://alt.example.invalid")
        expect(kasten).to_contain_text(neu)
        tid(dort, "paperless-umstellen").click()
        expect(tid(dort, "meldung").last).to_contain_text("3 Links werden umgestellt")
        expect(kasten).to_have_count(0)
        c.post("/api/paperless/abgleich")
        expect(tid(dort, "paperless")).to_have_attribute("data-zustand", "ok")   # der Abschnitt führt sich selbst nach
    assert [m.felder(p)["Kontor"] for p in pids] == [f"{neu}/paperless/{p}" for p in pids]
    page.goto(url + "/einstellungen?bereich=daten")   # 127.0.0.1 ist nie ein Umzugsziel
    expect(tid(page, "paperless-stand")).to_contain_text("3 Dokumente verknüpft")
    expect(tid(page, "paperless-umzug")).to_have_count(0)


def test_gesperrtes_dokument_steht_in_den_einstellungen(verbunden):
    url, page, _, bid, c, m = verbunden
    pid = m.anlegen("Beleg", PDF, "a.pdf")
    c.post("/api/dokumente/aus-paperless", json={"paperless_id": pid, "buchung_ids": [bid]})
    m.schalten(f"gesperrt:{pid}", True)
    c.post("/api/paperless/abgleich")
    page.goto(url + "/einstellungen?bereich=daten")
    expect(tid(page, "paperless-stand")).to_contain_text("1 Dokument in Paperless ohne aktuellen Link")
    expect(tid(page, "paperless-links-fehler")).to_contain_text(f"„Beleg“ (Nr. {pid})")
    expect(tid(page, "paperless-links-fehler")).to_contain_text("Arbeitsablauf")
    m.schalten(f"gesperrt:{pid}", False)
    tid(page, "paperless-abgleich").click()
    expect(tid(page, "paperless")).to_have_attribute("data-zustand", "ok")
    expect(tid(page, "paperless-links-fehler")).to_have_count(0)


def test_auswahl_am_handy_ohne_ueberlauf(verbunden, browser):  # noqa: F811
    url, _, konten, bid, c, m = verbunden
    m.anlegen("Ein sehr langer Titel ohne Trennstelle " + "x" * 60, PDF, "a.pdf", datum="2024-01-05")
    with seite(browser, url, **HANDY) as page:
        page.goto(f"{url}/konten/{konten['Giro']}?buchung={bid}")
        bereit(page, "konto")
        page.evaluate("document.activeElement.blur()")
        lange = page.locator(f'[data-testid="buchung-{bid}"]')
        lange.click(button="right")
        tid(page, "km-dokument-paperless").tap()
        knopf = page.locator('[data-testid^="paperless-dokument-"]').first
        expect(knopf).to_be_visible()
        # Das Suchfeld bekommt die ganze Zeile, sonst ist sein Hinweis abgeschnitten
        assert page.evaluate("""() => { const e = document.querySelector('[data-testid="paperless-suche"]');
            return e.scrollWidth <= e.clientWidth && e.getBoundingClientRect().width > innerWidth * 0.8; }""")
        dialog = tid(page, "paperless-auswahl-dialog").bounding_box()
        for el in (knopf, page.locator('[data-testid^="paperless-ansehen-"]').first, tid(page, "paperless-dort-suchen")):
            k = el.bounding_box()
            assert k["x"] >= dialog["x"] and k["x"] + k["width"] <= dialog["x"] + dialog["width"] + 1 and k["height"] >= 32, k
