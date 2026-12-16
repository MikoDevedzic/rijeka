"""Survival probabilities from CDS spreads.

A CDS of a given tenor is fair when its premiums are worth what its protection is worth. Until 16 December 2026 the
engine read a spread through the credit triangle, hazard = spread / LGD, which forgets that the premium accrues on
ACT/360 (it is paid 365/360 of itself in a year) and, on a curve quoted by tenor, that each quote is an average weighted
by discounted survival. Default probabilities read 0.5 to 1.4 % low on a flat spread, and several per cent out at the long end of a
steep curve. Here the contract is fitted.

The contract: premiums each quarter on ACT/360, half a quarter's premium if the default falls inside the quarter, and
protection paid in the middle of it. With q the survival and d the discount over one quarter, tau = 365/360/4, a quarter that
starts alive costs s tau (q d + (1 - q) sqrt(d) / 2) and pays LGD (1 - q) sqrt(d). On a flat spread every quarter is the same
quarter, so the two are equal at

    q = (LGD - s tau / 2) / (LGD - s tau / 2 + s tau sqrt(d)),        hazard = -4 ln q.

On a curve the hazard is constant between quoted tenors and is found tenor by tenor, each contract fair in turn. Discounting
is at one rate (the run's zero rate to its end): it enters only through half a quarter of it. QuantLib's fit of the same
quotes is the reference (tests/reference/test_ref_credit.py)."""
from __future__ import annotations

import bisect
import math
from typing import Optional, Sequence

QUARTER = 0.25
CERTAIN = 1e3                              # a hazard at which nobody lives a month
TAU = QUARTER * 365.0 / 360.0              # a quarter's premium accrual, ACT/360


def flat_hazard(spread: float, lgd: float, rate: float = 0.0) -> float:
    """The constant hazard at which a CDS of any tenor is fair at `spread` (a decimal), discounting at `rate`."""
    if spread <= 0.0 or lgd <= 0.0:
        return 0.0
    c = spread * TAU
    top = lgd - 0.5 * c
    if top <= 0.0:
        return CERTAIN                                    # the premium alone is worth more than the loss: default at once
    return -math.log(top / (top + c * math.exp(-0.5 * rate * QUARTER))) / QUARTER


def _quarters(h: float, rate: float, n: int) -> tuple[float, float]:
    """(premium per unit of spread, protection per unit of LGD) of n quarters at hazard h, from a start worth one."""
    q, d = math.exp(-h * QUARTER), math.exp(-rate * QUARTER)
    g = q * d
    total = n if abs(1.0 - g) < 1e-14 else (1.0 - g ** n) / (1.0 - g)
    return TAU * (g + 0.5 * (1.0 - q) * math.sqrt(d)) * total, (1.0 - q) * math.sqrt(d) * total


def fit(points: Sequence[tuple[float, float]], lgd: float, rate: float = 0.0) -> list[tuple[float, float]]:
    """[(tenor, hazard up to it)] for quotes [(tenor in years, spread as a decimal)], the hazard constant between tenors.

    A tenor is taken to the nearest quarter (a contract pays quarterly). Where a quote is so far below the one before it
    that no default probability would make its contract fair, the hazard there is zero: survival never rises."""
    quotes: dict[int, float] = {}
    for t, s in sorted(points):
        quotes[max(int(round(t / QUARTER)), 1)] = s
    out, before, alive, prem, prot = [], 0, 1.0, 0.0, 0.0
    for n, s in sorted(quotes.items()):
        k = n - before

        def gap(h: float, k=k, s=s, alive=alive, prem=prem, prot=prot) -> float:
            a, b = _quarters(h, rate, k)
            return lgd * (prot + alive * b) - s * (prem + alive * a)

        if lgd <= 0.0 or gap(0.0) >= 0.0:
            h = 0.0
        else:
            lo, hi = 0.0, max(flat_hazard(s, lgd, rate), 0.01)
            while gap(hi) < 0.0:
                hi *= 2.0
                if hi >= CERTAIN:
                    hi = CERTAIN
                    break
            for _ in range(200):
                mid = 0.5 * (lo + hi)
                lo, hi = (mid, hi) if gap(mid) < 0.0 else (lo, mid)
                if hi - lo < 1e-15:
                    break
            h = 0.5 * (lo + hi)
        a, b = _quarters(h, rate, k)
        prem, prot = prem + alive * a, prot + alive * b
        alive *= math.exp(-(h + rate) * k * QUARTER)
        before = n
        out.append((n * QUARTER, h))
    return out


def survival(times: Sequence[float], flat_bp: float, curve: Optional[list], lgd: float, rate: float = 0.0) -> list[float]:
    """Survival to each time, from a flat spread in basis points or a curve [{'t': years, 'spread_bp': ...}]. Beyond the
    last tenor the last hazard goes on. No loss given default: nobody is counted as surviving, as before."""
    if lgd <= 0.0:
        return [0.0 for _ in times]
    if not curve:
        h = flat_hazard(flat_bp / 1e4, lgd, rate)
        return [math.exp(-h * t) for t in times]
    nodes = fit([(float(p["t"]), float(p["spread_bp"]) / 1e4) for p in curve], lgd, rate)
    ends = [t for t, _ in nodes]
    total, sums = 0.0, []
    for (t, h), t0 in zip(nodes, [0.0] + ends[:-1]):
        total += h * (t - t0); sums.append(total)

    def integral(t: float) -> float:
        i = min(bisect.bisect_left(ends, t), len(ends) - 1)
        return sums[i] - nodes[i][1] * (ends[i] - t)
    return [math.exp(-integral(t)) for t in times]
