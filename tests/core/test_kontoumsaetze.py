"""Core-Tests zum Feature „kontoumsaetze-csv“ (D-381): Verrechnungskonto aus CSV in Paperless.

- ``GET /api/kontoumsaetze/auszuege`` nennt die Dateien mit Zeitraum und Stand (aus dem Buchbestand abgeleitet).
- ``POST /api/kontoumsaetze/einlesen`` bucht jeden Umsatz einmal (Kennung = ``umsatz_id``) gegen „Unkategorisiert“.
- Steht die Gegenseite auf einem anderen Bestandskonto und nennt eine Seite die IBAN der anderen, entsteht eine Umbuchung.
- Der Anfangsbestand folgt aus dem Saldo der ältesten Zeile. Eine unlesbare Datei ändert nichts; die Meldung nennt keine Werte.
"""

from __future__ import annotations

import pytest

from kontor import kontoumsaetze
from kontor.plugins.paperless import MockPaperless

from .kontoumsaetze_hilfen import DEPOT, ETF, GIRO, KOPF, Umsaetze, beispiel

ANFANG = f"depotbank:anfang:{DEPOT}"


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json() if r.content else None


@pytest.fixture
def c(mock_client):
    c = mock_client
    _ok(c.put("/api/paperless", json={"url": "http://paperless.example.invalid", "token": "geheim", "kontor_url": "https://kontor.example.invalid"}))
    c.giro = _ok(c.post("/api/konten", json={"name": "Giro", "art": "girokonto", "iban": GIRO}), 201)["id"]
    c.kat = _ok(c.post("/api/konten", json={"name": "Sparen", "art": "aufwand"}), 201)["id"]
    return c


def _ablegen(c, u, titel="Kontoumsätze 2026 (0001)", datei="umsaetze.csv", typ="text/csv"):
    return MockPaperless.fuer(c.app.state.config).anlegen(titel, u if isinstance(u, bytes) else u.roh(), datei, typ=typ, datum="2026-01-02")


def _ersetzen(c, pid, u):
    """Neue Dateiversion desselben Dokuments."""
    with MockPaperless.fuer(c.app.state.config)._con() as con:
        con.execute("UPDATE dokument SET inhalt = ? WHERE id = ?", (u.roh(), pid))


def _senden(c, *ids, trocken=False, konten=None):
    wahl = [{"iban": DEPOT, "name": "Verrechnung"}] if konten is None else konten
    return c.post("/api/kontoumsaetze/einlesen", json={"paperless_ids": list(ids), "trocken": trocken, "konten": wahl})


def _einlesen(c, *ids, **k):
    return _ok(_senden(c, *ids, **k))


def _buchungen(c):
    return _ok(c.get("/api/buchungen", params={"pro_seite": 500}))["eintraege"]


def _mit(c, kennung):
    return next((b for b in _buchungen(c) if (kennung if isinstance(kennung, str) else f"depotbank:{kennung}") in b["extern_ids"]), None)


def _konto(c, iban=DEPOT):
    return next((k["id"] for k in _ok(c.get("/api/konten")) if k["iban"] == iban), None)


def _stand(c, pid):
    return next(a for a in _ok(c.get("/api/kontoumsaetze/auszuege"))["auszuege"] if a["paperless_id"] == pid)


def _ueberweisung(c, datum, cent, gegen=DEPOT, konto=None, kat=None):
    """Buchung auf dem Girokonto, wie die Bank sie liefert; ohne ``kat`` auf „Unkategorisiert“."""
    from kontor import buch, db, protokoll
    con = db.verbinde(c.app.state.config.aktive_datenbank)
    try:
        with protokoll.protokolliert(con, "test", "test", "2026-01-01T00:00:00Z"):
            return buch.buchung_einfuegen(con, datum, None, "Dauerauftrag", "importiert", [
                {"konto_id": konto or c.giro, "betrag": cent}, {"konto_id": kat or buch.unkategorisiert_id(con), "betrag": -cent}], (), (), gegen_iban=gegen)
    finally:
        con.close()


# ---------------------------------------------------------------------------------------------- Einlesen


