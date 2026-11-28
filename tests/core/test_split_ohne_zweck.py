"""Core-Tests zu D-331: Splits haben keinen Verwendungszweck, nur die Buchung.

- Memos, die den Verwendungszweck wiederholen, werden leer.
- Ist der Verwendungszweck leer und tragen alle Splits denselben Text, wird er der Verwendungszweck.
- Echte Notizen zu einzelnen Teilen bleiben.
- Bestehende Daten werden einmalig beim Start migriert; Importe aus KMyMoney und GnuCash folgen derselben Regel.
"""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from kontor.app import create_app
from kontor.buch import ohne_zweck_in_splits
from kontor.config import KontorConfig


def test_regel():
    assert ohne_zweck_in_splits("Miete Mai", ["Miete Mai", " Miete Mai "]) == ("Miete Mai", ["", ""])
    assert ohne_zweck_in_splits("Miete Mai", ["Miete Mai", "Nebenkosten"]) == ("Miete Mai", ["", "Nebenkosten"])
    assert ohne_zweck_in_splits("", ["Beitrag 2026", "Beitrag 2026"]) == ("Beitrag 2026", ["", ""])
    assert ohne_zweck_in_splits("", ["Zinsanteil", "Tilgungsanteil", ""]) == ("", ["Zinsanteil", "Tilgungsanteil", ""])
    assert ohne_zweck_in_splits("", ["Notiz", ""]) == ("", ["Notiz", ""])
    assert ohne_zweck_in_splits("", ["", ""]) == ("", ["", ""])


def test_migration_bestehender_daten(tmp_path):
    pfad = tmp_path / "k.sqlite3"
    c = TestClient(create_app(KontorConfig(datenbank=pfad)))
    giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    kat = c.post("/api/konten", json={"name": "Miete", "art": "aufwand"}).json()["id"]
    nk = c.post("/api/konten", json={"name": "Nebenkosten", "art": "aufwand"}).json()["id"]

    def buchen(zweck, memos, konten=(giro, kat), betraege=(-1000, 1000)):
        r = c.post("/api/buchungen", json={"datum": "2026-05-01", "verwendungszweck": zweck, "splits": [
            {"konto_id": k, "betrag": b, "memo": m} for k, b, m in zip(konten, betraege, memos)]})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    doppelt = buchen("Miete Mai", ["Miete Mai", "Miete Mai"])
    nur_split = buchen("", ["Beitrag 2026", "Beitrag 2026"])
    notiz = buchen("Miete Juni", ["Miete Juni", "Kaltmiete", "Nebenkosten"], (giro, kat, nk), (-1000, 800, 200))
    unveraendert = buchen("Einkauf", ["", "Quittung fehlt"])
    del c
    # Altbestand: die Migration ist noch nicht gelaufen
    con = sqlite3.connect(pfad)
    con.execute("DELETE FROM meta WHERE schluessel = 'split_memo_bereinigt'")
    con.commit()
    con.close()

    c = TestClient(create_app(KontorConfig(datenbank=pfad)))

    def lesen(bid):
        b = c.get(f"/api/buchungen/{bid}").json()
        return b["verwendungszweck"], [s["memo"] for s in b["splits"]]

    assert lesen(doppelt) == ("Miete Mai", ["", ""])
    assert lesen(nur_split) == ("Beitrag 2026", ["", ""])
    assert lesen(notiz) == ("Miete Juni", ["", "Kaltmiete", "Nebenkosten"])
    assert lesen(unveraendert) == ("Einkauf", ["", "Quittung fehlt"])
    # nur einmal: spätere Memos von Hand bleiben auch nach einem Neustart
    neu = buchen("Strom", ["Strom", "Strom"])
    del c
    c = TestClient(create_app(KontorConfig(datenbank=pfad)))
    assert lesen(neu) == ("Strom", ["Strom", "Strom"])
