"""Ten thousand generated schedules, every date against QuantLib (0.68.0).

The fourteen schedules in test_ref_swaps.py are chosen by hand, and in three of them QuantLib is told where an odd
period ends. Here the terms are drawn at random from a fixed seed: an effective date on any day of 2026 to 2030, a
maturity a whole number of years on or any number of days on (one day to thirty years), a period of one, three, six
or twelve months, no roll convention or a day of the month (1 to 31) or the month's end or IMM, each of the four stubs, each of
the five accrual conventions, three payment conventions, a payment lag of nought or two days, and one of ten
calendars (the seven centres and three joined). Each period's accrual start, accrual end and payment date, and a
floating period's fixing date, must be the date QuantLib gives.

What QuantLib decides and what this file decides:

  * No roll convention: QuantLib's Schedule between the leg's own two dates (Backward for a front stub, Forward for
    a back stub) makes every date and says whether the end period is regular (isRegular); a long stub joins an
    irregular end period to its neighbour, which is this file's one step.
  * A roll convention: QuantLib is told no date of the leg. It makes the roll dates of a span wider than the leg,
    seeded in a month a whole number of periods from the anchor's (the maturity's for a front stub, the effective
    date's for a back stub): a day of the month by its Backward rule from that day, the month's end by its
    end-of-month rule, IMM by its ThirdWednesdayInclusive rule. This file keeps the roll dates strictly between the
    leg's two dates, and for a long stub drops the one beside an end that is not itself a roll date.
  * Every adjustment (accrual, payment, lag, fixing) is QuantLib's Calendar.adjust or Calendar.advance on QuantLib's
    own holiday list (tests/reference/test_ref_calendars.py compares the lists).
  * A period that the adjustment closes (two dates on one business day) is left out, here as in the engine. So that
    this is not only this file's reading, the schedules QuantLib can make whole in one call (no roll convention, a
    short stub) are also compared with that one call, adjustment and closed periods included.

Not drawn, and so not shown here: explicit stub dates (first_period_start, last_period_end; in test_ref_swaps.py
QuantLib is given them), a zero-coupon leg's single period (tests/test_schedule_conventions.py), periods other than
the four, a payment lag other than nought or two, an effective date after 2030. The fixing date is the engine's own
rule, two business days before the period's start, counted by QuantLib. A period that the adjustment closes on a leg
with a roll convention or a long stub is left out by this file's rule alone: the one-call comparison covers that
rule only for a leg with neither.

New York is QuantLib's UnitedStates(FederalReserve), Fedwire's days, as Rijeka's calendar is since 0.68.1: the Friday
before a holiday on a Saturday is a business day (28 of them from 2026 to 2061; before, both sides of this comparison
closed it, on QuantLib's Settlement calendar)."""
from __future__ import annotations

import random
from collections import OrderedDict
from datetime import date, timedelta
from decimal import Decimal

import QuantLib as ql

from pricing.schedule import ScheduleError, generate_schedule
from tests.reference.refmarket import Row, assert_rows, pd_, qd
from tests.reference.test_ref_calendars import QL_CALENDARS

SEED, COUNT = 68, 10_000
JOINED = ("NEW_YORK+LONDON", "TARGET+LONDON", "NEW_YORK+LONDON+TARGET")
CAL = dict(QL_CALENDARS)
for _name in JOINED:
    CAL[_name] = ql.JointCalendar([QL_CALENDARS[p] for p in _name.split("+")], ql.JoinHolidays)
CONV = {"UNADJUSTED": ql.Unadjusted, "MOD_FOLLOWING": ql.ModifiedFollowing, "FOLLOWING": ql.Following,
        "PRECEDING": ql.Preceding, "MOD_PRECEDING": ql.ModifiedPreceding}
NULL, U = ql.NullCalendar(), ql.Unadjusted
STUB_WORDS = {"SHORT_FRONT": "short first period", "LONG_FRONT": "long first period", "SHORT_BACK": "short last period",
              "LONG_BACK": "long last period"}


def _rule(stub: str):
    return ql.DateGeneration.Backward if stub.endswith("FRONT") else ql.DateGeneration.Forward


