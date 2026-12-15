"""A floating leg's fixing dates are counted on the days its index is published (0.68.1).

SOFR is published on US government securities business days, which are not New York's: that market takes Good Friday,
and the Friday before Juneteenth, Independence Day or Christmas on a Saturday, and Fedwire takes none of them. Until
0.68.1 a fixing date was counted on the leg's calendar. The calendar against QuantLib's SOFR calendar, and the fixing
date from every day to 2061, are tests/reference/test_ref_calendars.py."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

import pricing.calendars as C
from pricing.calendars import holiday_name, index_calendar, is_business_day, leg_calendar, leg_fixing_calendar
from pricing.schedule import generate_schedule
from risk import fixings as F

SOFR_DAYS = "US_GOVT_SECURITIES"
GOOD_FRIDAY_2027 = date(2027, 3, 26)


def test_the_days_sofr_is_not_published():
    for d, name in ((GOOD_FRIDAY_2027, "Good Friday"), (date(2027, 6, 18), "Juneteenth"), (date(2027, 12, 24), "Christmas"),
                    (date(2026, 7, 3), "Independence Day"), (date(2027, 7, 5), "Independence Day"), (date(2027, 10, 11), "Columbus Day")):
        assert not is_business_day(d, SOFR_DAYS) and name in holiday_name(d, SOFR_DAYS), d
    # the two Fridays that market does not take either: before New Year's Day and before Veterans Day on a Saturday
    for d in (date(2027, 12, 31), date(2028, 11, 10)):
        assert is_business_day(d, SOFR_DAYS) and is_business_day(d, "NEW_YORK")
    # and New York is open on the ones it takes
    assert all(is_business_day(d, "NEW_YORK") for d in (GOOD_FRIDAY_2027, date(2027, 6, 18), date(2027, 12, 24)))


def test_it_is_not_a_centre_a_leg_can_pay_on():
    assert SOFR_DAYS not in C.KNOWN and C.label(SOFR_DAYS) == "US government securities"
    assert leg_calendar({"currency": "USD", "payment_calendar": SOFR_DAYS}) == "NEW_YORK"
    assert leg_calendar({"currency": "EUR", "payment_calendar": f"TARGET+{SOFR_DAYS}"}) == "TARGET"


@pytest.mark.parametrize("leg, fixes_on", [
    ({"currency": "USD", "forecast_curve_id": "USD_SOFR"}, SOFR_DAYS),
    ({"currency": "USD", "forecast_curve_id": "usd_sofr", "payment_calendar": "NEW_YORK+LONDON"}, SOFR_DAYS),   # whatever the payments roll on
    ({"currency": "USD"}, SOFR_DAYS),                                             # a dollar leg that names no index fixes on SOFR
    ({"currency": "USD", "forecast_curve_id": "USD_LIBOR_3M"}, "NEW_YORK"),       # another dollar index: the leg's calendar, as before
    ({"currency": "USD", "forecast_curve_id": "USD_LIBOR_3M", "payment_calendar": "NEW_YORK + LONDON"}, "NEW_YORK+LONDON"),
    ({"currency": "EUR", "forecast_curve_id": "EUR_ESTR"}, "TARGET"),
    ({"currency": "EUR", "forecast_curve_id": "EUR_ESTR", "payment_calendar": "TARGET+LONDON"}, "TARGET+LONDON"),
    ({"currency": "EUR", "discount_curve_id": "USD_SOFR"}, "TARGET"),             # the curve it is discounted on is not its index
    ({"currency": "GBP"}, "LONDON"),
])
def test_the_calendar_a_leg_fixes_on(leg, fixes_on):
    assert leg_fixing_calendar(leg) == fixes_on


def test_the_ladder_s_calendar_for_an_index():
    assert index_calendar("USD_SOFR", "USD") == SOFR_DAYS and index_calendar("", "USD") == SOFR_DAYS
    assert index_calendar("EUR_ESTR", "EUR") == "TARGET" and index_calendar("USD_LIBOR_3M", "USD") == "NEW_YORK"
    assert index_calendar("SGD_SORA", "SGD") == "NEW_YORK"                        # a currency with no calendar of its own here


@pytest.mark.parametrize("start, on_sofr_days, on_new_york", [
    (date(2027, 3, 30), date(2027, 3, 25), date(2027, 3, 26)),      # Tuesday after Easter: back over Good Friday to Thursday
    (date(2027, 6, 22), date(2027, 6, 17), date(2027, 6, 18)),      # Tuesday after Juneteenth on a Saturday
    (date(2027, 12, 28), date(2027, 12, 23), date(2027, 12, 24)),   # Tuesday after Christmas on a Saturday
    (date(2028, 1, 4), date(2027, 12, 31), date(2027, 12, 31)),     # after New Year's Day on a Saturday: both keep the Friday
    (date(2027, 2, 17), date(2027, 2, 12), date(2027, 2, 12)),      # an ordinary holiday (Presidents' Day): the same on both
])
def test_a_fixing_date_two_publication_days_before_the_period(start, on_sofr_days, on_new_york):
    end = start + timedelta(days=91)
    def first_fixing(**kw):
        return generate_schedule(start, end, "QUARTERLY", "ACT/360", Decimal(1), is_float=True, calendar="NEW_YORK", **kw)[0].fixing_date
    assert first_fixing(fixing_calendar=SOFR_DAYS) == on_sofr_days
    assert first_fixing() == on_new_york                                          # no index named: the leg's calendar, as before


def _swap_legs(ccy="USD", curve="USD_SOFR", cal=None):
    common = {"effective_date": "2026-12-22", "maturity_date": "2036-12-22", "currency": ccy, "notional": 10_000_000, "bdc": "MOD_FOLLOWING",
              "payment_lag": 2, "discount_curve_id": curve, "forecast_curve_id": curve, "day_count": "ACT/360"}
    if cal:
        common["payment_calendar"] = cal
    return [{**common, "leg_type": "FIXED", "direction": "PAY", "fixed_rate": 0.036, "payment_frequency": "ANNUAL"},
            {**common, "leg_type": "FLOAT", "direction": "RECEIVE", "payment_frequency": "QUARTERLY"}]


def _price(legs, curve_id="USD_SOFR"):
    from pricing.ir_swap import price_swap
    from tests.reference.refmarket import VAL, rijeka_curve
    r = price_swap("t", legs, {curve_id: rijeka_curve()}, VAL)
    assert r.error is None
    return r


def test_a_dollar_swap_never_fixes_on_a_day_with_no_sofr_and_its_value_does_not_move(monkeypatch):
    """Quarterly from 22 December 2026 for ten years. The periods that start on Tuesday 22 June 2027 and 2032 follow a
    Juneteenth on a Saturday: on the leg's calendar, as before, they fixed on Friday the 18th, a day with no SOFR; now on
    Thursday the 17th. No value reads a fixing date: the price is the same to the cent, and no payment date moves."""
    r = _price(_swap_legs())
    fixes = [cf.fixing_date for cf in next(l for l in r.legs if l.leg_type == "FLOAT").cashflows]
    assert len(fixes) == 40 and all(is_business_day(d, SOFR_DAYS) for d in fixes)

    import pricing.ir_swap as S
    monkeypatch.setattr(S, "leg_fixing_calendar", leg_calendar)                  # as it was: the leg's own calendar
    was = _price(_swap_legs())
    before = [cf.fixing_date for cf in next(l for l in was.legs if l.leg_type == "FLOAT").cashflows]
    assert [(a, b) for a, b in zip(before, fixes) if a != b] == [(date(2027, 6, 18), date(2027, 6, 17)), (date(2032, 6, 18), date(2032, 6, 17))]
    assert float(was.npv) == float(r.npv)
    assert [cf.payment_date for l in was.legs for cf in l.cashflows] == [cf.payment_date for l in r.legs for cf in l.cashflows]


def test_a_dollar_leg_on_two_centres_fixes_on_sofr_s_days_alone():
    """Payments on New York and London; SOFR is published on a London holiday. 3 May 2027 is London's early May
    holiday: a period starting Wednesday 5 May fixes on Monday the 3rd, where the join gave Friday 30 April."""
    def fixing(**kw):
        return generate_schedule(date(2027, 5, 5), date(2027, 8, 5), "QUARTERLY", "ACT/360", Decimal(1), is_float=True, calendar="NEW_YORK+LONDON", **kw)[0].fixing_date
    assert not is_business_day(date(2027, 5, 3), "LONDON")
    assert fixing(fixing_calendar=leg_fixing_calendar({"currency": "USD", "forecast_curve_id": "USD_SOFR", "payment_calendar": "NEW_YORK+LONDON"})) == date(2027, 5, 3)
    assert fixing() == date(2027, 4, 30)


def test_another_currency_s_leg_fixes_as_before():
    eur = _swap_legs("EUR", "EUR_ESTR")
    r = _price(eur, "EUR_ESTR")
    fixes = [cf.fixing_date for cf in next(l for l in r.legs if l.leg_type == "FLOAT").cashflows]
    plain = [p.fixing_date for p in generate_schedule(date(2026, 12, 22), date(2036, 12, 22), "QUARTERLY", "ACT/360", Decimal(1), payment_lag=2,
                                                      is_float=True, calendar="TARGET")]
    assert fixes == plain


def test_the_reset_ladder_lists_no_reset_on_a_day_with_no_sofr():
    """A period over Easter 2027: Thursday's fixing counts for four days (to Monday), and Good Friday is not listed.
    On New York's calendar Friday was listed with three days and Thursday with one."""
    cf = {"period_start": "2027-03-22", "period_end": "2027-04-05", "notional": 10_000_000, "dcf": 14 / 360, "df": 1.0, "rate": 0.036}
    priced = [{"leg_type": "FLOAT", "leg_id": "f", "currency": "USD", "direction": "RECEIVE", "cashflows": [cf]}]
    legs = {"f": {"forecast_curve_id": "USD_SOFR", "currency": "USD", "direction": "RECEIVE"}}
    rows = F.trade_resets(priced, legs, "USD_SOFR", date(2027, 3, 22), date(2027, 12, 31))
    days = {r["date"]: r["days"] for r in rows}
    assert GOOD_FRIDAY_2027 not in days and days[date(2027, 3, 25)] == 4 and sum(days.values()) == 14
    as_before = dict(F.fixing_days(date(2027, 3, 22), date(2027, 4, 5), date(2027, 3, 22), date(2027, 12, 31), "NEW_YORK"))
    assert as_before[GOOD_FRIDAY_2027] == 3 and as_before[date(2027, 3, 25)] == 1 and sum(as_before.values()) == 14
    # another index on the same dates keeps its currency's days
    legs["f"]["forecast_curve_id"] = "USD_LIBOR_3M"
    other = F.trade_resets(priced, legs, "USD_LIBOR_3M", date(2027, 3, 22), date(2027, 12, 31))
    assert GOOD_FRIDAY_2027 in {r["date"] for r in other}
    # the days are the same fourteen; the fixing 01 is not quite, since a rate that counts for more days compounds
    # less often: 0.004 % of the period's total here
    new, old = sum(r["fixing01"] for r in rows), sum(r["fixing01"] for r in other)
    assert new != old and abs(new / old - 1) < 1e-4


