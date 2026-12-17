"""Whether a swaption was exercised (settlement/exercise.py): what may be recorded, what is presumed where nothing is,
and what the trade is worth afterwards, beside QuantLib's swap."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from settlement import exercise as EX
from tests.reference.test_ref_booked_swaption import Mkt, _trade
from tests.reference.refmarket import VAL



@pytest.fixture(autouse=True)
def _no_stored_fixings(monkeypatch):
    """The swaps here start after the valuation date, so none of them needs a published fixing; there is no database."""
    from api.routes import pricer
    monkeypatch.setattr(pricer._fixings, "lookup_for", lambda db, uid, legs, *a, **k: (lambda *x, **y: None, []))


NOW = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)
USER = {"sub": "00000000-0000-0000-0000-000000000001", "user_metadata": {"role": "trader"}}
D1, D2, D3 = date(2026, 12, 14), date(2027, 12, 14), date(2028, 12, 14)
STAMP = {"at": "2026-12-17T09:00:00+00:00", "by": "u-1"}


def _rec(terms=None, **kw):
    return EX.record(terms or {"side": "SELL"}, **{**dict(instrument_type="IR_SWAPTION", status="CONFIRMED", outcome="EXERCISED", on=None, dates=[D1],
                                                          today=date(2026, 12, 17), by="u-1", now=NOW), **kw})


def test_an_exercise_is_recorded_with_its_date_and_who_said_so():
    t = _rec()
    said = {"outcome": "EXERCISED", "on": "2026-12-14"}
    assert t == {"side": "SELL", "exercise": {**said, "recorded": STAMP}, "exercise_log": [{**said, **STAMP}]}
    assert _rec(t, outcome="LAPSED")["exercise"] == {"outcome": "LAPSED", "on": "2026-12-14", "recorded": STAMP}       # a correction replaces it
    assert "exercise" not in _rec(t, outcome=None)
    assert _rec(on=D1, dates=[D1, D2])["exercise"]["on"] == "2026-12-14"                # a Bermudan, early


@pytest.mark.parametrize("kw, why", [
    (dict(instrument_type="IR_CAP"), "on a swaption"), (dict(status="CANCELLED"), "only a pending or confirmed"), (dict(outcome="SOLD"), "exercised or it lapses"),
    (dict(dates=[]), "no expiry date"), (dict(dates=[D2]), "has not come yet"), (dict(outcome="LAPSED", dates=[D1, D2]), "until then it can still be exercised"),
    (dict(dates=[D1, D2]), "on which of its exercise dates"), (dict(dates=[D1, D2], on=date(2026, 12, 15)), "not one of its exercise dates"),
])
def test_what_it_refuses(kw, why):
    with pytest.raises(ValueError, match=why):
        _rec(**kw)


def test_the_outcome_is_the_record_or_what_the_swap_was_worth_on_its_last_date():
    never = lambda d: pytest.fail("asked for the market where the record or the date decides")      # noqa: E731
    later = D1 + timedelta(days=30)
    assert EX.outcome({}, [D1], D1 - timedelta(days=1), never) is None, "still an option"
    assert EX.outcome({}, [D1, D2], later, never) is None, "a date that passed with nothing recorded is not an exercise"
    asked = []
    w = lambda v: lambda d: asked.append(d) or v            # noqa: E731
    assert EX.outcome({}, [D1], later, w(5.0)) == {"outcome": "EXERCISED", "on": D1, "recorded": False, "worth": 5.0}
    assert EX.outcome({}, [D1], later, w(-5.0))["outcome"] == "LAPSED" and EX.outcome({}, [D1], later, w(0.0))["outcome"] == "LAPSED"
    assert asked == [D1] * 3, "on the market of the last exercise date, not of today"
    o = EX.outcome({}, [D1], later, w(None))
    assert o["outcome"] == "LAPSED" and "no market saved" in EX.words(o)
    assert EX.outcome(_rec(outcome="LAPSED"), [D1], later, never) == {"outcome": "LAPSED", "on": D1, "recorded": True, "worth": None}
    assert EX.outcome(_rec(on=D1, dates=[D1, D2]), [D1, D2], later, never)["outcome"] == "EXERCISED"
    # a day before the record is valued as it was then; a record on a date the trade no longer has says nothing
    assert EX.outcome(_rec(), [D1], D1 - timedelta(days=1), never) is None
    assert EX.outcome(_rec(), [D2], later, never) is None


def _expired(payer: bool, side: str, how="EXERCISED", K=0.03):
    t = _trade(K, payer)
    for lg in t._legs:
        lg["effective_date"], lg["maturity_date"] = str(VAL + timedelta(days=2)), str(VAL.replace(year=VAL.year + 5) + timedelta(days=2))
    t.effective_date, t.maturity_date, t.trade_date = VAL + timedelta(days=2), VAL.replace(year=VAL.year + 5) + timedelta(days=2), VAL - timedelta(days=365)
    t.terms = {"side": side, "is_payer": payer, "strike": K, "expiry_date": str(VAL)}
    t.id = f"X-{payer}-{side}-{how}"
    if how:
        t.terms["exercise"] = {"outcome": how, "on": str(VAL)}
    return t


def _ql_swap(payer, K=0.03):
    import QuantLib as ql
    from tests.reference.refmarket import null_index, qd, replica_handle, rijeka_curve, set_eval
    set_eval(VAL)
    h = replica_handle(rijeka_curve())
    s, e = VAL + timedelta(days=2), VAL.replace(year=VAL.year + 5) + timedelta(days=2)
    sch = ql.Schedule(qd(s), qd(e), ql.Period(1, ql.Years), ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False)
    o = ql.OvernightIndexedSwap(ql.Swap.Payer if payer else ql.Swap.Receiver, 10_000_000.0, sch, K, ql.Actual360(), null_index(h))
    o.setPricingEngine(ql.DiscountingSwapEngine(h))
    return o.NPV()


@pytest.mark.parametrize("payer", [True, False])
def test_once_exercised_it_is_the_swap_delivered_from_our_side(payer):
    from pnl.valuation import value
    bought, sold = (value(None, USER, _expired(payer, s), VAL, Mkt([])) for s in ("BUY", "SELL"))
    theirs = _ql_swap(payer)
    assert abs(theirs) > 50_000
    assert bought["npv"] == pytest.approx(theirs, abs=0.02)
    assert sold["npv"] == pytest.approx(-theirs, abs=0.02), "a sold one carried the holder's sign until 17 December 2026"
    assert sold["ir01"] == pytest.approx(-bought["ir01"], rel=1e-9) and (bought["ir01"] > 0) == payer
    assert "as the desk recorded" in sold["model"]


def test_once_lapsed_it_is_worth_nothing():
    from pnl.valuation import value
    v = value(None, USER, _expired(True, "SELL", "LAPSED"), VAL, Mkt([]))
    assert (v["npv"], v["ir01"], v["theta"]) == (0.0, 0.0, 0.0) and v["exercise"]["outcome"] == "LAPSED"


def test_where_nothing_is_recorded_the_market_of_the_expiry_decides(monkeypatch):
    from pnl.valuation import value
    for worth, npv in ((_ql_swap(True), True), (-1.0, False)):
        monkeypatch.setattr(EX, "_worth", lambda *a, w=worth: w)
        v = value(None, USER, _expired(True, "BUY", None), VAL, Mkt([]))
        assert (v["npv"] != 0.0) is npv and v["exercise"]["recorded"] is False and "no exercise recorded" in v["model"]


def test_the_exposure_engine_reads_the_same_swap():
    """Exercised, the netting set holds a plain swap from our side: no option is left in it, SA-CCR reads it as a swap, and
    its value today is the valuation's. Lapsed, it holds nothing and says why."""
    from ccr.valuation import NettingSet
    for side, sign in (("BUY", 1.0), ("SELL", -1.0)):
        ns = NettingSet(None, USER, [_expired(True, side)], VAL)
        assert [i["kind"] for i in ns.items] == ["SWAP"] and not ns.skipped and not ns.options
        fixed = next(lg for lg, _ in ns.items[0]["legs"] if lg["leg_type"] == "FIXED")
        assert fixed["direction"] == ("PAY" if sign > 0 else "RECEIVE")
    ns = NettingSet(None, USER, [_expired(True, "SELL", "LAPSED")], VAL)
    assert not ns.items and "lapsed" in ns.skipped[0]["reason"]


