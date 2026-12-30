"""Entwicklungstests für „pdf-handy“ (D-371): PDF am Handy in Kontor selbst anzeigen, Kopfleiste nie breiter als das Gerät."""

from __future__ import annotations

import io
import zlib

import httpx
import pytest
from reportlab.pdfgen import canvas

from .test_browser import DESKTOP, HANDY, bereit, browser, expect, server, tid  # noqa: F401
from .test_browser_dokumente import seite
from .test_browser_tabs import _daten, _get


def _pdf(seiten: int) -> bytes:
    aus = io.BytesIO()
    c = canvas.Canvas(aus, pagesize=(300, 420))
    for i in range(seiten):
        c.setFont("Helvetica", 24)
        c.drawString(30, 370, f"Abrechnung {i + 1}")
        c.setFillColorRGB(.8, 0, 0)
        c.rect(30, 40, 240, 200, fill=1)
        c.setFillColorRGB(0, 0, 0)
        c.showPage()
    c.save()
    return aus.getvalue()


def _pdf_jpeg2000() -> bytes:
    """Gescannte Seite, deren Bild in JPEG 2000 steckt (häufig bei Texterkennung)."""
    from PIL import Image, features
    if not features.check("jpg_2000"):
        pytest.skip("Pillow ohne JPEG 2000")
    bild = io.BytesIO()
    Image.new("RGB", (64, 64), (0, 160, 0)).save(bild, "JPEG2000")
    roh, inhalt = bild.getvalue(), zlib.compress(b"q 200 0 0 200 0 0 cm /B Do Q")
    teile = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</XObject<</B 5 0 R>>>>>>",
             b"<</Filter/FlateDecode/Length %d>>stream\n" % len(inhalt) + inhalt + b"\nendstream",
             b"<</Type/XObject/Subtype/Image/Width 64/Height 64/Filter/JPXDecode/Length %d>>stream\n" % len(roh) + roh + b"\nendstream"]
    aus, stellen = b"%PDF-1.5\n", []
    for i, t in enumerate(teile, 1):
        stellen.append(len(aus))
        aus += b"%d 0 obj" % i + t + b"endobj\n"
    x = len(aus)
    return (aus + b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % s for s in stellen)
            + b"trailer<</Root 1 0 R/Size 6>>\nstartxref\n%d\n%%%%EOF\n" % x)


def _oeffnen(page, url, daten: bytes, name="Strom.pdf"):
    konten = {k["name"]: k["id"] for k in _get(url + "/api/konten")}
    bid = _get(url + "/api/buchungen", konto_id=konten["Giro"], pro_seite=1)["eintraege"][0]["id"]
    with httpx.Client(trust_env=False) as c:
        r = c.post(f"{url}/api/dokumente", params={"buchung_id": bid, "quelle": "upload"}, files={"datei": (name, daten, "application/pdf")})
        assert r.status_code < 300, r.text
    page.goto(f"{url}/konten/{konten['Giro']}")
    bereit(page, "konto")
    tid(page, f"beleg-marke-{bid}").click()
    expect(tid(page, "dokument-betrachter")).to_be_visible()


def _farbe(page, nr, x, y):
    return page.evaluate("""([nr, x, y]) => { const c = document.querySelector(`[data-testid="pdf-seite-${nr}"] canvas`);
        return [...c.getContext('2d').getImageData(Math.round(c.width * x), Math.round(c.height * y), 1, 1).data].slice(0, 3); }""", [nr, x, y])


