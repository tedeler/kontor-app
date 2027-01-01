"""Randfälle aus `tests/core/test_verkettung.py` (dort zu viele für das Zeitbudget; Erwartungen unverändert)."""

# ruff: noqa: F811
from __future__ import annotations

from kontor import db

from .core.paypal_hilfen import (
    Auszug,  # noqa: F401
    code,  # noqa: F401
)
from .core.test_paypal import (
    _ablegen,  # noqa: F401
    _einlesen,  # noqa: F401
    _konto,  # noqa: F401
    _lastschrift,  # noqa: F401
    _mit,  # noqa: F401
)
from .core.test_paypal import c as paypal_client  # noqa: F401
from .core.test_verkettung import (  # noqa: F401 (Fixtures)
    R1,
    R2,
    _kette,
    _loesen,
    _ok,
    _rueckgaengig,
    _verketten,
    _zweck,
    buch,
)


def test_hoechstens_fuenfzig_buchungen(buch):
    c = buch
    ids = [c.neu(1 + i % 28, -100) for i in range(51)]
    assert _verketten(c, *ids, status=422)["fehler"]["code"] == "kette_zu_gross"
    assert len(_verketten(c, *ids[:50])["geaendert"]) == 50
    assert _verketten(c, *ids[49:], status=422)["fehler"]["code"] == "kette_zu_gross"


def test_abgeglichene_buchungen_und_loeschen(buch):
    c = buch
    a, b, d = c.neu(1, -100), c.neu(2, 100), c.neu(3, 50)
    _ok(c.patch(f"/api/buchungen/{a}", json={"status": "abgeglichen"}))
    _verketten(c, a, b, d)
    _ok(c.post("/api/buchungen/mehrfach/loeschen", json={"buchung_ids": [d]}))
    assert _kette(c, a)["buchung_ids"] == [a, b]
    assert c.delete(f"/api/buchungen/{b}").status_code == 204
    assert _kette(c, a) is None
    _rueckgaengig(c)
    assert _kette(c, a)["buchung_ids"] == [a, b]


def test_paypal_holt_ketten_beim_naechsten_einlesen_nach(paypal_client):  # noqa: F811
    c = paypal_client
    _lastschrift(c, "2026-03-05", -4200, {c.kat["Kleidung"]: 4200})
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH"))
    _einlesen(c, pid)
    kauf, bank = _mit(c, 10), _mit(c, 11)
    _loesen(c, kauf["id"])
    _einlesen(c, pid)
    assert _mit(c, 10)["kette"]["buchung_ids"] == sorted([kauf["id"], bank["id"]])
    assert _einlesen(c, pid)["aenderung_id"] is None


def test_paypal_laesst_von_hand_gesetzte_ketten_stehen(paypal_client):  # noqa: F811
    c = paypal_client
    alt = _lastschrift(c, "2026-03-05", -4200, {c.kat["Kleidung"]: 4200})
    andere = _lastschrift(c, "2026-03-20", -100, {c.kat["Technik"]: 100})
    _verketten(c, alt, andere)
    _einlesen(c, _ablegen(c, Auszug().kauf(10, "2026-03-03", 4200, "Laden GmbH")))
    assert _mit(c, 10)["kette"]["buchung_ids"] == sorted([alt, andere, _mit(c, 10)["id"]])


def test_von_hand_umgebuchte_und_falsch_gemerkte_folgen_der_referenz(paypal_client):  # noqa: F811
    c = paypal_client
    pid = _ablegen(c, Auszug().kauf(10, "2026-03-03", 2199, "LADEN", ref=R1).kauf(20, "2026-03-04", 2199, "LADEN", ref=R2))
    _einlesen(c, pid)
    pp = _konto(c)
    zwei = _lastschrift(c, "2026-03-05", -2199, {pp: 2199}, zweck=_zweck(R2))
    eins = _lastschrift(c, "2026-03-06", -2199, {pp: 2199}, zweck=_zweck(R1))
    _einlesen(c, pid)
    assert (_mit(c, 11)["id"], _mit(c, 21)["id"]) == (eins, zwei)
    # so, wie es vor D-378 nach dem Betrag gemerkt wurde: vertauscht
    con = db.verbinde(c.app.state.config.aktive_datenbank)
    con.execute("DELETE FROM buchung_kette")
    con.execute("DELETE FROM buchung_extern WHERE buchung_id IN (?, ?)", (eins, zwei))
    con.executemany("INSERT INTO buchung_extern (buchung_id, extern_id) VALUES (?, ?)",
                    [(zwei, f"paypal:{code(11)}"), (eins, f"paypal:{code(21)}")])
    con.close()
    _verketten(c, _mit(c, 10)["id"], zwei)
    _einlesen(c, pid)
    assert (_mit(c, 11)["id"], _mit(c, 21)["id"]) == (eins, zwei)
    assert _mit(c, 10)["kette"]["buchung_ids"] == sorted([eins, _mit(c, 10)["id"]])
    assert _mit(c, 20)["kette"]["buchung_ids"] == sorted([zwei, _mit(c, 20)["id"]])
    assert _einlesen(c, pid)["aenderung_id"] is None
