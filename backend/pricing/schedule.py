"""
Rijeka — ISDA Schedule Generator
Generates coupon periods for fixed and floating legs.

BDC supported: FOLLOWING, MOD_FOLLOWING, PRECEDING, MOD_PRECEDING, UNADJUSTED
Frequency: MONTHLY, QUARTERLY, SEMI_ANNUAL, ANNUAL, ZERO_COUPON
Roll: backward from maturity (standard ISDA convention), on the maturity's day of the month unless the leg
      names a roll convention (a day 1 to 30, EOM, IMM: FpML's RollConventionEnum)
Accrual: period dates are unadjusted unless the leg names a convention for them (ISDA: Period End Dates
      "No Adjustment" or adjusted by a business day convention)
"""

import calendar as _calendar
from datetime import date, timedelta
from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional

import re
from dateutil.relativedelta import relativedelta
from pricing.day_count import dcf as calc_dcf
from pricing.calendars import apply_bdc as _cal_apply_bdc, add_business_days as _cal_add_bd


@dataclass
class CouponPeriod:
    period_start:  date
    period_end:    date
    payment_date:  date
    fixing_date:   Optional[date]    # float legs only (2bd before period_start)
    dcf:           Decimal
    notional:      Decimal


# ── Business day helpers ─────────────────────────────────────

def _is_weekend(d: date) -> bool:
    return d.weekday() >= 5   # Saturday=5, Sunday=6


def _next_bd(d: date) -> date:
    while _is_weekend(d):
        d += timedelta(days=1)
    return d


def _prev_bd(d: date) -> date:
    while _is_weekend(d):
        d -= timedelta(days=1)
    return d


def apply_bdc(d: date, bdc: str, calendar: str = "NEW_YORK") -> date:
    """Apply business day convention with holiday-aware calendar."""
    return _cal_apply_bdc(d, bdc, calendar)

def _apply_bdc_legacy(d: date, bdc: str) -> date:
    """Legacy weekend-only fallback."""
    bdc = (bdc or "MOD_FOLLOWING").upper().replace(" ", "_")
    if bdc == "UNADJUSTED":
        return d
    if bdc == "FOLLOWING":
        return _next_bd(d)
    if bdc == "MOD_FOLLOWING":
        adj = _next_bd(d)
        return _prev_bd(d) if adj.month != d.month else adj
    if bdc == "PRECEDING":
        return _prev_bd(d)
    if bdc == "MOD_PRECEDING":
        adj = _prev_bd(d)
        return _next_bd(d) if adj.month != d.month else adj
    return _next_bd(d)  # default


# ── Frequency → relativedelta ─────────────────────────────────

_FREQ = {
    "MONTHLY":     relativedelta(months=1),
    "QUARTERLY":   relativedelta(months=3),
    "SEMI_ANNUAL": relativedelta(months=6),
    "SEMIANNUAL":  relativedelta(months=6),
    "ANNUAL":      relativedelta(years=1),
    "YEARLY":      relativedelta(years=1),
}


# ── Roll convention and accrual convention ────────────────────
#
# The roll convention says on which day of the month the regular period dates fall (FpML RollConventionEnum:
# a day 1 to 30, EOM the last day of the month, IMM the third Wednesday). Without one the dates fall on the
# anchor's own day: the maturity's for a front stub, the effective date's for a back stub. The convention
# changes the day and not the months: the regular dates stay in the anchor's month and every whole period from
# it. An effective or maturity date that is not itself a roll date leaves an odd period at that end.
#
# The accrual convention says whether the period dates themselves are moved to business days (ISDA: a
# Calculation Period's end date "adjusted" by a business day convention, or "No Adjustment"). UNADJUSTED, the
# default and what every leg booked before 0.68.0 has, accrues to the calendar dates and moves only the payment.

BDCS = ("UNADJUSTED", "FOLLOWING", "MOD_FOLLOWING", "PRECEDING", "MOD_PRECEDING")
ZERO_COUPON_FREQS = ("ZERO", "ZERO_COUPON", "ZEROCOUPON", "BULLET")


