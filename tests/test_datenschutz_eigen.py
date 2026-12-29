"""Datenschutzmodus (D-367) am Demo-Haushalt: Andere Gehälter, Kontostände und Schulden ändern im Modus keine Antwort.
Ergänzt `tests/core/test_datenschutz.py` um einen Bestand mit Krediten, Mails, Verträgen, Prüffällen und Berichten."""

from __future__ import annotations

import datetime as dt
import re

import pytest
from fastapi.testclient import TestClient

from kontor import anmeldung, buch, datenschutz, db
from kontor import demodaten as D
from kontor.app import create_app

PW = "ein-langes-testpasswort-1"
HEUTE = dt.date(2026, 3, 10)


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    ordner = tmp_path_factory.mktemp("datenschutz")
    datenbank, mock = ordner / "demo.sqlite3", ordner / "mock.json"
    D.aufbauen(datenbank, mock, heute=HEUTE, monate=4)
    c = TestClient(create_app(D.konfiguration(datenbank, mock, mock_heute=HEUTE, anmeldung=True)))
    anmeldung.passwort_setzen(c.app.state.config, PW)
    h = {"Origin": "http://testserver"}
    h["X-Kontor-CSRF"] = c.post("/api/anmeldung", headers=h, json={"passwort": PW}).json()["csrf_token"]
    assert c.put("/api/geraet/pin", headers=h, json={"pin": "4711"}).status_code == 200
    assert c.post("/api/geraet/datenschutz", headers=h).json()["datenschutz"] is True
    return c, next(p for p in ordner.glob("demo*.sqlite3"))


def _abzug(c, con) -> dict[str, str]:
    konten = [r[0] for r in con.execute("SELECT id FROM konto")]
    ids = {"konto_id": konten, "buchung_id": [r[0] for r in con.execute("SELECT id FROM buchung WHERE id % 7 = 0")],
           "empfaenger_id": [1], "erwartung_id": [r[0] for r in con.execute("SELECT id FROM erwartung")]}
    pfade = [f"/api/buchungen?konto_id={k}&unterkonten=true&pro_seite=500&sortierung=-datum&verdacht=ja" for k in konten]
    pfade += [f"/api/berichte/monat?monat={m}&sonderposten={s}" for m in ("2025-12", "2026-01", "2026-02", "2026-03") for s in ("ohne", "mit")]
    pfade += [f"/api/berichte/trends?kategorie_id={r[0]}" for r in con.execute("SELECT id FROM konto WHERE art = 'aufwand'")]
    pfade += [f"/api/kategorien/uebersicht?zeitraum={z}" for z in ("monat", "vormonat", "gesamt")] + ["/api/suche?q=gehalt"]
    for m, p in datenschutz.FREIGABEN:
        if m == "GET" and p not in ("/api/geraet", "/api/anmeldung", "/api/version", "/api/suche"):
            name = re.search(r"\{(\w+):int\}", p)
            pfade += [re.sub(r"\{\w+:int\}", str(i), p) for i in ids[name[1]]] if name else [p]
    aus = {}
    for p in pfade:
        r = c.get(p)
        assert r.status_code == 200, (p, r.text)
        aus[p] = re.sub(r'"jetzt":"[^"]*"', "", r.text)
    return aus


def test_antworten_haengen_nicht_von_geschuetzten_betraegen_ab(demo):
    c, pfad = demo
    con = db.verbinde(pfad)
    vorher = _abzug(c, con)
    arten = datenschutz._arten(con)
    alle = buch.buchungen_laden(con, [r[0] for r in con.execute("SELECT id FROM buchung")])
    # Erstattungen auf Ausgaben-Kategorien mindern deren lesbare Summe (datenschutz.md 5) und bleiben hier gleich
    geheim = [b["id"] for b in alle if datenschutz.ist_verdeckt(b, arten)
              and not any(arten[s["konto_id"]] == "aufwand" for s in b["splits"])]
    assert len(geheim) >= 8
    for i in geheim:
        con.execute("UPDATE split SET betrag = betrag * 3 WHERE buchung_id = ?", (i,))
    con.execute("UPDATE sync_lauf_konto SET saldo_abgleich = json_set(saldo_abgleich, '$.bank_saldo', 1, '$.kontor_saldo', 2,"
                " '$.differenz', -1) WHERE saldo_abgleich IS NOT NULL")
    nachher = _abzug(c, con)
    con.close()
    assert not [p for p in vorher if vorher[p] != nachher[p]]
