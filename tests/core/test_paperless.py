"""Core-Tests zum Feature „paperless“ (D-357): Dokumente liegen in Paperless-ngx, Kontor hält nur Verweise.

- Eingerichtet wird über ``PUT /api/paperless`` (Adresse, Token, Adresse von Kontor); das Token erscheint nirgends.
- Was in Kontor angehängt wird, liegt nur bis zur Übertragung im Ausgang. Der Abgleich (``POST /api/paperless/abgleich``,
  im Betrieb von selbst) lädt es nach Paperless, prüft die Prüfsumme und macht aus dem Dokument einen Verweis
  (``paperless_id``, kein ``sha256``). Erst danach entfällt der Inhalt in Kontor.
- Vorhandene Dokumente aus Paperless werden mit ``POST /api/dokumente/aus-paperless`` an Buchungen gehängt.
- In Paperless trägt jedes verknüpfte Dokument im Feld „Kontor“ den Link ``<kontor>/paperless/<id>``; hängt es an keiner
  Buchung mehr, verschwindet nur dieser Eintrag. Kontor löscht in Paperless nie ein Dokument.
- Lehnt Paperless ab oder ist es nicht erreichbar, bleibt der Inhalt in Kontor.
"""

from __future__ import annotations

import io
import json
import sqlite3
import zipfile

import pytest

from kontor import db, paperless
from kontor.plugins.paperless import MockPaperless, PaperlessFehler

PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
MAIL = (b"From: shop@example.invalid\r\nTo: erika@example.invalid\r\nSubject: Rechnung 4711\r\n"
        b"Date: Tue, 05 Mar 2024 10:15:00 +0100\r\n\r\nHallo Erika\r\n")
TOKEN = "geheimes-test-token"
EINSTELLUNG = {"url": "http://paperless.example.invalid:8000/", "token": TOKEN,
               "kontor_url": "https://kontor.example.invalid/"}


def _ok(r, status=200):
    assert r.status_code == status, r.text
    return r.json() if r.content else None


@pytest.fixture
def c(mock_client):
    giro = _ok(mock_client.post("/api/konten", json={"name": "Giro", "art": "girokonto"}), 201)["id"]
    kat = _ok(mock_client.post("/api/konten", json={"name": "Haushalt", "art": "aufwand"}), 201)["id"]
    mock_client.buchungen = [_ok(mock_client.post("/api/buchungen", json={
        "datum": f"2026-12-0{i}", "verwendungszweck": f"Einkauf {i}",
        "splits": [{"konto_id": giro, "betrag": -1000 * i}, {"konto_id": kat, "betrag": 1000 * i}]}), 201)["id"]
        for i in (1, 2, 3)]
    return mock_client


@pytest.fixture
def p(c):
    _ok(c.put("/api/paperless", json=EINSTELLUNG))
    return c


def _mock(c) -> MockPaperless:
    return MockPaperless.fuer(c.app.state.config)


def _hoch(c, ids, daten=PDF, name="Rechnung.pdf"):
    return _ok(c.post("/api/dokumente", params={"buchung_id": ids}, files={"datei": (name, daten, "x/y")}), 201)


def _abgleich(c):
    return _ok(c.post("/api/paperless/abgleich"))


def _archiviert(c, ids, daten=PDF, name="Rechnung.pdf"):
    d = _hoch(c, ids, daten, name)
    _abgleich(c)
    return _ok(c.get(f"/api/dokumente/{d['id']}"))


def _inhalte(c) -> int:
    con = sqlite3.connect(c.app.state.config.aktive_datenbank)
    try:
        return con.execute("SELECT COUNT(*) FROM dokument WHERE sha256 IS NOT NULL").fetchone()[0]
    finally:
        con.close()


# ---------------------------------------------------------------------------------------------- Einrichtung


