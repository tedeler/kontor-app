"""Core-Tests zu D-335: Beträge dürfen mathematische Ausdrücke sein (``app/betrag.js``, ``betragLesen``).

- Zahlen wie bisher: Dezimalkomma, Tausenderpunkte (``1.234,56``); neu auch Dezimalpunkt (``12.5``), wenn er keine
  Tausendergruppe bildet.
- Operatoren ``+ - * /``, Klammern, Vorzeichen, Punkt vor Strich; Leerzeichen erlaubt.
- Exakte Rechnung mit Brüchen, am Ende auf ganze Cent gerundet (halbe Cent vom Nullpunkt weg).
- Ungültig (``null``): Syntaxfehler, Division durch 0, Ergebnis außerhalb sicherer Ganzzahlen. Leer → ``""``.
- Die Oberfläche (Inline-Editor, Einzelheiten, Split-Dialog) benutzt ``betragLesen``.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

BETRAG = Path(__file__).resolve().parents[2] / "src/kontor/web/oeffentlich/app/betrag.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(not NODE, reason="node nicht installiert")


def lesen(texte):
    skript = (f"import('{BETRAG.as_uri()}').then(m => console.log(JSON.stringify("
              f"{json.dumps(texte)}.map(t => m.betragLesen(t)))))")
    aus = subprocess.run([NODE, "--input-type=module", "-e", skript], capture_output=True, text=True, check=True)
    return json.loads(aus.stdout)


FAELLE = {
    "": "",
    "  ": "",
    "12,34": 1234,
    "-12,34": -1234,
    "1.234,56": 123456,
    "12": 1200,
    "12,5": 1250,
    "12.5": 1250,
    "1.234": 123400,
    "10+5": 1500,
    "10 + 5,50": 1550,
    "100-30,25": 6975,
    "3*12,50": 3750,
    "2+3*4": 1400,
    "(2+3)*4": 2000,
    "-(2+3)": -500,
    "10/3": 333,
    "20/3": 667,
    "-20/3": -667,
    "0,005*1": 1,
    "0,1+0,2": 30,
    "100/4/5": 500,
    "1.000,00-1,5*2": 99700,
    "+5": 500,
    "--5": 500,
    "10/0": None,
    "abc": None,
    "1+": None,
    "(1+2": None,
    "1,2,3": None,
    "1 2": None,
    "12,34€": None,
    "99999999999999999999": None,
}


def test_ausdruecke():
    assert dict(zip(FAELLE, lesen(list(FAELLE)))) == FAELLE


def test_oberflaeche_benutzt_ausdruecke(auslieferung):
    kern = auslieferung.get("/oeffentlich/app/kern.js").text
    assert 'from "./betrag.js"' in kern
    assert auslieferung.get("/oeffentlich/app/betrag.js").status_code == 200
    assert "app/betrag.js" in auslieferung.get("/sw.js").text
    konto = auslieferung.get("/oeffentlich/app/konto.js").text
    assert "stift-betrag" in konto or 'stift("betrag"' in konto or "detailZeile(b, \"betrag\"" in konto
