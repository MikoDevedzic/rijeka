"""
Rijeka — pricer routes (Sprint 4G)

POST /price                      Price a trade -> NPV + Greeks + per-leg PVs
POST /cashflows/generate         Generate + persist cashflow schedule
POST /api/price/par-rate         Solve for par coupon on our bootstrapped curve

Sprint 13 Patch 2: `embedded_options` leg-level optionality wired through
                   `_leg_to_dict`, `LegPreview`, and the preview loop.
                   §1.11.1 gate enforced for IR_SWAPTION with embedded
                   options on underlying (raises NotImplementedError).
Sprint 13 Patch 5: Legacy `cap_strike_schedule` / `floor_strike_schedule`
                   fields dropped from `LegPreview`. The preview loop no
                   longer forwards them to the pricer (they wouldn't exist
                   on the TradeLeg ORM model anyway post-migration 008b).
"""

import json as _json
import math as _math
import uuid
import time as _time
from types import SimpleNamespace
from datetime import date, timedelta
from typing import Dict, List, Optional, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from db.models import Cashflow, Trade, TradeLeg
from api.routes._cashflow_overrides import (  # L4 fix (Site 2)
    snapshot_overrides,
    apply_snapshot,
    orphans_from_snapshot,
)
from db.session import get_db
from middleware.auth import verify_token
from api.routes._errors import internal
from pricing.bootstrap import bootstrap_from_dicts
from pricing.curve import Curve
from pricing.greeks import compute_greeks
from pricing import fixings as _fixings
from pricing.ir_swap import price_swap, price_leg
from pricing.schedule import ScheduleError
from pricing.swaption import price_swaption, _N
from pricing.bermudan_swaption import price_bermudan_swaption_hw1f  # Sprint 13A/B

router = APIRouter()


# ── OIS day count convention per curve ────────────────────────────────────────
# ACT/360 : USD SOFR, EUR ESTR, CHF SARON, SEK SWESTR
# ACT/365F: GBP SONIA, JPY TONAR, AUD AONIA, CAD CORRA, NOK NOWA, NZD, SGD, HKD
CURVE_DC = {
    'USD_SOFR':   'ACT/360',
    'EUR_ESTR':   'ACT/360',
    'GBP_SONIA':  'ACT/365F',
    'JPY_TONAR':  'ACT/365F',
    'JPY_TONA':   'ACT/365F',   # the demo feed and the ticket book JPY on this id
    'CHF_SARON':  'ACT/360',
    'AUD_AONIA':  'ACT/365F',
    'CAD_CORRA':  'ACT/365F',
    'SGD_SORA':   'ACT/365F',
    'SEK_SWESTR': 'ACT/360',
    'NOK_NOWA':   'ACT/365F',
    'NZD_NZIONA': 'ACT/365F',
    'HKD_HONIA':  'ACT/365F',
    'DKK_DESTR':  'ACT/360',
    'MXN_TIIE':   'ACT/360',
}

# Settlement calendar per curve (for bootstrap period generation)
CURVE_CAL = {
    'USD_SOFR':   'NEW_YORK',
    'EUR_ESTR':   'TARGET',
    'GBP_SONIA':  'LONDON',
    'JPY_TONAR':  'TOKYO',
    'JPY_TONA':   'TOKYO',   # the demo feed and the ticket book JPY on this id
    'CHF_SARON':  'ZURICH',
    'AUD_AONIA':  'SYDNEY',
    'CAD_CORRA':  'TORONTO',
    'SGD_SORA':   'NEW_YORK',
    'SEK_SWESTR': 'NEW_YORK',
    'NOK_NOWA':   'NEW_YORK',
    'NZD_NZIONA': 'NEW_YORK',
    'HKD_HONIA':  'NEW_YORK',
    'DKK_DESTR':  'TARGET',
    'MXN_TIIE':   'NEW_YORK',
}

# Settlement days per curve (0=GBP/AUD, 1=CAD, 2=most others)
CURVE_SPOT_LAG = {
    'USD_SOFR':   2,
    'EUR_ESTR':   2,
    'GBP_SONIA':  0,
    'JPY_TONAR':  2,
    'JPY_TONA':   2,   # the demo feed and the ticket book JPY on this id
    'CHF_SARON':  2,
    'AUD_AONIA':  0,
    'CAD_CORRA':  1,
    'SGD_SORA':   2,
    'SEK_SWESTR': 2,
    'NOK_NOWA':   2,
    'NZD_NZIONA': 0,
    'HKD_HONIA':  2,
    'DKK_DESTR':  2,
    'MXN_TIIE':   1,
}

# CCY derived from curve_id
CURVE_CCY = {
    'USD_SOFR':   'USD',
    'EUR_ESTR':   'EUR',
    'GBP_SONIA':  'GBP',
    'JPY_TONAR':  'JPY',
    'JPY_TONA':   'JPY',   # the demo feed and the ticket book JPY on this id
    'CHF_SARON':  'CHF',
    'AUD_AONIA':  'AUD',
    'CAD_CORRA':  'CAD',
    'SGD_SORA':   'SGD',
    'SEK_SWESTR': 'SEK',
    'NOK_NOWA':   'NOK',
    'NZD_NZIONA': 'NZD',
    'HKD_HONIA':  'HKD',
    'DKK_DESTR':  'DKK',
    'MXN_TIIE':   'MXN',
}

# Settlement days per currency (for par rate solver)
CCY_SETTLE = {
    'USD': 2, 'EUR': 2, 'GBP': 0, 'JPY': 2,
    'CHF': 2, 'AUD': 0, 'CAD': 1, 'NZD': 0,
    'SGD': 2, 'HKD': 2, 'NOK': 2, 'SEK': 2,
    'DKK': 2, 'MXN': 1,
}


# ── Input models ──────────────────────────────────────────────────────────────

class CurveQuote(BaseModel):
    tenor: str
    quote_type: str
    rate: float
    fra_start_tenor: Optional[str] = None
    day_count: Optional[str] = None


class CurveInput(BaseModel):
    curve_id: str
    flat_rate: Optional[float] = None
    quotes: Optional[List[CurveQuote]] = None
    # A scenario: every quote the curve is built from moved by `shift_flat_bp`, and the quote at a tenor by its own
    # entry of `shift_bp` on top ({"5Y": 10}). They move the quotes sent, or the saved snapshot's when none are
    # sent, before the bootstrap: no shift is the curve as it always was, quote for quote.
    shift_flat_bp: Optional[float] = None
    shift_bp: Optional[Dict[str, float]] = None


class PriceRequest(BaseModel):
    trade_id: str
    valuation_date: Optional[date] = None
    curves: List[CurveInput]
    # the caller reads `state` in the answer: a digital-asset trade from its fixing date on is then answered as a
    # FIXED or SETTLED view (currencies.price_booked) instead of the 422 or live quote an older client expects
    states: bool = False


class CashflowGenRequest(BaseModel):
    trade_id: str
    valuation_date: Optional[date] = None
    curves: List[CurveInput]


class ParRateRequest(BaseModel):
    curve_id:          str
    valuation_date:    Optional[date] = None
    effective_date:    str
    maturity_date:     str
    currency:          str  = 'USD'
    notional:          float = 10_000_000
    fixed_pay_freq:    str  = 'ANNUAL'
    fixed_day_count:   str  = 'ACT/360'
    fixed_bdc:         str  = 'MOD_FOLLOWING'
    fixed_calendar:    Optional[str] = None      # the calendar the fixed leg rolls on; left out, the currency's
    fixed_payment_lag: int  = 2
    direction:         str  = 'PAY'
    float_index:       str  = 'SOFR'
    float_reset_freq:  str  = 'DAILY'
    float_pay_freq:    str  = 'ANNUAL'
    float_day_count:   str  = 'ACT/360'
    float_bdc:         str  = 'MOD_FOLLOWING'
    float_calendar:    Optional[str] = None
    float_payment_lag: int  = 2
    spread:            float = 0.0
    leverage:          float = 1.0
    # the schedule's terms, the same on both legs as the ticket sets them (0.68.0): left out, as before
    stub_type:         Optional[str] = 'SHORT_FRONT'
    accrual_bdc:       Optional[str] = None
    roll_convention:   Optional[str] = None

    @field_validator("accrual_bdc")
    @classmethod
    def _accrual_bdc(cls, v):
        from pricing.schedule import normalise_accrual_bdc
        return None if v in (None, "") else normalise_accrual_bdc(v)

    @field_validator("roll_convention")
    @classmethod
    def _roll_convention(cls, v):
        from pricing.schedule import normalise_roll
        return normalise_roll(v)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _leg_to_dict(leg: TradeLeg) -> dict:
    return {
        "id":                str(leg.id) if leg.id else "",
        "leg_ref":           leg.leg_ref or "",
        "leg_seq":           leg.leg_seq or 0,
        "leg_type":          leg.leg_type or "FIXED",
        "direction":         leg.direction or "PAY",
        "currency":          leg.currency or "USD",
        "notional":          float(leg.notional) if leg.notional is not None else 0.0,
        "notional_type":     leg.notional_type or "BULLET",
        "effective_date":    str(leg.effective_date) if leg.effective_date else None,
        "maturity_date":     str(leg.maturity_date) if leg.maturity_date else None,
        "first_period_start": str(leg.first_period_start) if leg.first_period_start else None,
        "last_period_end":   str(leg.last_period_end) if leg.last_period_end else None,
        "day_count":         leg.day_count or "ACT/360",
        "payment_frequency": leg.payment_frequency or "QUARTERLY",
        "reset_frequency":   leg.reset_frequency,
        "bdc":               leg.bdc or "MOD_FOLLOWING",
        "stub_type":         leg.stub_type or "SHORT_FRONT",
        # held in the leg's terms (no column): the convention its period dates take and the day they roll on
        "accrual_bdc":       (leg.terms or {}).get("accrual_bdc"),
        "roll_convention":   (leg.terms or {}).get("roll_convention"),
        "payment_lag":       int(leg.payment_lag) if leg.payment_lag is not None else 0,
        "payment_calendar":  getattr(leg, "payment_calendar", None),
        "fixed_rate":        float(leg.fixed_rate) if leg.fixed_rate is not None else 0.0,
        "spread":            float(leg.spread) if leg.spread is not None else 0.0,
        "forecast_curve_id": leg.forecast_curve_id,
        "discount_curve_id": leg.discount_curve_id,
        "cap_rate":          float(leg.cap_rate) if leg.cap_rate is not None else None,
        "floor_rate":        float(leg.floor_rate) if leg.floor_rate is not None else None,
        "leverage":          float(leg.leverage) if leg.leverage is not None else 1.0,
        "ois_compounding":   leg.ois_compounding,
        "fixed_rate_schedule": leg.fixed_rate_schedule if leg.fixed_rate_schedule else None,
        "notional_schedule":   leg.notional_schedule  if leg.notional_schedule  else None,
        "custom_cashflows":    (leg.terms or {}).get("custom_cashflows"),  # Sprint 11
        # Sprint 13 Patch 2 — leg-level embedded optionality (PRODUCT_TAXONOMY §1.11)
        "embedded_options":    list(leg.embedded_options) if leg.embedded_options else [],
    }


def _require_trader(user: dict) -> None:
    role = user.get("user_metadata", {}).get("role", "viewer").lower()
    if role not in ("trader", "admin"):
        raise HTTPException(status_code=403, detail="Trader or Admin role required")


def _may_price(user: dict) -> None:
    """A trader, an admin, or a guest (middleware/guest.py): for the three routes that price what is in the request and
    store nothing. Only they call this; every other route of the desk keeps `_require_trader`, which no guest passes."""
    if user.get("is_guest"):
        return
    _require_trader(user)


