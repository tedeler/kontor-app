"""Core-Tests zum Feature „erstattungen“ (D-359): Geld, das zurückkommen soll – vom Arbeitgeber oder von Bekannten.

- ``POST``/``PATCH /api/erwartungen`` nehmen für Eingänge ``auslage_ids`` (Ausgaben, auf die sich die Erstattung
  bezieht), ``kategorie_id`` (Kategorie des Eingangs) und ``erstattung_unter`` (Kategorie, unter der die
  Unterkategorie „Erstattung“ benutzt bzw. in derselben Änderung angelegt wird). Alles ist freiwillig.
- Antwortfeld ``erstattung: {auslage_ids, kategorie_id}`` nur, wenn etwas davon gesetzt ist.
- Geht das Geld ein und wird zugeordnet, bekommt die Bankbuchung diese Kategorie, solange ihre bisherige nur ein
  Vorschlag ist oder fehlt.
- Geplante Zahlungen werden auch ohne Mail-Abgleich zugeordnet und bei Überfälligkeit gemeldet.
"""

from __future__ import annotations

import datetime as dt
import types

import pytest
from fastapi.testclient import TestClient

from kontor import abgleich, buch, db
from kontor.app import create_app
from kontor.config import KontorConfig

JETZT = dt.datetime(2026, 6, 20, 12, tzinfo=dt.timezone.utc)


def ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json()


def _code(r):
    return r.status_code, r.json()["fehler"]["code"]


@pytest.fixture
def w(tmp_path):
    config = KontorConfig(datenbank=tmp_path / "k.sqlite3", mock_modus=True, mock_heute=dt.date(2026, 6, 20),
                          planer_starten=False)
    c = TestClient(create_app(config))
    konto = lambda name, art: ok(c.post("/api/konten", json={"name": name, "art": art}), 201)["id"]  # noqa: E731
    giro, reise, essen = konto("Giro", "girokonto"), konto("Reisekosten", "aufwand"), konto("Essen", "aufwand")
    con = db.verbinde(config.aktive_datenbank)   # „Unkategorisiert“ entsteht sonst erst beim ersten Bankabruf
    with db.transaktion(con):
        unkat = buch.technisches_konto(con, "Unkategorisiert", buch.UNKATEGORISIERT)
    con.close()

    def buchen(datum, betrag, zweck, kat):
        return ok(c.post("/api/buchungen", json={"datum": datum, "verwendungszweck": zweck, "splits": [
            {"konto_id": giro, "betrag": betrag}, {"konto_id": kat, "betrag": -betrag}]}), 201)["id"]

    def planen(status=201, **felder):
        r = c.post("/api/erwartungen", json={"richtung": "eingang", "haendler": "Musterwerk GmbH", "betrag": 15000,
                                             "datum": "2026-06-10", "frist": "2026-07-10", **felder})
        return ok(r, 201) if status == 201 else r

    return types.SimpleNamespace(
        c=c, config=config, giro=giro, reise=reise, essen=essen, unkat=unkat, buchen=buchen, planen=planen,
        bahn=buchen("2026-06-01", -10000, "Bahnfahrt", reise), hotel=buchen("2026-06-02", -5000, "Hotel", reise),
        abgleich=lambda tage=0: abgleich.laufen(config, JETZT + dt.timedelta(days=tage)),
        lesen=lambda e: ok(c.get(f"/api/erwartungen/{e['id']}")),
        kategorie=lambda b: next(s["konto_id"] for s in ok(c.get(f"/api/buchungen/{b}"))["splits"]
                                 if s["konto_id"] != giro))


def _rueckgaengig(c):
    """Nimmt die jüngste noch wirksame Änderung zurück."""
    letzte = next(a for a in ok(c.get("/api/aenderungen", params={"pro_seite": 10}))["eintraege"]
                  if a["quelle"] != "rueckgaengig" and a["rueckgaengig_durch"] is None)
    ok(c.post(f"/api/aenderungen/{letzte['id']}/rueckgaengig"))


