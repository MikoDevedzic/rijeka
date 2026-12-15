"""European swaptions, caps and floors against QuantLib.

Swaptions (pricing/swaption.py, Bachelier on the OIS annuity) against ql.Swaption on an
OvernightIndexedSwap with ql.BachelierSwaptionEngine: same curve, same annual ACT/360 fixed leg, option
time ACT/365F to the exercise date. NPV and vega must agree exactly, for payers and receivers, in and
out of the money, with a negative strike.

Swaption delta two ways: Rijeka's IR01 is the analytic forward delta, A·N(d)·1bp with the annuity held;
a parallel +1bp bump of the curve also moves the annuity and the forward differently from 1bp. The two
are different definitions, both reported; the risk ladder uses bump-and-reprice.

Caps and floors (pricing/cap_floor.py): Rijeka prices each SOFR caplet with Bachelier on the period's
compounded forward, at the option time published for a rate that compounds through its period: the start plus a
third of the period, on ACT/365F (Lyashenko and Mercurio, Looking forward to backward-looking rates, 2019,
section 6.3). The replica rebuilds the same caplets with QuantLib's bachelierBlackFormula on the replica curve
at that time written out here, so the schedule, forwards, discounting, the option time and the formula are checked.

The same caplets are also priced by QuantLib's BlackCompoundingOvernightIndexedCouponPricer on a
CappedFlooredOvernightIndexedCoupon whose cap is on the period's compounded rate. That pricer uses the same
formula between the period's first and last fixing dates, where Rijeka uses the period's start and end: its
last fixing is the day before the period ends, so its option time is a third of a day or so shorter. The engine
is 0.02% to 0.07% of premium above it for that reason alone: the engine's value less the formula's difference
between the two ends is QuantLib's to a thousandth of a percent of premium.

Until 15 December 2026 the engine's option time ran to the middle of the period and was 0.7% to 3.2% of premium
above QuantLib; and until the same day this row passed dailyCapFloor=True, which caps each overnight fixing and is
another instrument (QuantLib values it at a midpoint time), so that difference had been bounded at 3% and not
explained."""
from __future__ import annotations

import math
from datetime import date, timedelta

import QuantLib as ql

from pricing.cap_floor import caplet_schedule, price_cap, price_floor
from pricing.swaption import price_swaption
from tests.reference.refmarket import (FED, VAL, Row, assert_rows, null_index, qd, replica_handle, rijeka_curve, set_eval)

N = 10_000_000.0
A365 = ql.Actual365Fixed()


def _bump(h, bp=1.0):
    return ql.YieldTermStructureHandle(ql.ZeroSpreadedTermStructure(h, ql.QuoteHandle(ql.SimpleQuote(bp * 1e-4)), ql.Continuous,
                                                                     ql.NoFrequency, A365))


def _ql_swaption(h, exercise, start, mat, K, payer, vol):
    idx = null_index(h)
    sch = ql.Schedule(qd(start), qd(mat), ql.Period(1, ql.Years), ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted,
                      ql.DateGeneration.Backward, False)
    ois = ql.OvernightIndexedSwap(ql.Swap.Payer if payer else ql.Swap.Receiver, N, sch, K, ql.Actual360(), idx)
    sw = ql.Swaption(ois, ql.EuropeanExercise(qd(exercise)))
    sw.setPricingEngine(ql.BachelierSwaptionEngine(h, ql.QuoteHandle(ql.SimpleQuote(vol)), A365))
    return sw, ois


# expiry label, exercise date, tenor years, normal vol bp
GRID = [("3M", date(2027, 1, 29), 2, 96.0), ("1Y", date(2027, 10, 29), 5, 90.0), ("5Y", date(2031, 10, 30), 10, 78.0)]


def swaption_rows() -> list[Row]:
    set_eval(VAL)
    c = rijeka_curve()
    h = replica_handle(c)
    rows = []
    for label, ex, ten, vol_bp in GRID:
        start = FED.advance(qd(ex), 2, ql.Days)
        start = date(start.year(), start.month(), start.dayOfMonth())
        mat = date(start.year + ten, start.month, start.day)
        T = (ex - VAL).days / 365.0
        _, ois = _ql_swaption(h, ex, start, mat, 0.03, True, vol_bp / 1e4)
        ois.setPricingEngine(ql.DiscountingSwapEngine(h))
        F = ois.fairRate()
        for k_name, K in (("ATM", F), ("ATM+100", F + 0.01), ("ATM-100", F - 0.01), ("K=-0.25%", -0.0025)):
            for payer in (True, False):
                if k_name == "K=-0.25%" and payer is False:
                    continue
                case = f"{label}x{ten}Y {'payer' if payer else 'receiver'} {k_name}"
                r = price_swaption(N, T, float(ten), K, vol_bp, payer, c, 1.0, VAL, swap_effective_date=start, swap_maturity_date=mat)
                assert r.error is None, r.error
                sw, _ = _ql_swaption(h, ex, start, mat, K, payer, vol_bp / 1e4)
                rows.append(Row("Swaption", case, "NPV", r.npv, sw.NPV(), "bp of notional", 1e-6, scale=1e4 / N))
                if k_name == "ATM":
                    rows.append(Row("Swaption", case, "vega (1bp vol)", r.vega, sw.vega() * 1e-4, "% of vega", 1e-6,
                                    scale=100 / (sw.vega() * 1e-4)))
                    up = _ql_swaption(_bump(h), ex, start, mat, K, payer, vol_bp / 1e4)[0].NPV() - sw.NPV()
                    rows.append(Row("Swaption", case, "delta: analytic forward delta vs +1bp curve bump", r.ir01, up,
                                    "% of delta", 15.0, kind="convention", scale=100 / abs(up),
                                    cause="definition: Rijeka's swaption IR01 is A·N(d)·1bp with the annuity held; the curve bump "
                                          "also discounts the annuity and moves the forward by less than 1bp"))
    return rows