_BOOTSTRAP_CACHE: dict = {}
_BOOTSTRAP_CACHE_MAX = 4096


CURVE_SHIFT_BOUND_BP = 1000.0     # a scenario moves a quote by at most this much, either way
CURVE_SHIFT_MAX_TENORS = 80       # and names at most this many tenors


def _curve_shift(ci: CurveInput):
    """The scenario on a curve as a function of a quote's tenor, in decimal rate (0.0001 a bp); None when there is
    none. Raises ValueError on a shift that is not a finite number within the bound, which the routes answer as 422."""
    flat, by = ci.shift_flat_bp or 0.0, ci.shift_bp or {}
    if len(by) > CURVE_SHIFT_MAX_TENORS:
        raise ValueError(f"a curve shift names at most {CURVE_SHIFT_MAX_TENORS} tenors")
    for v in (flat, *by.values()):
        if not isinstance(v, (int, float)) or v != v or abs(v) > CURVE_SHIFT_BOUND_BP:
            raise ValueError(f"a curve shift is a number of basis points within ±{CURVE_SHIFT_BOUND_BP:.0f}")
    if abs(flat) + max((abs(v) for v in by.values()), default=0.0) > CURVE_SHIFT_BOUND_BP:
        raise ValueError(f"a curve shift is within ±{CURVE_SHIFT_BOUND_BP:.0f} basis points in all")
    if not flat and not any(by.values()):
        return None
    own = {str(k).strip().upper(): float(v) for k, v in by.items()}
    return lambda tenor: (flat + own.get(str(tenor or '').strip().upper(), 0.0)) / 10000.0


def _build_curve(ci: CurveInput, valuation_date: date, db: Session, user_id: str) -> Curve:
    """
    Build a Curve. Priority:
      1. quotes[] with >= 2 entries -> bootstrap
      2. flat_rate                  -> flat forward
      3. DB latest snapshot         -> bootstrap from saved market data (user-scoped)
    """
    curve_dc       = CURVE_DC.get(ci.curve_id, 'ACT/360')
    curve_cal      = CURVE_CAL.get(ci.curve_id, 'NEW_YORK')
    curve_spot_lag = CURVE_SPOT_LAG.get(ci.curve_id, 2)
    curve_ccy      = CURVE_CCY.get(ci.curve_id, 'USD')

    shift = _curve_shift(ci)
    valid_quotes = [q for q in (ci.quotes or []) if q.rate is not None]
    if len(valid_quotes) >= 2:
        dicts = []
        for q in valid_quotes:
            qt = q.quote_type
            dc = "ACT/360" if qt == "DEPOSIT" else curve_dc
            dicts.append({
                "tenor":      q.tenor,
                "quote_type": qt,
                "rate":       q.rate + shift(q.tenor) if shift else q.rate,
                "day_count":  dc,
                "calendar":   curve_cal,
                "currency":   curve_ccy,
                "spot_lag":   curve_spot_lag,
            })
        # The same quotes on the same date bootstrap to the same curve: a full-revaluation
        # VaR or a stress run reprices every trade of the book on each shifted market, and
        # without this every trade would bootstrap the curve again.
        key = (ci.curve_id, valuation_date, tuple((d["tenor"], d["quote_type"], float(d["rate"]), d["day_count"]) for d in dicts))
        curve = _BOOTSTRAP_CACHE.get(key)
        if curve is None:
            if len(_BOOTSTRAP_CACHE) >= _BOOTSTRAP_CACHE_MAX:
                _BOOTSTRAP_CACHE.clear()
            curve = _BOOTSTRAP_CACHE[key] = bootstrap_from_dicts(valuation_date, dicts)
        return curve

    if ci.flat_rate is not None:
        # a flat curve has one rate and no tenors: the flat shift moves it, a tenor's own shift has nothing to move
        if any((ci.shift_bp or {}).values()):
            raise ValueError("a flat curve has no tenors to shift: send shift_flat_bp")
        return Curve(valuation_date=valuation_date, flat_rate=float(ci.flat_rate) + (ci.shift_flat_bp or 0.0) / 10000.0)

    # DB snapshot.
    # NOTE: this deliberately takes the LATEST snapshot with no date filter —
    # refusing to price because the snap is a day behind would be worse. But
    # the caller has to be TOLD: valuing today off a month-old curve without
    # comment is not acceptable in a valuation product. The snapshot date is
    # attached to the Curve and surfaced in the pricing response.
    try:
        result = db.execute(
            text("SELECT quotes, valuation_date FROM market_data_snapshots WHERE curve_id = :cid AND user_id = :user_id ORDER BY valuation_date DESC LIMIT 1"),
            {"cid": ci.curve_id, "user_id": user_id}
        )
        row = result.fetchone()
        if row and row.quotes:
            raw = row.quotes if isinstance(row.quotes, list) else _json.loads(row.quotes)
            db_quotes = []
            for q in raw:
                if not q.get("enabled", True) or q.get("rate") is None:
                    continue
                qt = _map_qt(q.get("quote_type", "OIS"))
                dc = "ACT/360" if qt == "DEPOSIT" else curve_dc
                db_quotes.append({
                    "tenor":      q.get("tenor"),
                    "quote_type": qt,
                    "rate":       float(q.get("rate", 0)) / 100 + (shift(q.get("tenor")) if shift else 0.0),
                    "day_count":  dc,
                    "calendar":   curve_cal,
                    "currency":   curve_ccy,
                    "spot_lag":   curve_spot_lag,
                })
            print(f"[PRICER] DB snapshot for '{ci.curve_id}': {len(db_quotes)} quotes, "
                  f"dc={curve_dc}, cal={curve_cal}, spot_lag={curve_spot_lag}, "
                  f"first={db_quotes[0] if db_quotes else None}")
            if len(db_quotes) >= 2:
                crv = bootstrap_from_dicts(valuation_date, db_quotes)
                # Stamp provenance so staleness can be reported downstream.
                try:
                    crv.snapshot_date = row.valuation_date
                except Exception:
                    pass
                return crv
    except Exception as _db_err:
        print(f"[PRICER] DB curve load failed for '{ci.curve_id}': {_db_err}")

    raise ValueError(
        f"Curve '{ci.curve_id}': no quotes, flat_rate, or saved snapshot. "
        f"Go to MARKET DATA and click SAVE TO DB."
    )


def _map_qt(qt: str) -> str:
    return {
        "OISDeposit": "DEPOSIT", "OIS": "OIS_SWAP", "BASIS": "IRS",
        "FRA": "FRA", "FUTURES": "FUTURES", "Deposit": "DEPOSIT", "IRS": "IRS",
    }.get(qt, "OIS_SWAP")


def _curve_mode(curves: List[CurveInput]) -> str:
    for ci in curves:
        if ci.quotes and len([q for q in ci.quotes if q.rate is not None]) >= 2:
            return "bootstrapped"
    return "db-snapshot"


# How far behind the valuation date a market snapshot may fall before we say so.
# One business day of lag is normal; a week is a different market.
CURVE_STALE_WARN_DAYS = 3
CURVE_STALE_ALERT_DAYS = 7


def curve_staleness(curves_map: dict, valuation_date: date) -> dict:
    """
    Report how old the market data behind a valuation is.

    _build_curve takes the most recent snapshot with no date filter, so a
    valuation will happily run off weeks-old quotes. That is often the right
    behaviour — but it must never be silent.
    """
    out = {"valuation_date": str(valuation_date), "curves": [], "max_stale_days": 0,
           "status": "ok", "message": None}
    worst = 0
    for cid, crv in (curves_map or {}).items():
        snap = getattr(crv, "snapshot_date", None)
        days = None
        if snap is not None:
            try:
                days = (valuation_date - snap).days
            except Exception:
                days = None
        out["curves"].append({
            "curve_id": cid,
            "snapshot_date": str(snap) if snap is not None else None,
            "stale_days": days,
        })
        if days is not None and days > worst:
            worst = days
    out["max_stale_days"] = worst
    if worst >= CURVE_STALE_ALERT_DAYS:
        out["status"] = "alert"
        out["message"] = f"Market data is {worst} days behind the valuation date."
    elif worst >= CURVE_STALE_WARN_DAYS:
        out["status"] = "warn"
        out["message"] = f"Market data is {worst} days behind the valuation date."
    return out


def _check_ir_swaption_embedded_options_gate(instrument_type: Optional[str], legs: list) -> None:
    """
    Sprint 13 — PRODUCT_TAXONOMY §1.11.1 gate.

    Swaptions on capped, floored, or collared underlyings are schema-valid
    after migration 008a but not yet validated against market. Phase 1 pricer
    rejects with NotImplementedError rather than silently running the vanilla
    SABR/Bachelier swaption engine (or the forward-shifted IR_SWAP engine)
    on non-vanilla underlying data — either would mis-price by 30–200 bp
    depending on moneyness.

    Gate conditions (ALL must hold to trigger):
      - instrument_type == 'IR_SWAPTION'
      - at least one leg has non-empty `embedded_options`

    Phase 2 lifts this gate after:
      1. Joint HW1F calibration to swaption + cap grids
      2. Monotonicity-checked Jamshidian with MC fallback
      3. QuantLib reference rows (≥3) passing within tolerance
      4. Methodology note published on rijeka.app

    The gate is intentionally located at the pricer boundary — NOT the
    booking boundary. Booking such a trade is allowed (the schema is
    forward-compatible for Phase 2). Only pricing is blocked.
    """
    if instrument_type != "IR_SWAPTION":
        return
    for leg in legs or []:
        if isinstance(leg, dict):
            embedded = leg.get("embedded_options")
        else:
            embedded = getattr(leg, "embedded_options", None)
        if embedded:
            raise NotImplementedError(
                "Swaptions on capped, floored, or collared underlyings are "
                "scoped for Phase 2. The instrument is schema-valid but "
                "pricing is not yet validated against market. Contact "
                "miko@rijeka.app for pre-release access. See "
                "PRODUCT_TAXONOMY.md §1.11.1."
            )


_IR = {"IR_SWAP","OIS_SWAP","BASIS_SWAP","XCCY_SWAP","CAPPED_SWAP","FLOORED_SWAP",
       "COLLARED_SWAP","CALLABLE_SWAP","CANCELLABLE_SWAP","IR_SWAPTION",
       "BERMUDAN_SWAPTION","IR_CAP","IR_FLOOR",
       "IR_COLLAR","FRA"}


# ── Par rate bisection solver ─────────────────────────────────────────────────

def _solve_par_rate(
    fixed_leg: dict,
    float_leg: dict,
    curves: dict,
    valuation_date: date,
) -> float:
    """Bisection: find fixed rate making NPV = 0. Converges to $0.01 within 60 iterations."""
    def npv_at_rate(rate: float) -> float:
        fl = dict(fixed_leg)
        fl["fixed_rate"] = rate
        disc_id = fl.get("discount_curve_id", "USD_SOFR")
        fore_id = float_leg.get("forecast_curve_id", disc_id)
        disc_c  = curves.get(disc_id) or list(curves.values())[0]
        fore_c  = curves.get(fore_id) or disc_c
        lr_fix  = price_leg(fl,        disc_c, None,   valuation_date)
        lr_flt  = price_leg(float_leg, disc_c, fore_c, valuation_date)
        return lr_fix.pv + lr_flt.pv

    lo, hi  = 0.00001, 0.20000
    npv_lo  = npv_at_rate(lo)
    for _ in range(60):
        mid     = (lo + hi) / 2.0
        npv_mid = npv_at_rate(mid)
        if abs(npv_mid) < 0.01:
            return mid
        if npv_lo * npv_mid < 0:
            hi = mid
        else:
            lo = mid; npv_lo = npv_mid
    return (lo + hi) / 2.0


# ── POST /api/price/par-rate ──────────────────────────────────────────────────

