"""
Rijeka — IR Swap Pricer
Sprint 3D: fixed NPV + float NPV, full ISDA schedule.
Sprint 4G: per-leg IR01/IR01_DISC, df/zero_rate in CashflowResult.
Sprint 5B: ZERO_COUPON leg type, STEP_UP via fixed_rate_schedule.
Sprint 5D: AMORTIZING via notional_schedule per period.
Sprint 12: CAPPED_FLOATER / FLOORED_FLOATER via legacy
           cap_strike_schedule / floor_strike_schedule columns.
Sprint 13 Patch 2: Leg-level embedded optionality via embedded_options
                   (JSONB array). See PRODUCT_TAXONOMY §1.11.
Sprint 13 Patch 5: Legacy cap_strike_schedule / floor_strike_schedule
                   columns DROPPED by migration 008b. Shim collapsed to
                   one-liner. All embedded-option data now arrives via
                   `embedded_options`.
"""

from datetime import date, timedelta
from decimal import Decimal
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any

from pricing.schedule import generate_schedule, schedule_terms, CouponPeriod
from pricing.calendars import leg_calendar, leg_fixing_calendar
from pricing.curve import Curve
from pricing.day_count import dcf as calc_dcf


def _resolve_fixing(fixings: Optional[Dict[Any, Any]], period_start: date) -> Optional[float]:
    """Realised rate for a period, keyed by period start (date or ISO string)."""
    if not fixings:
        return None
    val = fixings.get(period_start)
    if val is None and hasattr(period_start, "isoformat"):
        val = fixings.get(period_start.isoformat())
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _project_float_rate(
    fc:             Curve,
    p:              CouponPeriod,
    tau:            float,
    valuation_date: date,
    day_count:      str,
    fixings:        Optional[Dict[Any, Any]] = None,
    fixing_lookup=None,
    leg:            Optional[Dict[str, Any]] = None,
    shift:          float = 0.0,
) -> float:
    """
    Forward rate for a coupon period, correct for periods already under way.

    `shift` is added to the part of the rate the curve still projects and to none that has fixed: a period ahead
    takes all of it, a period under way takes it on what is left, a period that has ended and has its fixing takes
    none. It is how a caplet's sensitivity to the curve is measured on a period that is partly known.

    Curve.df() returns 1.0 for any date on or before the valuation date. So
    projecting a seasoned period straight from period_start measures the
    period's return from TODAY but divides it by the FULL accrual factor —
    silently discarding the interest that has already accrued. The leg then
    sheds one day of interest every day, which surfaces as a large negative
    theta (one day of float accrual) and understates the leg by the accrued
    amount. On a 5Y $10M SOFR swap four months into its period that was
    ~$122k, or 1.2% of notional.
    """
    if tau <= 0:
        return 0.0

    realised = _resolve_fixing(fixings, p.period_start)
    if realised is None and fixing_lookup is not None and p.period_start < valuation_date:
        # the realised overnight rate rebuilt from the daily snapshots (pricing/fixings.py)
        realised = fixing_lookup(p.period_start, min(valuation_date, p.period_end), day_count, leg)

    # Period wholly elapsed, payment still outstanding. Both DFs are 1.0 here,
    # which would project a ZERO coupon. Use the fixing if we have one, else
    # fall back to the shortest forward the curve can give.
    if p.period_end <= valuation_date:
        if realised is not None:
            return realised
        horizon = valuation_date + timedelta(days=30)
        df_h    = fc.df(horizon)
        tau_h   = float(calc_dcf(day_count, valuation_date, horizon))
        return ((1.0 / df_h - 1.0) / tau_h if (df_h > 1e-10 and tau_h > 0) else 0.0) + shift

    # Period under way. Project the remaining stub over its own accrual factor.
    # With a fixing (the simple rate realised over the elapsed days), compound it with
    # the remaining forward: (1 + R·τe)(1 + F·τr) − 1 over τ, which is what daily
    # compounding gives; adding R·τe + F·τr understated the coupon by R·F·τe·τr.
    # Without one, assume the elapsed portion accrued at the rate the remaining stub
    # implies — an approximation, but far better than assuming it accrued zero.
    if p.period_start < valuation_date:
        df2     = fc.df(p.period_end)
        tau_rem = float(calc_dcf(day_count, valuation_date, p.period_end))
        if tau_rem <= 0 or df2 <= 1e-10:
            return realised if realised is not None else 0.0
        fwd_rem = (fc.df(valuation_date) / df2 - 1.0) / tau_rem + shift
        if realised is None:
            return fwd_rem
        tau_elapsed = max(tau - tau_rem, 0.0)
        return ((1.0 + realised * tau_elapsed) * (1.0 + fwd_rem * tau_rem) - 1.0) / tau

    # Ordinary forward-starting period
    df1 = fc.df(p.period_start)
    df2 = fc.df(p.period_end)
    return ((df1 / df2 - 1.0) / tau if df2 > 1e-10 else 0.0) + shift