def test_einrichten_ohne_token_in_antworten(c):
    assert _ok(c.get("/api/paperless"))["eingerichtet"] is False
    r = c.put("/api/paperless", json=EINSTELLUNG)
    assert _ok(r)["eingerichtet"] is True and TOKEN not in r.text
    e = _ok(c.get("/api/paperless"))
    assert (e["url"], e["kontor_url"], e["feld"], e["token_gesetzt"]) == (
        "http://paperless.example.invalid:8000", "https://kontor.example.invalid", "Kontor", True)
    # Ändern ohne Token behält es
    _ok(c.put("/api/paperless", json={**EINSTELLUNG, "token": None, "feld": "Buchung"}))
    assert _ok(c.get("/api/paperless"))["token_gesetzt"] is True
    assert _ok(c.post("/api/paperless/pruefen"))["ok"] is True
    assert c.delete("/api/paperless").status_code == 204
    assert _ok(c.get("/api/paperless"))["eingerichtet"] is False


@pytest.mark.parametrize("feld,wert", [("url", "ftp://x"), ("url", "http://nutzer:wort@x"), ("url", ""),
                                       ("kontor_url", "kontor"), ("url", "http://x/?a=b")])
def test_einrichten_ungueltig(c, feld, wert):
    r = c.put("/api/paperless", json={**EINSTELLUNG, feld: wert})
    assert r.status_code == 422 and TOKEN not in r.text


def test_ohne_token_oder_kontor_adresse_nicht_einrichtbar(c):
    assert c.put("/api/paperless", json={**EINSTELLUNG, "token": None}).status_code == 422
    assert c.put("/api/paperless", json={**EINSTELLUNG, "kontor_url": None}).status_code == 422


def test_ohne_einrichtung_bleibt_der_ausgang(c):
    d = _hoch(c, c.buchungen[:1])
    assert "paperless_id" not in d
    r = c.post("/api/paperless/abgleich")
    assert r.status_code == 409 and r.json()["fehler"]["code"] == "paperless_nicht_eingerichtet"
    assert c.get(f"/api/dokumente/{d['id']}/inhalt").content == PDF


# ---------------------------------------------------------------------------------------------- Übertragung


