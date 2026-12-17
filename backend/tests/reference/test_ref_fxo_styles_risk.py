"""The other option styles' risk and charges against figures this engine did not make (0.69.0).

Risk: every sensitivity on the ticket beside QuantLib priced again from nothing on the same moved market.

Charges: a bought option is never worth less than nothing, so its discounted expected exposure is its price on every
date until it pays (an option that pays at a touch: its price less the price of having been touched by then; an
American: its price on the paths its holder has not exercised by then, on a lattice written here with the critical
spot read off QuantLib's prices). The
funding cost, the funding benefit of the same option sold and the carry of fully margined collateral are then one
integral of QuantLib's price, with no path. Initial margin does need paths: a simulation written here, on daily
steps, prices the option with QuantLib at both ends of the ten days."""
from __future__ import annotations

import math
from datetime import timedelta

import numpy as np
import pytest
import QuantLib as ql
from scipy.interpolate import CubicSpline

from pricing import fx_xva
from pricing.csa import CSA
from pricing.fx_exotic import ExoticSpec, price_exotic
from tests.reference.refmarket import VAL, Row, assert_rows, qd, set_eval

S0, RQ, RB, N, Q = 1.1650, 0.0385, 0.0200, 10_000_000.0, 1_000_000.0
A365, C, P = ql.Actual365Fixed(), ql.Option.Call, ql.Option.Put


def _market(S, rq, rb, vol):
    flat = lambda r: ql.YieldTermStructureHandle(ql.FlatForward(qd(VAL), r, A365, ql.Continuous))          # noqa: E731
    return ql.GarmanKohlagenProcess(ql.QuoteHandle(ql.SimpleQuote(S)), flat(rb), flat(rq),
                                    ql.BlackVolTermStructureHandle(ql.BlackConstantVol(qd(VAL), ql.NullCalendar(), vol, A365)))


def _vanilla(payoff, exercise, engine, scale):
    def f(p, e):
        o = ql.VanillaOption(payoff, exercise(e)); o.setPricingEngine(engine(p))
        return scale * o.NPV()
    return f


def _eu(e):
    return ql.EuropeanExercise(e)


def _barrier(kind, level, payoff):
    def f(p, e):
        o = ql.BarrierOption(kind, level, 0.0, payoff, _eu(e)); o.setPricingEngine(ql.AnalyticBarrierEngine(p))
        return N * o.NPV()
    return f


def _double(lo, up, payoff, engine, scale):
    def f(p, e):
        o = ql.DoubleBarrierOption(ql.DoubleBarrier.KnockOut, lo, up, 0.0, payoff, _eu(e)); o.setPricingEngine(engine(p))
        return scale * o.NPV()
    return f


def _touch(side, level, at_expiry):
    return _vanilla(ql.CashOrNothingPayoff(side, level, Q), lambda e: ql.AmericanExercise(qd(VAL), e, at_expiry), ql.AnalyticDigitalAmericanEngine, 1.0)


def _american(side, K):
    return _vanilla(ql.PlainVanillaPayoff(side, K), lambda e: ql.AmericanExercise(qd(VAL), e), ql.QdFpAmericanEngine, N)


def _european(side, K):
    return _vanilla(ql.PlainVanillaPayoff(side, K), _eu, ql.AnalyticEuropeanEngine, N)


E = ExoticSpec
PV = ql.PlainVanillaPayoff
# name: (the ticket's terms, QuantLib's option, days to expiry, vol, levels that knock or touch)
CASES = {
    "American put 12M": (E("AMERICAN", "PUT", strike=S0), _american(P, S0), 365, 0.09, None),
    "American call 6M": (E("AMERICAN", "CALL", strike=1.15), _american(C, 1.15), 182, 0.08, None),
    "digital call 6M": (E("DIGITAL", "CALL", strike=1.18, payout=Q, payout_currency="QUOTE"), _vanilla(ql.CashOrNothingPayoff(C, 1.18, Q), _eu, ql.AnalyticEuropeanEngine, 1.0), 182, 0.08, None),
    "up-and-out call 9M": (E("BARRIER", "CALL", strike=1.14, barrier_type="UP_OUT", barrier=1.25), _barrier(ql.Barrier.UpOut, 1.25, PV(C, 1.14)), 273, 0.085, (None, 1.25)),
    "down-and-in put 9M": (E("BARRIER", "PUT", strike=1.19, barrier_type="DOWN_IN", barrier=1.08), _barrier(ql.Barrier.DownIn, 1.08, PV(P, 1.19)), 273, 0.085, (1.08, None)),
    "double knock-out call 6M": (E("DOUBLE_BARRIER", "CALL", strike=1.165, barrier_type="KNOCK_OUT", lower=1.08, upper=1.25), _double(1.08, 1.25, PV(C, 1.165), ql.AnalyticDoubleBarrierEngine, N), 182, 0.09, (1.08, 1.25)),
    "one-touch at hit 6M": (E("TOUCH", payout=Q, touch_type="ONE_TOUCH", barrier=1.23, pay_at_hit=True), _touch(C, 1.23, False), 182, 0.085, (None, 1.23)),
    "one-touch at expiry 6M": (E("TOUCH", payout=Q, touch_type="ONE_TOUCH", barrier=1.10, pay_at_hit=False), _touch(P, 1.10, True), 182, 0.085, (1.10, None)),
    "double no-touch 6M": (E("TOUCH", payout=Q, touch_type="DOUBLE_NO_TOUCH", lower=1.10, upper=1.23), _double(1.10, 1.23, ql.CashOrNothingPayoff(C, 0.0, Q), ql.AnalyticDoubleBarrierBinaryEngine, 1.0), 182, 0.085, (1.10, 1.23)),
}


