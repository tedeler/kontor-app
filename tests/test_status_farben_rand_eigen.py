"""Randfälle aus `tests/core/test_status_farben.py` (dort zu viele für das Zeitbudget; Erwartungen unverändert)."""

# ruff: noqa: F811
from __future__ import annotations

from .core.test_status_farben import _status, buch  # noqa: F401 (Fixtures)


def test_zuordnung_auf_bestandskonto(buch):
    """Auch die Umbuchung (Ziel ist ein Bestandskonto) ist eine Zuordnung von Hand."""
    client, k, neu = buch
    bid = neu()
    assert client.put(f"/api/buchungen/{bid}/kategorie", json={"kategorie_id": k["spar"]}).status_code == 200
    assert _status(client, bid) == "bestaetigt"


def test_splits_von_hand(buch):
    client, k, neu = buch
    bid = neu()
    r = client.put(f"/api/buchungen/{bid}/splits", json={"splits": [
        {"konto_id": k["giro"], "betrag": -1250}, {"konto_id": k["lm"], "betrag": 1000},
        {"konto_id": k["cafe"], "betrag": 250}]})
    assert r.status_code == 200, r.text
    assert _status(client, bid) == "bestaetigt"


def test_vorschlaege_mehrfach_annehmen(buch):
    client, k, neu = buch
    a, b = neu(), neu()
    assert client.post("/api/regeln", json={"name": "Alles", "kategorie_id": k["lm"],
                                            "ausdruck": "betrag > 0"}).status_code == 201
    assert client.post("/api/regeln/anwenden", json={"buchung_ids": [a, b],
                                                     "nur_unkategorisiert": False}).status_code == 200
    r = client.post("/api/buchungen/mehrfach/vorschlag", json={"buchung_ids": [a, b], "aktion": "annehmen"})
    assert r.status_code == 200, r.text
    assert (_status(client, a), _status(client, b)) == ("bestaetigt", "bestaetigt")


def test_bestaetigen_mit_vorschlag_nimmt_ihn(buch):
    """Bestätigen einer Buchung mit offenem Vorschlag übernimmt dessen Kategorie."""
    client, k, neu = buch
    a = neu()
    assert client.post("/api/regeln", json={"name": "Alles", "kategorie_id": k["lm"],
                                            "ausdruck": "betrag > 0"}).status_code == 201
    assert client.post("/api/regeln/anwenden", json={"buchung_ids": [a],
                                                     "nur_unkategorisiert": False}).status_code == 200
    assert client.post("/api/buchungen/mehrfach/aendern",
                       json={"buchung_ids": [a], "status": "bestaetigt"}).status_code == 200
    z = client.get(f"/api/buchungen/{a}").json()
    assert z["status"] == "bestaetigt" and z["vorschlag"] is None and z["kategorie_id"] == k["lm"]