@router.post("/api/price/par-rate")
def compute_par_rate(
    req: ParRateRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(verify_token),
):
    _may_price(user)
    val_date = req.valuation_date or date.today()
    ci = CurveInput(curve_id=req.curve_id, quotes=[])
    try:
        curve = _build_curve(ci, val_date, db, user["sub"])
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Cannot build curve: {e}")

    curves = {req.curve_id: curve}
    import uuid
    fixed_dir = req.direction
    float_dir = "RECEIVE" if fixed_dir == "PAY" else "PAY"
    fixed_leg = {
        "id": str(uuid.uuid4()), "leg_ref": "FIXED-1", "leg_type": "FIXED",
        "direction": fixed_dir, "currency": req.currency,
        "notional": req.notional, "notional_type": "BULLET",
        "effective_date": req.effective_date, "maturity_date": req.maturity_date,
        "day_count": req.fixed_day_count, "payment_frequency": req.fixed_pay_freq,
        "bdc": req.fixed_bdc, "stub_type": req.stub_type or "SHORT_FRONT", "payment_calendar": req.fixed_calendar,
        "accrual_bdc": req.accrual_bdc, "roll_convention": req.roll_convention,
        "payment_lag": req.fixed_payment_lag,
        "fixed_rate": 0.0, "spread": 0.0,
        "discount_curve_id": req.curve_id, "forecast_curve_id": None,
    }
    float_leg = {
        "id": str(uuid.uuid4()), "leg_ref": "FLOAT-1", "leg_type": "FLOAT",
        "direction": float_dir, "currency": req.currency,
        "notional": req.notional, "notional_type": "BULLET",
        "effective_date": req.effective_date, "maturity_date": req.maturity_date,
        "day_count": req.float_day_count, "payment_frequency": req.float_pay_freq,
        "reset_frequency": req.float_reset_freq,
        "bdc": req.float_bdc, "stub_type": req.stub_type or "SHORT_FRONT", "payment_calendar": req.float_calendar,
        "accrual_bdc": req.accrual_bdc, "roll_convention": req.roll_convention,
        "payment_lag": req.float_payment_lag,
        "fixed_rate": 0.0, "spread": req.spread, "leverage": req.leverage,
        "discount_curve_id": req.curve_id, "forecast_curve_id": req.curve_id,
    }
    try:
        par_rate = _solve_par_rate(fixed_leg, float_leg, curves, val_date)
    except Exception as e:
        raise internal(500, "Par rate solver error", e)

    fixed_leg["fixed_rate"] = par_rate
    disc_c = curves[req.curve_id]
    lr_fix = price_leg(fixed_leg, disc_c, None,   val_date)
    lr_flt = price_leg(float_leg, disc_c, disc_c, val_date)
    npv_check = lr_fix.pv + lr_flt.pv
    return {
        "par_rate":      round(par_rate * 100, 6),
        "par_rate_dec":  par_rate,
        "npv_check":     round(npv_check, 2),
        "curve_id":      req.curve_id,
        "valuation_date": str(val_date),
        "effective_date": req.effective_date,
        "maturity_date":  req.maturity_date,
    }


# ── Trade snapshot cache ──────────────────────────────────────────────────────
# A P&L explain, a ladder, a stress run or a full-revaluation VaR reprices the same
# trade hundreds of times on different markets; the trade and its legs do not change
# between those calls, and each database round trip to the hosted Postgres costs more
# than the pricing itself. The snapshot holds the plain fields the pricer reads and
# lives a short while; the routes that change a trade or a leg drop it.
_TRADE_CACHE: dict[tuple[str, str], tuple[float, Any, list[dict]]] = {}
TRADE_CACHE_TTL_SECONDS = 90.0
_TRADE_CACHE_MAX = 2048
_TRADE_FIELDS = ("id", "trade_ref", "instrument_type", "structure", "asset_class", "effective_date", "maturity_date",
                 "discount_curve_id", "forecast_curve_id", "terms", "notional", "notional_ccy", "user_id", "status")


def _trade_snapshot(trade_id: str, user_id: str):
    hit = _TRADE_CACHE.get((trade_id, user_id))
    if hit is None:
        return None
    if _time.monotonic() - hit[0] > TRADE_CACHE_TTL_SECONDS:
        _TRADE_CACHE.pop((trade_id, user_id), None)
        return None
    return hit[1], hit[2]


def _remember_trade(trade_id: str, user_id: str, trade, legs: list[dict]):
    snap = SimpleNamespace(**{f: getattr(trade, f, None) for f in _TRADE_FIELDS})
    if len(_TRADE_CACHE) >= _TRADE_CACHE_MAX:
        _TRADE_CACHE.clear()
    _TRADE_CACHE[(trade_id, user_id)] = (_time.monotonic(), snap, [dict(l) for l in legs])
    return snap


def invalidate_trade_cache(trade_id=None) -> None:
    """Called by every route that books, amends or deletes a trade or a leg."""
    if trade_id is None:
        _TRADE_CACHE.clear()
        return
    for key in [k for k in _TRADE_CACHE if k[0] == str(trade_id)]:
        _TRADE_CACHE.pop(key, None)


# ── POST /price ───────────────────────────────────────────────────────────────

@router.post("/price")
def price_trade(
    request: PriceRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(verify_token),
):
    _require_trader(user)
    user_id_uuid = uuid.UUID(user["sub"])
    val_date = request.valuation_date or date.today()

    cached = _trade_snapshot(str(request.trade_id), str(user_id_uuid))
    if cached is not None:
        trade, legs = cached[0], [dict(l) for l in cached[1]]
    else:
        trade = db.query(Trade).filter(Trade.id == request.trade_id, Trade.user_id == user_id_uuid).first()
        if not trade:
            raise HTTPException(status_code=404, detail="Trade not found")

        # Currency trades (FX spot / forward / NDF, crypto forwards) have no legs:
        # priced from trade.terms on one model (api/routes/currencies.py)
        from api.routes.currencies import CURRENCY_INSTRUMENTS, price_booked as _price_currency
        if str(trade.instrument_type or "").upper() in CURRENCY_INSTRUMENTS:
            return _price_currency(trade, db, user, val_date, states=bool(getattr(request, "states", False)))

        orm_legs = (
            db.query(TradeLeg)
            .filter(TradeLeg.trade_id == request.trade_id, TradeLeg.user_id == user_id_uuid)
            .order_by(TradeLeg.leg_seq)
            .all()
        )
        if not orm_legs:
            raise HTTPException(status_code=422, detail="Trade has no legs")

        legs = [_leg_to_dict(leg) for leg in orm_legs]
        trade = _remember_trade(str(request.trade_id), str(user_id_uuid), trade, legs)
    # A leg booked without its own dates or curves takes the trade's: the ticket books legs
    # that way, and a schedule or a discount curve must never be missing in silence.
    for lg in legs:
        if not lg.get("effective_date") and trade.effective_date:
            lg["effective_date"] = str(trade.effective_date)
        if not lg.get("maturity_date") and trade.maturity_date:
            lg["maturity_date"] = str(trade.maturity_date)
        if not lg.get("discount_curve_id"):
            lg["discount_curve_id"] = trade.discount_curve_id or next(iter(c.curve_id for c in request.curves), None)
        if not lg.get("forecast_curve_id") and str(lg.get("leg_type", "")).upper() == "FLOAT":
            lg["forecast_curve_id"] = trade.forecast_curve_id or lg["discount_curve_id"]

    # Sprint 13 — PRODUCT_TAXONOMY §1.11.1: gate IR_SWAPTION on underlying with embedded options
    try:
        _check_ir_swaption_embedded_options_gate(trade.instrument_type, legs)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc))

    # a leg with embedded caplets or floorlets (a capped floater; a cap, floor or collar booked as a
    # zero-participation float leg) prices them off the cap vol surface, as the preview does
    if any(lg.get("embedded_options") for lg in legs):
        _rows = _load_cap_surface(db, val_date.isoformat(), user["sub"])
        for lg in legs:
            if lg.get("embedded_options"):
                lg["_vol_surface_rows"] = _rows

    curves: dict = {}
    for ci in request.curves:
        try:
            curves[ci.curve_id] = _build_curve(ci, val_date, db, user["sub"])
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Curve '{ci.curve_id}': {exc}")

    if not curves:
        raise HTTPException(status_code=422, detail="At least one curve required")

    # Curve pillars for UI display
    curve_pillars = {}
    for cid, curve in curves.items():
        pils = []
        for d, df_val in curve._df_pillars:
            t = (d - val_date).days / 365.25
            if t <= 0 or df_val <= 0:
                continue
            zero_rate = -_math.log(df_val) / t if t > 0 else 0.0
            pils.append({
                "date":      d.isoformat(),
                "zero_rate": round(zero_rate * 100, 4),
                "df":        round(df_val, 8),
                "t":         round(t, 4),
            })
        curve_pillars[cid] = pils

    try:
        # currency trades never reach here: they return through currencies.price_booked above
        fixing_lookup, fixing_notes = _fixings.lookup_for(db, user["sub"], legs)
        result = price_swap(
            trade_id=str(trade.id), legs=legs, curves=curves, valuation_date=val_date, fixing_lookup=fixing_lookup
        )
    except ScheduleError as exc:          # terms that make no schedule: the caller's to mend, not a fault
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise internal(500, "Pricing error", exc)
    if getattr(result, "error", None):
        raise HTTPException(status_code=422, detail=f"Pricing error: {result.error}")

    greeks = None
    try:
        greeks = compute_greeks(
            trade_id=str(trade.id), legs=legs, curves=curves,
            valuation_date=val_date, base_npv=float(result.npv or 0), fixing_lookup=fixing_lookup
        )
    except Exception:
        pass

    def _lr(lr):
        return {
            "leg_id":    str(lr.leg_id),
            "leg_ref":   lr.leg_ref,
            "leg_type":  lr.leg_type,
            "direction": lr.direction,
            "currency":  lr.currency,
            "pv":        float(lr.pv)        if lr.pv is not None else None,
            "ir01":      float(lr.ir01)      if hasattr(lr, 'ir01') else None,
            "ir01_disc": float(lr.ir01_disc) if hasattr(lr, 'ir01_disc') else None,
            # the leg's embedded caps and floors on their own (pv above includes them); None when it has none
            "option_pv":       float(lr.option_pv) if getattr(lr, "option_pv", None) is not None else None,
            "vega":            float(lr.vega) if getattr(lr, "vega", None) is not None else None,
            "option_vol_tier": getattr(lr, "option_vol_tier", None),
            "option_errors":   list(getattr(lr, "option_errors", None) or []),
            "cashflows": [
                {
                    "period_start":  cf.period_start.isoformat()  if cf.period_start  else None,
                    "period_end":    cf.period_end.isoformat()     if cf.period_end    else None,
                    "payment_date":  cf.payment_date.isoformat()   if cf.payment_date  else None,
                    "fixing_date":   cf.fixing_date.isoformat()    if getattr(cf, "fixing_date", None) else None,
                    "notional":      float(cf.notional)  if cf.notional  is not None else None,
                    "rate":          float(cf.rate)      if cf.rate      is not None else None,
                    "dcf":           float(cf.dcf)       if cf.dcf       is not None else None,
                    "amount":        float(cf.amount)    if cf.amount    is not None else None,
                    "pv":            float(cf.pv)        if hasattr(cf, 'pv') and cf.pv is not None else None,
                    "df":            float(cf.df)        if hasattr(cf, 'df') and cf.df is not None else None,
                    "zero_rate":     float(cf.zero_rate) if hasattr(cf, 'zero_rate') and cf.zero_rate is not None else None,
                    "cashflow_type": getattr(cf, 'cashflow_type', 'COUPON'),
                }
                for cf in (lr.cashflows or [])
            ],
        }

    return {
        "trade_id":       str(trade.id),
        "valuation_date": val_date.isoformat(),
        "curve_mode":     _curve_mode(request.curves),
        "staleness":      curve_staleness(curves, val_date),
        "curve_pillars":  curve_pillars,
        "fixings":   fixing_notes,
        "npv":       float(result.npv)       if result.npv is not None else None,
        "ir01":      float(greeks.ir01)      if greeks and greeks.ir01 is not None else None,
        "ir01_disc": float(greeks.ir01_disc) if greeks and greeks.ir01_disc is not None else None,
        "theta":     float(greeks.theta)     if greeks and greeks.theta is not None else None,
        "gamma":     float(greeks.gamma)     if greeks and hasattr(greeks, 'gamma') and greeks.gamma is not None else None,
        # embedded caps and floors over all legs: their value (inside npv), their vega per 1bp of normal vol, the
        # worst vol tier, and what could not be priced. All None / empty on a swap with no embedded option.
        **_options_summary(result.legs),
        "legs":      [_lr(lr) for lr in result.legs],
    }


