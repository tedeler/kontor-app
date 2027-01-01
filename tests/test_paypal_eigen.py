"""Eigene Tests PayPal-Konto (D-372): Suche der CSV über HTTP gegen die Paperless-Attrappe und Zufallsauszüge."""

from __future__ import annotations

import random

from kontor.config import KontorConfig
from kontor.plugins.paperless import PaperlessHttp

from .core.paypal_hilfen import ICH, Auszug
from .core.test_paypal import _ablegen, _buchungen, _einlesen, _konto, _lastschrift, _saldo, c  # noqa: F401 (Fixture)
from .test_paperless_eigen import TOKEN, Attrappe

DU = "du@example.invalid"


def test_auszuege_ueber_http(tmp_path):
    class MitAuszuegen(Attrappe):
        filter_gesehen: set = set()

        def bearbeiten(self, methode, pfad, q, koerper, koepfe):
            if pfad != "/api/documents/" or not any(k.endswith("__icontains") for k in q):
                return super().bearbeiten(methode, pfad, q, koerper, koepfe)
            (k,) = [k for k in q if k.endswith("__icontains")]
            self.filter_gesehen.add(k)
            z = [d for d in self.dokumente.values() if k in d["passt"]]
            teil = z[(int(q["page"]) - 1) * 100:int(q["page"]) * 100]
            return 200, {"count": len(z), "results": [{"id": d["id"], "title": d["title"], "created": d["created"], "original_file_name": d["datei"]}
                                                      for d in teil]}

    a = MitAuszuegen(True)
    try:
        def ablegen(roh, titel, datei, *passt):
            pid = a.ablegen(roh, titel, "text/csv")
            a.dokumente[pid] |= {"datei": datei, "passt": passt}
            return pid
        for i in range(100):   # Seite 1 voller PDF: der Auszug steht auf Seite 2
            ablegen(b"%PDF", f"Beleg {i}", "x.pdf", "correspondent__name__icontains")
        eins = ablegen(b"eins", "Auszug", "a.CSV", "correspondent__name__icontains", "tags__name__icontains")
        zwei = ablegen(b"zwei", "PayPal", "b.csv", "title__icontains")
        zu = ablegen(b"drei", "PayPal zu", "c.csv", "title__icontains")
        a.gesperrt.add(zu)
        aus = {d["paperless_id"]: d for d in PaperlessHttp(KontorConfig(datenbank=tmp_path / "k.sqlite3"), a.url, TOKEN).paypal_auszuege()}
        assert set(aus) == {eins, zwei, zu} and len(a.filter_gesehen) == 3
        assert (aus[eins]["roh"], aus[zwei]["roh"], aus[zu]["roh"]) == (b"eins", b"zwei", None) and "Rechte" in aus[zu]["fehler"]
    finally:
        a.server.shutdown()


def test_zufall_kontostand_und_kategorien_bleiben(c):  # noqa: F811
    """Viele Käufe mit oft gleichen Beträgen: Nach dem Einlesen stimmt der Stand, das Girokonto ist unverändert, und je Kategorie
    ist die Summe dieselbe wie vorher (nichts geht verloren, nichts zählt doppelt)."""
    z = random.Random(372)
    a = Auszug()
    laeden = ["Schuhhaus", "Kabelwelt", "Buchladen", "Teehandel"]
    for i in range(120):
        tag = f"2026-{1 + i // 10:02d}-{1 + i % 10 * 2:02d}"
        betrag, laden = z.choice([999, 1999, 4200, z.randrange(100, 9999)]), z.choice(laeden)
        a.kauf(100 + 2 * i, tag, betrag, laden)
        _lastschrift(c, tag[:8] + f"{int(tag[8:]) + z.randrange(1, 5):02d}", -betrag, {z.choice(list(c.kat.values())): betrag},
                     f"PP.1234.PP . {laden.upper()}, Ihr Einkauf bei {laden.upper()}")
    giro, vorher = _saldo(c, c.giro), {k: _saldo(c, k) for k in c.kat.values()}
    e = _einlesen(c, _ablegen(c, a))
    assert e["zahlungen_neu"] == 120 and len(e["offen"]) < 40 and e["umbuchungen"] + len(e["offen"]) == 120
    assert _saldo(c, c.giro) == giro and _saldo(c, _konto(c)) == 0 and e["konten"][0]["kontostand"] == {"paypal": 0, "kontor": 0}
    assert {k: _saldo(c, k) for k in c.kat.values()} == vorher
    assert all(sum(s["betrag"] for s in b["splits"]) == 0 for b in _buchungen(c))


def test_zufall_zwei_konten_am_selben_girokonto(c):  # noqa: F811
    """Zwei PayPal-Konten ziehen gleiche Beträge vom selben Girokonto ein. Jede Lastschrift nennt ihren Händler, jede Kategorie gehört zu
    genau einem Händler: Keine Zahlung darf die Kategorie eines anderen Händlers bekommen, beide Stände stimmen."""
    z = random.Random(7)
    auszuege = {ICH: Auszug(0), DU: Auszug(300, DU)}
    laeden = {"Schuhhaus": c.kat["Kleidung"], "Kabelwelt": c.kat["Technik"]}
    for i in range(100):
        tag, betrag, laden = f"2026-{1 + i // 10:02d}-{1 + i % 10 * 2:02d}", z.choice([999, 1999, 4200]), z.choice(list(laeden))
        auszuege[z.choice([ICH, DU])].kauf(100 + 2 * i, tag, betrag, laden)
        _lastschrift(c, tag[:8] + f"{int(tag[8:]) + z.randrange(1, 5):02d}", -betrag, {laeden[laden]: betrag},
                     f"PP.1234.PP . {laden.upper()}, Ihr Einkauf bei {laden.upper()}")
    vorher = {k: _saldo(c, k) for k in (c.giro, *c.kat.values())}
    e = _einlesen(c, *[_ablegen(c, a) for a in auszuege.values()], konten=[{"adresse": a, "name": f"PayPal {a[:2]}"} for a in auszuege])
    assert e["umbuchungen"] + len(e["offen"]) == 100 and e["umbuchungen"] > 20
    assert {k["name"]: k["kontostand"] for k in e["konten"]} == {
        "PayPal ic": {"paypal": 0, "kontor": 0}, "PayPal du": {"paypal": 300, "kontor": 300}}
    assert {k: _saldo(c, k) for k in vorher} == vorher
    for b in _buchungen(c):
        if b["empfaenger"] and b["empfaenger"]["name"] in laeden and b["kategorie_id"] in laeden.values():
            assert b["kategorie_id"] == laeden[b["empfaenger"]["name"]]
