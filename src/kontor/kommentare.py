"""Kommentare an Buchungen (Feature ``kommentare``, D-354).

Eine Buchung trägt beliebig viele Kommentare (Tabelle ``buchung_kommentar``, Teil der Objektart ``buchung``). Jeder
Kommentar hat eine Person (leer, wenn keine Personen konfiguriert sind), den Text und Zeitpunkte. Kommentare sind
keine Buchungsdaten: auch gesperrte Buchungen dürfen kommentiert werden.
"""

from __future__ import annotations

from collections import defaultdict

from . import buch
from .validierung import ApiFehler


def kommentar_dict(r) -> dict:
    return {"id": r["id"], "buchung_id": r["buchung_id"], "person": r["person"], "text": r["text"],
            "erstellt_am": r["erstellt_am"], "geaendert_am": r["geaendert_am"]}


def je_buchung(con, ids: list[int]) -> dict[int, list[dict]]:
    """Kommentare der Buchungen unter ``ids``, je Buchung älteste zuerst."""
    aus: dict[int, list[dict]] = defaultdict(list)
    for teil in buch._stueckweise(sorted(set(ids))):
        for r in con.execute("SELECT * FROM buchung_kommentar WHERE buchung_id IN"
                             f" ({buch._platzhalter(len(teil))}) ORDER BY buchung_id, id", teil):
            aus[r["buchung_id"]].append(kommentar_dict(r))
    return aus


def einfuegen(con, buchung_id: int, kommentare: list[dict]) -> None:
    """Rückgängig: Kommentare aus der Protokollform einer Buchung wieder einfügen."""
    con.executemany("INSERT INTO buchung_kommentar (id, buchung_id, person, text, erstellt_am, geaendert_am)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    [(k["id"], buchung_id, k["person"], k["text"], k["erstellt_am"], k["geaendert_am"])
                     for k in kommentare])


def person_pruefen(personen: tuple[str, ...], person: str | None) -> str:
    """Mit konfigurierten Personen ist die Person Pflicht und eine davon; ohne Personen bleibt sie leer."""
    if personen:
        if person not in personen:
            raise ApiFehler(422, "person_ungueltig", "Bitte eine der eingerichteten Personen angeben.")
        return person
    if person:
        raise ApiFehler(422, "person_ungueltig", "Es sind keine Personen eingerichtet.")
    return ""


def _lesen(con, kid: int) -> dict:
    r = con.execute("SELECT * FROM buchung_kommentar WHERE id = ?", (buch.sichere_id(kid),)).fetchone()
    if r is None:
        raise buch.nicht_gefunden("Der Kommentar")
    return kommentar_dict(r)


def anlegen(con, buchung_id: int, text: str, person: str, jetzt: str) -> dict:
    if not buch._vorhandene_buchungen(con, [buchung_id]):
        raise buch.nicht_gefunden("Die Buchung")
    kid = con.execute("INSERT INTO buchung_kommentar (buchung_id, person, text, erstellt_am) VALUES (?, ?, ?, ?)",
                      (buchung_id, person, text, jetzt)).lastrowid
    return _lesen(con, kid)


def mehrfach(con, ids: list[int], text: str, person: str, jetzt: str) -> dict:
    fehlend = sorted(set(ids) - buch._vorhandene_buchungen(con, ids))
    if fehlend:
        raise ApiFehler(422, "referenz_unbekannt", "Unbekannte Buchungen.", {"buchung_ids": fehlend})
    neu = [con.execute("INSERT INTO buchung_kommentar (buchung_id, person, text, erstellt_am) VALUES (?, ?, ?, ?)",
                       (bid, person, text, jetzt)).lastrowid for bid in sorted(ids)]
    return {"kommentare": [_lesen(con, k) for k in neu], "anzahl": len(neu)}


def aendern(con, kid: int, text: str, jetzt: str) -> dict:
    alt = _lesen(con, kid)
    if alt["text"] != text:
        con.execute("UPDATE buchung_kommentar SET text = ?, geaendert_am = ? WHERE id = ?", (text, jetzt, alt["id"]))
    return _lesen(con, kid)


def loeschen(con, kid: int) -> None:
    alt = _lesen(con, kid)
    con.execute("DELETE FROM buchung_kommentar WHERE id = ?", (alt["id"],))
