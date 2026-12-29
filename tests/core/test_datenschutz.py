"""Core-Tests Feature `datenschutz-modus` (D-367, datenschutz.md): zweite PIN, die Kontor ohne Kontostände und
Einnahmen öffnet. Der Server hält die Werte zurück. Kern ist der Vergleich zweier Bestände, die sich nur in
geschützten Beträgen unterscheiden: Im Datenschutzmodus sind alle Antworten gleich."""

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


# ------------------------------------------------------------------ PIN und Zustand
def test_datenschutz_pin_festlegen(welt):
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


def test_die_eingegebene_pin_entscheidet(welt):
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


def test_knopf_schaltet_sofort_um(welt):
    w = welt
    assert _code(w.ruf("POST", "/api/geraet/datenschutz", status=409)) == "keine_geraete_pin"   # sonst käme man nicht zurück
    w.ruf("PUT", "/api/geraet/pin", {"pin": VOLL}, 200)
    assert w.ruf("POST", "/api/geraet/datenschutz", status=200).json()["datenschutz"] is True     # auch ohne zweite PIN
    w.ruf("GET", "/api/kredite", status=403)
    assert w.ruf("POST", "/api/geraet/entsperren", {"pin": VOLL}, 200).json()["datenschutz"] is False


def test_raten_der_vollen_pin_ist_begrenzt(welt):
    w = welt
    w.privat()
    for rest in (4, 3, 2, 1):
        r = w.ruf("POST", "/api/geraet/entsperren", {"pin": "0000"}, 403)
        assert r.json()["fehler"]["details"]["versuche_uebrig"] == rest
        w.ruf("POST", "/api/geraet/entsperren", {"pin": PRIVAT}, 200)   # setzt den Zähler nicht zurück
        w.sperren()
        w.ruf("POST", "/api/geraet/entsperren", {"pin": PRIVAT}, 200)
    w.ruf("POST", "/api/geraet/entsperren", {"pin": "0000"}, 401)


def test_im_modus_keine_pin_aendern_passwort_oeffnet_voll(welt):
    w = welt
    w.privat()
    w.ruf("PUT", "/api/geraet/pin", {"pin": "1234"}, 403)
    w.ruf("DELETE", "/api/geraet/pin", status=403)
    w.ruf("PUT", "/api/geraet/datenschutz-pin", {"pin": "1234"}, 403)
    w.ruf("DELETE", "/api/geraet/datenschutz-pin", status=403)
    st = w.ruf("POST", "/api/geraet/pin/vergessen", {"passwort": PW, "pin": "2468"}, 200).json()
    assert st["datenschutz"] is False


# ------------------------------------------------------------------ Umfang: alles Unbekannte ist zu
def test_nicht_freigegebene_endpunkte_sind_gesperrt(welt):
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


def test_kein_ausfragen_ueber_filter_und_sortierung(welt):
    w = welt
    w.privat()
    for q in ("betrag_min=300000", "betrag_max=5", "sortierung=betrag", "sortierung=-betrag", "filter=betrag > 3000",
              "filter=not (bet == 5)", "filter=BETRAG<9"):
        assert _code(w.ruf("GET", "/api/buchungen?" + q, status=403)) == "datenschutz_gesperrt", q
    r = w.ruf("GET", '/api/buchungen?filter="markt" in empfänger', status=200)
    assert [e["id"] for e in r.json()["eintraege"]] == [w.b_essen]


# ------------------------------------------------------------------ Zuordnen
def test_zuordnen_geht_ohne_betraege_zu_verraten(welt):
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


def test_rueckgaengig_nur_fuer_aenderungen_aus_dem_modus(welt):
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