def test_the_ladder_reads_the_index_as_the_pricer_does():
    """From the leg's own curve, never the trade's: a euro leg that names none, on a trade whose curve is SOFR, resets
    on TARGET's days; a dollar leg that names none fixes on SOFR's, whatever the trade's curve."""
    cf = {"period_start": "2027-03-22", "period_end": "2027-04-05", "notional": 10_000_000, "dcf": 14 / 360, "df": 1.0, "rate": 0.036}
    def listed(ccy, default):
        priced = [{"leg_type": "FLOAT", "leg_id": "f", "currency": ccy, "direction": "RECEIVE", "cashflows": [cf]}]
        return {r["date"] for r in F.trade_resets(priced, {"f": {"currency": ccy}}, default, date(2027, 3, 22), date(2027, 12, 31))}
    assert date(2027, 3, 29) not in listed("EUR", "USD_SOFR") and GOOD_FRIDAY_2027 not in listed("EUR", "USD_SOFR")   # Easter Monday: TARGET
    assert date(2027, 3, 29) in listed("USD", "USD_LIBOR_3M") and GOOD_FRIDAY_2027 not in listed("USD", "USD_LIBOR_3M")


def test_the_preview_s_fixing_dates_are_the_pricer_s():
    """The schedule preview names the leg's index and reads its calendars as the pricer does: a dollar leg on another
    index fixes on its own calendar, and a calendar that is no centre falls to the currency's."""
    import asyncio

    from api.routes.schedules import LegPreviewRequest, SchedulePreviewRequest, preview_schedule

    def first_fixing(**leg):
        req = SchedulePreviewRequest(trade_date="2027-03-24", effective_date="2027-03-30", maturity_date="2028-03-30", currency="USD",
                                     legs=[LegPreviewRequest(leg_type="FLOAT", payment_frequency="QUARTERLY", **leg)])
        out = asyncio.run(preview_schedule(req, user={}))
        return out.legs[0].cashflows[0].fixing_date, out.legs[0].cashflows[0].payment_date
    assert first_fixing()[0] == "2027-03-25" and first_fixing(forecast_curve_id="USD_SOFR")[0] == "2027-03-25"
    assert first_fixing(forecast_curve_id="USD_LIBOR_3M")[0] == "2027-03-26"
    assert first_fixing(calendar="US_GOVT_SECURITIES") == first_fixing(calendar="NEW_YORK")
