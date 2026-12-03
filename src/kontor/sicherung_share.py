"""Spiegel der Sicherungspunkte auf einem Share (Feature ``sicherung-smb``, D-341, sicherungspunkte.md 9).

Der Share ist Betriebszustand: Einstellungen in ``meta`` (Schlüssel ``share``), das Passwort nur im
Geheimnisspeicher (``share-passwort``); nichts davon steht im Protokoll oder in einer Sicherung.

Ablage auf dem Share: ``<wurzel>/kontor-sicherung/<modus>/<ablage>/`` mit denselben Punktdateien wie lokal,
``punkte.json`` (Abzug des lokalen Verzeichnisses, zuletzt geschrieben) und ``ablage.json`` (Rechner, Anlage).
``<ablage>`` ist die Kennung der lokalen Ablage (16 Hex-Zeichen in ``punkte.json``). Eine neu installierte Instanz
hat eine neue Kennung und schreibt deshalb nie in den Ordner einer früheren Installation; deren Punkte bleiben
lesbar und lassen sich einspielen.

Zustand des Spiegels: ``spiegel.json`` im lokalen Ablageverzeichnis (bestätigte Dateien mit SHA-256, letzter
Versuch, letzter Erfolg, Fehler). Die Dateisperre ``.spiegel-sperre`` trennt Spiegelläufe; die Sperre der Ablage
wird nur kurz zum Lesen des Verzeichnisses genommen, damit ein langsamer Share keinen Stundenlauf aufhält.

Arten des Ziels: ``smb`` (Kontor spricht SMB 2/3 selbst, Bibliothek ``smbprotocol``) und ``verzeichnis`` (ein vom
System eingehängter Share). Beide bieten dieselben Dateioperationen (``_Ziel``).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import ipaddress
import json
import logging
import os
import pathlib
import re
import secrets
import socket
import tempfile
from collections.abc import Iterator
from typing import Any

from . import __version__, db, sicherung
from . import sicherungspunkte as sp
from .config import KontorConfig
from .validierung import ApiFehler, Validierungsfehler, fehler_eintrag

log = logging.getLogger("kontor.sicherung_share")

META = "share"
GEHEIMNIS = "share-passwort"
WURZEL = "kontor-sicherung"
WIEDERHOLEN_MINUTEN = 15
ABLAGE = re.compile(r"^[0-9a-f]{16}$")
DATEI = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6}\.[0-9a-f]{4}\.kpunkt$")


def _dateien(idx: dict) -> dict[str, str]:
    """D-348: Dateien der Ablage mit erwarteter SHA-256 – Monatsarchive (Prüfsumme aus ``archive``) und Einzeldateien
    von Punkten vor D-348."""
    archive = idx.get("archive") or {}
    aus: dict[str, str] = {}
    for m in idx["punkte"].values():
        if m.get("archiv"):
            if m["archiv"] in archive:
                aus[m["archiv"]] = archive[m["archiv"]]
        else:
            aus[m["datei"]] = m["datei_sha256"]
    return aus


def _datei_von(idx: dict, m: dict) -> tuple[str, str | None]:
    if m.get("archiv"):
        return m["archiv"], (idx.get("archive") or {}).get(m["archiv"])
    return m["datei"], m["datei_sha256"]
_HOST = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,62})(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,62}))*\.?$")
_TEIL = re.compile(r'^[^\\/:*?"<>|\x00-\x1f]{1,80}$')
_ARTEN = ("smb", "verzeichnis")


class ShareFehler(Exception):
    """Fehler beim Zugriff auf den Share; ``code`` und ``text`` sind feste Texte (nie fremde Ausnahmetexte)."""

    TEXTE = {
        "share_nicht_eingerichtet": "Es ist kein Share eingerichtet.",
        "share_nicht_erreichbar": "Der Share ist nicht erreichbar.",
        "share_anmeldung": "Die Anmeldung am Share wurde abgelehnt (Benutzer oder Passwort).",
        "share_freigabe": "Die Freigabe gibt es auf dem Server nicht.",
        "share_schreiben": "Auf dem Share ließ sich nicht schreiben oder lesen.",
        "share_verschluesselung": "Der Server bietet keine SMB-Verschlüsselung an.",
        "geheimnisse_gesperrt": "Das Passwort des Shares ist gesperrt; bitte einmal anmelden bzw. entsperren.",
        "passwort_fehlt": "Das Passwort des Shares fehlt oder ist nicht lesbar.",
    }

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
        self.text = self.TEXTE[code]


# ====================================================================================== Einstellungen


def _feld_fehler(feld: str, text: str) -> Validierungsfehler:
    return Validierungsfehler([fehler_eintrag(["body", feld], text)])


def _server_gueltig(server: str) -> bool:
    with contextlib.suppress(ValueError):
        ipaddress.ip_address(server)
        return True
    return bool(_HOST.match(server))


def _pfad_teile(pfad: str) -> list[str]:
    teile = [t for t in re.split(r"[\\/]+", pfad.strip()) if t]
    for t in teile:
        if t in (".", "..") or not _TEIL.match(t):
            raise _feld_fehler("pfad", "Der Pfad enthält einen ungültigen Ordnernamen.")
    return teile


def _text(d: dict, feld: str, text: str, pflicht: bool = False) -> str | None:
    """Freitextfeld ohne Pfadzeichen; leer = None."""
    wert = (d.get(feld) or "").strip()
    if not wert:
        if pflicht:
            raise _feld_fehler(feld, text)
        return None
    if not _TEIL.match(wert):
        raise _feld_fehler(feld, text)
    return wert


def _smb_pruefen(d: dict) -> dict:
    server = (d.get("server") or "").strip()
    if not server or not _server_gueltig(server):
        raise _feld_fehler("server", "Der Server muss ein Rechnername oder eine IP-Adresse sein.")
    port = 445 if d.get("port") is None else d["port"]
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise _feld_fehler("port", "Der Port muss zwischen 1 und 65535 liegen.")
    return {"art": "smb", "server": server, "port": port,
            "freigabe": _text(d, "freigabe", "Der Name der Freigabe ist ungültig.", pflicht=True),
            "pfad": "/".join(_pfad_teile(d.get("pfad") or "")),
            "benutzer": _text(d, "benutzer", "Der Benutzername ist ungültig."),
            "domaene": _text(d, "domaene", "Die Domäne ist ungültig."),
            "verschluesseln": d.get("verschluesseln") is not False}


def pruefen(d: dict) -> dict:
    """Fachliche Prüfung des Körpers (nach der Typprüfung in ``app``); liefert die gespeicherte Form."""
    art = d.get("art")
    if art not in _ARTEN:
        raise _feld_fehler("art", "Art muss smb oder verzeichnis sein.")
    if art == "smb":
        return _smb_pruefen(d)
    v = (d.get("verzeichnis") or "").strip()
    if not v or not pathlib.PurePosixPath(v).is_absolute() or ".." in pathlib.PurePosixPath(v).parts:
        raise _feld_fehler("verzeichnis", "Das Verzeichnis muss ein absoluter Pfad sein.")
    return {"art": art, "verzeichnis": str(pathlib.PurePosixPath(v))}


def einstellungen(con) -> dict | None:
    r = con.execute("SELECT wert FROM meta WHERE schluessel = ?", (META,)).fetchone()
    if r is None:
        return None
    try:
        e = json.loads(r[0])
    except ValueError:
        return None
    return e if isinstance(e, dict) and e.get("art") in _ARTEN else None


def speichern(con, geheimnisse, e: dict, passwort: str | None) -> None:
    con.execute("INSERT INTO meta (schluessel, wert) VALUES (?, ?) ON CONFLICT(schluessel) DO UPDATE SET"
                " wert = excluded.wert", (META, json.dumps(e, ensure_ascii=False)))
    if e["art"] != "smb":
        geheimnisse.loeschen(con, GEHEIMNIS)
    elif passwort is not None:
        geheimnisse.setzen(con, GEHEIMNIS, passwort)


def entfernen(con, geheimnisse) -> None:
    con.execute("DELETE FROM meta WHERE schluessel = ?", (META,))
    geheimnisse.loeschen(con, GEHEIMNIS)


def ziel_text(e: dict) -> str:
    if e["art"] == "verzeichnis":
        return e["verzeichnis"]
    return "\\\\" + "\\".join([e["server"], e["freigabe"], *[t for t in e["pfad"].split("/") if t]])


# ====================================================================================== Ziele


class _Ziel:
    """Dateioperationen relativ zur Wurzel des Shares; ``rel`` ist eine Liste von Ordner- bzw. Dateinamen."""

    kennung = ""

    def oeffnen(self) -> None: ...
    def schliessen(self) -> None: ...
    def listen(self, rel: list[str]) -> dict[str, int]: ...      # Dateien mit Größe; fehlt der Ordner: {}
    def ordner(self, rel: list[str]) -> list[str]: ...
    def lesen(self, rel: list[str]) -> bytes: ...
    def schreiben(self, rel: list[str], daten: bytes) -> None: ...   # atomar: temporär schreiben, umbenennen
    def loeschen(self, rel: list[str]) -> None: ...

    def __enter__(self) -> _Ziel:
        try:
            self.oeffnen()
        except BaseException:
            self.schliessen()   # sonst bliebe eine halb geöffnete Verbindung (mit ihrem Lesethread) bestehen
            raise
        return self

    def __exit__(self, *_a) -> None:
        self.schliessen()


class VerzeichnisZiel(_Ziel):
    def __init__(self, e: dict) -> None:
        self.wurzel = pathlib.Path(e["verzeichnis"])
        self.kennung = "verzeichnis:" + e["verzeichnis"]

    def oeffnen(self) -> None:
        if not self.wurzel.is_dir():   # nie anlegen, was nicht eingehängt ist
            raise ShareFehler("share_nicht_erreichbar")
        if not os.access(self.wurzel, os.W_OK | os.X_OK):
            raise ShareFehler("share_schreiben")

    def _p(self, rel: list[str]) -> pathlib.Path:
        return self.wurzel.joinpath(*rel)

    def listen(self, rel):
        try:
            return {p.name: p.stat().st_size for p in self._p(rel).iterdir() if p.is_file()}
        except FileNotFoundError:
            return {}
        except OSError:
            raise ShareFehler("share_schreiben") from None

    def ordner(self, rel):
        try:
            return sorted(p.name for p in self._p(rel).iterdir() if p.is_dir())
        except FileNotFoundError:
            return []
        except OSError:
            raise ShareFehler("share_schreiben") from None

    def lesen(self, rel):
        try:
            return self._p(rel).read_bytes()
        except FileNotFoundError:
            raise
        except OSError:
            raise ShareFehler("share_schreiben") from None

    def schreiben(self, rel, daten):
        ziel = self._p(rel)
        try:
            ziel.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".neu-", dir=ziel.parent)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(daten)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, ziel)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.unlink(tmp)
                raise
        except OSError:
            raise ShareFehler("share_schreiben") from None

    def loeschen(self, rel):
        try:
            self._p(rel).unlink(missing_ok=True)
        except OSError:
            raise ShareFehler("share_schreiben") from None


class SmbZiel(_Ziel):
    """SMB 2/3 über ``smbprotocol``; eine eigene Verbindung je Lauf (``connection_cache``), danach geschlossen."""

    ZEITLIMIT = 15

    def __init__(self, e: dict, passwort: str | None) -> None:
        self.e = e
        self._passwort = passwort
        self._cache: dict = {}
        self.kennung = "smb:" + ziel_text(e) + f":{e['port']}"
        self._basis = [t for t in e["pfad"].split("/") if t]

    def __repr__(self) -> str:   # nie das Passwort
        return f"SmbZiel({ziel_text(self.e)!r})"

    def _p(self, rel: list[str]) -> str:
        return "\\\\" + "\\".join([self.e["server"], self.e["freigabe"], *self._basis, *rel])

    def _kw(self) -> dict:
        return {"port": self.e["port"], "connection_cache": self._cache}

    @staticmethod
    def _uebersetzen(exc: BaseException, anmelden: bool) -> ShareFehler:
        from smbprotocol import exceptions as x

        if isinstance(exc, ShareFehler):
            return exc
        if isinstance(exc, (x.LogonFailure, x.WrongPassword, x.PasswordExpired, x.SMBAuthenticationError)) or (
                anmelden and isinstance(exc, x.AccessDenied)):
            return ShareFehler("share_anmeldung")
        if isinstance(exc, x.BadNetworkName):
            return ShareFehler("share_freigabe")
        if isinstance(exc, x.SMBUnsupportedFeature):
            return ShareFehler("share_verschluesselung")
        if isinstance(exc, (x.SMBResponseException, x.SMBOSError)):
            return ShareFehler("share_schreiben")
        return ShareFehler("share_nicht_erreichbar")

    @contextlib.contextmanager
    def _smb(self, anmelden: bool = False) -> Iterator[Any]:
        import smbclient

        try:
            yield smbclient
        except (FileNotFoundError, ShareFehler):
            raise
        except Exception as exc:  # noqa: BLE001 - jede Ausnahme der Bibliothek wird ein fester Fehler
            log.info("SMB-Zugriff fehlgeschlagen (%s)", type(exc).__name__)
            raise self._uebersetzen(exc, anmelden) from None

    def oeffnen(self) -> None:
        benutzer = self.e.get("benutzer") or "guest"
        if self.e.get("domaene"):
            benutzer = self.e["domaene"] + "\\" + benutzer
        with self._smb(anmelden=True) as smb:
            smb.register_session(self.e["server"], username=benutzer, password=self._passwort or "",
                                 encrypt=self.e.get("verschluesseln", True), connection_timeout=self.ZEITLIMIT,
                                 auth_protocol="ntlm", **self._kw())
            wurzel = "\\\\" + self.e["server"] + "\\" + self.e["freigabe"]
            if not smb.path.isdir(wurzel, **self._kw()):
                raise ShareFehler("share_freigabe")
        if self._basis:   # Unterordner in einer vorhandenen Freigabe darf Kontor anlegen
            with self._smb() as smb:
                smb.makedirs(self._p([]), exist_ok=True, **self._kw())

    def schliessen(self) -> None:
        import smbclient

        with contextlib.suppress(Exception):
            smbclient.reset_connection_cache(connection_cache=self._cache)
        self._cache = {}

    def _scan(self, rel: list[str]) -> list:
        from smbprotocol.exceptions import SMBOSError

        with self._smb() as smb:
            try:
                return list(smb.scandir(self._p(rel), **self._kw()))
            except SMBOSError as exc:
                if exc.errno == 2:   # ENOENT
                    return []
                raise

    def listen(self, rel):
        with self._smb():
            return {e.name: e.stat().st_size for e in self._scan(rel) if e.is_file()}

    def ordner(self, rel):
        with self._smb():
            return sorted(e.name for e in self._scan(rel) if e.is_dir())

    def lesen(self, rel):
        from smbprotocol.exceptions import SMBOSError

        with self._smb() as smb:
            try:
                with smb.open_file(self._p(rel), mode="rb", **self._kw()) as f:
                    return f.read()
            except SMBOSError as exc:
                if exc.errno == 2:
                    raise FileNotFoundError(rel[-1]) from None
                raise

    def schreiben(self, rel, daten):
        tmp = rel[:-1] + [".neu-" + secrets.token_hex(4)]
        with self._smb() as smb:
            smb.makedirs(self._p(rel[:-1]), exist_ok=True, **self._kw())
            try:
                with smb.open_file(self._p(tmp), mode="wb", **self._kw()) as f:
                    f.write(daten)
                smb.replace(self._p(tmp), self._p(rel), **self._kw())
            except BaseException:
                with contextlib.suppress(Exception):
                    smb.remove(self._p(tmp), **self._kw())
                raise

    def loeschen(self, rel):
        from smbprotocol.exceptions import SMBOSError

        with self._smb() as smb:
            try:
                smb.remove(self._p(rel), **self._kw())
            except SMBOSError as exc:
                if exc.errno != 2:
                    raise


def ziel_bauen(e: dict, passwort: str | None) -> _Ziel:
    return VerzeichnisZiel(e) if e["art"] == "verzeichnis" else SmbZiel(e, passwort)


def ziel_aus_db(config: KontorConfig, geheimnisse) -> _Ziel:
    """Ziel aus den gespeicherten Einstellungen; ``ShareFehler`` ohne Einrichtung oder lesbares Passwort."""
    con = db.verbinde(config.aktive_datenbank)
    try:
        e = einstellungen(con)
        if e is None:
            raise ShareFehler("share_nicht_eingerichtet")
        passwort = None
        if e["art"] == "smb":
            gesetzt = con.execute("SELECT 1 FROM geheimnis WHERE name = ?", (GEHEIMNIS,)).fetchone() is not None
            if gesetzt:
                passwort = geheimnisse.lesen(con, GEHEIMNIS)
                if passwort is None:
                    raise ShareFehler("geheimnisse_gesperrt" if geheimnisse.gesperrt(con) else "passwort_fehlt")
        return ziel_bauen(e, passwort)
    finally:
        con.close()


def geheimnisse_fuer(config: KontorConfig, geheimnisse):
    if geheimnisse is not None:
        return geheimnisse
    from .geheimnisse import Geheimnisspeicher

    return Geheimnisspeicher(config, lambda: sp.zeit_text(dt.datetime.now(sp.UTC)))


# ====================================================================================== Spiegel


def _modus(config: KontorConfig) -> str:
    return "mock" if config.mock_modus else "echt"


def ablage_kennung(config: KontorConfig, anlegen: bool = True) -> str | None:
    """Kennung der lokalen Ablage; wird beim ersten Bedarf angelegt und in ``punkte.json`` gespeichert."""
    ab = sp.Ablage(config)
    if not anlegen:
        try:
            k = json.loads((ab.pfad / "punkte.json").read_text("utf-8")).get("ablage")
        except (OSError, ValueError):
            return None
        return k if isinstance(k, str) and ABLAGE.match(k) else None
    with ab.gesperrt():
        k = ab.stand.get("ablage")
        if not (isinstance(k, str) and ABLAGE.match(k)):
            k = ab.stand["ablage"] = secrets.token_hex(8)
            ab.speichern()
        return k


def _zustand_pfad(config: KontorConfig) -> pathlib.Path:
    return config.sicherungspunkte_verzeichnis / "spiegel.json"


def _zustand(config: KontorConfig) -> dict:
    try:
        z = json.loads(_zustand_pfad(config).read_text("utf-8"))
        if isinstance(z, dict):
            return z
    except (OSError, ValueError):
        pass
    return {}


def _zustand_speichern(config: KontorConfig, z: dict) -> None:
    p = _zustand_pfad(config)
    fd, tmp = tempfile.mkstemp(prefix=".neu-", dir=p.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(z, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


@contextlib.contextmanager
def _spiegel_sperre(config: KontorConfig) -> Iterator[None]:
    sp.Ablage(config).anlegen()
    fd = os.open(config.sicherungspunkte_verzeichnis / ".spiegel-sperre", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _verzeichnis_lesen(config: KontorConfig) -> tuple[bytes, dict]:
    p = config.sicherungspunkte_verzeichnis / "punkte.json"
    try:
        roh = p.read_bytes()
        return roh, json.loads(roh)
    except (OSError, ValueError):
        return b"", {"punkte": {}}


def _bestaetigt(z: dict, ziel_kennung: str | None) -> dict[str, str]:
    if ziel_kennung is not None and z.get("ziel") != ziel_kennung:
        return {}
    h = z.get("hochgeladen")
    return h if isinstance(h, dict) else {}


def _hochladen(config: KontorConfig, ziel: _Ziel, rel: list[str], noetig: dict[str, str], hoch: dict[str, str]) -> None:
    """Fehlende Punktdateien hochladen, jede wieder lesen und vergleichen; ``hoch`` hält die bestätigten."""
    for datei, sha in noetig.items():
        if hoch.get(datei) == sha:
            continue
        try:
            daten = (config.sicherungspunkte_verzeichnis / datei).read_bytes()
        except OSError:
            continue   # gerade ausgedünnt oder ersetzt: der nächste Lauf sieht das neue Verzeichnis
        if hashlib.sha256(daten).hexdigest() != sha:
            continue   # lokal beschädigt: nicht als Sicherung weitergeben
        ziel.schreiben(rel + [datei], daten)
        if hashlib.sha256(ziel.lesen(rel + [datei])).hexdigest() != sha:
            raise ShareFehler("share_schreiben")
        hoch[datei] = sha


def _skript_spiegeln(config: KontorConfig, ziel: _Ziel, rel: list[str], vorhanden: dict[str, int], z: dict) -> None:
    """D-343: ``kontor-herstellen.py`` neben die Punkte auf dem Share legen (bei neuem Text oder fehlender Datei)."""
    from . import herstellen_skript

    daten = herstellen_skript.text(config)
    sha = hashlib.sha256(daten).hexdigest()
    if z.get("skript_sha256") == sha and vorhanden.get(herstellen_skript.NAME) == len(daten):
        return
    ziel.schreiben(rel + [herstellen_skript.NAME], daten)
    z["skript_sha256"] = sha


def _ablage_info(config: KontorConfig, ablage: str, jetzt_text: str) -> bytes:
    return json.dumps({"format": "kontor-ablage", "ablage": ablage, "modus": _modus(config),
                       "rechner": socket.gethostname(), "angelegt": jetzt_text, "kontor_version": __version__},
                      ensure_ascii=False, indent=1).encode("utf-8")


def _fehler_vermerken(z: dict, f: ShareFehler, jetzt_text: str) -> None:
    alt = z.get("fehler") or {}
    z["fehler"] = {"code": f.code, "text": f.text, "seit": alt.get("seit") if alt.get("code") == f.code else jetzt_text}


def spiegeln(config: KontorConfig, ziel: _Ziel, jetzt: dt.datetime) -> dict:
    """Ein Spiegellauf: fehlende Punktdateien hochladen (gelesen und verglichen), ``punkte.json`` zuletzt,
    Dateien entfernter Punkte löschen – nur im Ordner der eigenen Ablage."""
    ablage = ablage_kennung(config)
    with _spiegel_sperre(config):
        z = _zustand(config)
        hoch = dict(_bestaetigt(z, ziel.kennung))
        roh, idx = _verzeichnis_lesen(config)
        rel = [WURZEL, _modus(config), ablage]
        jetzt_text = sp.zeit_text(jetzt)
        try:
            with ziel:
                vorhanden = ziel.listen(rel)
                if "ablage.json" not in vorhanden:
                    ziel.schreiben(rel + ["ablage.json"], _ablage_info(config, ablage, jetzt_text))
                noetig = _dateien(idx)
                hoch = {d: s for d, s in hoch.items() if noetig.get(d) == s and vorhanden.get(d) is not None}
                _hochladen(config, ziel, rel, noetig, hoch)
                _skript_spiegeln(config, ziel, rel, vorhanden, z)
                if roh:
                    ziel.schreiben(rel + ["punkte.json"], roh)
                for name in vorhanden:
                    if ((DATEI.match(name) or sp.ARCHIV.match(name)) and name not in noetig) or name.startswith(".neu-"):
                        ziel.loeschen(rel + [name])
            z.update(index_sha=hashlib.sha256(roh).hexdigest(), zuletzt_gespiegelt=jetzt_text, fehler=None)
        except ShareFehler as f:
            _fehler_vermerken(z, f, jetzt_text)
        z.update(ziel=ziel.kennung, hochgeladen=hoch, zuletzt_versuch=jetzt_text)
        _zustand_speichern(config, z)
    return stand(config, eingerichtet=True)


def stand(config: KontorConfig, eingerichtet: bool) -> dict:
    """Stand des Spiegels ohne Netz: was bestätigt auf dem Share liegt, was aussteht, letzter Fehler."""
    if not eingerichtet:
        return {"eingerichtet": False, "zuletzt_versuch": None, "zuletzt_gespiegelt": None, "ausstehend": 0,
                "fehler": None}
    z = _zustand(config)
    hoch = _bestaetigt(z, None)
    _, idx = _verzeichnis_lesen(config)
    ausstehend = 0
    for m in idx["punkte"].values():
        name, sha = _datei_von(idx, m)
        ausstehend += sha is None or hoch.get(name) != sha
    return {"eingerichtet": True, "zuletzt_versuch": z.get("zuletzt_versuch"),
            "zuletzt_gespiegelt": z.get("zuletzt_gespiegelt"), "ausstehend": ausstehend, "fehler": z.get("fehler")}


def auf_share(config: KontorConfig) -> set[str]:
    """Kennungen der Punkte, deren Datei bestätigt auf dem Share liegt."""
    hoch = _bestaetigt(_zustand(config), None)
    _, idx = _verzeichnis_lesen(config)
    aus = set()
    for k, m in idx["punkte"].items():
        name, sha = _datei_von(idx, m)
        if sha is not None and hoch.get(name) == sha:
            aus.add(k)
    return aus


def eingerichtet(config: KontorConfig) -> bool:
    con = db.verbinde(config.aktive_datenbank)
    try:
        return einstellungen(con) is not None
    finally:
        con.close()


def bei_bedarf_spiegeln(config: KontorConfig, jetzt: dt.datetime, geheimnisse=None) -> dict | None:
    """Vom Stundenlauf jede Minute: spiegeln, wenn sich das Verzeichnis geändert hat oder noch etwas aussteht; nach
    einem Fehler erst nach ``WIEDERHOLEN_MINUTEN`` wieder."""
    if not eingerichtet(config):
        return None
    z = _zustand(config)
    roh, _ = _verzeichnis_lesen(config)
    if not roh:
        return None
    if z.get("fehler"):
        try:
            letzter = sp.zeit_lesen(z["zuletzt_versuch"])
        except (KeyError, TypeError, ValueError):
            letzter = None
        if letzter is not None and jetzt - letzter < dt.timedelta(minutes=WIEDERHOLEN_MINUTEN) and jetzt >= letzter:
            return None
    elif z.get("index_sha") == hashlib.sha256(roh).hexdigest() and not stand(config, True)["ausstehend"]:
        return None
    return spiegeln_jetzt(config, jetzt, geheimnisse)


def spiegeln_jetzt(config: KontorConfig, jetzt: dt.datetime, geheimnisse=None) -> dict:
    try:
        ziel = ziel_aus_db(config, geheimnisse_fuer(config, geheimnisse))
    except ShareFehler as f:
        if f.code == "share_nicht_eingerichtet":
            raise ApiFehler(409, f.code, f.text) from None
        with _spiegel_sperre(config):
            z = _zustand(config)
            _fehler_vermerken(z, f, sp.zeit_text(jetzt))
            z["zuletzt_versuch"] = sp.zeit_text(jetzt)
            _zustand_speichern(config, z)
        return stand(config, True)
    return spiegeln(config, ziel, jetzt)


def verbindung_pruefen(ziel: _Ziel) -> dict:
    """Probe: Wurzel erreichen, eine Datei schreiben, lesen, löschen."""
    name = ".kontor-probe-" + secrets.token_hex(4)
    try:
        with ziel:
            daten = secrets.token_bytes(64)
            ziel.schreiben([WURZEL, name], daten)
            ok = ziel.lesen([WURZEL, name]) == daten
            ziel.loeschen([WURZEL, name])
            if not ok:
                raise ShareFehler("share_schreiben")
    except ShareFehler as f:
        return {"ok": False, "fehler": {"code": f.code, "text": f.text}}
    except FileNotFoundError:
        return {"ok": False, "fehler": {"code": "share_schreiben", "text": ShareFehler.TEXTE["share_schreiben"]}}
    return {"ok": True, "fehler": None}


# ====================================================================================== Lesen und Einspielen


def _als_api(f: ShareFehler) -> ApiFehler:
    return ApiFehler(409, f.code, f.text)


def _index(daten: bytes) -> dict:
    try:
        idx = json.loads(daten)
        punkte = idx["punkte"]
        if not isinstance(punkte, dict):
            raise ValueError
        for k, m in punkte.items():
            if not (isinstance(m, dict) and isinstance(m.get("datei"), str) and DATEI.match(m["datei"])
                    and (m.get("archiv") is None or (isinstance(m["archiv"], str) and sp.ARCHIV.match(m["archiv"])))
                    and isinstance(m.get("zeitpunkt"), str) and m.get("kennung") == k):
                raise ValueError
        return idx
    except (ValueError, KeyError, TypeError):
        raise ApiFehler(409, "punkt_nicht_herstellbar", "Das Verzeichnis der Ablage auf dem Share ist"
                        " beschädigt.") from None


def ablagen(config: KontorConfig, ziel: _Ziel) -> dict:
    eigene = ablage_kennung(config, anlegen=False)
    aus = []
    try:
        with ziel:
            basis = [WURZEL, _modus(config)]
            for name in ziel.ordner(basis):
                if not ABLAGE.match(name):
                    continue
                try:
                    idx = json.loads(ziel.lesen(basis + [name, "punkte.json"]))
                    punkte = list(idx["punkte"].values())
                except (FileNotFoundError, ValueError, KeyError, TypeError, AttributeError):
                    punkte = []
                try:
                    info = json.loads(ziel.lesen(basis + [name, "ablage.json"]))
                except (FileNotFoundError, ValueError):
                    info = {}
                info = info if isinstance(info, dict) else {}
                zeiten = [m.get("zeitpunkt") for m in punkte if isinstance(m, dict) and m.get("zeitpunkt")]
                aus.append({"ablage": name, "diese": name == eigene, "rechner": info.get("rechner"),
                            "angelegt": info.get("angelegt"), "punkte": len(punkte),
                            "neuester": max(zeiten) if zeiten else None,
                            "groesse": sum(int(m.get("groesse") or 0) for m in punkte if isinstance(m, dict))})
    except ShareFehler as f:
        raise _als_api(f) from None
    aus = sorted(aus, key=lambda x: x["neuester"] or "", reverse=True)
    aus.sort(key=lambda x: not x["diese"])
    return {"ablagen": aus}


def _ablage_pruefen(ablage: str) -> None:
    if not ABLAGE.match(ablage):
        raise ApiFehler(404, "nicht_gefunden", "Die Ablage gibt es auf dem Share nicht.")


def _index_holen(config: KontorConfig, ziel: _Ziel, ablage: str) -> dict:
    _ablage_pruefen(ablage)
    try:
        daten = ziel.lesen([WURZEL, _modus(config), ablage, "punkte.json"])
    except FileNotFoundError:
        raise ApiFehler(404, "nicht_gefunden", "Die Ablage gibt es auf dem Share nicht.") from None
    return _index(daten)


def punkte(config: KontorConfig, ziel: _Ziel, ablage: str) -> dict:
    try:
        with ziel:
            idx = _index_holen(config, ziel, ablage)
    except ShareFehler as f:
        raise _als_api(f) from None
    liste = sorted(idx["punkte"].values(), key=lambda m: m["zeitpunkt"], reverse=True)
    return {"ablage": ablage, "punkte": [
        {"kennung": m["kennung"], "zeitpunkt": m["zeitpunkt"], "marken": list(m.get("marken") or []),
         "name": m.get("name"), "anker": bool(m.get("anker")), "groesse": int(m.get("groesse") or 0)}
        for m in liste]}


def sicherungsdatei(config: KontorConfig, ziel: _Ziel, ablage: str, kennung: str) -> tuple[bytes, str]:
    """Kette des Punkts vom Share in ein temporäres Verzeichnis holen, herstellen und prüfen; Sicherungsdatei."""
    try:
        with ziel, tempfile.TemporaryDirectory(prefix="kontor-share-") as tmp:
            idx = _index_holen(config, ziel, ablage)
            if kennung not in idx["punkte"]:
                raise ApiFehler(404, "nicht_gefunden", "Den Sicherungspunkt gibt es auf dem Share nicht.")
            pfad = pathlib.Path(tmp)
            (pfad / "punkte.json").write_text(json.dumps(idx), "utf-8")
            ab = sp.Ablage(config, pfad=pfad)
            try:
                geholt = set()
                for k in ab.kette(kennung):
                    m = idx["punkte"][k]
                    datei = m.get("archiv") or m["datei"]   # D-348: Monatsarchiv oder Einzeldatei
                    if datei in geholt:
                        continue
                    try:
                        (pfad / datei).write_bytes(ziel.lesen([WURZEL, _modus(config), ablage, datei]))
                    except FileNotFoundError:
                        raise sp.NichtHerstellbar("Datei fehlt") from None
                    geholt.add(datei)
                return sp.sicherungsdatei(ab, kennung)
            except (sp.NichtHerstellbar, KeyError, TypeError, ValueError):
                raise ApiFehler(409, "punkt_nicht_herstellbar", "Der Sicherungspunkt auf dem Share lässt sich nicht"
                                " herstellen (Datei fehlt oder ist beschädigt).") from None
    except ShareFehler as f:
        raise _als_api(f) from None


def vorbereiten(config: KontorConfig, ziel: _Ziel, ablage: str, kennung: str) -> sicherung.Sicherung:
    daten, _ = sicherungsdatei(config, ziel, ablage, kennung)
    return sicherung.pruefen(daten)


__all__ = ["ShareFehler", "ablagen", "bei_bedarf_spiegeln", "einstellungen", "pruefen", "punkte", "sicherungsdatei",
           "spiegeln", "spiegeln_jetzt", "stand", "verbindung_pruefen", "vorbereiten"]
