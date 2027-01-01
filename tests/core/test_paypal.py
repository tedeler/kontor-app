"""Core-Tests zum Feature „paypal-konto“ (D-372): PayPal-Konten, die Kontor auf Knopfdruck aus den CSV in Paperless füllt.

- ``GET /api/paypal/auszuege`` nennt die PayPal-CSV aus Paperless mit Zeitraum und Stand.
- ``POST /api/paypal/einlesen`` bucht jede Zahlung einmal (Kennung ``paypal:<Transaktionscode>``) auf das PayPal-Konto.
- Die Lastschrift auf dem Girokonto wird zur Umbuchung Giro → PayPal; was an ihr hing (Kategorien, Tags, Kommentare, Dokumente),
  geht auf die Zahlung über. Passen mehrere, ist die übernommene Kategorie vorläufig; gesperrte Buchungen bleiben (D-375).
- Übrig bleibt der PayPal-Stand: Fehlt eine Bankbuchung, entsteht keine Ersatzbuchung, und Kategorien vergibt das Einlesen nie selbst.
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
    assert len([b for b in _buchungen(c) if b["extern_ids"]]) == 2   # nur die Zahlungen, keine Ersatzbuchungen für die Einzüge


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
        for o in (*d["offen"], *d["konten"]):
            o.pop("konto_id")
    assert probe == echt


def _berichtet(c):
    r = _ok(c.get("/api/berichte/monat", params={"monat": "2026-03"}))
    return r["ausgaben"], r["einnahmen"]


def test_bankbuchungen_gleichen_zahlungen_aus_und_uebrig_bleibt_der_paypal_stand(c):
    """Auch bei mehreren passenden Bankbuchungen: Die Summe je Kategorie bleibt gleich, die Ausgabe zählt einmal."""
    tag = _ok(c.post("/api/tags", json={"name": "Urlaub"}), 201)["id"]
    ids = [_lastschrift(c, "2026-03-05", -1000, {k: 1000}, "PayPal", tag_ids=[tag]) for k in c.kat.values()]
    assert _berichtet(c) == (2000, 0)
    a = Auszug(500).kauf(10, "2026-03-03", 1000, "Laden GmbH").kauf(20, "2026-03-04", 1000, "Anderer")
    e = _einlesen(c, _ablegen(c, a))
    pp = _konto(c)
    assert (e["umbuchungen"], e["zu_pruefen"], e["offen"]) == (2, 2, []) and _saldo(c, pp) == 500
    assert _berichtet(c) == (2000, 0)
    assert [_gegen(_ok(c.get(f"/api/buchungen/{i}"))) for i in ids] == [{c.giro: -1000, pp: 1000}] * 2
    zahlungen = [_mit(c, n) for n in (10, 20)]
    assert {k for z in zahlungen for k in _gegen(z, pp)} == set(c.kat.values())
    assert [z["status"] for z in zahlungen] == ["vorlaeufig"] * 2
    assert not zahlungen[0]["tags"] and _ok(c.get(f"/api/buchungen/{ids[0]}"))["tags"]   # geraten wird nur die Kategorie


def test_fehlende_bankbuchung_ohne_ersatz_und_von_hand_umgebuchte_wird_erkannt(c):
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 1000, "Laden GmbH"))
    e = _einlesen(c, pid)
    (o,) = e["offen"]
    assert (o["grund"], o["datum"], o["betrag"], o["name"]) == ("keine", "2026-03-03", 1000, "Laden GmbH") and "buchung_id" not in o
    assert len(_buchungen(c)) == 1 and _berichtet(c) == (1000, 0)
    assert e["konten"][0]["kontostand"] == {"paypal": 0, "kontor": -1000}
    # ohne Hinweis auf PayPal im Text: von Hand auf das PayPal-Konto gebucht
    alt = _ok(c.post("/api/buchungen", json={"datum": "2026-03-05", "verwendungszweck": "Einzug", "splits": [
        {"konto_id": c.giro, "betrag": -1000}, {"konto_id": c.kat["Technik"], "betrag": 1000}]}), 201)["id"]
    _ok(c.put(f"/api/buchungen/{alt}/kategorie", json={"kategorie_id": _konto(c)}))
    e = _einlesen(c, pid)
    assert e["offen"] == [] and _mit(c, 11)["id"] == alt and e["konten"][0]["kontostand"] == {"paypal": 0, "kontor": 0}
    assert _einlesen(c, pid)["aenderung_id"] is None


def test_kategorien_vergibt_das_einlesen_nie_selbst(c):
    _ok(c.post("/api/regeln", json={"name": "Musik", "kategorie_id": c.kat["Technik"], "aktiv": True, "prioritaet": 1,
                                    "bedingungen": [{"feld": "empfaenger", "operator": "enthaelt", "wert": "Musikdienst"}]}), 201)
    e = _einlesen(c, _ablegen(c, Auszug(5000).zeile(10, "2026-03-03", "T0003", -999, "Musikdienst AB")))
    b = _mit(c, 10)
    assert (b["kategorie_id"], b["status"], b["vorschlag"], e["ohne_kategorie"]) == (None, "importiert", None, 1)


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