def test_beispiel_probelauf_einlesen_und_rueckgaengig(c):
    pid = _ablegen(c, beispiel())
    _ablegen(c, b"%PDF", datei="k.pdf", typ="application/pdf")
    _ablegen(c, beispiel(), "Depotauszug")
    (a,) = _ok(c.get("/api/kontoumsaetze/auszuege"))["auszuege"]
    assert (a["paperless_id"], a["stand"], a["von"], a["bis"], a["umsaetze"], a["neu"], a["hinweis"], a["iban"], a["konto_id"]) == (
        pid, "neu", "2026-01-02", "2026-03-16", 3, 3, None, DEPOT, None)
    r = _senden(c, pid, konten=[])
    assert (r.status_code, r.json()["fehler"]["code"]) == (409, "kontoumsaetze_iban_unbekannt")

    probe = _einlesen(c, pid, trocken=True)
    assert _buchungen(c) == [] and _konto(c) is None
    e = _einlesen(c, pid)
    assert (e["umsaetze_neu"], e["umsaetze_vorhanden"], e["umbuchungen"], e["pruefen"]) == (3, 0, 0, [])
    (k,) = e["konten"]
    assert (k["konto_id"], k["name"], k["anfang"], k["kontostand"]) == (_konto(c), "Verrechnung", "gesetzt", {"auszug": 35321, "kontor": 35321})
    ohne = lambda x: {**x, "trocken": 0, "aenderung_id": 0, "konten": [{**y, "konto_id": 0} for y in x["konten"]]}   # noqa: E731
    assert ohne(probe) == ohne(e) and probe["konten"][0]["konto_id"] is None

    b = _mit(c, 1001)
    assert (b["datum"], b["empfaenger"]["name"], b["gegen_iban"], b["verwendungszweck"]) == ("2026-01-02", "Erika Beispiel", GIRO, "Einzahlung · Sparrate Januar")
    assert [s["betrag"] for s in b["splits"]] == [50000, -50000] and b["status"] == "importiert"
    b = _mit(c, 1002)   # die ISIN steht schon im Verwendungszweck
    assert (b["empfaenger"]["name"], b["verwendungszweck"]) == ("Muster Welt ETF", "Kauf Sparplan · Muster Welt ETF · XX0000000001")
    assert _mit(c, 1003)["verwendungszweck"] == "Dividende · Muster Welt ETF · Ausschüttung; Muster Welt ETF · XX0000000001"
    assert [(s["konto_id"], s["betrag"]) for s in _mit(c, ANFANG)["splits"]][0] == (_konto(c), 10000)
    assert _stand(c, pid)["stand"] == "eingelesen"

    vorher, n = _buchungen(c), len(_ok(c.get("/api/aenderungen"))["eintraege"])
    zweites = _einlesen(c, pid, konten=[])
    assert (zweites["umsaetze_neu"], zweites["umsaetze_vorhanden"], zweites["aenderung_id"]) == (0, 3, None)
    assert _buchungen(c) == vorher and len(_ok(c.get("/api/aenderungen"))["eintraege"]) == n
    _ok(c.post(f"/api/aenderungen/{e['aenderung_id']}/rueckgaengig"))
    assert _buchungen(c) == [] and _konto(c) is None and _stand(c, pid)["stand"] == "neu"


def test_neue_dateiversion_bringt_nur_neue_zeilen(c):
    pid = _ablegen(c, beispiel())
    _einlesen(c, pid)
    _ok(c.patch(f"/api/buchungen/{_mit(c, 1003)['id']}", json={"verwendungszweck": "von Hand"}))
    _ersetzen(c, pid, beispiel().zeile(1004, "2026-04-01", -1000, "Auszahlung"))
    a = _stand(c, pid)
    assert (a["stand"], a["umsaetze"], a["neu"]) == ("teilweise", 4, 1)
    e = _einlesen(c, pid)
    assert (e["umsaetze_neu"], e["umsaetze_vorhanden"]) == (1, 3) and e["konten"][0]["kontostand"] == {"auszug": 34321, "kontor": 34321}
    assert _mit(c, 1003)["verwendungszweck"] == "von Hand"