# ── POST /price/preview ───────────────────────────────────────────────────────
# Stateless pricer — takes legs directly, no trade_id, no DB write.
# Used by the pre-trade PRICE button. Never creates blotter entries.

class LegPreview(BaseModel):
    id:                 Optional[str]   = None
    leg_ref:            Optional[str]   = None
    leg_seq:            Optional[int]   = 0
    leg_type:           str             = "FIXED"
    direction:          str             = "PAY"
    currency:           str             = "USD"
    notional:           float           = 10_000_000
    notional_type:      Optional[str]   = "BULLET"
    effective_date:     Optional[str]   = None
    maturity_date:      Optional[str]   = None
    first_period_start: Optional[str]   = None
    last_period_end:    Optional[str]   = None
    day_count:          Optional[str]   = "ACT/360"
    payment_frequency:  Optional[str]   = "ANNUAL"
    reset_frequency:    Optional[str]   = None
    bdc:                Optional[str]   = "MOD_FOLLOWING"
    # the calendar the leg's dates roll on (NEW_YORK, TARGET+LONDON, ...); left out, its currency's. The ticket's
    # CALENDAR was booked and not sent here until 0.59.0, so a ticket priced on one calendar and booked another.
    payment_calendar:   Optional[str]   = None
    stub_type:          Optional[str]   = "SHORT_FRONT"
    # the convention the period dates themselves take (left out: unadjusted, only the payment moves) and the day
    # of the month they roll on (a day 1 to 30, EOM, IMM; left out: the anchor date's own day). pricing/schedule.py
    accrual_bdc:        Optional[str]   = None
    roll_convention:    Optional[str]   = None
    payment_lag:        Optional[int]   = 2
    fixed_rate:         Optional[float] = 0.0
    spread:             Optional[float] = 0.0
    leverage:           Optional[float] = 1.0
    forecast_curve_id:  Optional[str]   = None
    discount_curve_id:  Optional[str]   = None
    ois_compounding:    Optional[str]   = None
    cap_rate:           Optional[float] = None
    floor_rate:         Optional[float] = None
    fixed_rate_schedule: Optional[list]  = None
    notional_schedule:   Optional[list]  = None
    spread_schedule:     Optional[list]  = None
    custom_cashflows:    Optional[list]  = None  # Sprint 11: user-entered rows
    # Sprint 13 Patch 2 — leg-level embedded optionality (PRODUCT_TAXONOMY §1.11).
    # Shape: [{"type":"CAP"|"FLOOR", "direction":"BUY"|"SELL",
    #          "strike_schedule":[...], "default_strike":<num>}, ...]
    # Multiple entries compose freely (e.g., collar = CAP + FLOOR).
    #
    # Sprint 13 Patch 5: the Sprint 12 legacy fields
    # `cap_strike_schedule` and `floor_strike_schedule` were REMOVED here.
    # Any pre-Patch-5 pricing client must upgrade to embedded_options shape.
    embedded_options:      Optional[list] = None

    @field_validator("accrual_bdc")
    @classmethod
    def _accrual_bdc(cls, v):
        from pricing.schedule import normalise_accrual_bdc
        return None if v in (None, "") else normalise_accrual_bdc(v)

    @field_validator("roll_convention")
    @classmethod
    def _roll_convention(cls, v):
        from pricing.schedule import normalise_roll
        return normalise_roll(v)


class PreviewRequest(BaseModel):
    legs:            List[LegPreview]
    valuation_date:  Optional[date] = None
    curves:          List[CurveInput]


@router.post("/price/preview")
def price_preview(
    request: PreviewRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(verify_token),
):
    """
    Stateless pre-trade pricer. Accepts legs directly — no trade in DB required.
    Returns identical response shape as POST /price.
    Used by the PRICE button in TradeBookingWindow.
    """
    _may_price(user)
    val_date = request.valuation_date or date.today()

    # Build curves
    curves: dict = {}
    for ci in request.curves:
        try:
            curves[ci.curve_id] = _build_curve(ci, val_date, db, user["sub"])
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Curve '{ci.curve_id}': {exc}")

    if not curves:
        raise HTTPException(status_code=422, detail="At least one curve required")

    # Convert Pydantic models to dicts (same shape as _leg_to_dict)
    import uuid as _uuid

    # Sprint 13 — preload cap vol surface if any leg has embedded optionality.
    # Surface is user-scoped per _load_cap_surface; one load serves all legs.
    _any_embedded = any(
        bool(getattr(lp, "embedded_options", None))
        for lp in request.legs
    )
    _surface_rows = _load_cap_surface(db, val_date.isoformat(), user["sub"]) if _any_embedded else []

    legs = []
    for i, lp in enumerate(request.legs):
        _has_embedded = bool(lp.embedded_options)
        legs.append({
            "id":                str(lp.id) if lp.id else str(_uuid.uuid4()),
            "leg_ref":           lp.leg_ref or f"LEG-{i+1}",
            "leg_seq":           lp.leg_seq or i,
            "leg_type":          lp.leg_type,
            "direction":         lp.direction,
            "currency":          lp.currency,
            "notional":          float(lp.notional),
            "notional_type":     lp.notional_type or "BULLET",
            "effective_date":    lp.effective_date,
            "maturity_date":     lp.maturity_date,
            "first_period_start": lp.first_period_start,
            "last_period_end":   lp.last_period_end,
            "day_count":         lp.day_count or "ACT/360",
            "payment_frequency": lp.payment_frequency or "ANNUAL",
            "reset_frequency":   lp.reset_frequency,
            "bdc":               lp.bdc or "MOD_FOLLOWING",
            "payment_calendar":  lp.payment_calendar,
            "stub_type":         lp.stub_type or "SHORT_FRONT",
            "accrual_bdc":       lp.accrual_bdc,
            "roll_convention":   lp.roll_convention,
            "payment_lag":       int(lp.payment_lag) if lp.payment_lag is not None else 2,
            "fixed_rate":        float(lp.fixed_rate) if lp.fixed_rate is not None else 0.0,
            "spread":            float(lp.spread) if lp.spread is not None else 0.0,
            "leverage":          float(lp.leverage) if lp.leverage is not None else 1.0,
            "forecast_curve_id": lp.forecast_curve_id,
            "discount_curve_id": lp.discount_curve_id,
            "ois_compounding":   lp.ois_compounding,
            "cap_rate":          lp.cap_rate,
            "floor_rate":        lp.floor_rate,
            "fixed_rate_schedule": lp.fixed_rate_schedule if lp.fixed_rate_schedule else None,
            "notional_schedule":   lp.notional_schedule if lp.notional_schedule else None,
            "spread_schedule":     lp.spread_schedule     if lp.spread_schedule     else None,
            "custom_cashflows":    lp.custom_cashflows    if lp.custom_cashflows    else None,
            # Sprint 13 Patch 2 — leg-level optionality (PRODUCT_TAXONOMY §1.11).
            # Sprint 13 Patch 5 — legacy cap_strike_schedule / floor_strike_schedule
            # passthrough keys removed; they no longer exist on LegPreview.
            "embedded_options":      lp.embedded_options or [],
            "_vol_surface_rows":     _surface_rows if _has_embedded else None,
        })

    # Price
    fixing_lookup, fixing_notes = _fixings.lookup_for(db, user["sub"], legs)
    try:
        result = price_swap(
            trade_id="preview",
            legs=legs,
            curves=curves,
            valuation_date=val_date,
            fixing_lookup=fixing_lookup,
        )
    except ScheduleError as exc:          # terms that make no schedule: the caller's to mend, not a fault
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise internal(500, "Pricing error", exc)

    # Greeks
    greeks = None
    try:
        greeks = compute_greeks(
            trade_id="preview",
            legs=legs,
            curves=curves,
            valuation_date=val_date,
            base_npv=float(result.npv or 0),
            fixing_lookup=fixing_lookup,
        )
    except Exception:
        pass

    # Curve pillars for UI display
    curve_pillars = {}
    for cid, curve in curves.items():
        pils = []
        for d, df_val in curve._df_pillars:
            t = (d - val_date).days / 365.25
            if t <= 0 or df_val <= 0:
                continue
            zero_rate = -_math.log(df_val) / t if t > 0 else 0.0
            pils.append({
                "date":      d.isoformat(),
                "zero_rate": round(zero_rate * 100, 4),
                "df":        round(df_val, 8),
                "t":         round(t, 4),
            })
        curve_pillars[cid] = pils

    def _lr(lr):
        return {
            "leg_id":    str(lr.leg_id),
            "leg_ref":   lr.leg_ref,
            "leg_type":  lr.leg_type,
            "direction": lr.direction,
            "currency":  lr.currency,
            "pv":        float(lr.pv)        if lr.pv is not None else None,
            "ir01":      float(lr.ir01)      if hasattr(lr, 'ir01') else None,
            "ir01_disc": float(lr.ir01_disc) if hasattr(lr, 'ir01_disc') else None,
            # the leg's embedded caps and floors on their own (pv above includes them); None when it has none
            "option_pv":       float(lr.option_pv) if getattr(lr, "option_pv", None) is not None else None,
            "vega":            float(lr.vega) if getattr(lr, "vega", None) is not None else None,
            "option_vol_tier": getattr(lr, "option_vol_tier", None),
            "option_errors":   list(getattr(lr, "option_errors", None) or []),
            "cashflows": [
                {
                    "period_start":  cf.period_start.isoformat()  if cf.period_start  else None,
                    "period_end":    cf.period_end.isoformat()     if cf.period_end    else None,
                    "payment_date":  cf.payment_date.isoformat()   if cf.payment_date  else None,
                    "fixing_date":   cf.fixing_date.isoformat()    if getattr(cf, "fixing_date", None) else None,
                    "notional":      float(cf.notional)  if cf.notional  is not None else None,
                    "rate":          float(cf.rate)      if cf.rate      is not None else None,
                    "dcf":           float(cf.dcf)       if cf.dcf       is not None else None,
                    "amount":        float(cf.amount)    if cf.amount    is not None else None,
                    "pv":            float(cf.pv)        if hasattr(cf, 'pv') and cf.pv is not None else None,
                    "df":            float(cf.df)        if hasattr(cf, 'df') and cf.df is not None else None,
                    "zero_rate":     float(cf.zero_rate) if hasattr(cf, 'zero_rate') and cf.zero_rate is not None else None,
                    "cashflow_type": getattr(cf, 'cashflow_type', 'COUPON'),
                }
                for cf in (lr.cashflows or [])
            ],
        }

    return {
        "trade_id":       "preview",
        "valuation_date": val_date.isoformat(),
        "curve_mode":     _curve_mode(request.curves),
        "staleness":      curve_staleness(curves, val_date),
        "curve_pillars":  curve_pillars,
        "fixings":   fixing_notes,
        "npv":       float(result.npv)       if result.npv is not None else None,
        "ir01":      float(greeks.ir01)      if greeks and greeks.ir01 is not None else None,
        "ir01_disc": float(greeks.ir01_disc) if greeks and greeks.ir01_disc is not None else None,
        "theta":     float(greeks.theta)     if greeks and greeks.theta is not None else None,
        "gamma":     float(greeks.gamma)     if greeks and hasattr(greeks, 'gamma') and greeks.gamma is not None else None,
        # embedded caps and floors over all legs: their value (inside npv), their vega per 1bp of normal vol, the
        # worst vol tier, and what could not be priced. All None / empty on a swap with no embedded option.
        **_options_summary(result.legs),
        "legs":      [_lr(lr) for lr in result.legs],
    }


