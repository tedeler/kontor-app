"""Core-Tests Feature `datenschutz-modus` (D-367, datenschutz.md): zweite PIN, die Kontor ohne Kontostände und
Einnahmen öffnet. Der Server hält die Werte zurück. Kern ist der Vergleich zweier Bestände, die sich nur in
geschützten Beträgen unterscheiden: Im Datenschutzmodus sind alle Antworten gleich.
Weitere Fälle (Positivliste, PINs, Knopf, Raten, Ausfragen, Zuordnen, Rücknahme) in `tests/test_datenschutz_eigen.py` (Zeitbudget der Core-Tests)."""

from __future__ import annotations

import json
import re
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from kontor import anmeldung, buch, datenschutz, db, geraetesperre
from kontor.app import create_app
from kontor.config import KontorConfig

PW = "ein-langes-testpasswort-1"
H = {"Origin": "http://testserver"}
VOLL, PRIVAT = "4711", "0815"
GEHALT, ANFANG, SCHULD = 312_345, 987_654, 1_234_567


class Uhr:
    def __init__(self) -> None:
        self.t = time.time()

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def uhr(monkeypatch):
    u = Uhr()
    monkeypatch.setattr(geraetesperre, "jetzt", u)
    return u


class Welt:
    def __init__(self, ordner, uhr):
        self.uhr = uhr
        self.c = TestClient(create_app(KontorConfig(datenbank=ordner / "k.sqlite3", mock_modus=True, planer_starten=False,
                                                    anmeldung=True)))
        self.pfad = ordner / "k-mock.sqlite3"
        anmeldung.passwort_setzen(self.c.app.state.config, PW)
        r = self.c.post("/api/anmeldung", headers=H, json={"passwort": PW})
        self.k = {**H, "X-Kontor-CSRF": r.json()["csrf_token"]}

    def ruf(self, methode, pfad, koerper=None, status=None):
        r = self.c.request(methode, pfad, headers=self.k, json=koerper)
        if status is not None:
            assert r.status_code == status, f"{methode} {pfad}: {r.status_code} {r.text}"
        return r

    def konto(self, name, art):
        return self.ruf("POST", "/api/konten", {"name": name, "art": art}, 201).json()["id"]

    def buchung(self, tag, betrag, konto, gegen, zweck):
        e = self.ruf("POST", "/api/empfaenger", {"name": zweck}, 201).json()["id"]
        return self.ruf("POST", "/api/buchungen", {
            "datum": tag, "verwendungszweck": zweck, "empfaenger_id": e,
            "splits": [{"konto_id": konto, "betrag": betrag}, {"konto_id": gegen, "betrag": -betrag}]}, 201).json()["id"]

    def sperren(self):
        self.uhr.t += 301
        self.ruf("GET", "/api/konten", status=423)

    def privat(self):
        self.ruf("PUT", "/api/geraet/pin", {"pin": VOLL}, 200)
        self.ruf("PUT", "/api/geraet/datenschutz-pin", {"pin": PRIVAT}, 200)
        self.sperren()
        st = self.ruf("POST", "/api/geraet/entsperren", {"pin": PRIVAT}, 200).json()
        assert st["datenschutz"] is True and st["gesperrt"] is False


@pytest.fixture
def welt(tmp_path, uhr):
    w = Welt(tmp_path, uhr)
    w.giro, w.kredit = w.konto("Giro", "girokonto"), w.konto("Darlehen", "kreditkonto")
    w.gehalt, w.essen, w.haus = w.konto("Gehalt", "ertrag"), w.konto("Essen", "aufwand"), w.konto("Haushalt", "aufwand")
    w.anfang = w.konto("Eröffnung", "eigenkapital")
    con = db.verbinde(w.pfad)
    w.unk = buch.unkategorisiert_id(con)
    con.close()
    w.b_anfang = w.buchung("2026-01-01", ANFANG, w.giro, w.anfang, "Anfangsbestand")
    w.b_schuld = w.buchung("2026-01-01", -SCHULD, w.kredit, w.anfang, "Darlehen Stand")
    w.b_gehalt = w.buchung("2026-01-28", GEHALT, w.giro, w.gehalt, "Gehalt 3.123,45 EUR")
    w.b_offen = w.buchung("2026-02-02", GEHALT + 7, w.giro, w.unk, "Eingang offen")
    w.b_essen = w.buchung("2026-02-03", -4_210, w.giro, w.essen, "Markt")
    w.b_essen2 = w.buchung("2026-02-04", -1_990, w.giro, w.unk, "Kiosk")
    return w


