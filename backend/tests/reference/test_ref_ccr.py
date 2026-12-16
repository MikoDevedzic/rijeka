"""Counterparty exposure simulation against closed forms and QuantLib's Hull-White.

The exposure engine (ccr/simulate.py) runs Hull-White one-factor paths fitted to today's curve and
values trades on them with ccr/valuation.py and ccr/options.py. In the risk-neutral run three things
must hold, each checked here on 40,000 paths against Monte Carlo standard errors:

1. Martingale: E[D(t)·P(t,T)] = P(0,T) for bonds priced on the paths. D(t) is the bank account,
   integrated from the simulated short rate by the trapezoid rule on the monthly grid (that
   discretisation alone is worth −1 to −3bp of a discount factor and is netted out using E[D(t)]).
   Before 2026-11 the path bond formula used the driftless deviation instead of r − f(0,t): bonds came
   out high by exp(B·φ(t)), +20bp of price at (5y, 10y), and this check failed by 4.5 standard errors.
2. A European swaption, valued at expiry by the production path functions (physical settlement into
   the underlying swap where it is in the money), discounted and averaged, equals QuantLib's
   JamshidianSwaptionEngine price for the same (a, σ).
3. A caplet on the compounded rate of its period (0.60.0): the engine values it by Black's formula on the growth of
   one unit over the period, at the variance the paths' own model gives that growth (ccr/options.value_caplets).
   Three things are compared: today's value against the payoff itself simulated on the paths and discounted
   (standard errors), the value at a later date discounted along the path against today's (a martingale), and
   today's value against the continuous-time Hull-White price of the same payoff, whose variance is integrated
   here by quadrature and put through QuantLib's Black formula. The last differs by what the monthly grid leaves
   out (the rate's variance inside a step), which is reported and bounded. QuantLib's zero-bond put, the caplet
   on a rate fixed at the period's start, is a lower bound and is shown beside it. (Until 0.60.0 the engine valued
   that forward-looking caplet, at the market's vol before the fixing.)

Before expiry the engine values a swaption with Bachelier at the normal vol its own Hull-White model
implies (ccr/options.hw_implied_vol), so today's value is the Jamshidian price and expected exposure does
not step at expiry; the gap to the market quote is reported as a convention row."""
from __future__ import annotations

import math
from datetime import date
from types import SimpleNamespace

import numpy as np
import QuantLib as ql

from ccr import calibration as C
from ccr.options import value_caplets, value_swaption
from ccr.simulate import add_months, bond, deflator, simulate
from ccr.valuation import leg_schedule, value_swap
from pricing.csa import CSA
from pricing.xva_engine import WaterfallParams, run_waterfall
from tests.reference.refmarket import VAL, Row, assert_rows, null_index, qd, replica_handle, rijeka_curve, set_eval
from tests.cds_by_hand import hazard

KEY = "RATES:USD_SOFR"
A, SIGMA = 0.03, 0.0085
N = 10_000_000.0
FX = {"USD": 1.0}
PATHS = 40_000


def _paths(months=72, seed=11):
    set_eval(VAL)
    f = {KEY: C.Factor(KEY, "RATES", a=A, sigma=SIGMA)}
    cal = C.Calibration("RISK_NEUTRAL", f, np.eye(1), [KEY], drift_mode="forward")
    return simulate(cal, {KEY: rijeka_curve()}, {}, {}, VAL, months, n_paths=PATHS, seed=seed)


def _bank(p) -> np.ndarray:
    r = p.r[KEY]
    dts = np.diff(p.t)
    integ = np.concatenate([np.zeros((r.shape[0], 1)), np.cumsum(0.5 * (r[:, 1:] + r[:, :-1]) * dts[None, :], axis=1)], axis=1)
    return np.exp(-integ)


def martingale_rows(p=None) -> list[Row]:
    p = p or _paths()
    D = _bank(p)
    rows = []
    for i, Ts in ((12, (2.0, 6.0, 10.0)), (36, (4.0, 8.0, 10.0)), (60, (6.0, 10.0)), (72, (7.0, 11.0))):
        t = float(p.t[i])
        bias_d = D[:, i].mean() / p.p0[KEY](t) - 1.0          # the trapezoid's own discretisation, relative
        for T in Ts:
            x = D[:, i] * bond(p, KEY, i, T)
            se = x.std() / math.sqrt(len(x))
            target = p.p0[KEY](T) * (1.0 + bias_d)
            rows.append(Row("CCR paths", f"E[D(t)P(t,T)] t={t:.2f} T={T:g}", "martingale (bp of price)", x.mean() * 1e4,
                            target * 1e4, "standard errors", 4.0, scale=1.0 / (se * 1e4)))
    return rows