def _options_summary(legs) -> dict:
    """The embedded options of a priced swap, summed over its legs (the top-level figures of a price)."""
    with_opt = [lr for lr in legs if getattr(lr, "option_pv", None) is not None]
    errors = [e for lr in legs for e in (getattr(lr, "option_errors", None) or [])]
    if not with_opt and not errors:
        return {"option_pv": None, "vega": None, "option_vol_tier": None, "option_errors": []}
    tiers = [lr.option_vol_tier for lr in with_opt if lr.option_vol_tier]
    from pricing.cap_floor import _worst_tier
    return {"option_pv": float(sum(lr.option_pv for lr in with_opt)) if with_opt else None,
            "vega": float(sum(lr.vega or 0.0 for lr in with_opt)) if with_opt else None,
            "option_vol_tier": _worst_tier(tiers) if tiers else None,
            "option_errors": errors}


# ── POST /api/price/swaption ──────────────────────────────────────────────────
# Stateless European swaption pricer — Black/Bachelier normal vol + HW1F check.
# No DB writes. Used by the PRICE button when IR_SWAPTION is selected.

class SwaptionRequest(BaseModel):
    # Trade economics
    notional:       float         = 10_000_000
    expiry_y:       float         = 1.0        # option expiry in years
    tenor_y:        float         = 5.0        # underlying swap tenor in years
    strike:         Optional[float] = None     # if None → ATM (= forward rate)
    # normal vol in bp. None: the desk's market gives it (the nearest point of the currency's ATM swaption grid, the
    # rule a booked option is revalued on; the desk default where the currency has no surface) and the answer says
    # which. Until 0.57.0 an absent vol was a fixed 86.5 bp, whatever the expiry, the tenor or the day's surface.
    vol_bp:         Optional[float] = Field(default=None, gt=0.0, le=5000.0)
    is_payer:       bool          = True       # True = payer swaption
    # BUY: we hold the option. SELL: we wrote it, and every money figure of the answer carries that sign (until
    # 0.59.0 the answer was the holder's whichever side the ticket was on, and a sold swaption read as an asset).
    side:           str           = "BUY"
    pay_freq_y:     float         = 1.0        # coupon frequency (1=annual, 0.5=semi)
    valuation_date: Optional[date] = None
    # Underlying swap dates — carry T+2 spot lag from frontend (the market's convention)
    effective_date: Optional[date] = None     # underlying swap start (post-expiry + T+2)
    maturity_date:  Optional[date] = None     # underlying swap end
    # Curve
    curve_id:       str           = "USD_SOFR"
    # Optional: inline shocked curve quotes for scenario repricing
    # [{"tenor": "5Y", "quote_type": "OIS_SWAP", "rate": 0.041}]
    shocked_quotes: Optional[list] = None
    # A scenario on the curve as it is saved: every quote by `curve_flat_bp`, a tenor's by its own on top
    curve_flat_bp:  Optional[float] = None
    curve_shift_bp: Optional[Dict[str, float]] = None
    # ... and on the vol: the vol the option is priced at on the curve as saved (the typed one at the money, the
    # surface's own away from it) moved by this many bp. A scenario holds that vol and the strike while the curve
    # moves: the curve does not strike the option again or move it along the smile.
    vol_shift_bp:   Optional[float] = Field(default=None, ge=-1000.0, le=1000.0)
    # HW1F cross-check — if None skips cross-check
    hw1f_a:         Optional[float] = None
    hw1f_sigma_bp:  Optional[float] = None
    hw1f_theta:     Optional[float] = None
    # ── Sprint 13B: Bermudan dispatch ──────────────────────────────────────
    # structure: "EUROPEAN" (default) routes to Bachelier closed-form path.
    #            "BERMUDAN" routes to HW1F trinomial tree (pricing.bermudan_swaption).
    # exercise_schedule_y: required for BERMUDAN. List of year-fractions from
    #   valuation_date at which the option holder may exercise. Must be
    #   strictly increasing, all positive, and integer multiples of dt=1/12
    #   (snap-tolerance ±1e-6 enforced by the tree). The largest entry is the
    #   final expiry; if `expiry_y` differs the largest entry wins.
    # compute_greeks: when True, vega is computed via sigma-bump (~2 extra
    #   tree solves, ~14s extra wall time at dt=1/12). IR01 and theta are
    #   not yet wired for the Bermudan branch (Sprint 13C). When False,
    #   only NPV + early-exercise premium are returned.
    structure:           Optional[str]         = "EUROPEAN"
    exercise_schedule_y: Optional[List[float]] = None
    compute_greeks:      bool                  = True


class FeesRequest(BaseModel):
    fees: list[dict] = Field(default_factory=list)
    currency: str = "USD"
    valuation_date: Optional[date] = None