@dataclass
class CashflowResult:
    period_start:  date
    period_end:    date
    payment_date:  date
    fixing_date:   Optional[date]
    currency:      str
    notional:      float
    rate:          float
    dcf:           float
    amount:        float
    pv:            float
    df:            float = 1.0
    zero_rate:     float = 0.0
    cashflow_type: str   = "COUPON"  # Sprint 11: COUPON|FEE|REBATE|PRINCIPAL|NOTIONAL_EXCHANGE|AMORTIZATION|CAPLET|FLOORLET


@dataclass
class LegResult:
    leg_id:     str
    leg_ref:    str
    leg_type:   str
    direction:  str
    currency:   str
    pv:         float
    cashflows:  List[CashflowResult] = field(default_factory=list)
    ir01:       float = 0.0
    ir01_disc:  float = 0.0
    # The leg's embedded caps and floors, taken out of `pv` (which includes them): their value, their vega
    # ($ per 1bp of normal vol, the strip pricer's own bump), the worst vol tier used, and what could not be
    # priced. None when the leg carries no option, so a reader can tell "no option" from "an option worth 0".
    option_pv:      Optional[float] = None
    vega:           Optional[float] = None
    option_vol_tier: Optional[str] = None
    option_errors:  List[str] = field(default_factory=list)
    # each embedded option as the strip pricer answered it: ("CAP" | "FLOOR", StripResult), in the leg's order. The
    # cap, floor and collar routes read the vol, the at-the-money forward and the periods from here.
    option_strips:  List[Any] = field(default_factory=list)


@dataclass
class SwapResult:
    trade_id:   str
    npv:        float
    legs:       List[LegResult] = field(default_factory=list)
    error:      Optional[str] = None


def _parse_date(v):
    if not v:
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except Exception:
        return None


def _resolve_step_up_rate(fixed_rate_schedule, period_start: date, default_rate: float) -> float:
    """
    Given a step-up schedule (list of {date, rate} or dict {date_str: rate}),
    return the applicable rate for period_start.
    Rule: last schedule entry where entry.date <= period_start.
    Falls back to default_rate if no entry qualifies.
    """
    if not fixed_rate_schedule:
        return default_rate
    if isinstance(fixed_rate_schedule, dict):
        entries = [(k, float(v)) for k, v in fixed_rate_schedule.items()]
    else:
        entries = [
            (
                e.get("date") or e.get("effective_date"),
                float(e.get("rate", default_rate))
            )
            for e in fixed_rate_schedule
        ]
    parsed = []
    for d, r in entries:
        pd = _parse_date(d)
        if pd:
            parsed.append((pd, r))
    parsed.sort(key=lambda x: x[0])
    applicable = default_rate
    for entry_date, entry_rate in parsed:
        if entry_date <= period_start:
            applicable = entry_rate
    return applicable


