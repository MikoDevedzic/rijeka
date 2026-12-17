"""Rijeka — FX option styles beyond the European vanilla: American, digital, barrier, double barrier,
touch. One lognormal model (the Garman–Kohlhagen dynamics of pricing/fx_option.py) and one risk
taxonomy; every style is benchmarked against QuantLib's engine for it (tests/reference/test_ref_fxo.py).

Dynamics. Spot follows dS/S = (r_q − r_b) dt + σ dW under the quote-currency measure, with r_q and
r_b the continuous rates implied over the option's life by the quote discount factor to expiry and
the forward to expiry (so quoted forward points, when the account prices off them, flow through),
and σ the smile vol at the strike (barrier and touch options use that single vol: a stated
limitation, vanna–volga being the next step; QuantLib's analytic barrier engines are flat-vol too).

Payoffs at expiry are paid on the settlement date. As in the vanilla pricer, the lognormal variable is
the forward to settlement and discounting is to settlement: the continuous rates r_q = −ln DF_q(T_s)/T_e
and b = ln(F_s/S)/T_e spread the carry to settlement over the time to expiry, so the European style here
reproduces pricing/fx_option.py exactly. Payments at a barrier hit (a knock-out rebate, a one-touch
paid at hit) are discounted to the hit time at r_q.

Methods, per style:
  AMERICAN        Leisen–Reimer binomial tree (TREE_STEPS + 1 steps), early exercise at every node.
  DIGITAL         cash-or-nothing (a fixed quote-currency amount) or a fixed base-currency amount
                  (asset-or-nothing scaled): closed forms, Reiner–Rubinstein (1991).
  BARRIER         knock-out by numerical integration of the survival density of log-spot with one
                  absorbing barrier (method of images, with drift by Girsanov); knock-in = vanilla −
                  knock-out. Rebates: knock-out paid at hit (Reiner–Rubinstein first-passage form),
                  knock-in paid at expiry if never hit. Continuous monitoring.
  DOUBLE_BARRIER  the same density with two absorbing barriers (the image series, Ikeda–Kunitomo
                  1992 in closed form); knock-in = vanilla − knock-out.
  TOUCH           one-touch paid at expiry = payout × DF × P(hit); paid at hit = the first-passage
                  form; no-touch = payout × DF × P(no hit); double no-touch from the two-barrier
                  density; double one-touch = payout × DF − double no-touch.
The survival-density integrals use a composite Simpson rule on INTEGRATION_POINTS points; the image
series is summed to IMAGE_TERMS on each side, far more than the few terms that matter.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from pricing.fx_option import _N, european_npv, gk_value

STYLES = ("EUROPEAN", "AMERICAN", "DIGITAL", "BARRIER", "DOUBLE_BARRIER", "TOUCH")
BARRIER_TYPES = ("UP_IN", "UP_OUT", "DOWN_IN", "DOWN_OUT")
DOUBLE_TYPES = ("KNOCK_IN", "KNOCK_OUT")
TOUCH_TYPES = ("ONE_TOUCH", "NO_TOUCH", "DOUBLE_ONE_TOUCH", "DOUBLE_NO_TOUCH")
TREE_STEPS = 800
INTEGRATION_POINTS = 4001
IMAGE_TERMS = 12


@dataclass
class ExoticSpec:
    style: str                                   # STYLES
    option_type: str = "CALL"                    # CALL | PUT on the base (vanilla-type payoffs)
    strike: Optional[float] = None
    payout: Optional[float] = None               # digital / touch amount
    payout_currency: str = "QUOTE"               # QUOTE (cash-or-nothing) | BASE (a fixed base amount)
    barrier_type: Optional[str] = None           # BARRIER_TYPES, or DOUBLE_TYPES for a double barrier
    barrier: Optional[float] = None              # single barrier level
    lower: Optional[float] = None                # double barrier
    upper: Optional[float] = None
    rebate: float = 0.0                          # quote-currency amount per unit base notional (barriers)
    touch_type: Optional[str] = None             # TOUCH_TYPES
    pay_at_hit: bool = False                     # one-touch paid when hit (else at expiry)
    extra: dict = field(default_factory=dict)

    def validate(self, spot: float) -> None:
        if self.style not in STYLES:
            raise ValueError(f"style must be one of {STYLES}")
        if self.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER") and (self.strike is None or self.strike <= 0):
            raise ValueError("strike must be positive")
        if self.style in ("DIGITAL", "TOUCH") and (self.payout is None or self.payout <= 0):
            raise ValueError("payout must be positive")
        if self.style == "DIGITAL" and (self.strike is None or self.strike <= 0):
            raise ValueError("strike must be positive")
        if self.option_type not in ("CALL", "PUT"):
            raise ValueError("option_type must be CALL or PUT")
        if self.style == "BARRIER":
            if self.barrier_type not in BARRIER_TYPES or not self.barrier or self.barrier <= 0:
                raise ValueError("a barrier option needs barrier_type (UP_IN, UP_OUT, DOWN_IN, DOWN_OUT) and a positive barrier")
            if self.barrier_type.startswith("UP") and self.barrier <= spot:
                raise ValueError("an up barrier must be above spot")
            if self.barrier_type.startswith("DOWN") and self.barrier >= spot:
                raise ValueError("a down barrier must be below spot")
        if self.style == "DOUBLE_BARRIER":
            if self.barrier_type not in DOUBLE_TYPES or not self.lower or not self.upper or not (self.lower < spot < self.upper):
                raise ValueError("a double barrier needs barrier_type (KNOCK_IN, KNOCK_OUT) and lower < spot < upper")
        if self.style == "TOUCH":
            if self.touch_type not in TOUCH_TYPES:
                raise ValueError(f"touch_type must be one of {TOUCH_TYPES}")
            if self.touch_type in ("ONE_TOUCH", "NO_TOUCH") and (not self.barrier or self.barrier <= 0 or self.barrier == spot):
                raise ValueError("a touch option needs a barrier away from spot")
            if self.touch_type.startswith("DOUBLE") and not (self.lower and self.upper and self.lower < spot < self.upper):
                raise ValueError("a double touch needs lower < spot < upper")


# ── building blocks ──────────────────────────────────────────────────────────
def _phi(z: np.ndarray, v: float) -> np.ndarray:
    return np.exp(-0.5 * z * z / v) / math.sqrt(2.0 * math.pi * v)


def _image_density(y: np.ndarray, m: float, v: float, lower, upper) -> np.ndarray:
    """Method of images with the drift restored, term by term in log space: each image c contributes
    exp(−(y − c − m)²/2v + c·m/v)/√(2πv), the same as exp(m·y/v − m²/2v)·φ(y − c) but with the exponent
    bounded, so a tiny variance (a 0.2 % vol) or a far barrier can no longer overflow to inf × 0 = NaN.
    lower/upper: None, a float, or an array broadcastable to y (per-path barriers)."""
    y = np.asarray(y, dtype=float)
    const = -0.5 * math.log(2.0 * math.pi * v)

    def term(c):
        return np.exp(-0.5 * (y - c - m) ** 2 / v + c * m / v + const)

    if lower is None and upper is None:
        out = term(0.0)
    elif lower is None or upper is None:
        b = upper if lower is None else lower
        out = term(0.0) - term(2.0 * b)
    else:
        width = upper - lower
        out = np.zeros_like(y)
        for n in range(-IMAGE_TERMS, IMAGE_TERMS + 1):
            out = out + term(2.0 * n * width) - term(2.0 * lower - 2.0 * n * width)
    out = np.where(np.isfinite(out), out, 0.0)
    out[out < 0] = 0.0
    return out


def survival_density(y: np.ndarray, m: float, v: float, lower: Optional[float], upper: Optional[float]) -> np.ndarray:
    """Density of Y_T = ln(S_T/S) at y with Y never having left (lower, upper) in [0, T], for a Brownian
    motion with total drift m and variance v over [0, T]. Method of images for the driftless motion
    (one or two absorbing barriers), the drift restored by Girsanov: × exp(m·y/v − m²/(2v))."""
    return _image_density(y, m, v, lower, upper)


def _expect_surviving(payoff, S: float, b: float, sigma: float, T: float, lower: Optional[float], upper: Optional[float]) -> float:
    """E[payoff(S_T)·1{no exit}] under the drift b = r_q − r_b, by Simpson on the survival density."""
    m, v = (b - 0.5 * sigma * sigma) * T, sigma * sigma * T
    sd = math.sqrt(v)
    lo = lower if lower is not None else m - 10.0 * sd
    hi = upper if upper is not None else m + 10.0 * sd
    if hi <= lo:
        return 0.0
    n = INTEGRATION_POINTS if INTEGRATION_POINTS % 2 == 1 else INTEGRATION_POINTS + 1
    y = np.linspace(lo, hi, n)
    f = payoff(S * np.exp(y)) * survival_density(y, m, v, lower, upper)
    h = (hi - lo) / (n - 1)
    w = np.ones(n); w[1:-1:2] = 4.0; w[2:-1:2] = 2.0
    return float(h / 3.0 * np.dot(w, f))


def first_passage_value(S: float, H: float, r: float, b: float, sigma: float, T: float) -> float:
    """E[e^{−rτ}·1{τ ≤ T}] for the first hit τ of the barrier H (Reiner–Rubinstein): the value of one unit
    of quote currency paid at the hit.

        (H/S)^{μ+λ}·Φ(ηz) + (H/S)^{μ−λ}·Φ(ηz − 2ηλσ√T),   μ = (b − σ²/2)/σ²,  λ = √(μ² + 2r/σ²),
        z = ln(H/S)/(σ√T) + λσ√T,  η = +1 for a barrier below spot and −1 above.

    Each term is evaluated as exp(power·ln(H/S) + ln Φ(·)), with ln Φ from its own function. Written as a power
    times Φ the first term was lost wherever Φ underflowed to zero while the power was large (|b|√T/σ above about
    3.7: a low vol, a long expiry or a wide rate gap; up to 4.7 % of the payout, found against a quadrature of
    the hitting density on 9 November 2026), and the powers overflowed at a lower vol still. In logs the product
    is exact to rounding everywhere."""
    eta = 1.0 if H < S else -1.0
    mu = (b - 0.5 * sigma * sigma) / (sigma * sigma)
    disc = mu * mu + 2.0 * r / (sigma * sigma)
    if disc < 0.0:
        # a discount rate so far below zero that λ is not a real number: the closed form does not apply as
        # written, and the same expectation is taken by integrating over the time of the hit
        return _first_passage_by_quadrature(math.log(H / S), r, b - 0.5 * sigma * sigma, sigma, T)
    lam = math.sqrt(disc)
    sT = sigma * math.sqrt(T)
    z = math.log(H / S) / sT + lam * sT
    return _first_passage_in_logs(math.log(H / S), mu, lam, eta, z, sT, bound=max(1.0, math.exp(-r * T)))


def _first_passage_by_quadrature(k: float, r: float, nu: float, sigma: float, T: float) -> float:
    """∫₀ᵀ e^{−rt}·f(t) dt with f the density of the first time a Brownian motion with drift ν and vol σ reaches
    the level k = ln(H/S): f(t) = |k| / (σ√(2πt³)) · exp(−(k − νt)²/(2σ²t)). The definition itself; the closed
    form is this integral done by hand."""
    from scipy.integrate import quad

    def integrand(t: float) -> float:
        if t <= 0.0:
            return 0.0
        return math.exp(-r * t - (k - nu * t) ** 2 / (2.0 * sigma * sigma * t)) * abs(k) / (sigma * math.sqrt(2.0 * math.pi * t ** 3))
    peak = k / nu if nu != 0.0 else None                    # where the drift alone would reach the level
    v, _ = quad(integrand, 0.0, T, points=[peak] if peak is not None and 0.0 < peak < T else None, limit=400, epsabs=1e-13, epsrel=1e-12)
    return min(max(float(v), 0.0), max(1.0, math.exp(-r * T)))


def _first_passage_in_logs(k: float, mu: float, lam: float, eta: float, z: float, sT: float, bound: float = 1.0) -> float:
    """The two terms of first_passage_value as exp(power·ln(H/S) + ln Φ(·)). `bound` is the most one unit paid
    by T can be worth now: 1, or e^{−rT} when the discount rate is negative."""
    from scipy.special import log_ndtr

    def term(power: float, x: float) -> float:
        e = power * k + float(log_ndtr(x))
        return math.exp(e) if e < 700.0 else math.inf
    v = term(mu + lam, eta * z) + term(mu - lam, eta * z - 2.0 * eta * lam * sT)
    return min(max(v, 0.0), bound)


def vanilla(S: float, K: float, r: float, b: float, sigma: float, T: float, call: bool) -> float:
    """Garman–Kohlhagen per unit base, discounted to T at r."""
    F = S * math.exp(b * T)
    return gk_value(F, K, T, sigma, call, math.exp(-r * T))


def american_tree(S: float, K: float, r: float, b: float, sigma: float, T: float, call: bool, steps: int = TREE_STEPS) -> float:
    """Leisen–Reimer binomial tree (Peizer–Pratt inversion, odd step count) with early exercise at every
    node. It converges smoothly where Cox–Ross–Rubinstein oscillates: at 801 steps the European limit
    is reproduced to a few parts in 10^7, so the early-exercise premium it reports is the tree's own.
    The foreign rate enters through the cost of carry b = r_q − r_b."""
    if T <= 0:
        return max(S - K, 0.0) if call else max(K - S, 0.0)
    n = steps if steps % 2 == 1 else steps + 1
    dt = T / n
    sT = sigma * math.sqrt(T)
    d1 = (math.log(S / K) + (b + 0.5 * sigma * sigma) * T) / sT
    d2 = d1 - sT

    def h(z: float) -> float:               # Peizer–Pratt method 2 inversion
        a = z / (n + 1.0 / 3.0 + 0.1 / (n + 1.0))
        return 0.5 + math.copysign(0.5, z) * math.sqrt(1.0 - math.exp(-a * a * (n + 1.0 / 6.0)))
    p = h(d2); pp = h(d1)
    if not (0.0 < p < 1.0 and 0.0 < pp < 1.0):
        # the strike is about 170 standard deviations or more from the forward: the inversion returns 0 or 1 and
        # the tree has no step sizes. At that distance the spot's path is its drift, S·e^{bt}, and the option is
        # worth the best of exercising along it: now, at expiry (the European value), or at the one interior
        # time where the discounted exercise value peaks, when S·e^{bt*} = K·r/r_b with r_b = r − b.
        sign = 1.0 if call else -1.0
        best = max(vanilla(S, K, r, b, sigma, T, call), sign * (S - K), 0.0)
        rb = r - b
        if b != 0.0 and r > 0.0 and rb > 0.0:
            t_star = math.log(K * r / (rb * S)) / b
            if 0.0 < t_star < T:
                best = max(best, math.exp(-r * t_star) * sign * (S * math.exp(b * t_star) - K))
        return best
    g = math.exp(b * dt)
    u = g * pp / p
    d = (g - p * u) / (1.0 - p)
    disc = math.exp(-r * dt)
    j = np.arange(n + 1)
    ST = S * u ** (n - j) * d ** j
    V = np.maximum(ST - K, 0.0) if call else np.maximum(K - ST, 0.0)
    for i in range(n - 1, -1, -1):
        V = disc * (p * V[:-1] + (1.0 - p) * V[1:])
        jj = np.arange(i + 1)
        ST = S * u ** (i - jj) * d ** jj
        ex = np.maximum(ST - K, 0.0) if call else np.maximum(K - ST, 0.0)
        V = np.maximum(V, ex)
    return float(V[0])


PATH_TREE_STEPS = 200            # american_on_paths: the lattice that values an American at every spot of a date at once


def american_on_paths(K: float, r: float, rb: float, sigma: float, T: float, call: bool, S: np.ndarray,
                      steps: int = PATH_TREE_STEPS) -> tuple[np.ndarray, float]:
    """(the holder's value per unit of base at every spot of an array, the critical spot) with T left: the holder exercises
    a call at or above it and a put at or below it; inf and 0 where waiting always pays.

    One binomial lattice in ln S, centred on the strike and wide enough for its edges not to matter, is rolled back
    once; its last slice is the value at every spot. What is read off it is the early-exercise premium, the American
    less the European on the same lattice, which is smooth where each of them oscillates: it is put on the closed-form
    European. The holder exercises beyond the critical spot, where the value leaves the exercise value: the two meet
    with one slope (smooth pasting), so their difference goes as the square of the distance to it, and the critical spot
    is found by running the square root of the difference to nothing from the two nodes next to it."""
    S = np.asarray(S, dtype=float)
    sign = 1.0 if call else -1.0
    b = r - rb
    ex = np.maximum(sign * (S - K), 0.0)
    if T <= 0:
        return ex, K
    from scipy.stats import norm
    sT = sigma * math.sqrt(T)
    d1 = (np.log(S / K) + (b + 0.5 * sigma * sigma) * T) / sT
    eur = sign * (S * math.exp((b - r) * T) * norm.cdf(sign * d1) - K * math.exp(-r * T) * norm.cdf(sign * (d1 - sT)))
    dt = T / steps
    h = sigma * math.sqrt(dt)
    p = min(max((math.exp(b * dt) - math.exp(-h)) / (math.exp(h) - math.exp(-h)), 0.0), 1.0)
    disc = math.exp(-r * dt)
    w = int(7.0 * math.sqrt(steps) + abs(b) * T / h) + 4
    x = np.arange(-w, w + 1) * h
    nodes = K * np.exp(x)
    pay = np.maximum(sign * (nodes - K), 0.0)
    A, E = pay.copy(), pay.copy()
    for k in range(1, steps + 1):
        tau = k * dt
        edge = np.maximum(sign * (nodes[[0, -1]] * math.exp((b - r) * tau) - K * math.exp(-r * tau)), 0.0)
        A[1:-1] = disc * (p * A[2:] + (1.0 - p) * A[:-2])
        E[1:-1] = disc * (p * E[2:] + (1.0 - p) * E[:-2])
        E[[0, -1]] = edge
        A[[0, -1]] = np.maximum(edge, pay[[0, -1]])
        np.maximum(A, pay, out=A)
    held = A - pay                                             # nothing where the holder exercises
    inner = np.arange(1, len(x) - 1)
    gone = inner[(pay[inner] > 0.0) & (held[inner] <= 1e-12 * K)]
    star = math.inf if call else 0.0
    if len(gone):                                              # the exercise region runs from the boundary to the deep end
        j = int(gone.min() if call else gone.max())
        a, c = (j - 1, j - 2) if call else (j + 1, j + 2)      # the two nodes next to it, still held
        ya, yc = math.sqrt(max(held[a], 0.0)), math.sqrt(max(held[c], 0.0))
        y = x[a] - ya * (x[a] - x[c]) / (ya - yc) if yc > ya > 0.0 else x[j]
        star = K * math.exp(min(max(y, x[a]), x[j]) if call else max(min(y, x[a]), x[j]))
    from scipy.interpolate import CubicSpline
    prem = np.maximum(CubicSpline(x, A - E)(np.clip(np.log(S / K), x[0], x[-1])), 0.0)
    v = np.maximum(eur + prem, ex)
    v = np.where((np.log(S / K) < x[0]) | (np.log(S / K) > x[-1]), np.maximum(eur, ex), v)
    if S.size and np.ptp(S) == 0.0:                            # every path at one spot, as today: the ticket's own tree
        v = np.full(S.shape, american_tree(float(S.flat[0]), K, r, b, sigma, T, call))
    return np.where(S >= star if call else S <= star, ex, v), star


def critical_on_paths(spec: ExoticSpec, S: np.ndarray, r: float, rb: float, sigmas, T: float, buckets: int = 8) -> np.ndarray:
    """The spot each path's holder would exercise an American at now (at or above it a call, at or below it a put; inf and
    0 where waiting always pays): the same lattice, and the same grouping of paths by their vol, as their value
    (value_on_paths_vols)."""
    S = np.asarray(S, dtype=float)
    sig = np.broadcast_to(np.asarray(sigmas, dtype=float), S.shape)
    call = spec.option_type == "CALL"
    if np.ptp(sig) < 1e-6:
        return np.full(S.shape, american_on_paths(spec.strike, r, rb, float(sig.mean()), T, call, S)[1])
    idx = np.searchsorted(np.quantile(sig, np.linspace(0, 1, buckets + 1)[1:-1]), sig, side="right")
    out = np.empty(S.shape)
    for b in np.unique(idx):
        m = idx == b
        out[m] = american_on_paths(spec.strike, r, rb, float(sig[m].mean()), T, call, S[m])[1]
    return out


def exercise_in_step(spec: ExoticSpec, before: np.ndarray, level_before: np.ndarray, now: np.ndarray, level_now: np.ndarray,
                     var, u: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(which paths are exercised in a step, the exercise value they are paid per unit of base).

    The holder watches every day; a grid looks on its dates. Where the path is beyond the critical spot at the step's end
    it has been exercised. Where it is short of it at both ends it may have reached it between: the log of the critical
    spot is taken as a straight line across the step, and a Brownian path short of a line by g0 and g1 at the ends has met
    it with probability exp(-2·g0·g1 / v), v the step's variance (the Brownian bridge's crossing probability, as a
    barrier's: pricing.fx_xva.knocked_by). `u` is one uniform a path. A path exercised inside the step is paid at the
    critical spot, its mean over the step: that is where it met it."""
    sign = 1.0 if spec.option_type == "CALL" else -1.0
    with np.errstate(divide="ignore", invalid="ignore"):
        g0 = sign * (np.log(level_before) - np.log(before))                # how far short of exercise, in logs
        g1 = sign * (np.log(level_now) - np.log(now))
        p = np.where((g0 > 0) & (g1 > 0), np.exp(-2.0 * g0 * g1 / np.maximum(var, 1e-18)), np.where(g0 <= 0, 0.0, 1.0))
        p = np.where(np.isfinite(g0) & np.isfinite(g1), p, 0.0)
        met = np.sqrt(level_before * level_now)
        at = np.where(np.isfinite(met) & (met > 0), met, now)
        # started beyond it (today, before any date has passed): exercised at the first date, if still worth it there
        beyond = g1 <= 0
        at = np.where(beyond & (g0 <= 0), now, at)
    done = beyond | (u < p)
    return done, np.where(done, np.maximum(sign * (at - spec.strike), 0.0), 0.0)


