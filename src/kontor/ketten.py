"""Ketten zusammengehöriger Buchungen (Feature ``verkettung``, D-377).

Eine Kette ist nur eine Markierung: „diese Buchungen gehören zusammen“, etwa eine PayPal-Zahlung und ihr Einzug vom
Bankkonto. Eine Buchung gehört zu höchstens einer Kette (Tabelle ``buchung_kette``, Teil der Objektart ``buchung``), eine
Kette hat zwei bis ``HOECHSTENS`` Buchungen. Splits, Status und Berichte berührt sie nicht; auch gesperrte Buchungen
lassen sich verketten.
"""

from __future__ import annotations

import json
import secrets
from collections.abc import Iterable

from . import buch
from .validierung import ApiFehler

HOECHSTENS = 50   # jede Buchung nennt alle Partner; mehr wäre weder übersichtlich noch klein


def je_buchung(con, ids: Iterable[int], konten: set[int] | None = None) -> dict[int, dict]:
    """Ketten der Buchungen unter ``ids``: ``id``, ``buchung_ids`` und mit ``konten`` der ``rest`` – die Summe der Kette auf
    diesen Konten, wenn mindestens zwei ihrer Buchungen sie berühren."""
    zeilen = con.execute(
        "SELECT kette_id, buchung_id FROM buchung_kette WHERE kette_id IN (SELECT kette_id FROM buchung_kette"
        " WHERE buchung_id IN (SELECT value FROM json_each(?))) ORDER BY buchung_id", (json.dumps(list(ids)),)).fetchall()
    ketten: dict[str, dict] = {}
    for r in zeilen:
        ketten.setdefault(r["kette_id"], {"id": r["kette_id"], "buchung_ids": []})["buchung_ids"].append(r["buchung_id"])
    if konten and ketten:
        betraege: dict[int, int] = {r["buchung_id"]: r["n"] for r in con.execute(
            "SELECT buchung_id, SUM(betrag) AS n FROM split WHERE buchung_id IN (SELECT value FROM json_each(?))"
            " AND +konto_id IN (SELECT value FROM json_each(?)) GROUP BY buchung_id",
            (json.dumps([r["buchung_id"] for r in zeilen]), json.dumps(sorted(konten))))}
        for k in ketten.values():
            hier = [betraege[i] for i in k["buchung_ids"] if i in betraege]
            if len(hier) > 1:
                k["rest"] = sum(hier)
    return {i: {**k, "buchung_ids": list(k["buchung_ids"])} for k in ketten.values() for i in k["buchung_ids"]}


def einfuegen(con, buchung_id: int, kette_id: str | None) -> None:
    """Rückgängig: Zugehörigkeit aus der Protokollform einer Buchung wieder eintragen."""
    if kette_id is not None:
        con.execute("INSERT INTO buchung_kette (buchung_id, kette_id) VALUES (?, ?)", (buchung_id, kette_id))


def verwaiste_entfernen(con) -> None:
    """Am Ende jeder Änderung: Eine einzelne Buchung (Partner gelöscht oder herausgelöst) ist keine Kette."""
    con.execute("DELETE FROM buchung_kette WHERE kette_id IN"
                " (SELECT kette_id FROM buchung_kette GROUP BY kette_id HAVING COUNT(*) < 2)")


def _stand(con, ids: Iterable[int]) -> dict[int, str]:
    return {r["buchung_id"]: r["kette_id"] for r in con.execute(
        "SELECT buchung_id, kette_id FROM buchung_kette WHERE buchung_id IN (SELECT value FROM json_each(?))",
        (json.dumps(list(ids)),))}


def _mitglieder(con, kette_id: str) -> list[int]:
    return [r["buchung_id"] for r in con.execute(
        "SELECT buchung_id FROM buchung_kette WHERE kette_id = ? ORDER BY buchung_id", (kette_id,))]


def _pruefen(con, ids: list[int]) -> None:
    fehlend = sorted(set(ids) - buch._vorhandene_buchungen(con, ids))
    if fehlend:
        raise ApiFehler(422, "referenz_unbekannt", "Unbekannte Buchungen.", {"buchung_ids": fehlend})


def verketten(con, ids: list[int]) -> dict:
    """Verbindet die Buchungen; Ketten, zu denen sie schon gehören, gehen in einer davon auf."""
    _pruefen(con, ids)
    alte = sorted(set(_stand(con, ids).values()))
    vorher = {i: k for k in alte for i in _mitglieder(con, k)}
    alle = sorted(set(ids) | set(vorher))
    if len(alle) > HOECHSTENS:
        raise ApiFehler(422, "kette_zu_gross", f"Eine Kette kann höchstens {HOECHSTENS} Buchungen verbinden.",
                        {"hoechstens": HOECHSTENS})
    ziel = alte[0] if alte else secrets.token_hex(8)   # nie wiederverwendet: Rückgängig vermischt keine Ketten
    neu = [i for i in alle if vorher.get(i) != ziel]
    con.executemany("INSERT INTO buchung_kette (buchung_id, kette_id) VALUES (?, ?)"
                    " ON CONFLICT(buchung_id) DO UPDATE SET kette_id = excluded.kette_id", [(i, ziel) for i in neu])
    return {"geaendert": neu, "anzahl": len(neu)}


def loesen(con, ids: list[int]) -> dict:
    """Nimmt die Buchungen aus ihren Ketten; eine allein übrige Buchung verliert ihre Kette mit."""
    _pruefen(con, ids)
    weg = _stand(con, ids)
    for k in set(weg.values()):
        rest = [i for i in _mitglieder(con, k) if i not in weg]
        if len(rest) == 1:
            weg[rest[0]] = k
    con.executemany("DELETE FROM buchung_kette WHERE buchung_id = ?", [(i,) for i in weg])
    return {"geaendert": sorted(weg), "anzahl": len(weg)}


def ergaenzen(con, gruppen: dict[int, set[int]]) -> None:
    """Automatisch (PayPal): verbindet je Gruppe alle Buchungen. Was schon zu verschiedenen Ketten gehört, hat jemand so
    geordnet und bleibt, ebenso eine Gruppe über der Höchstzahl."""
    fertig = _stand(con, {i for g in gruppen.values() for i in g})
    for g in gruppen.values():
        if all(i in fertig for i in g):
            continue
        ketten = set(_stand(con, g).values())
        alle = g | {i for k in ketten for i in _mitglieder(con, k)}
        if len(ketten) < 2 and len(alle) <= HOECHSTENS:
            verketten(con, sorted(g))


__all__ = ["HOECHSTENS", "einfuegen", "ergaenzen", "je_buchung", "loesen", "verketten", "verwaiste_entfernen"]