class ScheduleError(ValueError):
    """Terms that make no schedule: a roll convention with explicit stub dates, or an accrual convention that
    leaves no period between the two dates. The routes answer it as 422, not as a fault."""

STUBS = ("SHORT_FRONT", "LONG_FRONT", "SHORT_BACK", "LONG_BACK")


def normalise_roll(conv) -> Optional[str]:
    """None (no convention), 'EOM', 'IMM' or a day '1'..'30'. 31 is the end of the month. Anything else is refused."""
    if conv is None:
        return None
    c = str(conv).strip().upper()
    if c in ("", "NONE"):
        return None
    if c in ("EOM", "IMM"):
        return c
    if c.isdigit() and 1 <= int(c) <= 31:
        return "EOM" if int(c) == 31 else str(int(c))
    raise ValueError(f"Unknown roll_convention: {conv!r} (a day 1 to 30, EOM or IMM)")


def normalise_accrual_bdc(bdc) -> str:
    b = str(bdc or "UNADJUSTED").strip().upper().replace(" ", "_").replace("-", "_")
    b = {"NONE": "UNADJUSTED", "MODIFIED_FOLLOWING": "MOD_FOLLOWING", "MODIFIED_PRECEDING": "MOD_PRECEDING"}.get(b, b)
    if b not in BDCS:
        raise ValueError(f"Unknown accrual_bdc: {bdc!r}")
    return b


def roll_date(year: int, month: int, conv: str) -> date:
    """The roll date of a month under a convention (as normalise_roll returns it)."""
    last = _calendar.monthrange(year, month)[1]
    if conv == "EOM":
        return date(year, month, last)
    if conv == "IMM":                                   # the third Wednesday
        first = date(year, month, 1)
        return first + timedelta(days=(2 - first.weekday()) % 7 + 14)
    return date(year, month, min(int(conv), last))      # the 29th and 30th in a short February: its last day


def schedule_terms(leg: dict) -> dict:
    """A leg's accrual and roll conventions as generate_schedule takes them. The ticket's request states them on
    the leg; a booked leg holds them in its `terms` (trade_legs has no column for them). Absent: as before 0.68.0."""
    t = leg.get("terms") if isinstance(leg.get("terms"), dict) else {}
    return {"accrual_bdc": normalise_accrual_bdc(leg.get("accrual_bdc") or t.get("accrual_bdc")),
            "roll_convention": normalise_roll(leg.get("roll_convention") or t.get("roll_convention"))}


def _months(delta: relativedelta) -> int:
    return (delta.years or 0) * 12 + (delta.months or 0)