def _ql(make, days, vol, S=S0, rq=RQ, rb=RB) -> float:
    set_eval(VAL)
    return float(make(_market(S, rq, rb, vol), qd(VAL + timedelta(days=days))))


def risk_rows() -> list[Row]:
    rows = []
    for name, (spec, make, days, vol, _levels) in CASES.items():
        T = days / 365
        r = price_exotic(spec, base_notional=N, spot=S0, forward=S0 * math.exp((RQ - RB) * T), df_quote=math.exp(-RQ * T), t_expiry=T, vol=vol)
        v = lambda d=days, s=vol, **kw: _ql(make, d, s, **kw)                # noqa: B023,E731
        base, up, dn = v(), v(S=S0 * 1.01), v(S=S0 * 0.99)
        ref = {"spot01": up - base, "gamma_1pct": up - 2 * base + dn, "vega": v(s=vol + 0.01) - base, "ir01_disc": v(rq=RQ + 1e-4) - base,
               "ir01_base": v(rb=RB + 1e-4) - base, "theta": v(d=days - 1) - base}
        for m, x in ref.items():
            rows.append(Row("FX option styles, risk", name, m, getattr(r, m), x, "bp of notional or payout", 0.05, scale=1e4 / (Q if spec.style in ("DIGITAL", "TOUCH") else N),
                            cause="each side priced again on the moved market"))
    return rows


def all_rows() -> list[Row]:
    return risk_rows()


def test_every_sensitivity_of_every_style_against_quantlib():
    assert_rows(risk_rows())


# ── the charges ──────────────────────────────────────────────────────────────

def _run(name, csa, direction="BUY", **kw):
    spec, _make, days, vol, _ = CASES[name]
    T = days / 365
    inp = fx_xva.OptionXvaInput(pair="EURUSD", base_notional=N, spot=S0, forward=S0 * math.exp((RQ - RB) * T), t_expiry=T, t_settle=T,
                                df_quote_t=math.exp(-RQ * T), quote_zero=RQ, vol=vol, spec=spec, direction=direction)
    slow = name.startswith("double")                                          # a series on every path and date
    return fx_xva.option_xva(inp, csa, n_paths=6000 if slow else 20000, cp_cds_bp=85.0, own_cds_bp=42.0, ftp_bp=65.0, lgd=0.6, own_lgd=0.6, **kw)


def _critical(name, left: int) -> float:
    """The spot the holder exercises an American at with `left` days to go: where QuantLib's price meets the exercise value."""
    spec, make, _days, vol, _ = CASES[name]
    put = spec.option_type == "PUT"
    held = lambda s: _ql(make, left, vol, S=s) / N - ((spec.strike - s) if put else (s - spec.strike)) > 1e-7       # noqa: E731
    a, b = (spec.strike, spec.strike * 0.4) if put else (spec.strike, spec.strike * 2.5)                          # held at a, exercised at b
    if held(b):
        return 0.0 if put else math.inf
    for _ in range(40):
        m = 0.5 * (a + b)
        a, b = (m, b) if held(m) else (a, m)
    return b


def _critical_by_day(name) -> np.ndarray:
    """(days + 1) critical spots, by the day since today: on QuantLib's at thirty dates, denser near the expiry."""
    days = CASES[name][2]
    left = np.unique(np.round(days * np.linspace(0.0, 1.0, 30) ** 2).astype(int))[1:]
    at = [_critical(name, int(d)) for d in left]
    return np.interp(days - np.arange(days + 1), left, at)


