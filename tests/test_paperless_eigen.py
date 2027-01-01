"""Eigene Tests zum Feature „paperless“ (D-357): echter HTTP-Zugriff gegen eine Loopback-Attrappe, die sich wie
Paperless-ngx 2.14 (Schnittstelle bis 7, MD5, lehnt Dubletten ab) bzw. 3.x (Schnittstelle 9/10, SHA-256) verhält."""

from __future__ import annotations

import email
import email.policy
import hashlib
import http.server
import json
import re
import threading
import urllib.parse

import pytest
from fastapi.testclient import TestClient

from kontor import db
from kontor.app import create_app
from kontor.config import KontorConfig
from kontor.plugins.paperless import PaperlessFehler, PaperlessHttp, auftrag_deuten

PDF = b"%PDF-1.4\r\n--grenze\r\ntrailer\r\n%%EOF"
MAIL = b"From: a@example.invalid\r\nSubject: Test\r\nDate: Tue, 05 Mar 2024 10:15:00 +0100\r\n\r\nHallo\r\n"
TOKEN = "loopback-token"


class Attrappe:
    def __init__(self, neu: bool) -> None:
        self.neu = neu
        self.dokumente: dict[int, dict] = {}
        self.felder = [{"id": 4, "name": "Betrag", "data_type": "monetary"}]
        self.auftraege: dict[str, dict] = {}
        self.warten = 0          # so oft meldet ein Auftrag noch STARTED
        self.anfragen: list[tuple[str, str]] = []
        self.status: int | None = None
        self.gesperrt: set[int] = set()   # Dokumente, die dem Benutzer von Kontor nicht freigegeben sind
        self.ohne_tags = False
        attrappe = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _antwort(self, status, daten, typ="application/json"):
                roh = daten if isinstance(daten, bytes) else json.dumps(daten).encode()
                self.send_response(status)
                self.send_header("Content-Type", typ)
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def _alle(self):
                koerper = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                u = urllib.parse.urlsplit(self.path)
                attrappe.anfragen.append((self.command, u.path))
                if attrappe.status:
                    return self._antwort(attrappe.status, {"detail": f"geheim {TOKEN}"})
                if self.headers.get("Authorization") != f"Token {TOKEN}":
                    return self._antwort(401, {"detail": "Invalid token."})
                if "version=9" in self.headers["Accept"] and not attrappe.neu:
                    return self._antwort(406, {"detail": "Invalid version in \"Accept\" header."})
                return self._antwort(*attrappe.bearbeiten(self.command, u.path, dict(urllib.parse.parse_qsl(u.query)),
                                                          koerper, self.headers))
            do_GET = do_POST = do_PATCH = _alle

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def summe(self, roh):
        return (hashlib.sha256 if self.neu else hashlib.md5)(roh).hexdigest()

    def ablegen(self, roh, titel="Dok", typ="application/pdf"):
        pid = len(self.dokumente) + 1
        self.dokumente[pid] = {"id": pid, "title": titel, "roh": roh, "typ": typ, "custom_fields": [], "correspondent": 9,
                               "created": "2026-12-01"}
        return pid

    def bearbeiten(self, methode, pfad, q, koerper, koepfe):
        assert pfad.endswith("/"), pfad
        seite = lambda z: (200, {"count": len(z), "next": None, "results": z})   # noqa: E731
        if pfad == "/api/documents/post_document/":
            m = email.message_from_bytes(b"Content-Type: " + koepfe["Content-Type"].encode() + b"\r\n\r\n" + koerper,
                                         policy=email.policy.HTTP)
            teil = next(m.iter_parts())
            roh = koerper.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n--", 1)[0]
            assert teil.get_param("name", header="content-disposition") == "document"
            if roh.startswith(b"From:"):
                return 400, {"document": ["File type message/rfc822 not supported"]}
            da = [p for p, d in self.dokumente.items() if d["roh"] == roh]
            kennung = f"auftrag-{len(self.auftraege):08d}"
            if da:
                a = {"status": "FAILURE", "result": f"x: Not consuming x: It is a duplicate of Dok (#{da[0]}).", "related_document": str(da[0])}
            else:
                pid = self.ablegen(roh, "hochgeladen")
                a = {"status": "SUCCESS", "result": f"Success. New document id {pid} created", "related_document": str(pid)}
            self.auftraege[kennung] = {"task_id": kennung, **a}
            return 200, kennung
        if pfad == "/api/tasks/":
            a = self.auftraege[q["task_id"]]
            if self.warten:
                self.warten -= 1
                a = {**a, "status": "STARTED", "result": None, "related_document": None}
            return 200, [a]
        if pfad == "/api/custom_fields/":
            if methode == "POST":
                self.felder.append({"id": 11, **json.loads(koerper)})
                return 201, self.felder[-1]
            return seite(self.felder)
        if pfad == "/api/tags/":   # Tag 8 gehört einem anderen Benutzer und fehlt deshalb in der Liste
            return (403, {"detail": "no"}) if self.ohne_tags else seite([{"id": 7, "name": "Rechnung"}])
        if pfad == "/api/document_types/":
            return seite([{"id": 3, "name": "Beleg"}])
        if pfad == "/api/correspondents/":
            return seite([{"id": 9, "name": "Stadtwerke"}])
        if pfad == "/api/documents/":
            z = [d for d in self.dokumente.values() if d["id"] not in self.gesperrt]
            if "created__date__gte" in q:
                z = [d for d in z if q["created__date__gte"] <= d["created"] <= q["created__date__lte"]]
            if "checksum__iexact" in q:
                z = [d for d in z if self.summe(d["roh"]) == q["checksum__iexact"]]
            if "title_content" in q:
                z = [d for d in z if q["title_content"].lower() in d["title"].lower()]
            if "correspondent__name__icontains" in q:
                z = [d for d in z if q["correspondent__name__icontains"].lower() in "stadtwerke"]
            z = [d for d in z if q.get("created__date__gte", "") <= d["created"] <= q.get("created__date__lte", "9")]
            return seite([{k: d.get(k) for k in q["fields"].split(",")} for d in z])
        m = re.fullmatch(r"/api/documents/(\d+)/(?:(\w+)/)?", pfad)
        d = self.dokumente.get(int(m.group(1))) if m else None
        if d is None:
            return 404, {"detail": "No Document matches"}
        if d["id"] in self.gesperrt:   # wie Paperless 3.6: das Dokument selbst „gibt es nicht“, alles darunter ist verboten
            return (403, {"detail": "Insufficient permissions"}) if m.group(2) else (404, {"detail": "No Document matches"})
        if m.group(2) == "thumb":
            return 200, b"RIFFbild", "image/webp"
        if m.group(2) == "metadata":
            return 200, {"original_checksum": self.summe(d["roh"]), "original_size": len(d["roh"]), "original_mime_type": d["typ"]}
        if m.group(2) == "download":
            assert q == {"original": "true"}
            return 200, d["roh"], d["typ"]
        if m.group(2) == "preview":
            return 200, b"%PDF-vorschau", "application/pdf"
        if methode == "PATCH":
            d.update(json.loads(koerper))
        return 200, {k: v for k, v in d.items() if k != "roh"}


