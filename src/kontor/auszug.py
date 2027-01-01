"""Gemeinsames der Auszüge, die Kontor auf Knopfdruck als CSV aus Paperless liest: PayPal (``paypal.py``, D-372) und
Verrechnungskonten (``kontoumsaetze.py``, D-381).

Der Stand eines Auszugs folgt immer aus den Kennungen im Buchbestand; ein Aufruf ist eine Änderung, der Probelauf derselbe Ablauf
mit Zurückrollen. Fehlertexte nennen nie Werte aus der Datei, nur Spalten und Zeilennummern.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from . import buch, protokoll
from .validierung import ApiFehler

ANFANGSSALDEN = "alf:anfangssalden"   # dasselbe technische Konto wie beim ALF-BanCo-Import


class AuszugFehler(Exception):
    """Die Datei ist kein lesbarer Auszug; der Text ist für die Oberfläche bestimmt."""


class _Probe(Exception):
    """Beendet einen Probelauf; die Transaktion wird zurückgerollt."""


def alle_lesen(dateien: list[dict], lesen: Callable[[bytes], Any], code: str) -> list:
    """Alle Dateien zerlegen, älteste zuerst. Ist eine nicht lesbar: 422 ``code``, bevor etwas geändert wird."""
    aus = []
    for d in dateien:
        try:
            if d["roh"] is None:
                raise AuszugFehler(d["fehler"])
            aus.append(lesen(d["roh"]))
        except AuszugFehler as f:
            raise ApiFehler(422, code, f"„{d['titel']}“: {f}", {"paperless_id": d["paperless_id"]}) from None
    return sorted(aus, key=lambda a: (a.von, a.bis))


def gebuchte(con, kennungen: Iterable[str]) -> dict[str, int]:
    """Kennung → Buchung, soweit vorhanden."""
    aus: dict[str, int] = {}
    for teil in buch._stueckweise(sorted(set(kennungen))):
        for r in con.execute(f"SELECT extern_id, buchung_id FROM buchung_extern WHERE extern_id IN ({buch._platzhalter(len(teil))})", teil):
            aus[r["extern_id"]] = r["buchung_id"]
    return aus


def stand(fehlen: int, alle: int) -> str:
    return "eingelesen" if not fehlen else "neu" if fehlen == alle else "teilweise"


def anfang_buchen(con, konto: int, datum: str, betrag: int, text: str, kennung: str) -> None:
    """Anfangsbestand gegen „Anfangssalden“; ein Bestand von 0 braucht keine Buchung."""
    if betrag:
        gegen = buch.technisches_konto(con, "Anfangssalden", ANFANGSSALDEN)
        buch.buchung_einfuegen(con, datum, None, text, "bestaetigt", [
            {"konto_id": konto, "betrag": betrag}, {"konto_id": gegen, "betrag": -betrag}], (), [kennung])


def ausfuehren(con, aktion: str, zeitpunkt: str, trocken: bool, arbeit: Callable[[], dict], listen: tuple[str, ...]) -> dict:
    """``arbeit`` in einer Änderung ausführen; ``trocken`` rollt sie zurück. Konten, die es danach nicht mehr gibt, verlieren in den
    Einträgen der ``listen`` ihre Nummer."""
    ergebnis: dict = {}
    k = None
    try:
        with protokoll.protokolliert(con, "import", aktion, zeitpunkt) as k:
            ergebnis = arbeit()
            if trocken:
                raise _Probe
    except _Probe:
        gibt_es = {r["id"] for r in con.execute("SELECT id FROM konto")}
        for z in (z for name in listen for z in ergebnis[name]):
            z["konto_id"] = z["konto_id"] if z["konto_id"] in gibt_es else None
    return {"trocken": trocken, "aenderung_id": None if k is None else k.aenderung_id, **ergebnis}
