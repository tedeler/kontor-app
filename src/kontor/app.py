"""App-Fabrik und REST-Endpunkte (python-api.md 4, openapi.yaml).

Jede Anfrage öffnet eine eigene SQLite-Verbindung auf
``config.aktive_datenbank``; schreibende Operationen laufen in einer
Transaktion. Mehrere Apps im selben Prozess teilen keinen Zustand.
"""

from __future__ import annotations

import hashlib
import json
import os
import contextlib
import datetime as dt
import functools
from urllib.parse import quote
import html
import logging
import math
import pathlib
import re
import time
import urllib.parse
from collections.abc import Callable
from typing import Any

import fastapi
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles
from starlette.routing import Route

from . import (__version__, ausdruck, auswertungen, berichte, buch, db, export, kategorienuebersicht, kredite, lernerklaerung, lernmodell, lernregeln, mock_lerndaten, mail, monatsbericht, nachweis, pflege, protokoll, regeln,
               sicherung, verschieben, vorlagen, wiederkehrend)
from . import aktualisierung
from . import abgleich, anbieter, ausgleich, bankzugang, bestellmail, config_anzeige, dokumente, erwartung, kontonamen
from . import analysen, belegregeln, datenschutz, geraetesperre, paperless, paypal, sicherung_share, sicherungspunkte, ketten, kommentare, kontoumsaetze, sonderposten, umbuchung
from . import anmeldung as anm
from . import version as versionsinfo
from .geheimnisse import REST_NAMEN
from .schutz import Schutz, cookie_token, cookie_wert, ist_https
from .sync import SyncDienst
from .config import KontorConfig
from .importer.kmymoney import importiere_bytes
from .importer import gnucash as gnucash_import
from .importer import alfbanco as alfbanco_import
from .validierung import (BETRAG_MAX, STATUS, ApiFehler, Feld, Query, Validierungsfehler, fehler_eintrag,
                          json_koerper, pruefe_koerper, pruefe_objekt)
from .validierung import KONTOARTEN
BESTANDSARTEN = ("girokonto", "sparkonto", "kreditkonto")

log = logging.getLogger("kontor")

WEB = pathlib.Path(__file__).parent / "web"
#: Routen der Oberfläche (oberflaeche.md 3) und Links aus Benachrichtigungen (/buchungen/<id>, /sync/konten)
SPA_ROUTEN = ["/", "/konten", "/konten/{konto_id:int}", "/kategorien", "/tags", "/konfiguration", "/erwartet", "/mail", "/kredite",
              "/kredite/{kredit_id:int}", "/berichte", "/berichte/monat", "/import", "/einstellungen", "/protokoll", "/sicherung", "/empfaenger", "/regeln", "/lernmodell",
              "/vorlagen", "/dubletten", "/sync", "/sync/konten", "/benachrichtigungen", "/suche", "/tan/{tan_id:int}",
              "/mail/postfaecher/{postfach_id:int}", "/buchungen/{buchung_id:int}", "/paperless/{paperless_id:int}", "/paypal", "/kontoumsaetze"]
MOCK_HINWEIS = "Mock-Modus: Es werden ausschließlich synthetische Testdaten verwendet (eigene Mock-Datenbank)."


def fehler_antwort(status: int, code: str, meldung: str, details: Any = None) -> JSONResponse:
    return JSONResponse({"fehler": {"code": code, "meldung": meldung, "details": details}}, status_code=status)


class ModusHeader:
    """Reine ASGI-Middleware: setzt ``X-Kontor-Modus`` an jeder Antwort unter /api/."""

    def __init__(self, app, modus: str) -> None:
        self.app = app
        self.modus = modus.encode("ascii")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not (scope["path"] == "/api" or scope["path"].startswith("/api/")):
            return await self.app(scope, receive, send)

        async def senden(nachricht):
            if nachricht["type"] == "http.response.start":
                kopf = [(k, v) for k, v in nachricht.get("headers", []) if k.lower() != b"x-kontor-modus"]
                kopf.append((b"x-kontor-modus", self.modus))
                nachricht = {**nachricht, "headers": kopf}
            await send(nachricht)

        try:
            await self.app(scope, receive, senden)
        except Exception:  # pragma: no cover - letzte Absicherung
            log.exception("Unbehandelter Fehler")
            antwort = fehler_antwort(500, "interner_fehler", "Interner Fehler.")
            antwort.headers["x-kontor-modus"] = self.modus.decode()
            await antwort(scope, receive, send)


# ---------------------------------------------------------------- Schemas

S = Feld
KONTO_NEU = {
    "name": S("str", pflicht=True, strip=True, min_len=1, max_len=200),
    "art": S("enum", pflicht=True, werte=KONTOARTEN),
    "eltern_id": S("int", nullbar=True),
    "iban": S("str", nullbar=True),
    "geschlossen": S("bool"),
    "eroeffnet_am": S("datum", nullbar=True),
    "notiz": S("str", max_len=10000),
    # D-312: Kontoinhaber, beide Teile dürfen leer bleiben
    "inhaber": S("objekt", nullbar=True, unter={"vorname": S("str", strip=True, max_len=200),
                                               "nachname": S("str", strip=True, max_len=200)}),
}
KONTO_AENDERUNG = {k: v for k, v in KONTO_NEU.items() if k != "art"}
KONTO_AENDERUNG["name"] = S("str", strip=True, min_len=1, max_len=200)
KONTO_AENDERUNG["art"] = S("enum", werte=BESTANDSARTEN)   # D-312: Kontotyp nur innerhalb der Bestandskonten
SPLIT_NEU = {
    "konto_id": S("int", pflicht=True),
    "betrag": S("betrag", pflicht=True),
    "memo": S("str", max_len=10000),
}
BUCHUNG_NEU = {
    "datum": S("datum", pflicht=True),
    "empfaenger_id": S("int", nullbar=True),
    "verwendungszweck": S("str", max_len=10000),
    "status": S("enum", werte=("importiert", "vorlaeufig", "bestaetigt")),
    "splits": S("objekte", pflicht=True, unter=SPLIT_NEU),
    "tag_ids": S("int_liste"),
}
BUCHUNG_AENDERUNG = {
    "datum": S("datum"),
    "empfaenger_id": S("int", nullbar=True),
    "verwendungszweck": S("str", max_len=10000),
    "status": S("enum", werte=STATUS),
    "tag_ids": S("int_liste"),
}
SPLITS_ERSETZEN = {"splits": S("objekte", pflicht=True, unter=SPLIT_NEU)}
# D-242: ``kategorie_id`` darf auch ein Bestandskonto sein (Umbuchung); ``konto_id`` = Konto, aus dessen Blatt
# zugeordnet wird; ``gegenbuchung_id`` = Bankumsatz der Gegenseite (null: keinen zusammenführen, fehlt: automatisch)
KATEGORIE = {"kategorie_id": S("int", pflicht=True), "konto_id": S("int"), "gegenbuchung_id": S("int", nullbar=True)}
MEHRFACH_KATEGORIE = {
    "buchung_ids": S("int_liste", pflicht=True, min_items=1, eindeutig=True),
    "kategorie_id": S("int", pflicht=True),
    "konto_id": S("int"),
}
MEHRFACH_TAGS = {
    "buchung_ids": S("int_liste", pflicht=True, min_items=1, eindeutig=True),
    "hinzufuegen": S("int_liste"),
    "entfernen": S("int_liste"),
}
KOMMENTAR_TEXT = S("str", pflicht=True, strip=True, min_len=1, max_len=10000)   # D-354
KOMMENTAR_NEU = {"text": KOMMENTAR_TEXT, "person": S("str", max_len=80)}
KOMMENTAR_AENDERUNG = {"text": KOMMENTAR_TEXT}
MEHRFACH_KOMMENTAR = {"buchung_ids": S("int_liste", pflicht=True, min_items=1, eindeutig=True), **KOMMENTAR_NEU}
MEHRFACH_AENDERUNG = {
    "buchung_ids": S("int_liste", pflicht=True, min_items=1, eindeutig=True),
    "status": S("enum", werte=STATUS),
    "datum": S("datum"),
    "empfaenger_id": S("int", nullbar=True),
    "verwendungszweck": S("str", max_len=10000),
    "entsperren": S("bool"),
}
UPDATE_INSTALLIEREN = {"version": S("str", pflicht=True, min_len=4, max_len=20)}
TAG_EINGABE = {"name": S("str", pflicht=True, strip=True, min_len=1, max_len=100)}
ALIASE = S("str_liste", strip=True, min_len=1, max_len=200, max_items=100)
EMPFAENGER_NEU = {"name": S("str", pflicht=True, strip=True, min_len=1, max_len=200), "aliase": ALIASE,
                  "standardkategorie_id": S("int", nullbar=True)}
EMPFAENGER_AENDERUNG = {"name": S("str", strip=True, min_len=1, max_len=200), "aliase": ALIASE,
                        "standardkategorie_id": S("int", nullbar=True),
                        "tag_ids": S("int_liste", max_items=50, eindeutig=True)}
EMPFAENGER_ZUSAMMEN = {"quelle_ids": S("int_liste", pflicht=True, min_items=1, max_items=100, eindeutig=True),
                       # M11 (buchhaltungspflege.md 10): optionaler neuer Name des Ziels
                       "name": S("str", strip=True, min_len=1, max_len=200)}
BUCHUNG_ERFASSEN = {
    "art": S("enum", pflicht=True, werte=("ausgabe", "einnahme", "umbuchung", "korrektur")),
    "datum": S("datum", pflicht=True),
    "konto_id": S("int", pflicht=True),
    "betrag": S("betrag", pflicht=True),
    "kategorie_id": S("int", nullbar=True),
    "gegenkonto_id": S("int"),
    "empfaenger_id": S("int", nullbar=True),
    "empfaenger_name": S("str", strip=True, min_len=1, max_len=200),
    "verwendungszweck": S("str", max_len=10000),
    "memo": S("str", max_len=10000),
    "tag_ids": S("int_liste"),
    "status": S("enum", werte=("importiert", "vorlaeufig", "bestaetigt")),
}
UMBUCHUNGEN_ERKENNEN = {"trocken": S("bool")}
UMBUCHUNG_ZUSAMMEN = {"buchung_ids": S("int_liste", pflicht=True, min_items=2, max_items=2, eindeutig=True)}
AUSGLEICH_PAAR = {"buchung_ids": S("int_liste", pflicht=True, min_items=2, max_items=2, eindeutig=True)}
ABSTIMMUNG_EINGABE = {"konto_id": S("int", pflicht=True), "stichtag": S("datum", pflicht=True),
                      "saldo": S("betrag", pflicht=True), "trocken": S("bool"), "ausgleichen": S("bool")}
KONTO_LOESCHEN = {
    "buchungen": S("enum", pflicht=True, werte=("loeschen", "elternkonto", "unkategorisiert")),
    "konflikte": S("enum", pflicht=True, werte=("loeschen", "behalten")),
    "gesperrte_einbeziehen": S("bool"),
    "trocken": S("bool"),
}
KATEGORIEN_ZUSAMMEN = {
    "quelle_ids": S("int_liste", pflicht=True, min_items=1, max_items=1000, eindeutig=True),
    "ziel_id": S("int", pflicht=True),
    "quellen_loeschen": S("bool"),
    "gesperrte_einbeziehen": S("bool"),
    "trocken": S("bool"),
}
KATEGORIEN_VERSCHIEBEN = {   # D-326
    "konto_ids": S("int_liste", pflicht=True, min_items=1, max_items=1000, eindeutig=True),
    "eltern_id": S("int", pflicht=True, nullbar=True),
}
MEHRFACH_LOESCHEN = {"buchung_ids": S("int_liste", pflicht=True, min_items=1, eindeutig=True)}
MEHRFACH_SPLITS = {   # D-329
    "buchung_ids": S("int_liste", pflicht=True, min_items=1, eindeutig=True),
    "teile": S("objekte", pflicht=True, min_items=1, unter=SPLIT_NEU),
    "konto_id": S("int", pflicht=True),    # D-333: Konto der Ansicht, sein Split bleibt
    "unterkonten": S("bool"),
}
MEHRFACH_VORZEICHEN = MEHRFACH_LOESCHEN   # D-330
VERKETTEN = {"buchung_ids": S("int_liste", pflicht=True, min_items=2, eindeutig=True)}   # D-377
MEHRFACH_VERSCHIEBEN = {
    "von_konto_id": S("int", pflicht=True),
    "nach_konto_id": S("int", pflicht=True),
    "buchung_ids": S("int_liste", min_items=1, eindeutig=True),
    "gruppe": S("str", min_len=1),
}
RUECKGAENGIG = {"aenderung_ids": S("int_liste", min_items=1, max_items=1000, eindeutig=True),
                "gruppe": S("str", min_len=1), "bis_id": S("int")}
VORSCHLAG_AKTION = {"aktion": S("enum", pflicht=True, werte=("annehmen", "ablehnen"))}
MEHRFACH_VORSCHLAG = {
    "buchung_ids": S("int_liste", pflicht=True, min_items=1, eindeutig=True),
    "aktion": S("enum", pflicht=True, werte=("annehmen", "ablehnen")),
}
REGELN_ANWENDEN = {
    "buchung_ids": S("int_liste", min_items=1, eindeutig=True),
    "regel_ids": S("int_liste", min_items=1, eindeutig=True),
    "nur_unkategorisiert": S("bool"),
    "trocken": S("bool"),
}
# D-185: Kontor-Ausdrücke
AUSDRUCK_PRUEFEN = {"ausdruck": S("str", pflicht=True, max_len=100_000),  # Länge prüft der Ausdruck (zu_lang)
                    "kontext": S("enum", werte=("regel", "filter", "dokument")),   # dokument: D-380
                    "stichtag": S("datum"), "festschreiben": S("bool")}
AUSDRUCK_ALS_REGEL = {"ausdruck": S("str", pflicht=True, min_len=1, max_len=4000),
                      "freitext_feld": S("enum", werte=("empfänger", "verwendungszweck"))}
REGELN_REIHENFOLGE = {"regel_ids": S("int_liste", pflicht=True, eindeutig=True)}
REGEL_TEST = {"ausdruck": S("str", min_len=1, max_len=4000), "regel_id": S("int"), "kategorie_id": S("int", nullbar=True),
              "tag_ids": S("int_liste", eindeutig=True),
              "testmenge": S("str", max_len=4000), "konto_id": S("int"), "stichtag": S("datum"),
              "wirkung": S("enum", werte=regeln.WIRKUNGEN),
              "seite": S("int"), "pro_seite": S("int")}
REGEL_ERKLAEREN = {"ausdruck": S("str", min_len=1, max_len=4000), "regel_id": S("int"), "buchung_id": S("int", pflicht=True),
                   "stichtag": S("datum")}
REGEL_ANWENDEN_EINZELN = {"testmenge": S("str", max_len=4000), "konto_id": S("int"), "buchung_ids": S("int_liste", min_items=1, eindeutig=True),
                          "abweichende_ueberschreiben": S("bool"), "stichtag": S("datum")}
SYNC_ANFRAGE = {"von": S("datum"), "bis": S("datum")}
SYNC_ENTSCHEIDUNG = {"aktion": S("enum", pflicht=True, werte=("wiederherstellen", "ignorieren")),
                     "buchungen": S("enum", pflicht=True, werte=("alle", "nur_neue"))}
LERN_BUCHUNG = {"buchung_id": S("int", pflicht=True)}
LERN_MERKMALE = {"empfaenger": S("str", nullbar=True, max_len=200), "verwendungszweck": S("str", max_len=10000),
                 "betrag": S("betrag", pflicht=True)}
LERN_ANWENDEN = {"buchung_ids": S("int_liste", min_items=1, eindeutig=True), "trocken": S("bool")}
VORLAGEN_ANWENDEN = {
    "buchung_ids": S("int_liste", min_items=1, eindeutig=True),
    "vorlage_ids": S("int_liste", min_items=1, eindeutig=True),
    "nur_unkategorisiert": S("bool"),
    "trocken": S("bool"),
}
PIN_EINGABE = {"pin": S("str", pflicht=True, min_len=1, max_len=128)}
TAN_EINGABE = {"tan": S("str", pflicht=True, min_len=1, max_len=64)}
# D-199: Bankzugang; null oder leer entfernt den gespeicherten Wert (fachliche Prüfung in bankzugang.setzen)
BANKZUGANG = {f: S("str", nullbar=True, max_len=2048, strip=True) for f in
              ("url", "blz", "benutzer", "kunden_id", "produkt_id", "tan_verfahren")}
BANKZUGANG_ABRUF = {"vorgang": S("str", min_len=1, max_len=64), "tan": S("str", min_len=1, max_len=64)}
BANKZUGANG_KONTEN = {"ibans": S("str_liste", pflicht=True, max_items=100, max_len=42, strip=True)}
MOCK_ZEIT = {"jetzt": S("str", pflicht=True)}
GEHEIMNIS_EINGABE = {"wert": S("str", pflicht=True, min_len=1, max_len=4096)}
_ZEITSTEMPEL = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d+)?Z$")
KREDIT_ZUORDNEN = {"buchung_ids": S("int_liste", max_items=10000, eindeutig=True), "trocken": S("bool")}
KREDIT_ABGLEICH = {"jahr": S("int", pflicht=True), "restschuld": S("int", pflicht=True),
                   "zinsen": S("int", pflicht=True), "trocken": S("bool")}
WIEDERKEHREND_PRUEFEN = {"buchung_ids": S("int_liste", max_items=10000, eindeutig=True)}
# D-137: Betragsfilter (fachliche Prüfung in wiederkehrend._filter_pruefen)
WIEDERKEHREND_FILTER = {"modus": S("enum", pflicht=True, werte=wiederkehrend.MODI),
                        "toleranz_prozent": S("int", nullbar=True), "mindestbetrag": S("int", nullbar=True)}
PUNKT_ANLEGEN = {"name": S("str", nullbar=True, strip=True, max_len=100)}
PUNKT_AENDERN = {"name": S("str", nullbar=True, strip=True, max_len=100), "angeheftet": S("bool")}
SHARE = {"art": S("enum", pflicht=True, werte=("smb", "verzeichnis")),   # D-341, fachlich in sicherung_share.pruefen
         "server": S("str", nullbar=True, max_len=253), "port": S("int", nullbar=True),
         "freigabe": S("str", nullbar=True, max_len=80), "pfad": S("str", nullbar=True, max_len=400),
         "benutzer": S("str", nullbar=True, max_len=80), "domaene": S("str", nullbar=True, max_len=80),
         "passwort": S("str", nullbar=True, max_len=1024), "verschluesseln": S("bool"),
         "verzeichnis": S("str", nullbar=True, max_len=1024)}
PAPERLESS = {"url": S("str", pflicht=True, max_len=500), "token": S("str", nullbar=True, max_len=500),   # D-357
             "link_url": S("str", nullbar=True, max_len=500), "kontor_url": S("str", nullbar=True, max_len=500),
             "feld": S("str", nullbar=True, max_len=100)}
_TAGE = S("int", pflicht=True, nullbar=True)
BELEGREGELN = {"regeln": S("objekte", pflicht=True, unter={   # D-380, fachlich in belegregeln.speichern
    "name": S("str", pflicht=True, strip=True, min_len=1, max_len=100), "aktiv": S("bool", pflicht=True),
    "wenn": S("str", pflicht=True, max_len=ausdruck.MAX_AUSDRUCK), "muster": S("str", pflicht=True, nullbar=True, max_len=ausdruck.MAX_MUSTER),
    "suche": S("str", pflicht=True, strip=True, min_len=1, max_len=200), "tage_vor": _TAGE, "tage_nach": _TAGE,
    "dokumente": S("str", pflicht=True, max_len=ausdruck.MAX_AUSDRUCK), "sonst": S("enum", pflicht=True, werte=("alle", "keine"))})}
PAPERLESS_ZUORDNUNG = {"buchung_ids": S("int_liste", pflicht=True, min_items=1, max_items=50, eindeutig=True)}
PAPERLESS_ZUORDNEN = {"zuordnungen": S("objekte", pflicht=True, min_items=1, unter={
    "buchung_id": S("int", pflicht=True), "paperless_ids": S("int_liste", pflicht=True, min_items=1, max_items=200, eindeutig=True),
    "entfernen": S("int_liste", max_items=1000, eindeutig=True)})}   # D-382: andere Anhänge, die dabei wegfallen
PAYPAL_EINLESEN = {"paperless_ids": S("int_liste", pflicht=True, min_items=1, max_items=100, eindeutig=True), "trocken": S("bool"),   # D-372
                   "konten": S("objekte", unter={"adresse": S("str", pflicht=True, strip=True, min_len=3, max_len=251), "konto_id": S("int"),
                                                 "name": S("str", strip=True, min_len=1, max_len=200)})}
KONTOUMSAETZE_EINLESEN = {**PAYPAL_EINLESEN, "konten": S("objekte", unter={   # D-381
    "iban": S("str", pflicht=True, strip=True, min_len=15, max_len=34), "konto_id": S("int"), "name": S("str", strip=True, min_len=1, max_len=200)})}
PUNKT_KENNUNG = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6}$")
LERN_EINSTELLUNGEN = {"schwelle_promille": S("int"), "regeln_automatisch": S("bool")}
DUBLETTE_AUFLOESEN = {
    "entscheidung": S("enum", pflicht=True, werte=("zusammenfuehren", "keine_dublette")),
    "behalten_id": S("int"),
}
DUBLETTE_ANLEGEN = {"buchung_ids": S("int_liste", pflicht=True, min_items=2, max_items=50, eindeutig=True)}


