"""The cards. Written by hand and reviewed like code. Every figure in a card's table of measurements comes from
running its check (evidence/run.py); a basis also says, in words and dated, what was measured when its tolerance was
set, and those words are the record of that day and are not run again.

A tolerance is set by a rule, and the rule, what was measured to apply it and a source are on the card
(`basis`). `tolerances_signed` records that the project's owner accepted them; a card whose tolerances are not
signed is held (evidence/model.py, state). The rules, by the kind of comparison:

  the same formula on the same inputs, twice   a small multiple of the arithmetic's noise, far below a quoted unit
  a count that must be nothing                 nothing
  a simulated figure against an exact one      three standard errors of the simulated figure
  a calibration given its own output           ten times the rounding of what the calibration reports
"""
from __future__ import annotations

from datetime import date

from evidence.model import Basis, Card, Check, Level, Proof, Signoff

_LEAN = "Lean 4.37.0-rc2 with Mathlib v4.37.0-rc2"
_PROOFS = "proofs/Rijeka/Identities.lean"
_PROOFS_COMMIT = "4b353aabcaac640363cf433b0a87e9d967456b6d"

_SIGNED = date(2026, 12, 15)
_OWNER = "the maintainer"          # the page is public: the role, not a name
_IEEE = ("IEEE Std 754-2019, binary64: about sixteen significant digits; N. J. Higham, Accuracy and Stability of Numerical "
         "Algorithms, 2nd ed., SIAM 2002, on how rounding errors build up over a calculation")
_GLASSERMAN = ("P. Glasserman, Monte Carlo Methods in Financial Engineering, Springer 2004, chapter 1: the error of a Monte Carlo "
               "mean is near normal with the sample's standard deviation over the square root of the number of paths")


def _same_formula(measured: str, *metrics: str) -> Basis:
    return Basis(rule="The same formula on the same inputs in two implementations: the tolerance is a small multiple of the "
                      "arithmetic's noise and far below the smallest unit anyone quotes.", measured=measured, source=_IEEE, metrics=metrics)


_REFERENCE_MARKET = "the frozen dollar curve of the reference suite, 30 October 2026 (tests/reference/refmarket.py)"

