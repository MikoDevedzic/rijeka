"""The XVA replication for an FX or digital-asset forward: the lognormal forward Monte Carlo, the CSA, the
waterfall and the vol calibration, cell by cell. The sibling of xva_workbook.py (the swap).

    Model        the trade, the forward as the ticket priced it, DF_q(T) and the quote zero, the monthly grid, each step's vol, V(0)
    Calibration  the pair's surface as quoted (tenor, ATM, RR25, BF25), the interpolation to the forward's
                 tenor and the smile fixed point at K = F, exactly as pricing/fx_vol.vol_at does it; or the
                 engine's default when the account has no surface for the pair
    Normals      the engine's own standard normals, and the margin-period bridge draws, as values
    Paths        Z (ENGINE: the values above; LIVE: NORMSINV(RAND())), ΣZ, W, F_t, V
    Exposure     the CSA (a preset, or the terms you set), V lagged by the margin period, the collateral, the
                 residual, EE / ENE / PFE / IM per step; the IM from the spot sensitivity and the pair's weight
    Waterfall    survival, CVA, DVA, FCA, FBA, SA-CCR EAD, KVA, MVA, ColVA, step by step, and the totals
    Convergence  the running mean of EE at one date against path count, with ±2 standard errors
    Engine       what the engine computed on the same draws, per CSA preset (for the Checks)

ENGINE mode reproduces pricing/fx_xva.forward_xva to rounding (the Checks sheet says so); LIVE mode re-rolls
the simulation on every recalculation. An 18-month forward on a monthly grid at 200 paths is a small book.

The grid. A ticket of a year or less runs weekly steps in the app (pricing/fx_xva.exposure_grid, 0.28.0); this book
runs the same engine on monthly steps (GRID_PER_YEAR, the grid of a ticket beyond a year), so that a margin period
lies inside one step and the book stays small. The arithmetic is the same on either grid; that the two grids agree
is tested on the engine itself (tests/test_exposure_grid.py), not here."""
from __future__ import annotations

from datetime import date, timedelta

from openpyxl.styles import PatternFill
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter as L

from methodology.xva_workbook import hazard_cells
from methodology import workbook as W
from pricing.csa import CSA, BUSINESS_DAYS_PER_YEAR, MPOR_FLOOR_BILATERAL_BD, MPOR_FLOOR_CLEARED_BD
from pricing.currency_forward import price_currency_forward
from pricing.fx_vol import TENOR_YEARS, lookup_vol, parse_surface, vol_at
from pricing.fx_xva import ForwardXvaInput, OptionXvaInput, default_vol_pct, exposure_grid, forward_xva, is_crypto, option_xva, saccr_rows
from pricing.sa_ccr import SUPERVISORY
from pricing.xva_engine import IM_CONFIDENCE
from pricing.xva_engine import ALPHA, CAP_R, SF_IR

N_PATHS, MONTHS, DIRECTION = 200, 18, "BUY"
# An eighteen-month forward (0.63.0; six months until then). A ticket of up to a year runs weekly steps and one
# beyond a year monthly steps (pricing/fx_xva.exposure_grid): at eighteen months the ticket's own grid is the
# monthly one this book is written on (a margin period inside one step), so the book is the ticket's run, not the
# same engine on another grid.
PRESETS = ("UNCOLLATERALISED", "BILATERAL", "ON_CHAIN")
DEFAULT_PRESET = "BILATERAL"
SMILE_ITERATIONS = 8          # pricing/fx_vol.vol_at's fixed point

# The two cases: the currency pair (EUR discounted flat at its policy rate, as the forward book does) and the digital
# asset (its funding rate as the base rate). Same formulas, different labels and weights.
XVA_FX_CASE = dict(pair="EURUSD", base="EUR", quote="USD", spot=1.1133, base_rate=0.025, notional=10_000_000.0, spot_fmt="0.00000", mtm_fmt="#,##0",
                   base_rate_label="EUR rate (cont., p.a., flat)", delta="FX01", sf_basis="SA-CCR, foreign exchange class (CRE52.72)",
                   rate_note="EUR is discounted flat at the yellow rate because the hosted demo carries no EUR OIS curve; on a desk DF_EUR comes from the €STR curve.",
                   title="XVA on an FX forward: lognormal forward, surface vol, CSA, waterfall")
XVA_CRYPTO_CASE = dict(pair="BTCUSD", base="BTC", quote="USD", spot=65_000.0, base_rate=0.03, notional=10.0, spot_fmt="#,##0.00", mtm_fmt="#,##0",
                       base_rate_label="BTC funding rate (cont., p.a.)", delta="CRY01", sf_basis="SA-CCR, the cryptoasset class of a Group 2a asset (SCO60.98)",
                       rate_note="The funding (lending or staking) rate is the digital asset's base rate: F = S·e^(−r_c·T)/DF_USD, the cash-and-carry forward.",
                       title="XVA on a crypto NDF: lognormal forward, surface vol, CSA, waterfall")
# The option books (0.63.0): a European call on the same pair and size, bought, struck at the forward, eighteen months.
OPTION_TYPE = "CALL"
XVA_FX_OPTION_CASE = dict(XVA_FX_CASE, option=True, title="XVA on an FX option: the option valued on every path, CSA, waterfall")
XVA_CRYPTO_OPTION_CASE = dict(XVA_CRYPTO_CASE, option=True, title="XVA on a crypto NDO: the option valued on every path, CSA, waterfall")


# ── the engine's own numbers ──────────────────────────────────────────────────

def settlement_date(val: date, pair: str = "EURUSD", months: int = MONTHS) -> date:
    """The settlement date of the book's forward, as a ticket takes a tenor: from the pair's spot date, by its calendar."""
    from pricing import tenor_dates
    return tenor_dates.forward_date(pair, val, f"{months}M")


def surface_for(mkt, pair: str) -> list:
    return list((mkt.fx_vol_quotes if pair == "EURUSD" else (mkt.vol_quotes_by_pair or {}).get(pair)) or [])


def forward_inputs(mkt, case: dict) -> dict:
    """The book's forward as the XVA route takes it: the engine's input (ForwardXvaInput) and where it came from.

    With an account (api/routes/methodology.market_for hands the ticket's own reading in `mkt.fx_tickets`): the
    forward priced by the ticket's route from the pair's stored spot, curves and points, and its surface as the
    route reads it: exactly what POST /api/xva/currency simulates for this trade. Without one (a test market): the
    same trade priced here from the case's spot and flat base rate, carried from the pair's spot date, with the
    market's surface if it has one. Either way the paths step the surface's ATM term structure (the ticket's
    SURFACE mode) where there is a surface, and hold the engine's default vol flat where there is none."""
    val = mkt.valuation_date
    pair = case["pair"]
    tk = (getattr(mkt, "fx_tickets", None) or {}).get(pair)
    if tk:
        inp = tk["inp"]
        src = (inp.vol_source or "desk input") if inp.vol_pct is not None else f"the engine's default {default_vol_pct(pair):g}% flat (no {pair}_VOL surface saved; pricing/fx_vol.DEFAULT_VOL_PCT)"
        return {"inp": inp, "pillars": list(inp.pillars or []), "settle": tk["settle"], "vol_source": src, "ticket": True, "spot": float(inp.spot or case["spot"])}
    from pricing import tenor_dates
    T = settlement_date(val, pair)
    sd = None if is_crypto(pair) else tenor_dates.spot(pair, val)
    r = price_currency_forward(base_currency=case["base"], quote_currency=case["quote"], base_notional=case["notional"], forward_rate=None,
                               spot=case["spot"], valuation_date=val, settlement_date=T, quote_curve=mkt.curve, base_rate=case["base_rate"], direction=DIRECTION,
                               spot_date=sd)
    pillars = parse_surface(surface_for(mkt, pair))
    if pillars:
        vol_pct = vol_at(pillars, r.t, r.forward, r.forward) * 100.0
        src = f"the account's {pair}_VOL surface, the smile vol at K = F for {r.t:.3f}y ({'ATM/RR25/BF25' if any(p.smile for p in pillars) else 'ATM only'} at {len(pillars)} tenors)"
    else:
        vol_pct, src = None, f"the engine's default {default_vol_pct(pair):g}% flat (no {pair}_VOL surface saved; pricing/fx_vol.DEFAULT_VOL_PCT)"
    inp = ForwardXvaInput(pair=pair, base_notional=case["notional"], forward=r.forward, strike=r.forward_rate, t_years=r.t, df_quote_t=r.df_quote,
                          quote_zero=r.quote_rate, direction=DIRECTION, vol_pct=vol_pct, spot01=r.spot01, vol_source=src, spot=case["spot"],
                          pillars=pillars or None)
    return {"inp": inp, "pillars": pillars, "settle": T, "vol_source": src, "ticket": False, "spot": case["spot"]}


def option_dates(val: date, pair: str = "EURUSD", months: int = MONTHS) -> dict:
    """The expiry and settlement dates of the book's option, as a ticket takes a tenor (pricing/tenor_dates.option_date)."""
    from pricing import tenor_dates
    return tenor_dates.option_date(pair, val, f"{months}M")


def option_inputs(mkt, case: dict) -> dict:
    """The book's option as the XVA route takes it in its FLAT vol mode: the engine's input (OptionXvaInput), the
    ticket's price of it, and where they came from.

    With an account (api/routes/methodology.market_for hands the ticket's own reading in `mkt.fx_option_tickets`):
    the option priced by the ticket's route from the pair's stored spot, curves, points and surface: exactly what
    POST /api/xva/currency-option simulates for this trade with vol_mode FLAT. Without one (a test market): the same
    trade priced here from the case's spot and flat base rate, the vol by the ticket's own lookup
    (pricing/fx_vol.lookup_vol) on the market's surface, or the pair's default level where it has none."""
    val = mkt.valuation_date
    pair = case["pair"]
    pillars = parse_surface(surface_for(mkt, pair))
    tk = (getattr(mkt, "fx_option_tickets", None) or {}).get(pair)
    if tk:
        inp = tk["inp"]
        return {"inp": inp, "pillars": pillars, "expiry": tk["expiry"], "settle": tk["settle"], "vol_source": tk["vol_source"], "ticket": True,
                "spot": float(inp.spot), "npv": float(tk["npv"])}
    from pricing import tenor_dates
    from pricing.fx_exotic import ExoticSpec
    from pricing.fx_option import price_fx_option
    d = option_dates(val, pair)
    crypto = is_crypto(pair)
    sd = None if crypto else tenor_dates.spot(pair, val)
    r = price_currency_forward(base_currency=case["base"], quote_currency=case["quote"], base_notional=case["notional"], forward_rate=None,
                               spot=case["spot"], valuation_date=val, settlement_date=d["settlement"], quote_curve=mkt.curve, base_rate=case["base_rate"],
                               direction="BUY", spot_date=sd)
    t_e, t_s = (d["expiry"] - val).days / 365.0, (d["settlement"] - val).days / 365.0
    vol, _tier, note = lookup_vol(surface_for(mkt, pair) or None, pair, t_e, r.forward, r.forward)
    q = price_fx_option(base_currency=case["base"], quote_currency=case["quote"], base_notional=case["notional"], option_type=OPTION_TYPE, strike=r.forward,
                        spot=case["spot"], forward=r.forward, df_quote=r.df_quote, valuation_date=val, expiry_date=d["expiry"], settlement_date=d["settlement"],
                        vol=vol, direction=DIRECTION, spot_date=sd)
    inp = OptionXvaInput(pair=pair, base_notional=case["notional"], spot=case["spot"], forward=r.forward, t_expiry=t_e, t_settle=t_s, df_quote_t=r.df_quote,
                         quote_zero=-np.log(max(r.df_quote, 1e-12)) / max(t_s, 1e-9), vol=float(vol), spec=ExoticSpec("EUROPEAN", OPTION_TYPE, strike=r.forward),
                         direction=DIRECTION, spot01=float(q.spot01 or 0.0), vol_source=note, pillars=None)
    inp.quote_zero = float(inp.quote_zero)
    return {"inp": inp, "pillars": pillars, "expiry": d["expiry"], "settle": d["settlement"], "vol_source": note, "ticket": False, "spot": case["spot"], "npv": float(q.npv)}


def engine_runs(fi: dict) -> dict:
    """The simulation on the workbook's trade (seed 42), and the waterfall under each CSA preset (bridge seed 43)."""
    noise: dict = {}
    runs = {}
    option = hasattr(fi["inp"], "spec")
    for preset in PRESETS:
        csa = CSA.from_request({"preset": preset})
        wf, meta = (option_xva if option else forward_xva)(fi["inp"], csa, n_paths=N_PATHS, seed=42, noise_out=noise, waterfall_rng=np.random.default_rng(43))
        runs[preset] = (csa, wf, meta)
    steps, dt = exposure_grid(fi["inp"].t_settle if option else fi["inp"].t_years, getattr(fi["inp"], "grid_per_year", None))
    extra = {}
    if option:
        # the book's sheets are written for an expiry inside the last step (a settlement a few days after it): every
        # earlier date is valued by the closed form, the last one is the payoff
        if int(noise["i_exp"]) != steps - 1:
            raise W.DoesNotFit("the option workbook is written for an expiry inside the grid's last step")
        row = saccr_rows([fi["inp"]])[0]
        if noise.get("xi_exp") is None:
            raise W.DoesNotFit("the option workbook is written for an expiry before the last grid date, inside the last step")
        gap = fi["inp"].t_settle - fi["inp"].t_expiry
        if any(runs[p][0].mpor_years <= gap for p in ("BILATERAL", "ON_CHAIN")):
            raise W.DoesNotFit("the option workbook is written for a margin period longer than the days from expiry to settlement")
        extra = {"xi_exp": noise["xi_exp"], "om_exp": np.asarray(noise["om_exp"], dtype=float), "f_exp": noise["f_exp"],
                 "w_exp": (fi["inp"].t_expiry - (steps - 1) * dt) / dt,
                 "r_b": float(noise["r_b"]), "s_t": noise["s_t"], "v_paths": runs[DEFAULT_PRESET][2]["_paths"], "sup_delta": float(row.delta),
                 "sup_vol": float(SUPERVISORY["CRYPTO" if is_crypto(fi["inp"].pair) else "FX"]["vol"])}
    if abs(dt - 1.0 / 12.0) > 0.01:
        raise W.DoesNotFit("the workbook is written on monthly steps: its forward must run beyond a year")
    # a digital asset's vol regimes (pricing/vol_regimes): the variance each step accumulated on each path, as a
    # multiple of σ²Δ, and the share of it that came before the date a margin period earlier, for each preset's period
    ck, u, omega = noise.get("clock"), None, {}
    if ck is not None:
        from pricing.vol_regimes import share_before, step_variance
        u = step_variance(ck)
        for preset in ("BILATERAL", "ON_CHAIN"):
            if runs[preset][0].mpor_years >= dt:
                raise W.DoesNotFit("the workbook's bridge is written for a margin period shorter than a grid step")
            w = 1.0 - runs[preset][0].mpor_years / dt
            omega[preset] = np.stack([share_before(ck, k, w) for k in range(steps)], axis=1)
    return {"noise": noise, "runs": runs, "T": steps, "dt": dt, "sigma": float(noise["sigma"]), "v0": float(runs[DEFAULT_PRESET][2]["v0"]),
            "sv": [float(x) for x in noise["step_vols"]],
            "u": u, "omega": omega, "regimes": runs[DEFAULT_PRESET][2].get("vol_regimes"),
            "sf": SUPERVISORY["CRYPTO" if is_crypto(fi["inp"].pair) else "FX"]["sf"], "im_basis": runs[DEFAULT_PRESET][2]["im_basis"], **extra}


