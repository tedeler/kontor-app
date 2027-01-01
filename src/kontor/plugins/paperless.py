"""Zugriff auf Paperless-ngx (Feature ``paperless``, D-357): echte Instanz über HTTP und Mock ohne Netz.

``PaperlessHttp`` spricht die REST-Schnittstelle von Paperless-ngx ab 2.14 bis 3.x: Version 9 der Schnittstelle, ältere
Server (406) ohne Versionsangabe. Beide Klassen bieten dieselben Methoden; Fehler sind immer ``PaperlessFehler`` mit
festen Texten (nie Antworten oder Ausnahmetexte des Servers, nie das Token). Kein Aufruf löscht ein Dokument.
"""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import logging
import pathlib
import re
import secrets
import sqlite3
import unicodedata
import urllib.parse
from typing import Any

from .. import netz
from ..config import KontorConfig

log = logging.getLogger("kontor.paperless")

SEITE = 25
BELEGE = 50   # so viele Dokumente je Suchtext und Filter prüft ein Regelwerk (D-380)
ZEITLIMIT, ZEITLIMIT_DATEI = 20.0, 120.0
_NEU = re.compile(r"New document id (\d+) created")
_DUBLETTE = re.compile(r"duplicate of .*#(\d+)")


class PaperlessFehler(Exception):
    """``code`` und ``text`` sind feste Texte. ``allgemein``: betrifft die Verbindung, nicht ein einzelnes Dokument."""

    TEXTE = {
        "paperless_nicht_eingerichtet": "Paperless ist nicht eingerichtet.",
        "paperless_nicht_erreichbar": "Paperless ist nicht erreichbar.",
        "paperless_anmeldung": "Paperless hat das Token abgelehnt.",
        "paperless_rechte": "Dem Paperless-Benutzer fehlen Rechte (Dokumente und benutzerdefinierte Felder ansehen, "
                            "hinzufügen und ändern).",
        "paperless_adresse": "Unter dieser Adresse antwortet kein Paperless (Umleitung oder andere Anwendung).",
        "paperless_antwort": "Paperless hat unerwartet geantwortet.",
        "paperless_feld": "Das Feld für den Link gibt es in Paperless schon mit einem anderen Datentyp (nötig: URL).",
        "geheimnisse_gesperrt": "Das Token ist gesperrt; bitte einmal anmelden bzw. entsperren.",
        "token_fehlt": "Das Token fehlt oder ist nicht lesbar.",
        "paperless_rechte_namen": "Dem Paperless-Benutzer fehlt das Recht, Tags, Korrespondenten und Dokumenttypen anzusehen; ohne sie "
                                  "lassen sich die Regeln nicht prüfen.",
        # je Dokument
        "paperless_unbekannt": "Das Dokument gibt es in Paperless nicht (mehr).",
        "paperless_rechte_dokument": "Der Paperless-Benutzer von Kontor darf dieses Dokument dort nicht ansehen und ändern. Gib "
                                     "ihm die Rechte am Dokument – auch in einem Arbeitsablauf, der sie beim Hinzufügen setzt.",
        "paperless_typ": "Paperless nimmt diesen Dateityp nicht an. E-Mails brauchen dort Tika und Gotenberg.",
        "paperless_abgelehnt": "Paperless hat die Datei abgelehnt.",
        "paperless_verarbeitung": "Paperless konnte die Datei nicht verarbeiten.",
        "paperless_papierkorb": "Dieselbe Datei liegt in Paperless im Papierkorb. Dort wiederherstellen oder endgültig "
                                "löschen.",
        "paperless_abweichend": "Die Datei in Paperless weicht vom Original ab; das Original bleibt in Kontor.",
    }
    JE_DOKUMENT = ("paperless_unbekannt", "paperless_rechte_dokument", "paperless_typ", "paperless_abgelehnt", "paperless_verarbeitung",
                   "paperless_papierkorb", "paperless_abweichend")

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
        self.text = self.TEXTE[code]
        self.nummer: int | None = None   # Dokument in Paperless, an dem es scheiterte, wenn es schon dort liegt

    @property
    def allgemein(self) -> bool:
        return self.code not in self.JE_DOKUMENT


