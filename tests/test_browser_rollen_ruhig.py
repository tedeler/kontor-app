"""Browser-Rauchtest (D-353): Rollen im langen Kontoblatt springt nicht.

Ab 100 Einträgen zeichnet das Kontoblatt nur den sichtbaren Ausschnitt (D-151). Beim Rollen wandert der Ausschnitt
mit; dabei darf sich keine Zeile anders bewegen als die Ansicht selbst. Vorher sprangen die Zeilen mit Gruppierung um
einige Pixel, sobald ein Periodenbalken am oberen Rand des Ausschnitts hinzukam oder wegfiel – auf dem Handy beim
langsamen Hin- und Herziehen mit dem Finger und beim Auslaufen nach einem Wisch deutlich sichtbar.

Das Rollen wird Bild für Bild über ``scrollTop`` erzeugt (langsames Ziehen hin und her, auslaufender Schwung); nach
jedem Bild wird die Lage aller sichtbaren Einträge mit der vorigen verglichen. Nur Mock-Modus, synthetische Daten."""

from __future__ import annotations

import datetime as dt

import pytest

from .test_browser import DESKTOP, HANDY, bereit, browser, seite, server  # noqa: F401 (Fixture)

pytest.importorskip("playwright.sync_api")

# Rollt nach dem Muster `schritte` (Pixel je Bild) und meldet jeden Eintrag, der sich in einem Bild anders bewegt als
# die Ansicht (Toleranz 1 px für Rundung beim Zeichnen).
ROLLEN = """async (schritte) => {
  const liste = document.querySelector('[data-testid="buchungsliste"]');
  let sc = liste;
  while (sc && !(sc.scrollHeight > sc.clientHeight && getComputedStyle(sc).overflowY !== 'visible')) sc = sc.parentElement;
  const lage = () => {
    const m = new Map();
    for (const z of liste.querySelectorAll('[role="row"][data-id], .perioden-balken')) {
      const r = z.getBoundingClientRect();
      if (r.bottom > 0 && r.top < innerHeight) m.set(z.dataset.id || z.dataset.periode, r.top);
    }
    return m;
  };
  const bild = () => new Promise((r) => requestAnimationFrame(() => r()));
  const spruenge = [];
  let vorher = lage(), stand = sc.scrollTop, gerollt = 0;
  for (let i = 0; i < schritte.length; i++) {
    sc.scrollTop += schritte[i];
    await bild(); await bild();
    const jetzt = lage(), st = sc.scrollTop;
    gerollt += Math.abs(st - stand);
    for (const [k, y] of jetzt) {
      if (!vorher.has(k)) continue;
      const abweichung = (y - vorher.get(k)) + (st - stand);
      if (Math.abs(abweichung) > 1) { spruenge.push({ bild: i, eintrag: k, abweichung: +abweichung.toFixed(1) }); break; }
    }
    vorher = jetzt; stand = st;
  }
  return { spruenge, gerollt };
}"""


def _hin_und_her(schritt: int, bilder: int = 30, runden: int = 2) -> list[int]:
    """Langsames Ziehen mit liegendem Finger: ein Stück nach unten, wieder zurück, mehrmals."""
    return ([schritt] * bilder + [-schritt] * bilder) * runden


def _schwung(start: int) -> list[int]:
    """Schnelles Wischen mit Auslaufen: große Schritte, die bis auf einen Pixel je Bild kleiner werden."""
    weg, v = [], float(start)
    while v >= 1:
        weg.append(round(v))
        v *= 0.93
    return weg


MUSTER = {
    "langsam 3 px": _hin_und_her(3),
    "zügig 25 px": _hin_und_her(25, 15),
    "Schwung abwärts": _schwung(90),
    "Schwung aufwärts": [-s for s in _schwung(90)],
}


@pytest.fixture(scope="module")
def lange_liste(tmp_path_factory):
    import httpx

    with server(tmp_path_factory.mktemp("rollen")) as (url, app):
        with httpx.Client(base_url=url, timeout=60) as c:
            for i in range(400):
                tag = dt.date(2023, 1, 1) + dt.timedelta(days=int(i * 1.7))
                r = c.post("/api/buchungen", json={"datum": tag.isoformat(), "verwendungszweck": f"Rollen {i}",
                                                   "status": "importiert", "splits": [
                                                       {"konto_id": 1, "betrag": -(i + 1) * 137},
                                                       {"konto_id": 2, "betrag": (i + 1) * 137}]})
                assert r.status_code in (200, 201), r.text
        yield url


FAELLE = [("handy", ""), ("handy", "?gruppierung=datum"), ("handy", "?gruppierung=datum&tiefe=tag"),
          ("schmal", "?gruppierung=datum&tiefe=abschnitt"), ("desktop", "?gruppierung=datum&tiefe=tag")]


@pytest.mark.parametrize("geraet,ansicht", FAELLE)
def test_rollen_ohne_spruenge(lange_liste, browser, geraet, ansicht):
    url = lange_liste
    art = {"handy": HANDY, "schmal": {**HANDY, "viewport": {"width": 320, "height": 640}}, "desktop": DESKTOP}[geraet]
    with seite(browser, url, **art) as page:
        page.goto(url + "/konten/1" + ansicht)
        bereit(page, "konto")
        assert page.evaluate("""() => document.querySelector('[data-testid="buchungsliste"]')
            .getAttribute('aria-rowcount') !== null"""), "die Liste zeichnet nicht nur den Ausschnitt"
        page.wait_for_timeout(300)
        befunde = {}
        for name, schritte in MUSTER.items():
            # mitten in die Liste, damit in beide Richtungen Platz ist
            page.evaluate("""() => { const l = document.querySelector('[data-testid="buchungsliste"]');
                let s = l; while (s && !(s.scrollHeight > s.clientHeight && getComputedStyle(s).overflowY !== 'visible')) s = s.parentElement;
                s.scrollTop = s.scrollHeight / 3; }""")
            page.wait_for_timeout(100)
            erg = page.evaluate(ROLLEN, schritte)
            assert erg["gerollt"] > 100, (name, erg)
            if erg["spruenge"]:
                befunde[name] = erg["spruenge"][:5]
        assert not befunde, f"Einträge springen beim Rollen: {befunde}"