@router.post("/api/price/fees")
def price_fees(body: FeesRequest, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    """The fees of a trade valued today: each one's discount factor and present value on its currency's curve, and
    the total from our side (+ received, − paid). The ticket adds the total to the trade's value."""
    from api.routes.currencies import CURVE_FOR, _curve
    from pricing.fees import normalise, present_values
    ccy = str(body.currency or "").upper()
    curve_id = CURVE_FOR.get(ccy)
    if curve_id is None:
        raise HTTPException(status_code=422, detail=f"no discount curve for {ccy[:8]}")
    try:
        fees = normalise(body.fees, ccy)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    val_date = body.valuation_date or date.today()
    curve = _curve(db, user["sub"], curve_id, val_date) if any(date.fromisoformat(f["date"]) > val_date for f in fees) else None
    out = present_values(fees, val_date, lambda d: curve.df(d))
    return {"currency": ccy, "curve_id": curve_id, "valuation_date": val_date.isoformat(), **out}


def _surface_vol(db: Session, uid: str, curve_id: str, expiry_y: float, tenor_y: float, val_date: date) -> dict:
    """The swaption vol the desk's market gives (ccr.options.swaption_vol_point) on the latest market date at or
    before the valuation date; the desk default when the account has no market at all."""
    from ccr.options import swaption_vol_point
    from pnl.market import Market
    dates = Market.dates(db, uid, upto=val_date)
    mkt = Market(db, uid, dates[-1]) if dates else None
    return swaption_vol_point(mkt, CURVE_CCY.get(curve_id, "USD"), float(expiry_y), float(tenor_y))


@router.get("/api/price/swaption/vol")
def swaption_vol_route(curve_id: str = "USD_SOFR", expiry_y: float = 1.0, tenor_y: float = 5.0, valuation_date: Optional[date] = None,
                       db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    """The vol a swaption ticket shows before anybody types one: what POST /api/price/swaption would price at with
    no vol in its request, with the grid point it was read from and the surface's date."""
    if curve_id not in CURVE_CCY:
        raise HTTPException(status_code=422, detail="curve_id is not a curve this desk prices on")
    if not (0.0 < expiry_y <= 60.0 and 0.0 < tenor_y <= 60.0):
        raise HTTPException(status_code=422, detail="expiry_y and tenor_y are years, above zero and at most sixty")
    val_date = valuation_date or date.today()
    return {"curve_id": curve_id, "currency": CURVE_CCY[curve_id], "expiry_y": expiry_y, "tenor_y": tenor_y,
            "valuation_date": val_date.isoformat(), **_surface_vol(db, user["sub"], curve_id, expiry_y, tenor_y, val_date)}


# the figures of a swaption's answer that are amounts of money or of risk: a written option's are the holder's, negated
SWAPTION_SIGNED = ("npv", "european_npv", "early_exercise_premium", "vega", "ir01", "theta", "dv01_curve", "volga", "vanna",
                   "dollar_gamma", "delta_hedge_notl", "hw1f_npv")


@router.post("/api/price/swaption")
def price_swaption_route(
    req: SwaptionRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(verify_token),
):
    """A swaption on the side the ticket is on: the holder's figures (_price_swaption_held), negated for the writer."""
    side = str(req.side or "BUY").upper()
    if side not in ("BUY", "SELL"):
        raise HTTPException(status_code=422, detail="side must be BUY or SELL")
    answer = _price_swaption_held(req, db, user)
    if side == "SELL":
        for k in SWAPTION_SIGNED:
            if isinstance(answer.get(k), (int, float)) and answer[k] != 0:
                answer[k] = -answer[k]
    answer["side"] = side
    return answer


def _price_swaption_held(req: SwaptionRequest, db: Session, user: dict) -> dict:
    """
    Price a European swaption using Black/Bachelier normal vol.
    Optionally cross-checks against HW1F model vol from latest calibration.
    The figures are the holder's.
    """
    _may_price(user)
    val_date = req.valuation_date or date.today()
    # the vol: the request's, or the desk's market's for this expiry and tenor (and then the answer says where from)
    surface = None
    if req.vol_bp is None:
        surface = _surface_vol(db, user["sub"], req.curve_id, req.expiry_y, req.tenor_y, val_date)
        req = req.model_copy(update={"vol_bp": float(surface["vol_bp"])})

    # Build discount curve — use shocked_quotes if provided (scenario repricing)
    base_quotes = [CurveQuote(**q) for q in req.shocked_quotes] if req.shocked_quotes else []
    ci = CurveInput(curve_id=req.curve_id, quotes=base_quotes, shift_flat_bp=req.curve_flat_bp, shift_bp=req.curve_shift_bp)
    try:
        curve = _build_curve(ci, val_date, db, user["sub"])
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Curve error: {exc}")

    # A scenario (a moved curve, a moved vol) is priced against the curve as sent or saved: the strike and the vol
    # are the ones that curve gives, and only then do the shifts act.
    curve_moved = bool(req.curve_flat_bp or any((req.curve_shift_bp or {}).values()))
    scenario = curve_moved or bool(req.vol_shift_bp)
    saved_curve = curve
    if curve_moved:
        try:
            saved_curve = _build_curve(CurveInput(curve_id=req.curve_id, quotes=base_quotes), val_date, db, user["sub"])
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Curve error: {exc}")

    # Resolve strike — ATM if not provided
    strike = req.strike
    if strike is None:
        from pricing.swaption import _annuity_and_forward
        try:
            # A scenario that moves the curve does not strike the option again: at the money is where the curve as
            # sent (or as saved) put it, and the moved curve prices that strike.
            _, fwd, _ = _annuity_and_forward(
                req.expiry_y, req.tenor_y, saved_curve,
                req.pay_freq_y, val_date,
                swap_effective_date=req.effective_date,
                swap_maturity_date=req.maturity_date,
            )
            strike = fwd
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"ATM forward error: {exc}")

    # HW1F params — from request or load latest calibration
    hw1f_params = None
    hw1f_a      = req.hw1f_a
    hw1f_sig    = req.hw1f_sigma_bp
    hw1f_theta  = req.hw1f_theta

    if hw1f_a is None or hw1f_sig is None:
        try:
            row = db.execute(
                text("""
                    SELECT a, sigma_bp, theta FROM xva_calibration
                    WHERE curve_id = 'USD_SWVOL_ATM' AND model = 'HW1F' AND user_id = :user_id
                    ORDER BY valuation_date DESC, created_at DESC
                    LIMIT 1
                """),
                {"user_id": user["sub"]}
            ).fetchone()
            if row:
                hw1f_a     = row.a
                hw1f_sig   = row.sigma_bp
                hw1f_theta = hw1f_theta or row.theta or 0.0365
        except Exception:
            pass

    if hw1f_a and hw1f_sig:
        hw1f_params = {
            'a':        hw1f_a,
            'sigma_bp': hw1f_sig,
            'theta':    hw1f_theta or 0.0365,
        }

    # ── Sprint 13B: Bermudan dispatch ─────────────────────────────────────
    # When structure='BERMUDAN' AND an exercise schedule is supplied, route
    # to the HW1F trinomial tree pricer (pricing.bermudan_swaption). The
    # tree is exact-by-construction for HW1F European on the same (a,σ,α(t))
    # — see Sprint 13A validation gate (Jamshidian closed-form, 34/34 tests
    # passing). The Bermudan layer is the same backward induction with an
    # exercise check at each grid time in the schedule.
    #
    # Greeks: NPV + Vega (sigma bump, ~2 extra tree solves). IR01 and Theta
    # are deferred to Sprint 13C — IR01 needs curve-shock infrastructure
    # that doesn't yet have a clean reuse path on the tree; Theta requires
    # rolling valuation_date which interacts with the calendar-rounding
    # artifact documented in SPRINT_13_HW1F_BERMUDAN_SWAPTION.md §6.2.
    #
    # The Bachelier HW1F cross-check is N/A here (the tree IS HW1F, so
    # cross-checking it against itself is meaningless).
    if (req.structure or "EUROPEAN").upper() == "BERMUDAN":
        if not req.exercise_schedule_y or len(req.exercise_schedule_y) < 1:
            raise HTTPException(
                status_code=422,
                detail="BERMUDAN structure requires `exercise_schedule_y` "
                       "(non-empty list of year-fractions from valuation_date)."
            )
        # HW1F params are required for Bermudan (no Bachelier fallback).
        if not (hw1f_a and hw1f_sig):
            raise HTTPException(
                status_code=422,
                detail="BERMUDAN pricing requires HW1F calibration. No "
                       "(a, σ) found in xva_calibration for this user, and "
                       "none supplied in the request. Run XVA calibration first."
            )

        a_dec     = float(hw1f_a)
        # The tree is priced at the Hull-White model's own volatility, one number: a scenario's vol shift moves that
        # σ, in basis points, floored as every shifted vol is. It is not a shift of the swaption surface (that would
        # be the model calibrated again to the moved surface); the answer names the σ it priced at, and the vega
        # beside it is the value of a basis point of the same σ.
        from pricing.cap_floor import shifted_vol_bp
        sigma_bp  = shifted_vol_bp(float(hw1f_sig), req.vol_shift_bp or 0.0)
        sigma_dec = sigma_bp / 10000.0          # bp → decimal

        n_periods = int(round(req.tenor_y / req.pay_freq_y))
        pay_times = [req.expiry_y + (k + 1) * req.pay_freq_y for k in range(n_periods)]
        period_dcf = [req.pay_freq_y] * n_periods

        def _solve_bermudan(curve_in, sigma_in, val_date_in):
            return price_bermudan_swaption_hw1f(
                notional         = req.notional,
                fixed_rate       = strike,
                is_payer         = req.is_payer,
                effective_y      = req.expiry_y,
                payment_dates_y  = pay_times,
                period_dcf       = period_dcf,
                exercise_times_y = list(req.exercise_schedule_y),
                a                = a_dec,
                sigma            = sigma_in,
                discount_curve   = curve_in,
                valuation_date   = val_date_in,
                dt               = 1.0 / 12.0,
            )

        try:
            base = _solve_bermudan(curve, sigma_dec, val_date)
        except NotImplementedError as exc:
            # methodology gates from the pricer (multi-curve, embedded options, BASIS)
            raise HTTPException(status_code=422, detail=str(exc))
        except Exception as exc:
            raise internal(500, "Bermudan pricing error", exc)

        # Vega via sigma bump (±1bp). 2 additional tree solves.
        vega = None
        if req.compute_greeks:
            try:
                up = _solve_bermudan(curve, sigma_dec + 0.0001, val_date).npv
                dn = _solve_bermudan(curve, sigma_dec - 0.0001, val_date).npv
                vega = (up - dn) / 2.0   # $ per 1bp σ
            except Exception:
                vega = None  # don't fail the whole request if a bump errors

        return {
            "instrument":     "IR_SWAPTION",
            "structure":      "BERMUDAN",
            "valuation_date": val_date.isoformat(),
            "curve_id":       req.curve_id,
            "notional":       req.notional,
            "expiry_y":       req.expiry_y,
            "tenor_y":        req.tenor_y,
            "strike":         round(strike, 8),
            "strike_pct":     round(strike * 100, 6),
            "is_payer":       req.is_payer,
            "settlement":     "PHYSICAL",
            # Analytics
            "npv":                       round(base.npv, 2),
            "european_npv":              round(getattr(base, "european_npv",
                                                       getattr(base, "european_equivalent_npv", 0.0)), 2),
            "early_exercise_premium":    round(base.early_exercise_premium, 2),
            "n_exercise_dates":          base.n_exercise_dates,
            "exercise_schedule_y":       list(req.exercise_schedule_y),
            "vega":                      round(vega, 2) if vega is not None else None,
            "ir01":                      None,    # Sprint 13C
            "theta":                     None,    # Sprint 13C
            # Tree diagnostics (matches SwaptionTreeResult dataclass)
            "tree_steps":                getattr(base, "tree_steps", None),
            "tree_j_max":                getattr(base, "tree_j_max", None),
            "tree_dt":                   1.0 / 12.0,
            "discount_check_max_relerr": getattr(base, "discount_check_max_relerr", None),
            "tenor_calibration_warning": getattr(base, "tenor_calibration_warning", None),
            # HW1F params used (echoed back for transparency)
            "hw1f_params":               {"a": a_dec, "sigma_bp": sigma_bp},
            "vol_bp":                    sigma_bp,          # the σ the tree was priced at (the model's, moved by a scenario's shift)
            # Bachelier-style fields not applicable on the tree path
            "hw1f_vol_bp":               None,
            "hw1f_npv":                  None,
            "hw1f_error_bp":             None,
            "sabr_vol_bp":               None,
            "is_sabr_vol":               False,
            "vol_tier":                  "HW1F_TREE",
        }

    # Price
    try:
        terms = dict(notional=req.notional, expiry_y=req.expiry_y, tenor_y=req.tenor_y, strike=strike, is_payer=req.is_payer,
                     pay_freq_y=req.pay_freq_y, valuation_date=val_date, hw1f_params=hw1f_params,
                     swap_effective_date=req.effective_date, swap_maturity_date=req.maturity_date)
        if scenario:
            # the vol the option is priced at on the saved curve (the surface's own away from the money), then moved;
            # the moved curve prices at that vol and does not read the surface again
            held = price_swaption(**terms, vol_bp=req.vol_bp, discount_curve=saved_curve, db=db)
            if held.error:
                raise HTTPException(status_code=422, detail=held.error)
            from pricing.cap_floor import shifted_vol_bp
            result = price_swaption(**terms, vol_bp=shifted_vol_bp(float(held.vol_bp), req.vol_shift_bp or 0.0), discount_curve=curve)
        else:
            result = price_swaption(**terms, vol_bp=req.vol_bp, discount_curve=curve, db=db)
    except HTTPException:
        raise
    except ScheduleError as exc:          # terms that make no schedule: the caller's to mend, not a fault
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise internal(500, "Pricing error", exc)

    if result.error:
        raise HTTPException(status_code=422, detail=result.error)

    # Two deltas, both published and labelled. result.ir01 is the analytic forward delta, A·N(d)·1bp
    # with the annuity held; dv01_curve bumps every zero rate +1bp and reprices, which also moves the
    # annuity and moves the forward by less than 1bp. They differ by up to 14 % on a 5Y×10Y
    # (tests/reference/test_ref_options.py); the risk ladder and P&L use the curve bump.
    dv01_curve = None
    try:
        bumped = price_swaption(
            notional=req.notional, expiry_y=req.expiry_y, tenor_y=req.tenor_y, strike=strike,
            vol_bp=result.vol_bp, is_payer=req.is_payer, discount_curve=curve.shifted(1.0), pay_freq_y=req.pay_freq_y,
            valuation_date=val_date, swap_effective_date=req.effective_date, swap_maturity_date=req.maturity_date,
        )
        if not bumped.error:
            dv01_curve = bumped.npv - result.npv
    except Exception:                       # noqa: BLE001 — the forward delta still answers
        dv01_curve = None

    return {
        "instrument":     "IR_SWAPTION",
        "structure":      "EUROPEAN",
        "dv01_curve":     round(dv01_curve, 2) if dv01_curve is not None else None,
        "ir01_note":      "ir01 is the forward delta A·N(d)·1bp with the annuity held; dv01_curve reprices on a +1bp parallel zero shift",
        "valuation_date": val_date.isoformat(),
        "curve_id":       req.curve_id,
        "notional":       req.notional,
        "expiry_y":       req.expiry_y,
        "tenor_y":        req.tenor_y,
        "strike":         round(strike, 8),
        "strike_pct":     round(strike * 100, 6),
        "vol_bp":         result.vol_bp if scenario else req.vol_bp,      # a scenario's answer says the vol it priced at
        "is_payer":       req.is_payer,
        "settlement":     "PHYSICAL",
        # Analytics
        "npv":               round(result.npv, 2),
        "vega":              round(result.vega, 2),
        "ir01":              round(result.ir01, 2),
        "theta":             round(result.theta, 2),
        # ── Second-order Greeks ─────────────────────────────────────────────
        "volga":             round(result.volga, 4),        # $ per (1bp)² vol convexity
        "vanna":             round(result.vanna, 4),        # $ per 1bp rate × 1bp vol
        "dollar_gamma":      round(result.dollar_gamma, 4), # $ per (1bp)² rate convexity
        "break_even_vol_bp": round(result.break_even_vol_bp, 3), # bp/day vol to cover theta
        "delta_hedge_notl":  round(result.delta_hedge_notl, 0),  # IRS hedge notional
        "vega_pct_premium":  round(result.vega_pct_premium, 2),  # vega as % of premium
        # ── Curve analytics ──────────────────────────────────────────────────
        "forward_rate":   round(result.forward_rate, 8),
        "forward_pct":    round(result.forward_rate * 100, 6),
        "annuity":        round(result.annuity, 2),
        "d":              round(result.d, 6),
        "n_d":            round(_N(result.d), 6) if result.d is not None else None,
        "moneyness_bp":   round((result.forward_rate - strike) * 10000, 2),
        # HW1F cross-check
        "hw1f_vol_bp":    round(result.hw1f_vol_bp, 3) if result.hw1f_vol_bp else None,
        "hw1f_npv":       result.hw1f_npv,
        "hw1f_error_bp":  result.hw1f_error_bp,
        "hw1f_params":    hw1f_params,
        # SABR vol surface
        "sabr_vol_bp":    result.sabr_vol_bp,
        "is_sabr_vol":    result.is_sabr_vol,
        # MANUAL: the request's own vol. QUOTED / NEAREST / DEFAULT: read from the desk's market (`vol_source`), unless
        # the strike is away from the money and the smile gave the vol (the tier price_swaption names).
        "vol_tier":       (surface["tier"] if surface is not None and not getattr(result, "is_sabr_vol", False) else getattr(result, "vol_tier", "MANUAL")),
        "vol_source":     ({k: surface[k] for k in ("tier", "point", "asof", "source")} if surface is not None else None),
        # Debug intermediates — exact values for model validation / Excel replication
        "_debug":         getattr(result, "_debug", None),
    }


# ── POST /cashflows/generate ──────────────────────────────────────────────────

@router.post("/cashflows/generate")
def generate_cashflows(
    request: CashflowGenRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(verify_token),
):
    _require_trader(user)
    user_id_uuid = uuid.UUID(user["sub"])
    val_date = request.valuation_date or date.today()

    trade = db.query(Trade).filter(Trade.id == request.trade_id, Trade.user_id == user_id_uuid).first()
    if not trade:
        raise HTTPException(status_code=404, detail="Trade not found")

    orm_legs = (
        db.query(TradeLeg)
        .filter(TradeLeg.trade_id == request.trade_id, TradeLeg.user_id == user_id_uuid)
        .order_by(TradeLeg.leg_seq)
        .all()
    )
    if not orm_legs:
        raise HTTPException(status_code=422, detail="Trade has no legs")

    legs = [_leg_to_dict(leg) for leg in orm_legs]

    # Sprint 13 — PRODUCT_TAXONOMY §1.11.1: gate IR_SWAPTION on underlying with embedded options
    try:
        _check_ir_swaption_embedded_options_gate(trade.instrument_type, legs)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc))

    # ── IR_SWAPTION: shift leg dates to forward start ─────────────────────────
    # A swaption delivers into a forward-starting swap. The cashflow schedule
    # must start at expiry date, not today. Shift effective/maturity dates by
    # swaption_expiry_y years so price_swap generates the correct forward schedule.
    if request.swaption_expiry_y and trade.instrument_type == "IR_SWAPTION":
        expiry_days = int(request.swaption_expiry_y * 365.25)
        for leg in legs:
            try:
                eff = date.fromisoformat(leg["effective_date"]) if leg.get("effective_date") else val_date
                mat = date.fromisoformat(leg["maturity_date"])  if leg.get("maturity_date")  else val_date
                leg["effective_date"] = str(eff + timedelta(days=expiry_days))
                leg["maturity_date"]  = str(mat + timedelta(days=expiry_days))
            except Exception:
                pass

    curves: dict = {}
    for ci in request.curves:
        try:
            curves[ci.curve_id] = _build_curve(ci, val_date, db, user["sub"])
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Curve '{ci.curve_id}': {exc}")

    try:
        fixing_lookup, _ = _fixings.lookup_for(db, user["sub"], legs)
        result = price_swap(
            trade_id=str(trade.id), legs=legs, curves=curves, valuation_date=val_date, fixing_lookup=fixing_lookup
        )
    except ScheduleError as exc:          # terms that make no schedule: the caller's to mend, not a fault
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise internal(500, "Schedule generation error", exc)

    # L4 fix (Site 2): snapshot overridden rows BEFORE the wipe so they
    # can be restored onto freshly-computed rows by period key.
    _override_snapshot = snapshot_overrides(
        db, request.trade_id, user_id_uuid,
    )
    _consumed: set = set()

    db.query(Cashflow).filter(
        Cashflow.trade_id == request.trade_id,
        Cashflow.user_id == user_id_uuid,
        Cashflow.status == "PROJECTED",
    ).delete(synchronize_session=False)

    written = 0
    for lr in result.legs:
        for cf in (lr.cashflows or []):
            # L4 fix (Site 2): build the row, restore any preserved
            # override by (leg_id, period_start, period_end), then add.
            new_row = Cashflow(
                trade_id=request.trade_id,
                leg_id=str(lr.leg_id),
                user_id=user_id_uuid,
                period_start=cf.period_start,
                period_end=cf.period_end,
                payment_date=cf.payment_date,
                fixing_date=getattr(cf, "fixing_date", None),
                currency=lr.currency,
                notional=getattr(cf, "notional", None),
                rate=float(cf.rate)    if cf.rate    is not None else None,
                dcf=float(cf.dcf)     if cf.dcf     is not None else None,
                amount=float(cf.amount) if cf.amount is not None else 0.0,
                status="PROJECTED",
            )
            apply_snapshot(new_row, _override_snapshot, _consumed)
            db.add(new_row)
            written += 1
    db.commit()
    # L4 fix (Site 2): surface any overrides whose period key no longer
    # exists in the freshly-computed schedule (schedule-shape change).
    _orphans = orphans_from_snapshot(_override_snapshot, _consumed)
    return {
        "trade_id":            str(trade.id),
        "cashflows_written":   written,
        "curve_mode":          _curve_mode(request.curves),
        "staleness":           curve_staleness(curves, val_date),
        "valuation_date":      val_date.isoformat(),
        "orphaned_overrides":  _orphans,
    }

