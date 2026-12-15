"""New York's business days are Fedwire's (0.68.1): the Federal Reserve's holiday schedule (the Board's K.8 release).

The schedule says the Reserve Banks are open on the Friday before a holiday that falls on a Saturday, and closed on
the Monday after one that falls on a Sunday. It names the Fridays that stay open (3 July 2026, 18 June 2027, 24 and 31 December 2027, 10 November 2028) and the Mondays that close
(5 July 2027, 12 November 2029). Until 0.68.1 the federal list was read as observed and those Fridays were closed.
The whole list against QuantLib's FederalReserve calendar to 2061 is tests/reference/test_ref_calendars.py."""
from datetime import date
from decimal import Decimal

import pytest

from pricing.calendars import apply_bdc, holiday_name, holidays_between, is_business_day, why_closed
from pricing.schedule import generate_schedule

OPEN_FRIDAYS = [date(2026, 7, 3), date(2027, 6, 18), date(2027, 12, 24), date(2027, 12, 31), date(2028, 11, 10)]
CLOSED_MONDAYS = [(date(2027, 7, 5), "Independence Day"), (date(2029, 11, 12), "Veterans Day")]


@pytest.mark.parametrize("friday", OPEN_FRIDAYS)
def test_the_friday_before_a_saturday_holiday_is_a_business_day(friday):
    assert friday.weekday() == 4
    assert is_business_day(friday, "NEW_YORK") and why_closed(friday, "NEW_YORK") is None and holiday_name(friday, "NEW_YORK") is None
    for bdc in ("FOLLOWING", "MOD_FOLLOWING", "PRECEDING", "MOD_PRECEDING"):
        assert apply_bdc(friday, bdc, "NEW_YORK") == friday
    assert is_business_day(friday, "NEW_YORK+TARGET") == is_business_day(friday, "TARGET")     # a join is closed only where a centre is


@pytest.mark.parametrize("monday, name", CLOSED_MONDAYS)
def test_the_monday_after_a_sunday_holiday_is_closed(monday, name):
    assert monday.weekday() == 0 and not is_business_day(monday, "NEW_YORK")
    assert name in why_closed(monday, "NEW_YORK")


def test_the_federal_holidays_on_their_own_weekdays_are_closed_as_before():
    for d in (date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 5, 31), date(2027, 9, 6), date(2027, 10, 11),
              date(2027, 11, 11), date(2027, 11, 25), date(2028, 6, 19), date(2028, 7, 4), date(2028, 12, 25)):
        assert not is_business_day(d, "NEW_YORK"), d
    # eleven a year, less the one or two that fall on a Saturday: 2027 has Juneteenth, Christmas and the next New Year's Day there
    assert len(holidays_between("NEW_YORK", date(2027, 1, 1), date(2027, 12, 31))) == 9
    assert len(holidays_between("NEW_YORK", date(2029, 1, 1), date(2029, 12, 31))) == 11


def test_a_coupon_due_on_such_a_friday_is_paid_on_it():
    # annual from 31 Dec 2026: the first coupon ends Friday 31 Dec 2027 (New Year's Day 2028 is a Saturday); it was paid on Thursday 30th
    p = generate_schedule(date(2026, 12, 31), date(2028, 12, 31), "ANNUAL", "ACT/360", Decimal(1), calendar="NEW_YORK")[0]
    assert (p.period_end, p.payment_date) == (date(2027, 12, 31), date(2027, 12, 31))
    # quarterly from 18 Dec 2026: the second ends Friday 18 Jun 2027 (Juneteenth a Saturday); it was paid on Monday 21st
    q = generate_schedule(date(2026, 12, 18), date(2027, 12, 18), "QUARTERLY", "ACT/360", Decimal(1), calendar="NEW_YORK")[1]
    assert (q.period_end, q.payment_date) == (date(2027, 6, 18), date(2027, 6, 18))