def _resolve_spread_schedule(spread_schedule, period_start, default_spread: float) -> float:
    """
    Given a spread schedule (list of {date, spread} or dict {date_str: spread}),
    return the applicable spread (as decimal) for period_start.
    Rule: last schedule entry where entry.date <= period_start.
    Falls back to default_spread if no entry qualifies.
    Spread values in schedule are already in decimal (converted from bp in frontend).
    """
    if not spread_schedule:
        return default_spread
    if isinstance(spread_schedule, dict):
        entries = [(k, float(v)) for k, v in spread_schedule.items()]
    else:
        entries = [
            (
                e.get("date") or e.get("effective_date"),
                float(e.get("spread", default_spread))
            )
            for e in spread_schedule
        ]
    parsed = []
    for d, r in entries:
        pd = _parse_date(d)
        if pd:
            parsed.append((pd, r))
    parsed.sort(key=lambda x: x[0])
    applicable = default_spread
    for entry_date, entry_rate in parsed:
        if entry_date <= period_start:
            applicable = entry_rate
    return applicable


def _resolve_notional_schedule(notional_schedule, period_start: date, default_notional: float) -> float:
    """
    Given a notional schedule (list of {date, notional} or dict {date_str: notional}),
    return the applicable notional for period_start.
    Rule: last schedule entry where entry.date <= period_start.
    Falls back to default_notional if no entry qualifies.
    Used for amortizing and accreting swaps.
    """
    if not notional_schedule:
        return default_notional
    if isinstance(notional_schedule, dict):
        entries = [(k, float(v)) for k, v in notional_schedule.items()]
    else:
        entries = [
            (
                e.get("date") or e.get("effective_date"),
                float(e.get("notional", default_notional))
            )
            for e in notional_schedule
        ]
    parsed = []
    for d, n in entries:
        pd = _parse_date(d)
        if pd:
            parsed.append((pd, n))
    parsed.sort(key=lambda x: x[0])
    applicable = default_notional
    for entry_date, entry_notional in parsed:
        if entry_date <= period_start:
            applicable = entry_notional
    return applicable


def _normalize_embedded_options(leg: Dict[str, Any]) -> list:
    """
    Return the embedded_options list for pricing.

    Sprint 13 Patch 5: the legacy-shape synthesis branches were removed
    along with the `cap_strike_schedule` / `floor_strike_schedule` columns
    (migration 008b). Any pre-Patch-4 data was backfilled into
    embedded_options by the migration, so every leg coming through here
    carries the new shape directly.

    Kept as a function (rather than inlining) so that future shim work
    — for instance, forward-compat normalization of DIGITAL_CAP /
    BARRIER entries — has a single, obvious insertion point.
    """
    return list(leg.get("embedded_options") or [])


