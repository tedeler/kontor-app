"""Browsertests zum Feature „paperless“ (D-357): Einrichten, Übertragen, Auswahl aus Paperless, Link zurück zur Buchung."""

from __future__ import annotations

import re

import httpx

from kontor.plugins.paperless import MockPaperless, PaperlessFehler

from .test_browser import bereit, browser, expect, tid  # noqa: F401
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
