"""A leg's accrual convention and roll convention (0.68.0): pricing/schedule.py, the terms a booked leg holds, and
the signed record. The dates and the prices against QuantLib are in tests/reference/test_ref_swaps.py."""
from datetime import date
from decimal import Decimal

import pytest

from api.routes._leg_defaults import clean_schedule_terms
from chain.canonical import canonical_payload, trade_hash
from pricing.schedule import generate_schedule, normalise_accrual_bdc, normalise_roll, roll_date, schedule_terms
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


@pytest.mark.parametrize("terms", [{"accrual_bdc": "NEAREST"}, {"roll_convention": "31"}, {"roll_convention": 15}, {"roll_convention": "eom"}])
def test_the_record_refuses_a_convention_it_cannot_read(terms):
    with pytest.raises(ValueError):
        canonical_payload(_trade(), _with_terms(**terms), OWN, CP, version=2)
