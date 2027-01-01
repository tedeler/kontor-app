"""Core-Tests zum Feature „belegregeln“ (D-380): Buchungen mit Paperless abgleichen.

- Das Regelwerk (``GET``/``PUT /api/paperless/regelwerk``) ist eine geordnete Liste von Regeln: *Wenn* (Ausdruck über die Buchung), *Suche* in
  Paperless (Text mit Platzhaltern, ``{treffer}`` aus einem Regexp über Empfänger, Verwendungszweck und Notiz), *Dokumente* (Ausdruck über das
  Dokument) und *sonst* (alle oder keine). Ohne eigenes Regelwerk gilt die Vorgabe.
- ``POST /api/paperless/zuordnung`` schlägt vor und ändert nichts; ``POST /api/paperless/zuordnen`` hängt an, was gewählt wurde.
"""

from __future__ import annotations

import pytest

from kontor.plugins.paperless import MockPaperless

NR = "302-1234567-7654321"
REGEL = {"name": "Test", "aktiv": True, "wenn": '"laden" in empf', "muster": None, "suche": "{empfänger}", "tage_vor": None, "tage_nach": None,
         "dokumente": "", "sonst": "alle"}


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json() if r.content else None


@pytest.fixture
def c(mock_client):
    c = mock_client
    c.giro = _ok(c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}), 201)["id"]
    c.kat = _ok(c.post("/api/konten", json={"name": "Haushalt", "art": "aufwand"}), 201)["id"]
    _ok(c.put("/api/paperless", json={"url": "http://paperless.example.invalid", "token": "t" * 10, "kontor_url": "https://kontor.example.invalid"}))
    c.papier = MockPaperless.fuer(c.app.state.config)
    return c


def _buchung(c, empf, zweck="", cent=2199, datum="2026-12-10"):
    e = {"empfaenger_id": _ok(c.post("/api/empfaenger", json={"name": empf}), 201)["id"]} if empf else {}
    return _ok(c.post("/api/buchungen", json={"datum": datum, "verwendungszweck": zweck, **e, "splits": [
        {"konto_id": c.giro, "betrag": -cent}, {"konto_id": c.kat, "betrag": cent}]}), 201)["id"]


def _beleg(c, titel, text="", tags=(), **k):
    return c.papier.anlegen(titel, titel.encode(), f"{titel}.pdf", tags=list(tags), text=text, **k)


def _regeln(c, *regeln):
    return _ok(c.put("/api/paperless/regelwerk", json={"regeln": [{**REGEL, **r} for r in regeln]}))


def _vorschlag(c, *ids):
    return _ok(c.post("/api/paperless/zuordnung", json={"buchung_ids": list(ids)}))["buchungen"]


def _wahl(z):
    return [d["paperless_id"] for d in z["dokumente"] if d["gewaehlt"]]


# ---------------------------------------------------------------------------------------------- Vorgabe


def test_amazon_nimmt_rechnungen_sonst_alles(c):
    """Die Vorgabe: Bestellnummer aus dem Buchungstext, Dokumente mit Tag „Rechnung“, sonst alle."""
    assert _ok(c.get("/api/paperless/regelwerk"))["vorgabe"] is True
    b = _buchung(c, "AMAZON PAYMENTS EUROPE", f"{NR} AMZN Mktp DE")
    liefer = _beleg(c, "Lieferschein", f"Bestellung {NR}")
    fremd = _beleg(c, "Andere", "Bestellung 302-0000000-0000000", ["Rechnung"])
    (z,) = _vorschlag(c, b)
    assert (z["buchung_id"], z["regel"], z["begriffe"], _wahl(z), z["grund"]) == (b, "Amazon-Bestellung", [NR], [liefer], None)
    rechnung = _beleg(c, "Beleg", f"Nr. {NR}", ["rechnung", "2026"])
    (z,) = _vorschlag(c, b)
    assert _wahl(z) == [rechnung] and {d["paperless_id"] for d in z["dokumente"]} == {liefer, rechnung} and fremd
    d = z["dokumente"][0]
    assert (d["titel"], d["tags"], d["schon"], d["adresse"]) == (
        "Beleg", ["2026", "rechnung"], False, f"http://paperless.example.invalid/documents/{rechnung}/details")


def test_umbrochene_bestellnummer_wird_erkannt(c):
    b = _buchung(c, "Amazon", "302-12345 67-7654321 Mktp")
    pid = _beleg(c, "Rechnung", NR)
    assert _wahl(_vorschlag(c, b)[0]) == [pid]