def test_mit_auslagen_und_neuer_unterkategorie(w):
    e = w.planen(auslage_ids=[w.hotel, w.bahn], erstattung_unter=w.reise)
    assert e["erstattung"]["auslage_ids"] == sorted([w.bahn, w.hotel])
    assert [(a["id"], a["betrag"]) for a in e["auslagen"]] == [(w.bahn, -10000), (w.hotel, -5000)]
    neu = next(k for k in ok(w.c.get("/api/konten")) if k["id"] == e["erstattung"]["kategorie_id"])
    assert (neu["name"], neu["eltern_id"], neu["art"]) == ("Erstattung", w.reise, "aufwand")
    # beim zweiten Mal dieselbe Unterkategorie; eine Ausgabe darf mehrere Erstattungen haben (geteilte Rechnung)
    zweite = w.planen(haendler="Erika Beispiel", betrag=2500, auslage_ids=[w.bahn], erstattung_unter=w.reise)
    assert zweite["erstattung"] == {"auslage_ids": [w.bahn], "kategorie_id": neu["id"]}
    # Kategorie und Erstattung sind eine Änderung
    _rueckgaengig(w.c)
    _rueckgaengig(w.c)
    assert neu["id"] not in [k["id"] for k in ok(w.c.get("/api/konten"))]
    assert ok(w.c.get("/api/erwartungen"))["eintraege"] == []


def test_freier_eintrag_bleibt_wie_bisher(w):
    e = w.planen(haendler="Erika Beispiel")
    assert "erstattung" not in e and "auslagen" not in e
    e = ok(w.c.patch(f"/api/erwartungen/{e['id']}", json={"kategorie_id": w.essen, "auslage_ids": [w.bahn]}))
    assert e["erstattung"] == {"auslage_ids": [w.bahn], "kategorie_id": w.essen}
    e = ok(w.c.patch(f"/api/erwartungen/{e['id']}", json={"kategorie_id": None, "auslage_ids": []}))
    assert "erstattung" not in e


def test_ungueltige_angaben(w):
    eingang = w.buchen("2026-06-03", 700, "Gutschrift", w.reise)
    assert _code(w.planen(422, auslage_ids=[999999])) == (422, "referenz_unbekannt")
    assert _code(w.planen(422, auslage_ids=[eingang])) == (422, "auslage_ungueltig")
    assert _code(w.planen(422, kategorie_id=w.giro)) == (422, "kategorie_ungueltig")
    assert _code(w.planen(422, kategorie_id=999999)) == (422, "kategorie_ungueltig")
    assert _code(w.planen(422, erstattung_unter=w.giro)) == (422, "kategorie_ungueltig")
    assert _code(w.planen(422, kategorie_id=w.essen, erstattung_unter=w.reise)) == (422, "validierung")
    assert _code(w.planen(422, richtung="ausgabe", auslage_ids=[w.bahn])) == (422, "erstattung_nur_eingang")
    assert ok(w.c.get("/api/erwartungen"))["eintraege"] == []


def test_eingang_wird_ohne_mail_abgleich_zugeordnet_und_kategorisiert(w):
    assert not w.config.mail_abgleich
    e = w.planen(auslage_ids=[w.bahn, w.hotel], erstattung_unter=w.reise)
    # erst nach mehr als 45 Tagen gezahlt
    b = w.buchen("2026-08-20", 15000, "MUSTERWERK Reisekosten Juni", w.unkat)
    assert w.abgleich(61)["zugeordnet"] == 1
    e = w.lesen(e)
    assert e["zustand"] == "erfuellt" and e["buchung_ids"] == [b]
    assert w.kategorie(b) == e["erstattung"]["kategorie_id"]
    _rueckgaengig(w.c)
    assert w.lesen(e)["zustand"] == "offen" and w.kategorie(b) == w.unkat


def test_vorschlag_einer_regel_weicht_der_kategorie_der_erstattung(w):
    ok(w.c.post("/api/regeln", json={"name": "Werk", "kategorie_id": w.reise, "ausdruck": '"Musterwerk" in verwendungszweck'}), 201)
    e = w.planen(kategorie_id=w.essen)
    b = w.buchen("2026-06-15", 15000, "Musterwerk", w.unkat)
    ok(w.c.post("/api/regeln/anwenden", json={}))
    assert ok(w.c.get(f"/api/buchungen/{b}"))["vorschlag"] is not None and w.kategorie(b) == w.reise
    ok(w.c.post(f"/api/erwartungen/{e['id']}/buchungen", json={"buchung_ids": [b]}))
    assert ok(w.c.get(f"/api/buchungen/{b}"))["vorschlag"] is None and w.kategorie(b) == w.essen


