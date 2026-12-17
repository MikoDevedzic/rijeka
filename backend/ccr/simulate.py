"""Joint factor paths on a monthly grid, shared by every trade of a netting set.

Rates: a Hull-White one-factor deviation x per currency, dx = -a x dt + sigma dW. Bond
prices given x are affine and consistent with today's curve:
    P(t,T) = P(0,T)/P(0,t) · exp(-B(t,T) x_t - sigma²/(4a) · B(t,T)² · (1 - e^{-2at})),  B = (1 - e^{-a(T-t)})/a
so in the risk-neutral run the expected path follows the forwards. The real-world run
shifts x so the short rate has zero drift (E[r_t] = r_0) or the historical drift; the same
affine formula then values the trades on the realised rate.
Spots: S_t = S_0 · exp((mu - sigma²/2) t + sigma W_t), mu the rate differential (risk-neutral)
or zero / historical (real-world). Brownian motions are correlated by the calibration's matrix."""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

import numpy as np

from ccr.calibration import Calibration
from pnl.explain import tenor_years  # noqa: F401  (kept for callers that bucket by tenor)


@dataclass
class Paths:
    grid: list[date]                        # t_0 = as-of, then monthly
    t: np.ndarray                           # years from as-of, shape (T+1,)
    x: dict[str, np.ndarray]                # RATES factor -> (paths, T+1) deviations
    r: dict[str, np.ndarray]                # RATES factor -> (paths, T+1) short rate
    s: dict[str, np.ndarray]                # SPOT factor -> (paths, T+1) spot
    p0: dict[str, Callable[[float], float]]  # RATES factor -> P(0, t) in years
    calib: Calibration
    n_paths: int
    seed: int = 7                           # the run's seed: a level inside a step is drawn from it (spot_between)
    inside: dict = field(default_factory=dict)   # (SPOT factor, step, day) -> the level there, once asked for
    key: int = field(default_factory=itertools.count().__next__)     # names this set of paths in an item's cache: id() is given again once a set is gone


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year; m += 1
    import calendar
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def df_fn(curve, asof: date) -> Callable[[float], float]:
    """P(0, t) for t in years, from a bootstrapped Curve (log-linear between its pillars)."""
    def p(t: float) -> float:
        if t <= 0:
            return 1.0
        import datetime as _dt
        d = asof + _dt.timedelta(days=int(round(t * 365.0)))
        try:
            return float(curve.df(d))
        except Exception:
            return math.exp(-0.03 * t)
    return p