def _third(s, e) -> float:
    """The option time of a caplet on a compounding rate, written here apart from the engine: to the period's start,
    plus a third of the period, in years of 365 days; inside the period, what is left of the same integral."""
    ts, te = (s - VAL).days, (e - VAL).days
    t0 = max(ts, 0)
    return (t0 + (te - t0) ** 3 / (te - ts) ** 2 / 3.0) / 365.0 if te > 0 else 0.0


def _ql_caplets(c, h, sched, K, vol, call: bool) -> tuple[float, float]:
    """Replica: QuantLib's Bachelier formula on the replica curve's forwards and discount factors, Rijeka's
    caplet dates, the option time by the formula above. Returns (pv, pv with vol + 1bp)."""
    pv = pv_v = 0.0
    for cp in sched:
        s, e = cp["start_date"], cp["end_date"]
        tau = (e - s).days / 360.0
        F = (h.discount(qd(s)) / h.discount(qd(e)) - 1) / tau
        T = _third(s, e)
        typ = ql.Option.Call if call else ql.Option.Put
        df = h.discount(qd(e))
        pv += N * tau * ql.bachelierBlackFormula(typ, K, F, vol * math.sqrt(T), df)
        pv_v += N * tau * ql.bachelierBlackFormula(typ, K, F, (vol + 1e-4) * math.sqrt(T), df)
    return pv, pv_v


def _ql_compounded(h, sched, K, vol, call: bool) -> tuple[float, float]:
    """QuantLib's pricer of a cap on each period's compounded rate (dailyCapFloor False: one option on the period's
    rate, not one on each overnight fixing), and Bachelier's formula at that pricer's option time: from the
    valuation date to the period's first fixing, plus a third of the time from the first fixing to the last."""
    idx = null_index(h)
    ovs = ql.ConstantOptionletVolatility(0, ql.NullCalendar(), ql.Unadjusted, vol, A365, ql.Normal)
    pricer = ql.BlackCompoundingOvernightIndexedCouponPricer(ql.OptionletVolatilityStructureHandle(ovs))
    typ = ql.Option.Call if call else ql.Option.Put
    pv = third = 0.0
    for cp in sched:
        s, e = qd(cp["start_date"]), qd(cp["end_date"])
        base = ql.OvernightIndexedCoupon(e, N, s, e, idx, 1.0, 0.0, ql.Date(), ql.Date(), ql.Actual360())
        cf = ql.CappedFlooredOvernightIndexedCoupon(base, K if call else ql.nullDouble(), ql.nullDouble() if call else K, False, False)
        cf.setPricer(pricer)
        pv += abs(base.amount() - cf.amount()) * h.discount(e)
        fixings = base.fixingDates()
        t0, t1 = max(fixings[0] - qd(VAL), 0) / 365.0, (fixings[-1] - qd(VAL)) / 365.0
        tau = (cp["end_date"] - cp["start_date"]).days / 360.0
        F = (h.discount(s) / h.discount(e) - 1) / tau
        third += N * tau * ql.bachelierBlackFormula(typ, K, F, vol * math.sqrt(t0 + (t1 - t0) / 3.0), h.discount(e))
    return pv, third