# ── helpers ──────────────────────────────────────────────────────────────────

def _names(wb, mapping: dict[str, str]):
    from openpyxl.workbook.defined_name import DefinedName
    for name, ref in mapping.items():
        sheet, addr = ref.split("!")
        col = "".join(ch for ch in addr if ch.isalpha()); row = "".join(ch for ch in addr if ch.isdigit())
        wb.defined_names[name] = DefinedName(name, attr_text=f"'{sheet}'!${col}${row}")


def _DF(date_ref: str) -> str:
    from methodology.replicate import DF
    return DF(date_ref)


def _block(ws, top, n_rows, T, fn, fmt="#,##0.00", label=""):
    """A paths × steps block: header row at `top`, path rows beneath; fn(path_index, step, row, col) -> formula/value."""
    ws.cell(row=top, column=1, value=label).font = W.F_SECTION
    W.header(ws, top + 1, ["path \\ step"] + [str(j) for j in range(1, T + 1)])
    for p in range(n_rows):
        r = top + 2 + p
        ws.cell(row=r, column=1, value=p + 1)
        for j in range(1, T + 1):
            c = ws.cell(row=r, column=1 + j, value=fn(p, j, r, 1 + j)); c.number_format = fmt
    return top + 2, top + 1 + n_rows        # first and last path row


def _lin(T: str, xs: str, ys: str) -> str:
    """pricing/fx_vol._lin in one cell: linear in time between the sorted points, flat beyond them."""
    i = f"MATCH({T},{xs},1)"
    return (f"IF({T}<=INDEX({xs},1),INDEX({ys},1),IF({T}>=INDEX({xs},ROWS({xs})),INDEX({ys},ROWS({xs})),"
            f"INDEX({ys},{i})+({T}-INDEX({xs},{i}))/(INDEX({xs},{i}+1)-INDEX({xs},{i}))*(INDEX({ys},{i}+1)-INDEX({ys},{i}))))")


# ── the sheets ───────────────────────────────────────────────────────────────

def _model_sheet(wb, mkt, case, fi, eng):
    inp, T = fi["inp"], eng["T"]
    base, quote = case["base"], case["quote"]
    ws = wb.create_sheet("Model")
    ws["A1"] = "THE LOGNORMAL FORWARD UNDER THE T-FORWARD MEASURE"; ws["A1"].font = W.F_TITLE
    ws["A2"] = ("F_t = F_(t−1)·exp(−½σ_k²Δ + σ_k·√Δ·Z), driftless under the settlement-date forward measure, stepped on the monthly grid at each step's own vol (the surface's "
                "ATM term structure; one vol where the pair has no surface); V(t) = side·N·(F_t − K)·DF_q(t,T) with DF_q(t,T) = DF_q(0,T)/DF_q(0,t) and DF_q(0,t) = e^(−r_q·t) on the "
                "flat quote zero to T (the engine's own proxy for the curve between today and settlement). The forward, its discount factor and its spot sensitivity are "
                + ("the ticket's own (POST /api/currency/forward/price for this trade on the account's market)" if fi["ticket"] else "priced here from the spot and the rate below, carried from the pair's spot date")
                + ": the forward's own derivation is the forward workbook's."); ws["A2"].font = W.F_SUB
    took = "the ticket's" if fi["ticket"] else "as priced for this book"
    rows = [("Pair", case["pair"], "@", False, None),
            (f"Spot S ({quote} per {base}): the SA-CCR notional is N·S", fi["spot"], case["spot_fmt"], True, None),
            (f"Notional N ({base})", inp.base_notional, "#,##0.####", True, None),
            (f"Side (BUY {base} = +1, SELL = −1)", 1 if str(inp.direction).upper() == "BUY" else -1, "0", True, None),
            ("Settlement date", fi["settle"], "yyyy-mm-dd", False, None),
            ("T to settlement (ACT/365)", "=(B8-ValDate)/365", "0.000000", False, inp.t_years),
            (f"DF_q(0,T), {took}: the quote currency's discount factor to the date the forward is read at", float(inp.df_quote_t), "0.00000000", False, None),
            ("DF_q to the settlement date from this book's curve, log-linear (for comparison: a forward that fixes before it settles is read a day earlier)", f"={_DF('B8')}", "0.00000000", False, None),
            ("Forward points F₀ − S", "=B13-B5", case["spot_fmt"], False, None),
            (f"Forward F₀ ({quote} per {base}), {took}", float(inp.forward), case["spot_fmt"], False, None),
            (f"Strike K ({quote} per {base})", "=B13" if abs(inp.strike - inp.forward) < 1e-15 else float(inp.strike), case["spot_fmt"], True, None),
            (f"r_q, {took}: the flat quote zero between today and settlement", float(inp.quote_zero), "0.000000%", False, None),
            ("σ (decimal; from the Calibration sheet): the vol the run reports, and the one vol of every step where the pair has no surface", "=Calibration!B5", "0.0000%", False, eng["sigma"]),
            ("Steps = max(2, ceiling(12·T)) (a value: it sizes the sheets)", T, "0", False, None),
            ("Δ = T/steps (years per step)", "=B9/B17", "0.00000000", False, eng["dt"]),
            ("Paths", N_PATHS, "0", False, None),
            ("Mode (ENGINE: the engine's draws; LIVE: Excel re-rolls)", "ENGINE", "@", True, None),
            (f"Quote notional N·F₀ ({quote})", "=B6*B13", "#,##0.00", False, abs(inp.base_notional * inp.forward)),
            (f"{case['delta']}, {took}: PV for +1 % spot", float(inp.spot01 or 0.0), "#,##0.00", False, None),
            ("V(0) = side·N·(F₀ − K)·DF_q(0,T)", "=B7*B6*(B13-B14)*B10", "#,##0.00", False, eng["v0"]),
            ("Steps the engine takes beyond a year: MAX(2, ROUNDUP(12·T, 0))", "=MAX(2,ROUNDUP(12*B9,0))", "0", False, float(T))]
    for i, (label, v, fmt, inp_, engv) in enumerate(rows, 4):
        ws.cell(row=i, column=1, value=label)
        c = ws.cell(row=i, column=2, value=v); c.number_format = fmt
        if inp_:
            c.fill = W.FILL_IN
        if i in (10, 13, 15, 22):
            c.fill = W.FILL_RJ                                   # the engine's inputs: the forward as it was priced
        if engv is not None:
            e = ws.cell(row=i, column=3, value=float(engv)); e.fill = W.FILL_RJ; e.number_format = fmt
            W.check(wb, "Model", label.split(" (")[0].split(":")[0], f"B{i}", f"C{i}", 1e-9 if i not in (16, 23) else 1e-8)
    ws["C3"] = "engine"; ws["C3"].font = Font(color=W.MUTED)
    W.dropdown(ws, "B20", ["ENGINE", "LIVE"])
    _names(wb, {"Spot": "Model!B5", "Nbase": "Model!B6", "Sgn": "Model!B7", "Settle": "Model!B8", "Tyrs": "Model!B9", "DFqT": "Model!B10",
                "F0": "Model!B13", "Kfx": "Model!B14", "Rq": "Model!B15", "Sigma": "Model!B16", "Nsteps": "Model!B17", "Dt": "Model!B18", "Npaths": "Model!B19",
                "Mode": "Model!B20", "NotlQ": "Model!B21", "Spot01": "Model!B22", "V0": "Model!B23"})
    ws["A26"] = "THE GRID"; ws["A26"].font = W.F_SECTION
    W.header(ws, 27, ["k", "t = k·Δ", "date (valuation + round(t·365), as the engine counts; a value)", "DF_q(0,t) = e^(−r_q·t)", "DF_q(t,T) = DF_q(0,T)/DF_q(0,t)", "σ_k: the vol of the step that ends at t_k (Calibration sheet)"])
    r0 = 28
    for k in range(T + 1):
        r = r0 + k
        ws.cell(row=r, column=1, value=k)
        ws.cell(row=r, column=2, value=f"=A{r}*Dt").number_format = "0.000000"
        c = ws.cell(row=r, column=3, value=mkt.valuation_date + timedelta(days=int(round(k * eng["dt"] * 365.0)))); c.number_format = "yyyy-mm-dd"; c.fill = W.FILL_RJ
        ws.cell(row=r, column=4, value=f"=EXP(-Rq*B{r})").number_format = "0.00000000"
        ws.cell(row=r, column=5, value=f"=DFqT/D{r}").number_format = "0.00000000"
        if k >= 1:
            ws.cell(row=r, column=6, value="=Sigma").number_format = "0.000000%"          # the Calibration sheet writes the surface's step vol over this
    ws.cell(row=r0 + T + 2, column=1, value=("The grid dates are information only: the engine discounts between today and settlement on the flat quote zero, not on the curve, "
                                             "so DF_q(0,t) here is e^(−r_q·t) by construction. " + case["rate_note"])).font = Font(color=W.MUTED)
    W.widths(ws, [60, 18, 14, 22, 28, 30])
    ws.freeze_panes = "A28"
    return r0


def _option_model_sheet(wb, mkt, case, fi, eng):
    """The option's Model sheet: the names the other sheets read are the forward book's, with the option's own beside
    them (Cp, Texp, Rb, SupDelta) and one more grid column, the time left to the expiry."""
    inp, T = fi["inp"], eng["T"]
    base, quote = case["base"], case["quote"]
    call = str(inp.spec.option_type).upper() == "CALL"
    ws = wb.create_sheet("Model")
    ws["A1"] = "THE OPTION ON A LOGNORMAL FORWARD"; ws["A1"].font = W.F_TITLE
    ws["A2"] = ("The forward to settlement F_t is driftless under the settlement-date forward measure and steps the monthly grid at one vol, the option's own (the ticket's FLAT vol mode): "
                "F_t = F_(t−1)·exp(−½σ²Δ + σ·√Δ·Z). Before the expiry the option is valued as the ticket prices it, on the forward to settlement and discounted from the settlement date, with the time left "
                "to the expiry: V = side·N·DF_q(t,T_s)·cp·[F_t·N(cp·d₁) − K·N(cp·d₂)], τ = T_e − t, d₁ = [ln(F_t/K) + ½σ²τ]/(σ√τ). "
                "The expiry lies inside the last step: the forward at the expiry, F_e, is on the bridge between the two grid levels either side (Paths sheet), and at the last grid date, the settlement date, "
                "the option is its payoff on it, side·N·max(cp·(F_e − K), 0). The forward, its discount factor and the vol are "
                + ("the ticket's own (POST /api/currency/option/price for this trade on the account's market)" if fi["ticket"] else "priced here from the spot and the rate below, carried from the pair's spot date")
                + ": the option's own price is the option workbook's."); ws["A2"].font = W.F_SUB
    took = "the ticket's" if fi["ticket"] else "as priced for this book"
    ac = "CRYPTO" if is_crypto(case["pair"]) else "FX"
    rows = [("Pair", case["pair"], "@", False, None),                                                                                             # 4
            (f"Spot S ({quote} per {base})", fi["spot"], case["spot_fmt"], True, None),                                                         # 5
            (f"Notional N ({base})", inp.base_notional, "#,##0.####", True, None),                                                              # 6
            ("Side (bought = +1, sold = −1)", 1 if str(inp.direction).upper() == "BUY" else -1, "0", True, None),                               # 7
            ("Settlement date", fi["settle"], "yyyy-mm-dd", False, None),                                                                       # 8
            ("T_s to settlement (ACT/365)", "=(B8-ValDate)/365", "0.000000", False, inp.t_settle),                                             # 9
            (f"DF_q(0,T_s), {took}: the quote currency's discount factor to settlement", float(inp.df_quote_t), "0.00000000", False, None),    # 10
            ("DF_q to the settlement date from this book's curve, log-linear (for comparison)", f"={_DF('B8')}", "0.00000000", False, None),   # 11
            ("Forward points F₀ − S", "=B13-B5", case["spot_fmt"], False, None),                                                               # 12
            (f"Forward F₀ to settlement ({quote} per {base}), {took}", float(inp.forward), case["spot_fmt"], False, None),                     # 13
            (f"Strike K ({quote} per {base})", "=B13" if abs(inp.spec.strike - inp.forward) < 1e-15 else float(inp.spec.strike), case["spot_fmt"], True, None),   # 14
            ("r_q = −ln DF_q(0,T_s)/T_s: the flat quote zero between today and settlement", "=-LN(B10)/B9", "0.000000%", False, inp.quote_zero),   # 15
            ("σ (decimal; from the Calibration sheet): the option's vol, held along every path", "=Calibration!B5", "0.0000%", False, eng["sigma"]),   # 16
            ("Steps = max(2, ceiling(12·T_s)) (a value: it sizes the sheets)", T, "0", False, None),                                           # 17
            ("Δ = T_s/steps (years per step)", "=B9/B17", "0.00000000", False, eng["dt"]),                                                     # 18
            ("Paths", N_PATHS, "0", False, None),                                                                                              # 19
            ("Mode (ENGINE: the engine's draws; LIVE: Excel re-rolls)", "ENGINE", "@", True, None),                                            # 20
            (f"Quote notional N·F₀ ({quote})", "=B6*B13", "#,##0.00", False, abs(inp.base_notional * inp.forward)),                            # 21
            (f"Call on {base} (+1) or put (−1)", 1 if call else -1, "0", True, None),                                                          # 22
            ("Expiry date", fi["expiry"], "yyyy-mm-dd", False, None),                                                                          # 23
            ("T_e to expiry (ACT/365)", "=(B23-ValDate)/365", "0.000000", False, inp.t_expiry),                                                # 24
            ("r_b = r_q − ln(F₀/S)/T_s: the carry the forward implies", "=B15-LN(B13/B5)/B9", "0.000000%", False, eng["r_b"]),                 # 25
            ("σ√T_e", "=B16*SQRT(B24)", "0.00000000", False, None),                                                                            # 26
            ("d₁ = [ln(F₀/K) + ½σ²T_e]/(σ√T_e): on the forward to settlement, over the time to the expiry", "=(LN(B13/B14)+0.5*B26^2)/B26", "0.00000000", False, None),   # 27
            ("d₂ = d₁ − σ√T_e", "=B27-B26", "0.00000000", False, None),                                                                        # 28
            ("V(0) = side·N·DF_q(0,T_s)·cp·[F₀·N(cp·d₁) − K·N(cp·d₂)]: the run's value today", "=B7*B6*B10*B22*(B13*NORMSDIST(B22*B27)-B14*NORMSDIST(B22*B28))", "#,##0.00", False, eng["v0"]),   # 29
            (f"The ticket's NPV, {took}", float(fi["npv"]), "#,##0.00", False, None),                                                          # 30
            ("V(0) less the ticket's NPV: nothing, the run starts from the ticket's price (since 0.63.0)", "=B29-B30", "#,##0.000000", False, None),   # 31
            (f"Supervisory volatility of the class (SA-CCR: {'SCO60.98' if ac == 'CRYPTO' else 'CRE52.72'})", eng["sup_vol"], "0.00%", False, None),   # 32
            ("Supervisory delta (CRE52.40) = side·cp·N(cp·[ln(S/K) + ½σ_s²T_e]/(σ_s√T_e)), T_e floored at a day", "=B7*B22*NORMSDIST(B22*(LN(B5/B14)+0.5*B32^2*MAX(B24,1/365))/(B32*SQRT(MAX(B24,1/365))))", "0.00000000", False, eng["sup_delta"]),   # 33
            ("Steps the engine takes beyond a year: MAX(2, ROUNDUP(12·T_s, 0))", "=MAX(2,ROUNDUP(12*B9,0))", "0", False, float(T)),             # 34
            ("ω_e = (T_e − t_(n−1))/Δ: the share of the last step's time that comes before the expiry", f"=(B24-B{38 + T - 1})/B18", "0.00000000", False, eng["w_exp"])]   # 35
    for i, (label, v, fmt, inp_, engv) in enumerate(rows, 4):
        ws.cell(row=i, column=1, value=label)
        c = ws.cell(row=i, column=2, value=v); c.number_format = fmt
        if inp_:
            c.fill = W.FILL_IN
        if i in (10, 13, 30, 32):
            c.fill = W.FILL_RJ                                   # the engine's inputs: the option as it was priced
        if engv is not None:
            e = ws.cell(row=i, column=3, value=float(engv)); e.fill = W.FILL_RJ; e.number_format = fmt
            W.check(wb, "Model", label.split(" (")[0].split(":")[0].split(" = ")[0], f"B{i}", f"C{i}", 1e-9 if i != 16 else 1e-8)
    # the run's value today against the ticket's own price, which does not come from the run: the two ends of the model
    W.check(wb, "Model", "V(0) against the ticket's NPV", "B29", "B30", 1e-9)
    ws["C3"] = "engine"; ws["C3"].font = Font(color=W.MUTED)
    W.dropdown(ws, "B20", ["ENGINE", "LIVE"])
    _names(wb, {"Spot": "Model!B5", "Nbase": "Model!B6", "Sgn": "Model!B7", "Settle": "Model!B8", "Tyrs": "Model!B9", "DFqT": "Model!B10",
                "F0": "Model!B13", "Kfx": "Model!B14", "Rq": "Model!B15", "Sigma": "Model!B16", "Nsteps": "Model!B17", "Dt": "Model!B18", "Npaths": "Model!B19",
                "Mode": "Model!B20", "NotlQ": "Model!B21", "Cp": "Model!B22", "Texp": "Model!B24", "Rb": "Model!B25", "V0": "Model!B29", "SupDelta": "Model!B33", "Wexp": "Model!B35"})
    ws["A36"] = "THE GRID"; ws["A36"].font = W.F_SECTION
    W.header(ws, 37, ["k", "t = k·Δ", "date (valuation + round(t·365), as the engine counts; a value)", "DF_q(0,t) = e^(−r_q·t)", "DF_q(t,T_s) = DF_q(0,T_s)/DF_q(0,t)",
                      "σ_k: the vol of the step that ends at t_k (one vol: the FLAT mode)", "τ = T_e − t: the time left to the expiry (nothing at the last date: the payoff)"])
    r0 = 38
    for k in range(T + 1):
        r = r0 + k
        ws.cell(row=r, column=1, value=k)
        ws.cell(row=r, column=2, value=f"=A{r}*Dt").number_format = "0.000000"
        c = ws.cell(row=r, column=3, value=mkt.valuation_date + timedelta(days=int(round(k * eng["dt"] * 365.0)))); c.number_format = "yyyy-mm-dd"; c.fill = W.FILL_RJ
        ws.cell(row=r, column=4, value=f"=EXP(-Rq*B{r})").number_format = "0.00000000"
        ws.cell(row=r, column=5, value=f"=DFqT/D{r}").number_format = "0.00000000"
        if k >= 1:
            ws.cell(row=r, column=6, value="=Sigma").number_format = "0.000000%"
        ws.cell(row=r, column=7, value=f"=MAX(Texp-B{r},0)").number_format = "0.000000"
    ws.cell(row=r0 + T + 2, column=1, value=("The grid dates are information only: the engine discounts between today and settlement on the flat quote zero, not on the curve, "
                                             "so DF_q(0,t) here is e^(−r_q·t) by construction. " + case["rate_note"])).font = Font(color=W.MUTED)
    W.widths(ws, [64, 18, 14, 22, 28, 30, 30])
    ws.freeze_panes = "A38"
    return r0


