"""Eigene Tests von kontor-app; gemeinsame Fixtures, Marker und Zeitbudget (tests/README.md)."""

from __future__ import annotations

import os
import gzip
import tempfile
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kontor.app import create_app
from kontor.config import KontorConfig

from kontor import db as _db, version as _version

# ---------------------------------------------------------------------------------------------------------------
# Tempo: Starlettes TestClient startet sonst für jede einzelne Anfrage einen Thread mit eigener Ereignisschleife
# (rund die Hälfte der Laufzeit einer Anfrage, tests/README.md). Alle Clients eines Testprozesses teilen sich
# deshalb eine Schleife; ``with TestClient(app)`` (Lifespan) benutzt weiter seine eigene.
_PORTAL = None
_client_init = TestClient.__init__


def _gemeinsames_portal():
    global _PORTAL
    if _PORTAL is None:
        import atexit

        import anyio.from_thread

        cm = anyio.from_thread.start_blocking_portal(backend="asyncio")
        _PORTAL = cm.__enter__()
        atexit.register(cm.__exit__, None, None, None)
    return _PORTAL


def _init_mit_portal(self, *args, **kw):
    _client_init(self, *args, **kw)
    self.portal = _gemeinsames_portal()


TestClient.__init__ = _init_mit_portal

# Eine neue Datenbank anzulegen dauert rund 50 ms (Schema mit allen Tabellen), fast die Hälfte der Core-Tests. Fehlt die
# Datei noch, beginnt sie deshalb als Kopie einer einmal je Prozess echt angelegten, leeren Datenbank; danach läuft
# ``schema_anlegen`` wie im Betrieb darüber. Vorhandene Dateien (Migrationstests) bleiben unberührt.
_schema_echt = _db.schema_anlegen
_VORLAGE: list[bytes] = []


def _schema_aus_vorlage(pfad):
    pfad = Path(pfad)
    if not pfad.exists() and pfad.parent.is_dir():
        if not _VORLAGE:
            with tempfile.TemporaryDirectory() as ordner:
                _schema_echt(Path(ordner) / "vorlage.sqlite3")
                _VORLAGE.append((Path(ordner) / "vorlage.sqlite3").read_bytes())
        pfad.write_bytes(_VORLAGE[0])
    _schema_echt(pfad)


_db.schema_anlegen = _schema_aus_vorlage

# Die Testdatenbanken überleben keinen Stromausfall und müssen es nicht: ohne Warten auf den Datenträger (fsync) hängt
# die Dauer der Core-Tests nicht mehr vom Datenträger des Runners ab (D-361). Inhalt und Transaktionen bleiben gleich.
_verbinde_echt = _db.verbinde


def _verbinde_ohne_fsync(*args, **kw):
    con = _verbinde_echt(*args, **kw)
    con.execute("PRAGMA synchronous = OFF")
    return con


_db.verbinde = _verbinde_ohne_fsync

# Die Tests hängen nicht vom Git-Branch des Checkouts ab: Ohne ausdrücklichen Startpfad meldet ``version.zweig``
# keinen Branch (wie auf main bzw. in einem Release). Tests des Branch-Hinweises setzen ihn selbst.
_zweig_echt = _version.zweig
_version.zweig = lambda start=None: _zweig_echt(start) if start is not None else None

KMY_KOPF = '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE KMYMONEY-FILE>\n'


def kmy(konten: str = "", payees: str = "", tags: str = "", transaktionen: str = "", gz: bool = True) -> bytes:
    """Baut eine kleine synthetische KMyMoney-Datei."""
    xml = (KMY_KOPF + "<KMYMONEY-FILE>"
           f"<PAYEES>{payees}</PAYEES><TAGS>{tags}</TAGS>"
           '<ACCOUNTS><ACCOUNT id="AStd::Asset" name="Anlage" type="9" parentaccount="" currency="EUR"/>'
           '<ACCOUNT id="AStd::Expense" name="Ausgabe" type="13" parentaccount="" currency="EUR"/>'
           f"{konten}</ACCOUNTS><TRANSACTIONS>{transaktionen}</TRANSACTIONS></KMYMONEY-FILE>").encode("utf-8")
    return gzip.compress(xml, mtime=0) if gz else xml


GIRO = ('<ACCOUNT id="A1" name="Giro" type="1" parentaccount="AStd::Asset" currency="EUR">'
        '<KEYVALUEPAIRS><PAIR key="iban" value="DE57 0000 0000 0532 0130 00"/></KEYVALUEPAIRS></ACCOUNT>'
        '<ACCOUNT id="A2" name="Lebensmittel" type="13" parentaccount="AStd::Expense" currency="EUR"/>')


def transaktion(tid: str, datum: str, *splits: tuple[str, str], memo: str = "") -> str:
    s = "".join(f'<SPLIT account="{k}" value="{v}" memo=""/>' for k, v in splits)
    return f'<TRANSACTION id="{tid}" postdate="{datum}" memo="{memo}" commodity="EUR"><SPLITS>{s}</SPLITS></TRANSACTION>'


@pytest.fixture
def config(tmp_path: Path) -> KontorConfig:
    return KontorConfig(datenbank=tmp_path / "kontor.sqlite3")


@pytest.fixture
def client(config) -> TestClient:
    return TestClient(create_app(config))