def test_vorlaeufig_laesst_sich_bestaetigen(buch):
    """Der Übergang vorläufig → bestätigt ist zulässig; zurück nach importiert nicht."""
    client, k, neu = buch
    a, b = neu("vorlaeufig"), neu("vorlaeufig")
    r = client.patch(f"/api/buchungen/{a}", json={"status": "bestaetigt"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "bestaetigt"
    r = client.patch(f"/api/buchungen/{b}", json={"status": "importiert"})
    assert r.status_code == 409 and r.json()["fehler"]["code"] == "status_uebergang_unzulaessig"


def test_altbestand_wird_einmalig_umgestellt(buch, config):
    """Datenbank aus einer früheren Fassung: importierte Buchungen mit Zuordnung (auch mit offenem Vorschlag) werden
    beim Öffnen vorläufig, bestätigte nicht; ein zweites Öffnen ändert nichts mehr."""
    from kontor import db

    client, k, neu = buch
    zugeordnet, mit_vorschlag, bestaetigt = neu(), neu(), neu("bestaetigt")
    assert client.post("/api/regeln", json={"name": "Alles", "kategorie_id": k["lm"],
                                            "ausdruck": "betrag > 0"}).status_code == 201
    assert client.post("/api/regeln/anwenden", json={"buchung_ids": [mit_vorschlag],
                                                     "nur_unkategorisiert": False}).status_code == 200
    con = db.verbinde(config.datenbank)
    con.execute("DELETE FROM meta WHERE schluessel = 'status_farben'")
    con.execute("UPDATE buchung SET status = 'importiert' WHERE id = ?", (mit_vorschlag,))   # Stand vor D-261
    con.close()

    db.schema_anlegen(config.datenbank)
    assert [_status(client, x) for x in (zugeordnet, mit_vorschlag, bestaetigt)] == [
        "vorlaeufig", "vorlaeufig", "bestaetigt"]

    spaeter = neu()
    db.schema_anlegen(config.datenbank)
    assert _status(client, spaeter) == "importiert"


def test_bestaetigungs_tags_heissen_name_bestaetigt(buch, config):
    """D-262: Das Tag der Bestätigung heißt „<Name>-Bestätigt“. Vorhandene „B-<Name>“ werden beim Start umbenannt
    und behalten ihre Buchungen; gibt es das neue Tag schon, wandern die Zuordnungen dorthin."""
    from kontor import pflege

    client, k, neu = buch
    alt = client.post("/api/tags", json={"name": "B-Theo"}).json()["id"]
    alt2 = client.post("/api/tags", json={"name": "B-Tara"}).json()["id"]
    schon = client.post("/api/tags", json={"name": "Tara-Bestätigt"}).json()["id"]
    frei = client.post("/api/tags", json={"name": "Urlaub"}).json()["id"]
    a, b = neu("bestaetigt"), neu("bestaetigt")
    assert client.post("/api/buchungen/mehrfach/tags", json={
        "buchung_ids": [a], "hinzufuegen": [alt, alt2, frei], "entfernen": []}).status_code == 200
    assert client.post("/api/buchungen/mehrfach/tags", json={
        "buchung_ids": [b], "hinzufuegen": [schon], "entfernen": []}).status_code == 200

    pflege.altbestand_umwandeln(config.datenbank, ("Theo", "Tara"))

    assert sorted(t["name"] for t in client.get("/api/tags").json()) == ["Tara-Bestätigt", "Theo-Bestätigt", "Urlaub"]
    tags = lambda x: sorted(t["name"] for t in client.get(f"/api/buchungen/{x}").json()["tags"])  # noqa: E731
    assert tags(a) == ["Tara-Bestätigt", "Theo-Bestätigt", "Urlaub"] and tags(b) == ["Tara-Bestätigt"]


def test_blosser_name_bleibt_beim_start_und_wird_nur_aus_alten_sicherungen_umbenannt(buch, config):
    """D-384: Die Namen kommen aus der Konfiguration. „<Name>“ kann ein gewöhnliches Tag sein."""
    from kontor import db, pflege

    client, _, _ = buch
    for name in ("Theo", "B-Mia"):
        client.post("/api/tags", json={"name": name})
    namen = lambda: sorted(t["name"] for t in client.get("/api/tags").json())  # noqa: E731
    pflege.altbestand_umwandeln(config.datenbank, ("Theo",))
    assert namen() == ["B-Mia", "Theo"]
    con = db.verbinde(config.datenbank)
    try:
        con.execute("BEGIN")
        pflege.personentags_umbenennen(con, ("Theo",), nur_namen=True)
        con.execute("COMMIT")
    finally:
        con.close()
    assert namen() == ["B-Mia", "Theo-Bestätigt"]


def test_position_einer_buchung_in_der_liste(buch):
    """D-271: ``position_id`` nennt die Stelle (ab 0) einer Buchung in der gefilterten, sortierten Liste – damit die
    Oberfläche nach einem Filterwechsel die Seite der gewählten Buchung laden kann. Ohne den Parameter fehlt das Feld."""
    client, k, neu = buch
    ids = []
    for tag, betrag in ((1, -100), (2, -200), (3, -300), (4, -400)):
        r = client.post("/api/buchungen", json={"datum": f"2024-03-{tag:02d}", "splits": [
            {"konto_id": k["giro"], "betrag": betrag}, {"konto_id": k["lm"], "betrag": -betrag}]})
        ids.append(r.json()["id"])

    def pos(bid, **p):
        r = client.get("/api/buchungen", params={"konto_id": k["giro"], "pro_seite": 1, "position_id": bid, **p})
        assert r.status_code == 200, r.text
        return r.json()["position"]

    assert [pos(i) for i in ids] == [0, 1, 2, 3]
    assert [pos(i, sortierung="-datum") for i in ids] == [3, 2, 1, 0]
    assert pos(ids[2], filter="betrag >= 3") == 0 and pos(ids[3], filter="betrag >= 3") == 1
    assert pos(ids[0], filter="betrag >= 3") is None          # nicht im Filter
    assert pos(999999) is None
    assert "position" not in client.get("/api/buchungen", params={"konto_id": k["giro"]}).json()
    assert client.get("/api/buchungen", params={"position_id": 0}).status_code == 422
