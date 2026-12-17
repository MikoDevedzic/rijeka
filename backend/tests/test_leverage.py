"""A float leg's participation in the rate (leverage): booked by the ticket, honoured by the pricer and the
exposure engine since 2026-11. leverage 0 is how a cap, floor or collar is booked: a float leg whose only
value is its embedded caplets."""
from datetime import date

import numpy as np
import pytest

from pricing.curve import Curve
from pricing.ir_swap import price_leg

VAL = date(2026, 10, 30)


def _flt(**kw):
    return {"leg_type": "FLOAT", "direction": "RECEIVE", "currency": "USD", "notional": 1e7, "effective_date": "2026-11-03",
            "maturity_date": "2029-11-03", "payment_frequency": "QUARTERLY", "day_count": "ACT/360", "bdc": "MOD_FOLLOWING", **kw}


def test_leverage_scales_the_floating_coupons_and_zero_leaves_only_the_spread():
    c = Curve(VAL, flat_rate=0.04)
    plain = price_leg(_flt(), c, c, VAL)
    double = price_leg(_flt(leverage=2.0), c, c, VAL)
    zero = price_leg(_flt(leverage=0.0), c, c, VAL)
    assert double.pv == pytest.approx(2 * plain.pv, rel=1e-12) and zero.pv == 0.0
    with_spread = price_leg(_flt(leverage=0.0, spread=0.001), c, c, VAL)
    assert with_spread.pv == pytest.approx(sum(cf.df * 1e7 * 0.001 * cf.dcf for cf in with_spread.cashflows), rel=1e-12)
    assert price_leg(_flt(leverage=None), c, c, VAL).pv == pytest.approx(plain.pv)          # absent means 1


def test_a_cap_booked_as_a_zero_participation_leg_is_worth_its_caplets_only():
    c = Curve(VAL, flat_rate=0.04)
    leg = _flt(leverage=0.0, embedded_options=[{"type": "CAP", "direction": "BUY", "default_strike": 0.04}])
    r = price_leg(leg, c, c, VAL)
    assert r.pv > 0 and all(cf.cashflow_type == "CAPLET" or cf.amount == 0.0 for cf in r.cashflows)
    assert r.pv == pytest.approx(sum(cf.pv for cf in r.cashflows if cf.cashflow_type == "CAPLET"), abs=1e-3)      # the leg rounds the sum to four places, and each of twelve caplets is rounded to four
    sold = price_leg({**leg, "embedded_options": [{"type": "CAP", "direction": "SELL", "default_strike": 0.04}]}, c, c, VAL)
    assert sold.pv == pytest.approx(-r.pv, rel=1e-12)


def test_exposure_paths_honour_leverage():
    from types import SimpleNamespace
    from ccr import calibration as C
    from ccr.simulate import simulate
    from ccr.valuation import leg_schedule, value_swap
    key = "RATES:USD_SOFR"
    cal = C.Calibration("RISK_NEUTRAL", {key: C.Factor(key, "RATES", a=0.03, sigma=0.008)}, np.eye(1), [key], drift_mode="forward")
    p = simulate(cal, {key: Curve(VAL, flat_rate=0.04)}, {}, {}, VAL, 24, n_paths=200, seed=3)
    def item(lev):
        lg = _flt(leverage=lev)
        return {"kind": "SWAP", "ccy": "USD", "legs": [(lg, leg_schedule(lg, VAL))], "maturity": date(2029, 11, 3), "trade": SimpleNamespace(trade_ref="L")}
    one, two, zero = (value_swap(item(l), p, 6, {"USD": 1.0}) for l in (1.0, 2.0, 0.0))
    assert np.allclose(two, 2 * one) and np.all(zero == 0.0) and float(np.abs(one).mean()) > 0


def _bach(F, K, T, sig, call=True):
    """Bachelier, written here apart from the engine."""
    import math
    if T <= 0 or sig <= 0:
        return max(F - K, 0.0) if call else max(K - F, 0.0)
    sd = sig * math.sqrt(T); d = (F - K) / sd
    n = math.exp(-0.5 * d * d) / math.sqrt(2 * math.pi); N = 0.5 * (1 + math.erf(d / math.sqrt(2)))
    return (F - K) * N + sd * n if call else (K - F) * (1 - N) + sd * n


def _first(r, kind="CAPLET"):
    return next(cf for cf in r.cashflows if cf.cashflow_type == kind)


UNDER_WAY = date(2027, 1, 4)            # the first period runs 3 Nov 2026 to 3 Feb 2027: 62 days gone, 30 left of 92