@pytest.fixture(params=[False, True], ids=["v2.14", "v3"])
def attrappe(request):
    a = Attrappe(request.param)
    yield a
    a.server.shutdown()


@pytest.fixture
def c(tmp_path, attrappe):
    k = TestClient(create_app(KontorConfig(datenbank=tmp_path / "k.sqlite3", planer_starten=False)))
    giro = k.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    kat = k.post("/api/konten", json={"name": "Haus", "art": "aufwand"}).json()["id"]
    k.b = [k.post("/api/buchungen", json={"datum": "2026-12-01", "verwendungszweck": "x", "splits": [
        {"konto_id": giro, "betrag": -100}, {"konto_id": kat, "betrag": 100}]}).json()["id"] for _ in range(2)]
    r = k.put("/api/paperless", json={"url": attrappe.url, "token": TOKEN, "kontor_url": "https://kontor.example.invalid"})
    assert r.status_code == 200, r.text
    return k


def _hoch(c, b, daten=PDF, name='Rechnung "März".pdf'):
    r = c.post("/api/dokumente", params={"buchung_id": b}, files={"datei": (name, daten, "x/y")})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _abgleich(c):
    r = c.post("/api/paperless/abgleich")
    assert r.status_code == 200, r.text
    return r.json()["stand"]


