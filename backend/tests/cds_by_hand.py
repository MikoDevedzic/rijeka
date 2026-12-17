"""The hazard at which a flat CDS spread is fair, written out premium by premium for the tests that work a charge by hand:
five years of quarterly premiums on ACT/360, half a quarter's premium accrued on a default, protection at mid-quarter. It is
solved by bisection on the two legs and shares no line with pricing/credit.py, which has the closed form. QuantLib's own
fit of the same quotes is tests/reference/test_ref_credit.py."""
from __future__ import annotations

import math


def hazard(bp: float, lgd: float, p0=None, years: float = 0.0, rate: float = 0.0) -> float:
    """`p0` and `years`: the run's discount factors and its length, from which the one discount rate is read."""
    if p0 is not None:
        rate = -math.log(p0) / years
    s = bp / 1e4

    def gap(h):
        prem = prot = 0.0
        for k in range(20):
            a, b, mid = math.exp(-h * k / 4), math.exp(-h * (k + 1) / 4), math.exp(-rate * (k + 0.5) / 4)
            prem += s * 365 / 360 / 4 * (b * math.exp(-rate * (k + 1) / 4) + 0.5 * (a - b) * mid)
            prot += lgd * (a - b) * mid
        return prot - prem
    lo, hi = 0.0, 50.0
    for _ in range(200):
        m = 0.5 * (lo + hi)
        lo, hi = (m, hi) if gap(m) < 0 else (lo, m)
    return 0.5 * (lo + hi)