def summen(roh: bytes) -> set[str]:
    """Prüfsummen, wie Paperless sie führt: MD5 (2.x) bzw. SHA-256 (3.x)."""
    return {hashlib.md5(roh, usedforsecurity=False).hexdigest(), hashlib.sha256(roh).hexdigest()}


def _ist_kontoumsaetze(titel: str) -> bool:
    return "kontoumsätze" in unicodedata.normalize("NFC", titel).casefold()


def _ganzzahl(wert: Any) -> int | None:
    if isinstance(wert, dict):
        wert = wert.get("id")
    try:
        return int(wert) if wert is not None and not isinstance(wert, bool) else None
    except (TypeError, ValueError):
        return None


_AN_DOKUMENT = re.compile(r"documents/\d+/")
# Vorschaubild im Mock-Modus: ein graues Blatt (PNG, 2 × 3 Punkte)
_MOCK_BILD = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAADCAAAAACcgYFdAAAADUlEQVR4nGO4cYMBjAAW0QURhFUcMQAAAABJRU5ErkJggg==")


def auftrag_deuten(a: dict) -> tuple[str, int | None]:
    """Auftrag der Verarbeitung → (``laeuft``, None), (``fertig``, Dokument) oder ``PaperlessFehler``. Eine erkannte
    Dublette zählt als fertig: Das Dokument liegt schon in Paperless."""
    status = str(a.get("status") or "").upper()
    daten = a.get("result_data") if isinstance(a.get("result_data"), dict) else {}
    text = " ".join(str(x) for x in (a.get("result"), daten.get("reason"), daten.get("error_message")) if x)
    if status not in ("SUCCESS", "FAILURE", "REVOKED"):
        return "laeuft", None
    if "trash" in text or daten.get("duplicate_in_trash"):
        raise PaperlessFehler("paperless_papierkorb")
    muster = _NEU.search(text) if status == "SUCCESS" else _DUBLETTE.search(text)
    kandidaten = [a.get("related_document"), *(a.get("related_document_ids") or []), daten.get("document_id"),
                  *(a.get("duplicate_documents") or []), daten.get("duplicate_of"), muster and muster.group(1)]
    for k in kandidaten:
        pid = _ganzzahl(k)
        if pid is not None:
            return "fertig", pid
    raise PaperlessFehler("paperless_verarbeitung")