def _calibration_sheet(wb, mkt, case, fi, eng, grid_r0, opt: bool = False):
    pair, pillars, inp = case["pair"], fi["pillars"], fi["inp"]
    ws = wb.create_sheet("Calibration")
    ws["A1"] = "THE VOL FROM THE PAIR'S SURFACE"; ws["A1"].font = W.F_TITLE
    ws["A2"] = ("pricing/fx_vol.vol_at at the forward's tenor and K = F: ATM, RR25 and BF25 each linear in time between the quoted tenors and flat beyond them (RR and BF "
                "over the tenors that quote a smile), then the Malz smile σ(Δ) = ATM − 2·RR·(Δ − ½) + 16·BF·(Δ − ½)² at the call's forward delta Δ = N(d₁), d₁ = ½σ√T at the forward, "
                "by fixed point from the ATM. This σ drives every path."); ws["A2"].font = W.F_SUB
    if opt:
        ws["A2"] = ("pricing/fx_vol.vol_at at the option's expiry and strike, as the ticket prices it: ATM, RR25 and BF25 each linear in time between the quoted tenors and flat beyond them (RR and BF "
                    "over the tenors that quote a smile), then the Malz smile σ(Δ) = ATM − 2·RR·(Δ − ½) + 16·BF·(Δ − ½)² at the call's forward delta Δ = N(d₁), d₁ = [ln(F₀/K) + ½σ²T_e]/(σ√T_e), "
                    "by fixed point from the ATM. In the ticket's FLAT vol mode this one σ drives every path and values the option on every path.")
    ws["A4"] = "Source"; ws["B4"] = fi["vol_source"]
    ws["A5"] = "σ (decimal): the sheet's result"; ws["B5"].number_format = "0.0000%"
    ws["A6"] = "σ: the engine's (pricing/fx_xva, what the paths were simulated at)"; c = ws["C6"]; c.value = eng["sigma"]; c.fill = W.FILL_RJ; c.number_format = "0.0000%"
    ws["B6"] = "=B5"; ws["B6"].number_format = "0.0000%"
    # a forward that fixes a day before it settles is read at the fixing date: the ticket's reported vol is the surface's there
    W.check(wb, "Calibration", "σ at the option's expiry and strike" if opt else "σ at the forward's tenor and strike", "B6", "C6", 1e-8 if opt or not (fi["ticket"] and is_crypto(pair)) else 2e-3)
    if not pillars:
        ws["B5"] = float(inp.vol) if opt else (inp.vol_pct if inp.vol_pct is not None else default_vol_pct(pair)) / 100.0; ws["B5"].fill = W.FILL_IN
        ws["A8"] = ((f"No {pair}_VOL surface is saved for this account, so the ticket priced the option at the pair's default level ({float(inp.vol):.2%} flat, pricing/fx_vol.lookup_vol) and said so. " if opt else
                     f"No {pair}_VOL surface is saved for this account, so the engine used its default of {default_vol_pct(pair):g}% flat (pricing/fx_vol.DEFAULT_VOL_PCT) and said so on the ticket. ") +
                    "Save a surface under Market data and this sheet shows the interpolation instead; or change the yellow cell to see the XVA at another vol.")
        ws["A8"].font = Font(color=W.MUTED)
        W.widths(ws, [64, 16, 16])
        return 5
    r0 = 9
    ws["A8"] = f"{pair}_VOL AS QUOTED (vol points, % p.a.; yellow cells are yours to change)"; ws["A8"].font = W.F_SECTION
    W.header(ws, r0, ["Tenor", "t (years)", "ATM", "RR25", "BF25", "smile quoted (1/0)"])
    inv = {v: k for k, v in TENOR_YEARS.items()}
    for i, p in enumerate(pillars):
        r = r0 + 1 + i
        ws.cell(row=r, column=1, value=inv.get(p.t, f"{p.t:g}y")); ws.cell(row=r, column=2, value=p.t).number_format = "0.0000"
        for col, v in ((3, p.atm), (4, p.rr), (5, p.bf)):
            c = ws.cell(row=r, column=col, value=round(v * 100.0, 10)); c.fill = W.FILL_IN; c.number_format = "0.00"
        ws.cell(row=r, column=6, value=1 if p.smile else 0)
    r1 = r0 + len(pillars)
    smiled = [i for i, p in enumerate(pillars) if p.smile]
    # the tenors that quote a smile, as links into the table above (an ATM-only tenor says nothing about RR/BF, so it is skipped, not read as zero)
    rs0 = r1 + 3
    ws.cell(row=rs0 - 1, column=1, value="THE TENORS THAT QUOTE A SMILE (RR and BF interpolate over these only)").font = W.F_SECTION
    W.header(ws, rs0, ["Tenor", "t (years)", "RR25", "BF25"])
    for k, i in enumerate(smiled):
        r = rs0 + 1 + k; src = r0 + 1 + i
        ws.cell(row=r, column=1, value=f"=A{src}"); ws.cell(row=r, column=2, value=f"=B{src}").number_format = "0.0000"
        ws.cell(row=r, column=3, value=f"=D{src}").number_format = "0.00"; ws.cell(row=r, column=4, value=f"=E{src}").number_format = "0.00"
    if not smiled:
        ws.cell(row=rs0 + 1, column=1, value="none: every tenor quotes an ATM alone, so RR = BF = 0 and σ is the interpolated ATM").font = Font(color=W.MUTED)
    rs1 = rs0 + max(len(smiled), 1)
    # the interpolation at the forward's tenor
    ri = rs1 + 3
    ws.cell(row=ri - 1, column=1, value="AT THE OPTION'S EXPIRY" if opt else "AT THE FORWARD'S TENOR").font = W.F_SECTION
    xs, atm_ys = f"$B${r0 + 1}:$B${r1}", f"$C${r0 + 1}:$C${r1}"
    sx, rr_ys, bf_ys = f"$B${rs0 + 1}:$B${rs1}", f"$C${rs0 + 1}:$C${rs1}", f"$D${rs0 + 1}:$D${rs1}"
    ws.cell(row=ri, column=1, value="T_e (years to the expiry)" if opt else "T (years to settlement, the forward's tenor)"); ws.cell(row=ri, column=2, value="=Texp" if opt else "=Tyrs").number_format = "0.000000"
    ws.cell(row=ri + 1, column=1, value="ATM at T (%, linear in time over every tenor, flat beyond)"); ws.cell(row=ri + 1, column=2, value=f"={_lin(f'$B${ri}', xs, atm_ys)}").number_format = "0.0000"
    ws.cell(row=ri + 2, column=1, value="RR25 at T (%, over the smiled tenors)"); ws.cell(row=ri + 2, column=2, value=(f"={_lin(f'$B${ri}', sx, rr_ys)}" if smiled else 0)).number_format = "0.0000"
    ws.cell(row=ri + 3, column=1, value="BF25 at T (%, over the smiled tenors)"); ws.cell(row=ri + 3, column=2, value=(f"={_lin(f'$B${ri}', sx, bf_ys)}" if smiled else 0)).number_format = "0.0000"
    ws.cell(row=ri + 4, column=1, value="√T"); ws.cell(row=ri + 4, column=2, value=f"=SQRT(B{ri})").number_format = "0.000000"
    # the fixed point σ = smile(Δ_call(σ)) at K = F
    rf = ri + 7
    ws.cell(row=rf - 1, column=1, value=f"THE SMILE FIXED POINT AT {'THE STRIKE' if opt else 'K = F'} ({SMILE_ITERATIONS} iterations from the ATM, as the engine; it converges in two or three)").font = W.F_SECTION
    W.header(ws, rf, ["iteration", "σ in (decimal)", "d₁ = [ln(F₀/K) + ½σ²T]/(σ√T)" if opt else "d₁ = ½σ√T", "Δ = N(d₁)", "x = Δ − ½", "σ out = max(ATM − 2·RR·x + 16·BF·x², 1e-4)", "|σ out − σ in|"])
    for it in range(SMILE_ITERATIONS):
        r = rf + 1 + it
        ws.cell(row=r, column=1, value=it)
        ws.cell(row=r, column=2, value=(f"=B{ri + 1}/100" if it == 0 else f"=F{r - 1}")).number_format = "0.000000%"
        ws.cell(row=r, column=3, value=(f"=(LN(F0/Kfx)+0.5*B{r}^2*$B${ri})/(B{r}*$B${ri + 4})" if opt else f"=0.5*B{r}*$B${ri + 4}")).number_format = "0.00000000"
        ws.cell(row=r, column=4, value=f"=NORMSDIST(C{r})").number_format = "0.00000000"
        ws.cell(row=r, column=5, value=f"=D{r}-0.5").number_format = "0.00000000"
        ws.cell(row=r, column=6, value=f"=MAX(($B${ri + 1}-2*$B${ri + 2}*E{r}+16*$B${ri + 3}*E{r}^2)/100,0.0001)").number_format = "0.000000%"
        ws.cell(row=r, column=7, value=f"=ABS(F{r}-B{r})").number_format = "0.0E+00"
    rlast = rf + SMILE_ITERATIONS
    ws["B5"] = f"=F{rlast}"
    if opt:
        ws.cell(row=rlast + 2, column=1, value=("The engine iterates until the step is below 1e-10, this sheet runs the full count, and the two agree to rounding (Checks). Premium-excluded forward delta, as the surface "
                                                "is quoted (methodology §13). In the ticket's SURFACE mode the paths would instead step the surface's term structure and each path would read the smile at its own "
                                                "moneyness: that mode is not rebuilt in this book.")).font = Font(color=W.MUTED)
        W.widths(ws, [64, 16, 30, 26, 20, 22, 30, 14])
        ws.freeze_panes = "A4"
        return rlast
    ws.cell(row=rlast + 2, column=1, value=("At the forward the delta is a shade above ½ (d₁ = ½σ√T > 0), so the smile vol at K = F differs from the ATM quote by a few thousandths of a point; "
                                            "the engine iterates until the step is below 1e-10, this sheet runs the full count, and the two agree to rounding (Checks). "
                                            "Premium-excluded forward delta, as the surface is quoted (methodology §13).")).font = Font(color=W.MUTED)
    # the vol of each step: the surface's ATM variance is additive in time, so the step from t_(k−1) to t_k carries the
    # difference of the two (pricing/fx_vol.forward_vol), floored where the quotes fall fast enough to make it negative
    rv = rlast + 5
    T = eng["T"]
    ws.cell(row=rv - 1, column=1, value=("THE VOL OF EACH STEP (the ticket's SURFACE mode): the paths step the ATM term structure, so that the variance of ln F at every grid date is "
                                         "the surface's ATM variance there")).font = W.F_SECTION
    W.header(ws, rv, ["k", "t_k", "ATM at t_k (%, linear in time, flat beyond)", "ATM variance = (ATM/100)²·t_k", "the step's variance", "floor: (¼·ATM/100)²·Δ", "σ_k = √(max(variance, floor)/Δ)", "σ_k (engine)"])
    ws.cell(row=rv + 1, column=1, value=0); ws.cell(row=rv + 1, column=2, value=0); ws.cell(row=rv + 1, column=4, value=0)
    mws = wb["Model"]
    for k in range(1, T + 1):
        r = rv + 1 + k
        ws.cell(row=r, column=1, value=k)
        ws.cell(row=r, column=2, value=f"=Model!$B${grid_r0 + k}").number_format = "0.000000"
        ws.cell(row=r, column=3, value=f"={_lin(f'$B${r}', xs, atm_ys)}").number_format = "0.000000"
        ws.cell(row=r, column=4, value=f"=(C{r}/100)^2*B{r}").number_format = "0.0000000000"
        ws.cell(row=r, column=5, value=f"=D{r}-D{r - 1}").number_format = "0.0000000000"
        ws.cell(row=r, column=6, value=f"=(0.25*C{r}/100)^2*(B{r}-B{r - 1})").number_format = "0.0000000000"
        ws.cell(row=r, column=7, value=f"=SQRT(MAX(E{r},F{r})/(B{r}-B{r - 1}))").number_format = "0.000000%"
        c = ws.cell(row=r, column=8, value=float(eng["sv"][k - 1])); c.fill = W.FILL_RJ; c.number_format = "0.000000%"
        W.check(wb, "Calibration", f"the vol of step {k}", f"G{r}", f"H{r}", 1e-8)
        mws.cell(row=grid_r0 + k, column=6, value=f"=Calibration!$G${r}").number_format = "0.000000%"
    W.widths(ws, [64, 16, 30, 26, 20, 22, 30, 14])
    ws.freeze_panes = "A4"
    return rlast


