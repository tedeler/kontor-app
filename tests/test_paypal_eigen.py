"""Eigene Tests PayPal-Konto (D-372): Suche der CSV über HTTP gegen die Paperless-Attrappe, Zufallsauszüge und
Randfälle aus `tests/core/test_paypal.py` (dort zu viele für das Zeitbudget)."""

# ruff: noqa: F811
from __future__ import annotations

import random

from kontor import buch, db
from kontor.config import KontorConfig
from kontor.plugins.paperless import PaperlessHttp

from .core.paypal_hilfen import ICH, Auszug, code
from .core.test_paypal import _ablegen, _buchungen, _einlesen, _gegen, _konto, _lastschrift, _mit, _ok, _saldo, c  # noqa: F401 (Fixture)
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


def test_zufall_kontostand_und_kategorien_bleiben(c):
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
    assert (e["zahlungen_neu"], e["umbuchungen"], e["offen"], e["bank_uebrig"]) == (120, 120, [], [])
    assert _saldo(c, c.giro) == giro and _saldo(c, _konto(c)) == 0 and e["konten"][0]["kontostand"] == {"paypal": 0, "kontor": 0}
    assert {k: _saldo(c, k) for k in c.kat.values()} == vorher
    assert all(sum(s["betrag"] for s in b["splits"]) == 0 for b in _buchungen(c))


def test_zufall_zwei_konten_am_selben_girokonto(c):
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
    fehlt = {k["name"]: sum(o["betrag"] for o in e["offen"] if o["konto"] == k["name"]) for k in e["konten"]}
    assert len(e["offen"]) < 10   # wo der Zufall Lastschriften so verteilt, dass für eine Zahlung keine mehr im Zeitfenster bleibt
    assert {k["name"]: k["kontostand"] for k in e["konten"]} == {
        "PayPal ic": {"paypal": 0, "kontor": -fehlt["PayPal ic"]}, "PayPal du": {"paypal": 300, "kontor": 300 - fehlt["PayPal du"]}}
    assert {k: _saldo(c, k) for k in vorher} == vorher
    for b in _buchungen(c):
        if b["empfaenger"] and b["empfaenger"]["name"] in laeden and b["kategorie_id"] in laeden.values():
            assert b["kategorie_id"] == laeden[b["empfaenger"]["name"]]


def test_was_an_der_lastschrift_hing_geht_auf_die_zahlung_ueber(c):
    tag = _ok(c.post("/api/tags", json={"name": "Urlaub"}), 201)["id"]
    alt = _lastschrift(c, "2026-03-05", -5000, {c.kat["Kleidung"]: 2000, c.kat["Technik"]: 3000}, tag_ids=[tag])
    _ok(c.post(f"/api/buchungen/{alt}/kommentare", json={"text": "fuer Ben"}), 201)
    _ok(c.post("/api/dokumente", params={"buchung_id": alt}, files={"datei": ("r.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")}), 201)
    _einlesen(c, _ablegen(c, Auszug().kauf(10, "2026-03-03", 5000, "Laden GmbH")))
    kauf, bank = _mit(c, 10), _mit(c, 11)
    assert _gegen(kauf, _konto(c)) == {c.kat["Kleidung"]: 2000, c.kat["Technik"]: 3000}
    assert [t["name"] for t in kauf["tags"]] == ["Urlaub"] and kauf["status"] == "bestaetigt"
    assert [k["text"] for k in kauf["kommentare"]] == ["fuer Ben"] and len(kauf["belege"]) == 1
    assert not bank["tags"] and not bank["belege"] and "kommentare" not in bank


def test_mehrere_passende_lastschriften_ueber_haendler_und_bankreferenz(c):
    a = _lastschrift(c, "2026-03-04", -1000, {c.kat["Kleidung"]: 1000}, "PP.1234.PP . SCHUHHAUS, Ihr Einkauf bei SCHUHHAUS")
    b = _lastschrift(c, "2026-03-04", -1000, {c.kat["Technik"]: 1000}, "PP.1234.PP . KABELWELT, Ihr Einkauf bei KABELWELT")
    r = _lastschrift(c, "2026-03-04", -1000, {c.kat["Technik"]: 1000}, "PP.1234.PP 1099999999999")
    _einlesen(c, _ablegen(c, Auszug().kauf(10, "2026-03-03", 1000, "Kabelwelt AG").kauf(20, "2026-03-03", 1000, "Schuhhaus")
                          .kauf(30, "2026-03-03", 1000, "Sonstwer", ref="1099999999999")))
    assert [_mit(c, n)["id"] for n in (11, 21, 31)] == [b, a, r]


