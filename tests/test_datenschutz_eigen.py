"""Datenschutzmodus (D-367) am Demo-Haushalt: Andere Gehälter, Kontostände und Schulden ändern im Modus keine Antwort.
Ergänzt `tests/core/test_datenschutz.py` um einen Bestand mit Krediten, Mails, Verträgen, Prüffällen und Berichten."""

from __future__ import annotations

import datetime as dt
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from kontor import anmeldung, buch, datenschutz, db
from kontor import demodaten as D
from kontor.app import create_app

from .core.test_datenschutz import PRIVAT, VOLL, _code, uhr, welt  # noqa: F401 (Fixture)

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


def test_datenschutz_pin_festlegen(welt):  # noqa: F811
    w = welt
    r = w.ruf("PUT", "/api/geraet/datenschutz-pin", {"pin": PRIVAT}, 409)
    assert _code(r) == "keine_geraete_pin"                       # erst die Sperr-PIN
    w.ruf("PUT", "/api/geraet/pin", {"pin": VOLL}, 200)
    r = w.ruf("PUT", "/api/geraet/datenschutz-pin", {"pin": VOLL}, 422)
    assert VOLL not in r.text                                    # muss sich unterscheiden, nennt den Wert nie
    w.ruf("PUT", "/api/geraet/datenschutz-pin", {"pin": "12"}, 422)
    st = w.ruf("PUT", "/api/geraet/datenschutz-pin", {"pin": PRIVAT}, 200).json()
    assert st["datenschutz_pin_gesetzt"] is True and st["datenschutz"] is False
    w.ruf("PUT", "/api/geraet/pin", {"pin": PRIVAT}, 422)         # auch umgekehrt nicht gleich
    con = sqlite3.connect(w.pfad)
    assert PRIVAT not in str(con.execute("SELECT * FROM geraet").fetchall())
    st = w.ruf("DELETE", "/api/geraet/datenschutz-pin", status=200).json()
    assert st["datenschutz_pin_gesetzt"] is False
    w.sperren()
    w.ruf("POST", "/api/geraet/entsperren", {"pin": PRIVAT}, 403)


def test_raten_der_vollen_pin_ist_begrenzt(welt):  # noqa: F811
    w = welt
    w.privat()
    for rest in (4, 3, 2, 1):
        r = w.ruf("POST", "/api/geraet/entsperren", {"pin": "0000"}, 403)
        assert r.json()["fehler"]["details"]["versuche_uebrig"] == rest
        w.ruf("POST", "/api/geraet/entsperren", {"pin": PRIVAT}, 200)   # setzt den Zähler nicht zurück
        w.sperren()
        w.ruf("POST", "/api/geraet/entsperren", {"pin": PRIVAT}, 200)
    w.ruf("POST", "/api/geraet/entsperren", {"pin": "0000"}, 401)


def test_im_modus_keine_pin_aendern_passwort_oeffnet_voll(welt):  # noqa: F811
    w = welt
    w.privat()
    w.ruf("PUT", "/api/geraet/pin", {"pin": "1234"}, 403)
    w.ruf("DELETE", "/api/geraet/pin", status=403)
    w.ruf("PUT", "/api/geraet/datenschutz-pin", {"pin": "1234"}, 403)
    w.ruf("DELETE", "/api/geraet/datenschutz-pin", status=403)
    st = w.ruf("POST", "/api/geraet/pin/vergessen", {"passwort": PW, "pin": "2468"}, 200).json()
    assert st["datenschutz"] is False


def test_kein_ausfragen_ueber_filter_und_sortierung(welt):  # noqa: F811
    w = welt
    w.privat()
    for q in ("betrag_min=300000", "betrag_max=5", "sortierung=betrag", "sortierung=-betrag", "filter=betrag > 3000",
              "filter=not (bet == 5)", "filter=BETRAG<9"):
        assert _code(w.ruf("GET", "/api/buchungen?" + q, status=403)) == "datenschutz_gesperrt", q
    r = w.ruf("GET", '/api/buchungen?filter="markt" in empfänger', status=200)
    assert [e["id"] for e in r.json()["eintraege"]] == [w.b_essen]


def test_rueckgaengig_nur_fuer_aenderungen_aus_dem_modus(welt):  # noqa: F811
    w = welt
    w.ruf("PUT", f"/api/buchungen/{w.b_essen}/kategorie", {"kategorie_id": w.haus}, 200)
    alt = w.ruf("GET", "/api/aenderungen?pro_seite=1").json()["eintraege"][0]["id"]
    w.privat()
    w.ruf("PUT", f"/api/buchungen/{w.b_essen}/kategorie", {"kategorie_id": w.essen}, 200)
    e = w.ruf("GET", "/api/aenderungen?pro_seite=1").json()["eintraege"][0]
    assert e["id"] > alt and e["eintraege"] == []                   # Protokoll ohne Vorher/Nachher
    w.ruf("POST", f"/api/aenderungen/{alt}/rueckgaengig", status=403)
    w.ruf("POST", "/api/aenderungen/rueckgaengig", {"bis_id": alt}, 403)
    r = w.ruf("POST", f"/api/aenderungen/{e['id']}/rueckgaengig", status=200)
    assert "splits" not in r.text
    assert w.ruf("GET", f"/api/buchungen/{w.b_essen}").json()["kategorie_id"] == w.haus


