"""Datenschutzmodus (D-367) am kleinen Bestand der Core-Tests: aus `tests/core` verschoben, dort zu langsam."""

# ruff: noqa: F811
from __future__ import annotations

import sqlite3

from .core.test_datenschutz import _abzug, uhr, welt  # noqa: F401 (Fixtures)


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