def test_zwei_jahre_in_beliebiger_reihenfolge(c):
    """Der ältere Auszug ersetzt den Anfangsbestand; verglichen wird am Tag der letzten Zeile."""
    alt = Umsaetze(2500).zeile(1, "2025-05-02", 7500)
    neu = Umsaetze(10000).zeile(2, "2026-01-02", 500)
    p_alt, p_neu = _ablegen(c, alt, "Kontoumsätze 2025"), _ablegen(c, neu)
    assert _einlesen(c, p_neu)["konten"][0]["anfang"] == "gesetzt"
    (k,) = _einlesen(c, p_alt)["konten"]
    assert (k["anfang"], k["kontostand"]) == ("ersetzt", {"auszug": 10000, "kontor": 10000})
    (anfang,) = [b for b in _buchungen(c) if ANFANG in b["extern_ids"]]
    assert anfang["datum"] == "2025-05-02" and anfang["splits"][0]["betrag"] == 2500
    (k,) = _einlesen(c, p_neu, p_alt)["konten"]
    assert (k["anfang"], k["luecken"], k["kontostand"]) == ("unveraendert", 0, {"auszug": 10500, "kontor": 10500})


def test_ohne_saldo_und_mit_anderen_buchungen_kein_anfangsbestand(c):
    e = _einlesen(c, _ablegen(c, Umsaetze(None).zeile(1, "2026-01-02", 500)))
    (k,) = e["konten"]
    assert (k["anfang"], k["kontostand"]) == ("ohne_saldo", None) and _mit(c, ANFANG) is None
    _ok(c.post(f"/api/aenderungen/{e['aenderung_id']}/rueckgaengig"))
    depot = _ok(c.post("/api/konten", json={"name": "Depotkonto", "art": "girokonto"}), 201)["id"]
    _ueberweisung(c, "2025-12-01", 700, None, depot)
    assert depot in [k["konto_id"] for k in _ok(c.get("/api/kontoumsaetze"))["frei"]]
    (k,) = _einlesen(c, _ablegen(c, Umsaetze(700).zeile(1, "2026-01-02", 500)), konten=[{"iban": DEPOT, "konto_id": depot}])["konten"]
    assert (k["konto_id"], k["anfang"], k["andere"], k["kontostand"]) == (depot, "andere", 1, {"auszug": 1200, "kontor": 1200})
    assert _konto(c) == depot


def test_konto_mit_bankabruf_und_falsche_wahl(c):
    pid = _ablegen(c, Umsaetze(0, GIRO).zeile(1, "2026-01-02", 500))
    from kontor import db
    con = db.verbinde(c.app.state.config.aktive_datenbank)
    con.execute("INSERT INTO sync_konto_zustand (iban, konto_id) VALUES (?, ?)", (GIRO, c.giro))
    con.close()
    assert _stand(c, pid)["bankabruf"] is True
    r = _senden(c, pid)
    assert (r.status_code, r.json()["fehler"]["code"]) == (409, "kontoumsaetze_bankabruf")
    gut = _ablegen(c, beispiel())
    for ziel in (c.giro, c.kat, 99999):   # hat schon eine IBAN, kein Bestandskonto, gibt es nicht
        r = _senden(c, gut, konten=[{"iban": DEPOT, "konto_id": ziel}])
        assert (r.status_code, r.json()["fehler"]["code"]) == (409, "kontoumsaetze_konto_falsch")
    assert _buchungen(c) == []


# ---------------------------------------------------------------------------------------------- Umbuchungen


