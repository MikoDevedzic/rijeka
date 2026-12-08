"""
Complete a booked leg from its trade and the currency's market conventions.

Every client (the ticket, the legacy booking window, chat, scripts and tests)
may leave a leg without dates, curve ids, a standard frequency name or a day
count. The pricer used to fill the gaps at valuation time, silently, and the
P&L, market risk and counterparty credit batches then met legs they could not
schedule. Booking now writes the complete leg, so the stored row is the
contract and every downstream reader sees the same trade.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

# Overnight curve per currency (mirrors the ticket's CCY_CURVE).
CCY_CURVE = {
    "USD": "USD_SOFR", "EUR": "EUR_ESTR", "GBP": "GBP_SONIA", "JPY": "JPY_TONAR",
    "CHF": "CHF_SARON", "AUD": "AUD_AONIA", "CAD": "CAD_CORRA", "SGD": "SGD_SORA",
    "SEK": "SEK_SWESTR", "NOK": "NOK_NOWA", "NZD": "NZD_NZIONA", "HKD": "HKD_HONIA",
    "DKK": "DKK_DESTR", "MXN": "MXN_TIIE",
}
# OIS day count per currency (ACT/360: USD, EUR, CHF, SEK, DKK, MXN; ACT/365F elsewhere).
CCY_DAY_COUNT = {
    "USD": "ACT/360", "EUR": "ACT/360", "CHF": "ACT/360", "SEK": "ACT/360", "DKK": "ACT/360", "MXN": "ACT/360",
    "GBP": "ACT/365F", "JPY": "ACT/365F", "AUD": "ACT/365F", "CAD": "ACT/365F", "SGD": "ACT/365F",
    "NOK": "ACT/365F", "NZD": "ACT/365F", "HKD": "ACT/365F",
}
CANONICAL_FREQUENCIES = {"DAILY", "WEEKLY", "MONTHLY", "QUARTERLY", "SEMI_ANNUAL", "ANNUAL", "ZERO_COUPON"}
FREQUENCY_ALIASES = {
    "D": "DAILY", "1D": "DAILY", "W": "WEEKLY", "1W": "WEEKLY",
    "M": "MONTHLY", "1M": "MONTHLY", "Q": "QUARTERLY", "3M": "QUARTERLY",
    "S": "SEMI_ANNUAL", "SA": "SEMI_ANNUAL", "6M": "SEMI_ANNUAL", "SEMIANNUAL": "SEMI_ANNUAL", "SEMI-ANNUAL": "SEMI_ANNUAL",
    "A": "ANNUAL", "Y": "ANNUAL", "1Y": "ANNUAL", "12M": "ANNUAL", "YEARLY": "ANNUAL",
    "ZC": "ZERO_COUPON", "ZERO": "ZERO_COUPON", "BULLET": "ZERO_COUPON",
}


def canonical_frequency(value: Any, default: Optional[str] = None) -> Optional[str]:
    """'6M' → 'SEMI_ANNUAL', 'semiannual' → 'SEMI_ANNUAL'; unknown names pass through unchanged."""
    if value is None or str(value).strip() == "":
        return default
    s = str(value).strip().upper().replace(" ", "_")
    if s in CANONICAL_FREQUENCIES:
        return s
    return FREQUENCY_ALIASES.get(s, s)


def complete_leg(leg: dict, *, effective_date: Optional[date] = None, maturity_date: Optional[date] = None,
                 discount_curve_id: Optional[str] = None, forecast_curve_id: Optional[str] = None,
                 currency: Optional[str] = None) -> dict:
    """Return a copy of the leg with every schedulable field set.

    Dates come from the trade when the leg has none; curves from the trade,
    then the currency's overnight curve; frequencies are canonical names; the
    day count, business day convention and stub follow the currency. Values
    the client set are never changed, except frequency spellings.
    """
    out = dict(leg)
    ccy = str(out.get("currency") or currency or "USD").upper()
    out["currency"] = ccy
    kind = str(out.get("leg_type") or "").upper()
    if not out.get("effective_date"):
        out["effective_date"] = effective_date
    if not out.get("maturity_date"):
        out["maturity_date"] = maturity_date
    out["payment_frequency"] = canonical_frequency(
        out.get("payment_frequency"), "ZERO_COUPON" if kind == "ZERO_COUPON" else "ANNUAL")
    if kind == "FLOAT":
        out["reset_frequency"] = canonical_frequency(
            out.get("reset_frequency"), "DAILY" if out.get("ois_compounding") else out["payment_frequency"])
    elif out.get("reset_frequency"):
        out["reset_frequency"] = canonical_frequency(out.get("reset_frequency"))
    if not out.get("day_count"):
        out["day_count"] = CCY_DAY_COUNT.get(ccy, "ACT/360")
    if not out.get("bdc"):
        out["bdc"] = "MOD_FOLLOWING"
    if not out.get("stub_type"):
        out["stub_type"] = "SHORT_FRONT"
    if not out.get("discount_curve_id"):
        out["discount_curve_id"] = discount_curve_id or CCY_CURVE.get(ccy, f"{ccy}_OIS")
    if kind in ("FLOAT", "FRA") and not out.get("forecast_curve_id"):
        out["forecast_curve_id"] = forecast_curve_id or out["discount_curve_id"]
    return out


def leg_is_complete(leg: dict) -> bool:
    kind = str(leg.get("leg_type") or "").upper()
    needed = ["effective_date", "maturity_date", "payment_frequency", "day_count", "discount_curve_id"]
    if kind in ("FLOAT", "FRA"):
        needed.append("forecast_curve_id")
    return all(leg.get(k) for k in needed) and leg.get("payment_frequency") in CANONICAL_FREQUENCIES


def clean_schedule_terms(terms: Any, first_period_start: Any = None, last_period_end: Any = None, frequency: Any = None) -> dict:
    """A leg's `terms` with its schedule conventions (0.68.0) in the one spelling the pricer and the signed record
    read: `accrual_bdc` (the convention the period dates themselves take) and `roll_convention` (a day 1 to 30, EOM,
    IMM). A default (unadjusted accruals, no roll convention) is not stored, so a leg that states none is the leg it
    was before the two terms existed, byte for byte in its record. Nor is a roll convention on a zero-coupon leg
    (`frequency`), which has no regular dates. An unknown value raises ValueError."""
    from pricing.schedule import ZERO_COUPON_FREQS, normalise_accrual_bdc, normalise_roll
    out = dict(terms) if isinstance(terms, dict) else {}
    accr = normalise_accrual_bdc(out.pop("accrual_bdc", None))
    roll = normalise_roll(out.pop("roll_convention", None))
    if accr != "UNADJUSTED":
        out["accrual_bdc"] = accr
    if roll:
        if first_period_start or last_period_end:
            raise ValueError("a roll convention and explicit stub dates are not combined: state one or the other")
        # a zero-coupon leg has one period and so no regular dates for a roll day to place: the pricer does not read
        # one there, and it is not stored, signed or printed on such a leg (a swap's other leg keeps it)
        if str(frequency or "").strip().upper() not in ZERO_COUPON_FREQS:
            out["roll_convention"] = roll
    return out


def checked_schedule_terms(leg: Any) -> dict:
    """`clean_schedule_terms` for a leg about to be stored (a request's leg or a row being changed), and, where the
    leg states a convention and has its dates, the schedule made once: terms that make no schedule are refused here
    (ValueError) and never reach a valuation. A leg that states neither is not scheduled here and is as it was."""
    from datetime import date as _date
    from decimal import Decimal
    from pricing.calendars import leg_calendar
    from pricing.schedule import generate_schedule
    g = (lambda k: leg.get(k)) if isinstance(leg, dict) else (lambda k: getattr(leg, k, None))
    day = lambda v: v if isinstance(v, _date) or v is None else _date.fromisoformat(str(v)[:10])
    held = g("terms") if isinstance(g("terms"), dict) else {}
    if not (held.get("accrual_bdc") or held.get("roll_convention")):
        return clean_schedule_terms(held)
    fps, lpe = day(g("first_period_start")), day(g("last_period_end"))
    terms = clean_schedule_terms(held, fps, lpe, g("payment_frequency"))
    eff, mat = day(g("effective_date")), day(g("maturity_date"))
    if (terms.get("accrual_bdc") or terms.get("roll_convention")) and eff and mat and eff < mat:
        generate_schedule(eff, mat, g("payment_frequency") or "ANNUAL", g("day_count") or "ACT/360", Decimal(1),
                          bdc=g("bdc") or "MOD_FOLLOWING", stub_type=g("stub_type") or "SHORT_FRONT",
                          first_period_start=fps, last_period_end=lpe,
                          calendar=leg_calendar({"payment_calendar": g("payment_calendar"), "currency": g("currency")}),
                          accrual_bdc=terms.get("accrual_bdc"), roll_convention=terms.get("roll_convention"))
    return terms

