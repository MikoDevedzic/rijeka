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
        Measurement(case, "mean reversion recovered", fit["a"], a, fit["a"] - a, "per year", 0.002),
        Measurement(case, "volatility recovered", fit["sigma_bp"], sigma * 1e4, fit["sigma_bp"] - sigma * 1e4, "bp", 0.3),
        Measurement(case, "root mean square error of the fit", fit["fit_rmse_bp"], 0.0, fit["fit_rmse_bp"], "bp of vol", 0.05),
    ]
