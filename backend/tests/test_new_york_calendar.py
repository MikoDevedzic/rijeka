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


# ── what the change is said to do, each claim by a test ─────────────────────────────────────────────────────────────────
FIXED_DATE_HOLIDAYS = ((1, 1), (6, 19), (7, 4), (11, 11), (12, 25))       # the federal holidays that can fall on a Saturday


def _fridays_before_a_saturday_holiday(first=date(2026, 1, 1), last=date(2061, 12, 31)):
    from datetime import timedelta
    out, d = [], first
    while d <= last:
        nxt = d + timedelta(days=1)
        if d.weekday() == 4 and (nxt.month, nxt.day) in FIXED_DATE_HOLIDAYS:
            out.append(d)
        d += timedelta(days=1)
    return out


def test_the_fridays_are_28_to_2061_and_every_one_is_a_business_day():
    """Counted from the holidays' own dates, with neither the engine's list nor QuantLib."""
    fridays = _fridays_before_a_saturday_holiday()
    assert len(fridays) == 28
    assert [d for d in fridays if d > date(2026, 12, 15)][:4] == [date(2027, 6, 18), date(2027, 12, 24), date(2027, 12, 31), date(2028, 11, 10)]
    assert all(is_business_day(d, "NEW_YORK") for d in fridays)


@pytest.fixture
def the_list_as_observed(monkeypatch):
    """Switches New York back to the federal list as observed (the calendar before 0.68.1) and forward again."""
    import pricing.calendars as C

    def switch(old: bool):
        monkeypatch.setattr(C, "_friday_for_a_saturday", (lambda d, n: False) if old else _RULE)
        C._CACHE.clear()
    _RULE = C._friday_for_a_saturday
    yield switch
    monkeypatch.undo()
    C._CACHE.clear()


def test_the_signed_record_holds_the_terms_and_not_the_schedule(the_list_as_observed):
    """A swap whose coupon falls on 31 December 2027: its schedule differs between the two calendars, the bytes that
    are signed do not."""
    from chain.canonical import canonical_bytes, canonical_payload
    from tests.test_chain_confirmation import CP, OWN, _legs, _trade

    eff, mat = date(2026, 12, 31), date(2028, 12, 31)
    trade = _trade(effective_date=eff, maturity_date=mat)
    legs = [{**leg, "effective_date": eff, "maturity_date": mat, "payment_lag": 0} for leg in _legs()]

    def made():
        pay = [p.payment_date for p in generate_schedule(eff, mat, "ANNUAL", "ACT/360", Decimal(1), calendar="NEW_YORK")]
        return pay, canonical_bytes(canonical_payload(trade, legs, OWN, CP))

    the_list_as_observed(True)
    pay_before, bytes_before = made()
    the_list_as_observed(False)
    pay_after, bytes_after = made()
    assert pay_before[0] == date(2027, 12, 30) and pay_after[0] == date(2027, 12, 31)
    assert bytes_before == bytes_after


@pytest.mark.parametrize("rate, low, high", [
    (0.07, -0.10, -0.08),          # 3.4% above the market: the payer's net coupon leaves three days sooner
    (0.01, 0.06, 0.08),            # 2.6% below it: the receiver's side of the same
])
def test_a_payment_moved_three_days_moves_a_swap_away_from_the_market_by_under_a_tenth_of_a_basis_point(the_list_as_observed, rate, low, high):
    """Annual, 24 Dec 2026 to 2031, pay fixed: the coupon ending Friday 24 Dec 2027 was paid on Monday 27th. The value
    moves by the net coupon's discounting over three days, in bp of notional; at the market's rate by 0.003bp."""
    from tests.reference.test_ref_swaps import N, _legs, _rijeka

    def moved(r):
        legs = _legs(date(2026, 12, 24), date(2031, 12, 24), r)
        the_list_as_observed(True)
        was = _rijeka(legs).npv
        the_list_as_observed(False)
        return float(_rijeka(legs).npv - was) / float(N) * 1e4

    assert low < moved(rate) < high
    assert abs(moved(0.035)) < 0.005
