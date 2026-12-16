# Glossary: the names on every screen

One set of names (rates per basis point, spot per 1 %), used by the ticket, the ladder, the P&L explain, the limits
catalogue, the methodology and the Excel replications. Keys are what the API returns; labels are
what the app shows.

## Sensitivities

| Key | Label | Meaning |
|---|---|---|
| `npv` | NPV | Present value in the trade's settlement currency (reports convert at the close). |
| `ir01` | IR01 | PV change for +1 bp on every rate curve the trade is valued on. On a digital asset: the discounting curve alone. |
| `ir01_disc` | IR01 DISC | +1 bp on the discount curve only. |
| `ir01_base` | IR01 BASE | +1 bp on the base-currency curve of a currency pair. |
| `crybasis01` | CRYBASIS01 | The change in value for +1 bp a year on a digital asset's forward basis (forward over spot, annualised), spot and the USD curve unchanged; a long forward gains. Reported beside IR01, never summed into it. The one name for this on every screen, report and Excel export. |
| `fund01` | (not shown) | +1 bp on a digital asset's funding rate: the same sensitivity with the other sign (`crybasis01` = −`fund01`). The API still returns the field, for readers written before 9 November 2026; nothing prints it. |
| `spot01` | FX01 / CRY01 | PV for +1 % spot: FX01 on a currency pair, CRY01 on a digital asset. `SPOT01:<asset>` in the limits catalogue. |
| `vega` | VEGA | PV for +1 vol point (FX, digital assets) or +1 bp of normal vol (swaptions, caps), by surface and bucket on the ladder. |
| `theta` | THETA | One calendar day's carry. |
| `gamma` | GAMMA | Dollar convexity to ±1 bp (rates) or spot gamma (options). |
| `kr01` | KR01 | Key-rate IR01 by curve and tenor bucket (0-1Y, 1-5Y, 5-10Y, 10Y+). |

Not used: DV01, PV01, delta-in-notional on the ladder.

## P&L explain steps (in order)

CARRY, CASH, one row per curve and bucket (discount, forecast, base), SPOT, POINTS, VOL (one row per
surface the trade is valued on), AMEND (terms changed in the window), RESIDUAL (shown, never spread).

## Products

| Key | Label | Where it prices |
|---|---|---|
| `IR_SWAP` | IR SWAP | `pricing/ir_swap.py` (structure VANILLA, OIS, BASIS, ZERO_COUPON, STEP_UP, AMORTIZING, ACCRETING) |
| `IR_SWAPTION` | SWAPTION | `pricing/swaption.py` (European), `pricing/bermudan.py` (Bermudan) |
| `INTEREST_RATE_CAP` / `_FLOOR` / `_COLLAR` | CAP / FLOOR / COLLAR | `pricing/cap_floor.py` as a zero-participation float leg with embedded caplets |
| `FX_SPOT`, `FX_FORWARD`, `NDF` | FX SPOT / FX FORWARD / NDF | `pricing/currency_forward.py` |
| `CRYPTO_FORWARD` | CRYPTO NDF | `pricing/crypto_forward.py` |
| `FX_OPTION` | FX OPTION | `pricing/fx_option.py`, `pricing/fx_exotic.py`; structure = style (EUROPEAN, AMERICAN, DIGITAL, BARRIER, DOUBLE_BARRIER, TOUCH) |
| `CRYPTO_OPTION` | CRYPTO OPTION | the FX option engine with the funding rate as the carry, cash-settled |

## Measures

| Term | Meaning |
|---|---|
| EE, ENE | Expected (negative) exposure per date, mean over paths of max(V − C − IM, 0). |
| PFE_q | The q-quantile of the exposure over paths (95, 97.5, 99 %). |
| EPE | Time average of EE over the first year. |
| EAD | SA-CCR exposure at default. |
| CVA, DVA, FCA, FBA, KVA, MVA, ColVA | The valuation adjustments: credit, debit, funding cost, funding benefit, capital, margin, collateral; costs negative, benefits positive. |
| FVA | The funding valuation adjustment: FCA + FBA. Until 0.41.0 the name was used for the cost alone. |
| VaR, ES | Historical-simulation loss quantile and the mean loss beyond it, one day, 99 % (95 % secondary). |
| MPoR | Margin period of risk: 10 business days bilateral, 5 on chain. |

## Capital (docs/capital.md)

- **Collateral regime** — a CSA plus the eligible collateral set, the compositions posted and received, and three labelled switches (close-out enforceability, IM eligibility state, margin period of risk). Derives a regulatory CSA and an economic CSA.
- **Regulatory CSA / economic CSA** — the collateral the rules recognise at its haircut (feeds SA-CCR, CVA capital, leverage) / what is exchanged (feeds CVA, DVA, FCA, FBA, MVA).
- **SA-CCR** — Basel CRE52 exposure at default: 1.4 × (RC + multiplier × add-on), the add-on by asset class and hedging set.
- **K_CCR, K_CVA** — 8 % × RW × EAD; the reduced basic-approach CVA capital (MAR50.14–50.16). Both legs feed KVA.
- **Leverage exposure** — 1.4 × (RC with only cash VM + add-on), LEV30.
- **HQLA of IM** — the liquidity value of the margin posted by level (LCR30).
- **Quote advantage** — a regime's cost against the first column as a running (over the annuity) or upfront spread of notional, bp.