def test_uebertragen_mit_wartezeit_und_link(c, attrappe):
    attrappe.warten = 1
    d = _hoch(c, c.b[0])
    assert _abgleich(c)["ausstehend"] == 1 and "paperless_id" not in c.get(f"/api/dokumente/{d}").json()
    s = _abgleich(c)
    assert (s["ausstehend"], s["verweise"], s["fehler"]) == (0, 1, None)
    assert len(attrappe.auftraege) == 1, "nur einmal hochgeladen"
    pid = c.get(f"/api/dokumente/{d}").json()["paperless_id"]
    assert attrappe.dokumente[pid]["roh"] == PDF
    assert attrappe.dokumente[pid]["custom_fields"] == [
        {"field": 11, "value": f"https://kontor.example.invalid/paperless/{pid}"}]
    assert c.get(f"/api/dokumente/{d}/inhalt").content == PDF
    vorher = len(attrappe.anfragen)
    assert not c.app.state.paperless.steht_an() and len(attrappe.anfragen) == vorher


def test_vorhandene_datei_wird_nicht_erneut_hochgeladen(c, attrappe):
    pid = attrappe.ablegen(PDF)
    d = _hoch(c, c.b[0])
    _abgleich(c)
    assert c.get(f"/api/dokumente/{d}").json()["paperless_id"] == pid and not attrappe.auftraege


def test_andere_felder_bleiben_und_suche(c, attrappe):
    pid = attrappe.ablegen(b"II*\x00bild", "Stromrechnung", "image/tiff")
    fremd = {"field": 4, "value": "EUR12.50"}
    attrappe.dokumente[pid]["custom_fields"] = [fremd]
    t = c.get("/api/paperless/dokumente", params={"suche": "strom"}).json()
    assert t == {"gesamt": 1, "adresse": f"{attrappe.url}/documents?query=strom", "treffer": [
        {"paperless_id": pid, "titel": "Stromrechnung", "datum": "2026-12-01", "korrespondent": "Stadtwerke",
         "adresse": f"{attrappe.url}/documents/{pid}/details", "buchungen": 0}]}
    d = c.post("/api/dokumente/aus-paperless", json={"paperless_id": pid, "buchung_ids": [c.b[0]]}).json()
    assert (d["mime_typ"], d["dateiname"]) == ("image/tiff", "Stromrechnung")
    # Unbekannter Typ: eingebettet die Vorschau, beim Herunterladen das Original
    assert c.get(f"/api/dokumente/{d['id']}/inhalt").content == b"%PDF-vorschau"
    r = c.get(f"/api/dokumente/{d['id']}/inhalt?herunterladen=true")
    assert r.content == b"II*\x00bild" and r.headers["content-disposition"].startswith("attachment")
    _abgleich(c)
    assert fremd in attrappe.dokumente[pid]["custom_fields"] and len(attrappe.dokumente[pid]["custom_fields"]) == 2
    c.delete(f"/api/dokumente/{d['id']}/buchungen/{c.b[0]}")
    _abgleich(c)
    assert attrappe.dokumente[pid]["custom_fields"] == [fremd]


def test_mail_abgelehnt_und_fehler_ohne_geheimnis(c, attrappe, caplog):
    d = _hoch(c, c.b[0], MAIL, "x.eml")
    assert [x["code"] for x in _abgleich(c)["abgelehnt"]] == ["paperless_typ"]
    assert c.get(f"/api/dokumente/{d}/inhalt").content == MAIL
    for status, code in ((401, "paperless_anmeldung"), (403, "paperless_rechte"), (302, "paperless_adresse"),
                         (500, "paperless_antwort")):
        attrappe.status = status
        r = c.post("/api/paperless/pruefen")
        assert r.json()["fehler"]["code"] == code and TOKEN not in r.text
        assert _abgleich(c)["fehler"]["code"] == code
    attrappe.server.shutdown()
    attrappe.server.server_close()
    assert _abgleich(c)["fehler"]["code"] == "paperless_nicht_erreichbar"
    assert TOKEN not in caplog.text and TOKEN not in repr(PaperlessHttp(c.app.state.config, attrappe.url, TOKEN))
    con = db.verbinde(c.app.state.config.aktive_datenbank)
    assert TOKEN not in " ".join(r[0] for r in con.execute("SELECT wert FROM meta"))
    con.close()


