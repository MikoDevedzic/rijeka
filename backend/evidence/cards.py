"""The cards. Written by hand, reviewed like code, and holding no number: every figure a card shows comes from
running its check (evidence/run.py).

A tolerance is the one the check already asserts in the test suite. `tolerances_signed` is empty on every card
until the owner has accepted that card's tolerances; until then the card is held (evidence/model.py, state).
"""
from __future__ import annotations

from evidence.model import Card, Check, Level, Proof

_LEAN = "Lean 4.37.0-rc2 with Mathlib v4.37.0-rc2"
_PROOFS = "proofs/Rijeka/Identities.lean"
_PROOFS_COMMIT = "f0e359018f8c7d614b2e6572a09cc645013a1e6c"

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
            inputs=f"On {_REFERENCE_MARKET}: three caps and a floor of two to ten years at a stated normal volatility, and two caps and a "
                   "floor as the ticket books them; value and the effect of one basis point of volatility.",
        ),
        does_not_show=(
            "No collar is on this card. A collar is a bought cap and a sold floor priced by the same code.",
            "The volatility is given. Reading it from a surface, and the surface itself, are not on this card.",
            "The option's time runs to the middle of the period, the market's convention. A model of the rate as it compounds through "
            "the period gives up to 2.5% of premium more or less; the card shows that difference as a stated convention.",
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
            sources=("tests.reference.test_ref_ccr:cva_rows",),
            reference="QuantLib",
            simulated=True,
            inputs=f"On {_REFERENCE_MARKET}: a six-year receive-fixed swap at par, exposure read once a year on 40,000 paths from a fixed "
                   "seed; the swaptions by QuantLib's Jamshidian engine under the same Hull-White parameters, a 120bp and a 60bp credit "
                   "spread and 60% loss given default.",
        ),
        does_not_show=(
            "One swap, one set of parameters, exposure read once a year. The error of a finer grid is not on this card.",
            "Both sides use the same Hull-White model, so the card says the simulation is right for that model, not that the model is right.",
            "No collateral, no netting with other trades, no dependence between exposure and default.",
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
        claim="A floating leg on one curve, each coupon paid the day its period ends, is worth the first discount factor less the last, "
              "and a swap at the par rate this gives is worth nothing.",
        level=Level.PROVEN,
        product="Interest-rate swap",
        module="pricing/ir_swap.py",
        methodology="4",
        inventory="IRS, OIS, basis swaps",
        proof=Proof(
            theorem="Rijeka.floatLeg_telescopes, Rijeka.parSwap_is_worth_zero",
            statement="For n consecutive periods with discount factors P(0) to P(n) and accruals that are not zero, the sum of the coupons "
                      "accrual x ((P(i)/P(i+1) - 1)/accrual) x P(i+1) is P(0) - P(n); and with every coupon at the rate (P(0) - P(n)) over the "
                      "sum of accrual x P(i+1), the fixed leg less the floating leg is zero.",
            checker=_LEAN, source=_PROOFS, commit=_PROOFS_COMMIT,
            bridge="The engine projects a coupon by the same expression (pricing/ir_swap.py). The check prices four such legs with the "
                   "engine and compares them with the difference of two discount factors, to a hundred-millionth of a basis point of "
                   "notional. That comparison is a test on four cases; the proof is of the formula.",
        ),
        check=Check(
            sources=("evidence.checks:floating_leg_telescopes",),
            metrics=("floating leg less the fall in the discount factor", "swap at the par rate"),
            inputs="Four dollar legs on one smooth curve, monthly to yearly and two to thirty years, accrual dates adjusted so that each "
                   "coupon is paid the day its period ends.",
        ),
        does_not_show=(
            "The proof is of the formula and not of the code: the code is tied to it by a test on four legs.",
            "It holds under its own conditions only. A payment lag, a spread, a different discount curve or a period under way puts a leg "
            "outside it, and most traded swaps have at least one of these.",
            "The result is a textbook one. What the card adds is that it is machine-checked and that the engine is held to it.",
            "It says nothing about whether the curve is the market's.",
        ),
    ),
    Card(
        id="netting-never-increases-exposure",
        claim="The exposure of trades netted together, the positive part of their values added up, is at most the sum of each trade's own "
              "exposure, for every finite set of trades and every set of values.",
        level=Level.PROVEN,
        product="Counterparty exposure",
        module="ccr/exposure.py",
        methodology="9",
        inventory="Exposure, CSA, margin period of risk, SA-CCR (rates)",
        proof=Proof(
            theorem="Rijeka.netting_never_increases_exposure",
            statement="For a finite set of real numbers v(i), max(sum of v(i), 0) is at most the sum of max(v(i), 0).",
            checker=_LEAN, source=_PROOFS, commit=_PROOFS_COMMIT,
            bridge="The engine's exposure with no collateral is the positive part of a set's value on each path, averaged "
                   "(ccr/exposure.py). The check runs it on three sets of simulated values, netted and apart, and compares at every date. "
                   "That comparison is a test on one simulation; the proof is of the inequality.",
        ),
        check=Check(
            sources=("evidence.checks:netting_never_increases_exposure",),
            metrics=("netted exposure less the sum of separate exposures, at its largest",),
            inputs="Three sets of 4,000 simulated value paths over five years, 60 dates, no collateral, from a fixed seed.",
        ),
        does_not_show=(
            "The proof is of the inequality and not of the code: the code is tied to it by a test on one simulation.",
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
