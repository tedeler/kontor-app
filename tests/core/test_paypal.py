"""Core-Tests zum Feature „paypal-konto“ (D-372): PayPal-Konten, die Kontor auf Knopfdruck aus den CSV in Paperless füllt.

- ``GET /api/paypal/auszuege`` nennt die PayPal-CSV aus Paperless mit Zeitraum und Stand.
- ``POST /api/paypal/einlesen`` bucht jede Zahlung einmal (Kennung ``paypal:<Transaktionscode>``) auf das PayPal-Konto.
- Die Lastschrift auf dem Girokonto wird zur Umbuchung Giro → PayPal; was an ihr hing (Kategorien, Tags, Kommentare, Dokumente),
  geht auf die Zahlung über. Automatisch nur, was eindeutig ist; gesperrte Buchungen bleiben.
- Welches PayPal-Konto gemeint ist, sagt die eigene E-Mail-Adresse im Auszug; eine unbekannte Adresse ordnet der Anwender einmal zu.
- Jedes Einlesen ist eine Änderung, ``trocken`` liefert dasselbe Ergebnis, ohne etwas zu ändern.
"""

from __future__ import annotations

import pytest

from kontor import paypal
from kontor.plugins.paperless import MockPaperless

from .paypal_hilfen import ICH, KOPF, Auszug, code

EINSTELLUNG = {"url": "http://paperless.example.invalid:8000/", "token": "geheim", "kontor_url": "https://kontor.example.invalid/"}


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json() if r.content else None


@pytest.fixture
def c(mock_client):
    c = mock_client
    _ok(c.put("/api/paperless", json=EINSTELLUNG))
    c.giro = _ok(c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}), 201)["id"]
    c.kat = {n: _ok(c.post("/api/konten", json={"name": n, "art": "aufwand"}), 201)["id"] for n in ("Kleidung", "Technik")}
    c.pp = _ok(c.post("/api/empfaenger", json={"name": "PayPal Europe S.a.r.l."}), 201)["id"]
    return c


def _lastschrift(c, datum, betrag, teile, zweck="PP.1234.PP . LADEN, Ihr Einkauf bei LADEN", **mehr):
    """Buchung auf dem Girokonto, wie sie die Bank liefert; ``teile`` = Kategorie → Betrag."""
    return _ok(c.post("/api/buchungen", json={"datum": datum, "empfaenger_id": c.pp, "verwendungszweck": zweck, **mehr, "splits": [
        {"konto_id": c.giro, "betrag": betrag}, *({"konto_id": k, "betrag": b} for k, b in teile.items())]}), 201)["id"]


def _ablegen(c, a, titel="2026_PayPal_Auszug", typ="text/csv"):
    roh = a if isinstance(a, bytes) else a.roh()
    return MockPaperless.fuer(c.app.state.config).anlegen(titel, roh, titel + ".csv", "PayPal", typ=typ, datum="2026-01-02")


def _einlesen(c, *ids, trocken=False, konten=None):
    return _ok(c.post("/api/paypal/einlesen", json={"paperless_ids": list(ids), "trocken": trocken,
                                                    "konten": [{"adresse": ICH, "name": "PayPal"}] if konten is None else konten}))


def _buchungen(c, konto=None):
    return _ok(c.get("/api/buchungen", params={"pro_seite": 500, **({"konto_id": konto} if konto else {})}))["eintraege"]


def _mit(c, nr):
    (b,) = [b for b in _buchungen(c) if f"paypal:{code(nr)}" in b["extern_ids"]]
    return b


def _gegen(b, *ohne):
    return {s["konto_id"]: s["betrag"] for s in b["splits"] if s["konto_id"] not in ohne}


def _konto(c, adresse=ICH):
    return next((k["konto_id"] for k in _ok(c.get("/api/paypal"))["konten"] if adresse in k["adressen"]), None)


def _saldo(c, konto):
    return sum(s["betrag"] for b in _buchungen(c) for s in b["splits"] if s["konto_id"] == konto)


def test_zahlung_wird_gebucht_und_lastschrift_zur_umbuchung(c):
    alt = _lastschrift(c, "2026-03-05", -4200, {c.kat["Kleidung"]: 4200})
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH", ref="1012345678901", artikel=["Hose", "Hose"], rechnung="R-77"))
    assert _konto(c) is None
    e = _einlesen(c, pid)
    assert (e["zahlungen_neu"], e["umbuchungen"], e["offen"]) == (1, 1, [])
    pp = _konto(c)
    assert _ok(c.get(f"/api/konten/{pp}"))["name"] == "PayPal"
    kauf, bank = _mit(c, 10), _mit(c, 11)
    assert (kauf["datum"], kauf["empfaenger"]["name"]) == ("2026-03-03", "Laden GmbH")
    assert kauf["verwendungszweck"] == "Hose · Rechnung R-77"
    assert _gegen(kauf, pp) == {c.kat["Kleidung"]: 4200}
    assert bank["id"] == alt and bank["datum"] == "2026-03-05" and bank["ist_umbuchung"]
    assert _gegen(bank) == {c.giro: -4200, pp: 4200}
    assert _saldo(c, pp) == 0
    assert e["konten"][0]["kontostand"] == {"paypal": 0, "kontor": 0}


