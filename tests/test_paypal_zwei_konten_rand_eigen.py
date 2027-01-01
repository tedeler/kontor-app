"""Randfälle aus `tests/core/test_paypal_zwei_konten.py` (dort zu viele für das Zeitbudget; Erwartungen unverändert)."""

# ruff: noqa: F811
from __future__ import annotations

import pytest

from .core.paypal_hilfen import ICH  # noqa: F401
from .core.test_paypal import (
    _einlesen,  # noqa: F401
    _gegen,  # noqa: F401
    _ok,  # noqa: F401
    c,  # noqa: F401
)
from .core.test_paypal_zwei_konten import (  # noqa: F401 (Fixtures)
    WAHL,
    _auszuege,
    _bank,
    _pruefen,
)


@pytest.mark.parametrize("folge", ["zusammen", "ich zuerst", "du zuerst"])
def test_gleiche_betraege_am_selben_tag(c, folge):  # noqa: F811
    bank = _bank(c)
    ich, du = _auszuege(c)
    if folge == "zusammen":
        e = _einlesen(c, ich, du, konten=WAHL)
        assert (e["umbuchungen"], e["zu_pruefen"], e["offen"]) == (4, 0, [])
    else:
        erst, dann = (ich, du) if folge == "ich zuerst" else (du, ich)
        e = _einlesen(c, erst, konten=[w for w in WAHL if (w["adresse"] == ICH) == (erst == ich)])
        # die Einzüge des anderen Kontos bleiben unberührt und werden genannt
        assert (e["umbuchungen"], e["zu_pruefen"], e["offen"]) == (2, 0, [])
        assert sum(_gegen(b) == {c.giro: -2199, c.kat["Kleidung"]: 2199} for b in (
            _ok(c.get(f"/api/buchungen/{i}")) for i in bank.values())) == 2
        e = _einlesen(c, dann, konten=[w for w in WAHL if (w["adresse"] == ICH) == (dann == ich)])
        assert (e["umbuchungen"], e["zu_pruefen"], e["offen"]) == (2, 0, [])
    _pruefen(c, bank)
