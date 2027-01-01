"""Core-Tests zum Feature „verkettung“ (D-377): Buchungen als zusammengehörig markieren.

- ``POST /api/buchungen/mehrfach/verketten`` verbindet zwei oder mehr Buchungen zu einer Kette; Ketten, zu denen sie schon
  gehören, gehen darin auf. ``POST /api/buchungen/mehrfach/kette-loesen`` nimmt Buchungen wieder heraus; bleibt nur eine
  übrig, entfällt die Kette.
- Jede Buchung einer Kette trägt ``kette`` (``id``, ``buchung_ids``), in der Liste eines Kontos dazu ``rest``: was die Buchungen der
  Kette auf diesem Konto zusammen ergeben (nur, wenn mindestens zwei es berühren).
- Eine Kette ist nur eine Markierung: Splits, Status und Berichte bleiben, auch abgeglichene Buchungen lassen sich verketten.
- ``ketten=ja`` stellt in der nach Datum sortierten Liste die Buchungen einer Kette direkt untereinander.
- Filterausdruck ``verkettet``; Protokoll, Rückgängig und Sicherung (Schemaversion 16) kennen Ketten.
- Das Einlesen der PayPal-Auszüge verkettet jede Zahlung mit ihren Bankbuchungen.
"""

from __future__ import annotations

import io
import json
import zipfile

import pytest

from kontor import db

from .paypal_hilfen import Auszug, code
from .test_paypal import _ablegen, _einlesen, _konto, _lastschrift, _mit, c as paypal_client  # noqa: F401


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


@pytest.fixture
def buch(client):
    giro = _ok(client.post("/api/konten", json={"name": "Giro", "art": "girokonto"}), 201)["id"]
    kat = _ok(client.post("/api/konten", json={"name": "Kleidung", "art": "aufwand"}), 201)["id"]

    def neu(tag, betrag, **mehr):
        return _ok(client.post("/api/buchungen", json={"datum": f"2026-12-{tag:02d}", "verwendungszweck": f"Tag {tag}", **mehr, "splits": [
            {"konto_id": giro, "betrag": betrag}, {"konto_id": kat, "betrag": -betrag}]}), 201)["id"]
    client.giro, client.kat, client.neu = giro, kat, neu
    return client


def _verketten(c, *ids, status=200):
    return _ok(c.post("/api/buchungen/mehrfach/verketten", json={"buchung_ids": list(ids)}), status)


def _loesen(c, *ids):
    return _ok(c.post("/api/buchungen/mehrfach/kette-loesen", json={"buchung_ids": list(ids)}))


def _kette(c, b):
    return _ok(c.get(f"/api/buchungen/{b}")).get("kette")


def _liste(c, **p):
    return _ok(c.get("/api/buchungen", params={"konto_id": c.giro, **p}))


def _ids(c, **p):
    return [b["id"] for b in _liste(c, **p)["eintraege"]]


def _rueckgaengig(c):
    a = _ok(c.get("/api/aenderungen?limit=1"))["eintraege"][0]
    return _ok(c.post(f"/api/aenderungen/{a['id']}/rueckgaengig"))


def test_verketten_zeigt_partner_und_rest_und_aendert_sonst_nichts(buch):
    c = buch
    a, b, d = c.neu(1, -5000), c.neu(4, 3000), c.neu(9, -100)
    vorher = _ok(c.get(f"/api/buchungen/{a}"))
    assert "kette" not in vorher
    assert _verketten(c, b, a)["geaendert"] == [a, b]
    nachher = _ok(c.get(f"/api/buchungen/{a}"))
    kette = nachher.pop("kette")
    assert nachher == vorher and kette["buchung_ids"] == [a, b] and "rest" not in kette
    zeilen = {x["id"]: x for x in _liste(c)["eintraege"]}
    assert zeilen[a]["kette"] == zeilen[b]["kette"] == {"id": kette["id"], "buchung_ids": [a, b], "rest": -2000}
    assert "kette" not in zeilen[d]


