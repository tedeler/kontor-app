"""Datensicherung und Wiederherstellung (Meilenstein 9, sicherung.md, protokoll.md 10, python-api.md 11).

Eine Sicherung ist eine ZIP-Datei mit genau ``manifest.json`` und ``kontor.sqlite``. Die SQLite-Datei hat ein
eigenes, schmales Schema (``SPALTEN``, Version ``SCHEMAVERSION``): je Tabelle des Buchbestands genau die
fachlichen Spalten, dazu alle gemerkten Umsatzkennungen, der Zustand je Bankkonto und die ID-Zähler. Sie wird
vollständig im Arbeitsspeicher erzeugt (``sqlite3.Connection.serialize``) und nie auf dem Server abgelegt.

Einspielen:

1. Die hochgeladene Datei wird in der festen Reihenfolge von sicherung.md 5.1 geprüft. Die Datenbank wird nur
   im Arbeitsspeicher geöffnet (``deserialize``), ihr Schema muss exakt ``SPALTEN`` entsprechen (keine Views,
   Trigger, zusätzlichen Tabellen oder Spalten); gelesen werden nur bekannte Tabellen und Spalten.
2. Die gelesenen Zeilen werden in eine leere Datenbank mit dem vollständigen App-Schema im Arbeitsspeicher
   geladen. Dort werden Eindeutigkeit, Bezüge und Invarianten geprüft und die Protokollformen mit denselben
   Funktionen berechnet, die auch die REST-Schnittstelle verwendet; daraus folgen Anzahl und Inhaltsprüfsumme.
3. Das eigentliche Einspielen läuft in ``protokoll.protokolliert`` (eine Transaktion, eine Änderung
   ``sicherung_einspielen`` mit der Nettowirkung). Gemerkte Kennungen laufen durch die Protokoll-Trigger, der
   Zustand je Bankkonto wird vorher/nachher in ``sicherung_zustand`` vermerkt (für Rückgängig, protokoll.md 10.2).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import io
import json
import os
import pathlib
import re
import tempfile
import sqlite3
import zipfile
import zlib
from collections.abc import Callable, Iterable
from typing import Any

from . import __version__, belegregeln, buch, db, dokumente, erstattung, erwartung, kompression, kontonamen, kredite, mail, pflege, protokoll, regeln, vorlagen
from .config import KontorConfig
from .text import ekey
from .validierung import ApiFehler, datum_gueltig

FORMAT = "kontor-sicherung"
FORMATVERSION = 1
SCHEMAVERSION = 17   # 17 (D-380): Einstellung ``paperless_regelwerk``
OBJEKTE = protokoll.OBJEKTE
# Objektarten aus M9 (immer in ``anzahl``) und ab M5 nur bei Vorhandensein (sicherung.md 2.5, E-109)
OBJEKTE_IMMER = ("konto", "empfaenger", "tag", "buchung", "regel", "verdacht", "abstimmung", "vorlage")
OBJEKTE_OPTIONAL = ("kredit", "postfach", "dokument", "erwartung")
NAMEN = ("manifest.json", "kontor.sqlite")
MAX_ENTPACKT = 4 * 1024 ** 3  # Schutz gegen ZIP-Bomben (sicherung.md 8: mindestens 1 GiB)
MAX_MANIFEST = 1024 ** 2

# Objektarten je Schemaversion der Sicherungsdatei (für spätere Meilensteine, sicherung.md 2.3, 3.4).
OBJEKTE_JE_VERSION = {1: OBJEKTE_IMMER, 2: OBJEKTE_IMMER + ("kredit",), 3: OBJEKTE_IMMER + ("kredit", "postfach"),
                      4: OBJEKTE_IMMER + ("kredit", "postfach", "dokument"), 5: OBJEKTE, 6: OBJEKTE, 7: OBJEKTE, 8: OBJEKTE, 9: OBJEKTE, 10: OBJEKTE, 11: OBJEKTE, 12: OBJEKTE, 13: OBJEKTE, 14: OBJEKTE, 15: OBJEKTE, 16: OBJEKTE, 17: OBJEKTE}
# Tabellen, die erst ab einer Schemaversion der Sicherungsdatei existieren (ältere Sicherungen: leer, 3.4)
TABELLEN_AB = {"kredit": 2, "kredit_zuordnung": 2, "kredit_abgleich": 2, "postfach": 3,
               "dokument_inhalt": 4, "dokument": 4, "dokument_buchung": 4, "erwartung": 5,
               "empfaenger_wiederkehrend": 6, "empfaenger_tag": 7,
               "regel_automatisch": 8, "empfaenger_lernregel_sperre": 8, "regel_tag": 9,
               "erwartung_wiederholung": 10, "einstellung": 11, "konto_inhaber": 12,
               "buchung_kommentar": 13, "dokument_paperless": 14, "erwartung_erstattung": 15,
               "buchung_kette": 16}
# Schemaversion 11 (D-302): Einstellungen der Instanz aus ``meta``, die zum fachlichen Zustand gehören
EINSTELLUNGEN = ("lern_regeln_automatisch", "lern_schwelle_promille", "wk_filter_modus", "wk_filter_toleranz", belegregeln.META)

# Tabellen der Sicherungsdatei (Schemaversion 1): Name → [(Spalte, Typ, nullbar)]. Die Namen entsprechen den
# Tabellen der App-Datenbank; ``id_zaehler`` hält die höchste je vergebene ID je Objektart (auch Splits).
SPALTEN: dict[str, list[tuple[str, str, bool]]] = {
    "konto": [("id", "int", False), ("name", "str", False), ("art", "str", False), ("eltern_id", "int", True),
              ("iban", "str", True), ("geschlossen", "bool", False), ("eroeffnet_am", "str", True),
              ("notiz", "str", False), ("extern_id", "str", True)],
    "empfaenger": [("id", "int", False), ("name", "str", False), ("extern_id", "str", True),
                   ("standardkategorie_id", "int", True)],
    "empfaenger_alias": [("empfaenger_id", "int", False), ("alias", "str", False)],
    "empfaenger_tag": [("empfaenger_id", "int", False), ("tag_id", "int", False)],
    "tag": [("id", "int", False), ("name", "str", False), ("extern_id", "str", True)],
    "buchung": [("id", "int", False), ("datum", "str", False), ("empfaenger_id", "int", True),
                ("verwendungszweck", "str", False), ("status", "str", False), ("gegen_iban", "str", True)],
    "split": [("id", "int", False), ("buchung_id", "int", False), ("position", "int", False),
              ("konto_id", "int", False), ("betrag", "int", False), ("memo", "str", False),
              ("abstimmung_id", "int", True)],
    "buchung_tag": [("buchung_id", "int", False), ("tag_id", "int", False)],
    "buchung_extern": [("buchung_id", "int", False), ("extern_id", "str", False)],
    "vorschlag": [("buchung_id", "int", False), ("kategorie_id", "int", False), ("regel_id", "int", True),
                  ("quelle", "str", False), ("vorher_konto_id", "int", False), ("sicherheit", "int", True)],
    "regel": [("id", "int", False), ("name", "str", False), ("aktiv", "bool", False), ("prioritaet", "int", False),
              ("kategorie_id", "int", True), ("bedingungen", "str", False)],   # ab 9 (D-215): Kategorie optional
    "dublettenverdacht": [("id", "int", False), ("buchung_id", "int", False), ("grund", "str", False),
                          ("status", "str", False), ("erstellt_am", "str", False)],
    "verdacht_kandidat": [("verdacht_id", "int", False), ("buchung_id", "int", False)],
    "abstimmung": [("id", "int", False), ("konto_id", "int", False), ("stichtag", "str", False),
                   ("saldo", "int", False), ("erstellt_am", "str", False)],
    "vorlage": [("id", "int", False), ("name", "str", False), ("aktiv", "bool", False), ("prioritaet", "int", False),
                ("bedingungen", "str", False), ("teile", "str", False)],
    "sync_kennung": [("kennung", "str", False)],
    "sync_konto_zustand": [("iban", "str", False), ("konto_id", "int", False), ("letzter_abruf_bis", "str", True),
                           ("letzter_erfolg_am", "str", True), ("entscheidung", "str", True),
                           ("entscheidung_buchungen", "str", True)],
    "id_zaehler": [("objekt", "str", False), ("hoechste_id", "int", False)],
    # Schemaversion 2 (M5): Kredite mit Zuordnungen und Jahresabgleichen
    "kredit": [("id", "int", False), ("name", "str", False), ("konto_id", "int", False),
               ("zahlungskonto_id", "int", False), ("zins_konto_id", "int", False), ("restschuld", "int", False),
               ("stand_datum", "str", False), ("sollzins", "int", False), ("zinsmethode", "str", False),
               ("rate", "int", False), ("erste_faelligkeit", "str", False), ("sondertilgungen", "str", False),
               ("bedingungen", "str", False), ("aktiv", "bool", False)],
    "kredit_zuordnung": [("kredit_id", "int", False), ("faelligkeit", "str", False), ("buchung_id", "int", False)],
    "kredit_abgleich": [("kredit_id", "int", False), ("jahr", "int", False), ("restschuld", "int", False),
                        ("zinsen", "int", False), ("buchung_id", "int", True)],
    # Schemaversion 3 (M6): Postfächer ohne Anmeldung, Tokens, Spiegel und Betriebszustand (sicherung.md 2.6)
    "postfach": [("id", "int", False), ("adresse", "str", False), ("bezeichnung", "str", False),
                 ("ordner", "str", False), ("absender_filter", "str", False), ("aktiv", "bool", False)],
    # Schemaversion 4 (Dokumente, D-123): nur Inhalte, die ein Dokument braucht
    "dokument_inhalt": [("sha256", "str", False), ("inhalt", "bytes", False)],
    "dokument": [("id", "int", False), ("dateiname", "str", False), ("mime_typ", "str", False),
                 ("groesse", "int", False), ("sha256", "str", True), ("quelle", "str", False),
                 ("erstellt_am", "str", False)],
    "dokument_buchung": [("dokument_id", "int", False), ("buchung_id", "int", False)],
    # Schemaversion 5 (Mail-Abgleich, D-128): erwartete Zahlungen; Mails selbst bleiben Betriebszustand
    "erwartung": [("id", "int", False), ("grund", "str", False), ("richtung", "str", False),
                  ("anbieter", "str", True), ("schluessel", "str", True), ("kennung", "str", False),
                  ("referenz", "str", False), ("haendler", "str", False), ("beschreibung", "str", False),
                  ("betrag", "int", False), ("gesamt", "int", False), ("guthaben", "int", False),
                  ("datum", "str", False), ("frist", "str", False), ("zustand", "str", False),
                  ("bezug_id", "int", True), ("buchung_ids", "str", False), ("mails", "str", False),
                  ("dokument_ids", "str", False), ("erstellt_am", "str", False)],
    # Schemaversion 6 (D-137): Betragsfilter wiederkehrender Buchungen je Empfänger
    "empfaenger_wiederkehrend": [("empfaenger_id", "int", False), ("modus", "str", False),
                                 ("toleranz_prozent", "int", True), ("mindestbetrag", "int", True)],
    # Schemaversion 8 (D-179): automatisch angelegte Regeln und Sperre je Empfänger
    "regel_automatisch": [("regel_id", "int", False), ("empfaenger_id", "int", False)],
    "empfaenger_lernregel_sperre": [("empfaenger_id", "int", False)],
    # Schemaversion 9 (D-215): Tags, die eine Regel vergibt
    "regel_tag": [("regel_id", "int", False), ("tag_id", "int", False)],
    # Schemaversion 10 (D-238): Wiederholung geplanter Zahlungen
    "erwartung_wiederholung": [("erwartung_id", "int", False), ("rhythmus", "str", False), ("tag", "int", False),
                               ("bis", "str", True), ("vorgaenger_id", "int", True)],
    # Schemaversion 11 (D-302): Einstellungen (Werte aus ``meta``, nur die Schlüssel aus ``EINSTELLUNGEN``)
    "einstellung": [("schluessel", "str", False), ("wert", "str", False)],
    # Schemaversion 12 (D-312): Inhaber eines Bestandskontos (Teil der Objektart ``konto``)
    "konto_inhaber": [("konto_id", "int", False), ("vorname", "str", False), ("nachname", "str", False)],
    # Schemaversion 13 (D-354): Kommentare an Buchungen (Teil der Objektart ``buchung``)
    "buchung_kommentar": [("id", "int", False), ("buchung_id", "int", False), ("person", "str", False),
                          ("text", "str", False), ("erstellt_am", "str", False), ("geaendert_am", "str", True)],
    # Schemaversion 14 (D-357): Verweise auf Dokumente in Paperless (Teil der Objektart ``dokument``)
    "dokument_paperless": [("dokument_id", "int", False), ("paperless_id", "int", False)],
    # Schemaversion 15 (D-359): Auslagen und Kategorie erwarteter Erstattungen (Teil der Objektart ``erwartung``)
    "erwartung_erstattung": [("erwartung_id", "int", False), ("auslage_ids", "str", False),
                             ("kategorie_id", "int", True)],
    # Schemaversion 16 (D-377): Ketten zusammengehöriger Buchungen (Teil der Objektart ``buchung``)
    "buchung_kette": [("buchung_id", "int", False), ("kette_id", "str", False)],
}
_ORDNUNG = {
    "split": "buchung_id, position, id",     "empfaenger_alias": "empfaenger_id, alias",
    "empfaenger_wiederkehrend": "empfaenger_id", "empfaenger_tag": "empfaenger_id, tag_id",
    "erwartung_wiederholung": "erwartung_id", "erwartung_erstattung": "erwartung_id", "einstellung": "schluessel", "konto_inhaber": "konto_id",
    "regel_automatisch": "regel_id", "empfaenger_lernregel_sperre": "empfaenger_id", "regel_tag": "regel_id, tag_id",
    "buchung_tag": "buchung_id, tag_id", "buchung_kommentar": "id", "buchung_kette": "buchung_id", "buchung_extern": "buchung_id, extern_id",
    "vorschlag": "buchung_id", "verdacht_kandidat": "verdacht_id, buchung_id", "sync_kennung": "kennung",
    "sync_konto_zustand": "iban", "id_zaehler": "objekt",
    "kredit_zuordnung": "kredit_id, faelligkeit", "kredit_abgleich": "kredit_id, jahr",
    "dokument_inhalt": "sha256", "dokument_buchung": "dokument_id, buchung_id",
    "dokument_paperless": "dokument_id",
}
_SCHLUESSEL = {"empfaenger_alias": "PRIMARY KEY (empfaenger_id, alias)",
               "empfaenger_wiederkehrend": "PRIMARY KEY (empfaenger_id)",
               "erwartung_wiederholung": "PRIMARY KEY (erwartung_id)",
               "erwartung_erstattung": "PRIMARY KEY (erwartung_id)",
               "einstellung": "PRIMARY KEY (schluessel)",
               "konto_inhaber": "PRIMARY KEY (konto_id)",
               "regel_automatisch": "PRIMARY KEY (regel_id)",
               "regel_tag": "PRIMARY KEY (regel_id, tag_id)",
               "empfaenger_lernregel_sperre": "PRIMARY KEY (empfaenger_id)",
               "empfaenger_tag": "PRIMARY KEY (empfaenger_id, tag_id)",
               "buchung_tag": "PRIMARY KEY (buchung_id, tag_id)",
               "buchung_kette": "PRIMARY KEY (buchung_id)",
               "buchung_extern": "PRIMARY KEY (extern_id)", "verdacht_kandidat": "PRIMARY KEY (verdacht_id, buchung_id)",
               "vorschlag": "PRIMARY KEY (buchung_id)", "sync_kennung": "PRIMARY KEY (kennung)",
               "sync_konto_zustand": "PRIMARY KEY (iban)", "id_zaehler": "PRIMARY KEY (objekt)",
               "kredit_zuordnung": "PRIMARY KEY (kredit_id, faelligkeit)",
               "kredit_abgleich": "PRIMARY KEY (kredit_id, jahr)",
               "dokument_inhalt": "PRIMARY KEY (sha256)", "dokument_buchung": "PRIMARY KEY (dokument_id, buchung_id)",
               "dokument_paperless": "PRIMARY KEY (dokument_id)"}
# Buchbestand (ohne Kennungen, Bankkonto-Zustand, Zähler) in Einfügereihenfolge.
BUCH_TABELLEN = ("konto", "konto_inhaber", "empfaenger", "empfaenger_alias", "empfaenger_wiederkehrend", "empfaenger_lernregel_sperre",
                 "tag", "empfaenger_tag", "regel", "regel_automatisch", "regel_tag", "abstimmung", "buchung", "split",
                 "buchung_tag", "buchung_kommentar", "buchung_kette", "buchung_extern", "vorschlag", "dublettenverdacht", "verdacht_kandidat", "vorlage",
                 "kredit", "kredit_zuordnung", "kredit_abgleich", "postfach", "dokument_inhalt", "dokument",
                 "dokument_paperless", "dokument_buchung", "erwartung", "erwartung_wiederholung", "erwartung_erstattung")
# Objektart (bzw. "split") → Tabelle der App-Datenbank mit AUTOINCREMENT-Zähler.
ZAEHLER = {"konto": "konto", "empfaenger": "empfaenger", "tag": "tag", "buchung": "buchung", "split": "split",
           "regel": "regel", "verdacht": "dublettenverdacht", "abstimmung": "abstimmung", "vorlage": "vorlage",
           "kredit": "kredit", "postfach": "postfach", "dokument": "dokument", "erwartung": "erwartung",
           "kommentar": "buchung_kommentar"}   # D-354: Kommentar-IDs bleiben über Rückgängig hinweg eindeutig

_SHA = re.compile(r"^[0-9a-f]{64}$")
_ZEIT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
MANIFEST_FELDER = ("format", "formatversion", "erstellt", "modus", "app_version", "schemaversion", "anzahl",
                   "inhalt_sha256", "datenbank_sha256")


def _ddl() -> str:
    teile = []
    for tabelle, spalten in SPALTEN.items():
        defs = []
        for name, typ, nullbar in spalten:
            sql_typ = {"str": "TEXT", "bytes": "BLOB"}.get(typ, "INTEGER")
            if name == "id" and tabelle not in _SCHLUESSEL:
                defs.append("id INTEGER PRIMARY KEY")
                continue
            defs.append(f"{name} {sql_typ}{'' if nullbar else ' NOT NULL'}")
        if tabelle in _SCHLUESSEL:
            defs.append(_SCHLUESSEL[tabelle])
        teile.append(f"CREATE TABLE {tabelle} ({', '.join(defs)});")
    return "\n".join(teile)


def _zeit(z: dt.datetime) -> str:
    return z.astimezone(dt.timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def inhalt_sha256(formen: dict[str, dict[int, dict]], arten) -> str:
    """sicherung.md 3.3: SHA-256 der kanonischen JSON-Form aller Protokollformen je Objektart."""
    inhalt = {o: [formen.get(o, {})[i] for i in sorted(formen.get(o, {}))] for o in arten}
    text = json.dumps(inhalt, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def vorhandene_arten(formen: dict[str, dict[int, dict]]) -> tuple[str, ...]:
    """Objektarten von ``anzahl``/``inhalt``: die aus M9 immer, ab M5 nur bei Vorhandensein (sicherung.md 2.5)."""
    return tuple(o for o in OBJEKTE if o in OBJEKTE_IMMER or formen.get(o))


def alle_formen(con) -> dict[str, dict[int, dict]]:
    """Protokollformen des gesamten Buchbestands (je Objektart: ID → Form)."""
    tabellen = {"konto": "konto", "empfaenger": "empfaenger", "tag": "tag", "buchung": "buchung", "regel": "regel",
                "verdacht": "dublettenverdacht", "abstimmung": "abstimmung", "vorlage": "vorlage", "kredit": "kredit",
                "postfach": "postfach", "dokument": "dokument", "erwartung": "erwartung"}
    aus = {}
    for o in OBJEKTE:
        ids = [r[0] for r in con.execute(f"SELECT id FROM {tabellen[o]} ORDER BY id")]
        aus[o] = {i: protokoll.aussen(o, f) for i, f in protokoll.formen(con, o, ids).items()}
    return aus


# ================================================================ Erstellen


def einstellungen_lesen(con) -> list[tuple[str, str]]:
    """D-302: gesetzte Einstellungen der Instanz (Tabelle ``einstellung`` der Sicherungsdatei)."""
    ph = ", ".join("?" * len(EINSTELLUNGEN))
    return [(r[0], r[1]) for r in con.execute(
        f"SELECT schluessel, wert FROM meta WHERE schluessel IN ({ph}) ORDER BY schluessel", EINSTELLUNGEN)]


def einstellungen_setzen(con, zeilen: list[tuple[str, str]], schemaversion: int = SCHEMAVERSION) -> None:
    """D-302: Einstellungen aus einer Sicherung ab Schemaversion 11 übernehmen (fehlende entfallen). Das Regelwerk für Paperless
    kennen Sicherungen erst ab 17; ältere lassen es stehen (D-380)."""
    bekannt = [k for k in EINSTELLUNGEN if k != belegregeln.META or schemaversion >= 17]
    ph = ", ".join("?" * len(bekannt))
    con.execute(f"DELETE FROM meta WHERE schluessel IN ({ph})", bekannt)
    con.executemany("INSERT INTO meta (schluessel, wert) VALUES (?, ?)", zeilen)


def _zaehler_lesen(con) -> dict[str, int]:
    seq = {r[0]: r[1] for r in con.execute("SELECT name, seq FROM sqlite_sequence")}
    aus = {}
    for o, tabelle in ZAEHLER.items():
        hoechste = con.execute(f"SELECT MAX(id) FROM {tabelle}").fetchone()[0] or 0
        aus[o] = max(int(seq.get(tabelle) or 0), int(hoechste))
    return aus


def _erstellen(pfad, modus: str, erstellt: dt.datetime) -> tuple[bytes, str]:
    return erstellen_aus(db.verbinde(pfad), modus, erstellt)


def erstellen_aus(con, modus: str, erstellt: dt.datetime) -> tuple[bytes, str]:
    """Sicherungsdatei aus einer offenen App-Datenbank (schließt ``con``); D-302 auch für Datenbanken im Speicher."""
    ziel = sqlite3.connect(":memory:", isolation_level=None)
    try:
        ziel.executescript(_ddl())
        ziel.execute("BEGIN")
        con.execute("BEGIN")  # eine Lesetransaktion: konsistenter Schnappschuss (sicherung.md 4)
        try:
            for tabelle, spalten in SPALTEN.items():
                if tabelle == "id_zaehler":
                    continue
                namen = [s[0] for s in spalten]
                ordnung = _ORDNUNG.get(tabelle, "id")
                if tabelle == "dokument_inhalt":   # D-255: in der Sicherung immer die Originalbytes
                    zeilen = ((r["sha256"], kompression.entpacken(r["inhalt"], r["verfahren"])) for r in con.execute(
                        "SELECT sha256, inhalt, verfahren FROM dokument_inhalt WHERE sha256 IN"
                        f" (SELECT sha256 FROM dokument) ORDER BY {ordnung}"))
                elif tabelle == "einstellung":
                    zeilen = einstellungen_lesen(con)
                else:
                    zeilen = (tuple(r) for r in con.execute(
                        f"SELECT {', '.join(namen)} FROM {tabelle} ORDER BY {ordnung}"))
                ziel.executemany(
                    f"INSERT INTO {tabelle} ({', '.join(namen)}) VALUES ({', '.join('?' * len(namen))})", zeilen)
            ziel.executemany("INSERT INTO id_zaehler (objekt, hoechste_id) VALUES (?, ?)",
                             sorted(_zaehler_lesen(con).items()))
            formen = alle_formen(con)
        finally:
            con.execute("ROLLBACK")
        ziel.execute("COMMIT")
        ziel.execute("VACUUM")  # keine freien Seiten, keine Reste (sicherung.md 2.2)
        daten = ziel.serialize()
    finally:
        ziel.close()
        con.close()
    arten = vorhandene_arten(formen)
    manifest = {
        "format": FORMAT,
        "formatversion": FORMATVERSION,
        "erstellt": _zeit(erstellt),
        "modus": modus,
        "app_version": __version__,
        "schemaversion": SCHEMAVERSION,
        "anzahl": {o: len(formen[o]) for o in arten},
        "inhalt_sha256": inhalt_sha256(formen, arten),
        "datenbank_sha256": hashlib.sha256(daten).hexdigest(),
    }
    zeit = erstellt.astimezone(dt.timezone.utc)
    stempel = (zeit.year, zeit.month, zeit.day, zeit.hour, zeit.minute, zeit.second)
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, inhalt in (("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")),
                             ("kontor.sqlite", daten)):
            info = zipfile.ZipInfo(name, date_time=stempel)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, inhalt)
    name = f"kontor-sicherung-{modus}-{zeit.strftime('%Y%m%dT%H%M%SZ')}.zip"
    return puffer.getvalue(), name


def _schema_sicherstellen(pfad) -> None:
    """Legt die Datenbank samt Schema an bzw. migriert sie – nur, wenn nötig (python-api.md 11.1)."""
    import pathlib

    p = pathlib.Path(pfad)
    if p.exists():
        con = db.verbinde(p)
        try:
            r = con.execute("SELECT wert FROM meta WHERE schluessel = 'schema_version'").fetchone()
            if r is not None and r["wert"] == str(db.SCHEMA_VERSION):
                return
        except sqlite3.DatabaseError:
            pass
        finally:
            con.close()
    db.schema_anlegen(p)


def erstelle_sicherung(config: KontorConfig) -> bytes:
    """python-api.md 11.1: Bytes einer Sicherung von ``config.aktive_datenbank``; liest nur."""
    from .sync import SyncDienst

    _schema_sicherstellen(config.aktive_datenbank)
    erstellt = SyncDienst(config).jetzt()  # Systemzeit bzw. mock_heute 12:00:00Z
    daten, _ = _erstellen(config.aktive_datenbank, "mock" if config.mock_modus else "echt", erstellt)
    return daten


def erstellen(pfad, modus: str, erstellt: dt.datetime) -> tuple[bytes, str]:
    """Für ``GET /api/sicherung``: (Bytes, Dateiname)."""
    return _erstellen(pfad, modus, erstellt)


# ================================================================ Prüfen


class _Ungueltig(Exception):
    def __init__(self, grund: str, meldung: str) -> None:
        super().__init__(grund)
        self.grund = grund
        self.meldung = meldung


def _ungueltig(grund: str, meldung: str):
    raise _Ungueltig(grund, meldung)


def _zip_lesen(roh: bytes) -> tuple[bytes, bytes]:
    if len(roh) == 0:
        _ungueltig("datei_leer", "Die Datei ist leer.")
    try:
        z = zipfile.ZipFile(io.BytesIO(roh))
        infos = z.infolist()
    except Exception:  # noqa: BLE001 – jede unlesbare Datei
        _ungueltig("kein_zip", "Die Datei ist keine lesbare ZIP-Datei.")
    with z:
        namen = [i.filename for i in infos]
        if (len(infos) != 2 or sorted(namen) != sorted(NAMEN)
                or any(i.is_dir() or i.flag_bits & 0x1 for i in infos)
                or any("/" in n or "\\" in n or ".." in n for n in namen)
                or any(i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for i in infos)):
            _ungueltig("zip_inhalt", "Die ZIP-Datei muss genau manifest.json und kontor.sqlite enthalten.")
        if sum(i.file_size for i in infos) > MAX_ENTPACKT:
            _ungueltig("zip_inhalt", "Die ZIP-Datei ist entpackt zu groß.")
        teile = {}
        gesamt = 0
        for info in infos:
            grenze = MAX_MANIFEST if info.filename == "manifest.json" else MAX_ENTPACKT
            puffer = bytearray()
            try:
                with z.open(info) as f:
                    while True:
                        stueck = f.read(1024 * 1024)
                        if not stueck:
                            break
                        puffer += stueck
                        gesamt += len(stueck)
                        if len(puffer) > info.file_size or len(puffer) > grenze or gesamt > MAX_ENTPACKT:
                            _ungueltig("zip_inhalt", "Ein Eintrag der ZIP-Datei ist entpackt zu groß.")
            except _Ungueltig:
                raise
            except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, NotImplementedError):
                _ungueltig("kein_zip", "Die ZIP-Datei ist beschädigt.")
            teile[info.filename] = bytes(puffer)
    return teile["manifest.json"], teile["kontor.sqlite"]


def _ganz(v: Any, minimum: int) -> bool:
    return type(v) is int and v >= minimum


def _manifest_pruefen(roh: bytes) -> dict:
    def schlecht(meldung: str):
        _ungueltig("manifest_ungueltig", f"manifest.json ist ungültig: {meldung}")

    try:
        m = json.loads(roh.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        schlecht("kein UTF-8-JSON.")
    if not isinstance(m, dict):
        schlecht("kein JSON-Objekt.")
    if set(m) != set(MANIFEST_FELDER):
        fehlend, fremd = set(MANIFEST_FELDER) - set(m), set(m) - set(MANIFEST_FELDER)
        schlecht("Feld fehlt." if fehlend else f"unbekanntes Feld ({len(fremd)}).")
    if not isinstance(m["format"], str):
        schlecht("format")
    if not _ganz(m["formatversion"], 1):
        schlecht("formatversion")
    if not isinstance(m["erstellt"], str) or not _ZEIT.match(m["erstellt"]):
        schlecht("erstellt")
    try:
        dt.datetime.strptime(m["erstellt"], "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        schlecht("erstellt")
    if m["modus"] not in ("echt", "mock"):
        schlecht("modus")
    if not isinstance(m["app_version"], str) or not m["app_version"]:
        schlecht("app_version")
    if not _ganz(m["schemaversion"], 1):
        schlecht("schemaversion")
    a = m["anzahl"]
    if not isinstance(a, dict) or not all(isinstance(k, str) and _ganz(v, 0) for k, v in a.items()):
        schlecht("anzahl")
    if m["formatversion"] <= FORMATVERSION and m["schemaversion"] <= SCHEMAVERSION:
        # Schlüssel nur für unterstützte Versionen prüfbar (spätere Versionen: version_nicht_unterstuetzt)
        bekannt = OBJEKTE_JE_VERSION[m["schemaversion"]]
        if not set(a) <= set(bekannt) or not set(OBJEKTE_IMMER) <= set(a):
            schlecht("anzahl")
    for feld in ("inhalt_sha256", "datenbank_sha256"):
        if not isinstance(m[feld], str) or not _SHA.match(m[feld]):
            schlecht(feld)
    return m


def _header_pruefen(daten: bytes) -> None:
    if len(daten) < 100 or daten[:16] != b"SQLite format 3\x00":
        _ungueltig("datenbank_ungueltig", "kontor.sqlite ist keine SQLite-Datenbank.")
    seite = int.from_bytes(daten[16:18], "big")
    seite = 65536 if seite == 1 else seite
    if seite < 512 or seite & (seite - 1) or len(daten) % seite:
        _ungueltig("datenbank_ungueltig", "kontor.sqlite ist beschädigt.")
    if daten[92:96] == daten[24:28]:
        seiten = int.from_bytes(daten[28:32], "big")
        if seiten * seite != len(daten):
            _ungueltig("datenbank_ungueltig", "kontor.sqlite ist unvollständig.")


def _oeffnen(daten: bytes) -> sqlite3.Connection:
    """Öffnet die Datenbank der Sicherung nur im Arbeitsspeicher; prüft integrity_check."""
    _header_pruefen(daten)
    con = sqlite3.connect(":memory:", isolation_level=None)
    try:
        con.execute("PRAGMA trusted_schema = OFF")
        con.deserialize(daten)
        con.execute("PRAGMA trusted_schema = OFF")
        con.execute("PRAGMA query_only = ON")
        ergebnis = [r[0] for r in con.execute("PRAGMA integrity_check")]
    except (sqlite3.DatabaseError, OverflowError, MemoryError):
        con.close()
        _ungueltig("datenbank_ungueltig", "kontor.sqlite ist keine gültige SQLite-Datenbank.")
    if ergebnis != ["ok"]:
        con.close()
        _ungueltig("datenbank_ungueltig", "kontor.sqlite ist beschädigt (integrity_check).")
    return con


def _schema_pruefen(con: sqlite3.Connection, schemaversion: int, zusatz: tuple[str, ...] = ()) -> None:
    def fremd(meldung: str):
        _ungueltig("datenbank_fremd", f"kontor.sqlite passt nicht zum erwarteten Schema: {meldung}")

    erwartet = {t: s for t, s in SPALTEN.items() if TABELLEN_AB.get(t, 1) <= schemaversion}
    tabellen = {}
    for typ, name, sql in con.execute("SELECT type, name, sql FROM sqlite_master"):
        if typ not in ("table", "index"):
            fremd(f"unerlaubtes Objekt ({typ}).")
        if typ == "table" and not name.startswith("sqlite_"):
            if not isinstance(sql, str) or not re.match(r"\s*CREATE\s+TABLE\b", sql, re.IGNORECASE):
                fremd("unerlaubte Tabellenart.")
            if name not in zusatz:
                tabellen[name] = sql
        elif typ == "table" and name != "sqlite_sequence":
            fremd("unerlaubte Systemtabelle.")
    if set(tabellen) != set(erwartet):
        fremd("fehlende oder zusätzliche Tabellen.")
    for tabelle, spalten in erwartet.items():
        info = con.execute(f'PRAGMA table_xinfo("{tabelle}")').fetchall()
        namen = [r[1] for r in info]
        if sorted(namen) != sorted(s[0] for s in spalten) or any(r[6] != 0 for r in info):
            fremd(f"Spalten der Tabelle {tabelle}.")


def _zeilen_lesen(con: sqlite3.Connection, schemaversion: int) -> dict[str, list[tuple]]:
    aus: dict[str, list[tuple]] = {}
    for tabelle, spalten in SPALTEN.items():
        if TABELLEN_AB.get(tabelle, 1) > schemaversion:
            aus[tabelle] = []  # ältere Sicherung: Objektart gilt als leer (3.4)
            continue
        namen = [s[0] for s in spalten]
        zeilen = []
        for r in con.execute(f'SELECT {", ".join(namen)} FROM "{tabelle}" ORDER BY rowid'):
            for wert, (name, typ, nullbar) in zip(r, spalten):
                if wert is None:
                    ok = nullbar
                elif typ == "int":
                    ok = type(wert) is int
                elif typ == "bool":
                    ok = type(wert) is int and wert in (0, 1)
                elif typ == "bytes":
                    ok = type(wert) is bytes
                else:
                    ok = type(wert) is str
                if not ok:
                    _ungueltig("inhalt_ungueltig", f"Ungültiger Wert in {tabelle}.{name}.")
            zeilen.append(tuple(r))
        aus[tabelle] = zeilen
    return aus


def laden(con, zeilen: dict[str, list[tuple]]) -> None:
    """Fügt den Buchbestand aus den Zeilen einer Sicherung in die (leeren) Tabellen von ``con`` ein."""
    for tabelle in BUCH_TABELLEN:
        namen = [s[0] for s in SPALTEN[tabelle]]
        werte = zeilen[tabelle]
        if tabelle == "tag":
            namen = namen + ["name_cf"]
            werte = [r + (r[1].casefold(),) for r in werte]
        elif tabelle == "empfaenger_alias":
            namen = namen + ["ekey"]
            werte = [r + (ekey(r[1]),) for r in werte]
        elif tabelle == "postfach":
            namen = namen + ["adresse_cf"]
            werte = [r + (r[1].casefold(),) for r in werte]
        if tabelle == "dokument_inhalt":   # Inhalte bleiben, gleicher Hash = gleiche Bytes; D-255: gepackt ablegen
            for _sha, inhalt in werte:
                dokumente.inhalt_speichern(con, inhalt)
            continue
        con.executemany(f"INSERT INTO {tabelle} ({', '.join(namen)}) VALUES ({', '.join('?' * len(namen))})",
                        werte)


def _inhalt_pruefen(zeilen: dict[str, list[tuple]]) -> dict[str, dict[int, dict]]:
    """Lädt den Buchbestand in eine leere App-Datenbank im Arbeitsspeicher, prüft Regeln und liefert die Formen."""
    def schlecht(meldung: str):
        _ungueltig("inhalt_ungueltig", f"Der Inhalt der Sicherung ist ungültig: {meldung}")

    def spalte(tabelle: str, name: str) -> int:
        return [s[0] for s in SPALTEN[tabelle]].index(name)

    # Datumswerte und Zeitstempel
    for tabelle, name, art, nullbar in (("konto", "eroeffnet_am", "datum", True), ("buchung", "datum", "datum", False),
                                        ("abstimmung", "stichtag", "datum", False),
                                        ("abstimmung", "erstellt_am", "zeit", False),
                                        ("dublettenverdacht", "erstellt_am", "zeit", False),
                                        ("sync_konto_zustand", "letzter_abruf_bis", "datum", True),
                                        ("kredit", "stand_datum", "datum", False),
                                        ("kredit", "erste_faelligkeit", "datum", False),
                                        ("kredit_zuordnung", "faelligkeit", "datum", False),
                                        ("sync_konto_zustand", "letzter_erfolg_am", "zeit", True)):
        i = spalte(tabelle, name)
        for r in zeilen[tabelle]:
            w = r[i]
            if w is None and nullbar:
                continue
            if art == "datum" and not datum_gueltig(w):
                schlecht(f"{tabelle}.{name}")
            if art == "zeit" and not (isinstance(w, str) and _ZEIT.match(w)):
                schlecht(f"{tabelle}.{name}")
    if any(k not in EINSTELLUNGEN or not isinstance(w, str) or (not belegregeln.wert_gueltig(w) if k == belegregeln.META else len(w) > 100) for k, w in zeilen["einstellung"]):
        schlecht("Einstellung")
    for r in zeilen["sync_konto_zustand"]:
        if r[4] not in (None, "wiederherstellen", "ignorieren") or r[5] not in (None, "alle", "nur_neue"):
            schlecht("Entscheidung je Bankkonto")
    objekte = {o for o, _ in zeilen["id_zaehler"]}
    if len(objekte) != len(zeilen["id_zaehler"]) or not objekte <= set(ZAEHLER) or any(
            n < 0 for _, n in zeilen["id_zaehler"]):
        schlecht("ID-Zähler")
    if any(not k for (k,) in zeilen["sync_kennung"]):
        schlecht("Umsatzkennung")
    if not mail.pruefe_inhalt(zeilen["postfach"]):
        schlecht("Postfach")
    if not erwartung.pruefe_inhalt(zeilen["erwartung"]):
        schlecht("Erwartete Zahlung")
    if not erwartung.pruefe_wiederholung(zeilen["erwartung_wiederholung"], zeilen["erwartung"]):
        schlecht("Wiederholung geplanter Zahlungen")
    if not erstattung.pruefe_inhalt(zeilen["erwartung_erstattung"], zeilen["erwartung"]):
        schlecht("Angaben einer Erstattung")
    inhalte = {}
    for sha, inhalt in zeilen["dokument_inhalt"]:
        if not _SHA.match(sha) or hashlib.sha256(inhalt).hexdigest() != sha:
            schlecht("Inhalt eines Dokuments")
        inhalte[sha] = inhalt
    verweise = dict(zeilen["dokument_paperless"])
    if (len(set(verweise.values())) != len(verweise) or any(p < 1 for p in verweise.values())
            or not set(verweise) <= {r[0] for r in zeilen["dokument"]}):
        schlecht("Verweis auf ein Dokument")
    for r in zeilen["dokument"]:
        d = dict(zip([s[0] for s in SPALTEN["dokument"]], r))
        if d["id"] in verweise:   # D-357: Verweis statt Inhalt
            if (d["sha256"] is not None or d["groesse"] < 0 or not 1 <= len(d["mime_typ"]) <= 100
                    or d["quelle"] not in (*dokumente.QUELLEN, dokumente.PAPERLESS) or not _ZEIT.match(d["erstellt_am"])
                    or dokumente.titel_saeubern(d["dateiname"]) != d["dateiname"]):
                schlecht("Verweis auf ein Dokument")
            continue
        inhalt = inhalte.get(d["sha256"])
        if (inhalt is None or len(inhalt) != d["groesse"] or dokumente.typ_erkennen(inhalt) != d["mime_typ"]
                or d["quelle"] not in dokumente.QUELLEN or not _ZEIT.match(d["erstellt_am"])
                or dokumente.dateiname_saeubern(d["dateiname"], d["mime_typ"]) != d["dateiname"]):
            schlecht("Dokument")
    verknuepft = {r[0] for r in zeilen["dokument_buchung"]}
    spalte = {name: i for i, (name, _, _) in enumerate(SPALTEN["erwartung"])}
    for r in zeilen["erwartung"]:   # D-360: Unterlagen geplanter Zahlungen brauchen keine Buchung
        if r[spalte["grund"]] == "manuell":
            verknuepft |= set(json.loads(r[spalte["dokument_ids"]]))
    if any(r[0] not in verknuepft for r in zeilen["dokument"]):
        schlecht("Dokument ohne Buchung")

    mem = db.verbinde(":memory:")  # type: ignore[arg-type]
    try:
        mem.executescript(db.SCHEMA)
        db._migrieren(mem)
        mem.execute("PRAGMA foreign_keys = OFF")
        try:
            mem.execute("BEGIN")
            laden(mem, zeilen)
            mem.executemany("INSERT INTO sync_kennung (kennung) VALUES (?)", zeilen["sync_kennung"])
            mem.executemany("INSERT INTO sync_konto_zustand (iban, konto_id, letzter_abruf_bis, letzter_erfolg_am,"
                            " entscheidung, entscheidung_buchungen) VALUES (?, ?, ?, ?, ?, ?)",
                            zeilen["sync_konto_zustand"])
            mem.execute("COMMIT")
        except sqlite3.DatabaseError:
            schlecht("Eindeutigkeits- oder Wertebereichsregel verletzt.")
        if mem.execute("PRAGMA foreign_key_check").fetchone() is not None:
            schlecht("Bezug auf ein nicht vorhandenes Objekt.")
        if mem.execute("SELECT 1 FROM buchung b WHERE (SELECT COUNT(*) FROM split s WHERE s.buchung_id = b.id) < 2"
                       " OR (SELECT COALESCE(SUM(betrag), 0) FROM split s WHERE s.buchung_id = b.id) <> 0"
                       " LIMIT 1").fetchone():
            schlecht("Buchung mit weniger als zwei Splits oder Summe ungleich 0.")
        for r in mem.execute("SELECT * FROM regel").fetchall():
            try:
                bed = json.loads(r["bedingungen"])
                tags = [t["tag_id"] for t in mem.execute("SELECT tag_id FROM regel_tag WHERE regel_id = ?", (r["id"],))]
                regeln.regel_koerper(json.dumps({"name": r["name"], "aktiv": bool(r["aktiv"]),
                                                 "prioritaet": r["prioritaet"], "kategorie_id": r["kategorie_id"],
                                                 "bedingungen": bed, "tag_ids": tags}).encode(), True, intern=True)
            except (ValueError, ApiFehler):
                schlecht("Regel")
        for r in mem.execute("SELECT * FROM vorlage").fetchall():
            try:
                vorlagen.vorlage_koerper(json.dumps({"name": r["name"], "aktiv": bool(r["aktiv"]),
                                                     "prioritaet": r["prioritaet"],
                                                     "bedingungen": json.loads(r["bedingungen"]),
                                                     "teile": json.loads(r["teile"])}).encode(), True)
            except (ValueError, ApiFehler):
                schlecht("Split-Vorlage")
        for r in mem.execute("SELECT * FROM kredit").fetchall():
            try:
                geprueft = kredite.kredit_pruefen({"name": r["name"], "konto_id": r["konto_id"],
                                        "zahlungskonto_id": r["zahlungskonto_id"], "zins_konto_id": r["zins_konto_id"],
                                        "restschuld": r["restschuld"], "stand_datum": r["stand_datum"],
                                        "sollzins": r["sollzins"], "zinsmethode": r["zinsmethode"], "rate": r["rate"],
                                        "erste_faelligkeit": r["erste_faelligkeit"],
                                        "sondertilgungen": json.loads(r["sondertilgungen"]),
                                        "bedingungen": json.loads(r["bedingungen"]), "aktiv": bool(r["aktiv"])}, True)
                k = kredite.kredit_dict(mem, r)
                fehler: list[dict] = []
                kredite.parameter_beziehungen(k, [], fehler)
                if fehler or geprueft["sondertilgungen"] != k["sondertilgungen"] or geprueft["name"] != k["name"]:
                    raise ValueError("Kredit")
                arten = {x["id"]: x["art"] for x in mem.execute(
                    "SELECT id, art FROM konto WHERE id IN (?, ?, ?)",
                    (k["konto_id"], k["zahlungskonto_id"], k["zins_konto_id"]))}
                if (arten.get(k["konto_id"]) != "kreditkonto" or arten.get(k["zins_konto_id"]) != "aufwand"
                        or arten.get(k["zahlungskonto_id"]) not in buch.BESTAND
                        or k["zahlungskonto_id"] == k["konto_id"]):
                    raise ValueError("Kredit")
                kredite.plan_berechnen(kredite.parameter_von(k))
            except (ValueError, TypeError, KeyError, ApiFehler, kredite.KreditRateZuKlein):
                schlecht("Kredit")
        try:
            protokoll.bezuege_pruefen(mem)
        except ApiFehler:
            schlecht("Bezug auf ein nicht vorhandenes Objekt.")
        try:
            return alle_formen(mem)
        except (ValueError, KeyError, TypeError, sqlite3.DatabaseError):
            schlecht("Objekt nicht lesbar.")
    finally:
        mem.close()


class Sicherung:
    """Geprüfter Inhalt einer Sicherungsdatei."""

    def __init__(self, manifest: dict, zeilen: dict[str, list[tuple]], formen: dict[str, dict[int, dict]]) -> None:
        self.manifest = manifest
        self.zeilen = zeilen
        self.formen = formen

    @property
    def arten(self) -> tuple[str, ...]:
        return tuple(o for o in OBJEKTE if o in self.manifest["anzahl"])


_SQLITE_MANIFEST = ("format", "art", "formatversion", "erstellt", "modus", "app_version", "schemaversion",
                    "pruefwert", "punkt", "erzeugt_mit")


def _sqlite_manifest(con: sqlite3.Connection) -> dict:
    """D-343: Manifest einer hergestellten SQLite-Datei (Tabelle ``kontor_manifest``, sicherung.md 16)."""
    def schlecht(meldung: str):
        _ungueltig("manifest_ungueltig", f"kontor_manifest ist ungültig: {meldung}")

    try:
        info = [r[1] for r in con.execute('PRAGMA table_xinfo("kontor_manifest")')]
        if info != ["schluessel", "wert"]:
            schlecht("Tabelle fehlt.")
        zeilen = con.execute("SELECT schluessel, wert FROM kontor_manifest").fetchall()
    except sqlite3.DatabaseError:
        schlecht("Tabelle unlesbar.")
    m = {k: w for k, w in zeilen if isinstance(k, str) and isinstance(w, str)}
    if len(m) != len(zeilen) or set(m) != set(_SQLITE_MANIFEST):
        schlecht("Feld fehlt oder ist unbekannt.")
    if m["format"] != FORMAT or m["art"] != "sqlite":
        _ungueltig("format_unbekannt", "Die Datei ist keine Kontor-Sicherung.")
    for feld in ("formatversion", "schemaversion"):
        if not m[feld].isdigit() or int(m[feld]) < 1:
            schlecht(feld)
        m[feld] = int(m[feld])
    try:
        dt.datetime.strptime(m["erstellt"], "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        schlecht("erstellt")
    if m["modus"] not in ("echt", "mock"):
        schlecht("modus")
    if not m["app_version"] or not _SHA.match(m["pruefwert"]):
        schlecht("pruefwert" if m["app_version"] else "app_version")
    return m


def _sqlite_pruefen(roh: bytes) -> Sicherung:
    """D-343: SQLite-Datei aus ``kontor-herstellen.py``. Statt Anzahl und Inhaltsprüfsumme trägt sie den Prüfwert des
    Sicherungspunkts; Kontor bildet ihn aus dem Inhalt neu und ergänzt danach das Manifest wie bei einer ZIP-Datei."""
    if len(roh) > MAX_ENTPACKT:
        _ungueltig("datenbank_ungueltig", "Die Datenbank ist zu groß.")
    con = _oeffnen(roh)
    try:
        m = _sqlite_manifest(con)
        if m["formatversion"] > FORMATVERSION or m["schemaversion"] > SCHEMAVERSION:
            _ungueltig("version_nicht_unterstuetzt",
                       "Die Sicherung stammt von einer neueren Kontor-Version und wird nicht unterstützt.")
        _schema_pruefen(con, m["schemaversion"], zusatz=("kontor_manifest",))
        zeilen = _zeilen_lesen(con, m["schemaversion"])
    finally:
        con.close()
    formen = _inhalt_pruefen(zeilen)
    from . import sicherungspunkte as sp   # Prüfwert wie bei den Sicherungspunkten (sicherungspunkte.md 1)

    zustand = {t: {sp._schluessel(t, z): z for z in zeilen[t]} for t in SPALTEN}
    if sp.pruefwert(sp.hashes(zustand)) != m["pruefwert"]:
        _ungueltig("inhalt_pruefsumme", "Der Inhalt passt nicht zum Prüfwert des Sicherungspunkts.")
    arten = vorhandene_arten(formen)
    manifest = {"format": FORMAT, "formatversion": m["formatversion"], "erstellt": m["erstellt"], "modus": m["modus"],
                "app_version": m["app_version"], "schemaversion": m["schemaversion"],
                "anzahl": {o: len(formen[o]) for o in arten}, "inhalt_sha256": inhalt_sha256(formen, arten),
                "datenbank_sha256": hashlib.sha256(roh).hexdigest()}
    return Sicherung(manifest, zeilen, formen)


def pruefen(roh: bytes) -> Sicherung:
    """sicherung.md 5.1 Schritt 2; wirft ApiFehler 422 ``sicherung_ungueltig`` mit ``details.grund``."""
    try:
        if roh[:16] == b"SQLite format 3\x00":   # D-343: hergestellte SQLite-Datei statt ZIP
            return _sqlite_pruefen(roh)
        manifest_roh, daten = _zip_lesen(roh)
        m = _manifest_pruefen(manifest_roh)
        if m["format"] != FORMAT:
            _ungueltig("format_unbekannt", "Die Datei ist keine Kontor-Sicherung.")
        if m["formatversion"] > FORMATVERSION or m["schemaversion"] > SCHEMAVERSION:
            _ungueltig("version_nicht_unterstuetzt",
                       "Die Sicherung stammt von einer neueren Kontor-Version und wird nicht unterstützt.")
        if hashlib.sha256(daten).hexdigest() != m["datenbank_sha256"]:
            _ungueltig("datenbank_pruefsumme", "Die Prüfsumme der Datenbank stimmt nicht (Datei beschädigt).")
        con = _oeffnen(daten)
        try:
            _schema_pruefen(con, m["schemaversion"])
            zeilen = _zeilen_lesen(con, m["schemaversion"])
        finally:
            con.close()
        formen = _inhalt_pruefen(zeilen)
        arten = tuple(o for o in OBJEKTE if o in m["anzahl"])
        if any(formen[o] for o in OBJEKTE if o not in arten):
            _ungueltig("inhalt_pruefsumme", "Anzahl oder Inhaltsprüfsumme passen nicht zum Inhalt.")
        if ({o: len(formen[o]) for o in arten} != {o: m["anzahl"][o] for o in arten}
                or inhalt_sha256(formen, arten) != m["inhalt_sha256"]):
            _ungueltig("inhalt_pruefsumme", "Anzahl oder Inhaltsprüfsumme passen nicht zum Inhalt.")
        return Sicherung(m, zeilen, formen)
    except _Ungueltig as e:
        raise ApiFehler(422, "sicherung_ungueltig", e.meldung, {"grund": e.grund}) from None


# ================================================================ Vergleich und Einspielen


def vergleich(aktuell: dict[str, dict[int, dict]], s: Sicherung) -> tuple[dict, int]:
    """sicherung.md 5.2 und 5.5: (Unterschied je Objektart, betroffene abgestimmte/abgeglichene Buchungen)."""
    return vergleich_formen(aktuell, s.formen, s.arten)


def vergleich_formen(aktuell: dict[str, dict[int, dict]], ziel: dict[str, dict[int, dict]], arten) -> tuple[dict, int]:
    """Wie ``vergleich`` mit den Formen und Objektarten des Ziels (D-314: auch ohne Sicherungsdatei)."""
    unterschied = {}
    for o in OBJEKTE:
        # ab M5: Objektart nur, wenn Sicherung oder aktueller Bestand Objekte dieser Art enthalten (2.5)
        if o not in arten and not (o in OBJEKTE_OPTIONAL and aktuell.get(o)):
            continue
        a, b = aktuell.get(o, {}), ziel.get(o, {})
        unterschied[o] = {"angelegt": sum(1 for i in b if i not in a),
                          "geaendert": sum(1 for i in b if i in a and a[i] != b[i]),
                          "geloescht": sum(1 for i in a if i not in b)}
    betroffen = 0
    for i, f in aktuell.get("buchung", {}).items():
        gesperrt = f["status"] == "abgeglichen" or any(sp["abstimmung_id"] is not None for sp in f["splits"])
        if gesperrt and ziel.get("buchung", {}).get(i) != f:
            betroffen += 1
    return unterschied, betroffen


def _identisch(aktuell: dict, s: Sicherung) -> bool:
    return all(aktuell.get(o, {}) == s.formen.get(o, {}) for o in OBJEKTE)


def _ergebnis(s: Sicherung, trocken: bool, geaendert: bool, aid: int | None, unterschied: dict,
              betroffen: int) -> dict:
    return {"trocken": trocken, "geaendert": geaendert, "aenderung_id": aid, "manifest": s.manifest,
            "unterschied": unterschied, "abgestimmte_buchungen_betroffen": betroffen}


def probelauf(con, s: Sicherung) -> dict:
    """sicherung.md 5.4: Vergleich ohne Wirkung."""
    with db.transaktion(con, schreibend=False):
        aktuell = alle_formen(con)
    unterschied, betroffen = vergleich(aktuell, s)
    return _ergebnis(s, True, not _identisch(aktuell, s), None, unterschied, betroffen)


_LOESCHEN = ("erwartung_erstattung", "erwartung_wiederholung", "erwartung", "dokument_buchung", "dokument_paperless", "dokument", "postfach", "kredit_abgleich", "kredit_zuordnung", "kredit", "vorschlag", "buchung_tag", "buchung_kommentar", "buchung_kette", "empfaenger_tag", "buchung_extern", "verdacht_kandidat", "dublettenverdacht", "split",
             "buchung", "abstimmung", "regel_automatisch", "regel_tag", "regel", "vorlage", "empfaenger_lernregel_sperre", "empfaenger_wiederkehrend", "empfaenger_alias", "empfaenger", "tag",
             "konto_inhaber", "konto")


def _vor_version(version, grenze: tuple[int, int]) -> bool:
    """True, wenn ``version`` (MAJOR.MINOR) älter als ``grenze`` ist; Unlesbares gilt als älter."""
    try:
        teile = tuple(int(x) for x in str(version).split(".")[:2])
    except ValueError:
        return True
    return len(teile) < 2 or teile < grenze


def nacharbeiten(con, s: Sicherung, personen: Iterable[str] = ()) -> None:
    """Anpassungen älterer Sicherungen nach dem Laden (auch für den Sollwert in ``sicherungspunkte``)."""
    pflege.standardkategorien_umwandeln(con)  # D-219: ältere Sicherungen können Standardkategorien enthalten
    # D-223/D-249: das bloße „<Name>“ nur aus Sicherungen bis 0.34; „B-<Name>“ immer (D-262)
    pflege.personentags_umbenennen(con, personen, nur_namen=_vor_version(s.manifest.get("app_version"), (0, 35)))
    kontonamen.bereinigen(con)  # D-218: ältere Sicherungen können gleichnamige Konten enthalten
    if s.manifest["schemaversion"] >= 11:   # D-302: ältere Sicherungen lassen die Einstellungen stehen
        einstellungen_setzen(con, s.zeilen["einstellung"], s.manifest["schemaversion"])


def einspielen(con, s: Sicherung, zeitpunkt: str, vor_einspielen: Callable | None = None,
               nach_einspielen: Callable | None = None, personen: Iterable[str] = ()) -> dict:
    """sicherung.md 5.3: ersetzt den fachlichen Zustand in einer Transaktion (eine Änderung) oder nichts.

    D-302 (sicherungspunkte.md 5.1): ``vor_einspielen(con)`` läuft zu Beginn in derselben Schreibtransaktion
    (bestehenden Stand sichern), ``nach_einspielen(con)`` am Ende (Prüfwert gegen den Sollwert); eine Ausnahme rollt alles zurück."""
    erg: dict = {}
    with protokoll.protokolliert(con, "sicherung", "sicherung_einspielen", zeitpunkt) as k:
        if vor_einspielen is not None:
            vor_einspielen(con)
        aktuell = alle_formen(con)
        unterschied, betroffen = vergleich(aktuell, s)
        erg.update(unterschied=unterschied, betroffen=betroffen)
        if _identisch(aktuell, s):
            erg["geaendert"] = False
            if s.manifest["schemaversion"] >= 11:
                einstellungen_setzen(con, s.zeilen["einstellung"], s.manifest["schemaversion"])
        else:
            erg["geaendert"] = True
            con.execute("PRAGMA defer_foreign_keys = ON")
            for tabelle in _LOESCHEN:
                con.execute(f"DELETE FROM {tabelle}")
            con.execute("DELETE FROM bestellmail")   # D-208: nach dem Einspielen neu prüfen (Dubletten verhindert der Inhalt)
            laden(con, s.zeilen)
            # gemerkte Kennungen ersetzen (über die Protokoll-Trigger: Rückgängig stellt sie wieder her)
            soll = {k_ for (k_,) in s.zeilen["sync_kennung"]}
            ist = {r[0] for r in con.execute("SELECT kennung FROM sync_kennung")}
            con.executemany("DELETE FROM sync_kennung WHERE kennung = ?", [(x,) for x in sorted(ist - soll)])
            con.executemany("INSERT INTO sync_kennung (kennung) VALUES (?)", [(x,) for x in sorted(soll - ist)])
            # Zustand je Bankkonto ersetzen; vorher/nachher für Rückgängig vermerken (protokoll.md 10.2)
            vorher = protokoll.sync_zustand_lesen(con)
            protokoll.sync_zustand_setzen(con, [dict(zip([c for c, _, _ in SPALTEN["sync_konto_zustand"]], r))
                                                for r in s.zeilen["sync_konto_zustand"]])
            nachher = protokoll.sync_zustand_lesen(con)
            k.danach.append(lambda aid: protokoll.sync_zustand_vermerken(con, aid, vorher, nachher))
            # ID-Zähler: nie kleiner als hier oder in der Quelle je vergeben (sicherung.md 5.3 Punkt 3)
            quelle = dict(s.zeilen["id_zaehler"])
            for o, tabelle in ZAEHLER.items():
                r = con.execute("SELECT seq FROM sqlite_sequence WHERE name = ?", (tabelle,)).fetchone()
                hier = 0 if r is None else int(r[0] or 0)
                hoechste = con.execute(f"SELECT MAX(id) FROM {tabelle}").fetchone()[0] or 0
                neu = max(hier, int(quelle.get(o, 0)), int(hoechste))
                if r is None:
                    con.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (tabelle, neu))
                elif neu != hier:
                    con.execute("UPDATE sqlite_sequence SET seq = ? WHERE name = ?", (neu, tabelle))
            nacharbeiten(con, s, personen)
        if nach_einspielen is not None:
            nach_einspielen(con)
    aid = k.aenderung_id if erg["geaendert"] else None
    return _ergebnis(s, False, erg["geaendert"], aid, erg["unterschied"], erg["betroffen"])


# ======================================================= M7: zeitgesteuerte Sicherung (betrieb.md 8)
_DATEI = re.compile(r"^kontor-sicherung-(echt|mock)-([0-9]{8}T[0-9]{6})Z\.zip$")


def sichere_in_verzeichnis(config: KontorConfig, verzeichnis, *, behalten: int = 14) -> pathlib.Path:
    """Sicherung atomar mit Rechten 0600 in ``verzeichnis`` ablegen; je Modus die ``behalten`` neuesten behalten."""
    if type(behalten) is not int or behalten < 1:
        raise ValueError("behalten muss eine Ganzzahl ≥ 1 sein.")
    from .sync import SyncDienst

    ziel = pathlib.Path(verzeichnis)
    _schema_sicherstellen(config.aktive_datenbank)
    modus = "mock" if config.mock_modus else "echt"
    daten, name = _erstellen(config.aktive_datenbank, modus, SyncDienst(config).jetzt())
    if not ziel.exists():
        ziel.mkdir(parents=True, mode=0o700)
        os.chmod(ziel, 0o700)
    datei = ziel / name
    fd, tmp = tempfile.mkstemp(prefix=".kontor-sicherung-", suffix=".tmp", dir=ziel)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(daten)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, datei)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    eigene = sorted((m[2], p.name) for p in ziel.iterdir()
                    if (m := _DATEI.match(p.name)) and m[1] == modus and p.is_file())
    for _, alt in eigene[:-behalten]:
        with contextlib.suppress(FileNotFoundError):
            (ziel / alt).unlink()
    return datei


def stunde_main(argv: list[str]) -> int:
    """``python -m kontor.sicherung stunde [--verzeichnis <pfad>] [--marke vor_update]`` (sicherungspunkte.md 8)."""
    import argparse
    import dataclasses
    import sys

    from . import sicherungspunkte
    from .fehler import KonfigurationsFehler

    parser = argparse.ArgumentParser(prog="python -m kontor.sicherung stunde",
                                     description="Stündlicher Sicherungspunkt, Ausdünnen, Änderungsprotokoll kürzen")
    parser.add_argument("--verzeichnis")
    parser.add_argument("--marke", choices=("stuendlich", "vor_update"), default="stuendlich")
    args = parser.parse_args(argv)
    try:
        config = KontorConfig.fuer_werkzeug()   # D-251: ohne Credentials lauffähig
        if args.verzeichnis:
            config = dataclasses.replace(config, sicherung_verzeichnis=pathlib.Path(args.verzeichnis))
    except KonfigurationsFehler as e:
        print(f"Konfigurationsfehler: {e}", file=sys.stderr)
        return 2
    try:
        erg = sicherungspunkte.stunde(config, marke=args.marke)
    except OSError as e:
        print(f"Fehler: Der Sicherungspunkt konnte nicht geschrieben werden ({e.strerror or e}).", file=sys.stderr)
        return 1
    except Exception:  # noqa: BLE001 - kein Stacktrace auf der Kommandozeile
        print("Fehler: Die Sicherung ist fehlgeschlagen.", file=sys.stderr)
        return 1
    p = erg["punkt"]
    print(f"{p['kennung']} {'neu' if erg['neu'] else 'unverändert'} {p['groesse']} Bytes")
    return 0


def main(argv: list[str] | None = None) -> int:
    """``python -m kontor.sicherung --verzeichnis <pfad> [--behalten N]`` (betrieb.md 8) bzw. ``stunde`` (D-302)."""
    import argparse
    import sys

    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["stunde"]:
        return stunde_main(argv[1:])

    from .fehler import KonfigurationsFehler

    parser = argparse.ArgumentParser(prog="python -m kontor.sicherung",
                                     description="Sicherungspunkt in der Ablage unter einem Verzeichnis anlegen")
    parser.add_argument("--verzeichnis", required=True)
    parser.add_argument("--behalten", type=int, default=14, help="ohne Wirkung seit D-348")
    args = parser.parse_args(argv)
    try:
        config = KontorConfig.fuer_werkzeug()   # D-251: ohne Credentials lauffähig
    except KonfigurationsFehler as e:
        print(f"Konfigurationsfehler: {e}", file=sys.stderr)
        return 2
    # D-348: Ein Server mit der Unit vor D-302 (ein Update erneuert die Units nicht) ruft weiter diesen Aufruf auf.
    # Er schreibt keine volle ZIP-Datei mehr, sondern legt nur einen Sicherungspunkt an (wie ``stunde``); danach
    # entfallen die alten vollen Dateien dieses Modus, die Punkte und Monatsarchive ersetzen.
    import dataclasses

    from . import sicherungspunkte
    ziel = pathlib.Path(args.verzeichnis)
    punkt_config = dataclasses.replace(config, sicherung_verzeichnis=ziel)
    try:
        if ziel.exists() and not ziel.is_dir():
            raise NotADirectoryError(20, "Kein Verzeichnis")
        erg = sicherungspunkte.stunde(punkt_config)
    except OSError as e:
        print(f"Fehler: Der Sicherungspunkt konnte nicht geschrieben werden ({e.strerror or 'Dateisystemfehler'}).",
              file=sys.stderr)
        return 1
    except Exception:  # noqa: BLE001 - kein Stacktrace auf der Kommandozeile
        print("Fehler: Die Sicherung ist fehlgeschlagen.", file=sys.stderr)
        return 1
    if (erg.get("punkt") or {}).get("geprueft_am"):   # Sofortprüfung bestanden
        alte_vollsicherungen_entfernen(ziel, "mock" if config.mock_modus else "echt")
    print(punkt_config.sicherungspunkte_verzeichnis)
    return 0


def alte_vollsicherungen_entfernen(ziel: pathlib.Path, modus: str) -> list[str]:
    """D-348: volle ZIP-Dateien des alten Timers (``kontor-sicherung-<modus>-…zip``) dieses Modus löschen; erst
    aufrufen, wenn ein geprüfter Sicherungspunkt existiert."""
    weg = []
    for p in ziel.iterdir():
        m = _DATEI.match(p.name)
        if m and m[1] == modus and p.is_file():
            with contextlib.suppress(FileNotFoundError):
                p.unlink()
                weg.append(p.name)
    return weg


if __name__ == "__main__":  # pragma: no cover
    import sys as _sys
    _sys.exit(main())

__all__ = ["erstelle_sicherung", "sichere_in_verzeichnis"]