def simulate(calib: Calibration, curves: dict[str, object], spots: dict[str, float], spot_rates: dict[str, tuple[float, float]],
             asof: date, months: int, n_paths: int = 2000, seed: int = 7) -> Paths:
    """curves: RATES factor key -> Curve; spots: SPOT key -> S_0; spot_rates: SPOT key -> (r_quote, r_base) continuous."""
    T = max(1, months)
    grid = [asof] + [add_months(asof, k) for k in range(1, T + 1)]
    # Grid times on the clock every trade date uses (days / 365, ccr.valuation.years, the year a volatility is
    # quoted on and the tickets price on), so a fixing or an expiry that falls on a grid date is at that grid point; each
    # step uses its own length below. The year was 365.25 days until 16 December 2026, which put an option on the paths 0.07 %
    # nearer and the swap it delivers 0.07 % shorter: a swaption's value 0.10 % low against QuantLib's and ORE's.
    t = np.array([(g - asof).days / 365.0 for g in grid])
    dts = np.diff(t)
    rng = np.random.default_rng(seed)
    order = calib.order
    historical = calib.sampling == "HISTORICAL" and calib.panel is not None and calib.panel.shape[1] == len(order)
    if historical:
        # Historical simulation: each monthly step is a block of BLOCK_DAYS consecutive observed
        # daily changes, the same block for every factor (so the realised correlations, fat
        # tails and co-movements of the window are kept), demeaned so the drift is the stated
        # one and not the window's. inc has the units of the factors: rate change in decimals,
        # spot log return; it replaces sigma·sqrt(dt)·z below.
        inc = _block_increments(calib.panel, T, n_paths, rng)       # (T, paths, factors)
        z = None
    else:
        L = np.linalg.cholesky(calib.corr + 1e-10 * np.eye(len(order)))
        z = rng.standard_normal((T, n_paths, len(order)))
        z = z @ L.T                                                 # correlated shocks per step
    x: dict[str, np.ndarray] = {}; r: dict[str, np.ndarray] = {}; s: dict[str, np.ndarray] = {}; p0: dict = {}
    for j, key in enumerate(order):
        f = calib.factors[key]
        if f.kind == "RATES":
            a, sig = max(f.a, 1e-4), max(f.sigma, 1e-6)
            xs = np.zeros((n_paths, T + 1))
            for i in range(1, T + 1):
                dt = float(dts[i - 1])
                std = sig * math.sqrt((1 - math.exp(-2 * a * dt)) / (2 * a))
                shock = inc[i - 1, :, j] if historical else std * z[i - 1, :, j]
                xs[:, i] = xs[:, i - 1] * math.exp(-a * dt) + shock
            pf = df_fn(curves[key], asof); p0[key] = pf
            # instantaneous forward and the HW alpha term: E[r_t] under the forward measure
            h = 1.0 / 365.0                                           # a one-day difference: the curve is dated
            fwd = np.array([-(math.log(pf(tt + h)) - math.log(pf(max(tt - h, 0.0)))) / (2 * h if tt > h else h) for tt in t])
            alpha = fwd + (sig ** 2) / (2 * a ** 2) * (1 - np.exp(-a * t)) ** 2
            if calib.measure == "RISK_NEUTRAL" or calib.drift_mode == "forward":
                rr = alpha[None, :] + xs
            else:
                r0 = alpha[0]
                target = r0 + (f.drift if calib.drift_mode == "historical" else 0.0) * t        # E[r_t]
                shift = target - alpha                                                           # move x so the mean follows the target
                xs = xs + shift[None, :]
                rr = alpha[None, :] + xs
            x[key], r[key] = xs, rr
        else:
            sig = max(f.sigma, 1e-6)
            rq, rb = spot_rates.get(key, (0.0, 0.0))
            mu = (rq - rb) if (calib.measure == "RISK_NEUTRAL" or calib.drift_mode == "forward") else (f.drift if calib.drift_mode == "historical" else 0.0)
            if historical:
                lw = np.cumsum(inc[:, :, j], axis=0).T                      # (paths, T) cumulative observed log returns
                lw = np.concatenate([np.zeros((n_paths, 1)), lw], axis=1)
                s[key] = spots[key] * np.exp(mu * t[None, :] + lw)
            elif getattr(f, "pillars", None):
                # the surface's ATM term structure: each step at its forward vol, so Var(ln S_t) is the ATM variance at t
                from pricing.fx_vol import step_vols
                sv = np.array(step_vols(f.pillars, t[1:]))                   # (T,)
                incr = (mu - 0.5 * sv ** 2)[:, None] * dts[:, None] + (sv * np.sqrt(dts))[:, None] * z[:, :, j]
                lw = np.concatenate([np.zeros((n_paths, 1)), np.cumsum(incr, axis=0).T], axis=1)
                s[key] = spots[key] * np.exp(lw)
            else:
                w = np.cumsum(z[:, :, j] * np.sqrt(dts)[:, None], axis=0).T  # (paths, T)
                w = np.concatenate([np.zeros((n_paths, 1)), w], axis=1)
                s[key] = spots[key] * np.exp((mu - 0.5 * sig ** 2) * t[None, :] + sig * w)
    return Paths(grid=grid, t=t, x=x, r=r, s=s, p0=p0, calib=calib, n_paths=n_paths, seed=seed)


INSIDE_TAG = 0x696E7364    # the stream of the levels inside a step, apart from the paths' own


def step_vol(paths: Paths, key: str, i: int) -> float:
    """The vol the spot factor `key` diffuses at inside step i (t_{i-1}, t_i]: the surface's forward vol for that
    step where the paths stepped on the factor's surface, else the factor's one vol. Under historical sampling the
    step is a block of observed days and no vol drew it: the factor's calibrated vol stands in for the spread
    inside the step. (The test for historical sampling is simulate()'s own.)"""
    c = paths.calib
    f = c.factors[key]
    historical = c.sampling == "HISTORICAL" and c.panel is not None and c.panel.shape[1] == len(c.order)
    if getattr(f, "pillars", None) and not historical:
        from pricing.fx_vol import step_vols
        return float(step_vols(f.pillars, paths.t[1:])[i - 1])
    return max(float(f.sigma), 1e-6)


