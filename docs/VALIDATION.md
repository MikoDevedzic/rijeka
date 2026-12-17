# Independent model validation

Rijeka's numbers are only worth what an outsider can reproduce. This page is the
standing invitation to reproduce them, and the record of what has been found.

## What a validator does

Pick a product. Rebuild its default trade **independently** — your own code, a
spreadsheet, QuantLib, anything that is not Rijeka — from the same market data
(the Excel export on the Methodology tab carries the snapshot and the
bootstrapped discount factors) and compare with the engine's value and risk.
Then try to break it: off-market strikes, stubs, step-ups, negative rates,
weekends, long tenors. File what you find.

The methodology you are testing against is written down in
[`docs/methodology/rijeka_methodology.pdf`](methodology/rijeka_methodology.pdf),
with the module named in every section.

## Reference checks

Before an outsider does it, QuantLib does. `backend/tests/reference/` reprices every product in
[QuantLib](https://www.quantlib.org) (pinned in `backend/requirements-dev.txt`) on a frozen USD SOFR
snapshot, on every commit, in CI:

- **Replica:** QuantLib on Rijeka's own discount factors and stated conventions (QuantLib's own
  schedule generator, an overnight index that compounds exactly like Rijeka's projection, the same
  Hull-White parameters). These must agree to rounding: curve repricing, swaps (spot, forward, amortising,
  step-up, stubs, month-end roll, payment lag over a holiday, zero coupon), FX and crypto forwards,
  European swaptions, caps and floors, FX options (Garman-Kohlhagen and the smile; American, digital, barrier, double barrier and touch against their QuantLib engines), Bermudans under Hull-White, the Jamshidian closed form,
  exposure paths (martingale, swaption and caplet at expiry), DV01.
