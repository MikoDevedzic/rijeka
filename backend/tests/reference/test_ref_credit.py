"""Default probabilities from CDS quotes (pricing/credit.py) beside QuantLib's: SpreadCdsHelper, a piecewise-flat hazard,
standard contracts (quarterly on the twentieth of the IMM months, ACT/360, accrual paid on default) on the same quotes.

What is left between the two is the calendar: QuantLib's contract runs to an IMM date and pays on business days, ours runs whole
quarters from today. Measured 16 December 2026: 0.013 % of the default probability on flat spreads and 0.16 % on curves."""
from __future__ import annotations

import math

import pytest

ql = pytest.importorskip("QuantLib")

from pricing.credit import CERTAIN, fit, flat_hazard, survival  # noqa: E402
from tests.cds_by_hand import hazard  # noqa: E402

TENORS = [(6, "M", 0.5), (1, "Y", 1.0), (2, "Y", 2.0), (3, "Y", 3.0), (5, "Y", 5.0), (7, "Y", 7.0), (10, "Y", 10.0)]
FLAT = {50: 50, 100: 100, 300: 300, 600: 600}
CURVES = {"40 to 120": lambda y: 40 + 8 * y, "60 to 300": lambda y: 60 + 24 * y, "inverted, 400 to 200": lambda y: 400 - 20 * y}


def quantlib(spread, rate, lgd=0.6):
    asof = ql.Date(16, 12, 2026)
    ql.Settings.instance().evaluationDate = asof
    disc = ql.YieldTermStructureHandle(ql.FlatForward(asof, rate, ql.Actual365Fixed()))
    unit = {"M": ql.Months, "Y": ql.Years}
    helpers = [ql.SpreadCdsHelper(ql.QuoteHandle(ql.SimpleQuote(spread(y) / 1e4)), ql.Period(n, unit[u]), 0, ql.WeekendsOnly(), ql.Quarterly,
                                  ql.Following, ql.DateGeneration.TwentiethIMM, ql.Actual360(), 1.0 - lgd, disc) for n, u, y in TENORS]
    c = ql.PiecewiseFlatHazardRate(asof, helpers, ql.Actual365Fixed())
    c.enableExtrapolation()
    return lambda t: c.survivalProbability(float(t))


@pytest.mark.parametrize("rate", [0.0, 0.02, 0.04])
@pytest.mark.parametrize("bp", list(FLAT))
def test_a_flat_spread_gives_quantlibs_default_probability(bp, rate):
    ref, q = quantlib(lambda y: bp, rate), survival([1, 3, 5, 10], bp, None, 0.6, rate)
    for t, x in zip((1, 3, 5, 10), q):
        assert (1 - x) / (1 - ref(t)) == pytest.approx(1.0, abs=2e-4), t
        triangle = 1 - math.exp(-bp / 1e4 / 0.6 * t)                     # what the engine read until 16 December 2026
        assert (1 - ref(t)) / triangle - 1 > 0.004


@pytest.mark.parametrize("rate", [0.0, 0.02, 0.04])
@pytest.mark.parametrize("name", list(CURVES))
def test_a_curve_quoted_by_tenor_gives_quantlibs_default_probability(name, rate):
    spread = CURVES[name]
    ref = quantlib(spread, rate)
    q = survival([1, 3, 5, 10], 0.0, [{"t": y, "spread_bp": spread(y)} for *_, y in TENORS], 0.6, rate)
    for t, x in zip((1, 3, 5, 10), q):
        assert (1 - x) / (1 - ref(t)) == pytest.approx(1.0, abs=2e-3), t
    # the whole curve read as spread x tenor / LGD, which the engine did: several per cent out at ten years
    assert abs((1 - math.exp(-spread(10) / 1e4 / 0.6 * 10)) / (1 - ref(10)) - 1) > 0.025


def test_the_closed_form_is_the_contract_summed_premium_by_premium():
    for bp in (1.0, 42.0, 85.0, 400.0, 1500.0):
        for lgd in (0.4, 0.6, 1.0):
            for rate in (0.0, 0.035, -0.01):
                assert flat_hazard(bp / 1e4, lgd, rate) == pytest.approx(hazard(bp, lgd, rate=rate), rel=1e-9)
    # and a flat curve quoted by tenor is the flat spread
    for _t, h in fit([(1.0, 0.0085), (3.0, 0.0085), (10.0, 0.0085)], 0.6, 0.035):
        assert h == pytest.approx(flat_hazard(0.0085, 0.6, 0.035), rel=1e-9)


def test_quotes_no_default_probability_fits_and_the_ends():
    assert flat_hazard(0.0, 0.6) == 0.0 and survival([1.0], 0.0, None, 0.6) == [1.0]
    assert survival([1.0, 2.0], 85.0, None, 0.0) == [0.0, 0.0]               # no loss given default: as before
    assert flat_hazard(9.0, 0.4) == CERTAIN                                  # 90,000 bp: the premium alone exceeds the loss
    cliff = [{"t": 1.0, "spread_bp": 900.0}, {"t": 2.0, "spread_bp": 100.0}, {"t": 5.0, "spread_bp": 100.0}]
    q = survival([0.5 * k for k in range(1, 15)], 85.0, cliff, 0.6, 0.03)
    assert all(b <= a for a, b in zip(q, q[1:])), "survival never rises"
    assert fit([(p["t"], p["spread_bp"] / 1e4) for p in cliff], 0.6, 0.03)[1][1] == 0.0
    far = survival([5.0, 6.0, 7.0], 85.0, [{"t": 5.0, "spread_bp": 120.0}], 0.6, 0.03)
    assert far[1] / far[0] == pytest.approx(far[2] / far[1], rel=1e-12)      # past the last tenor the last hazard goes on
