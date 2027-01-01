"""Randfälle aus `tests/core/test_demodaten.py` (dort zu viele für das Zeitbudget; Erwartungen unverändert)."""

# ruff: noqa: F811
from __future__ import annotations

from kontor.plugins import mock_daten

from .core.test_demodaten import HEUTE, demo  # noqa: F401 (Fixtures)


def test_mockdatei_ist_fuer_die_mock_plugins_lesbar(demo):
    daten = mock_daten.lade_datei(demo["mockdatei"])
    assert len(daten.konten) == 2 and len(daten.postfaecher) == 2
    # Es liegt schon Stoff für spätere Abrufe bereit (Umsätze und Mails nach dem Tag des Aufbaus)
    assert any(u.buchungstag > HEUTE for u in daten.umsaetze)
    assert any(m.empfangen.date() > HEUTE for m in daten.nachrichten)