- **Convention:** QuantLib's own bootstrap and market SOFR conventions, and alternative definitions of a
  sensitivity. (The cap's comparison with QuantLib's compounded-rate caplet pricer is no longer one of these: the
  engine uses the same option time, and the row allows for the one day between the period's end and its last fixing.) Reported with the cause, bounded by a tolerance.

Every comparison has a tolerance; a difference that grows past it fails the build. Run it and print the table:

```bash
cd backend && pip install -r requirements-dev.txt
python -m pytest tests/reference -q
python -m tests.reference.report --summary
```

The table, the tolerances and the conventions behind every non-zero difference are in the methodology,
section "Independent reference: QuantLib". The inputs are a public-data curve rebuild and synthetic
vols: a clean comparison says the engine computes what the methodology says, not that the demo market
is a live mark. A reference check that fails is a finding like any other, and is filed the same way.

## How a finding is filed

Open a [validation finding](https://github.com/MikoDevedzic/rijeka/issues/new?template=validation_finding.yml). The findings of the November 2026 QuantLib validation that are still open are issues [#31](https://github.com/MikoDevedzic/rijeka/issues/31) to [#36](https://github.com/MikoDevedzic/rijeka/issues/36), with the `validation` label.
The template asks for the product, the test, the expected value and how you got
it, the observed value, and a severity:

| Severity | Meaning |
|---|---|
| **S1** | Wrong sign, wrong order of magnitude, or a formula that is not what the methodology says |
| **S2** | Material difference (more than 1bp of rate or 0.5% of premium) with a clear cause |
| **S3** | Small difference traceable to a convention (day count, roll, interpolation) |
| **S4** | Documentation gap: the code is right but the document does not say what it does |

Every finding is answered in public. A confirmed finding is fixed with a test
that pins it, or recorded as a known limitation in the methodology document,
and the issue is closed with a link to the commit. The open and closed list is
shown on the Methodology tab of the application.

## What a validator gets

- Named sign-off in the product's validation report and in the methodology
  document's acknowledgements, if you want it.
- A line in [CONTRIBUTORS.md](../CONTRIBUTORS.md) and in the changelog entry of
  the fix, for a finding that is confirmed.

No money changes hands: validators are not paid, for a finding or for a clean
bill of health.

## Current status by product

| Product | Engine | Independent validation |
|---|---|---|
| IRS / OIS | `pricing/ir_swap.py` | QuantLib on every commit (89 comparisons: NPV, DV01, par rates, a seasoned period, the period dates and the value of fourteen schedules under a roll or an accrual convention, and ten thousand schedules drawn at random, 1.7 million dates, none differing from QuantLib's); open for re-validation on the period-end discounting item |
| European swaption | `pricing/swaption.py` | QuantLib on every commit (33 comparisons: price, vega, delta against a curve bump); open |
| Cap / floor | `pricing/cap_floor.py` | QuantLib on every commit (15 comparisons: price, vega against a replica); open |
| SABR surface | `pricing/sabr.py` | internal fit diagnostics only; **validator wanted** |
| Bermudan swaption (Hull-White, fitted to the surface at its exercise dates) | `pricing/bermudan.py` | QuantLib's finite-difference engine on every commit (60 comparisons: price, its European, vega, IR01, theta); exposure, exercises, charges, capital and margin against a lattice written apart from the engine (`tests/test_bermudan_paths.py`); Excel replication by another method; open findings: no exercise is recorded on a booked trade; **validator wanted** |
| HW1F calibration | `pricing/calibration.py` | Jamshidian check 0.01%; **validator wanted** |
| XVA under CSA | `pricing/xva_engine.py`, `pricing/csa.py`, `pricing/hw1f_mc.py` | parity with legacy loop; Excel replication `xva_rates` rebuilds the Hull-White paths, the CSA and the waterfall from the engine's draws, with the calibration shown and a live Monte Carlo mode; since 0.52.0 a swap's expected exposure, and since 0.53.0 its unilateral CVA and DVA, against strips of QuantLib swaptions (reference suite); ORE 1.8.17's printed figures for eleven trades (swaps, one margined, European and Bermudan swaptions, a cap, a floor, a currency forward and option) on every commit, at 20,000 paths: exposure at each weekly date, CVA and DVA (`tests/reference/test_ref_ore.py`); on 120,000 paths by hand every CVA within 0.8 % of ORE's and every DVA within 1.2 %, but a Bermudan receiver's DVA, 5.7 % under on a small figure, where a separate lattice stands nearer ours; **validator wanted** |
| FX spot / forward / NDF (G10) | `pricing/currency_forward.py` | interest-rate parity, each currency on its own OIS curve; demo accounts discount non-USD currencies flat at a policy rate and say so; EURUSD Excel replication; XVA replication `xva_fx` rebuilds the lognormal exposure paths from the engine's draws, the surface vol at the forward's tenor, the CSA and the waterfall; **validator wanted** |
| Crypto NDF (BTC/ETH/SOL) | `pricing/crypto_forward.py` | S1 finding 2026-10-28: the first Excel replication had the discount-factor ratio inverted (forward below spot at positive USD rates); the engine's parity test caught it, workbook, engine and methodology corrected the same day; XVA replication `xva_crypto` on the same forward engine, the digital asset's IM weight labelled as an assumption. Open for independent re-validation; **validator wanted** |
| FX option (European) | `pricing/fx_option.py`, `pricing/fx_vol.py` | QuantLib replica rows for value and delta, repriced Greeks bounded against the analytic ones; the smile reproduces its quotes; Excel replication; **validator wanted** |
| FX option styles (American, digital, barrier, double barrier, touch) | `pricing/fx_exotic.py` | each against its QuantLib engine (QD+ and Leisen–Reimer, analytic digital, barrier, double barrier, digital-American and double-barrier-binary); Excel replications for every style but American; open findings [#32](https://github.com/MikoDevedzic/rijeka/issues/32) flat smile vol across the barrier, [#33](https://github.com/MikoDevedzic/rijeka/issues/33) grid monitoring on the exposure paths |
| Crypto option (BTC/ETH/SOL, every style) | `pricing/fx_option.py`, `pricing/fx_exotic.py` | the FX option engine with the funding rate as the carry; QuantLib rows at crypto parameters (vanilla, cash digital, up-and-out with rebate, one-touch, double no-touch); Excel replications (European with the engine's values; the styles); **validator wanted** |
| Market risk: VaR, stress, backtest | `risk/var_full.py`, `risk/stress.py` | historical simulation by full revaluation; vol surfaces as factors since 2 Nov 2026 ([#30](https://github.com/MikoDevedzic/rijeka/issues/30) closed); backtest reads the stored series; **validator wanted** |
| Initial margin estimate / SA-CCR | `pricing/xva_engine.py` | trace workbook; **validator wanted** |
| Crypto NDF / NDO | `methodology/replicate.py` | formulas only; **validator wanted** |
| Registry contract | `chain/src/TradeConfirmationRegistry.sol` | 16 Foundry tests, Sourcify-verified; **external audit wanted before mainnet** |

## Work with us

Specific asks get answers, so here are the specific asks. Write to
**miko@rijeka.app** with the word in the subject.

- **VALIDATE** — any row above marked *validator wanted*. Start with the issue
  for that product.
- **AUDIT** — a Solidity reviewer for the registry contract before mainnet.
- **QUANT** — FX options and CDS for Phase 2, each a bounded piece of work with
  its own validation report.
- **TEACH** — a university or graduate programme that wants to use the desk
  in a course: write, and say what the course needs.
- **DATA** — an openly licensed curve and vol set for teaching, so no classroom
  depends on a terminal seat.

Nothing here is an offer of employment or equity.
