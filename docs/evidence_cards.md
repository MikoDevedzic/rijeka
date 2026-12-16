# Evidence cards

An evidence card is one claim about a calculation, the kind of evidence that stands behind it, and a run of the
check that produces its numbers. The cards are meant to become a ledger in the app, one card per claim, each of
which anyone can run again.

This page is the contract for the card's data. The code is `backend/evidence/`. Nothing is served or stored yet:
there is no page, no route and no table. The cards are defined in code and their numbers are computed.

## Why a card and not a table of test results

The reference suite already compares the engine with QuantLib on every commit (`backend/tests/reference`, 594
comparisons) and the [model inventory](model_inventory.md) lists every model with what checks it. Both are written
for someone who reads code. A card says the same thing to someone who does not: a sentence, how strong the
evidence is, the figures, and what the figures do not show.

A card adds no number of its own. It points at a check that exists and shows what that check returns.

## The four levels

The levels are different in kind. They are not steps of one ladder, and a higher one does not replace a lower one.

| Level | What stands behind the card | What it cannot say |
|---|---|---|
| `PROVEN` | A machine-checked proof of a stated theorem about the formula. | That the shipped code computes the formula. The card states that link, and its bound, separately. |
| `CLOSED_FORM_CHECK` | The engine's figure against an identity or a closed form it must satisfy, computed in the engine: a par swap is worth nothing, a calibration gives back its parameters, a simulated price equals its closed form within the simulation's error. | That the closed form is the right one. An error the formula and the engine share does not show. |
| `BENCHMARKED` | The engine's figure against an independent implementation on the same inputs. The card names it and the run states its version. | That both are right. Two libraries can share a convention. |
| `MODEL_ASSUMPTION` | Nothing computed. A choice no test settles, stated with the reason for it. | Anything about whether the choice is right for a given trade. |

Two cards are `PROVEN` since 15 December 2026. Their proofs are in `proofs/` (Lean 4 with Mathlib; `proofs/README.md`
says how to check them), compiled by the `proofs` workflow whenever they change. A proof is of the formula: each
proved card also carries a check that computes the same quantities with the engine, and says in its limits that the
tie between the two is that test and not the proof. Each holds only under its own conditions, which the card states: the
standard dollar SOFR swap, with its two-day payment lag, is outside the floating-leg theorem, and a percentile of
exposure is outside the netting one. Both theorems are textbook results. What the level adds is that
the statement is machine-checked and the engine is held to it; it does not make the engine proved.

## What a card holds

A card is a definition and, when it has a check, a run. The definition is written by hand and reviewed like code.
The run is computed.

**Definition** (`evidence.model.Card`)

| Field | Meaning |
|---|---|
| `id` | A stable name, lower-case words joined by hyphens. |
| `claim` | One plain sentence. |
| `level` | One of the four. |
| `product`, `module` | What is calculated and where in the code. |
| `methodology` | The section of the methodology that describes it. |
| `inventory` | The model's row in the model inventory. |
| `does_not_show` | What a reader must not conclude from the card. Required on every card. |
| `check` | How the numbers are produced (below). Required for `CLOSED_FORM_CHECK` and `BENCHMARKED`. |
| `proof` | Theorem, statement, checker, source, commit, and how the code is tied to what was proved. Required for `PROVEN`, refused elsewhere. |
| `rationale` | Why the choice was made. Required for `MODEL_ASSUMPTION`. |

**Check** (`evidence.model.Check`)

| Field | Meaning |
|---|---|
| `sources` | The functions that return the comparisons, named `package.module:function`. |
| `metrics` | Which of a source's comparisons belong on the card. Empty takes them all. |
| `reference` | The independent implementation, by name. Empty for an identity. |
| `simulated` | The engine's figure comes from Monte Carlo. |
| `inputs` | The market and the cases, in a sentence. |
| `tolerances_signed` | Who accepted the tolerances and when. Empty until someone has. |
| `basis` | Where each tolerance comes from: the rule, what was measured to apply it, a source, and the metrics it covers. A check is not signed without one, and a run with a metric no basis covers is not shown. |

**Run** (`evidence.model.Run`)

| Field | Meaning |
|---|---|
| `ran_at` | When the check ran. |
| `version`, `commit` | The engine's version, and the commit where the host gives it. |
| `reference` | The reference with its version, for example `QuantLib 1.44`. |
| `inputs` | As on the check. |
| `measurements` | One per comparison: the case, the metric, the engine's figure, what it is held against, the difference, the unit, the tolerance, whether it is a replica or a stated convention, the standard error of a simulated figure, the note that explains a difference, and what the check kept beside the figure (the first case that differs, for one). |
| `unmatched` | A metric the card asks for that no source returned. |