def ql_unadjusted(eff: date, mat: date, months: int, roll, stub: str) -> list[date]:
    """The leg's unadjusted period dates, every regular one QuantLib's (the module's docstring says how)."""
    tenor = ql.Period(months, ql.Months)
    if roll is None:
        s = ql.Schedule(qd(eff), qd(mat), tenor, NULL, U, U, _rule(stub), False)
        d = [pd_(x) for x in s]
        if len(d) > 2 and stub == "LONG_FRONT" and not s.isRegular(1):
            d = d[:1] + d[2:]
        if len(d) > 2 and stub == "LONG_BACK" and not s.isRegular(len(d) - 1):
            d = d[:-2] + d[-1:]
        return d
    anchor = mat if stub.endswith("FRONT") else eff
    first = ql.Date(1, anchor.month, anchor.year)
    before = (anchor.year - eff.year + 2) * 12 // months + 2
    after = (mat.year - anchor.year + 2) * 12 // months + 2
    lo = NULL.advance(first, ql.Period(-before * months, ql.Months), U)
    seed = None
    for more in range(13):                           # a month of the leg, past the maturity, that has the roll day
        month = NULL.advance(first, ql.Period((after + more) * months, ql.Months), U)
        if roll in ("EOM", "IMM") or int(roll) <= ql.Date.endOfMonth(month).dayOfMonth():
            seed = month
            break
    if roll == "IMM":
        s = ql.Schedule(lo, seed, tenor, NULL, U, U, ql.DateGeneration.ThirdWednesdayInclusive, False)
    elif roll == "EOM" or seed is None:              # no month of the leg has the day (a yearly leg in February, the 30th):
        end = ql.Date.endOfMonth(seed or NULL.advance(first, ql.Period(after * months, ql.Months), U))   # its last day
        s = ql.Schedule(lo, end, tenor, NULL, U, U, ql.DateGeneration.Backward, True)
    else:
        s = ql.Schedule(lo, ql.Date(int(roll), seed.month(), seed.year()), tenor, NULL, U, U, ql.DateGeneration.Backward, False)
    grid = [pd_(x) for x in s][1:]                   # the first is the span's arbitrary start
    assert grid[0] < eff and grid[-1] > mat
    inner = [g for g in grid if eff < g < mat]
    if stub == "LONG_FRONT" and inner and eff not in grid:
        inner = inner[1:]
    if stub == "LONG_BACK" and inner and mat not in grid:
        inner = inner[:-1]
    return [eff] + inner + [mat]


def ql_periods(unadjusted: list[date], c: dict) -> list[tuple]:
    cal, out = CAL[c["calendar"]], []
    for s, e in zip(unadjusted[:-1], unadjusted[1:]):
        a, b = pd_(cal.adjust(qd(s), CONV[c["accrual"]])), pd_(cal.adjust(qd(e), CONV[c["accrual"]]))
        if a >= b:
            continue
        pay = cal.adjust(qd(e), CONV[c["payment"]])
        if c["lag"]:
            pay = cal.advance(pay, c["lag"], ql.Days)
        out.append((a, b, pd_(pay), pd_(cal.advance(qd(a), -2, ql.Days)) if c["is_float"] else None))
    return out


def ql_one_call(c: dict) -> list[tuple]:
    """Accrual periods from one QuantLib Schedule on the leg's calendar and convention: no step of this file's."""
    conv = CONV[c["accrual"]]
    try:
        d = [pd_(x) for x in ql.Schedule(qd(c["eff"]), qd(c["mat"]), ql.Period(c["months"], ql.Months), CAL[c["calendar"]], conv, conv,
                                         _rule(c["stub"]), False)]
    except RuntimeError as exc:                      # both dates on one business day: QuantLib makes no schedule of them
        assert "degenerate" in str(exc), exc         # either, and the engine refuses them (ScheduleError)
        return []
    return list(zip(d[:-1], d[1:]))