def price_leg(
    leg:            Dict[str, Any],
    discount_curve: Curve,
    forecast_curve: Optional[Curve],
    valuation_date: date,
    fixing_lookup=None,
) -> LegResult:
    leg_id      = str(leg.get("id", ""))
    leg_ref     = leg.get("leg_ref", "")
    leg_type    = (leg.get("leg_type") or "FIXED").upper()
    direction   = (leg.get("direction") or "PAY").upper()
    currency    = leg.get("currency", "USD")
    notional    = float(leg.get("notional") or 0)
    day_count   = leg.get("day_count") or "ACT/360"
    frequency   = leg.get("payment_frequency") or "QUARTERLY"
    bdc         = leg.get("bdc") or "MOD_FOLLOWING"
    payment_lag = int(leg.get("payment_lag") or 0)
    stub_type   = leg.get("stub_type") or "SHORT_FRONT"
    fixed_rate  = float(leg.get("fixed_rate") or 0)
    spread      = float(leg.get("spread") or 0)
    # participation in the floating rate: 1 for a plain floater, 2 for a leveraged one, 0 for a leg that
    # carries only its embedded caplets or floorlets (how a cap, floor or collar is booked); booked and
    # ignored until 2026-11
    leverage    = 1.0 if leg.get("leverage") is None else float(leg.get("leverage"))
    fixed_rate_schedule  = leg.get("fixed_rate_schedule") or None
    spread_schedule      = leg.get("spread_schedule") or None
    notional_schedule    = leg.get("notional_schedule") or None
    # Realised fixings keyed by period start. The Cashflow table already
    # carries status FIXED/SETTLED with a stored rate; wiring that through to
    # here turns the elapsed-accrual approximation below into an exact figure.
    fixings              = leg.get("fixings") or None

    eff = _parse_date(leg.get("effective_date"))
    mat = _parse_date(leg.get("maturity_date"))
    fps = _parse_date(leg.get("first_period_start"))
    lpe = _parse_date(leg.get("last_period_end"))

    if not eff or not mat:
        return LegResult(leg_id=leg_id, leg_ref=leg_ref, leg_type=leg_type,
                         direction=direction, currency=currency, pv=0.0)

    sign = -1.0 if direction == "PAY" else 1.0

    # ── ZERO COUPON: single terminal cashflow ─────────────────────────────────
    # Amount = N x ((1 + r)^T - 1), compounded annually ACT/365F
    if leg_type == "ZERO_COUPON":
        # Apply notional schedule if present (e.g. ZC on amortizing structure)
        eff_notional = _resolve_notional_schedule(notional_schedule, eff, notional) if notional_schedule else notional
        T       = float(calc_dcf("ACT/365F", eff, mat))     # a Decimal here made every zero-coupon leg raise (fixed 2026-11)
        amount  = eff_notional * ((1.0 + fixed_rate) ** T - 1.0)
        # paid on the adjusted maturity (+ lag) like every other leg; once paid it is out of the value
        from pricing.schedule import apply_bdc as _bdc, _add_lag
        _cal    = leg_calendar(leg)
        pay_zc  = _add_lag(_bdc(mat, bdc, _cal), payment_lag, _cal)
        if pay_zc < valuation_date:
            amount = 0.0
        df_mat  = discount_curve.df(pay_zc)
        zero_r  = discount_curve.zero_rate(pay_zc)
        pv_cf   = amount * df_mat * sign
        cf = CashflowResult(
            period_start=eff, period_end=mat, payment_date=pay_zc,
            fixing_date=None, currency=currency, notional=eff_notional,
            rate=fixed_rate, dcf=T, amount=amount,
            pv=pv_cf, df=df_mat, zero_rate=zero_r,
        )
        # Sprint 11: custom flows apply to ZERO_COUPON legs too
        cashflows = [cf]
        leg_pv = pv_cf
        custom_flows = leg.get("custom_cashflows") or []
        for c in custom_flows:
            try:
                cf_type   = (c.get("type") or "FEE").upper()
                pay_date  = _parse_date(c.get("payment_date"))
                amt       = float(c.get("amount") or 0.0)
            except Exception:
                continue
            if not pay_date or pay_date < valuation_date or amt == 0.0:
                continue
            df_c   = discount_curve.df(pay_date)
            zero_c = discount_curve.zero_rate(pay_date)
            pv_c   = amt * df_c  # no direction multiplier
            cashflows.append(CashflowResult(
                period_start=pay_date, period_end=pay_date, payment_date=pay_date,
                fixing_date=None, currency=c.get("currency") or currency,
                notional=0.0, rate=0.0, dcf=0.0, amount=amt,
                pv=pv_c, df=df_c, zero_rate=zero_c,
                cashflow_type=cf_type,
            ))
            leg_pv += pv_c
        return LegResult(
            leg_id=leg_id, leg_ref=leg_ref, leg_type=leg_type,
            direction=direction, currency=currency,
            pv=leg_pv, cashflows=cashflows,
        )

    # ── Standard periodic schedule ────────────────────────────────────────────
    is_float = leg_type in ("FLOAT", "CMS", "OIS")

    periods = generate_schedule(
        effective_date=eff, maturity_date=mat,
        frequency=frequency, day_count=day_count,
        notional=Decimal(str(notional)), bdc=bdc,
        payment_lag=payment_lag, stub_type=stub_type,
        first_period_start=fps, last_period_end=lpe,
        is_float=is_float, calendar=leg_calendar(leg),
        fixing_calendar=leg_fixing_calendar(leg) if is_float else None,
        **schedule_terms(leg),
    )

    cashflows = []
    leg_pv = 0.0

    for p in periods:
        if p.payment_date < valuation_date:
            continue

        # Per-period notional override (amortizing / accreting)
        period_notional = _resolve_notional_schedule(notional_schedule, p.period_start, float(p.notional)) if notional_schedule else float(p.notional)

        # Discount to period_end — consistent with bootstrap annuity -> NPV=$0 at par
        # Discount at the date the cash actually moves: the business-day-adjusted
        # payment date (plus any payment lag), not the unadjusted period end.
        df     = discount_curve.df(p.payment_date)
        zero_r = discount_curve.zero_rate(p.payment_date)

        if is_float:
            fc   = forecast_curve or discount_curve
            tau  = float(p.dcf)
            fwd  = _project_float_rate(fc, p, tau, valuation_date, day_count, fixings, fixing_lookup, leg)
            eff_spread = _resolve_spread_schedule(spread_schedule, p.period_start, spread) if spread_schedule else spread
            rate = leverage * fwd + eff_spread
        else:
            if fixed_rate_schedule:
                rate = _resolve_step_up_rate(fixed_rate_schedule, p.period_start, fixed_rate)
            else:
                rate = fixed_rate

        amount = period_notional * rate * float(p.dcf)
        pv_cf  = amount * df
        cashflows.append(CashflowResult(
            period_start=p.period_start, period_end=p.period_end,
            payment_date=p.payment_date,
            fixing_date=p.fixing_date if hasattr(p, 'fixing_date') else None,
            currency=currency, notional=period_notional,
            rate=rate, dcf=float(p.dcf), amount=amount,
            pv=pv_cf * sign, df=df, zero_rate=zero_r,
        ))
        leg_pv += pv_cf * sign

    # ── Custom cashflows (Sprint 11) ──────────────────────────────────────────
    # User-entered rows: FEE, REBATE, PRINCIPAL, NOTIONAL_EXCHANGE, AMORTIZATION.
    # Sign convention: `amount` is signed from book perspective — user types it,
    # no direction multiplier applied here. Past-dated rows are skipped from PV.
    custom_flows = leg.get("custom_cashflows") or []
    for c in custom_flows:
        try:
            cf_type   = (c.get("type") or "FEE").upper()
            pay_date  = _parse_date(c.get("payment_date"))
            amt       = float(c.get("amount") or 0.0)
        except Exception:
            continue
        if not pay_date or pay_date < valuation_date or amt == 0.0:
            continue
        df_c   = discount_curve.df(pay_date)
        zero_c = discount_curve.zero_rate(pay_date)
        pv_c   = amt * df_c  # no sign multiplier
        cashflows.append(CashflowResult(
            period_start=pay_date, period_end=pay_date, payment_date=pay_date,
            fixing_date=None, currency=c.get("currency") or currency,
            notional=0.0, rate=0.0, dcf=0.0, amount=amt,
            pv=pv_c, df=df_c, zero_rate=zero_c,
            cashflow_type=cf_type,
        ))
        leg_pv += pv_c
    # ──────────────────────────────────────────────────────────────────────────

    # ── Embedded options strip (Sprint 13 Patch 2) ────────────────────────────
    # Leg-level embedded optionality per PRODUCT_TAXONOMY §1.11.
    # `embedded_options` is a JSONB array of entries, each with shape:
    #   {type: "CAP"|"FLOOR", direction: "BUY"|"SELL",
    #    strike_schedule: [...] | {...}, default_strike: <numeric>}
    # Multiple entries per leg compose freely (e.g., two entries = collar).
    # Sign of each entry's NPV contribution is governed by its own direction,
    # independent of the leg's PAY/RECEIVE direction (cap_floor.py handles this).
    # Sprint 13 Patch 5: legacy `cap_strike_schedule` / `floor_strike_schedule`
    # columns dropped by migration 008b; `_normalize_embedded_options` is now a
    # one-liner that just reads `embedded_options`.
    embedded_opts = _normalize_embedded_options(leg)
    option_pv = option_vega = None
    option_tiers: List[str] = []
    option_errors: List[str] = []
    option_strips: List[Any] = []
    if embedded_opts and not is_float:
        option_errors.append("an embedded cap or floor needs a floating leg; this leg is fixed")
    if is_float and embedded_opts and periods:
        from pricing.cap_floor import (
            price_caplet_strip_over_periods   as _price_caplets,
            price_floorlet_strip_over_periods as _price_floorlets,
        )
        vol_surface_rows = leg.get("_vol_surface_rows") or []
        swap_tenor_y = max((mat - valuation_date).days / 365.25, 0.0)
        # what a ticket may hand in for its own price, never stored on a leg: a vol typed over the surface's, and a
        # scenario's shift of the vol and the at-the-money forward it holds the strike's place on the smile at
        _vol_terms = dict(vol_override_bp=leg.get("_vol_override_bp"), vol_shift_bp=float(leg.get("_vol_shift_bp") or 0.0),
                          vol_atm_forward=leg.get("_vol_atm_forward"))

        def _append_strip_cashflows(strip, cf_type):
            """Append the strip's per-caplet pvs into the leg's cashflow stream."""
            for cl in strip.caplets:
                ps = _parse_date(cl.get("period_start") or cl.get("start_date"))
                pe = _parse_date(cl.get("end_date"))
                if ps is None or pe is None:
                    continue
                cashflows.append(CashflowResult(
                    period_start=ps, period_end=pe, payment_date=pe,
                    fixing_date=None, currency=currency,
                    notional=float(cl.get("notional", 0.0)),
                    rate=float(cl.get("strike", 0.0)),
                    dcf=float(cl.get("tau", 0.0)),
                    amount=float(cl.get("pv", 0.0)),   # already signed by direction
                    pv=float(cl.get("pv", 0.0)),       # already signed by direction
                    df=float(cl.get("df", 1.0)),
                    zero_rate=0.0,
                    cashflow_type=cf_type,
                ))

        # the option is on the rate the leg itself projects: a period under way keeps what has fixed in it
        _strip_fc = forecast_curve or discount_curve
        _strip_forward = lambda p, shift=0.0: _project_float_rate(_strip_fc, p, float(p.dcf), valuation_date, day_count, fixings, fixing_lookup, leg, shift)

        for opt in embedded_opts:
            opt_type  = str(opt.get("type", "")).upper()
            direction_opt = str(opt.get("direction", "")).upper()
            if opt_type not in ("CAP", "FLOOR"):
                option_errors.append(f"{opt_type.lower() or 'option'}: the type must be CAP or FLOOR")
                continue
            if direction_opt not in ("BUY", "SELL"):
                option_errors.append(f"{opt_type.lower()}: the side must be BUY or SELL")
                continue

            # cap_floor.py expects the legacy strike_schedule_obj shape:
            # {"direction": "BUY"|"SELL", "schedule": [...]}.
            # Translate from the new embedded_options entry shape.
            strike_schedule_obj = {
                "direction": direction_opt,
                "schedule":  opt.get("strike_schedule") or [],
            }
            default_strike_val = opt.get("default_strike")
            default_strike_f = (
                float(default_strike_val)
                if default_strike_val is not None
                else None
            )

            if opt_type == "CAP":
                strip = _price_caplets(
                    periods=periods,
                    strike_schedule_obj=strike_schedule_obj,
                    default_strike=default_strike_f,
                    notional_schedule=notional_schedule,
                    default_notional=notional,
                    forecast_curve=forecast_curve or discount_curve,
                    discount_curve=discount_curve,
                    valuation_date=valuation_date,
                    surface_rows=vol_surface_rows,
                    swap_tenor_y=swap_tenor_y,
                    forward_of=_strip_forward,
                    **_vol_terms,
                )
                option_strips.append((opt_type, strip))
                if strip.error is None:
                    leg_pv += strip.npv
                    # None until a strip is priced: an option that failed is not an option worth zero
                    option_pv = (option_pv or 0.0) + strip.npv; option_vega = (option_vega or 0.0) + strip.vega
                    option_tiers.append(strip.vol_tier)
                    _append_strip_cashflows(strip, "CAPLET")
                else:
                    option_errors.append(f"cap: {strip.error}")
            else:  # FLOOR
                strip = _price_floorlets(
                    periods=periods,
                    strike_schedule_obj=strike_schedule_obj,
                    default_strike=default_strike_f,
                    notional_schedule=notional_schedule,
                    default_notional=notional,
                    forecast_curve=forecast_curve or discount_curve,
                    discount_curve=discount_curve,
                    valuation_date=valuation_date,
                    surface_rows=vol_surface_rows,
                    swap_tenor_y=swap_tenor_y,
                    forward_of=_strip_forward,
                    **_vol_terms,
                )
                option_strips.append((opt_type, strip))
                if strip.error is None:
                    leg_pv += strip.npv
                    option_pv = (option_pv or 0.0) + strip.npv; option_vega = (option_vega or 0.0) + strip.vega
                    option_tiers.append(strip.vol_tier)
                    _append_strip_cashflows(strip, "FLOORLET")
                else:
                    option_errors.append(f"floor: {strip.error}")
    # ──────────────────────────────────────────────────────────────────────────

    return LegResult(
        leg_id=leg_id, leg_ref=leg_ref, leg_type=leg_type,
        direction=direction, currency=currency,
        pv=leg_pv, cashflows=cashflows,
        option_pv=option_pv, vega=option_vega,
        option_vol_tier=(_worst_option_tier(option_tiers) if option_tiers else None),
        option_errors=option_errors, option_strips=option_strips,
    )


