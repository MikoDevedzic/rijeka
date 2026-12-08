"""A leg's accrual convention and roll convention (0.68.0): pricing/schedule.py, the terms a booked leg holds, and
the signed record. The dates and the prices against QuantLib are in tests/reference/test_ref_swaps.py."""
from datetime import date
from decimal import Decimal

import pytest

from api.routes._leg_defaults import checked_schedule_terms, clean_schedule_terms
from chain.canonical import canonical_payload, trade_hash
from pricing.schedule import ScheduleError, generate_schedule, normalise_accrual_bdc, normalise_roll, roll_date, schedule_terms
from tests.test_chain_confirmation import CP, OWN, _legs, _trade

ONE = Decimal("1")


def _periods(**kw):
    return [(p.period_start, p.period_end, p.payment_date) for p in generate_schedule(day_count="ACT/360", notional=ONE, **kw)]


def test_a_leg_that_states_neither_is_scheduled_as_before():
    base = dict(effective_date=date(2027, 8, 31), maturity_date=date(2032, 8, 31), frequency="QUARTERLY")
    assert _periods(**base) == _periods(**base, accrual_bdc="UNADJUSTED", roll_convention=None)
    assert _periods(**base) == _periods(**base, accrual_bdc="", roll_convention="NONE")
    # 31 May 2032 is a Monday holiday in New York: the period still ends on it, and only the payment moves
    assert (date(2032, 2, 29), date(2032, 5, 31), date(2032, 5, 28)) in _periods(**base)


def test_adjusted_accruals_move_the_period_dates_and_leave_the_payment_where_it_was():
    base = dict(effective_date=date(2027, 8, 31), maturity_date=date(2032, 8, 31), frequency="QUARTERLY")
    plain, adjusted = _periods(**base), _periods(**base, accrual_bdc="MOD_FOLLOWING")
    assert [p[2] for p in plain] == [p[2] for p in adjusted]                 # the payments are the same dates
    assert (date(2032, 2, 27), date(2032, 5, 28), date(2032, 5, 28)) in adjusted   # 29 Feb 2032 a Sunday, 31 May a holiday
    for (s, e, _), (s2, _e2, _) in zip(adjusted, adjusted[1:]):
        assert e == s2 and s < e                                             # the periods still meet, and none is empty
    assert all(d.weekday() < 5 for p in adjusted for d in p[:2])


def test_the_accrual_is_counted_between_the_moved_dates():
    kw = dict(effective_date=date(2026, 11, 3), maturity_date=date(2031, 11, 3), frequency="ANNUAL", day_count="ACT/360", notional=ONE)
    plain = generate_schedule(**kw)
    adjusted = generate_schedule(**kw, accrual_bdc="MOD_FOLLOWING")
    # 3 Nov 2029 is a Saturday: the third period ends Monday 5 Nov, two days longer, and the fourth starts there
    assert float(plain[2].dcf) == pytest.approx(365 / 360) and float(adjusted[2].dcf) == pytest.approx(367 / 360)
    assert adjusted[3].period_start == date(2029, 11, 5)


@pytest.mark.parametrize("given, want", [("15", "15"), (15, "15"), (" eom ", "EOM"), ("31", "EOM"), ("imm", "IMM"), ("", None),
                                          ("NONE", None), (None, None), ("1", "1"), ("30", "30")])
def test_a_roll_convention_is_read_in_one_spelling(given, want):
    assert normalise_roll(given) == want


@pytest.mark.parametrize("bad", ["0", "32", "-1", "FRN", "15th", "1.5"])
def test_an_unknown_roll_convention_is_refused(bad):
    with pytest.raises(ValueError):
        normalise_roll(bad)


def test_an_unknown_accrual_convention_is_refused():
    assert normalise_accrual_bdc(None) == "UNADJUSTED" and normalise_accrual_bdc("modified following") == "MOD_FOLLOWING"
    with pytest.raises(ValueError):
        normalise_accrual_bdc("NEAREST")


def test_roll_dates():
    assert roll_date(2027, 2, "30") == date(2027, 2, 28) and roll_date(2028, 2, "30") == date(2028, 2, 29)
    assert roll_date(2027, 2, "EOM") == date(2027, 2, 28) and roll_date(2027, 5, "EOM") == date(2027, 5, 31)
    assert roll_date(2026, 12, "IMM") == date(2026, 12, 16) and roll_date(2027, 3, "IMM") == date(2027, 3, 17)
    assert roll_date(2027, 9, "IMM").weekday() == 2 and 15 <= roll_date(2027, 9, "IMM").day <= 21


