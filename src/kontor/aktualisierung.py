"""Aktualisierung über GitHub-Releases (Features `update`, D-107, und `update-automatisch`, D-365).

Zwei Teile mit getrennten Rechten:

- **Prüfdienst** (``UpdateDienst``) im Kontor-Prozess (Benutzer ``kontor``): fragt beim Start und danach alle
  ``update_intervall_minuten`` die GitHub-API nach dem neuesten Release und hält das Ergebnis im Arbeitsspeicher
  (Betriebszustand: nicht in Datenbank, Protokoll oder Sicherung). Auf Wunsch oder mit ``update_automatisch`` von
  selbst legt er im Verzeichnis
  ``update_verzeichnis`` einen Auftrag ``auftrag.json`` ab – mehr darf er nicht.
- **Update-Programm** (``python -m kontor.aktualisierung ausfuehren``), gestartet von der systemd-Unit
  ``kontor-update.service`` (root), sobald ``auftrag.json`` existiert (``kontor-update.path``). Es vertraut dem
  Auftrag nur die gewünschte Versionsnummer an, fragt die API selbst, lädt das Wheel, prüft dessen SHA-256 gegen
  den Digest der API, legt eine Datensicherung an (``kontor-sicherung.service``), installiert ins venv und
  startet Kontor neu. Meldet sich die neue Version nicht gesund, stellt es Programm und nötigenfalls Datenbank
  wieder her. Das Ergebnis steht in ``ergebnis.json``.

Das Update-Programm läuft mit dem Code der alten Version, während es deren Dateien austauscht: Alles, was es braucht,
wird oben importiert, nie erst unterwegs.

Im Mock-Modus wird nie geprüft (keine Verbindung zu Fremdsystemen).
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import logging
import os
import pathlib
import pwd
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from . import version as versionsinfo
from .config import KontorConfig
from .fehler import KonfigurationsFehler
from .netz import http_anfrage
from .validierung import ApiFehler

log = logging.getLogger("kontor.aktualisierung")

AUFTRAG = "auftrag.json"
LAEUFT = "laeuft.json"
ERGEBNIS = "ergebnis.json"
WHEEL = re.compile(r"^kontor-[0-9][0-9A-Za-z.]*-py3-none-any\.whl$")
SHA256 = re.compile(r"^sha256:([0-9a-f]{64})$")
ERSTE_PRUEFUNG_SEKUNDEN = 30
TIMEOUT_SEKUNDEN = 15
AUFTRAG_VERALTET_SEKUNDEN = 30 * 60   # länger als TimeoutStartSec der Unit: der Lauf ist abgebrochen
WIEDERHOLUNG_NACH = dt.timedelta(hours=1)
START_FRIST_SEKUNDEN = 300            # die neue Version baut beim Start womöglich die Datenbank um
START_TAKT_SEKUNDEN = 3
START_BESTAETIGUNGEN = 3              # so oft hintereinander gesund, dann gilt der Start als gelungen


def _jetzt() -> str:
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def neuer(a: str, b: str) -> bool:
    """True, wenn Version ``a`` neuer als ``b`` ist (beide ``MAJOR.MINOR``)."""
    return versionsinfo.zerlegen(a) > versionsinfo.zerlegen(b)


def release_auswerten(daten: Any) -> dict:
    """Antwort von ``GET /repos/{o}/{r}/releases/latest`` → ``{version, release_url, wheel_url, sha256}``.

    ``ValueError`` mit deutscher Meldung, wenn das Release nicht passt (Tag ``vMAJOR.MINOR``, genau ein Wheel mit
    SHA-256-Digest). Entwürfe und Vorabversionen zählen nicht.
    """
    if not isinstance(daten, dict):
        raise ValueError("Unerwartete Antwort von GitHub.")
    if daten.get("draft") or daten.get("prerelease"):
        raise ValueError("Das neueste Release ist ein Entwurf oder eine Vorabversion.")
    tag = daten.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith("v"):
        raise ValueError("Das neueste Release hat keinen Tag der Form vMAJOR.MINOR.")
    try:
        version = versionsinfo.formatieren(*versionsinfo.zerlegen(tag[1:]))
    except ValueError:
        raise ValueError("Das neueste Release hat keinen Tag der Form vMAJOR.MINOR.") from None
    wheels = [a for a in daten.get("assets") or [] if isinstance(a, dict) and WHEEL.match(str(a.get("name", "")))]
    if len(wheels) != 1:
        raise ValueError(f"Release {version} enthält kein eindeutiges Wheel.")
    a = wheels[0]
    m = SHA256.match(str(a.get("digest") or ""))
    url = a.get("browser_download_url")
    if not m or not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError(f"Release {version}: Wheel ohne Prüfsumme oder Download-Adresse.")
    release_url = daten.get("html_url") if isinstance(daten.get("html_url"), str) else None
    return {"version": version, "release_url": release_url, "wheel_url": url, "sha256": m.group(1)}


# ====================================================================== Prüfdienst (Kontor-Prozess)


class UpdateDienst:
    """Prüft auf neue Releases und nimmt Update-Aufträge an. Zustand nur im Arbeitsspeicher."""

    def __init__(self, config: KontorConfig, abrufen: Callable[[str], Any] | None = None,
                 frei: Callable[[], None] | None = None) -> None:
        """*frei* wirft ``ApiFehler``, solange ein Neustart stören würde (laufender Bankabruf, offene TAN)."""
        self.config = config
        self._frei = frei or (lambda: None)
        self._abrufen = abrufen or self._api_abrufen
        self._sperre = threading.Lock()
        self._stand: dict[str, Any] = {"geprueft_um": None, "neueste_version": None, "release_url": None,
                                       "fehler": None}
        self._halt = threading.Event()
        self._thread: threading.Thread | None = None
        if self.verzeichnis is not None:
            with contextlib.suppress(OSError):
                self.verzeichnis.mkdir(parents=True, exist_ok=True)

    @property
    def verzeichnis(self) -> pathlib.Path | None:
        return None if self.config.mock_modus else self.config.update_verzeichnis

    @property
    def automatisch(self) -> bool:
        return self.config.update_pruefen and not self.config.mock_modus

    # ------------------------------------------------------------ Prüfen
    def _api_abrufen(self, url: str) -> Any:
        a = http_anfrage(self.config, "GET", url, None, {
            "Accept": "application/vnd.github+json", "User-Agent": f"Kontor/{versionsinfo.VERSION}",
            "X-GitHub-Api-Version": "2022-11-28"}, TIMEOUT_SEKUNDEN)
        if a.status == 404:
            raise ValueError("Es gibt noch kein veröffentlichtes Release.")
        if a.status != 200:
            raise ValueError(f"GitHub antwortete mit Status {a.status}.")
        try:
            return json.loads(a.koerper)
        except ValueError:
            raise ValueError("Unerwartete Antwort von GitHub.") from None

    def pruefen(self) -> dict:
        """Eine Prüfung jetzt; Fehler landen im Stand (nie die Antwort der Gegenstelle)."""
        if self.config.mock_modus:
            raise ApiFehler(409, "update_mock", "Im Mock-Modus wird nicht nach Aktualisierungen gesucht.")
        neu: dict[str, Any] = {"geprueft_um": _jetzt(), "neueste_version": None, "release_url": None, "fehler": None}
        try:
            r = release_auswerten(self._abrufen(self.config.update_url))
            neu.update(neueste_version=r["version"], release_url=r["release_url"])
        except ValueError as e:
            neu["fehler"] = str(e)
        except Exception as e:  # noqa: BLE001 – Netz-/TLS-/Protokollfehler jeder Art; nur die Art, nie Fremdtext
            neu["fehler"] = f"GitHub nicht erreichbar ({type(e).__name__})."
        with self._sperre:
            vorher, self._stand = self._stand["fehler"], neu
        if neu["fehler"] and neu["fehler"] != vorher:   # nicht alle paar Minuten dieselbe Zeile
            log.warning("Suche nach Aktualisierungen fehlgeschlagen: %s", neu["fehler"])
        return self.status()

    # ------------------------------------------------------------ Status
    def _datei(self, name: str) -> pathlib.Path | None:
        return self.verzeichnis / name if self.verzeichnis is not None else None

    def laeuft(self) -> bool:
        auftrag, laeuft = self._datei(AUFTRAG), self._datei(LAEUFT)
        if auftrag is None or laeuft is None:
            return False
        try:
            return auftrag.exists() or time.time() - laeuft.stat().st_mtime < AUFTRAG_VERALTET_SEKUNDEN
        except OSError:
            return False

    def letztes_ergebnis(self) -> dict | None:
        p = self._datei(ERGEBNIS)
        if p is None:
            return None
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(d, dict) or not isinstance(d.get("erfolg"), bool):
            return None
        return {"version": d.get("version") if isinstance(d.get("version"), str) else None,
                "erfolg": d["erfolg"], "zurueckgenommen": d.get("zurueckgenommen") is True,
                "meldung": d.get("meldung") if isinstance(d.get("meldung"), str) else "",
                "zeit": d.get("zeit") if isinstance(d.get("zeit"), str) else None}

    def status(self) -> dict:
        with self._sperre:
            s = dict(self._stand)
        aktuell = versionsinfo.VERSION
        verfuegbar = bool(s["neueste_version"]) and neuer(s["neueste_version"], aktuell)
        laeuft = self.laeuft()
        return {"version": aktuell, "automatisch": self.automatisch,
                "intervall_minuten": self.config.update_intervall_minuten,
                "installiert_automatisch": self.automatisch and self.config.update_automatisch
                and self.verzeichnis is not None,
                **s, "verfuegbar": verfuegbar, "eingerichtet": self.verzeichnis is not None, "laeuft": laeuft,
                "installierbar": verfuegbar and self.verzeichnis is not None and not laeuft,
                "letztes_ergebnis": self.letztes_ergebnis()}

    # ------------------------------------------------------------ Auftrag
    def installieren(self, version: str) -> dict:
        if self.config.mock_modus:
            raise ApiFehler(409, "update_mock", "Im Mock-Modus kann Kontor nicht aktualisiert werden.")
        if self.verzeichnis is None:
            raise ApiFehler(409, "update_nicht_eingerichtet",
                            "Der Update-Dienst ist nicht eingerichtet (KONTOR_UPDATE_VERZEICHNIS, kontor-update.path).")
        if self.laeuft():
            raise ApiFehler(409, "update_laeuft", "Eine Aktualisierung läuft bereits.")
        s = self.status()
        if not s["verfuegbar"] or s["neueste_version"] != version:
            raise ApiFehler(409, "update_nicht_verfuegbar",
                            f"Version {version} ist nicht die neueste verfügbare Version.")
        ziel = self.verzeichnis / AUFTRAG
        with tempfile.NamedTemporaryFile("w", dir=self.verzeichnis, prefix=".auftrag-", delete=False,
                                         encoding="utf-8") as f:
            json.dump({"version": version, "angefordert_um": _jetzt()}, f)
        os.chmod(f.name, 0o644)
        os.replace(f.name, ziel)
        log.info("Aktualisierung auf Version %s angefordert", version)
        return self.status()

    def _von_selbst(self, s: dict) -> bool:
        """D-365: Darf die gefundene Version ohne Zutun installiert werden? Eine zurückgenommene nie wieder, nach
        einem anderen Fehlschlag (Netz, Sicherung) derselben Version frühestens nach einer Stunde."""
        if not s["installiert_automatisch"] or not s["installierbar"]:
            return False
        e = s["letztes_ergebnis"]
        if e is None or e["version"] != s["neueste_version"]:
            return True
        if e["zurueckgenommen"]:
            return False
        try:
            return dt.datetime.now(dt.UTC) - dt.datetime.fromisoformat(e["zeit"] or "") >= WIEDERHOLUNG_NACH
        except (ValueError, TypeError):
            return True

    # ------------------------------------------------------------ Planer
    def takt(self) -> None:
        """Einmal suchen und eine neue Version beauftragen, wenn das von selbst geschehen soll."""
        s = self.pruefen()
        if not self._von_selbst(s):
            return
        try:
            self._frei()
            self.installieren(s["neueste_version"])
        except ApiFehler as e:   # etwa ein laufender Bankabruf: beim nächsten Takt wieder
            log.info("Aktualisierung auf Version %s verschoben (%s)", s["neueste_version"], e.code)
        except OSError as e:
            log.warning("Auftrag zur Aktualisierung nicht geschrieben (%s)", type(e).__name__)

    def starten(self) -> None:
        if not self.automatisch or self._thread is not None:
            return

        def schleife() -> None:
            warten = ERSTE_PRUEFUNG_SEKUNDEN
            while not self._halt.wait(warten):
                self.takt()
                warten = self.config.update_intervall_minuten * 60

        self._thread = threading.Thread(target=schleife, name="kontor-update", daemon=True)
        self._thread.start()

    def beenden(self) -> None:
        self._halt.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None


# ====================================================================== Update-Programm (root, systemd)


class UpdateFehler(Exception):
    pass


def _laden(url: str, timeout: float = 60) -> bytes:
    if urllib.parse.urlsplit(url).scheme != "https":
        raise UpdateFehler("Nur HTTPS-Adressen sind erlaubt.")
    anfrage = urllib.request.Request(url, headers={"User-Agent": f"Kontor-Update/{versionsinfo.VERSION}",
                                                   "Accept": "application/octet-stream, application/json"})
    with urllib.request.urlopen(anfrage, timeout=timeout) as a:  # noqa: S310 – Schema oben geprüft
        return a.read()


def _befehl(args: list[str]) -> str:
    r = subprocess.run(args, capture_output=True, text=True, timeout=900, check=False)  # noqa: S603
    if r.returncode != 0:
        raise UpdateFehler(f"„{' '.join(args[:3])} …“ schlug fehl (Rückgabecode {r.returncode}).")
    return r.stdout


def gesundheit(host: str, port: int) -> str | None:
    """Version, mit der Kontor auf ``/api/gesundheit`` antwortet; None, solange es nicht bereit ist."""
    ziel = {"0.0.0.0": "127.0.0.1", "": "127.0.0.1", "::": "[::1]"}.get(host, f"[{host}]" if ":" in host else host)  # noqa: S104
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with oeffner.open(f"http://{ziel}:{port}/api/gesundheit", timeout=5) as a:
            v = json.loads(a.read()).get("version")
        return v if isinstance(v, str) else None
    except urllib.error.HTTPError as e:
        # Schließen die erlaubten Netze diesen Rechner aus, antwortet Kontor mit 403: Es läuft, nennt aber nichts.
        return "" if e.code == 403 else None
    except (OSError, ValueError, AttributeError):
        return None


def _als_kontor(tun: Callable[[], None]) -> None:
    """*tun* mit den Rechten des Benutzers ``kontor`` ausführen. Als root in dessen Verzeichnis zu schreiben, hieße
    Verweisen zu folgen, die ein übernommener Webprozess dort ablegen könnte (D-107: Rechtetrennung)."""
    try:
        nutzer = pwd.getpwnam("kontor") if os.geteuid() == 0 else None
    except KeyError:
        nutzer = None
    if nutzer is None:
        tun()
        return
    kind = os.fork()
    if kind == 0:   # Kindprozess: Rechte abgeben, ausführen, ohne Aufräumen des Elternprozesses enden
        code = 1
        try:
            os.setgroups([])
            os.setgid(nutzer.pw_gid)
            os.setuid(nutzer.pw_uid)
            tun()
            code = 0
        finally:
            os._exit(code)
    if os.waitpid(kind, 0)[1] != 0:
        raise UpdateFehler("Die Datenbank ließ sich nicht kopieren.")


class Datenbankstand:
    """Kopie der Datenbank neben dem Original, solange Kontor angehalten ist."""

    def __init__(self, pfad: pathlib.Path) -> None:
        self.pfad = pfad
        self.kopie = pfad.with_name(pfad.name + ".vor-update")

    def merken(self) -> None:
        def tun() -> None:
            self.kopie.unlink(missing_ok=True)
            if not self.pfad.exists():
                return
            os.close(os.open(self.kopie, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            with (contextlib.closing(sqlite3.connect(self.pfad)) as von,
                  contextlib.closing(sqlite3.connect(self.kopie)) as nach):
                von.backup(nach)
        _als_kontor(tun)

    @staticmethod
    def _aufbau(pfad: pathlib.Path) -> Any:
        try:
            with contextlib.closing(sqlite3.connect(pfad)) as con:
                return (con.execute("SELECT wert FROM meta WHERE schluessel = 'schema_version'").fetchone(),
                        con.execute("SELECT type, name, sql FROM sqlite_master ORDER BY type, name").fetchall())
        except sqlite3.Error:
            return None

    def zurueck(self) -> None:
        """Nur wenn die neue Version den Aufbau verändert hat; sonst bleibt auch, was sie noch gebucht hat."""
        def tun() -> None:
            if not self.kopie.exists():
                return
            aufbau = self._aufbau(self.pfad)
            if aufbau is not None and aufbau == self._aufbau(self.kopie):
                return
            for ende in ("-wal", "-shm"):
                self.pfad.with_name(self.pfad.name + ende).unlink(missing_ok=True)
            os.replace(self.kopie, self.pfad)
        _als_kontor(tun)

    def verwerfen(self) -> None:
        def tun() -> None:
            for ende in ("", "-wal", "-shm", "-journal"):
                self.kopie.with_name(self.kopie.name + ende).unlink(missing_ok=True)
        with contextlib.suppress(UpdateFehler, OSError):
            _als_kontor(tun)


class Programmstand:
    """Kopie des venv neben dem Original. Zurück geht es durch Umbenennen; der Pfad des venv bleibt derselbe."""

    def __init__(self, venv: pathlib.Path) -> None:
        self.venv = venv
        self.kopie = venv.with_name(venv.name + ".vorher")
        self.defekt = venv.with_name(venv.name + ".defekt")

    def merken(self) -> None:
        self.verwerfen()
        shutil.copytree(self.venv, self.kopie, symlinks=True)

    def zurueck(self) -> None:
        os.rename(self.venv, self.defekt)
        os.rename(self.kopie, self.venv)

    def verwerfen(self) -> None:
        for p in (self.kopie, self.defekt):
            shutil.rmtree(p, ignore_errors=True)


def _gestartet(version: str, befehl: Callable[[list[str]], str], gesund: Callable[[], str | None],
               warten: Callable[[float], None]) -> bool:
    """Kontor starten und warten, bis es mehrmals hintereinander als *version* antwortet. False, wenn der Dienst
    aufgibt, immer wieder neu startet oder die Frist abläuft."""
    def dienst() -> tuple[str, int]:
        zeilen = befehl(["systemctl", "show", "kontor.service", "--property=ActiveState,NRestarts"]).splitlines()
        d = dict(z.split("=", 1) for z in zeilen if "=" in z)
        return d.get("ActiveState", ""), int(d.get("NRestarts") or 0)

    try:
        befehl(["systemctl", "start", "kontor.service"])
        neustarts = dienst()[1]
        gut = 0
        for _ in range(START_FRIST_SEKUNDEN // START_TAKT_SEKUNDEN):
            warten(START_TAKT_SEKUNDEN)
            zustand, n = dienst()
            if zustand == "failed" or n - neustarts >= 2:
                return False
            gut = gut + 1 if gesund() in (version, "") else 0
            if gut >= START_BESTAETIGUNGEN:
                return True
    except (UpdateFehler, OSError, ValueError, subprocess.SubprocessError):
        pass
    return False


def _umstellen(version: str, installiert: str, paket: pathlib.Path, venv: pathlib.Path, datenbank: pathlib.Path,
               befehl: Callable[[list[str]], str], starten: Callable[[str], bool]) -> str | None:
    """Paket installieren und Kontor neu starten. None bei Erfolg, sonst die Meldung zum Rückfall auf die alte
    Version (D-365). ``UpdateFehler``/``OSError``, wenn schon die Installation scheitert; Kontor lief dann durch."""
    programm, daten = Programmstand(venv), Datenbankstand(datenbank)
    kopien_behalten = False
    try:
        programm.merken()
        try:
            befehl([str(venv / "bin" / "pip"), "install", "--no-input", "--disable-pip-version-check",
                    "--upgrade", str(paket)])
        except BaseException:
            programm.zurueck()
            raise
        grund = f"Version {version} ließ sich nicht starten"
        gemerkt = False
        try:
            befehl(["systemctl", "stop", "kontor.service"])
            daten.merken()
            gemerkt = True
            if starten(version):
                return None
        except (UpdateFehler, OSError, sqlite3.Error, subprocess.SubprocessError):
            grund = f"Die Umstellung auf Version {version} ist gescheitert"
        for aufraeumen in ("stop", "reset-failed"):
            with contextlib.suppress(UpdateFehler, OSError, subprocess.SubprocessError):
                befehl(["systemctl", aufraeumen, "kontor.service"])
        programm.zurueck()
        if gemerkt:
            try:
                daten.zurueck()
            except (UpdateFehler, OSError, sqlite3.Error):
                kopien_behalten = True
                return (f"{grund}. Die Datenbank ließ sich nicht zurückholen; Kontor ist angehalten. "
                        f"Der Stand von vorher liegt in {daten.kopie}.")
        if starten(installiert):
            return f"{grund}. Kontor läuft wieder mit Version {installiert}."
        return (f"{grund}. Version {installiert} ist wiederhergestellt, antwortet aber auch nicht; "
                "siehe journalctl -u kontor.")
    finally:
        if venv.exists():   # sonst scheiterte das Umbenennen, und die Kopie ist das einzige Programm
            programm.verwerfen()
        if not kopien_behalten:
            daten.verwerfen()


def ausfuehren(verzeichnis: pathlib.Path, venv: pathlib.Path, api_url: str, datenbank: pathlib.Path, *,
               gesund: Callable[[], str | None],
               laden: Callable[[str], bytes] = _laden,
               befehl: Callable[[list[str]], str] = _befehl,
               warten: Callable[[float], None] = time.sleep,
               installiert: str | None = None) -> dict:
    """Einen Auftrag abarbeiten. Gibt das Ergebnis zurück und schreibt es nach ``ergebnis.json``.

    Reihenfolge: Auftrag lesen und entfernen → Release über die API prüfen → Wheel laden, SHA-256 prüfen →
    Datensicherung → ``_umstellen`` (Kopie des Programms, ``pip install``, Kontor anhalten, Kopie der Datenbank,
    starten, prüfen, nötigenfalls alles zurück) → Ergebnis schreiben.
    """
    installiert = installiert or versionsinfo.VERSION
    auftrag = verzeichnis / AUFTRAG
    laeuft = verzeichnis / LAEUFT
    version = None
    ergebnis: dict[str, Any]
    try:
        try:
            d = json.loads(auftrag.read_text(encoding="utf-8"))
            version = versionsinfo.formatieren(*versionsinfo.zerlegen(str(d.get("version", ""))))
        except (OSError, ValueError, AttributeError):
            raise UpdateFehler("Der Auftrag ist ungültig.") from None
        finally:
            with contextlib.suppress(OSError):
                auftrag.unlink()
        laeuft.write_text(json.dumps({"version": version, "seit": _jetzt()}), encoding="utf-8")
        os.chmod(laeuft, 0o644)
        if not neuer(version, installiert):
            raise UpdateFehler(f"Version {version} ist nicht neuer als die installierte {installiert}.")
        try:
            r = release_auswerten(json.loads(laden(api_url)))
        except ValueError as e:
            raise UpdateFehler(str(e)) from None
        if r["version"] != version:
            raise UpdateFehler(f"Das neueste Release ist {r['version']}, angefordert war {version}.")
        daten = laden(r["wheel_url"])
        if hashlib.sha256(daten).hexdigest() != r["sha256"]:
            raise UpdateFehler("Die Prüfsumme des heruntergeladenen Pakets stimmt nicht.")
        befehl(["systemctl", "start", "kontor-sicherung.service"])
        with tempfile.TemporaryDirectory(prefix="kontor-update-") as tmp:
            name = urllib.parse.urlsplit(r["wheel_url"]).path.rsplit("/", 1)[-1]
            if not WHEEL.match(name):
                raise UpdateFehler("Unerwarteter Dateiname des Pakets.")
            datei = pathlib.Path(tmp) / name
            datei.write_bytes(daten)
            rueckfall = _umstellen(version, installiert, datei, venv, datenbank, befehl,
                                   lambda v: _gestartet(v, befehl, gesund, warten))
        ergebnis = {"version": version, "erfolg": rueckfall is None, "zurueckgenommen": rueckfall is not None,
                    "zeit": _jetzt(), "meldung": rueckfall or f"Kontor wurde auf Version {version} aktualisiert."}
    except (UpdateFehler, OSError, subprocess.SubprocessError) as e:
        meldung = str(e) if isinstance(e, UpdateFehler) else f"Aktualisierung fehlgeschlagen ({type(e).__name__})."
        ergebnis = {"version": version, "erfolg": False, "zurueckgenommen": False, "zeit": _jetzt(), "meldung": meldung}
    with contextlib.suppress(OSError):
        ziel = verzeichnis / ERGEBNIS
        ziel.write_text(json.dumps(ergebnis, ensure_ascii=False), encoding="utf-8")
        os.chmod(ziel, 0o644)
    with contextlib.suppress(OSError):
        laeuft.unlink()
    return ergebnis


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m kontor.aktualisierung",
                                description="Kontor aus einem GitHub-Release aktualisieren (Update-Dienst).")
    sub = p.add_subparsers(dest="befehl", required=True)
    a = sub.add_parser("ausfuehren", help="Auftrag im Verzeichnis abarbeiten (von kontor-update.service)")
    a.add_argument("--verzeichnis", type=pathlib.Path, required=True)
    a.add_argument("--venv", type=pathlib.Path, required=True)
    args = p.parse_args(argv)
    if not (args.verzeichnis / AUFTRAG).exists():
        print("Kein Auftrag vorhanden.", file=sys.stderr)
        return 0
    url = (os.environ.get("KONTOR_UPDATE_URL") or "").strip() or KontorConfig.__dataclass_fields__["update_url"].default
    try:
        config = KontorConfig.fuer_werkzeug()
    except KonfigurationsFehler as e:
        with contextlib.suppress(OSError):   # sonst stößt kontor-update.path den Dienst sofort wieder an
            (args.verzeichnis / AUFTRAG).unlink()
        print(f"Konfigurationsfehler: {e}", file=sys.stderr)
        return 2
    erg = ausfuehren(args.verzeichnis, args.venv, url, config.aktive_datenbank,
                     gesund=lambda: gesundheit(config.host, config.port))
    print(erg["meldung"], file=sys.stderr)
    return 0 if erg["erfolg"] else 1


if __name__ == "__main__":
    sys.exit(main())