@pytest.fixture(scope="session")
def auslieferung(tmp_path_factory) -> TestClient:
    """Eine App für den ganzen Lauf, nur zum Lesen ausgelieferter Dateien (Hülle, Stile, Module). Spart den Aufbau
    einer App je Test (rund 0,2 s); Tests mit Anfragen an den Buchbestand nehmen ``client``."""
    return TestClient(create_app(KontorConfig(datenbank=tmp_path_factory.mktemp("auslieferung") / "kontor.sqlite3")))


@pytest.fixture
def mock_client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(KontorConfig(datenbank=tmp_path / "kontor.sqlite3", mock_modus=True)))


# ---------------------------------------------------------------------------------------------------------------
# Marker und Zeitbudget (tests/README.md): tests/core = ``core`` (Entwicklungsschleife, zusammen höchstens
# CORE_BUDGET_SEKUNDEN), tests/test_browser*.py = ``browser`` (eigener CI-Job).
CORE_BUDGET_SEKUNDEN = 30.0
CORE_GRENZE_SEKUNDEN = CORE_BUDGET_SEKUNDEN * 1.5   # D-373: dazwischen nur eine Warnung, ab hier schlägt der Lauf fehl
_core_dauer: dict[str, float] = {}


def pytest_addoption(parser):
    parser.addoption("--teil", default=None, metavar="K/N",
                     help="nur den K-ten von N etwa gleich großen Teilen ausführen (CI: parallele Jobs, wie gesamt-tests)")


def _teil_waehlen(config, items):
    """Aufteilung nach der Prüfsumme der Knoten-ID, unabhängig von der Reihenfolge."""
    wert = config.getoption("teil")
    if not wert:
        return
    k, _, n = wert.partition("/")
    if not (k.isdecimal() and n.isdecimal() and 1 <= int(k) <= int(n)):
        raise pytest.UsageError("--teil erwartet K/N mit 1 <= K <= N, z. B. 1/2")
    drin = [zlib.crc32(i.nodeid.encode("utf-8")) % int(n) == int(k) - 1 for i in items]
    config.hook.pytest_deselected(items=[i for i, d in zip(items, drin, strict=True) if not d])
    items[:] = [i for i, d in zip(items, drin, strict=True) if d]


def pytest_collection_modifyitems(config, items):
    _teil_waehlen(config, items)
    core = Path(__file__).parent / "core"
    for item in items:
        pfad = Path(str(item.fspath))
        if core in pfad.parents:
            item.add_marker(pytest.mark.core)
        if pfad.name.startswith("test_browser"):
            item.add_marker(pytest.mark.browser)


def pytest_runtest_logreport(report):
    if report.skipped:
        _uebersprungen.append(report.nodeid)
    if "/core/" in report.nodeid.replace("\\", "/"):
        _core_dauer[report.nodeid] = _core_dauer.get(report.nodeid, 0.0) + report.duration


def core_zeit(summe: float) -> str:
    """Urteil zur Laufzeit der Core-Tests: ``ok``, ``warnung`` (über dem Limit, höchstens um die Hälfte) oder ``fehler`` (D-373)."""
    if summe <= CORE_BUDGET_SEKUNDEN:
        return "ok"
    return "warnung" if summe < CORE_GRENZE_SEKUNDEN else "fehler"


def pytest_sessionfinish(session, exitstatus):
    summe = sum(_core_dauer.values())
    urteil = core_zeit(summe)
    if urteil != "ok" and getattr(session.config, "workerinput", None) is None:
        langsam = sorted(_core_dauer.items(), key=lambda x: -x[1])[:5]
        text = (f"Core-Tests über dem Zeitbudget: {summe:.1f} s statt höchstens {CORE_BUDGET_SEKUNDEN:.0f} s "
                f"(Fehler ab {CORE_GRENZE_SEKUNDEN:.0f} s). Jetzt kürzen oder verschieben. "
                "Langsamste: " + ", ".join(f"{n.split('::')[-1]} {d:.1f} s" for n, d in langsam))
        # In der CI als Hinweis am Lauf, sonst ginge die Warnung in einem grünen Lauf unter
        print("\n" + (f"::warning title=Zeitbudget der Core-Tests::{text}" if os.environ.get("GITHUB_ACTIONS") == "true" else text))
        if urteil == "fehler" and session.exitstatus == 0:
            session.exitstatus = 1
    _pflicht_pruefen(session)


# ---------------------------------------------------------------------------------------------------------------
# Browser-Job der CI: Mit KONTOR_TESTS_BROWSER_PFLICHT=1 ist ein übersprungener Test ein Fehler, damit ein
# fehlender Browser nicht unbemerkt alle Browsertests ausfallen lässt.
_uebersprungen: list[str] = []


def _pflicht() -> bool:
    import os
    return os.environ.get("KONTOR_TESTS_BROWSER_PFLICHT") == "1"


def pytest_collectreport(report):
    if report.skipped:
        _uebersprungen.append(report.nodeid)


def _pflicht_pruefen(session):
    if _pflicht() and _uebersprungen and getattr(session.config, "workerinput", None) is None:
        print(f"\nKONTOR_TESTS_BROWSER_PFLICHT: {len(_uebersprungen)} Tests übersprungen, z. B. {_uebersprungen[0]}")
        if session.exitstatus == 0:
            session.exitstatus = 1
