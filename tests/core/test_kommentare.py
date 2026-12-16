"""Core-Tests zum Feature „kommentare“: Kommentare an Buchungen.

- Eine Buchung kann beliebig viele Kommentare tragen. Ein Kommentar hat ``id``, ``buchung_id``, ``person``,
  ``text``, ``erstellt_am`` und ``geaendert_am`` (``null``, solange nicht bearbeitet).
- ``POST /api/buchungen/{id}/kommentare`` legt an (201), ``PATCH /api/kommentare/{id}`` ändert den Text,
  ``DELETE /api/kommentare/{id}`` entfernt (204), ``POST /api/buchungen/mehrfach/kommentar`` hängt denselben Text an
  mehrere Buchungen (201, in einer Änderung).
- Text: Ränder werden entfernt, danach 1 bis 10 000 Zeichen.
- Person: Sind Personen konfiguriert (``KONTOR_BENUTZER``), ist sie Pflicht und muss eine davon sein
  (422 ``person_ungueltig``); ohne Personen bleibt sie leer und darf nicht angegeben werden.
- Die Buchung zeigt ``kommentare`` (älteste zuerst), aber nur, wenn es welche gibt. Gesperrte (abgeglichene)
  Buchungen dürfen kommentiert werden.
- Jede Änderung steht im Protokoll und lässt sich rückgängig machen; Löschen der Buchung nimmt die Kommentare mit.
- Sicherung (Schemaversion 13, Tabelle ``buchung_kommentar``): Rundreise und Probelauf ohne Unterschied.
- Ausdruck: Feld ``kommentar`` (alle Kommentartexte) nur im Filter.
"""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from kontor.app import create_app
from kontor.config import KontorConfig


