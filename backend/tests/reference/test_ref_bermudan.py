"""Bermudan and European swaptions under Hull-White one-factor against QuantLib.

Rijeka's trinomial tree (pricing/bermudan_swaption.py, HW1FTrinomialTree fitted to the curve by
forward induction) against QuantLib's HullWhite model on the same curve with the same (a, σ):
TreeSwaptionEngine for the Bermudan, JamshidianSwaptionEngine (exact) for the European. Rijeka's tree
needs every exercise time on its grid, so all dates sit on multiples of five days from the valuation
date (365-day periods, a 5-day step); QuantLib takes the same dates. The underlying is single-curve:
annual fixed leg ACT/360 against SOFR projected on the same curve, which is what the tree prices
(swap_pv_at_node telescopes the float leg).

Tolerances are tree convergence, stated in bp of notional: Rijeka's tree against Jamshidian's closed
form, and the two trees against each other."""
from __future__ import annotations

from datetime import timedelta

import QuantLib as ql

from pricing.bermudan import exercise_dates, price_bermudan
from pricing.bermudan_swaption import price_bermudan_swaption_hw1f, price_european_swaption_hw1f_jamshidian
from pricing.swaption import _annuity_and_forward, swap_pay_dates
from tests.reference.refmarket import VAL, Row, assert_rows, null_index, qd, replica_handle, rijeka_curve, set_eval

N = 10_000_000.0
A, SIGMA = 0.03, 0.0085            # mean reversion and normal vol (decimal), typical of the xva calibration
STEP_DAYS = 5


def _setup(first_y: int, years: int):
    set_eval(VAL)
    h = replica_handle(rijeka_curve())
    days = [365 * (first_y + k) for k in range(years + 1)]                   # T0 .. Tn, all multiples of 5 days
    dates = [VAL + timedelta(days=d) for d in days]
    sch = ql.Schedule([qd(d) for d in dates], ql.NullCalendar(), ql.Unadjusted)
    return h, days, dates, sch


def _ql(h, sch, K, payer, exercise_dates, engine: str):
    ois = ql.OvernightIndexedSwap(ql.Swap.Payer if payer else ql.Swap.Receiver, N, sch, K, ql.Actual360(), null_index(h))
    ex = ql.EuropeanExercise(exercise_dates[0]) if len(exercise_dates) == 1 else ql.BermudanExercise(exercise_dates)
    sw = ql.Swaption(ois, ex)
    model = ql.HullWhite(h, A, SIGMA)
    sw.setPricingEngine(ql.JamshidianSwaptionEngine(model, h) if engine == "jamshidian" else ql.TreeSwaptionEngine(model, 400))
    return sw, ois


def _rijeka(h, days, dates, K, payer, exercise_days):
    pay_y = [d / 365.0 for d in days[1:]]
    dcf = [(dates[i + 1] - dates[i]).days / 360.0 for i in range(len(dates) - 1)]
    return price_bermudan_swaption_hw1f(N, K, payer, days[0] / 365.0, pay_y, dcf, [d / 365.0 for d in exercise_days], A, SIGMA,
                                        discount_fn=lambda t: h.discount(t), dt=STEP_DAYS / 365.0)


def bermudan_rows() -> list[Row]:
    rows = []
    for first_y, years in ((1, 5), (2, 8)):
        h, days, dates, sch = _setup(first_y, years)
        _, ois = _ql(h, sch, 0.03, True, [qd(dates[0])], "jamshidian")
        ois.setPricingEngine(ql.DiscountingSwapEngine(h))
        F = ois.fairRate()
        for k_name, K in (("ATM", F), ("ATM+50", F + 0.005), ("ATM-50", F - 0.005)):
            for payer in (True, False):
                case = f"{first_y}Y into {years}Y annual, {'payer' if payer else 'receiver'} {k_name}"
                ex_days = days[:-1]                                           # exercise on every reset into the remaining swap
                r = _rijeka(h, days, dates, K, payer, ex_days)
                berm, _ = _ql(h, sch, K, payer, [qd(VAL + timedelta(days=d)) for d in ex_days], "tree")
                eur_j, _ = _ql(h, sch, K, payer, [qd(dates[0])], "jamshidian")
                eur_t = _rijeka(h, days, dates, K, payer, [days[0]])          # European: the first exercise date only
                rows.append(Row("Bermudan (HW1F)", case, "Bermudan NPV, tree vs QuantLib tree", r.npv, berm.NPV(), "bp of notional",
                                1.0, scale=1e4 / N, cause="two trinomial trees on different grids: convergence"))
                rows.append(Row("Bermudan (HW1F)", case, "European NPV, tree vs QuantLib Jamshidian", eur_t.npv, eur_j.NPV(),
                                "bp of notional", 1.0, scale=1e4 / N, cause="tree discretisation against the closed form"))
                pay_y = [d / 365.0 for d in days[1:]]
                dcf = [(dates[i + 1] - dates[i]).days / 360.0 for i in range(len(dates) - 1)]
                jam = price_european_swaption_hw1f_jamshidian(N, K, payer, days[0] / 365.0, pay_y, dcf, A, SIGMA,
                                                              discount_fn=lambda t: h.discount(t))  # noqa: B023  (called within this iteration only)
                rows.append(Row("European (HW1F)", case, "Jamshidian closed form, Rijeka vs QuantLib", float(jam["npv"]), eur_j.NPV(),
                                "bp of notional", 1e-3, scale=1e4 / N))
    return rows


