"""Entwicklungstests Feature `entsperren-sitzung` (D-344): Nach einem Neustart (z. B. Update) entsperrt eine noch gültige
Anmeldung den Schutz der Geheimnisse selbst, damit die gemerkte Bank-PIN ohne neue Eingabe bereitsteht.

Nachgestellter Fehler: Gerät A bleibt über das Update angemeldet (keine neue Anmeldung → kein Entsperren → gemerkte
PIN unlesbar → PIN-Dialog), Gerät B meldet sich neu an (Login entsperrt → keine Eingabe nötig)."""

from __future__ import annotations

import shutil

import pytest
from fastapi.testclient import TestClient

from kontor import anmeldung, db
from kontor.app import create_app
from kontor.config import KontorConfig

PW = "ein-langes-testpasswort-1"
PIN = "fiktive-pin-12345"


def _app(pfad):
    cfg = KontorConfig(datenbank=pfad / "k.sqlite3", mock_modus=False, planer_starten=False, anmeldung=True)
    return create_app(cfg), cfg


def _anmelden(c: TestClient) -> dict:
    r = c.post("/api/anmeldung", json={"passwort": PW}, headers={"Origin": "http://testserver"})
    assert r.status_code == 200, r.text
    return {"Origin": "http://testserver", "X-Kontor-CSRF": r.json()["csrf_token"]}


def _neustart(pfad, alt: TestClient) -> TestClient:
    """Neuer Dienst auf derselben Datenbank; das Gerät behält sein Cookie."""
    c = TestClient(_app(pfad)[0])
    c.cookies = alt.cookies
    return c


@pytest.fixture(scope="module")
def _vorlage(tmp_path_factory):
    """Einmal je Modul: Passwort, Anmeldung, Schutz ein, PIN gemerkt (scrypt ist teuer, Zeitbudget der Core-Tests)."""
    pfad = tmp_path_factory.mktemp("vorlage")
    app, cfg = _app(pfad)
    anmeldung.passwort_setzen(cfg, PW)
    a = TestClient(app)
    k = _anmelden(a)
    assert a.post("/api/geheimnisse/schutz", headers=k, json={"passwort": PW}).status_code == 200
    assert a.put("/api/sync/pin/gemerkt", headers=k, json={"pin": PIN}).status_code == 204
    con = db.verbinde(pfad / "k.sqlite3")
    try:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        con.close()
    return pfad, dict(a.cookies), k


@pytest.fixture
def eingerichtet(tmp_path, _vorlage):
    """Kopie der Vorlage = Zustand nach einem Neustart; das Gerät hat sein Cookie noch."""
    vorlage, cookies, k = _vorlage
    for datei in vorlage.iterdir():
        if datei.name.startswith("k."):
            shutil.copy(datei, tmp_path / datei.name)
    a = TestClient(_app(tmp_path)[0])
    for n, w in cookies.items():
        a.cookies.set(n, w)
    return tmp_path, a, k


def _pin(c) -> bool:
    return c.get("/api/sync/status").json()["pin_vorhanden"]


def test_angemeldetes_geraet_nach_neustart_ohne_eingabe(eingerichtet):
    pfad, a, _ = eingerichtet
    a2 = _neustart(pfad, a)
    assert a2.get("/api/geheimnisse/schutz").json()["entsperrt"] is True
    assert _pin(a2) is True


def test_mehrere_neustarts_hintereinander(eingerichtet):
    pfad, a, _ = eingerichtet
    for _ in range(2):
        a = _neustart(pfad, a)
        assert _pin(a) is True


def test_zweites_geraet_und_nachruesten(eingerichtet):
    """Eine Sitzung, die bei entsperrtem Schutz Anfragen stellt, entsperrt nach dem Neustart ebenfalls –
    auch wenn sie vor dem Einschalten des Schutzes angelegt wurde."""
    pfad, a, _ = eingerichtet
    b = TestClient(a.app)
    _anmelden(b)
    b.get("/api/sync/status")
    b2 = _neustart(pfad, b)
    assert _pin(b2) is True


def test_ohne_cookie_und_fremdes_cookie_entsperren_nicht(eingerichtet):
    pfad, _, _ = eingerichtet
    c = TestClient(_app(pfad)[0])
    assert c.get("/api/sync/status").status_code == 401
    c.cookies.set("kontor_sitzung", "erfunden-" + "x" * 30)
    assert c.get("/api/sync/status").status_code == 401
    # Mit einer gültigen Anmeldung über das Passwort geht es weiterhin
    _anmelden(c)
    assert _pin(c) is True