def test_a_roll_day_leaves_an_odd_period_at_each_end_the_dates_are_not_on():
    p = _periods(effective_date=date(2026, 12, 10), maturity_date=date(2031, 12, 10), frequency="QUARTERLY", roll_convention="15")
    assert p[0][:2] == (date(2026, 12, 10), date(2026, 12, 15)) and p[-1][:2] == (date(2031, 9, 15), date(2031, 12, 10))
    assert all(e.day == 15 for _s, e, _ in p[:-1])
    long = _periods(effective_date=date(2026, 12, 10), maturity_date=date(2031, 12, 15), frequency="QUARTERLY", roll_convention="15",
                    stub_type="LONG_FRONT")
    assert long[0][:2] == (date(2026, 12, 10), date(2027, 3, 15)) and long[-1][:2] == (date(2031, 9, 15), date(2031, 12, 15))


def _ends(**kw):
    return [e.isoformat() for _s, e, _p in _periods(**kw)]


def test_the_odd_periods_are_where_a_hand_puts_them():
    """Dates written out by hand from the rule (the roll dates of the anchor's month and of each whole period from
    it, strictly between the two dates; a long stub joins the odd period at its own end to its neighbour). QuantLib's
    Schedule is given an odd period's boundary as an input (tests/reference), so this is the check of the boundary."""
    back = dict(effective_date=date(2027, 1, 11), maturity_date=date(2028, 1, 20), frequency="QUARTERLY", roll_convention="15")
    assert _ends(**back, stub_type="SHORT_BACK") == ["2027-01-15", "2027-04-15", "2027-07-15", "2027-10-15", "2028-01-15", "2028-01-20"]
    assert _ends(**back, stub_type="LONG_BACK") == ["2027-01-15", "2027-04-15", "2027-07-15", "2027-10-15", "2028-01-20"]
    # the months are counted from the maturity's for a front stub: January again here, and the first period is odd
    assert _ends(**back, stub_type="SHORT_FRONT") == ["2027-01-15", "2027-04-15", "2027-07-15", "2027-10-15", "2028-01-15", "2028-01-20"]
    assert _ends(**back, stub_type="LONG_FRONT") == ["2027-04-15", "2027-07-15", "2027-10-15", "2028-01-15", "2028-01-20"]
    # a maturity in another month of the cycle moves the months with it: front from February, back from January
    feb = dict(effective_date=date(2027, 1, 11), maturity_date=date(2028, 2, 20), frequency="QUARTERLY", roll_convention="15")
    assert _ends(**feb) == ["2027-02-15", "2027-05-15", "2027-08-15", "2027-11-15", "2028-02-15", "2028-02-20"]
    assert _ends(**feb, stub_type="SHORT_BACK") == ["2027-01-15", "2027-04-15", "2027-07-15", "2027-10-15", "2028-01-15", "2028-02-20"]


def test_month_end_the_thirtieth_and_imm_by_hand():
    assert _ends(effective_date=date(2027, 2, 28), maturity_date=date(2028, 2, 29), frequency="QUARTERLY", roll_convention="EOM") == [
        "2027-05-31", "2027-08-31", "2027-11-30", "2028-02-29"]
    assert _ends(effective_date=date(2027, 1, 30), maturity_date=date(2027, 4, 30), frequency="MONTHLY", roll_convention="30") == [
        "2027-02-28", "2027-03-30", "2027-04-30"]
    # IMM is the third Wednesday of the leg's own roll months (here February, May, August, November: counted from the
    # maturity's month), not of March, June, September and December only
    assert _ends(effective_date=date(2027, 1, 5), maturity_date=date(2028, 2, 15), frequency="QUARTERLY", roll_convention="IMM") == [
        "2027-02-17", "2027-05-19", "2027-08-18", "2027-11-17", "2028-02-15"]


def test_terms_that_make_no_schedule_are_refused_and_not_valued_at_nothing():
    # Saturday 2 to Sunday 3 January 2027: preceding moves both to Thursday 31 December (the 1st is a holiday)
    weekend = dict(effective_date=date(2027, 1, 2), maturity_date=date(2027, 1, 3))
    for freq in ("QUARTERLY", "ZERO_COUPON"):
        assert len(_periods(**weekend, frequency=freq)) == 1, "with no convention the leg is the one period it was"
        with pytest.raises(ScheduleError, match="leaves no period"):
            _periods(**weekend, frequency=freq, accrual_bdc="PRECEDING")
    # a zero-coupon leg has one period: a roll day places no date on it (and such a leg does not store one, below)
    zero = dict(effective_date=date(2027, 1, 5), maturity_date=date(2029, 6, 30), frequency="ZERO_COUPON")
    assert _periods(**zero, roll_convention="15") == _periods(**zero)
    assert issubclass(ScheduleError, ValueError)