def test_gespeichertes_token_nur_an_gespeicherte_adresse(c, attrappe):
    r = c.post("/api/paperless/pruefen", json={"url": "http://127.0.0.1:9", "token": None, "kontor_url": "https://k.example.invalid"})
    assert r.json()["fehler"]["code"] == "token_fehlt"
    assert c.post("/api/paperless/pruefen", json={"url": attrappe.url, "kontor_url": "https://k.example.invalid"}).json()["ok"]


def test_neue_adresse_braucht_neues_token(c):
    r = c.put("/api/paperless", json={"url": "http://127.0.0.1:9", "token": None, "kontor_url": "https://k.example.invalid"})
    assert r.status_code == 422


@pytest.mark.parametrize("auftrag,ergebnis", [
    ({"status": "started"}, ("laeuft", None)),
    ({"status": "success", "related_document_ids": [7], "result_data": {"document_id": 7}}, ("fertig", 7)),
    ({"status": "failure", "result_data": {"duplicate_of": 5}}, ("fertig", 5)),
    ({"status": "FAILURE", "result": "Not consuming: It is a duplicate of document #3", "duplicate_documents": [{"id": 3}]}, ("fertig", 3)),
])
def test_auftrag_deuten(auftrag, ergebnis):
    assert auftrag_deuten(auftrag) == ergebnis


@pytest.mark.parametrize("auftrag,code", [
    ({"status": "FAILURE", "result": "OCR failed"}, "paperless_verarbeitung"),
    ({"status": "FAILURE", "result": "It is a duplicate of A (#3). Note: existing document is in the trash.", "related_document": None},
     "paperless_papierkorb")])
def test_auftrag_fehler(auftrag, code):
    with pytest.raises(PaperlessFehler) as f:
        auftrag_deuten(auftrag)
    assert f.value.code == code


def test_inhalt_entfaellt_mit_dem_protokoll(c, attrappe):
    """Nach dem Kürzen des Protokolls liegt der Inhalt nur noch in Paperless; Rückgängig gibt es dann nicht mehr."""
    from kontor import protokoll
    _hoch(c, c.b[0])
    _abgleich(c)
    con = db.verbinde(c.app.state.config.aktive_datenbank)
    try:
        assert con.execute("SELECT COUNT(*) FROM dokument_inhalt").fetchone()[0] == 1
        assert protokoll.kuerzen(con, "9999-01-01T00:00:00Z", 10 ** 6) > 0
        assert con.execute("SELECT COUNT(*) FROM dokument_inhalt").fetchone()[0] == 0
    finally:
        con.close()


def test_rechte_nur_fuer_ein_dokument(c, attrappe):
    """403 an einem Dokument ist kein Fehler der Verbindung (D-368, so geschehen mit einem Arbeitsablauf in Paperless 3.6)."""
    d = _hoch(c, c.b[0])
    attrappe.gesperrt.add(1)   # der Arbeitsablauf entzieht das Recht beim Hinzufügen
    s = _abgleich(c)
    assert s["fehler"] is None and [x["code"] for x in s["abgelehnt"]] == ["paperless_rechte_dokument"]
    _hoch(c, c.b[1], PDF + b"zwei")
    s = _abgleich(c)
    assert (s["verweise"], s["links"]["gesetzt"], len(attrappe.dokumente)) == (1, 1, 2), "läuft weiter, nichts doppelt"
    attrappe.gesperrt.clear()
    s = _abgleich(c)
    assert (s["ausstehend"], s["links"]["gesetzt"], len(attrappe.dokumente)) == (0, 2, 2)
    pid = c.get(f"/api/dokumente/{d}").json()["paperless_id"]
    attrappe.gesperrt.add(pid)
    assert [(x["paperless_id"], x["code"]) for x in _abgleich(c)["links"]["fehler"]] == [(pid, "paperless_rechte_dokument")]
    r = c.get(f"/api/dokumente/{d}/inhalt")
    assert r.status_code == 502 and r.json()["fehler"]["details"]["paperless_id"] == pid