def _underlying(expiry: date, years: int, K: float, payer: bool) -> tuple[dict, list[dict]]:
    mat = date(expiry.year + years, expiry.month, expiry.day)
    common = {"effective_date": str(expiry), "maturity_date": str(mat), "currency": "USD", "notional": N, "bdc": "UNADJUSTED",
              "payment_lag": 0, "day_count": "ACT/360", "payment_frequency": "ANNUAL"}
    legs = [{**common, "leg_type": "FIXED", "direction": "PAY" if payer else "RECEIVE", "fixed_rate": K},
            {**common, "leg_type": "FLOAT", "direction": "RECEIVE" if payer else "PAY"}]
    item = {"kind": "SWAP", "ccy": "USD", "legs": [(lg, leg_schedule(lg, VAL)) for lg in legs], "maturity": mat,
            "trade": SimpleNamespace(trade_ref="REF")}
    return item, legs


def swaption_rows(p=None) -> list[Row]:
    p = p or _paths()
    D = _bank(p)
    set_eval(VAL)
    h = replica_handle(rijeka_curve())
    rows = []
    for months, years in ((12, 5), (24, 5), (36, 10)):
        expiry = add_months(VAL, months)
        i_e = p.grid.index(expiry)
        sch = ql.Schedule(qd(expiry), qd(date(expiry.year + years, expiry.month, expiry.day)), ql.Period(1, ql.Years), ql.NullCalendar(),
                          ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False)
        probe = ql.OvernightIndexedSwap(ql.Swap.Payer, N, sch, 0.03, ql.Actual360(), null_index(h))
        probe.setPricingEngine(ql.DiscountingSwapEngine(h))
        F = probe.fairRate()
        for k_name, K in (("ATM", F), ("ATM+50", F + 0.005)):
            for payer in (True, False):
                und, legs = _underlying(expiry, years, K, payer)
                item = {"expiry": expiry, "fixed_sched": und["legs"][0][1], "start": expiry, "N": N, "K": K, "vol": 0.0090,
                        "is_payer": payer, "ccy": "USD"}
                v = value_swaption(item, p, i_e, FX, lambda it, pp, j: value_swap(und, pp, j, FX))  # noqa: B023  (called within this iteration only)
                x = D[:, i_e] * v
                se = x.std() / math.sqrt(len(x))
                ois = ql.OvernightIndexedSwap(ql.Swap.Payer if payer else ql.Swap.Receiver, N, sch, K, ql.Actual360(), null_index(h))
                sw = ql.Swaption(ois, ql.EuropeanExercise(qd(expiry)))
                sw.setPricingEngine(ql.JamshidianSwaptionEngine(ql.HullWhite(h, A, SIGMA), h))
                case = f"{months // 12}Yx{years}Y {'payer' if payer else 'receiver'} {k_name}"
                rows.append(Row("CCR paths", case, "E[D·V] at expiry vs QuantLib Jamshidian", x.mean(), sw.NPV(), "standard errors", 4.0,
                                scale=1.0 / se, extra={"se_bp_notional": se * 1e4 / N}))
                if k_name == "ATM" and payer:
                    # before expiry the paths value the option at the Hull-White implied vol of their own model,
                    # so today's value is the exact Hull-White price and nothing steps at expiry
                    v0 = float(value_swaption(item, p, 0, FX, None)[0])
                    rows.append(Row("CCR paths", case, "value today (Bachelier at the HW implied vol) vs QuantLib Jamshidian", v0, sw.NPV(),
                                    "bp of notional", 0.5, scale=1e4 / N,
                                    cause="the paths read P(0,t) from the dated curve at one-day granularity (ccr/simulate.df_fn); "
                                          "QuantLib uses the exact dates"))
                    rows.append(Row("CCR paths", case, "HW implied vol vs the market vol it replaces", item["hw_vol_bp"], item["vol"] * 1e4,
                                    "bp", 40.0, kind="convention", cause="the calibrated (a, σ) against the ATM quote; the gap that used to "
                                                                        "step expected exposure at expiry, now a reported fact"))
    return rows