def cases() -> list[dict]:
    rng, out = random.Random(SEED), []
    for _ in range(COUNT):
        eff = date(2026, 1, 1) + timedelta(days=rng.randrange(0, 5 * 365))
        months = rng.choice([1, 3, 3, 6, 6, 12])
        length = rng.random()
        if length < 0.5:
            years = rng.choice([1, 2, 3, 5, 7, 10, 15, 20, 30])
            mat = date(eff.year + years, eff.month, 28 if (eff.month, eff.day) == (2, 29) else eff.day)
        elif length < 0.56:                          # a day to six weeks: where an adjustment can close a period, or all
            mat = eff + timedelta(days=rng.randrange(1, 46))
        else:
            mat = eff + timedelta(days=rng.randrange(46, 11000))
        stub = rng.choice(list(STUB_WORDS))
        r = rng.random()
        if r < 0.25:
            roll, family = None, "no roll convention"
        elif r < 0.70:
            # two in nine on the anchor's own day, so that schedules with no odd period at all are among them
            day = (mat if stub.endswith("FRONT") else eff).day if r > 0.60 else rng.randrange(1, 32)
            roll, family = str(day), "roll on a day of the month"
        elif r < 0.85:
            roll, family = "EOM", "roll at the month's end"
        else:
            roll, family = "IMM", "roll on IMM dates"
        out.append(dict(eff=eff, mat=mat, months=months, roll=roll, family=family, stub=stub, accrual=rng.choice(list(CONV)),
                        payment=rng.choice(["MOD_FOLLOWING", "MOD_FOLLOWING", "FOLLOWING", "PRECEDING"]), calendar=rng.choice(list(CAL)),
                        lag=rng.choice([0, 0, 2]), is_float=rng.random() < 0.5))
    return out


def _ours(c: dict):
    try:
        return [(p.period_start, p.period_end, p.payment_date, p.fixing_date) for p in generate_schedule(
            c["eff"], c["mat"], f"{c['months']}M", "ACT/360", Decimal(1), bdc=c["payment"], payment_lag=c["lag"], stub_type=c["stub"],
            is_float=c["is_float"], calendar=c["calendar"], accrual_bdc=c["accrual"], roll_convention=c["roll"])]
    except ScheduleError:                            # the adjustment closed every period: QuantLib must have none either
        return []


def schedule_rows() -> list[Row]:
    groups: OrderedDict[tuple, dict] = OrderedDict()
    one_call = {"n": 0, "differ": 0, "first": []}
    for c in cases():
        g = groups.setdefault((c["family"], c["stub"]), {"n": 0, "dates": 0, "differ": 0, "first": []})
        theirs, mine = ql_periods(ql_unadjusted(c["eff"], c["mat"], c["months"], c["roll"], c["stub"]), c), _ours(c)
        g["n"] += 1
        g["dates"] += sum(4 if p[3] else 3 for p in theirs)
        if mine != theirs:
            g["differ"] += 1
            g["first"] = g["first"] or [str(c), str(next((m, t) for m, t in zip(mine + [None], theirs + [None]) if m != t))]
        if c["roll"] is None and c["stub"].startswith("SHORT"):
            one_call["n"] += 1
            if [p[:2] for p in mine] != ql_one_call(c):
                one_call["differ"] += 1
                one_call["first"] = one_call["first"] or [str(c)]
    total = sum(g["n"] for g in groups.values())
    rows = [Row("IRS", f"{family}, {STUB_WORDS[stub]}: {g['n']} schedules, {g['dates']} dates",
                f"schedules of {total:,} generated with a date that differs from QuantLib's", g["differ"], 0, "schedules", 0,
                extra={"first": g["first"]})
            for (family, stub), g in sorted(groups.items())]
    rows.append(Row("IRS", f"no roll convention, a short stub: {one_call['n']} schedules",
                    "generated schedules whose accrual periods differ from one call of QuantLib's Schedule", one_call["differ"], 0,
                    "schedules", 0, extra={"first": one_call["first"]}))
    return rows


def all_rows() -> list[Row]:
    return schedule_rows()


def test_generated_schedules_against_quantlib():
    rows = schedule_rows()
    detail = "\n".join(f"{r.case}: {r.extra}" for r in rows if not r.ok)
    assert all(r.ok for r in rows), detail
    assert_rows(rows)
    assert len(rows) == 17                           # every roll family with every stub, and the one-call row
