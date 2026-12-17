# Market risk: ladder, VaR, stress, limits

Engine: `backend/risk/`; page: `RISK` next to P&L; settings and limits under `Configurations › Market Risk`.

## The ladder

For every live trade and every curve it is valued on, each tenor bucket's quotes are bumped +1bp and the trade is repriced on the as-of market through the production pricers. The result is key-rate IR01 by (curve, bucket); the buckets (0-1Y, 1-5Y, 5-10Y, 10Y+) are the same the P&L explain uses, so a day's rates P&L and the ladder speak the same language. Spot deltas (FX01 on a currency pair, CRY01 on a digital asset) are the pricers' PV for +1 % spot. Totals are in the reporting currency at the close. A 1bp move in every par quote is a slightly smaller move in zero rates, so the ladder total sits about 2 % below the trade ticket's IR01 (which bumps zero rates); both are correct, and the bucket values agree with a QuantLib rebootstrap to 0.05 % of DV01 (`backend/tests/reference/test_ref_greeks.py`).

**Delta and the rates on a digital asset.** The desk's names: `FX01` is the spot delta of a currency pair and `CRY01` that of a digital asset (PV for +1% spot). On a digital-asset trade `IR01` is the discounting curve's sensitivity alone and the forward basis's is `CRYBASIS01`, the value for +1bp a year on the basis (a long forward gains; it is the negative of the +1bp bump of the asset's rate, which the API still returns as `fund01`): the ladder keeps `{ASSET}_FUNDING` out of the IR01 totals and reports it beside them; on a currency pair both legs are rate curves and `IR01` is their sum.

**Vega.** A volatility surface the trade is valued on (`{PAIR}_VOL` for FX options, `{CCY}_SWVOL_ATM` for swaptions) is bumped +1 vol point (+1bp of normal vol) per tenor bucket, a swaption grid by expiry, and reported as vega by (surface, bucket), kept apart from the rate ladder; the page shows a VEGA card when the book carries one.

A booked European swaption is valued as the option everywhere on this page (VaR, stress, ladder): Bachelier on the OIS annuity at the day's ATM normal-vol grid read between its points (the nearest point until 17 December 2026); once expired it is the swap the exercise delivered, from our side, or nothing (`settlement/exercise.py`); expiry, strike, payer or receiver and bought or sold from the booked terms (the fixed leg's forward start, rate and direction for bookings older than November 2026, valued long). Until November 2026 it was valued as its underlying swap. A cap, floor or collar is a zero-participation float leg whose embedded caplets carry the value; the ticket's swaption delta is a forward delta with the curve DV01 shown beside it, and the ladder uses the curve bump. The ATM surface is a risk factor like the curves: a day's vol move reprices the option in VaR, the explain and the ladder.

## VaR: historical simulation by full revaluation

Risk factors are the curve quotes (par rates, in basis points, tenor by tenor), the spots (log returns) and the volatility surfaces (every quote: ATM, 25-delta risk reversal and butterfly per tenor on an FX surface; the swaption ATM grid point by point, in hundredths of a point). For every historical day *i* in the window, today's market is shifted by that day's observed changes and every live trade is repriced on it through the production pricers:

    P&L_i = Σ_trade [ NPV(trade, M + Δ_i) − NPV(trade, M) ] · fx