def _normals_sheet(wb, eng, wf_noise):
    z = eng["noise"]["z"]; T = eng["T"]
    ws = wb.create_sheet("Normals")
    ws["A1"] = "THE ENGINE'S RANDOM DRAWS"; ws["A1"].font = W.F_TITLE
    ws["A2"] = "Standard normals, path by path and step by step, exactly as numpy drew them (seed 42 for the forward, 43 for the margin-period bridge). ENGINE mode uses these; LIVE mode ignores them."; ws["A2"].font = W.F_SUB
    z0, z1 = _block(ws, 4, N_PATHS, T, lambda p, j, r, c: float(z[p, j - 1]), "0.000000", "Z: the forward step's normal")
    n0, n1 = _block(ws, z1 + 3, N_PATHS, T, lambda p, j, r, c: float(wf_noise[p, j - 1]), "0.000000", "N: the margin-period bridge's normal")
    last, clock_rows = n1, None
    if eng["u"] is not None:
        u0, u1 = _block(ws, n1 + 3, N_PATHS, T, lambda p, j, r, c: float(eng["u"][p, j - 1]), "0.000000",
                        "U: the variance the step accumulated on the path, as a multiple of σ²Δ (the asset's vol regimes, day by day; its mean over many paths is 1)")
        b0, b1 = _block(ws, u1 + 3, N_PATHS, T, lambda p, j, r, c: float(eng["omega"]["BILATERAL"][p, j - 1]), "0.000000",
                        "Ω, BILATERAL: of the step's variance, the share that came before the date a margin period (10 business days) earlier")
        c0, c1 = _block(ws, b1 + 3, N_PATHS, T, lambda p, j, r, c: float(eng["omega"]["ON_CHAIN"][p, j - 1]), "0.000000",
                        "Ω, ON_CHAIN: the same for its margin period (5 business days)")
        last, clock_rows = c1, {"U": (u0, u1), "BILATERAL": (b0, b1), "ON_CHAIN": (c0, c1)}
    eng["clock_rows"] = clock_rows
    eng["exp_rows"] = None
    if eng.get("xi_exp") is not None:
        x0, x1 = _block(ws, last + 3, N_PATHS, 1, lambda p, j, r, c: float(eng["xi_exp"][p]), "0.000000",
                        "X: the normal of the level at the expiry, inside the last step (a generator of its own: the seed and a tag)")
        last, rows = x1, {"X": (x0, x1), "OM": None}
        if eng["u"] is not None:
            o0, o1 = _block(ws, x1 + 3, N_PATHS, 1, lambda p, j, r, c: float(eng["om_exp"][p]), "0.000000",
                            "Ωe: of the last step's variance on the path, the share that came before the expiry (the asset's vol regimes)")
            last, rows = o1, {"X": (x0, x1), "OM": (o0, o1)}
        eng["exp_rows"] = rows
    for row in ws.iter_rows(min_row=z0, max_row=last, min_col=2, max_col=1 + T):
        for c in row:
            if isinstance(c.value, float):
                c.fill = W.FILL_RJ
    W.widths(ws, [10] + [11] * T)
    ws.freeze_panes = "B6"
    return (z0, z1), (n0, n1)


def _option_value_blocks(ws, case, eng, grid_r0, fb, top):
    """Below the forward's block: the forward at the expiry, d₁, and the option's value from our side. Before the
    last date the ticket's closed form with the time left (the forward to settlement, discounted from the settlement
    date); at the last date, the settlement date, the payoff on the forward at the expiry."""
    T = eng["T"]
    g = lambda j: grid_r0 + j                                                                                               # noqa: E731
    # the forward at the expiry, inside the last step: on the bridge between the step's two grid levels, the share of
    # the step's variance before the expiry (its share of the step's time; on a digital asset's clock the path's own)
    er, cr = eng["exp_rows"], eng.get("clock_rows")
    lo_ = lambda p: "F0" if T == 1 else f"{L(T)}{fb[0] + p}"                                                              # noqa: E731
    om_ = lambda p: f"Normals!$B${er['OM'][0] + p}" if er["OM"] else "Wexp"                                              # noqa: E731
    u_ = lambda p: f"*Normals!{L(1 + T)}{cr['U'][0] + p}" if cr else ""                                                   # noqa: E731
    sb = _block(ws, top, N_PATHS, 1, lambda p, j, r, c: (f"=EXP(LN({lo_(p)})+{om_(p)}*(LN({L(1 + T)}{fb[0] + p})-LN({lo_(p)}))"
                                                         f"+IF(Mode=\"ENGINE\",Normals!$B${er['X'][0] + p},NORMSINV(RAND()))*Model!$F${g(T)}*SQRT(Dt{u_(p)}*{om_(p)}*(1-{om_(p)})))"),
                case["spot_fmt"], "F_e: the forward at the expiry, inside the last step: exp(ln F_(n−1) + ω_e·(ln F_n − ln F_(n−1)) + X·σ·√(Δ·ω_e(1−ω_e))), a Brownian bridge between the two grid levels (on a digital asset Δ·U and the path's own Ω_e)")
    top = sb[1] + 3
    db = _block(ws, top, N_PATHS, T, lambda p, j, r, c: (f"=(LN({L(c)}{fb[0] + p}/Kfx)+0.5*Model!$F${g(j)}^2*Model!$G${g(j)})/(Model!$F${g(j)}*SQRT(Model!$G${g(j)}))" if j < T else "—"),
                "0.000000", "d₁ = [ln(F_t/K) + ½σ²τ]/(σ√τ), F_t the forward to settlement on the path, τ the time left to the expiry (Model sheet); nothing at the last date")
    top = db[1] + 3
    vb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: (
        f"=Sgn*Nbase*Model!$E${g(j)}*Cp*({L(c)}{fb[0] + p}*NORMSDIST(Cp*{L(c)}{db[0] + p})-Kfx*NORMSDIST(Cp*({L(c)}{db[0] + p}-Model!$F${g(j)}*SQRT(Model!$G${g(j)}))))" if j < T
        else f"=Sgn*Nbase*MAX(Cp*($B${sb[0] + p}-Kfx),0)*Model!$E${g(j)}"), case["mtm_fmt"],
        "V = side·N·DF_q(t,T_s)·cp·[F_t·N(cp·d₁) − K·N(cp·d₂)] before the expiry; at the last date the payoff on the forward at the expiry, side·N·max(cp·(F_e − K), 0)·DF_q(t,T_s)")
    return sb, db, vb


def _paths_sheet(wb, case, eng, grid_r0, zrows, opt: bool = False):
    T = eng["T"]; z0, z1 = zrows
    ws = wb.create_sheet("Paths")
    ws["A1"] = "THE PATHS"; ws["A1"].font = W.F_TITLE
    ws["A2"] = "Z → F_t = F_(t−1)·exp(−½σ_k²Δ + σ_k·√Δ·Z), each step at its own vol → V = side·N·(F_t − K)·DF_q(t,T). Every cell is a formula."; ws["A2"].font = W.F_SUB
    blocks = {}
    top = 4
    zb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: f"=IF(Mode=\"ENGINE\",Normals!{L(c)}{z0 + p},NORMSINV(RAND()))", "0.000000", "Z (ENGINE: the engine's draw; LIVE: NORMSINV(RAND()))")
    blocks["Z"] = zb; top = zb[1] + 3
    if eng.get("clock_rows"):
        # a digital asset: each step's variance is the path's own (U·σ²Δ), so the forward is built step by step
        u0 = eng["clock_rows"]["U"][0]
        ws["A2"] = "Z and U (the step's variance on the path, the asset's vol regimes) → F_t = F_prev·exp(−½σ²Δ·U + σ·√(Δ·U)·Z) → V = side·N·(F_t − K)·DF_q(t,T). Every cell is a formula."
        fb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: (f"={'F0' if j == 1 else f'{L(c - 1)}{r}'}*EXP(-0.5*Model!$F${grid_r0 + j}^2*Dt*Normals!{L(c)}{u0 + p}"
                                                             f"+Model!$F${grid_r0 + j}*SQRT(Dt*Normals!{L(c)}{u0 + p})*{L(c)}{zb[0] + p})"),
                    case["spot_fmt"], "F_t = F_prev·exp(−½σ²Δ·U + σ·√(Δ·U)·Z): the forward on the path, lognormal over the step given the variance the step accumulated")
        blocks["F"] = fb; top = fb[1] + 3
        if opt:
            ws["A2"] = "Z and U (the step's variance on the path, the asset's vol regimes) → F_t = F_prev·exp(−½σ²Δ·U + σ·√(Δ·U)·Z) → the option's value on it, by the ticket's closed form at σ (at the last date the payoff on the forward at the expiry, which lies inside the last step). Every cell is a formula."
            blocks["FE"], blocks["D1"], blocks["V"] = _option_value_blocks(ws, case, eng, grid_r0, fb, top)
        else:
            blocks["V"] = _block(ws, top, N_PATHS, T, lambda p, j, r, c: f"=Sgn*Nbase*({L(c)}{fb[0] + p}-Kfx)*Model!$E${grid_r0 + j}", case["mtm_fmt"], "V = side·N·(F_t − K)·DF_q(t,T): the forward's value from our side")
        W.widths(ws, [10] + [13] * T)
        ws.freeze_panes = "B6"
        return blocks
    # each step at its own vol (the surface's ATM term structure; the one vol where there is no surface), as the engine's
    # driver compounds them: ln F_t = ln F_(t−1) − ½σ_k²Δ + σ_k√Δ·Z
    fb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: (f"={'F0' if j == 1 else f'{L(c - 1)}{r}'}*EXP(-0.5*Model!$F${grid_r0 + j}^2*Dt"
                                                         f"+Model!$F${grid_r0 + j}*SQRT(Dt)*{L(c)}{zb[0] + p})"),
                case["spot_fmt"], "F_t = F_(t−1)·exp(−½σ_k²Δ + σ_k·√Δ·Z): the forward on the path, each step at its own vol")
    blocks["F"] = fb; top = fb[1] + 3
    if opt:
        ws["A2"] = "Z → F_t = F_(t−1)·exp(−½σ²Δ + σ·√Δ·Z) → the option's value on it, by the ticket's closed form with the time left (at the last date the payoff on the forward at the expiry, which lies inside the last step). Every cell is a formula."
        blocks["FE"], blocks["D1"], blocks["V"] = _option_value_blocks(ws, case, eng, grid_r0, fb, top)
    else:
        blocks["V"] = _block(ws, top, N_PATHS, T, lambda p, j, r, c: f"=Sgn*Nbase*({L(c)}{fb[0] + p}-Kfx)*Model!$E${grid_r0 + j}", case["mtm_fmt"], "V = side·N·(F_t − K)·DF_q(t,T): the forward's value from our side")
    W.widths(ws, [10] + [13] * T)
    ws.freeze_panes = "B6"
    return blocks