def test_a_leg_about_to_be_stored_is_cleaned_and_its_schedule_made_once():
    leg = {"effective_date": "2027-01-11", "maturity_date": date(2032, 1, 15), "payment_frequency": "QUARTERLY", "day_count": "ACT/360",
           "currency": "USD", "stub_type": "LONG_FRONT", "terms": {"custom_cashflows": [], "roll_convention": 15, "accrual_bdc": "mod following"}}
    assert checked_schedule_terms(leg) == {"custom_cashflows": [], "roll_convention": "15", "accrual_bdc": "MOD_FOLLOWING"}
    assert checked_schedule_terms({**leg, "payment_frequency": "ZERO_COUPON"}) == {"custom_cashflows": [], "accrual_bdc": "MOD_FOLLOWING"}
    with pytest.raises(ValueError, match="leaves no period"):
        checked_schedule_terms({**leg, "effective_date": "2027-01-02", "maturity_date": "2027-01-03", "terms": {"accrual_bdc": "PRECEDING"}})
    with pytest.raises(ValueError, match="Unknown accrual_bdc"):
        checked_schedule_terms({**leg, "terms": {"accrual_bdc": "FOO"}})
    # a leg that states neither is not scheduled here: whatever else it holds, it is the leg it was
    assert checked_schedule_terms({"payment_frequency": "NOT A FREQUENCY", "effective_date": "2027-01-02", "maturity_date": "2027-01-03",
                                   "terms": {"accrual_bdc": "unadjusted", "note": "x"}}) == {"note": "x"}

    class Row:                      # a stored row is read by attribute
        effective_date, maturity_date, payment_frequency, terms = date(2027, 1, 11), date(2032, 1, 15), "ANNUAL", {"roll_convention": "31"}
    assert checked_schedule_terms(Row()) == {"roll_convention": "EOM"}


def test_dates_already_on_the_roll_day_make_the_schedule_they_made_before():
    base = dict(effective_date=date(2026, 12, 15), maturity_date=date(2031, 12, 15), frequency="SEMI_ANNUAL")
    assert _periods(**base) == _periods(**base, roll_convention="15")
    assert _periods(**base, stub_type="SHORT_BACK") == _periods(**base, stub_type="SHORT_BACK", roll_convention="15")


def test_an_odd_period_the_adjustment_closes_is_left_out_and_the_periods_still_meet():
    # Saturday 14 Nov 2026 to Sunday 15 Nov: both move to Monday 16 Nov, so the first period is no period
    p = _periods(effective_date=date(2026, 11, 14), maturity_date=date(2027, 11, 15), frequency="QUARTERLY", roll_convention="15",
                 accrual_bdc="FOLLOWING")
    assert p[0][0] == date(2026, 11, 16) and all(s < e for s, e, _ in p)
    assert all(a[1] == b[0] for a, b in zip(p, p[1:]))


def test_a_roll_convention_and_explicit_stub_dates_are_not_combined():
    with pytest.raises(ValueError, match="not combined"):
        _periods(effective_date=date(2026, 12, 10), maturity_date=date(2031, 12, 10), frequency="QUARTERLY", roll_convention="15",
                 last_period_end=date(2031, 9, 20))
    with pytest.raises(ValueError, match="not combined"):
        clean_schedule_terms({"roll_convention": "15"}, first_period_start=date(2026, 12, 20))


def test_the_terms_are_read_from_the_ticket_s_leg_and_from_a_booked_leg():
    assert schedule_terms({}) == {"accrual_bdc": "UNADJUSTED", "roll_convention": None}
    assert schedule_terms({"accrual_bdc": "following", "roll_convention": 15}) == {"accrual_bdc": "FOLLOWING", "roll_convention": "15"}
    assert schedule_terms({"terms": {"accrual_bdc": "MOD_FOLLOWING", "roll_convention": "EOM"}}) == {"accrual_bdc": "MOD_FOLLOWING",
                                                                                                    "roll_convention": "EOM"}
    assert schedule_terms({"terms": None, "accrual_bdc": None}) == {"accrual_bdc": "UNADJUSTED", "roll_convention": None}


def test_a_booked_leg_stores_one_spelling_and_no_default():
    assert clean_schedule_terms({"accrual_bdc": "UNADJUSTED", "roll_convention": "", "custom_cashflows": []}) == {"custom_cashflows": []}
    assert clean_schedule_terms({"accrual_bdc": "modified_following", "roll_convention": 31}) == {"accrual_bdc": "MOD_FOLLOWING",
                                                                                                "roll_convention": "EOM"}
    assert clean_schedule_terms(None) == {}
    with pytest.raises(ValueError):
        clean_schedule_terms({"roll_convention": "45"})


# ── the signed record ─────────────────────────────────────────────────────────────────────────────────────