A measurement is a *replica* when both sides use the same conventions and must agree, and a *convention* when the
two differ for a stated reason and the difference is bounded and explained.

## Rules

The model refuses a card that breaks one. Each rule has a test in `backend/tests/test_evidence_cards.py`.

1. A test is never called a proof. Below `PROVEN`, the words proof, proven, provable, theorem, guarantee, certify
   and formally verified are refused in the claim, the inputs and the measurements. A limit may use one only to
   say what the card is not ("this is not a proof").
2. A card holds no number. A tolerance lives with the check that asserts it, and a figure comes from a run.
3. Every card says what it does not show.
4. A benchmark names what it was compared with, and its run states that reference's version.
5. A simulated figure carries its standard error, a positive number. A difference without one cannot be told from
   noise.
6. A run that measured nothing has not passed. Nor has one with a figure that is not a number, or a tolerance
   that is negative or without bound. A tolerance of nothing is a tolerance.
7. A metric the card asks for and no source returns holds the card. A check that was renamed must not leave the
   card measuring less than it says.
8. Public wording: the sensitivity to rates is called IR01, and licensed products and vendors the project does not
   compare itself with are not named.

## When a card may be shown

`evidence.model.state` gives `READY` or `HELD` with the reasons. A card with a check is held until its definition
and its run break no rule, the check passes, and the tolerances are signed. A model assumption has nothing to run
and is ready when it is well formed.

A tolerance changes only in the check, through a reviewed commit, and the signature is given again.

## The cards today

Eight, on 15 December 2026. The seven with a check had their tolerances accepted by the owner that day, each with
the rule that sets it, what was measured to apply the rule and a source (`basis`, shown on the card); all eight
are ready. Two tolerances changed on signing and one comparison left its card:

- The calibration round trip went from 0.002 per year, 0.3bp and 0.05bp to 0.00001, 0.01bp and 0.001bp: ten times
  the rounding of what the calibration reports. Thirty-six runs returned no difference at that rounding.
- The simulated CVA and DVA went from 1.5% on 40,000 paths, which was 2.3 standard errors, to 1.1% on 160,000 paths
  in sixteen batches, which is three. The card now gives the standard error (0.37% and 0.35%).
- The cap card, when its tolerances were accepted, did not carry the comparison with QuantLib's pricer of a caplet on
  the compounded rate: that row was a 3% bound on an unexplained difference. It was reconciled the same day. The row
  had compared with a cap on each overnight fixing, which is another instrument; against a cap on the period's rate
  the engine was 0.7% to 3.2% of premium higher, all of it the option time (the middle of the period, against the
  published third). The owner then had the engine moved to the third and the reconciled row put on the card at
  0.001% of premium. What is left between the two is the day between a period's end and its last fixing, 0.02% to
  0.07% of premium, which the row allows for by the formula.

The rules: the same formula on the same inputs twice, a small multiple of the arithmetic's noise; a count that must
be nothing, nothing; a simulated figure against an exact one, three standard errors; a calibration given its own
output, ten times its rounding. Supervisory guidance on model risk asks for thresholds set in advance and gives no
figure (Federal Reserve SR 11-7, 2011, since reported replaced; the newer letter has not been read here).

| Card | Level | Measurements | Tolerance, and its rule |
|---|---|---|---|
| `par-swap-reprices-its-quote` | BENCHMARKED | 37: the 32 quoted tenors from one week to fifty years and the overnight deposit repriced by QuantLib on the engine's discount factors, and four par rates | 1e-6 bp; same formula twice (largest difference 2.6e-10 bp) |
| `hull-white-calibration-round-trip` | CLOSED_FORM_CHECK | 3: mean reversion, volatility and the fit's error, from vols the model made | 0.00001 per year, 0.01bp, 0.001bp; ten times the calibration's rounding |
| `cap-floor-against-bachelier` | BENCHMARKED | 21: value and the effect of a basis point of volatility on seven caps and floors, as priced and as booked, and four values against QuantLib's own pricer of the compounded rate | 0.001% of premium and 0.05% of vega as priced, 1e-6% and 0.0001% as booked; same formula twice |
| `schedule-dates-against-quantlib` | BENCHMARKED | 17: ten thousand generated schedules, by kind of date; 1,194 of them also against one call of QuantLib's schedule | nothing; a date agrees or does not |
| `cva-against-a-strip-of-swaptions` | BENCHMARKED | 2: simulated CVA and DVA of a swap against a strip of QuantLib swaptions | 1.1% of the QuantLib figure; three standard errors on 160,000 paths |
| `rates-follow-one-factor` | MODEL_ASSUMPTION | none | nothing |
| `floating-leg-telescopes` | PROVEN | 8: four floating legs against the first discount factor less the last, and four swaps at the par rate against nothing, with the engine (largest difference 4e-12 bp of notional) | 1e-8 bp of notional; same formula twice (largest difference 4e-12 bp) |
| `netting-never-increases-exposure` | PROVEN | 1: the engine's netted expected exposure against the sum of three separate ones, at every date of one simulation | 1e-6 USD; the arithmetic's noise on an inequality that is proved |

