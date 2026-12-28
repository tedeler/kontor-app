"""Erstattungen (Feature ``erstattungen``, D-359): Zusatzangaben erwarteter Eingänge.

Eine Erstattung ist eine erwartete Zahlung mit Richtung ``eingang`` (``erwartung.py``): der Arbeitgeber erstattet
Reisekosten, Bekannte zahlen ihren Anteil zurück. Dazu gehören freiwillig die **Auslagen** (Ausgaben, auf die sie sich
bezieht) und die **Kategorie**, die der Eingang bekommen soll. Beides steht in ``erwartung_erstattung`` (Teil der
Objektart ``erwartung``); ohne Angaben gibt es keine Zeile und kein Feld in den Formen.

Eine Ausgabe darf zu mehreren Erstattungen gehören (geteilte Rechnung). Verweise auf Buchungen und Kategorien haben
bewusst keinen Fremdschlüssel; Gelöschtes entfernt ``verwaiste_entfernen`` in derselben Änderung.
"""

from __future__ import annotations

import json

from . import buch
from .validierung import ApiFehler, Validierungsfehler, fehler_eintrag

UNTERKATEGORIE = "Erstattung"
FELDER = ("auslage_ids", "kategorie_id", "erstattung_unter")


def _form(r) -> dict:
    return {"auslage_ids": json.loads(r["auslage_ids"]), "kategorie_id": r["kategorie_id"]}


def je_erwartung(con, ids: list[int]) -> dict[int, dict]:
    aus = {}
    for teil in buch._stueckweise(sorted(set(ids))):
        for r in con.execute("SELECT * FROM erwartung_erstattung WHERE erwartung_id IN"
                             f" ({buch._platzhalter(len(teil))})", teil):
            aus[r["erwartung_id"]] = _form(r)
    return aus


def speichern(con, eid: int, auslage_ids: list[int], kategorie_id: int | None) -> None:
    """Angaben setzen; ohne Auslagen und Kategorie entfällt die Zeile."""
    con.execute("DELETE FROM erwartung_erstattung WHERE erwartung_id = ?", (eid,))
    if auslage_ids or kategorie_id is not None:
        con.execute("INSERT INTO erwartung_erstattung (erwartung_id, auslage_ids, kategorie_id) VALUES (?, ?, ?)",
                    (eid, json.dumps(sorted(auslage_ids)), kategorie_id))


def _kategorie(con, kid: int) -> dict:
    r = con.execute("SELECT id, art FROM konto WHERE id = ?", (buch.sichere_id(kid),)).fetchone()
    if r is None or r["art"] not in buch.KATEGORIEARTEN:
        raise ApiFehler(422, "kategorie_ungueltig", "Eine Kategorie (Ausgaben oder Einnahmen) erwartet.")
    return r


def _unterkategorie(con, unter: int) -> int:
    """Unterkategorie „Erstattung“ von ``unter``; fehlt sie, entsteht sie in derselben Änderung."""
    eltern = _kategorie(con, unter)
    for r in con.execute("SELECT id, name FROM konto WHERE eltern_id = ? ORDER BY id", (eltern["id"],)):
        if r["name"].strip().casefold() == UNTERKATEGORIE.casefold():
            return r["id"]
    return buch.konto_anlegen(con, {"name": UNTERKATEGORIE, "art": eltern["art"], "eltern_id": eltern["id"]})["id"]


def _auslagen_pruefen(con, ids: list[int], bank: dict[int, dict]) -> None:
    if not ids:
        return
    unbekannt = sorted(set(ids) - buch._vorhandene_buchungen(con, ids))
    if unbekannt:
        raise ApiFehler(422, "referenz_unbekannt", "Unbekannte Buchung.", {"buchung_ids": unbekannt})
    falsch = sorted(i for i in ids if i not in bank or bank[i]["betrag"] >= 0)
    if falsch:
        raise ApiFehler(422, "auslage_ungueltig", "Erstatten lassen sich nur Ausgaben eines Bankkontos.",
                        {"buchung_ids": falsch})