# ── the pricer of the ticket, P&L and the paths (pricing/bermudan.py) ─────────
FINE = 3000          # the steps of the grid a day's change is read on


def _fd(h, start, pays, K, payer, exercises, s=SIGMA, grid=400):
    """QuantLib's Hull-White finite-difference engine on the same dates, or Jamshidian's formula for one date."""
    sch = ql.Schedule([qd(d) for d in [start] + pays], ql.NullCalendar(), ql.Unadjusted)
    ois = ql.OvernightIndexedSwap(ql.Swap.Payer if payer else ql.Swap.Receiver, N, sch, K, ql.Actual360(), null_index(h))
    model = ql.HullWhite(h, A, s)
    if len(exercises) == 1:
        sw = ql.Swaption(ois, ql.EuropeanExercise(qd(exercises[0])))
        sw.setPricingEngine(ql.FdHullWhiteSwaptionEngine(model, grid, grid, 0, 1e-7))
    else:
        sw = ql.Swaption(ois, ql.BermudanExercise([qd(d) for d in exercises]))
        sw.setPricingEngine(ql.FdHullWhiteSwaptionEngine(model, grid, grid, 0, 1e-7))
    return sw.NPV()


def _a_day_on(h):
    """The same curve a day later, its forwards come true: P(t)/P(1 day), dated from tomorrow."""
    days = list(range(1, 365 * 16))                              # every day: a curve read at fewer points is another curve
    ql.Settings.instance().evaluationDate = qd(VAL + timedelta(days=1))
    one = h.discount(qd(VAL + timedelta(days=1)))
    c = ql.DiscountCurve([qd(VAL + timedelta(days=d)) for d in days], [h.discount(qd(VAL + timedelta(days=d))) / one for d in days], ql.Actual365Fixed())
    c.enableExtrapolation()
    return ql.YieldTermStructureHandle(c)


def pricer_rows() -> list[Row]:
    """The value and every sensitivity on the ticket, each against QuantLib priced again on the moved market."""
    rows = []
    for first_y, years in ((1, 5), (3, 10)):
        set_eval(VAL)
        curve = rijeka_curve()
        h, up = replica_handle(curve), replica_handle(curve.shifted(1.0))
        expiry = VAL + timedelta(days=365 * first_y)
        expiry += timedelta(days=(7 - expiry.weekday()) % 7 if expiry.weekday() > 4 else 0)
        start = expiry + timedelta(days=2)
        end = start.replace(year=start.year + years)
        pays, dates = swap_pay_dates(start, end, 1.0), exercise_dates(expiry, start, end)
        F = _annuity_and_forward(first_y, years, curve, 1.0, VAL, start, end)[1]
        for k_name, K in (("ATM", F), ("ATM+100", F + 0.01), ("ATM-100", F - 0.01)):
            for payer in (True, False):
                case = f"{first_y}Y into {years}Y, {len(dates)} yearly dates, {'payer' if payer else 'receiver'} {k_name}"
                r = price_bermudan(N, K, payer, expiry, start, end, dates, A, curve, VAL, sigma=SIGMA)
                set_eval(VAL)
                q = lambda hh=h, s=SIGMA, ex=dates: _fd(hh, start, pays, K, payer, ex, s)          # noqa: B023,E731
                base = q()
                ref = {"NPV": base, "vega (1bp of σ)": (q(s=SIGMA + 1e-4) - q(s=SIGMA - 1e-4)) / 2, "IR01": q(hh=up) - base, "European NPV": q(ex=dates[:1])}
                # A day's change is the difference of two grids, a few dollars in a million: at 400 steps it wanders by
                # $15 on the long options, as much as the figure. At 3,000 it has settled.
                today = _fd(h, start, pays, K, payer, dates, grid=FINE)
                ref["theta (1 day)"] = _fd(_a_day_on(h), start, pays, K, payer, dates, grid=FINE) - today
                set_eval(VAL)
                got = {"NPV": r["npv"], "vega (1bp of σ)": r["vega"], "IR01": r["ir01"], "European NPV": r["european_npv"], "theta (1 day)": r["theta"]}
                for m, v in ref.items():
                    # a value to a twentieth of a basis point of notional, a sensitivity to less
                    tol = 0.05 if "NPV" in m else 0.003 if m.startswith("theta") else 0.015
                    rows.append(Row("Bermudan (pricer)", case, m, got[m], v, "bp of notional", tol, scale=1e4 / N,
                                    cause="QuantLib's grid, 3,000 steps each way: a day's change is the difference of two of them" if m.startswith("theta")
                                    else "quadrature on closed-form bonds against a finite-difference grid"))
    return rows


def all_rows() -> list[Row]:
    return bermudan_rows() + pricer_rows()


def test_the_pricers_value_and_risk_against_quantlib():
    assert_rows(pricer_rows())


def test_bermudan_and_european_hw1f_against_quantlib():
    assert_rows(bermudan_rows())