def test_umbuchung_eindeutig_mehrdeutig_gesperrt_und_ohne_nachweis(c):
    ids = {n: _ueberweisung(c, d, b, g, kat=k) for n, d, b, g, k in [
        ("gut", "2025-12-28", -50000, DEPOT, None), ("zu_frueh", "2026-01-26", -100, DEPOT, None), ("fremd", "2026-02-01", -200, "DE52000000000000000003", None),
        ("a", "2026-03-01", -300, DEPOT, None), ("b", "2026-03-02", -300, DEPOT, None), ("fest", "2026-04-01", -400, DEPOT, None),
        ("ohne", "2026-05-01", -500, None, None), ("kat", "2026-06-01", -600, DEPOT, c.kat), ("kauf", "2026-07-02", 700, DEPOT, None)]}
    _ok(c.patch(f"/api/buchungen/{ids['fest']}", json={"status": "bestaetigt"}))
    _ok(c.patch(f"/api/buchungen/{ids['fest']}", json={"status": "abgeglichen"}))
    u = Umsaetze().zeile(1, "2026-01-02", 50000).zeile(2, "2026-02-01", 100).zeile(3, "2026-02-01", 200).zeile(4, "2026-03-01", 300)
    u.zeile(5, "2026-04-01", 400).zeile(6, "2026-05-01", 500).zeile(7, "2026-06-01", 600).zeile(8, "2026-07-01", -700, "Kauf", "Kauf", **ETF)
    vorher = {b["id"]: b for b in _buchungen(c)}
    e = _einlesen(c, _ablegen(c, u))
    assert (e["umsaetze_neu"], e["umbuchungen"]) == (8, 1)
    assert [(p["datum"], p["betrag"], p["grund"], p["buchung_id"]) for p in e["pruefen"]] == [
        ("2026-03-01", 300, "mehrere", None), ("2026-04-01", 400, "gesperrt", ids["fest"]), ("2026-05-01", 500, "iban", ids["ohne"]),
        ("2026-06-01", 600, "kategorie", ids["kat"])]
    b = _mit(c, 1)
    assert (b["id"], b["datum"], b["ist_umbuchung"]) == (ids["gut"], "2025-12-28", True)
    assert {s["konto_id"]: s["betrag"] for s in b["splits"]} == {c.giro: -50000, _konto(c): 50000}
    nachher = {b["id"]: b for b in _buchungen(c)}
    assert all(nachher[i] == vorher[i] for n, i in ids.items() if n != "gut")
    assert e["konten"][0]["kontostand"]["auszug"] == e["konten"][0]["kontostand"]["kontor"]


def test_automatische_kategorie_zaehlt_nicht_als_zugeordnet(c):
    """Eine Regel hat die Sparrate schon kategorisiert: Sie wird trotzdem zur Umbuchung."""
    bid = _ueberweisung(c, "2026-01-02", -50000)
    _ok(c.post("/api/regeln", json={"name": "Sparen", "ausdruck": '"dauer" in vwz', "kategorie_id": c.kat}), 201)
    _ok(c.post("/api/regeln/anwenden", json={}))
    assert next(b for b in _buchungen(c) if b["id"] == bid)["vorschlag"]
    assert _einlesen(c, _ablegen(c, beispiel()))["umbuchungen"] == 1
    b = _mit(c, 1001)
    assert (b["id"], b["ist_umbuchung"], b["vorschlag"], b["status"]) == (bid, True, None, "importiert")


def test_von_hand_umgebuchte_bekommt_nur_die_kennung(c):
    depot = _ok(c.post("/api/konten", json={"name": "Depotkonto", "art": "girokonto"}), 201)["id"]
    bid = _ueberweisung(c, "2025-12-30", -50000)
    _ok(c.put(f"/api/buchungen/{bid}/kategorie", json={"kategorie_id": depot}))
    _ok(c.patch(f"/api/buchungen/{bid}", json={"status": "abgeglichen"}))
    e = _einlesen(c, _ablegen(c, beispiel()), konten=[{"iban": DEPOT, "konto_id": depot}])
    assert (e["umsaetze_neu"], e["umbuchungen"], e["konten"][0]["anfang"]) == (3, 1, "gesetzt")
    b = _mit(c, 1001)
    assert (b["id"], b["status"]) == (bid, "abgeglichen") and e["konten"][0]["kontostand"] == {"auszug": 35321, "kontor": 35321}


# ---------------------------------------------------------------------------------------------- Lesen


def test_jede_quelle_in_der_kennung_gilt(c):
    """D-384: Der Name vor dem Doppelpunkt ist frei. Wechselt ihn der Export, bleibt es bei einem Anfangsbestand."""
    _einlesen(c, _ablegen(c, Umsaetze(10000, quelle="haus-x").zeile(5, "2026-02-02", 500)))
    assert _mit(c, "haus-x:5") and _mit(c, f"haus-x:anfang:{DEPOT}")
    _einlesen(c, _ablegen(c, Umsaetze(9000, quelle="haus2").zeile(4, "2026-01-02", 1000), "Kontoumsätze früher", "b.csv"))
    anfang = [b for b in _buchungen(c) if any(":anfang:" in x for x in b["extern_ids"])]
    assert [b["extern_ids"] for b in anfang] == [[f"haus2:anfang:{DEPOT}"]] and anfang[0]["datum"] == "2026-01-02"


