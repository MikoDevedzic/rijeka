"""What the work of writing the evidence down has found in the engine, each with what it was worth.

A finding is on the page because a reader should see what a check is for: a figure that had passed its test for
weeks and was not right. The words are written by hand; the figures come from running `measure`, with the engine as
it is and as it was, and are committed with the page (scripts/build_evidence.py)."""
from __future__ import annotations

from datetime import date, timedelta

FOUND = date(2026, 12, 15)
CHECKED_ALL = date(2026, 12, 16)
SECOND_LOOK = date(2026, 12, 17)
OPENS_ON = ((1.0, 72.0), (2.0, 78.0), (3.0, 83.0), (5.0, 91.0), (7.0, 97.0), (10.0, 105.0))      # a new ticket's counterparty spreads (xva-shared.js)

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


DEFAULT_RATE = {
    "id": "credit-spread-read-as-a-default-rate",
    "figure": "CVA, USD",
    "found": CHECKED_ALL.isoformat(),
    "title": "The chance of default was read off a credit spread by a rule of thumb",
    "product": "irs",
    "measure": "cva-dva",
    "believed": "The yearly chance of default is the credit spread divided by the loss if it happens. The rule is taught everywhere, and the engine, "
                "its workbooks and its own checks all used it, so they all agreed.",
    "found_that": "A run beside ORE 1.8.17, which fits the credit default swap itself, did not agree. The rule forgets that the premium is "
                  "counted on a 360-day year and is paid only while the name is alive. With one spread at every tenor the chance of default came out 0.5% to 1.4% low. "
                  "With spreads that differ by tenor it was worse: 3% at ten years on the spreads a new ticket opens with, and 11% on a steep set.",
    "changed": "The engine finds the default rate at which each quoted contract is fair, one tenor after another.",
    "then": "The fit agrees with QuantLib's to two hundredths of a percent on one spread and to a fifth of a percent on a curve. The "
            "workbooks carry the formula in a cell.",
    "source": "The terms of the standard contract: a premium paid each quarter, counted on a 360-day year, and owed up to the day of a default",
    "files": ["backend/pricing/credit.py", "backend/tests/reference/test_ref_credit.py", "backend/tests/cds_by_hand.py"],
}

YEAR = {
    "id": "a-year-of-365-and-a-quarter-days",
    "figure": "Value, USD",
    "found": CHECKED_ALL.isoformat(),
    "title": "The simulation's year was a quarter of a day too long",
    "product": "swaption",
    "measure": "exposure",
    "believed": "The ticket counts an option's time in years of 365 days and the simulation in years of 365.25. The difference was known, "
                "stated in the methodology and called too small to matter.",
    "found_that": "It is 0.07% of time, and it counts twice in a swaption: less time for the option and a shorter swap behind it. Beside "
                  "QuantLib every swaption on the paths stood about a tenth of a percent low, always on the same side.",
    "changed": "The simulation counts 365 days to the year, as the ticket does and as volatilities are quoted.",
    "then": "A swaption's value on the paths is QuantLib's to within a cent on 10,000,000, on the same curve and model.",
    "source": "The convention volatilities are quoted on: 365 days to the year",
    "files": ["backend/ccr/simulate.py", "backend/ccr/options.py", "backend/ccr/valuation.py", "backend/tests/reference/test_ref_ccr.py"],
}


def _measure_default_rate() -> list[dict]:
    """The CVA on 1,000,000 owed on every date, monthly, with the survival as it was read and as it is fitted: one
    spread, the curve a new ticket opens on, and a steep one."""
    import math

    import numpy as np

    import pricing.xva_engine as xe
    from pricing.csa import CSA
    now = xe.survival

    def was(times, flat_bp, curve, lgd, rate):
        return [math.exp(-xe.interp_spread(curve, flat_bp, t) / lgd * t) for t in times]
    opens = [{"t": t, "spread_bp": s} for t, s in OPENS_ON]
    steep = [{"t": t, "spread_bp": 60.0 + 24.0 * t} for t in (1.0, 2.0, 3.0, 5.0, 7.0, 10.0)]
    rows = []
    try:
        for said, years, curve in (("5 years, 100 bp at every tenor", 5, None), ("5 years, the spreads a new ticket opens on", 5, opens),
                                   ("10 years, the spreads a new ticket opens on", 10, opens), ("10 years, 84 bp at one year rising to 300 bp at ten", 10, steep)):
            n = 12 * years
            par = xe.WaterfallParams(notional=1e7, maturity_y=float(years), dt=1 / 12, theta=0.035, cp_cds_bp=100.0, cp_cds_curve=curve, lgd=0.6)
            value = {}
            for k, fn in (("was", was), ("is", now)):
                xe.survival = fn
                wf = xe.run_waterfall(np.full((2, n), 1e6), 1e6, [math.exp(-0.035 * i / 12) for i in range(n + 2)], par, CSA.uncollateralised())
                value[k] = -wf.cva_unilateral
            rows.append({"case": f"1,000,000 owed for {said}", "was": round(value["was"]), "is": round(value["is"]),
                         "change_pct": round(100 * (value["is"] / value["was"] - 1), 2)})
    finally:
        xe.survival = now
    return rows


