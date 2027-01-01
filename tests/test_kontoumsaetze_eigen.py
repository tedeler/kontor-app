"""Eigene Tests Kontoumsätze (D-381): Suche über HTTP gegen die Paperless-Attrappe, Zufallsauszüge in beliebiger Folge, Randfälle."""

# ruff: noqa: F811
from __future__ import annotations

import itertools
import random
import unicodedata

from kontor import db
from kontor.config import KontorConfig
from kontor.plugins.paperless import PaperlessHttp

from .core.kontoumsaetze_hilfen import DEPOT, ETF, GIRO, Umsaetze, beispiel
from .core.test_kontoumsaetze import _ablegen, _buchungen, _einlesen, _konto, _mit, _ok, _senden, _stand, _ueberweisung, c  # noqa: F401
from .test_paperless_eigen import TOKEN, Attrappe

DEPOT2 = "DE52000000000000000003"


def test_suche_ueber_http_liest_immer_die_neueste_version(tmp_path):
    class MitSuche(Attrappe):
        def bearbeiten(self, methode, pfad, q, koerper, koepfe):
            if pfad != "/api/documents/" or "title__icontains" not in q:
                return super().bearbeiten(methode, pfad, q, koerper, koepfe)
            # wie SQLite: Umlaute nur in gleicher Schreibweise
            z = [d for d in self.dokumente.values() if q["title__icontains"].lower() in d["title"].lower()]
            return 200, {"count": len(z), "results": [{"id": d["id"], "title": d["title"], "created": d["created"], "original_file_name": d["datei"]} for d in z]}

    a = MitSuche(True)
    try:
        def ablegen(roh, titel, datei="a.csv"):
            pid = a.ablegen(roh, titel, "text/csv")
            a.dokumente[pid]["datei"] = datei
            return pid
        eins = ablegen(b"eins", "Smartbroker+ Kontoumsätze 2026 (0001)")
        zerlegt = ablegen(b"zwei", unicodedata.normalize("NFD", "KONTOUMSÄTZE 2025"), "b.CSV")
        ablegen(b"drei", "Kontoumsatzsteuer")
        ablegen(b"%PDF", "Kontoumsätze", "c.pdf")
        p = PaperlessHttp(KontorConfig(datenbank=tmp_path / "k.sqlite3"), a.url, TOKEN)
        assert {d["paperless_id"]: d["roh"] for d in p.kontoumsaetze()} == {eins: b"eins", zerlegt: b"zwei"}
        a.dokumente[eins]["roh"] = b"neue Version"
        assert next(d["roh"] for d in p.kontoumsaetze() if d["paperless_id"] == eins) == b"neue Version"
        assert p.auszug(eins, "x", None)["roh"] == b"neue Version"
    finally:
        a.server.shutdown()


def _schluss(c):
    return sorted((b["datum"], b["verwendungszweck"], sorted(b["extern_ids"]), [s["betrag"] for s in b["splits"]]) for b in _buchungen(c))


def test_zufall_jede_reihenfolge_ergibt_denselben_bestand(c):
    z = random.Random(381)
    u, teile, nr = Umsaetze(z.randrange(-5000, 90000)), [], 0
    for jahr in (2024, 2025, 2026):
        u.zeilen = []
        for tag in sorted(z.randrange(1, 29) + 100 * z.randrange(1, 13) for _ in range(60)):
            nr += 1
            u.zeile(nr, f"{jahr}-{tag // 100:02d}-{tag % 100:02d}", z.randrange(-90000, 90000), f"Art {nr}", **(ETF if z.random() < .5 else {}))
        teile.append((u.roh(), u.saldo))
    ids = [_ablegen(c, roh, f"Kontoumsätze {i}") for i, (roh, _) in enumerate(teile)]
    bild = None
    for folge in itertools.permutations(ids):
        aenderungen = [_einlesen(c, pid) for pid in folge]
        e = _einlesen(c, *folge, konten=[])
        (k,) = e["konten"]
        assert (e["umsaetze_neu"], e["aenderung_id"], k["luecken"], k["anfang"]) == (0, None, 0, "unveraendert")
        assert k["kontostand"] == {"auszug": teile[-1][1], "kontor": teile[-1][1]}
        jetzt = _schluss(c)
        bild = bild or jetzt
        assert jetzt == bild
        for a in reversed(aenderungen):
            _ok(c.post(f"/api/aenderungen/{a['aenderung_id']}/rueckgaengig"))
        assert _buchungen(c) == []


def test_luecke_zwischen_zwei_jahren(c):
    a = _ablegen(c, Umsaetze(0).zeile(1, "2025-12-30", 100), "Kontoumsätze 2025")
    b = _ablegen(c, Umsaetze(500).zeile(2, "2026-01-02", 100), "Kontoumsätze 2026")
    assert "Vorjahres" in _stand(c, b)["hinweis"] and _stand(c, a)["hinweis"] is None
    assert _einlesen(c, a, b)["konten"][0]["luecken"] == 1