def test_nochmal_einlesen_aendert_nichts_und_ueberschneidung_bucht_einmal(c):
    a = Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH")
    eins = _ablegen(c, a, "PayPal 1")
    _einlesen(c, eins)
    vorher = _buchungen(c)
    e = _einlesen(c, eins)
    assert (e["zahlungen_neu"], e["zahlungen_vorhanden"], e["aenderung_id"]) == (0, 1, None)
    assert _buchungen(c) == vorher
    zwei = _ablegen(c, a.kauf(20, "2026-04-03", 999, "Anderer"), "PayPal 2")
    assert _einlesen(c, eins, zwei)["zahlungen_neu"] == 1
    assert len([b for b in _buchungen(c) if b["extern_ids"]]) == 4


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


def test_rueckgaengig_stellt_alles_wieder_her(c):
    tag = _ok(c.post("/api/tags", json={"name": "Urlaub"}), 201)["id"]
    alt = _lastschrift(c, "2026-03-05", -5000, {c.kat["Kleidung"]: 2000, c.kat["Technik"]: 3000}, tag_ids=[tag])
    _ok(c.post(f"/api/buchungen/{alt}/kommentare", json={"text": "fuer Ben"}), 201)
    _ok(c.post("/api/dokumente", params={"buchung_id": alt}, files={"datei": ("r.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")}), 201)
    vorher, konten = _buchungen(c), _ok(c.get("/api/konten"))
    pid = _ablegen(c, Auszug(700).kauf(10, "2026-03-03", 5000, "Laden GmbH").kauf(20, "2026-03-09", 100, "Noch einer"))
    e = _einlesen(c, pid)
    _ok(c.post(f"/api/aenderungen/{e['aenderung_id']}/rueckgaengig"))
    assert _buchungen(c) == vorher and _ok(c.get("/api/konten")) == konten
    assert _einlesen(c, pid)["umbuchungen"] == 1


def test_trocken_aendert_nichts_und_sagt_dasselbe(c):
    _lastschrift(c, "2026-03-05", -4200, {c.kat["Kleidung"]: 4200})
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH").kauf(20, "2026-03-09", 100, "Noch einer"))
    vorher = _buchungen(c)
    probe = _einlesen(c, pid, trocken=True)
    assert _buchungen(c) == vorher and _konto(c) is None
    assert probe["trocken"] and probe["aenderung_id"] is None
    echt = _einlesen(c, pid)
    for d in (probe, echt):   # IDs der neuen Buchungen und Konten gibt es in der Vorschau noch nicht
        d.pop("trocken"), d.pop("aenderung_id")
        for o in d["offen"]:
            o.pop("buchung_id")
        for o in (*d["offen"], *d["konten"]):
            o.pop("konto_id")
    assert probe == echt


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


def test_mehrdeutiges_bleibt_offen_und_unveraendert(c):
    ids = [_lastschrift(c, "2026-03-05", -1000, {k: 1000}, "PayPal") for k in c.kat.values()]
    vorher = [_ok(c.get(f"/api/buchungen/{i}")) for i in ids]
    e = _einlesen(c, _ablegen(c, Auszug().kauf(10, "2026-03-03", 1000, "Laden GmbH")))
    assert e["umbuchungen"] == 0
    (o,) = e["offen"]
    assert (o["grund"], o["datum"], o["betrag"], o["name"]) == ("mehrere", "2026-03-03", 1000, "Laden GmbH")
    assert o["buchung_id"] == _mit(c, 11)["id"]
    assert [_ok(c.get(f"/api/buchungen/{i}")) for i in ids] == vorher
    # Von Hand: die Lastschrift dem PayPal-Konto zuordnen, der wartende Einzug wird ihre Gegenseite
    _ok(c.put(f"/api/buchungen/{ids[0]}/kategorie", json={"kategorie_id": _konto(c)}))
    assert _mit(c, 11)["id"] == ids[0]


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
    assert e["konten"][0]["kontostand"] == {"paypal": 0, "kontor": 0}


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


def test_regeln_gelten_fuer_zahlungen_ohne_lastschrift(c):
    _ok(c.post("/api/regeln", json={"name": "Musik", "kategorie_id": c.kat["Technik"], "aktiv": True, "prioritaet": 1,
                                    "bedingungen": [{"feld": "empfaenger", "operator": "enthaelt", "wert": "Musikdienst"}]}), 201)
    _einlesen(c, _ablegen(c, Auszug(5000).zeile(10, "2026-03-03", "T0003", -999, "Musikdienst AB")))
    b = _mit(c, 10)
    assert b["kategorie_id"] == c.kat["Technik"] and b["status"] == "vorlaeufig"