def _with_terms(**terms):
    legs = _legs()
    for lg in legs:
        lg["terms"] = dict(terms)
    return legs


def test_a_leg_that_states_neither_signs_the_record_it_signed_before():
    base = canonical_payload(_trade(), _legs(), OWN, CP, version=2)
    assert all("accrual_bdc" not in lg and "roll_convention" not in lg for lg in base["legs"])
    same = canonical_payload(_trade(), _with_terms(accrual_bdc="UNADJUSTED", roll_convention=None), OWN, CP, version=2)
    assert trade_hash(same) == trade_hash(base)


def test_the_record_states_a_leg_s_conventions_and_they_change_its_hash():
    base = trade_hash(canonical_payload(_trade(), _legs(), OWN, CP, version=2))
    p = canonical_payload(_trade(), _with_terms(accrual_bdc="MOD_FOLLOWING", roll_convention="15"), OWN, CP, version=2)
    assert all(lg["accrual_bdc"] == "MOD_FOLLOWING" and lg["roll_convention"] == "15" for lg in p["legs"])
    assert trade_hash(p) != base
    only_roll = canonical_payload(_trade(), _with_terms(roll_convention="EOM"), OWN, CP, version=2)
    assert all(lg["roll_convention"] == "EOM" and "accrual_bdc" not in lg for lg in only_roll["legs"])
    assert len({base, trade_hash(p), trade_hash(only_roll)}) == 3


@pytest.mark.parametrize("terms", [{"accrual_bdc": "NEAREST"}, {"roll_convention": "31"}, {"roll_convention": 15}, {"roll_convention": "eom"}, {"roll_convention": "15\n"}])
def test_the_record_refuses_a_convention_it_cannot_read(terms):
    with pytest.raises(ValueError):
        canonical_payload(_trade(), _with_terms(**terms), OWN, CP, version=2)


# ── a long stub on dates at a month's end (found by the generated comparison with QuantLib, 8 Dec 2026) ──────────
def _period_ends(**kw):
    return [p[1] for p in _periods(**kw)]


def test_a_long_stub_joins_nothing_where_no_period_is_odd():
    """31 Jan 2028 to 31 Jan 2030 quarterly has eight whole periods: 30 Apr is the 31st clipped by a short month, not
    the end of an odd period. Until 0.68.0 LONG_FRONT stepped a period back from 30 Apr, found 30 Jan, took the first
    period for odd and joined it to the second: one period of six months."""
    front = dict(effective_date=date(2028, 1, 31), maturity_date=date(2030, 1, 31), frequency="QUARTERLY")
    assert _periods(**front, stub_type="LONG_FRONT") == _periods(**front, stub_type="SHORT_FRONT")
    assert _period_ends(**front, stub_type="LONG_FRONT")[:3] == [date(2028, 4, 30), date(2028, 7, 31), date(2028, 10, 31)]
    back = dict(effective_date=date(2029, 5, 31), maturity_date=date(2032, 5, 31), frequency="QUARTERLY")
    assert _periods(**back, stub_type="LONG_BACK") == _periods(**back, stub_type="SHORT_BACK")
    assert len(_periods(**back, stub_type="LONG_BACK")) == 12 and date(2032, 2, 29) in _period_ends(**back, stub_type="LONG_BACK")
    semi = dict(effective_date=date(2028, 3, 31), maturity_date=date(2030, 3, 31), frequency="SEMI_ANNUAL")
    assert _period_ends(**semi, stub_type="LONG_FRONT") == [date(2028, 9, 30), date(2029, 3, 31), date(2029, 9, 30), date(2030, 3, 31)]


def test_a_period_is_odd_by_the_anchor_not_by_its_neighbour():
    """From 31 May the quarterly dates are 31 Aug, 30 Nov, 28 Feb, 31 May. A maturity of 28 May 2030 is three days
    short of the last of them: an odd last period, though it is three months to the day after 28 Feb."""
    kw = dict(effective_date=date(2029, 5, 31), maturity_date=date(2030, 5, 28), frequency="QUARTERLY")
    assert _period_ends(**kw, stub_type="SHORT_BACK") == [date(2029, 8, 31), date(2029, 11, 30), date(2030, 2, 28), date(2030, 5, 28)]
    assert _period_ends(**kw, stub_type="LONG_BACK") == [date(2029, 8, 31), date(2029, 11, 30), date(2030, 5, 28)]


def test_a_yearly_leg_in_february_rolling_on_the_30th_rolls_on_februarys_last_day():
    ends = _period_ends(effective_date=date(2027, 2, 28), maturity_date=date(2031, 2, 28), frequency="ANNUAL", roll_convention="30")
    assert ends == [date(2028, 2, 29), date(2029, 2, 28), date(2030, 2, 28), date(2031, 2, 28)]
