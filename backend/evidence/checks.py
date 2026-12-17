"""Checks that need nothing but the engine: an identity or a closed form the engine must satisfy, computed here."""
from __future__ import annotations

import math

from evidence.model import Measurement

# A curve that is not flat, so the check also covers the calibration's use of the curve: 2.5% at the front, about
# 4.5% at ten years (the shape tests/test_calibration_curve.py uses).
def _discount(t: float) -> float:
    if t <= 0:
        return 1.0
    r = 0.045 - 0.020 * math.exp(-t / 3.0) + 0.004 * (t / 10.0) * math.exp(-t / 10.0)
    return math.exp(-r * t)


HW_TRUE = (0.04, 0.0032)                                    # mean reversion a, volatility σ (32bp)
HW_GRID = ((1.0, 5.0), (2.0, 5.0), (5.0, 5.0), (5.0, 10.0), (10.0, 5.0), (1.0, 1.0))      # expiry × tenor, years


def hull_white_calibration_round_trip() -> list[Measurement]:
    """Swaption vols are made by the model at known parameters, then the calibration is run on them from a start
    well away. It must give the parameters back. This says the calibration inverts the model's own formula; it says
    nothing about how well the model fits a market."""
    from pricing.calibration import calibrate_hw1f, hw1f_swaption_vol_normal

    a, sigma = HW_TRUE
    basket = [{"expiry_y": e, "tenor_y": t, "vol_bp": hw1f_swaption_vol_normal(a, sigma, 0.03, e, t, discount_fn=_discount),
               "ticker": f"{e:g}x{t:g}", "role": "evidence", "weight": 1.0} for e, t in HW_GRID]
    fit = calibrate_hw1f(basket, theta=0.03, a_init=0.02, sigma_bp_init=50.0, discount_fn=_discount)
    case = f"six swaptions made at a={a}, σ={sigma * 1e4:g}bp; calibration started at a=0.02, σ=50bp"
    return [
        Measurement(case, "mean reversion recovered", fit["a"], a, fit["a"] - a, "per year", 1e-5),
        Measurement(case, "volatility recovered", fit["sigma_bp"], sigma * 1e4, fit["sigma_bp"] - sigma * 1e4, "bp", 0.01),
        Measurement(case, "root mean square error of the fit", fit["fit_rmse_bp"], 0.0, fit["fit_rmse_bp"], "bp of vol", 0.001),
    ]


# ── The engine held to identities that are proved (proofs/Rijeka/Identities.lean) ────────────────────────────────
# A proof is about the formula. These compute the same quantities with the engine's own code, on chosen cases:
# that is a test, and it is the only tie between the theorem and what is shipped.
_VAL = (2026, 10, 30)
FLOAT_LEGS = (("2027-01-15", "2037-01-15", "QUARTERLY", "ACT/360"), ("2026-12-22", "2031-12-22", "SEMI_ANNUAL", "ACT/365F"),
              ("2027-03-31", "2029-03-31", "MONTHLY", "30/360"), ("2028-06-20", "2058-06-20", "ANNUAL", "ACT/360"))


def _curve():
    from datetime import date, timedelta

    from pricing.curve import Curve
    val = date(*_VAL)
    return Curve(val, df_pillars=[(val + timedelta(days=round(365.25 * y / 4)), _discount(y / 4)) for y in range(1, 141)])


def _float_leg(eff: str, mat: str, freq: str, day_count: str) -> dict:
    # the theorem's own conditions: one curve, each coupon paid the day its period ends, periods without a gap
    return {"leg_type": "FLOAT", "direction": "RECEIVE", "effective_date": eff, "maturity_date": mat, "currency": "USD",
            "notional": 10_000_000, "bdc": "MOD_FOLLOWING", "accrual_bdc": "MOD_FOLLOWING", "payment_lag": 0,
            "discount_curve_id": "USD_SOFR", "forecast_curve_id": "USD_SOFR", "day_count": day_count, "payment_frequency": freq}