# ------------------------------------------------------------- App-Fabrik

# D-286: Im Mock-Modus (Testinstanz) trägt Kontor einen eigenen Namen, eine eigene Farbe und eigene Symbole – in
# der Tab-Leiste und als installierte Anwendung. Die Adressen bleiben dieselben wie im Echtbetrieb.
TEST_NAME = "Kontor Test"
TEST_FARBE = "#c2570b"
TEST_SYMBOLE = {"icon.svg": "image/svg+xml", "icon-192.png": "image/png", "icon-512.png": "image/png",
                "icon-maskable-512.png": "image/png"}


def _als_testinstanz(seite: str) -> str:
    """Kopf der Hülle bzw. der Anmeldeseite im Mock-Modus: Name und Farbe der Testinstanz. iOS nimmt den Namen der
    installierten Anwendung aus der Seite, nicht aus dem Manifest."""
    farbe = '<meta name="theme-color" content="'
    anfang = seite.index(farbe) + len(farbe)
    seite = seite[:anfang] + TEST_FARBE + seite[seite.index('"', anfang):]
    return seite.replace("<title>Kontor", f'<meta name="apple-mobile-web-app-title" content="{TEST_NAME}">\n'
                                           f"<title>{TEST_NAME}", 1)


def _statisch(request: Request, daten: bytes, typ: str) -> Response:
    """Wie alle statischen Dateien: no-cache mit ETag und 304 (M26 36.8.1, D-172)."""
    etag = '"' + hashlib.sha256(daten).hexdigest()[:32] + '"'
    koepfe = {"Cache-Control": "no-cache", "ETag": etag}
    if etag in [x.strip() for x in request.headers.get("if-none-match", "").split(",")]:
        return Response(status_code=304, headers=koepfe)
    return Response(daten, media_type=typ, headers=koepfe)


def _index_html(config: KontorConfig) -> str:
    vorlage = (WEB / "index.html").read_text(encoding="utf-8")
    if config.mock_modus:
        vorlage = _als_testinstanz(vorlage)
    if config.mock_modus:
        hinweis = ('<div id="mock-hinweis" class="mock-hinweis" data-testid="mock-hinweis" role="note">'
                   '<strong>Mock-Modus</strong> – nur synthetische Testdaten, eigene Mock-Datenbank'
                   f' (Szenario: {html.escape(config.mock_szenario or "")}). Keine Verbindung zu Bank oder'
                   ' Mailserver.</div>')
        klasse = "mock"
    else:
        hinweis, klasse = "", "echt"
    seite = (vorlage.replace("<!--MODUS-HINWEIS-->", hinweis).replace("{{MODUS}}", klasse)
             .replace("{{VERSION}}", __version__))
    # D-178: Entwicklungsstand außerhalb von main zeigt statt der Version den Branch mit Link zum Repository
    zweig = versionsinfo.zweig()
    if zweig and zweig != "main":
        link = (f'<a class="zweig-link" data-testid="zweig-link" data-zweig="{html.escape(zweig)}"'
                f' href="{html.escape(versionsinfo.zweig_url(zweig))}" target="_blank" rel="noopener noreferrer"'
                f' title="Branch {html.escape(zweig)} im Repository öffnen (Version {html.escape(__version__)})">'
                f'⎇ {html.escape(zweig)}</a>')
        seite = seite.replace("<!--ZWEIG-->", f'<div class="version-fuss" data-zweig="{html.escape(zweig)}">{link}', 1)
        seite = seite.replace('title="Über Kontor">Version ' + __version__ + "</button>",
                              'title="Über Kontor" aria-label="Über Kontor">Über</button></div>', 1)
    return seite


class _Antwort(Exception):
    """Fertige Antwort aus einer Hilfsfunktion (z. B. 429 mit Retry-After)."""

    def __init__(self, antwort: Response) -> None:
        super().__init__("antwort")
        self.antwort = antwort


def _anmelde_html(config: KontorConfig, eingerichtet: bool) -> str:
    """Anmeldeseite (sicherheit.md 3.4): ohne Inhalte aus dem Buchbestand und ohne Teile der Anfrage."""
    vorlage = (WEB / "anmelden.html").read_text(encoding="utf-8")
    if config.mock_modus:
        vorlage = _als_testinstanz(vorlage)
    if config.mock_modus:
        hinweis = ('<div id="mock-hinweis" class="mock-hinweis" role="status"><strong>Mock-Modus</strong> – nur '
                   'synthetische Testdaten, eigene Mock-Datenbank. Keine Verbindung zu Bank oder Mailserver.</div>')
    else:
        hinweis = ""
    if eingerichtet:
        felder, titel, knopf = "", "Anmelden", "Anmelden"
        art = "anmelden"
    else:
        felder = ('<label for="einrichtungscode">Einrichtungscode</label>'
                  '<input id="einrichtungscode" name="einrichtungscode" type="text" autocomplete="one-time-code"'
                  ' required maxlength="64" spellcheck="false" autocapitalize="off"'
                  ' data-testid="anmeldung-einrichtungscode">'
                  '<p class="hilfe">Der Code steht auf dem Server in der Datei <code>&lt;Datenbank&gt;.einrichtung'
                  '</code> (z. B. <code>cat /var/lib/kontor/kontor.sqlite3.einrichtung</code>).</p>')
        titel, knopf, art = "Kontor einrichten", "Passwort festlegen", "einrichten"
    return (vorlage.replace("<!--MODUS-HINWEIS-->", hinweis).replace("<!--EINRICHTUNG-->", felder)
            .replace("{{TITEL}}", titel).replace("{{KNOPF}}", knopf).replace("{{ART}}", art)
            .replace("{{MODUS}}", "mock" if config.mock_modus else "echt").replace("{{VERSION}}", __version__))