def _measure_year() -> list[dict]:
    """Three payer swaptions at the money, priced by the paths' own model on a year of 365.25 days and of 365."""
    from types import SimpleNamespace

    import ccr.options as O
    from ccr.simulate import add_months
    from tests.reference.refmarket import VAL, rijeka_curve
    from tests.reference.test_ref_ccr import A, KEY, SIGMA, _underlying
    curve, now, rows = rijeka_curve(), O._years, []
    try:
        for months, years in ((12, 5), (24, 5), (36, 10)):
            expiry, value, strike = add_months(VAL, months), {}, 0.0
            for k, year in (("is", 365.0), ("was", 365.25)):
                O._years = lambda asof, d, year=year: (d - asof).days / year
                p0 = lambda t, year=year: float(curve.df(VAL + timedelta(days=round(t * year)))) if t > 0 else 1.0      # noqa: E731
                paths = SimpleNamespace(key=object(), grid=[VAL], p0={KEY: p0}, calib=SimpleNamespace(factors={KEY: SimpleNamespace(a=A, sigma=SIGMA)}))
                und, _ = _underlying(expiry, years, 0.0, True)
                item = lambda K: {"expiry": expiry, "fixed_sched": und["legs"][0][1], "start": expiry, "K": K, "is_payer": True, "ccy": "USD"}      # noqa: B023,E731
                if k == "is":
                    strike = O.hw_price(item(0.0), paths)["F0"]
                value[k] = O.hw_price(item(strike), paths)["npv"] * 10_000_000
            rows.append({"case": f"{months // 12}Y into {years}Y payer at the money, on 10,000,000", "was": round(value["was"]), "is": round(value["is"]),
                         "change_pct": round(100 * (value["is"] / value["was"] - 1), 2)})
    finally:
        O._years = now
    return rows


AMERICAN = {
    "id": "american-option-never-exercised",
    "figure": "CVA, USD",
    "found": SECOND_LOOK.isoformat(),
    "title": "An American option was charged as if it could never be exercised",
    "product": "fx-option-styles",
    "measure": "cva-dva",
    "believed": "The simulation ran an American option as the European with the same terms. The methodology said so and called the charge a lower bound, "
                "since the right to exercise early is worth something.",
    "found_that": "The right makes the option worth more and owed for less time. Once the holder exercises they are paid, and nobody owes anything "
                  "for the rest of its life. The second effect is the larger, so the charge was too high, by a third to a half on the cases here.",
    "changed": "The option is exercised on each path when the price reaches the level at which its holder would, watched between dates as well as on them.",
    "then": "Its exposure is compared with a lattice written apart from the engine, on QuantLib's prices.",
    "source": "The contract's terms: an option that has been exercised is over",
    "files": ["backend/pricing/fx_exotic.py", "backend/tests/test_american_on_paths.py", "backend/tests/reference/test_ref_fxo_styles_risk.py"],
}

MONTH = {
    "id": "interest-fixed-for-the-month",
    "figure": "Value, USD",
    "found": SECOND_LOOK.isoformat(),
    "title": "The simulation fixed each month's interest at its start",
    "product": "capfloor",
    "measure": "exposure",
    "believed": "The simulation moves interest rates once a month, and a month earned the rate it began with. The gap was measured, stated in the "
                "methodology, and left until a finer grid could be afforded.",
    "found_that": "A finer grid is not needed. What a month earns and how far the rate moves in it follow one known law, and the two can be drawn together. "
                  "Without it a quarter of a cap stood 1% to 12% under its model's price, the near ones most, and a margin in a swap's last quarter was a tenth off.",
    "changed": "Each month's interest is drawn with the rate's move, for every rates trade.",
    "then": "A cap on the paths is worth the model's exact price, and swaps' and options' margins are within a few percent of a separate "
            "simulation in continuous time.",
    "source": "The joint normal law of a Hull-White rate and its integral, methodology section 9",
    "files": ["backend/ccr/simulate.py", "backend/ccr/options.py", "backend/tests/reference/test_ref_ccr.py", "backend/tests/test_option_margin.py"],
}