def _step_normals(paths: Paths, i: int, D: int) -> tuple[list[str], np.ndarray]:
    """Step i's daily standard normals for every factor, (paths, D, factors), correlated as the paths' own shocks
    are (the calibration's matrix), with the factors' keys in the order of the columns: the spots, then the
    rates. Drawn from the run's seed and the step alone, so it is the same array whenever and for whichever factor
    it is asked. (The spots come first and are correlated among themselves by their own block's factor, so a
    spot's level inside a step is the number 0.65.0 drew, before a rate had one.)"""
    c = paths.calib
    spots = [k for k in c.order if c.factors[k].kind == "SPOT"]
    rates = [k for k in c.order if c.factors[k].kind != "SPOT"]
    keys = spots + rates
    idx = [c.order.index(k) for k in keys]
    corr = np.asarray(c.corr, dtype=float)[np.ix_(idx, idx)]
    ns = len(spots)
    rng = np.random.default_rng([int(paths.seed), INSIDE_TAG, i])
    z_s = rng.standard_normal((paths.n_paths, D, ns))
    out = np.empty((paths.n_paths, D, len(keys)))
    L_s = np.linalg.cholesky(corr[:ns, :ns] + 1e-10 * np.eye(ns)) if ns else np.zeros((0, 0))
    out[:, :, :ns] = z_s @ L_s.T
    if rates:
        z_r = rng.standard_normal((paths.n_paths, D, len(rates)))
        L = np.linalg.cholesky(corr + 1e-10 * np.eye(len(keys)))
        out[:, :, ns:] = z_s @ L[ns:, :ns].T + z_r @ L[ns:, ns:].T
    return keys, out


def _step_bridges(paths: Paths, i: int, D: int) -> tuple[list[str], np.ndarray]:
    """The daily bridges of step i for every factor, (paths, D, factors): a daily walk per factor less the straight
    line to its own end (what a spot's log does inside a step, about the line between its two grid levels)."""
    keys, z = _step_normals(paths, i, D)
    w = np.cumsum(z, axis=1)
    days = np.arange(1, D + 1)
    return keys, w - (days / D)[None, :, None] * w[:, -1:, :]


def _inside(paths: Paths, T_years: float):
    """Where a time falls on the grid: ("grid", j) on a grid date (or clamped to the first or last), else
    ("step", i, d, D): day d of the D days of step i, t_{i-1} < T < t_i."""
    t = paths.t
    for j in range(len(t)):
        if abs(float(t[j]) - T_years) <= 1e-9:
            return ("grid", j)
    if T_years <= 0.0:
        return ("grid", 0)
    if T_years >= float(t[-1]):
        return ("grid", len(t) - 1)
    i = int(np.searchsorted(t, T_years))
    D = (paths.grid[i] - paths.grid[i - 1]).days
    d = int(round((T_years - float(t[i - 1])) * 365.0))
    if D < 2 or d <= 0:
        return ("grid", i - 1)
    if d >= D:
        return ("grid", i)
    return ("step", i, d, D)


def rate_shift(paths: Paths, key: str, T_years: float) -> float:
    """What simulate() adds to a rate factor's deviation at time T in a real-world run so the mean short rate
    follows its target (today's rate, plus the factor's drift where the drift is the historical one) and not the
    forward curve; nothing in a risk-neutral or forward-drift run. The same formulas as simulate(), at any time."""
    c = paths.calib
    if c.measure == "RISK_NEUTRAL" or c.drift_mode == "forward":
        return 0.0
    f = c.factors[key]
    a, sig = max(f.a, 1e-4), max(f.sigma, 1e-6)
    pf = paths.p0[key]
    h = 1.0 / 365.0

    def alpha(tt: float) -> float:
        fwd = -(math.log(pf(tt + h)) - math.log(pf(max(tt - h, 0.0)))) / (2 * h if tt > h else h)
        return fwd + (sig ** 2) / (2 * a ** 2) * (1 - math.exp(-a * tt)) ** 2
    target = alpha(0.0) + (f.drift if c.drift_mode == "historical" else 0.0) * T_years
    return target - alpha(T_years)