# ── the styles, per unit of base notional (payouts: absolute amounts) ───────
def value(spec: ExoticSpec, S: float, r: float, rb: float, sigma: float, T: float, df_settle_extra: float = 1.0) -> float:
    """PV in the quote currency, from the holder's side: per unit of base notional for vanilla-type payoffs
    (EUROPEAN, AMERICAN, BARRIER, DOUBLE_BARRIER), in absolute terms for DIGITAL and TOUCH payouts.
    df_settle_extra discounts a payment made at settlement rather than at expiry (DF to settlement over
    DF to expiry); payments at a hit are not scaled by it."""
    b = r - rb
    dfT = math.exp(-r * T)
    call = spec.option_type == "CALL"
    K = spec.strike
    if T <= 0:
        return _expired(spec, S, df_settle_extra)
    if spec.style == "EUROPEAN":
        return vanilla(S, K, r, b, sigma, T, call) * df_settle_extra
    if spec.style == "AMERICAN":
        return american_tree(S, K, r, b, sigma, T, call)
    if spec.style == "DIGITAL":
        sT = sigma * math.sqrt(T)
        d1 = (math.log(S / K) + (b + 0.5 * sigma * sigma) * T) / sT
        d2 = d1 - sT
        if spec.payout_currency.upper() == "BASE":
            # a fixed amount of base paid if in the money: payout × S_T × 1{...}, i.e. asset-or-nothing
            unit = S * math.exp((b - r) * T) * (_N(d1) if call else _N(-d1))
        else:
            unit = dfT * (_N(d2) if call else _N(-d2))
        return spec.payout * unit * df_settle_extra
    if spec.style == "BARRIER":
        H = spec.barrier
        up = spec.barrier_type.startswith("UP")
        lower, upper = (None, math.log(H / S)) if up else (math.log(H / S), None)
        payoff = (lambda x: np.maximum(x - K, 0.0)) if call else (lambda x: np.maximum(K - x, 0.0))
        ko = dfT * _expect_surviving(payoff, S, b, sigma, T, lower, upper) * df_settle_extra
        if spec.barrier_type.endswith("OUT"):
            reb = spec.rebate * first_passage_value(S, H, r, b, sigma, T) if spec.rebate else 0.0
            return ko + reb
        van = vanilla(S, K, r, b, sigma, T, call) * df_settle_extra
        reb = spec.rebate * dfT * _expect_surviving(lambda x: np.ones_like(x), S, b, sigma, T, lower, upper) * df_settle_extra if spec.rebate else 0.0
        return van - ko + reb
    if spec.style == "DOUBLE_BARRIER":
        lower, upper = math.log(spec.lower / S), math.log(spec.upper / S)
        payoff = (lambda x: np.maximum(x - K, 0.0)) if call else (lambda x: np.maximum(K - x, 0.0))
        ko = dfT * _expect_surviving(payoff, S, b, sigma, T, lower, upper) * df_settle_extra
        if spec.barrier_type == "KNOCK_OUT":
            return ko
        return vanilla(S, K, r, b, sigma, T, call) * df_settle_extra - ko
    if spec.style == "TOUCH":
        Q = spec.payout
        one = lambda x: np.ones_like(x)
        if spec.touch_type in ("ONE_TOUCH", "NO_TOUCH"):
            H = spec.barrier
            lower, upper = (None, math.log(H / S)) if H > S else (math.log(H / S), None)
            p_no = _expect_surviving(one, S, b, sigma, T, lower, upper)          # P(no hit) under the pricing measure
            if spec.touch_type == "NO_TOUCH":
                return Q * dfT * p_no * df_settle_extra
            if spec.pay_at_hit:
                return Q * first_passage_value(S, H, r, b, sigma, T)
            return Q * dfT * (1.0 - p_no) * df_settle_extra
        lower, upper = math.log(spec.lower / S), math.log(spec.upper / S)
        p_no = _expect_surviving(one, S, b, sigma, T, lower, upper)
        dnt = Q * dfT * p_no * df_settle_extra
        return dnt if spec.touch_type == "DOUBLE_NO_TOUCH" else Q * dfT * df_settle_extra - dnt
    raise ValueError(spec.style)


