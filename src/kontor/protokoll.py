"""Änderungsprotokoll und Rückgängig (protokoll.md, Meilenstein 3).

Funktionsweise:

- Jede Operation auf dem Buchbestand läuft in genau einer Transaktion im
  Kontext ``protokolliert``. Temporäre Trigger (nur auf dieser Verbindung)
  merken sich, welche Objekte (Konto, Empfänger, Tag, Buchung, Regel,
  Verdacht, Abstimmung) berührt wurden und welche Umsatzkennungen
  hinzukamen oder wegfielen.
- Am Ende der Operation wird für jedes berührte Objekt die Protokollform
  *nachher* auf der schreibenden Verbindung und *vorher* auf einer zweiten,
  lesenden Verbindung bestimmt. Wegen WAL sieht diese den letzten
  bestätigten Stand, also genau den Zustand vor der Operation. Nur Objekte
  mit tatsächlich geänderter Form werden eingetragen (Nettowirkung).
- Rückgängig stellt die Protokollform ``vorher`` mit denselben IDs wieder
  her und ist selbst eine protokollierte Operation.
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
from collections import defaultdict
from collections.abc import Iterator
from typing import Any, Callable

from . import buch, db, dokumente, ketten, kommentare, erwartung, geheimnisse, kontonamen, kredite, mail, regeln, vorlagen
from .validierung import ApiFehler

OBJEKTE = ("konto", "empfaenger", "tag", "buchung", "regel", "verdacht", "abstimmung", "vorlage", "kredit", "postfach",
           "dokument", "erwartung")
# Rückgängig fügt Dokumente vor Buchungen ein (Verknüpfungen gehören zur Buchung, D-123)
_EINFUEGEN = ("dokument",) + tuple(o for o in OBJEKTE if o != "dokument")
QUELLEN = ("manuell", "import", "sync", "regeln", "umbuchung", "rueckgaengig", "lernmodell", "vorlage", "sicherung", "kredit",
           "mail")

# Tabelle → (Objektart, Spalte mit der Objekt-ID)
_TABELLEN = {
    "konto": ("konto", "id"),
    "konto_inhaber": ("konto", "konto_id"),
    "empfaenger": ("empfaenger", "id"),
    "empfaenger_alias": ("empfaenger", "empfaenger_id"),
    "empfaenger_tag": ("empfaenger", "empfaenger_id"),
    "empfaenger_wiederkehrend": ("empfaenger", "empfaenger_id"),
    "tag": ("tag", "id"),
    "buchung": ("buchung", "id"),
    "split": ("buchung", "buchung_id"),
    "buchung_tag": ("buchung", "buchung_id"),
    "buchung_kommentar": ("buchung", "buchung_id"),   # D-354
    "buchung_kette": ("buchung", "buchung_id"),   # D-377
    "buchung_extern": ("buchung", "buchung_id"),
    "vorschlag": ("buchung", "buchung_id"),
    "regel": ("regel", "id"),
    "regel_automatisch": ("regel", "regel_id"),
    "regel_tag": ("regel", "regel_id"),
    "empfaenger_lernregel_sperre": ("empfaenger", "empfaenger_id"),
    "dublettenverdacht": ("verdacht", "id"),
    "verdacht_kandidat": ("verdacht", "verdacht_id"),
    "abstimmung": ("abstimmung", "id"),
    "vorlage": ("vorlage", "id"),
    "kredit": ("kredit", "id"),
    "kredit_zuordnung": ("kredit", "kredit_id"),
    "kredit_abgleich": ("kredit", "kredit_id"),
    "postfach": ("postfach", "id"),
    "dokument": ("dokument", "id"),
    "dokument_paperless": ("dokument", "dokument_id"),   # D-357
    "dokument_buchung": ("buchung", "buchung_id"),
    "erwartung": ("erwartung", "id"),
    "erwartung_wiederholung": ("erwartung", "erwartung_id"),
    "erwartung_erstattung": ("erwartung", "erwartung_id"),   # D-359
}

BESCHREIBUNG = {
    "konto_anlegen": "Konto angelegt", "konto_aendern": "Konto geändert", "konto_loeschen": "Konto gelöscht",
    "konto_loeschen_mit_buchungen": "Konto mit Buchungen gelöscht",
    "buchung_anlegen": "Buchung angelegt", "buchung_erfassen": "Buchung erfasst",
    "buchung_aendern": "Buchung geändert", "buchung_loeschen": "Buchung gelöscht",
    "splits_ersetzen": "Splits ersetzt", "kategorie_setzen": "Kategorie gesetzt",
    "mehrfach_kategorie": "Kategorie für mehrere Buchungen gesetzt",
    "mehrfach_tags": "Tags mehrerer Buchungen geändert",
    "kommentar_anlegen": "Kommentar hinzugefügt", "kommentar_aendern": "Kommentar geändert",
    "kommentar_loeschen": "Kommentar gelöscht", "mehrfach_kommentar": "Kommentar an mehrere Buchungen",
    "kette_bilden": "Buchungen verkettet", "kette_loesen": "Kette gelöst",
    "mehrfach_aendern": "Mehrere Buchungen geändert",
    "mehrfach_loeschen": "Mehrere Buchungen gelöscht", "mehrfach_verschieben": "Buchungen auf anderes Konto verschoben",
    "mehrfach_splits": "Split auf mehrere Buchungen angewendet",
    "mehrfach_vorzeichen": "Vorzeichen von Buchungen umgekehrt",
    "vorschlag_entscheiden": "Vorschlag entschieden", "mehrfach_vorschlag": "Vorschläge entschieden",
    "tag_anlegen": "Tag angelegt", "tag_umbenennen": "Tag umbenannt", "tag_loeschen": "Tag gelöscht",
    "empfaenger_anlegen": "Empfänger angelegt", "empfaenger_aendern": "Empfänger geändert",
    "empfaenger_loeschen": "Empfänger gelöscht",
    "wiederkehrend_filter_setzen": "Betragsfilter wiederkehrender Buchungen geändert", "empfaenger_zusammenfuehren": "Empfänger zusammengeführt",
    "dublette_anlegen": "Dublettenverdacht angelegt",
    "dublette_aufloesen": "Dublettenverdacht aufgelöst",
    "regel_anlegen": "Regel angelegt", "regel_aendern": "Regel geändert", "regel_loeschen": "Regel gelöscht",
    "regel_uebernehmen": "Regel als eigene übernommen",
    "abstimmung_anlegen": "Konto abgestimmt", "abstimmung_aufheben": "Abstimmung aufgehoben",
    "umbuchung_zusammenfuehren": "Umbuchung zusammengeführt", "umbuchung_erkennen": "Umbuchungen erkannt",
    "import_kmymoney": "KMyMoney-Import", "import_gnucash": "GnuCash-Import", "import_alfbanco": "ALF-BanCo-Import", "import_paypal": "PayPal-Auszüge eingelesen",
    "import_kontoumsaetze": "Kontoumsätze eingelesen",
    "kategorien_zusammenfuehren": "Kategorien zusammengeführt",
    "kategorien_verschieben": "Kategorien verschoben", "sync_kontozuordnung": "Synchronisation: Konten zugeordnet",
    "sync_konto": "Synchronisation: Umsätze eines Kontos übernommen",
    "sync_saldoausgleich": "Synchronisation: Kontostand an die Bank angeglichen", "regeln_anwenden": "Regeln angewendet", "regeln_reihenfolge": "Regeln umsortiert",
    "rueckgaengig": "Rückgängig gemacht",
    "vorlage_anlegen": "Split-Vorlage angelegt", "vorlage_aendern": "Split-Vorlage geändert",
    "vorlage_loeschen": "Split-Vorlage gelöscht", "vorlagen_anwenden": "Split-Vorlagen angewendet",
    "lernmodell_anwenden": "Lernmodell angewendet", "regel_automatisch": "Regel automatisch angelegt", "mock_lerndaten": "Lerndaten (Mock) geladen",
    "sicherung_einspielen": "Sicherung eingespielt",
    "kredit_anlegen": "Kredit angelegt", "kredit_aendern": "Kredit geändert", "kredit_loeschen": "Kredit gelöscht",
    "kredit_zuordnen": "Kreditraten aufgeteilt", "kredit_jahresabgleich": "Jahresabgleich eines Kredits",
    "postfach_anlegen": "Postfach angelegt", "postfach_aendern": "Postfach geändert",
    "postfach_loeschen": "Postfach gelöscht",
    "dokument_anhaengen": "Dokument angehängt", "dokument_aus_mail": "E-Mail als Dokument angehängt",
    "dokument_verknuepfen": "Dokument mit Buchung verknüpft", "dokument_loesen": "Dokument von Buchung gelöst",
    "dokument_archivieren": "Dokumente nach Paperless übertragen", "dokument_aus_paperless": "Dokument aus Paperless verknüpft",
    "paperless_abgleichen": "Dokumente aus Paperless zugeordnet",
    "dokument_umbenennen": "Dokument umbenannt", "dokument_loeschen": "Dokument gelöscht",
    "erwartung_erkennen": "Bestell- und Zahlungsmails erkannt", "erwartung_zuordnen": "Erwartete Zahlung zugeordnet",
    "erwartung_loesen": "Zuordnung einer erwarteten Zahlung gelöst", "erwartung_anlegen": "Erwartete Zahlung angelegt",
    "erwartung_aendern": "Erwartete Zahlung geändert", "erwartung_zustand": "Erwartete Zahlung geschlossen/geöffnet",
    "erwartung_loeschen": "Erwartete Zahlung gelöscht",
    "bestellmail_anhaengen": "E-Mails über die Bestellnummer angehängt",
    "saldoausgleich_zusammenfuehren": "Ausgleichsbuchungen zusammengeführt",
    "saldoausgleich_aufraeumen": "Ausgleichsbuchungen aufgehoben",
}


# ================================================================ Trigger


def _vorbereiten(con: sqlite3.Connection) -> None:
    """Temporäre Merktabellen und Trigger dieser Verbindung (idempotent)."""
    con.execute("CREATE TEMP TABLE IF NOT EXISTS _pr_beruehrt (objekt TEXT NOT NULL, objekt_id INTEGER NOT NULL,"
                " PRIMARY KEY (objekt, objekt_id)) WITHOUT ROWID")
    con.execute("CREATE TEMP TABLE IF NOT EXISTS _pr_kennung (nr INTEGER PRIMARY KEY, kennung TEXT NOT NULL,"
                " neu INTEGER NOT NULL)")
    def merken(objekt: str, wert: str) -> str:
        # Kein „OR IGNORE“: die Konfliktbehandlung der äußeren Anweisung (z. B. UPSERT) würde sie überschreiben.
        return (f" INSERT INTO _pr_beruehrt SELECT '{objekt}', {wert} WHERE NOT EXISTS (SELECT 1 FROM _pr_beruehrt"
                f" WHERE objekt = '{objekt}' AND objekt_id = {wert});")

    for tabelle, (objekt, spalte) in _TABELLEN.items():
        con.execute(f"CREATE TEMP TRIGGER IF NOT EXISTS _pr_{tabelle}_i AFTER INSERT ON main.{tabelle} BEGIN"
                    f"{merken(objekt, 'NEW.' + spalte)} END")
        con.execute(f"CREATE TEMP TRIGGER IF NOT EXISTS _pr_{tabelle}_u AFTER UPDATE ON main.{tabelle} BEGIN"
                    f"{merken(objekt, 'OLD.' + spalte)}{merken(objekt, 'NEW.' + spalte)} END")
        con.execute(f"CREATE TEMP TRIGGER IF NOT EXISTS _pr_{tabelle}_d AFTER DELETE ON main.{tabelle} BEGIN"
                    f"{merken(objekt, 'OLD.' + spalte)} END")
    con.execute("CREATE TEMP TRIGGER IF NOT EXISTS _pr_kennung_i AFTER INSERT ON main.sync_kennung BEGIN"
                " INSERT INTO _pr_kennung (kennung, neu) VALUES (NEW.kennung, 1); END")
    con.execute("CREATE TEMP TRIGGER IF NOT EXISTS _pr_kennung_d AFTER DELETE ON main.sync_kennung BEGIN"
                " INSERT INTO _pr_kennung (kennung, neu) VALUES (OLD.kennung, 0); END")


def _leeren(con) -> None:
    con.execute("DELETE FROM _pr_beruehrt")
    con.execute("DELETE FROM _pr_kennung")


def _beruehrt(con) -> dict[str, list[int]]:
    aus: dict[str, list[int]] = defaultdict(list)
    for r in con.execute("SELECT objekt, objekt_id FROM _pr_beruehrt ORDER BY objekt, objekt_id"):
        aus[r["objekt"]].append(r["objekt_id"])
    return aus


def _kennungen_netto(con) -> tuple[list[str], list[str]]:
    erstes: dict[str, int] = {}
    letztes: dict[str, int] = {}
    for r in con.execute("SELECT kennung, neu FROM _pr_kennung ORDER BY nr"):
        erstes.setdefault(r["kennung"], r["neu"])
        letztes[r["kennung"]] = r["neu"]
    neu = sorted(k for k in letztes if erstes[k] == 1 and letztes[k] == 1)
    weg = sorted(k for k in letztes if erstes[k] == 0 and letztes[k] == 0)
    return neu, weg


# ============================================================ Protokollform


def _buchung_zustand(b: dict) -> dict:
    z = {"id": b["id"], "datum": b["datum"], "empfaenger_id": b["empfaenger"]["id"] if b["empfaenger"] else None,
         "verwendungszweck": b["verwendungszweck"], "status": b["status"], "splits": b["splits"],
         "tag_ids": [t["id"] for t in b["tags"]], "extern_ids": b["extern_ids"], "vorschlag": b["vorschlag"],
         "gegen_iban": b["gegen_iban"]}
    if b["belege"]:  # nur mit Dokumenten (D-123): Formen ohne Dokumente bleiben unverändert
        z["dokument_ids"] = [d["id"] for d in b["belege"]]
    if b.get("kommentare"):  # D-354: ebenso nur mit Kommentaren
        z["kommentare"] = b["kommentare"]
    if b.get("kette"):  # D-377: nur in einer Kette
        z["kette"] = b["kette"]["id"]
    return z


def formen(con, objekt: str, ids: list[int]) -> dict[int, dict]:
    """Protokollformen (protokoll.md 2) der vorhandenen Objekte unter ``ids``."""
    if not ids:
        return {}
    aus: dict[int, dict] = {}
    ids = sorted(set(ids))
    if objekt == "buchung":
        arten = defaultdict(lambda: "eigenkapital", buch.kontoarten(con))
        for teil in buch._stueckweise(ids):
            for b in buch.buchungen_laden(con, teil, art_von=arten):
                aus[b["id"]] = _buchung_zustand(b)
        return aus
    if objekt == "empfaenger":
        aus = {e["id"]: e for e in buch.empfaenger_laden(con, ids)}
        # Betragsfilter wiederkehrender Buchungen (D-137): nur in Formen von Empfängern mit eigener Einstellung
        for teil in buch._stueckweise(ids):
            for r in con.execute("SELECT empfaenger_id, modus, toleranz_prozent, mindestbetrag FROM"
                                 f" empfaenger_wiederkehrend WHERE empfaenger_id IN ({buch._platzhalter(len(teil))})",
                                 teil):
                if r["empfaenger_id"] in aus:
                    aus[r["empfaenger_id"]] = dict(aus[r["empfaenger_id"]], wiederkehrend={
                        "modus": r["modus"], "toleranz_prozent": r["toleranz_prozent"],
                        "mindestbetrag": r["mindestbetrag"]})
            # Sperre automatischer Regeln (D-179): nur in Formen gesperrter Empfänger
            for r in con.execute("SELECT empfaenger_id FROM empfaenger_lernregel_sperre WHERE empfaenger_id IN"
                                 f" ({buch._platzhalter(len(teil))})", teil):
                if r["empfaenger_id"] in aus:
                    aus[r["empfaenger_id"]] = dict(aus[r["empfaenger_id"]], lernregel_gesperrt=True)
        return aus
    if objekt == "kredit":
        return kredite.formen(con, ids)
    if objekt == "postfach":
        return mail.formen(con, ids)
    if objekt == "dokument":
        return dokumente.formen(con, ids)
    if objekt == "erwartung":
        return erwartung.formen(con, ids)
    for teil in buch._stueckweise(ids):
        ph = buch._platzhalter(len(teil))
        if objekt == "konto":
            inhaber = buch.inhaber_laden(con, teil)
            for r in con.execute(f"SELECT * FROM konto WHERE id IN ({ph})", teil):
                aus[r["id"]] = buch.konto_dict(r, inhaber.get(r["id"]))
        elif objekt == "tag":
            for r in con.execute(f"SELECT id, name, extern_id FROM tag WHERE id IN ({ph})", teil):
                aus[r["id"]] = {"id": r["id"], "name": r["name"], "extern_id": r["extern_id"]}
        elif objekt == "regel":
            for r in regeln.regel_zeilen(con, teil):
                aus[r["id"]] = regeln.regel_dict(r)
        elif objekt == "verdacht":
            for r in con.execute(f"SELECT * FROM dublettenverdacht WHERE id IN ({ph})", teil).fetchall():
                aus[r["id"]] = buch._verdacht_dict(con, r)
        elif objekt == "abstimmung":
            for r in con.execute(f"SELECT * FROM abstimmung WHERE id IN ({ph})", teil):
                aus[r["id"]] = abstimmung_dict(r)
        elif objekt == "vorlage":
            for r in con.execute(f"SELECT * FROM vorlage WHERE id IN ({ph})", teil):
                aus[r["id"]] = vorlagen.vorlage_dict(r)
        else:  # pragma: no cover
            raise AssertionError(objekt)
    return aus


def abstimmung_dict(r) -> dict:
    return {"id": r["id"], "konto_id": r["konto_id"], "stichtag": r["stichtag"], "saldo": r["saldo"],
            "erstellt_am": r["erstellt_am"]}


def _pfad(con) -> str:
    for r in con.execute("PRAGMA database_list"):
        if r["name"] == "main":
            return r["file"]
    raise AssertionError("keine Hauptdatenbank")  # pragma: no cover


def _nettowirkung(con) -> list[dict]:
    """Einträge (sortiert nach Objektart in der Reihenfolge von 2, dann ID)."""
    beruehrt = _beruehrt(con)
    if not beruehrt:
        return []
    leser = db.verbinde(_pfad(con))
    try:
        eintraege = []
        for objekt in OBJEKTE:
            ids = beruehrt.get(objekt)
            if not ids:
                continue
            nachher = formen(con, objekt, ids)
            vorher = formen(leser, objekt, ids)
            for oid in sorted(ids):
                v, n = vorher.get(oid), nachher.get(oid)
                if v == n:
                    continue
                art = "angelegt" if v is None else "geloescht" if n is None else "geaendert"
                eintraege.append({"objekt": objekt, "objekt_id": oid, "art": art, "vorher": v, "nachher": n})
        return eintraege
    finally:
        leser.close()


def _speichern(con, quelle: str, aktion: str, zeitpunkt: str, gruppe: str | None, eintraege: list[dict],
               rueckgaengig_von: list[int], beschreibung: str | None) -> int:
    neu, weg = _kennungen_netto(con)
    text = beschreibung or BESCHREIBUNG.get(aktion, aktion)
    anzahl = len(eintraege)
    text = f"{text} ({anzahl} {'Objekt' if anzahl == 1 else 'Objekte'})"
    aid = con.execute(
        "INSERT INTO aenderung (zeitpunkt, quelle, aktion, beschreibung, gruppe, rueckgaengig_von, kennungen_neu,"
        " kennungen_weg) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (zeitpunkt, quelle, aktion, text, gruppe, json.dumps(sorted(rueckgaengig_von)), json.dumps(neu),
         json.dumps(weg))).lastrowid
    con.executemany(
        "INSERT INTO aenderung_eintrag (aenderung_id, position, objekt, objekt_id, art, vorher, nachher)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(aid, i, e["objekt"], e["objekt_id"], e["art"],
          None if e["vorher"] is None else json.dumps(e["vorher"], ensure_ascii=False),
          None if e["nachher"] is None else json.dumps(e["nachher"], ensure_ascii=False))
         for i, e in enumerate(eintraege)])
    return aid


class Kontext:
    """Wird im ``with protokolliert(...)``-Block zurückgegeben; Felder können noch gesetzt werden."""

    def __init__(self, gruppe: str | None, beschreibung: str | None) -> None:
        self.gruppe = gruppe
        self.beschreibung = beschreibung
        self.rueckgaengig_von: list[int] = []
        self.aenderung_id: int | None = None
        self.eintraege: list[dict] = []
        self.pruefung: Callable[[list[dict]], None] | None = None
        # Wird nach dem Speichern der Änderung (in derselben Transaktion) mit ihrer ID aufgerufen.
        self.danach: list[Callable[[int], None]] = []


@contextlib.contextmanager
def protokolliert(con, quelle: str, aktion: str, zeitpunkt: str, gruppe: str | None = None,
                  beschreibung: str | None = None) -> Iterator[Kontext]:
    """Eine Transaktion; erzeugt genau dann eine Änderung, wenn sich eine Protokollform ändert."""
    k = Kontext(gruppe, beschreibung)
    with db.transaktion(con):
        _vorbereiten(con)
        _leeren(con)
        yield k
        ketten.verwaiste_entfernen(con)  # D-377: Kette aus nur einer Buchung entfällt
        kredite.verwaiste_entfernen(con)  # M5: Zuordnungen gelöschter Buchungen entfallen (kredite.md 2.3)
        geheimnisse.verwaiste_entfernen(con)  # M6: Tokens/Spiegel/Zustand entfallen mit dem Postfach (mail.md 6.5)
        dokumente.verwaiste_entfernen(con)  # D-123: Dokumente ohne Buchung entfallen
        erwartung.verwaiste_entfernen(con)  # D-128: Zuordnungen gelöschter Buchungen/Dokumente entfallen
        eintraege = _nettowirkung(con)
        if any(e["objekt"] == "konto" and e["nachher"] is not None for e in eintraege):
            kontonamen.pruefen(con)  # D-218: Namen je Ebene eindeutig (auch nach Rückgängig, Löschen, Verschieben)
        if k.pruefung is not None:
            k.pruefung(eintraege)
        k.eintraege = eintraege
        if eintraege or k.rueckgaengig_von:
            k.aenderung_id = _speichern(con, quelle, aktion, zeitpunkt, k.gruppe, eintraege, k.rueckgaengig_von,
                                        k.beschreibung)
            # absteigend: macht U auch Ziele von U rückgängig (Rückgängig bis, D-108), setzt das Freigeben der
            # Ziele von U deren eigenen Eintrag nicht wieder zurück
            for a in sorted(k.rueckgaengig_von, reverse=True):
                _durch_setzen(con, a, k.aenderung_id)
            for f in k.danach:
                f(k.aenderung_id)
        _leeren(con)


def ausfuehren(con, quelle: str, aktion: str, zeitpunkt: str, f: Callable, *args, gruppe: str | None = None,
               merken: list | None = None):
    """Führt ``f(con, *args)`` protokolliert aus und gibt sein Ergebnis zurück; ``merken`` erhält die Einträge."""
    with protokolliert(con, quelle, aktion, zeitpunkt, gruppe) as k:
        erg = f(con, *args)
    if merken is not None:
        merken.extend(k.eintraege)
    return erg if not isinstance(erg, _MitAenderung) else erg.fertig(k.aenderung_id)


class _MitAenderung:
    """Ergebnis, das die ID der entstandenen Änderung nachträglich erhält."""

    def __init__(self, daten: dict, feld: str = "aenderung_id") -> None:
        self.daten = daten
        self.feld = feld

    def fertig(self, aid: int | None) -> dict:
        return {**self.daten, self.feld: aid}


def mit_aenderung_id(daten: dict) -> _MitAenderung:
    return _MitAenderung(daten)


# ============================================================ Wirksamkeit


def _von(con, aid: int) -> list[int]:
    r = con.execute("SELECT rueckgaengig_von FROM aenderung WHERE id = ?", (aid,)).fetchone()
    return json.loads(r["rueckgaengig_von"]) if r else []


def _durch_setzen(con, aid: int, wert: int | None) -> None:
    """protokoll.md 6.5; wird eine Änderung (un)wirksam, ändern sich die von ihr rückgängig gemachten."""
    r = con.execute("SELECT rueckgaengig_durch FROM aenderung WHERE id = ?", (aid,)).fetchone()
    if r is None or r["rueckgaengig_durch"] == wert:
        return
    con.execute("UPDATE aenderung SET rueckgaengig_durch = ? WHERE id = ?", (wert, aid))
    war, ist = r["rueckgaengig_durch"] is None, wert is None
    if war != ist:
        # aid wirkt wieder → seine Ziele werden (absteigend) durch aid ersetzt; sonst werden sie aufsteigend
        # freigegeben, damit eine freigegebene Rückgängig-Änderung ihre eigenen Ziele wieder bindet (D-108)
        ziele = _von(con, aid)
        for k in (sorted(ziele, reverse=True) if ist else sorted(ziele)):
            _durch_setzen(con, k, aid if ist else None)


# ================================================================== Lesen


# Interne Felder einer Protokollform, die nie nach außen gehen (Antworten, Inhaltsprüfsumme der Sicherung): der
# Schlüssel einer Erwartung macht die Erkennung idempotent und muss Rückgängig/Wiederholen überstehen (D-136).
_INTERN = {"erwartung": ("schluessel",)}


def aussen(objekt: str, form: dict | None) -> dict | None:
    """Protokollform ohne interne Felder (erwartungen.md 12)."""
    if form is None or objekt not in _INTERN:
        return form
    aus = {k: v for k, v in form.items() if k not in _INTERN[objekt]}
    if objekt == "erwartung" and isinstance(aus.get("wiederholung"), dict):
        # D-248: nach außen nur {rhythmus, bis} (sammel3.md 14.1); Tag und Vorgänger bleiben intern für Rückgängig
        aus["wiederholung"] = {"rhythmus": aus["wiederholung"]["rhythmus"], "bis": aus["wiederholung"]["bis"]}
    return aus


def _aenderungen_dicts(con, zeilen: list) -> list[dict]:
    if not zeilen:
        return []
    ids = [z["id"] for z in zeilen]
    eintraege: dict[int, list[dict]] = defaultdict(list)
    for teil in buch._stueckweise(ids):
        for e in con.execute(f"SELECT * FROM aenderung_eintrag WHERE aenderung_id IN ({buch._platzhalter(len(teil))})"
                             " ORDER BY aenderung_id, position", teil):
            eintraege[e["aenderung_id"]].append({
                "objekt": e["objekt"], "objekt_id": e["objekt_id"], "art": e["art"],
                "vorher": aussen(e["objekt"], None if e["vorher"] is None else json.loads(e["vorher"])),
                "nachher": aussen(e["objekt"], None if e["nachher"] is None else json.loads(e["nachher"]))})
    return [{"id": z["id"], "zeitpunkt": z["zeitpunkt"], "quelle": z["quelle"], "aktion": z["aktion"],
             "beschreibung": z["beschreibung"], "gruppe": z["gruppe"], "eintraege": eintraege[z["id"]],
             "rueckgaengig_von": json.loads(z["rueckgaengig_von"]), "rueckgaengig_durch": z["rueckgaengig_durch"]}
            for z in zeilen]


def aenderung_lesen(con, aid: int) -> dict:
    z = con.execute("SELECT * FROM aenderung WHERE id = ?", (buch.sichere_id(aid),)).fetchall()
    if not z:
        raise buch.nicht_gefunden("Die Änderung")
    return _aenderungen_dicts(con, z)[0]


def aenderungen_liste(con, f: dict) -> dict:
    bed, par = [], []
    if f.get("quelle"):
        q = sorted(set(f["quelle"]))
        bed.append(f"a.quelle IN ({buch._platzhalter(len(q))})")
        par.extend(q)
    if f.get("aktion") is not None:
        bed.append("a.aktion = ?")
        par.append(f["aktion"])
    if f.get("gruppe") is not None:
        bed.append("a.gruppe = ?")
        par.append(f["gruppe"])
    if f.get("objekt") is not None:
        if f.get("objekt_id") is not None:
            bed.append("EXISTS (SELECT 1 FROM aenderung_eintrag e WHERE e.aenderung_id = a.id AND e.objekt = ?"
                       " AND e.objekt_id = ?)")
            par.extend([f["objekt"], buch.sichere_id(f["objekt_id"])])
        else:
            bed.append("EXISTS (SELECT 1 FROM aenderung_eintrag e WHERE e.aenderung_id = a.id AND e.objekt = ?)")
            par.append(f["objekt"])
    if f.get("wirksam") is not None:
        bed.append("a.rueckgaengig_durch IS " + ("NULL" if f["wirksam"] else "NOT NULL"))
    wo = (" WHERE " + " AND ".join(bed)) if bed else ""
    gesamt = con.execute(f"SELECT COUNT(*) AS n FROM aenderung a{wo}", par).fetchone()["n"]
    seite, pro_seite = f.get("seite") or 1, f.get("pro_seite") or 50
    offset = (seite - 1) * pro_seite
    zeilen = []
    if offset < gesamt:
        zeilen = con.execute(f"SELECT * FROM aenderung a{wo} ORDER BY a.id DESC LIMIT ? OFFSET ?",
                             par + [pro_seite, offset]).fetchall()
    r = con.execute("SELECT wert FROM meta WHERE schluessel = 'protokoll_gekuerzt_bis'").fetchone()
    return {"eintraege": _aenderungen_dicts(con, zeilen), "gesamt": gesamt, "seite": seite, "pro_seite": pro_seite,
            "gekuerzt_bis": r[0] if r is not None else None}


# ============================================================== Kürzen (D-302, sicherungspunkte.md 6)


def _kuerzbar(con, grenze: str, bis_id: int) -> set[int]:
    """Änderungen vor ``grenze`` bis ``bis_id``; Rückgängig-Paare nur zusammen."""
    zeilen = {r["id"]: r for r in con.execute(
        "SELECT id, rueckgaengig_von, rueckgaengig_durch FROM aenderung WHERE id <= ? AND zeitpunkt < ?",
        (bis_id, grenze))}
    weg = set(zeilen)
    while True:
        raus = {i for i in weg if (zeilen[i]["rueckgaengig_durch"] is not None
                                   and zeilen[i]["rueckgaengig_durch"] not in weg)
                or any(z not in weg for z in json.loads(zeilen[i]["rueckgaengig_von"]))}
        if not raus:
            return weg
        weg -= raus


def kuerzen(con, grenze: str, bis_id: int) -> int:
    """Entfernt gesicherte Änderungen vor ``grenze`` (höchstens bis ``bis_id``) samt Vermerken; vorher wird die
    Herkunft angelegter Buchungen dauerhaft vermerkt. Danach Beleginhalte ohne Bezug. Liefert die Anzahl."""
    with db.transaktion(con):
        weg = sorted(_kuerzbar(con, grenze, bis_id))
        if not weg:
            return 0
        bis = con.execute("SELECT MAX(zeitpunkt) FROM aenderung WHERE id <= ?", (weg[-1],)).fetchone()[0]
        for teil in buch._stueckweise(weg):
            ph = buch._platzhalter(len(teil))
            con.execute("INSERT OR IGNORE INTO buchung_herkunft (gruppe, buchung_id) SELECT a.gruppe, e.objekt_id"
                        " FROM aenderung a JOIN aenderung_eintrag e ON e.aenderung_id = a.id"
                        f" WHERE a.id IN ({ph}) AND (a.gruppe LIKE 'import:%' OR a.gruppe LIKE 'sync:%')"
                        " AND e.objekt = 'buchung' AND e.art = 'angelegt'", teil)
            for tabelle in ("aenderung_eintrag", "sicherung_zustand", "sync_wiederherstellung"):
                con.execute(f"DELETE FROM {tabelle} WHERE aenderung_id IN ({ph})", teil)
            con.execute(f"DELETE FROM aenderung WHERE id IN ({ph})", teil)
        con.execute("INSERT INTO meta (schluessel, wert) VALUES ('protokoll_gekuerzt_bis', ?) ON CONFLICT(schluessel)"
                    " DO UPDATE SET wert = excluded.wert", (bis,))
        con.execute("DELETE FROM dokument_inhalt WHERE sha256 NOT IN (SELECT sha256 FROM dokument WHERE sha256 IS NOT NULL)"
                    " AND sha256 NOT IN (SELECT roh_sha256 FROM mail_nachricht WHERE roh_sha256 IS NOT NULL)"
                    " AND NOT EXISTS (SELECT 1 FROM aenderung_eintrag e WHERE e.objekt = 'dokument'"
                    " AND (instr(e.vorher, dokument_inhalt.sha256) > 0 OR instr(e.nachher, dokument_inhalt.sha256) > 0))")
    return len(weg)


# ============================================================== Rückgängig


def _konflikt(meldung: str) -> ApiFehler:
    return ApiFehler(409, "rueckgaengig_konflikt", meldung)


def _entfernen(con, objekt: str, oid: int, schritt: set[tuple[str, int]]) -> None:
    if objekt == "konto":
        con.execute("DELETE FROM konto WHERE id = ?", (oid,))
    elif objekt == "empfaenger":
        con.execute("DELETE FROM empfaenger WHERE id = ?", (oid,))
    elif objekt == "tag":
        # Ein Tag, den Buchungen außerhalb dieser Änderung tragen, darf nicht verschwinden (Bezug).
        for r in con.execute("SELECT buchung_id FROM buchung_tag WHERE tag_id = ?", (oid,)).fetchall():
            if ("buchung", r["buchung_id"]) not in schritt:
                raise _konflikt("Ein Tag wird inzwischen von einer Buchung verwendet.")
        # ebenso an Empfängern (Bestätigung, M27 3, D-171)
        for r in con.execute("SELECT empfaenger_id FROM empfaenger_tag WHERE tag_id = ?", (oid,)).fetchall():
            if ("empfaenger", r["empfaenger_id"]) not in schritt:
                raise _konflikt("Ein Tag wird inzwischen von einem Empfänger verwendet.")
        # ebenso an Regeln (D-215)
        for r in con.execute("SELECT regel_id FROM regel_tag WHERE tag_id = ?", (oid,)).fetchall():
            if ("regel", r["regel_id"]) not in schritt:
                raise _konflikt("Ein Tag wird inzwischen von einer Regel verwendet.")
        con.execute("DELETE FROM tag WHERE id = ?", (oid,))
    elif objekt == "buchung":
        con.execute("DELETE FROM buchung WHERE id = ?", (oid,))
    elif objekt == "regel":
        con.execute("DELETE FROM regel WHERE id = ?", (oid,))
    elif objekt == "verdacht":
        con.execute("DELETE FROM dublettenverdacht WHERE id = ?", (oid,))
    elif objekt == "abstimmung":
        con.execute("DELETE FROM abstimmung WHERE id = ?", (oid,))
    elif objekt == "vorlage":
        con.execute("DELETE FROM vorlage WHERE id = ?", (oid,))
    elif objekt == "kredit":
        con.execute("DELETE FROM kredit WHERE id = ?", (oid,))
    elif objekt == "postfach":
        con.execute("DELETE FROM postfach WHERE id = ?", (oid,))
    elif objekt == "dokument":
        # Hängt das Dokument inzwischen an einer Buchung außerhalb dieser Änderung, darf es nicht verschwinden.
        for r in con.execute("SELECT buchung_id FROM dokument_buchung WHERE dokument_id = ?", (oid,)).fetchall():
            if ("buchung", r["buchung_id"]) not in schritt:
                raise _konflikt("Ein Dokument hängt inzwischen an einer anderen Buchung.")
        con.execute("DELETE FROM dokument WHERE id = ?", (oid,))
    elif objekt == "erwartung":
        con.execute("DELETE FROM erwartung WHERE id = ?", (oid,))


def _einfuegen(con, objekt: str, f: dict) -> None:
    if objekt == "konto":
        con.execute("INSERT INTO konto (id, name, art, eltern_id, iban, geschlossen, eroeffnet_am, notiz, extern_id)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (f["id"], f["name"], f["art"], f["eltern_id"], f["iban"], 1 if f["geschlossen"] else 0,
                     f["eroeffnet_am"], f["notiz"], f["extern_id"]))
        buch.inhaber_setzen(con, f["id"], f.get("inhaber"))   # D-312
    elif objekt == "empfaenger":
        # D-219: die Standardkategorie ist entfallen; ältere Einträge stellen sie nicht wieder her
        con.execute("INSERT INTO empfaenger (id, name, extern_id) VALUES (?, ?, ?)",
                    (f["id"], f["name"], f["extern_id"]))
        con.executemany("INSERT INTO empfaenger_alias (empfaenger_id, alias, ekey) VALUES (?, ?, ?)",
                        [(f["id"], a, buch.ekey(a)) for a in f["aliase"]])
        if f.get("wiederkehrend"):
            w = f["wiederkehrend"]
            con.execute("INSERT INTO empfaenger_wiederkehrend (empfaenger_id, modus, toleranz_prozent, mindestbetrag)"
                        " VALUES (?, ?, ?, ?)", (f["id"], w["modus"], w["toleranz_prozent"], w["mindestbetrag"]))
        con.executemany("INSERT INTO empfaenger_tag (empfaenger_id, tag_id) VALUES (?, ?)",
                        [(f["id"], t["id"]) for t in f.get("tags") or []])
        if f.get("lernregel_gesperrt"):
            con.execute("INSERT INTO empfaenger_lernregel_sperre (empfaenger_id) VALUES (?)", (f["id"],))
    elif objekt == "tag":
        con.execute("INSERT INTO tag (id, name, name_cf, extern_id) VALUES (?, ?, ?, ?)",
                    (f["id"], f["name"], f["name"].casefold(), f["extern_id"]))
    elif objekt == "buchung":
        con.execute("INSERT INTO buchung (id, datum, empfaenger_id, verwendungszweck, status, gegen_iban)"
                    " VALUES (?, ?, ?, ?, ?, ?)", (f["id"], f["datum"], f["empfaenger_id"], f["verwendungszweck"],
                                                   f["status"], f["gegen_iban"]))
        con.executemany("INSERT INTO split (id, buchung_id, position, konto_id, betrag, memo, abstimmung_id)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?)",
                        [(s["id"], f["id"], i, s["konto_id"], s["betrag"], s["memo"], s["abstimmung_id"])
                         for i, s in enumerate(f["splits"])])
        con.executemany("INSERT INTO buchung_tag (buchung_id, tag_id) VALUES (?, ?)",
                        [(f["id"], t) for t in f["tag_ids"]])
        con.executemany("INSERT INTO buchung_extern (buchung_id, extern_id) VALUES (?, ?)",
                        [(f["id"], e) for e in f["extern_ids"]])
        con.executemany("INSERT INTO dokument_buchung (dokument_id, buchung_id) VALUES (?, ?)",
                        [(d, f["id"]) for d in f.get("dokument_ids", [])])
        kommentare.einfuegen(con, f["id"], f.get("kommentare", []))   # D-354
        ketten.einfuegen(con, f["id"], f.get("kette"))   # D-377
        v = f["vorschlag"]
        if v is not None:
            con.execute("INSERT INTO vorschlag (buchung_id, kategorie_id, regel_id, quelle, vorher_konto_id,"
                        " sicherheit) VALUES (?, ?, ?, ?, ?, ?)",
                        (f["id"], v["kategorie_id"], v["regel_id"], v["quelle"], v["vorher_konto_id"],
                         v.get("sicherheit")))
    elif objekt == "regel":
        con.execute("INSERT INTO regel (id, name, aktiv, prioritaet, kategorie_id, bedingungen) VALUES (?, ?, ?, ?, ?, ?)",
                    (f["id"], f["name"], 1 if f["aktiv"] else 0, f["prioritaet"], f["kategorie_id"],
                     json.dumps(f["bedingungen"], ensure_ascii=False)))
        if f.get("automatisch"):
            con.execute("INSERT INTO regel_automatisch (regel_id, empfaenger_id) VALUES (?, ?)",
                        (f["id"], f["empfaenger_id"]))
        con.executemany("INSERT INTO regel_tag (regel_id, tag_id) VALUES (?, ?)",
                        [(f["id"], t) for t in f.get("tag_ids", ())])
    elif objekt == "verdacht":
        con.execute("INSERT INTO dublettenverdacht (id, buchung_id, grund, status, erstellt_am) VALUES (?, ?, ?, ?, ?)",
                    (f["id"], f["buchung_id"], f["grund"], f["status"], f["erstellt_am"]))
        con.executemany("INSERT INTO verdacht_kandidat (verdacht_id, buchung_id) VALUES (?, ?)",
                        [(f["id"], b) for b in f["kandidat_ids"]])
    elif objekt == "abstimmung":
        con.execute("INSERT INTO abstimmung (id, konto_id, stichtag, saldo, erstellt_am) VALUES (?, ?, ?, ?, ?)",
                    (f["id"], f["konto_id"], f["stichtag"], f["saldo"], f["erstellt_am"]))
    elif objekt == "vorlage":
        vorlagen.einfuegen(con, f)
    elif objekt == "kredit":
        kredite.einfuegen(con, f)
    elif objekt == "postfach":
        mail.einfuegen(con, f)
    elif objekt == "dokument":
        dokumente.einfuegen(con, f)
    elif objekt == "erwartung":
        erwartung.einfuegen(con, f)


def _eintraege_von(con, aid: int) -> list[dict]:
    """Einträge einer Änderung mit vollständigen (internen) Formen für Rückgängig/Wiederholen."""
    aenderung_lesen(con, aid)  # 404
    return [{"objekt": e["objekt"], "objekt_id": e["objekt_id"], "art": e["art"],
             "vorher": None if e["vorher"] is None else json.loads(e["vorher"]),
             "nachher": None if e["nachher"] is None else json.loads(e["nachher"])}
            for e in con.execute("SELECT * FROM aenderung_eintrag WHERE aenderung_id = ? ORDER BY position", (aid,))]


def _schritt(con, aid: int) -> set[tuple[str, int]]:
    """Macht eine Änderung auf dem aktuellen Zwischenstand rückgängig (6.1 Schritte 3–4)."""
    eintraege = _eintraege_von(con, aid)
    je_objekt: dict[str, list[dict]] = defaultdict(list)
    for e in eintraege:
        je_objekt[e["objekt"]].append(e)
    for objekt, es in je_objekt.items():
        aktuell = formen(con, objekt, [e["objekt_id"] for e in es])
        for e in es:
            if aktuell.get(e["objekt_id"]) != e["nachher"]:
                raise _konflikt("Eine spätere Änderung hat dasselbe Objekt verändert.")
    schritt = {(e["objekt"], e["objekt_id"]) for e in eintraege}
    for e in eintraege:
        if e["nachher"] is None:
            continue
        if e["objekt"] == "tag" and e["vorher"] is not None:
            # Umbenennen zurücknehmen: Zeile bleibt (Zuordnungen zu Buchungen), Name erst vorläufig freigeben.
            con.execute("UPDATE tag SET name_cf = ? WHERE id = ?", (f"\x00{e['objekt_id']}", e["objekt_id"]))
            continue
        if e["objekt"] == "dokument" and e["vorher"] is not None:
            continue  # Umbenennen zurücknehmen: Zeile und Verknüpfungen bleiben (D-135)
        _entfernen(con, e["objekt"], e["objekt_id"], schritt)
    for objekt in _EINFUEGEN:
        for e in je_objekt.get(objekt, []):
            v = e["vorher"]
            if v is None:
                continue
            if objekt == "tag" and e["nachher"] is not None:
                con.execute("UPDATE tag SET name = ?, name_cf = ?, extern_id = ? WHERE id = ?",
                            (v["name"], v["name"].casefold(), v["extern_id"], v["id"]))
                continue
            if objekt == "dokument" and e["nachher"] is not None:
                dokumente.zuruecksetzen(con, v)
                continue
            _einfuegen(con, objekt, v)
    r = con.execute("SELECT kennungen_neu, kennungen_weg FROM aenderung WHERE id = ?", (aid,)).fetchone()
    con.executemany("DELETE FROM sync_kennung WHERE kennung = ?", [(k,) for k in json.loads(r["kennungen_neu"])])
    con.executemany("INSERT OR IGNORE INTO sync_kennung (kennung) VALUES (?)",
                    [(k,) for k in json.loads(r["kennungen_weg"])])
    return schritt


def _fehlt(con, sql: str) -> bool:
    return con.execute(sql + " LIMIT 1").fetchone() is not None


def bezuege_pruefen(con) -> None:
    """protokoll.md 6.1 Schritt 5 auf dem gesamten Buchbestand."""
    pruefungen = (
        "SELECT 1 FROM split s WHERE NOT EXISTS (SELECT 1 FROM konto k WHERE k.id = s.konto_id)",
        "SELECT 1 FROM split s WHERE s.abstimmung_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM abstimmung a WHERE a.id = s.abstimmung_id)",
        "SELECT 1 FROM split s WHERE NOT EXISTS (SELECT 1 FROM buchung b WHERE b.id = s.buchung_id)",
        "SELECT 1 FROM buchung b WHERE b.empfaenger_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM empfaenger e WHERE e.id = b.empfaenger_id)",
        "SELECT 1 FROM buchung_tag bt WHERE NOT EXISTS (SELECT 1 FROM tag t WHERE t.id = bt.tag_id)",
        "SELECT 1 FROM empfaenger_tag et WHERE NOT EXISTS (SELECT 1 FROM tag t WHERE t.id = et.tag_id)",
        "SELECT 1 FROM konto k WHERE k.eltern_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM konto e WHERE e.id = k.eltern_id)",
        "SELECT 1 FROM regel r WHERE r.kategorie_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM konto k WHERE k.id = r.kategorie_id)",
        "SELECT 1 FROM regel_tag rt WHERE NOT EXISTS (SELECT 1 FROM tag t WHERE t.id = rt.tag_id)",
        "SELECT 1 FROM vorschlag v WHERE v.regel_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM regel r WHERE r.id = v.regel_id)",
        "SELECT 1 FROM empfaenger e WHERE e.standardkategorie_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM konto k WHERE k.id = e.standardkategorie_id)",
        "SELECT 1 FROM abstimmung a WHERE NOT EXISTS (SELECT 1 FROM konto k WHERE k.id = a.konto_id)",
        "SELECT 1 FROM dublettenverdacht d WHERE d.status = 'offen'"
        " AND NOT EXISTS (SELECT 1 FROM buchung b WHERE b.id = d.buchung_id)",
        "SELECT 1 FROM dublettenverdacht d JOIN verdacht_kandidat vk ON vk.verdacht_id = d.id"
        " WHERE d.status = 'offen' AND NOT EXISTS (SELECT 1 FROM buchung b WHERE b.id = vk.buchung_id)",
    )
    pruefungen += kredite.BEZUG_SQL  # M5 (protokoll.md 11.1)
    pruefungen += dokumente.BEZUG_SQL  # D-123
    for sql in pruefungen:
        if _fehlt(con, sql):
            raise _konflikt("Der wiederhergestellte Zustand verweist auf nicht mehr vorhandene Objekte.")
    konten = {r["id"] for r in con.execute("SELECT id FROM konto")}
    for r in con.execute("SELECT bedingungen FROM regel"):
        if regeln.konto_verweise(json.loads(r["bedingungen"])) - konten:
            raise _konflikt("Eine Regel verweist auf ein nicht mehr vorhandenes Konto.")
    for v in vorlagen.vorlagen_liste(con):  # M4 (protokoll.md 9.1)
        if any(t["kategorie_id"] not in konten for t in v["teile"]) or any(
                b["feld"] == "konto_id" and b["wert"] not in konten for b in v["bedingungen"]):
            raise _konflikt("Eine Split-Vorlage verweist auf ein nicht mehr vorhandenes Konto.")
    eltern = {r["id"]: r["eltern_id"] for r in con.execute("SELECT id, eltern_id FROM konto")}
    for k in eltern:
        gesehen, e = {k}, eltern[k]
        while e is not None:
            if e in gesehen:
                raise _konflikt("Die Kontenhierarchie enthielte einen Zyklus.")
            gesehen.add(e)
            e = eltern.get(e)


def rueckgaengig(con, ids: list[int], zeitpunkt: str, ohne_wirkung_fehler: bool = False) -> dict:
    """Macht die Änderungen ``ids`` (alle wirksam) als eine neue Änderung rückgängig (6.1, 6.2)."""
    try:
        with protokolliert(con, "rueckgaengig", "rueckgaengig", zeitpunkt) as k:
            con.execute("PRAGMA defer_foreign_keys = ON")
            erlaubt: set[tuple[str, int]] = set()
            for aid in sorted(ids, reverse=True):
                erlaubt |= _schritt(con, aid)
            _sicherung_nach_rueckgaengig(con, ids, k)
            _sync_zustand_nach_rueckgaengig(con, ids)
            bezuege_pruefen(con)
            k.rueckgaengig_von = sorted(ids)

            def pruefen(eintraege: list[dict]) -> None:
                if ohne_wirkung_fehler and not eintraege:
                    # Rückgängig bis ohne Nettowirkung (E-190): keine Änderung, Transaktion verworfen
                    raise ApiFehler(409, "bereits_rueckgaengig", "Seit dieser Änderung ist nichts mehr wirksam.")
                if any((e["objekt"], e["objekt_id"]) not in erlaubt for e in eintraege):
                    raise _konflikt("Rückgängig würde Objekte außerhalb der Änderung verändern.")
            k.pruefung = pruefen
    except sqlite3.IntegrityError:
        raise _konflikt("Der wiederhergestellte Zustand verletzt eine Eindeutigkeits- oder Bezugsregel.") from None
    return aenderung_lesen(con, k.aenderung_id)


def _sync_zustand_nach_rueckgaengig(con, ids: list[int]) -> None:
    """protokoll.md 6.4: Entfernt eine rückgängig gemachte Kontozuordnung ein Konto, entfällt dessen Eintrag in
    /api/sync/konten – außer die Zuordnung hat ein gelöschtes Bankkonto wiederhergestellt
    (synchronisation.md 16.2 Regel 3); dann bleibt er (Status konto_fehlt, ohne Entscheidung)."""
    for aid in ids:
        r = con.execute("SELECT aktion FROM aenderung WHERE id = ?", (aid,)).fetchone()
        if r is None or r["aktion"] != "sync_kontozuordnung":
            continue
        wieder = {z["iban"] for z in con.execute("SELECT iban FROM sync_wiederherstellung WHERE aenderung_id = ?",
                                                 (aid,))}
        for e in _eintraege_von(con, aid):
            if e["objekt"] != "konto" or e["art"] != "angelegt" or not e["nachher"].get("iban"):
                continue
            kid, iban = e["objekt_id"], e["nachher"]["iban"]
            if con.execute("SELECT 1 FROM konto WHERE id = ?", (kid,)).fetchone():
                continue
            if iban in wieder:
                con.execute("UPDATE sync_konto_zustand SET entscheidung = NULL, entscheidung_buchungen = NULL"
                            " WHERE iban = ?", (iban,))
            else:
                con.execute("DELETE FROM sync_konto_zustand WHERE iban = ? AND konto_id = ?", (iban, kid))


# ------------------------------------------------ M9: Zustand je Bankkonto beim Einspielen (protokoll.md 10.2)
_SYNC_SPALTEN = ("iban", "konto_id", "letzter_abruf_bis", "letzter_erfolg_am", "entscheidung",
                 "entscheidung_buchungen")


def sync_zustand_lesen(con) -> list[dict]:
    """Gespeicherter Zustand je Bankkonto (Rohform, ohne abgeleiteten Status), nach IBAN."""
    return [{c: r[c] for c in _SYNC_SPALTEN}
            for r in con.execute(f"SELECT {', '.join(_SYNC_SPALTEN)} FROM sync_konto_zustand ORDER BY iban")]


def sync_zustand_setzen(con, zeilen: list[dict]) -> None:
    con.execute("DELETE FROM sync_konto_zustand")
    con.executemany(f"INSERT INTO sync_konto_zustand ({', '.join(_SYNC_SPALTEN)})"
                    f" VALUES ({', '.join('?' * len(_SYNC_SPALTEN))})",
                    [tuple(z[c] for c in _SYNC_SPALTEN) for z in zeilen])


def sync_zustand_vermerken(con, aid: int, vorher: list[dict], nachher: list[dict]) -> None:
    con.execute("INSERT INTO sicherung_zustand (aenderung_id, vorher, nachher) VALUES (?, ?, ?)",
                (aid, json.dumps(vorher, ensure_ascii=False), json.dumps(nachher, ensure_ascii=False)))


def _sicherung_nach_rueckgaengig(con, ids: list[int], k: Kontext) -> None:
    """protokoll.md 10.2: Rückgängig (und Wiederholen) einer Änderung mit vermerktem Bankkonto-Zustand
    (``sicherung_einspielen`` bzw. deren Rückgängig) setzt den Zustand je Bankkonto auf den Stand davor; die neue
    Änderung vermerkt ihrerseits vorher/nachher, damit ihr Rückgängig (Wiederholen) ihn wieder herstellt."""
    vermerkt = {}
    for aid in ids:
        r = con.execute("SELECT vorher FROM sicherung_zustand WHERE aenderung_id = ?", (aid,)).fetchone()
        if r is not None:
            vermerkt[aid] = json.loads(r["vorher"])
    if not vermerkt:
        return
    vorher = sync_zustand_lesen(con)
    for aid in sorted(vermerkt, reverse=True):
        sync_zustand_setzen(con, vermerkt[aid])
    nachher = sync_zustand_lesen(con)
    k.danach.append(lambda neu: sync_zustand_vermerken(con, neu, vorher, nachher))


def _wirksam(con, aid: int) -> bool:
    r = con.execute("SELECT rueckgaengig_durch FROM aenderung WHERE id = ?", (aid,)).fetchone()
    return r is not None and r["rueckgaengig_durch"] is None


def einzeln_rueckgaengig(con, aid: int, zeitpunkt: str) -> dict:
    aenderung_lesen(con, aid)  # 404
    if not _wirksam(con, aid):
        raise ApiFehler(409, "bereits_rueckgaengig", "Die Änderung ist bereits rückgängig gemacht.")
    return rueckgaengig(con, [aid], zeitpunkt)


def mehrere_rueckgaengig(con, d: dict, zeitpunkt: str) -> dict:
    if "aenderung_ids" in d:
        ids = d["aenderung_ids"]
        vorhanden = set()
        for teil in buch._stueckweise(sorted(set(ids))):
            vorhanden |= {r["id"] for r in con.execute(
                f"SELECT id FROM aenderung WHERE id IN ({buch._platzhalter(len(teil))})",
                [buch.sichere_id(x) for x in teil])}
        fehlend = sorted(set(ids) - vorhanden)
        if fehlend:
            raise ApiFehler(422, "referenz_unbekannt", "Unbekannte Änderungen.", {"aenderung_ids": fehlend})
        nicht = sorted(a for a in ids if not _wirksam(con, a))
        if nicht:
            raise ApiFehler(409, "bereits_rueckgaengig", "Einige Änderungen sind bereits rückgängig gemacht.",
                            {"aenderung_ids": nicht})
        return rueckgaengig(con, ids, zeitpunkt)
    if "bis_id" in d:
        return bis_rueckgaengig(con, d["bis_id"], zeitpunkt)
    zeilen = con.execute("SELECT id, rueckgaengig_durch FROM aenderung WHERE gruppe = ?", (d["gruppe"],)).fetchall()
    if not zeilen:
        raise ApiFehler(422, "referenz_unbekannt", "Keine Änderung mit dieser Gruppe.")
    ids = [z["id"] for z in zeilen if z["rueckgaengig_durch"] is None]
    if not ids:
        raise ApiFehler(409, "bereits_rueckgaengig", "Alle Änderungen dieser Gruppe sind bereits rückgängig gemacht.")
    return rueckgaengig(con, ids, zeitpunkt)


def bis_menge(con, bis_id: int) -> list[int]:
    """Rückgängig bis (D-108): Änderungen, die nacheinander (absteigend) zurückzunehmen sind, damit der Buchbestand
    wieder so ist wie unmittelbar vor ``bis_id``. Von der neuesten Änderung abwärts wird jede Änderung
    ``k >= bis_id`` gewählt, die im Zwischenstand nach den bereits gewählten Schritten wirksam ist; die
    Wirksamkeit (6.5) wird dabei im Speicher genauso fortgeschrieben wie von ``_durch_setzen``. Wird eine
    Rückgängig-Änderung gewählt, wirken ihre Ziele wieder: Ziele ``>= bis_id`` werden danach ebenfalls gewählt,
    ältere bleiben wiederhergestellt. Sich aufhebende Paare erscheinen in ``rueckgaengig_von``, ändern aber die
    Einträge (Nettowirkung) nicht."""
    zeilen = con.execute("SELECT id, rueckgaengig_von, rueckgaengig_durch FROM aenderung WHERE id >= ?"
                         " ORDER BY id DESC", (bis_id,)).fetchall()
    von = {z["id"]: json.loads(z["rueckgaengig_von"]) for z in zeilen}
    durch: dict[int, int | None] = {z["id"]: z["rueckgaengig_durch"] for z in zeilen}

    def setzen(aid: int, wert: int | None) -> None:
        if aid not in durch or durch[aid] == wert:
            return
        war, ist = durch[aid] is None, wert is None
        durch[aid] = wert
        if war != ist:
            ziele = von[aid]
            for k in (sorted(ziele, reverse=True) if ist else sorted(ziele)):
                setzen(k, aid if ist else None)

    neu = 0  # Platzhalter für die entstehende Änderung
    menge: list[int] = []
    for z in zeilen:
        k = z["id"]
        if durch[k] is None:
            menge.append(k)
            setzen(k, neu)
    return menge


def bis_rueckgaengig(con, bis_id: int, zeitpunkt: str) -> dict:
    aenderung_lesen(con, bis_id)  # 404
    menge = bis_menge(con, bis_id)
    if not menge:
        raise ApiFehler(409, "bereits_rueckgaengig", "Seit dieser Änderung ist nichts mehr wirksam.")
    return rueckgaengig(con, menge, zeitpunkt, ohne_wirkung_fehler=True)


__all__: list[Any] = ["protokolliert", "ausfuehren", "rueckgaengig", "aenderungen_liste", "aenderung_lesen"]