def test_eigene_kategorie_bleibt_beim_zuordnen(w):
    e = w.planen(kategorie_id=w.essen)
    b = w.buchen("2026-06-15", 15000, "Musterwerk", w.reise)
    ok(w.c.post(f"/api/erwartungen/{e['id']}/buchungen", json={"buchung_ids": [b]}))
    assert w.kategorie(b) == w.reise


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


# ---------------------------------------------------------------- Unterlagen, etwa der Antrag (D-360)

ANTRAG = b"%PDF-1.4\n% Erstattungsantrag (fiktiv)\n%%EOF\n"


def _anhaengen(w, e, status=201):
    r = w.c.post("/api/dokumente", params={"erwartung_id": e["id"]}, files={"datei": ("Antrag.pdf", ANTRAG, "x/y")})
    return ok(r, 201) if status == 201 else r


def _belege(w, b):
    return [d["id"] for d in ok(w.c.get(f"/api/buchungen/{b}"))["belege"]]


def test_antrag_haengt_an_der_erstattung_und_geht_an_die_buchung(w):
    e = w.planen(auslage_ids=[w.bahn])
    d = _anhaengen(w, e)
    assert d["buchung_ids"] == [] and d["erwartung_ids"] == [e["id"]]
    assert [x["dateiname"] for x in w.lesen(e)["belege"]] == ["Antrag.pdf"]
    # bleibt auch nach weiteren Änderungen ohne Buchung bestehen
    b = w.buchen("2026-06-18", 15000, "MUSTERWERK Reisekosten", w.unkat)
    assert w.c.get(f"/api/dokumente/{d['id']}/inhalt").content == ANTRAG
    assert w.abgleich()["zugeordnet"] == 1
    assert _belege(w, b) == [d["id"]] and _belege(w, w.bahn) == []
    assert [x["id"] for x in w.lesen(e)["belege"]] == [d["id"]]
    # Zuordnung gelöst: der Antrag bleibt an der Erstattung
    ok(w.c.delete(f"/api/erwartungen/{e['id']}/buchungen/{b}"))
    assert _belege(w, b) == [] and w.lesen(e)["dokument_ids"] == [d["id"]]


def test_antrag_nach_dem_abgleich_geht_gleich_an_die_buchung(w):
    e = w.planen()
    b = w.buchen("2026-06-18", 15000, "Musterwerk", w.reise)
    ok(w.c.post(f"/api/erwartungen/{e['id']}/buchungen", json={"buchung_ids": [b]}))
    d = _anhaengen(w, e)
    assert d["buchung_ids"] == [b] and _belege(w, b) == [d["id"]]
    # von der Buchung gelöst bleibt er an der Erstattung, dort entfernt entfällt er
    assert ok(w.c.delete(f"/api/dokumente/{d['id']}/buchungen/{b}"))["geloescht"] is False
    assert ok(w.c.delete(f"/api/dokumente/{d['id']}/erwartungen/{e['id']}"))["geloescht"] is True
    assert w.c.get(f"/api/dokumente/{d['id']}").status_code == 404
    _rueckgaengig(w.c)
    assert w.lesen(e)["dokument_ids"] == [d["id"]]


def test_antrag_entfaellt_mit_der_erstattung_und_kommt_mit_ihr_zurueck(w):
    e = w.planen()
    d = _anhaengen(w, e)
    assert w.c.delete(f"/api/erwartungen/{e['id']}").status_code == 204
    assert w.c.get(f"/api/dokumente/{d['id']}").status_code == 404
    _rueckgaengig(w.c)
    assert w.lesen(e)["dokument_ids"] == [d["id"]]
    assert w.c.get(f"/api/dokumente/{d['id']}/inhalt").content == ANTRAG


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