def _exposure_sheet(wb, case, eng, blocks, nrows, grid_r0, opt: bool = False):
    T = eng["T"]; vb = blocks["V"]; n0, n1 = nrows
    ws = wb.create_sheet("Exposure")
    ws["A1"] = "THE CSA AND THE EXPOSURE"; ws["A1"].font = W.F_TITLE
    ws["A2"] = "V a margin period earlier (the forward bridged between grid dates where it is lognormal, the trade valued on it), the collateral it calls, the residual, and EE / ENE / PFE per step. Choose a preset or set the terms."; ws["A2"].font = W.F_SUB
    rows = [("Preset", DEFAULT_PRESET, "@"), ("Collateralised (1/0)", '=IF(Preset="UNCOLLATERALISED",0,1)', "0"),
            ("Threshold, counterparty", 0.0, "#,##0"), ("Threshold, own", 0.0, "#,##0"), ("Minimum transfer amount", 0.0, "#,##0"),
            ("MPoR (business days)", f'=IF(Preset="ON_CHAIN",{MPOR_FLOOR_CLEARED_BD},{MPOR_FLOOR_BILATERAL_BD})', "0"),
            ("IM exchanged (1/0)", '=IF(Preset="UNCOLLATERALISED",0,1)', "0"), ("IM yield pickup (bp)", 0.0, "0.0"),
            ("δ = MPoR/250 (years)", f"=B9/{BUSINESS_DAYS_PER_YEAR}", "0.0000"), ("Steps back = δ/Δ (< 1 here)", "=B12/Dt", "0.0000"), ("w = 1 − δ/Δ", "=1-B13", "0.0000"),
            ("V(0) (Model sheet)", "=V0", "#,##0.00"),
            ("IM confidence, one-tailed, each way (the engine's own estimate from these paths; not an industry margin model)", IM_CONFIDENCE / 100.0, "0.00"),
            ("IM₀ we call: the margin at the first date", "=K24", "#,##0.00"),
            ("IM₀ we post: the margin at the first date (the profile MVA funds)", "=N24", "#,##0.00"),
            ("VM carry, posted (bp over OIS: what the margin we post earns above cash)", 0.0, "0.0"), ("VM carry, received (bp over OIS: what the margin we hold earns above the rebate)", 0.0, "0.0")]
    for i, (label, v, fmt) in enumerate(rows, 4):
        ws.cell(row=i, column=1, value=label)
        c = ws.cell(row=i, column=2, value=v); c.number_format = fmt
        if i in (4, 6, 7, 8, 11, 16, 19, 20):
            c.fill = W.FILL_IN
    W.dropdown(ws, "B4", list(PRESETS))
    _names(wb, {"Preset": "Exposure!B4", "Coll": "Exposure!B5", "THcp": "Exposure!B6", "THown": "Exposure!B7", "MTA": "Exposure!B8", "MPoR": "Exposure!B9",
                "IMx": "Exposure!B10", "Pickup": "Exposure!B11", "Wlag": "Exposure!B14", "IMq": "Exposure!B16", "IM0": "Exposure!B18", "CarryPost": "Exposure!B19", "CarryRecv": "Exposure!B20"})
    rs = 23
    ws.cell(row=rs - 1, column=1, value="PER STEP").font = W.F_SECTION
    W.header(ws, rs, ["step", "t", "t − δ", "EE", "ENE", "PFE 95%", "EE gross", "ENE gross", "mean collateral", "mean residual", "IM we call (t)", "mean received", "mean posted", "IM we post (t)"])
    top = rs + T + 3
    fb = blocks["F"]
    # ln F between two grid dates is a Brownian bridge: its mean on the line between the two levels, its variance σ²·w(1−w)·Δ
    cr = eng.get("clock_rows")
    if cr:
        # on the clock of a digital asset's vol regimes it is the same bridge: the share of the step's variance before the
        # date (Ω) in place of the share of its time (w), and the step's own variance (U·σ²Δ)
        om = lambda p, c: f'IF(Preset="ON_CHAIN",Normals!{L(c)}{cr["ON_CHAIN"][0] + p},Normals!{L(c)}{cr["BILATERAL"][0] + p})'      # noqa: E731
        lo = lambda p, j, c: "F0" if j == 1 else f"Paths!{L(c - 1)}{fb[0] + p}"                                                    # noqa: E731
        dvb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: (f"=IF(Coll=1,EXP(LN({lo(p, j, c)})+{om(p, c)}*(LN(Paths!{L(c)}{fb[0] + p})-LN({lo(p, j, c)}))"
                                                              f"+Normals!{L(c)}{n0 + p}*Model!$F${grid_r0 + j}*SQRT({om(p, c)}*(1-{om(p, c)})*Dt*Normals!{L(c)}{cr['U'][0] + p})),Paths!{L(c)}{fb[0] + p})"),
                     case["spot_fmt"], "F(t − δ): exp(ln F_lo + Ω·(ln F_hi − ln F_lo) + N·σ·√(Ω(1−Ω)·Δ·U)), the forward a margin period earlier: the bridge on the regimes' clock "
                                       "(Ω is the engine's for the preset's own margin period: a period typed by hand keeps the preset's Ω)")
    else:
        dvb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: (f"=IF(Coll=1,EXP(LN({'F0' if j == 1 else f'Paths!{L(c - 1)}{fb[0] + p}'})+Wlag*(LN(Paths!{L(c)}{fb[0] + p})-LN({'F0' if j == 1 else f'Paths!{L(c - 1)}{fb[0] + p}'}))"
                                                              f"+Normals!{L(c)}{n0 + p}*Model!$F${grid_r0 + j}*SQRT(Wlag*(1-Wlag)*Dt)),Paths!{L(c)}{fb[0] + p})"),
                     case["spot_fmt"], "F(t − δ): exp(ln F_lo + w·(ln F_hi − ln F_lo) + N·σ·√(w(1−w)·Δ)), the forward a margin period earlier (LIVE mode re-rolls N too)")
    top = dvb[1] + 3
    if opt:
        # the option a margin period earlier: its closed form on the spot there with the time left. In the step that ends
        # on the expiry's grid date (the last) the time left runs to that date, where the paths fix the payoff
        ws["A2"] = ("V a margin period earlier (the forward bridged between grid dates where it is lognormal, the option valued on it there by the ticket's closed form with the time left), "
                    "the collateral it calls, the residual, and EE / ENE / PFE per step. Choose a preset or set the terms.")
        # in the last step the level a margin period earlier is drawn given the level at the EXPIRY, which the payoff is
        # fixed on (a bridge from the step's start to the expiry, the lag's own normal), not given the grid date after it
        er, feb = eng["exp_rows"], blocks["FE"]
        lo_ = lambda p: "F0" if T == 1 else f"Paths!{L(T)}{fb[0] + p}"                                                         # noqa: E731
        ome = lambda p: f"Normals!$B${er['OM'][0] + p}" if er["OM"] else "Wexp"                                                # noqa: E731
        oml = lambda p: om(p, 1 + T) if cr else "Wlag"                                                                         # noqa: E731
        u_ = lambda p: f"*Normals!{L(1 + T)}{cr['U'][0] + p}" if cr else ""                                                    # noqa: E731
        for p in range(N_PATHS):
            ws.cell(row=dvb[0] + p, column=1 + T, value=(
                f"=IF(Coll=1,EXP(LN({lo_(p)})+({oml(p)}/{ome(p)})*(LN(Paths!$B${feb[0] + p})-LN({lo_(p)}))"
                f"+Normals!{L(1 + T)}{n0 + p}*Model!$F${grid_r0 + T}*SQRT(Dt{u_(p)}*{oml(p)}*(1-{oml(p)}/{ome(p)}))),Paths!{L(1 + T)}{fb[0] + p})"))
        ws.cell(row=dvb[0] - 2, column=1 + T + 2, value=("Last step: F(t − δ) is on the bridge from F_(n−1) to F_e, the forward at the expiry (Paths sheet), not to the grid level after it: "
                                                        "exp(ln F_(n−1) + (ω/ω_e)·(ln F_e − ln F_(n−1)) + N·σ·√(Δ·ω(1 − ω/ω_e))). Written for a margin period longer than the days from expiry to settlement.")).font = Font(color=W.MUTED)
        # what a margin period typed by hand must be for these cells to be the engine's: inside one step, and longer
        # than the days from expiry to settlement (a shorter one lands after the expiry, where the option is its payoff)
        ws["C9"] = '=IF(AND(B12<Dt,B12>Tyrs-Texp),"rebuilt here","NOT REBUILT HERE: this sheet is written for a margin period shorter than a grid step and longer than the days from expiry to settlement")'
        ws["C9"].font = Font(color=W.MUTED)
        tau = lambda j: f"(Texp-$C${rs + j})"                                                                                   # noqa: E731
        dlb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: f"=(LN({L(c)}{dvb[0] + p}/Kfx)+0.5*Model!$F${grid_r0 + j}^2*{tau(j)})/(Model!$F${grid_r0 + j}*SQRT({tau(j)}))", "0.000000",
                     "d₁ at t − δ, on the forward there: the time left is T_e − (t − δ), in the last step too")
        top = dlb[1] + 3
        lagb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: (f"=IF(Coll=1,Sgn*Nbase*DFqT/EXP(-Rq*$C${rs + j})*Cp*({L(c)}{dvb[0] + p}*NORMSDIST(Cp*{L(c)}{dlb[0] + p})"
                                                               f"-Kfx*NORMSDIST(Cp*({L(c)}{dlb[0] + p}-Model!$F${grid_r0 + j}*SQRT({tau(j)})))),Paths!{L(c)}{vb[0] + p})"),
                      "#,##0", "V(t − δ) = side·N·DF_q(t − δ, T_s)·cp·[F·N(cp·d₁) − K·N(cp·d₂)] on the forward at t − δ: the option valued on that level")
    else:
        lagb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: f"=IF(Coll=1,Sgn*Nbase*({L(c)}{dvb[0] + p}-Kfx)*DFqT/EXP(-Rq*$C${rs + j}),Paths!{L(c)}{vb[0] + p})",
                      "#,##0", "V(t − δ) = side·N·(F(t − δ) − K)·DF_q(t − δ, T): the forward valued on that level")
    top = lagb[1] + 3
    mvb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: f"=Paths!{L(c)}{vb[0] + p}-{L(c)}{lagb[0] + p}", "#,##0",
                 "Move over the margin period: V(t) − V(t − δ). Initial margin is its 99th percentile rise (what we call) and fall (what we post), about its mean")
    top = mvb[1] + 3
    cb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: f"=IF(Coll=1,IF(ABS(MAX({L(c)}{lagb[0] + p}-THcp,0)-MAX(-{L(c)}{lagb[0] + p}-THown,0))<MTA,0,MAX({L(c)}{lagb[0] + p}-THcp,0)-MAX(-{L(c)}{lagb[0] + p}-THown,0)),0)",
                "#,##0", "C: collateral held against the lagged value, our side (+ = we hold theirs)")
    top = cb[1] + 3
    resb = _block(ws, top, N_PATHS, T, lambda p, j, r, c: f"=Paths!{L(c)}{vb[0] + p}-{L(c)}{cb[0] + p}", "#,##0", "Residual: V − C")
    for j in range(1, T + 1):
        r = rs + j; col = L(1 + j)
        ws.cell(row=r, column=1, value=j)
        ws.cell(row=r, column=2, value=f"=Model!B{grid_r0 + j}").number_format = "0.000000"
        ws.cell(row=r, column=3, value=f"=B{r}-$B$12").number_format = "0.000000"
        res = f"{col}{resb[0]}:{col}{resb[1]}"; vcol = f"Paths!{col}{vb[0]}:{col}{vb[1]}"; ccol = f"{col}{cb[0]}:{col}{cb[1]}"
        ws.cell(row=r, column=4, value=f"=SUMPRODUCT(({res}-K{r}>0)*({res}-K{r}))/Npaths").number_format = "#,##0.00"
        ws.cell(row=r, column=5, value=f"=SUMPRODUCT(({res}+N{r}<0)*({res}+N{r}))/Npaths").number_format = "#,##0.00"
        ws.cell(row=r, column=6, value=f"=PERCENTILE({res},0.95)").number_format = "#,##0.00"
        ws.cell(row=r, column=7, value=f"=SUMPRODUCT(({vcol}>0)*{vcol})/Npaths").number_format = "#,##0.00"
        ws.cell(row=r, column=8, value=f"=SUMPRODUCT(({vcol}<0)*{vcol})/Npaths").number_format = "#,##0.00"
        ws.cell(row=r, column=9, value=f"=AVERAGE({ccol})").number_format = "#,##0.00"
        ws.cell(row=r, column=10, value=f"=AVERAGE({res})").number_format = "#,##0.00"
        ws.cell(row=r, column=12, value=f"=SUMPRODUCT(({ccol}>0)*{ccol})/Npaths").number_format = "#,##0.00"
        ws.cell(row=r, column=13, value=f"=-SUMPRODUCT(({ccol}<0)*{ccol})/Npaths").number_format = "#,##0.00"
        mv = f"{col}{mvb[0]}:{col}{mvb[1]}"
        ws.cell(row=r, column=11, value=f"=IF(IMx=1,MAX(PERCENTILE({mv},IMq)-AVERAGE({mv}),0),0)").number_format = "#,##0.00"
        ws.cell(row=r, column=14, value=f"=IF(IMx=1,MAX(AVERAGE({mv})-PERCENTILE({mv},1-IMq),0),0)").number_format = "#,##0.00"
    W.widths(ws, [64, 10, 14, 14, 14, 14, 14, 14, 16, 16, 14] + [12] * max(T - 10, 0))
    ws.freeze_panes = "B5"
    return rs, {"DV": dvb, "LAG": lagb, "MV": mvb, "C": cb, "RES": resb}