def _expired(spec: ExoticSpec, S: float, df_settle_extra: float) -> float:
    call = spec.option_type == "CALL"
    if spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER"):
        return (max(S - spec.strike, 0.0) if call else max(spec.strike - S, 0.0)) * df_settle_extra
    if spec.style == "DIGITAL":
        itm = S > spec.strike if call else S < spec.strike
        return (spec.payout * (S if spec.payout_currency.upper() == "BASE" else 1.0) if itm else 0.0) * df_settle_extra
    return 0.0


@dataclass
class ExoticResult:
    style: str
    npv: float                      # quote currency, from our side
    unit: float                     # holder's value per unit base (vanilla-type) or absolute (payouts)
    spot01: float
    gamma_1pct: float
    vega: float
    ir01: float
    ir01_disc: float
    ir01_base: float
    theta: float
    delta_base_units: float
    r_quote: float
    r_base: float
    vol: float
    t_expiry: float
    method: str


METHOD = {"EUROPEAN": "Garman–Kohlhagen", "AMERICAN": f"Leisen–Reimer binomial tree, {TREE_STEPS + 1} steps", "DIGITAL": "Reiner–Rubinstein closed form",
          "BARRIER": "survival-density integral (method of images), continuous monitoring",
          "DOUBLE_BARRIER": "two-barrier image series (Ikeda–Kunitomo), continuous monitoring",
          "TOUCH": "first-passage and survival probabilities, continuous monitoring"}