def inside_weights(a: float, sig: float, s: float, D: float) -> dict:
    """The factor and its integral a time s into a step of length D, given the factor's own move over the step and the
    interest it added over it (interest_moments): each is normal about `x` (or `I`), a pair of weights on the two.
    `cov` is what is left over: (variance of the factor, covariance, variance of the integral)."""
    v, c, w = interest_moments(a, sig, D)
    vs, cs, ws = interest_moments(a, sig, s)
    E, B = math.exp(-a * (D - s)), (1.0 - math.exp(-a * (D - s))) / a
    C = np.array([[E * vs, cs + B * vs], [E * cs, ws + B * cs]])            # (x, I) at s with (x, I) at the step's end
    det = v * w - c * c
    G = C @ np.array([[w, -c], [-c, v]]) / det
    left = np.array([[vs, cs], [cs, ws]]) - G @ C.T
    return {"x": tuple(G[0]), "I": tuple(G[1]), "cov": (max(left[0, 0], 0.0), left[0, 1], max(left[1, 1], 0.0))}


def _inside_state(paths: Paths, key: str, i: int, d: int, D: int) -> tuple[np.ndarray, np.ndarray]:
    """(the deviation x, the interest the factor has added since the step began) on day d of the D days of step i. A walk
    by day of the factor and its integral from nothing, on the step's own normals (_step_normals: one draw per step
    for every factor, correlated as the paths are), corrected so that it ends at the step's own move and interest: the
    joint law of the two given both ends, and every day of a step is a point of one path."""
    got = paths.inside.get((key, i, d))
    if got is None:
        f = paths.calib.factors[key]
        a, sig, h = max(f.a, 1e-4), max(f.sigma, 1e-6), 1.0 / 365.0
        keys, z = _step_normals(paths, i, D)
        zk = z[:, :, keys.index(key)]
        v1, c1, _ = interest_moments(a, sig, h)
        decay, B1 = math.exp(-a * h), (1.0 - math.exp(-a * h)) / a
        y, J = np.zeros(paths.n_paths), np.zeros(paths.n_paths)
        at = None
        for n in range(1, D + 1):
            e = math.sqrt(v1) * zk[:, n - 1]
            J = J + B1 * y + c1 / v1 * e               # the part of a day's interest its two ends do not settle is left out: 1/(4D²) of the variance
            y = y * decay + e
            if n == d:
                at = (y, J)
        move, whole = step_interest(paths, key, i)
        W = inside_weights(a, sig, d * h, D * h)
        lo = paths.x[key][:, i - 1] - rate_shift(paths, key, float(paths.t[i - 1]))
        x = lo * math.exp(-a * d * h) + at[0] + W["x"][0] * (move - y) + W["x"][1] * (whole - J)
        got = (x + rate_shift(paths, key, float(paths.t[i - 1]) + d * h), at[1] + W["I"][0] * (move - y) + W["I"][1] * (whole - J))
        paths.inside[(key, i, d)] = got
    return got


def rate_between(paths: Paths, key: str, T_years: float) -> np.ndarray:
    """The deviation x of the rate factor `key` on every path at a time that is not a grid date (as paths.x holds it
    on the grid): the state the path passed through between the two grid states either side, drawn given both of them and
    the interest the step earned (_inside_state). In a real-world run the deterministic shift simulate() adds is taken
    off the two ends and put back at T (rate_shift). Under historical sampling the step is a block of observed days:
    the block's end is kept and the spread inside it is the factor's calibrated vol, an approximation. A time on a
    grid date is the grid's state."""
    where = _inside(paths, T_years)
    if where[0] == "grid":
        return paths.x[key][:, where[1]]
    return _inside_state(paths, key, *where[1:])[0]


