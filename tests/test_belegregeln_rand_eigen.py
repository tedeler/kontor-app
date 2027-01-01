"""Randfälle aus `tests/core/test_belegregeln.py` (dort zu viele für das Zeitbudget; Erwartungen unverändert)."""

# ruff: noqa: F811
from __future__ import annotations

from .core.test_belegregeln import (  # noqa: F401 (Fixtures)
    NR,
    _beleg,
    _buchung,
    _ok,
    _regeln,
    _vorschlag,
    _wahl,
    c,
)


def test_umbrochene_bestellnummer_wird_erkannt(c):
    b = _buchung(c, "Amazon", "302-12345 67-7654321 Mktp")
    pid = _beleg(c, "Rechnung", NR)
    assert _wahl(_vorschlag(c, b)[0]) == [pid]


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


def test_sprache_und_pruefung_fuer_dokumente(c):
    s = _ok(c.get("/api/ausdruck/sprache", params={"kontext": "dokument"}))
    assert {f["name"] for f in s["felder"]} == {"titel", "inhalt", "dateiname", "korrespondent", "typ", "tags", "betrag_passt"}
    pruefe = lambda t: _ok(c.post("/api/ausdruck/pruefen", json={"ausdruck": t, "kontext": "dokument"}))   # noqa: E731
    assert pruefe('"Rechnung" in tags')["gueltig"] is True
    f = pruefe('"Rechnung" in tag')["fehler"][0]
    assert (f["code"], f["zeile"], f["spalte"]) == ("feld_unbekannt", 1, 15) and "tags" in f["meldung"]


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