def _waterfall_sheet(wb, case, eng, rs, grid_r0, opt: bool = False):
    T = eng["T"]
    dl = "*ABS(SupDelta)" if opt else ""            # an option enters its class at the supervisory delta of its strike (CRE52.40), held along the grid
    ws = wb.create_sheet("Waterfall")
    ws["A1"] = "THE WATERFALL"; ws["A1"].font = W.F_TITLE
    ws["A2"] = ("Per step: survival fitted to the CDS contract (the hazards beside the spreads), then CVA and DVA (a party's default in the step, counted while the other survives to the middle of it: first to default), FCA (the funding cost, on the whole funding spread) and FBA (the funding benefit, on the funding basis alone, since DVA already carries our own credit spread; FVA is the two together; both run only while the two parties are alive), the SA-CCR exposure at default and the capital it needs (KVA), the initial margin funded (MVA). "
                "Costs negative, benefits positive. Discounting on the engine's P(0,t) = e^(−r_q·t)."); ws["A2"].font = W.F_SUB
    params = [("Counterparty CDS (bp)", 85.0), ("Own CDS (bp)", 42.0), ("LGD", 0.40), ("Own LGD", 0.40), ("Funding spread ftp (bp)", 55.0), ("Funding basis (bp) = max(funding spread − what DVA credits: own LGD × own hazard, 0): the benefit is charged on this", "=MAX(FTP-LGDown*Hzown*10000,0)"),
              ("Hurdle rate", 0.12), ("Capital model (SA_CCR / CEM / IMM)", "SA_CCR"), ("Counterparty risk weight", 1.0), ("Wrong-way multiplier", 1.0),
              ("SA-CCR α", ALPHA), (f"Supervisory factor: {case['sf_basis']}", eng["sf"]), ("Capital ratio", CAP_R),
              ("CEM factor (the engine's older branch: 0.5 % of the quote notional × the maturity factor)", SF_IR)]
    for i, (label, v) in enumerate(params, 4):
        ws.cell(row=i, column=1, value=label); c = ws.cell(row=i, column=2, value=v); c.fill = W.FILL_IN
        c.number_format = "0.00%" if label in ("LGD", "Own LGD", "Hurdle rate", "Counterparty risk weight") else "0.00##"
    W.dropdown(ws, "B11", ["SA_CCR", "CEM", "IMM"])
    ws["B9"].fill = PatternFill(fill_type=None)          # the funding basis is worked out from the two cells above it, not typed
    # today's exposure, where the first step's average starts: today's value less the collateral that value calls
    # (no earlier value to lag to), with the first date's initial margin
    c0 = "IF(Coll=1,IF(ABS(MAX(V0-THcp,0)-MAX(-V0-THown,0))<MTA,0,MAX(V0-THcp,0)-MAX(-V0-THown,0)),0)"
    ws["A18"] = "Exposure today, EE(0) (the first step's average starts here)"
    ws["B18"] = f"=MAX(V0-{c0}-Exposure!K{rs + 1},0)"; ws["B18"].number_format = "#,##0.00"
    ws["C18"] = "ENE(0)"
    ws["D18"] = f"=MIN(V0-{c0}+Exposure!N{rs + 1},0)"; ws["D18"].number_format = "#,##0.00"
    _names(wb, {"EE0": "Waterfall!B18", "ENE0": "Waterfall!D18"})
    hazard_cells(wb, ws, T)
    _names(wb, {"CDScp": "Waterfall!B4", "CDSown": "Waterfall!B5", "LGDcp": "Waterfall!B6", "LGDown": "Waterfall!B7", "FTP": "Waterfall!B8", "FBasis": "Waterfall!B9",
                "Hurdle": "Waterfall!B10", "CapModel": "Waterfall!B11", "RWcp": "Waterfall!B12", "WWR": "Waterfall!B13", "AlphaSA": "Waterfall!B14", "SFsa": "Waterfall!B15", "CapR": "Waterfall!B16", "SFcem": "Waterfall!B17"})
    r0 = 20
    hdr = ["step", "t", "P(0,t)", "Q_cp(t)", "ΔQ_cp", "Q_own(t)", "ΔQ_own", "EE", "ENE", "CVA_i", "DVA_i", "FCA_i", "FBA_i", "m = M − t", "SD(m)", "MF", "add-on", "NICA", "RC", "multiplier", "EAD", "K", "KVA_i", "IM we post (t)", "MVA_i", "MF unmargined", "add-on unmargined", "RC unmargined", "multiplier unmargined", "EAD unmargined (the CRE52.2 cap)", "ColVA_i"]
    W.header(ws, r0 - 1, hdr)
    for j in range(1, T + 1):
        r = r0 + j - 1; e = rs + j
        ws.cell(row=r, column=1, value=j)
        ws.cell(row=r, column=2, value=f"=Exposure!B{e}").number_format = "0.000000"
        ws.cell(row=r, column=3, value=f"=Model!D{grid_r0 + j}").number_format = "0.00000000"
        ws.cell(row=r, column=4, value=f"=EXP(-Hzcp*B{r})").number_format = "0.000000"
        ws.cell(row=r, column=5, value=(f"=1-D{r}" if j == 1 else f"=D{r - 1}-D{r}")).number_format = "0.000000"
        ws.cell(row=r, column=6, value=f"=EXP(-Hzown*B{r})").number_format = "0.000000"
        ws.cell(row=r, column=7, value=(f"=1-F{r}" if j == 1 else f"=F{r - 1}-F{r}")).number_format = "0.000000"
        ws.cell(row=r, column=8, value=f"=Exposure!D{e}").number_format = "#,##0.00"
        ws.cell(row=r, column=9, value=f"=Exposure!E{e}").number_format = "#,##0.00"
        # the four exposure charges are on the exposure averaged across the step: the mean of its two ends, the first
        # step starting from today's exposure (EE0, ENE0)
        ee_c = f"(EE0+H{r})/2" if j == 1 else f"(H{r - 1}+H{r})/2"
        ene_c = f"(ENE0+I{r})/2" if j == 1 else f"(I{r - 1}+I{r})/2"
        # first to default (0.50.0): a party's default in the step counts while the other survives to the middle of it
        # (the other's survival at the step's start is Q + ΔQ, so the middle is Q + ΔQ/2)
        ws.cell(row=r, column=10, value=f"=LGDcp*{ee_c}*E{r}*(F{r}+G{r}/2)*C{r}*WWR").number_format = "#,##0.00"
        ws.cell(row=r, column=11, value=f"=LGDown*ABS({ene_c})*G{r}*(D{r}+E{r}/2)*C{r}").number_format = "#,##0.00"
        # funding runs while both parties are alive: the chance both survive, at the middle of the step (Q at the
        # step's start is Q + ΔQ). The benefit is on the funding basis alone: DVA already carries our own credit spread.
        alive = f"(0.5*((D{r}+E{r})*(F{r}+G{r})+D{r}*F{r}))"
        ws.cell(row=r, column=12, value=f"=FTP/10000*{ee_c}*{alive}*Dt*C{r}").number_format = "#,##0.00"
        ws.cell(row=r, column=13, value=f"=FBasis/10000*ABS({ene_c})*{alive}*Dt*C{r}").number_format = "#,##0.00"
        ws.cell(row=r, column=14, value=f"=MAX(Tyrs-B{r}+Dt/2,0)").number_format = "0.000000"
        ws.cell(row=r, column=15, value=f"=(1-EXP(-0.05*N{r}))/0.05").number_format = "0.000000"
        # CRE52.48 (unmargined: sqrt(min(M, 1)), M floored at ten business days) and CRE52.52 (margined)
        ws.cell(row=r, column=16, value=f"=IF(Coll=1,1.5*SQRT(MAX(MPoR,IF(Preset=\"ON_CHAIN\",{MPOR_FLOOR_CLEARED_BD},{MPOR_FLOOR_BILATERAL_BD}))/{BUSINESS_DAYS_PER_YEAR}),SQRT(MIN(MAX(N{r},1/25),1)))").number_format = "0.0000"
        # the class's add-on for one trade at δ = ±1: supervisory factor × the notional in the quote currency at spot × the maturity factor
        ws.cell(row=r, column=17, value=f"=IF(N{r}>0,SFsa*ABS(Nbase)*Spot{dl}*P{r},0)").number_format = "#,##0.00"
        ws.cell(row=r, column=18, value=f"=IF(Coll=1,Exposure!K{e},0)").number_format = "#,##0.00"
        ws.cell(row=r, column=19, value=f"=IF(Coll=1,MAX(Exposure!J{e},THcp+MTA-R{r},0),MAX(Exposure!J{e},0))").number_format = "#,##0.00"
        ws.cell(row=r, column=20, value=f"=IF(Q{r}>0,MIN(1,0.05+0.95*EXP(MIN((Exposure!J{e}-R{r})/(1.9*Q{r}),50))),1)").number_format = "0.0000"
        ws.cell(row=r, column=21, value=f"=IF(CapModel=\"IMM\",AlphaSA*H{r},IF(CapModel=\"CEM\",S{r}+SFcem*NotlQ*IF(Coll=1,P{r},SQRT(MIN(MAX(N{r},0),1))),IF(Coll=1,MIN(AlphaSA*(S{r}+T{r}*Q{r}),AD{r}),AlphaSA*(S{r}+T{r}*Q{r}))))").number_format = "#,##0.00"
        ws.cell(row=r, column=22, value=f"=CapR*RWcp*U{r}").number_format = "#,##0.00"
        ws.cell(row=r, column=23, value=f"=IF(N{r}>0,Hurdle*V{r}*Dt*C{r},0)").number_format = "#,##0.00"
        ws.cell(row=r, column=24, value=f"=Exposure!N{e}").number_format = "#,##0.00"
        ws.cell(row=r, column=25, value=f"=IF(N{r}>0,X{r}*MAX(FTP/10000-Pickup/10000,0)*Dt*C{r},0)").number_format = "#,##0.00"
        # CRE52.2: the same set unmargined (the collateral held, the unmargined maturity factor, RC = max(V − C, 0)); the EAD is capped at it
        ws.cell(row=r, column=26, value=f"=SQRT(MIN(MAX(MAX(N{r},0),1/25),1))").number_format = "0.0000"
        ws.cell(row=r, column=27, value=f"=IF(N{r}>0,SFsa*ABS(Nbase)*Spot{dl}*Z{r},0)").number_format = "#,##0.00"
        ws.cell(row=r, column=28, value=f"=MAX(Exposure!J{e}-R{r},0)").number_format = "#,##0.00"
        ws.cell(row=r, column=29, value=f"=IF(AA{r}>0,MIN(1,0.05+0.95*EXP(MIN((Exposure!J{e}-R{r})/(1.9*AA{r}),50))),1)").number_format = "0.0000"
        ws.cell(row=r, column=30, value=f"=AlphaSA*(AB{r}+AC{r}*AA{r})").number_format = "#,##0.00"
        # ColVA: the carry of the variation margin against cash at OIS; what we posted earns CarryPost, what we hold earns CarryRecv (both over OIS)
        ws.cell(row=r, column=31, value=f"=(Exposure!M{e}*CarryPost/10000+Exposure!L{e}*CarryRecv/10000)*Dt*C{r}").number_format = "#,##0.00"
    r1 = r0 + T - 1
    rt = r1 + 2
    totals = [("CVA", f"=-SUM(J{r0}:J{r1})"), ("DVA", f"=SUM(K{r0}:K{r1})"), ("FCA", f"=-SUM(L{r0}:L{r1})"), ("FBA", f"=SUM(M{r0}:M{r1})"),
              ("KVA", f"=-SUM(W{r0}:W{r1})"), ("MVA", f"=-SUM(Y{r0}:Y{r1})"), ("ColVA", f"=SUM(AE{r0}:AE{r1})"), ("XVA total", f"=SUM(B{rt}:B{rt + 6})"),
              ("EAD over the first step", f"=U{r0}"), ("Capital over the first step", f"=V{r0}"), ("IM₀", "=IM0"), ("Peak EE", f"=MAX(H{r0}:H{r1})"), ("Peak PFE", f"=MAX(Exposure!F{rs + 1}:F{rs + T})")]
    for i, (label, f) in enumerate(totals):
        ws.cell(row=rt + i, column=1, value=label).font = Font(bold=True)
        ws.cell(row=rt + i, column=2, value=f).number_format = "#,##0.00"
    ws.cell(row=rt + len(totals) + 1, column=1, value=("Capital and initial margin are held through a step, so the remaining life m is read at the middle of it (t − Δ/2): the step that ends on settlement is charged like the others; the add-on is SA-CCR's for the pair's class: the supervisory factor × the notional in the quote currency at spot × the maturity factor " + ("× the option's supervisory delta (Model sheet), held along the grid." if opt else "(one trade, δ = ±1)."))).font = Font(color=W.MUTED)
    W.widths(ws, [44, 10, 12, 10, 10, 10, 10, 13, 13, 11, 11, 11, 11, 10, 10, 8, 12, 12, 12, 10, 13, 12, 11, 12, 11, 11])
    ws.freeze_panes = "C20"
    return r0, r1, rt