def test_a_caplet_whose_period_is_under_way_by_hand():
    """A booked cap two months into a quarterly period, near the money so that the option time and the vol count.
    The curve's discount factor is one for every date up to the valuation date, so a forward read off it from the
    period's start is the return from today over the whole period's accrual, about a third of the rate. The caplet
    is on the rate the floating leg projects: what has fixed, compounded with the forward over what is left. Its
    option time is what is left of the integral of a line falling from one at the period's start to nothing at its
    end: 30 cubed over 92 squared over three, in days. Every figure here is worked from the definitions."""
    import math
    c = Curve(UNDER_WAY, flat_rate=0.04)
    df = math.exp(-0.04 * 30 / 365)                                    # the flat curve, to the period's end
    rem = (1 / df - 1) / (30 / 360)
    tau, T = 92 / 360, 30 ** 3 / 92 ** 2 / 3 / 365
    for fixing, F in ((None, rem), (0.041, ((1 + 0.041 * 62 / 360) * (1 + rem * 30 / 360) - 1) / tau)):
        for K in (0.036, 0.0395, 0.041):
            leg = _flt(leverage=0.0, _vol_override_bp=85.0, embedded_options=[{"type": "CAP", "direction": "BUY", "default_strike": K}],
                       **({"fixings": {"2026-11-03": fixing}} if fixing else {}))
            got = _first(price_leg(leg, c, c, UNDER_WAY))
            assert got.pv == pytest.approx(1e7 * tau * df * _bach(F, K, T, 0.0085), abs=0.01), (fixing, K)
    # the old reading: a third of the rate, and the 3.60% caplet worth nothing
    assert (1 / df - 1) / tau == pytest.approx(0.0129, abs=2e-4)


def test_a_floorlet_whose_period_has_ended_and_is_not_yet_paid():
    """Two days between a period's end and its payment (the ticket's lag). The rate is known: the floorlet is its
    strike less the realised rate, or nothing. Read off the curve both discount factors are one and the rate nought,
    which had made a 3.60% floorlet worth the whole strike for those two days."""
    val = date(2027, 2, 4)
    c = Curve(val, flat_rate=0.04)
    leg = _flt(leverage=0.0, payment_lag=2, _vol_override_bp=85.0, fixings={"2026-11-03": 0.041},
               embedded_options=[{"type": "FLOOR", "direction": "BUY", "default_strike": 0.036}])
    f = _first(price_leg(leg, c, c, val), "FLOORLET")
    assert f.pv == 0.0                                                 # 4.1% realised, a 3.6% floor
    leg["fixings"] = {"2026-11-03": 0.031}
    f = _first(price_leg(leg, c, c, val), "FLOORLET")
    assert f.pv == pytest.approx(1e7 * (92 / 360) * 0.005 * f.df, abs=0.01) and f.pv > 12_000


def test_a_basis_point_on_the_curve_moves_only_what_has_not_fixed():
    """The strip's sensitivity to rates against the strip priced again on a curve a basis point higher. With a
    fixing, the first period's rate moves by about a third of a basis point; it had been given a whole one."""
    c, up = Curve(UNDER_WAY, flat_rate=0.04), Curve(UNDER_WAY, flat_rate=0.0401)
    leg = _flt(leverage=0.0, _vol_override_bp=85.0, fixings={"2026-11-03": 0.041},
               embedded_options=[{"type": "CAP", "direction": "BUY", "default_strike": 0.036}])
    base, moved = price_leg(leg, c, c, UNDER_WAY), price_leg(leg, c, up, UNDER_WAY)      # the forecast curve moved, discounting held
    strip = base.option_strips[0][1]
    assert strip.ir01 == pytest.approx(moved.pv - base.pv, rel=0.01)
    one = _first(moved).pv - _first(base).pv
    assert one == pytest.approx(1e7 * (30 / 360) * 1e-4 * _first(base).df, rel=0.02)     # a third of the period's accrual


def test_the_option_time_of_a_period_under_way_against_a_simulation_of_its_model():
    """The model behind the option time, simulated: each day's rate moves with one shock until it fixes. Sixty days
    into a ninety-day period, the period's rate is what has fixed and the average of thirty days still moving. The
    formula (continuous) lies between the simulation with a day's rate fixing at the day's start and at its end;
    scaling the vol a second time by the share left would put it at about a third, far below both."""
    import numpy as np
    from pricing.cap_floor import option_time
    val = date(2027, 1, 1)
    T = option_time(val, date(2026, 11, 2), date(2027, 1, 31))         # 60 days gone, 30 left of 90
    assert T == pytest.approx(30 ** 3 / 90 ** 2 / 3 / 365)
    sig, F = 0.0085, 0.040758
    rng = np.random.default_rng(7)
    w = np.cumsum(rng.standard_normal((400_000, 30)) * sig / np.sqrt(365.0), axis=1)     # the shock to the end of each day
    start = np.concatenate([np.zeros((w.shape[0], 1)), w[:, :-1]], axis=1).sum(axis=1) / 90.0      # day i fixes before its shock
    end = w.sum(axis=1) / 90.0                                                                        # or after it
    low, high = (float(np.maximum(x, 0.0).mean()) for x in (start, end))
    formula = _bach(F, F, T, sig)
    assert low < formula < high and high / low < 1.08
    assert _bach(F, F, T, sig * 30 / 90) < 0.4 * low                   # the second scaling: a third, outside