def test_pdf_wird_am_handy_in_kontor_gezeigt(tmp_path, browser):  # noqa: F811
    _daten(tmp_path)
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **HANDY) as page:
        _oeffnen(page, url, _pdf(12))
        flaeche = tid(page, "pdf-seiten")
        expect(flaeche).to_have_attribute("data-seiten", "12")
        expect(tid(page, "betrachter-pdf")).to_have_count(0)   # kein Rahmen: den kann Android nicht füllen
        eins = tid(page, "pdf-seite-1")
        expect(eins).to_have_attribute("data-bereit", "ja")
        assert _farbe(page, 1, .5, .7) == [204, 0, 0]
        # Weit entfernte Seiten sind noch nicht gezeichnet, erst beim Blättern
        expect(tid(page, "pdf-seite-12")).to_have_attribute("data-bereit", "nein")
        expect(tid(page, "pdf-zaehler")).to_have_text("Seite 1 von 12")
        flaeche.evaluate("(el) => { el.scrollTop = el.scrollHeight; }")
        expect(tid(page, "pdf-seite-12")).to_have_attribute("data-bereit", "ja")
        expect(tid(page, "pdf-zaehler")).to_have_text("Seite 12 von 12")
        expect(eins).to_have_attribute("data-bereit", "nein")   # und wieder freigegeben
        # Zoom: breiter als die Fläche, scharf nachgezeichnet, und zurück
        vorher = tid(page, "pdf-seite-12").bounding_box()["width"]
        tid(page, "pdf-groesser").click()
        assert tid(page, "pdf-seite-12").bounding_box()["width"] > vorher * 1.3
        tid(page, "pdf-kleiner").click()
        assert abs(tid(page, "pdf-seite-12").bounding_box()["width"] - vorher) < 2
        # Alles bleibt in Gerätebreite, auch der Abschnitt darunter ist erreichbar
        assert page.evaluate("[innerWidth, document.documentElement.scrollWidth]") == [390, 390]
        for kennung in ("betrachter-schliessen", "betrachter-herunterladen", "betrachter-oeffnen", "betrachter-verknuepfen"):
            tid(page, kennung).scroll_into_view_if_needed()
            r = tid(page, kennung).bounding_box()
            assert r["x"] >= 0 and r["x"] + r["width"] <= 390 and r["y"] + r["height"] <= 844, kennung


def test_pdf_mit_jpeg2000(tmp_path, browser):  # noqa: F811
    daten = _pdf_jpeg2000()
    _daten(tmp_path)
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **HANDY) as page:
        _oeffnen(page, url, daten)
        expect(tid(page, "pdf-seite-1")).to_have_attribute("data-bereit", "ja")
        r, g, b = _farbe(page, 1, .5, .5)
        assert g > 140 and r < 30 and b < 30


def test_kaputte_pdf_nennt_den_ausweg(tmp_path, browser):  # noqa: F811
    _daten(tmp_path)
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **HANDY) as page:
        _oeffnen(page, url, b"%PDF-1.4\nkaputt")
        expect(tid(page, "pdf-fehler")).to_contain_text("PDF öffnen")
        expect(tid(page, "betrachter-oeffnen")).to_be_visible()


def test_ohne_eingebaute_anzeige_auch_im_breiten_layout(tmp_path, browser):  # noqa: F811
    """Android-Tablet: breites Layout, aber `pdfViewerEnabled` ist falsch. Sonst bleibt am Desktop der Rahmen."""
    _daten(tmp_path)
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **DESKTOP) as page:
        page.add_init_script("Object.defineProperty(Navigator.prototype, 'pdfViewerEnabled', { get: () => false })")
        _oeffnen(page, url, _pdf(1))
        expect(tid(page, "pdf-seite-1")).to_have_attribute("data-bereit", "ja")


@pytest.mark.parametrize("breite", [344, 360, 390, 412, 430, 460])
def test_kopfleiste_passt_mit_allen_knoepfen(tmp_path, browser, breite):  # noqa: F811
    _daten(tmp_path)
    handy = {**HANDY, "viewport": {"width": breite, "height": 844}}
    with server(tmp_path, daten=False) as (url, _), seite(browser, url, **handy) as page:
        page.goto(url + "/")
        bereit(page, "uebersicht")
        page.evaluate("""() => { document.querySelector('#datenschutz-knopf').hidden = false;
            const a = document.querySelector('#benachrichtigungen-anzahl'); a.textContent = '43'; a.dataset.anzahl = '43';
            document.querySelector('#tabs-zahl').textContent = '28'; }""")
        assert page.evaluate("[innerWidth, document.documentElement.scrollWidth]") == [breite, breite]
        for kennung in ("menue-knopf", "suche-knopf", "datenschutz-knopf", "rueckgaengig-knopf", "benachrichtigungen-knopf",
                        "tabs-knopf", "person-knopf"):
            r = tid(page, kennung).bounding_box()
            assert r and r["x"] >= 0 and r["x"] + r["width"] <= breite and r["width"] >= 40, kennung