def floating_leg_telescopes() -> list[Measurement]:
    """The engine's floating leg against the first discount factor less the last, and a swap at the par rate that
    difference gives against nothing. Four legs, from monthly to yearly and two to thirty years."""
    from datetime import date

    from pricing.ir_swap import price_swap

    curve, val, out = _curve(), date(*_VAL), []
    for eff, mat, freq, dc in FLOAT_LEGS:
        leg = _float_leg(eff, mat, freq, dc)
        priced = price_swap("evidence", [leg], {"USD_SOFR": curve}, val)
        if priced.error:
            raise RuntimeError(priced.error)
        flows = priced.legs[0].cashflows
        outside = (any(cf.payment_date != cf.period_end for cf in flows) or any(a.period_end != b.period_start for a, b in zip(flows, flows[1:]))
                   or leg["discount_curve_id"] != leg["forecast_curve_id"] or flows[0].period_start < val
                   or any(leg.get(k) for k in ("spread", "spread_schedule", "notional_schedule", "payment_lag"))
                   or float(leg.get("leverage") or 1.0) != 1.0)
        if outside:
            raise RuntimeError("the leg is not the one the theorem is about: one curve, each coupon paid at its period's end, "
                               "no gap, no spread or leverage, a level notional, every period ahead")
        n = float(leg["notional"])
        fall = curve.df(flows[0].period_start) - curve.df(flows[-1].period_end)
        case = f"{freq.lower().replace('_', '-')} {dc} from {eff} to {mat}, {len(flows)} periods"
        ours = float(priced.npv)
        out.append(Measurement(case, "floating leg less the fall in the discount factor", ours, n * fall, (ours - n * fall) / n * 1e4,
                               "bp of notional", 1e-8))
        annuity = sum(float(cf.dcf) * curve.df(cf.payment_date) for cf in flows)
        fixed = {**leg, "leg_type": "FIXED", "direction": "PAY", "fixed_rate": fall / annuity}
        swap = price_swap("evidence", [fixed, leg], {"USD_SOFR": curve}, val)
        if swap.error:
            raise RuntimeError(swap.error)
        out.append(Measurement(case, "swap at the par rate", float(swap.npv), 0.0, float(swap.npv) / n * 1e4, "bp of notional", 1e-8))
    return out


def netting_never_increases_exposure() -> list[Measurement]:
    """The engine's expected exposure of three sets of simulated values added together, against the sum of their
    separate expected exposures, at every date: the netted one must never exceed the sum. The values are added here
    and handed to the engine, so this holds the engine's positive part and average to the theorem, not the way it
    gathers trades into a set. No collateral: margin is another calculation."""
    import numpy as np

    from ccr.exposure import exposures
    from pricing.csa import CSA

    rng, t = np.random.default_rng(5), np.linspace(0.0, 5.0, 61)
    sets = [np.cumsum(rng.normal(0.0, s, (4000, 61)), axis=1) * 1e5 + m for s, m in ((1.0, 2e5), (2.0, -3e5), (0.5, 0.0))]
    alone = sum(np.array(exposures(v, t, CSA())["ee"]) for v in sets)
    netted = np.array(exposures(sum(sets), t, CSA())["ee"])
    gap = alone - netted                                      # at each date; the theorem says it is never negative
    excess = float(max(-gap.min(), 0.0))
    case = "three sets of 4,000 simulated value paths, 60 dates, one currency, no collateral"
    return [Measurement(case, "largest excess of the netted expected exposure over the sum of the separate ones", excess, 0.0, excess, "USD", 1e-6,
                        note=f"at every date the netted expected exposure is below the sum; the smallest gap is {float(gap.min()):,.0f} USD "
                             f"and the largest {float(gap.max()):,.0f} USD",
                        detail={"smallest_gap_usd": float(gap.min()), "largest_gap_usd": float(gap.max())})]