def test_gleiche_zahlungen_beim_selben_haendler_der_reihe_nach(c):
    ids = [_lastschrift(c, "2026-03-05", -1000, {c.kat["Kleidung"]: 1000}) for _ in range(2)]
    e = _einlesen(c, _ablegen(c, Auszug().kauf(10, "2026-03-03", 1000, "Laden GmbH").kauf(20, "2026-03-03", 1000, "Laden GmbH")))
    assert e["umbuchungen"] == 2 and [_mit(c, n)["id"] for n in (11, 21)] == ids


def test_ohne_lastschrift_offen_und_spaeter_nachgeholt(c):
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 1000, "Laden GmbH"))
    assert [o["grund"] for o in _einlesen(c, pid)["offen"]] == ["keine"]
    (a,) = _ok(c.get("/api/paypal/auszuege"))["auszuege"]
    assert (a["stand"], a["neu"], a["offen"]) == ("eingelesen", 0, 1)
    alt = _lastschrift(c, "2026-03-05", -1000, {c.kat["Kleidung"]: 1000})
    e = _einlesen(c, pid)
    assert (e["zahlungen_neu"], e["umbuchungen"], e["offen"]) == (0, 1, [])
    assert _mit(c, 11)["id"] == alt and _gegen(_mit(c, 10), _konto(c)) == {c.kat["Kleidung"]: 1000}
    assert _saldo(c, _konto(c)) == 0


def test_gesperrte_lastschrift_bleibt(c):
    alt = _lastschrift(c, "2026-03-05", -1000, {c.kat["Kleidung"]: 1000})
    _ok(c.patch(f"/api/buchungen/{alt}", json={"status": "abgeglichen"}))
    vorher = _ok(c.get(f"/api/buchungen/{alt}"))
    e = _einlesen(c, _ablegen(c, Auszug().kauf(10, "2026-03-03", 1000, "Laden GmbH")))
    assert [o["grund"] for o in e["offen"]] == ["gesperrt"]
    assert _ok(c.get(f"/api/buchungen/{alt}")) == vorher


def test_teilweise_aus_guthaben_bezahlt(c):
    eins = _lastschrift(c, "2026-03-05", -700, {c.kat["Kleidung"]: 700})
    zwei = _lastschrift(c, "2026-03-15", -800, {c.kat["Kleidung"]: 500, c.kat["Technik"]: 300})
    a = Auszug().zeile(5, "2026-03-01", "T0011", 500, "Ben Beispiel", hinweis="Kino")
    a.kauf(10, "2026-03-03", 1000, "Laden GmbH", bank=700).kauf(20, "2026-03-13", 1000, "Laden GmbH", bank=800)
    _einlesen(c, _ablegen(c, a))
    pp = _konto(c)
    assert [_mit(c, 11)["id"], _mit(c, 21)["id"]] == [eins, zwei]
    assert _gegen(_mit(c, 10), pp) == {c.kat["Kleidung"]: 1000}     # eine Kategorie: gilt für die ganze Zahlung
    gegen = _gegen(_mit(c, 20), pp)
    assert gegen.pop(c.kat["Kleidung"]) == 500 and gegen.pop(c.kat["Technik"]) == 300 and list(gegen.values()) == [200]
    assert _mit(c, 5)["verwendungszweck"] == "Kino" and _saldo(c, pp) == 0