def uebernehmen(con, eid: int, richtung: str, d: dict, bankbuchungen) -> None:
    """Angaben aus einer Anfrage (``FELDER``) prüfen und speichern; ohne solche Felder geschieht nichts."""
    if not any(f in d for f in FELDER):
        return
    if richtung != "eingang":
        raise ApiFehler(422, "erstattung_nur_eingang", "Auslagen und Kategorie gibt es nur bei erwarteten Eingängen.")
    if d.get("kategorie_id") is not None and d.get("erstattung_unter") is not None:
        raise Validierungsfehler([fehler_eintrag(["body", "erstattung_unter"],
                                                 "Entweder „kategorie_id“ oder „erstattung_unter“ angeben.")])
    alt = je_erwartung(con, [eid]).get(eid, {"auslage_ids": [], "kategorie_id": None})
    auslagen, kategorie = alt["auslage_ids"], alt["kategorie_id"]
    if "auslage_ids" in d:
        auslagen = d["auslage_ids"]
        _auslagen_pruefen(con, auslagen, bankbuchungen(con, auslagen))
    if d.get("erstattung_unter") is not None:
        kategorie = _unterkategorie(con, d["erstattung_unter"])
    elif "kategorie_id" in d:
        kategorie = d["kategorie_id"]
        if kategorie is not None:
            _kategorie(con, kategorie)
    speichern(con, eid, auslagen, kategorie)


def kategorisieren(con, eid: int, buchung_id: int) -> None:
    """Der zugeordnete Eingang bekommt die Kategorie der Erstattung – nur, solange seine bisherige fehlt oder ein
    Vorschlag ist. Was der Anwender selbst gewählt hat, bleibt; gesplittete und gesperrte Buchungen auch."""
    kat = je_erwartung(con, [eid]).get(eid, {}).get("kategorie_id")
    if kat is None:
        return
    b = buch.buchung_lesen(con, buchung_id)
    if buch.ist_gesperrt(b) or len(b["splits"]) != 2:
        return
    zeilen = con.execute("SELECT s.id, k.art, k.extern_id FROM split s JOIN konto k ON k.id = s.konto_id"
                         " WHERE s.buchung_id = ?", (buchung_id,)).fetchall()
    gegen = [z for z in zeilen if z["art"] not in buch.BESTAND]
    if len(gegen) != 1 or not (b["vorschlag"] or gegen[0]["extern_id"] == buch.UNKATEGORISIERT):
        return
    con.execute("UPDATE split SET konto_id = ? WHERE id = ?", (kat, gegen[0]["id"]))
    buch.vorschlag_entfernen(con, [buchung_id])
    buch.automatisch_zugeordnet(con, [buchung_id])


def kategorie_ersetzen(con, alt: int, neu: int) -> None:
    """Kategorie zusammengeführt oder mit Umleiten gelöscht: Verweise ziehen mit um."""
    con.execute("UPDATE erwartung_erstattung SET kategorie_id = ? WHERE kategorie_id = ?", (neu, alt))


def verwaiste_entfernen(con) -> None:
    """Am Ende jeder protokollierten Operation: gelöschte Ausgaben und Kategorien entfallen."""
    for r in con.execute("SELECT * FROM erwartung_erstattung").fetchall():
        alt = _form(r)
        da = buch._vorhandene_buchungen(con, alt["auslage_ids"]) if alt["auslage_ids"] else set()
        auslagen = [i for i in alt["auslage_ids"] if i in da]
        kat = alt["kategorie_id"]
        if kat is not None and con.execute("SELECT 1 FROM konto WHERE id = ?", (kat,)).fetchone() is None:
            kat = None
        if (auslagen, kat) != (alt["auslage_ids"], alt["kategorie_id"]):
            speichern(con, r["erwartung_id"], auslagen, kat)


def pruefe_inhalt(zeilen: list[tuple], erwartungen: list[tuple]) -> bool:
    """Sicherung: Werte der Tabelle ``erwartung_erstattung`` plausibel?"""
    ids = {r[0] for r in erwartungen}
    for eid, auslagen, kategorie in zeilen:
        try:
            liste = json.loads(auslagen)
        except ValueError:
            return False
        if eid not in ids or not isinstance(liste, list) or not all(type(i) is int for i in liste):
            return False
        if kategorie is not None and type(kategorie) is not int:
            return False
    return True