def test_anhang_wird_verweis(p):
    b1, b2, _ = p.buchungen
    d = _archiviert(p, [b1, b2])
    assert d["paperless_id"] >= 1 and d["sha256"] is None and d["buchung_ids"] == [b1, b2]
    assert _inhalte(p) == 0
    beleg = _ok(p.get(f"/api/buchungen/{b1}"))["belege"][0]
    assert beleg["paperless_id"] == d["paperless_id"] and beleg["dateiname"] == "Rechnung.pdf"
    i = p.get(f"/api/dokumente/{d['id']}/inhalt")
    assert i.content == PDF and i.headers["content-type"] == "application/pdf"
    r = p.get(f"/api/dokumente/{d['id']}/paperless", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == f"http://paperless.example.invalid:8000/documents/{d['paperless_id']}/details"
    a = _ok(p.get("/api/aenderungen?limit=1"))["eintraege"][0]
    assert (a["quelle"], a["aktion"]) == ("paperless", "dokument_archivieren")
    stand = _ok(p.get("/api/paperless"))["stand"]
    assert (stand["ausstehend"], stand["verweise"], stand["fehler"], stand["abgelehnt"]) == (0, 1, None, [])


def test_mail_bleibt_lesbar(p):
    d = _archiviert(p, p.buchungen[:1], MAIL, "Rechnung.eml")
    assert d["paperless_id"] and _ok(p.get(f"/api/dokumente/{d['id']}/mail"))["betreff"] == "Rechnung 4711"


def test_gleiche_datei_wird_ein_verweis(p):
    b1, b2, _ = p.buchungen
    d1, d2 = _hoch(p, [b1]), _hoch(p, [b2])
    _abgleich(p)
    assert _ok(p.get(f"/api/dokumente/{d1['id']}"))["buchung_ids"] == [b1, b2]
    assert p.get(f"/api/dokumente/{d2['id']}").status_code == 404
    assert len(_mock(p).suchen("", 1)["treffer"]) == 1


def test_abgelehnt_bleibt_in_kontor(p):
    _mock(p).schalten("mails", False)
    d = _hoch(p, p.buchungen[:1], MAIL, "Rechnung.eml")
    gut = _hoch(p, p.buchungen[1:2])
    stand = _abgleich(p)["stand"]
    assert stand["ausstehend"] == 1
    assert [(x["dokument_id"], x["code"]) for x in stand["abgelehnt"]] == [(d["id"], "paperless_typ")]
    assert "paperless_id" not in _ok(p.get(f"/api/dokumente/{d['id']}"))
    assert p.get(f"/api/dokumente/{d['id']}/inhalt").content == MAIL
    assert _ok(p.get(f"/api/dokumente/{gut['id']}"))["paperless_id"]
    # Nach der Umstellung in Paperless genügt „Jetzt übertragen“
    _mock(p).schalten("mails", True)
    assert _abgleich(p)["stand"]["ausstehend"] == 0


def test_abweichende_pruefsumme_verwirft_nichts(p, monkeypatch):
    monkeypatch.setattr(MockPaperless, "pruefsummen", lambda self, pid: {"0" * 64})
    d = _hoch(p, p.buchungen[:1])
    assert [x["code"] for x in _abgleich(p)["stand"]["abgelehnt"]] == ["paperless_abweichend"]
    assert p.get(f"/api/dokumente/{d['id']}/inhalt").content == PDF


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


def test_fehler_nennt_nummer_und_adresse(p, monkeypatch):
    """D-368: Wer ein Dokument gerade nicht öffnen kann, soll es in Paperless selbst finden."""
    def aus(self, *a, **k):
        raise PaperlessFehler("paperless_nicht_erreichbar")
    monkeypatch.setattr(MockPaperless, "inhalt", aus)
    for daten, name, pfad in ((PDF, "Rechnung.pdf", "inhalt"), (MAIL, "Mail.eml", "mail")):
        d = _archiviert(p, p.buchungen[:1], daten, name)
        pid = d["paperless_id"]
        f = p.get(f"/api/dokumente/{d['id']}/{pfad}").json()["fehler"]
        assert f["code"] == "paperless_nicht_erreichbar"
        ziel = p.get(f"/api/dokumente/{d['id']}/paperless", follow_redirects=False).headers["location"]
        assert f["details"] == {"paperless_id": pid, "adresse": ziel} and ziel.endswith(f"/documents/{pid}/details")
    # Ohne Verbindung gibt es keine Adresse, die Nummer schon
    assert p.delete("/api/paperless").status_code == 204
    f = p.get(f"/api/dokumente/{d['id']}/mail").json()["fehler"]
    assert (f["code"], f["details"]) == ("paperless_nicht_eingerichtet", {"paperless_id": pid, "adresse": None})


# ---------------------------------------------------------------------------------------------- Verweise und Rückweg


def test_vorhandenes_dokument_verknuepfen(p):
    pid = _mock(p).anlegen("Stromrechnung", PDF, "strom.pdf", korrespondent="Stadtwerke")
    b1, b2, _ = p.buchungen
    t = _ok(p.get("/api/paperless/dokumente", params={"suche": "strom"}))["treffer"]
    assert [(x["paperless_id"], x["titel"], x["korrespondent"]) for x in t] == [(pid, "Stromrechnung", "Stadtwerke")]
    assert _ok(p.get("/api/paperless/dokumente", params={"suche": "gibtsnicht"}))["treffer"] == []
    d = _ok(p.post("/api/dokumente/aus-paperless", json={"paperless_id": pid, "buchung_ids": [b1]}), 201)
    assert (d["paperless_id"], d["quelle"], d["dateiname"], d["groesse"]) == (pid, "paperless", "Stromrechnung", len(PDF))
    # dasselbe Dokument an einer zweiten Buchung ist derselbe Verweis
    e = _ok(p.post("/api/dokumente/aus-paperless", json={"paperless_id": pid, "buchung_ids": [b2]}), 201)
    assert e["id"] == d["id"] and e["buchung_ids"] == [b1, b2]
    assert p.post("/api/dokumente/aus-paperless", json={"paperless_id": 999, "buchung_ids": [b1]}).status_code == 404


def test_link_zur_buchung_in_paperless(p):
    b1, b2, _ = p.buchungen
    m = _mock(p)
    pid = m.anlegen("Vertrag", PDF, "vertrag.pdf", felder={"Aktenzeichen": "A-1"})
    d = _ok(p.post("/api/dokumente/aus-paperless", json={"paperless_id": pid, "buchung_ids": [b1, b2]}), 201)
    _abgleich(p)
    link = f"https://kontor.example.invalid/paperless/{pid}"
    assert m.felder(pid) == {"Aktenzeichen": "A-1", "Kontor": link}
    ziel = _ok(p.get(f"/api/paperless/dokumente/{pid}"))
    assert ziel == {"paperless_id": pid, "dokument_id": d["id"], "dateiname": "Vertrag", "buchung_ids": [b1, b2]}
    assert p.get(f"/paperless/{pid}").status_code == 200
    # Von beiden Buchungen gelöst: nur der Link geht, Dokument und übrige Felder bleiben
    for b in (b1, b2):
        _ok(p.delete(f"/api/dokumente/{d['id']}/buchungen/{b}"))
    _abgleich(p)
    assert m.felder(pid) == {"Aktenzeichen": "A-1"} and m.pruefsummen(pid)
    assert p.get(f"/api/paperless/dokumente/{pid}").status_code == 404


def test_geaenderte_kontor_adresse_erneuert_links(p):
    d = _archiviert(p, p.buchungen[:1])
    _ok(p.put("/api/paperless", json={**EINSTELLUNG, "token": None, "kontor_url": "https://neu.example.invalid"}))
    _abgleich(p)
    assert _mock(p).felder(d["paperless_id"])["Kontor"] == f"https://neu.example.invalid/paperless/{d['paperless_id']}"


# ---------------------------------------------------------------------------------------------- Rückgängig, Sicherung


def _letzte_zurueck(c):
    a = _ok(c.get("/api/aenderungen?limit=1"))["eintraege"][0]
    _ok(c.post(f"/api/aenderungen/{a['id']}/rueckgaengig"))


def test_rueckgaengig(p):
    b1 = p.buchungen[0]
    d = _archiviert(p, [b1])
    _letzte_zurueck(p)      # Übertragung zurück: wieder im Ausgang, Inhalt noch da
    assert "paperless_id" not in _ok(p.get(f"/api/dokumente/{d['id']}"))
    assert p.get(f"/api/dokumente/{d['id']}/inhalt").content == PDF
    _abgleich(p)            # findet dasselbe Dokument in Paperless wieder
    assert _ok(p.get(f"/api/dokumente/{d['id']}"))["paperless_id"] == d["paperless_id"]
    _ok(p.delete(f"/api/dokumente/{d['id']}/buchungen/{b1}"))
    _letzte_zurueck(p)      # Lösen zurück: Verweis samt Buchung wieder da
    assert _ok(p.get(f"/api/buchungen/{b1}"))["belege"][0]["paperless_id"] == d["paperless_id"]


def test_sicherung_enthaelt_nur_verweise(p, tmp_path):
    d = _archiviert(p, p.buchungen[:1])
    zipdatei = p.get("/api/sicherung").content
    with zipfile.ZipFile(io.BytesIO(zipdatei)) as z:
        (tmp_path / "s.sqlite").write_bytes(z.read("kontor.sqlite"))
        assert json.loads(z.read("manifest.json"))["schemaversion"] >= 14
        assert TOKEN.encode() not in z.read("kontor.sqlite")
    con = sqlite3.connect(tmp_path / "s.sqlite")
    assert con.execute("SELECT COUNT(*) FROM dokument_inhalt").fetchone()[0] == 0
    assert con.execute("SELECT dokument_id, paperless_id FROM dokument_paperless").fetchall() == [
        (d["id"], d["paperless_id"])]
    con.close()
    _ok(p.delete(f"/api/dokumente/{d['id']}/buchungen/{p.buchungen[0]}"))
    _ok(p.post("/api/sicherung/einspielen?bestaetigt=true", files={"datei": ("s.zip", zipdatei, "application/zip")}))
    assert _ok(p.get(f"/api/dokumente/{d['id']}")) == d


def test_bestand_frueherer_version_wird_uebernommen(tmp_path):
    """Schema 21 → 22: ``dokument`` verlangte einen Inhalt; Verknüpfungen und IDs bleiben."""
    pfad = tmp_path / "alt.sqlite3"
    db.schema_anlegen(pfad)
    con = sqlite3.connect(pfad)
    con.executescript("""
        PRAGMA foreign_keys = OFF;
        DROP TABLE dokument_paperless; DROP TABLE dokument;
        CREATE TABLE dokument (id INTEGER PRIMARY KEY AUTOINCREMENT, dateiname TEXT NOT NULL, mime_typ TEXT NOT NULL,
          groesse INTEGER NOT NULL CHECK (groesse > 0), sha256 TEXT NOT NULL REFERENCES dokument_inhalt(sha256),
          quelle TEXT NOT NULL CHECK (quelle IN ('upload','kamera','mail')), erstellt_am TEXT NOT NULL);
        INSERT INTO buchung (id, datum, verwendungszweck, status) VALUES (1, '2026-12-01', 'x', 'bestaetigt');
        INSERT INTO dokument_inhalt (sha256, inhalt, verfahren) VALUES (printf('%064d', 1), x'25504446', '');
        INSERT INTO dokument VALUES (7, 'a.pdf', 'application/pdf', 4, printf('%064d', 1), 'upload', '2026-12-01T00:00:00Z');
        INSERT INTO dokument_buchung VALUES (7, 1);
    """)
    con.commit()
    con.close()
    db.schema_anlegen(pfad)
    con = db.verbinde(pfad)
    assert [tuple(r) for r in con.execute("SELECT dokument_id, buchung_id FROM dokument_buchung")] == [(7, 1)]
    con.execute("UPDATE dokument SET sha256 = NULL, quelle = 'paperless' WHERE id = 7")
    assert con.execute("INSERT INTO dokument (dateiname, mime_typ, groesse, quelle, erstellt_am) VALUES"
                       " ('b', 'text/plain', 1, 'paperless', '2026-12-01T00:00:00Z')").lastrowid == 8
    con.close()


def test_testinstanz_kennt_die_einrichtung_nicht():
    from kontor import testinstanz
    assert any(m.startswith(paperless.META) for m in testinstanz._META_ENTFERNEN)


# ---------------------------------------------------------------------------------------------- Enge Verbindung (D-368)


def _links(c):
    return _abgleich(c)["stand"]["links"]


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


def test_abgleich_stellt_in_paperless_geloeschte_links_wieder_her(p):
    d = _archiviert(p, p.buchungen[:1])
    m = _mock(p)
    m.link_setzen(d["paperless_id"], "Kontor", None)
    assert m.felder(d["paperless_id"]) == {}
    assert _links(p)["gesetzt"] == 1 and "Kontor" in m.felder(d["paperless_id"])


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


BASIS = "http://paperless.example.invalid:8000/documents"


@pytest.mark.parametrize("eingabe", ["{basis}/{pid}/details", "https://anders.example.invalid/x/documents/{pid}", "{pid}", "#{pid}"])
def test_suche_versteht_link_und_nummer(p, eingabe):
    """In Paperless gefunden, Adresse kopiert, hier eingefügt: genau dieses Dokument steht oben."""
    m = _mock(p)
    m.anlegen("Anderes", PDF, "a.pdf")
    pid = m.anlegen("Kaufvertrag", PDF + b"x", "v.pdf")
    r = _ok(p.get("/api/paperless/dokumente", params={"suche": eingabe.format(basis=BASIS, pid=pid)}))
    assert [t["paperless_id"] for t in r["treffer"]] == [pid] and r["gesamt"] == 1


def test_nummer_ohne_dokument_sucht_als_text(p):
    pid = _mock(p).anlegen("Rechnung 4711", PDF, "a.pdf")
    r = _ok(p.get("/api/paperless/dokumente", params={"suche": "4711"}))
    assert [t["paperless_id"] for t in r["treffer"]] == [pid]
    assert _ok(p.get("/api/paperless/dokumente", params={"suche": f"{BASIS}/999/details"})) ["treffer"] == []


def test_treffer_mit_adresse_und_verknuepfung(p):
    pid = _mock(p).anlegen("Strom", PDF, "a.pdf")
    frage = {"suche": "strom & gas"}
    assert _ok(p.get("/api/paperless/dokumente", params=frage))["adresse"] == f"{BASIS}?query=strom%20%26%20gas"
    r = _ok(p.get("/api/paperless/dokumente"))
    assert r["adresse"] == BASIS
    assert (r["treffer"][0]["adresse"], r["treffer"][0]["buchungen"]) == (f"{BASIS}/{pid}/details", 0)
    _ok(p.post("/api/dokumente/aus-paperless", json={"paperless_id": pid, "buchung_ids": p.buchungen[:2]}), 201)
    assert _ok(p.get("/api/paperless/dokumente"))["treffer"][0]["buchungen"] == 2


def test_vorschlaege_zur_buchung(p):
    """Betrag schlägt Name, beides zusammen steht oben; bei Gleichstand das Dokument, das zeitlich näher liegt."""
    m = _mock(p)
    giro, kat = (next(k["id"] for k in _ok(p.get("/api/konten")) if k["name"] == n) for n in ("Giro", "Haushalt"))
    e = _ok(p.post("/api/empfaenger", json={"name": "Stadtwerke Musterstadt GmbH"}), 201)["id"]
    b = _ok(p.post("/api/buchungen", json={"datum": "2026-12-10", "empfaenger_id": e, "verwendungszweck": "Abschlag",
            "splits": [{"konto_id": giro, "betrag": -123_456}, {"konto_id": kat, "betrag": 123_456}]}), 201)["id"]
    name_nah = m.anlegen("Stadtwerke Info", PDF, "a.pdf", datum="2026-12-01")
    name_fern = m.anlegen("Stadtwerke Vertrag", PDF, "b.pdf", datum="2024-01-01")
    betrag = m.anlegen("Rechnung über 1.234,56 EUR", PDF, "c.pdf", datum="2026-11-20")
    beides = m.anlegen("Stadtwerke Rechnung 1234,56", PDF, "d.pdf", datum="2026-11-01")
    m.anlegen("Ganz anderes", PDF, "e.pdf", datum="2026-12-10")
    r = _ok(p.get("/api/paperless/vorschlaege", params={"buchung_id": b}))["treffer"]
    assert [(t["paperless_id"], t["gruende"]) for t in r] == [
        (beides, ["betrag", "empfaenger"]), (betrag, ["betrag"]), (name_nah, ["empfaenger"])]
    assert name_fern not in [t["paperless_id"] for t in r]
    # Was schon an der Buchung hängt, wird nicht noch einmal vorgeschlagen
    _ok(p.post("/api/dokumente/aus-paperless", json={"paperless_id": beides, "buchung_ids": [b]}), 201)
    assert beides not in [t["paperless_id"] for t in _ok(p.get("/api/paperless/vorschlaege", params={"buchung_id": b}))["treffer"]]
    assert p.get("/api/paperless/vorschlaege", params={"buchung_id": 99999}).status_code == 404
    assert p.get("/api/paperless/vorschlaege").status_code == 422


def test_vorschaubild(p):
    pid = _mock(p).anlegen("Strom", PDF, "a.pdf")
    r = p.get(f"/api/paperless/dokumente/{pid}/bild")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/")
    assert p.get("/api/paperless/dokumente/999/bild").status_code == 404