def price_exotic(spec: ExoticSpec, *, base_notional: float, spot: float, forward: float, df_quote: float, t_expiry: float, vol: float,
                 direction: str = "BUY") -> ExoticResult:
    """The desk's risk taxonomy for any style, by repricing: spot ±1 % (the forward moves with spot), vol +1
    point, +1 bp on each curve, one calendar day. forward and df_quote are to the settlement date (the vanilla
    pricer's inputs); r_q and b are implied from them over the time to expiry."""
    spec.validate(spot)
    if t_expiry <= 0:
        raise ValueError("expiry must be after the valuation date")
    if vol <= 0 or spot <= 0 or forward <= 0 or df_quote <= 0:
        raise ValueError("spot, forward, discount factor and vol must be positive")
    sign = 1.0 if str(direction).upper() == "BUY" else -1.0
    r = -math.log(df_quote) / t_expiry
    b = math.log(forward / spot) / t_expiry
    rb = r - b
    extra = 1.0
    scale = base_notional if spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER") else 1.0

    def V(S=spot, rq=r, rbase=rb, s=vol, T=t_expiry):
        return scale * value(spec, S, rq, rbase, s, T, extra)

    base = V()
    up, dn = V(S=spot * 1.01), V(S=spot * 0.99)
    one = 1.0 / 365.0
    theta = (V(T=t_expiry - one) if t_expiry > one else scale * _expired(spec, spot, extra)) - base
    # a +1bp move of a curve is a +1bp move of its continuous rate over the life; the settlement discount
    # moves with the quote curve too (extra factor): carried by the same bump on r
    q_up = V(rq=r + 1e-4) * math.exp(-1e-4 * 0.0)
    b_up = V(rbase=rb + 1e-4)
    if spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER"):
        delta_units = (up - dn) / (2 * 0.01 * spot) * 1.0          # dV/dS in quote per unit spot = base units
    else:
        delta_units = (up - dn) / (2 * 0.01 * spot)
    return ExoticResult(style=spec.style, npv=sign * base, unit=base / scale if scale else base, spot01=sign * (up - base),
                        gamma_1pct=sign * (up - 2 * base + dn), vega=sign * (V(s=vol + 0.01) - base),
                        ir01=sign * ((q_up - base) + (b_up - base)), ir01_disc=sign * (q_up - base), ir01_base=sign * (b_up - base),
                        theta=sign * theta, delta_base_units=sign * delta_units, r_quote=r, r_base=rb, vol=vol, t_expiry=t_expiry,
                        method=METHOD[spec.style])


