"""SQLite-Datei des Herstellen-Skripts (D-343): aus `tests/core` verschoben, dort zu langsam."""

# ruff: noqa: F811
from __future__ import annotations

import sqlite3

from .core.test_herstellen_skript import PDF, SKRIPT, _instanz, a, einspielen, inhalt, share, skript  # noqa: F401 (Fixtures)


def test_sqlite_ist_gueltige_wiederherstellungsdatei(tmp_path, a):
    main = skript(a["config"].sicherungspunkte_verzeichnis / SKRIPT)
    alt, neu = tmp_path / "alt.sqlite", tmp_path / "neu.sqlite"
    assert main([a["k1"], "-o", str(alt)]) == 0                  # älterer Punkt (Anker)
    assert main(["-o", str(neu)]) == 0                           # Vorgabe: neuester Punkt (Differenz)
    con = sqlite3.connect(neu)
    zwecke = sorted(r[0] for r in con.execute("SELECT verwendungszweck FROM buchung"))
    assert zwecke == ["Miete November", "Strom"]
    assert con.execute("SELECT inhalt FROM dokument_inhalt").fetchone()[0] == PDF
    manifest = dict(con.execute("SELECT schluessel, wert FROM kontor_manifest"))
    assert manifest["punkt"] == a["k2"] and manifest["erstellt"] == "2026-11-02T11:00:00Z"
    con.close()

    _, b = _instanz(tmp_path, "b")                                # frisch installiert
    probe = einspielen(b, neu.read_bytes(), trocken="true")
    assert probe.status_code == 200 and probe.json()["geaendert"] is True, probe.text
    assert einspielen(b, neu.read_bytes()).json()["fehler"]["code"] == "bestaetigung_erforderlich"
    assert einspielen(b, neu.read_bytes(), bestaetigt="true").status_code == 200
    assert inhalt(b) == a["soll2"]
    assert einspielen(b, alt.read_bytes(), bestaetigt="true").status_code == 200
    assert inhalt(b) == a["soll1"]
