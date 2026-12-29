"""Core-Tests zum Feature „update-automatisch“ (D-365): regelmäßige Suche mit selbsttätigem Auftrag und das
Update-Programm mit Startprüfung und Rückfall. Ohne Netz, ohne systemd: Dienst, Paket und Befehle sind Attrappen."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3

import pytest

from kontor import aktualisierung as A
from kontor import version as versionsinfo
from kontor.config import KontorConfig
from kontor.fehler import KonfigurationsFehler
from kontor.validierung import ApiFehler

ALT = versionsinfo.VERSION
NEU = versionsinfo.naechste(ALT)
WHEEL = b"nur Testbytes"


@pytest.fixture(autouse=True)
def _ohne_benutzerwechsel(monkeypatch):
    """Auf einem Rechner mit dem Benutzer ``kontor`` gäbe das Update-Programm als root Rechte ab und käme nicht mehr an
    die Testordner."""
    def unbekannt(name):
        raise KeyError(name)
    monkeypatch.setattr(A.pwd, "getpwnam", unbekannt)


def _release(version=NEU):
    ma, mi = versionsinfo.zerlegen(version)
    name = f"kontor-{ma}.{mi}-py3-none-any.whl"
    return {"tag_name": f"v{version}", "html_url": "https://example.invalid/r",
            "assets": [{"name": name, "digest": "sha256:" + hashlib.sha256(WHEEL).hexdigest(),
                        "browser_download_url": f"https://example.invalid/{name}"}]}


# ------------------------------------------------------------------ Suche und selbsttätiger Auftrag


def _dienst(tmp_path, release=None, frei=lambda: None, **cfg):
    cfg = {"update_pruefen": True, "update_automatisch": True, "update_verzeichnis": tmp_path / "update", **cfg}
    return A.UpdateDienst(KontorConfig(datenbank=tmp_path / "k.sqlite3", **cfg), lambda url: release or _release(), frei)


def _auftrag(tmp_path):
    p = tmp_path / "update" / A.AUFTRAG
    return json.loads(p.read_text())["version"] if p.exists() else None


def test_takt_beauftragt_die_neue_version(tmp_path):
    d = _dienst(tmp_path)
    d.takt()
    assert _auftrag(tmp_path) == NEU
    d.takt()   # läuft schon: kein Fehler, kein zweiter Auftrag
    assert d.status()["laeuft"] is True


def test_takt_ohne_neue_version_oder_abgeschaltet(tmp_path):
    _dienst(tmp_path, _release(ALT)).takt()
    assert _auftrag(tmp_path) is None
    d = _dienst(tmp_path, update_automatisch=False)
    d.takt()
    assert _auftrag(tmp_path) is None and d.status()["verfuegbar"] is True


def test_takt_wartet_auf_laufenden_abruf(tmp_path):
    def belegt():
        raise ApiFehler(409, "sync_laeuft", "Es läuft gerade eine Synchronisation.")
    _dienst(tmp_path, frei=belegt).takt()
    assert _auftrag(tmp_path) is None
    _dienst(tmp_path).takt()
    assert _auftrag(tmp_path) == NEU


@pytest.mark.parametrize("zurueck, version, minuten, erwartet", [
    (True, NEU, 60 * 24 * 30, None),   # zurückgenommen: diese Version nie wieder von selbst
    (True, ALT, 1, NEU),               # eine spätere Version schon
    (False, NEU, 10, None),            # vorübergehender Fehler: erst nach einer Stunde
    (False, NEU, 61, NEU),
])
def test_takt_nach_fehlschlag(tmp_path, zurueck, version, minuten, erwartet):
    d = _dienst(tmp_path)
    zeit = (dt.datetime.now(dt.UTC) - dt.timedelta(minutes=minuten)).strftime("%Y-%m-%dT%H:%M:%SZ")
    (tmp_path / "update" / A.ERGEBNIS).write_text(json.dumps(
        {"version": version, "erfolg": False, "zurueckgenommen": zurueck, "meldung": "x", "zeit": zeit}))
    d.takt()
    assert _auftrag(tmp_path) == erwartet
    if erwartet is None:   # von Hand geht es weiterhin
        assert d.installieren(NEU)["laeuft"] is True


@pytest.mark.parametrize("zweig", [None, "feature/x"])
def test_seite_nennt_ihre_version_auch_auf_einem_branch(tmp_path, monkeypatch, zweig):
    """Auf einem Branch steht am Knopf „Über“ statt der Version; der Vergleich mit dem Server darf daran nicht hängen."""
    from fastapi.testclient import TestClient

    from kontor.app import create_app
    monkeypatch.setattr(versionsinfo, "zweig", lambda: zweig)
    seite = TestClient(create_app(KontorConfig(datenbank=tmp_path / "k.sqlite3"))).get("/").text
    assert seite.count(f'data-version="{ALT}"') == 1


def test_konfiguration():
    def aus(**env):
        return KontorConfig.from_env({"KONTOR_DATENBANK": "x", **env})
    c = aus(KONTOR_UPDATE_PRUEFEN="1")
    assert (c.update_automatisch, c.update_intervall_minuten) == (True, 5)
    assert aus(KONTOR_UPDATE_AUTOMATISCH="0").update_automatisch is False
    assert aus(KONTOR_UPDATE_INTERVALL_MINUTEN="30").update_intervall_minuten == 30
    assert aus(KONTOR_UPDATE_INTERVALL_STUNDEN="6").update_intervall_minuten == 360   # bisherige Umgebungsdateien
    for name, wert in (("MINUTEN", "4"), ("MINUTEN", "x"), ("STUNDEN", "0")):
        with pytest.raises(KonfigurationsFehler):
            aus(**{f"KONTOR_UPDATE_INTERVALL_{name}": wert})


# ------------------------------------------------------------------ Update-Programm


class Rechner:
    """Attrappe des Servers: venv als Ordner mit einer Versionsdatei, Datenbank und ein Dienst, der die Version
    ausführt, die beim Start im venv liegt."""

    def __init__(self, tmp_path, startet=(ALT, NEU), migriert=False, fehler=()):
        self.venv, self.db, self.verz = tmp_path / "venv", tmp_path / "k.sqlite3", tmp_path / "update"
        self.verz.mkdir()
        (self.venv / "bin").mkdir(parents=True)
        self.version.write_text(ALT)
        self.sql("CREATE TABLE meta (schluessel TEXT PRIMARY KEY, wert TEXT)", "CREATE TABLE b (x)",
                 "INSERT INTO meta VALUES ('schema_version', '1')", "INSERT INTO b VALUES ('alt')")
        self.startet, self.migriert, self.fehler, self.laeuft, self.befehle = startet, migriert, fehler, ALT, []
        (self.verz / A.AUFTRAG).write_text(json.dumps({"version": NEU}))

    @property
    def version(self):
        return self.venv / "version"

    def sql(self, *befehle):
        con = sqlite3.connect(self.db)
        with con:
            aus = [con.execute(b).fetchall() for b in befehle]
        con.close()
        return aus[-1]

    def befehl(self, args):
        kurz = " ".join(args[1:3]) if args[0] == "systemctl" else "pip"
        self.befehle.append(kurz)
        if kurz == "pip":
            self.version.write_text("halb installiert")
        if kurz in self.fehler:
            raise A.UpdateFehler("Befehl schlug fehl.")
        if kurz == "pip":
            self.version.write_text(NEU)
        elif kurz == "stop kontor.service":
            self.laeuft = None
        elif kurz == "start kontor.service":
            v = self.version.read_text()
            if v == NEU and self.migriert:
                self.sql("ALTER TABLE b ADD COLUMN y", "UPDATE b SET x = 'umgebaut'",
                         "UPDATE meta SET wert = '2'")
            elif v == NEU:
                self.sql("INSERT INTO b VALUES ('neu gebucht')")
            self.laeuft = v if v in self.startet else None
        elif kurz.startswith("show"):
            return f"ActiveState={'active' if self.laeuft else 'failed'}\nNRestarts=0\n"
        return ""

    def aktualisieren(self):
        erg = A.ausfuehren(self.verz, self.venv, "https://example.invalid/latest", self.db,
                           laden=lambda url: json.dumps(_release()).encode() if url.endswith("latest") else WHEEL,
                           befehl=self.befehl, gesund=lambda: self.laeuft, warten=lambda s: None)
        assert json.loads((self.verz / A.ERGEBNIS).read_text()) == erg
        assert not (self.verz / A.AUFTRAG).exists() and not (self.verz / A.LAEUFT).exists()
        # keine Kopien bleiben liegen (die Kopie der Datenbank enthält den ganzen Buchbestand)
        assert sorted(p.name for p in self.venv.parent.iterdir()) == ["k.sqlite3", "update", "venv"]
        return erg


def test_erfolg(tmp_path):
    r = Rechner(tmp_path, migriert=True)
    erg = r.aktualisieren()
    assert (erg["erfolg"], erg["zurueckgenommen"], r.laeuft) == (True, False, NEU)
    assert r.sql("SELECT x FROM b") == [("umgebaut",)]
    assert r.befehle[:4] == ["start kontor-sicherung.service", "pip", "stop kontor.service", "start kontor.service"]


def test_start_scheitert_nach_migration_programm_und_datenbank_zurueck(tmp_path):
    r = Rechner(tmp_path, startet=(ALT,), migriert=True)
    erg = r.aktualisieren()
    assert (erg["erfolg"], erg["zurueckgenommen"], r.laeuft, r.version.read_text()) == (False, True, ALT, ALT)
    assert NEU in erg["meldung"] and ALT in erg["meldung"]
    assert r.sql("SELECT * FROM b") == [("alt",)] and r.sql("SELECT wert FROM meta") == [("1",)]


def test_start_scheitert_ohne_umbau_behaelt_die_datenbank(tmp_path):
    """Hat die neue Version nichts umgebaut, bleibt die Datenbank stehen: Es geht nichts verloren."""
    r = Rechner(tmp_path, startet=(ALT,))
    assert r.aktualisieren()["zurueckgenommen"] is True and r.laeuft == ALT
    assert r.sql("SELECT x FROM b") == [("alt",), ("neu gebucht",)]


def test_installation_scheitert_ohne_unterbrechung(tmp_path):
    r = Rechner(tmp_path, fehler=("pip",))
    erg = r.aktualisieren()
    assert (erg["erfolg"], erg["zurueckgenommen"], r.version.read_text(), r.laeuft) == (False, False, ALT, ALT)
    assert "stop kontor.service" not in r.befehle


def test_sicherung_scheitert_nichts_wird_angefasst(tmp_path):
    r = Rechner(tmp_path, fehler=("start kontor-sicherung.service",))
    assert r.aktualisieren()["erfolg"] is False and r.befehle == ["start kontor-sicherung.service"]


def test_auch_die_alte_version_startet_nicht(tmp_path):
    r = Rechner(tmp_path, startet=())
    erg = r.aktualisieren()
    assert erg["zurueckgenommen"] is True and "journalctl" in erg["meldung"] and r.version.read_text() == ALT


def test_kopie_bleibt_wenn_das_zurueckholen_scheitert(tmp_path, monkeypatch):
    """Lässt sich die Datenbank nicht zurückholen, ist die Kopie das Einzige, was noch hilft: nie wegräumen, und die
    alte Version nicht auf den umgebauten Bestand loslassen."""
    def scheitert(self):
        raise A.UpdateFehler("kein Platz")
    monkeypatch.setattr(A.Datenbankstand, "zurueck", scheitert)
    r = Rechner(tmp_path, startet=(ALT,), migriert=True)
    erg = A.ausfuehren(r.verz, r.venv, "https://example.invalid/latest", r.db,
                       laden=lambda url: json.dumps(_release()).encode() if url.endswith("latest") else WHEEL,
                       befehl=r.befehl, gesund=lambda: r.laeuft, warten=lambda s: None)
    kopie = tmp_path / "k.sqlite3.vor-update"
    assert erg["zurueckgenommen"] is True and str(kopie) in erg["meldung"] and r.laeuft is None
    assert sqlite3.connect(kopie).execute("SELECT * FROM b").fetchall() == [("alt",)]


def test_abgebrochener_auftrag_blockiert_nicht_fuer_immer(tmp_path):
    """Nach einem Stromausfall mitten im Update bleibt ``laeuft.json`` liegen."""
    import os
    d = _dienst(tmp_path)
    p = tmp_path / "update" / A.LAEUFT
    p.write_text("{}")
    assert d.laeuft() is True
    os.utime(p, (0, 0))
    assert d.laeuft() is False
