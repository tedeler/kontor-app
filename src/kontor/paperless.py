"""Dokumente in Paperless-ngx (Feature ``paperless``, D-357, ``spec/api/paperless.md``).

Kontor hält zu jedem Dokument nur einen Verweis (Tabelle ``dokument_paperless``, Teil der Objektart ``dokument``).
Inhalte liegen in Kontor nur im **Ausgang**: vom Anhängen, bis Paperless die Datei verarbeitet hat und ihre Prüfsumme
stimmt. ``PaperlessDienst`` gleicht im Hintergrund ab:

1. Ausgang: hochladen, Verarbeitung abwarten, prüfen, zum Verweis machen (eine protokollierte Änderung je Lauf,
   Quelle ``paperless``). Der Inhalt entfällt mit dem Kürzen des Protokolls (``protokoll.kuerzen``), bis dahin geht
   Rückgängig.
2. Links: In Paperless trägt jedes verknüpfte Dokument den Link zu seinen Buchungen in einem eigenen Feld.

Betriebszustand (nie Protokoll oder Sicherung): Einstellungen in ``meta`` (``paperless``), das Token im
Geheimnisspeicher, ``paperless_auftrag`` (Stand je Dokument im Ausgang), ``paperless_link`` (gesetzte Links).
Netzzugriffe laufen nie in einer offenen Transaktion. In Paperless wird nie ein Dokument gelöscht.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
import threading
import time
import urllib.parse
from collections.abc import Callable
from typing import Any

from . import buch, db, dokumente, protokoll
from .config import KontorConfig
from .plugins.paperless import MockPaperless, PaperlessFehler, PaperlessHttp, summen
from .validierung import Validierungsfehler, fehler_eintrag

log = logging.getLogger("kontor.paperless")

META, META_STAND = "paperless", "paperless_stand"
GEHEIMNIS = "paperless-token"
FELD = "Kontor"
MAX_OFFEN = 10                 # Dateien, die Paperless gleichzeitig verarbeiten soll (Übernahme des Bestands)
AUFTRAG_FRIST = 3600.0         # so lange darf Paperless einen Auftrag nicht kennen, dann neuer Versuch
ANFRAGE_FRIST = 8.0            # so lange setzt „Jetzt abgleichen“ Links, den Rest erledigt der Hintergrundlauf
IM_PAPERLESS = "dokument:"     # Kennung im Ausgang: liegt schon dort (Nummer), ist aber noch nicht geprüft
WARTEN = (60.0, 600.0, 3600.0, 21600.0)   # nächster Versuch nach einer Ablehnung


# ====================================================================================== Einstellungen


def _adresse(d: dict, name: str) -> str | None:
    wert = (d.get(name) or "").strip().rstrip("/")
    if not wert:
        return None
    try:
        t = urllib.parse.urlsplit(wert)
        gut = t.scheme in ("http", "https") and t.hostname and "@" not in t.netloc and not t.query and not t.fragment
        _ = t.port
    except ValueError:
        gut = False
    if not gut or any(c.isspace() or ord(c) < 33 for c in wert):
        raise Validierungsfehler([fehler_eintrag(["body", name], "Eine Adresse mit http:// oder https:// erwartet.")])
    return wert


def pruefen(config: KontorConfig, d: dict) -> dict:
    """Fachliche Prüfung (nach der Typprüfung in ``app``); liefert die gespeicherte Form ohne Token."""
    e = {"url": _adresse(d, "url"), "link_url": _adresse(d, "link_url"), "kontor_url": _adresse(d, "kontor_url"),
         "feld": (d.get("feld") or "").strip() or FELD}
    if e["url"] is None:
        raise Validierungsfehler([fehler_eintrag(["body", "url"], "Die Adresse von Paperless fehlt.")])
    if e["kontor_url"] is None:
        if not config.oeffentliche_url:
            raise Validierungsfehler([fehler_eintrag(["body", "kontor_url"], "Die Adresse von Kontor fehlt; sie steht "
                                                     "in den Links, die Paperless zeigt.")])
        e["kontor_url"] = config.oeffentliche_url.rstrip("/")
    return e


def einstellungen(con) -> dict | None:
    r = con.execute("SELECT wert FROM meta WHERE schluessel = ?", (META,)).fetchone()
    try:
        e = json.loads(r[0]) if r is not None else None
    except ValueError:
        return None
    return e if isinstance(e, dict) and e.get("url") else None


def _meta_setzen(con, schluessel: str, wert: dict) -> None:
    con.execute("INSERT INTO meta (schluessel, wert) VALUES (?, ?) ON CONFLICT(schluessel) DO UPDATE SET"
                " wert = excluded.wert", (schluessel, json.dumps(wert, ensure_ascii=False)))


def token_gesetzt(con) -> bool:
    return con.execute("SELECT 1 FROM geheimnis WHERE name = ?", (GEHEIMNIS,)).fetchone() is not None


def speichern(con, geheimnisse, e: dict, token: str | None) -> None:
    alt = einstellungen(con)
    if token is None and (not token_gesetzt(con) or alt is None or alt["url"] != e["url"]):
        raise Validierungsfehler([fehler_eintrag(["body", "token"], "Das Token fehlt (bei einer neuen Adresse neu "
                                                 "eingeben).")])
    _meta_setzen(con, META, e)
    con.execute("DELETE FROM meta WHERE schluessel = ?", (META_STAND,))
    con.execute("UPDATE paperless_auftrag SET naechster = 0")
    if token is not None:
        geheimnisse.setzen(con, GEHEIMNIS, token)


def entfernen(con, geheimnisse) -> None:
    """Nur die Verbindung; Verweise und die Links in Paperless bleiben."""
    con.execute("DELETE FROM meta WHERE schluessel IN (?, ?)", (META, META_STAND))
    geheimnisse.loeschen(con, GEHEIMNIS)


def _link_soll(e: dict) -> tuple[str, str]:
    """Feld und Anfang der Links, die in Paperless stehen sollen; dahinter die Nummer des Dokuments."""
    return e["feld"], e["kontor_url"] + "/paperless/"


def stand(con) -> dict:
    r = con.execute("SELECT wert FROM meta WHERE schluessel = ?", (META_STAND,)).fetchone()
    s = json.loads(r[0]) if r is not None else {}
    code = s.get("fehler")
    abgelehnt = [{"dokument_id": x["id"], "dateiname": x["dateiname"], "code": x["fehler"],
                  "text": PaperlessFehler.TEXTE[x["fehler"]]} for x in con.execute(
        "SELECT d.id, d.dateiname, a.fehler FROM dokument d JOIN paperless_auftrag a ON a.dokument_id = d.id"
        " WHERE d.sha256 IS NOT NULL AND a.fehler IS NOT NULL ORDER BY d.id")]
    e = einstellungen(con)
    gesetzt = con.execute("SELECT COUNT(*) FROM dokument_paperless p JOIN paperless_link l ON l.paperless_id = p.paperless_id"
                          " WHERE l.feld = ? AND l.url = ? || p.paperless_id", _link_soll(e)).fetchone()[0] if e else 0
    links = {"gesamt": con.execute("SELECT COUNT(*) FROM dokument_paperless").fetchone()[0], "gesetzt": gesetzt, "fehler": [
        {"paperless_id": x["paperless_id"], "dateiname": x["dateiname"], "code": x["fehler"],
         "text": PaperlessFehler.TEXTE[x["fehler"]]} for x in con.execute(
            "SELECT f.paperless_id, d.dateiname, f.fehler FROM paperless_link_fehler f JOIN dokument_paperless p"
            " ON p.paperless_id = f.paperless_id JOIN dokument d ON d.id = p.dokument_id ORDER BY f.paperless_id")]}
    return {"links": links, "ausstehend": con.execute("SELECT COUNT(*) FROM dokument WHERE sha256 IS NOT NULL").fetchone()[0],
            "verweise": con.execute("SELECT COUNT(*) FROM dokument_paperless").fetchone()[0],
            "zuletzt": s.get("zuletzt"), "abgelehnt": abgelehnt,
            "fehler": {"code": code, "text": PaperlessFehler.TEXTE[code], "seit": s["seit"]} if code else None}


def sicht(con) -> dict:
    e = einstellungen(con)
    leer = {"url": None, "link_url": None, "kontor_url": None, "feld": FELD}
    return dict(e or leer, eingerichtet=e is not None, token_gesetzt=e is not None and token_gesetzt(con),
                stand=stand(con))


def _oberflaeche(con) -> str:
    """Adresse der Dokumente in der Oberfläche von Paperless."""
    e = einstellungen(con)
    if e is None:
        raise PaperlessFehler("paperless_nicht_eingerichtet")
    return f"{e.get('link_url') or e['url']}/documents"


def dokument_adresse(con, pid: int) -> str:
    return f"{_oberflaeche(con)}/{pid}/details"


def adresse_oder_nichts(con, pid: int) -> str | None:
    try:
        return dokument_adresse(con, pid)
    except PaperlessFehler:
        return None


def buchungen_zu(con, pid: int) -> dict:
    r = con.execute("SELECT d.id, d.dateiname FROM dokument d JOIN dokument_paperless p ON p.dokument_id = d.id"
                    " WHERE p.paperless_id = ?", (buch.sichere_id(pid),)).fetchone()
    if r is None:
        raise buch.nicht_gefunden("Eine Buchung zu diesem Dokument")
    erwartungen = dokumente.erwartungen_von(con, r["id"])
    return {"paperless_id": pid, "dokument_id": r["id"], "dateiname": r["dateiname"],
            "buchung_ids": dokumente._buchungen_von(con, r["id"]),
            **({"erwartung_ids": erwartungen} if erwartungen else {})}


# ====================================================================================== Suche und Vorschläge (D-368)

_LINK = re.compile(r"https?://\S*/documents/(\d{1,15})(?:[/?#]\S*)?")
_NUMMER = re.compile(r"#?(\d{1,15})")
_KEIN_NAME = {"gmbh", "mbh", "ohne", "dankt", "danke", "sagt", "online", "deutschland", "europe", "bank"}
VORSCHLAEGE = 8


def treffer_ergaenzen(con, treffer: list[dict]) -> list[dict]:
    """Je Treffer die Adresse in Paperless und an wie vielen Buchungen er schon hängt."""
    basis = _oberflaeche(con)
    zahl = dict(con.execute("SELECT p.paperless_id, COUNT(b.buchung_id) FROM dokument_paperless p LEFT JOIN dokument_buchung b"
                            " ON b.dokument_id = p.dokument_id GROUP BY p.paperless_id").fetchall())
    return [{**t, "adresse": f"{basis}/{t['paperless_id']}/details", "buchungen": zahl.get(t["paperless_id"], 0)} for t in treffer]


def _ein_treffer(client, pid: int) -> dict | None:
    try:
        d = client.dokument(pid)
    except PaperlessFehler as f:
        if f.code != "paperless_unbekannt":
            raise
        return None
    return {"gesamt": 1, "treffer": [{"paperless_id": pid, "titel": d["titel"], "datum": d.get("datum"), "korrespondent": None}]}


def suchen(client, text: str, seite: int) -> dict:
    """Suche nach Titel und Inhalt. Ein eingefügter Link auf ein Dokument oder seine Nummer führt direkt dorthin."""
    link, nummer = _LINK.fullmatch(text), _NUMMER.fullmatch(text)
    if link or nummer:
        direkt = _ein_treffer(client, int((link or nummer).group(1)))   # type: ignore[union-attr]
        if direkt or link:
            return direkt or {"gesamt": 0, "treffer": []}
    return client.suchen(text, seite)


def suche_sicht(con, ergebnis: dict, text: str) -> dict:
    direkt = _LINK.fullmatch(text) or (_NUMMER.fullmatch(text) and ergebnis["gesamt"] == 1)
    frage = "" if direkt or not text else "?query=" + urllib.parse.quote(text, safe="")
    return {**ergebnis, "treffer": treffer_ergaenzen(con, ergebnis["treffer"]), "adresse": _oberflaeche(con) + frage}


def buchung_merkmale(con, bid: int) -> dict:
    """Womit sich zu einer Buchung passende Dokumente suchen lassen."""
    r = con.execute("SELECT b.datum, e.name FROM buchung b LEFT JOIN empfaenger e ON e.id = b.empfaenger_id WHERE b.id = ?",
                    (buch.sichere_id(bid),)).fetchone()
    if r is None:
        raise buch.nicht_gefunden("Die Buchung")
    betrag = con.execute("SELECT MAX(ABS(betrag)) FROM split WHERE buchung_id = ?", (bid,)).fetchone()[0] or 0
    schon = {x[0] for x in con.execute("SELECT p.paperless_id FROM dokument_buchung b JOIN dokument_paperless p"
                                       " ON p.dokument_id = b.dokument_id WHERE b.buchung_id = ?", (bid,))}
    return {"datum": r["datum"], "name": r["name"] or "", "betrag": betrag, "schon": schon}


def vorschlagen(client, m: dict) -> list[dict]:
    """Dokumente, in denen der Betrag oder der Name des Empfängers steht, aus der Zeit um die Buchung. Beides zusammen vor
    dem Betrag allein vor dem Namen allein, dann nach zeitlicher Nähe."""
    tag = dt.date.fromisoformat(m["datum"])
    euro, cent = divmod(m["betrag"], 100)
    betraege = dict.fromkeys(f"{x},{cent:02d}" for x in (str(euro), f"{euro:,}".replace(",", "."))) if m["betrag"] else {}
    woerter = [w for w in re.findall(r"[^\W\d_]{4,}", m["name"]) if w.casefold() not in _KEIN_NAME]
    fragen = [("betrag", x, 200, 60) for x in betraege] + [("empfaenger", w, 120, 45) for w in woerter[:1]]
    gefunden: dict[int, dict] = {}
    for grund, text, zurueck, vor in fragen:
        von, bis = tag - dt.timedelta(days=zurueck), tag + dt.timedelta(days=vor)
        for t in client.suchen(text, 1, von.isoformat(), bis.isoformat())["treffer"]:
            z = gefunden.setdefault(t["paperless_id"], {**t, "gruende": []})
            if grund not in z["gruende"]:
                z["gruende"].append(grund)

    def rang(t: dict) -> tuple:
        abstand = abs((dt.date.fromisoformat(t["datum"]) - tag).days) if t["datum"] else 10_000
        return -(2 * ("betrag" in t["gruende"]) + ("empfaenger" in t["gruende"])), abstand, -t["paperless_id"]
    return sorted((t for t in gefunden.values() if t["paperless_id"] not in m["schon"]), key=rang)[:VORSCHLAEGE]


# ====================================================================================== Abgleich


class PaperlessDienst:
    TAKT = 5.0                # schaut nur in die eigene Datenbank; Paperless wird nur gefragt, wenn etwas ansteht
    PAUSE_NACH_FEHLER = 60.0

    def __init__(self, config: KontorConfig, geheimnisse, jetzt_text: Callable[[], str]) -> None:
        self.config = config
        self.geheimnisse = geheimnisse
        self.jetzt_text = jetzt_text
        self._sperre = threading.Lock()
        self._stopp = threading.Event()
        self._thread: threading.Thread | None = None

    # ---------------------------------------------------------------- Verbindung
    def bauen(self, e: dict, token: str) -> Any:
        return MockPaperless.fuer(self.config) if self.config.mock_modus else PaperlessHttp(self.config, e["url"], token)

    def client(self) -> tuple[Any, dict]:
        con = db.verbinde(self.config.aktive_datenbank)
        try:
            e = einstellungen(con)
            if e is None:
                raise PaperlessFehler("paperless_nicht_eingerichtet")
            token = self.geheimnisse.lesen(con, GEHEIMNIS)
            if token is None:
                raise PaperlessFehler("geheimnisse_gesperrt" if self.geheimnisse.gesperrt(con) else "token_fehlt")
            return self.bauen(e, token), e
        finally:
            con.close()

    # ---------------------------------------------------------------- Lauf
    def einmal(self, alles: bool = False) -> bool:
        """Ein Abgleich. ``alles`` (auf Knopfdruck) übergeht die Wartezeiten nach Ablehnungen und prüft jeden Link in
        Paperless nach, dort aber nur ``ANFRAGE_FRIST`` lang. Falsch bei einem allgemeinen Fehler."""
        with self._sperre:
            con = db.verbinde(self.config.aktive_datenbank)
            try:
                fehler = None
                try:
                    client, e = self.client()
                    self._ausgang(con, client, alles)
                    if alles:
                        self._links_vergessen(con)
                    self._links(con, client, e, time.monotonic() + ANFRAGE_FRIST if alles else None)
                except PaperlessFehler as f:
                    if f.code == "paperless_nicht_eingerichtet":
                        raise
                    fehler = f.code
                self._stand_merken(con, fehler)
                return fehler is None
            finally:
                con.close()

    def _stand_merken(self, con, fehler: str | None) -> None:
        r = con.execute("SELECT wert FROM meta WHERE schluessel = ?", (META_STAND,)).fetchone()
        alt = json.loads(r[0]) if r is not None else {}
        jetzt = self.jetzt_text()
        neu = {"zuletzt": alt.get("zuletzt") if fehler else jetzt, "fehler": fehler,
               "seit": (alt["seit"] if alt.get("fehler") == fehler else jetzt) if fehler else None}
        with db.transaktion(con):
            _meta_setzen(con, META_STAND, neu)

    def _ausgang(self, con, client, alles: bool) -> None:
        with db.transaktion(con):
            con.execute("DELETE FROM paperless_auftrag WHERE dokument_id NOT IN"
                        " (SELECT id FROM dokument WHERE sha256 IS NOT NULL)")
        zeilen = con.execute(
            "SELECT d.id, d.dateiname, d.mime_typ, d.sha256, a.kennung, a.gestartet, a.versuche, a.naechster FROM dokument d"
            " LEFT JOIN paperless_auftrag a ON a.dokument_id = d.id WHERE d.sha256 IS NOT NULL ORDER BY d.id").fetchall()
        offen = {r["sha256"] for r in zeilen if r["kennung"] and not r["kennung"].startswith(IM_PAPERLESS)}
        fertig: list[tuple[int, str, int]] = []
        try:
            for r in zeilen:
                if self._stopp.is_set():
                    break
                if not alles and (r["naechster"] or 0) > time.time():
                    continue
                if not r["kennung"] and (r["sha256"] in offen or len(offen) >= MAX_OFFEN):
                    continue
                try:
                    pid = self._uebertragen(con, client, r)
                except PaperlessFehler as f:
                    if f.allgemein:
                        raise
                    self._ablehnung(con, r, f)
                    offen.discard(r["sha256"])
                    continue
                if pid is None:
                    offen.add(r["sha256"])
                else:
                    offen.discard(r["sha256"])
                    fertig.append((r["id"], r["sha256"], pid))
        finally:
            if fertig:   # auch was vor einem Verbindungsfehler fertig wurde
                with protokoll.protokolliert(con, "paperless", "dokument_archivieren", self.jetzt_text()):
                    for did, sha, pid in fertig:
                        zum_verweis(con, did, sha, pid)

    def _uebertragen(self, con, client, r) -> int | None:
        """Nummer in Paperless, sobald die Datei dort liegt und stimmt; None, solange Paperless noch arbeitet."""
        roh = dokumente.inhalt_bytes(con, r["sha256"])
        if roh is None:   # inzwischen gelöst
            return None
        kennung, gestartet = r["kennung"], r["gestartet"]
        if kennung and kennung.startswith(IM_PAPERLESS):
            return self._geprueft(client, int(kennung[len(IM_PAPERLESS):]), roh)
        if not kennung:
            pid = client.finden(roh)
            if pid is not None:
                return pid
            kennung, gestartet = client.hochladen(r["dateiname"], r["mime_typ"], roh), time.time()
            self._auftrag_merken(con, r["id"], kennung, gestartet, None, r["versuche"] or 0, 0)
        zustand, pid = client.auftrag(kennung)
        if zustand == "laeuft" or pid is None:
            if time.time() - (gestartet or 0) > AUFTRAG_FRIST:   # Auftrag verloren (z. B. Neustart von Paperless)
                raise PaperlessFehler("paperless_verarbeitung")
            return None
        return self._geprueft(client, pid, roh)

    @staticmethod
    def _geprueft(client, pid: int, roh: bytes) -> int:
        try:
            if not summen(roh) & client.pruefsummen(pid):
                raise PaperlessFehler("paperless_abweichend")
        except PaperlessFehler as f:
            if f.code != "paperless_unbekannt":   # sonst dort gelöscht: neu hochladen
                f.nummer = pid
            raise
        return pid

    @staticmethod
    def _auftrag_merken(con, did: int, kennung: str | None, gestartet: float | None, fehler: str | None, versuche: int,
                        naechster: float) -> None:
        with db.transaktion(con):
            con.execute("INSERT OR REPLACE INTO paperless_auftrag (dokument_id, kennung, gestartet, fehler, versuche,"
                        " naechster) VALUES (?, ?, ?, ?, ?, ?)", (did, kennung, gestartet, fehler, versuche, naechster))

    def _ablehnung(self, con, r, f: PaperlessFehler) -> None:
        """Liegt die Datei schon in Paperless, bleibt ihre Nummer gemerkt: Paperless 3 nähme sie sonst doppelt an."""
        n = (r["versuche"] or 0) + 1
        kennung = f"{IM_PAPERLESS}{f.nummer}" if f.nummer is not None else None
        self._auftrag_merken(con, r["id"], kennung, None, f.code, n, time.time() + WARTEN[min(n, len(WARTEN)) - 1])

    @staticmethod
    def _links_vergessen(con) -> None:
        with db.transaktion(con):
            con.execute("DELETE FROM paperless_link_fehler")
            con.execute("UPDATE paperless_link SET url = '' WHERE paperless_id IN (SELECT paperless_id FROM dokument_paperless)")

    def _links(self, con, client, e: dict, ende: float | None = None) -> None:
        _, anfang = _link_soll(e)
        soll = {r[0]: f"{anfang}{r[0]}" for r in con.execute("SELECT paperless_id FROM dokument_paperless ORDER BY 1")}
        wartet = {r["paperless_id"]: r for r in con.execute("SELECT * FROM paperless_link_fehler")}
        ist = {r["paperless_id"]: (r["feld"], r["url"]) for r in con.execute("SELECT * FROM paperless_link")}
        for pid in sorted(set(soll) | set(ist)):
            if self._stopp.is_set() or (ende is not None and time.monotonic() >= ende):
                return
            if pid in wartet and wartet[pid]["naechster"] > time.time():
                continue
            alt, neu = ist.get(pid), (e["feld"], soll[pid]) if pid in soll else None
            if alt == neu:
                continue
            try:
                if alt is not None and (neu is None or alt[0] != neu[0]):
                    client.link_setzen(pid, alt[0], None)
                if neu is not None:
                    client.link_setzen(pid, *neu)
            except PaperlessFehler as f:
                if f.allgemein:
                    raise
                if neu is not None or f.code != "paperless_unbekannt":   # sonst dort gelöscht und hier gelöst: erledigt
                    n = wartet[pid]["versuche"] + 1 if pid in wartet else 1
                    with db.transaktion(con):
                        con.execute("INSERT OR REPLACE INTO paperless_link_fehler (paperless_id, fehler, versuche, naechster)"
                                    " VALUES (?, ?, ?, ?)", (pid, f.code, n, time.time() + WARTEN[min(n, len(WARTEN)) - 1]))
                    continue
            with db.transaktion(con):
                con.execute("DELETE FROM paperless_link_fehler WHERE paperless_id = ?", (pid,))
                con.execute("DELETE FROM paperless_link WHERE paperless_id = ?", (pid,))
                if neu is not None:
                    con.execute("INSERT INTO paperless_link (paperless_id, feld, url) VALUES (?, ?, ?)", (pid, *neu))

    # ---------------------------------------------------------------- Hintergrund
    def steht_an(self) -> bool:
        con = db.verbinde(self.config.aktive_datenbank)
        try:
            e = einstellungen(con)
            if e is None:
                return False
            return con.execute(
                "SELECT EXISTS (SELECT 1 FROM dokument d LEFT JOIN paperless_auftrag a ON a.dokument_id = d.id"
                " WHERE d.sha256 IS NOT NULL AND COALESCE(a.naechster, 0) <= :jetzt)"
                " OR EXISTS (SELECT 1 FROM paperless_link WHERE paperless_id NOT IN"
                "  (SELECT paperless_id FROM dokument_paperless) AND paperless_id NOT IN"
                "  (SELECT paperless_id FROM paperless_link_fehler WHERE naechster > :jetzt))"
                " OR EXISTS (SELECT 1 FROM dokument_paperless p LEFT JOIN paperless_link l"
                "  ON l.paperless_id = p.paperless_id WHERE (l.url IS NULL OR l.feld <> :feld"
                "  OR l.url <> :basis || p.paperless_id) AND p.paperless_id NOT IN"
                "  (SELECT paperless_id FROM paperless_link_fehler WHERE naechster > :jetzt))",
                dict(zip(("feld", "basis"), _link_soll(e), strict=True), jetzt=time.time())).fetchone()[0] == 1
        finally:
            con.close()

    def starten(self) -> None:
        if self._thread is not None:
            return
        self._stopp.clear()

        def schleife() -> None:
            pause = self.TAKT
            while not self._stopp.wait(pause):
                pause = self.TAKT
                try:
                    if self.steht_an() and not self.einmal():
                        pause = self.PAUSE_NACH_FEHLER
                except PaperlessFehler:   # gerade entfernt
                    pass
                except Exception:  # noqa: BLE001 - der Dienst läuft weiter
                    log.exception("Fehler beim Abgleich mit Paperless")
                    pause = self.PAUSE_NACH_FEHLER

        self._thread = threading.Thread(target=schleife, name="kontor-paperless", daemon=True)
        self._thread.start()

    def beenden(self) -> None:
        self._stopp.set()
        if self._thread is not None:
            self._thread.join(timeout=30)
            self._thread = None


# ====================================================================================== Verweise (in protokolliert)


def zum_verweis(con, did: int, sha: str, pid: int) -> None:
    """Dokument im Ausgang wird Verweis. Gibt es zu ``pid`` schon einen, übernimmt der die Buchungen."""
    r = con.execute("SELECT 1 FROM dokument WHERE id = ? AND sha256 = ?", (did, sha)).fetchone()
    if r is None:   # inzwischen gelöst oder gelöscht
        return
    da = con.execute("SELECT dokument_id FROM dokument_paperless WHERE paperless_id = ?", (pid,)).fetchone()
    if da is None:
        con.execute("UPDATE dokument SET sha256 = NULL WHERE id = ?", (did,))
        con.execute("INSERT INTO dokument_paperless (dokument_id, paperless_id) VALUES (?, ?)", (did, pid))
        return
    ziel = da["dokument_id"]
    con.execute("INSERT OR IGNORE INTO dokument_buchung (dokument_id, buchung_id)"
                " SELECT ?, buchung_id FROM dokument_buchung WHERE dokument_id = ?", (ziel, did))
    con.execute("UPDATE bestellmail SET dokument_id = ? WHERE dokument_id = ?", (ziel, did))
    for z in con.execute("SELECT id, dokument_ids FROM erwartung WHERE dokument_ids <> '[]'").fetchall():
        ids = json.loads(z["dokument_ids"])
        if did in ids:
            con.execute("UPDATE erwartung SET dokument_ids = ? WHERE id = ?",
                        (json.dumps(sorted({ziel if x == did else x for x in ids})), z["id"]))
    con.execute("DELETE FROM dokument WHERE id = ?", (did,))


def verweis_anlegen(con, pid: int, info: dict, buchung_ids, zeitpunkt: str, leer: bool = False) -> dict:
    ids = dokumente._buchungen_pruefen(con, buchung_ids, leer)
    da = con.execute("SELECT dokument_id FROM dokument_paperless WHERE paperless_id = ?", (pid,)).fetchone()
    if da is not None:
        return dokumente.verknuepfen(con, da["dokument_id"], ids, leer)
    did = con.execute("INSERT INTO dokument (dateiname, mime_typ, groesse, quelle, erstellt_am)"
                      " VALUES (?, ?, ?, 'paperless', ?)",
                      (dokumente.titel_saeubern(info["titel"]), info["mime_typ"][:100], info["groesse"],
                       zeitpunkt)).lastrowid
    con.execute("INSERT INTO dokument_paperless (dokument_id, paperless_id) VALUES (?, ?)", (did, pid))
    con.executemany("INSERT INTO dokument_buchung (dokument_id, buchung_id) VALUES (?, ?)", [(did, b) for b in ids])
    return dokumente.dokument_lesen(con, did)