def test_vorgabe_sucht_haendler_mit_passendem_betrag(c):
    b = _buchung(c, "Gärtnerei Grünkohl GmbH", "Danke", cent=123456)
    ja = _beleg(c, "Pflanzen", "Gärtnerei Grünkohl, Summe 1.234,56 EUR", datum="2026-12-01")
    _beleg(c, "Falscher Betrag", "Gärtnerei Grünkohl 11.234,56 EUR", datum="2026-12-01")
    _beleg(c, "Zu alt", "Gärtnerei Grünkohl 1.234,56", datum="2025-01-01")
    assert _wahl(_vorschlag(c, b)[0]) == [ja]


# ---------------------------------------------------------------------------------------------- Regeln


AUSDRUECKE = [
    ("", "ABC"), ('"Rechnung" in tags', "A"), ('not "Rechnung" in tags', "BC"), ('"Rechnung" not in tags and titel != "B"', "C"),
    ('tags.search(r"^rech")', "AB"), ('titel == "b" or typ == "vertrag"', "BC"), ('typ in ("Vertrag", "Beleg")', "BC"),
    ('"test" in inhalt and not (titel.startswith("A") || "x" in dateiname)', "BC"), ("betrag_passt", "C"), ('korrespondent == "Shop"', "C"),
]


def test_ausdruck_ueber_dokumente(c):
    ids = {_beleg(c, "A", "Laden Test", ["Rechnung"]): "A", _beleg(c, "B", "Laden Test", ["Rechnungskopie"], dokumenttyp="Beleg"): "B",
           _beleg(c, "C", "Laden Test 21,99", dokumenttyp="Vertrag", korrespondent="Shop"): "C"}
    b = _buchung(c, "Laden")
    for ausdruck, soll in AUSDRUECKE:
        _regeln(c, {"dokumente": ausdruck, "sonst": "keine"})
        assert "".join(sorted(ids[i] for i in _wahl(_vorschlag(c, b)[0]))) == soll, ausdruck


def test_erste_regel_mit_auswahl_gewinnt(c):
    b, ohne = _buchung(c, "Laden", "Kunde K-4711 Auftrag 88"), _buchung(c, "Bäcker")
    pid = _beleg(c, "Auftrag 88")
    _beleg(c, "Kunde K-4711")
    _regeln(c, {"name": "aus", "aktiv": False}, {"name": "anderer", "wenn": '"kiosk" in empf'},
            {"name": "Kunde", "muster": r"Kunde (K-\d+)", "suche": "{treffer}", "dokumente": '"Rechnung" in tags', "sonst": "keine"},
            {"name": "Auftrag", "muster": r"Auftrag \d+", "suche": "{treffer}"})
    z, y = _vorschlag(c, b, ohne)
    assert (z["regel"], z["begriffe"], _wahl(z)) == ("Auftrag", ["Auftrag 88"], [pid])
    assert (y["regel"], y["grund"], y["dokumente"]) == (None, "keine_regel", [])


def test_gruende_ohne_auswahl(c):
    b = _buchung(c, "Laden", "ohne Nummer")
    _regeln(c, {"muster": r"\d{5}", "suche": "{treffer}"})
    assert _vorschlag(c, b)[0]["grund"] == "kein_begriff"
    _regeln(c, {})
    assert _vorschlag(c, b)[0]["grund"] == "nichts_gefunden"
    pid = _beleg(c, "Laden")
    _regeln(c, {"dokumente": '"Rechnung" in tags', "sonst": "keine"})
    z = _vorschlag(c, b)[0]   # gefunden, aber nicht gewählt: bleibt zum Ankreuzen sichtbar
    assert (z["grund"], [(d["paperless_id"], d["gewaehlt"]) for d in z["dokumente"]]) == ("nichts_passt", [(pid, False)])


def test_zeitraum(c):
    b = _buchung(c, "Laden", datum="2026-12-10")
    ids = [_beleg(c, f"Laden {d}", datum=d) for d in ("2026-12-04", "2026-12-05", "2026-12-12", "2026-12-13")]
    _regeln(c, {"tage_vor": 5, "tage_nach": 2})
    assert sorted(_wahl(_vorschlag(c, b)[0])) == ids[1:3]


# ---------------------------------------------------------------------------------------------- Regelwerk speichern