def _engine_sheet(wb, case, eng, blocks, rs, rt, opt: bool = False):
    T = eng["T"]; fb = blocks["F"]
    ws = wb.create_sheet("Engine")
    ws["A1"] = "WHAT THE ENGINE COMPUTED ON THE SAME DRAWS"; ws["A1"].font = W.F_TITLE
    ws["A2"] = (f"pricing/fx_xva.{'option_xva (simulate_option_paths' if opt else 'forward_xva (simulate_paths'}, then pricing/xva_engine.run_waterfall) under each CSA preset, written at export. "
                "The 'selected' column follows the preset chosen on the Exposure sheet and feeds the Checks."); ws["A2"].font = W.F_SUB
    W.header(ws, 4, ["Metric"] + list(PRESETS) + ["selected"])
    metrics = [("CVA", "cva"), ("DVA", "dva"), ("FCA", "fca"), ("FBA", "fba"), ("KVA", "kva"), ("MVA", "mva"), ("ColVA", "colva"), ("XVA total", "xva_total"),
               ("EAD over the first step", "ead_0"), ("Capital over the first step", "capital_0"), ("IM₀", "im_0"), ("Peak EE", None), ("Peak PFE", None)]
    r = 5
    for label, attr in metrics:
        ws.cell(row=r, column=1, value=label)
        for k, preset in enumerate(PRESETS):
            wf = eng["runs"][preset][1]
            v = getattr(wf, attr) if attr else (max(wf.ee) if label == "Peak EE" else max(wf.pfe))
            c = ws.cell(row=r, column=2 + k, value=float(v)); c.fill = W.FILL_RJ; c.number_format = "#,##0.00"
        ws.cell(row=r, column=5, value=f"=INDEX(B{r}:D{r},MATCH(Preset,$B$4:$D$4,0))").number_format = "#,##0.00"
        W.check(wb, "Waterfall", label, f"Waterfall!B{rt + metrics.index((label, attr))}", f"Engine!E{r}", 1e-6)
        r += 1
    r += 1
    ws.cell(row=r, column=1, value="PER STEP: EE / ENE / PFE under each preset").font = W.F_SECTION; r += 1
    W.header(ws, r, ["step"] + [f"{p} {m}" for p in PRESETS for m in ("EE", "ENE", "PFE")] + ["selected EE", "selected ENE", "selected PFE"]); r += 1
    for j in range(1, T + 1):
        ws.cell(row=r, column=1, value=j)
        col = 2
        for p in PRESETS:
            wf = eng["runs"][p][1]
            for arr in (wf.ee, wf.ene, wf.pfe):
                c = ws.cell(row=r, column=col, value=float(arr[j - 1])); c.fill = W.FILL_RJ; c.number_format = "#,##0.00"; col += 1
        for m, mi in (("EE", 0), ("ENE", 1), ("PFE", 2)):
            ws.cell(row=r, column=col, value=f"=INDEX(B{r}:J{r},3*(MATCH(Preset,$B$4:$D$4,0)-1)+{mi + 1})").number_format = "#,##0.00"
            W.check(wb, "Exposure", f"{m} at step {j}", f"Exposure!{'DEF'[mi]}{rs + j}", f"Engine!{L(col)}{r}", 1e-6)
            col += 1
        r += 1
    r += 1
    ws.cell(row=r, column=1, value="THE FORWARD ON A FEW PATHS (simulate_paths' f_t)").font = W.F_SECTION; r += 1
    W.header(ws, r, ["path", "step", "F_t (engine)", "F_t (Paths sheet)"]); r += 1
    f_t = eng["noise"]["f_t"]
    for p, j in sorted({(0, 1), (0, T), (N_PATHS // 2 - 1, max(1, T // 2)), (N_PATHS - 1, 1), (N_PATHS - 1, T)}):
        ws.cell(row=r, column=1, value=p + 1); ws.cell(row=r, column=2, value=j)
        c = ws.cell(row=r, column=3, value=float(f_t[p, j - 1])); c.fill = W.FILL_RJ; c.number_format = case["spot_fmt"]
        ws.cell(row=r, column=4, value=f"=Paths!{L(1 + j)}{fb[0] + p}").number_format = case["spot_fmt"]
        W.check(wb, "Paths", f"F_t on path {p + 1} at step {j}", f"Paths!{L(1 + j)}{fb[0] + p}", f"Engine!C{r}", 1e-9)
        r += 1
    r += 1
    if opt:
        ws.cell(row=r, column=1, value="THE FORWARD AT THE EXPIRY ON A FEW PATHS (interior_levels)").font = W.F_SECTION; r += 1
        W.header(ws, r, ["path", "", "F_e (engine)", "F_e (Paths sheet)"]); r += 1
        for p in (0, 1, N_PATHS // 2 - 1, N_PATHS - 1):
            ws.cell(row=r, column=1, value=p + 1)
            c = ws.cell(row=r, column=3, value=float(eng["f_exp"][p])); c.fill = W.FILL_RJ; c.number_format = case["spot_fmt"]
            ws.cell(row=r, column=4, value=f"=Paths!$B${blocks['FE'][0] + p}").number_format = case["spot_fmt"]
            W.check(wb, "Paths", f"F at the expiry on path {p + 1}", f"Paths!$B${blocks['FE'][0] + p}", f"Engine!C{r}", 1e-9)
            r += 1
        r += 1
        ws.cell(row=r, column=1, value="THE OPTION'S VALUE ON A FEW PATHS (simulate_option_paths' values)").font = W.F_SECTION; r += 1
        W.header(ws, r, ["path", "step", "V (engine)", "V (Paths sheet)"]); r += 1
        vb, vp = blocks["V"], eng["v_paths"]
        for p, j in sorted({(0, 1), (0, T), (0, T - 1), (N_PATHS // 2 - 1, max(1, T // 2)), (N_PATHS - 1, 1), (N_PATHS - 1, T - 1), (N_PATHS - 1, T)}):
            ws.cell(row=r, column=1, value=p + 1); ws.cell(row=r, column=2, value=j)
            c = ws.cell(row=r, column=3, value=float(vp[p, j - 1])); c.fill = W.FILL_RJ; c.number_format = "#,##0.00"
            ws.cell(row=r, column=4, value=f"=Paths!{L(1 + j)}{vb[0] + p}").number_format = "#,##0.00"
            W.check(wb, "Paths", f"V on path {p + 1} at step {j}", f"Paths!{L(1 + j)}{vb[0] + p}", f"Engine!C{r}", 1e-8)
            r += 1
        r += 1
    ws.cell(row=r, column=1, value="Simulation").font = W.F_SECTION
    ws.cell(row=r + 1, column=1, value="σ (decimal)"); c = ws.cell(row=r + 1, column=2, value=eng["sigma"]); c.fill = W.FILL_RJ; c.number_format = "0.0000%"
    ws.cell(row=r + 2, column=1, value="V(0)"); c = ws.cell(row=r + 2, column=2, value=eng["v0"]); c.fill = W.FILL_RJ; c.number_format = "#,##0.00"
    ws.cell(row=r + 3, column=1, value="Supervisory factor"); c = ws.cell(row=r + 3, column=2, value=eng["sf"]); c.fill = W.FILL_RJ; c.number_format = "0.00%"
    ws.cell(row=r + 3, column=3, value=case["sf_basis"]).font = Font(color=W.MUTED)
    ws.cell(row=r + 4, column=1, value="Initial margin"); ws.cell(row=r + 4, column=3, value=eng["im_basis"]).font = Font(color=W.MUTED)
    W.widths(ws, [24] + [15] * 13)
    ws.freeze_panes = "B5"


def _convergence_sheet(wb, eng, blocks_exp, rs):
    T = eng["T"]; step = max(1, T // 2); res = blocks_exp["RES"]
    ws = wb.create_sheet("Convergence")
    ws["A1"] = f"MONTE CARLO CONVERGENCE · EE AT STEP {step}"; ws["A1"].font = W.F_TITLE
    ws["A2"] = "The running mean of the residual exposure over the first k paths, its standard error, and the engine's figure. In LIVE mode this is the error you are reading."; ws["A2"].font = W.F_SUB
    ws["A4"] = "Step"; ws["B4"] = step
    ws["A5"] = "Engine EE at this step (selected preset)"; ws["B5"] = f"=Exposure!D{rs + step}"; ws["B5"].number_format = "#,##0.00"
    W.header(ws, 7, ["k (paths)", "E⁺ on path k", "running mean", "standard error", "mean − 2·SE", "mean + 2·SE", "engine (sheet, selected)"])
    col = L(1 + step)
    for p in range(N_PATHS):
        r = 8 + p
        ws.cell(row=r, column=1, value=p + 1)
        ws.cell(row=r, column=2, value=f"=MAX(Exposure!{col}{res[0] + p}-Exposure!$K${rs + step},0)").number_format = "#,##0"
        ws.cell(row=r, column=3, value=f"=AVERAGE($B$8:B{r})").number_format = "#,##0"
        ws.cell(row=r, column=4, value=(f"=IF(A{r}>1,STDEV($B$8:B{r})/SQRT(A{r}),0)")).number_format = "#,##0"
        ws.cell(row=r, column=5, value=f"=C{r}-2*D{r}").number_format = "#,##0"
        ws.cell(row=r, column=6, value=f"=C{r}+2*D{r}").number_format = "#,##0"
        ws.cell(row=r, column=7, value="=$B$5").number_format = "#,##0"
    W.scenario(wb, "Convergence", (1, 8, 7 + N_PATHS), [("running mean", (3, 8, 7 + N_PATHS)), ("mean − 2·SE", (5, 8, 7 + N_PATHS)), ("mean + 2·SE", (6, 8, 7 + N_PATHS)), ("engine", (7, 8, 7 + N_PATHS))],
               f"EE at step {step}: running mean against path count", "paths", "USD")
    W.widths(ws, [12, 16, 16, 16, 16, 16, 22])
    ws.freeze_panes = "A8"


# ── the book ─────────────────────────────────────────────────────────────────

def _xva_forward_workbook(mkt, case: dict):
    from methodology.replicate import _curve_sheet, _readme
    base, quote, crypto = case["base"], case["quote"], case["pair"] != "EURUSD"
    fi = forward_inputs(mkt, case)
    eng = engine_runs(fi)
    inp, T = fi["inp"], eng["T"]
    wb = Workbook()
    _readme(wb, case["title"], [
        f"Default trade: buy {base} {case['notional']:,.10g} {MONTHS} months forward against {quote} at the fair forward ({'cash-settled in USD against the settlement price source, a non-deliverable forward' if crypto else 'deliverable'}), "
        f"monthly grid (a ticket of a year or less runs weekly steps in the app: the same arithmetic on more dates), {N_PATHS} paths; the engine's own random draws on the Normals sheet.",
        "Model: the forward is lognormal and driftless under the settlement-date forward measure at the vol the pair's surface gives at K = F for this tenor (Calibration sheet); "
        "V(t) = side·N·(F_t − K)·DF_q(t,T) with DF_q between today and settlement on the flat quote zero, the engine's own proxy (pricing/fx_xva.py, docs/xva.md §1).",
        *([f"Vol regimes: a digital asset's vol is not one level. On each path a day's vol is σ × a fast state (calm or stressed, {eng['regimes']['fast']['stressed_spell_days']:g} days of stress at a time) × a slow state "
           f"(low or high, about {eng['regimes']['slow']['high_spell_days']:g} days at a time), scaled so the variance expected over any period is σ²: between {eng['regimes']['lowest_vol_pct']:g} % and "
           f"{eng['regimes']['highest_vol_pct']:g} % here. Given the variance a step accumulated (U on the Normals sheet, the engine's own) the forward is lognormal over the step, so today's value is unchanged and the "
           f"tails over a margin period are fatter. Fitted to {eng['regimes']['days']} public daily closes to {eng['regimes']['as_of']} (pricing/vol_regimes.py, backend/scripts/calibrate_vol_regimes.py). "
           "LIVE mode re-rolls the normals and keeps the engine's U and Ω."] if eng.get("regimes") else []),
        "ENGINE mode (Model sheet) reproduces the engine to rounding: the Checks sheet compares the vol, the forward on a few paths, V(0), every EE, ENE and PFE and every XVA. LIVE mode re-rolls the normals with NORMSINV(RAND()) on each recalculation; "
        "the Convergence sheet shows the Monte Carlo error and the Checks read LIVE instead of PASS. Switch Excel to manual calculation before going LIVE.",
        "CSA: a preset (UNCOLLATERALISED, BILATERAL with a 10-day margin period, ON_CHAIN with a 5-day one) or your own thresholds and MTA; the Engine sheet holds the engine's run under each preset. "
        "Initial margin is the engine's own estimate from these paths: at each date the 99th percentile rise (what we call) and fall (what we post) of V over the margin period, about its mean. "
        "It is not an industry margin model; a desk with its own figure types it on the ticket.",
        f"The capital add-on is {case['sf_basis']}: the supervisory factor on the notional in the quote currency at spot.",
        "Not in the book: a ticket's fees; wrong-way risk as a default intensity tied to the asset (the Waterfall sheet has the multiplier alone, at one); the capital of a Group 2b digital asset; a margin period of a grid step or longer. The CEM and internal-model capital branches are in the Waterfall sheet's cells and are not among the Checks.",
        case["rate_note"],
    ], mkt, summary=[("Model", f"lognormal forward{' on the clock of its vol regimes' if eng.get('regimes') else ''}, σ = {eng['sigma']:.4%} from {fi['vol_source']}"), ("Paths", f"{N_PATHS} on {T} monthly steps (Δ = {eng['dt']:.5f}y)")])
    _curve_sheet(wb, mkt)
    grid_r0 = _model_sheet(wb, mkt, case, fi, eng)
    _calibration_sheet(wb, mkt, case, fi, eng, grid_r0)
    wf_noise = eng["runs"]["BILATERAL"][1].bridge_noise
    zrows, nrows = _normals_sheet(wb, eng, wf_noise)
    blocks = _paths_sheet(wb, case, eng, grid_r0, zrows)
    rs, blocks_exp = _exposure_sheet(wb, case, eng, blocks, nrows, grid_r0)
    r0, r1, rt = _waterfall_sheet(wb, case, eng, rs, grid_r0)
    _engine_sheet(wb, case, eng, blocks, rs, rt)
    _convergence_sheet(wb, eng, blocks_exp, rs)
    W.live(wb, "Mode")
    W.ticket(wb, "XVA (the ticket's XVA tab)", [("CVA", f"Waterfall!B{rt}", "#,##0.00", "cost"), ("DVA", f"Waterfall!B{rt + 1}", "#,##0.00", "benefit"), ("FCA", f"Waterfall!B{rt + 2}", "#,##0.00", ""),
                                               ("FBA", f"Waterfall!B{rt + 3}", "#,##0.00", ""), ("KVA", f"Waterfall!B{rt + 4}", "#,##0.00", ""), ("MVA", f"Waterfall!B{rt + 5}", "#,##0.00", ""), ("ColVA", f"Waterfall!B{rt + 6}", "#,##0.00", "carry of the VM held, against cash at OIS"),
                                               ("XVA TOTAL", f"Waterfall!B{rt + 7}", "#,##0.00", "all-in = NPV + XVA on the ticket"),
                                               ("EAD₀ / CAPITAL₀", f"Waterfall!B{rt + 8}", "#,##0.00", "SA-CCR at t = 0; capital on the next row"), ("IM₀", f"Waterfall!B{rt + 10}", "#,##0.00", "the margin we post at the first date: the engine's estimate, not an industry margin model"),
                                               ("PEAK EE", f"Waterfall!B{rt + 11}", "#,##0.00", ""), ("PEAK PFE 95%", f"Waterfall!B{rt + 12}", "#,##0.00", "")])
    W.ticket(wb, "THE FORWARD AND THE CSA", [("PAIR", "Model!B4", "@", ""), ("NOTIONAL", "Model!B6", "#,##0.####", base), ("DIRECTION", "Model!B7", '"BUY";"SELL";"FLAT"', f"+1 = buy {base}"),
                                             ("SETTLEMENT", "Model!B8", "yyyy-mm-dd", f"T = {inp.t_years:.4f}y"), ("FAIR FORWARD", "Model!B13", case["spot_fmt"], f"{quote} per {base}, as priced"),
                                             ("STRIKE K", "Model!B14", case["spot_fmt"], "the forward: NPV zero on day one"), ("NPV", "Model!B23", "#,##0.00", f"{quote}; V(0)"),
                                             ("VOL σ", "Model!B16", "0.0000%", fi["vol_source"]), (case["delta"], "Model!B22", "#,##0.00", "PV for +1 % spot; drives IM"),
                                             ("CSA PRESET", "Exposure!B4", "@", ""), ("MPoR", "Exposure!B9", "0", "business days"), ("MODE", "Model!B20", "@", "ENGINE or LIVE")])
    for sym, notn, ref, note, fmt in [
        ("F₀", "the forward as the ticket priced it" if fi["ticket"] else "covered interest parity from the pair's spot date", "Model!B13", "its derivation is the forward workbook's", case["spot_fmt"]),
        ("r_q", "the flat quote zero between today and settlement, as priced", "Model!B15", "the engine's proxy for the curve between today and settlement", "0.000000%"),
        ("σ", "the smile vol at K = F for the forward's tenor: the fixed point of σ = ATM − 2·RR·x + 16·BF·x², x = N(½σ√T) − ½", "Calibration!B5", "ATM, RR25, BF25 linear in time between quoted tenors, flat beyond", "0.0000%"),
        ("Δ, steps", "steps = max(2, ⌈12T⌉), Δ = T/steps", "Model!B18", "monthly steps: the grid of a ticket beyond a year, which this trade is", "0.00000000"),
        ("σ_k", "√(max(ATM(t_k)²·t_k − ATM(t_(k−1))²·t_(k−1), floor)/Δ): the step's vol from the surface's ATM term structure; σ where there is no surface", f"Model!F{grid_r0 + 1}", "step 1", "0.000000%"),
        ("DF_q(t,T)", "DF_q(0,T)/e^(−r_q·t)", f"Model!E{grid_r0 + 1}", "step 1", "0.00000000"),
        *([("U", "the variance a step accumulated on the path, as a multiple of σ²Δ", f"Normals!B{eng['clock_rows']['U'][0]}", "path 1, step 1: the asset's vol regimes, day by day (pricing/vol_regimes.py)", "0.000000"),
           ("F_t", "F_prev·exp(−½σ_k²Δ·U + σ_k·√(Δ·U)·Z)", f"Paths!B{blocks['F'][0]}", "the forward on path 1 at step 1", case["spot_fmt"])] if eng.get("clock_rows") else
          [("F_t", "F_prev·exp(−½σ_k²Δ + σ_k·√Δ·Z)", f"Paths!B{blocks['F'][0]}", "the forward on path 1 at step 1", case["spot_fmt"])]),
        ("V", "side·N·(F_t − K)·DF_q(t,T)", f"Paths!B{blocks['V'][0]}", "the forward's value on path 1 at step 1", "#,##0"),
        ("F(t−δ)", "exp(ln F_lo + Ω·(ln F_hi − ln F_lo) + N·σ·√(Ω(1−Ω)·Δ·U)), Ω the share of the step's variance before the date" if eng.get("clock_rows") else "exp(ln F_lo + w·(ln F_hi − ln F_lo) + N·σ·√(w(1−w)·Δ))", f"Exposure!B{blocks_exp['DV'][0]}", "the forward a margin period earlier: ln F is a Brownian bridge between two grid dates", case["spot_fmt"]),
        ("V(t−δ)", "side·N·(F(t−δ) − K)·DF_q(t−δ, T)", f"Exposure!B{blocks_exp['LAG'][0]}", "the trade valued on that level", "#,##0"),
        ("C", "max(V_lag − TH_cp, 0) − max(−V_lag − TH_own, 0), zeroed under the MTA", f"Exposure!B{blocks_exp['C'][0]}", "", "#,##0"),
        ("IM₀", "99th percentile fall of V over the margin period, about its mean", "Exposure!B18", "the first date; not an industry margin model", "#,##0.00"),
        ("EE, ENE, PFE", "mean(max(V−C−IM,0)), mean(min(V−C+IM,0)), 95th percentile of V−C", f"Exposure!D{rs + 1}", "step 1", "#,##0.00"),
        ("Q(t)", "exp(−h·t), h the hazard that makes the CDS fair", f"Waterfall!D{r0}", "fitted to the CDS contract (pricing/credit.py)", "0.000000"),
        ("CVA", "−LGD·Σ EE·ΔQ·Q_own(mid)·P(0,t)·WWR", f"Waterfall!B{rt}", "", "#,##0.00"), ("DVA", "+LGD_own·Σ |ENE|·ΔQ_own·Q_cp(mid)·P(0,t)", f"Waterfall!B{rt + 1}", "", "#,##0.00"),
        ("FCA, FBA (FVA is their sum)", "−Σ ftp·EE·S·Δ·P, +Σ max(ftp − s_own, 0)·|ENE|·S·Δ·P; S = both parties alive", f"Waterfall!B{rt + 2}", "", "#,##0.00"),
        ("EAD", "α·[RC + multiplier·add-on], add-on = SF·N·F₀·SD(m)·MF", f"Waterfall!U{r0}", "SA-CCR, step 1", "#,##0.00"),
        ("KVA", "−hurdle·Σ 8%·RW·EAD·Δ·P", f"Waterfall!B{rt + 4}", "", "#,##0.00"), ("MVA", "−Σ IM(t)·max(ftp − pickup, 0)·Δ·P", f"Waterfall!B{rt + 5}", "", "#,##0.00"),
        ("ColVA", "Σ (VM posted·s_post + VM received·s_recv)·Δ·P, the carries over OIS of what the margin is held in", f"Waterfall!B{rt + 6}", "zero for cash", "#,##0.00"),
    ]:
        W.derive(wb, sym, notn, ref, note, fmt)
    return wb, eng["runs"][DEFAULT_PRESET][1].xva_total


def _xva_option_workbook(mkt, case: dict):
    """The XVA book of a European option on a currency pair or a digital asset: the forward book's sheets with the
    option's value on every path in place of the forward's, in the ticket's FLAT vol mode."""
    from methodology.replicate import _curve_sheet, _readme
    base, quote, crypto = case["base"], case["quote"], case["pair"] != "EURUSD"
    fi = option_inputs(mkt, case)
    eng = engine_runs(fi)
    inp, T = fi["inp"], eng["T"]
    kind = "call" if str(inp.spec.option_type).upper() == "CALL" else "put"
    wb = Workbook()
    _readme(wb, case["title"], [
        f"Default trade: buy a European {base} {kind} on {case['notional']:,.10g} {base} against {quote}, struck at the forward, expiring in {MONTHS} months "
        f"({'cash-settled in USD against the settlement price source the business day after the expiry, a non-deliverable option' if crypto else 'delivered the spot lag after the expiry'}); "
        f"monthly grid (the grid of a ticket beyond a year, which this trade is), {N_PATHS} paths; the engine's own random draws on the Normals sheet.",
        "This is the ticket's XVA run in its FLAT vol mode (the switch beside the vol on the XVA tab): one vol, the surface's at the option's expiry and strike (Calibration sheet), "
        "drives every path and values the option on every path. In the ticket's SURFACE mode, its default, the paths step the surface's term structure and each path reads the smile at its "
        "own moneyness, eight groups of paths each valued at its group's vol: that mode is not rebuilt here, and neither are the other styles (American, digital, barrier, touch).",
        "Model: the forward to settlement is lognormal and driftless under the settlement-date forward measure; the spot it implies carries the forward's own carry; before the expiry the option is valued on "
        "each path as the ticket prices it, with the time left: on the forward to settlement, discounted from the settlement date (Garman–Kohlhagen); the expiry lies inside the last step, where the forward at the expiry is drawn between the two grid levels, and at the settlement date the option is its payoff on it "
        "(pricing/fx_xva.option_xva, docs/xva.md). The run's value today is the ticket's price: the Model sheet checks one against the other.",
        *([f"Vol regimes: a digital asset's vol is not one level. On each path a day's vol is σ × a fast state (calm or stressed, {eng['regimes']['fast']['stressed_spell_days']:g} days of stress at a time) × a slow state "
           f"(low or high, about {eng['regimes']['slow']['high_spell_days']:g} days at a time), scaled so the variance expected over any period is σ²: between {eng['regimes']['lowest_vol_pct']:g} % and "
           f"{eng['regimes']['highest_vol_pct']:g} % here. The spot moves on that clock (U on the Normals sheet, the engine's own); the option is still marked at σ on every path. "
           f"Fitted to {eng['regimes']['days']} public daily closes to {eng['regimes']['as_of']} (pricing/vol_regimes.py). LIVE mode re-rolls the normals and keeps the engine's U and Ω."] if eng.get("regimes") else []),
        "ENGINE mode (Model sheet) reproduces the engine to rounding: the Checks sheet compares the vol, the forward and the option's value on a few paths, V(0), every EE, ENE and PFE and every XVA. LIVE mode re-rolls the normals "
        "with NORMSINV(RAND()) on each recalculation; the Convergence sheet shows the Monte Carlo error and the Checks read LIVE instead of PASS. Switch Excel to manual calculation before going LIVE.",
        "CSA: a preset (UNCOLLATERALISED, BILATERAL with a 10-day margin period, ON_CHAIN with a 5-day one) or your own thresholds and MTA; the Engine sheet holds the engine's run under each preset. "
        "The value a margin period earlier is the option's closed form on the level drawn there, not a straight line between two grid values. Initial margin is the engine's own estimate from these paths: "
        "at each date the 99th percentile rise (what we call) and fall (what we post) of V over the margin period, about its mean. It is not an industry margin model; a desk with its own figure types it on the ticket.",
        f"The capital add-on is {case['sf_basis']}: the supervisory factor on the notional in the quote currency at spot, at the option's supervisory delta (CRE52.40: the Black delta of its strike at the class's supervisory volatility).",
        "A bought option is an asset on every path: uncollateralised it has no negative exposure, so DVA and FBA are nothing; under a CSA the collateral held against it leaves a residual of either sign. "
        "Change the side on the Model sheet to see the sold option (the Checks then read against a bought one).",
        "Not in the book: a ticket's fees; wrong-way risk as a default intensity tied to the asset (the Waterfall sheet has the multiplier alone, at one); the capital of a Group 2b digital asset; a margin period of a grid step or longer. The CEM and internal-model capital branches are in the Waterfall sheet's cells and are not among the Checks.",
        case["rate_note"],
    ], mkt, summary=[("Model", f"European {kind} on a lognormal forward{' on the clock of its vol regimes' if eng.get('regimes') else ''}, σ = {eng['sigma']:.4%} from {fi['vol_source']}"),
                     ("Paths", f"{N_PATHS} on {T} monthly steps (Δ = {eng['dt']:.5f}y)")])
    _curve_sheet(wb, mkt)
    grid_r0 = _option_model_sheet(wb, mkt, case, fi, eng)
    _calibration_sheet(wb, mkt, case, fi, eng, grid_r0, opt=True)
    wf_noise = eng["runs"]["BILATERAL"][1].bridge_noise
    zrows, nrows = _normals_sheet(wb, eng, wf_noise)
    blocks = _paths_sheet(wb, case, eng, grid_r0, zrows, opt=True)
    rs, blocks_exp = _exposure_sheet(wb, case, eng, blocks, nrows, grid_r0, opt=True)
    r0, r1, rt = _waterfall_sheet(wb, case, eng, rs, grid_r0, opt=True)
    _engine_sheet(wb, case, eng, blocks, rs, rt, opt=True)
    _convergence_sheet(wb, eng, blocks_exp, rs)
    W.live(wb, "Mode")
    W.ticket(wb, "XVA (the ticket's XVA tab, FLAT vol mode)", [("CVA", f"Waterfall!B{rt}", "#,##0.00", "cost"), ("DVA", f"Waterfall!B{rt + 1}", "#,##0.00", "benefit"), ("FCA", f"Waterfall!B{rt + 2}", "#,##0.00", ""),
                                                              ("FBA", f"Waterfall!B{rt + 3}", "#,##0.00", ""), ("KVA", f"Waterfall!B{rt + 4}", "#,##0.00", ""), ("MVA", f"Waterfall!B{rt + 5}", "#,##0.00", ""), ("ColVA", f"Waterfall!B{rt + 6}", "#,##0.00", "carry of the VM held, against cash at OIS"),
                                                              ("XVA TOTAL", f"Waterfall!B{rt + 7}", "#,##0.00", "all-in = NPV + XVA on the ticket"),
                                                              ("EAD₀ / CAPITAL₀", f"Waterfall!B{rt + 8}", "#,##0.00", "SA-CCR at t = 0; capital on the next row"), ("IM₀", f"Waterfall!B{rt + 10}", "#,##0.00", "the margin we post at the first date: the engine's estimate, not an industry margin model"),
                                                              ("PEAK EE", f"Waterfall!B{rt + 11}", "#,##0.00", ""), ("PEAK PFE 95%", f"Waterfall!B{rt + 12}", "#,##0.00", "")])
    W.ticket(wb, "THE OPTION AND THE CSA", [("PAIR", "Model!B4", "@", ""), ("NOTIONAL", "Model!B6", "#,##0.####", base), ("SIDE", "Model!B7", '"BOUGHT";"SOLD";"FLAT"', "+1 = bought"),
                                            ("TYPE", "Model!B22", '"CALL";"PUT";"—"', f"on {base}"), ("EXPIRY", "Model!B23", "yyyy-mm-dd", f"T_e = {inp.t_expiry:.4f}y"),
                                            ("SETTLEMENT", "Model!B8", "yyyy-mm-dd", f"T_s = {inp.t_settle:.4f}y"), ("FORWARD", "Model!B13", case["spot_fmt"], f"{quote} per {base}, to settlement, as priced"),
                                            ("STRIKE K", "Model!B14", case["spot_fmt"], "the forward"), ("NPV", "Model!B30", "#,##0.00", f"{quote}; the ticket's price"), ("V(0)", "Model!B29", "#,##0.00", "the run's value today: the same figure"),
                                            ("VOL σ", "Model!B16", "0.0000%", fi["vol_source"]), ("CSA PRESET", "Exposure!B4", "@", ""), ("MPoR", "Exposure!B9", "0", "business days"), ("MODE", "Model!B20", "@", "ENGINE or LIVE")])
    cr = eng.get("clock_rows")
    for sym, notn, ref, note, fmt in [
        ("F₀", "the forward to settlement as the ticket priced it" if fi["ticket"] else "covered interest parity from the pair's spot date", "Model!B13", "its derivation is the forward workbook's", case["spot_fmt"]),
        ("r_q", "−ln DF_q(0,T_s)/T_s", "Model!B15", "the flat quote zero between today and settlement: the engine's proxy for the curve", "0.000000%"),
        ("r_b", "r_q − ln(F₀/S)/T_s", "Model!B25", "the carry the forward implies, held along the path", "0.000000%"),
        ("σ", "the smile vol at the option's expiry and strike: the fixed point of σ = ATM − 2·RR·x + 16·BF·x², x = N(d₁) − ½", "Calibration!B5", "ATM, RR25, BF25 linear in time between quoted tenors, flat beyond; held on every path (FLAT)", "0.0000%"),
        ("V(0)", "side·N·DF_q(0,T_s)·cp·[F₀·N(cp·d₁) − K·N(cp·d₂)], d₁ = [ln(F₀/K) + ½σ²T_e]/(σ√T_e)", "Model!B29", "the run's value today: the ticket's price", "#,##0.00"),
        ("Δ, steps", "steps = max(2, ⌈12T_s⌉), Δ = T_s/steps", "Model!B18", "monthly steps: the grid of a ticket beyond a year, which this trade is", "0.00000000"),
        *([("U", "the variance a step accumulated on the path, as a multiple of σ²Δ", f"Normals!B{cr['U'][0]}", "path 1, step 1: the asset's vol regimes, day by day (pricing/vol_regimes.py)", "0.000000"),
           ("F_t", "F_prev·exp(−½σ²Δ·U + σ·√(Δ·U)·Z)", f"Paths!B{blocks['F'][0]}", "the forward on path 1 at step 1", case["spot_fmt"])] if cr else
          [("F_t", "F_prev·exp(−½σ²Δ + σ·√Δ·Z)", f"Paths!B{blocks['F'][0]}", "the forward on path 1 at step 1", case["spot_fmt"])]),
        ("F_e", "exp(ln F_(n−1) + ω_e·(ln F_n − ln F_(n−1)) + X·σ·√(Δ·ω_e(1−ω_e)))", f"Paths!B{blocks['FE'][0]}", "the forward at the expiry on path 1: a bridge inside the last step; the payoff is on it", case["spot_fmt"]),
        ("d₁", "[ln(F_t/K) + ½σ²τ]/(σ√τ), τ = T_e − t", f"Paths!B{blocks['D1'][0]}", "path 1 at step 1", "0.000000"),
        ("V", "side·N·DF_q(t,T_s)·cp·[F_t·N(cp·d₁) − K·N(cp·d₂)]; at the last date side·N·max(cp·(F_e − K), 0)", f"Paths!B{blocks['V'][0]}", "the option's value on path 1 at step 1", "#,##0"),
        ("F(t−δ)", "exp(ln F_lo + Ω·(ln F_hi − ln F_lo) + N·σ·√(Ω(1−Ω)·Δ·U)), Ω the share of the step's variance before the date" if cr else "exp(ln F_lo + w·(ln F_hi − ln F_lo) + N·σ·√(w(1−w)·Δ))", f"Exposure!B{blocks_exp['DV'][0]}", "the forward a margin period earlier: ln F is a Brownian bridge between two grid dates", case["spot_fmt"]),
        ("V(t−δ)", "the same closed form on F(t−δ) with the time left to the expiry, discounted from the settlement date; in the last step F(t−δ) is on the bridge to F_e", f"Exposure!B{blocks_exp['LAG'][0]}", "the option valued on that level", "#,##0"),
        ("C", "max(V_lag − TH_cp, 0) − max(−V_lag − TH_own, 0), zeroed under the MTA", f"Exposure!B{blocks_exp['C'][0]}", "", "#,##0"),
        ("IM₀", "99th percentile fall of V over the margin period, about its mean", "Exposure!B18", "the first date; not an industry margin model", "#,##0.00"),
        ("EE, ENE, PFE", "mean(max(V−C−IM,0)), mean(min(V−C+IM,0)), 95th percentile of V−C", f"Exposure!D{rs + 1}", "step 1", "#,##0.00"),
        ("Q(t)", "exp(−h·t), h the hazard that makes the CDS fair", f"Waterfall!D{r0}", "fitted to the CDS contract (pricing/credit.py)", "0.000000"),
        ("CVA", "−LGD·Σ EE·ΔQ·Q_own(mid)·P(0,t)·WWR", f"Waterfall!B{rt}", "", "#,##0.00"), ("DVA", "+LGD_own·Σ |ENE|·ΔQ_own·Q_cp(mid)·P(0,t)", f"Waterfall!B{rt + 1}", "", "#,##0.00"),
        ("FCA, FBA (FVA is their sum)", "−Σ ftp·EE·S·Δ·P, +Σ max(ftp − s_own, 0)·|ENE|·S·Δ·P; S = both parties alive", f"Waterfall!B{rt + 2}", "", "#,##0.00"),
        ("δ_s", "side·cp·N(cp·[ln(S/K) + ½σ_s²T_e]/(σ_s√T_e))", "Model!B33", "the supervisory delta of the strike (CRE52.40), held along the grid", "0.00000000"),
        ("EAD", "α·[RC + multiplier·add-on], add-on = SF·N·S·|δ_s|·MF", f"Waterfall!U{r0}", "SA-CCR, step 1", "#,##0.00"),
        ("KVA", "−hurdle·Σ 8%·RW·EAD·Δ·P", f"Waterfall!B{rt + 4}", "", "#,##0.00"), ("MVA", "−Σ IM(t)·max(ftp − pickup, 0)·Δ·P", f"Waterfall!B{rt + 5}", "", "#,##0.00"),
        ("ColVA", "Σ (VM posted·s_post + VM received·s_recv)·Δ·P, the carries over OIS of what the margin is held in", f"Waterfall!B{rt + 6}", "zero for cash", "#,##0.00"),
    ]:
        W.derive(wb, sym, notn, ref, note, fmt)
    return wb, eng["runs"][DEFAULT_PRESET][1].xva_total


def xva_fx_option_workbook(mkt):
    return _xva_option_workbook(mkt, XVA_FX_OPTION_CASE)


def xva_crypto_option_workbook(mkt):
    return _xva_option_workbook(mkt, XVA_CRYPTO_OPTION_CASE)


def xva_fx_workbook(mkt):
    return _xva_forward_workbook(mkt, XVA_FX_CASE)


def xva_crypto_workbook(mkt):
    return _xva_forward_workbook(mkt, XVA_CRYPTO_CASE)
