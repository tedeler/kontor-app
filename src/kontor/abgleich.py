"""Mail-Abgleich als protokollierte Änderung (D-128): erkennen → automatisch zuordnen → Überfällige melden.

Läuft nach jedem Mail-Abruf, nach jedem Synchronisationslauf und in jedem Planer-Takt, nur mit
``mail_abgleich``. Erzeugt genau dann eine Änderung (Quelle ``mail``), wenn sich der Buchbestand ändert.
"""

from __future__ import annotations

import datetime as dt
import logging
import threading

from . import anbieter, bestellmail, db, erwartung, protokoll
from .config import KontorConfig

log = logging.getLogger("kontor.abgleich")
_SPERRE = threading.Lock()


def nach_ereignis(config: KontorConfig, jetzt: dt.datetime) -> None:
    """Nach jedem Mail-Abruf und jedem Synchronisationslauf: erst erwartete Zahlungen (hängen ihre Mails selbst
    an), dann Mails über die Amazon-Bestellnummer (D-208, überspringt schon Angehängtes)."""
    laufen(config, jetzt)
    bestellmail.laufen(config, jetzt)


def _geplante(config: KontorConfig, jetzt: dt.datetime) -> dict | None:
    """Ohne Mail-Abgleich (D-359): nur von Hand geplante Zahlungen zuordnen und Überfällige melden."""
    zeit = jetzt.astimezone(dt.timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    erg = {"neu": 0, "ergaenzt": 0, "storniert": 0, "zugeordnet": 0, "gemeldet": 0}
    with _SPERRE:
        con = db.verbinde(config.aktive_datenbank)
        try:
            if con.execute("SELECT 1 FROM erwartung WHERE grund = 'manuell' AND zustand = 'offen'").fetchone() is None:
                return erg
            with protokoll.protokolliert(con, "sync", "erwartung_zuordnen", zeit):
                erg["zugeordnet"] = erwartung.automatisch_zuordnen(con, zeit, nur_geplante=True)
            with db.transaktion(con):
                erg["gemeldet"] = erwartung.ueberfaellige_melden(con, jetzt.date().isoformat(), zeit, nur_geplante=True)
            return erg
        except Exception:  # noqa: BLE001 - darf Abruf, Lauf und Planer nie scheitern lassen (wie der Mail-Abgleich)
            log.exception("Zuordnen geplanter Zahlungen fehlgeschlagen")
            return None
        finally:
            con.close()


def laufen(config: KontorConfig, jetzt: dt.datetime) -> dict | None:
    if not config.mail_abgleich:
        return _geplante(config, jetzt)
    anbieter.einrichten(config.anbieter_verzeichnis)
    zeit = jetzt.astimezone(dt.timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    heute = jetzt.date().isoformat()
    with _SPERRE:
        con = db.verbinde(config.aktive_datenbank)
        try:
            erg: dict = {}
            with protokoll.protokolliert(con, "mail", "erwartung_erkennen", zeit):
                erg = erwartung.erkennen(con, config.mail_abgleich_frist_tage, zeit)
                erg["zugeordnet"] = erwartung.automatisch_zuordnen(con, zeit)
            with db.transaktion(con):
                erg["gemeldet"] = erwartung.ueberfaellige_melden(con, heute, zeit)
            return erg
        except Exception:  # noqa: BLE001 - der Abgleich darf Abruf, Lauf und Planer nie scheitern lassen
            log.exception("Mail-Abgleich fehlgeschlagen")
            return None
        finally:
            con.close()