def test_a_bermudan_exercised_late_delivers_what_is_left():
    t = _expired(True, "BUY", None)
    t.trade_date = VAL - timedelta(days=730)
    t.terms.update(exercise_type="BERMUDAN", expiry_date=str(VAL - timedelta(days=365)), exercise_schedule_y=[1.0, 2.0, 3.0])
    for lg in t._legs:
        lg["effective_date"] = str(VAL - timedelta(days=363))
    dates = EX.exercise_dates(t, t._legs, VAL)
    assert len(dates) == 3 and dates[1] == VAL
    whole, left = EX.delivered_legs(t, t._legs, dates[0], VAL), EX.delivered_legs(t, t._legs, dates[1], VAL)
    assert whole[0]["effective_date"] == str(VAL - timedelta(days=363))
    assert date.fromisoformat(left[0]["effective_date"]) == VAL + timedelta(days=2) and left[0]["maturity_date"] == whole[0]["maturity_date"]


def test_cash_is_the_exercised_swaps_and_only_from_its_exercise():
    from pnl.explain import _swaption_cash, cash_settled
    opt = SimpleNamespace(terms={"side": "SELL"})
    assert _swaption_cash({}, opt) is None and _swaption_cash({"exercise": {"outcome": "LAPSED", "on": str(D1)}}, opt) is None
    turn, since = _swaption_cash({"exercise": {"outcome": "EXERCISED", "on": str(D1)}}, opt)
    assert (turn, since) == (-1.0, D1)
    row = lambda start, amt, way: SimpleNamespace(currency="USD", amt=amt, direction=way, period_start=start)             # noqa: E731
    db = SimpleNamespace(execute=lambda *a, **k: SimpleNamespace(all=lambda: [row(D1 + timedelta(days=2), 100.0, "PAY"), row(D1 - timedelta(days=363), 70.0, "PAY")]))
    t = SimpleNamespace(id="t")
    assert cash_settled(db, t, D1, D2, turn, since) == {"USD": 100.0}, "the holder pays it, so we receive it; the period before the exercise is nobody's"
    assert cash_settled(db, t, D1, D2) == {"USD": -170.0}


def test_every_statement_is_kept_and_said_twice_is_said_once():
    t = _rec(outcome="EXERCISED")
    assert _rec(t, outcome="EXERCISED") == t
    t = _rec(_rec(t, outcome="LAPSED"), outcome=None)
    assert "exercise" not in t and [x["outcome"] for x in t["exercise_log"]] == ["EXERCISED", "LAPSED", None]
    assert all(x["by"] and x["at"] for x in t["exercise_log"]) and _rec(t, outcome=None) == t


def test_a_booking_and_an_edit_cannot_write_the_record():
    from settlement.desk_record import kept
    real = _rec(outcome="LAPSED")
    sent = {"strike": 0.03, "exercise": {"outcome": "EXERCISED", "on": D1.isoformat(), "recorded": {"by": "another"}}, "exercise_log": [], "knocked": True}
    assert kept(sent) == {"strike": 0.03}
    assert kept(sent, real) == {"strike": 0.03, "exercise": real["exercise"], "exercise_log": real["exercise_log"]}
    assert kept({"strike": 0.03}, real)["exercise"] == real["exercise"], "an edit that leaves the record out does not lose it"
