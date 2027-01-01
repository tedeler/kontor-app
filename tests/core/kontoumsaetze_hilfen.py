"""Erfundene Kontoumsätze im Format des CSV-Exports (D-381) für Core- und Browsertests."""

from __future__ import annotations

import csv
import io

KOPF = ["umsatz_id", "iban", "buchungstag", "valuta", "betrag", "waehrung", "art", "gegenpartei_name", "gegenpartei_iban",
        "verwendungszweck", "isin", "wkn", "wertpapier", "saldo"]
DEPOT, GIRO = "DE09000000000000000001", "DE79000000000000000002"
ETF = {"isin": "XX0000000001", "wkn": "000001", "wertpapier": "Muster Welt ETF"}


def text(cent: int) -> str:
    return ("-" if cent < 0 else "") + f"{abs(cent) // 100},{abs(cent) % 100:02d}"


class Umsaetze:
    """Zeilen in der Reihenfolge der Aufrufe; der Saldo läuft mit. ``saldo=None``: Spalte bleibt leer."""

    def __init__(self, saldo: int | None = 0, iban: str = DEPOT, quelle: str = "depotbank") -> None:
        self.saldo, self.iban, self.quelle, self.zeilen = saldo, iban, quelle, []

    def zeile(self, nr: int, datum: str, betrag: int, art: str = "Einzahlung", zweck: str = "Sparrate", **mehr) -> Umsaetze:
        if self.saldo is not None:
            self.saldo += betrag
        self.zeilen.append({"umsatz_id": f"{self.quelle}:{nr}", "iban": self.iban, "buchungstag": datum, "valuta": datum, "betrag": text(betrag),
                            "waehrung": "EUR", "art": art, "verwendungszweck": zweck, "saldo": "" if self.saldo is None else text(self.saldo), **mehr})
        return self

    def roh(self, kopf: list[str] = KOPF) -> bytes:
        puffer = io.StringIO()
        w = csv.writer(puffer, delimiter=";", quoting=csv.QUOTE_MINIMAL)
        w.writerow(kopf)
        w.writerows([z.get(k, "") for k in kopf] for z in self.zeilen)
        return b"\xef\xbb\xbf" + puffer.getvalue().encode("utf-8")


def beispiel() -> Umsaetze:
    """Das Beispiel aus dem Auftrag."""
    return (Umsaetze(10000).zeile(1001, "2026-01-02", 50000, zweck="Sparrate Januar", gegenpartei_name="Erika Beispiel", gegenpartei_iban=GIRO)
            .zeile(1002, "2026-01-05", -25000, "Kauf Sparplan", "XX0000000001", **ETF)
            .zeile(1003, "2026-03-16", 321, "Dividende", "Ausschüttung; Muster Welt ETF", **ETF))