def _worst_option_tier(tiers: List[str]) -> str:
    """The least trustworthy vol tier among a leg's strips (the strip pricer's own ordering)."""
    from pricing.cap_floor import _worst_tier
    return _worst_tier(tiers)


def price_swap(
    trade_id:       str,
    legs:           List[Dict[str, Any]],
    curves:         Dict[str, Curve],
    valuation_date: date,
    fixing_lookup=None,
) -> SwapResult:
    """
    Price a multi-leg swap. Computes per-leg IR01 and IR01_DISC.

    IR01      — bump ALL curves +1bp, reprice leg -> delta PNL
    IR01_DISC — bump ONLY discount curve +1bp, keep forecast flat -> delta PNL
                When disc == forecast curve, we create a split copy so
                forecasting is unaffected by the discount bump.
    fixing_lookup(period_start, asof, day_count, leg) -> realised simple rate of a
                period under way, or None (pricing/fixings.py); without it the
                elapsed part is assumed to have accrued at the forward.
    """
    if not curves:
        return SwapResult(trade_id=trade_id, npv=0.0,
                          error="No curves provided")

    # Pre-compute bumped curves for greeks
    bumped_all = {k: v.shifted(1.0) for k, v in curves.items()}

    # For IR01_DISC: disc curves bumped, forecast curves NOT bumped
    bumped_disc_curves = dict(curves)
    for k, v in curves.items():
        bumped_disc_curves[k + "__disc"] = v.shifted(1.0)

    leg_results = []

    for leg in legs:
        disc_id = leg.get("discount_curve_id") or "default"
        fore_id = leg.get("forecast_curve_id") or disc_id

        disc_curve = curves.get(disc_id) or curves.get("default")
        fore_curve = curves.get(fore_id) or curves.get("default")

        if not disc_curve:
            return SwapResult(trade_id=trade_id, npv=0.0,
                              error=f"Discount curve '{disc_id}' not found.")

        # Base price
        lr = price_leg(leg, disc_curve, fore_curve, valuation_date, fixing_lookup)

        # IR01: bump all curves
        disc_bumped = bumped_all.get(disc_id) or bumped_all.get("default")
        fore_bumped = bumped_all.get(fore_id) or bumped_all.get("default")
        lr_all = price_leg(leg, disc_bumped, fore_bumped, valuation_date, fixing_lookup)
        lr.ir01 = lr_all.pv - lr.pv

        # IR01_DISC: bump only discount, keep forecast flat
        disc_only = bumped_disc_curves.get(disc_id + "__disc") or bumped_disc_curves.get("default__disc")
        fore_flat = curves.get(fore_id) or curves.get("default")
        lr_disc = price_leg(leg, disc_only, fore_flat, valuation_date, fixing_lookup) if disc_only else lr
        lr.ir01_disc = lr_disc.pv - lr.pv

        leg_results.append(lr)

    total_npv = sum(r.pv for r in leg_results)
    return SwapResult(trade_id=trade_id, npv=total_npv, legs=leg_results)