def _american_owed(name, at, a_day: int = 10) -> np.ndarray:
    """The discounted price on the paths not yet exercised, by date: a lattice of ten steps a day run FORWARD, the
    probability taken off it where the spot is at or beyond the critical one. (A holder who looks once a day exercises
    later: 1.5 % more is owed over the put's life at one step a day, under half of one at ten.)"""
    spec, make, days, vol, _ = CASES[name]
    put, crit = spec.option_type == "PUT", _critical_by_day(name)
    dt = 1 / (365 * a_day)
    h = vol * math.sqrt(dt)
    p = (math.exp((RQ - RB) * dt) - math.exp(-h)) / (math.exp(h) - math.exp(-h))
    prob, out, dates = np.array([1.0]), {}, {int(d) for d in at}
    for k in range(days * a_day + 1):
        s = S0 * np.exp(h * np.arange(-k, k + 1, 2))
        d, whole = k / a_day, k % a_day == 0
        if d < days:
            c = float(np.interp(d, np.arange(days + 1), crit))
            prob = np.where((s <= c) if put else (s >= c), 0.0, prob)
        if whole and int(d) in dates:
            d = int(d)
            on = prob > 1e-12
            g = np.linspace(math.log(s[on].min()) - 1e-9, math.log(s[on].max()) + 1e-9, 80)
            v = (CubicSpline(g, [_ql(make, days - d, vol, S=math.exp(x)) for x in g])(np.log(s[on])) if d < days
                 else N * np.maximum((spec.strike - s[on]) if put else (s[on] - spec.strike), 0.0))
            out[d] = math.exp(-RQ * d / 365) * float((prob[on] * v).sum())
        prob = np.concatenate([prob * (1 - p), [0.0]]) + np.concatenate([[0.0], prob * p])
    return np.array([out[int(d)] for d in at])


def _price_owed(name) -> tuple[float, float]:
    """(the integral over the life of the discounted expected exposure, the same while neither party has defaulted),
    from QuantLib's prices alone."""
    spec, make, days, vol, _ = CASES[name]
    T = days / 365
    v0 = _ql(make, days, vol)
    at = np.linspace(0, days, 27).round().astype(int)
    owed = _american_owed(name, at) if spec.style == "AMERICAN" else np.array([v0 - (_ql(make, int(d), vol) if d else 0.0) if spec.pay_at_hit else v0 for d in at])
    t = at / 365.0
    alive = np.exp(-(0.0085 / 0.6 + 0.0042 / 0.6) * t)
    assert t[-1] == pytest.approx(T)
    return float(np.trapezoid(owed, t)), float(np.trapezoid(owed * alive, t))


@pytest.mark.parametrize("name", list(CASES))
def test_funding_and_the_carry_of_collateral_are_an_integral_of_quantlibs_price(name):
    held, alive = _price_owed(name)
    close = 0.05 if name.startswith("double") else 0.025                        # the paths' noise: fewer of them for a series
    bought, _ = _run(name, CSA.uncollateralised())
    assert abs(bought.fba) < 0.01                                             # never owed: no benefit (rounding of the closed forms)
    assert bought.fca == pytest.approx(-0.0065 * alive, rel=close)
    full = CSA(preset="VM", collateralised=True, mpor_days=0.0, vm_post_carry_bp=20.0, vm_recv_carry_bp=-15.0)
    sold, _ = _run(name, full, "SELL")
    # read at each step's end, where a touch that pays has paid: half a week of it
    assert sold.colva == pytest.approx(0.0020 * held, rel=0.06 if CASES[name][0].pay_at_hit else close)


def test_the_benefit_is_the_sold_options_and_the_carry_changes_side_with_it():
    held, alive = _price_owed("digital call 6M")
    sold, _ = _run("digital call 6M", CSA.uncollateralised(), "SELL")
    assert sold.fca == 0.0 and sold.fba == pytest.approx((0.0065 - 0.0042) * alive, rel=0.025)
    full = CSA(preset="VM", collateralised=True, mpor_days=0.0, vm_post_carry_bp=20.0, vm_recv_carry_bp=-15.0)
    assert _run("digital call 6M", full)[0].colva == pytest.approx(-0.0015 * held, rel=0.025)