def states_at(paths: Paths, key: str, T_years: float, z: np.ndarray) -> np.ndarray:
    """rate_between at a time that need not be a whole number of days from a grid date (a margin period of 10/250 of a
    year is 14.6 days): between the states of the two days either side, with the variance a path has between them,
    drawn from `z` (one standard normal per path). On a day, that day's state."""
    i = min(max(int(np.searchsorted(paths.t, T_years + 1e-9)), 1), len(paths.t) - 1)
    t0, D = float(paths.t[i - 1]), (paths.grid[i] - paths.grid[i - 1]).days
    n = min(max((T_years - t0) * 365.0, 0.0), float(D))
    d = int(math.floor(n + 1e-6))
    f = max(n - d, 0.0)
    lo = rate_between(paths, key, t0 + d / 365.0)
    if f < 1e-6:
        return lo
    hi = rate_between(paths, key, t0 + (d + 1) / 365.0)
    return lo + f * (hi - lo) + max(paths.calib.factors[key].sigma, 1e-6) * math.sqrt(f * (1.0 - f) / 365.0) * z


def spot_between(paths: Paths, key: str, T_years: float) -> np.ndarray:
    """The spot of factor `key` on every path at a time that is not a grid date: the level the path passed through
    between the two grid levels either side. In logs the path is a straight line between them (its drift is linear
    in time inside a step) plus a Brownian bridge at the step's vol, pinned to nothing at both ends:
    ln S(T) = ln S_{i-1} + rho (ln S_i - ln S_{i-1}) + sigma sqrt(1/365.0) b_d, rho = d/D for day d of the step's
    D days, b the bridge of a daily walk (variance d(1 - d/D)). The step's bridges are drawn by day for every spot
    factor at once, correlated as the paths' shocks are, from the run's seed and the step, so every date inside a
    step is a point of one path whatever order the dates are asked in, two trades with one date read one level,
    and two pairs move together inside a step as they do across it. (A rate's bonds are read on grid dates only,
    so no rate has a level inside a step.) A time on a grid date is the grid level; a time before the first grid
    date (an option already expired, not yet settled) is today's level. The levels asked for are kept on the
    paths, one column each; the step's draw is made again when another date in it is asked."""
    S = paths.s[key]
    where = _inside(paths, T_years)
    if where[0] == "grid":
        return S[:, where[1]]
    _, i, d, D = where
    level = paths.inside.get((key, i, d))
    if level is None:
        keys, b = _step_bridges(paths, i, D)
        rho = d / D
        lo, hi = np.log(S[:, i - 1]), np.log(S[:, i])
        level = np.exp(lo + rho * (hi - lo) + step_vol(paths, key, i) * math.sqrt(1.0 / 365.0) * b[:, d - 1, keys.index(key)])
        paths.inside[(key, i, d)] = level
    return level


BLOCK_DAYS = 21          # one month of business days per step


def _block_increments(panel: np.ndarray, T: int, n_paths: int, rng) -> np.ndarray:
    """(T, paths, factors): per step and path, the sum of a block of BLOCK_DAYS consecutive
    rows of the demeaned panel, the block starting at a uniformly drawn day (circular)."""
    n, k = panel.shape
    demeaned = panel - panel.mean(axis=0, keepdims=True)
    csum = np.vstack([np.zeros((1, k)), np.cumsum(np.vstack([demeaned, demeaned]), axis=0)])   # doubled for wrap-around
    starts = rng.integers(0, n, size=(T, n_paths))
    return csum[starts + BLOCK_DAYS] - csum[starts]


def bond(paths: Paths, key: str, i: int, T_years: float) -> np.ndarray:
    """P(t_i, T) on every path for the RATES factor `key`, T in years from as-of."""
    return bond_at(paths, key, float(paths.t[i]), paths.x[key][:, i], T_years)


def bond_at(paths: Paths, key: str, t_i: float, x: np.ndarray, T_years: float) -> np.ndarray:
    """P(t, T) on every path from the factor's deviation x at time t (years from as-of): on a grid date the grid's
    own column (bond), at an option's expiry inside a step the state the path passed through (rate_between)."""
    f = paths.calib.factors[key]
    a, sig = max(f.a, 1e-4), max(f.sigma, 1e-6)
    tau = max(T_years - t_i, 0.0)
    if tau <= 0:
        return np.ones(paths.n_paths)
    B = (1 - math.exp(-a * tau)) / a
    pf = paths.p0[key]
    ratio = pf(T_years) / max(pf(t_i), 1e-12)
    var = (sig ** 2) / (4 * a) * B * B * (1 - math.exp(-2 * a * t_i))
    # The affine formula is in x = r − f(0,t) (Andersen–Piterbarg), which is the driftless OU deviation
    # stored in paths.x plus phi(t) = sigma²/(2a²)·(1 − e^{−at})², the convexity part of alpha. Using the
    # stored deviation alone priced every bond high by exp(B·phi): forward rates on the paths sat phi
    # below the curve (≈ 8bp at 5y, 27bp at 10y for a = 3%, sigma = 85bp) until 2026-11. The risk-neutral
    # martingale check in tests/reference/test_ref_ccr.py pins it.
    phi = (sig ** 2) / (2 * a * a) * (1 - math.exp(-a * t_i)) ** 2
    return ratio * np.exp(-B * (x + phi) - var)


