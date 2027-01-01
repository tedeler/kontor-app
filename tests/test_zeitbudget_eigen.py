"""Zeitbudget der Core-Tests (D-373): über dem Limit nur eine Warnung, ab der Hälfte darüber ein Fehler."""

from __future__ import annotations

import pytest

from .conftest import core_zeit


@pytest.mark.parametrize("sekunden,urteil", [(0, "ok"), (30.0, "ok"), (30.1, "warnung"), (44.9, "warnung"), (45.0, "fehler")])
def test_urteil(sekunden, urteil):
    assert core_zeit(sekunden) == urteil
