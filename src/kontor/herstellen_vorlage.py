#!/usr/bin/env python3
"""kontor-herstellen.py – stellt aus den Kontor-Sicherungspunkten dieses Ordners eine SQLite-Datei her.

Kontor legt diese Datei in jeden Ordner mit Sicherungspunkten (auf dem Server und auf dem Share). Sie braucht nur
Python 3.8 oder neuer, kein installiertes Kontor und kein Netz.

Aufruf (im Ordner mit den Punkten oder mit --verzeichnis):

    python3 kontor-herstellen.py --liste               alle Punkte anzeigen
    python3 kontor-herstellen.py                       neuesten Punkt herstellen
    python3 kontor-herstellen.py 2026-11-28            letzten Punkt bis zu diesem Tag (auch 2026-11-28T14:00)
    python3 kontor-herstellen.py <kennung> -o datei.sqlite

Das Ergebnis ist eine gewöhnliche SQLite-Datei mit den Tabellen der Kontor-Sicherung (Konten, Buchungen, Splits,
Regeln, Belege …); Beträge stehen in Cent. Sie ist zugleich eine gültige Wiederherstellungsdatei: In Kontor unter
Sicherungspunkte › „Sicherung einspielen …“ hochladen. Kontor prüft sie dabei gegen den Prüfwert des Punkts
(Tabelle ``kontor_manifest``); jede nachträgliche Änderung macht sie ungültig.

Prüfungen: Prüfsumme jeder Datei der Kette, Prüfwert nach jedem Glied, Prüfsumme jedes Belegs, zum Schluss der
Prüfwert der geschriebenen Datei. Schlägt etwas fehl, entsteht keine Datei (Rückgabewert 1).

Diese Datei wurde von Kontor erzeugt und wird bei jeder Änderung des Formats ersetzt; nicht von Hand ändern.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import lzma
import os
import pathlib
import sqlite3
import sys
import tempfile
import zipfile

# Schema der Kontor-Version, die diese Datei abgelegt hat (wird beim Ablegen eingesetzt).
SCHEMA: dict = {}


class NichtHerstellbar(Exception):
    pass


# ------------------------------------------------------------------------------------------- Zustand und Prüfwert


def _schluessel(tabelle: str, zeile: tuple) -> str:
    return json.dumps([zeile[i] for i in SCHEMA["schluessel"][tabelle]], ensure_ascii=False, separators=(",", ":"))


def _zeilen_hash(tabelle: str, zeile: tuple) -> str:
    if tabelle == "dokument_inhalt":   # inhaltsadressiert
        return zeile[0]
    text = json.dumps(list(zeile), ensure_ascii=False, separators=(",", ":"))
    return hashlib.blake2b(text.encode("utf-8"), digest_size=16).hexdigest()


def pruefwert(zustand: dict) -> str:
    sha = hashlib.sha256()
    for t in sorted(zustand):
        if t in SCHEMA["begleit"]:
            continue
        for k in sorted(zustand[t]):
            sha.update(f"{t}\t{k}\t{_zeilen_hash(t, zustand[t][k])}\n".encode())
    return sha.hexdigest()


def _wert(w):
    return base64.b64decode(w["b"]) if isinstance(w, dict) else w


def _entpacken(daten: bytes) -> dict:
    try:
        obj = json.loads(lzma.decompress(daten).decode("utf-8"))
    except (lzma.LZMAError, ValueError, UnicodeDecodeError):
        raise NichtHerstellbar("Datei unlesbar") from None
    if not isinstance(obj, dict) or obj.get("format") != SCHEMA["punkt_format"]:
        raise NichtHerstellbar("keine Punktdatei")
    if obj.get("formatversion", 1) > SCHEMA["punkt_formatversion"]:
        raise NichtHerstellbar("Punkt aus einer neueren Kontor-Version")
    for art in ("neu", "geaendert", "begleit"):
        obj[art] = {t: [tuple(_wert(w) for w in z) for z in zs] for t, zs in obj.get(art, {}).items()}
    obj.setdefault("geloescht", {})
    return obj


def _anwenden(basis: dict | None, inhalt: dict) -> dict:
    spalten = SCHEMA["spalten"]
    aus = {t: dict(basis.get(t, {})) if basis else {} for t in spalten}
    for t, keys in inhalt["geloescht"].items():
        for k in keys:
            aus.setdefault(t, {}).pop(k, None)
    for art in ("neu", "geaendert", "begleit"):
        for t, zeilen in inhalt[art].items():
            if t not in spalten:
                raise NichtHerstellbar(f"unbekannte Tabelle {t} (Punkt aus einer anderen Kontor-Version)")
            for z in zeilen:
                if len(z) != len(spalten[t]):
                    raise NichtHerstellbar(f"Spalten von {t} passen nicht (Punkt aus einer anderen Kontor-Version)")
    for art in ("neu", "geaendert"):
        for t, zeilen in inhalt[art].items():
            for z in zeilen:
                aus[t][_schluessel(t, z)] = z
    for t in SCHEMA["begleit"]:
        aus[t] = {_schluessel(t, z): z for z in inhalt["begleit"].get(t, [])}
    return aus


# ------------------------------------------------------------------------------------------- Verzeichnis


def verzeichnis_lesen(ordner: pathlib.Path) -> dict:
    try:
        idx = json.loads((ordner / "punkte.json").read_text("utf-8"))
        punkte = idx["punkte"]
        if not isinstance(punkte, dict):
            raise ValueError
        return punkte
    except (OSError, ValueError, KeyError, TypeError):
        raise NichtHerstellbar(f"kein lesbares Verzeichnis punkte.json in {ordner}") from None


def kette(punkte: dict, kennung: str) -> list:
    aus = []
    k = kennung
    while k is not None:
        if k not in punkte or k in aus:
            raise NichtHerstellbar("Kette unterbrochen")
        aus.append(k)
        k = None if punkte[k].get("anker") else punkte[k].get("basis")
    return aus


def herstellen(ordner: pathlib.Path, punkte: dict, kennung: str) -> dict:
    zustand = None
    for k in reversed(kette(punkte, kennung)):
        m = punkte[k]
        datei = m.get("datei", "")
        archiv = m.get("archiv")   # seit D-345 ein Eintrag im Monatsarchiv punkte-JJJJ-MM.zip
        for name in (datei, archiv or "x"):
            if not name or "/" in name or "\\" in name or name.startswith("."):
                raise NichtHerstellbar("ungültiger Dateiname im Verzeichnis")
        try:
            if archiv:
                with zipfile.ZipFile(ordner / archiv) as z:
                    daten = z.read(datei)
            else:
                daten = (ordner / datei).read_bytes()
        except (OSError, KeyError, zipfile.BadZipFile, EOFError):
            raise NichtHerstellbar(f"Datei {archiv or datei} fehlt oder ist beschädigt"
                                   + (f" (Eintrag {datei})" if archiv else "")) from None
        if hashlib.sha256(daten).hexdigest() != m.get("datei_sha256"):
            raise NichtHerstellbar(f"Prüfsumme von {datei} stimmt nicht")
        zustand = _anwenden(zustand, _entpacken(daten))
        if pruefwert(zustand) != m.get("pruefwert"):
            raise NichtHerstellbar(f"Prüfwert nach {k} stimmt nicht")
    for sha, inhalt in zustand.get("dokument_inhalt", {}).values():
        if not isinstance(inhalt, bytes) or hashlib.sha256(inhalt).hexdigest() != sha:
            raise NichtHerstellbar("Beleginhalt beschädigt")
    return zustand


# ------------------------------------------------------------------------------------------- SQLite schreiben


def _manifest(punkt: dict) -> dict:
    return {"format": SCHEMA["format"], "art": "sqlite", "formatversion": str(SCHEMA["formatversion"]),
            "erstellt": punkt["zeitpunkt"], "modus": SCHEMA["modus"], "app_version": SCHEMA["kontor_version"],
            "schemaversion": str(SCHEMA["schemaversion"]), "pruefwert": punkt["pruefwert"],
            "punkt": punkt["kennung"], "erzeugt_mit": "kontor-herstellen.py"}


def _zustand_aus_datei(con: sqlite3.Connection) -> dict:
    aus = {}
    for t, namen in SCHEMA["spalten"].items():
        aus[t] = {}
        for r in con.execute(f'SELECT {", ".join(namen)} FROM "{t}"'):
            aus[t][_schluessel(t, tuple(r))] = tuple(r)
    return aus


def schreiben(zustand: dict, punkt: dict, ziel: pathlib.Path) -> None:
    ziel = ziel.resolve()
    fd, tmp = tempfile.mkstemp(prefix=f".{ziel.name}.", dir=ziel.parent)
    os.close(fd)
    try:
        con = sqlite3.connect(tmp, isolation_level=None)
        try:
            con.executescript(SCHEMA["ddl"])
            con.execute("CREATE TABLE kontor_manifest (schluessel TEXT PRIMARY KEY, wert TEXT NOT NULL)")
            con.execute("BEGIN")
            for t, namen in SCHEMA["spalten"].items():
                zeilen = [zustand[t][k] for k in sorted(zustand.get(t, {}))]
                con.executemany(f'INSERT INTO "{t}" ({", ".join(namen)}) VALUES ({", ".join("?" * len(namen))})',
                                zeilen)
            con.executemany("INSERT INTO kontor_manifest (schluessel, wert) VALUES (?, ?)",
                            sorted(_manifest(punkt).items()))
            con.execute("COMMIT")
            con.execute("VACUUM")
            if pruefwert(_zustand_aus_datei(con)) != punkt["pruefwert"]:
                raise NichtHerstellbar("Prüfwert der geschriebenen Datei stimmt nicht")
        finally:
            con.close()
        os.replace(tmp, ziel)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ------------------------------------------------------------------------------------------- Bedienung


def _waehlen(punkte: dict, auswahl: str | None) -> str:
    liste = sorted(punkte.values(), key=lambda m: (m.get("zeitpunkt", ""), m.get("kennung", "")))
    if not liste:
        raise NichtHerstellbar("keine Punkte im Verzeichnis")
    if auswahl in (None, "", "neuester"):
        return liste[-1]["kennung"]
    if auswahl in punkte:
        return auswahl
    grenze = auswahl.replace(" ", "T")
    passend = [m for m in liste if m.get("zeitpunkt", "")[:len(grenze)] <= grenze]
    if not passend or not grenze[:4].isdigit():
        raise NichtHerstellbar(f"kein Punkt passt zu „{auswahl}“")
    return passend[-1]["kennung"]


def _groesse(n: int) -> str:
    return f"{n / 1024:.1f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="kontor-herstellen.py", description="Stellt aus Kontor-Sicherungspunkten eine "
                                "SQLite-Datei her, die sich lesen und in Kontor einspielen lässt.")
    p.add_argument("punkt", nargs="?", help="Kennung, „neuester“ (Vorgabe) oder Zeitpunkt wie 2026-11-28 bzw. "
                   "2026-11-28T14:00 (letzter Punkt bis dahin, UTC)")
    p.add_argument("-o", "--ausgabe", help="Zieldatei (Vorgabe: kontor-<datum>-<uhrzeit>.sqlite im aktuellen Ordner)")
    p.add_argument("--liste", action="store_true", help="Punkte anzeigen, nichts herstellen")
    p.add_argument("--verzeichnis", help="Ordner mit punkte.json (Vorgabe: Ordner dieser Datei)")
    a = p.parse_args(argv)
    ordner = pathlib.Path(a.verzeichnis) if a.verzeichnis else pathlib.Path(__file__).resolve().parent
    try:
        punkte = verzeichnis_lesen(ordner)
        if a.liste:
            for m in sorted(punkte.values(), key=lambda m: m.get("zeitpunkt", ""), reverse=True):
                marken = ", ".join(m.get("marken") or [])
                name = f" „{m['name']}“" if m.get("name") else ""
                print(f"{m['zeitpunkt']}  {m['kennung']}  {'Anker  ' if m.get('anker') else '       '}"
                      f"{_groesse(int(m.get('groesse') or 0)):>9}  {marken}{name}")
            return 0
        kennung = _waehlen(punkte, a.punkt)
        punkt = punkte[kennung]
        zustand = herstellen(ordner, punkte, kennung)
        ziel = pathlib.Path(a.ausgabe) if a.ausgabe else pathlib.Path.cwd() / (
            "kontor-" + punkt["zeitpunkt"][:10] + "-" + punkt["zeitpunkt"][11:13] + punkt["zeitpunkt"][14:16] + ".sqlite")
        schreiben(zustand, punkt, ziel)
    except NichtHerstellbar as f:
        print(f"Der Punkt ist nicht herstellbar: {f}", file=sys.stderr)
        return 1
    except OSError as f:
        print(f"Fehler beim Schreiben: {f.strerror or f}", file=sys.stderr)
        return 1
    buchungen = len(zustand.get("buchung", {}))
    print(f"{ziel} geschrieben: Punkt {kennung} vom {punkt['zeitpunkt']}, {buchungen} Buchungen, geprüft.")
    print("In Kontor einspielen: Sicherungspunkte › „Sicherung einspielen …“.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