# ── one state of a scenario ──────────────────────────────────────────────────
def beyond_barrier(spec: ExoticSpec, spot: float, spot_ref: float) -> bool:
    """Whether `spot` stands at or beyond a barrier of the option. A single touch level has no side of its own:
    the market's spot the option was priced at (`spot_ref`) says which side it stands on."""
    if spec.style == "BARRIER":
        return spot >= spec.barrier if spec.barrier_type.startswith("UP") else spot <= spec.barrier
    if spec.style == "DOUBLE_BARRIER" or (spec.style == "TOUCH" and spec.touch_type.startswith("DOUBLE")):
        return spot >= spec.upper or spot <= spec.lower
    if spec.style == "TOUCH":
        return spot >= spec.barrier if spec.barrier > spot_ref else spot <= spec.barrier
    return False


def value_touched(spec: ExoticSpec, S: float, r: float, rb: float, sigma: float, T: float, df_settle_extra: float = 1.0) -> float:
    """The holder's value at the moment spot stands at or beyond the barrier, in value()'s units, with what the
    touch pays counted in. It is the limit of value() as spot comes to the barrier, so a scenario's value does not
    jump when a shock carries spot across: a knock-out is its rebate (a double barrier has none), paid then; a
    knock-in is the plain option at that spot; a one-touch is its payout, paid then or discounted from settlement;
    a no-touch is nothing. A double one-touch is valued paid at settlement, as value() values it."""
    if spec.style in ("BARRIER", "DOUBLE_BARRIER"):
        if spec.barrier_type.endswith("OUT"):
            return float(spec.rebate or 0.0) if spec.style == "BARRIER" else 0.0
        return vanilla(S, spec.strike, r, r - rb, sigma, T, spec.option_type == "CALL") * df_settle_extra
    if spec.style == "TOUCH":
        if spec.touch_type in ("NO_TOUCH", "DOUBLE_NO_TOUCH"):
            return 0.0
        if spec.touch_type == "ONE_TOUCH" and spec.pay_at_hit:
            return float(spec.payout)
        return float(spec.payout) * math.exp(-r * T) * df_settle_extra
    raise ValueError(f"{spec.style} has no barrier")


