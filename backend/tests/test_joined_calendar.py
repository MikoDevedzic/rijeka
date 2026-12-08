"""A leg on two financial centres: a pay date must be a business day in each.

30 August 2027 is the August bank holiday in London and an ordinary Monday in New York. A leg that ends on it pays
that day on the New York calendar and the day after on New York and London joined, however the join is spelled."""
from datetime import date
from decimal import Decimal

from pricing.calendars import is_business_day, joint, leg_calendar, parts
from pricing.schedule import generate_schedule

END = date(2027, 8, 30)


def _last_pay(calendar):
    periods = generate_schedule(date(2027, 2, 28), END, "QUARTERLY", "ACT/360", Decimal("1000000"),
                                bdc="MOD_FOLLOWING", payment_lag=0, calendar=calendar)
    assert periods[-1].period_end == END          # the accrual end is the unadjusted date, whatever the calendar
    return periods[-1].payment_date


def test_a_joined_calendar_moves_the_pay_date_off_either_centres_holiday():
    assert is_business_day(END, "NEW_YORK") and not is_business_day(END, "LONDON")
    assert _last_pay("NEW_YORK") == END
    assert _last_pay("LONDON") == date(2027, 8, 31)
    for joined in ("NEW_YORK+LONDON", "LONDON+NEW_YORK", "NEW_YORK + LONDON", "new_york+london", "NEW_YORK+LONDON+TARGET"):
        assert _last_pay(joined) == date(2027, 8, 31), joined


def test_the_centres_a_calendar_names():
    assert parts("NEW_YORK") == ["NEW_YORK"]
    assert parts("NEW_YORK + LONDON") == ["NEW_YORK", "LONDON"]
    assert parts("new york+london") == ["NEW_YORK", "LONDON"]
    assert parts("") == [] and parts(None) == []


def test_a_legs_calendar_is_read_the_same_however_the_join_is_spelled():
    # what the swap pricer and the exposure engine roll a leg's dates on (ir_swap.py, ccr/valuation.py)
    for sent in ("NEW_YORK+LONDON", "NEW_YORK + LONDON", "new york+london"):
        assert leg_calendar({"payment_calendar": sent, "currency": "USD"}) == "NEW_YORK+LONDON", sent
    assert leg_calendar({"payment_calendar": "NEW_YORK", "currency": "EUR"}) == "NEW_YORK"
    assert leg_calendar({"payment_calendar": None, "currency": "EUR"}) == "TARGET"
    assert leg_calendar({"payment_calendar": "NEW_YORK+ATLANTIS", "currency": "EUR"}) == "TARGET"    # a name that is no centre's: the currency's
    assert joint("NEW_YORK + LONDON", "TARGET") == "LONDON+NEW_YORK+TARGET"
    assert joint("TARGET", "NEW_YORK") == joint("NEW_YORK", "TARGET") == "NEW_YORK+TARGET"