def _konto(c, name, art):
    r = c.post("/api/konten", json={"name": name, "art": art})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _buchung(c, giro, kat, betrag=-1_000, zweck="Einkauf", datum="2026-12-01"):
    r = c.post("/api/buchungen", json={"datum": datum, "verwendungszweck": zweck,
                                       "splits": [{"konto_id": giro, "betrag": betrag},
                                                  {"konto_id": kat, "betrag": -betrag}]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
def buch(client):
    giro = _konto(client, "Giro", "girokonto")
    kat = _konto(client, "Lebensmittel", "aufwand")
    return client, giro, kat


def _letzte_aenderung(c):
    return c.get("/api/aenderungen?limit=1").json()["eintraege"][0]


def _rueckgaengig(c):
    a = _letzte_aenderung(c)
    r = c.post(f"/api/aenderungen/{a['id']}/rueckgaengig")
    assert r.status_code == 200, r.text
    return a


# ---------------------------------------------------------------------------------------------- Grundablauf


def test_anlegen_lesen_aendern_loeschen(buch):
    c, giro, kat = buch
    b = _buchung(c, giro, kat)
    assert "kommentare" not in c.get(f"/api/buchungen/{b}").json()
    r = c.post(f"/api/buchungen/{b}/kommentare", json={"text": "  Garantie bis 2028  "})
    assert r.status_code == 201, r.text
    k1 = r.json()
    assert k1["buchung_id"] == b and k1["text"] == "Garantie bis 2028" and k1["person"] == ""
    assert isinstance(k1["erstellt_am"], str) and k1["erstellt_am"] and k1["geaendert_am"] is None
    k2 = c.post(f"/api/buchungen/{b}/kommentare", json={"text": "Rechnung liegt im Ordner"}).json()
    gelesen = c.get(f"/api/buchungen/{b}").json()
    assert [k["id"] for k in gelesen["kommentare"]] == [k1["id"], k2["id"]]
    assert gelesen["kommentare"][0] == k1
    # auch in der Buchungsliste des Kontos
    liste = c.get("/api/buchungen", params={"konto_id": giro}).json()["eintraege"]
    assert [k["text"] for k in liste[0]["kommentare"]] == ["Garantie bis 2028", "Rechnung liegt im Ordner"]
    # ändern
    r = c.patch(f"/api/kommentare/{k1['id']}", json={"text": "Garantie bis 2029"})
    assert r.status_code == 200, r.text
    assert r.json()["text"] == "Garantie bis 2029" and r.json()["geaendert_am"]
    assert r.json()["erstellt_am"] == k1["erstellt_am"] and r.json()["person"] == ""
    # löschen
    assert c.delete(f"/api/kommentare/{k2['id']}").status_code == 204
    assert [k["text"] for k in c.get(f"/api/buchungen/{b}").json()["kommentare"]] == ["Garantie bis 2029"]
    assert c.delete(f"/api/kommentare/{k1['id']}").status_code == 204
    assert "kommentare" not in c.get(f"/api/buchungen/{b}").json()
    # unbekannt
    assert c.patch(f"/api/kommentare/{k1['id']}", json={"text": "x"}).status_code == 404
    assert c.delete(f"/api/kommentare/{k1['id']}").status_code == 404
    assert c.post("/api/buchungen/99999/kommentare", json={"text": "x"}).status_code == 404


def test_ungueltige_eingaben(buch):
    c, giro, kat = buch
    b = _buchung(c, giro, kat)
    for falsch in ({}, {"text": ""}, {"text": "   "}, {"text": "x" * 10_001}, {"text": 1},
                   {"text": "x", "farbe": "rot"}):
        r = c.post(f"/api/buchungen/{b}/kommentare", json=falsch)
        assert r.status_code == 422 and r.json()["fehler"]["code"] == "validierung", falsch
    # ohne konfigurierte Personen darf keine angegeben werden
    r = c.post(f"/api/buchungen/{b}/kommentare", json={"text": "x", "person": "Anna"})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "person_ungueltig"
    k = c.post(f"/api/buchungen/{b}/kommentare", json={"text": "ok"}).json()
    r = c.patch(f"/api/kommentare/{k['id']}", json={"text": " "})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "validierung"
    r = c.patch(f"/api/kommentare/{k['id']}", json={"text": "x", "person": ""})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "validierung"
    assert c.get(f"/api/buchungen/{b}").json()["kommentare"][0]["text"] == "ok"


def test_person_bei_konfigurierten_personen(tmp_path):
    c = TestClient(create_app(KontorConfig(datenbank=tmp_path / "k.sqlite3", benutzer=["Anna", "Ben"])))
    giro, kat = _konto(c, "Giro", "girokonto"), _konto(c, "Lebensmittel", "aufwand")
    b = _buchung(c, giro, kat)
    for falsch in ({"text": "x"}, {"text": "x", "person": ""}, {"text": "x", "person": "Carla"}):
        r = c.post(f"/api/buchungen/{b}/kommentare", json=falsch)
        assert r.status_code == 422 and r.json()["fehler"]["code"] == "person_ungueltig", falsch
    k = c.post(f"/api/buchungen/{b}/kommentare", json={"text": "von Ben", "person": "Ben"}).json()
    assert k["person"] == "Ben"
    # Ändern lässt die Person stehen
    assert c.patch(f"/api/kommentare/{k['id']}", json={"text": "neu"}).json()["person"] == "Ben"
    r = c.post("/api/buchungen/mehrfach/kommentar", json={"buchung_ids": [b], "text": "y", "person": "Carla"})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "person_ungueltig"
    r = c.post("/api/buchungen/mehrfach/kommentar", json={"buchung_ids": [b], "text": "y", "person": "Anna"})
    assert r.status_code == 201, r.text
    assert [k["person"] for k in c.get(f"/api/buchungen/{b}").json()["kommentare"]] == ["Ben", "Anna"]


def test_gesperrte_buchung_darf_kommentiert_werden(buch):
    c, giro, kat = buch
    b = _buchung(c, giro, kat)
    r = c.post("/api/buchungen/mehrfach/aendern", json={"buchung_ids": [b], "status": "abgeglichen"})
    assert r.status_code == 200, r.text
    assert c.post(f"/api/buchungen/{b}/kommentare", json={"text": "trotzdem"}).status_code == 201
    k = c.get(f"/api/buchungen/{b}").json()["kommentare"][0]
    assert c.patch(f"/api/kommentare/{k['id']}", json={"text": "geändert"}).status_code == 200
    assert c.delete(f"/api/kommentare/{k['id']}").status_code == 204


# ---------------------------------------------------------------------------------------------- Mehrere Buchungen


def test_mehrfach_kommentar(buch):
    c, giro, kat = buch
    b1, b2, b3 = (_buchung(c, giro, kat, betrag=-100 * i) for i in (1, 2, 3))
    r = c.post("/api/buchungen/mehrfach/kommentar", json={"buchung_ids": [b3, b1], "text": " Urlaub "})
    assert r.status_code == 201, r.text
    aus = r.json()
    assert aus["anzahl"] == 2 and sorted(k["buchung_id"] for k in aus["kommentare"]) == [b1, b3]
    assert all(k["text"] == "Urlaub" for k in aus["kommentare"])
    assert c.get(f"/api/buchungen/{b1}").json()["kommentare"][0]["text"] == "Urlaub"
    assert "kommentare" not in c.get(f"/api/buchungen/{b2}").json()
    assert _letzte_aenderung(c)["aktion"] == "mehrfach_kommentar"
    _rueckgaengig(c)
    assert all("kommentare" not in c.get(f"/api/buchungen/{b}").json() for b in (b1, b3))
    # unbekannte Buchung: nichts wird angelegt
    r = c.post("/api/buchungen/mehrfach/kommentar", json={"buchung_ids": [b1, 99999], "text": "x"})
    assert r.status_code == 422 and r.json()["fehler"]["code"] == "referenz_unbekannt"
    assert "kommentare" not in c.get(f"/api/buchungen/{b1}").json()
    for falsch in ({"buchung_ids": [], "text": "x"}, {"buchung_ids": [b1, b1], "text": "x"},
                   {"buchung_ids": [b1], "text": ""}):
        r = c.post("/api/buchungen/mehrfach/kommentar", json=falsch)
        assert r.status_code == 422 and r.json()["fehler"]["code"] == "validierung", falsch


# ---------------------------------------------------------------------------------------------- Protokoll


def test_protokoll_und_rueckgaengig(buch):
    c, giro, kat = buch
    b = _buchung(c, giro, kat)
    k = c.post(f"/api/buchungen/{b}/kommentare", json={"text": "eins"}).json()
    a = _letzte_aenderung(c)
    assert a["aktion"] == "kommentar_anlegen"
    c.patch(f"/api/kommentare/{k['id']}", json={"text": "zwei"})
    assert _rueckgaengig(c)["aktion"] == "kommentar_aendern"
    assert c.get(f"/api/buchungen/{b}").json()["kommentare"] == [k]
    c.delete(f"/api/kommentare/{k['id']}")
    assert _rueckgaengig(c)["aktion"] == "kommentar_loeschen"
    assert c.get(f"/api/buchungen/{b}").json()["kommentare"] == [k]
    # Löschen der Buchung nimmt die Kommentare mit, Rückgängig bringt beides zurück
    assert c.delete(f"/api/buchungen/{b}").status_code == 204
    assert c.patch(f"/api/kommentare/{k['id']}", json={"text": "x"}).status_code == 404
    _rueckgaengig(c)
    assert c.get(f"/api/buchungen/{b}").json()["kommentare"] == [k]
    # ein Kommentar zu einer Buchung ohne Kommentare ändert deren Protokollform sonst nicht
    b2 = _buchung(c, giro, kat, betrag=-5)
    c.patch(f"/api/buchungen/{b2}", json={"verwendungszweck": "neu"})
    e = c.get(f"/api/aenderungen/{_letzte_aenderung(c)['id']}").json()["eintraege"][0]
    assert "kommentare" not in e["vorher"] and "kommentare" not in e["nachher"]


# ---------------------------------------------------------------------------------------------- Sicherung


def _einspielen(c, datei: bytes, **params):
    return c.post("/api/sicherung/einspielen", params=params or {"bestaetigt": "true"},
                  files={"datei": ("s.zip", datei, "application/zip")})


def test_sicherung_rundreise(buch):
    c, giro, kat = buch
    b = _buchung(c, giro, kat)
    k = c.post(f"/api/buchungen/{b}/kommentare", json={"text": "Belegnummer 4711"}).json()
    datei = c.get("/api/sicherung").content
    with zipfile.ZipFile(io.BytesIO(datei)) as z:
        assert json.loads(z.read("manifest.json"))["schemaversion"] == 13
    c.delete(f"/api/kommentare/{k['id']}")
    r = _einspielen(c, datei)
    assert r.status_code == 200, r.text
    assert c.get(f"/api/buchungen/{b}").json()["kommentare"] == [k]
    r = _einspielen(c, datei, trocken="true")
    assert r.status_code == 200, r.text
    assert r.json()["geaendert"] is False, r.json()


# ---------------------------------------------------------------------------------------------- Ausdruck


def test_filter_nach_kommentar(buch):
    c, giro, kat = buch
    b1 = _buchung(c, giro, kat, betrag=-100)
    b2 = _buchung(c, giro, kat, betrag=-200)
    _buchung(c, giro, kat, betrag=-300)
    c.post(f"/api/buchungen/{b1}/kommentare", json={"text": "Garantie 2 Jahre"})
    c.post(f"/api/buchungen/{b2}/kommentare", json={"text": "erstattet"})
    c.post(f"/api/buchungen/{b2}/kommentare", json={"text": "Garantie abgelaufen"})

    def ids(ausdruck):
        r = c.get("/api/buchungen", params={"konto_id": giro, "filter": ausdruck})
        assert r.status_code == 200, r.text
        return sorted(b["id"] for b in r.json()["eintraege"])

    assert ids('"Garantie" in kommentar') == sorted([b1, b2])
    assert ids('"erstattet" in kommentar') == [b2]
    assert ids('kommentar != ""') == sorted([b1, b2])
    assert len(ids('kommentar == ""')) == 1
    r = c.post("/api/ausdruck/pruefen", json={"ausdruck": '"x" in kommentar', "kontext": "regel"})
    assert r.status_code == 200, r.text
    assert "nur_im_filter" in json.dumps(r.json())
    felder = json.dumps(c.get("/api/ausdruck/sprache").json(), ensure_ascii=False)
    assert '"kommentar"' in felder


# ---------------------------------------------------------------------------------------------- Oberfläche


def test_oberflaeche_kennt_kommentare(auslieferung):
    konto = auslieferung.get("/oeffentlich/app/konto.js").text
    for tid in ("kommentar-marke-", "km-kommentar", "dk-kommentare", "kommentar-dialog", "kommentar-text",
                "kommentar-speichern"):
        assert tid in konto, tid
    css = auslieferung.get("/oeffentlich/app.css").text
    assert ".kommentar-marke" in css
