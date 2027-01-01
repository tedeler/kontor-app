"""Erfundene PayPal-Auszüge im Format des Aktivitätenberichts (D-372) für Core- und Browsertests."""

from __future__ import annotations

import csv
import io

KOPF = ["Datum", "Uhrzeit", "Zeitzone", "Name", "Typ", "Status", "Währung", "Brutto", "Gebühr", "Netto", "Absender E-Mail-Adresse",
        "Empfänger E-Mail-Adresse", "Transaktionscode", "Artikelbezeichnung", "Zugehöriger Transaktionscode", "Rechnungsnummer",
        "Guthaben", "Betreff", "Hinweis", "Transaktionsereigniscode", "Bankreferenz", "Auswirkung auf Guthaben", "Anmerkung 1",
        "Rechnungsnummer"]
TYPEN = {"T0300": "Bankgutschrift auf PayPal-Konto", "T0003": "Zahlung im Einzugsverfahren mit Zahlungsrechnung",
         "T0006": "PayPal Express-Zahlung", "T0011": "Handyzahlung", "T0403": "Von Nutzer eingeleitete Abbuchung",
         "T1101": "Rückbuchung von ACH-Abbuchung", "T1107": "Rückzahlung", "T1501": "Einbehaltung für offene Autorisierung",
         "T1105": "Rückbuchung allgemeiner Einbehaltung", "T0200": "Allgemeine Währungsumrechnung"}

ICH = "ich@example.invalid"


def text(cent: int) -> str:
    return ("-" if cent < 0 else "") + f"{abs(cent) // 100:,}".replace(",", ".") + f",{abs(cent) % 100:02d}"


def code(n: int | str) -> str:
    return f"{n}".rjust(17, "0")


class Auszug:
    """Baut die Zeilen in der Reihenfolge der Aufrufe; das Guthaben läuft je Währung mit."""

    def __init__(self, guthaben: int = 0, adresse: str = ICH) -> None:
        self.adresse = adresse   # eigene Adresse: Absender bei Ausgaben, Empfänger bei Einnahmen
        self.guthaben = {"EUR": guthaben}
        self.zeilen: list[dict] = []

    def zeile(self, nr, datum: str, art: str, netto: int, name: str = "", zu="", artikel=(), ref: str = "", hinweis: str = "",
              rechnung: str = "", waehrung: str = "EUR") -> Auszug:
        j, m, t = datum.split("-")
        stand = self.guthaben[waehrung] = self.guthaben.get(waehrung, 0) + netto
        z = {"Datum": f"{t}.{m}.{j}", "Uhrzeit": "10:11:12", "Zeitzone": "CET", "Name": name, "Typ": TYPEN[art],
             "Status": "Ausstehend" if art == "T0300" else "Abgeschlossen", "Währung": waehrung, "Brutto": text(netto), "Gebühr": "0,00",
             "Netto": text(netto), "Transaktionscode": code(nr), "Zugehöriger Transaktionscode": code(zu) if zu else "",
             "Rechnungsnummer": rechnung, "Guthaben": text(stand), "Hinweis": hinweis, "Transaktionsereigniscode": art, "Bankreferenz": ref,
             "Auswirkung auf Guthaben": "Haben" if netto > 0 else "Soll"}
        z["Empfänger E-Mail-Adresse" if netto > 0 else "Absender E-Mail-Adresse"] = self.adresse
        if name:
            z["Absender E-Mail-Adresse" if netto > 0 else "Empfänger E-Mail-Adresse"] = "haendler@example.invalid"
        self.zeilen.append(z)
        for a in artikel:   # Detailzeilen: gleicher Code, kein Netto, keine Auswirkung
            self.zeilen.append({**z, "Typ": "Warenkorbartikel", "Transaktionsereigniscode": "T6000", "Netto": "", "Gebühr": "",
                                "Auswirkung auf Guthaben": "", "Artikelbezeichnung": a})
        return self

    def kauf(self, nr, datum: str, betrag: int, name: str, ref: str = "", bank: int | None = None, **mehr) -> Auszug:
        """Zahlung samt Einzug vom Bankkonto (Code ``nr`` und ``nr`` + 1)."""
        self.zeile(nr, datum, "T0003", -betrag, name, **mehr)
        return self.zeile(nr + 1, datum, "T0300", betrag if bank is None else bank, zu=nr, ref=ref)

    def roh(self, kopf: list[str] | None = None) -> bytes:
        kopf = kopf or KOPF
        puffer = io.StringIO()
        w = csv.writer(puffer, quoting=csv.QUOTE_ALL, lineterminator="\n")
        w.writerow(kopf)
        for z in self.zeilen:
            werte = [z.get(k, "") for k in kopf]
            if kopf.count("Rechnungsnummer") > 1:   # PayPal nennt die Spalte zweimal; die zweite ist leer
                werte[len(kopf) - 1 - kopf[::-1].index("Rechnungsnummer")] = ""
            w.writerow(werte)
        return b"\xef\xbb\xbf" + puffer.getvalue().encode("utf-8")