def test_ketten_wachsen_verschmelzen_und_loesen_sich(buch):
    c = buch
    a, b, d, e, f = (c.neu(i, -100 * i) for i in range(1, 6))
    _verketten(c, a, b)
    _verketten(c, d, e)
    _verketten(c, b, d)
    assert _kette(c, a)["buchung_ids"] == [a, b, d, e] == _kette(c, e)["buchung_ids"]
    assert _verketten(c, a, e)["geaendert"] == []   # schon zusammen
    assert _loesen(c, b, f)["geaendert"] == [b]
    assert _kette(c, b) is None and _kette(c, a)["buchung_ids"] == [a, d, e]
    assert _loesen(c, a, d)["geaendert"] == [a, d, e]   # eine allein ist keine Kette
    assert [_kette(c, x) for x in (a, d, e)] == [None] * 3


def test_ungueltige_eingaben(buch):
    c = buch
    a, b = c.neu(1, -100), c.neu(2, -200)
    for falsch in ({}, {"buchung_ids": [a]}, {"buchung_ids": [a, a]}, {"buchung_ids": [a, b], "x": 1}):
        r = c.post("/api/buchungen/mehrfach/verketten", json=falsch)
        assert r.status_code == 422 and r.json()["fehler"]["code"] == "validierung", falsch
    for pfad in ("verketten", "kette-loesen"):
        r = c.post(f"/api/buchungen/mehrfach/{pfad}", json={"buchung_ids": [a, 99999]})
        assert r.status_code == 422 and r.json()["fehler"]["code"] == "referenz_unbekannt"
    assert _kette(c, a) is None


def test_hoechstens_fuenfzig_buchungen(buch):
    c = buch
    ids = [c.neu(1 + i % 28, -100) for i in range(51)]
    assert _verketten(c, *ids, status=422)["fehler"]["code"] == "kette_zu_gross"
    assert len(_verketten(c, *ids[:50])["geaendert"]) == 50
    assert _verketten(c, *ids[49:], status=422)["fehler"]["code"] == "kette_zu_gross"


def test_abgeglichene_buchungen_und_loeschen(buch):
    c = buch
    a, b, d = c.neu(1, -100), c.neu(2, 100), c.neu(3, 50)
    _ok(c.patch(f"/api/buchungen/{a}", json={"status": "abgeglichen"}))
    _verketten(c, a, b, d)
    _ok(c.post("/api/buchungen/mehrfach/loeschen", json={"buchung_ids": [d]}))
    assert _kette(c, a)["buchung_ids"] == [a, b]
    assert c.delete(f"/api/buchungen/{b}").status_code == 204
    assert _kette(c, a) is None
    _rueckgaengig(c)
    assert _kette(c, a)["buchung_ids"] == [a, b]


def test_rueckgaengig_und_wiederholen(buch):
    c = buch
    a, b, d = c.neu(1, -100), c.neu(2, 100), c.neu(3, 50)
    _verketten(c, a, b)
    eins = _kette(c, a)
    _verketten(c, b, d)
    _rueckgaengig(c)
    assert _kette(c, a) == _kette(c, b) == eins and _kette(c, d) is None
    _loesen(c, a)
    _rueckgaengig(c)
    assert _kette(c, a) == eins
    _rueckgaengig(c)   # wiederholt das Lösen
    assert _kette(c, a) is None


def test_ketten_stehen_in_der_liste_beieinander(buch):
    c = buch
    a, b, d, e, f = (c.neu(t, -100) for t in (1, 3, 5, 7, 9))
    _verketten(c, a, d, f)
    _verketten(c, b, e)
    assert _ids(c, sortierung="-datum") == [f, e, d, b, a]   # ohne den Parameter wie bisher
    ab = [f, d, a, e, b]
    assert _ids(c, sortierung="-datum", ketten="ja") == ab
    assert _ids(c, sortierung="datum", ketten="ja") == [a, d, f, b, e]
    assert _ids(c, sortierung="betrag", ketten="ja") == _ids(c, sortierung="betrag")
    assert sum((_ids(c, sortierung="-datum", ketten="ja", pro_seite=2, seite=s) for s in (1, 2, 3)), []) == ab
    for stelle, x in enumerate(ab):
        assert _liste(c, sortierung="-datum", ketten="ja", position_id=x)["position"] == stelle
    # ein Filter, der einen Partner ausblendet: der Rest der Kette rückt an die Stelle der jüngsten sichtbaren Buchung
    assert _ids(c, sortierung="-datum", ketten="ja", bis="2026-12-08") == [e, b, d, a]
    # die laufende Summe bleibt der Stand am Tag der Buchung
    salden = dict(zip(ab, _liste(c, sortierung="-datum", ketten="ja")["salden"], strict=True))
    assert salden == {a: -100, b: -200, d: -300, e: -400, f: -500}