def scenario_npv(spec: ExoticSpec, *, base_notional: float, spot: float, forward: float, df_quote: float, t_expiry: float, vol: float,
                 direction: str = "BUY", spot_ref: Optional[float] = None) -> tuple[float, bool]:
    """One state of a scenario: the option's value from our side at a spot, a forward and a discount factor to
    settlement, and a vol; and whether that spot stands at or beyond a barrier. The same value() and the same
    reading of the inputs as price_exotic, so the state the ticket was priced at gives the ticket's own NPV; one
    valuation, where price_exotic makes eleven for its risk figures. The terms are checked against `spot_ref`, the
    spot the ticket was priced at: a shocked spot may stand beyond a barrier, and is then valued as touched
    (value_touched)."""
    ref = spot if spot_ref is None else spot_ref
    spec.validate(ref)
    if t_expiry <= 0:
        raise ValueError("expiry must be after the valuation date")
    if vol <= 0 or spot <= 0 or forward <= 0 or df_quote <= 0:
        raise ValueError("spot, forward, discount factor and vol must be positive")
    if spec.style == "EUROPEAN":
        # the ticket's European is priced on the forward and the discount factor themselves (fx_option.py), not on
        # rates read back out of them: the scenario is priced the same way, so the ticket's own market gives the
        # ticket's own figure to the last bit
        return european_npv(direction=direction, option_type=spec.option_type, base_notional=base_notional, strike=spec.strike,
                            forward=forward, df_quote=df_quote, t_expiry=t_expiry, vol=vol), False
    sign = 1.0 if str(direction).upper() == "BUY" else -1.0
    r = -math.log(df_quote) / t_expiry
    rb = r - math.log(forward / spot) / t_expiry
    scale = base_notional if spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER") else 1.0
    hit = beyond_barrier(spec, spot, ref)
    v = value_touched(spec, spot, r, rb, vol, t_expiry) if hit else value(spec, spot, r, rb, vol, t_expiry)
    return sign * scale * v, hit


