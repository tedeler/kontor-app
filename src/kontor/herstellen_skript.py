"""Skript ``kontor-herstellen.py`` für die Ordner der Sicherungspunkte (Feature ``herstellen-skript``, D-343).

Die Vorlage ``herstellen_vorlage.py`` braucht nur die Standardbibliothek; beim Ablegen setzt Kontor das Schema dieser
Version ein (Tabellen und Spalten der Sicherungsdatei, Schlüssel, Begleitzustand, Modus). Abgelegt wird im lokalen
Ordner der Punkte (bei jedem Speichern des Verzeichnisses, nur wenn sich der Text geändert hat) und vom Spiegel im
Ordner der Ablage auf dem Share (``sicherungspunkte.md`` 10).
"""

from __future__ import annotations

import functools
import os
import pathlib
import tempfile

from . import __version__, sicherung
from . import sicherungspunkte as sp
from .config import KontorConfig

NAME = "kontor-herstellen.py"
_PLATZHALTER = "SCHEMA: dict = {}\n"
_VORLAGE = pathlib.Path(__file__).with_name("herstellen_vorlage.py")


def schema(modus: str) -> dict:
    return {"format": sicherung.FORMAT, "formatversion": sicherung.FORMATVERSION,
            "schemaversion": sicherung.SCHEMAVERSION, "kontor_version": __version__, "modus": modus,
            "punkt_format": sp.FORMAT, "punkt_formatversion": sp.FORMATVERSION, "ddl": sicherung._ddl(),
            "spalten": {t: [s[0] for s in spalten] for t, spalten in sicherung.SPALTEN.items()},
            "schluessel": {t: list(i) for t, i in sp.SCHLUESSEL.items()}, "begleit": list(sp.BEGLEIT)}


@functools.lru_cache(maxsize=4)
def _text(modus: str) -> bytes:
    vorlage = _VORLAGE.read_text("utf-8")
    if vorlage.count(_PLATZHALTER) != 1:
        raise RuntimeError("Platzhalter der Vorlage fehlt")
    return vorlage.replace(_PLATZHALTER, f"SCHEMA: dict = {schema(modus)!r}\n").encode("utf-8")


def text(config: KontorConfig) -> bytes:
    return _text("mock" if config.mock_modus else "echt")


def ablegen(config: KontorConfig, ordner: pathlib.Path) -> None:
    """Skript in ``ordner`` schreiben, wenn es fehlt oder sich unterscheidet (atomar)."""
    daten = text(config)
    ziel = ordner / NAME
    try:
        if ziel.read_bytes() == daten:
            return
    except OSError:
        pass
    fd, tmp = tempfile.mkstemp(prefix=".neu-", dir=ordner)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(daten)
        os.chmod(tmp, 0o600)
        os.replace(tmp, ziel)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
