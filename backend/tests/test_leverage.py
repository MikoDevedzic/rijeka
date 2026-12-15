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


def test_a_cap_whose_period_is_under_way_is_on_the_rate_the_leg_projects():
    """A booked cap two months into a quarterly period. The curve's discount factor is one for every date up to the
    valuation date, so a forward read off it from the period's start is the return from today over the whole
    period's accrual: about a third of the rate. The caplet is on the rate the floating leg itself projects, which
    compounds what has fixed with the forward over what is left; deep in the money and at no vol, its value is that
    rate less the strike."""
    val = date(2027, 1, 4)                                             # the first period runs 3 Nov 2026 to 3 Feb 2027
    c = Curve(val, flat_rate=0.04)
    leg = _flt(leverage=0.0, fixings={"2026-11-03": 0.041}, _vol_override_bp=1e-6,
               embedded_options=[{"type": "CAP", "direction": "BUY", "default_strike": 0.01}])
    r = price_leg(leg, c, c, val)
    first = next(cf for cf in r.cashflows if cf.cashflow_type == "CAPLET")
    plain = price_leg(_flt(fixings={"2026-11-03": 0.041}), c, c, val)
    coupon = next(cf for cf in plain.cashflows if cf.amount)
    assert 0.039 < coupon.rate < 0.042                                 # the leg's own rate for the period, not a third of it
    assert first.pv == pytest.approx(coupon.pv * (coupon.rate - 0.01) / coupon.rate, rel=1e-6)
    # with no fixing to hand the elapsed part is taken at the rate of what is left: still a whole rate
    bare = price_leg({**leg, "fixings": None}, c, c, val)
    assert next(cf for cf in bare.cashflows if cf.cashflow_type == "CAPLET").pv == pytest.approx(first.pv, rel=0.05)