class PaperlessHttp:
    def __init__(self, config: KontorConfig, basis: str, token: str) -> None:
        self.config = config
        self.basis = basis
        self._token = token
        self._version = "; version=9"
        self._felder: dict[str, int] = {}   # Name → Nummer; ein Zugriff lebt nur für einen Lauf
        self._namen: dict[tuple[str, int], str] = {}

    def __repr__(self) -> str:   # nie das Token
        return f"PaperlessHttp({self.basis!r})"

    # ---------------------------------------------------------------- Anfragen
    def _anfrage(self, methode: str, pfad: str, parameter: dict | None = None, koerper: bytes | None = None,
                 typ: str | None = None, zeitlimit: float = ZEITLIMIT) -> netz.HttpAntwort:
        url = f"{self.basis}/api/{pfad}" + (f"?{urllib.parse.urlencode(parameter)}" if parameter else "")
        while True:
            koepfe = {"Authorization": f"Token {self._token}", "Accept": f"application/json{self._version}",
                      "Accept-Language": "en"}
            if typ:
                koepfe["Content-Type"] = typ
            try:
                a = netz.http_anfrage(self.config, methode, url, koerper, koepfe, zeitlimit)
            except (OSError, http.client.HTTPException, ValueError) as exc:
                log.info("Paperless nicht erreichbar (%s)", type(exc).__name__)
                raise PaperlessFehler("paperless_nicht_erreichbar") from None
            if a.status == 406 and self._version:   # älterer Server: ohne Versionsangabe (die Ablehnung kommt vor
                self._version = ""                  # jeder Verarbeitung, auch schreibende Anfragen sind wiederholbar)
                continue
            break
        if a.status < 300:
            return a
        if a.status == 403 and _AN_DOKUMENT.match(pfad):   # D-368: Rechte je Dokument, nicht der Zugang als Ganzes
            raise PaperlessFehler("paperless_rechte_dokument")
        code = {401: "paperless_anmeldung", 403: "paperless_rechte", 404: "paperless_unbekannt"}.get(a.status)
        if code is None:
            if a.status < 400:
                code = "paperless_adresse"
            elif a.status in (400, 413, 415):
                code = "paperless_typ" if b"not supported" in a.koerper else "paperless_abgelehnt"
            else:
                code = "paperless_antwort"
        raise PaperlessFehler(code)

    def _json(self, methode: str, pfad: str, parameter: dict | None = None, daten: Any = None) -> Any:
        a = self._anfrage(methode, pfad, parameter, None if daten is None else json.dumps(daten).encode("utf-8"),
                          None if daten is None else "application/json")
        try:
            return json.loads(a.koerper)
        except ValueError:
            raise PaperlessFehler("paperless_adresse") from None

    def _liste(self, pfad: str, parameter: dict) -> tuple[list[dict], int]:
        d = self._json("GET", pfad, parameter)
        zeilen = d.get("results") if isinstance(d, dict) else d
        if not isinstance(zeilen, list) or not all(isinstance(z, dict) for z in zeilen):
            raise PaperlessFehler("paperless_antwort")
        return zeilen, (d.get("count") if isinstance(d, dict) else None) or len(zeilen)

    # ---------------------------------------------------------------- Lesen
    def pruefen(self, feld: str) -> None:
        try:
            self._liste("documents/", {"page_size": 1, "fields": "id"})
        except PaperlessFehler as f:
            if f.code == "paperless_unbekannt":   # 404 schon auf der Liste: kein Paperless unter dieser Adresse
                raise PaperlessFehler("paperless_adresse") from None
            raise
        self._feld(feld, anlegen=False)

    def suchen(self, text: str, seite: int, von: str | None = None, bis: str | None = None) -> dict:
        par: dict[str, Any] = {"page_size": SEITE, "page": seite, "ordering": "-created", "truncate_content": "true",
                               "fields": "id,title,created,correspondent"}
        if text:
            par["title_content"] = text   # ab 3.x heißt der Filter auch „text“; diesen Namen kennen alle Versionen
        if von and bis:
            par["created__date__gte"], par["created__date__lte"] = von, bis
        zeilen, gesamt = self._liste("documents/", par)
        kids = sorted({z["correspondent"] for z in zeilen if isinstance(z.get("correspondent"), int)})
        namen: dict[int, str] = {}
        if kids:
            try:
                namen = {k["id"]: str(k["name"]) for k in self._liste(
                    "correspondents/", {"id__in": ",".join(map(str, kids)), "page_size": SEITE})[0]}
            except (PaperlessFehler, KeyError):   # ohne Recht auf Korrespondenten: ohne Namen
                namen = {}
        return {"gesamt": gesamt, "treffer": [
            {"paperless_id": z["id"], "titel": str(z.get("title") or ""), "datum": str(z.get("created") or "")[:10] or None,
             "korrespondent": namen.get(z.get("correspondent"))} for z in zeilen if isinstance(z.get("id"), int)]}

    def belege_suchen(self, text: str, von: str | None, bis: str | None) -> tuple[list[dict], bool]:
        """D-380: Dokumente, bei denen Titel, Inhalt oder Korrespondent *text* enthält, mit allem, was Regeln prüfen; dazu, ob es
        mehr gibt als die geladenen."""
        par: dict[str, Any] = {"page_size": BELEGE, "ordering": "-created",
                               "fields": "id,title,created,correspondent,document_type,tags,original_file_name,content"}
        par |= {"created__date__gte": von} if von else {}
        par |= {"created__date__lte": bis} if bis else {}
        gefunden: dict[int, dict] = {}
        mehr = False
        for filter_ in ("title_content", "correspondent__name__icontains"):
            zeilen, gesamt = self._liste("documents/", {**par, filter_: text})
            mehr |= gesamt > len(zeilen)
            gefunden |= {z["id"]: z for z in zeilen if isinstance(z.get("id"), int)}
        for art, feld in (("tags", "tags"), ("correspondents", "correspondent"), ("document_types", "document_type")):
            self._namen_laden(art, {n for z in gefunden.values() for n in (z.get(feld) if feld == "tags" else [z.get(feld)]) or []})

        def name(art: str, n: Any) -> str | None:
            return self._namen.get((art, n)) if isinstance(n, int) else None
        return [{"paperless_id": i, "titel": str(z.get("title") or ""), "datum": str(z.get("created") or "")[:10] or None,
                 "korrespondent": name("correspondents", z.get("correspondent")), "typ": name("document_types", z.get("document_type")),
                 "tags": sorted(x for n in z.get("tags") or [] if (x := name("tags", n))), "dateiname": str(z.get("original_file_name") or ""),
                 "inhalt": str(z.get("content") or "")} for i, z in gefunden.items()], mehr

    def _namen_laden(self, art: str, nummern: set) -> None:
        """Namen zu Nummern; was der Benutzer nicht sehen darf, heißt nach seiner Nummer. Ohne Recht auf die Liste ein Fehler:
        Sonst griffe „sonst alle“, obwohl das Tag vorhanden ist."""
        neu = sorted(n for n in nummern if isinstance(n, int) and (art, n) not in self._namen)
        for i in range(0, len(neu), 100):
            teil = neu[i:i + 100]
            try:
                zeilen, _ = self._liste(f"{art}/", {"id__in": ",".join(map(str, teil)), "page_size": 100})
            except PaperlessFehler as f:
                raise PaperlessFehler("paperless_rechte_namen") if f.code == "paperless_rechte" else f from None
            self._namen |= {(art, n): f"#{n}" for n in teil} | {(art, z["id"]): str(z.get("name") or "") for z in zeilen if "id" in z}

    def _csv_suchen(self, filter_: tuple[str, ...], begriff: str) -> list[dict]:
        """CSV-Dateien, auf die einer der Filter passt, jüngste zuerst."""
        gefunden: dict[int, dict] = {}
        for name in filter_:
            seite, weiter = 1, True
            while weiter and seite <= 20:
                zeilen, gesamt = self._liste("documents/", {name: begriff, "page_size": 100, "page": seite, "ordering": "-created",
                                                            "fields": "id,title,created,original_file_name"})
                gefunden |= {z["id"]: z for z in zeilen if isinstance(z.get("id"), int)
                             and str(z.get("original_file_name") or "").casefold().endswith(".csv")}
                weiter, seite = seite * 100 < gesamt, seite + 1
        return [{"paperless_id": i, "titel": str(z.get("title") or ""), "datum": str(z.get("created") or "")[:10] or None}
                for i, z in sorted(gefunden.items(), key=lambda x: (str(x[1].get("created") or ""), x[0]), reverse=True)]

    def paypal_auszuege(self) -> list[dict]:
        """CSV-Dateien, bei denen Titel, Korrespondent oder ein Tag „PayPal“ nennt (D-372), mit Inhalt (``roh``)."""
        return [self.auszug(**d) for d in self._csv_suchen(("title__icontains", "correspondent__name__icontains", "tags__name__icontains"), "paypal")]

    def kontoumsaetze(self) -> list[dict]:
        """CSV-Dateien mit „Kontoumsätze“ im Titel (D-381), mit Inhalt (``roh``). Gesucht wird ohne den Umlaut: Den vergleicht SQLite
        nur mit gleicher Schreibweise."""
        return [self.auszug(**d) for d in self._csv_suchen(("title__icontains",), "kontoums") if _ist_kontoumsaetze(d["titel"])]

    def auszug(self, paperless_id: int, titel: str, datum: str | None) -> dict:
        """Ein Auszug mit dem Inhalt der neuesten Dateiversion (die liefert Paperless ohne Angabe einer Version), immer frisch geladen."""
        d = {"paperless_id": paperless_id, "titel": titel, "datum": datum, "roh": None, "fehler": None}
        try:
            return {**d, "roh": self.inhalt(paperless_id, True)[1]}
        except PaperlessFehler as f:
            if f.allgemein:
                raise
            return {**d, "fehler": f.text}

    def _dokument(self, pid: int) -> dict:
        """Ohne Leserecht meldet Paperless das Dokument als nicht vorhanden (404); erst die Metadaten sagen „verboten“."""
        try:
            return self._json("GET", f"documents/{pid}/")
        except PaperlessFehler as f:
            if f.code == "paperless_unbekannt":
                self._anfrage("GET", f"documents/{pid}/metadata/")   # 403 → paperless_rechte_dokument, 404 → unbekannt
            raise

    def dokument(self, pid: int) -> dict:
        d = self._dokument(pid)
        m = self._json("GET", f"documents/{pid}/metadata/")
        return {"titel": str(d.get("title") or ""), "mime_typ": str(m.get("original_mime_type") or "")
                or "application/octet-stream", "groesse": _ganzzahl(m.get("original_size")) or 0,
                "datum": str(d.get("created") or "")[:10] or None}

    def pruefsummen(self, pid: int) -> set[str]:
        return {str(self._json("GET", f"documents/{pid}/metadata/").get("original_checksum") or "").lower()}

    def finden(self, roh: bytes) -> int | None:
        """Dokument mit genau diesem Original. Unbekannte Filter übergeht Paperless stillschweigend, deshalb wird der
        Treffer gegen seine Prüfsumme geprüft."""
        for summe in sorted(summen(roh)):
            zeilen, _ = self._liste("documents/", {"checksum__iexact": summe, "page_size": 2, "fields": "id"})
            if len(zeilen) == 1 and summe in self.pruefsummen(zeilen[0]["id"]):
                return zeilen[0]["id"]
        return None

    def inhalt(self, pid: int, original: bool) -> tuple[str, bytes]:
        a = self._anfrage("GET", f"documents/{pid}/{'download' if original else 'preview'}/",
                          {"original": "true"} if original else None, zeitlimit=ZEITLIMIT_DATEI)
        return a.koepfe.get("content-type", "").split(";")[0].strip().lower() or "application/octet-stream", a.koerper

    def bild(self, pid: int) -> tuple[str, bytes]:
        a = self._anfrage("GET", f"documents/{pid}/thumb/")
        return a.koepfe.get("content-type", "").split(";")[0].strip().lower(), a.koerper

    # ---------------------------------------------------------------- Schreiben
    def hochladen(self, dateiname: str, typ: str, roh: bytes) -> str:
        grenze = "kontor-" + secrets.token_hex(16)
        name = dateiname.replace('"', "'").replace("\\", "_").replace("\r", " ").replace("\n", " ")
        koerper = (f'--{grenze}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\n'
                   f"Content-Type: {typ}\r\n\r\n").encode("utf-8") + roh + f"\r\n--{grenze}--\r\n".encode("ascii")
        a = self._anfrage("POST", "documents/post_document/", None, koerper, f"multipart/form-data; boundary={grenze}",
                          ZEITLIMIT_DATEI)
        kennung = a.koerper.decode("utf-8", "replace").strip().strip('"')
        if not re.fullmatch(r"[0-9A-Za-z-]{8,64}", kennung):
            raise PaperlessFehler("paperless_antwort")
        return kennung

    def auftrag(self, kennung: str) -> tuple[str, int | None]:
        zeilen, _ = self._liste("tasks/", {"task_id": kennung})
        treffer = [z for z in zeilen if z.get("task_id") == kennung]
        return auftrag_deuten(treffer[0]) if treffer else ("laeuft", None)

    def _feld(self, name: str, anlegen: bool = True) -> int | None:
        if name in self._felder:
            return self._felder[name]
        for z in self._liste("custom_fields/", {"page_size": 1000})[0]:
            if z.get("name") == name:
                if z.get("data_type") != "url":
                    raise PaperlessFehler("paperless_feld")
                self._felder[name] = z["id"]
                return z["id"]
        if not anlegen:
            return None
        self._felder[name] = self._json("POST", "custom_fields/", None, {"name": name, "data_type": "url"})["id"]
        return self._felder[name]

    def link_setzen(self, pid: int, feld: str, url: str | None) -> None:
        """Nur das eine Feld ändern; ``custom_fields`` ersetzt immer die ganze Liste, also die übrigen mitgeben."""
        fid = self._feld(feld, anlegen=url is not None)
        if fid is None:
            return
        alt = self._dokument(pid).get("custom_fields")
        if not isinstance(alt, list):
            raise PaperlessFehler("paperless_antwort")
        neu = [{"field": f["field"], "value": f["value"]} for f in alt if f.get("field") != fid]
        if url is not None:
            neu.append({"field": fid, "value": url})
        if {f["field"]: f["value"] for f in alt} != {f["field"]: f["value"] for f in neu}:
            self._json("PATCH", f"documents/{pid}/", None, {"custom_fields": neu})


