"""Core-Tests Feature ``optik`` (D-362): Symbolsatz, Schriftgrößen und Eckenradien der Oberfläche bleiben einheitlich.
Geprüft werden nur die ausgelieferten Dateien, ohne Browser."""

from __future__ import annotations

import pathlib
import re

import kontor

WEB = pathlib.Path(kontor.__file__).parent / "web"
CSS = WEB / "oeffentlich" / "app.css"
SYMBOLE = WEB / "oeffentlich" / "symbole.css"
JS = sorted((WEB / "oeffentlich" / "app").glob("*.js"))
# Emojis und Zeichen, die je nach Gerät bunt oder gar nicht erscheinen. Pfeile und Haken im Fließtext sind Schrift.
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2630\u2318\u2699\u2709\u270e\u21c4\u2b12\u2b13\u25e7\u25e8\u2315\u26a0\ufe0f]")


def _ohne_kommentare(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(re.sub(r"(^|\s)//.*$", "", z) for z in text.splitlines())


def test_jedes_benutzte_symbol_ist_definiert_und_jedes_definierte_benutzt():
    definiert = set(re.findall(r"--sym-([a-z]+):", SYMBOLE.read_text(encoding="utf-8")))
    klassen = set(re.findall(r"\.sym-([a-z]+) \{ --sym: var\(--sym-\1\)", SYMBOLE.read_text(encoding="utf-8")))
    benutzt = set(re.findall(r"\bsym-([a-z]+)", (WEB / "index.html").read_text(encoding="utf-8")))
    benutzt |= set(re.findall(r"var\(--sym-([a-z]+)\)", CSS.read_text(encoding="utf-8")))
    for datei in JS:
        benutzt |= set(re.findall(r"\bsym\(\"([a-z]+)\"", datei.read_text(encoding="utf-8")))
    assert len(definiert) >= 30
    assert klassen == definiert
    assert benutzt == definiert


def test_keine_emojis_als_symbole():
    gefunden = {}
    for datei in [WEB / "index.html", CSS, *JS]:
        if datei.name == "teilen.js":  # der geteilte Text geht in fremde Messenger und behält seine Zeichen
            continue
        # „Strg/⌘“ in Hilfetexten ist die Beschriftung der Taste
        text = re.sub(r"(Strg/⌘|⌘\+K)", "", _ohne_kommentare(datei.read_text(encoding="utf-8")))
        if zeichen := EMOJI.findall(text):
            gefunden[datei.name] = zeichen
    assert gefunden == {}


def test_schriftgroessen_und_radien_nur_aus_der_skala():
    css = _ohne_kommentare(CSS.read_text(encoding="utf-8"))
    groessen = set(re.findall(r"font-size: *([^;}]+)", css))
    fremd = {g for g in groessen if not re.fullmatch(r"var\(--t-[a-z]+\)|0|15px|\.85em", g.strip())}
    assert fremd == set()
    radien = set(re.findall(r"border-radius: *([^;}]+)", css))
    teile = {t for r in radien for t in re.findall(r"var\(--[a-z-]+\)|\S+", r)}
    assert teile <= {"var(--radius)", "var(--radius-klein)", "var(--radius-karte)", "999px", "50%", "0"}


def test_symboldatei_wird_eingebunden_und_offline_vorgehalten():
    assert "/oeffentlich/symbole.css" in (WEB / "index.html").read_text(encoding="utf-8")
    assert '"/oeffentlich/symbole.css"' in (WEB / "sw.js").read_text(encoding="utf-8")
    assert "http" not in re.sub(r"http://www\.w3\.org/2000/svg", "", SYMBOLE.read_text(encoding="utf-8"))
