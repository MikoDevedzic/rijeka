"""
XVA for FX and crypto forwards, through the same waterfall as the rates book.

A forward's mark-to-market at time t is ±N·(F_t − K)·DF_q(t, T). Under the
T-forward measure F_t is driftless and lognormal with a flat volatility σ, so
the exposure paths are simulated directly (no rate model is needed) and
handed to pricing.xva_engine.run_waterfall, which applies the CSA, initial
margin and the CVA / DVA / FCA / FBA / KVA / MVA integrals exactly as it does
for a swap. σ is the pair's surface, or a desk input, or the default below
for a pair with none, and the run says which.

Initial margin is an amount the desk sets, or the engine's own estimate from
these paths (xva_engine.model_im). It is not an industry margin model.

Capital: the add-on is SA-CCR's for the asset class of the pair (saccr_rows):
foreign exchange (CRE52), a Group 2a cryptoasset (SCO60.98) or a Group 2b
cryptoasset (SCO60.99).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

from pricing.csa import CSA
from pricing.xva_engine import WaterfallParams, WaterfallResult, hazard_beta, run_waterfall

# The vol of a pair with no surface saved: one table, the pricer's (pricing/fx_vol.DEFAULT_VOL_PCT), since 0.63.0.
from pricing.fx_vol import DEFAULT_VOL_PCT, MAJORS as G10, default_vol_pct      # noqa: E402,F401  (names other modules import from here)
# Which Basel group a digital asset is run under when the desk does not say (SCO60.55: Group 2a needs a
# regulated derivative or ETF, USD 10bn of market capitalisation, USD 50m of daily volume and a year of prices,
# shown to the supervisor; everything else is 2b). The default is this engine's reading, the desk's to change.
GROUP_2A_DEFAULT = {"BTC", "ETH"}


def is_crypto(pair: str) -> bool:
    return pair[:3].upper() not in G10


def crypto_group_of(pair: str, group: Optional[str] = None) -> Optional[str]:
    """'2a' or '2b' for a digital asset (the desk's choice, else the default above); None for a currency pair."""
    if not is_crypto(pair):
        return None
    g = str(group or "").lower().replace("group", "").strip()
    if g in ("2a", "2b"):
        return g
    if g:
        raise ValueError("crypto_group must be 2a or 2b")
    return "2a" if pair[:3].upper() in GROUP_2A_DEFAULT else "2b"


@dataclass
class ForwardXvaInput:
    pair: str
    base_notional: float
    forward: float              # fair forward today, quote per base
    strike: float               # contract rate K
    t_years: float              # to settlement
    df_quote_t: float           # DF_q(0, T) on the quote (settlement) curve
    quote_zero: float           # continuous zero to T on the quote curve (for DF_q(0, t) along the grid)
    direction: str = "BUY"      # of the base currency
    vol_pct: Optional[float] = None
    spot01: Optional[float] = None   # PV for +1 % spot
    spot: Optional[float] = None     # today's spot, for the SA-CCR notional (CRE52.35); None = the forward stands in
    vol_source: Optional[str] = None # where vol_pct came from (the pair's surface, a desk input); None = the demo default
    pillars: Optional[list] = None   # the pair's surface (fx_vol.parse_surface): the paths step with its ATM term structure
    regimes: bool = True             # a digital asset's vol regimes (pricing/vol_regimes)   ; False: one vol, for comparison
    grid_per_year: Optional[int] = None   # steps a year for the run; None = exposure_grid's rule (weekly to a year, monthly beyond)


WEEKLY_TO_YEARS = 1.02           # a one-year ticket is still on weekly steps: 372 days, with a leap day and a roll over a weekend


def exposure_grid(t_years: float, per_year: Optional[int] = None) -> tuple[int, float]:
    """(steps, dt) to the settlement: weekly steps for a trade of up to a year, monthly beyond; at least two.

    Weekly since 0.28.0. The exposure of a short trade is far from flat over a month, and on two or three monthly
    steps CVA and FCA depended on the grid (a one-month digital-asset forward read 31 % above the same run on
    daily steps). With weekly steps and the charge taken on the exposure averaged across each step
    (run_waterfall's average_exposure) the figure is within 4 % of daily steps from one month to a year. Beyond a
    year the steps stay monthly: at one year the averaged charge on monthly steps is within 3 % of daily steps (not
    measured further out), and ten years of weekly steps at ten
    thousand paths is more than one run may cost. `per_year` sets the steps a year whatever the tenor (the
    replication workbook runs monthly steps: `grid_per_year` on an input)."""
    if per_year is None:
        per_year = 52 if t_years <= WEEKLY_TO_YEARS else 12
    steps = max(2, int(math.ceil(t_years * per_year)))
    return steps, t_years / steps


def _grid_of(leg, t_years: float) -> tuple[int, float]:
    """The grid of a run on this leg: the rule, or the steps a year the input asks for."""
    return exposure_grid(t_years, getattr(leg, "grid_per_year", None))


def regimes_meta(leg, vol_pct: float) -> Optional[dict]:
    """What a run says about its vol regimes: the two levels at this ticket's vol, how often and how long, and where
    the parameters come from. None when the level has one vol (a currency pair, or regimes turned off)."""
    reg = _regimes(leg)
    return reg.describe(vol_pct) if reg is not None else None


def with_fees(paths: np.ndarray, v0: float, lag, cash: Optional[list], steps: int, dt: float, zero: float):
    """The set's value with its fees still to come (pricing/fees.py): on every path at every date the fees dated
    after it, discounted on the flat quote zero; today's value with them; and the value a margin period earlier with
    the fees dated after THAT time, so a fee paid inside a margin period is a payment the collateral had not yet
    seen. `cash` is [(years from today, signed amount)]; None or empty changes nothing. Returns the three and what
    the run says about its fees."""
    if not cash:
        return paths, v0, lag, None
    from pricing.fees import value_at
    t = np.arange(1, steps + 1) * dt
    on_grid, today = value_at(cash, t, zero), float(value_at(cash, 0.0, zero)[0])

    def lag_with_fees(lag_y: float, rng: np.random.Generator, noise_out: Optional[np.ndarray] = None) -> np.ndarray:
        return lag(lag_y, rng, noise_out) + value_at(cash, np.maximum(t - lag_y, 0.0), zero)[None, :]
    return paths + on_grid[None, :], v0 + today, lag_with_fees, {"count": len(cash), "pv": today, "on_grid": [float(x) for x in on_grid]}


def _regimes(leg):
    """The vol regimes of the leg's asset, when it has them and the leg has not turned them off."""
    from pricing.vol_regimes import regimes_of
    return regimes_of(leg.pair) if getattr(leg, "regimes", True) else None


def _driver(n_paths: int, steps: int, dt: float, seed: int, sigma: float, pillars: Optional[list], regimes=None):
    """The standard normals drawn, the grid, the step vols, M and the variance clock: the driftless level every
    forward of the pair rides (F_t = F_0 · M_t, E[M_t] = 1). With a surface, the step vols give Var(ln M_t) the ATM
    variance at every grid date; without one, a flat sigma. With `regimes` (a digital asset: pricing/vol_regimes)
    the variance a step accumulates is the step vol's times what the path's days in each regime add up to, mean
    one: given that clock the level is lognormal as before, and the same standard normals drive it. The clock is
    None without regimes."""
    rng = np.random.default_rng(seed)
    z = rng.standard_normal((n_paths, steps))
    t = np.arange(1, steps + 1) * dt
    ck = None
    if regimes is not None:
        from pricing.vol_regimes import clock, step_variance
        from pricing.fx_vol import step_vols
        ck = clock(regimes, n_paths, steps, dt, seed)
        sv = np.array(step_vols(pillars, t)) if pillars else np.full(steps, sigma)
        var = (sv ** 2 * dt)[None, :] * step_variance(ck)
        m = np.exp(np.cumsum(-0.5 * var + np.sqrt(var) * z, axis=1))
    elif pillars:
        from pricing.fx_vol import step_vols
        sv = np.array(step_vols(pillars, t))
        m = np.exp(np.cumsum(-0.5 * sv ** 2 * dt + sv * math.sqrt(dt) * z, axis=1))
    else:
        sv = np.full(steps, sigma)
        w = np.cumsum(z, axis=1) * math.sqrt(dt)
        m = np.exp(-0.5 * sigma ** 2 * t + sigma * w)
    return z, t, sv, m, ck


def _settle_step(t: np.ndarray, t_settle: float) -> int:
    """The first grid date at or after a settlement; the last one when the grid ends before it."""
    return next((k for k in range(len(t)) if t[k] >= t_settle - 1e-9), len(t) - 1)


def _forward_sigma(inp: ForwardXvaInput) -> float:
    return (inp.vol_pct if inp.vol_pct is not None else default_vol_pct(inp.pair)) / 100.0


def _forward_values(inp: ForwardXvaInput, steps: int, dt: float, m: np.ndarray) -> tuple[np.ndarray, float, dict]:
    """A forward's MtM from our side on a grid of `steps` × dt driven by M, and V0. On a grid longer than the
    forward (a package, simulate_package_paths) it stays to the first grid date at or after its settlement, where it
    is its settled amount, and is nothing after: a settlement between two grid dates is read at the later one."""
    sign = 1.0 if str(inp.direction).upper() == "BUY" else -1.0
    t = np.arange(1, steps + 1) * dt
    f_t = inp.forward * m
    # DF_q(t, T) = DF_q(0, T) / DF_q(0, t) with the flat continuous zero to T as the curve proxy
    p0 = [math.exp(-inp.quote_zero * k * dt) for k in range(steps + 2)]
    df_t_T = np.array([inp.df_quote_t / p0[k] for k in range(1, steps + 1)])
    paths = sign * inp.base_notional * (f_t - inp.strike) * df_t_T[None, :]
    if t[-1] > inp.t_years + 1e-9:
        k_set = _settle_step(t, inp.t_years)
        if t[k_set] > inp.t_years + 1e-9:
            paths[:, k_set] = sign * inp.base_notional * (f_t[:, k_set] - inp.strike)      # settled: no discounting left
        paths[:, k_set + 1:] = 0.0
    v0 = sign * inp.base_notional * (inp.forward - inp.strike) * inp.df_quote_t
    return paths, v0, {"f_t": f_t, "df_t_T": df_t_T, "p0": p0}


def wwr_of(x: np.ndarray, cp_hazard_if_halves: float, own_hazard_if_halves: float) -> Optional[dict]:
    """The waterfall's wrong-way input from the desk's two numbers (the multiple each party's default intensity
    takes when the asset halves against its forward); None when both are 1, default independent of the asset."""
    b_cp, b_ow = hazard_beta(cp_hazard_if_halves), hazard_beta(own_hazard_if_halves)
    if b_cp == 0.0 and b_ow == 0.0:
        return None
    return {"x": x, "beta_cp": b_cp, "beta_own": b_ow}


def wwr_meta(wf: WaterfallResult, cp_hazard_if_halves: float, own_hazard_if_halves: float) -> Optional[dict]:
    if wf.cva_independent is None and wf.dva_independent is None:
        return None
    # a party that was not linked has no separate independent figure: its charge is on its own curve already. (Since
    # 0.50.0 that charge still moves a little with the OTHER party's link, through the first-to-default weight.)
    return {"cp_hazard_if_halves": float(cp_hazard_if_halves), "own_hazard_if_halves": float(own_hazard_if_halves),
            "cva_independent": wf.cva_independent if wf.cva_independent is not None else wf.cva,
            "dva_independent": wf.dva_independent if wf.dva_independent is not None else wf.dva,
            "model": "default intensity h = c(t)·(asset / its forward)^b on each path, c(t) solved so the mean survival is the "
                     "credit curve's (Hull and White 2012); b = −log2 of the multiple typed"}


# ── The value a margin period earlier, exactly ───────────────────────────────────────────────────
#
# Collateral and initial margin read the set's value a margin period before each grid date. The waterfall's own
# routine (xva_engine.lagged_values) bridges between the grid VALUES as if they were Gaussian. A forward's value is
# a multiple of a lognormal level, and at a digital asset's vol the difference is not small: against a simulation
# that draws the level at both dates the margin we would call read 9 to 18 % low at 55 to 110 % vol
# (tests/test_fx_xva_lag.py). Here the level itself is drawn where it is exact, and every leg is valued on it.

def _lagged_driver(m: np.ndarray, sv: np.ndarray, dt: float, lag_y: float, rng: np.random.Generator,
                   noise_out: Optional[np.ndarray] = None, ck: Optional[np.ndarray] = None, levels: Optional[dict] = None) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """M at t_i − δ for every grid date t_i = (i+1)·dt, the time itself, and j: t_i − δ lies strictly inside
    (t_{j−1}, t_j), t_k = k·dt (j ≤ 0: before today). For a margin period that is not a whole number of steps
    (exact_lag sends the other case to the grid values themselves). Inside a step ln M is a Brownian motion with
    the step's vol, so given the two grid levels either side it is a bridge: mean on the straight line between
    them, variance σ_j²·w(1−w)·dt. Before today the level is today's (1). One standard normal per path and date
    is drawn from `rng`, as lagged_values draws them.
    With a variance clock `ck` (a digital asset's vol regimes) the bridge is the same one on the clock: the share
    of the step's variance that came before the date takes the place of the share of its time, per path, and the
    step's variance is the path's own. Nothing more is drawn."""
    n_paths, T = m.shape
    lnm = np.concatenate([np.zeros((n_paths, 1)), np.log(m)], axis=1)          # lnm[:, k] = ln M(k·dt)
    steps_back = lag_y / dt
    k_full = int(math.floor(steps_back + 1e-12))
    frac = steps_back - k_full
    out = np.ones_like(m)
    t_lag = np.maximum((np.arange(1, T + 1) - steps_back) * dt, 0.0)
    j_of = np.arange(1, T + 1) - k_full
    for i in range(T):
        j = int(j_of[i])
        z = rng.standard_normal(n_paths)
        if noise_out is not None:
            noise_out[:, i] = z
        if j <= 0:
            continue                                                           # before today: the level of today
        w = 1.0 - frac
        lo, hi = lnm[:, j - 1], lnm[:, j]
        inside = levels["steps"].get(j - 1) if levels else None
        if inside:
            # the step holds a level already drawn (an option's expiry): the level at t − δ is on the same path, a bridge
            # between the levels drawn either side of it, so every leg reads one path and a hedged package still nets
            if ck is None:
                om, var_j = np.full(n_paths, w), np.full(n_paths, float(sv[j - 1]) ** 2 * dt)
            else:
                from pricing.vol_regimes import share_before
                om, var_j = share_before(ck, j - 1, w), float(sv[j - 1]) ** 2 * dt * ck.u[:, j - 1]
            t_l = (j - 1 + w) * dt
            l_om, l_ln, r_om, r_ln = np.zeros(n_paths), lo, np.ones(n_paths), hi
            for t_p, om_p, ln_p in inside:
                if t_p <= t_l:
                    l_om, l_ln = om_p, ln_p
                else:
                    r_om, r_ln = om_p, ln_p
                    break
            span = np.maximum(r_om - l_om, 1e-12)
            rho = np.clip((om - l_om) / span, 0.0, 1.0)
            out[:, i] = np.exp(l_ln + rho * (r_ln - l_ln) + z * np.sqrt(var_j * span * rho * (1.0 - rho)))
        elif ck is None:
            out[:, i] = np.exp(lo + w * (hi - lo) + z * float(sv[j - 1]) * math.sqrt(w * (1.0 - w) * dt))
        else:
            from pricing.vol_regimes import share_before
            om = share_before(ck, j - 1, w)
            var_j = float(sv[j - 1]) ** 2 * dt * ck.u[:, j - 1]
            out[:, i] = np.exp(lo + om * (hi - lo) + z * np.sqrt(var_j * om * (1.0 - om)))
    return out, t_lag, j_of


def _forward_lag(inp: ForwardXvaInput, vi: np.ndarray, v0: float, steps: int, dt: float,
                 m_lag: np.ndarray, t_lag: np.ndarray, j_of: np.ndarray) -> np.ndarray:
    """A forward's value at each t_i − δ on the level there: side·N·(F₀·M − K)·DF_q(t, T). Before today it is
    today's value; once the grid date it settles on has passed it is the amount it settled at (vi at that date)."""
    sign = 1.0 if str(inp.direction).upper() == "BUY" else -1.0
    t = np.arange(1, steps + 1) * dt
    k_set = _settle_step(t, inp.t_years)
    out = np.empty_like(m_lag)
    for i in range(steps):
        j = int(j_of[i])
        if j <= 0:
            out[:, i] = v0
        elif j - 1 > k_set:                                                    # the step after its settlement date
            out[:, i] = vi[:, k_set]
        else:
            df = inp.df_quote_t / math.exp(-inp.quote_zero * min(float(t_lag[i]), inp.t_years))
            out[:, i] = sign * inp.base_notional * (inp.forward * m_lag[:, i] - inp.strike) * df
    return out


def _option_lag(inp: OptionXvaInput, vi: np.ndarray, v0: float, x: dict, steps: int, dt: float,
                m_lag: np.ndarray, t_lag: np.ndarray, j_of: np.ndarray) -> np.ndarray:
    """An option's value at each t_i − δ: the style's closed form on the spot there with the time left. After
    the expiry's grid date the payoff is fixed and only discounting is left; once settled, the amount it paid.

    In the expiry's own step the time left runs to the expiry, and the level there is the run's own, drawn given the
    level at the expiry (interior_levels, _lagged_driver), which the payoff is fixed on: since 0.64.0; until then
    the time left ran to the grid date after it.
    One approximation is left, the paths' own, stated in docs/xva.md. A barrier
    or a touch carries the knock state the grid dates BEFORE t_i − δ have seen, and is then valued by a closed form
    that monitors continuously: a path that is beyond the barrier at t_i − δ and has not knocked on the grid is
    valued as knocked there, though about a third of such paths are back inside at the next grid date and alive.
    Near the barrier that overstates the move over the margin period (the validator, 11 November 2026: 9 % of
    paths at the second month of a six-month up-barrier at 115 % of spot and 80 % vol; valued instead at the
    barrier the margin called moved 13 % at that date and 2 to 3 % later). It goes when the paths monitor between
    grid dates."""
    from pricing.fx_exotic import value_on_paths, value_on_paths_vols
    from pricing.fx_vol import path_vols
    n_paths = m_lag.shape[0]
    sigma = float(inp.vol)
    sign = 1.0 if str(inp.direction).upper() == "BUY" else -1.0
    r_q, r_b, i_exp = float(inp.quote_zero), float(x["r_b"]), int(x["i_exp"])
    t = np.arange(1, steps + 1) * dt
    k_set = _settle_step(t, inp.t_settle)
    spec = inp.spec
    scale = inp.base_notional if spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER") else 1.0
    barrier_like = spec.style in ("BARRIER", "DOUBLE_BARRIER", "TOUCH", "AMERICAN")      # a style whose paths carry a record
    touched = x["knocked"]                                                     # (paths, steps + 1): knocked_by's (an American's: exercised), the same record the values read
    out = np.empty_like(m_lag)
    for i in range(steps):
        j = int(j_of[i])                                                       # t_lag in (t_{j−1}, t_j]; grid date t_j is column j − 1
        if j <= 0:
            out[:, i] = v0
            continue
        if j - 1 > k_set:
            out[:, i] = vi[:, k_set]
            continue
        knocked = np.zeros(n_paths, dtype=bool)
        if barrier_like:
            knocked = touched[:, max(min(j - 2, i_exp) + 1, 0)]               # by the last grid date at or before t_{j−1}
        tl = float(t_lag[i])
        df = inp.df_quote_t / math.exp(-r_q * min(tl, inp.t_settle))
        tau = inp.t_expiry - tl
        if j - 1 > i_exp or tau <= AT_EXPIRY:                                  # at or after the expiry: the payoff is fixed, on the level at the expiry
            out[:, i] = sign * scale * _payoff_at_expiry(spec, x["f_exp"], touched[:, i_exp + 1] if barrier_like else knocked) * df
            continue
        # the level there is the run's own (_lagged_driver): in the expiry's step it is on the bridge to the level at the
        # expiry, which the payoff is fixed on
        s_lag = inp.forward * m_lag[:, i] * math.exp(-(r_q - r_b) * (inp.t_settle - tl))
        # the forward and the discounting to settlement, as the grid values read them
        r_l, rb_l = rates_to_settlement(r_q, r_b, inp.t_settle - tl, tau)
        if inp.pillars:
            f_exp = s_lag * math.exp((r_l - rb_l) * tau)
            sig = path_vols(inp.pillars, tl, tl + tau, f_exp, spec.strike if spec.style != "TOUCH" else None)
            out[:, i] = sign * scale * value_on_paths_vols(spec, s_lag, r_l, rb_l, sig, tau, knocked, 1.0)
        else:
            out[:, i] = sign * scale * value_on_paths(spec, s_lag, r_l, rb_l, sigma, tau, knocked, 1.0)
    return out


def exact_lag(legs: list, parts: list, steps: int, dt: float, m: np.ndarray, sv: np.ndarray, whole: np.ndarray, v0: float,
              ck: Optional[np.ndarray] = None, levels: Optional[dict] = None):
    """The set's value a margin period before every grid date, for run_waterfall(lag_values=): the driver drawn
    at that time (_lagged_driver), every leg valued on it (_forward_lag, _option_lag), and the legs added. `parts`
    is, per leg, (its value paths, its value today, what its engine returned beside them). A leg that has settled
    stands at the amount it paid, as the waterfall's `settled` has it. `whole` is the set's value on the grid with
    what has settled still in it, and `v0` its value today: a margin period of a whole number of steps is read
    off those, with nothing drawn."""
    from pricing.xva_engine import lagged_values

    def lag(lag_y: float, rng: np.random.Generator, noise_out: Optional[np.ndarray] = None) -> np.ndarray:
        back = lag_y / dt
        if lag_y <= 0 or back - math.floor(back + 1e-12) < 1e-12:
            # the date itself, a whole number of steps back: what had been touched by it is the grid's own record
            at_grid = np.arange(1, steps + 1) - int(round(back)) + 1
            return lagged_values(whole, v0, dt, lag_y, rng, noise_out=noise_out) - sum(_paid_at_hit_since(leg, x, steps, at_grid) for leg, (_v, _v0, x) in zip(legs, parts) if _is_option(leg))
        m_lag, t_lag, j_of = _lagged_driver(m, sv, dt, lag_y, rng, noise_out, ck, levels)
        total = np.zeros_like(m)
        for leg, (vi, v0i, x) in zip(legs, parts):
            total = total + (_option_lag(leg, vi, v0i, x, steps, dt, m_lag, t_lag, j_of) - _paid_at_hit_since(leg, x, steps, j_of) if _is_option(leg)
                             else _forward_lag(leg, vi, v0i, steps, dt, m_lag, t_lag, j_of))
        return total
    return lag


def _paid_at_hit_since(inp: OptionXvaInput, x: dict, steps: int, j_of: np.ndarray):
    """What a one-touch that pays at the hit has paid over the margin period to each grid date: its payout on the paths
    touched in it, nothing for any other option. The payout leaves the set when the level is touched, and a payment is
    not a fall in value: the value a margin period back is read with it taken off, as a swap's is with a coupon paid
    since (ccr.exposure.paid_by). Until 0.69.0 it was read as a fall, so the buyer's initial margin was the whole
    option (878,000 on a payout of a million, where the value itself falls by far less) and a touched path stood
    over-margined for the period.

    An American that is exercised pays in the same way: the exercise value, on the date the holder takes it."""
    spec = inp.spec
    if spec.style == "AMERICAN":
        amount = (1.0 if str(inp.direction).upper() == "BUY" else -1.0) * inp.base_notional * x["hit_amount"][:, None]
        seen = x["knocked"]
        now = seen[:, np.minimum(np.arange(steps), int(x["i_exp"])) + 1]
        return np.where(now & ~seen[:, np.maximum(np.minimum(j_of - 2, int(x["i_exp"])) + 1, 0)], amount, 0.0)
    if spec.style != "TOUCH" or spec.touch_type not in ("ONE_TOUCH", "DOUBLE_ONE_TOUCH") or not spec.pay_at_hit:
        return 0.0                                  # a no-touch that is touched pays nothing: that is a fall in value
    seen, i_exp = x["knocked"], int(x["i_exp"])
    now = seen[:, np.minimum(np.arange(steps), i_exp) + 1]
    then = seen[:, np.maximum(np.minimum(j_of - 2, i_exp) + 1, 0)]
    return np.where(now & ~then, (1.0 if str(inp.direction).upper() == "BUY" else -1.0) * float(spec.payout), 0.0)


def simulate_paths(inp: ForwardXvaInput, n_paths: int = 2000, seed: int = 42, noise_out: Optional[dict] = None) -> tuple[np.ndarray, list[float], float]:
    """MtM paths from our side on the run's grid (exposure_grid), P(0, k·dt) on the quote curve, and V0.
    noise_out, when given, receives the standard normals drawn (z, n_paths × steps) and the forward paths (f_t),
    so the Excel replication can rebuild every path from the engine's own draws."""
    steps, dt = _grid_of(inp, inp.t_years)
    sigma = _forward_sigma(inp)
    z, _, sv, m, ck = _driver(n_paths, steps, dt, seed, sigma, inp.pillars, _regimes(inp))
    paths, v0, x = _forward_values(inp, steps, dt, m)
    if noise_out is not None:
        noise_out.update(z=z, f_t=x["f_t"], df_t_T=x["df_t_T"], sigma=sigma, steps=steps, dt=dt, step_vols=sv, clock=ck,
                         lag=exact_lag([inp], [(paths, v0, x)], steps, dt, m, sv, paths, v0, ck))
    return paths, x["p0"], v0


def forward_xva(inp: ForwardXvaInput, csa: CSA, *, n_paths: int = 2000, cp_cds_bp: float = 85.0,
                own_cds_bp: float = 42.0, ftp_bp: float = 55.0, lgd: float = 0.40,
                own_lgd: float = 0.40, hurdle_rate: float = 0.12, capital_model: str = "sa_ccr",
                counterparty_rw: float = 1.0, wwr_multiplier: float = 1.0, cp_cds_curve=None, own_cds_curve=None,
                ftp_curve=None, seed: int = 42, noise_out: Optional[dict] = None, waterfall_rng=None,
                im_amount: Optional[float] = None, cp_hazard_if_halves: float = 1.0, own_hazard_if_halves: float = 1.0,
                crypto_group: Optional[str] = None, fees: Optional[list] = None) -> tuple[WaterfallResult, dict]:
    noise_out = noise_out if noise_out is not None else {}
    paths, p0, v0 = simulate_paths(inp, n_paths=n_paths, seed=seed, noise_out=noise_out)
    wwr = wwr_of(np.log(noise_out["f_t"] / inp.forward), cp_hazard_if_halves, own_hazard_if_halves)
    steps, dt = _grid_of(inp, inp.t_years)
    paths, v0, noise_out["lag"], fee_meta = with_fees(paths, v0, noise_out["lag"], fees, steps, dt, inp.quote_zero)
    cap = capital_inputs([inp], csa, steps, dt, capital_model, crypto_group)
    params = WaterfallParams(
        notional=abs(inp.base_notional * inp.forward), maturity_y=inp.t_years, dt=dt, theta=max(inp.quote_zero, 1e-6),
        lgd=lgd, own_lgd=own_lgd, cp_cds_bp=cp_cds_bp, own_cds_bp=own_cds_bp, cp_cds_curve=cp_cds_curve,
        own_cds_curve=own_cds_curve, ftp_bp=ftp_bp, ftp_curve=ftp_curve, hurdle_rate=hurdle_rate,
        capital_model=capital_model, counterparty_rw=counterparty_rw, wwr_multiplier=wwr_multiplier,
        im_amount=im_amount,
    )
    wf = run_waterfall(paths, v0, p0, params, csa, wrong_way=wwr, lag_values=noise_out["lag"], average_exposure=True, **cap["kwargs"],
                       **({"rng": waterfall_rng} if waterfall_rng is not None else {}))
    nz = {}
    if inp.pillars:
        _, _, _ = simulate_paths(inp, n_paths=2, seed=seed, noise_out=nz)      # the step vols, for the record
    meta = {"vol_pct": inp.vol_pct if inp.vol_pct is not None else default_vol_pct(inp.pair),
            "vol_source": (inp.vol_source or "desk input") if inp.vol_pct is not None else "demo default (no surface for this pair)",
            "vol_mode": "ATM term structure of the surface (step vols)" if inp.pillars else "flat",
            "step_vols_pct": [round(float(v) * 100, 3) for v in nz["step_vols"]] if inp.pillars else None,
            "im_basis": wf.im_basis, "capital_basis": cap["basis"], "crypto_group": cap["group"],
            "steps": steps, "dt": dt, "n_paths": n_paths, "v0": v0, "model": "lognormal forward at the surface's ATM vol to settlement, same waterfall as rates"
                                                                           + ("; on the clock of the asset's vol regimes" if _regimes(inp) else ""),
            "vol_regimes": regimes_meta(inp, inp.vol_pct if inp.vol_pct is not None else default_vol_pct(inp.pair)),
            "fees": fee_meta,
            "p0_grid": [float(x) for x in p0], "_paths": paths,       # the MtM paths, for the ticket's chart (not serialised as such)
            "wwr": wwr_meta(wf, cp_hazard_if_halves, own_hazard_if_halves)}
    return wf, meta


# ── Options: the style's value along the same simulated paths ─────────────────────────────────────

@dataclass
class OptionXvaInput:
    """An FX or digital-asset option, any style. The spot is simulated lognormal at the option's vol; on each
    path the option is valued with the style's closed form (the credit engine's model, ccr/options.value_fx_option):
    before expiry the holder's value with the time left, barriers and touches carrying which paths have already
    knocked (monitored at the grid points: discrete where the pricer is continuous), an American with its right to
    exercise, taken when the path reaches the holder's critical spot, on a grid date or between two: the exercise value is
    then paid and the option is gone; at and after expiry the payoff fixed at the expiry
    grid point and discounted to settlement. Bought: exposure one-sided and positive; sold: negative."""
    pair: str
    base_notional: float
    spot: float
    forward: float              # to settlement, quote per base
    t_expiry: float
    t_settle: float
    df_quote_t: float           # DF_q(0, T_settle)
    quote_zero: float           # continuous zero to settlement on the quote curve
    vol: float                  # decimal
    spec: object                # pricing.fx_exotic.ExoticSpec
    direction: str = "BUY"      # of the option
    spot01: Optional[float] = None
    vol_source: Optional[str] = None
    pillars: Optional[list] = None   # the pair's surface: term structure for the paths, the smile at each path's moneyness
    regimes: bool = True             # a digital asset's vol regimes (pricing/vol_regimes)   ; False: one vol, for comparison
    grid_per_year: Optional[int] = None   # steps a year for the run; None = exposure_grid's rule (weekly to a year, monthly beyond)
    watch_between: bool = True       # a barrier is watched between the grid dates as well as on them (knocked_by); False: on the dates alone


# A date within this of the expiry (years: about an hour) is read as the expiry's: the payoff, not a closed form.
# The closed forms lose their arithmetic there: a one-touch far from its level read tens of thousands, of either sign,
# at five minutes left whatever its rates, and with the rates scaled to settlement over a few seconds a corridor read a
# quarter low and an up-and-out nothing (the model validator, 23 November 2026). The tolerance was 1e-9 until 0.63.0.
AT_EXPIRY = 1e-4


def rates_to_settlement(r_q: float, r_b: float, to_settle: float, tau: float) -> tuple[float, float]:
    """The ticket's reading of an option, carried along a path. The pricer takes the forward and the discount factor
    to the SETTLEMENT date and implies the rate and the carry from them over the time to the EXPIRY
    (pricing/fx_exotic.price_exotic, pricing/fx_option.price_fx_option; the credit engine does the same,
    ccr/options.value_fx_option). At a date with `tau` left to the expiry and `to_settle` to the settlement that is
    (r, r_base) with e^(−r·τ) = DF_q(t, T_s) and S_t·e^((r − r_base)·τ) = F_t, the forward to settlement: the flat
    rates scaled by to_settle/τ. Until 0.63.0 the paths read both at the expiry: a value today a few days' carry and
    discounting off the ticket's price (0.04 to 0.09 % of the premium on an eighteen-month EURUSD call and 0.09 to
    0.18 % on a three-month one, by the two or four days between its expiry and its settlement).

    What the scaling does to a style that reads the path between the two dates: a barrier sees the carry of the days
    to settlement inside the option's life (a drift of k times the carry, the same total), and a payment at a hit is
    discounted at k times the rate; both are the pricer's own reading. It is never asked for less than AT_EXPIRY of
    time left: a date that close to the expiry is read as the expiry's (the payoff)."""
    k = max(to_settle, tau) / tau
    return r_q * k, r_b * k


EXPIRY_TAG = 0x65787079


def interior_levels(times, steps: int, dt: float, m: np.ndarray, sv, sigma: float, ck, seed: int) -> dict:
    """The driver's level at dates that lie inside grid steps (the expiries of a run's options), drawn once for the
    run, on the one path every leg and every lagged value reads.

    An option expires inside the grid step that ends on the first grid date at or after its expiry (for a single
    option the last step: the settlement date is some days later). Until 0.64.0 its payoff was fixed on the level at
    that grid date, which has diffused for those days as well: the expected value at that date stood above the
    option's price by about sqrt(T_s/T_e) − 1 (2 % at three months with four days between, 13 to 25 % at one week).
    The level at the expiry is drawn where it is exact: ln M is a Brownian motion inside the step, so given the two
    grid levels either side it is a bridge, mean on the straight line between them, variance v·ω(1−ω), with v the
    step's variance and ω the share of it before the date (its share of the step's time; on a digital asset's clock
    the share of the step's own variance, pricing/vol_regimes.share_before). Several dates in one step are drawn in
    order of time, each a bridge between the one before it and the step's end. One standard normal per path and
    date, from a generator of its own (the seed and a tag), so no other draw of the run moves. A date on a grid date
    (within AT_EXPIRY) is that date's level and is not here.

    {"at": {date: {"m", "om", "xi", "step"}}, "steps": {step: [(date, om, ln m), ...] in order of time}}; `om` is
    the share of the step's variance before the date, per path."""
    n = m.shape[0]
    rng = np.random.default_rng([int(seed), EXPIRY_TAG])
    out = {"at": {}, "steps": {}}
    exact = {}
    for x in times:
        exact.setdefault(round(float(x), 10), float(x))             # the key is rounded; the arithmetic is on the date itself
    for key in sorted(exact):
        t_e = exact[key]
        j = next((k for k in range(steps) if (k + 1) * dt >= t_e - AT_EXPIRY), steps - 1)
        w = (t_e - j * dt) / dt
        if w >= 1.0 - AT_EXPIRY / dt or w <= 0.0:
            continue
        s_j = float(sigma if sv is None else np.asarray(sv, dtype=float)[j])
        v = np.full(n, s_j * s_j * dt) * (ck.u[:, j] if ck is not None else 1.0)
        if ck is not None:
            from pricing.vol_regimes import share_before
            om = share_before(ck, j, w)
        else:
            om = np.full(n, w)
        hi = np.log(m[:, j])
        before = out["steps"].setdefault(j, [])
        om_p, ln_p = (before[-1][1], before[-1][2]) if before else (np.zeros(n), np.log(m[:, j - 1]) if j > 0 else np.zeros(n))
        rho = (om - om_p) / np.maximum(1.0 - om_p, 1e-12)
        xi = rng.standard_normal(n)
        ln_m = ln_p + rho * (hi - ln_p) + xi * np.sqrt(v * (1.0 - om_p) * rho * (1.0 - rho))
        before.append((t_e, om, ln_m))
        out["at"][key] = {"m": np.exp(ln_m), "om": om, "xi": xi, "step": j}
    return out


def _payoff_at_expiry(spec, S_T: np.ndarray, knocked: np.ndarray) -> np.ndarray:
    from pricing.fx_exotic import ExoticSpec, _expired
    if spec.style in ("EUROPEAN", "AMERICAN", "DIGITAL"):
        v = np.array([_expired(spec, float(x), 1.0) for x in S_T])
        return np.where(knocked, 0.0, v) if spec.style == "AMERICAN" else v       # exercised before its expiry, it has paid
    if spec.style in ("BARRIER", "DOUBLE_BARRIER"):
        van = np.array([_expired(ExoticSpec("EUROPEAN", spec.option_type, strike=spec.strike), float(x), 1.0) for x in S_T])
        alive_pays = str(spec.barrier_type or "").endswith("OUT")
        return np.where(knocked != alive_pays, van, spec.rebate if spec.style == "BARRIER" else 0.0)
    hit_pays = spec.touch_type in ("ONE_TOUCH", "DOUBLE_ONE_TOUCH")          # TOUCH
    v = np.where(knocked == hit_pays, spec.payout, 0.0)
    return np.where(knocked, 0.0, v) if spec.pay_at_hit else v


def knocked_by(spec, spot0: float, s_t: np.ndarray, var, i_exp: int, seed: int, between: bool = True) -> np.ndarray:
    """(paths, steps + 1) booleans: column j says whether the barrier has been touched by grid point j (0 is today).

    The pricer watches a barrier continuously; a grid watches it on its dates. Between two dates on which the level
    stood inside, it may have gone out and come back: given both ends a and b and the variance v the step
    accumulated, a lognormal level crossed B with probability exp(−2 ln(a/B) ln(b/B) / v) (the Brownian bridge's
    crossing probability, which no constant drift inside the step changes; with vol regimes v is the step's own on
    each path, and the probability depends on the step's variance alone because the regimes' clock is drawn
    independently of the level: it would not if the vol moved with the level). One uniform per path and step, from a generator of its own, decides it. A corridor adds
    the two sides' probabilities, capped at one: the chance of touching both inside one step is left out. Watching
    stops at the expiry's grid date. `between` False is the grid alone, as it was until 0.30.0."""
    n, steps = s_t.shape
    if spec.style == "BARRIER":
        lo, up = (None, spec.barrier) if str(spec.barrier_type).startswith("UP") else (spec.barrier, None)
    elif spec.style == "DOUBLE_BARRIER" or (spec.style == "TOUCH" and str(spec.touch_type or "").startswith("DOUBLE")):
        lo, up = spec.lower, spec.upper
    elif spec.style == "TOUCH":
        lo, up = (None, spec.barrier) if spec.barrier > spot0 else (spec.barrier, None)
    else:
        return np.zeros((n, steps + 1), dtype=bool)
    last = min(int(i_exp), steps - 1)
    pts = np.concatenate([np.full((n, 1), float(spot0)), s_t[:, :last + 1]], axis=1)
    at = np.zeros(pts.shape, dtype=bool)
    if up is not None:
        at |= pts >= up
    if lo is not None:
        at |= pts <= lo
    hit = at[:, 1:].copy()
    if between:
        a, b = pts[:, :-1], pts[:, 1:]
        v = np.maximum(np.broadcast_to(np.asarray(var, dtype=float), (n, steps))[:, :last + 1], 1e-18)
        p = np.zeros(a.shape)
        for level in (lo, up):
            if level is not None:
                p += np.exp(np.minimum(-2.0 * np.log(a / level) * np.log(b / level) / v, 0.0))
        u = np.random.default_rng([int(seed), 0x6B6E6F63]).random(a.shape)
        hit |= (u < np.minimum(p, 1.0)) & ~at[:, :-1] & ~at[:, 1:]
    out = np.zeros((n, steps + 1), dtype=bool)
    out[:, :last + 2] = np.logical_or.accumulate(np.column_stack([at[:, 0], hit]), axis=1)
    out[:, last + 2:] = out[:, [last + 1]]
    return out


def _option_values(inp: OptionXvaInput, steps: int, dt: float, m: np.ndarray, sv=None, ck=None, seed: int = 42, levels: Optional[dict] = None) -> tuple[np.ndarray, float, dict]:
    """An option's value from our side on a grid of `steps` × dt driven by M, and V0. On a grid longer than the
    option (a package, simulate_package_paths) it stays to the first grid date at or after its settlement, where it
    is its payoff, and is nothing after: an expiry or a settlement between two grid dates is read at the later one."""
    from pricing.fx_exotic import critical_on_paths, exercise_in_step, value, value_on_paths, value_on_paths_vols
    from pricing.fx_vol import path_vols
    n_paths = m.shape[0]
    sigma = float(inp.vol)
    sign = 1.0 if str(inp.direction).upper() == "BUY" else -1.0
    r_q = float(inp.quote_zero)
    r_b = r_q - math.log(max(inp.forward, 1e-12) / max(inp.spot, 1e-12)) / max(inp.t_settle, 1e-9)   # the carry the forward implies
    t = np.arange(1, steps + 1) * dt
    f_t = inp.forward * m                                                      # the forward to settlement, driftless
    s_t = f_t * np.exp(-(r_q - r_b) * (inp.t_settle - t))                      # the spot it implies with deterministic rates
    p0 = [math.exp(-r_q * k * dt) for k in range(steps + 2)]
    df_t_T = np.array([inp.df_quote_t / p0[k] for k in range(1, steps + 1)])
    spec = inp.spec
    scale = inp.base_notional if spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER") else 1.0
    barrier_like = spec.style in ("BARRIER", "DOUBLE_BARRIER", "TOUCH")
    i_exp = next((k for k in range(steps) if t[k] >= inp.t_expiry - AT_EXPIRY), steps - 1)
    k_set = _settle_step(t, inp.t_settle)
    V = np.zeros((n_paths, steps))
    # which paths have touched the barrier by each grid point, watched between the dates as well (knocked_by)
    var = (np.full(steps, sigma) if sv is None else np.asarray(sv, dtype=float)) ** 2 * dt
    var = var[None, :] * ck.u if ck is not None else var
    # the level at the expiry, inside its step: the payoff is fixed on the forward to settlement there, and a barrier is
    # watched to the expiry and no further (the spot there, the part of the step's variance before it)
    if levels is None:                                                          # an option on its own: its expiry is the run's one interior date
        levels = interior_levels([inp.t_expiry], steps, dt, m, sv, sigma, ck, seed)
    lv = levels["at"].get(round(float(inp.t_expiry), 10))
    m_e, om_e, xi_e = (lv["m"], lv["om"], lv["xi"]) if lv is not None else (m[:, i_exp].copy(), 1.0, None)
    f_e = inp.forward * m_e
    if barrier_like:
        s_watch = s_t.copy()
        s_watch[:, i_exp] = f_e * math.exp(-(r_q - r_b) * (inp.t_settle - min(inp.t_expiry, float(t[i_exp]))))
        var_watch = np.array(np.broadcast_to(var, (n_paths, steps)), dtype=float)
        var_watch[:, i_exp] = var_watch[:, i_exp] * om_e
        seen = knocked_by(spec, inp.spot, s_watch, var_watch, i_exp, seed, getattr(inp, "watch_between", True))
    else:
        seen = np.zeros((n_paths, steps + 1), dtype=bool)
    american, hit_amount = spec.style == "AMERICAN", np.zeros(n_paths)          # an American's record is filled date by date below
    for k in range(k_set + 1):                                                  # nothing after it has settled
        knocked = seen[:, min(k, i_exp) + 1]
        if t[k] < inp.t_expiry - AT_EXPIRY:
            tau = inp.t_expiry - t[k]
            r_k, rb_k = rates_to_settlement(r_q, r_b, inp.t_settle - float(t[k]), tau)     # the forward and the discounting to settlement
            if inp.pillars:
                # the forward vol for the remaining life, the smile at each path's moneyness (sticky-delta): the forward to settlement against the strike
                f_exp = s_t[:, k] * math.exp((r_k - rb_k) * tau)
                sig_k = path_vols(inp.pillars, float(t[k]), inp.t_expiry, f_exp, spec.strike if spec.style != "TOUCH" else None)
            else:
                sig_k = sigma
            if american:
                # exercised by this date, or between the last one and it (exercise_in_step), from a generator of its own
                crit = critical_on_paths(spec, s_t[:, k], r_k, rb_k, sig_k, tau)
                if k == 0:
                    s_b = np.full(n_paths, float(inp.spot))
                    c_b = critical_on_paths(spec, s_b, *rates_to_settlement(r_q, r_b, inp.t_settle, inp.t_expiry), sigma, inp.t_expiry)
                    u_ex = np.random.default_rng([int(seed), 0x616D6572])
                done, paid = exercise_in_step(spec, s_b, c_b, s_t[:, k], crit, var[:, k] if var.ndim == 2 else var[k], u_ex.random(n_paths))
                now = ~knocked & done
                hit_amount[now] = paid[now]
                s_b, c_b = s_t[:, k], crit
                seen[now, k + 1:] = True
                knocked = seen[:, k + 1]
            if inp.pillars:
                V[:, k] = sign * scale * value_on_paths_vols(spec, s_t[:, k], r_k, rb_k, sig_k, tau, knocked, 1.0)
            else:
                V[:, k] = sign * scale * value_on_paths(spec, s_t[:, k], r_k, rb_k, sigma, tau, knocked, 1.0)
        else:
            V[:, k] = sign * scale * _payoff_at_expiry(spec, f_e, knocked) * (df_t_T[k] if t[k] <= inp.t_settle + 1e-9 else 1.0)
    r_0, rb_0 = rates_to_settlement(r_q, r_b, inp.t_settle, max(inp.t_expiry, 1e-9))
    v0 = sign * scale * float(value(spec, inp.spot, r_0, rb_0, sigma, inp.t_expiry, 1.0))       # the ticket's price: forward and discounting to settlement
    return V, v0, {"f_t": f_t, "s_t": s_t, "df_t_T": df_t_T, "p0": p0, "r_b": r_b, "i_exp": i_exp, "knocked": seen,
                   "f_exp": f_e, "om_exp": om_e, "xi_exp": xi_e, "hit_amount": hit_amount}


def simulate_option_paths(inp: OptionXvaInput, n_paths: int = 2000, seed: int = 42, noise_out: Optional[dict] = None) -> tuple[np.ndarray, list[float], float]:
    """Option value paths from our side on the run's grid (exposure_grid) to settlement, P(0, k·dt) on the quote curve, V0."""
    steps, dt = _grid_of(inp, inp.t_settle)
    sigma = float(inp.vol)
    z, _, sv, m, ck = _driver(n_paths, steps, dt, seed, sigma, inp.pillars, _regimes(inp))
    levels = interior_levels([inp.t_expiry], steps, dt, m, sv, sigma, ck, seed)
    V, v0, x = _option_values(inp, steps, dt, m, sv, ck, seed, levels)
    if noise_out is not None:
        noise_out.update(z=z, f_t=x["f_t"], s_t=x["s_t"], df_t_T=x["df_t_T"], sigma=sigma, steps=steps, dt=dt, r_b=x["r_b"], i_exp=x["i_exp"], step_vols=sv, clock=ck,
                         f_exp=x["f_exp"], om_exp=x["om_exp"], xi_exp=x["xi_exp"],
                         lag=exact_lag([inp], [(V, v0, x)], steps, dt, m, sv, V, v0, ck, levels))
    return V, x["p0"], v0


def option_xva(inp: OptionXvaInput, csa: CSA, *, n_paths: int = 2000, cp_cds_bp: float = 85.0, own_cds_bp: float = 42.0,
               ftp_bp: float = 55.0, lgd: float = 0.40, own_lgd: float = 0.40, hurdle_rate: float = 0.12,
               capital_model: str = "sa_ccr", counterparty_rw: float = 1.0, wwr_multiplier: float = 1.0, cp_cds_curve=None,
               own_cds_curve=None, ftp_curve=None, seed: int = 42, noise_out: Optional[dict] = None, waterfall_rng=None,
               im_amount: Optional[float] = None, cp_hazard_if_halves: float = 1.0, own_hazard_if_halves: float = 1.0,
               crypto_group: Optional[str] = None, fees: Optional[list] = None) -> tuple[WaterfallResult, dict]:
    noise_out = noise_out if noise_out is not None else {}
    paths, p0, v0 = simulate_option_paths(inp, n_paths=n_paths, seed=seed, noise_out=noise_out)
    wwr = wwr_of(np.log(noise_out["f_t"] / inp.forward), cp_hazard_if_halves, own_hazard_if_halves)
    steps, dt = _grid_of(inp, inp.t_settle)
    paths, v0, noise_out["lag"], fee_meta = with_fees(paths, v0, noise_out["lag"], fees, steps, dt, inp.quote_zero)
    cap = capital_inputs([inp], csa, steps, dt, capital_model, crypto_group)
    spec = inp.spec
    notional = abs(inp.base_notional * inp.forward) if spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER") else abs(float(spec.payout or 0.0))
    params = WaterfallParams(
        notional=max(notional, 1.0), maturity_y=inp.t_settle, dt=dt, theta=max(inp.quote_zero, 1e-6),
        lgd=lgd, own_lgd=own_lgd, cp_cds_bp=cp_cds_bp, own_cds_bp=own_cds_bp, cp_cds_curve=cp_cds_curve,
        own_cds_curve=own_cds_curve, ftp_bp=ftp_bp, ftp_curve=ftp_curve, hurdle_rate=hurdle_rate,
        capital_model=capital_model, counterparty_rw=counterparty_rw, wwr_multiplier=wwr_multiplier,
        im_amount=im_amount,
    )
    wf = run_waterfall(paths, v0, p0, params, csa, wrong_way=wwr, lag_values=noise_out["lag"], average_exposure=True, **cap["kwargs"],
                       **({"rng": waterfall_rng} if waterfall_rng is not None else {}))
    meta = {"vol_pct": inp.vol * 100.0, "vol_source": inp.vol_source or "the pair's surface at the option's expiry and strike",
            "vol_mode": "ATM term structure for the paths, the smile at each path's moneyness (sticky-delta)" if inp.pillars else "flat (today's vol at the strike, held along the path)",
            "im_basis": wf.im_basis, "capital_basis": cap["basis"], "crypto_group": cap["group"],
            "steps": steps, "dt": dt, "n_paths": n_paths, "v0": v0, "style": spec.style, "p0_grid": [float(x) for x in p0],
            "model": f"lognormal spot{' with the surface' + chr(39) + 's term structure' if inp.pillars else ' at the option' + chr(39) + 's vol'}; {spec.style.replace('_', ' ').lower()} valued on each path with the style's closed form "
                     f"(the credit engine's model); payoff fixed at expiry, discounted to settlement"
                     + ("; barriers monitored at the grid points" if spec.style in ("BARRIER", "DOUBLE_BARRIER", "TOUCH") else "")
                     + ("; the spot on the clock of the asset's vol regimes, the option still marked at the surface's vol" if _regimes(inp) else "")
                     + ("; an American is exercised when the path reaches its holder's critical spot" if spec.style == "AMERICAN" else ""),
            "vol_regimes": regimes_meta(inp, inp.vol * 100.0), "fees": fee_meta,
            "_paths": paths, "wwr": wwr_meta(wf, cp_hazard_if_halves, own_hazard_if_halves)}
    return wf, meta


# ── A package: several legs on one pair, one set of paths ────────────────────────────────────────

class _ColumnOnly:
    """One column of a leg's value paths, read as vi[:, k]: the lag reads nothing else of them, and a package of
    many long legs should not keep a matrix per leg."""
    def __init__(self, column: np.ndarray, k: int):
        self.column, self.k = column, k

    def __getitem__(self, key):
        rows, k = key
        if k != self.k:
            raise IndexError(f"only column {self.k} of this leg's paths was kept")
        return self.column[rows]


def _is_option(leg) -> bool:
    return isinstance(leg, OptionXvaInput)


def _horizon(leg) -> float:
    return float(leg.t_settle if _is_option(leg) else leg.t_years)


def _leg_notional(leg) -> float:
    """The notional the leg's own run hands the waterfall (forward_xva, option_xva)."""
    if not _is_option(leg):
        return abs(leg.base_notional * leg.forward)
    if leg.spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER"):
        return max(abs(leg.base_notional * leg.forward), 1.0)
    return max(abs(float(leg.spec.payout or 0.0)), 1.0)


def simulate_package_paths(legs: list, n_paths: int = 2000, seed: int = 42, noise_out: Optional[dict] = None,
                           keep_leg_paths: bool = False) -> tuple[np.ndarray, list[float], float, list[dict]]:
    """The package's value paths from our side: every leg valued by its own engine (a forward's MtM, an option's
    style in closed form) on ONE grid, to the longest settlement (exposure_grid), and ONE driver M, so the legs net
    path by path. Each leg's forward is F_i(0)·M_t: one factor, carry deterministic, so every forward of the pair
    is a martingale and each leg starts at its own price. The driver's vol is the surface's ATM term structure
    when a leg carries the surface, else the longest leg's own vol held flat; an option is valued at its own vol
    either way. A leg stays to the first grid date at or after its settlement (its settled amount there) and is
    nothing after, so a settlement between two grid dates is carried up to a step longer, never dropped.
    A package of one leg is that leg's own run, draw for draw.
    Returns the paths, P(0, k·dt) on the longest leg's quote zero, V0 and a row per leg (v0, horizon, the peak of
    its own expected positive exposure; its paths too when keep_leg_paths, which a caller with many long legs
    should not ask for: one matrix per leg)."""
    if not legs:
        raise ValueError("a package needs at least one leg")
    if len({str(l.pair).upper() for l in legs}) != 1:
        raise ValueError("every leg of a package is on the same pair")
    longest = max(legs, key=_horizon)
    steps, dt = _grid_of(longest, _horizon(longest))
    pillars = next((l.pillars for l in legs if l.pillars), None)
    sigma = float(longest.vol) if _is_option(longest) else _forward_sigma(longest)
    z, t, sv, m, ck = _driver(n_paths, steps, dt, seed, sigma, pillars, None if any(not getattr(l, "regimes", True) for l in legs) else _regimes(longest))
    p0 = [math.exp(-float(longest.quote_zero) * k * dt) for k in range(steps + 2)]
    V = np.zeros((n_paths, steps))
    settled = np.zeros((n_paths, steps))          # the cash that has settled out of the set by each date, per path
    v0, rows, parts = 0.0, [], []
    # the level at every option leg's expiry, drawn once: the legs and the lagged level read one path
    levels = interior_levels([l.t_expiry for l in legs if _is_option(l)], steps, dt, m, sv, sigma, ck, seed)
    for leg in legs:
        # every option leg reads the same uniforms for a touch between dates, so two legs on one barrier agree on
        # which paths touched it (a knock-in and a knock-out of the same terms still add up to the plain option)
        Vi, v0i, xi = _option_values(leg, steps, dt, m, sv, ck, seed, levels) if _is_option(leg) else _forward_values(leg, steps, dt, m)
        k_last = _settle_step(t, _horizon(leg))
        # what the lag needs of this leg: its value on its settlement's grid date (one column, not the matrix) and, for
        # an option, its spots on the grid (a matrix per option leg, held until the run's noise_out is dropped)
        parts.append((Vi if keep_leg_paths else _ColumnOnly(Vi[:, k_last].copy(), k_last), v0i,
                      {k: xi[k] for k in ("r_b", "s_t", "i_exp", "knocked", "f_exp", "hit_amount") if k in xi}))
        V = V + Vi
        v0 += v0i
        k_set = _settle_step(t, _horizon(leg))
        if k_set < steps - 1:
            settled[:, k_set + 1:] += Vi[:, k_set][:, None]      # its value at its last date is what it paid
        rows.append({"v0": float(v0i), "horizon": _horizon(leg), "option": _is_option(leg),
                     "ee_gross_peak": float(np.max(np.mean(np.maximum(Vi, 0.0), axis=0))), **({"paths": Vi} if keep_leg_paths else {})})
    if noise_out is not None:
        noise_out.update(z=z, m=m, sigma=sigma, steps=steps, dt=dt, step_vols=sv, clock=ck, settled=settled if settled.any() else None,
                         lag=exact_lag(legs, parts, steps, dt, m, sv, V + settled, v0, ck, levels))
    return V, p0, v0, rows


def package_addons(legs: list, csa: CSA, steps: int, dt: float) -> tuple[list[float], Optional[list[float]], list[float]]:
    """The capital add-on along the grid: the sum of each leg's own single-factor add-on while it is alive
    (SF × N_i × supervisory duration × maturity factor of its remaining life: what run_waterfall computes for a
    leg on its own), the same unmargined for the CRE52.2 cap, and the same for the CEM branch (SF × N_i × maturity
    factor). No offset between legs in the add-on: the replacement cost nets on the paths, the add-on does not."""
    from pricing.xva_engine import SF_IR
    grid, unm, cem = [], [], []
    for i in range(steps):
        t = (i + 0.5) * dt                  # the middle of the step, as run_waterfall reads a trade's remaining life
        a = u = c = 0.0
        for leg in legs:
            m_t = max(_horizon(leg) - t, 0.0)
            if m_t <= 0:
                continue
            sd = (1.0 - math.exp(-0.05 * m_t)) / 0.05
            n = _leg_notional(leg)
            mf = csa.sa_ccr_maturity_factor(m_t)
            a += SF_IR * n * sd * mf
            u += SF_IR * n * sd * math.sqrt(min(max(m_t, 10.0 / 250.0), 1.0))
            c += SF_IR * n * mf
        grid.append(a)
        unm.append(u)
        cem.append(c)
    return grid, (unm if csa.sa_ccr_margined else None), cem


def saccr_rows(legs: list) -> list:
    """The legs as SA-CCR trades of their asset class (pricing/sa_ccr.py): foreign exchange (CRE52.35: the foreign
    leg in the domestic currency, at spot) or the cryptoasset class of SCO60.98 (the notional in fiat), one
    hedging set per pair; a forward at δ = ±1, an option at the supervisory delta of its strike with the class's
    supervisory volatility (CRE52.40; a barrier or a digital at its vanilla delta), an option with no strike (a
    touch) at ±1. A style whose size is a payout, not a notional, enters at its payout: the rules name no
    notional for it, and this is the engine's reading."""
    from pricing.sa_ccr import SUPERVISORY, SaccrTrade, supervisory_delta
    rows = []
    for n, leg in enumerate(legs, start=1):
        ac = "CRYPTO" if is_crypto(leg.pair) else "FX"
        bought = str(leg.direction).upper() == "BUY"
        if not _is_option(leg):
            N = abs(leg.base_notional) * float(leg.spot or leg.forward)
            rows.append(SaccrTrade(ac, leg.pair.upper(), N, 0.0, leg.t_years, leg.t_years, 1.0 if bought else -1.0, trade_ref=f"LEG {n}"))
            continue
        spec = leg.spec
        vanilla_size = spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER")
        N = abs(leg.base_notional) * float(leg.spot) if vanilla_size else abs(float(spec.payout or 0.0))
        K = float(spec.strike or 0.0)
        if K > 0 and spec.style != "TOUCH":
            delta = supervisory_delta(spec.option_type, bought, float(leg.spot), K, max(leg.t_expiry, 1.0 / 365.0), SUPERVISORY[ac]["vol"])
        else:
            delta = 1.0 if bought else -1.0
        rows.append(SaccrTrade(ac, leg.pair.upper(), N, 0.0, leg.t_settle, leg.t_settle, delta, trade_ref=f"LEG {n}"))
    return rows


def capital_inputs(legs: list, csa: CSA, steps: int, dt: float, capital_model: str, crypto_group: Optional[str]) -> dict:
    """What the waterfall's capital leg takes for these legs: {"kwargs": for run_waterfall, "basis": the rule in
    words, "group": '2a' | '2b' | None}. Under SA-CCR: the FX class for a currency pair; the crypto class for a
    Group 2a asset; for a Group 2b asset 50 % of each trade's gross notional while it is alive, taken whole (no
    hedging set, no multiplier: SCO60.99). The older CEM branch and the internal-model branch are as they were,
    with a package's legs each at their own remaining life."""
    pair = legs[0].pair
    group = crypto_group_of(pair, crypto_group)
    chosen = bool(str(crypto_group or "").strip())
    whose = "" if group is None else (" · set by the desk" if chosen else
                                      f" · the engine's default for {pair[:3].upper()}: a cryptoasset is Group 2b unless the bank has shown its supervisor the "
                                      "hedging recognition criteria (SCO60.55)" if group == "2a" else f" · the engine's default for {pair[:3].upper()} (SCO60.55)")
    cem = package_addons(legs, csa, steps, dt)[2] if len(legs) > 1 else None
    model = str(capital_model or "sa_ccr").lower()
    if model != "sa_ccr":
        return {"kwargs": {"addon_profiles": (None, None, cem)} if cem is not None else {}, "group": group,
                "basis": "CEM as this engine has it (0.5 % of notional × maturity factor)" if model == "cem" else "internal model: α × expected exposure"}
    rows = saccr_rows(legs)
    if group == "2b":
        grid = [sum(0.5 * r.notional for r in rows if r.maturity_y - (i + 0.5) * dt > 0) for i in range(steps)]   # alive at the middle of the step
        return {"kwargs": {"addon_profiles": (grid, grid, cem), "apply_multiplier": False}, "group": group,
                "basis": "Group 2b cryptoasset: exposure = α × (replacement cost + 50 % of each trade's gross notional), no hedging set, no multiplier (SCO60.99)" + whose}
    return {"kwargs": {"saccr": rows, **({"addon_profiles": (None, None, cem)} if cem is not None else {})}, "group": group,
            "basis": ("Group 2a cryptoasset: SA-CCR with the crypto class, supervisory factor 32 %, option volatility 120 % (SCO60.98)" + whose if group == "2a"
                      else "SA-CCR, foreign exchange class, supervisory factor 4 % (CRE52.72)")}


def package_xva(legs: list, csa: CSA, *, n_paths: int = 2000, cp_cds_bp: float = 85.0, own_cds_bp: float = 42.0,
                ftp_bp: float = 55.0, lgd: float = 0.40, own_lgd: float = 0.40, hurdle_rate: float = 0.12,
                capital_model: str = "sa_ccr", counterparty_rw: float = 1.0, wwr_multiplier: float = 1.0, cp_cds_curve=None,
                own_cds_curve=None, ftp_curve=None, seed: int = 42, noise_out: Optional[dict] = None, waterfall_rng=None,
                im_amount: Optional[float] = None, cp_hazard_if_halves: float = 1.0, own_hazard_if_halves: float = 1.0,
                crypto_group: Optional[str] = None, fees: Optional[list] = None) -> tuple[WaterfallResult, dict]:
    """XVA of a package of legs on one pair as one netting set: the summed paths through the same waterfall.
    Initial margin is the desk's amount or the engine's estimate from the package's own paths, so it follows the
    legs as they settle; the capital add-on is SA-CCR's on the legs together (capital_inputs)."""
    noise_out = noise_out if noise_out is not None else {}
    paths, p0, v0, rows = simulate_package_paths(legs, n_paths=n_paths, seed=seed, noise_out=noise_out)
    wwr = wwr_of(np.log(noise_out["m"]), cp_hazard_if_halves, own_hazard_if_halves)
    longest = max(legs, key=_horizon)
    steps, dt = _grid_of(longest, _horizon(longest))
    paths, v0, noise_out["lag"], fee_meta = with_fees(paths, v0, noise_out["lag"], fees, steps, dt, float(longest.quote_zero))
    cap = capital_inputs(legs, csa, steps, dt, capital_model, crypto_group)
    params = WaterfallParams(
        notional=sum(_leg_notional(l) for l in legs), maturity_y=_horizon(longest), dt=dt, theta=max(float(longest.quote_zero), 1e-6),
        lgd=lgd, own_lgd=own_lgd, cp_cds_bp=cp_cds_bp, own_cds_bp=own_cds_bp, cp_cds_curve=cp_cds_curve,
        own_cds_curve=own_cds_curve, ftp_bp=ftp_bp, ftp_curve=ftp_curve, hurdle_rate=hurdle_rate,
        capital_model=capital_model, counterparty_rw=counterparty_rw, wwr_multiplier=wwr_multiplier,
        im_amount=im_amount,
    )
    wf = run_waterfall(paths, v0, p0, params, csa, wrong_way=wwr, settled=noise_out.get("settled"), lag_values=noise_out["lag"], average_exposure=True, **cap["kwargs"],
                       **({"rng": waterfall_rng} if waterfall_rng is not None else {}))
    pillars = next((l.pillars for l in legs if l.pillars), None)
    sigma = float(longest.vol) if _is_option(longest) else _forward_sigma(longest)
    styles = sorted({l.spec.style for l in legs if _is_option(l)})
    meta = {"vol_pct": sigma * 100.0,
            "vol_source": "the longest leg's vol" + (f" ({longest.vol_source})" if getattr(longest, "vol_source", None) else ""),
            "vol_mode": ("ATM term structure of the surface for the paths" + ("; each option at the smile of each path's moneyness (sticky-delta)" if styles else "")) if pillars
                        else "flat (the longest leg's vol for the paths" + ("; each option at its own vol" if styles else "") + ")",
            "im_basis": wf.im_basis, "capital_basis": cap["basis"], "crypto_group": cap["group"],
            "steps": steps, "dt": dt, "n_paths": n_paths, "v0": v0, "p0_grid": [float(x) for x in p0], "_paths": paths, "_legs": rows,
            "wwr": wwr_meta(wf, cp_hazard_if_halves, own_hazard_if_halves),
            "model": f"{len(legs)} legs on one set of paths: every forward of the pair is its own forward times one lognormal driver, "
                     "so the legs net path by path; each leg valued as on its own (a forward's mark, an option's style in closed form); "
                     "a leg stays to the first grid date at or after its settlement and is nothing after"
                     + ("; barriers monitored at the grid points" if any(s in ("BARRIER", "DOUBLE_BARRIER", "TOUCH") for s in styles) else "")
                     + ("; an American is exercised when the path reaches its holder's critical spot" if "AMERICAN" in styles else "")
                     + ("; the driver on the clock of the asset's vol regimes" if noise_out.get("clock") is not None else ""),
            "vol_regimes": regimes_meta(longest, sigma * 100.0) if noise_out.get("clock") is not None else None, "fees": fee_meta}
    return wf, meta