def _rolled_end_dates(effective_date: date, maturity_date: date, months: int, roll: str, stub: str, start0: date) -> List[date]:
    """Unadjusted period end dates under a roll convention: the roll dates of the anchor's month and of every whole
    period from it that lie strictly between the two dates, then the maturity."""
    def at(d0: date, k: int) -> date:
        idx = d0.year * 12 + (d0.month - 1) + k * months
        return roll_date(idx // 12, idx % 12 + 1, roll)
    inner: List[date] = []
    if stub in ("SHORT_FRONT", "LONG_FRONT"):
        k = 0
        while True:
            d = at(maturity_date, -k)
            if d <= effective_date:
                break
            if d < maturity_date:
                inner.append(d)
            k += 1
        inner.sort()
        # the first period is regular when it starts on the roll date one period before its end
        if stub == "LONG_FRONT" and inner and start0 != at(inner[0], -1):
            inner = inner[1:]
    else:
        k = 0
        while True:
            d = at(effective_date, k)
            if d >= maturity_date:
                break
            if d > effective_date:
                inner.append(d)
            k += 1
        if stub == "LONG_BACK" and inner and maturity_date != at(inner[-1], 1):
            inner = inner[:-1]
    return inner + [maturity_date]


# ── Main schedule generator ───────────────────────────────────

def generate_schedule(
    effective_date:     date,
    maturity_date:      date,
    frequency:          str,
    day_count:          str,
    notional:           Decimal,
    bdc:                str           = "MOD_FOLLOWING",
    payment_lag:        int           = 0,
    stub_type:          str           = "SHORT_FRONT",
    first_period_start: Optional[date] = None,
    last_period_end:    Optional[date] = None,
    is_float:           bool          = False,
    calendar:           Optional[str] = None,
    accrual_bdc:        Optional[str] = None,
    roll_convention:    Optional[str] = None,
    fixing_calendar:    Optional[str] = None,
) -> List[CouponPeriod]:
    """
    Generate a list of CouponPeriod objects for a leg.

    Convention:
      - Roll backward from maturity_date, on its day of the month or on the roll convention's.
      - period dates are unadjusted unless accrual_bdc names a convention; then every period date (the
        effective and the maturity date with them, as QuantLib's Schedule does) is moved to a business day
        of the leg's calendar and the accrual is counted between the moved dates.
      - payment_date applies BDC + lag to the unadjusted period end.
      - fixing_date for float legs = 2 business days before period_start, counted on fixing_calendar: the days
        the index is published (pricing.calendars.leg_fixing_calendar; SOFR's are not New York's). Left out,
        the leg's calendar.
    """
    freq_upper = (frequency or "QUARTERLY").upper().replace("-", "_").replace(" ", "_")
    # Business days for the payment adjustment, the payment lag and the fixing date. Until 2026-11 the
    # adjustment always used New York and the lag and fixing date counted weekdays only, so a lag across
    # Thanksgiving, or a EUR leg on a TARGET holiday, paid on a holiday. Callers pass the leg's calendar.
    cal = calendar or "NEW_YORK"
    fix_cal = fixing_calendar or cal
    accr = normalise_accrual_bdc(accrual_bdc)
    roll = normalise_roll(roll_convention)
    adj = (lambda d: d) if accr == "UNADJUSTED" else (lambda d: apply_bdc(d, accr, cal))

    # Zero coupon — single period
    # (a roll convention names the day regular period dates fall on: a single period has none, so it is not read
    # here, and a stored zero-coupon leg never holds one: api/routes/_leg_defaults.clean_schedule_terms)
    if freq_upper in ZERO_COUPON_FREQS:
        start = first_period_start or effective_date
        end   = last_period_end or maturity_date
        pay   = _add_lag(apply_bdc(end, bdc, cal), payment_lag, cal)
        if accr != "UNADJUSTED" and adj(start) >= adj(end) and start < end:
            raise ScheduleError(_NO_PERIOD)
        start, end = adj(start), adj(end)
        fix   = _fixing_date(start, fix_cal) if is_float else None
        return [CouponPeriod(
            period_start=start,
            period_end=end,
            payment_date=pay,
            fixing_date=fix,
            dcf=calc_dcf(day_count, start, end),
            notional=notional,
        )]

    delta = _FREQ.get(freq_upper)
    if delta is None:                       # tenor spellings from the ticket: 1M, 3M, 6M, 12M, 1Y
        m = re.fullmatch(r"(\d+)([MY])", freq_upper)
        if m:
            n, unit = int(m.group(1)), m.group(2)
            delta = relativedelta(months=n) if unit == "M" else relativedelta(years=n)
    if delta is None:
        raise ValueError(f"Unknown payment_frequency: {frequency!r}")

    # Unadjusted period dates, each counted from the roll anchor (anchor ± k periods). Stepping
    # from the previous date instead carries a short month into every later period: 31 Aug rolled
    # back quarterly gave 31 May, 28 Feb, 28 Nov, 28 Aug ... where ISDA and QuantLib give 30 Nov
    # and 31 Aug. No end-of-month rule is applied (QuantLib's endOfMonth = false).
    #   SHORT_FRONT  roll backward from maturity; an odd first period is short (default)
    #   LONG_FRONT   as SHORT_FRONT, the odd first period merged into the next one
    #   SHORT_BACK   roll forward from the effective date; an odd last period is short
    #   LONG_BACK    as SHORT_BACK, the odd last period merged into the previous one
    # first_period_start / last_period_end, when given, fix the stub explicitly as before.
    stub = (stub_type or "SHORT_FRONT").upper().replace("-", "_").replace(" ", "_")
    if stub not in ("SHORT_FRONT", "LONG_FRONT", "SHORT_BACK", "LONG_BACK"):
        raise ValueError(f"Unknown stub_type: {stub_type!r}")
    start0 = first_period_start or effective_date
    if roll:
        if first_period_start or last_period_end:
            raise ScheduleError("a roll convention and explicit stub dates are not combined: state one or the other")
        end_dates = _rolled_end_dates(effective_date, maturity_date, _months(delta), roll, stub, start0)
    elif stub in ("SHORT_FRONT", "LONG_FRONT") or last_period_end:
        anchor = last_period_end if (last_period_end and last_period_end < maturity_date) else maturity_date
        end_dates = [maturity_date] if anchor != maturity_date else []
        end_dates.append(anchor)
        k = 1
        while True:
            prev = anchor - delta * k
            if prev <= effective_date:
                break
            end_dates.append(prev)
            k += 1
        end_dates.sort()
        # The first period is regular when the anchor less a whole number of periods is its start. Until 0.68.0 this
        # stepped one period back from the first regular date, which a short month had clipped: 31 Jan 2028 to
        # 31 Jan 2030 quarterly has 30 Apr first, a period back from that is 30 Jan, and a schedule with no odd
        # period lost its first date under LONG_FRONT (a first period of six months). QuantLib's isRegular agrees.
        odd_first = len(end_dates) >= 2 and prev != start0
        if stub == "LONG_FRONT" and odd_first and not first_period_start:
            end_dates = end_dates[1:]
    else:
        end_dates = []
        k = 1
        while True:
            nxt = effective_date + delta * k
            if nxt >= maturity_date:
                break
            end_dates.append(nxt)
            k += 1
        odd_last = bool(end_dates) and nxt != maturity_date      # counted from the anchor, as odd_first is
        if stub == "LONG_BACK" and odd_last:
            end_dates = end_dates[:-1]
        end_dates.append(maturity_date)

    # Pair into periods
    starts = [first_period_start or effective_date] + end_dates[:-1]
    ends   = end_dates

    periods = []
    for s, e in zip(starts, ends):
        if s >= e:
            continue
        pay = _add_lag(apply_bdc(e, bdc, cal), payment_lag, cal)
        s, e = adj(s), adj(e)
        if s >= e:                          # an odd period of a day or two that the adjustment closes
            continue
        fix = _fixing_date(s, fix_cal) if is_float else None
        periods.append(CouponPeriod(
            period_start=s,
            period_end=e,
            payment_date=pay,
            fixing_date=fix,
            dcf=calc_dcf(day_count, s, e),
            notional=notional,
        ))

    # the adjustment closed every period (two dates a weekend apart): the leg would be valued at nothing, in silence
    if not periods and accr != "UNADJUSTED" and start0 < (last_period_end or maturity_date):
        raise ScheduleError(_NO_PERIOD)
    return periods


_NO_PERIOD = "the accrual convention leaves no period between the effective date and the maturity: both fall on one business day"


def _add_lag(d: date, lag: int, calendar: str = "NEW_YORK") -> date:
    """`lag` business days of the calendar after (before, if negative) d."""
    if lag == 0:
        return d
    return _cal_add_bd(d, lag, calendar)


def _fixing_date(period_start: date, calendar: str = "NEW_YORK") -> date:
    """2 business days before period_start on the calendar the index is published on (else the leg's)."""
    return _cal_add_bd(period_start, -2, calendar)
