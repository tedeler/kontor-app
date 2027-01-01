"""Randfälle aus `tests/core/test_paperless.py` (dort zu viele für das Zeitbudget; Erwartungen unverändert)."""

# ruff: noqa: F811
from __future__ import annotations

import pytest

from kontor.plugins.paperless import MockPaperless, PaperlessFehler

from .core.test_paperless import (  # noqa: F401 (Fixtures)
    EINSTELLUNG,
    PDF,
    TOKEN,
    _abgleich,
    _archiviert,
    _hoch,
    _links,
    _mock,
    _ok,
    c,
    p,
)


@pytest.mark.parametrize("feld,wert", [("url", "ftp://x"), ("url", "http://nutzer:wort@x"), ("url", ""),
                                       ("kontor_url", "kontor"), ("url", "http://x/?a=b")])
def test_einrichten_ungueltig(c, feld, wert):
    r = c.put("/api/paperless", json={**EINSTELLUNG, feld: wert})
    assert r.status_code == 422 and TOKEN not in r.text


def test_ohne_token_oder_kontor_adresse_nicht_einrichtbar(c):
    assert c.put("/api/paperless", json={**EINSTELLUNG, "token": None}).status_code == 422
    assert c.put("/api/paperless", json={**EINSTELLUNG, "kontor_url": None}).status_code == 422


def test_nicht_erreichbar(p, monkeypatch):
    d = _hoch(p, p.buchungen[:1])

    def aus(self, *a, **k):
        raise PaperlessFehler("paperless_nicht_erreichbar")
    with monkeypatch.context() as m:
        m.setattr(MockPaperless, "hochladen", aus)
        assert _abgleich(p)["stand"]["fehler"]["code"] == "paperless_nicht_erreichbar"
    assert p.get(f"/api/dokumente/{d['id']}/inhalt").content == PDF
    assert _abgleich(p)["stand"]["fehler"] is None
    with monkeypatch.context() as m:
        m.setattr(MockPaperless, "inhalt", aus)
        r = p.get(f"/api/dokumente/{d['id']}/inhalt")
        assert r.status_code == 502 and r.json()["fehler"]["code"] == "paperless_nicht_erreichbar"


def test_geaenderte_kontor_adresse_erneuert_links(p):
    d = _archiviert(p, p.buchungen[:1])
    _ok(p.put("/api/paperless", json={**EINSTELLUNG, "token": None, "kontor_url": "https://neu.example.invalid"}))
    _abgleich(p)
    assert _mock(p).felder(d["paperless_id"])["Kontor"] == f"https://neu.example.invalid/paperless/{d['paperless_id']}"


def test_gesperrtes_dokument_haelt_die_uebrigen_nicht_auf(p):
    """Setzt Paperless beim Hochladen Rechte, in denen Kontors Benutzer fehlt, betrifft das nur dieses Dokument. Es wird
    nicht noch einmal hochgeladen, und nach der Freigabe geht es ohne Zutun weiter."""
    m = _mock(p)
    m.schalten("neue_gesperrt", True)
    zu = _hoch(p, p.buchungen[:1])
    stand = _abgleich(p)["stand"]
    assert stand["fehler"] is None and [x["code"] for x in stand["abgelehnt"]] == ["paperless_rechte_dokument"]
    assert p.get(f"/api/dokumente/{zu['id']}/inhalt").content == PDF
    m.schalten("neue_gesperrt", False)
    offen = _archiviert(p, p.buchungen[1:2], PDF + b"2")
    assert offen["paperless_id"] and _links(p)["gesetzt"] == 1
    vorher = m.anzahl()
    _abgleich(p)
    assert m.anzahl() == vorher, "kein zweites Hochladen"
    for pid in range(1, vorher + 1):
        m.schalten(f"gesperrt:{pid}", False)
    stand = _abgleich(p)["stand"]
    assert (stand["ausstehend"], stand["abgelehnt"], m.anzahl()) == (0, [], vorher)
    assert stand["links"] == {"gesamt": 2, "gesetzt": 2, "fehler": []}


def test_nicht_gesetzter_link_wird_genannt_und_nachgeholt(p):
    d = _archiviert(p, p.buchungen[:1])
    e = _archiviert(p, p.buchungen[1:2], PDF + b"2")
    m, pid = _mock(p), d["paperless_id"]
    m.schalten(f"gesperrt:{pid}", True)
    _ok(p.put("/api/paperless", json={**EINSTELLUNG, "token": None, "kontor_url": "https://neu.example.invalid"}))
    links = _links(p)
    assert (links["gesamt"], links["gesetzt"]) == (2, 1)
    assert [(x["paperless_id"], x["dateiname"], x["code"]) for x in links["fehler"]] == [
        (pid, "Rechnung.pdf", "paperless_rechte_dokument")]
    assert m.felder(e["paperless_id"])["Kontor"].startswith("https://neu.example.invalid/")
    assert not p.app.state.paperless.steht_an(), "wartet, statt Paperless alle paar Sekunden zu fragen"
    m.schalten(f"gesperrt:{pid}", False)
    assert _links(p) == {"gesamt": 2, "gesetzt": 2, "fehler": []}
    assert m.felder(pid)["Kontor"] == f"https://neu.example.invalid/paperless/{pid}"


def test_viele_links_ziehen_im_hintergrund_um(p, monkeypatch):
    """Der Aufruf bleibt kurz, auch wenn Hunderte Links zu ändern sind; der Stand zeigt, wie weit es ist."""
    from kontor import paperless
    for i in range(3):
        _archiviert(p, p.buchungen[i:i + 1], PDF + bytes([65 + i]))
    _ok(p.put("/api/paperless", json={**EINSTELLUNG, "token": None, "kontor_url": "https://neu.example.invalid"}))
    assert _ok(p.get("/api/paperless"))["stand"]["links"] == {"gesamt": 3, "gesetzt": 0, "fehler": []}
    monkeypatch.setattr(paperless, "ANFRAGE_FRIST", 0.0)
    assert _links(p)["gesetzt"] < 3 and p.app.state.paperless.steht_an()
    p.app.state.paperless.einmal()   # der Hintergrundlauf kennt keine Frist
    assert _ok(p.get("/api/paperless"))["stand"]["links"] == {"gesamt": 3, "gesetzt": 3, "fehler": []}
    assert not p.app.state.paperless.steht_an()