## The coverage matrix and the page

`backend/evidence/coverage.json` says, for nine products by eight measures (NPV, risk, exposure, CVA and DVA,
funding, capital, margin, collateral), what evidence there is for the figure: the comparisons against an
independent implementation, the workbooks that recompute it, the tests against a hand calculation, what the evidence
does not cover, and the cards that speak of it. It is written by hand and reviewed like code
(`backend/evidence/coverage.py` holds its rules; every test a cell names is looked up in the file it is said to be
in). A cell's kind is derived from what it lists: benchmarked, replicated, by hand, or not covered. A kind is not a
grade, and six cells whose strongest evidence reaches only part of the figure are marked "in part" with the part
named (a swap's theta; a digital-asset forward's NPV, exposure, CVA and DVA, and margin; the exposure of the other
option styles). Each cell also says in two plain sentences what
was checked and what was not, which is what a reader sees first; the tests are one press away. On 16 December 2026: 33
benchmarked, 37 replicated, 2 by hand, and none unchecked. The eleven that had nothing the day before were a
Bermudan's risk, exposure and adjustments and the risk, funding, margin and collateral adjustments of the option
styles; checking them found three faults in the engine (two are on the page with what they were worth; the third, a Bermudan's
margin 9 to 15 % low, is in its cell).

"Replicated" carries a limit of its own: the tests that evaluate a workbook's cells are skipped where the
spreadsheet library is not installed, and it is not installed in CI today.

The page is `/evidence` in the app (`frontend/src/components/docs/evidence/`). It reads one file,
`evidence.json`, written by `cd backend && python -m scripts.build_evidence`, which runs every card's check and
writes the matrix, the cards and each card's last run; the file is committed with the page, as the methodology's
pages are, because the hosted API has no QuantLib and runs no check. The unit suite fails when the file is not the
code's, and runs every check again and fails when a committed run is not what the check gives now
(`tests/test_evidence_coverage.py`). No API route, no table.

The page is open to everyone, with no account: its route stands outside the sign-in guard (`App.jsx`, `OpenPage`),
its content comes from no API (the app's own count of a page viewed is the one call made), and all it shows is in this repository. It is linked from the methodology's bar. It was the admin
role's until the cards' tolerances had been accepted; the card says "accepted by the maintainer", the role and not
a name. On a phone the matrix is a product to a line with its eight measures as squares, and a table of
measurements a row to a block: nothing is pushed sideways. A cell and a card link the files they name
(`coverage.files`, a card's modules and its check's sources) on the repository's main branch.

**What the work found** is on the page above the matrix (`backend/evidence/findings.py`): what was believed, what
was so, what changed, and what it was worth. The words are written by hand; the figures are measured when the
page's file is built, with the engine as it was and as it is, and the unit suite measures them again.

## What is not decided or not built

- **The page and the route.** No screen shows a card and no endpoint serves one.
- **Running a card in production.** QuantLib and the reference suite are development dependencies and are not
  installed on the hosted API. A benchmarked card can be run in a checkout and in CI today, and not from the
  hosted app. Whether the hosted API installs the reference, or shows the run its last build made, is open.
- **History of runs.** A run is not stored. A convergence chart over runs would need somewhere to keep them.
- **The CVA card's standard error.** The suite compares the simulated figure in percent of the reference. The
  standard error of the simulated figure has to be carried before the card can be shown.
- **A calibration's fit to a market.** How well Hull-White fits a market's swaption volatilities is a property of
  a model on a date, not a check of the code, and has no card yet.
- **A source that returns another product's rows.** A card takes what its sources return. That a source belongs
  to the card's product is read in review, not checked by the model.
- **Other currencies and products.** The cards cover the dollar reference curve and five calculations. The
  reference suite's other comparisons are not yet cards.
- **A proof.** None exists.
