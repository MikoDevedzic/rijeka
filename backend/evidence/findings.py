"""What the work of writing the evidence down has found in the engine, each with what it was worth.

A finding is on the page because a reader should see what a check is for: a figure that had passed its test for
weeks and was not right. The words are written by hand; the figures come from running `measure`, with the engine as
it is and as it was, and are committed with the page (scripts/build_evidence.py)."""
from __future__ import annotations

from datetime import date

FOUND = date(2026, 12, 15)
CHECKED_ALL = date(2026, 12, 16)

BERMUDAN = {
    "id": "bermudan-was-its-european",
    "figure": "Value, USD",
    "found": CHECKED_ALL.isoformat(),
    "title": "A Bermudan swaption was worth no more than its European",
    "product": "bermudan",
    "measure": "npv",
    "believed": "A Bermudan was priced on a Hull-White tree that agreed with QuantLib's tree in every case of the reference suite. Its "
                "sensitivities, exposure and charges were checked by nothing.",
    "found_that": "The tree was right and was asked the wrong question. The ticket let the holder exercise on dates up to the expiry, each "
                  "into the same swap. There is never a reason to use such a right early, so the price was the European's. The suite gave "
                  "the tree good dates of its own and could not see it.",
    "changed": "The holder may now exercise at the expiry and on each anniversary that leaves a year or more, into what is left of the swap. "
               "The model is fitted to the market's volatility at those dates, and one function prices the ticket, the booked trade and the simulation.",
    "then": "The new price and its sensitivities are compared with QuantLib, the simulation and every charge with a lattice written apart "
            "from the engine, and a workbook gets the same price by another method.",
    "source": "J. Hull and A. White, 1990, for the model; the fault is a matter of the contract's terms, not of the model",
    "files": ["backend/pricing/bermudan.py", "backend/tests/reference/test_ref_bermudan.py", "backend/tests/test_bermudan_paths.py"],
}

ONE_TOUCH = {
    "id": "one-touch-payout-read-as-a-loss",
    "figure": "Margin, USD",
    "found": CHECKED_ALL.isoformat(),
    "title": "A one-touch option's payout was counted as a loss in its margin",
    "product": "fx-option-styles",
    "measure": "mva",
    "believed": "The engine estimates initial margin as a bad fall in value over ten days, and that estimate had been checked on forwards and European options.",
    "found_that": "A one-touch that pays when its level is touched is worth nothing afterwards, because it has paid. The estimate saw the value "
                  "go and not the payment, so the buyer would have posted margin against being paid.",
    "changed": "A payout made in the ten days is counted as a payment, as a swap's coupon already was.",
    "then": "The margin of nine kinds of option is now compared with a separate daily simulation on QuantLib's prices.",
    "source": "The engine's own definition of its margin estimate, methodology section 9",
    "files": ["backend/pricing/fx_xva.py", "backend/tests/reference/test_ref_fxo_styles_risk.py"],
}

CAP_OPTION_TIME = {
    "id": "cap-option-time",
    "figure": "Premium, USD",
    "found": FOUND.isoformat(),
    "title": "A cap was priced 0.7% to 3% too high, and its test was green",
    "product": "capfloor",
    "measure": "npv",
    "believed": "A caplet on a rate that compounds through its period was given option time to the middle of the period. The code "
                "and the methodology called that the market's convention, and the reference suite compared the engine with "
                "QuantLib and passed.",
    "found_that": "The comparison was with a cap on each overnight fixing, which is another instrument, and its tolerance of 3% of "
                  "premium was wide enough to pass a difference nobody had explained. Against a cap on the period's rate the engine "
                  "was higher on every case, and all of it was the option time: the treatment published for a compounding rate "
                  "lets its volatility fall in a straight line through the period, which gives the period's start plus a third "
                  "of the period, not a half.",
    "changed": "The engine uses the third. The comparison is with the right instrument, at a thousandth of a percent of premium. "
               "The option time is tested against the integral it stands for.",
    "then": "A second review of that change found that a booked cap part-way through a period was valued as if nothing had "
            "accrued in the period, and that for the days between a period's end and its payment a floorlet was worth its whole "
            "strike. Both are mended and worked by hand in the tests.",
    "source": "A. Lyashenko and F. Mercurio, Looking forward to backward-looking rates, 2019, section 6.3, as cited in QuantLib's source",
    "cards": ["cap-floor-against-bachelier"],
    "files": ["backend/pricing/cap_floor.py", "backend/tests/reference/test_ref_options.py", "backend/tests/test_leverage.py"],
    "columns": ["Case", "Was", "Is", "Change"],
}