INTEREST_TAG = 0x696E7472    # the stream of the interest inside a step that the rates at its two ends do not settle


def interest_moments(a: float, sig: float, s: float) -> tuple[float, float, float]:
    """(v, c, w) over a time s of the Ornstein-Uhlenbeck factor started from a known state: v the variance of the state
    at s, w the variance of its integral over s, c their covariance, the three in closed form. Below a s = 1e-3 the
    integral's is its series: the closed form is a difference of nearly equal numbers there."""
    B = (1.0 - math.exp(-a * s)) / a
    v = sig * sig * (1.0 - math.exp(-2.0 * a * s)) / (2.0 * a)
    if a * s < 1e-3:
        w = sig * sig * s ** 3 * (1.0 / 3.0 - a * s / 4.0)
    else:
        w = sig * sig / (a * a) * (s - 2.0 * B + (1.0 - math.exp(-2.0 * a * s)) / (2.0 * a))
    return v, sig * sig * B * B / 2.0, w


def _interest_normals(paths: Paths) -> dict[str, np.ndarray]:
    """One standard normal per path and step for every rate factor, correlated between currencies as their shocks are."""
    got = paths.__dict__.get("_interest_z")
    if got is None:
        c = paths.calib
        rates = [k for k in c.order if c.factors[k].kind == "RATES"]
        z = np.random.default_rng([int(paths.seed), INTEREST_TAG]).standard_normal((paths.n_paths, len(paths.t) - 1, len(rates)))
        if len(rates) > 1:
            at = [c.order.index(k) for k in rates]
            z = z @ np.linalg.cholesky(np.asarray(c.corr, dtype=float)[np.ix_(at, at)] + 1e-10 * np.eye(len(at))).T
        got = paths.__dict__["_interest_z"] = {k: z[:, :, m] for m, k in enumerate(rates)}
    return got


def step_interest(paths: Paths, key: str, i: int) -> tuple[np.ndarray, np.ndarray]:
    """(the factor's own move over step i, what the factor adds to the interest of the step beyond what was known at its
    start), on every path. The two are jointly normal: the second is c/v times the first plus a part of its own."""
    f = paths.calib.factors[key]
    a, sig = max(f.a, 1e-4), max(f.sigma, 1e-6)
    t0, t1 = float(paths.t[i - 1]), float(paths.t[i])
    v, c, w = interest_moments(a, sig, t1 - t0)
    X = paths.x[key]
    move = (X[:, i] - rate_shift(paths, key, t1)) - (X[:, i - 1] - rate_shift(paths, key, t0)) * math.exp(-a * (t1 - t0))
    return move, c / v * move + math.sqrt(max(w - c * c / v, 0.0)) * _interest_normals(paths)[key][:, i - 1]


def account(paths: Paths, key: str) -> np.ndarray:
    """What one unit of cash earning the short rate has grown to by each grid date, on every path, exp of the rate's integral:
    A_0 = 1, A_k = A_(k−1) / P(t_(k−1), t_k) · exp(w/2 + I_k), shape (paths, T+1). The first factor is the interest the
    step's start foresees; I_k is what the rate's moves inside the step add, normal with variance w and drawn with the
    factor's own move (step_interest): the exact joint law of a Hull-White rate and its integral. 1/A discounts a value
    on the path back to today, and the discounted price of every bond is a martingale. Until 17 December 2026 a step's
    interest was the one its start foresaw and I was left out: the value of a swap just before a yearly coupon was
    spread 1 % too little. Kept on the paths object: a netting set asks for it once per leg and date."""
    cache = paths.__dict__.setdefault("_account", {})
    if key not in cache:
        f = paths.calib.factors[key]
        a, sig = max(f.a, 1e-4), max(f.sigma, 1e-6)
        A = np.ones((paths.n_paths, len(paths.t)))
        for k in range(len(paths.t) - 1):
            t0, t1 = float(paths.t[k]), float(paths.t[k + 1])
            A[:, k + 1] = A[:, k] / bond(paths, key, k, t1) * np.exp(0.5 * interest_moments(a, sig, t1 - t0)[2] + step_interest(paths, key, k + 1)[1])
        cache[key] = A
    return cache[key]