# ── on simulated paths (counterparty exposure) ───────────────────────────────
PATH_POINTS = 401


def _survival_matrix(S: np.ndarray, b: float, sigma: float, T: float, lower_abs: Optional[float], upper_abs: Optional[float]):
    """For a vector of spots, the survival density on one absolute log-price grid x in [lower_abs, upper_abs]
    (log levels of the barriers, or ±10 sd when absent): rows are paths, columns grid points. Returns (x, h, w, dens)."""
    m, v = (b - 0.5 * sigma * sigma) * T, sigma * sigma * T
    sd = math.sqrt(v)
    lnS = np.log(S)
    lo = lower_abs if lower_abs is not None else float(lnS.min() + m - 10.0 * sd)
    hi = upper_abs if upper_abs is not None else float(lnS.max() + m + 10.0 * sd)
    n = PATH_POINTS if PATH_POINTS % 2 == 1 else PATH_POINTS + 1
    x = np.linspace(lo, hi, n)
    y = x[None, :] - lnS[:, None]                                        # log return per path
    lb = None if lower_abs is None else lower_abs - lnS                  # barrier in log-return terms, per path
    ub = None if upper_abs is None else upper_abs - lnS
    dens = _image_density(y, m, v, None if lb is None else lb[:, None], None if ub is None else ub[:, None])
    h = (hi - lo) / (n - 1)
    w = np.ones(n); w[1:-1:2] = 4.0; w[2:-1:2] = 2.0
    return x, h, w, dens


def _expect_surviving_paths(payoff, S: np.ndarray, b: float, sigma: float, T: float, lower_abs: Optional[float], upper_abs: Optional[float]) -> np.ndarray:
    x, h, w, dens = _survival_matrix(S, b, sigma, T, lower_abs, upper_abs)
    f = payoff(np.exp(x))[None, :] * dens
    return h / 3.0 * (f * w[None, :]).sum(axis=1)


def knocked_so_far(spec: ExoticSpec, S_hist: np.ndarray) -> np.ndarray:
    """Which paths have touched the barrier(s) at the grid points seen so far (S_hist: paths × points).
    Monitoring is discrete on the exposure grid; a stated simplification (the pricer monitors continuously)."""
    if spec.style == "BARRIER":
        return S_hist.max(axis=1) >= spec.barrier if spec.barrier_type.startswith("UP") else S_hist.min(axis=1) <= spec.barrier
    if spec.style == "DOUBLE_BARRIER" or (spec.style == "TOUCH" and spec.touch_type.startswith("DOUBLE")):
        return (S_hist.max(axis=1) >= spec.upper) | (S_hist.min(axis=1) <= spec.lower)
    if spec.style == "TOUCH":
        return S_hist.max(axis=1) >= spec.barrier if spec.barrier > S_hist[:, 0].mean() else S_hist.min(axis=1) <= spec.barrier
    return np.zeros(S_hist.shape[0], dtype=bool)