def _measure_american() -> list[dict]:
    """CVA with no margin on three options at the money, run as the European and exercised. A simulation: three figures."""
    import math

    from pricing import fx_xva
    from pricing.csa import CSA
    from pricing.fx_exotic import ExoticSpec
    rows = []
    for said, kind, r, rb, vol, T in (("One-year put on a digital asset, 50% volatility", "PUT", 0.04, 0.0, 0.50, 1.0),
                                      ("One-year call on a currency that yields 4% more", "CALL", 0.02, 0.06, 0.08, 1.0),
                                      ("Three-year put on a currency that yields 2% less", "PUT", 0.04, 0.02, 0.10, 3.0)):
        cva, ts = {}, T + 2 / 365
        for style in ("EUROPEAN", "AMERICAN"):
            inp = fx_xva.OptionXvaInput(pair="EURUSD", base_notional=1e5, spot=100.0, forward=100.0 * math.exp((r - rb) * ts), t_expiry=T, t_settle=ts,
                                        df_quote_t=math.exp(-r * ts), quote_zero=r, vol=vol, spec=ExoticSpec(style, kind, strike=100.0), regimes=False)
            cva[style] = -fx_xva.option_xva(inp, CSA.uncollateralised(), n_paths=4000)[0].cva
        was, is_ = cva["EUROPEAN"], cva["AMERICAN"]
        rows.append({"case": f"{said}, on 10,000,000", "was": round(was, -1), "is": round(is_, -1), "change_pct": round(100 * (is_ / was - 1), 0)})
    return rows


def _measure_month() -> list[dict]:
    """A quarter of a 3.8% cap under the paths' own model, with each month's interest fixed at its start and drawn."""
    import math

    from ccr.options import black_on_growth, growth_variance
    from ccr.simulate import add_months
    from types import SimpleNamespace
    from tests.reference.refmarket import VAL, rijeka_curve
    from tests.reference.test_ref_ccr import A, KEY, SIGMA
    curve, rows = rijeka_curve(), []
    grid = [add_months(VAL, k) for k in range(40)]
    t = [(d - VAL).days / 365.0 for d in grid]
    p = SimpleNamespace(key=object(), grid=grid, t=t, calib=SimpleNamespace(factors={KEY: SimpleNamespace(a=A, sigma=SIGMA)}))
    B = lambda u: (1.0 - math.exp(-A * u)) / A                                       # noqa: E731
    for m, said in ((1, "a month from now"), (3, "three months from now"), (12, "a year from now"), (36, "three years from now")):
        # fixed at the start of each month: ln G = sum of B(step) x(t_k) over the quarter's three months
        ks = range(m, m + 3)
        cov = lambda i, j: SIGMA ** 2 / (2 * A) * (math.exp(-A * abs(t[j] - t[i])) - math.exp(-A * (t[i] + t[j])))      # noqa: E731
        was_var = sum(B(t[i + 1] - t[i]) * B(t[j + 1] - t[j]) * cov(i, j) for i in ks for j in ks)
        days = (grid[m + 3] - grid[m]).days
        X, G = 1.0 + 0.038 * days / 360, curve.df(grid[m]) / curve.df(grid[m + 3])
        worth = lambda var: 1e8 * curve.df(grid[m + 3]) * float(black_on_growth(G, X, math.sqrt(var), True))      # noqa: B023,E731
        was, is_ = worth(was_var), worth(growth_variance(p, KEY, 0, t[m], t[m + 3]))
        rows.append({"case": f"One quarter of a 3.80% cap starting {said}, on 100,000,000", "was": round(was), "is": round(is_), "change_pct": round(100 * (is_ / was - 1), 1)})
    return rows


FINDINGS = [(BERMUDAN, _measure_bermudan), (DEFAULT_RATE, _measure_default_rate), (CAP_OPTION_TIME, _measure_cap_option_time),
            (AMERICAN, _measure_american), (ONE_TOUCH, _measure_one_touch), (MONTH, _measure_month), (YEAR, _measure_year)]


def definitions() -> list[dict]:
    return [dict(f) for f, _ in FINDINGS]


def measured() -> dict:
    return {f["id"]: fn() for f, fn in FINDINGS}