def cap_rows() -> list[Row]:
    set_eval(VAL)
    c = rijeka_curve()
    h = replica_handle(c)
    rows = []
    for tenor, K, vol_bp, call in ((2.0, 0.036, 85.0, True), (5.0, 0.040, 85.0, True), (5.0, 0.030, 80.0, False), (10.0, 0.045, 75.0, True)):
        sched = caplet_schedule(VAL + timedelta(days=2), tenor, 4)
        fn = price_cap if call else price_floor
        r = fn(N, K, tenor, c, VAL, surface_rows=[], vol_override_bp=vol_bp)
        kind = "cap" if call else "floor"
        case = f"{tenor:g}Y SOFR {kind} K={K:.2%} {vol_bp:g}bp"
        pv, pv_v = _ql_caplets(c, h, sched, K, vol_bp / 1e4, call)
        rows.append(Row("Cap/floor", case, "NPV, replica", r.npv, pv, "% of premium", 0.001, scale=100 / pv))      # Rijeka rounds to cents
        rows.append(Row("Cap/floor", case, "vega (1bp vol), replica", r.vega, pv_v - pv, "% of vega", 0.05, scale=100 / (pv_v - pv)))
        comp, third = _ql_compounded(h, sched, K, vol_bp / 1e4, call)
        gap = 100 * (pv - third) / comp                    # what the two ends of the period are worth, by the formula alone
        rows.append(Row("Cap/floor", case, "NPV less the option-time difference, vs QuantLib's compounded-rate caplet pricer",
                        r.npv - (pv - third), comp, "% of premium", 0.001, scale=100 / comp,
                        cause=f"both use a third of the period (Lyashenko and Mercurio 2019, section 6.3): the engine to the period's "
                              f"end, QuantLib to its last fixing, the day before; on this case the engine is {gap:+.3f}% of premium "
                              "above QuantLib, and all of it is that day",
                        extra={"option_time_difference_pct": gap, "engine_vs_quantlib_pct": 100 * (r.npv / comp - 1)}))
    return rows


def booked_cap_rows() -> list[Row]:
    """A cap as the ticket books it since 2026-11: one float leg with leverage 0 and the strike on its
    embedded_options, priced by the swap pricer (pricing/ir_swap.py → cap_floor._price_strip_core) on the
    leg's own schedule (modified following, New York). Replica: QuantLib's Bachelier formula on those dates,
    forwards from the unadjusted accrual dates, discounted at the payment date, option time to the start plus a third of the period."""
    from pricing.ir_swap import price_swap
    from pricing.schedule import generate_schedule
    from decimal import Decimal
    set_eval(VAL)
    c = rijeka_curve()
    h = replica_handle(c)
    rows = []
    for kind, side, K, eff, mat in (("CAP", "BUY", 0.040, date(2026, 11, 3), date(2031, 11, 3)),
                                    ("FLOOR", "SELL", 0.030, date(2026, 11, 3), date(2029, 11, 3)),
                                    ("CAP", "BUY", 0.038, date(2027, 2, 26), date(2030, 2, 26))):    # a month-end-ish roll
        leg = {"leg_type": "FLOAT", "direction": "RECEIVE", "currency": "USD", "notional": N, "effective_date": str(eff), "maturity_date": str(mat),
               "payment_frequency": "QUARTERLY", "day_count": "ACT/360", "bdc": "MOD_FOLLOWING", "leverage": 0.0,
               "embedded_options": [{"type": kind, "direction": side, "default_strike": K}], "discount_curve_id": "USD_SOFR",
               "forecast_curve_id": "USD_SOFR"}
        r = price_swap("cap", [leg], {"USD_SOFR": c}, VAL)
        assert r.error is None
        sign = 1.0 if side == "BUY" else -1.0
        pv = pv_up = 0.0
        for per in generate_schedule(eff, mat, "QUARTERLY", "ACT/360", Decimal(str(N)), bdc="MOD_FOLLOWING"):
            s, e, pay = per.period_start, per.period_end, per.payment_date
            tau = float(per.dcf)
            F = (h.discount(qd(s)) / h.discount(qd(e)) - 1) / tau
            T = _third(s, e)
            typ = ql.Option.Call if kind == "CAP" else ql.Option.Put
            pv += N * tau * ql.bachelierBlackFormula(typ, K, F, 0.0085 * math.sqrt(T), h.discount(qd(pay)))
            pv_up += N * tau * ql.bachelierBlackFormula(typ, K, F, 0.0086 * math.sqrt(T), h.discount(qd(pay)))
        rows.append(Row("Cap/floor", f"booked {side} {kind} K={K:.2%} {eff}-{mat} (leverage-0 float leg)", "NPV through the swap pricer, replica",
                        r.npv, sign * pv, "% of premium", 1e-6, scale=100 / pv))
        # the option's own figures as the leg reports them since 0.21.2 (the swap ticket's OPTION PV and VEGA/1bp):
        # the value apart from the coupons, and what one basis point of normal vol does to it, each against
        # QuantLib's Bachelier formula on the same dates
        leg_r = r.legs[0]
        rows.append(Row("Cap/floor", f"booked {side} {kind} K={K:.2%} {eff}-{mat} (leverage-0 float leg)", "option value on the leg (option_pv), replica",
                        leg_r.option_pv, sign * pv, "% of premium", 1e-6, scale=100 / pv))
        rows.append(Row("Cap/floor", f"booked {side} {kind} K={K:.2%} {eff}-{mat} (leverage-0 float leg)", "vega on the leg (1bp vol), replica",
                        leg_r.vega, sign * (pv_up - pv), "% of vega", 1e-4, scale=100 / (pv_up - pv)))
    return rows


def all_rows() -> list[Row]:
    return swaption_rows() + cap_rows() + booked_cap_rows()


def test_booked_caps_through_the_swap_pricer():
    assert_rows(booked_cap_rows())


def test_european_swaptions_against_quantlib():
    assert_rows(swaption_rows())


def test_caps_and_floors_against_quantlib():
    assert_rows(cap_rows())