def value_on_paths(spec: ExoticSpec, S: np.ndarray, r: float, rb: float, sigma: float, T: float, knocked: np.ndarray,
                   df_settle_extra: float = 1.0) -> np.ndarray:
    """Holder's value per path with T years left, given which paths have already knocked. Vanilla-type styles
    per unit base; payouts absolute. An AMERICAN is valued with its right to exercise (american_on_paths); `knocked` is
    then the paths on which it has been exercised, and nothing is left there. (Until 17 December 2026 it was valued as
    its European, a lower bound.) Same model as value(); vectorised on an absolute log grid."""
    S = np.asarray(S, dtype=float)
    b = r - rb
    dfT = math.exp(-r * T)
    call = spec.option_type == "CALL"
    K = spec.strike
    out = np.zeros_like(S)
    if T <= 0:
        return np.array([_expired(spec, float(s), df_settle_extra) for s in S])
    sT = sigma * math.sqrt(T)
    if spec.style == "AMERICAN":
        return np.where(knocked, 0.0, american_on_paths(K, r, rb, sigma, T, call, S)[0] * df_settle_extra)
    if spec.style == "EUROPEAN":
        F = S * math.exp(b * T)
        d1 = (np.log(F / K) + 0.5 * sT * sT) / sT; d2 = d1 - sT
        from scipy.stats import norm
        unit = (F * norm.cdf(d1) - K * norm.cdf(d2)) if call else (K * norm.cdf(-d2) - F * norm.cdf(-d1))
        return dfT * unit * df_settle_extra
    if spec.style == "DIGITAL":
        from scipy.stats import norm
        d1 = (np.log(S / K) + (b + 0.5 * sigma * sigma) * T) / sT; d2 = d1 - sT
        if spec.payout_currency.upper() == "BASE":
            unit = S * math.exp((b - r) * T) * (norm.cdf(d1) if call else norm.cdf(-d1))
        else:
            unit = dfT * (norm.cdf(d2) if call else norm.cdf(-d2))
        return spec.payout * unit * df_settle_extra
    alive = ~knocked
    if spec.style == "BARRIER":
        H = spec.barrier
        up = spec.barrier_type.startswith("UP")
        lo, hi = (None, math.log(H)) if up else (math.log(H), None)
        payoff = (lambda x: np.maximum(x - K, 0.0)) if call else (lambda x: np.maximum(K - x, 0.0))
        van = value_on_paths(ExoticSpec("EUROPEAN", spec.option_type, strike=K), S, r, rb, sigma, T, knocked, df_settle_extra)
        ko = np.zeros_like(S)
        if alive.any():
            ko[alive] = dfT * _expect_surviving_paths(payoff, S[alive], b, sigma, T, lo, hi) * df_settle_extra
        if spec.barrier_type.endswith("OUT"):
            out = ko
            if spec.rebate:
                fp = np.array([first_passage_value(float(s), H, r, b, sigma, T) for s in S[alive]]) if alive.any() else np.array([])
                out = out.copy(); out[alive] += spec.rebate * fp
            return out
        res = van.copy()                                    # knocked in: the vanilla
        res[alive] = van[alive] - ko[alive]
        if spec.rebate and alive.any():
            res[alive] += spec.rebate * dfT * _expect_surviving_paths(lambda x: np.ones_like(x), S[alive], b, sigma, T, lo, hi) * df_settle_extra
        return res
    if spec.style == "DOUBLE_BARRIER":
        lo, hi = math.log(spec.lower), math.log(spec.upper)
        payoff = (lambda x: np.maximum(x - K, 0.0)) if call else (lambda x: np.maximum(K - x, 0.0))
        van = value_on_paths(ExoticSpec("EUROPEAN", spec.option_type, strike=K), S, r, rb, sigma, T, knocked, df_settle_extra)
        ko = np.zeros_like(S)
        if alive.any():
            ko[alive] = dfT * _expect_surviving_paths(payoff, S[alive], b, sigma, T, lo, hi) * df_settle_extra
        if spec.barrier_type == "KNOCK_OUT":
            return ko
        res = van.copy(); res[alive] = van[alive] - ko[alive]
        return res
    if spec.style == "TOUCH":
        Q = spec.payout
        one = lambda x: np.ones_like(x)
        if spec.touch_type in ("ONE_TOUCH", "NO_TOUCH"):
            H = spec.barrier
            up = H > float(np.median(S))
            lo, hi = (None, math.log(H)) if up else (math.log(H), None)
            p_no = np.zeros_like(S)
            if alive.any():
                p_no[alive] = _expect_surviving_paths(one, S[alive], b, sigma, T, lo, hi)
            if spec.touch_type == "NO_TOUCH":
                return Q * dfT * p_no * df_settle_extra * alive
            if spec.pay_at_hit:
                v = np.zeros_like(S)
                if alive.any():
                    v[alive] = np.array([Q * first_passage_value(float(s), H, r, b, sigma, T) for s in S[alive]])
                v[~alive] = 0.0                                   # paid at the hit, already settled
                return v
            v = Q * dfT * (1.0 - p_no) * df_settle_extra
            v[~alive] = Q * dfT * df_settle_extra                 # hit: the payout is certain, paid at expiry
            return v
        lo, hi = math.log(spec.lower), math.log(spec.upper)
        p_no = np.zeros_like(S)
        if alive.any():
            p_no[alive] = _expect_surviving_paths(one, S[alive], b, sigma, T, lo, hi)
        dnt = Q * dfT * p_no * df_settle_extra
        return dnt if spec.touch_type == "DOUBLE_NO_TOUCH" else Q * dfT * df_settle_extra - dnt
    raise ValueError(spec.style)


def value_on_paths_vols(spec: ExoticSpec, S: np.ndarray, r: float, rb: float, sigmas, T: float, knocked: np.ndarray,
                        df_settle_extra: float = 1.0, buckets: int = 8) -> np.ndarray:
    """value_on_paths for paths that each carry their own vol (the smile at their moneyness): the paths are
    grouped into at most `buckets` vol quantile bins and each bin is valued at its mean vol. The bins are
    narrow (a bucket spans a fraction of a vol point), so the grouping error is far below the Monte Carlo error."""
    S = np.asarray(S, dtype=float); sig = np.asarray(sigmas, dtype=float)
    out = np.zeros_like(S)
    if sig.size == 0:
        return out
    if np.ptp(sig) < 1e-6 or buckets <= 1:
        return value_on_paths(spec, S, r, rb, float(sig.mean()), T, knocked, df_settle_extra)
    edges = np.quantile(sig, np.linspace(0, 1, buckets + 1)[1:-1])
    idx = np.searchsorted(edges, sig, side="right")
    for b in np.unique(idx):
        m = idx == b
        out[m] = value_on_paths(spec, S[m], r, rb, float(sig[m].mean()), T, knocked[m], df_settle_extra)
    return out