def test_vorschlag_und_bild_ueber_http(c, attrappe):
    pid = attrappe.ablegen(PDF, "Rechnung 1,00")
    attrappe.ablegen(PDF, "Rechnung 2,00")
    r = c.get("/api/paperless/vorschlaege", params={"buchung_id": c.b[0]}).json()["treffer"]
    assert [(t["paperless_id"], t["gruende"]) for t in r] == [(pid, ["betrag"])]
    b = c.get(f"/api/paperless/dokumente/{pid}/bild")
    assert (b.content, b.headers["content-type"]) == (b"RIFFbild", "image/webp")


def test_adresswechsel_fragt_feldliste_nur_einmal(c, attrappe):
    """Massenänderung: je Dokument lesen und schreiben, die Liste der Felder einmal je Lauf."""
    for i in range(2):
        _hoch(c, c.b[i], PDF + bytes([65 + i]))
    _abgleich(c)
    c.put("/api/paperless", json={"url": attrappe.url, "token": None, "kontor_url": "https://neu.example.invalid"})
    attrappe.anfragen.clear()
    assert _abgleich(c)["links"] == {"gesamt": 2, "gesetzt": 2, "fehler": []}
    # 2.14 lehnt die allererste Anfrage eines Laufs wegen der Versionsangabe ab und bekommt sie noch einmal
    assert [a for a in attrappe.anfragen if "custom_fields" in a[1]] == [("GET", "/api/custom_fields/")] * (1 if attrappe.neu else 2)
    assert {d["custom_fields"][0]["value"] for d in attrappe.dokumente.values()} == {
        f"https://neu.example.invalid/paperless/{i}" for i in (1, 2)}


def test_regelwerk_gegen_echte_schnittstelle(c, attrappe):
    """D-380: Namen zu Tags und Typ, Zeitraum, Korrespondent; ohne Recht auf Tags ein Fehler statt falscher Auswahl."""
    a, b = attrappe.ablegen(PDF, "Strom Mai"), attrappe.ablegen(PDF + b"2", "Strom Juni")
    attrappe.dokumente[a] |= {"tags": [7, 8], "document_type": 3, "content": "Summe 1,00 EUR", "original_file_name": "s.pdf"}
    attrappe.dokumente[b] |= {"tags": None, "content": "nichts"}
    regel = {"name": "Strom", "aktiv": True, "wenn": "True", "muster": None, "suche": "strom", "tage_vor": 5, "tage_nach": 0, "sonst": "keine",
             "dokumente": 'betrag_passt and "rechnung" in tags and typ == "Beleg" and korrespondent == "Stadtwerke" and dateiname.endswith(".pdf")'}
    assert c.put("/api/paperless/regelwerk", json={"regeln": [regel]}).status_code == 200
    frage = lambda: c.post("/api/paperless/zuordnung", json={"buchung_ids": c.b})   # noqa: E731
    z = frage().json()["buchungen"]
    assert [[(d["paperless_id"], d["tags"], d["typ"], d["gewaehlt"]) for d in x["dokumente"]] for x in z] == [
        [(a, ["#8", "Rechnung"], "Beleg", True), (b, [], None, False)]] * 2
    r = c.post("/api/paperless/zuordnen", json={"zuordnungen": [{"buchung_id": i, "paperless_ids": [a]} for i in c.b]})
    assert r.json() == {"buchungen": 2, "dokumente": 1, "entfernt": 0}
    attrappe.ohne_tags = True
    assert (frage().status_code, frage().json()["fehler"]["code"]) == (502, "paperless_rechte_namen")