VaR at confidence *q* is the empirical *q*-quantile of the losses; expected shortfall is the mean loss beyond it; the horizon scales by √h. The curves and spots define the window: only days on which every one of them has an observation are used, and factors with no history are listed on the page, not dropped quietly. A volatility surface is a secondary factor: on a day it was observed its quotes move with the rest, on a day it was not (its history is shorter: the demo's surfaces date from November 2026) it is held still, and the page says how many of the window's days each surface covered. A tenor without its own history that day takes the average change of its bucket. The bootstrapped curves are cached per shifted market, so a day costs one bootstrap per curve and one valuation per trade; beyond a budget of valuations (60,000 per report) the full revaluation is skipped and the ladder VaR reported, with a note.

The ladder VaR is computed alongside as the linear comparison (with vega × the ATM move per bucket for the surfaces):

    P&L_i = Σ_curve Σ_bucket KR01[c,b] · Δ_i[c,b]  +  Σ_asset spot01[a] · r_i[a]

The difference between the two is the convexity and the inside-bucket curve shape that the ladder cannot see. The firm chooses the headline method (Configurations › Market Risk › VaR settings): full revaluation by default, the ladder when speed matters more.

Parameters (the firm's, set by the risk manager): confidence (0.99), secondary confidence (0.95), horizon (1 day), window (730 days), minimum observations (60; below it the page says the number is not meaningful).

## History

Risk-factor history is the demo's own: the rates history is made by the synthetic generator (`market_data/synthetic_rates.py`, a stated generator, no publisher's data), and spots are ECB reference FX rates and Coinbase daily closes. Each day's curve comes from the same generator as the live demo curve and is stored as the template account's snapshot, so the daily rebuild simply extends the series. `risk-backfill.yml` builds and fetches two years on dispatch. A backfill remakes every stored day of a rates curve (also a day before its window and a weekend's, which carries Friday's curve), but only over rows the demo wrote: a curve the desk holds rows of its own for (entered, imported or snapped from a feed) is left entirely as it is, and `GET /api/risk/history` counts those rows per curve (`own`). `POST /api/risk/history/backfill?replace_own=true` (two presses on the VaR settings page) replaces them too: every stored day of the five rates curves becomes the generator's, and the desk's rows are not kept. It is for the account that holds the rows (the template account) or an administrator; a firm's admin or the risk role, who may run the backfill, may not, and neither may the scheduler's secret. (The template's row of the current day is written by the daily rebuild in any case, whoever wrote it before.) The run is a background job; its result (`written`, `kept_own`, `replaced_own`) is read from `GET /api/risk/history` when it has finished.

**Volatility history.** No public source quotes implied vols, so the demo's surfaces are synthetic in shape and market-driven in level: each day the parametric surface's ATM is scaled by √(realised vol over the tenor's window ÷ realised vol over the whole series on file), from the stored spot series for an FX pair and from the 5Y par rate's bp changes for the swaption grid (`risk/vols.py`), clipped to [½, 2]; risk reversals and butterflies stay as quoted. The backfill writes these surfaces for every date it has a series for, and the daily rebuild's last step rewrites the day's surface the same way, so the series is one. Every such row is labelled. A desk with a real feed stores its own surfaces under the same ids and the VaR samples those instead.

**Digital assets from 9 November 2026.** The BTC, ETH and SOL surfaces are a venue's option marks (`market_data/deribit.py`), stored several times an hour; a built row never replaces one. The dates before the venue's first surface are rebuilt from it rather than from the parametric levels (the first venue surface carried back by the ratio of realised-vol scales, its risk reversals and butterflies held), so the series a VaR samples has no step on the day the source changed. That rebuild happens when the history backfill is next run; until then the earlier rows keep the old parametric level, which was some fourteen vol points higher for BTC, and a VaR window that contains the change samples it as one day's fall in vol. The VaR of a book with digital-asset options should be read with that in mind until the backfill has run.

**Funding and the forward.** With the venue's forward points in place a digital asset's value no longer depends on the stored flat funding rate, so that rate's history moves nothing in VaR; the forward points are not yet a VaR factor, so the basis between spot and forward carries no VaR. On the ladder CRYBASIS01 keeps its meaning under either: the bump of the asset's rate moves the points it implies, and the figure is its negative (`risk/sensitivities.py`).

## Stress

Named scenarios by full revaluation: every live trade is repriced on the shifted market and the P&L is the difference. Rates scenarios shift quotes in basis points, parallel or by tenor bucket; FX scenarios move the non-USD asset by a percentage (a USD-first quote such as USDJPY moves the other way); digital assets likewise. The catalogue: parallel ±25 and ±100bp, steepener and flattener (±25 short against long), USD ±10 %, digital assets ±30 %, and a combined risk-off (rates −50, USD +5 %, digital assets −30 %).

## Limits

A limit names a metric, a scope and a value. Metrics: `VAR_99_1D`, `VAR_95_1D`, `ES_99_1D`, `VAR_H`; `IR01`, `IR01:<curve>`, `KR01:<curve>:<bucket>`; `SPOT01:<asset>`; `NPV`; `STRESS:<scenario>`. Scope: the book total, a desk or a book (VaR, ES and stress are book-level in this foundation). Utilisation is |value| / limit; a warning at the configured level, a breach at 100 %. Limits are the firm's, set by the `risk` or `admin` role or a firm admin, and are evaluated on every member's book; breaches reach the home inbox after the daily run.

## Backtesting

Every stored P&L date is paired with the VaR that was standing the evening before (the latest stored risk report dated before it). An exception is a day whose loss exceeded that VaR. Three P&L measures can be tested: **clean** (the market P&L of the positions held at the previous close, which is what the VaR claims to cover), **hypothetical** (clean without carry) and **dirty** (everything, trading included). Over the window the exception count is read two ways:

- the Basel traffic light: the cumulative binomial probability of that many exceptions or fewer at the stated confidence, green below 95 %, yellow to 99.99 %, red beyond, which at 250 days and 99 % is the familiar 0-4 / 5-9 / 10+;
- Kupiec's proportion-of-failures test: LR = −2 ln[(1−p)^(n−x) p^x] + 2 ln[(1−x/n)^(n−x) (x/n)^x] against a chi-square with one degree of freedom, two-sided, so far too few exceptions is also a finding.

The 95 % VaR and the ladder VaR are backtested alongside the headline. Nothing new is stored; the test reads the two daily series (`pnl_daily`, `risk_daily`) and needs sixty paired days before it says anything and 250 to be read the usual way. `GET /api/risk/backtest?measure=clean&days=250`.

**Stress and vol.** A rate scenario moves the curves and leaves the vol surfaces alone; the two VOL scenarios move the FX surfaces' ATM rows by a number of points (a larger one for the digital assets' surfaces) and the swaption grid by bp of normal vol, every option repriced in full. A trade whose pricer cannot value the shifted market is listed under the scenario, not summed as zero.

## Roadmap for VaR

- Parametric (variance-covariance) VaR from the factor covariance, with the same ladder; a cross-check, not a replacement.
- Monte Carlo VaR on the calibrated HW1F and lognormal spot models the XVA engine uses (for a digital asset the ticket's XVA adds vol regimes, `docs/xva.md` §8b).
- Filtered historical simulation (EWMA / GARCH volatility scaling) so a calm window does not understate a stressed present.
- Stressed VaR on a chosen crisis window, and expected shortfall at 97.5 % with liquidity horizons in the FRTB sense.
- The smile's own moves (risk reversal and butterfly) on the ladder VaR; they are in the full revaluation already.
