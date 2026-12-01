"""Robuste Kennzahlen (Median, MAD, robustes z) für Monatsbericht, Berichte und Verdachtsprüfung; dazu die
Verfahren der Berichte „Trends“, „Prognose“, „Muster“ und „Preise“ (D-340).

Die experimentelle Seite „Statistische Analyse“ (D-145) und ``GET /api/statistik`` sind entfallen (D-221); ihre
Aussagen stehen in den Berichten. Die robusten Kennzahlen rechnen in ganzen Cent ohne Gleitkommazahlen; die
Schätzer für D-340 intern mit Gleitkommazahlen, nach außen gerundet (ganze Cent, Promille).
"""

from __future__ import annotations

import math as _math
import random as _random
from collections.abc import Sequence as _Folge
from fractions import Fraction as _Fraction

AUSREISSER_HUNDERTSTEL = 350  # robustes z von 3,50
_ROBUST_Z = 14826  # 1,4826 · 10000
_ROBUST_N = 10000


def _median(werte: list[int]) -> int:
    s = sorted(werte)
    n = len(s)
    if n == 0:
        return 0
    if n % 2:
        return s[n // 2]
    return (s[n // 2 - 1] + s[n // 2]) // 2


def _mad(werte: list[int], mitte: int) -> int:
    return _median([abs(v - mitte) for v in werte]) if werte else 0


def _z_hundertstel(wert: int, mitte: int, mad: int) -> int | None:
    """Robustes z in Hundertsteln. ``None``, wenn die MAD 0 ist und der Wert abweicht."""
    if mad == 0:
        return 0 if wert == mitte else None
    skala = mad * _ROBUST_Z // _ROBUST_N
    if skala == 0:
        return 0 if wert == mitte else None
    return abs(wert - mitte) * 100 // skala


# ------------------------------------------------------------------ Verfahren der Berichte „statistik“ (D-340)
# Schätzer rechnen intern mit Gleitkommazahlen; nach außen gehen nur ganze Cent und Promille (gerundet). Beträge im
# Buchbestand bleiben davon unberührt.
MINDEST_MONATE = 18          # darunter keine Aussage zur Signifikanz
SAISON_MONATE = 36           # ab drei Jahren wird eine Saison geschätzt
ALPHA = 0.05                 # Signifikanzniveau


def _vorzeichen(x: float) -> int:
    return (x > 0) - (x < 0)


def mann_kendall(werte: list[int | float]) -> tuple[int, float, float]:
    """Mann-Kendall-Test auf monotonen Trend: Statistik S, z und zweiseitiges p (mit Korrektur für Bindungen)."""
    n = len(werte)
    s = sum(_vorzeichen(werte[j] - werte[i]) for i in range(n - 1) for j in range(i + 1, n))
    zaehl: dict = {}
    for w in werte:
        zaehl[w] = zaehl.get(w, 0) + 1
    var = (n * (n - 1) * (2 * n + 5) - sum(t * (t - 1) * (2 * t + 5) for t in zaehl.values())) / 18
    if var <= 0 or s == 0:
        return s, 0.0, 1.0
    z = (s - _vorzeichen(s)) / _math.sqrt(var)
    return s, z, _math.erfc(abs(z) / _math.sqrt(2))


def sen_steigung(werte: list[int | float]) -> float:
    """Theil-Sen-Schätzer: Median aller paarweisen Steigungen je Schritt."""
    n = len(werte)
    st = sorted((werte[j] - werte[i]) / (j - i) for i in range(n - 1) for j in range(i + 1, n))
    if not st:
        return 0.0
    m = len(st)
    return st[m // 2] if m % 2 else (st[m // 2 - 1] + st[m // 2]) / 2


def robuste_streuung(werte: list[float]) -> float:
    """Streuung aus der MAD der ersten Differenzen (unempfindlich gegen Stufen und Trends)."""
    d = [werte[i + 1] - werte[i] for i in range(len(werte) - 1)]
    if not d:
        return 0.0
    s = sorted(d)
    med = s[len(s) // 2]
    mad = sorted(abs(x - med) for x in d)[len(d) // 2]
    return 1.4826 * mad / _math.sqrt(2)


def _pelt(werte: list[float], mindest: int, strafe: float) -> tuple[list[int], float]:
    """Optimale Zerlegung in Abschnitte gleichen Niveaus (PELT); Anfänge der Abschnitte und Gesamtkosten."""
    n = len(werte)
    s1, s2 = [0.0], [0.0]
    for w in werte:
        s1.append(s1[-1] + w)
        s2.append(s2[-1] + w * w)

    def kosten(a: int, b: int) -> float:
        return s2[b] - s2[a] - (s1[b] - s1[a]) ** 2 / (b - a)

    unendlich = float("inf")
    f = [unendlich] * (n + 1)
    f[0] = -strafe
    letzte = [0] * (n + 1)
    kandidaten = [0]
    for t in range(mindest, n + 1):
        for s in kandidaten:
            if t - s >= mindest:
                v = f[s] + kosten(s, t) + strafe
                if v < f[t]:
                    f[t], letzte[t] = v, s
        kandidaten = [s for s in kandidaten if t - s < mindest or f[s] + kosten(s, t) <= f[t]]
        if t + mindest <= n:
            kandidaten.append(t)
    aus, t = [], n
    while t > 0:
        t = letzte[t]
        if t > 0:
            aus.append(t)
    return sorted(aus), f[n]


def brueche(werte: list[int | float], mindest: int = 4, faktor: float = 3.0) -> list[int]:
    """Strukturbrüche im Niveau mit PELT (Kosten: Quadratsumme um den Mittelwert, Strafe ``faktor``·σ²·ln n).

    Liefert die Indizes, an denen ein neuer Abschnitt beginnt; jeder Abschnitt hat mindestens ``mindest`` Werte.
    Ein gleichmäßiger Trend ist kein Bruch: Erklärt eine Gerade (Sen-Steigung, eine Strafe mehr) die Reihe besser,
    werden die Brüche in der um den Trend bereinigten Reihe gesucht.
    """
    n = len(werte)
    if n < 2 * mindest:
        return []
    roh = [float(w) for w in werte]
    mitte = sorted(abs(w) for w in roh)[n // 2]
    sigma = max(robuste_streuung(roh), 0.025 * mitte, 100.0)   # kleine Verschiebungen unter etwa 3 % sind kein Bruch
    strafe = faktor * sigma * sigma * _math.log(n)
    starts, kosten = _pelt(roh, mindest, strafe)
    steigung = sen_steigung(roh)
    if steigung:
        d_starts, d_kosten = _pelt([w - steigung * i for i, w in enumerate(roh)], mindest, strafe)
        if d_kosten + strafe < kosten:
            return d_starts
    return starts


def kaplan_meier(daten: list[tuple[int, bool]]) -> list[tuple[int, int]]:
    """Überlebenskurve nach Kaplan-Meier: (Dauer, Anteil in Promille, abgerundet) an jeder Dauer mit Ereignis.

    ``daten``: (Dauer, Ereignis eingetreten); ohne Ereignis ist die Beobachtung zensiert (läuft noch)."""
    s = _Fraction(1)
    aus = [(0, 1000)]
    for t in sorted({d for d, e in daten if e}):
        ereignisse = sum(1 for d, e in daten if e and d == t)
        risiko = sum(1 for d, _ in daten if d >= t)
        s *= 1 - _Fraction(ereignisse, risiko)
        aus.append((t, int(s * 1000)))
    return aus


def gini_promille(werte: list[int]) -> int:
    """Gini-Koeffizient nichtnegativer Werte in Promille (0 = alle gleich)."""
    x = sorted(werte)
    n, summe = len(x), sum(x)
    if n == 0 or summe <= 0:
        return 0
    return sum((2 * i - n + 1) * v for i, v in enumerate(x)) * 1000 // (n * summe)


def quantil(werte: _Folge[float], q: float) -> float:
    s = sorted(werte)
    if not s:
        return 0.0
    pos = q * (len(s) - 1)
    u = int(pos)
    o = min(u + 1, len(s) - 1)
    return s[u] + (s[o] - s[u]) * (pos - u)


# ------------------------------------------------------------------ Prognose: Holt-Winters bzw. Glättung
_DAEMPFUNG = 0.9


class _Modell:
    """Additives Holt-Winters mit gedämpftem Trend (Saison 12) oder – ohne Saison – Glättung mit gedämpftem Trend."""

    def __init__(self, werte: list[float], saison: bool, a: float, b: float, g: float):
        self.saison, self.a, self.b, self.g = saison, a, b, g
        if saison:
            l0 = sum(werte[:12]) / 12
            self.trend = (sum(werte[12:24]) / 12 - l0) / 12
            self.s = [w - l0 for w in werte[:12]]
            self.level = l0
            start = 12
        else:
            self.level, self.trend, self.s, start = werte[0], 0.0, [0.0] * 12, 1
        self.t = start
        self.fehler: list[float] = []
        for w in werte[start:]:
            self.fehler.append(self.schritt(w))

    def vorhersage(self) -> float:
        return self.level + _DAEMPFUNG * self.trend + (self.s[self.t % 12] if self.saison else 0.0)

    def schritt(self, w: float) -> float:
        p = self.vorhersage()
        e = w - p
        alt_level = self.level
        self.level = alt_level + _DAEMPFUNG * self.trend + self.a * e
        self.trend = _DAEMPFUNG * self.trend + self.a * self.b * e
        if self.saison:
            self.s[self.t % 12] += self.g * (1 - self.a) * e
        self.t += 1
        return e

    def kopie(self) -> "_Modell":
        m = object.__new__(_Modell)
        m.__dict__.update(self.__dict__)
        m.s = list(self.s)
        return m


def _anpassen(werte: list[float]) -> _Modell:
    saison = len(werte) >= 24
    beste: _Modell | None = None
    bester = float("inf")
    for a in (0.1, 0.2, 0.35, 0.5):
        for b in (0.0, 0.05, 0.15):
            for g in ((0.1, 0.25, 0.4) if saison else (0.0,)):
                m = _Modell(werte, saison, a, b, g)
                sse = sum(e * e for e in m.fehler[len(m.fehler) // 4:])
                if sse < bester:
                    beste, bester = m, sse
    assert beste is not None
    return beste


def prognose_pfade(werte: list[int], schritte: int, anzahl: int = 400, saat: str = "kontor") -> list[list[float]]:
    """Simulierte künftige Werte: Modell anpassen, dann Fehler aus der Anpassung zufällig ziehen (Bootstrap)."""
    if not werte or schritte <= 0:
        return [[0.0] * schritte for _ in range(anzahl)]
    reihe = [float(w) for w in werte]
    if len(reihe) < 3:
        mittel = sum(reihe) / len(reihe)
        return [[mittel] * schritte for _ in range(anzahl)]
    modell = _anpassen(reihe)
    fehler = modell.fehler[len(modell.fehler) // 4:] or [0.0]
    rng = _random.Random(saat)
    pfade = []
    for _ in range(anzahl):
        m = modell.kopie()
        pfad = []
        for _ in range(schritte):
            w = m.vorhersage() + rng.choice(fehler)
            m.schritt(w)
            pfad.append(w)
        pfade.append(pfad)
    return pfade


def prognose_reihe(werte: list[int], schritte: int, anzahl: int = 400, saat: str = "kontor") -> list[tuple[int, int, int]]:
    """Je künftigem Schritt 10-, 50- und 90-%-Quantil (ganze Cent)."""
    pfade = prognose_pfade(werte, schritte, anzahl, saat)
    aus = []
    for i in range(schritte):
        spalte = [p[i] for p in pfade]
        aus.append(tuple(round(quantil(spalte, q)) for q in (0.1, 0.5, 0.9)))
    return aus  # type: ignore[return-value]