def account_at(paths: Paths, key: str, T_years: float) -> np.ndarray:
    """The account at any time from today to the last grid date; past it, at the interest that date foresees. Inside a
    step: the interest foreseen at its start and what the factor had added by then (_inside_state), on the path that
    rate_between and states_at read. Between two days (a margin period of 10/250 of a year is 14.6) it is on the straight line."""
    t = paths.t
    A = account(paths, key)
    k = min(int(np.searchsorted(t, T_years + 1e-9, side="right") - 1), len(t) - 1)
    if abs(float(t[k]) - T_years) <= 1e-9:
        return A[:, k]
    out = A[:, k] / bond(paths, key, k, T_years)
    if k == len(t) - 1:
        return out
    f = paths.calib.factors[key]
    D, s = (paths.grid[k + 1] - paths.grid[k]).days, T_years - float(t[k])
    d = int(math.floor(s * 365.0 + 1e-6))
    part = max(s * 365.0 - d, 0.0)
    added = lambda n: 0.0 if n <= 0 else step_interest(paths, key, k + 1)[1] if n >= D else _inside_state(paths, key, k + 1, n, D)[1]      # noqa: E731
    I = added(d) if part < 1e-6 else (1.0 - part) * added(d) + part * added(d + 1)
    return out * np.exp(0.5 * interest_moments(max(f.a, 1e-4), max(f.sigma, 1e-6), s)[2] + I)


def deflator(paths: Paths, key: str) -> np.ndarray:
    """On every path, the discount factor to each grid date after today over today's discount factor for that date:
    1 / (A_k · P(0, t_k)), shape (paths, T). Its expectation at every date is one (a bond's discounted price is a
    martingale on the account), so an expected exposure weighted by it and multiplied by P(0, t_k) is the expected
    exposure discounted on its own path, E[D(t_k) · V⁺(t_k)] (pricing.xva_engine.run_waterfall, `deflator`).

    It is returned with its sample mean set to one at every date (moment matching): the sample's own mean discount
    factor differs from P(0, t_k) by sampling error, which grows with the date and would otherwise be carried into
    every charge, also of an exposure that does not move with rates (the independent reviewer, 17 November 2026: a
    constant exposure must be charged as it was, and an incremental charge is a difference of runs). What is left
    is the co-movement of discounting and exposure, which is the point."""
    A = account(paths, key)
    p0 = np.array([max(float(paths.p0[key](float(x))), 1e-12) for x in paths.t[1:]])
    w = 1.0 / (A[:, 1:] * p0[None, :])
    return w / w.mean(axis=0, keepdims=True)


def growth(paths: Paths, key: str, a: float, b: float) -> np.ndarray:
    """What one unit placed at time a has grown to by time b (years from as-of, a <= b), on every path: the interest a
    floating period accrues between the two, with the unit; the account at the one over the account at the other. A span before the as-of date has no path behind it: it grows at today's
    rate for a span of that length (the fixings themselves are not read here)."""
    n = paths.n_paths
    if b <= a + 1e-12:
        return np.ones(n)
    pre = 1.0
    if a < 0.0:
        if b <= 0.0:
            return np.full(n, 1.0 / max(paths.p0[key](b - a), 1e-12))
        pre, a = 1.0 / max(paths.p0[key](-a), 1e-12), 0.0
    return pre * account_at(paths, key, b) / account_at(paths, key, a)


def accrued(paths: Paths, key: str, i: int, t_start: float) -> np.ndarray:
    """growth() from t_start to grid date i: what a floating period that began at t_start has accrued by then, with
    the unit."""
    return growth(paths, key, t_start, float(paths.t[i]))