def test_liste_der_auszuege_aus_paperless(c):
    assert _ok(c.get("/api/paypal/auszuege"))["auszuege"] == []
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH"))
    _ablegen(c, b"%PDF-1.4\n", "PayPal Monatsauszug", "application/pdf")
    kaputt = _ablegen(c, b"a,b\n1,2\n", "PayPal anderes")
    aus = {a["paperless_id"]: a for a in _ok(c.get("/api/paypal/auszuege"))["auszuege"]}
    assert set(aus) == {pid, kaputt}
    a = aus[pid]
    assert (a["stand"], a["von"], a["bis"], a["zahlungen"], a["neu"], a["titel"]) == (
        "neu", "2026-03-03", "2026-03-03", 1, 1, "2026_PayPal_Auszug")
    assert aus[kaputt]["stand"] == "ungueltig" and "Spalten" in aus[kaputt]["hinweis"]
    _einlesen(c, pid)
    assert {a["paperless_id"]: a["stand"] for a in _ok(c.get("/api/paypal/auszuege"))["auszuege"]}[pid] == "eingelesen"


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


def test_lesen_prueft_kopf_betraege_und_verlauf():
    a = Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH")
    assert paypal.lesen(a.roh()).luecken == 0
    with pytest.raises(paypal.AuszugFehler, match="Spalten"):
        paypal.lesen(a.roh([k for k in KOPF if k != "Netto"]))
    with pytest.raises(paypal.AuszugFehler, match="Zeile 2"):
        paypal.lesen(a.roh().replace(b'"-42,00"', b'"-42.00"'))
    a.zeilen[1]["Guthaben"] = "9,99"
    assert paypal.lesen(a.roh()).luecken == 1


def test_zwei_konten_werden_an_der_eigenen_adresse_unterschieden(c):
    """Beide Auszüge zusammen: gleiche Beträge, Zuordnung der Lastschriften über den Händler, je Konto eigener Stand."""
    eins = _lastschrift(c, "2026-03-05", -1000, {c.kat["Kleidung"]: 1000}, "PP.1.PP . SCHUHHAUS, Ihr Einkauf bei SCHUHHAUS")
    zwei = _lastschrift(c, "2026-03-05", -1000, {c.kat["Technik"]: 1000}, "PP.1.PP . KABELWELT, Ihr Einkauf bei KABELWELT")
    a = _ablegen(c, Auszug(500).kauf(10, "2026-03-03", 1000, "Schuhhaus AG"))
    b = _ablegen(c, Auszug(700, "DU@example.invalid").kauf(20, "2026-03-03", 1000, "Kabelwelt"))
    namen = [{"adresse": ICH, "name": "PayPal A"}, {"adresse": "du@example.invalid", "name": "PayPal B"}]
    e = _einlesen(c, a, b, konten=namen)
    ka, kb = _konto(c), _konto(c, "du@example.invalid")
    assert ka != kb and [(k["konto_id"], k["name"], k["kontostand"]) for k in e["konten"]] == [
        (ka, "PayPal A", {"paypal": 500, "kontor": 500}), (kb, "PayPal B", {"paypal": 700, "kontor": 700})]
    assert _mit(c, 11)["id"] == eins and _gegen(_mit(c, 11)) == {c.giro: -1000, ka: 1000}
    assert _mit(c, 21)["id"] == zwei and _gegen(_mit(c, 20), kb) == {c.kat["Technik"]: 1000}
    liste = {x["paperless_id"]: (x["adresse"], x["konto_id"]) for x in _ok(c.get("/api/paypal/auszuege"))["auszuege"]}
    assert liste == {a: (ICH, ka), b: ("du@example.invalid", kb)}


def test_unbekannte_adresse_wird_einmal_zugeordnet(c):
    a = _ablegen(c, Auszug().zeile(10, "2026-03-03", "T0011", 1000, "Ben"))
    r = c.post("/api/paypal/einlesen", json={"paperless_ids": [a]})
    assert (r.status_code, r.json()["fehler"]["code"]) == (409, "paypal_adresse_unbekannt") and ICH not in r.text
    _einlesen(c, a)
    neu = _ablegen(c, Auszug(1000, "neu@example.invalid").zeile(20, "2026-04-03", "T0011", 500, "Ben"))
    assert _einlesen(c, neu, konten=[{"adresse": "neu@example.invalid", "konto_id": _konto(c)}])["konten"][0]["kontostand"] == {
        "paypal": 1500, "kontor": 1500}
    assert _ok(c.get("/api/paypal"))["konten"] == [{"konto_id": _konto(c), "name": "PayPal", "adressen": [ICH, "neu@example.invalid"]}]
    assert _einlesen(c, a, neu, konten=[])["zahlungen_vorhanden"] == 2
    for k in ({"adresse": ICH}, {"adresse": ICH, "konto_id": 1, "name": "x"}):
        assert c.post("/api/paypal/einlesen", json={"paperless_ids": [a], "konten": [k]}).status_code == 422
    fremd = _ablegen(c, Auszug(0, "x@example.invalid").zeile(30, "2026-04-03", "T0011", 500, "Ben"))
    r = c.post("/api/paypal/einlesen", json={"paperless_ids": [fremd], "konten": [{"adresse": "x@example.invalid", "konto_id": c.giro}]})
    assert (r.status_code, r.json()["fehler"]["code"]) == (409, "paypal_konto_falsch")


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