def test_ueberweisung_zwischen_zwei_konten_mit_auszug(c):
    """Beide Seiten stehen in je einem Auszug: eine Umbuchung mit beiden Kennungen, zusammen oder nacheinander eingelesen."""
    eins = _ablegen(c, Umsaetze(0).zeile(1, "2026-01-02", 1000).zeile(2, "2026-01-05", -700, "Auszahlung", gegenpartei_iban=DEPOT2), "Kontoumsätze A")
    zwei = _ablegen(c, Umsaetze(0, DEPOT2).zeile(3, "2026-01-06", 700, gegenpartei_iban=DEPOT), "Kontoumsätze B")
    wahl = [{"iban": DEPOT, "name": "A"}, {"iban": DEPOT2, "name": "B"}]
    for laeufe in ([(eins, zwei)], [(eins,), (zwei,)], [(zwei,), (eins,)]):
        ergebnisse = [_einlesen(c, *ids, konten=wahl) for ids in laeufe]
        b = _mit(c, 2)
        assert b["ist_umbuchung"] and set(b["extern_ids"]) == {"smartbroker:2", "smartbroker:3"}
        assert all(k["kontostand"]["auszug"] == k["kontostand"]["kontor"] for k in _einlesen(c, eins, zwei, konten=[])["konten"])
        for e in reversed(ergebnisse):
            _ok(c.post(f"/api/aenderungen/{e['aenderung_id']}/rueckgaengig"))


def test_mehrere_gleiche_von_hand_umgebuchte(c):
    """Drei gleiche Sparraten, alle schon von Hand umgebucht: jede bekommt eine Kennung, keine entsteht doppelt."""
    depot = _ok(c.post("/api/konten", json={"name": "Depotkonto", "art": "girokonto"}), 201)["id"]
    ids = {_ueberweisung(c, tag, -5000, kat=depot) for tag in ("2026-01-02", "2026-01-03", "2026-01-04")}
    u = Umsaetze(0)
    for i, tag in enumerate(("2026-01-03", "2026-01-04", "2026-01-05")):
        u.zeile(i + 1, tag, 5000)
    e = _einlesen(c, _ablegen(c, u), konten=[{"iban": DEPOT, "konto_id": depot}])
    assert (e["umbuchungen"], e["konten"][0]["kontostand"]) == (3, {"auszug": 15000, "kontor": 15000})
    assert {b["id"] for b in _buchungen(c)} == ids


def test_gemeldete_gegenbuchung_von_hand_umbuchen(c):
    """Was als mögliche Umbuchung gemeldet wird, führt Kontor zusammen, sobald die Gegenbuchung das Konto als Kategorie bekommt."""
    bid = _ueberweisung(c, "2026-01-02", -50000, None, kat=c.kat)
    u = Umsaetze(0).zeile(1, "2026-01-02", 50000)
    e = _einlesen(c, _ablegen(c, u))
    assert [(p["grund"], p["buchung_id"]) for p in e["pruefen"]] == [("iban", bid)]
    _ok(c.put(f"/api/buchungen/{bid}/kategorie", json={"kategorie_id": _konto(c)}))
    (b,) = _buchungen(c)
    assert b["ist_umbuchung"] and "smartbroker:1" in b["extern_ids"]
    # Die Seite des Verrechnungskontos ist durch den Umsatz belegt und lässt sich nicht weg-kategorisieren
    r = c.put(f"/api/buchungen/{b['id']}/kategorie", json={"kategorie_id": c.kat, "konto_id": c.giro})
    assert sum(s["betrag"] for x in _buchungen(c) for s in x["splits"] if s["konto_id"] == _konto(c)) == 50000, r.text


def test_spaetere_bankbuchung_wird_umbuchung(c):
    """Der Auszug war zuerst da: Die allgemeine Erkennung führt die Überweisung danach zusammen."""
    _einlesen(c, _ablegen(c, beispiel()))
    _ueberweisung(c, "2026-01-02", -50000)
    from kontor import pflege, protokoll
    con = db.verbinde(c.app.state.config.aktive_datenbank)
    with protokoll.protokolliert(con, "test", "test", "2026-01-01T00:00:00Z"):
        pflege.umbuchungen_erkennen(con, False, 3, None)
    con.close()
    assert _mit(c, 1001)["ist_umbuchung"]


def test_anfragen_und_datenschutz(c):
    pid = _ablegen(c, beispiel())
    for wahl, status in (([{"iban": DEPOT}], 422), ([{"iban": DEPOT, "name": "A", "konto_id": 1}], 422), ([{"iban": GIRO, "name": "A"}], 409)):
        assert _senden(c, pid, konten=wahl).status_code == status
    for ids in ([], [pid, pid]):
        assert _senden(c, *ids).status_code == 422
    from kontor import datenschutz
    assert not any("kontoumsaetze" in str(x) for x in datenschutz.FREIGABEN)


def test_kontostand_ueber_den_jahreswechsel(c):
    """Überweisung am 30.12. vom Girokonto, am 02.01. auf dem Verrechnungskonto: Sie zählt im Vergleich nur im neuen Jahr mit."""
    bid = _ueberweisung(c, "2025-12-30", -50000)
    alt = _ablegen(c, Umsaetze(2500).zeile(1, "2025-05-02", 7500).zeile(2, "2025-12-31", 100), "Kontoumsätze 2025")
    neu = _ablegen(c, Umsaetze(10100).zeile(3, "2026-01-02", 50000).zeile(4, "2026-03-01", -100, "Gebühr"), "Kontoumsätze 2026")
    assert _einlesen(c, neu)["konten"][0]["kontostand"] == {"auszug": 60000, "kontor": 60000}
    assert _mit(c, 3)["id"] == bid
    assert _einlesen(c, alt, konten=[])["konten"][0]["kontostand"] == {"auszug": 10100, "kontor": 10100}
    assert _einlesen(c, neu, konten=[])["konten"][0]["kontostand"] == {"auszug": 60000, "kontor": 60000}
