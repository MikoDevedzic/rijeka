"""What the work of writing the evidence down has found in the engine, each with what it was worth.

A finding is on the page because a reader should see what a check is for: a figure that had passed its test for
weeks and was not right. The words are written by hand; the figures come from running `measure`, with the engine as
it is and as it was, and are committed with the page (scripts/build_evidence.py)."""
from __future__ import annotations

from datetime import date

FOUND = date(2026, 12, 15)

CAP_OPTION_TIME = {
    "id": "cap-option-time",
    "found": FOUND.isoformat(),
    "title": "A cap was priced 0.7% to 3% too high, and its test was green",
    "product": "capfloor",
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


FINDINGS = [(CAP_OPTION_TIME, _measure_cap_option_time)]


def definitions() -> list[dict]:
    return [dict(f) for f, _ in FINDINGS]


def measured() -> dict:
    return {f["id"]: fn() for f, fn in FINDINGS}
