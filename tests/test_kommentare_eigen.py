"""Eigene Tests zum Feature „kommentare“ (D-354), die nicht in die Core-Tests passen: ältere Sicherungen ohne
Kommentare, Kommentare in den Sicherungspunkten."""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import zipfile


def _welt(c):
    giro = c.post("/api/konten", json={"name": "Giro", "art": "girokonto"}).json()["id"]
    kat = c.post("/api/konten", json={"name": "Haushalt", "art": "aufwand"}).json()["id"]
    b = c.post("/api/buchungen", json={"datum": "2026-12-01", "splits": [{"konto_id": giro, "betrag": -500},
                                                                        {"konto_id": kat, "betrag": 500}]}).json()["id"]
    return b


def _als_version_12(datei: bytes, tmp_path) -> bytes:
    with zipfile.ZipFile(io.BytesIO(datei)) as z:
        m = json.loads(z.read("manifest.json"))
        db = z.read("kontor.sqlite")
    p = tmp_path / "alt.sqlite"
    p.write_bytes(db)
    con = sqlite3.connect(p)
    con.execute("DROP TABLE buchung_kommentar")
    con.execute("DROP TABLE buchung_kette")   # ab Schemaversion 16 (D-377)
    con.execute("DROP TABLE dokument_paperless")   # ab Schemaversion 14 (D-357)
    con.execute("DROP TABLE erwartung_erstattung")   # ab Schemaversion 15 (D-359)
    con.execute("DELETE FROM id_zaehler WHERE objekt = 'kommentar'")
    con.commit()
    con.execute("VACUUM")
    con.close()
    db = p.read_bytes()
    m["schemaversion"] = 12
    m["datenbank_sha256"] = hashlib.sha256(db).hexdigest()
    aus = io.BytesIO()
    with zipfile.ZipFile(aus, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(m))
        z.writestr("kontor.sqlite", db)
    return aus.getvalue()


def test_aeltere_sicherung_ohne_kommentare(client, tmp_path):
    c = client
    b = _welt(c)
    alt = _als_version_12(c.get("/api/sicherung").content, tmp_path)
    k = c.post(f"/api/buchungen/{b}/kommentare", json={"text": "kommt weg"}).json()
    r = c.post("/api/sicherung/einspielen", params={"bestaetigt": "true"}, files={"datei": ("s.zip", alt, "application/zip")})
    assert r.status_code == 200, r.text
    assert "kommentare" not in c.get(f"/api/buchungen/{b}").json()
    # die ID des entfernten Kommentars wird nicht neu vergeben
    neu = c.post(f"/api/buchungen/{b}/kommentare", json={"text": "neu"}).json()
    assert neu["id"] > k["id"]