def test_regelwerk_speichern_und_zuruecksetzen(c):
    vorgabe = _ok(c.get("/api/paperless/regelwerk"))["regeln"]
    r = _regeln(c, {"name": " Meine "})
    assert r == _ok(c.get("/api/paperless/regelwerk")) == {"vorgabe": False, "regeln": [{**REGEL, "name": "Meine"}]}
    assert _ok(c.put("/api/paperless/regelwerk", json={"regeln": []})) == {"vorgabe": True, "regeln": vorgabe}
    assert [x["name"] for x in _ok(c.put("/api/paperless/regelwerk", json={"regeln": vorgabe}))["regeln"]] == [x["name"] for x in vorgabe]


FALSCH = [
    ({"wenn": "empf ="}, "wenn"), ({"wenn": '"a" in titel'}, "wenn"), ({"muster": "("}, "muster"), ({"muster": r"(?=a)"}, "muster"),
    ({"dokumente": '"a" in empf'}, "dokumente"), ({"dokumente": "titel"}, "dokumente"), ({"dokumente": 'betrag_passt == "x"'}, "dokumente"),
    ({"dokumente": 'titel.search("(")'}, "dokumente"), ({"suche": "{treffer}"}, "suche"), ({"suche": "{unbekannt}"}, "suche"),
]


def test_fehler_nennt_regel_und_feld(c):
    for falsch, feld in FALSCH:
        r = c.put("/api/paperless/regelwerk", json={"regeln": [REGEL, {**REGEL, **falsch}]})
        f = r.json()["fehler"]
        assert (r.status_code, f["code"], f["details"]["regel"], f["details"]["feld"]) == (422, "regelwerk_ungueltig", 1, feld)
    assert _ok(c.get("/api/paperless/regelwerk"))["vorgabe"] is True


def test_sprache_und_pruefung_fuer_dokumente(c):
    s = _ok(c.get("/api/ausdruck/sprache", params={"kontext": "dokument"}))
    assert {f["name"] for f in s["felder"]} == {"titel", "inhalt", "dateiname", "korrespondent", "typ", "tags", "betrag_passt"}
    pruefe = lambda t: _ok(c.post("/api/ausdruck/pruefen", json={"ausdruck": t, "kontext": "dokument"}))   # noqa: E731
    assert pruefe('"Rechnung" in tags')["gueltig"] is True
    f = pruefe('"Rechnung" in tag')["fehler"][0]
    assert (f["code"], f["zeile"], f["spalte"]) == ("feld_unbekannt", 1, 15) and "tags" in f["meldung"]


def test_sicherung_enthaelt_das_regelwerk(c):
    _regeln(c, {"name": "Gesichert"})
    datei = c.get("/api/sicherung").content
    _ok(c.put("/api/paperless/regelwerk", json={"regeln": []}))
    _ok(c.post("/api/sicherung/einspielen", params={"bestaetigt": "true"}, files={"datei": ("s.zip", datei, "application/zip")}))
    assert [x["name"] for x in _ok(c.get("/api/paperless/regelwerk"))["regeln"]] == ["Gesichert"]


# ---------------------------------------------------------------------------------------------- Anhängen


def test_anhaengen_ist_eine_aenderung_und_rueckgaengig(c):
    a, b = _buchung(c, "Laden"), _buchung(c, "Laden Zwei")
    x, y = _beleg(c, "Laden 1"), _beleg(c, "Laden 2")
    vorher = _ok(c.get("/api/aenderungen"))["gesamt"]
    assert _vorschlag(c, a) and _ok(c.get("/api/aenderungen"))["gesamt"] == vorher   # der Vorschlag ändert nichts
    r = _ok(c.post("/api/paperless/zuordnen", json={"zuordnungen": [{"buchung_id": a, "paperless_ids": [x, y]}, {"buchung_id": b, "paperless_ids": [x]}]}))
    assert r == {"buchungen": 2, "dokumente": 2, "entfernt": 0}
    belege = lambda i: sorted(d["paperless_id"] for d in _ok(c.get(f"/api/buchungen/{i}"))["belege"])   # noqa: E731
    assert (belege(a), belege(b)) == ([x, y], [x])
    p = _ok(c.get("/api/aenderungen"))
    assert p["gesamt"] == vorher + 1 and p["eintraege"][0]["aktion"] == "paperless_abgleichen"
    _regeln(c, {})
    z = _vorschlag(c, a)[0]
    assert all(d["schon"] and d["gewaehlt"] for d in z["dokumente"]) and z["grund"] == "schon_alle"
    _ok(c.post(f"/api/aenderungen/{p['eintraege'][0]['id']}/rueckgaengig"))
    assert "belege" not in _ok(c.get(f"/api/buchungen/{a}")) or belege(a) == []


