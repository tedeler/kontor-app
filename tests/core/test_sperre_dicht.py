"""Core-Test Feature `sperre-dicht` (D-351): Hat das Gerät eine Sperr-PIN, ist die Anwendung schon beim ersten
Zeichnen der Hülle verdeckt – bevor ein Modul läuft und bevor der Server geantwortet hat. Der Merker im Browser
trägt nur „PIN vorhanden“ und die Frist, nie die PIN. Das Verhalten im Browser prüft
`tests/test_browser_sperre_dicht.py`."""

from __future__ import annotations

import re


def test_huelle_verdeckt_vor_dem_ersten_zeichnen(auslieferung):
    huelle = auslieferung.get("/").text
    skript = '<script src="/oeffentlich/thema.js"></script>'
    # blockierendes Skript im Kopf, vor dem Stylesheet und vor dem Modul der Anwendung
    assert huelle.index(skript) < huelle.index('<link rel="stylesheet"') < huelle.index('<script type="module"')

    js = auslieferung.get("/oeffentlich/thema.js").text
    assert '"kontor.geraet"' in js            # derselbe Merker wie in app/haupt.js
    assert "dataset.geraet" in js and '"verdeckt"' in js

    css = auslieferung.get("/oeffentlich/app.css").text
    # verdeckt: die Anwendung wird nicht gezeichnet (nicht nur überdeckt)
    regel = re.search(r'html\[data-geraet="verdeckt"\]\s+#app\s*\{([^}]*)\}', css)
    assert regel and "visibility: hidden" in regel.group(1)