def test_filter_verkettet(buch):
    c = buch
    a, b, d = c.neu(1, -100), c.neu(2, 100), c.neu(3, 50)
    _verketten(c, a, b)
    assert _ids(c, filter="verkettet") == [a, b] and _ids(c, filter="not verkettet") == [d]
    r = _ok(c.post("/api/ausdruck/pruefen", json={"ausdruck": "verkettet", "kontext": "regel"}))
    assert not r["gueltig"]


def test_sicherung_rundreise(buch):
    c = buch
    a, b = c.neu(1, -100), c.neu(2, 100)
    _verketten(c, a, b)
    kette = _kette(c, a)
    roh = c.get("/api/sicherung").content
    with zipfile.ZipFile(io.BytesIO(roh)) as z:
        assert json.loads(z.read("manifest.json"))["schemaversion"] >= 16
    datei = {"datei": ("k.zip", roh, "application/zip")}
    assert _ok(c.post("/api/sicherung/einspielen?trocken=true", files=datei))["geaendert"] is False
    _loesen(c, a)
    assert _ok(c.post("/api/sicherung/einspielen?trocken=true", files=datei))["geaendert"] is True
    _ok(c.post("/api/sicherung/einspielen?bestaetigt=true", files=datei))
    assert _kette(c, a) == kette


# ---------------------------------------------------------------------------------------------- PayPal


def test_paypal_verkettet_zahlung_mit_einzug(paypal_client):  # noqa: F811
    c = paypal_client
    _lastschrift(c, "2026-03-05", -3000, {c.kat["Kleidung"]: 3000})
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH", bank=3000).zeile(30, "2026-03-09", "T0006", -500, "Anderer"))
    _einlesen(c, pid)
    kauf, bank = _mit(c, 10), _mit(c, 11)
    assert kauf["kette"]["buchung_ids"] == sorted([kauf["id"], bank["id"]])
    assert "kette" not in _mit(c, 30)   # ohne Bankbuchung keine Kette
    zeile = next(b for b in _ok(c.get("/api/buchungen", params={"konto_id": _konto(c)}))["eintraege"] if b["id"] == kauf["id"])
    assert zeile["kette"]["rest"] == -1200   # kam aus dem Guthaben


def test_paypal_holt_ketten_beim_naechsten_einlesen_nach(paypal_client):  # noqa: F811
    c = paypal_client
    _lastschrift(c, "2026-03-05", -4200, {c.kat["Kleidung"]: 4200})
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH"))
    _einlesen(c, pid)
    kauf, bank = _mit(c, 10), _mit(c, 11)
    _loesen(c, kauf["id"])
    _einlesen(c, pid)
    assert _mit(c, 10)["kette"]["buchung_ids"] == sorted([kauf["id"], bank["id"]])
    assert _einlesen(c, pid)["aenderung_id"] is None