CARDS: tuple[Card, ...] = (
    Card(
        id="par-swap-reprices-its-quote",
        claim="A swap struck at a quoted rate, in the quote's own conventions, is worth nothing on the curve built from that quote, at every quoted tenor from one week to fifty years.",
        level=Level.BENCHMARKED,
        product="Interest-rate swap, discount curve",
        module="pricing/bootstrap.py, pricing/curve.py, pricing/ir_swap.py",
        methodology="2",
        inventory="OIS curve bootstrap",
        check=Check(
            sources=("tests.reference.test_ref_curve:replica_rows", "tests.reference.test_ref_swaps:par_rows"),
            metrics=("implied rate", "par rate on Rijeka DFs", "par rate, replica"),
            reference="QuantLib",
            tolerances_signed=Signoff(_OWNER, _SIGNED),
            basis=(_same_formula("On 15 December 2026 the largest of the 37 differences was 2.6e-10 bp; the tolerance of 1e-6 bp is about "
                                 "4,000 times that."),),
            inputs=f"On {_REFERENCE_MARKET}: QuantLib computes the par rate of each of the 32 quoted swaps and the overnight deposit on the "
                   "engine's discount factors and must get the quote back; and the engine's own par rate of four swaps against QuantLib's.",
        ),
        does_not_show=(
            "One curve in one currency on one date. The other currencies' curves are built by the same code and are not on this card.",
            "The swap is the quoted instrument itself: annual, ACT/360, dates unadjusted, no payment lag. A swap with a market calendar and a "
            "payment lag is priced on the same curve, and need not be worth exactly nothing at the quoted rate.",
            "It says the curve is consistent with its quotes. It does not say the quotes are the market's.",
            "Between two quoted tenors the curve follows a stated interpolation, which differs from other libraries' by up to 1.3bp in a zero rate.",
        ),
    ),
    Card(
        id="hull-white-calibration-round-trip",
        claim="Calibrating Hull-White to swaption volatilities the model itself produced gives back the parameters that produced them.",
        level=Level.CLOSED_FORM_CHECK,
        product="Hull-White one-factor calibration",
        module="pricing/calibration.py",
        methodology="8",
        inventory="HW1F calibration",
        check=Check(
            sources=("evidence.checks:hull_white_calibration_round_trip",),
            tolerances_signed=Signoff(_OWNER, _SIGNED, "tightened from 0.002 per year, 0.3bp and 0.05bp on the day"),
            basis=(Basis(
                rule="A calibration given the model's own output has nothing to fit but itself, so it must return the parameters to "
                     "the precision it reports them at: the tolerance is ten times that rounding.",
                measured="The calibration reports mean reversion to six decimals, volatility to a thousandth of a basis point and the "
                         "fit's error to a ten-thousandth. On 15 December 2026, 36 runs (twelve pairs of true parameters, three "
                         "starting points each) all returned a difference of nothing at that rounding.",
                source="pricing/calibration.py (the rounding of the result, and the optimiser's stopping rule: ftol 1e-14, gtol 1e-10)"),),
            inputs="Six swaptions, expiries of one to ten years on tenors of one to ten, made by the model's own formula at a mean reversion of "
                   "0.04 and a volatility of 32bp on a curve that is not flat; the calibration starts from 0.02 and 50bp.",
        ),
        does_not_show=(
            "How well the model fits a market's volatilities. That is a fit on a market on a date, and is not on this card.",
            "The formula it inverts is the engine's own, so an error shared by the formula and the calibration would not show here.",
            "Constant mean reversion and volatility: one pair of numbers for every expiry.",
        ),
    ),
    Card(
        id="cap-floor-against-bachelier",
        claim="A cap or a floor is worth the sum of its caplets on the Bachelier formula as QuantLib computes it, as priced and as booked.",
        level=Level.BENCHMARKED,
        product="Cap, floor",
        module="pricing/cap_floor.py, pricing/ir_swap.py",
        methodology="6",
        inventory="Caps, floors, collars",
        check=Check(
            sources=("tests.reference.test_ref_options:cap_rows", "tests.reference.test_ref_options:booked_cap_rows"),
            reference="QuantLib",
            metrics=("NPV, replica", "vega (1bp vol), replica", "NPV less the option-time difference, vs QuantLib's compounded-rate caplet pricer",
                     "NPV through the swap pricer, replica", "option value on the leg (option_pv), replica", "vega on the leg (1bp vol), replica"),
            tolerances_signed=Signoff(_OWNER, _SIGNED, "the comparison with QuantLib's pricer of the compounded rate was added the same "
                                                       "day at 0.001% of premium, once reconciled"),
            basis=(
                _same_formula("On 15 December 2026 the largest differences were 4.4e-6% of premium against 0.001%, and 6e-8% against "
                              "1e-6% for a booked trade: each tolerance is ten to some hundreds of times the noise.",
                              "NPV, replica", "NPV through the swap pricer, replica", "option value on the leg (option_pv), replica"),
                Basis(rule="Against QuantLib's own pricer of a cap on the compounded rate. The row shows that pricer is the Bachelier "
                           "formula at a third of the period between its first and last fixing dates, to the tolerance of a value. "
                           "That the engine uses the same time between the period's start and end rests on the rows above it and on "
                           "the option time's own test, not on this row.",
                      measured="On 15 December 2026 the largest of the four differences was 1.2e-6% of premium against 0.001%. Before "
                               "the day is allowed for, the engine is 0.02% to 0.07% of premium above QuantLib.",
                      source="P. Lyashenko and F. Mercurio, Looking forward to backward-looking rates, 2019, section 6.3, as cited in "
                             "QuantLib's source (ql/cashflows/blackovernightindexedcouponpricer.cpp); " + _IEEE,
                      metrics=("NPV less the option-time difference, vs QuantLib's compounded-rate caplet pricer",)),
                Basis(rule="Vega is a difference of two values a basis point of volatility apart, so it carries the noise of both "
                           "divided by a small number: the tolerance is wider than a value's by that factor.",
                      measured="On 15 December 2026 the largest differences were 0.0007% of vega against 0.05%, and 3.4e-7% against "
                               "0.0001% for a booked trade.",
                      source=_IEEE, metrics=("vega (1bp vol), replica", "vega on the leg (1bp vol), replica")),
            ),
            inputs=f"On {_REFERENCE_MARKET}: three caps and a floor of two to ten years at a stated normal volatility, and two caps and a "
                   "floor as the ticket books them; value and the effect of one basis point of volatility.",
        ),
        does_not_show=(
            "No collar is on this card. A collar is a bought cap and a sold floor priced by the same code.",
            "The volatility is given. Reading it from a surface, and the surface itself, are not on this card.",
            "The option's time is the start of each period plus a third of it, the treatment published for a rate that compounds "
            "through its period. That is a model of how the rate's volatility falls away, in a straight line; no test says the "
            "line is right.",
            "QuantLib's own pricer ends the period at its last fixing, a day before the engine does, and is 0.02% to 0.07% of "
            "premium lower for it; the card compares after allowing for that day.",
        ),
    ),
    Card(
        id="schedule-dates-against-quantlib",
        claim="Every accrual, payment and fixing date of ten thousand swap legs drawn at random agrees with the dates QuantLib's schedule and calendars make.",
        level=Level.BENCHMARKED,
        product="Schedules of an interest-rate leg",
        module="pricing/schedule.py, pricing/calendars.py",
        methodology="3",
        inventory="Schedules, day counts, fixings",
        check=Check(
            sources=("tests.reference.test_ref_schedules:all_rows",),
            reference="QuantLib",
            tolerances_signed=Signoff(_OWNER, _SIGNED),
            basis=(Basis(rule="A date is a whole number of days and either agrees or does not: the tolerance is nothing.",
                         measured="On 15 December 2026 none of the 10,000 schedules had a date that differed.",
                         source="tests/reference/test_ref_schedules.py (what is drawn, and how a date is compared)"),),
            inputs="Ten thousand legs from a fixed seed: an effective date on any day of 2026 to 2030, a maturity of one day to thirty years, "
                   "a period of one, three, six or twelve months, every roll convention, stub and accrual convention, ten calendars; "
                   "1.7 million dates.",
        ),
        does_not_show=(
            "On a leg with a roll convention or a long stub, QuantLib makes the grid of dates and adjusts them, and the test's own rule cuts "
            "the grid to the leg, joins a long stub and leaves out a period the adjustment closes. Only the legs with neither, 1,194 of the "
            "ten thousand, are also compared with one call of QuantLib's schedule.",
            "Explicit stub dates, zero-coupon legs, payment lags other than nought or two days and effective dates after 2030 are not drawn.",
            "The two libraries make the same dates from the same rules and the same holiday lists. It does not say a list is the one a "
            "confirmation means.",
            "A fixing date is counted on the leg's calendar, which is not always a day the rate is published.",
        ),
    ),
    Card(
        id="cva-against-a-strip-of-swaptions",
        claim="The simulated CVA and DVA of an uncollateralised swap equal a strip of swaptions weighted by the probability of default in each year.",
        level=Level.BENCHMARKED,
        product="XVA waterfall: CVA, DVA",
        module="pricing/xva_engine.py, ccr/simulate.py",
        methodology="10",
        inventory="XVA waterfall",
        check=Check(
            sources=("evidence.checks_simulated:cva_against_a_strip_of_swaptions",),
            reference="QuantLib",
            simulated=True,
            inputs=f"On {_REFERENCE_MARKET}: a six-year receive-fixed swap at par, exposure read once a year on 160,000 paths in sixteen "
                   "batches from fixed seeds; the swaptions by QuantLib's Jamshidian engine under the same Hull-White parameters, a "
                   "120bp and a 60bp credit spread and 60% loss given default.",
            tolerances_signed=Signoff(_OWNER, _SIGNED, "was 1.5% on 40,000 paths, which was 2.3 standard errors"),
            basis=(Basis(
                rule="A simulated figure against an exact one: the tolerance is three standard errors of the simulated figure, so a "
                     "sound simulation passes about 997 times in 1,000 whatever its seed.",
                measured="On 15 December 2026 the standard error on 160,000 paths was 0.37% of the QuantLib figure for CVA and 0.35% "
                         "for DVA, from the spread of sixteen batches: three of them is 1.1%. Forty separate runs of 40,000 paths gave "
                         "0.64% and 0.55%, and a mean difference of −0.19% and −0.15%.",
                source=_GLASSERMAN),),
        ),
        does_not_show=(
            "One swap, one set of parameters, exposure read once a year. The error of a finer grid is not on this card.",
            "Both sides use the same Hull-White model, so the card says the simulation is right for that model, not that the model is right.",
            "No collateral, no netting with other trades, no dependence between exposure and default.",
            "Forty earlier runs averaged 0.19% and 0.15% below the closed form, which is nearly twice the error of that average: "
            "a small bias low is possible and is inside the tolerance, not ruled out.",
        ),
    ),
    Card(
        id="rates-follow-one-factor",
        claim="Interest rates in the exposure simulation follow a one-factor Hull-White model with constant mean reversion and volatility.",
        level=Level.MODEL_ASSUMPTION,
        product="Exposure simulation, rates",
        module="ccr/simulate.py, pricing/calibration.py",
        methodology="8",
        inventory="HW1F calibration",
        rationale="One factor reproduces the discount curve exactly and the level of swaption volatility on one tenor column, has closed forms "
                  "that let every simulated figure be checked, and is the model a desk can re-derive by hand.",
        does_not_show=(
            "No test says one factor is the right model for a trade. It is a choice.",
            "The curve moves in one shape, so a position that gains when the curve steepens and loses when it flattens has too little exposure.",
            "One volatility for every strike and one pair of parameters for every expiry: the smile and the term structure of volatility "
            "are not carried into exposure.",
        ),
    ),
    Card(
        id="floating-leg-telescopes",
        claim="With one curve, no payment lag, no spread and every period ahead, a floating leg is worth the first discount factor less the "
              "last, and a swap on the same periods at its par rate is worth nothing.",
        level=Level.PROVEN,
        product="Interest-rate swap",
        module="pricing/ir_swap.py",
        methodology="4",
        inventory="IRS, OIS, basis swaps",
        proof=Proof(
            theorem="Rijeka.floatLeg_telescopes, Rijeka.parSwap_is_worth_zero",
            statement="For n consecutive periods with discount factors P(0) to P(n), none zero, and accruals that are not zero, the sum of the "
                      "coupons accrual x ((P(i)/P(i+1) - 1)/accrual) x P(i+1) is P(0) - P(n); and with every coupon of a fixed leg on the same "
                      "periods and accruals at the rate (P(0) - P(n)) over the sum of accrual x P(i+1), the fixed leg less the floating leg "
                      "is zero.",
            checker=_LEAN, source=_PROOFS, commit=_PROOFS_COMMIT,
            bridge="The engine projects a coupon of a period still ahead by the same expression (pricing/ir_swap.py). The check prices four "
                   "legs that meet the conditions with the engine and compares them with the difference of two discount factors, within a "
                   "hundred-millionth of a basis point of notional. That comparison is a test on four cases; the proof is of the formula.",
        ),
        check=Check(
            sources=("evidence.checks:floating_leg_telescopes",),
            metrics=("floating leg less the fall in the discount factor", "swap at the par rate"),
            tolerances_signed=Signoff(_OWNER, _SIGNED),
            basis=(_same_formula("On 15 December 2026 the largest of the eight differences was 4.2e-12 bp of notional; the tolerance of "
                                 "1e-8 bp is about 2,400 times that, and a hundredth of a cent on a hundred million."),),
            inputs="Four dollar legs on one smooth curve, monthly to yearly and two to thirty years, accrual dates adjusted so that each "
                   "coupon is paid the day its period ends, and a fixed leg on the same periods.",
        ),
        does_not_show=(
            "The proof is of the formula and not of the code: the code is tied to it by a test on four legs.",
            "The standard dollar SOFR swap is outside it: it pays two business days after each period ends, and the identity is then off "
            "by the discounting over those days, of the order of a basis point of notional on a long leg.",
            "A market swap's fixed leg is usually on another schedule and day count than its floating leg; the par rate here is for a "
            "fixed leg on the same periods.",
            "A spread, leverage, an amortising notional, a fixing already made, a period under way or a different discount curve each put "
            "a leg outside it. The engine prices all of these by adding up their coupons.",
            "The result is a textbook one. What the card adds is that it is machine-checked and that the engine is held to it.",
            "It says nothing about whether the curve is the market's.",
        ),
    ),
    Card(
        id="netting-never-increases-exposure",
        claim="The expected exposure of trades netted together, the positive part of their values added up, is at most the sum of each "
              "trade's own expected exposure, for every finite set of trades and every set of values.",
        level=Level.PROVEN,
        product="Counterparty exposure",
        module="ccr/exposure.py",
        methodology="9",
        inventory="Exposure, CSA, margin period of risk, SA-CCR (rates)",
        proof=Proof(
            theorem="Rijeka.netting_never_increases_exposure",
            statement="For a finite set of real numbers v(i), max(sum of v(i), 0) is at most the sum of max(v(i), 0). It holds on each "
                      "path at each date, and so for the average over paths.",
            checker=_LEAN, source=_PROOFS, commit=_PROOFS_COMMIT,
            bridge="The engine's expected exposure with no collateral is the positive part of a set's value on each path, averaged "
                   "(ccr/exposure.py). The check adds three sets of simulated values, hands the engine the sum and each set apart, and "
                   "compares the averages at every date. That comparison is a test on one simulation; the proof is of the inequality.",
        ),
        check=Check(
            sources=("evidence.checks:netting_never_increases_exposure",),
            metrics=("largest excess of the netted expected exposure over the sum of the separate ones",),
            tolerances_signed=Signoff(_OWNER, _SIGNED),
            basis=(Basis(rule="An inequality that is proved holds exactly; the tolerance allows only the arithmetic's noise in an "
                              "average of some thousands of values of some millions of dollars.",
                         measured="On 15 December 2026 the excess was nothing at every one of the 60 dates.", source=_IEEE),),
            inputs="Three sets of 4,000 simulated value paths over five years, 60 dates, one currency, no collateral, from a fixed seed.",
        ),
        does_not_show=(
            "The proof is of the inequality and not of the code: the code is tied to it by a test on one simulation.",
            "Expected exposure only. A percentile of exposure (PFE) is not covered: the percentile of a netted set can exceed the sum of "
            "the separate percentiles.",
            "The values are added in the check and handed to the engine. How the engine gathers trades into a netting set, and converts "
            "currencies, is not held to anything here.",
            "No collateral. With margin, a threshold or a margin period the exposure is another calculation, and this card does not cover it.",
            "It says netting cannot add exposure. It does not say by how much it reduces it, or that a netting agreement is enforceable.",
            "The result is elementary. What the card adds is that it is machine-checked and that the engine is held to it.",
        ),
    ),
)


def by_id(card_id: str) -> Card:
    for card in CARDS:
        if card.id == card_id:
            return card
    raise KeyError(card_id)
