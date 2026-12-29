"""Sperr-PIN je Gerät (Feature ``geraete-pin``, D-345, ``geraetesperre.md``).

Neben dem Haushaltspasswort kann jedes Gerät eine vierstellige Sperr-PIN festlegen. Der Server prüft sie: Ein
Gerät ist eine Zufallskennung im Cookie ``kontor_geraet`` (gespeichert nur als SHA-256); jede Sitzung, die auf
dem Gerät entsteht oder dort die PIN festlegt, wird an das Gerät gebunden (``sitzung_geraet``). Das Löschen des
Geräte-Cookies hebt die Sperre daher nicht auf.

Gesperrt wird eine Sitzung mit Geräte-PIN, sobald sie ``SPERRE_NACH`` Sekunden im Hintergrund war (die Oberfläche
meldet das beim Verlassen) oder so lange keine Anfrage gestellt hat. Gesperrt beantwortet die Hülle jede
geschützte REST-Anfrage außer ``FREI`` mit 423 ``geraet_gesperrt``. ``VERSUCHE`` falsche PINs nacheinander beenden
die Sitzung; das Haushaltspasswort (Anmeldung oder „PIN vergessen“) öffnet immer.

Betriebszustand wie die Anmeldung: nie Protokoll, Sicherung oder Sicherungspunkte. Die PIN steht nie im Klartext
in der Datenbank, in Antworten, Fehlermeldungen oder Logs.

Datenschutzmodus (D-367, ``datenschutz.md``): Eine zweite PIN öffnet das Gerät ohne Kontostände und Einnahmen. Der Zustand steht
in ``geraet.datenschutz_ab``; was der Modus zeigt, bestimmt ``datenschutz.py``. Nur Sperr-PIN oder Haushaltspasswort heben ihn auf.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import time

from .validierung import ApiFehler, Validierungsfehler, fehler_eintrag

SPERRE_NACH = 300        # Sekunden im Hintergrund bzw. ohne Anfrage
VERSUCHE = 5
COOKIE = "kontor_geraet"
COOKIE_DAUER = 400 * 86400
_PIN = re.compile(r"^[0-9]{4}$")
_N, _R, _P = 2 ** 12, 8, 1   # scrypt; vier Ziffern schützt die Grenze der Versuche, nicht der Hash

# Pfade, die auch gesperrt erreichbar sind (Status, Entsperren, Rückweg über das Passwort, Abmelden)
FREI = {("GET", "/api/geraet"), ("POST", "/api/geraet/entsperren"), ("POST", "/api/geraet/pin/vergessen"),
        ("POST", "/api/geraet/hintergrund"), ("POST", "/api/geraet/vordergrund"),
        ("POST", "/api/anmeldung/abmelden"), ("GET", "/api/anmeldung")}


def jetzt() -> float:
    """Systemuhr (wie die Anmeldung, nie die Mock-Uhr)."""
    return time.time()


def pin_pruefen_format(pin: object) -> str:
    if not isinstance(pin, str) or not _PIN.match(pin):
        raise Validierungsfehler([fehler_eintrag(["body", "pin"], "Die Sperr-PIN besteht aus genau vier Ziffern.")])
    return pin


def _hash(pin: str, salz: bytes | None = None) -> str:
    salz = salz or secrets.token_bytes(16)
    h = hashlib.scrypt(pin.encode("ascii"), salt=salz, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${base64.b64encode(salz).decode()}${base64.b64encode(h).decode()}"


def _stimmt(pin: str, gespeichert: str) -> bool:
    try:
        _, salz, h = gespeichert.split("$")
        soll = base64.b64decode(h)
        ist = hashlib.scrypt(pin.encode("ascii"), salt=base64.b64decode(salz), n=_N, r=_R, p=_P, dklen=32)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(soll, ist)


def kennung_hash(kennung: str) -> str:
    return hashlib.sha256(kennung.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ Zuordnung Sitzung → Gerät
def geraet_der_sitzung(con: sqlite3.Connection, token_hash: str) -> str | None:
    r = con.execute("SELECT geraet FROM sitzung_geraet WHERE token_hash = ?", (token_hash,)).fetchone()
    return r[0] if r else None


def binden(con: sqlite3.Connection, token_hash: str, geraet: str) -> None:
    con.execute("INSERT INTO sitzung_geraet (token_hash, geraet) VALUES (?, ?) ON CONFLICT(token_hash)"
                " DO UPDATE SET geraet = excluded.geraet", (token_hash, geraet))


def _zeile(con: sqlite3.Connection, geraet: str | None):
    if geraet is None:
        return None
    return con.execute("SELECT * FROM geraet WHERE id_hash = ?", (geraet,)).fetchone()


def _faellig(z, t: float) -> bool:
    if z["gesperrt"]:
        return True
    if z["hintergrund_seit"] is not None and t - z["hintergrund_seit"] >= SPERRE_NACH:
        return True
    return t - z["zuletzt"] >= SPERRE_NACH


def status(con: sqlite3.Connection, token_hash: str | None, verfuegbar: bool = True) -> dict:
    z = _zeile(con, geraet_der_sitzung(con, token_hash)) if token_hash else None
    return {"verfuegbar": verfuegbar, "pin_gesetzt": z is not None, "gesperrt": bool(z and z["gesperrt"]),
            "datenschutz_pin_gesetzt": bool(z and z["datenschutz_hash"]),
            "datenschutz": bool(z and z["datenschutz_ab"] is not None),
            "versuche_uebrig": VERSUCHE - (z["fehlversuche"] if z else 0), "sperre_nach_sekunden": SPERRE_NACH}


# ------------------------------------------------------------------ je Anfrage (aus der Hülle)
def anfrage(con: sqlite3.Connection, token_hash: str, methode: str, pfad: str) -> tuple[bool, int | None]:
    """Wertet das Gerät für eine Anfrage der Sitzung aus: (mit 423 abweisen?, Datenschutzmodus seit Änderung … oder None)."""
    z = _zeile(con, geraet_der_sitzung(con, token_hash))
    if z is None:
        return False, None
    return _gesperrt(con, z, methode, pfad), z["datenschutz_ab"]


def _gesperrt(con: sqlite3.Connection, z: sqlite3.Row, methode: str, pfad: str) -> bool:
    t = jetzt()
    m = "GET" if methode == "HEAD" else methode
    try:
        con.execute("PRAGMA busy_timeout = 2000")
        if _faellig(z, t):
            if not z["gesperrt"]:
                con.execute("UPDATE geraet SET gesperrt = 1 WHERE id_hash = ?", (z["id_hash"],))
            return (m, pfad) not in FREI
        con.execute("UPDATE geraet SET zuletzt = MAX(zuletzt, ?) WHERE id_hash = ?", (t, z["id_hash"]))
    except sqlite3.OperationalError:   # Datenbank gerade gesperrt: Zeitpunkt beim nächsten Mal
        pass
    return False


# ------------------------------------------------------------------ Endpunkte
def pin_setzen(con: sqlite3.Connection, token_hash: str, pin: str, cookie_kennung: str | None) -> str | None:
    """Legt die PIN fest oder ändert sie. Liefert eine neue Gerätekennung für das Cookie oder None."""
    pin_pruefen_format(pin)
    t = jetzt()
    neu = None
    geraet = geraet_der_sitzung(con, token_hash)
    alt = _zeile(con, geraet)
    if alt is not None and alt["datenschutz_hash"] and _stimmt(pin, alt["datenschutz_hash"]):
        raise _gleiche_pin()
    if geraet is None:
        if cookie_kennung:
            geraet = kennung_hash(cookie_kennung)
        else:
            neu = secrets.token_urlsafe(32)
            geraet = kennung_hash(neu)
        binden(con, token_hash, geraet)
    con.execute("INSERT INTO geraet (id_hash, pin_hash, fehlversuche, gesperrt, hintergrund_seit, zuletzt)"
                " VALUES (?, ?, 0, 0, NULL, ?) ON CONFLICT(id_hash) DO UPDATE SET pin_hash = excluded.pin_hash,"
                " fehlversuche = 0, gesperrt = 0, hintergrund_seit = NULL, zuletzt = excluded.zuletzt,"
                " datenschutz_ab = NULL",
                (geraet, _hash(pin), t))
    return neu


def _gleiche_pin() -> Validierungsfehler:
    return Validierungsfehler([fehler_eintrag(["body", "pin"], "Sperr-PIN und Datenschutz-PIN müssen sich unterscheiden.")])


def _mit_pin(con: sqlite3.Connection, token_hash: str) -> sqlite3.Row:
    z = _zeile(con, geraet_der_sitzung(con, token_hash))
    if z is None:
        raise ApiFehler(409, "keine_geraete_pin", "Für dieses Gerät ist keine Sperr-PIN festgelegt.")
    return z


def datenschutz_pin_setzen(con: sqlite3.Connection, token_hash: str, pin: str) -> None:
    pin_pruefen_format(pin)
    z = _mit_pin(con, token_hash)
    if _stimmt(pin, z["pin_hash"]):
        raise _gleiche_pin()
    con.execute("UPDATE geraet SET datenschutz_hash = ? WHERE id_hash = ?", (_hash(pin), z["id_hash"]))


def datenschutz_pin_entfernen(con: sqlite3.Connection, token_hash: str) -> None:
    con.execute("PRAGMA secure_delete = ON")
    con.execute("UPDATE geraet SET datenschutz_hash = NULL WHERE id_hash = ?", (geraet_der_sitzung(con, token_hash),))


def datenschutz_ein(con: sqlite3.Connection, token_hash: str) -> None:
    """Knopf in der offenen Anwendung: sofort in den Datenschutzmodus; zurück nur mit der Sperr-PIN."""
    z = _mit_pin(con, token_hash)
    if z["datenschutz_ab"] is None:
        _datenschutz_beginnen(con, z["id_hash"])


def _datenschutz_beginnen(con: sqlite3.Connection, geraet: str) -> None:
    con.execute("UPDATE geraet SET datenschutz_ab = (SELECT COALESCE(MAX(id), 0) FROM aenderung) WHERE id_hash = ?", (geraet,))


def pin_entfernen(con: sqlite3.Connection, token_hash: str) -> None:
    geraet = geraet_der_sitzung(con, token_hash)
    if geraet is not None:
        con.execute("PRAGMA secure_delete = ON")
        con.execute("DELETE FROM geraet WHERE id_hash = ?", (geraet,))


def _oeffnen(con: sqlite3.Connection, geraet: str) -> None:
    """Volle Anzeige: beendet auch den Datenschutzmodus."""
    con.execute("UPDATE geraet SET gesperrt = 0, fehlversuche = 0, hintergrund_seit = NULL, datenschutz_ab = NULL, zuletzt = ?"
                " WHERE id_hash = ?", (jetzt(), geraet))


def entsperren(con: sqlite3.Connection, token_hash: str, pin: str) -> str:
    """'offen' | 'falsch' | 'abgemeldet'. Ohne PIN 409, falsches Format 422. Im Datenschutzmodus auch ungesperrt: Die
    Sperr-PIN öffnet die volle Anzeige."""
    pin_pruefen_format(pin)
    z = _mit_pin(con, token_hash)
    geraet = z["id_hash"]
    if not z["gesperrt"] and z["datenschutz_ab"] is None:
        return "offen"
    if _stimmt(pin, z["pin_hash"]):
        _oeffnen(con, geraet)
        return "offen"
    if z["datenschutz_hash"] and _stimmt(pin, z["datenschutz_hash"]):
        # Fehlversuche bleiben stehen: Sonst ließe sich die Sperr-PIN mit der Datenschutz-PIN dazwischen beliebig oft raten
        if z["gesperrt"]:
            con.execute("UPDATE geraet SET gesperrt = 0, hintergrund_seit = NULL, zuletzt = ? WHERE id_hash = ?", (jetzt(), geraet))
            _datenschutz_beginnen(con, geraet)
        return "offen"
    n = z["fehlversuche"] + 1
    if n >= VERSUCHE:
        # Gerät abmelden: diese Sitzung endet; die PIN bleibt, das Haushaltspasswort öffnet wieder
        con.execute("UPDATE geraet SET fehlversuche = 0 WHERE id_hash = ?", (geraet,))
        con.execute("DELETE FROM sitzung WHERE token_hash = ?", (token_hash,))
        return "abgemeldet"
    con.execute("UPDATE geraet SET fehlversuche = ? WHERE id_hash = ?", (n, geraet))
    return "falsch"


def hintergrund(con: sqlite3.Connection, token_hash: str) -> None:
    geraet = geraet_der_sitzung(con, token_hash)
    if geraet is not None:
        con.execute("UPDATE geraet SET hintergrund_seit = COALESCE(hintergrund_seit, ?) WHERE id_hash = ?",
                    (jetzt(), geraet))


def vordergrund(con: sqlite3.Connection, token_hash: str) -> None:
    """Zurück im Vordergrund: offen bleibt offen (die Hülle hat die Frist schon ausgewertet)."""
    z = _zeile(con, geraet_der_sitzung(con, token_hash))
    if z is not None and not z["gesperrt"]:
        con.execute("UPDATE geraet SET hintergrund_seit = NULL, zuletzt = ? WHERE id_hash = ?", (jetzt(), z["id_hash"]))


def nach_anmeldung(con: sqlite3.Connection, token_hash: str, cookie_kennung: str | None) -> None:
    """Anmeldung mit dem Haushaltspasswort: Sitzung an das Gerät binden und es öffnen."""
    if not cookie_kennung:
        return
    geraet = kennung_hash(cookie_kennung)
    if _zeile(con, geraet) is None:
        return
    binden(con, token_hash, geraet)
    _oeffnen(con, geraet)


def vergessen(con: sqlite3.Connection, token_hash: str, pin: str) -> None:
    """Nach geprüftem Haushaltspasswort: neue PIN, Gerät offen."""
    pin_pruefen_format(pin)
    z = _mit_pin(con, token_hash)
    geraet = z["id_hash"]
    if z["datenschutz_hash"] and _stimmt(pin, z["datenschutz_hash"]):
        raise _gleiche_pin()
    con.execute("UPDATE geraet SET pin_hash = ? WHERE id_hash = ?", (_hash(pin), geraet))
    _oeffnen(con, geraet)


__all__ = ["COOKIE", "FREI", "SPERRE_NACH", "VERSUCHE", "anfrage", "datenschutz_ein", "datenschutz_pin_entfernen",
           "datenschutz_pin_setzen", "entsperren", "hintergrund", "jetzt",
           "nach_anmeldung", "pin_entfernen", "pin_setzen", "status", "vergessen", "vordergrund"]