def _code(r):
    return r.json()["fehler"]["code"]


# ------------------------------------------------------------------ Umfang: was verdeckt ist und was nicht
def test_kontostaende_und_einnahmen_verdeckt_ausgaben_lesbar(welt):
    w, v = welt, datenschutz.VERDECKT
    w.privat()
    u = w.ruf("GET", "/api/kontenuebersicht").json()
    je = {k["konto_id"]: k for k in u["konten"]}
    assert je[w.giro]["saldo"] == je[w.kredit]["saldo_gesamt"] == je[w.gehalt]["saldo"] == je[w.unk]["saldo"] == v
    assert u["summe_bestand"] == u["summe_gesamt"] == v
    assert je[w.essen]["saldo"] == 4_210
    liste = w.ruf("GET", f"/api/buchungen?konto_id={w.giro}").json()
    assert liste["summe"] == v and set(liste["salden"]) == {v}
    b = {e["id"]: e for e in liste["eintraege"]}
    assert b[w.b_essen]["betrag"] == -4_210 and b[w.b_essen2]["betrag"] == -1_990
    for i in (w.b_gehalt, w.b_offen, w.b_anfang):
        assert b[i]["betrag"] == v and {s["betrag"] for s in b[i]["splits"]} == {v}
    assert "3.123,45" not in json.dumps(liste)                     # auch nicht im Verwendungszweck
    assert w.ruf("GET", f"/api/buchungen/{w.b_schuld}").json()["betrag"] == v
    k = w.ruf("GET", "/api/kategorien/uebersicht?zeitraum=gesamt").json()
    assert k["summen"]["ausgaben"] == 4_210 and k["summen"]["einnahmen"] == k["unkategorisiert"]["summe"] == v


def _lesepfade(w):
    ids = {"konto_id": w.giro, "buchung_id": w.b_gehalt, "empfaenger_id": 1, "aenderung_id": 1, "erwartung_id": 1}
    pfade = [re.sub(r"\{(\w+):int\}", lambda m: str(ids[m[1]]), p) for m, p in datenschutz.FREIGABEN if m == "GET"]
    return pfade + [f"/api/buchungen?konto_id={k}&sortierung=-datum&verdacht=ja"
                    for k in (w.giro, w.kredit, w.gehalt, w.essen, w.unk)] + [
        "/api/suche?q=gehalt", "/api/berichte/monat?monat=2026-01", "/api/berichte/monat?monat=2026-02",
        "/api/kategorien/uebersicht?zeitraum=gesamt", f"/api/berichte/trends?kategorie_id={w.gehalt}",
        f"/api/buchungen/{w.b_schuld}", f"/api/buchungen/{w.b_offen}"]


def _abzug(w):
    aus = {}
    for p in _lesepfade(w):
        if p.startswith(("/api/version", "/api/geraet", "/api/anmeldung")) or p == "/api/suche":
            continue
        r = w.ruf("GET", p)
        assert r.status_code < 500, (p, r.text)
        aus[p] = (r.status_code, re.sub(r'"jetzt":"[^"]*"', "", r.text))   # Uhrzeit
    return aus


def test_antworten_haengen_nicht_von_geschuetzten_betraegen_ab(welt):
    """Andere Gehälter, Anfangsbestände und Schulden: Im Modus darf keine Antwort anders aussehen."""
    w = welt
    w.privat()
    vorher = _abzug(w)
    assert vorher["/api/buchungen"][0] == 200 and vorher["/api/berichte/monat"][0] == 200
    con = sqlite3.connect(w.pfad)
    for bid, faktor in ((w.b_gehalt, 3), (w.b_offen, 5), (w.b_anfang, 2), (w.b_schuld, 7)):
        con.execute("UPDATE split SET betrag = betrag * ? WHERE buchung_id = ?", (faktor, bid))
    con.commit()
    con.close()
    nachher = _abzug(w)
    for p in vorher:
        assert vorher[p] == nachher[p], p