def test_guthaben_zahlung_rueckzahlung_und_abbuchung_zur_bank(c):
    ein = _lastschrift(c, "2026-03-12", 3000, {c.kat["Kleidung"]: -3000}, "PayPal Abbuchung")
    a = Auszug().kauf(10, "2026-03-03", 3000, "Laden GmbH").zeile(20, "2026-03-10", "T1107", 3000, "Laden GmbH", zu=10)
    a.zeile(21, "2026-03-10", "T0403", -3000, zu=20)
    e = _einlesen(c, _ablegen(c, a))
    pp = _konto(c)
    assert _mit(c, 21)["id"] == ein and _gegen(_mit(c, 21)) == {c.giro: 3000, pp: -3000}
    assert _gegen(_mit(c, 20), pp) == {c.kat["Kleidung"]: -3000}
    assert [o["betrag"] for o in e["offen"]] == [3000]   # der Einzug zu Nr. 10 fehlt auf dem Girokonto
    assert e["konten"][0]["kontostand"] == {"paypal": 0, "kontor": -3000}


def test_einbehaltungen_und_zurueckgenommene_abbuchungen_erzeugen_keine_buchungen(c):
    a = Auszug(5000).zeile(10, "2026-03-03", "T1501", -900, "Hotel").zeile(11, "2026-03-05", "T1105", 900, "Hotel", zu=10)
    a.zeile(20, "2026-03-06", "T0403", -5000, ref="1").zeile(21, "2026-03-07", "T1101", 5000, zu=20)
    a.zeile(30, "2026-03-08", "T1501", -400, "Hotel")
    e = _einlesen(c, _ablegen(c, a))
    assert (e["zahlungen_neu"], e["uebergangen"], e["offen"]) == (0, 5, [])
    assert e["konten"][0]["kontostand"] == {"paypal": 5000, "kontor": 5000}   # die offene Einbehaltung zählt nicht als Ausgabe


def test_anfangsbestand_und_aelterer_auszug_danach(c):
    neu = _ablegen(c, Auszug(2500).zeile(20, "2026-01-03", "T0006", -500, "Laden"), "PayPal 2026")
    alt = _ablegen(c, Auszug(1000).zeile(10, "2025-05-03", "T0011", 1500, "Ben"), "PayPal 2025")
    assert _einlesen(c, neu)["konten"][0]["kontostand"] == {"paypal": 2000, "kontor": 2000}
    _einlesen(c, alt)
    pp = _konto(c)
    assert _saldo(c, pp) == 2000
    (anfang,) = [b for b in _buchungen(c) if any(x.startswith("paypal:anfang") for x in b["extern_ids"])]
    assert (anfang["datum"], anfang["splits"][0]["betrag"]) == ("2025-05-03", 1000)


def test_fremdwaehrung_zaehlt_mit_dem_betrag_in_euro(c):
    a = Auszug().zeile(10, "2026-03-03", "T0006", -1000, "Shop Inc", waehrung="USD", artikel=["Cable"])
    a.zeile(11, "2026-03-03", "T0200", 1000, zu=10, waehrung="USD").zeile(12, "2026-03-03", "T0200", -950, zu=10)
    a.zeile(13, "2026-03-03", "T0300", 950, zu=10)
    alt = _lastschrift(c, "2026-03-05", -950, {c.kat["Technik"]: 950})
    _einlesen(c, _ablegen(c, a))
    b = _mit(c, 12)
    assert (b["empfaenger"]["name"], b["verwendungszweck"]) == ("Shop Inc", "Cable")
    assert _gegen(b, _konto(c)) == {c.kat["Technik"]: 950} and _mit(c, 13)["id"] == alt


def test_ersatzbuchungen_aus_version_1_30_verschwinden(c):
    """Bis D-375 stand ein Einzug ohne Bankbuchung als Buchung gegen „Unkategorisiert“ im Konto."""
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 1000, "Laden GmbH"))
    _einlesen(c, pid)
    with db.verbinde(c.app.state.config.aktive_datenbank) as con:
        bid = buch.buchung_einfuegen(con, "2026-03-03", None, "PayPal: Einzug vom Bankkonto", "importiert", [
            {"konto_id": _konto(c), "betrag": 1000}, {"konto_id": buch.unkategorisiert_id(con), "betrag": -1000}], (), [f"paypal:{code(11)}"])
    e = _einlesen(c, pid)
    assert [o["grund"] for o in e["offen"]] == ["keine"] and bid not in {b["id"] for b in _buchungen(c)}
    assert e["konten"][0]["kontostand"] == {"paypal": 0, "kontor": -1000}