# ============================================================
# CAP / FLOOR / COLLAR PRICING ROUTES  — append to pricer.py
# ============================================================

class CapFloorRequest(BaseModel):
    notional:       float           = 10_000_000
    tenor_y:        float           = 5.0
    # a strike as a decimal. A cap's or a floor's left out is struck at the money: the forward of its own periods
    cap_rate:       Optional[float] = Field(default=None, ge=-1.0, le=1.0)
    floor_rate:     Optional[float] = Field(default=None, ge=-1.0, le=1.0)
    valuation_date: Optional[date]  = None
    curve_id:       str             = "USD_SOFR"
    freq_per_year:  int             = 4          # without a leg: the periods a year (PERIODS_A_YEAR)
    vol_override_bp: Optional[float] = Field(default=None, gt=0.0, le=5000.0)
    # BUY: we hold the option (a collar: we hold the cap and wrote the floor). SELL is the other side, and every
    # figure of the answer carries its sign.
    side:           str             = "BUY"
    # The leg the ticket books (booking.js buildCapFloorLegs): its dates, frequency, day count, roll, calendar and
    # payment lag are the option's periods. Its own embedded_options are not read: the strikes and the side are
    # this request's. Without it the leg is made from the tenor: from the currency's spot date, quarterly ACT/360.
    leg:            Optional[LegPreview] = None
    # A scenario: the curve as it is saved with every quote moved by `curve_flat_bp` and a tenor's by its own on
    # top, and the vol each leg is priced at moved by `vol_shift_bp`. The vol is read from the surface where the
    # curve as saved puts the trade (a moved curve does not move it along the smile), or is the override. None of
    # them set is the price as it always was.
    curve_flat_bp:  Optional[float] = None
    curve_shift_bp: Optional[Dict[str, float]] = None
    vol_shift_bp:   Optional[float] = Field(default=None, ge=-1000.0, le=1000.0)


PERIODS_A_YEAR = {1: "ANNUAL", 2: "SEMI_ANNUAL", 4: "QUARTERLY", 12: "MONTHLY"}      # the frequencies a leg's schedule is made at
CAP_LEG_ROLLS = ("MOD_FOLLOWING", "FOLLOWING", "PRECEDING", "UNADJUSTED")
CAP_LEG_MAX_YEARS = 60                # the longest leg the cap, floor and collar routes take


def _periods_a_year(req) -> str:
    """The request's payment frequency as a leg names it, or 422 (nought, five and thirteen each answered 200 or 500
    where the terms were simply not a schedule; three and six, which the leg's schedule does not make, went with
    the route's own schedule in 0.59.0)."""
    if req.freq_per_year not in PERIODS_A_YEAR:
        raise HTTPException(status_code=422, detail=f"freq_per_year must be one of {', '.join(str(x) for x in PERIODS_A_YEAR)} (periods a year)")
    return PERIODS_A_YEAR[req.freq_per_year]


def _cap_like_leg(req: CapFloorRequest, val_date: date) -> dict:
    """The floating leg a cap, floor or collar is booked as, with no participation in the rate (leverage 0): the
    ticket's own when it sent one, otherwise made from the tenor the way the ticket's dates are (the currency's
    spot date, the tenor in calendar months, unadjusted)."""
    lp = req.leg
    if lp is not None:
        if str(lp.leg_type or "").upper() != "FLOAT":
            raise HTTPException(status_code=422, detail="leg.leg_type must be FLOAT: a cap, floor or collar is booked on a floating leg")
        try:
            eff, mat = date.fromisoformat(str(lp.effective_date)), date.fromisoformat(str(lp.maturity_date))
        except Exception:
            raise HTTPException(status_code=422, detail="leg.effective_date and leg.maturity_date are needed, as YYYY-MM-DD")
        terms = {"currency": lp.currency, "notional": float(lp.notional), "day_count": lp.day_count or "ACT/360",
                 "payment_frequency": lp.payment_frequency or "QUARTERLY", "reset_frequency": lp.reset_frequency,
                 "bdc": lp.bdc or "MOD_FOLLOWING", "stub_type": lp.stub_type or "SHORT_FRONT",
                 "payment_lag": int(lp.payment_lag) if lp.payment_lag is not None else 2,
                 "payment_calendar": lp.payment_calendar, "first_period_start": lp.first_period_start,
                 "last_period_end": lp.last_period_end,
                 "accrual_bdc": lp.accrual_bdc, "roll_convention": lp.roll_convention,
                 "discount_curve_id": lp.discount_curve_id or req.curve_id, "forecast_curve_id": lp.forecast_curve_id}
    else:
        from dateutil.relativedelta import relativedelta
        from pricing.calendars import add_business_days, ccy_to_calendar
        from api.routes.schedules import SETTLEMENT_DAYS
        ccy = (req.curve_id or "USD").split("_")[0].upper()
        eff = add_business_days(val_date, SETTLEMENT_DAYS.get(ccy, 2), ccy_to_calendar(ccy))
        mat = eff + relativedelta(months=round(req.tenor_y * 12))
        terms = {"currency": ccy, "notional": float(req.notional), "day_count": "ACT/360",
                 "payment_frequency": _periods_a_year(req), "reset_frequency": "DAILY", "bdc": "MOD_FOLLOWING",
                 "stub_type": "SHORT_FRONT", "payment_lag": 2, "payment_calendar": None,
                 "first_period_start": None, "last_period_end": None,
                 "discount_curve_id": req.curve_id, "forecast_curve_id": req.curve_id}
    if mat <= eff:
        raise HTTPException(status_code=422, detail=f"The maturity {mat} is not after the effective date {eff}")
    if terms["notional"] <= 0:
        raise HTTPException(status_code=422, detail="The notional must be above zero")
    # The leg is the caller's: what the schedule cannot make is refused as terms here (an unknown frequency raised
    # inside the pricer and answered 500; a maturity in the year 9999 made a hundred thousand caplets).
    from pricing.day_count import _REGISTRY as _DAY_COUNTS
    norm = lambda v: str(v or "").upper().replace("-", "_").replace(" ", "_")
    if norm(terms["payment_frequency"]) not in PERIODS_A_YEAR.values():
        raise HTTPException(status_code=422, detail=f"leg.payment_frequency must be one of {', '.join(PERIODS_A_YEAR.values())}")
    if str(terms["day_count"]).upper().strip() not in _DAY_COUNTS:
        raise HTTPException(status_code=422, detail=f"leg.day_count must be one of {', '.join(sorted(_DAY_COUNTS))}")
    if norm(terms["bdc"]) not in CAP_LEG_ROLLS:
        raise HTTPException(status_code=422, detail=f"leg.bdc must be one of {', '.join(CAP_LEG_ROLLS)}")
    if not 0 <= terms["payment_lag"] <= 10:
        raise HTTPException(status_code=422, detail="leg.payment_lag must be between 0 and 10 business days")
    if (mat - eff).days > CAP_LEG_MAX_YEARS * 366:
        raise HTTPException(status_code=422, detail=f"The leg runs more than {CAP_LEG_MAX_YEARS} years: not a cap this route prices")
    return {"id": "cap-ticket", "leg_ref": "OPT-1", "leg_seq": 1, "leg_type": "FLOAT", "direction": "RECEIVE",
            "notional_type": "BULLET", "effective_date": str(eff), "maturity_date": str(mat),
            "fixed_rate": 0.0, "spread": 0.0, "leverage": 0.0, "ois_compounding": None, **terms}