def _margin_by_day(name, dates_y, lag_days=15, n=60000) -> list[float]:
    """The 99th percentile fall of the value over the ten business days (0.04 of a year, read as 14.6 days) to each date."""
    spec, make, days, vol, levels = CASES[name]
    american = spec.style == "AMERICAN"
    crit, put = (_critical_by_day(name) if american else None), spec.option_type == "PUT"
    rng = np.random.default_rng(20261216)
    out, T = [], days / 365
    lag = 10 / 250
    for t in dates_y:
        pre = np.linspace(0.0, t - lag, max(int(round((t - lag) * 365)), 1) + 1)
        post = np.linspace(t - lag, t, lag_days + 1)
        x, hit, ends = np.full(n, math.log(S0)), np.zeros(n, dtype=bool), []
        taken = np.zeros(n)                                                    # what an American paid if exercised inside the ten days
        for grid in (pre, post):
            for a, b in zip(grid, grid[1:]):
                h = b - a
                y = x + (RQ - RB - 0.5 * vol * vol) * h + vol * math.sqrt(h) * rng.standard_normal(n)
                for lv, side in zip(levels or (), (-1.0, 1.0)):
                    if lv is not None:
                        d0, d1 = side * (math.log(lv) - x), side * (math.log(lv) - y)
                        hit |= (d1 <= 0) | (rng.random(n) < np.exp(-2 * np.maximum(d0, 0) * np.maximum(d1, 0) / (vol * vol * h)))
                x = y
                if american:
                    c = float(np.interp(b * 365, np.arange(days + 1), crit))
                    now = ~hit & ((x <= math.log(c)) if put else (x >= math.log(c)))
                    taken[now] = N * np.abs(np.exp(x[now]) - spec.strike) if grid is post else 0.0
                    hit |= now
            ends.append((grid[-1], x.copy(), hit.copy()))
        vals = []
        for s, xs, hs in ends:
            left = max(int(round((T - s) * 365)), 1)
            lo, up = levels or (None, None)
            g = np.linspace(max(xs.min(), math.log(lo) + 1e-6) if lo else xs.min(), min(xs.max(), math.log(up) - 1e-6) if up else xs.max(), 160)
            v = np.maximum(CubicSpline(g, [_ql(make, left, vol, S=math.exp(k)) for k in g])(np.clip(xs, g[0], g[-1])), 0.0)
            if american:
                vals.append(np.where(hs, taken, v))                            # exercised before the ten days began: nothing at either end
            elif levels:
                vals.append(np.where(hs, _after(name, np.exp(xs), left, vol), v))
            else:
                vals.append(v)
        move = vals[1] - vals[0]
        out.append(float(np.percentile(-(move - move.mean()), 99)))
    return out


def _after(name, S, left, vol) -> np.ndarray:
    """What the option is worth once its level has been touched."""
    spec = CASES[name][0]
    if spec.style == "TOUCH" and spec.touch_type == "ONE_TOUCH":
        # paid at the hit: the payout itself, for a payment is left out of both ends of the move
        return np.full_like(S, Q) if spec.pay_at_hit else np.full_like(S, Q * math.exp(-RQ * left / 365))
    if str(spec.barrier_type or "").endswith("IN"):
        g = np.linspace(S.min(), S.max(), 160)
        return CubicSpline(g, [_ql(_european(P if spec.option_type == "PUT" else C, spec.strike), left, vol, S=k) for k in g])(S)
    return np.zeros_like(S)


@pytest.mark.parametrize("name", list(CASES))
def test_the_initial_margin_is_a_daily_simulations_on_quantlibs_prices(name):
    csa = CSA(preset="VM_IM", collateralised=True, mpor_days=10.0, im_exchanged=True)
    wf, meta = _run(name, csa)
    dt, steps = meta["dt"], meta["steps"]
    at = [int(steps * f) for f in (0.25, 0.5, 0.75)]
    want = _margin_by_day(name, [(k + 1) * dt for k in at])
    got = [wf.im_profile[k] for k in at]
    print(name, [round(g) for g in got], [round(w) for w in want])
    for g, w in zip(got, want):
        assert g == pytest.approx(w, rel=0.06)
    disc = [math.exp(-RQ * (i + 1) * dt) for i in range(steps)]
    assert wf.mva == pytest.approx(-sum(x * 0.0065 * dt * d for x, d in zip(wf.im_profile, disc)), rel=1e-6)


@pytest.mark.parametrize("touch_type, levels", [("NO_TOUCH", {"barrier": 1.23}), ("DOUBLE_NO_TOUCH", {"lower": 1.10, "upper": 1.23})])
def test_a_no_touch_that_is_touched_has_paid_nothing_whatever_the_request_says_of_when(touch_type, levels, monkeypatch):
    """"Paid at the hit" means something for a one-touch alone; a request can carry it for the others."""
    csa = CSA(preset="VM_IM", collateralised=True, mpor_days=10.0, im_exchanged=True)
    monkeypatch.setitem(CASES, "double x", (E("TOUCH", payout=Q, touch_type=touch_type, pay_at_hit=False, **levels), None, 182, 0.085, None))
    plain, _ = _run("double x", csa)
    monkeypatch.setitem(CASES, "double x", (E("TOUCH", payout=Q, touch_type=touch_type, pay_at_hit=True, **levels), None, 182, 0.085, None))
    asked, _ = _run("double x", csa)
    assert asked.im_profile == plain.im_profile and asked.cva == plain.cva and max(plain.im_profile) > 0