def test_knopf_schaltet_sofort_um(welt):  # noqa: F811
    w = welt
    assert _code(w.ruf("POST", "/api/geraet/datenschutz", status=409)) == "keine_geraete_pin"   # sonst käme man nicht zurück
    w.ruf("PUT", "/api/geraet/pin", {"pin": VOLL}, 200)
    assert w.ruf("POST", "/api/geraet/datenschutz", status=200).json()["datenschutz"] is True     # auch ohne zweite PIN
    w.ruf("GET", "/api/kredite", status=403)
    assert w.ruf("POST", "/api/geraet/entsperren", {"pin": VOLL}, 200).json()["datenschutz"] is False


def test_die_eingegebene_pin_entscheidet(welt):  # noqa: F811
    w = welt
    w.privat()
    assert _code(w.ruf("GET", "/api/kredite", status=403)) == "datenschutz_gesperrt"
    st = w.ruf("POST", "/api/geraet/entsperren", {"pin": PRIVAT}, 200).json()
    assert st["datenschutz"] is True                             # die Datenschutz-PIN hebt den Modus nicht auf
    st = w.ruf("POST", "/api/geraet/entsperren", {"pin": VOLL}, 200).json()
    assert st["datenschutz"] is False
    w.ruf("GET", "/api/kredite", status=200)
    w.sperren()
    assert w.ruf("POST", "/api/geraet/entsperren", {"pin": VOLL}, 200).json()["datenschutz"] is False


def test_zuordnen_geht_ohne_betraege_zu_verraten(welt):  # noqa: F811
    w = welt
    w.privat()
    r = w.ruf("PUT", f"/api/buchungen/{w.b_essen2}/kategorie", {"kategorie_id": w.haus}, 200).json()
    assert r["kategorie_id"] == w.haus and r["betrag"] != datenschutz.VERDECKT
    r = w.ruf("PUT", f"/api/buchungen/{w.b_offen}/kategorie", {"kategorie_id": w.gehalt}, 200).json()
    assert r["betrag"] == datenschutz.VERDECKT
    # Ein Eingang auf einer Ausgaben-Kategorie stünde als Differenz in deren Summe
    for i in (w.b_gehalt, w.b_offen, w.b_schuld):
        w.ruf("PUT", f"/api/buchungen/{i}/kategorie", {"kategorie_id": w.haus}, 403)
        w.ruf("POST", "/api/buchungen/mehrfach/kategorie", {"buchung_ids": [w.b_essen, i], "kategorie_id": w.haus}, 403)
    # Umbuchungen (Ziel ein Konto) ändern Kontostände
    w.ruf("PUT", f"/api/buchungen/{w.b_essen}/kategorie", {"kategorie_id": w.kredit}, 403)
    tag = w.ruf("POST", "/api/tags", {"name": "Urlaub"}, 201).json()["id"]
    w.ruf("POST", "/api/buchungen/mehrfach/tags", {"buchung_ids": [w.b_gehalt], "hinzufuegen": [tag]}, 200)
    w.ruf("POST", f"/api/buchungen/{w.b_gehalt}/kommentare", {"text": "geprüft"}, 201)
    w.ruf("POST", "/api/buchungen/mehrfach/aendern", {"buchung_ids": [w.b_essen], "status": "bestaetigt"}, 200)
    w.ruf("POST", "/api/buchungen/mehrfach/aendern", {"buchung_ids": [w.b_essen], "datum": "2026-03-01"}, 403)
    w.ruf("DELETE", f"/api/buchungen/{w.b_essen}", status=403)


def test_nicht_freigegebene_endpunkte_sind_gesperrt(welt):  # noqa: F811
    w = welt
    w.privat()
    geprueft = 0
    for route in w.c.app.routes:
        pfad = getattr(route, "path", "")
        if not pfad.startswith("/api/") or pfad.startswith(("/api/anmeldung", "/api/gesundheit")):
            continue
        for m in route.methods - {"HEAD"}:
            if (m, pfad) in datenschutz.FREIGABEN:
                continue
            r = w.ruf(m, re.sub(r"\{[^}]*\}", "1", pfad), {} if m != "GET" else None)
            assert r.status_code == 403 and _code(r) == "datenschutz_gesperrt", (m, pfad, r.status_code)
            geprueft += 1
    assert geprueft > 100
    for m, pfad in datenschutz.FREIGABEN:                          # keine Freigabe ohne Endpunkt
        assert any(getattr(r, "path", "") == pfad and m in r.methods for r in w.c.app.routes), (m, pfad)