def test_kennungen_anderer_herkunft_zaehlen_nicht():
    for x in ("haus-x:1", "haus2:anfang:DE1"):
        assert kontoumsaetze.ist_umsatz(x), x
    for x in ("paypal:123", "paypal:anfang:a", "bank:1", "kmy:1", "gnc:1", "alf:1:2", "saldo:1", "kontor:1", "haus:x", "1"):
        assert not kontoumsaetze.ist_umsatz(x), x


def test_quoting_fuehrende_nullen_und_unbekannte_spalten():
    u = Umsaetze().zeile(1, "2026-01-02", -5, zweck='Ein "Zitat"; mit Semikolon', **ETF, neu="x")
    (x,) = kontoumsaetze.lesen(u.roh([*reversed(KOPF), "neu"])).umsaetze
    assert (x.betrag, x.wkn, x.saldo) == (-5, "000001", -5) and 'Ein "Zitat"; mit Semikolon' in x.text


GEHEIM = "GEHEIM"
FALSCH = [({"betrag": w}, "betrag") for w in ("1.234,56", "12,5", "1,234", "+1,00", "", GEHEIM)] + [
    ({"buchungstag": "2026-02-30"}, "buchungstag"), ({"buchungstag": "02.01.2026"}, "buchungstag"), ({"valuta": GEHEIM}, "valuta"),
    ({"iban": "DE10000000000000000001"}, "iban"), ({"iban": GIRO}, "iban"), ({"gegenpartei_iban": GEHEIM}, "gegenpartei_iban"), ({"waehrung": "USD"}, "waehrung"),
    ({"umsatz_id": "depotbank:1"}, "umsatz_id"), ({"umsatz_id": "depotbank:x1"}, "umsatz_id"), ({"umsatz_id": "paypal:7"}, "umsatz_id"),
    ({"umsatz_id": "7"}, "umsatz_id"), ({"buchungstag": "2026-01-01"}, "buchungstag"),
    ({"art": ""}, "art"), ({"verwendungszweck": " "}, "verwendungszweck"), ({"saldo": ""}, "saldo"), ({"saldo": "7.50"}, "saldo")]


def test_ungueltige_dateien_nennen_zeile_und_spalte_aber_keine_werte():
    for falsch, spalte in FALSCH:
        u = Umsaetze().zeile(1, "2026-01-02", 100).zeile(2, "2026-01-03", 100, GEHEIM, GEHEIM)
        u.zeilen[1] |= falsch
        with pytest.raises(kontoumsaetze.AuszugFehler) as f:
            kontoumsaetze.lesen(u.roh())
        text = str(f.value)
        assert "Zeile 3" in text and f"„{spalte}“" in text, (falsch, text)
        assert GEHEIM not in text and not any(w.strip() and w in text for w in falsch.values()), text
    gut = beispiel().roh()
    for roh, teil in ((beispiel().roh([k for k in KOPF if k not in ("wkn", "saldo")]), "wkn, saldo"), (gut + b"GEHEIM;1\r\n", "Zeile 5"),
                      (Umsaetze().roh(), "keine Umsätze"), (b"\xff\xfe", "UTF-8"), (b"", "Spalten")):
        with pytest.raises(kontoumsaetze.AuszugFehler, match=teil) as f:
            kontoumsaetze.lesen(roh)
        assert GEHEIM not in str(f.value)


def test_unlesbare_datei_aendert_nichts_und_saldoluecke_ist_nur_ein_hinweis(c):
    u = beispiel()
    u.zeilen[2]["saldo"] = "999,99"
    gut, schlecht = _ablegen(c, u), _ablegen(c, b"a;b\r\n1;2\r\n", "Kontoumsätze alt")
    assert (_stand(c, schlecht)["stand"], "1 Stelle" in _stand(c, gut)["hinweis"]) == ("ungueltig", True)
    r = _senden(c, gut, schlecht)
    assert (r.status_code, r.json()["fehler"]["code"], r.json()["fehler"]["details"]) == (422, "kontoumsaetze_csv_ungueltig", {"paperless_id": schlecht})
    assert _buchungen(c) == [] and _konto(c) is None
    (k,) = _einlesen(c, gut)["konten"]
    assert (k["luecken"], k["kontostand"]) == (1, {"auszug": 99999, "kontor": 35321})
