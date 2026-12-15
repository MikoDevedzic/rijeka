"""The seven business-day calendars (pricing/calendars.py) against QuantLib's, from 2026 to the end of 2061: as far
as a thirty-year swap dealt in 2030 reaches, which is the span tests/reference/test_ref_schedules.py draws from.

Rijeka's calendars come from the `holidays` package at the financial centre's subdivision (England, Zurich, New South
Wales), from the US federal list less the Fridays taken for a holiday on a Saturday (New York: Fedwire's days, against
QuantLib's FederalReserve calendar), from a published rule (TARGET: ECB closing days; Toronto: the Canadian bank holidays), or from the national
list plus the bank closures the list leaves out (Tokyo: 2 and 3 January, 31 December). QuantLib's are the market
calendars its users price on. For each, every weekday QuantLib closes must be closed here (a missing holiday puts a
settlement on a day the cash cannot move: Emmy found USDCHF spot on Good Friday, 9 Nov 2026), and every weekday
closed here must be closed in QuantLib (an extra one moves a date for no reason). Both counts must be zero."""
from __future__ import annotations

from datetime import date

import QuantLib as ql

from pricing.calendars import holidays_between
from tests.reference.refmarket import Row, assert_rows, pd_, qd

START, END = date(2026, 1, 1), date(2061, 12, 31)
QL_CALENDARS = {
    "NEW_YORK": ql.UnitedStates(ql.UnitedStates.FederalReserve),     # Fedwire; until 0.68.1 Settlement (a Saturday holiday closed the Friday)
    "TARGET": ql.TARGET(),
    "LONDON": ql.UnitedKingdom(ql.UnitedKingdom.Settlement),
    "ZURICH": ql.Switzerland(),
    "SYDNEY": ql.Australia(),
    "TORONTO": ql.Canada(),
    "TOKYO": ql.Japan(),
}


def _ql_weekday_holidays(cal) -> set[date]:
    return {pd_(q) for q in cal.holidayList(qd(START), qd(END), False) if pd_(q).weekday() < 5}


def calendar_rows() -> list[Row]:
    rows = []
    for name, cal in QL_CALENDARS.items():
        theirs, ours = _ql_weekday_holidays(cal), set(holidays_between(name, START, END))
        missing, extra = sorted(theirs - ours), sorted(ours - theirs)
        case = f"{name} {START}..{END} ({len(theirs)} QuantLib weekday holidays)"
        rows.append(Row("calendar", case, "weekday holidays QuantLib has and Rijeka lacks", len(missing), 0, "days", 0,
                        extra={"missing": [d.isoformat() for d in missing]}))
        rows.append(Row("calendar", case, "weekday holidays Rijeka has and QuantLib lacks", len(extra), 0, "days", 0,
                        extra={"extra": [d.isoformat() for d in extra]}))
    return rows


# Centres joined on one leg ('NEW_YORK+LONDON': a business day only where it is one in each), against QuantLib's
# JointCalendar joining holidays. The spaced spelling is the one a person types.
JOINED = ["NEW_YORK+LONDON", "TARGET+LONDON", "NEW_YORK+TOKYO", "NEW_YORK+LONDON+TARGET", "NEW_YORK + LONDON"]


def joined_rows() -> list[Row]:
    rows = []
    for name in JOINED:
        parts = [p.strip() for p in name.split("+")]
        cal = ql.JointCalendar([QL_CALENDARS[p] for p in parts], ql.JoinHolidays)
        theirs, ours = _ql_weekday_holidays(cal), set(holidays_between(name, START, END))
        alone = max(len(set(holidays_between(p, START, END))) for p in parts)
        case = f"{name} {START}..{END} ({len(theirs)} QuantLib weekday holidays, {alone} in its largest centre alone)"
        rows.append(Row("calendar", case, "weekday holidays QuantLib has and Rijeka lacks", len(theirs - ours), 0, "days", 0,
                        extra={"missing": [d.isoformat() for d in sorted(theirs - ours)]}))
        rows.append(Row("calendar", case, "weekday holidays Rijeka has and QuantLib lacks", len(ours - theirs), 0, "days", 0,
                        extra={"extra": [d.isoformat() for d in sorted(ours - theirs)]}))
    return rows


def all_rows() -> list[Row]:
    return calendar_rows() + joined_rows()


def test_calendars_against_quantlib():
    rows = calendar_rows()
    detail = "\n".join(f"{r.case}: {r.metric}: {r.extra}" for r in rows if not r.ok)
    assert all(r.ok for r in rows), detail
    assert_rows(rows)


def test_joined_calendars_against_quantlib():
    rows = joined_rows()
    detail = "\n".join(f"{r.case}: {r.metric}: {r.extra}" for r in rows if not r.ok)
    assert all(r.ok for r in rows), detail
    assert_rows(rows)
    # a joined calendar closes on more days than any of its centres: the join is not the first name alone
    for name in JOINED:
        parts = [p.strip() for p in name.split("+")]
        assert len(holidays_between(name, START, END)) > max(len(holidays_between(p, START, END)) for p in parts), name


def test_the_fridays_sofr_is_not_published_on():
    """A stated limit, counted (0.68.1): a floating period's fixing date is counted on the leg's calendar. Of the 28
    Fridays New York now keeps open, the US government securities market, whose days SOFR is published on, takes 17
    (QuantLib's SOFR calendar), and it takes every Good Friday, which New York does not."""
    from datetime import timedelta

    from pricing.calendars import easter_sunday, is_business_day

    settlement, sofr = ql.UnitedStates(ql.UnitedStates.Settlement), ql.UnitedStates(ql.UnitedStates.SOFR)
    fridays, d = [], date(2026, 1, 1)
    while d <= date(2061, 12, 31):
        if d.weekday() == 4 and settlement.isHoliday(qd(d)) and is_business_day(d, "NEW_YORK"):
            fridays.append(d)
        d += timedelta(days=1)
    assert len(fridays) == 28
    closed = [d for d in fridays if sofr.isHoliday(qd(d))]
    assert len(closed) == 17 and closed[:3] == [date(2026, 7, 3), date(2027, 6, 18), date(2027, 12, 24)]
    good_fridays = [easter_sunday(y) - timedelta(days=2) for y in range(2026, 2062)]
    assert all(is_business_day(g, "NEW_YORK") and sofr.isHoliday(qd(g)) for g in good_fridays)
