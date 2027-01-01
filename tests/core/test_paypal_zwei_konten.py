"""Core-Tests zu zwei PayPal-Konten, deren Einzüge auf demselben Girokonto liegen (D-378, D-379).

Die Bankreferenz entscheidet, zu welchem PayPal-Konto eine Bankbuchung gehört – auch bei gleichem Betrag, Händler und Tag, in jeder
Reihenfolge des Einlesens und nach einer falschen Umbuchung.
"""

from __future__ import annotations

from .paypal_hilfen import ICH, Auszug
from .test_paypal import (  # noqa: F401
    _ablegen,
    _einlesen,
    _gegen,
    _konto,
    _lastschrift,
    _mit,
    _ok,
    _saldo,
    c,
)

DU = "du@example.invalid"
WAHL = [{"adresse": ICH, "name": "PayPal Ich"}, {"adresse": DU, "name": "PayPal Du"}]
REF = {11: "1000000000011", 21: "1000000000021", 31: "1000000000031", 41: "1000000000041"}


def _zweck(ref):
    return f"{ref}/PP.1234.PP/. LADEN, Ihr Einkauf bei LADEN End-to-End-Ref.: {ref} CORE"


def _auszuege(c):  # noqa: F811
    """Je Konto zwei gleiche Käufe an denselben Tagen."""
    ich = Auszug(adresse=ICH).kauf(10, "2026-03-03", 2199, "LADEN", ref=REF[11]).kauf(20, "2026-03-04", 2199, "LADEN", ref=REF[21])
    du = Auszug(adresse=DU).kauf(30, "2026-03-03", 2199, "LADEN", ref=REF[31]).kauf(40, "2026-03-04", 2199, "LADEN", ref=REF[41])
    return _ablegen(c, ich, "PayPal Ich"), _ablegen(c, du, "PayPal Du")


def _bank(c, gegen=None):  # noqa: F811
    """Die vier Einzüge auf dem Girokonto, bewusst in anderer Folge als in den Auszügen."""
    return {nr: _lastschrift(c, "2026-03-05", -2199, {gegen or c.kat["Kleidung"]: 2199}, zweck=_zweck(REF[nr])) for nr in (41, 21, 31, 11)}


def _pruefen(c, bank):  # noqa: F811
    ich, du = _konto(c, ICH), _konto(c, DU)
    assert ich != du
    for nr, pp in ((11, ich), (21, ich), (31, du), (41, du)):
        b, kauf = _mit(c, nr), _mit(c, nr - 1)
        assert b["id"] == bank[nr] and _gegen(b) == {c.giro: -2199, pp: 2199}
        assert kauf["kette"]["buchung_ids"] == sorted([b["id"], kauf["id"]])
    assert (_saldo(c, ich), _saldo(c, du)) == (0, 0)


def test_auf_das_falsche_konto_umgebucht(c):  # noqa: F811
    """Bankbuchungen, die schon auf einem der PayPal-Konten liegen, kommen über die Referenz auf das richtige."""
    ich, du = _auszuege(c)
    _einlesen(c, ich, du, konten=WAHL)
    bank = _bank(c, gegen=_konto(c, ICH))
    _einlesen(c, ich, du, konten=WAHL)
    _pruefen(c, bank)
    assert _einlesen(c, ich, du, konten=WAHL)["aenderung_id"] is None