class MockPaperless:
    """Paperless im Mock-Modus: eine SQLite-Datei neben der Mock-Datenbank, nie Netzwerkzugriff."""

    def __init__(self, pfad: pathlib.Path) -> None:
        self.pfad = pfad
        with self._con() as con:
            con.executescript(
                "CREATE TABLE IF NOT EXISTS dokument (id INTEGER PRIMARY KEY AUTOINCREMENT, titel TEXT, typ TEXT,"
                " inhalt BLOB, korrespondent TEXT, felder TEXT NOT NULL DEFAULT '{}', datum TEXT);"
                "CREATE TABLE IF NOT EXISTS auftrag (kennung TEXT PRIMARY KEY, dokument_id INTEGER);"
                "CREATE TABLE IF NOT EXISTS schalter (name TEXT PRIMARY KEY, an INTEGER);")
            if "datum" not in {r[1] for r in con.execute("PRAGMA table_info(dokument)")}:   # Datei einer früheren Version
                con.execute("ALTER TABLE dokument ADD COLUMN datum TEXT")
            if "tags" not in {r[1] for r in con.execute("PRAGMA table_info(dokument)")}:   # D-380
                for spalte in ("tags TEXT NOT NULL DEFAULT '[]'", "dokumenttyp TEXT", "text TEXT NOT NULL DEFAULT ''",
                               "dateiname TEXT NOT NULL DEFAULT ''"):
                    con.execute(f"ALTER TABLE dokument ADD COLUMN {spalte}")

    @classmethod
    def fuer(cls, config: KontorConfig) -> MockPaperless:
        p = pathlib.Path(config.aktive_datenbank)
        return cls(p.with_name(p.name + ".paperless-mock"))

    class _Con(sqlite3.Connection):
        def __exit__(self, *a):   # type: ignore[override]
            super().__exit__(*a)
            self.close()

    def _con(self) -> sqlite3.Connection:
        return sqlite3.connect(self.pfad, timeout=30, factory=self._Con)

    def _wert(self, spalten: str, pid: int) -> tuple:
        with self._con() as con:
            r = con.execute(f"SELECT {spalten} FROM dokument WHERE id = ?", (pid,)).fetchone()
        if r is None:
            raise PaperlessFehler("paperless_unbekannt")
        if self._an(f"gesperrt:{pid}"):
            raise PaperlessFehler("paperless_rechte_dokument")
        return r

    def _an(self, name: str) -> bool:
        with self._con() as con:
            r = con.execute("SELECT an FROM schalter WHERE name = ?", (name,)).fetchone()
        return r is not None and bool(r[0])

    # nur für Tests und Vorführungen
    def anlegen(self, titel: str, roh: bytes, dateiname: str, korrespondent: str | None = None,
                felder: dict | None = None, typ: str = "application/pdf", datum: str | None = None,
                tags: list[str] | None = None, dokumenttyp: str | None = None, text: str = "") -> int:
        with self._con() as con:
            return con.execute("INSERT INTO dokument (titel, typ, inhalt, korrespondent, felder, datum, tags, dokumenttyp, text,"
                               " dateiname) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                               (titel, typ, roh, korrespondent, json.dumps(felder or {}), datum, json.dumps(tags or []), dokumenttyp, text,
                                dateiname)).lastrowid or 0

    def anzahl(self) -> int:
        with self._con() as con:
            return con.execute("SELECT COUNT(*) FROM dokument").fetchone()[0]

    def schalten(self, name: str, an: bool) -> None:
        with self._con() as con:
            con.execute("INSERT OR REPLACE INTO schalter VALUES (?, ?)", (name, int(an)))

    def felder(self, pid: int) -> dict:
        return json.loads(self._wert("felder", pid)[0])

    def pruefen(self, feld: str) -> None:
        return None

    def suchen(self, text: str, seite: int, von: str | None = None, bis: str | None = None) -> dict:
        with self._con() as con:
            zeilen = [r for r in con.execute("SELECT id, titel, korrespondent, datum FROM dokument ORDER BY id DESC")
                      if text.casefold() in f"{r[1]} {r[2] or ''}".casefold() and (not (von and bis and r[3]) or von <= r[3] <= bis)]
        zeilen = [r for r in zeilen if not self._an(f"gesperrt:{r[0]}")]
        return {"gesamt": len(zeilen), "treffer": [
            {"paperless_id": r[0], "titel": r[1], "datum": r[3], "korrespondent": r[2]}
            for r in zeilen[(seite - 1) * SEITE:seite * SEITE]]}

    def belege_suchen(self, text: str, von: str | None, bis: str | None) -> tuple[list[dict], bool]:
        with self._con() as con:
            zeilen = con.execute("SELECT id, titel, datum, korrespondent, dokumenttyp, tags, dateiname, text FROM dokument ORDER BY id DESC").fetchall()
        treffer = [r for r in zeilen if text.casefold() in f"{r[1]}\n{r[3] or ''}\n{r[7]}".casefold() and not self._an(f"gesperrt:{r[0]}")
                   and (not r[2] or (von or "") <= r[2] <= (bis or "9"))]
        return [{"paperless_id": r[0], "titel": r[1], "datum": r[2], "korrespondent": r[3], "typ": r[4], "tags": sorted(json.loads(r[5])),
                 "dateiname": r[6], "inhalt": r[7]} for r in treffer[:BELEGE]], len(treffer) > BELEGE

    def _csv(self) -> list[tuple]:
        with self._con() as con:
            return list(con.execute("SELECT id, titel, datum, korrespondent FROM dokument WHERE typ = 'text/csv' ORDER BY id DESC"))

    def paypal_auszuege(self) -> list[dict]:
        return [self.auszug(*r[:3]) for r in self._csv() if "paypal" in f"{r[1]} {r[3] or ''}".casefold()]

    def kontoumsaetze(self) -> list[dict]:
        return [self.auszug(*r[:3]) for r in self._csv() if _ist_kontoumsaetze(r[1])]

    def auszug(self, paperless_id: int, titel: str, datum: str | None) -> dict:
        return {"paperless_id": paperless_id, "titel": titel, "datum": datum, "roh": self._wert("inhalt", paperless_id)[0], "fehler": None}

    def dokument(self, pid: int) -> dict:
        t, typ, n, datum = self._wert("titel, typ, length(inhalt), datum", pid)
        return {"titel": t, "mime_typ": typ, "groesse": n, "datum": datum}

    def pruefsummen(self, pid: int) -> set[str]:
        return summen(self._wert("inhalt", pid)[0])

    def finden(self, roh: bytes) -> int | None:
        with self._con() as con:
            r = con.execute("SELECT id FROM dokument WHERE inhalt = ?", (roh,)).fetchone()
        return r[0] if r else None

    def bild(self, pid: int) -> tuple[str, bytes]:
        self._wert("id", pid)
        return "image/png", _MOCK_BILD

    def inhalt(self, pid: int, original: bool) -> tuple[str, bytes]:
        typ, roh = self._wert("typ, inhalt", pid)
        return typ, roh

    def hochladen(self, dateiname: str, typ: str, roh: bytes) -> str:
        with self._con() as con:
            aus = con.execute("SELECT an FROM schalter WHERE name = 'mails'").fetchone()
        if typ == "message/rfc822" and aus is not None and not aus[0]:
            raise PaperlessFehler("paperless_typ")
        pid = self.anlegen(dateiname.rpartition(".")[0] or dateiname, roh, dateiname, typ=typ)
        if self._an("neue_gesperrt"):   # wie ein Arbeitsablauf, der Kontors Benutzer die Rechte entzieht
            self.schalten(f"gesperrt:{pid}", True)
        kennung = secrets.token_hex(16)
        with self._con() as con:
            con.execute("INSERT INTO auftrag VALUES (?, ?)", (kennung, pid))
        return kennung

    def auftrag(self, kennung: str) -> tuple[str, int | None]:
        with self._con() as con:
            r = con.execute("SELECT dokument_id FROM auftrag WHERE kennung = ?", (kennung,)).fetchone()
        return ("fertig", r[0]) if r else ("laeuft", None)

    def link_setzen(self, pid: int, feld: str, url: str | None) -> None:
        f = self.felder(pid)
        f.pop(feld, None)
        if url is not None:
            f[feld] = url
        with self._con() as con:
            con.execute("UPDATE dokument SET felder = ? WHERE id = ?", (json.dumps(f), pid))


__all__ = ["PaperlessFehler", "PaperlessHttp", "MockPaperless", "auftrag_deuten", "summen", "SEITE"]