class _AbfrageSchwaerzen(logging.Filter):
    """Zugriffsprotokoll von uvicorn ohne Abfrageteil: ``/oauth2/rueckruf?state=…&code=…`` trägt Geheimnisse
    (geheimnisse.md 1 und 6)."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if (isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and "?" in args[2]
                and args[2].startswith("/oauth2/")):
            record.args = args[:2] + (args[2].split("?", 1)[0] + "?…",) + args[3:]
        return True


def protokolle_absichern() -> None:
    """Bibliotheks-Logger so einstellen, dass sie keine Geheimnisse ausgeben (geheimnisse.md 6 Punkt 2)."""
    from .plugins.fints import bibliothek_stilllegen
    bibliothek_stilllegen()
    zugriff = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _AbfrageSchwaerzen) for f in zugriff.filters):
        zugriff.addFilter(_AbfrageSchwaerzen())


def _rueckruf_html(ok: bool, meldung: str) -> str:
    """Antwortseite für GET /oauth2/rueckruf (mail.md 4.3) – ohne Codes, Tokens oder state."""
    titel = "Anmeldung erfolgreich" if ok else "Anmeldung fehlgeschlagen"
    return ("<!DOCTYPE html><html lang=\"de\"><head><meta charset=\"utf-8\"><title>Kontor – " + titel
            + "</title></head><body><h1>" + titel + "</h1><p>" + html.escape(meldung)
            + "</p><p><a href=\"/#einstellungen\">Zurück zu Kontor</a></p></body></html>")


def create_app(config: KontorConfig | None = None) -> fastapi.FastAPI:
    if config is None:
        config = KontorConfig.from_env()
    pfad = config.aktive_datenbank
    protokolle_absichern()
    db.schema_anlegen(pfad)  # vor der Rückkehr: Datei und Schema existieren
    anbieter.einrichten(config.anbieter_verzeichnis)  # D-230: zugeladene Anbieter-Beschreibungen
    pflege.altbestand_umwandeln(pfad, config.benutzer)  # D-219: Standardkategorien früherer Versionen werden Regeln
    kontonamen.altbestand_bereinigen(pfad)  # D-218: gleichnamige Konten früherer Versionen
    ausgleich.altbestand_aufraeumen(pfad)  # D-280: Ausgleichsbuchungen, die sich genau aufheben (einmalig)
    modus = "mock" if config.mock_modus else "echt"
    if config.anmeldung:
        anm.Anmeldedienst(config).einrichtung_vorbereiten()  # sicherheit.md 5 Weg 2
    elif not config.mock_modus:
        log.warning("Die Anmeldung ist abgeschaltet (KONTOR_ANMELDUNG): Kontor ist ohne Passwort erreichbar. "
                    "Für den Betrieb KONTOR_ANMELDUNG=1 setzen.")
    if config.sitzung_cookie_secure and not (config.oeffentliche_url or "").lower().startswith("https://"):
        # D-239: hinter einem HTTPS-Proxy sieht Kontor nur http; ohne die öffentliche Adresse scheitert die Herkunftsprüfung
        log.warning("KONTOR_SITZUNG_COOKIE_SECURE=1 ohne https-Adresse in KONTOR_OEFFENTLICHE_URL: Hinter einem "
                    "HTTPS-Proxy werden schreibende Anfragen dann mit 403 abgelehnt. Siehe HTTPS.md.")
    if (config.bank_pin_quelle == "systemd-creds" and config.credentials_verzeichnis is not None
            and not (config.credentials_verzeichnis / "kontor-bank-pin").is_file()):
        # D-241: typisch ein installiertes pin-eingabe.conf bei KONTOR_BANK_PIN_QUELLE=systemd-creds in kontor.env
        log.warning("KONTOR_BANK_PIN_QUELLE=systemd-creds, aber der Dienst hat keine Datei kontor-bank-pin erhalten: "
                    "Jeder Bankabruf scheitert mit „PIN fehlt“. Entweder /etc/kontor/kontor-bank-pin.cred anlegen "
                    "(und kein pin-eingabe.conf verwenden) oder für die Eingabe im Browser "
                    "KONTOR_BANK_PIN_QUELLE=eingabe in /etc/kontor/kontor.env setzen.")
    sync = SyncDienst(config)
    sync.neustart_aufraeumen()  # synchronisation.md 10
    sync.zustellung.vorbereiten()  # M6: neue Benachrichtigungen ausstehend oder „keine“ (benachrichtigungen.md 4.1)
    zustellung = sync.zustellung
    maildienst = sync.mail

    def neustart_frei() -> None:
        """D-365: 409, solange ein Bankabruf läuft, eine TAN aussteht oder eine Sicherung eingespielt wird."""
        with sync.ohne_lauf():
            pass

    updates = aktualisierung.UpdateDienst(config, frei=neustart_frei)  # D-107: Betriebszustand, nur im Arbeitsspeicher
    stundenlauf = sicherungspunkte.Stundenlauf(config, sync.jetzt, sync.geheimnisse)
    ablage = paperless.PaperlessDienst(config, sync.geheimnisse, sync.jetzt_text)   # D-357

    @contextlib.asynccontextmanager
    async def lebensdauer(_app):
        # Der Planer-Thread startet nur im ASGI-Lifespan, nie in create_app (synchronisation.md 9).
        sync.planer_starten()
        updates.starten()
        if config.planer_starten and config.sicherung_im_dienst:   # D-307: stündliche Sicherungspunkte
            stundenlauf.starten()
        if config.planer_starten:
            ablage.starten()
        try:
            yield
        finally:
            await run_in_threadpool(stundenlauf.beenden)
            await run_in_threadpool(ablage.beenden)
            await run_in_threadpool(updates.beenden)
            # betrieb.md 5.2: Planer anhalten, laufenden Lauf in der Frist beenden, WAL-Checkpoint
            await run_in_threadpool(sync.beenden)
            await run_in_threadpool(db.checkpoint, pfad)
            log.info("Kontor beendet (Datenbank %s geschlossen)", pfad.name)

    app = fastapi.FastAPI(title="Kontor", version=__version__, docs_url=None, redoc_url=None, openapi_url=None,
                          lifespan=lebensdauer)
    app.state.config = config
    app.state.sync = sync
    app.state.paperless = ablage
    app.state.updates = updates
    app.add_middleware(ModusHeader, modus=modus)
    def nach_sitzung(token: str) -> None:
        """D-344: Eine gültige Anmeldung entsperrt den Schutz der Geheimnisse nach einem Neustart selbst."""
        h = anm.token_hash(token)
        if sync.geheimnisse.sitzung_bekannt(h):
            return
        con = db.verbinde(pfad)
        try:
            sync.geheimnisse.sitzung_beachten(con, token, h)
        finally:
            con.close()

    def geraet_gesperrt(token: str, methode: str, pfad_: str) -> tuple[bool, int | None]:
        """D-345: Sperr-PIN des Geräts auswerten (True = 423)."""
        con = db.verbinde(pfad)
        try:
            return geraetesperre.anfrage(con, anm.token_hash(token), methode, pfad_)
        finally:
            con.close()

    app.add_middleware(Schutz, config=config, modus=modus, nach_sitzung=nach_sitzung, geraet_gesperrt=geraet_gesperrt)

    def sitzung_mitgeben(con, token: str | None) -> None:
        """D-344: Nach dem Entsperren (Login, Dialog, Einschalten) bekommt die eigene Sitzung den Schlüssel sofort."""
        if token:
            sync.geheimnisse.sitzung_beachten(con, token, anm.token_hash(token))

    def eigene_sitzung(request: Request) -> str | None:
        return request.scope.get("state", {}).get("kontor_sitzung")  # M7: äußerste Hülle (sicherheit.md 3, 4.6, 6, 8, 10)
    anmeldedienst = anm.Anmeldedienst(config)
    app.state.anmeldung = anmeldedienst

    @app.exception_handler(StarletteHTTPException)
    async def http_fehler(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            return fehler_antwort(404, "nicht_gefunden", "Der angeforderte Pfad existiert nicht.")
        if exc.status_code == 405:
            return fehler_antwort(405, "methode_nicht_erlaubt", "Diese Methode ist für den Pfad nicht erlaubt.")
        return fehler_antwort(exc.status_code, "validierung" if exc.status_code < 500 else "interner_fehler",
                              str(exc.detail) or "Fehler.")

    @app.exception_handler(RequestValidationError)
    async def validierungs_fehler(request: Request, exc: RequestValidationError):
        details = [fehler_eintrag(list(e.get("loc", [])), str(e.get("msg", ""))) for e in exc.errors()]
        return fehler_antwort(422, "validierung", "Die Anfrage ist ungültig.", details or None)

    def mit_db(funktion: Callable, schreibend: bool = False):
        def ausfuehren(*args):
            con = db.verbinde(pfad)
            try:
                if schreibend:
                    with db.transaktion(con):
                        return funktion(con, *args)
                return funktion(con, *args)
            finally:
                con.close()
        return ausfuehren

    def endpunkt(methode: str, pfad_vorlage: str, status: int = 200):
        def deko(f):
            @functools.wraps(f)
            async def wrapper(request: Request):
                privat = request.scope.get("state", {}).get("kontor_datenschutz")
                try:
                    if privat is not None:   # D-367: nur Freigegebenes, geschwärzt
                        await datenschutz_vorher(request, methode, pfad_vorlage, privat)
                    ergebnis = await f(request)
                    if privat is not None and not isinstance(ergebnis, Response):
                        ergebnis = await lesen(datenschutz.nachher, methode, pfad_vorlage, ergebnis)
                except ApiFehler as e:
                    if privat is not None:
                        return fehler_antwort(e.status, e.code, datenschutz.text_schwaerzen(e.meldung),
                                              datenschutz.text_schwaerzen(e.details))
                    return fehler_antwort(e.status, e.code, e.meldung, e.details)
                except Exception:
                    log.exception("Interner Fehler bei %s %s", request.method, request.url.path)
                    return fehler_antwort(500, "interner_fehler", "Interner Fehler.")
                finally:
                    await neue_zustellen()
                if isinstance(ergebnis, Response):
                    return ergebnis
                if status == 204:
                    return Response(status_code=204)
                return JSONResponse(ergebnis, status_code=status)
            # D-342: einfache Starlette-Route statt ``add_api_route``. Die Endpunkte nehmen nur den Request und liefern
            # selbst eine Response; FastAPIs Aufbereitung je Route (Abhängigkeiten, Signaturen) kostete beim Anlegen
            # jeder App rund 0,06 s. ``methods`` ohne das automatische HEAD, wie bisher.
            route = Route(pfad_vorlage, wrapper, methods=[methode])
            route.methods = {methode}
            app.router.routes.append(route)
            return wrapper
        return deko

    async def datenschutz_vorher(request: Request, methode: str, vorlage: str, seit: int) -> None:
        koerper_: Any = {}
        if methode != "GET" and (methode, vorlage) in datenschutz.FREIGABEN:
            try:
                koerper_ = json.loads(await request.body() or b"{}")
            except ValueError:   # der Endpunkt meldet den Formfehler
                koerper_ = {}
        a = datenschutz.Anfrage(request.path_params, request.query_params,
                                koerper_ if isinstance(koerper_, dict) else {}, seit)
        await lesen(datenschutz.vorher, methode, vorlage, a)

    async def neue_zustellen():
        """benachrichtigungen.md 4.3 Schritt 1: erster Versuch noch in derselben Anfrage, vor der Antwort."""
        if zustellung.plugin is not None:
            try:
                await run_in_threadpool(zustellung.neue)
            except Exception:  # noqa: BLE001 - die Zustellung ändert nie die auslösende Operation
                log.exception("Fehler bei der Zustellung")

    async def lesen(f: Callable, *args):
        return await run_in_threadpool(mit_db(f), *args)

    async def schreiben(f: Callable, *args):
        return await run_in_threadpool(mit_db(f, schreibend=True), *args)

    def _protokolliert(aktion: str, f: Callable, quelle: str):
        def ausfuehren(*args):
            con = db.verbinde(pfad)
            try:
                if quelle not in ("manuell", "import") or not lernerklaerung.regeln_automatisch(
                        con, config.regeln_automatisch):
                    return protokoll.ausfuehren(con, quelle, aktion, sync.jetzt_text(), f, *args)
                gemerkt: list = []
                erg = protokoll.ausfuehren(con, quelle, aktion, sync.jetzt_text(), f, *args, merken=gemerkt)
                lernregeln_nachziehen(con, gemerkt)
                return erg
            finally:
                con.close()
        return ausfuehren

    def lernregeln_nachziehen(con, eintraege: list[dict]) -> None:
        """D-179: nach einer Änderung an Buchungen fällige automatische Regeln als eigene Änderung anlegen."""
        empfaenger = lernregeln.betroffene_empfaenger(eintraege)
        if not empfaenger:
            return
        with protokoll.protokolliert(con, "lernmodell", lernregeln.AKTION, sync.jetzt_text()) as k:
            neu = lernregeln.anlegen(con, empfaenger, sync.heute())
            if neu:
                k.beschreibung = lernregeln.beschreibung(con, neu)

    async def aendern(aktion: str, f: Callable, *args, quelle: str = "manuell"):
        """Schreibende Operation auf dem Buchbestand: eine Transaktion, eine Änderung im Protokoll."""
        return await run_in_threadpool(_protokolliert(aktion, f, quelle), *args)

    def mit_uhr(f: Callable):
        def g(con, *args):
            return f(con, *args, sync.jetzt_text())
        return g

    async def koerper(request: Request, schema: dict) -> dict:
        return pruefe_koerper(await request.body(), schema)

    def pid(request: Request, name: str) -> int:
        return request.path_params[name]

    # ------------------------------------------------------------ Status
    @endpunkt("GET", "/api/status")
    async def status(request: Request):
        return {
            "version": __version__,
            "modus": modus,
            "mock": config.mock_modus,
            "hinweis": MOCK_HINWEIS if config.mock_modus else None,
            "mock_szenario": config.mock_szenario if config.mock_modus else None,
            "plugins": {"bank": {"name": config.bank_plugin, "mock": config.bank_plugin == "mock"},
                        "mail": {"name": config.mail_plugin, "mock": config.mail_plugin == "mock"}},
        }

    @endpunkt("GET", "/api/bestand/stand")
    async def bestand_stand(request: Request):
        """D-284: Kennung der jüngsten Änderung am Buchbestand. Die Oberfläche fragt sie regelmäßig ab und lädt
        offene Ansichten neu, wenn sie sich ohne eigenes Zutun ändert (Planer, Mail-Abruf, anderes Gerät)."""
        return await lesen(lambda con: {"stand": con.execute("SELECT COALESCE(MAX(id), 0) FROM aenderung").fetchone()[0]})

    @endpunkt("GET", "/api/version")
    async def version(request: Request):
        """About-Fenster (D-105): Version, Build, Laufzeit und Schemaversionen."""
        return {**versionsinfo.info(), "modus": modus, "datenbank": str(pathlib.Path(pfad).resolve()),
                "datenbank_schema": db.SCHEMA_VERSION, "sicherung_schema": sicherung.SCHEMAVERSION}

    @endpunkt("GET", "/api/benutzer")
    async def benutzer(request: Request):
        """D-324: Personen des Haushalts aus ``KONTOR_BENUTZER`` in der angegebenen Reihenfolge (leer = keine)."""
        return {"benutzer": list(config.benutzer)}

    @endpunkt("GET", "/api/konfiguration")
    async def konfiguration(request: Request):
        """D-235: Konfiguration dieser Instanz zum Nachsehen (später nur im Entwicklermodus). ``umgebung``: die
        gesetzten ``KONTOR_…``-Variablen des Prozesses, wie sie in der Umgebungsdatei stehen; ``wirksam``: jede
        Einstellung mit ihrem geltenden Wert und der Vorgabe. Werte, deren Name nach einem Geheimnis klingt,
        werden nie ausgegeben."""
        return config_anzeige.anzeige(config, os.environ)

    # ------------------------------------------------------------ Aktualisierung (D-107)
    @endpunkt("GET", "/api/update")
    async def update_status(request: Request):
        return updates.status()

    @endpunkt("POST", "/api/update/pruefen")
    async def update_pruefen(request: Request):
        roh = await request.body()
        if roh.strip():
            pruefe_koerper(roh, {})  # leerer Körper oder {} (unbekannte Felder → 422)
        return await run_in_threadpool(updates.pruefen)

    @endpunkt("POST", "/api/update/installieren", 202)
    async def update_installieren(request: Request):
        d = await koerper(request, UPDATE_INSTALLIEREN)
        return await run_in_threadpool(updates.installieren, d["version"])

    # ------------------------------------------------------------ Konten
    @endpunkt("GET", "/api/konten")
    async def konten_liste(request: Request):
        q = Query(request.query_params)
        arten = q.auswahlen("art", KONTOARTEN)
        geschlossen = q.wahrheitswert("geschlossen")
        q.pruefen()
        return await lesen(buch.konten_liste, arten, geschlossen)

    @endpunkt("POST", "/api/konten", 201)
    async def konto_anlegen(request: Request):
        d = await koerper(request, KONTO_NEU)
        return await aendern("konto_anlegen", buch.konto_anlegen, d)

    @endpunkt("GET", "/api/konten/{konto_id:int}")
    async def konto_lesen(request: Request):
        return await lesen(buch.konto_lesen, pid(request, "konto_id"))

    @endpunkt("PATCH", "/api/konten/{konto_id:int}")
    async def konto_aendern(request: Request):
        d = await koerper(request, KONTO_AENDERUNG)
        return await aendern("konto_aendern", buch.konto_aendern, pid(request, "konto_id"), d)

    @endpunkt("DELETE", "/api/konten/{konto_id:int}", 204)
    async def konto_loeschen(request: Request):
        return await aendern("konto_loeschen", buch.konto_loeschen, pid(request, "konto_id"))

    @endpunkt("GET", "/api/kategorien")
    async def kategorien(request: Request):
        return await lesen(buch.konten_liste, ["aufwand", "ertrag"], None)

    @endpunkt("GET", "/api/kategorien/uebersicht")
    async def kategorien_uebersicht(request: Request):
        """Feature kategorien-uebersicht (D-311): Beträge je Kategorie für die Kategorienseite, nur lesend."""
        q = Query(request.query_params)
        zeitraum = q.auswahl("zeitraum", kategorienuebersicht.ZEITRAEUME) or kategorienuebersicht.VORGABE
        for unbekannt in sorted(set(request.query_params.keys()) - {"zeitraum"}):
            q.fehler_melden(unbekannt, "Unbekannter Parameter.")
        q.pruefen()
        return await lesen(kategorienuebersicht.uebersicht, zeitraum, sync.heute().isoformat())

    @endpunkt("GET", "/api/kontenuebersicht")
    async def kontenuebersicht(request: Request):
        q = Query(request.query_params)
        stichtag = q.datum("stichtag")
        q.pruefen()
        return await lesen(buch.kontenuebersicht, stichtag)

    # --------------------------------------------------------- Buchungen
    def buchungsfilter(request: Request, seiten: bool = True) -> dict:
        """Filter- und Sortierparameter von GET /api/buchungen (auch für den Export, berichte.md 4)."""
        q = Query(request.query_params)
        f: dict[str, Any] = {
            "konto_id": q.ganzzahl("konto_id"),
            "unterkonten": q.wahrheitswert("unterkonten") or False,  # M11, datenmodell.md 16.1
            "von": q.datum("von"),
            "bis": q.datum("bis"),
            "betrag_min": q.ganzzahl("betrag_min"),
            "betrag_max": q.ganzzahl("betrag_max"),
            "kategorie_id": q.ganzzahl("kategorie_id"),
            "unterkategorien": q.wahrheitswert("unterkategorien") or False,
            "tag_id": q.ganzzahlen("tag_id"),
            "empfaenger_id": q.ganzzahl("empfaenger_id"),
            "ohne_empfaenger": q.wahrheitswert("ohne_empfaenger") or False,
            "verwendungszweck": q.text("verwendungszweck", 1),
            "zweck_gleich": q.text("zweck_gleich", 1),
            "zweck_aehnlich": q.text("zweck_aehnlich", 1),
            "zweck_leer": q.wahrheitswert("zweck_leer") or False,
            "empfaenger_aehnlich": q.text("empfaenger_aehnlich", 1),
            "suche": q.text("suche", 1),
            "status": q.auswahlen("status", STATUS),
            "vorschlag": q.wahrheitswert("vorschlag"),
            "abgestimmt": q.wahrheitswert("abgestimmt"),
            "sortierung": q.auswahl("sortierung", buch.SORTIERUNGEN) or "datum",
            "verdacht": q.auswahl("verdacht", ("ja", "nein")) == "ja",   # M27 1.1 (D-171)
            "filter": q.text("filter", 1),                                # D-185: Ausdrucksfilter
        }
        stichtag = q.datum("stichtag")
        f["heute"] = dt.date.fromisoformat(stichtag) if stichtag else sync.heute()
        if seiten:
            f["seite"] = q.ganzzahl("seite", minimum=1)
            f["ketten"] = q.auswahl("ketten", ("ja", "nein")) == "ja"     # D-377: Ketten stehen beieinander
            f["position_id"] = q.ganzzahl("position_id", minimum=1)   # D-271: Stelle einer Buchung in der Liste
            f["pro_seite"] = q.ganzzahl("pro_seite", minimum=1, maximum=500)
        if f["von"] and f["bis"] and f["von"] > f["bis"]:
            q.fehler_melden("von", "von darf nicht nach bis liegen.")
        if f["betrag_min"] is not None and f["betrag_max"] is not None and f["betrag_min"] > f["betrag_max"]:
            q.fehler_melden("betrag_min", "betrag_min darf nicht größer als betrag_max sein.")
        q.pruefen()
        if seiten:
            f["seite"] = f["seite"] or 1
            f["pro_seite"] = f["pro_seite"] or 50
        return f

    @endpunkt("GET", "/api/buchungen")
    async def buchungen_liste(request: Request):
        return await lesen(buch.buchungsliste, buchungsfilter(request))

    @endpunkt("POST", "/api/buchungen", 201)
    async def buchung_anlegen(request: Request):
        d = await koerper(request, BUCHUNG_NEU)
        return await aendern("buchung_anlegen", buch.buchung_anlegen, d)

    @endpunkt("POST", "/api/buchungen/mehrfach/kategorie")
    async def mehrfach_kategorie(request: Request):
        d = await koerper(request, MEHRFACH_KATEGORIE)
        return await aendern("mehrfach_kategorie", umbuchung.mehrfach, d["buchung_ids"], d["kategorie_id"],
                             config.umbuchung_fenster_tage, d.get("konto_id"))

    @endpunkt("POST", "/api/buchungen/mehrfach/tags")
    async def mehrfach_tags(request: Request):
        d = await koerper(request, MEHRFACH_TAGS)
        return await aendern("mehrfach_tags", buch.mehrfach_tags, d["buchung_ids"], d.get("hinzufuegen") or [],
                               d.get("entfernen") or [])

    # ------------------------------------------------------------ Ketten (D-377)
    @endpunkt("POST", "/api/buchungen/mehrfach/verketten")
    async def kette_bilden(request: Request):
        d = await koerper(request, VERKETTEN)
        return await aendern("kette_bilden", ketten.verketten, d["buchung_ids"])

    @endpunkt("POST", "/api/buchungen/mehrfach/kette-loesen")
    async def kette_loesen(request: Request):
        d = await koerper(request, MEHRFACH_LOESCHEN)
        return await aendern("kette_loesen", ketten.loesen, d["buchung_ids"])

    # ------------------------------------------------------------ Kommentare (D-354)
    @endpunkt("POST", "/api/buchungen/{buchung_id:int}/kommentare", 201)
    async def kommentar_anlegen(request: Request):
        d = await koerper(request, KOMMENTAR_NEU)
        person = kommentare.person_pruefen(config.benutzer, d.get("person"))
        return await aendern("kommentar_anlegen", mit_uhr(
            lambda con, z: kommentare.anlegen(con, pid(request, "buchung_id"), d["text"], person, z)))

    @endpunkt("POST", "/api/buchungen/mehrfach/kommentar", 201)
    async def mehrfach_kommentar(request: Request):
        d = await koerper(request, MEHRFACH_KOMMENTAR)
        person = kommentare.person_pruefen(config.benutzer, d.get("person"))
        return await aendern("mehrfach_kommentar", mit_uhr(
            lambda con, z: kommentare.mehrfach(con, d["buchung_ids"], d["text"], person, z)))

    @endpunkt("PATCH", "/api/kommentare/{kommentar_id:int}")
    async def kommentar_aendern(request: Request):
        d = await koerper(request, KOMMENTAR_AENDERUNG)
        return await aendern("kommentar_aendern", mit_uhr(
            lambda con, z: kommentare.aendern(con, pid(request, "kommentar_id"), d["text"], z)))

    @endpunkt("DELETE", "/api/kommentare/{kommentar_id:int}", 204)
    async def kommentar_loeschen(request: Request):
        return await aendern("kommentar_loeschen", kommentare.loeschen, pid(request, "kommentar_id"))

    @endpunkt("POST", "/api/buchungen/mehrfach/aendern")
    async def mehrfach_aendern(request: Request):
        d = await koerper(request, MEHRFACH_AENDERUNG)
        if not any(f in d for f in ("status", "datum", "empfaenger_id", "verwendungszweck")):
            raise Validierungsfehler([fehler_eintrag(
                ["body"], "Mindestens eines der Felder status, datum, empfaenger_id, verwendungszweck.")])
        return await aendern("mehrfach_aendern", buch.mehrfach_aendern, d)

    @endpunkt("POST", "/api/buchungen/mehrfach/loeschen")
    async def mehrfach_loeschen(request: Request):
        d = await koerper(request, MEHRFACH_LOESCHEN)
        return await aendern("mehrfach_loeschen", buch.mehrfach_loeschen, d["buchung_ids"])

    @endpunkt("POST", "/api/buchungen/mehrfach/splits")
    async def mehrfach_splits(request: Request):
        d = await koerper(request, MEHRFACH_SPLITS)
        return await aendern("mehrfach_splits", buch.mehrfach_splits, d["buchung_ids"], d["teile"], d["konto_id"],
                             d.get("unterkonten", False))

    @endpunkt("POST", "/api/buchungen/mehrfach/vorzeichen")
    async def mehrfach_vorzeichen(request: Request):
        d = await koerper(request, MEHRFACH_VORZEICHEN)
        return await aendern("mehrfach_vorzeichen", buch.mehrfach_vorzeichen, d["buchung_ids"])

    @endpunkt("POST", "/api/buchungen/mehrfach/verschieben")
    async def mehrfach_verschieben(request: Request):
        d = await koerper(request, MEHRFACH_VERSCHIEBEN)
        if ("buchung_ids" in d) == ("gruppe" in d):
            raise Validierungsfehler([fehler_eintrag(["body"], "Genau eines der Felder buchung_ids oder gruppe.")])
        if d["von_konto_id"] == d["nach_konto_id"]:
            raise Validierungsfehler([fehler_eintrag(["body", "nach_konto_id"], "Muss vom Quellkonto abweichen.")])
        return await aendern("mehrfach_verschieben", verschieben.verschieben, d)

    @endpunkt("GET", "/api/konten/{konto_id:int}/herkunft")
    async def konto_herkunft(request: Request):
        return await lesen(verschieben.herkunft, pid(request, "konto_id"))

    @endpunkt("GET", "/api/buchungen/{buchung_id:int}")
    async def buchung_lesen(request: Request):
        q = Query(request.query_params)
        mit_verdacht = q.auswahl("verdacht", ("ja", "nein")) == "ja"   # M27 1.1 (D-171)
        q.pruefen()
        return await lesen(buch.buchung_lesen, pid(request, "buchung_id"), mit_verdacht)

    @endpunkt("PATCH", "/api/buchungen/{buchung_id:int}")
    async def buchung_aendern(request: Request):
        d = await koerper(request, BUCHUNG_AENDERUNG)
        return await aendern("buchung_aendern", buch.buchung_aendern, pid(request, "buchung_id"), d)

    @endpunkt("DELETE", "/api/buchungen/{buchung_id:int}", 204)
    async def buchung_loeschen(request: Request):
        return await aendern("buchung_loeschen", buch.buchung_loeschen, pid(request, "buchung_id"))

    @endpunkt("PUT", "/api/buchungen/{buchung_id:int}/splits")
    async def splits_ersetzen(request: Request):
        d = await koerper(request, SPLITS_ERSETZEN)
        return await aendern("splits_ersetzen", buch.splits_ersetzen, pid(request, "buchung_id"), d["splits"])

    @endpunkt("PUT", "/api/buchungen/{buchung_id:int}/kategorie")
    async def kategorie_setzen(request: Request):
        d = await koerper(request, KATEGORIE)
        return await aendern("kategorie_setzen", umbuchung.zuordnen, pid(request, "buchung_id"), d["kategorie_id"],
                             config.umbuchung_fenster_tage, d.get("gegenbuchung_id", umbuchung.AUTOMATISCH),
                             d.get("konto_id"))

    @endpunkt("GET", "/api/buchungen/{buchung_id:int}/gegenbuchungen")
    async def gegenbuchungen(request: Request):
        """D-242: Buchungen des Zielkontos, die beim Umbuchen als Gegenseite zusammengeführt würden."""
        p = Query(request.query_params)
        ziel = p.ganzzahl("konto_id", 1)
        sicht = p.ganzzahl("sicht_konto_id", 1)
        p.pruefen()
        if ziel is None:
            raise Validierungsfehler([fehler_eintrag(["query", "konto_id"], "Pflichtangabe.")])
        return await lesen(umbuchung.gegenbuchungen, pid(request, "buchung_id"), ziel,
                           config.umbuchung_fenster_tage, sicht)

    # ------------------------------------------------- Vorschläge (M2)
    @endpunkt("POST", "/api/buchungen/{buchung_id:int}/vorschlag")
    async def vorschlag_entscheiden(request: Request):
        d = await koerper(request, VORSCHLAG_AKTION)
        return await aendern("vorschlag_entscheiden", regeln.vorschlag_entscheiden, pid(request, "buchung_id"), d["aktion"])

    @endpunkt("POST", "/api/buchungen/mehrfach/vorschlag")
    async def mehrfach_vorschlag(request: Request):
        d = await koerper(request, MEHRFACH_VORSCHLAG)
        return await aendern("mehrfach_vorschlag", regeln.mehrfach_vorschlag, d["buchung_ids"], d["aktion"])

    # ------------------------------------------------------ Regeln (M2)
    @endpunkt("GET", "/api/regeln")
    async def regeln_liste(request: Request):
        return await lesen(regeln.regeln_liste)

    @endpunkt("POST", "/api/regeln", 201)
    async def regel_anlegen(request: Request):
        d = regeln.regel_koerper(await request.body(), neu=True)
        return await aendern("regel_anlegen", regeln.regel_anlegen, d)

    @endpunkt("POST", "/api/regeln/anwenden")
    async def regeln_anwenden(request: Request):
        roh = await request.body()
        d = pruefe_koerper(roh if roh.strip() else b"{}", REGELN_ANWENDEN)
        return await aendern("regeln_anwenden", regeln.anwenden, d.get("buchung_ids"), d.get("regel_ids"),
                             d.get("nur_unkategorisiert", True), d.get("trocken", False), quelle="regeln")

    # --------------------------------------------- Kontor-Ausdrücke (D-185)
    def _bezugstag(d: dict) -> dt.date:
        return dt.date.fromisoformat(d["stichtag"]) if d.get("stichtag") else sync.heute()

    @endpunkt("GET", "/api/ausdruck/sprache")
    async def ausdruck_sprache(request: Request):
        q = Query(request.query_params)
        kontext = q.auswahl("kontext", (*ausdruck.KONTEXTE, "dokument")) or "filter"
        q.pruefen()
        if kontext == "dokument":   # D-380
            return belegregeln.sprache()
        return ausdruck.sprache(kontext)

    @endpunkt("POST", "/api/ausdruck/pruefen")
    async def ausdruck_pruefen(request: Request):
        d = await koerper(request, AUSDRUCK_PRUEFEN)
        if d.get("kontext") == "dokument":   # D-380
            return belegregeln.ausdruck_pruefen(d["ausdruck"])
        return await lesen(ausdruck.pruefen, d["ausdruck"], d.get("kontext") or "filter", _bezugstag(d),
                           bool(d.get("festschreiben")))

    @endpunkt("POST", "/api/ausdruck/als-regel")
    async def ausdruck_als_regel(request: Request):
        d = await koerper(request, AUSDRUCK_ALS_REGEL)
        return await lesen(ausdruck.als_regel, d["ausdruck"], d.get("freitext_feld") or "empfänger")

    @endpunkt("POST", "/api/regeln/reihenfolge")
    async def regeln_reihenfolge(request: Request):
        d = await koerper(request, REGELN_REIHENFOLGE)
        return await aendern("regeln_reihenfolge", regeln.reihenfolge_setzen, d["regel_ids"])

    @endpunkt("POST", "/api/regeln/test")
    async def regeln_test(request: Request):
        d = await koerper(request, REGEL_TEST)
        if (d.get("seite") is not None and d["seite"] < 1) or (d.get("pro_seite") is not None and not 1 <= d["pro_seite"] <= 500):
            raise ApiFehler(422, "validierung", "seite ≥ 1, pro_seite 1–500.")
        return await lesen(regeln.testen, d, _bezugstag(d))

    @endpunkt("POST", "/api/regeln/erklaeren")
    async def regeln_erklaeren(request: Request):
        d = await koerper(request, REGEL_ERKLAEREN)
        return await lesen(regeln.erklaeren, d, _bezugstag(d))

    @endpunkt("POST", "/api/regeln/{regel_id:int}/anwenden")
    async def regel_einzeln_anwenden(request: Request):
        roh = await request.body()
        d = pruefe_koerper(roh if roh.strip() else b"{}", REGEL_ANWENDEN_EINZELN)
        return await aendern("regeln_anwenden", regeln.regel_anwenden, pid(request, "regel_id"), d, _bezugstag(d),
                             quelle="regeln")

    @endpunkt("GET", "/api/regeln/pruefung")
    async def regeln_pruefung(request: Request):
        """D-308: aktive automatische Regeln, deren Anlagebedingungen nicht mehr gelten (nur lesend)."""
        return await lesen(lernregeln.pruefen, sync.heute())

    @endpunkt("GET", "/api/regeln/{regel_id:int}")
    async def regel_lesen(request: Request):
        return await lesen(regeln.regel_lesen, pid(request, "regel_id"))

    @endpunkt("PATCH", "/api/regeln/{regel_id:int}")
    async def regel_aendern(request: Request):
        d = regeln.regel_koerper(await request.body(), neu=False)
        return await aendern("regel_aendern", regeln.regel_aendern, pid(request, "regel_id"), d)

    @endpunkt("POST", "/api/regeln/{regel_id:int}/uebernehmen")
    async def regel_uebernehmen(request: Request):
        """D-295: automatisch angelegte Regel als eigene übernehmen (Beschreibung mit dem Namen der Regel)."""
        def tun(rid: int) -> dict:
            con = db.verbinde(pfad)
            try:
                with protokoll.protokolliert(con, "manuell", "regel_uebernehmen", sync.jetzt_text()) as k:
                    r = regeln.uebernehmen(con, rid)
                    k.beschreibung = f"Regel „{r['name']}“ als eigene übernommen"
                return r
            finally:
                con.close()
        return await run_in_threadpool(tun, pid(request, "regel_id"))

    @endpunkt("DELETE", "/api/regeln/{regel_id:int}", 204)
    async def regel_loeschen(request: Request):
        return await aendern("regel_loeschen", regeln.regel_loeschen, pid(request, "regel_id"))

    # ------------------------------------------------- Synchronisation (M2)
    async def mit_ablauf(f: Callable, *args):
        """Prüft vor jedem Zugriff auf /api/sync… und /api/tan-anforderungen… die TAN-Abläufe (7.4)."""
        def ausfuehren():
            sync.ablauf_pruefen()
            con = db.verbinde(pfad)
            try:
                return f(con, *args)
            finally:
                con.close()
        return await run_in_threadpool(ausfuehren)

    @endpunkt("POST", "/api/sync")
    async def sync_starten(request: Request):
        roh = await request.body()
        d = pruefe_koerper(roh if roh.strip() else b"{}", SYNC_ANFRAGE)
        if d.get("von") and d.get("bis") and d["von"] > d["bis"]:
            raise Validierungsfehler([fehler_eintrag(["body", "von"], "von darf nicht nach bis liegen.")])

        def ausfuehren():
            sync.ablauf_pruefen()
            return sync.starten("manuell", d.get("von"), d.get("bis"))
        return await run_in_threadpool(ausfuehren)

    @endpunkt("GET", "/api/sync/status")
    async def sync_status(request: Request):
        return await mit_ablauf(sync.status)

    @endpunkt("GET", "/api/sync/laeufe")
    async def sync_laeufe(request: Request):
        return await mit_ablauf(sync.laeufe)

    @endpunkt("GET", "/api/sync/laeufe/{lauf_id:int}")
    async def sync_lauf(request: Request):
        return await mit_ablauf(sync.lauf_lesen, pid(request, "lauf_id"))

    @endpunkt("GET", "/api/sync/konten")
    async def sync_konten(request: Request):
        return await mit_ablauf(sync.konten_zustand)

    @endpunkt("POST", "/api/sync/konten/{iban}/entscheidung")
    async def sync_konto_entscheidung(request: Request):
        d = await koerper(request, SYNC_ENTSCHEIDUNG)  # 422 vor 404 vor 409 (synchronisation.md 16.3)
        iban = request.path_params["iban"]
        return await run_in_threadpool(sync.entscheidung, iban, d)

    @endpunkt("PUT", "/api/sync/pin", 204)
    async def pin_setzen(request: Request):
        sync.pin_eingabe_pruefen()  # M6: 409 pin_quelle_systemd, ohne den Körper auszuwerten
        d = await koerper(request, PIN_EINGABE)  # Fehlermeldungen enthalten den Wert nie
        sync.pin_setzen(d["pin"])

    @endpunkt("DELETE", "/api/sync/pin", 204)
    async def pin_verwerfen(request: Request):
        sync.pin_verwerfen()

    # D-199: Bankzugang (FinTS) aus der Oberfläche; die PIN gehört nie dazu
    @endpunkt("GET", "/api/bank/zugang")
    async def bankzugang_lesen(request: Request):
        return await lesen(bankzugang.lesen, config)

    @endpunkt("PUT", "/api/bank/zugang")
    async def bankzugang_setzen(request: Request):
        d = await koerper(request, BANKZUGANG)
        return await run_in_threadpool(bankzugang.zugang_setzen, sync, d)

    @endpunkt("POST", "/api/bank/zugang/tan-verfahren")
    async def bankzugang_tan_verfahren(request: Request):
        return await run_in_threadpool(bankzugang.tan_verfahren, sync)

    @endpunkt("POST", "/api/bank/zugang/konten/abrufen")
    async def bankzugang_konten_abrufen(request: Request):
        roh = await request.body()
        d = pruefe_koerper(roh if roh.strip() else b"{}", BANKZUGANG_ABRUF)
        if ("vorgang" in d) != ("tan" in d):
            raise Validierungsfehler([fehler_eintrag(["body"], "vorgang und tan gehören zusammen.")])
        return await run_in_threadpool(bankzugang.konten_abrufen, sync, d.get("vorgang"), d.get("tan"))

    @endpunkt("GET", "/api/bank/zugang/diagnose")
    async def bankzugang_diagnose_lesen(request: Request):
        return bankzugang.diagnose_lesen(sync)

    @endpunkt("PUT", "/api/bank/zugang/diagnose")
    async def bankzugang_diagnose_setzen(request: Request):
        d = await koerper(request, {"aktiv": S("bool", pflicht=True)})
        return await run_in_threadpool(bankzugang.diagnose_setzen, sync, d["aktiv"])

    @endpunkt("PUT", "/api/bank/zugang/konten")
    async def bankzugang_konten_waehlen(request: Request):
        d = await koerper(request, BANKZUGANG_KONTEN)
        return await run_in_threadpool(bankzugang.zugang_konten_waehlen, sync, d["ibans"])

    @endpunkt("GET", "/api/tan-anforderungen")
    async def tan_liste(request: Request):
        return await mit_ablauf(sync.tans)

    @endpunkt("GET", "/api/tan-anforderungen/{tan_id:int}")
    async def tan_lesen(request: Request):
        return await mit_ablauf(sync.tan_lesen, pid(request, "tan_id"))

    @endpunkt("GET", "/api/tan-anforderungen/{tan_id:int}/bild")
    async def tan_bild(request: Request):
        bild, typ = await mit_ablauf(sync.tan_bild, pid(request, "tan_id"))
        return Response(bild, media_type=typ, headers={"Cache-Control": "no-store"})

    @endpunkt("POST", "/api/tan-anforderungen/{tan_id:int}/antwort")
    async def tan_antworten(request: Request):
        tid = pid(request, "tan_id")
        await mit_ablauf(sync.tan_lesen, tid)  # 404 vor 422
        d = await koerper(request, TAN_EINGABE)
        return await run_in_threadpool(sync.tan_antworten, tid, d["tan"])

    @endpunkt("POST", "/api/tan-anforderungen/{tan_id:int}/abbrechen")
    async def tan_abbrechen(request: Request):
        return await run_in_threadpool(sync.tan_abbrechen, pid(request, "tan_id"))

    @endpunkt("GET", "/api/benachrichtigungen")
    async def benachrichtigungen(request: Request):
        q = Query(request.query_params)
        gelesen = q.wahrheitswert("gelesen")
        q.pruefen()
        return await lesen(buch.benachrichtigungen_liste, gelesen)

    @endpunkt("POST", "/api/benachrichtigungen/{benachrichtigung_id:int}/gelesen")
    async def benachrichtigung_gelesen(request: Request):
        return await schreiben(buch.benachrichtigung_gelesen, pid(request, "benachrichtigung_id"))

    # ------------------------------------- M6: Zustellung der Benachrichtigungen
    @endpunkt("GET", "/api/benachrichtigungen/zustellung")
    async def zustellung_status(request: Request):
        return await lesen(zustellung.status)

    @endpunkt("POST", "/api/benachrichtigungen/zustellen")
    async def zustellen(request: Request):
        return await run_in_threadpool(zustellung.alle)

    @endpunkt("POST", "/api/benachrichtigungen/test")
    async def test_benachrichtigung(request: Request):
        # benachrichtigungen.md 8 (E-138, vormals D-076/W-005): ohne Körper, keine Spuren in Liste und Protokoll.
        return await run_in_threadpool(zustellung.testnachricht)

    @endpunkt("GET", "/api/mock/zustellungen")
    async def mock_zustellungen(request: Request):
        if not config.mock_modus:
            raise ApiFehler(409, "nur_mock_modus", "Die Liste der Mock-Zustellungen gibt es nur im Mock-Modus.")
        return zustellung.mock_gesendet()

    # ------------------------------------------------ M6: Geheimnisspeicher
    def geheimnis_name(request: Request) -> str:
        name = request.path_params["name"]
        if name not in REST_NAMEN:
            raise buch.nicht_gefunden("Das Geheimnis")
        return name

    @endpunkt("GET", "/api/geheimnisse")
    async def geheimnisse_liste(request: Request):
        return await lesen(sync.geheimnisse.uebersicht)

    @endpunkt("PUT", "/api/geheimnisse/{name}", 204)
    async def geheimnis_setzen(request: Request):
        name = geheimnis_name(request)
        d = await koerper(request, GEHEIMNIS_EINGABE)  # Fehlermeldungen enthalten den Wert nie
        await schreiben(lambda con: sync.geheimnisse.setzen(con, name, d["wert"]))

    @endpunkt("DELETE", "/api/geheimnisse/{name}", 204)
    async def geheimnis_loeschen(request: Request):
        name = geheimnis_name(request)
        await schreiben(lambda con: sync.geheimnisse.loeschen(con, name))

    # ----------------------------------- D-129: Schutz der Geheimnisse mit dem Login-Passwort
    def _haushaltspasswort(request: Request, passwort: str) -> None:
        """Prüft das Login-Passwort mit der Bremse der Anmeldung (sicherheit.md); 403 bei falschem Passwort."""
        def ausfuehren(con):
            jetzt = time.time()
            if not anmeldedienst.eingerichtet(con):
                raise ApiFehler(409, "nicht_eingerichtet", "Für den Schutz der Geheimnisse muss zuerst ein "
                                "Login-Passwort gesetzt sein (Einrichtung oder „passwort-setzen“).")
            _gesperrt(con, jetzt)
            ok = anm.passwort_pruefen(passwort, anmeldedienst.passwort_hash_lesen(con) or "")
            with db.transaktion(con):
                if not ok:
                    anmeldedienst.fehlversuch(con, jetzt, _client(request))
                else:
                    anmeldedienst.erfolg(con)
            return ok
        return ausfuehren

    async def _mit_passwort(request: Request, nach):
        d = await koerper(request, {"passwort": PW})
        pruefen = _haushaltspasswort(request, d["passwort"])

        def ausfuehren(con):
            if not pruefen(con):
                return None
            return nach(con, d["passwort"])

        ergebnis = await _mit_antwort(ausfuehren)
        if isinstance(ergebnis, Response):
            return ergebnis
        if ergebnis is None:
            return fehler_antwort(403, "anmeldung_fehlgeschlagen", "Das Passwort ist falsch.", {})
        return ergebnis

    @endpunkt("GET", "/api/geheimnisse/schutz")
    async def schutz_status(request: Request):
        return await lesen(sync.geheimnisse.schutz_status)

    @endpunkt("POST", "/api/geheimnisse/schutz")
    async def schutz_einschalten(request: Request):
        def nach(con, pw):
            with db.transaktion(con):
                sync.geheimnisse.schutz_einschalten(con, pw)
            sitzung_mitgeben(con, eigene_sitzung(request))
            return sync.geheimnisse.schutz_status(con)
        return await _mit_passwort(request, nach)

    @endpunkt("POST", "/api/geheimnisse/schutz/ausschalten")
    async def schutz_ausschalten(request: Request):
        def nach(con, pw):
            if sync.geheimnisse.gesperrt(con):
                sync.geheimnisse.entsperren(con, pw)
            with db.transaktion(con):
                sync.geheimnisse.schutz_ausschalten(con)
            return sync.geheimnisse.schutz_status(con)
        return await _mit_passwort(request, nach)

    @endpunkt("POST", "/api/geheimnisse/entsperren")
    async def geheimnisse_entsperren(request: Request):
        def nach(con, pw):
            if not sync.geheimnisse.schutz_aktiv(con):
                raise ApiFehler(409, "schutz_nicht_aktiv", "Der Schutz der Geheimnisse ist nicht eingeschaltet.")
            if not sync.geheimnisse.entsperren(con, pw):
                raise ApiFehler(409, "huelle_unlesbar", "Das Passwort stimmt, öffnet die Geheimnisse aber nicht "
                                "(z. B. nach einem Zurücksetzen). Bitte den Schutz neu einschalten.")
            sitzung_mitgeben(con, eigene_sitzung(request))
            return sync.geheimnisse.schutz_status(con)
        return await _mit_passwort(request, nach)

    @endpunkt("POST", "/api/geheimnisse/sperren")
    async def geheimnisse_sperren(request: Request):
        def sperren(con):
            sync.geheimnisse.sperren_dauerhaft(con)   # D-344/D-347: gesperrt bleibt gesperrt, auch nach Neustart
            return sync.geheimnisse.schutz_status(con)
        return await lesen(sperren)

    @endpunkt("PUT", "/api/sync/pin/gemerkt", 204)
    async def pin_merken(request: Request):
        sync.pin_eingabe_pruefen()
        d = await koerper(request, PIN_EINGABE)  # Fehlermeldungen enthalten den Wert nie
        await run_in_threadpool(sync.pin_merken, d["pin"])

    @endpunkt("DELETE", "/api/sync/pin/gemerkt", 204)
    async def pin_vergessen(request: Request):
        await run_in_threadpool(sync._pin_gemerkt_loeschen)

    # ------------------------------------------------------- M6: Postfächer
    @endpunkt("GET", "/api/mail/postfaecher")
    async def postfaecher(request: Request):
        return await lesen(mail.postfaecher_liste)

    @endpunkt("POST", "/api/mail/postfaecher", 201)
    async def postfach_anlegen(request: Request):
        d = mail.postfach_koerper(await request.body(), True)
        return await aendern("postfach_anlegen", mail.postfach_anlegen, d)

    @endpunkt("GET", "/api/mail/postfaecher/{postfach_id:int}")
    async def postfach_lesen(request: Request):
        return await lesen(mail.postfach_lesen, pid(request, "postfach_id"))

    @endpunkt("PATCH", "/api/mail/postfaecher/{postfach_id:int}")
    async def postfach_aendern(request: Request):
        await lesen(mail.postfach_lesen, pid(request, "postfach_id"))  # 404 vor 422
        d = mail.postfach_koerper(await request.body(), False)
        return await aendern("postfach_aendern", mail.postfach_aendern, pid(request, "postfach_id"), d)

    @endpunkt("DELETE", "/api/mail/postfaecher/{postfach_id:int}", 204)
    async def postfach_loeschen(request: Request):
        with maildienst.ohne_abruf():   # D-244: kein Abruf schreibt mehr in den Spiegel des gelöschten Postfachs
            await aendern("postfach_loeschen", mail.postfach_loeschen, pid(request, "postfach_id"))

    @endpunkt("GET", "/api/mail/postfaecher/{postfach_id:int}/status")
    async def postfach_status(request: Request):
        return await lesen(maildienst.status, pid(request, "postfach_id"))

    @endpunkt("POST", "/api/mail/postfaecher/{postfach_id:int}/anmeldung")
    async def anmeldung_starten(request: Request):
        return await run_in_threadpool(maildienst.anmeldung_starten, pid(request, "postfach_id"))

    @endpunkt("DELETE", "/api/mail/postfaecher/{postfach_id:int}/anmeldung", 204)
    async def abmelden(request: Request):
        await run_in_threadpool(maildienst.abmelden, pid(request, "postfach_id"))

    # D-130: Anmeldung mit App-Passwort (z. B. Gmail ohne eigenes Google-Cloud-Projekt)
    @endpunkt("PUT", "/api/mail/postfaecher/{postfach_id:int}/app-passwort")
    async def app_passwort_setzen(request: Request):
        d = await koerper(request, {"passwort": S("str", pflicht=True, min_len=1, max_len=256)})
        return await run_in_threadpool(maildienst.app_passwort_setzen, pid(request, "postfach_id"), d["passwort"])

    @endpunkt("DELETE", "/api/mail/postfaecher/{postfach_id:int}/app-passwort", 204)
    async def app_passwort_loeschen(request: Request):
        await run_in_threadpool(maildienst.app_passwort_loeschen, pid(request, "postfach_id"))

    @endpunkt("POST", "/api/mail/anmeldung/abschluss")
    async def anmeldung_abschluss(request: Request):
        d = await koerper(request, mail.ABSCHLUSS)
        try:
            abfrage = urllib.parse.urlsplit(d["antwort_url"]).query
        except ValueError:
            abfrage = ""
        parameter = dict(urllib.parse.parse_qsl(abfrage, keep_blank_values=True))
        return await run_in_threadpool(maildienst.anmeldung_abschliessen, parameter)

    @endpunkt("POST", "/api/mail/abruf")
    async def mail_abruf(request: Request):
        # D-252: ``alle_koepfe=ja`` holt die Kopfzeilen des ganzen Postfachs, ``hintergrund=ja`` antwortet sofort
        # mit dem Stand; der Fortschritt steht dann in GET /api/mail/abruf/stand.
        q = request.query_params
        werte = {}
        for name in ("alle_koepfe", "hintergrund"):
            w = q.get(name)
            if w is not None and w not in ("ja", "nein"):
                raise Validierungsfehler([fehler_eintrag(["query", name], "Erlaubt sind ja und nein.")])
            werte[name] = w == "ja"
        if werte["hintergrund"]:
            return await run_in_threadpool(maildienst.abruf_starten, werte["alle_koepfe"])
        return await run_in_threadpool(maildienst.abruf, werte["alle_koepfe"])

    @endpunkt("GET", "/api/mail/abruf/stand")
    async def mail_abruf_stand(request: Request):
        return maildienst.stand()

    @endpunkt("GET", "/api/mail/nachrichten")
    async def mail_nachrichten(request: Request):
        q = Query(request.query_params)
        postfach_id = q.ganzzahl("postfach_id")
        seite = q.ganzzahl("seite", minimum=1)
        pro_seite = q.ganzzahl("pro_seite", minimum=1, maximum=500)
        zuordnung = q.auswahl("zuordnung", ("zugeordnet", "erwartet", "keine"))
        neueste = q.auswahl("reihenfolge", ("aelteste", "neueste")) == "neueste"   # M27 5 (D-171)
        suche = q.text("suche", 1)   # D-226
        gruppieren = q.auswahl("gruppieren", ("ja", "nein")) == "ja"   # D-228
        q.pruefen()
        return await lesen(maildienst.nachrichten_liste, postfach_id, seite or 1, pro_seite or 50,
                           sync.heute().isoformat(), zuordnung, neueste, suche, gruppieren)

    @endpunkt("POST", "/api/mail/nachrichten/{nachricht_id:int}/inhalt")
    async def mail_inhalt(request: Request):
        """D-243: Inhalt einer nur mit Kopfzeilen gespiegelten Mail aus dem Postfach laden."""
        return await run_in_threadpool(maildienst.inhalt_laden, pid(request, "nachricht_id"))

    @endpunkt("POST", "/api/mail/nachrichten/{nachricht_id:int}/buchung", 201)
    async def mail_an_buchung(request: Request):
        """D-226: Mail von Hand als Dokument an eine Buchung hängen."""
        nid = pid(request, "nachricht_id")
        # E-299: Prüfreihenfolge 404 Nachricht → 422 Körper → 404 Buchung
        await lesen(lambda con: bestellmail.nachricht_pruefen(con, nid))
        d = json_koerper(await request.body())
        if not isinstance(d, dict) or type(d.get("buchung_id")) is not int or set(d) - {"buchung_id"}:
            raise Validierungsfehler([fehler_eintrag(["body", "buchung_id"], "Genau das Feld 'buchung_id' (ganze Zahl).")])
        await run_in_threadpool(maildienst.inhalt_laden, nid)   # D-243: nur mit Kopfzeilen gespiegelt → nachladen
        return await aendern("dokument_aus_mail", mit_uhr(
            lambda con, z: bestellmail.von_hand(con, nid, d["buchung_id"], z)))

    @app.get("/oauth2/rueckruf", include_in_schema=False)
    async def oauth_rueckruf(request: Request):
        parameter = {k: v for k, v in request.query_params.items()}
        try:
            await run_in_threadpool(maildienst.anmeldung_abschliessen, parameter)
        except ApiFehler as e:
            return HTMLResponse(_rueckruf_html(False, e.meldung), status_code=400,
                                headers={"Cache-Control": "no-store"})
        except Exception:  # noqa: BLE001
            log.exception("Fehler beim OAuth-Rückruf")
            return HTMLResponse(_rueckruf_html(False, "Interner Fehler."), status_code=400,
                                headers={"Cache-Control": "no-store"})
        finally:
            await neue_zustellen()
        return HTMLResponse(_rueckruf_html(True, "Das Postfach ist angemeldet. Dieses Fenster kann geschlossen "
                                                 "werden."), headers={"Cache-Control": "no-store"})

    @endpunkt("GET", "/api/mock/zeit")
    async def mock_zeit(request: Request):
        return sync.mock_zeit()

    @endpunkt("PUT", "/api/mock/zeit")
    async def mock_zeit_setzen(request: Request):
        sync.mock_zeit()  # 409 nur_mock_modus vor der Körperprüfung
        d = await koerper(request, MOCK_ZEIT)
        m = _ZEITSTEMPEL.match(d["jetzt"])
        zeitpunkt = None
        if m:
            try:
                zeitpunkt = dt.datetime.fromisoformat(f"{m[1]}T{m[2]}:{m[3]}:{m[4]}").replace(tzinfo=dt.timezone.utc)
            except ValueError:
                zeitpunkt = None
        if zeitpunkt is None:
            raise Validierungsfehler([fehler_eintrag(["body", "jetzt"], "Zeitstempel in UTC mit Z erwartet.")])
        return sync.mock_zeit_setzen(zeitpunkt)

    # -------------------------------------------------------------- Tags
    @endpunkt("GET", "/api/tags")
    async def tags_liste(request: Request):
        return await lesen(buch.tags_liste)

    @endpunkt("POST", "/api/tags", 201)
    async def tag_anlegen(request: Request):
        d = await koerper(request, TAG_EINGABE)
        return await aendern("tag_anlegen", buch.tag_anlegen, d["name"])

    @endpunkt("PATCH", "/api/tags/{tag_id:int}")
    async def tag_umbenennen(request: Request):
        d = await koerper(request, TAG_EINGABE)
        return await aendern("tag_umbenennen", buch.tag_umbenennen, pid(request, "tag_id"), d["name"])

    @endpunkt("DELETE", "/api/tags/{tag_id:int}", 204)
    async def tag_loeschen(request: Request):
        return await aendern("tag_loeschen", buch.tag_loeschen, pid(request, "tag_id"))

    # --------------------------------------------------------- Empfänger
    @endpunkt("GET", "/api/empfaenger")
    async def empfaenger_liste(request: Request):
        return await lesen(buch.empfaenger_liste)

    @endpunkt("GET", "/api/empfaenger/anzahlen")
    async def empfaenger_anzahlen(request: Request):
        """D-236: Zahl der Buchungen je Empfänger (Spalte der Empfängerliste)."""
        return await lesen(pflege.empfaenger_anzahlen)

    @endpunkt("GET", "/api/empfaenger/{empfaenger_id:int}/konten")
    async def empfaenger_konten(request: Request):
        """D-220: Bestandskonten mit Buchungen dieses Empfängers (für „Anzeigen im Konto“)."""
        return await lesen(pflege.empfaenger_konten, pid(request, "empfaenger_id"))

    @endpunkt("POST", "/api/empfaenger", 201)
    async def empfaenger_anlegen(request: Request):
        d = await koerper(request, EMPFAENGER_NEU)
        return await aendern("empfaenger_anlegen", pflege.empfaenger_anlegen, d)

    @endpunkt("GET", "/api/empfaenger/{empfaenger_id:int}")
    async def empfaenger_lesen(request: Request):
        return await lesen(buch.empfaenger_lesen, pid(request, "empfaenger_id"))

    @endpunkt("PATCH", "/api/empfaenger/{empfaenger_id:int}")
    async def empfaenger_aendern(request: Request):
        d = await koerper(request, EMPFAENGER_AENDERUNG)
        return await aendern("empfaenger_aendern", pflege.empfaenger_aendern, pid(request, "empfaenger_id"), d)

    @endpunkt("DELETE", "/api/empfaenger/{empfaenger_id:int}", 204)
    async def empfaenger_loeschen(request: Request):
        return await aendern("empfaenger_loeschen", pflege.empfaenger_loeschen, pid(request, "empfaenger_id"))

    @endpunkt("POST", "/api/empfaenger/{empfaenger_id:int}/zusammenfuehren")
    async def empfaenger_zusammenfuehren(request: Request):
        d = await koerper(request, EMPFAENGER_ZUSAMMEN)
        return await aendern("empfaenger_zusammenfuehren", pflege.empfaenger_zusammenfuehren,
                             pid(request, "empfaenger_id"), d["quelle_ids"], d.get("name"))

    # ----------------------------------------------------- M3: Pflege
    @endpunkt("POST", "/api/konten/{konto_id:int}/loeschen")
    async def konto_loeschen_mit_buchungen(request: Request):
        d = await koerper(request, KONTO_LOESCHEN)

        def f(con, kid, d):
            return protokoll.mit_aenderung_id(pflege.konto_loeschen_mit_buchungen(con, kid, d))
        return await aendern("konto_loeschen_mit_buchungen", f, pid(request, "konto_id"), d)

    @endpunkt("POST", "/api/kategorien/zusammenfuehren")
    async def kategorien_zusammenfuehren(request: Request):
        """Buchungen mehrerer Kategorien auf eine Zielkategorie umbuchen, Quellen auf Wunsch löschen (D-126)."""
        d = await koerper(request, KATEGORIEN_ZUSAMMEN)

        def f(con, d):
            return protokoll.mit_aenderung_id(pflege.kategorien_zusammenfuehren(con, d))
        return await aendern("kategorien_zusammenfuehren", f, d)

    @endpunkt("POST", "/api/kategorien/verschieben")
    async def kategorien_verschieben(request: Request):
        """D-326: eine oder mehrere Kategorien unter dieselbe Oberkategorie hängen, eine Änderung."""
        d = await koerper(request, KATEGORIEN_VERSCHIEBEN)

        def f(con, d):
            return protokoll.mit_aenderung_id(pflege.kategorien_verschieben(con, d))
        return await aendern("kategorien_verschieben", f, d)

    @endpunkt("POST", "/api/buchungen/erfassen", 201)
    async def buchung_erfassen(request: Request):
        d = await koerper(request, BUCHUNG_ERFASSEN)
        def f(con, d):
            return pflege.erfassen(con, d, config.lernmodell_automatisch)
        return await aendern("buchung_erfassen", f, d)

    @endpunkt("POST", "/api/umbuchungen/erkennen")
    async def umbuchungen_erkennen(request: Request):
        roh = await request.body()
        d = pruefe_koerper(roh if roh.strip() else b"{}", UMBUCHUNGEN_ERKENNEN)
        return await aendern("umbuchung_erkennen", pflege.umbuchungen_erkennen, d.get("trocken", False),
                             config.umbuchung_fenster_tage, quelle="umbuchung")

    @endpunkt("POST", "/api/umbuchungen/zusammenfuehren")
    async def umbuchung_zusammenfuehren(request: Request):
        d = await koerper(request, UMBUCHUNG_ZUSAMMEN)
        return await aendern("umbuchung_zusammenfuehren", pflege.umbuchung_von_hand, d["buchung_ids"])

    # ------------------------------------------------------------ Ausgleichsbuchungen aufräumen (D-280)
    @endpunkt("GET", "/api/saldoausgleich/paare")
    async def ausgleich_paare(request: Request):
        return await lesen(ausgleich.paare)

    @endpunkt("POST", "/api/saldoausgleich/paare/zusammenfuehren")
    async def ausgleich_zusammenfuehren(request: Request):
        d = await koerper(request, AUSGLEICH_PAAR)
        return await aendern("saldoausgleich_zusammenfuehren", ausgleich.zusammenfuehren, d["buchung_ids"])

    @endpunkt("POST", "/api/saldoausgleich/paare/getrennt", 204)
    async def ausgleich_getrennt(request: Request):
        d = await koerper(request, AUSGLEICH_PAAR)
        return await schreiben(ausgleich.getrennt_lassen, d["buchung_ids"])

    @endpunkt("GET", "/api/abstimmungen")
    async def abstimmungen_liste(request: Request):
        q = Query(request.query_params)
        kid = q.ganzzahl("konto_id")
        q.pruefen()
        return await lesen(pflege.abstimmungen_liste, kid)

    @endpunkt("POST", "/api/abstimmungen")
    async def abstimmen(request: Request):
        d = await koerper(request, ABSTIMMUNG_EINGABE)
        return await aendern("abstimmung_anlegen", mit_uhr(pflege.abstimmen), d)

    @endpunkt("GET", "/api/abstimmungen/{abstimmung_id:int}")
    async def abstimmung_lesen(request: Request):
        return await lesen(pflege.abstimmung_lesen, pid(request, "abstimmung_id"))

    @endpunkt("DELETE", "/api/abstimmungen/{abstimmung_id:int}", 204)
    async def abstimmung_aufheben(request: Request):
        return await aendern("abstimmung_aufheben", pflege.abstimmung_aufheben, pid(request, "abstimmung_id"))

    @endpunkt("GET", "/api/suche")
    async def volltextsuche(request: Request):
        q = Query(request.query_params)
        text = q.text("q", 1)
        limit = q.ganzzahl("limit", minimum=1, maximum=500)
        if "q" not in request.query_params:
            q.fehler_melden("q", "Pflichtparameter fehlt.")
        elif text is not None and (len(text) > 200 or not text.split()):
            q.fehler_melden("q", "1–200 Zeichen mit mindestens einem Wort.")
        mit_verdacht = q.auswahl("verdacht", ("ja", "nein")) == "ja"
        q.pruefen()
        return await lesen(pflege.suche, text, limit or 50, mit_verdacht)

    # ------------------------------------------------- M4: Lernmodell
    @endpunkt("GET", "/api/lernmodell")
    async def lernmodell_zustand(request: Request):
        return await lesen(lernmodell.zustand, config.lernmodell_automatisch)

    @endpunkt("POST", "/api/mock/lerndaten")
    async def mock_lerndaten_laden(request: Request):
        """D-184: 3000 Lerndaten (mockdaten/lerndaten-3000.csv) in einen leeren Mock-Bestand laden."""
        if not config.mock_modus:
            raise ApiFehler(409, "nur_mock_modus", "Die Lerndaten gibt es nur im Mock-Modus.")
        q = Query(request.query_params)
        q.pruefen()
        return await aendern("mock_lerndaten", mock_lerndaten.mock_laden, quelle="import")

    # D-183: Transparenz des Lernmodells (Erklärung je Buchung, Übersicht, Einstellungen der Instanz)
    @endpunkt("GET", "/api/buchungen/{buchung_id:int}/lernmodell")
    async def lernmodell_erklaeren(request: Request):
        q = Query(request.query_params)
        q.pruefen()
        return await lesen(lernerklaerung.erklaeren, pid(request, "buchung_id"))

    @endpunkt("GET", "/api/lernmodell/uebersicht")
    async def lernmodell_uebersicht(request: Request):
        q = Query(request.query_params)
        q.pruefen()
        return await lesen(lernerklaerung.uebersicht, config.regeln_automatisch, config.lernmodell_automatisch)

    @endpunkt("GET", "/api/lernmodell/einstellungen")
    async def lernmodell_einstellungen(request: Request):
        return await lesen(lernerklaerung.einstellungen, config.regeln_automatisch, config.lernmodell_automatisch)

    @endpunkt("PUT", "/api/lernmodell/einstellungen")
    async def lernmodell_einstellungen_setzen(request: Request):
        d = await koerper(request, LERN_EINSTELLUNGEN)
        return await schreiben(lernerklaerung.einstellungen_setzen, d, config.regeln_automatisch,
                               config.lernmodell_automatisch)

    @endpunkt("POST", "/api/lernmodell/vorhersage")
    async def lernmodell_vorhersage(request: Request):
        roh = json_koerper(await request.body())
        fehler: list[dict] = []
        if not isinstance(roh, dict):
            raise Validierungsfehler([fehler_eintrag(["body"], "JSON-Objekt erwartet.")])
        for k in roh:
            if k != "eintraege":
                fehler.append(fehler_eintrag(["body", k], "Unbekanntes Feld."))
        liste = roh.get("eintraege")
        eintraege = []
        if not isinstance(liste, list) or not 1 <= len(liste) <= 1000:
            fehler.append(fehler_eintrag(["body", "eintraege"], "Liste mit 1 bis 1000 Einträgen erwartet."))
        else:
            for i, e in enumerate(liste):
                ort = ["body", "eintraege", i]
                if not isinstance(e, dict):
                    fehler.append(fehler_eintrag(ort, "Objekt erwartet."))
                    continue
                schema = LERN_BUCHUNG if "buchung_id" in e else LERN_MERKMALE
                eintraege.append(pruefe_objekt(e, schema, ort, fehler))
        if fehler:
            raise Validierungsfehler(fehler)
        return await lesen(lernmodell.vorhersagen, eintraege)

    @endpunkt("POST", "/api/lernmodell/anwenden")
    async def lernmodell_anwenden(request: Request):
        roh = await request.body()
        d = pruefe_koerper(roh if roh.strip() else b"{}", LERN_ANWENDEN)
        return await aendern("lernmodell_anwenden", lernmodell.anwenden, d.get("buchung_ids"),
                             d.get("trocken", False), quelle="lernmodell")

    # --------------------------------------------------- M4: Vorlagen
    @endpunkt("GET", "/api/vorlagen")
    async def vorlagen_liste(request: Request):
        return await lesen(vorlagen.vorlagen_liste)

    @endpunkt("POST", "/api/vorlagen", 201)
    async def vorlage_anlegen(request: Request):
        d = vorlagen.vorlage_koerper(await request.body(), neu=True)
        return await aendern("vorlage_anlegen", vorlagen.vorlage_anlegen, d)

    @endpunkt("POST", "/api/vorlagen/anwenden")
    async def vorlagen_anwenden(request: Request):
        roh = await request.body()
        d = pruefe_koerper(roh if roh.strip() else b"{}", VORLAGEN_ANWENDEN)
        return await aendern("vorlagen_anwenden", vorlagen.anwenden, d.get("buchung_ids"), d.get("vorlage_ids"),
                             d.get("nur_unkategorisiert", True), d.get("trocken", False), quelle="vorlage")

    @endpunkt("GET", "/api/vorlagen/{vorlage_id:int}")
    async def vorlage_lesen(request: Request):
        return await lesen(vorlagen.vorlage_lesen, pid(request, "vorlage_id"))

    @endpunkt("PATCH", "/api/vorlagen/{vorlage_id:int}")
    async def vorlage_aendern(request: Request):
        vid = pid(request, "vorlage_id")
        await lesen(vorlagen.vorlage_lesen, vid)  # 404 vor 422
        d = vorlagen.vorlage_koerper(await request.body(), neu=False)
        return await aendern("vorlage_aendern", vorlagen.vorlage_aendern, vid, d)

    @endpunkt("DELETE", "/api/vorlagen/{vorlage_id:int}", 204)
    async def vorlage_loeschen(request: Request):
        return await aendern("vorlage_loeschen", vorlagen.vorlage_loeschen, pid(request, "vorlage_id"))

    # --------------------------------------------------- M5: Kredite
    @endpunkt("GET", "/api/kredite")
    async def kredite_liste(request: Request):
        return await lesen(kredite.kredite_liste)

    @endpunkt("POST", "/api/kredite", 201)
    async def kredit_anlegen(request: Request):
        d = kredite.kredit_koerper(await request.body(), neu=True)
        return await aendern("kredit_anlegen", kredite.kredit_anlegen, d)

    @endpunkt("POST", "/api/kredite/tilgungsplan")
    async def tilgungsplan(request: Request):
        return kredite.plan_rest(kredite.plan_koerper(await request.body()))

    @endpunkt("GET", "/api/kredite/stand")
    async def kredite_stand(request: Request):
        return await lesen(kredite.staende, sync.heute().isoformat())

    @endpunkt("GET", "/api/kredite/{kredit_id:int}")
    async def kredit_lesen(request: Request):
        return await lesen(kredite.kredit_lesen, pid(request, "kredit_id"))

    @endpunkt("PATCH", "/api/kredite/{kredit_id:int}")
    async def kredit_aendern(request: Request):
        kid = pid(request, "kredit_id")
        await lesen(kredite.kredit_lesen, kid)  # 404 vor allem anderen
        d = kredite.kredit_koerper(await request.body(), neu=False)
        return await aendern("kredit_aendern", kredite.kredit_aendern, kid, d)

    @endpunkt("DELETE", "/api/kredite/{kredit_id:int}", 204)
    async def kredit_loeschen(request: Request):
        return await aendern("kredit_loeschen", kredite.kredit_loeschen, pid(request, "kredit_id"))

    @endpunkt("GET", "/api/kredite/{kredit_id:int}/plan")
    async def kredit_plan(request: Request):
        return await lesen(kredite.plan_des_kredits, pid(request, "kredit_id"))

    @endpunkt("POST", "/api/kredite/{kredit_id:int}/zuordnen")
    async def kredit_zuordnen(request: Request):
        kid = pid(request, "kredit_id")
        await lesen(kredite.kredit_lesen, kid)  # 404 vor 422
        roh = await request.body()
        d = pruefe_koerper(roh if roh.strip() else b"{}", KREDIT_ZUORDNEN)
        return await aendern("kredit_zuordnen", kredite.zuordnen, kid, d.get("buchung_ids"), d.get("trocken", False),
                             quelle="kredit")

    @endpunkt("POST", "/api/kredite/{kredit_id:int}/jahresabgleich")
    async def kredit_jahresabgleich(request: Request):
        kid = pid(request, "kredit_id")
        await lesen(kredite.kredit_lesen, kid)  # 404 vor 422
        d = await koerper(request, KREDIT_ABGLEICH)
        fehler = [fehler_eintrag(["body", k], f"Ganzzahl von {a} bis {b} erwartet.")
                  for k, a, b in (("jahr", 1900, 9999), ("restschuld", 0, BETRAG_MAX), ("zinsen", 0, BETRAG_MAX))
                  if not a <= d[k] <= b]
        if fehler:
            raise Validierungsfehler(fehler)
        return await aendern("kredit_jahresabgleich", kredite.jahresabgleich, kid, d)

    # ---------------------------------------- M5: Wiederkehrende Buchungen
    @endpunkt("GET", "/api/wiederkehrend")
    async def wiederkehrend_uebersicht(request: Request):
        q = Query(request.query_params)
        stichtag = q.datum("stichtag")
        q.pruefen()
        return await lesen(wiederkehrend.uebersicht, stichtag or sync.heute().isoformat())

    @endpunkt("GET", "/api/buchungen/{buchung_id:int}/wiederkehrend")
    async def wiederkehrend_begruendung(request: Request):
        q = Query(request.query_params)
        stichtag = q.datum("stichtag")
        for name in sorted(set(request.query_params.keys()) - {"stichtag"}):
            q.fehler_melden(name, "Unbekannter Parameter.")
        q.pruefen()
        return await lesen(wiederkehrend.begruendung, pid(request, "buchung_id"),
                           stichtag or sync.heute().isoformat())

    @endpunkt("GET", "/api/wiederkehrend/einstellungen")
    async def wiederkehrend_einstellungen(request: Request):
        return await lesen(wiederkehrend.einstellungen)

    @endpunkt("PUT", "/api/wiederkehrend/einstellungen/vorgabe")
    async def wiederkehrend_vorgabe(request: Request):
        d = await koerper(request, WIEDERKEHREND_FILTER)
        return await schreiben(wiederkehrend.vorgabe_setzen, d)

    @endpunkt("PUT", "/api/empfaenger/{empfaenger_id:int}/wiederkehrend")
    async def wiederkehrend_filter_setzen(request: Request):
        d = await koerper(request, WIEDERKEHREND_FILTER)
        return await aendern("wiederkehrend_filter_setzen", wiederkehrend.empfaenger_filter_setzen,
                             pid(request, "empfaenger_id"), d)

    @endpunkt("DELETE", "/api/empfaenger/{empfaenger_id:int}/wiederkehrend", 204)
    async def wiederkehrend_filter_loeschen(request: Request):
        return await aendern("wiederkehrend_filter_setzen", wiederkehrend.empfaenger_filter_loeschen,
                             pid(request, "empfaenger_id"))

    @endpunkt("POST", "/api/wiederkehrend/pruefen")
    async def wiederkehrend_pruefen(request: Request):
        roh = await request.body()
        d = pruefe_koerper(roh if roh.strip() else b"{}", WIEDERKEHREND_PRUEFEN)
        erg = await schreiben(wiederkehrend.pruefen_rest, d.get("buchung_ids") or [], sync.heute().isoformat(),
                              sync.jetzt_text())
        if erg["benachrichtigungen"] and zustellung.plugin is not None:
            # M6: erst zustellen, dann antworten – die Antwort zeigt den Stand der Zustellung (4.3 Schritt 1)
            await neue_zustellen()

            def neu_lesen(con):
                ids = [b["id"] for b in erg["benachrichtigungen"]]
                return [b for b in buch.benachrichtigungen_liste(con, None) if b["id"] in ids]
            erg = {**erg, "benachrichtigungen": await lesen(neu_lesen)}
        return erg

    # -------------------------------------------- M5: Berichte und Export
    def berichtsfilter(request: Request, mit_sonderposten: bool = False, mit_vergleich: bool = False) -> dict:
        q = Query(request.query_params)
        f = {"konto_id": q.ganzzahlen("konto_id"), "von": q.datum("von"), "bis": q.datum("bis"),
             "intervall": q.auswahl("intervall", berichte.INTERVALLE + ("auto",)) or "monat",
             "unterkonten": q.wahrheitswert("unterkonten") or False,
             "zeitraum": q.auswahl("zeitraum", berichte.ZEITRAEUME)}   # D-338
        if mit_sonderposten:
            f["sonderposten"] = sonderposten.modus_lesen(q)   # D-300
        if mit_vergleich:
            f["vergleich"] = q.auswahl("vergleich", ("ja", "nein")) == "ja"   # D-338
        if f["von"] and f["bis"] and f["von"] > f["bis"]:
            q.fehler_melden("von", "von darf nicht nach bis liegen.")
        if f["zeitraum"] and (f["von"] or f["bis"]):
            q.fehler_melden("zeitraum", "zeitraum nicht zusammen mit von oder bis angeben.")
        q.pruefen()
        return f

    @endpunkt("GET", "/api/berichte/kontostand")
    async def bericht_kontostand(request: Request):
        return await lesen(berichte.kontostand, berichtsfilter(request), sync.heute().isoformat())

    @endpunkt("GET", "/api/berichte/einnahmen-ausgaben")
    async def bericht_einnahmen_ausgaben(request: Request):
        f = berichtsfilter(request, mit_sonderposten=True, mit_vergleich=True)
        return await lesen(berichte.einnahmen_ausgaben, f, sync.heute().isoformat())

    @endpunkt("GET", "/api/berichte/monat")
    async def bericht_monat(request: Request):
        """Monatsbericht (Feature monatsbericht, D-206). Noch nicht im OpenAPI-Vertrag."""
        q = Query(request.query_params)
        konto_ids = q.ganzzahlen("konto_id")
        text = q.text("monat")
        heute = sync.heute().isoformat()
        monat = None
        try:
            monat = monatsbericht.monat_lesen(text, heute)
        except ValueError:
            q.fehler_melden("monat", "Erwartet wird ein Monat der Form JJJJ-MM.")
        modus = sonderposten.modus_lesen(q)   # D-300
        for name in sorted(set(request.query_params.keys()) - {"konto_id", "monat", "sonderposten"}):
            q.fehler_melden(name, "Unbekannter Parameter.")
        q.pruefen()
        return await lesen(monatsbericht.bericht, monat, konto_ids, heute, modus)

    def _auswertung(name: str):
        funktion, erlaubt, lesen_argumente = {**auswertungen.BERICHTE, **analysen.BERICHTE}[name]

        @endpunkt("GET", f"/api/berichte/{name}")
        async def bericht(request: Request):
            """Weitere Berichte (Feature berichte, D-217). Noch nicht im OpenAPI-Vertrag."""
            q = Query(request.query_params)
            argumente = lesen_argumente(q, sync.heute().isoformat())
            for unbekannt in sorted(set(request.query_params.keys()) - set(erlaubt)):
                q.fehler_melden(unbekannt, "Unbekannter Parameter.")
            q.pruefen()
            return await lesen(funktion, *argumente)

    for _name in (*auswertungen.BERICHTE, *analysen.BERICHTE):   # analysen: Feature statistik (D-340)
        _auswertung(_name)

    def _exportname(endung: str) -> str:
        return f"kontor-buchungen-{sync.heute().strftime('%Y%m%d')}.{endung}"

    @endpunkt("GET", "/api/export/buchungen.csv")
    async def export_csv(request: Request):
        f = buchungsfilter(request, seiten=False)
        daten = await lesen(export.csv_bytes, f)
        return Response(daten, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{_exportname("csv")}"',
                                 "Cache-Control": "no-store"})

    @endpunkt("GET", "/api/export/buchungen.pdf")
    async def export_pdf(request: Request):
        f = buchungsfilter(request, seiten=False)
        teile = [f"{k}={v}" for k, v in request.query_params.multi_items()]
        beschreibung = ("Filter: " + ", ".join(teile)) if teile else "Alle Buchungen"
        daten = await lesen(export.pdf_bytes, f, sync.heute().isoformat(), beschreibung)
        return Response(daten, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{_exportname("pdf")}"',
                                 "Cache-Control": "no-store"})

    # ------------------------------------------- Feature nachweis-pdf (D-303)
    @endpunkt("GET", "/api/export/nachweis.pdf")
    async def export_nachweis(request: Request):
        q = Query(request.query_params)
        konto_id = q.ganzzahl("konto_id")
        ids = q.ganzzahlen("buchung_id")
        if konto_id is None:
            q.fehler_melden("konto_id", "Pflichtangabe.")
        if not ids:
            q.fehler_melden("buchung_id", "Mindestens eine Buchung angeben.")
        elif len(set(ids)) > nachweis.MAX_BUCHUNGEN:
            q.fehler_melden("buchung_id", f"Höchstens {nachweis.MAX_BUCHUNGEN} Buchungen.")
        for unbekannt in sorted(set(request.query_params.keys()) - {"konto_id", "buchung_id"}):
            q.fehler_melden(unbekannt, "Unbekannter Parameter.")
        q.pruefen()
        daten = await lesen(nachweis.erstellen, konto_id, ids, sync.heute().isoformat())
        return Response(daten, media_type="application/pdf",
                        headers={"Content-Disposition":
                                 f'attachment; filename="kontor-nachweis-{sync.heute().strftime("%Y%m%d")}.pdf"',
                                 "Cache-Control": "no-store"})

    @endpunkt("GET", "/api/export/nachweis/angaben")
    async def export_nachweis_angaben(request: Request):
        q = Query(request.query_params)
        konto_id = q.ganzzahl("konto_id")
        if konto_id is None:
            q.fehler_melden("konto_id", "Pflichtangabe.")
        q.pruefen()
        return await lesen(nachweis.angaben, konto_id)

    # ------------------------------------------- M3: Änderungsprotokoll
    @endpunkt("GET", "/api/aenderungen")
    async def aenderungen_liste(request: Request):
        q = Query(request.query_params)
        f = {
            "quelle": q.auswahlen("quelle", protokoll.QUELLEN),
            "aktion": q.text("aktion", 1),
            "gruppe": q.text("gruppe", 1),
            "objekt": q.auswahl("objekt", protokoll.OBJEKTE),
            "objekt_id": q.ganzzahl("objekt_id"),
            "wirksam": q.wahrheitswert("wirksam"),
            "seite": q.ganzzahl("seite", minimum=1),
            "pro_seite": q.ganzzahl("pro_seite", minimum=1, maximum=500),
        }
        if "objekt_id" in request.query_params and "objekt" not in request.query_params:
            q.fehler_melden("objekt_id", "objekt_id nur zusammen mit objekt.")
        q.pruefen()
        return await lesen(protokoll.aenderungen_liste, f)

    @endpunkt("POST", "/api/aenderungen/rueckgaengig")
    async def aenderungen_rueckgaengig(request: Request):
        d = await koerper(request, RUECKGAENGIG)
        if sum(f in d for f in ("aenderung_ids", "gruppe", "bis_id")) != 1:
            raise Validierungsfehler([fehler_eintrag(["body"],
                                                     "Genau eines der Felder aenderung_ids, gruppe oder bis_id.")])
        return await lesen(mit_uhr(protokoll.mehrere_rueckgaengig), d)

    @endpunkt("GET", "/api/aenderungen/{aenderung_id:int}")
    async def aenderung_lesen(request: Request):
        return await lesen(protokoll.aenderung_lesen, pid(request, "aenderung_id"))

    @endpunkt("POST", "/api/aenderungen/{aenderung_id:int}/rueckgaengig")
    async def aenderung_rueckgaengig(request: Request):
        return await lesen(mit_uhr(protokoll.einzeln_rueckgaengig), pid(request, "aenderung_id"))

    # ------------------------------------------------------------ Import
    async def datei_importieren(request: Request, importieren: Callable):
        try:
            form = await request.form()
        except Exception:
            raise Validierungsfehler([fehler_eintrag(["body"], "multipart/form-data mit Feld 'datei' erwartet.")])
        datei = form.get("datei")
        if datei is None or isinstance(datei, str) or not hasattr(datei, "read"):
            raise Validierungsfehler([fehler_eintrag(["body", "datei"], "Die Datei fehlt (Feld 'datei').")])
        roh = await datei.read()
        dateiname = datei.filename or None

        def ausfuehren(con):
            return importieren(con, roh, dateiname, zeitpunkt=sync.jetzt_text())

        ergebnis = await lesen(ausfuehren)
        d = ergebnis.als_dict()
        if not ergebnis.erfolgreich:
            erster = ergebnis.fehler[0]
            return fehler_antwort(422, erster.code, erster.meldung, d)
        return d

    @endpunkt("POST", "/api/import/kmymoney")
    async def import_kmymoney(request: Request):
        return await datei_importieren(request, importiere_bytes)

    @endpunkt("POST", "/api/import/gnucash")
    async def import_gnucash(request: Request):
        return await datei_importieren(request, gnucash_import.importiere_bytes)

    @endpunkt("POST", "/api/import/alfbanco")
    async def import_alfbanco(request: Request):
        """QIF-Export aus ALF-BanCo in ein Bestandskonto (multipart: ``datei``, ``konto_id``; D-123)."""
        try:
            form = await request.form()
        except Exception:
            raise Validierungsfehler([fehler_eintrag(["body"], "multipart/form-data mit Feld 'datei' erwartet.")]) from None
        roh_id = form.get("konto_id")
        if not isinstance(roh_id, str) or not re.fullmatch(r"[1-9][0-9]{0,17}", roh_id.strip()):
            raise Validierungsfehler([fehler_eintrag(["body", "konto_id"], "Die Konto-ID fehlt oder ist ungültig.")])
        konto_id = int(roh_id.strip())

        def importieren(con, roh, dateiname, zeitpunkt=None):
            return alfbanco_import.importiere_bytes(con, roh, dateiname, konto_id, zeitpunkt)
        return await datei_importieren(request, importieren)

    @endpunkt("GET", "/api/importe")
    async def importe(request: Request):
        return await lesen(buch.importe_liste)

    # ------------------------------------------------- Dokumente (D-123)
    def _inhalt_antwort(daten: bytes, typ: str, dateiname: str, csp: str, herunterladen: bool = False) -> Response:
        ascii_name = dateiname.replace('"', "'").encode("ascii", "replace").decode("ascii").replace("?", "_")
        art = "attachment" if herunterladen else "inline"
        return Response(daten, media_type=typ, headers={
            "Content-Disposition": f"{art}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(dateiname, safe='')}",
            "Content-Security-Policy": csp, "X-Kontor-Einbettbar": "1", "Cache-Control": "private, no-store"})

    # ------------------------------------------------- Paperless-ngx (D-357, paperless.md)
    def paperless_fehler(f: paperless.PaperlessFehler, details: dict | None = None) -> ApiFehler:
        status = {"paperless_nicht_eingerichtet": 409, "geheimnisse_gesperrt": 409, "token_fehlt": 409,
                  "paperless_unbekannt": 404}.get(f.code, 502)
        return ApiFehler(status, f.code, f.text, details)

    async def paperless_ruf(f: Callable, nummer: int | None = None) -> Any:
        """Eine Anfrage an Paperless mit den gespeicherten Einstellungen (nie in einer offenen Transaktion). Gilt sie dem
        Inhalt des Dokuments *nummer*, nennt ein Fehler Nummer und Adresse in Paperless (D-368)."""
        try:
            return await run_in_threadpool(lambda: f(ablage.client()[0]))
        except paperless.PaperlessFehler as e:
            raise paperless_fehler(e, None if nummer is None else {
                "paperless_id": nummer, "adresse": await lesen(paperless.adresse_oder_nichts, nummer)}) from None

    @endpunkt("GET", "/api/paperless")
    async def paperless_lesen(request: Request):
        return await lesen(paperless.sicht)

    @endpunkt("PUT", "/api/paperless")
    async def paperless_setzen(request: Request):
        d = await koerper(request, PAPERLESS)   # Fehlermeldungen enthalten übergebene Werte nie
        e = paperless.pruefen(config, d)
        await schreiben(lambda con: paperless.speichern(con, sync.geheimnisse, e, d.get("token") or None))
        return await lesen(paperless.sicht)

    @endpunkt("DELETE", "/api/paperless", 204)
    async def paperless_entfernen(request: Request):
        await schreiben(lambda con: paperless.entfernen(con, sync.geheimnisse))

    @endpunkt("POST", "/api/paperless/pruefen")
    async def paperless_pruefen(request: Request):
        """Verbindung prüfen: mit Körper die übergebenen (Token leer = gespeichertes), sonst die gespeicherten Werte."""
        d = await koerper(request, PAPERLESS) if (await request.body()).strip() else None
        neu = paperless.pruefen(config, d) if d is not None else None

        def f() -> dict:
            try:
                if d is not None and neu is not None and d.get("token"):
                    c, feld = ablage.bauen(neu, d["token"]), neu["feld"]
                elif neu is not None:
                    con = db.verbinde(pfad)
                    try:
                        token = sync.geheimnisse.lesen(con, paperless.GEHEIMNIS)
                        # Das gespeicherte Token geht nur an die gespeicherte Adresse
                        if token is None or (paperless.einstellungen(con) or {}).get("url") != neu["url"]:
                            raise paperless.PaperlessFehler("token_fehlt")
                    finally:
                        con.close()
                    c, feld = ablage.bauen(neu, token), neu["feld"]
                else:
                    c, e = ablage.client()
                    feld = e["feld"]
                c.pruefen(feld)
                return {"ok": True, "fehler": None}
            except paperless.PaperlessFehler as x:
                return {"ok": False, "fehler": {"code": x.code, "text": x.text}}
        return await run_in_threadpool(f)

    @endpunkt("POST", "/api/paperless/abgleich")
    async def paperless_abgleich(request: Request):
        try:
            await run_in_threadpool(ablage.einmal, True)
        except paperless.PaperlessFehler as f:
            raise paperless_fehler(f) from None
        return await lesen(paperless.sicht)

    @endpunkt("GET", "/api/paperless/dokumente")
    async def paperless_suchen(request: Request):
        q = Query(request.query_params)
        for name in sorted(set(request.query_params) - {"suche", "seite"}):
            q.fehler.append(fehler_eintrag(["query", name], "Unbekannter Parameter."))
        try:
            seite = int(request.query_params.get("seite", "1"))
        except ValueError:
            seite = 0
        if not 1 <= seite <= 10000:
            q.fehler.append(fehler_eintrag(["query", "seite"], "Ganze Zahl ab 1 erwartet."))
        q.pruefen()
        text = request.query_params.get("suche", "").strip()[:200]
        ergebnis = await paperless_ruf(lambda c: paperless.suchen(c, text, seite))
        return await lesen(paperless.suche_sicht, ergebnis, text)

    @endpunkt("GET", "/api/paperless/vorschlaege")
    async def paperless_vorschlaege(request: Request):
        q = Query(request.query_params)
        for name in sorted(set(request.query_params) - {"buchung_id"}):
            q.fehler.append(fehler_eintrag(["query", name], "Unbekannter Parameter."))
        nummer = request.query_params.get("buchung_id", "")
        if not (nummer.isascii() and nummer.isdigit() and 1 <= len(nummer) <= 18):
            q.fehler.append(fehler_eintrag(["query", "buchung_id"], "Ganze Zahl ab 1 erwartet."))
        q.pruefen()
        merkmale = await lesen(paperless.buchung_merkmale, int(nummer))
        treffer = await paperless_ruf(lambda c: paperless.vorschlagen(c, merkmale))
        return {"treffer": await lesen(paperless.treffer_ergaenzen, treffer)}

    @endpunkt("GET", "/api/paperless/dokumente/{paperless_id:int}/bild")
    async def paperless_bild(request: Request):
        typ, daten = await paperless_ruf(lambda c: c.bild(pid(request, "paperless_id")))
        if typ not in ("image/webp", "image/png", "image/jpeg"):
            raise paperless_fehler(paperless.PaperlessFehler("paperless_antwort"))
        return Response(daten, media_type=typ, headers={"Cache-Control": "private, max-age=3600"})

    @endpunkt("GET", "/api/paperless/dokumente/{paperless_id:int}")
    async def paperless_buchungen(request: Request):
        return await lesen(paperless.buchungen_zu, pid(request, "paperless_id"))

    @endpunkt("GET", "/api/dokumente/{dokument_id:int}/paperless")
    async def dokument_in_paperless(request: Request):
        """Weiterleitung zum Dokument in Paperless (Adresse aus den Einstellungen)."""
        d = await lesen(dokumente.dokument_lesen, pid(request, "dokument_id"))
        if d.get("paperless_id") is None:
            raise ApiFehler(409, "dokument_im_ausgang", "Das Dokument ist noch nicht nach Paperless übertragen.")
        try:
            return RedirectResponse(await lesen(paperless.dokument_adresse, d["paperless_id"]), 307)
        except paperless.PaperlessFehler as f:
            raise paperless_fehler(f) from None

    # ------------------------------------------------- Buchungen mit Paperless abgleichen (D-380, paperless.md 9)
    @endpunkt("GET", "/api/paperless/regelwerk")
    async def paperless_regelwerk(request: Request):
        return await lesen(belegregeln.regelwerk)

    @endpunkt("PUT", "/api/paperless/regelwerk")
    async def paperless_regelwerk_setzen(request: Request):
        d = await koerper(request, BELEGREGELN)
        fehler = [fehler_eintrag(["body", "regeln", i, k], "Ganze Zahl von 0 bis 3650 oder null erwartet.") for i, r in enumerate(d["regeln"])
                  for k in ("tage_vor", "tage_nach") if r[k] is not None and not 0 <= r[k] <= 3650]
        if len(d["regeln"]) > belegregeln.MAX_REGELN:
            fehler.append(fehler_eintrag(["body", "regeln"], f"Höchstens {belegregeln.MAX_REGELN} Regeln."))
        if fehler:
            raise Validierungsfehler(fehler)
        return await schreiben(belegregeln.speichern, d["regeln"])

    @endpunkt("POST", "/api/paperless/zuordnung")
    async def paperless_zuordnung(request: Request):
        d = await koerper(request, PAPERLESS_ZUORDNUNG)
        auftrag = await lesen(belegregeln.vorbereiten, d["buchung_ids"], sync.heute())
        zeilen = await paperless_ruf(lambda c: belegregeln.vorschlagen(c, auftrag))
        return await lesen(belegregeln.adressen_ergaenzen, zeilen)

    @endpunkt("POST", "/api/paperless/zuordnen")
    async def paperless_zuordnen(request: Request):
        z = (await koerper(request, PAPERLESS_ZUORDNEN))["zuordnungen"]
        if any(not 1 <= p < 2 ** 53 for x in z for p in x["paperless_ids"]):
            raise Validierungsfehler([fehler_eintrag(["body", "zuordnungen"], "Nummern in Paperless sind ganze Zahlen ab 1.")])
        neu = await lesen(belegregeln.zuordnung_pruefen, z)
        angaben = await paperless_ruf(lambda c: belegregeln.angaben_holen(c, neu)) if neu else {}
        return await aendern("paperless_abgleichen", mit_uhr(lambda con, t: belegregeln.zuordnen(con, z, angaben, t)))

    # ------------------------------------------------- PayPal-Konto (D-372, paypal.md)
    @endpunkt("GET", "/api/paypal")
    async def paypal_lesen(request: Request):
        return await lesen(lambda con: paypal.sicht(con, paperless.einstellungen(con) is not None))

    @endpunkt("GET", "/api/paypal/auszuege")
    async def paypal_auszuege(request: Request):
        dateien = await paperless_ruf(lambda c: c.paypal_auszuege())
        return {"auszuege": await lesen(lambda con: [paypal.auszug_sicht(con, d) for d in dateien])}

    @endpunkt("POST", "/api/paypal/einlesen")
    async def paypal_einlesen(request: Request):
        d, wahl, dateien = await auszuege_holen(request, PAYPAL_EINLESEN)
        return await lesen(lambda con: paypal.einlesen(con, dateien, wahl, d.get("trocken", False), sync.jetzt_text(), config.benutzer))

    # ------------------------------------------------- Kontoumsätze (D-381, kontoumsaetze.md)
    @endpunkt("GET", "/api/kontoumsaetze")
    async def kontoumsaetze_lesen(request: Request):
        return await lesen(lambda con: kontoumsaetze.sicht(con, paperless.einstellungen(con) is not None))

    @endpunkt("GET", "/api/kontoumsaetze/auszuege")
    async def kontoumsaetze_auszuege(request: Request):
        dateien = await paperless_ruf(lambda c: c.kontoumsaetze())
        return {"auszuege": await lesen(lambda con: kontoumsaetze.auszuege_sicht(con, dateien))}

    @endpunkt("POST", "/api/kontoumsaetze/einlesen")
    async def kontoumsaetze_einlesen(request: Request):
        d, wahl, dateien = await auszuege_holen(request, KONTOUMSAETZE_EINLESEN)
        return await lesen(lambda con: kontoumsaetze.einlesen(con, dateien, wahl, d.get("trocken", False), sync.jetzt_text()))

    async def auszuege_holen(request: Request, schema: dict) -> tuple[dict, list[dict], list[dict]]:
        """Auftrag zum Einlesen prüfen und die gewählten Dateien frisch aus Paperless laden."""
        d = await koerper(request, schema)
        wahl = d.get("konten") or []
        for i, w in enumerate(wahl):
            if ("name" in w) == ("konto_id" in w):
                raise Validierungsfehler([fehler_eintrag(["body", "konten", i], "Entweder „name“ oder „konto_id“ angeben.")])

        def laden(c) -> list[dict]:
            infos = [(i, c.dokument(i)) for i in d["paperless_ids"]]
            return [c.auszug(i, m["titel"], m["datum"]) for i, m in infos]
        return d, wahl, await paperless_ruf(laden)

    def dokument_ziel(d: dict) -> int | None:
        """D-360: ``erwartung_id`` statt ``buchung_ids`` hängt das Dokument an eine geplante Zahlung."""
        eid = d.get("erwartung_id")
        if "erwartung_id" in d and (type(eid) is not int or "buchung_ids" in d):
            raise Validierungsfehler([fehler_eintrag(["body", "erwartung_id"],
                                                     "Ganze Zahl erwartet, nicht zusammen mit „buchung_ids“.")])
        return eid

    def dokument_an(con, eid: int | None, buchung_ids, erzeugen) -> dict:
        if eid is None:
            return erzeugen(buchung_ids, False)
        return erwartung.dokument_anhaengen(con, eid, lambda ids: erzeugen(ids, True))

    @endpunkt("POST", "/api/dokumente/aus-paperless", 201)
    async def dokument_aus_paperless(request: Request):
        d = json_koerper(await request.body())
        if not isinstance(d, dict) or type(d.get("paperless_id")) is not int or not 1 <= d["paperless_id"] < 2 ** 53:
            raise Validierungsfehler([fehler_eintrag(["body", "paperless_id"], "Ganze Zahl ab 1 erwartet.")])
        if set(d) - {"paperless_id", "buchung_ids", "erwartung_id"}:
            raise Validierungsfehler([fehler_eintrag(["body"], "Nur die Felder 'paperless_id' und 'buchung_ids' oder 'erwartung_id'.")])
        eid = dokument_ziel(d)
        if eid is None:
            await lesen(dokumente._buchungen_pruefen, d.get("buchung_ids"))
        else:
            await lesen(erwartung.lesen, eid, _heute())
        info = await paperless_ruf(lambda c: c.dokument(d["paperless_id"]))
        return await aendern("dokument_aus_paperless", mit_uhr(
            lambda con, z: dokument_an(con, eid, d.get("buchung_ids"), lambda ids, leer: paperless.verweis_anlegen(
                con, d["paperless_id"], info, ids, z, leer))))

    @endpunkt("POST", "/api/dokumente", 201)
    async def dokument_hochladen(request: Request):
        q = Query(request.query_params)
        ids = q.ganzzahlen("buchung_id")
        eid = q.ganzzahl("erwartung_id")
        if eid is not None and ids:
            q.fehler.append(fehler_eintrag(["query", "erwartung_id"], "Entweder „buchung_id“ oder „erwartung_id“ angeben."))
        quelle = q.auswahl("quelle", dokumente.QUELLEN) or "upload"
        for name in sorted(set(request.query_params) - {"buchung_id", "erwartung_id", "quelle"}):
            q.fehler.append(fehler_eintrag(["query", name], "Unbekannter Parameter."))
        q.pruefen()
        try:
            form = await request.form()
        except Exception:
            raise Validierungsfehler([fehler_eintrag(["body"], "multipart/form-data mit Feld 'datei' erwartet.")])
        datei = form.get("datei")
        if datei is None or isinstance(datei, str) or not hasattr(datei, "read"):
            raise Validierungsfehler([fehler_eintrag(["body", "datei"], "Die Datei fehlt (Feld 'datei').")])
        roh = await datei.read()
        return await aendern("dokument_anhaengen", mit_uhr(
            lambda con, z: dokument_an(con, eid, ids, lambda b, leer: dokumente.anlegen(
                con, roh, datei.filename or None, b, quelle, z, leer))))

    @endpunkt("POST", "/api/dokumente/aus-mail", 201)
    async def dokument_aus_mail(request: Request):
        d = json_koerper(await request.body())
        if not isinstance(d, dict) or type(d.get("nachricht_id")) is not int:
            raise Validierungsfehler([fehler_eintrag(["body", "nachricht_id"], "Ganze Zahl erwartet.")])
        if set(d) - {"nachricht_id", "buchung_ids", "erwartung_id"}:
            raise Validierungsfehler([fehler_eintrag(["body"], "Nur die Felder 'nachricht_id' und 'buchung_ids' oder 'erwartung_id'.")])
        eid = dokument_ziel(d)
        return await aendern("dokument_aus_mail", mit_uhr(
            lambda con, z: dokument_an(con, eid, d.get("buchung_ids"), lambda ids, leer: dokumente.aus_mail(
                con, d["nachricht_id"], ids, z, leer))))

    @endpunkt("GET", "/api/dokumente/{dokument_id:int}")
    async def dokument_lesen(request: Request):
        return await lesen(dokumente.dokument_lesen, pid(request, "dokument_id"))

    @endpunkt("PATCH", "/api/dokumente/{dokument_id:int}")
    async def dokument_umbenennen(request: Request):
        d = json_koerper(await request.body())
        if not isinstance(d, dict) or set(d) != {"dateiname"}:
            raise Validierungsfehler([fehler_eintrag(["body"], "Genau das Feld 'dateiname' erwartet.")])
        did = pid(request, "dokument_id")
        return await aendern("dokument_umbenennen", lambda con: dokumente.umbenennen(con, did, d["dateiname"]))

    @endpunkt("DELETE", "/api/dokumente/{dokument_id:int}", 204)
    async def dokument_loeschen(request: Request):
        did = pid(request, "dokument_id")
        await aendern("dokument_loeschen", lambda con: dokumente.loeschen(con, did))

    @endpunkt("POST", "/api/dokumente/{dokument_id:int}/buchungen")
    async def dokument_verknuepfen(request: Request):
        d = json_koerper(await request.body())
        did = pid(request, "dokument_id")
        ids = d.get("buchung_ids") if isinstance(d, dict) else None
        return await aendern("dokument_verknuepfen", lambda con: dokumente.verknuepfen(con, did, ids))

    @endpunkt("DELETE", "/api/dokumente/{dokument_id:int}/buchungen/{buchung_id:int}")
    async def dokument_loesen(request: Request):
        did, bid = pid(request, "dokument_id"), pid(request, "buchung_id")
        return await aendern("dokument_loesen", lambda con: dokumente.loesen(con, did, bid))

    @endpunkt("DELETE", "/api/dokumente/{dokument_id:int}/erwartungen/{erwartung_id:int}")
    async def dokument_von_erwartung_loesen(request: Request):
        did, eid = pid(request, "dokument_id"), pid(request, "erwartung_id")
        return await aendern("dokument_loesen", lambda con: erwartung.dokument_loesen(con, eid, did))

    @endpunkt("GET", "/api/buchungen/{buchung_id:int}/dokumente")
    async def buchung_dokumente(request: Request):
        return {"eintraege": await lesen(dokumente.dokumente_liste, pid(request, "buchung_id"))}

    @endpunkt("GET", "/api/dokumente/{dokument_id:int}/inhalt")
    async def dokument_inhalt(request: Request):
        q = Query(request.query_params)
        laden = bool(q.wahrheitswert("herunterladen"))
        q.pruefen()
        meta, daten = await lesen(dokumente.inhalt_lesen, pid(request, "dokument_id"))
        if daten is None:   # D-357: Verweis – Kontor reicht den Inhalt aus Paperless durch
            bekannt = meta["mime_typ"] in dokumente.TYPEN
            typ, daten = await paperless_ruf(lambda c: c.inhalt(meta["paperless_id"], laden or bekannt), meta["paperless_id"])
            if not bekannt:   # Vorschau (meist PDF); nur ungefährliche Typen eingebettet
                typ = dokumente.anzeige_typ(typ)
                return _inhalt_antwort(daten, "text/plain; charset=utf-8" if typ == "text/plain" else typ,
                                       meta["dateiname"], dokumente.CSP_INHALT, laden or typ == "application/octet-stream")
        # E-Mails nie als Seite ausliefern (Anzeige über /mail); Bilder und PDF eingebettet
        typ = meta["mime_typ"] if meta["mime_typ"] != dokumente.MAIL else "application/octet-stream"
        return _inhalt_antwort(daten, typ, meta["dateiname"], dokumente.CSP_INHALT,
                               laden or meta["mime_typ"] == dokumente.MAIL)

    async def _mail_roh(request: Request) -> tuple[dict, bytes]:
        meta, daten = await lesen(dokumente.inhalt_lesen, pid(request, "dokument_id"))
        if meta["mime_typ"] != dokumente.MAIL:
            raise ApiFehler(409, "keine_mail", "Das Dokument ist keine E-Mail.")
        if daten is None:
            daten = (await paperless_ruf(lambda c: c.inhalt(meta["paperless_id"], True), meta["paperless_id"]))[1]
        return meta, daten

    @endpunkt("GET", "/api/dokumente/{dokument_id:int}/mail")
    async def dokument_mail(request: Request):
        _, daten = await _mail_roh(request)
        return await run_in_threadpool(dokumente.mail_lesen, daten)

    @endpunkt("GET", "/api/dokumente/{dokument_id:int}/mail/html")
    async def dokument_mail_html(request: Request):
        q = Query(request.query_params)
        bilder = q.auswahl("bilder", ("ja", "nein")) == "ja"   # D-229: Bilder fremder Server ausdrücklich laden
        q.pruefen()
        _, daten = await _mail_roh(request)
        text = await run_in_threadpool(dokumente.mail_html, daten, bilder)
        return _inhalt_antwort(text.encode("utf-8"), "text/html; charset=utf-8", "mail.html",
                               dokumente.CSP_MAIL_BILDER if bilder else dokumente.CSP_MAIL)

    @endpunkt("GET", "/api/dokumente/{dokument_id:int}/mail/bilder")
    async def dokument_mail_bilder(request: Request):
        """D-229: Zahl der Bilder, die die Mail von fremden Servern laden möchte."""
        _, daten = await _mail_roh(request)
        return {"anzahl": await run_in_threadpool(dokumente.mail_externe_bilder, daten)}

    @endpunkt("GET", "/api/dokumente/{dokument_id:int}/mail/anhaenge/{nr:int}")
    async def dokument_mail_anhang(request: Request):
        q = Query(request.query_params)
        laden = bool(q.wahrheitswert("herunterladen"))
        q.pruefen()
        _, daten = await _mail_roh(request)
        name, typ, inhalt = await run_in_threadpool(dokumente.mail_anhang, daten, pid(request, "nr"))
        aus = dokumente.anzeige_typ(typ)
        if aus == "text/plain":
            aus = "text/plain; charset=utf-8"
        return _inhalt_antwort(inhalt, aus, name, dokumente.CSP_INHALT,
                               laden or aus == "application/octet-stream")

    # ------------------------------------------------- Mail-Abgleich: erwartete Zahlungen (D-128)
    def _heute() -> str:
        return sync.heute().isoformat()

    @endpunkt("GET", "/api/erwartungen")
    async def erwartungen(request: Request):
        q = Query(request.query_params)
        gruende = q.auswahlen("grund", erwartung.GRUENDE + ("serie",))
        zustaende = q.auswahlen("zustand", erwartung.ZUSTAENDE + ("ueberfaellig",))
        bis = q.datum("faellig_bis")
        suche = q.text("suche")
        richtung = q.auswahl("richtung", erwartung.RICHTUNGEN)
        serien = q.auswahl("serien", ("ja", "nein")) == "ja"
        for name in sorted(set(request.query_params) - {"grund", "zustand", "faellig_bis", "suche", "richtung",
                                                         "serien"}):
            q.fehler.append(fehler_eintrag(["query", name], "Unbekannter Parameter."))
        q.pruefen()
        erg = await lesen(erwartung.liste, _heute(), gruende, zustaende, bis, suche, richtung,
                          config.mail_abgleich_frist_tage, serien)
        erg["aktiv"] = config.mail_abgleich
        return erg

    @endpunkt("POST", "/api/erwartungen", 201)
    async def erwartung_anlegen(request: Request):
        d = json_koerper(await request.body())
        return await aendern("erwartung_anlegen", mit_uhr(
            lambda con, z: erwartung.anlegen(con, d, _heute(), config.mail_abgleich_frist_tage, z)))

    @endpunkt("POST", "/api/erwartungen/abgleich")
    async def erwartungen_abgleich(request: Request):
        """Sofort abgleichen (sonst nach jedem Mail-Abruf, Synchronisationslauf und Planer-Takt)."""
        if not config.mail_abgleich:
            raise ApiFehler(409, "mail_abgleich_aus", "Der Mail-Abgleich ist ausgeschaltet (KONTOR_MAIL_ABGLEICH).")
        return await run_in_threadpool(abgleich.laufen, config, sync.jetzt()) or {}

    @endpunkt("GET", "/api/erwartungen/{erwartung_id:int}")
    async def erwartung_lesen(request: Request):
        return await lesen(erwartung.lesen, pid(request, "erwartung_id"), _heute())

    @endpunkt("PATCH", "/api/erwartungen/{erwartung_id:int}")
    async def erwartung_aendern(request: Request):
        d = json_koerper(await request.body())
        eid = pid(request, "erwartung_id")
        return await aendern("erwartung_aendern", lambda con: erwartung.aendern(con, eid, d, _heute()))

    @endpunkt("DELETE", "/api/erwartungen/{erwartung_id:int}", 204)
    async def erwartung_loeschen(request: Request):
        eid = pid(request, "erwartung_id")
        await aendern("erwartung_loeschen", lambda con: erwartung.loeschen(con, eid))

    @endpunkt("POST", "/api/erwartungen/{erwartung_id:int}/zustand")
    async def erwartung_zustand(request: Request):
        d = json_koerper(await request.body())
        eid = pid(request, "erwartung_id")
        return await aendern("erwartung_zustand", mit_uhr(
            lambda con, z: erwartung.zustand_setzen(con, eid, d, _heute(), z)))

    @endpunkt("GET", "/api/erwartungen/{erwartung_id:int}/kandidaten")
    async def erwartung_kandidaten(request: Request):
        return await lesen(erwartung.kandidaten, pid(request, "erwartung_id"))

    @endpunkt("POST", "/api/erwartungen/{erwartung_id:int}/buchungen")
    async def erwartung_zuordnen(request: Request):
        d = json_koerper(await request.body())
        eid = pid(request, "erwartung_id")
        return await aendern("erwartung_zuordnen", mit_uhr(
            lambda con, z: erwartung.zuordnen(con, eid, d, z, _heute())))

    @endpunkt("DELETE", "/api/erwartungen/{erwartung_id:int}/buchungen/{buchung_id:int}")
    async def erwartung_loesen(request: Request):
        eid, bid = pid(request, "erwartung_id"), pid(request, "buchung_id")
        return await aendern("erwartung_loesen", lambda con: erwartung.loesen(con, eid, bid, _heute()))

    # ------------------------------------------------- M9: Datensicherung
    @endpunkt("GET", "/api/sicherung")
    async def sicherung_erstellen(request: Request):
        daten, name = await run_in_threadpool(sicherung.erstellen, pfad, modus, sync.jetzt())
        return Response(daten, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"',
                                 "Cache-Control": "no-store"})

    @endpunkt("POST", "/api/sicherung/einspielen")
    async def sicherung_einspielen(request: Request):
        q = Query(request.query_params)
        trocken = bool(q.wahrheitswert("trocken"))
        bestaetigt = bool(q.wahrheitswert("bestaetigt"))
        q.pruefen()
        try:
            form = await request.form()
        except Exception:
            raise Validierungsfehler([fehler_eintrag(["body"], "multipart/form-data mit Feld 'datei' erwartet.")])
        datei = form.get("datei")
        if datei is None or isinstance(datei, str) or not hasattr(datei, "read"):
            raise Validierungsfehler([fehler_eintrag(["body", "datei"], "Die Datei fehlt (Feld 'datei').")])
        roh = await datei.read()

        def ausfuehren():
            s = sicherung.pruefen(roh)
            if s.manifest["modus"] != modus:
                raise ApiFehler(409, "sicherung_modus",
                                "Die Sicherung stammt aus dem " + ("Mock-Modus" if s.manifest["modus"] == "mock"
                                                                   else "Echtbetrieb")
                                + " und passt nicht zu dieser Instanz.")
            con = db.verbinde(pfad)
            try:
                if trocken:
                    return sicherung.probelauf(con, s)
                if not bestaetigt:
                    raise ApiFehler(409, "bestaetigung_erforderlich",
                                    "Das Einspielen ersetzt den gesamten Bestand; bitte ausdrücklich bestätigen.")
                with sync.ohne_lauf(), maildienst.ohne_abruf():   # D-302: Ablauf sicherungspunkte.md 5.1
                    return sicherungspunkte.einspielen(config, s, sync.jetzt(), sync.jetzt_text())
            finally:
                con.close()

        return await run_in_threadpool(ausfuehren)

    # ------------------------------------------------- Sicherungspunkte (D-302, sicherungspunkte.md 7)
    def kennung(request: Request) -> str:
        k = request.path_params["kennung"]
        if not PUNKT_KENNUNG.match(k):
            raise ApiFehler(404, "nicht_gefunden", "Den Sicherungspunkt gibt es nicht.")
        return k

    def punkt_lesen(k: str):
        ab = sicherungspunkte.Ablage(config)
        if k not in ab.punkte:
            raise ApiFehler(404, "nicht_gefunden", "Den Sicherungspunkt gibt es nicht.")
        return ab

    @endpunkt("GET", "/api/sicherung/punkte")
    async def sicherungspunkte_liste(request: Request):
        def f():
            pw = sicherungspunkte.aktueller_pruefwert(config)
            aus = sicherungspunkte.liste(sicherungspunkte.Ablage(config), sync.jetzt(), pw)
            eingerichtet = sicherung_share.eingerichtet(config)   # D-341
            aus["share"] = sicherung_share.stand(config, eingerichtet)
            gespiegelt = sicherung_share.auf_share(config) if eingerichtet else set()
            for m in aus["punkte"]:
                m["auf_share"] = m["kennung"] in gespiegelt
            return aus
        return await run_in_threadpool(f)

    @endpunkt("POST", "/api/sicherung/punkte")
    async def sicherungspunkt_anlegen(request: Request):
        d = await koerper(request, PUNKT_ANLEGEN)
        meta, neu = await run_in_threadpool(sicherungspunkte.von_hand, config, sync.jetzt(), d.get("name"))
        return JSONResponse(dict(meta, neu=neu), status_code=201 if neu else 200)

    @endpunkt("PATCH", "/api/sicherung/punkte/{kennung}")
    async def sicherungspunkt_aendern(request: Request):
        k = kennung(request)
        d = await koerper(request, PUNKT_AENDERN)

        def f():
            with sicherungspunkte.Ablage(config).gesperrt() as ab:
                if k not in ab.punkte:
                    raise ApiFehler(404, "nicht_gefunden", "Den Sicherungspunkt gibt es nicht.")
                m = ab.punkte[k]
                if "name" in d:
                    m["name"] = d["name"] or None
                if "angeheftet" in d:
                    m["angeheftet"] = d["angeheftet"]
                ab.speichern()
                return sicherungspunkte.oeffentlich(ab, m)
        return await run_in_threadpool(f)

    @endpunkt("GET", "/api/sicherung/punkte/{kennung}/chronik")
    async def sicherungspunkt_chronik(request: Request):
        k = kennung(request)

        def f():
            ab = punkt_lesen(k)
            try:
                return {"eintraege": ab.lesen(k).get("chronik", [])}
            except sicherungspunkte.NichtHerstellbar:
                raise ApiFehler(409, "punkt_nicht_herstellbar", "Der Sicherungspunkt ist beschädigt.") from None
        return await run_in_threadpool(f)

    @endpunkt("GET", "/api/sicherung/punkte/{kennung}/vergleich")
    async def sicherungspunkt_vergleich(request: Request):
        k = kennung(request)

        return await run_in_threadpool(sicherungspunkte.vergleich, config, k)   # D-314

    @endpunkt("GET", "/api/sicherung/punkte/{kennung}/datei")
    async def sicherungspunkt_datei(request: Request):
        k = kennung(request)

        def f():
            with sicherungspunkte.Ablage(config).gesperrt() as ab:
                if k not in ab.punkte:
                    raise ApiFehler(404, "nicht_gefunden", "Den Sicherungspunkt gibt es nicht.")
                try:
                    return sicherungspunkte.sicherungsdatei(ab, k)
                except sicherungspunkte.NichtHerstellbar:
                    raise ApiFehler(409, "punkt_nicht_herstellbar", "Der Sicherungspunkt lässt sich nicht"
                                    " herstellen (Datei fehlt oder ist beschädigt).") from None
        daten, name = await run_in_threadpool(f)
        return Response(daten, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})

    @endpunkt("POST", "/api/sicherung/punkte/{kennung}/wechseln")
    async def sicherungspunkt_wechseln(request: Request):
        k = kennung(request)
        q = Query(request.query_params)
        bestaetigt = bool(q.wahrheitswert("bestaetigt"))
        q.pruefen()

        def f():
            s, ziel = sicherungspunkte.wechsel_vorbereiten(config, k)
            if not bestaetigt:
                raise ApiFehler(409, "bestaetigung_erforderlich",
                                "Der Wechsel ersetzt den gesamten Bestand; bitte ausdrücklich bestätigen.")
            with sync.ohne_lauf(), maildienst.ohne_abruf():
                return sicherungspunkte.einspielen(config, s, sync.jetzt(), sync.jetzt_text(), ziel=ziel)
        return await run_in_threadpool(f)

    # ------------------------------------------------- Share für die Sicherungspunkte (D-341, sicherungspunkte.md 9)
    def share_sicht(con) -> dict:
        e = sicherung_share.einstellungen(con)
        if e is None:
            return {"eingerichtet": False, "ablage": sicherung_share.ablage_kennung(config, anlegen=False),
                    "stand": sicherung_share.stand(config, False)}
        gesetzt = con.execute("SELECT 1 FROM geheimnis WHERE name = ?",
                              (sicherung_share.GEHEIMNIS,)).fetchone() is not None
        felder = ("server", "port", "freigabe", "pfad", "benutzer", "domaene", "verschluesseln", "verzeichnis")
        return dict({k: e.get(k) for k in felder}, eingerichtet=True, art=e["art"],
                    passwort_gesetzt=gesetzt if e["art"] == "smb" else False, ziel=sicherung_share.ziel_text(e),
                    ablage=sicherung_share.ablage_kennung(config, anlegen=False),
                    stand=sicherung_share.stand(config, True))

    def share_ziel():
        try:
            return sicherung_share.ziel_aus_db(config, sync.geheimnisse)
        except sicherung_share.ShareFehler as f:
            raise ApiFehler(409, f.code, f.text) from None

    def share_kennung(request: Request) -> tuple[str, str]:
        a = request.path_params["ablage"]
        if not sicherung_share.ABLAGE.match(a):
            raise ApiFehler(404, "nicht_gefunden", "Die Ablage gibt es auf dem Share nicht.")
        return a, kennung(request)

    @endpunkt("GET", "/api/sicherung/share")
    async def share_lesen(request: Request):
        return await lesen(share_sicht)

    @endpunkt("PUT", "/api/sicherung/share")
    async def share_setzen(request: Request):
        d = await koerper(request, SHARE)   # Fehlermeldungen enthalten übergebene Werte nie
        e = sicherung_share.pruefen(d)
        passwort = d.get("passwort") or None

        def f(con):
            sicherung_share.speichern(con, sync.geheimnisse, e, passwort)
        await schreiben(f)
        await run_in_threadpool(sicherung_share.ablage_kennung, config)
        return await lesen(share_sicht)

    @endpunkt("DELETE", "/api/sicherung/share", 204)
    async def share_entfernen(request: Request):
        await schreiben(lambda con: sicherung_share.entfernen(con, sync.geheimnisse))

    @endpunkt("POST", "/api/sicherung/share/pruefen")
    async def share_pruefen(request: Request):
        roh = await request.body()
        if roh.strip():
            d = await koerper(request, SHARE)
            e = sicherung_share.pruefen(d)

            def bauen(con):
                pw = d.get("passwort") or None
                if pw is None and e["art"] == "smb":
                    pw = sync.geheimnisse.lesen(con, sicherung_share.GEHEIMNIS)
                return sicherung_share.ziel_bauen(e, pw)
            ziel = await lesen(bauen)
        else:
            ziel = await run_in_threadpool(share_ziel)
        return await run_in_threadpool(sicherung_share.verbindung_pruefen, ziel)

    @endpunkt("POST", "/api/sicherung/share/spiegeln")
    async def share_spiegeln(request: Request):
        return await run_in_threadpool(sicherung_share.spiegeln_jetzt, config, sync.jetzt(), sync.geheimnisse)

    @endpunkt("GET", "/api/sicherung/share/ablagen")
    async def share_ablagen(request: Request):
        return await run_in_threadpool(lambda: sicherung_share.ablagen(config, share_ziel()))

    @endpunkt("GET", "/api/sicherung/share/ablagen/{ablage}/punkte")
    async def share_punkte(request: Request):
        a = request.path_params["ablage"]
        return await run_in_threadpool(lambda: sicherung_share.punkte(config, share_ziel(), a))

    @endpunkt("GET", "/api/sicherung/share/ablagen/{ablage}/punkte/{kennung}/datei")
    async def share_datei(request: Request):
        a, k = share_kennung(request)
        daten, name = await run_in_threadpool(lambda: sicherung_share.sicherungsdatei(config, share_ziel(), a, k))
        return Response(daten, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})

    @endpunkt("POST", "/api/sicherung/share/ablagen/{ablage}/punkte/{kennung}/einspielen")
    async def share_einspielen(request: Request):
        a, k = share_kennung(request)
        q = Query(request.query_params)
        trocken = bool(q.wahrheitswert("trocken"))
        bestaetigt = bool(q.wahrheitswert("bestaetigt"))
        q.pruefen()

        def f():
            s = sicherung_share.vorbereiten(config, share_ziel(), a, k)
            if s.manifest["modus"] != modus:
                raise ApiFehler(409, "sicherung_modus", "Die Sicherung passt nicht zum Modus dieser Instanz.")
            if trocken:
                con = db.verbinde(pfad)
                try:
                    return sicherung.probelauf(con, s)
                finally:
                    con.close()
            if not bestaetigt:
                raise ApiFehler(409, "bestaetigung_erforderlich",
                                "Das Einspielen ersetzt den gesamten Bestand; bitte ausdrücklich bestätigen.")
            with sync.ohne_lauf(), maildienst.ohne_abruf():
                return sicherungspunkte.einspielen(config, s, sync.jetzt(), sync.jetzt_text(), marke="aus_share")
        return await run_in_threadpool(f)

    # --------------------------------------------------------- Dubletten
    @endpunkt("GET", "/api/dubletten")
    async def dubletten(request: Request):
        q = Query(request.query_params)
        status_ = q.auswahl("status", ("offen", "zusammengefuehrt", "keine_dublette"))
        vorschlaege = q.auswahl("vorschlaege", ("ja", "nein")) == "ja"   # D-169: nur auf Anfrage
        q.pruefen()
        return await lesen(buch.dubletten_liste, status_, vorschlaege)

    @endpunkt("POST", "/api/dubletten", 201)
    async def dublette_anlegen(request: Request):
        d = await koerper(request, DUBLETTE_ANLEGEN)
        return await aendern("dublette_anlegen", mit_uhr(buch.verdacht_anlegen), d["buchung_ids"])

    @endpunkt("POST", "/api/dubletten/{verdacht_id:int}/aufloesen")
    async def dublette_aufloesen(request: Request):
        d = await koerper(request, DUBLETTE_AUFLOESEN)
        return await aendern("dublette_aufloesen", buch.verdacht_aufloesen, pid(request, "verdacht_id"), d["entscheidung"],
                               d.get("behalten_id"))

    # ------------------------------------------------- M7: Anmeldung (sicherheit.md 4, 5)
    def _zeit(sekunden: float | None) -> str | None:
        if sekunden is None:
            return None
        z = dt.datetime.fromtimestamp(sekunden, dt.timezone.utc)
        return z.strftime("%Y-%m-%dT%H:%M:%S.") + f"{z.microsecond // 1000:03d}Z"

    def _status(con, sitzung: tuple[float, float] | None, token: str | None) -> dict:
        jetzt = time.time()
        angemeldet = config.anmeldung and sitzung is not None and token is not None
        return {"aktiv": config.anmeldung, "eingerichtet": anmeldedienst.eingerichtet(con),
                "angemeldet": bool(angemeldet), "csrf_token": anm.csrf_token(token) if angemeldet else None,
                "sitzung_ablauf": _zeit(anmeldedienst.ablauf(*sitzung)) if angemeldet else None,
                "gesperrt_bis": _zeit(anmeldedienst.gesperrt_bis(con, jetzt))}

    def _abgeschaltet():
        if not config.anmeldung:
            raise ApiFehler(409, "anmeldung_abgeschaltet", "Die Anmeldung ist nicht eingeschaltet.")

    def _gesperrt(con, jetzt: float):
        bis = anmeldedienst.gesperrt_bis(con, jetzt)
        if bis is not None:
            rest = max(1, math.ceil(bis - jetzt))
            antwort = fehler_antwort(429, "anmeldung_gesperrt",
                                     "Zu viele falsche Versuche; die Anmeldung ist vorübergehend gesperrt.",
                                     {"gesperrt_bis": _zeit(bis)})
            antwort.headers["Retry-After"] = str(rest)
            raise _Antwort(antwort)

    def _cookie(request: Request, token: str, loeschen: bool = False) -> str:
        if loeschen:
            return "kontor_sitzung=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"
        secure = config.sitzung_cookie_secure
        if secure is None:
            secure = ist_https(request.scope)
        return (f"kontor_sitzung={token}; HttpOnly; SameSite=Strict; Path=/; "
                f"Max-Age={config.sitzung_hoechstdauer_sekunden}" + ("; Secure" if secure else ""))

    def _client(request: Request) -> str:
        return request.client.host if request.client else "unbekannt"

    def _neue_sitzung(con, jetzt: float) -> tuple[str, dict]:
        token = anmeldedienst.sitzung_anlegen(con, jetzt)
        return token, _status(con, (jetzt, jetzt), token)

    def _pw_regel(passwort: str, feld: str) -> None:
        if not anm.passwort_gueltig(passwort):
            raise Validierungsfehler([fehler_eintrag(["body", feld], "Das Passwort muss 12 bis 1024 Zeichen lang sein.")])

    PW = S("str", pflicht=True, min_len=1, max_len=4096)

    @endpunkt("GET", "/api/anmeldung")
    async def anmeldung_status(request: Request):
        token = cookie_token(request.scope) if config.anmeldung else None
        sitzung = await run_in_threadpool(anmeldedienst.sitzung_pruefen, token) if token else None
        return await lesen(lambda con: _status(con, sitzung, token))

    @endpunkt("POST", "/api/anmeldung")
    async def anmelden(request: Request):
        _abgeschaltet()
        d = await koerper(request, {"passwort": PW})

        def ausfuehren(con):
            jetzt = time.time()
            if not anmeldedienst.eingerichtet(con):
                raise ApiFehler(409, "nicht_eingerichtet", "Kontor ist noch nicht eingerichtet.")
            _gesperrt(con, jetzt)
            ok = anm.passwort_pruefen(d["passwort"], anmeldedienst.passwort_hash_lesen(con) or "")
            with db.transaktion(con):
                if not ok:
                    anmeldedienst.fehlversuch(con, jetzt, _client(request))
                    return None
                anmeldedienst.erfolg(con)
                ergebnis = _neue_sitzung(con, jetzt)
            if sync.geheimnisse.gesperrt(con):
                sync.geheimnisse.entsperren(con, d["passwort"])  # D-129: Login entsperrt die Geheimnisse
            sitzung_mitgeben(con, ergebnis[0])
            with db.transaktion(con):   # D-345: Sitzung an das Gerät binden, das Passwort öffnet es
                geraetesperre.nach_anmeldung(con, anm.token_hash(ergebnis[0]),
                                             cookie_wert(request.scope, geraetesperre.COOKIE))
            return ergebnis

        ergebnis = await _mit_antwort(ausfuehren)
        if isinstance(ergebnis, Response):
            return ergebnis
        if ergebnis is None:
            return fehler_antwort(401, "anmeldung_fehlgeschlagen", "Das Passwort ist falsch.", {})
        token, st = ergebnis
        return JSONResponse(st, headers={"Set-Cookie": _cookie(request, token)})

    @endpunkt("POST", "/api/anmeldung/einrichten")
    async def einrichten(request: Request):
        _abgeschaltet()
        d = await koerper(request, {"einrichtungscode": S("str", pflicht=True, min_len=1, max_len=64),
                                    "passwort": PW})
        _pw_regel(d["passwort"], "passwort")

        def ausfuehren(con):
            jetzt = time.time()
            if anmeldedienst.eingerichtet(con):
                raise ApiFehler(409, "bereits_eingerichtet", "Kontor ist bereits eingerichtet.")
            _gesperrt(con, jetzt)
            ok = anmeldedienst.einrichtungscode_stimmt(d["einrichtungscode"])
            neu = anm.passwort_hash(d["passwort"]) if ok else None
            with db.transaktion(con):
                if not ok:
                    anmeldedienst.fehlversuch(con, jetzt, _client(request))
                    return None
                anmeldedienst.einrichten(con, neu)
                ergebnis = _neue_sitzung(con, jetzt)
            anm.einrichtungsdatei(config).unlink(missing_ok=True)
            return ergebnis

        ergebnis = await _mit_antwort(ausfuehren)
        if isinstance(ergebnis, Response):
            return ergebnis
        if ergebnis is None:
            return fehler_antwort(403, "einrichtungscode_ungueltig", "Der Einrichtungscode ist falsch.", {})
        token, st = ergebnis
        return JSONResponse(st, headers={"Set-Cookie": _cookie(request, token)})

    @endpunkt("POST", "/api/anmeldung/abmelden", 204)
    async def abmelden(request: Request):
        _abgeschaltet()
        token = request.scope.get("state", {}).get("kontor_sitzung")
        if token:
            await run_in_threadpool(anmeldedienst.abmelden, token)
        return Response(status_code=204, headers={"Set-Cookie": _cookie(request, "", loeschen=True)})

    @endpunkt("PUT", "/api/anmeldung/passwort")
    async def passwort_aendern(request: Request):
        _abgeschaltet()
        d = await koerper(request, {"altes_passwort": PW, "neues_passwort": PW})
        _pw_regel(d["neues_passwort"], "neues_passwort")
        token = request.scope["state"]["kontor_sitzung"]
        zeiten = request.scope["state"]["kontor_sitzung_zeiten"]

        def ausfuehren(con):
            jetzt = time.time()
            _gesperrt(con, jetzt)
            ok = anm.passwort_pruefen(d["altes_passwort"], anmeldedienst.passwort_hash_lesen(con) or "")
            neu = anm.passwort_hash(d["neues_passwort"]) if ok else None
            if ok and sync.geheimnisse.gesperrt(con):
                sync.geheimnisse.entsperren(con, d["altes_passwort"])
            with db.transaktion(con):
                if not ok:
                    anmeldedienst.fehlversuch(con, jetzt, _client(request))
                    return None
                anmeldedienst.neues_passwort(con, neu, token)
                sync.geheimnisse.neu_verpacken(con, d["neues_passwort"])  # D-129
            return _status(con, zeiten, token)

        ergebnis = await _mit_antwort(ausfuehren)
        if isinstance(ergebnis, Response):
            return ergebnis
        if ergebnis is None:
            return fehler_antwort(403, "anmeldung_fehlgeschlagen", "Das bisherige Passwort ist falsch.", {})
        return ergebnis

    # ------------------------------------------------ D-345: Sperr-PIN je Gerät (geraetesperre.md)
    PIN_KOERPER = {"pin": S("str", pflicht=True, min_len=0, max_len=16)}

    def _geraet_cookie(request: Request, kennung: str) -> str:
        secure = config.sitzung_cookie_secure
        if secure is None:
            secure = ist_https(request.scope)
        return (f"{geraetesperre.COOKIE}={kennung}; HttpOnly; SameSite=Strict; Path=/; "
                f"Max-Age={geraetesperre.COOKIE_DAUER}" + ("; Secure" if secure else ""))

    def _eigene(request: Request) -> str:
        return anm.token_hash(request.scope["state"]["kontor_sitzung"])

    @endpunkt("GET", "/api/geraet")
    async def geraet_status(request: Request):
        token = request.scope.get("state", {}).get("kontor_sitzung")
        return await lesen(lambda con: geraetesperre.status(
            con, anm.token_hash(token) if token else None, verfuegbar=bool(config.anmeldung)))

    @endpunkt("PUT", "/api/geraet/pin")
    async def geraet_pin_setzen(request: Request):
        _abgeschaltet()
        d = await koerper(request, PIN_KOERPER)
        h = _eigene(request)

        def ausfuehren(con):
            with db.transaktion(con):
                neu = geraetesperre.pin_setzen(con, h, d["pin"], cookie_wert(request.scope, geraetesperre.COOKIE))
            return neu, geraetesperre.status(con, h)
        neu, st = await lesen(ausfuehren)
        return JSONResponse(st, headers={"Set-Cookie": _geraet_cookie(request, neu)} if neu else None)

    @endpunkt("DELETE", "/api/geraet/pin")
    async def geraet_pin_entfernen(request: Request):
        _abgeschaltet()
        h = _eigene(request)

        def ausfuehren(con):
            with db.transaktion(con):
                geraetesperre.pin_entfernen(con, h)
            return geraetesperre.status(con, h)
        return await lesen(ausfuehren)

    async def _am_geraet(request: Request, f: Callable, *args) -> dict:
        _abgeschaltet()
        h = _eigene(request)

        def ausfuehren(con):
            with db.transaktion(con):
                f(con, h, *args)
            return geraetesperre.status(con, h)
        return await lesen(ausfuehren)

    # D-367: Datenschutz-PIN und der Knopf in den Datenschutzmodus (datenschutz.md)
    @endpunkt("PUT", "/api/geraet/datenschutz-pin")
    async def geraet_datenschutz_pin_setzen(request: Request):
        d = await koerper(request, PIN_KOERPER)
        return await _am_geraet(request, geraetesperre.datenschutz_pin_setzen, d["pin"])

    @endpunkt("DELETE", "/api/geraet/datenschutz-pin")
    async def geraet_datenschutz_pin_entfernen(request: Request):
        return await _am_geraet(request, geraetesperre.datenschutz_pin_entfernen)

    @endpunkt("POST", "/api/geraet/datenschutz")
    async def geraet_datenschutz_ein(request: Request):
        return await _am_geraet(request, geraetesperre.datenschutz_ein)

    @endpunkt("POST", "/api/geraet/entsperren")
    async def geraet_entsperren(request: Request):
        _abgeschaltet()
        d = await koerper(request, PIN_KOERPER)
        h = _eigene(request)

        def ausfuehren(con):
            with db.transaktion(con):
                ergebnis = geraetesperre.entsperren(con, h, d["pin"])
                if ergebnis == "abgemeldet":
                    anm._sitzungsschluessel_loeschen(con, nur_verwaiste=True)
            return ergebnis, geraetesperre.status(con, h)
        ergebnis, st = await lesen(ausfuehren)
        if ergebnis == "falsch":
            return fehler_antwort(403, "pin_falsch", "Die Sperr-PIN ist falsch.",
                                  {"versuche_uebrig": st["versuche_uebrig"]})
        if ergebnis == "abgemeldet":
            antwort = fehler_antwort(401, "geraet_abgemeldet", "Zu viele falsche Sperr-PINs: Dieses Gerät ist "
                                     "abgemeldet. Bitte mit dem Haushaltspasswort neu anmelden.", {})
            antwort.headers["Set-Cookie"] = _cookie(request, "", loeschen=True)
            return antwort
        return st

    @endpunkt("POST", "/api/geraet/pin/vergessen")
    async def geraet_pin_vergessen(request: Request):
        _abgeschaltet()
        d = await koerper(request, {"passwort": PW, **PIN_KOERPER})
        geraetesperre.pin_pruefen_format(d["pin"])
        h = _eigene(request)

        def ausfuehren(con):
            jetzt = time.time()
            _gesperrt(con, jetzt)   # Bremse wie bei der Anmeldung (sicherheit.md 4.5)
            ok = anm.passwort_pruefen(d["passwort"], anmeldedienst.passwort_hash_lesen(con) or "")
            with db.transaktion(con):
                if not ok:
                    anmeldedienst.fehlversuch(con, jetzt, _client(request))
                    return None
                anmeldedienst.erfolg(con)
                geraetesperre.vergessen(con, h, d["pin"])
            if sync.geheimnisse.gesperrt(con):
                sync.geheimnisse.entsperren(con, d["passwort"])
            return geraetesperre.status(con, h)

        ergebnis = await _mit_antwort(ausfuehren)
        if ergebnis is None:
            return fehler_antwort(403, "anmeldung_fehlgeschlagen", "Das Haushaltspasswort ist falsch.", {})
        return ergebnis

    @endpunkt("POST", "/api/geraet/hintergrund", 204)
    async def geraet_hintergrund(request: Request):
        _abgeschaltet()
        h = _eigene(request)

        def ausfuehren(con):
            with db.transaktion(con):
                geraetesperre.hintergrund(con, h)
        await lesen(ausfuehren)
        return Response(status_code=204)

    @endpunkt("POST", "/api/geraet/vordergrund")
    async def geraet_vordergrund(request: Request):
        _abgeschaltet()
        h = _eigene(request)

        def ausfuehren(con):
            with db.transaktion(con):
                geraetesperre.vordergrund(con, h)
            return geraetesperre.status(con, h)
        return await lesen(ausfuehren)

    async def _mit_antwort(f):
        try:
            return await lesen(f)
        except _Antwort as a:
            return a.antwort

    # ------------------------------------------------ M7: Gesundheitsprüfung (betrieb.md 6)
    @endpunkt("GET", "/api/gesundheit")
    async def gesundheit(request: Request):
        def pruefen():
            try:
                con = db.verbinde_lesend(pfad)
                try:
                    con.execute("SELECT 1 FROM meta LIMIT 1").fetchall()
                finally:
                    con.close()
                return True
            except Exception:  # noqa: BLE001
                return False
        if not await run_in_threadpool(pruefen):
            return fehler_antwort(503, "nicht_bereit", "Die Datenbank antwortet nicht.")
        return {"status": "ok", "version": __version__}

    # ---------------------------------------------------- Weboberfläche
    index = _index_html(config)

    @app.get("/anmelden", include_in_schema=False)
    async def anmeldeseite(request: Request):
        if not config.anmeldung:
            return Response(status_code=303, headers={"Location": "/"})
        token = cookie_token(request.scope)
        if token and await run_in_threadpool(anmeldedienst.sitzung_pruefen, token):
            return Response(status_code=303, headers={"Location": "/"})
        eingerichtet = await run_in_threadpool(anmeldedienst.eingerichtet)
        return HTMLResponse(_anmelde_html(config, eingerichtet), headers={"Cache-Control": "no-store"})

    huelle_koepfe = {"Cache-Control": "no-store"}

    @app.get("/sw.js", include_in_schema=False)
    async def service_worker():
        # oberflaeche.md 18 (E-146): Bereich "/", geschützt wie jede Seite, nie lange zwischengespeichert.
        return Response((WEB / "sw.js").read_bytes(), media_type="text/javascript",
                        headers={"Cache-Control": "no-cache"})

    @app.get("/oeffentlich/manifest.webmanifest", include_in_schema=False)
    async def manifest(request: Request):
        daten = (WEB / "oeffentlich" / "manifest.webmanifest").read_bytes()
        if config.mock_modus:   # D-286: die Testinstanz heißt und färbt sich anders, auch als installierte Anwendung
            m = json.loads(daten)
            m.update(name=TEST_NAME, short_name=TEST_NAME, theme_color=TEST_FARBE)
            daten = json.dumps(m, ensure_ascii=False, indent=2).encode("utf-8")
        return _statisch(request, daten, "application/manifest+json")

    if config.mock_modus:
        # D-286: eigene Symbole unter denselben Adressen (Hülle, Manifest und Service Worker bleiben, wie sie sind);
        # vor dem Verzeichnis der statischen Dateien angemeldet
        def symbol_route(name: str, typ: str):
            async def symbol(request: Request):
                return _statisch(request, (WEB / "oeffentlich" / ("testinstanz-" + name)).read_bytes(), typ)
            return symbol

        for name, typ in TEST_SYMBOLE.items():
            app.add_api_route("/oeffentlich/" + name, symbol_route(name, typ), methods=["GET"], include_in_schema=False)

    app.mount("/oeffentlich", StaticFiles(directory=str(WEB / "oeffentlich")), name="oeffentlich")

    async def oberflaeche(request: Request):
        # oberflaeche.md 2/3: jede Route der Oberfläche liefert dieselbe Hülle (auch mit Abfrage). Andere Pfade
        # außerhalb von /api/ liefern 404 (sicherheit.md 7.2); der Pfad erscheint nicht in der Antwort.
        return HTMLResponse(index, headers=huelle_koepfe)

    for route in SPA_ROUTEN:
        app.add_api_route(route, oberflaeche, methods=["GET"], include_in_schema=False)

    return app


__all__ = ["create_app", "BETRAG_MAX"]