def _measure_cap_option_time() -> list[dict]:
    """The four reference cases with the option time as it was (the middle of the period) and as it is."""
    import pricing.cap_floor as cf
    from pricing.cap_floor import price_cap, price_floor
    from tests.reference import refmarket as T
    import QuantLib as ql
    day = ql.Settings.instance().evaluationDate            # the reference market sets QuantLib's date for the process: put it back
    T.set_eval(T.VAL)
    curve = T.rijeka_curve()
    now = cf.option_time
    was = lambda v, s, e: max((s - v).days + 0.5 * (e - s).days, 0.0) / 365.0
    rows = []
    try:
        for name, tenor, K, vol, call in (("2Y cap, strike 3.60%", 2.0, 0.036, 85.0, True), ("5Y cap, strike 4.00%", 5.0, 0.040, 85.0, True),
                                          ("5Y floor, strike 3.00%", 5.0, 0.030, 80.0, False), ("10Y cap, strike 4.50%", 10.0, 0.045, 75.0, True)):
            fn = price_cap if call else price_floor
            cf.option_time = was
            before = fn(10_000_000, K, tenor, curve, T.VAL, surface_rows=[], vol_override_bp=vol).npv
            cf.option_time = now
            after = fn(10_000_000, K, tenor, curve, T.VAL, surface_rows=[], vol_override_bp=vol).npv
            rows.append({"case": f"{name}, on 10,000,000", "was": round(before), "is": round(after), "change_pct": round(100 * (after / before - 1), 2)})
    finally:
        cf.option_time = now
        ql.Settings.instance().evaluationDate = day
    return rows


def _measure_bermudan() -> list[dict]:
    """Four reference options on the dates the ticket used to send (each year up to the expiry, all into the one
    swap) and on the dates it sends now, under the reference suite's Hull-White model."""
    from datetime import timedelta
    from pricing.bermudan import exercise_dates, price_bermudan
    from pricing.swaption import _annuity_and_forward
    from tests.reference.refmarket import VAL, rijeka_curve
    from tests.reference.test_ref_bermudan import A, SIGMA
    curve, rows = rijeka_curve(), []
    for first, years, payer in ((1, 5, True), (1, 5, False), (3, 10, True), (3, 10, False)):
        expiry = VAL + timedelta(days=365 * first)
        expiry += timedelta(days=7 - expiry.weekday() if expiry.weekday() > 4 else 0)
        start = expiry + timedelta(days=2)
        end = start.replace(year=start.year + years)
        strike = _annuity_and_forward(first, years, curve, 1.0, VAL, start, end)[1]
        worth = lambda dates: price_bermudan(10_000_000, strike, payer, expiry, start, end, dates, A, curve, VAL, sigma=SIGMA, greeks=False)["npv"]      # noqa: B023,E731
        before, after = worth([VAL + timedelta(days=365 * k) for k in range(1, first)] + [expiry]), worth(exercise_dates(expiry, start, end))
        rows.append({"case": f"{first}Y into {years}Y {'payer' if payer else 'receiver'} at the money, on 10,000,000", "was": round(before), "is": round(after),
                     "change_pct": round(100 * (after / before - 1), 1)})
    return rows


def _measure_one_touch() -> list[dict]:
    """The margin the buyer of a six-month one-touch paying 1,000,000 would post, part-way through its life, with the
    payout read as a loss and as a payment. A simulation: the figures are rounded to the thousand."""
    import pricing.fx_xva as fx
    from pricing.csa import CSA
    from tests.reference.test_ref_fxo_styles_risk import _run
    csa, now = CSA(preset="VM_IM", collateralised=True, mpor_days=10.0, im_exchanged=True), fx._paid_at_hit_since
    try:
        after, meta = _run("one-touch at hit 6M", csa)
        fx._paid_at_hit_since = lambda *_a: 0.0
        before, _ = _run("one-touch at hit 6M", csa)
    finally:
        fx._paid_at_hit_since = now
    rows = []
    for share, said in ((0.25, "six weeks"), (0.5, "three months"), (0.75, "four and a half months")):
        k = int(meta["steps"] * share)
        was, is_ = before.im_profile[k], after.im_profile[k]
        rows.append({"case": f"Margin {said} into a six-month one-touch paying 1,000,000", "was": round(was, -3), "is": round(is_, -3), "change_pct": round(100 * (is_ / was - 1), 0)})
    return rows


FINDINGS = [(BERMUDAN, _measure_bermudan), (CAP_OPTION_TIME, _measure_cap_option_time), (ONE_TOUCH, _measure_one_touch)]


def definitions() -> list[dict]:
    return [dict(f) for f, _ in FINDINGS]


def measured() -> dict:
    return {f["id"]: fn() for f, fn in FINDINGS}