def test_abmelden_vergisst_den_schluessel(eingerichtet):
    pfad, a, k = eingerichtet
    alt = dict(a.cookies)
    assert a.post("/api/anmeldung/abmelden", headers=k).status_code in (200, 204)
    c = TestClient(_app(pfad)[0])
    for n, w in alt.items():
        c.cookies.set(n, w)
    assert c.get("/api/sync/status").status_code == 401
    con = db.verbinde(pfad / "k.sqlite3")
    try:
        assert con.execute("SELECT COUNT(*) FROM sitzung_schluessel").fetchone()[0] == 0
    finally:
        con.close()


def test_sperren_wirkt_ueber_den_neustart(eingerichtet):
    """Wer ausdrücklich sperrt, will gesperrt bleiben: weder die nächste Anfrage noch ein Neustart entsperrt."""
    pfad, a, k = eingerichtet
    assert a.post("/api/geheimnisse/sperren", headers=k).json()["gesperrt"] is True
    assert a.get("/api/geheimnisse/schutz").json()["gesperrt"] is True
    a2 = _neustart(pfad, a)
    assert a2.get("/api/geheimnisse/schutz").json()["gesperrt"] is True
    assert _pin(a2) is False
    # Entsperren mit dem Passwort stellt den Normalfall wieder her
    assert a2.post("/api/geheimnisse/entsperren", headers=k, json={"passwort": PW}).status_code == 200
    a3 = _neustart(pfad, a2)
    assert _pin(a3) is True


def test_schutz_aus_und_wieder_ein(eingerichtet):
    pfad, a, k = eingerichtet
    assert a.post("/api/geheimnisse/schutz/ausschalten", headers=k, json={"passwort": PW}).status_code == 200
    con = db.verbinde(pfad / "k.sqlite3")
    try:
        assert con.execute("SELECT COUNT(*) FROM sitzung_schluessel").fetchone()[0] == 0
    finally:
        con.close()
    assert a.post("/api/geheimnisse/schutz", headers=k, json={"passwort": PW}).status_code == 200
    assert a.put("/api/sync/pin/gemerkt", headers=k, json={"pin": PIN}).status_code == 204
    a2 = _neustart(pfad, a)
    assert _pin(a2) is True


def test_kein_klartext_in_der_datenbank(eingerichtet):
    pfad, a, _ = eingerichtet
    token = a.cookies.get("kontor_sitzung")
    con = db.verbinde(pfad / "k.sqlite3")
    try:
        zeilen = con.execute("SELECT * FROM sitzung_schluessel").fetchall()
        assert len(zeilen) == 1
        roh = b"".join(bytes(v) if isinstance(v, (bytes, memoryview)) else str(v).encode() for v in zeilen[0])
        assert token.encode() not in roh and PIN.encode() not in roh and PW.encode() not in roh
        # nur der SHA-256 des Tokens wie in `sitzung`, kein daraus ableitbarer Schlüssel
        assert zeilen[0]["token_hash"] == anmeldung.token_hash(token)
    finally:
        con.close()


def test_passwort_zuruecksetzen_beendet_alles(eingerichtet):
    pfad, a, _ = eingerichtet
    anmeldung.passwort_setzen(_app(pfad)[1], "ein-ganz-neues-passwort-2")
    a2 = _neustart(pfad, a)
    assert a2.get("/api/sync/status").status_code == 401


def test_sperren_gewinnt_gegen_gleichzeitige_anfragen(eingerichtet, monkeypatch):
    """D-347: Kommt „Sperren“ gleichzeitig mit anderen Anfragen derselben Sitzung, entsperrt keine davon wieder.
    Das Löschen der Sitzungsschlüssel wird künstlich verlangsamt, damit die Anfragen sicher dazwischenkommen."""
    import threading
    import time

    from kontor import geheimnisse

    langsam_vergessen = geheimnisse.sitzungen_vergessen

    def langsam(con):
        time.sleep(0.15)
        langsam_vergessen(con)
    monkeypatch.setattr(geheimnisse, "sitzungen_vergessen", langsam)
    pfad, a, k = eingerichtet
    for _ in range(4):
        a.post("/api/geheimnisse/entsperren", headers=k, json={"passwort": PW})
        halt = threading.Event()

        def abfragen():
            while not halt.is_set():
                a.get("/api/sync/status")

        laeufer = [threading.Thread(target=abfragen) for _ in range(3)]
        for t in laeufer:
            t.start()
        try:
            assert a.post("/api/geheimnisse/sperren", headers=k).json()["gesperrt"] is True
        finally:
            halt.set()
            for t in laeufer:
                t.join()
        assert a.get("/api/geheimnisse/schutz").json()["gesperrt"] is True