def test_andere_anhaenge_entfernen(c):
    """D-382: Genannte andere Anhänge lösen sich von dieser Buchung, in derselben Änderung; an anderen Buchungen und in Paperless bleiben sie."""
    a, b = _buchung(c, "Laden"), _buchung(c, "Laden Zwei")
    alt, neu = _beleg(c, "Alt"), _beleg(c, "Laden 1", tags=["Rechnung"])
    _ok(c.post("/api/paperless/zuordnen", json={"zuordnungen": [{"buchung_id": i, "paperless_ids": [alt]} for i in (a, b)]}))
    datei = _ok(c.post("/api/dokumente", params={"buchung_id": a}, files={"datei": ("x.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")}), 201)["id"]
    _regeln(c, {})
    (z,) = _vorschlag(c, a)
    assert [(d["id"], d["dateiname"], d["paperless_id"]) for d in z["anhaenge"]][1:] == [(datei, "x.pdf", None)] and z["anhaenge"][0]["paperless_id"] == alt
    weg = [d["id"] for d in z["anhaenge"]]
    belege = lambda i: [d.get("paperless_id") for d in _ok(c.get(f"/api/buchungen/{i}")).get("belege", [])]   # noqa: E731
    r = _ok(c.post("/api/paperless/zuordnen", json={"zuordnungen": [{"buchung_id": a, "paperless_ids": [neu], "entfernen": [*weg, 999]}]}))
    assert (r["entfernt"], belege(a), belege(b)) == (2, [neu], [alt])   # was schon fort ist, stört nicht
    assert c.get(f"/api/dokumente/{datei}").status_code == 404 and c.papier.dokument(alt)
    (p, *_) = _ok(c.get("/api/aenderungen"))["eintraege"]
    _ok(c.post(f"/api/aenderungen/{p['id']}/rueckgaengig"))
    assert belege(a) == [alt, None] and c.get(f"/api/dokumente/{datei}").status_code == 200
    # Was zugleich angehängt werden soll, bleibt
    _ok(c.post("/api/paperless/zuordnen", json={"zuordnungen": [{"buchung_id": a, "paperless_ids": [alt], "entfernen": weg}]}))
    assert belege(a) == [alt]


def test_anhaengen_ganz_oder_gar_nicht(c):
    a, x = _buchung(c, "Laden"), _beleg(c, "Laden 1")
    for z, status in (([{"buchung_id": a, "paperless_ids": [x, 999]}], 404), ([{"buchung_id": 999, "paperless_ids": [x]}], 422),
                      ([{"buchung_id": a, "paperless_ids": []}], 422), ([], 422)):
        assert c.post("/api/paperless/zuordnen", json={"zuordnungen": z}).status_code == status
    assert not _ok(c.get(f"/api/buchungen/{a}")).get("belege")


def test_ohne_paperless_und_unbekannte_buchung(c):
    b = _buchung(c, "Laden")
    assert c.post("/api/paperless/zuordnung", json={"buchung_ids": [b, 999]}).status_code == 422
    assert c.post("/api/paperless/zuordnung", json={"buchung_ids": list(range(1, 60))}).status_code == 422
    c.delete("/api/paperless")
    r = c.post("/api/paperless/zuordnung", json={"buchung_ids": [b]})
    assert (r.status_code, r.json()["fehler"]["code"]) == (409, "paperless_nicht_eingerichtet")


def test_aeltere_sicherung_laesst_das_regelwerk_stehen(c, monkeypatch):
    from kontor import sicherung
    with monkeypatch.context() as m:
        m.setattr(sicherung, "SCHEMAVERSION", 16)
        datei = c.get("/api/sicherung").content
    _regeln(c, {"name": "Bleibt"})
    _ok(c.post("/api/sicherung/einspielen", params={"bestaetigt": "true"}, files={"datei": ("s.zip", datei, "application/zip")}))
    assert [x["name"] for x in _ok(c.get("/api/paperless/regelwerk"))["regeln"]] == ["Bleibt"]
