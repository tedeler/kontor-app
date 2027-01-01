"""Randfälle aus `tests/core/test_erstattungen.py` (dort zu viele für das Zeitbudget; Erwartungen unverändert)."""

# ruff: noqa: F811
from __future__ import annotations

from fastapi.testclient import TestClient

from kontor.app import create_app
from kontor.config import KontorConfig

from .core.test_erstattungen import (  # noqa: F401 (Fixtures)
    ANTRAG,
    _anhaengen,
    _code,
    _rueckgaengig,
    ok,
    w,
)


def test_freier_eintrag_bleibt_wie_bisher(w):
    e = w.planen(haendler="Erika Beispiel")
    assert "erstattung" not in e and "auslagen" not in e
    e = ok(w.c.patch(f"/api/erwartungen/{e['id']}", json={"kategorie_id": w.essen, "auslage_ids": [w.bahn]}))
    assert e["erstattung"] == {"auslage_ids": [w.bahn], "kategorie_id": w.essen}
    e = ok(w.c.patch(f"/api/erwartungen/{e['id']}", json={"kategorie_id": None, "auslage_ids": []}))
    assert "erstattung" not in e


def test_vorschlag_einer_regel_weicht_der_kategorie_der_erstattung(w):
    ok(w.c.post("/api/regeln", json={"name": "Werk", "kategorie_id": w.reise, "ausdruck": '"Musterwerk" in verwendungszweck'}), 201)
    e = w.planen(kategorie_id=w.essen)
    b = w.buchen("2026-06-15", 15000, "Musterwerk", w.unkat)
    ok(w.c.post("/api/regeln/anwenden", json={}))
    assert ok(w.c.get(f"/api/buchungen/{b}"))["vorschlag"] is not None and w.kategorie(b) == w.reise
    ok(w.c.post(f"/api/erwartungen/{e['id']}/buchungen", json={"buchung_ids": [b]}))
    assert ok(w.c.get(f"/api/buchungen/{b}"))["vorschlag"] is None and w.kategorie(b) == w.essen


def test_ueberfaellig_wird_ohne_mail_abgleich_einmal_gemeldet(w):
    w.planen()
    meldungen = lambda: [m for m in ok(w.c.get("/api/benachrichtigungen"))  # noqa: E731
                         if m["art"] == "erwartung_ueberfaellig"]
    w.abgleich(10)
    assert meldungen() == []
    w.abgleich(30)
    w.abgleich(31)
    assert len(meldungen()) == 1 and "Musterwerk" in meldungen()[0]["text"]


def test_geloeschte_ausgabe_und_kategorie(w):
    e = w.planen(auslage_ids=[w.bahn, w.hotel], kategorie_id=w.essen)
    assert w.c.delete(f"/api/buchungen/{w.bahn}").status_code == 204
    assert w.lesen(e)["erstattung"]["auslage_ids"] == [w.hotel]
    _rueckgaengig(w.c)
    assert w.lesen(e)["erstattung"]["auslage_ids"] == [w.bahn, w.hotel]
    # Kategorien zusammenführen: der Verweis zieht um; löschen: er entfällt
    ok(w.c.post("/api/kategorien/zusammenfuehren", json={"quelle_ids": [w.essen], "ziel_id": w.reise,
                                                         "quellen_loeschen": True}))
    assert w.lesen(e)["erstattung"]["kategorie_id"] == w.reise


def test_wiederholung_uebernimmt_kategorie_ohne_auslagen(w):
    e = w.planen(auslage_ids=[w.bahn], kategorie_id=w.essen, wiederholung="monatlich")
    ok(w.c.post(f"/api/erwartungen/{e['id']}/zustand", json={"zustand": "erledigt"}))
    (folge,) = ok(w.c.get("/api/erwartungen"))["eintraege"]
    assert folge["erstattung"] == {"auslage_ids": [], "kategorie_id": w.essen}
    ok(w.c.post(f"/api/erwartungen/{e['id']}/zustand", json={"zustand": "offen"}))
    assert [x["id"] for x in ok(w.c.get("/api/erwartungen"))["eintraege"]] == [e["id"]]


def test_sicherung_rundreise(w, tmp_path):
    e = w.planen(auslage_ids=[w.bahn], kategorie_id=w.essen)
    datei = w.c.get("/api/sicherung").content
    neu = TestClient(create_app(KontorConfig(datenbank=tmp_path / "neu.sqlite3", mock_modus=True, planer_starten=False)))
    r = neu.post("/api/sicherung/einspielen", params={"bestaetigt": "true"},
                 files={"datei": ("k.zip", datei, "application/zip")})
    assert r.status_code == 200, r.text
    assert ok(neu.get(f"/api/erwartungen/{e['id']}"))["erstattung"] == e["erstattung"]


def test_antrag_ungueltiges_ziel(w):
    e = w.planen()
    datei = {"datei": ("a.pdf", ANTRAG, "x/y")}
    assert w.c.post("/api/dokumente", params={"erwartung_id": 999}, files=datei).status_code == 404
    assert _code(w.c.post("/api/dokumente", params={"erwartung_id": e["id"], "buchung_id": w.bahn}, files=datei)) == (
        422, "validierung")
    assert w.c.delete(f"/api/dokumente/999/erwartungen/{e['id']}").status_code == 404


def test_antrag_in_der_sicherung(w, tmp_path):
    e = w.planen()
    d = _anhaengen(w, e)
    datei = w.c.get("/api/sicherung").content
    neu = TestClient(create_app(KontorConfig(datenbank=tmp_path / "neu.sqlite3", mock_modus=True, planer_starten=False)))
    ok(neu.post("/api/sicherung/einspielen", params={"bestaetigt": "true"}, files={"datei": ("k.zip", datei, "application/zip")}))
    assert ok(neu.get(f"/api/erwartungen/{e['id']}"))["dokument_ids"] == [d["id"]]
    assert neu.get(f"/api/dokumente/{d['id']}/inhalt").content == ANTRAG


def test_antrag_wandert_nach_paperless_und_bleibt_verknuepft(w):
    e = w.planen()
    d = _anhaengen(w, e)
    ok(w.c.put("/api/paperless", json={"url": "http://paperless.example.invalid:8000", "token": "token-fiktiv",
                                       "kontor_url": "https://kontor.example.invalid"}))
    ok(w.c.post("/api/paperless/abgleich"))
    pid = w.lesen(e)["belege"][0]["paperless_id"]
    ziel = ok(w.c.get(f"/api/paperless/dokumente/{pid}"))
    assert ziel["buchung_ids"] == [] and ziel["erwartung_ids"] == [e["id"]]
    # dasselbe Dokument aus Paperless an eine zweite Erstattung hängen
    zweite = w.planen(haendler="Erika Beispiel")
    r = ok(w.c.post("/api/dokumente/aus-paperless", json={"paperless_id": pid, "erwartung_id": zweite["id"]}), 201)
    assert r["id"] == d["id"] and r["erwartung_ids"] == [e["id"], zweite["id"]]