def _cap_like(req: CapFloorRequest, kind: str, db: Session, user: dict) -> dict:
    """A cap, a floor or a collar (`kind`), priced as the trade the ticket books: one floating leg with no
    participation in the rate and the strikes as its embedded options, through the swap pricer on the leg's own
    periods, which is how a booked one is valued (POST /price). So a ticket and its booking are one calculation,
    and the effective and maturity dates, the day count, the roll and the calendar on the ticket are the ones
    priced. (Until 0.59.0 this route priced a schedule of its own: from two calendar days after the valuation
    date, weekend or not, the tenor in whole periods, ACT/360 whatever the ticket said, and the dates typed on the
    ticket were not read. On the ticket's defaults the two were 0.1 to 0.2 % of the premium apart; with the day
    count changed, 4 to 6 %.)"""
    _require_trader(user)
    side = str(req.side or "BUY").upper()
    if side not in ("BUY", "SELL"):
        raise HTTPException(status_code=422, detail="side must be BUY or SELL")
    cap_k, floor_k = req.cap_rate, req.floor_rate
    if kind == "COLLAR":
        if cap_k is None or floor_k is None:
            raise HTTPException(status_code=422, detail="Both cap_rate and floor_rate required for collar")
        if cap_k <= floor_k:
            raise HTTPException(status_code=422, detail="cap_rate must be above floor_rate")
    val_date = req.valuation_date or date.today()
    leg = _cap_like_leg(req, val_date)
    disc_id = leg["discount_curve_id"]
    moved = bool(req.curve_flat_bp or any((req.curve_shift_bp or {}).values()))

    def curve_of(shifted: bool):
        ci = CurveInput(curve_id=disc_id, quotes=[], shift_flat_bp=req.curve_flat_bp if shifted else None,
                        shift_bp=req.curve_shift_bp if shifted else None)
        try:
            return _build_curve(ci, val_date, db, user["sub"])
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Curve error: {exc}")

    curve = curve_of(True)
    surface_rows = _load_cap_surface(db, val_date.isoformat(), user["sub"])
    fixing_lookup, _ = _fixings.lookup_for(db, user["sub"], [leg])
    theirs = "SELL" if side == "BUY" else "BUY"

    def run(on_curve, k_cap, k_floor, held_atm=None, vol_shift=0.0):
        options = []
        if kind in ("CAP", "COLLAR"):
            options.append({"type": "CAP", "direction": side, "default_strike": k_cap, "strike_schedule": []})
        if kind in ("FLOOR", "COLLAR"):
            options.append({"type": "FLOOR", "direction": theirs if kind == "COLLAR" else side,
                            "default_strike": k_floor, "strike_schedule": []})
        priced_leg = {**leg, "embedded_options": options, "_vol_surface_rows": surface_rows,
                      "_vol_override_bp": req.vol_override_bp, "_vol_shift_bp": vol_shift, "_vol_atm_forward": held_atm}
        try:
            result = price_swap(trade_id="cap", legs=[priced_leg], curves={disc_id: on_curve}, valuation_date=val_date,
                                fixing_lookup=fixing_lookup)
        except ScheduleError as exc:          # terms that make no schedule: the caller's to mend, not a fault
            raise HTTPException(status_code=422, detail=str(exc))
        except Exception as exc:
            raise internal(500, "Pricing error", exc)
        if result.error or not result.legs:
            raise HTTPException(status_code=422, detail=f"Pricing error: {result.error or 'the leg was not priced'}")
        lr = result.legs[0]
        if lr.option_errors:
            raise HTTPException(status_code=422, detail="; ".join(lr.option_errors))
        strips = dict(lr.option_strips)
        if not strips or any(s.n_periods == 0 for s in strips.values()):
            raise HTTPException(status_code=422, detail=f"No period of the leg is still to be paid on {val_date}: nothing to price")
        return result, strips

    # At the money, and a scenario's hold: the forward of the leg's own periods on the curve as it is saved. A cap
    # or a floor with no strike is struck there; a scenario that moves the curve reads the vol where that forward
    # puts the strike (the moved curve does not strike the option again or move it along the smile).
    struck_atm = kind != "COLLAR" and (cap_k if kind == "CAP" else floor_k) is None
    held_atm = None
    if struck_atm or moved:
        _, at_saved = run(curve_of(False) if moved else curve, cap_k if cap_k is not None else 0.0, floor_k if floor_k is not None else 0.0)
        saved_strip = next(iter(at_saved.values()))
        atm_saved = saved_strip.atm_forward              # to eight decimals: the strike a blank field is struck at
        if struck_atm and kind == "CAP":
            cap_k = atm_saved
        if struck_atm and kind == "FLOOR":
            floor_k = atm_saved
        # unrounded, so a scenario that moves nothing reads the surface exactly where the price without one does
        held_atm = saved_strip.atm_exact if moved else None

    result, strips = run(curve, cap_k, floor_k, held_atm, req.vol_shift_bp or 0.0)
    first = next(iter(strips.values()))
    notional = float(leg["notional"])
    fore_id = leg.get("forecast_curve_id") or disc_id
    common = {
        "valuation_date":  val_date.isoformat(),
        "notional":        notional,
        "tenor_y":         req.tenor_y,
        "side":            side,
        "effective_date":  leg["effective_date"],
        "maturity_date":   leg["maturity_date"],
        "day_count":       leg["day_count"],
        "payment_frequency": leg["payment_frequency"],
        "atm_forward":     float(first.atm_forward),
        "atm_forward_pct": round(float(first.atm_forward) * 100, 6),
        "n_caplets":       first.n_periods,
        "discount_curve":  disc_id,
        # the index is forecast off the discount curve unless its own curve is handed to the pricer, which no
        # ticket does: the same as the booked trade's valuation
        "forecast_curve":  disc_id,
        "index_note":      (f"{fore_id} is not a curve of its own here: the index is forecast off {disc_id}" if fore_id != disc_id else None),
        "surface_rows":    surface_rows,
    }

    def periods(strip):
        return [{"period": i + 1, "start_date": c["start_date"], "end_date": c["end_date"], "payment_date": c["payment_date"],
                 "expiry_y": float(c["expiry_y"]), "forward": round(float(c["forward"]) * 100, 6), "df": round(float(c["df"]), 6),
                 "tau": float(c["tau"]), "vol_bp": round(float(c["vol_bp"]), 1), "pv": round(float(c["pv"]), 2)} for i, c in enumerate(strip.caplets)]

    if kind in ("CAP", "FLOOR"):
        strip = strips[kind]
        k = cap_k if kind == "CAP" else floor_k
        rate = "cap_rate" if kind == "CAP" else "floor_rate"
        return {
            "instrument":     "IR_CAP" if kind == "CAP" else "IR_FLOOR",
            **common,
            rate:             float(k),
            rate + "_pct":    round(float(k) * 100, 6),
            "strike_from":    "ATM" if struck_atm else "TYPED",
            "npv":            round(float(result.npv), 2),
            "premium_pct":    round(abs(float(result.npv)) / notional * 100, 4),
            "vega":           round(float(strip.vega), 2),
            "ir01":           round(float(strip.ir01), 2),
            "delta":          round(float(strip.ir01) * 10000, 2),
            "vol_bp":         round(float(strip.vol_bp), 4),
            "vol_tier":       strip.vol_tier,
            "caplets":        periods(strip),
        }

    cap, floor = strips["CAP"], strips["FLOOR"]
    net = float(result.npv)
    return {
        "instrument":          "IR_COLLAR",
        **common,
        "cap_rate":            float(cap_k),
        "cap_rate_pct":        round(float(cap_k) * 100, 6),
        "floor_rate":          float(floor_k),
        "floor_rate_pct":      round(float(floor_k) * 100, 6),
        # the collar, with the side's sign: bought, the cap less the floor
        "net_npv":             round(net, 2),
        "net_pct":             round(net / notional * 100, 4),
        "net_vega":            round(float(cap.vega + floor.vega), 2),
        "net_ir01":            round(float(cap.ir01 + floor.ir01), 2),
        "zero_cost_spread_bp": round(float(cap_k - floor_k) * 10000, 1),
        # each option on its own, as held (unsigned), with the vol it was priced at
        "cap_npv":             round(abs(float(cap.npv)), 2),
        "cap_premium_pct":     round(abs(float(cap.npv)) / notional * 100, 4),
        "cap_vol_bp":          round(float(cap.vol_bp), 4),
        "cap_vol_tier":        cap.vol_tier,
        "floor_npv":           round(abs(float(floor.npv)), 2),
        "floor_premium_pct":   round(abs(float(floor.npv)) / notional * 100, 4),
        "floor_vol_bp":        round(float(floor.vol_bp), 4),
        "floor_vol_tier":      floor.vol_tier,
        # each option's periods, signed as it is held (a bought collar: the cap's positive, the floor's negative)
        "caplets":             periods(cap),
        "floorlets":           periods(floor),
    }


def _load_cap_surface(db: Session, val_date: str, user_id: str) -> list[dict]:
    """Load cap vol surface rows for a given date, user-scoped. Falls back to most recent user-owned date if not found.
    Inside a report it is read once for the date (db/reading.py); each caller gets rows of its own. A read that
    fails gives no rows, as it always has, and is not kept: the next valuation of the report asks again (a surface
    that could not be read once must not be an empty surface for every trade after it)."""
    from db.reading import read_once
    try:
        rows = read_once(("cap_surface", str(user_id), str(val_date)), lambda: _read_cap_surface(db, val_date, user_id))
    except Exception:
        return []
    return [dict(r) for r in rows]


def _read_cap_surface(db: Session, val_date: str, user_id: str) -> list[dict]:
    """The rows as the database has them; raises when the database does not give them."""
    rows = db.execute(
        text("""
            SELECT cap_tenor_y, strike_spread_bp, flat_vol_bp, is_atm, source
            FROM   cap_vol_surface
            WHERE  valuation_date = :vd AND user_id = :user_id
            ORDER  BY cap_tenor_y, strike_spread_bp
        """),
        {"vd": val_date, "user_id": user_id}
    ).mappings().all()
    if rows:
        return [dict(r) for r in rows]
    # Fallback to most recent available date owned by this user
    rows = db.execute(
        text("""
            SELECT cap_tenor_y, strike_spread_bp, flat_vol_bp, is_atm, source
            FROM   cap_vol_surface
            WHERE  valuation_date = (
                SELECT MAX(valuation_date) FROM cap_vol_surface WHERE user_id = :user_id
            )
              AND  user_id = :user_id
            ORDER  BY cap_tenor_y, strike_spread_bp
        """),
        {"user_id": user_id}
    ).mappings().all()
    return [dict(r) for r in rows]


@router.post("/api/price/cap")
def price_cap_route(req: CapFloorRequest, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    """An interest rate cap: Bachelier caplets on the periods of the leg it is booked as (_cap_like)."""
    return _cap_like(req, "CAP", db, user)


@router.post("/api/price/floor")
def price_floor_route(req: CapFloorRequest, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    """An interest rate floor: Bachelier floorlets on the periods of the leg it is booked as (_cap_like)."""
    return _cap_like(req, "FLOOR", db, user)


@router.post("/api/price/collar")
def price_collar_route(req: CapFloorRequest, db: Session = Depends(get_db), user: dict = Depends(verify_token)):
    """A collar: bought, the cap held and the floor written, on one leg (_cap_like)."""
    return _cap_like(req, "COLLAR", db, user)