def caplet_rows(p=None) -> list[Row]:
    from scipy.integrate import quad
    from ccr.simulate import account, growth
    p = p or _paths()
    Aacc = account(p, KEY)
    set_eval(VAL)
    h = replica_handle(rijeka_curve())
    model = ql.HullWhite(h, A, SIGMA)
    B = lambda u, T: (1.0 - math.exp(-A * (T - u))) / A
    yrs = lambda d: (d - VAL).days / 365
    rows = []
    for m_fix, K, kind in ((12, 0.035, "CAP"), (12, 0.040, "CAP"), (36, 0.038, "CAP"), (24, 0.036, "FLOOR")):
        ps, pe = add_months(VAL, m_fix), add_months(VAL, m_fix + 3)
        tau = (pe - ps).days / 360.0
        X = 1.0 + K * tau
        item = {"ccy": "USD", "caplets": [{"type": kind, "K": K, "sign": 1.0, "N": N, "periods": [(ps, pe, pe, tau)], "vol": 0.0085}]}
        case = f"{kind.lower()}let on the compounded rate {ps} to {pe} K={K:.2%}"
        v0 = float(value_caplets(item, p, 0, FX).mean())
        # the payoff itself on each path, discounted on the path to today
        G = growth(p, KEY, yrs(ps), yrs(pe))
        pay = N * (np.maximum(G - X, 0.0) if kind == "CAP" else np.maximum(X - G, 0.0)) / growth(p, KEY, 0.0, yrs(pe))
        rows.append(Row("CCR paths", case, "a caplet's value today vs E[its payoff discounted on the path]", v0, pay.mean(), "standard errors", 4.0,
                        scale=1.0 / (pay.std() / math.sqrt(len(pay)))))
        # a martingale: the value half-way to the period, and a month into it, discounted along the path
        for i in (p.grid.index(ps) // 2, p.grid.index(ps) + 1):
            x = value_caplets(item, p, i, FX) / Aacc[:, i]
            rows.append(Row("CCR paths", f"{case}, seen at {p.grid[i]}", "a caplet's value at a later date, discounted on the path, vs today's", x.mean(), v0, "standard errors", 4.0,
                            scale=1.0 / (x.std() / math.sqrt(len(x)))))
        # the continuous model's price of the same payoff: variance of ln G by quadrature, Black by QuantLib
        t_s, t_e = yrs(ps), yrs(pe)
        var = quad(lambda u, s_=t_s, e_=t_e: SIGMA ** 2 * (B(u, e_) - B(u, s_)) ** 2, 0.0, t_s)[0] + quad(lambda u, e_=t_e: SIGMA ** 2 * B(u, e_) ** 2, t_s, t_e)[0]
        p0 = p.p0[KEY]
        typ = ql.Option.Call if kind == "CAP" else ql.Option.Put
        cont = N * ql.blackFormula(typ, X, p0(t_s) / p0(t_e), math.sqrt(var), p0(t_e))
        rows.append(Row("CCR paths", case, "a caplet's value today vs the continuous Hull-White price (QuantLib Black, variance by quadrature)", v0, cont,
                        "% of value", 6.0, scale=100.0 / cont, kind="convention",
                        cause="the paths carry the rate's variance at their monthly dates only: inside a step the account grows at the rate "
                              "seen at the step's start, so a quarterly period has a few percent less variance than the continuous model "
                              "(3.8 % a year out), and the engine values the caplet at the paths' own variance so that it stays a martingale on them"))
        if kind == "CAP":
            t_fix, t_pay = (ps - VAL).days / 365.0, (pe - VAL).days / 365.0
            fwd_looking = N * (1 + K * tau) * model.discountBondOption(ql.Option.Put, 1 / (1 + K * tau), t_fix, t_pay)
            rows.append(Row("CCR paths", case, "a caplet's value today over QuantLib's caplet on the rate fixed at the period's start (zero-bond put)",
                            v0, fwd_looking, "% of value", 40.0, scale=100.0 / fwd_looking, kind="convention",
                            cause="a rate compounded over its period goes on moving through the period; the caplet fixed at the start is worth less, "
                                  "most for a near period"))
            assert v0 >= fwd_looking * 0.999, (case, v0, fwd_looking)
    return rows


def exposure_rows(p=None) -> list[Row]:
    """The expected exposure of a swap against a strip of QuantLib swaptions (the model validator's benchmark,
    17 November 2026: the first outside figure for an exposure). On a coupon date the swap is what is left of it, so
    the discounted expected positive value of a receive-fixed swap at that date is today's price of a receiver
    swaption expiring then into the remaining swap, and what is owed is the payer swaption's: E[D(t)·max(±V(t), 0)]
    from ccr.valuation.value_swap on the engine's paths against QuantLib's Jamshidian price under the same
    Hull-White (a, σ) and curve. A six-year swap from the valuation date, both legs yearly, at its par rate."""
    p = p or _paths()
    D = _bank(p)
    set_eval(VAL)
    h = replica_handle(rijeka_curve())
    years_ = 6
    mat = date(VAL.year + years_, VAL.month, VAL.day)
    whole = ql.Schedule(qd(VAL), qd(mat), ql.Period(1, ql.Years), ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False)
    probe = ql.OvernightIndexedSwap(ql.Swap.Receiver, N, whole, 0.03, ql.Actual360(), null_index(h))
    probe.setPricingEngine(ql.DiscountingSwapEngine(h))
    K = probe.fairRate()
    und, _legs = _underlying(VAL, years_, K, payer=False)             # we receive fixed
    engine = ql.JamshidianSwaptionEngine(ql.HullWhite(h, A, SIGMA), h)
    rows = []
    for k in range(1, years_):
        when = date(VAL.year + k, VAL.month, VAL.day)
        i = p.grid.index(when)
        v = value_swap(und, p, i, FX)
        sch = ql.Schedule(qd(when), qd(mat), ql.Period(1, ql.Years), ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False)
        for side, sign, kind in (("owed to us", 1.0, ql.Swap.Receiver), ("owed by us", -1.0, ql.Swap.Payer)):
            x = D[:, i] * np.maximum(sign * v, 0.0)
            se = x.std() / math.sqrt(len(x))
            sw = ql.Swaption(ql.OvernightIndexedSwap(kind, N, sch, K, ql.Actual360(), null_index(h)), ql.EuropeanExercise(qd(when)))
            sw.setPricingEngine(engine)
            rows.append(Row("CCR paths", f"6Y receive-fixed swap at par, {side}, at {k}Y", "expected exposure at a coupon date vs a QuantLib Jamshidian swaption",
                            x.mean(), sw.NPV(), "standard errors", 4.0, scale=1.0 / se, extra={"relative": x.mean() / sw.NPV() - 1.0, "se_bp_notional": se * 1e4 / N}))
    return rows


def cva_rows(p=None, on_path: bool = True) -> list[Row]:
    """The waterfall's unilateral CVA and DVA against a strip of QuantLib swaptions (0.53.0; the first outside
    figure for an adjustment). With the exposure read once a year, on the coupon dates, a receive-fixed swap's
    unilateral CVA is LGD · Σ (receiver swaption expiring at t_k into the remaining swap) · (default probability in
    year k), and its DVA the payer swaptions' with our own default: QuantLib's Jamshidian prices under the same
    Hull-White (a, σ) and curve, the survival curve the waterfall's own (spread over LGD). The waterfall is run on
    the engine's paths at those dates with each path's own discounting (ccr.simulate.deflator). `on_path` False
    is the waterfall as it stood until 0.53.0, the expected exposure times today's discount factor."""
    p = p or _paths()
    set_eval(VAL)
    h = replica_handle(rijeka_curve())
    years_ = 6
    mat = date(VAL.year + years_, VAL.month, VAL.day)
    whole = ql.Schedule(qd(VAL), qd(mat), ql.Period(1, ql.Years), ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False)
    probe = ql.OvernightIndexedSwap(ql.Swap.Receiver, N, whole, 0.03, ql.Actual360(), null_index(h))
    probe.setPricingEngine(ql.DiscountingSwapEngine(h))
    K = probe.fairRate()
    und, _legs = _underlying(VAL, years_, K, payer=False)
    engine = ql.JamshidianSwaptionEngine(ql.HullWhite(h, A, SIGMA), h)
    idx = [p.grid.index(date(VAL.year + k, VAL.month, VAL.day)) for k in range(1, years_)]
    V = np.stack([value_swap(und, p, i, FX) for i in idx], axis=1)
    w = deflator(p, KEY)[:, [i - 1 for i in idx]] if on_path else None
    tt = [0.0] + [float(p.t[i]) for i in idx]
    p0 = [float(p.p0[KEY](t)) for t in tt] + [float(p.p0[KEY](tt[-1] + 1.0))]
    lgd, cp_bp, own_bp = 0.6, 120.0, 60.0
    P = WaterfallParams(notional=N, maturity_y=float(years_), dt=1.0, theta=0.04, lgd=lgd, own_lgd=lgd, cp_cds_bp=cp_bp, own_cds_bp=own_bp)
    wf = run_waterfall(V, 0.0, p0, P, CSA.uncollateralised(), deflator=w)
    haz = {bp: hazard(bp, lgd, p0[len(idx)], float(len(idx))) for bp in (cp_bp, own_bp)}        # the CDS, fitted
    q = lambda bp, k: math.exp(-haz[bp] * k)
    cva = dva = 0.0
    for k in range(1, years_):
        when = date(VAL.year + k, VAL.month, VAL.day)
        sch = ql.Schedule(qd(when), qd(mat), ql.Period(1, ql.Years), ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False)
        px = {}
        for kind in (ql.Swap.Receiver, ql.Swap.Payer):
            sw = ql.Swaption(ql.OvernightIndexedSwap(kind, N, sch, K, ql.Actual360(), null_index(h)), ql.EuropeanExercise(qd(when)))
            sw.setPricingEngine(engine)
            px[kind] = sw.NPV()
        cva -= lgd * px[ql.Swap.Receiver] * (q(cp_bp, k - 1) - q(cp_bp, k))
        dva += lgd * px[ql.Swap.Payer] * (q(own_bp, k - 1) - q(own_bp, k))
    how = "discounted on each path" if on_path else "the expected exposure at today's discount factor"
    return [Row("XVA waterfall", f"6Y receive-fixed swap at par, unilateral {name}, {how}", "the waterfall on a yearly grid vs a strip of QuantLib Jamshidian swaptions",
                mine, theirs, "% of the QuantLib figure", 1.5, scale=100.0 / abs(theirs), extra={"relative": mine / theirs - 1.0})
            for name, mine, theirs in (("CVA", wf.cva_unilateral, cva), ("DVA", wf.dva_unilateral, dva))]


def all_rows() -> list[Row]:
    p = _paths()
    return martingale_rows(p) + swaption_rows(p) + caplet_rows(p) + exposure_rows(p) + cva_rows(p)


def test_paths_are_risk_neutral_martingales():
    assert_rows(martingale_rows())


def test_swaption_and_caplet_on_paths_match_quantlib_hull_white():
    p = _paths()
    assert_rows(swaption_rows(p) + caplet_rows(p))


def test_a_swaps_expected_exposure_matches_a_strip_of_quantlib_swaptions():
    rows = exposure_rows()
    assert len(rows) == 10
    assert_rows(rows)
    # and not only within the sampling error: within two per cent of the QuantLib price at every date and side
    # (measured 17 November 2026 at 40,000 paths: −0.6 to +1.3 %, the largest two standard errors out)
    assert max(abs(r.extra["relative"]) for r in rows) < 0.02, [(r.case, round(r.extra["relative"], 4)) for r in rows]


def test_the_waterfalls_unilateral_cva_and_dva_match_a_strip_of_quantlib_swaptions():
    """What the waterfall charged until 0.53.0, the expected exposure at today's discount factor, is kept visible
    by the second assertion. The measurements over four seeds at 40,000 paths are in the methodology (the XVA
    waterfall, "discounted on its own path"); one seed's figure carries about half a per cent of sampling error
    (the model validator, 17 November 2026), which is why the row's tolerance is 1.5 %."""
    p = _paths()
    rows = cva_rows(p)
    assert len(rows) == 2
    assert_rows(rows)
    old = cva_rows(p, on_path=False)
    # a receiver is owed most where discounting is lightest: the product of the means understates what it is owed
    # and overstates what it owes. Read as the DIFFERENCE between the two on the same paths, where the sampling
    # error of the exposure cancels: about 2.2 % of CVA and 2.3 % of DVA at every seed tried, where either figure
    # alone moves by half a per cent from seed to seed
    d_cva = old[0].extra["relative"] - rows[0].extra["relative"]
    d_dva = old[1].extra["relative"] - rows[1].extra["relative"]
    assert d_cva < -0.015 and d_dva > 0.015, (round(d_cva, 4), round(d_dva, 4))


def test_a_swaptions_value_today_is_quantlibs_to_a_cent():
    """On the ticket's year of 365 days. On 365.25, which the paths counted until 16 December 2026, it was 0.1 % low."""
    today = [r for r in swaption_rows() if "value today" in r.metric]
    assert len(today) == 3
    assert all(abs(r.rijeka - r.quantlib) < 0.01 for r in today), [(r.case, r.rijeka - r.quantlib) for r in today]