def test_paypal_bankbuchungen_ohne_gegenstueck_werden_genannt(c):
    """Sie bleiben, wie sie sind: Vielleicht gehören sie zu einem PayPal-Konto, dessen Auszug fehlt."""
    fremd = _lastschrift(c, "2026-03-15", -7777, {c.kat["Kleidung"]: 7777})
    _lastschrift(c, "2026-05-15", -8888, {c.kat["Kleidung"]: 8888})   # nach dem Ende des Auszugs
    a = Auszug(9000).zeile(10, "2026-03-01", "T0003", -100, "A").zeile(20, "2026-04-01", "T0003", -100, "B")
    e = _einlesen(c, _ablegen(c, a))
    assert [(x["buchung_id"], x["datum"], x["betrag"]) for x in e["bank_uebrig"]] == [(fremd, "2026-03-15", -7777)]
    assert _gegen(_ok(c.get(f"/api/buchungen/{fremd}"))) == {c.giro: -7777, c.kat["Kleidung"]: 7777}


def test_gleiche_zahlung_in_zwei_konten_bleibt_offen(c):
    alt = _lastschrift(c, "2026-03-05", -1000, {c.kat["Kleidung"]: 1000})
    a = _ablegen(c, Auszug().kauf(10, "2026-03-03", 1000, "Laden GmbH"))
    b = _ablegen(c, Auszug(0, "du@example.invalid").kauf(20, "2026-03-03", 1000, "Laden GmbH"))
    e = _einlesen(c, a, b, konten=[{"adresse": ICH, "name": "A"}, {"adresse": "du@example.invalid", "name": "B"}])
    assert [o["grund"] for o in e["offen"]] == ["mehrere"] * 2 and [x["buchung_id"] for x in e["bank_uebrig"]] == []
    assert _gegen(_ok(c.get(f"/api/buchungen/{alt}"))) == {c.giro: -1000, c.kat["Kleidung"]: 1000}


def test_ungueltige_datei_und_fehlende_verbindung(c):
    gut = _ablegen(c, Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH"))
    schlecht = _ablegen(c, b"a,b\n1,2\n", "PayPal anderes")
    r = c.post("/api/paypal/einlesen", json={"paperless_ids": [gut, schlecht], "konten": [{"adresse": ICH, "name": "PayPal"}]})
    assert (r.status_code, r.json()["fehler"]["code"]) == (422, "paypal_csv_ungueltig")
    assert _buchungen(c) == [] and _konto(c) is None
    for d in ({}, {"paperless_ids": []}, {"paperless_ids": ["1"]}, {"paperless_ids": [gut], "x": 1}):
        assert c.post("/api/paypal/einlesen", json=d).status_code == 422
    _ok(c.delete("/api/paperless"), 204)
    assert _ok(c.get("/api/paypal")) == {"konten": [], "paperless": False}
    assert c.get("/api/paypal/auszuege").status_code == 409


def test_bei_mehreren_konten_zaehlt_der_betrag_allein_nicht(c):
    """Passt der Händler nicht, kann die Lastschrift zum anderen PayPal-Konto gehören: offen statt geraten."""
    a = _ablegen(c, Auszug(0).zeile(10, "2026-01-03", "T0011", 1000, "Ben"))
    b = _ablegen(c, Auszug(0, "du@example.invalid").kauf(20, "2026-03-03", 1000, "Kabelwelt"))
    _einlesen(c, a)
    alt = _lastschrift(c, "2026-03-05", -1000, {c.kat["Kleidung"]: 1000}, "PP.1.PP . SCHUHHAUS, Ihr Einkauf bei SCHUHHAUS")
    e = _einlesen(c, b, konten=[{"adresse": "du@example.invalid", "name": "PayPal B"}])
    assert [o["grund"] for o in e["offen"]] == ["haendler"]
    (giro,) = _buchungen(c, c.giro)
    assert giro["id"] == alt and _gegen(giro, c.giro) == {c.kat["Kleidung"]: 1000}