def test_paypal_laesst_von_hand_gesetzte_ketten_stehen(paypal_client):  # noqa: F811
    c = paypal_client
    alt = _lastschrift(c, "2026-03-05", -4200, {c.kat["Kleidung"]: 4200})
    andere = _lastschrift(c, "2026-03-20", -100, {c.kat["Technik"]: 100})
    _verketten(c, alt, andere)
    _einlesen(c, _ablegen(c, Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH")))
    assert _mit(c, 10)["kette"]["buchung_ids"] == sorted([alt, andere, _mit(c, 10)["id"]])


# ---------------------------------------------------------------------------------------------- Bankreferenz (D-378)


def _zweck(ref):
    return f"{ref}/PP.1234.PP/. LADEN, Ihr Einkauf bei LADEN End-to-End-Ref.: {ref} CORE / Mandatsref.: 4YS0000000000"


R1, R2, R3 = "1000000000001", "1000000000002", "1000000000003"


def test_bankreferenz_schlaegt_betrag_und_datum(paypal_client):  # noqa: F811
    c = paypal_client
    # gleicher Betrag, gleicher Händler, vertauschte Folge: nur die Referenz sagt, was zusammengehört
    zwei = _lastschrift(c, "2026-03-05", -2199, {c.kat["Kleidung"]: 2199}, zweck=_zweck(R2))
    eins = _lastschrift(c, "2026-03-06", -2199, {c.kat["Technik"]: 2199}, zweck=_zweck(R1))
    a = Auszug().kauf(10, "2026-03-03", 2199, "LADEN", ref=R1).kauf(20, "2026-03-04", 2199, "LADEN", ref=R2)
    _einlesen(c, _ablegen(c, a))
    assert (_mit(c, 11)["id"], _mit(c, 21)["id"]) == (eins, zwei)
    assert _mit(c, 10)["kette"]["buchung_ids"] == sorted([eins, _mit(c, 10)["id"]])


def test_fremde_bankreferenz_wird_nie_nach_betrag_zugeordnet(paypal_client):  # noqa: F811
    c = paypal_client
    _lastschrift(c, "2026-03-05", -2199, {c.kat["Kleidung"]: 2199}, zweck=_zweck(R3))   # gehört zu einer Zahlung ohne Auszug
    e = _einlesen(c, _ablegen(c, Auszug().kauf(10, "2026-03-03", 2199, "LADEN", ref=R1)))
    assert (e["umbuchungen"], [o["grund"] for o in e["offen"]]) == (0, ["keine"])
    # ohne Referenz im Text entscheidet weiter der Betrag
    ohne = _lastschrift(c, "2026-03-06", -2199, {c.kat["Kleidung"]: 2199})
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 2199, "LADEN", ref=R1), "PayPal 2")
    assert _einlesen(c, pid)["umbuchungen"] == 1 and _mit(c, 11)["id"] == ohne


def test_von_hand_umgebuchte_und_falsch_gemerkte_folgen_der_referenz(paypal_client):  # noqa: F811
    c = paypal_client
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 2199, "LADEN", ref=R1).kauf(20, "2026-03-04", 2199, "LADEN", ref=R2))
    _einlesen(c, pid)
    pp = _konto(c)
    zwei = _lastschrift(c, "2026-03-05", -2199, {pp: 2199}, zweck=_zweck(R2))
    eins = _lastschrift(c, "2026-03-06", -2199, {pp: 2199}, zweck=_zweck(R1))
    _einlesen(c, pid)
    assert (_mit(c, 11)["id"], _mit(c, 21)["id"]) == (eins, zwei)
    # so, wie es vor D-378 nach dem Betrag gemerkt wurde: vertauscht
    con = db.verbinde(c.app.state.config.aktive_datenbank)
    con.execute("DELETE FROM buchung_kette")
    con.execute("DELETE FROM buchung_extern WHERE buchung_id IN (?, ?)", (eins, zwei))
    con.executemany("INSERT INTO buchung_extern (buchung_id, extern_id) VALUES (?, ?)",
                    [(zwei, f"paypal:{code(11)}"), (eins, f"paypal:{code(21)}")])
    con.close()
    _verketten(c, _mit(c, 10)["id"], zwei)
    _einlesen(c, pid)
    assert (_mit(c, 11)["id"], _mit(c, 21)["id"]) == (eins, zwei)
    assert _mit(c, 10)["kette"]["buchung_ids"] == sorted([eins, _mit(c, 10)["id"]])
    assert _mit(c, 20)["kette"]["buchung_ids"] == sorted([zwei, _mit(c, 20)["id"]])
    assert _einlesen(c, pid)["aenderung_id"] is None
