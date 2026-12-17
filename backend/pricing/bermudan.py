"""A Bermudan swaption on the dates and cash flows of its swap, under Hull-White one-factor.

The holder may take, on any one of a list of dates, what is then left of one swap. `exercise_dates` is the market's
list for a yearly Bermudan: the expiry, and each anniversary of the swap's start after it while a year or more is
left, the same notice before the anniversary as the expiry gives before the start. Until this module the ticket's
list ended at the expiry and every date delivered the same forward swap. The discounted value of one swap is a
martingale, so holding a right to it is never worth less than using it early: that option is worth its European.

Value. The state is the deviation x the exposure paths carry (ccr/simulate.py): dx = -a x dt + sigma dW, and
    P(t,T; x) = P(0,T)/P(0,t) exp(-B (x + phi(t)) - sigma^2/(4a) B^2 (1 - e^{-2at})),  B = (1 - e^{-a(T-t)})/a.
Between two exercise dates the value is a discounted expectation, taken under the measure of the bond that matures at
the later one, where x(T_j) given x(t) is normal with
    mean  x e^{-a D} - sigma^2 B(D)^2 / 2,      variance  sigma^2 (1 - e^{-2 a D}) / (2a),      D = T_j - t,
so V(t, x) = P(t, T_j; x) E[max(exercise_j, hold_j)(x(T_j))]. The expectation is a trapezoid sum in the normal
variable; exercise and hold are smooth and kept as cubic splines, and the larger of the two is taken node by node, so
the corner between them is not smoothed. One object gives today's value, the value on a simulated path at any date,
and the decision on that path at each exercise date."""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Callable, Optional, Sequence

import numpy as np
from scipy.interpolate import CubicSpline

NX, WIDTH = 241, 8.0             # points of the state's grid and its half-width in standard deviations
NZ, ZMAX = 701, 7.0              # nodes of the normal expectation (a spacing of 0.02)
ROLL_DAYS = 7                    # a period's start may stand this far before its exercise date: a business-day roll
YEAR = 365.0                     # the days of a year in which a booking holds an exercise date


# ── the exercise dates ───────────────────────────────────────────────────────
def _off_weekend_before(d: date) -> date:
    return d - timedelta(days=max(0, d.weekday() - 4))


def _add_years(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:                       # 29 February
        return d.replace(year=d.year + n, day=28)


def exercise_dates(expiry: date, start: date, end: date) -> list[date]:
    """The expiry, then each anniversary of the swap's start that leaves a year or more of it, the notice (the days
    from the expiry to the start) before the anniversary, on the weekday before when that is a weekend."""
    notice = max((start - expiry).days, 0)
    out, k = [expiry], 1
    while _add_years(start, k + 1) <= end + timedelta(days=ROLL_DAYS):
        out.append(_off_weekend_before(_add_years(start, k) - timedelta(days=notice)))
        k += 1
    return out


def that_count(dates: Sequence[date], first: date, last: date) -> list[date]:
    """The dates worth holding, of a swap whose first period starts on `first` and last on `last`. A date with nothing
    left to deliver is dropped; so is one after which the same whole swap can still be had on a later date: the right
    to a swap is never worth less than the swap, so it would not be used. (A trade booked before 0.69.0 holds each
    year up to the expiry, all into one swap: it is the European it was sold as.)"""
    roll = timedelta(days=ROLL_DAYS)
    left = [d for d in sorted(set(dates)) if d <= last + roll]
    return [d for d, nxt in zip(left, left[1:] + [None]) if nxt is None or nxt > first + roll]


def schedule_years(dates: Sequence[date], trade_date: date) -> list[float]:
    """The dates as a booking and its signed record hold them: years of 365 days from the trade date."""
    return [round((d - trade_date).days / YEAR, 6) for d in dates]


def booked_dates(terms: dict, trade_date: Optional[date], expiry: Optional[date]) -> Optional[list[date]]:
    """The exercise dates a booked Bermudan holds (terms.exercise_schedule_y), or None: a European, and a Bermudan
    booked with no list, whose signed record says it is exercised on the expiry date only. A time that falls within a
    week of the expiry is the expiry (a list in whole years from before this module)."""
    years = (terms or {}).get("exercise_schedule_y")
    if str((terms or {}).get("exercise_type") or "").upper() != "BERMUDAN" or not years or trade_date is None:
        return None
    out = set()
    for y in years:
        d = trade_date + timedelta(days=int(round(float(y) * YEAR)))
        out.add(expiry if expiry is not None and abs((d - expiry).days) <= ROLL_DAYS else d)
    return sorted(out)


# ── the model ────────────────────────────────────────────────────────────────
def state_bond(p0: Callable[[float], float], a: float, sigma: float, t: float, T: float, x):
    """P(t, T) from the state x at t (the formula of ccr.simulate.bond_at)."""
    if T <= t:
        return np.ones_like(np.asarray(x, dtype=float))
    B = (1.0 - math.exp(-a * (T - t))) / a
    phi = sigma ** 2 / (2 * a * a) * (1.0 - math.exp(-a * t)) ** 2
    var = sigma ** 2 / (4 * a) * B * B * (1.0 - math.exp(-2 * a * t))
    return p0(T) / p0(t) * np.exp(-B * (np.asarray(x, dtype=float) + phi) - var)


class Bermudan:
    """exercises: [(T_j, terms_j)] in order of time, all after today; terms_j is the payer swap delivered at T_j, per
    unit of notional, as sums of products of bonds [(w, [(T, +1 or -1), ...])] (ccr.options.swaption_flows)."""

    def __init__(self, exercises: Sequence[tuple[float, list]], is_payer: bool, a: float, sigma: float, p0: Callable[[float], float]):
        if not exercises or any(t <= 0 for t, _ in exercises) or any(u[0] >= v[0] for u, v in zip(exercises, exercises[1:])):
            raise ValueError("a Bermudan needs exercise dates after today, in order")
        self.a, self.sigma, self.p0 = max(float(a), 1e-4), max(float(sigma), 1e-6), p0
        self.sign = 1.0 if is_payer else -1.0
        self.times = [float(t) for t, _ in exercises]
        self.terms = [terms for _, terms in exercises]
        z = np.linspace(-ZMAX, ZMAX, NZ)
        w = np.exp(-0.5 * z * z)
        self._z, self._w = z, w / w.sum()
        n = len(self.times)
        self._x, self._take, self._hold = [None] * n, [None] * n, [None] * n
        for j in range(n - 1, -1, -1):
            t = self.times[j]
            x = np.linspace(-WIDTH, WIDTH, NX) * self._sd(t)
            self._x[j] = x
            self._take[j] = CubicSpline(x, self.delivered(j, x))
            self._hold[j] = CubicSpline(x, self._roll(t, x, j + 1)) if j + 1 < n else None

    def _sd(self, t: float) -> float:
        return self.sigma * math.sqrt((1.0 - math.exp(-2 * self.a * t)) / (2 * self.a))

    def delivered(self, j: int, x) -> np.ndarray:
        """The value at T_j, to the holder, of the swap exercise j delivers."""
        t, seen, v = self.times[j], {}, 0.0
        for w, bonds in self.terms[j]:
            u = w
            for T, s in bonds:
                if T not in seen:
                    seen[T] = state_bond(self.p0, self.a, self.sigma, t, T, x)
                u = u * seen[T] if s > 0 else u / seen[T]
            v = v + u
        return self.sign * v * np.ones_like(np.asarray(x, dtype=float))

    def hold(self, j: int, x) -> np.ndarray:
        """The value at T_j of not exercising then: nothing at the last date."""
        x = np.asarray(x, dtype=float)
        return np.zeros_like(x) if self._hold[j] is None else np.maximum(self._hold[j](np.clip(x, self._x[j][0], self._x[j][-1])), 0.0)

    def _best(self, j: int, x: np.ndarray) -> np.ndarray:
        x = np.clip(x, self._x[j][0], self._x[j][-1])
        return np.maximum(np.maximum(self._take[j](x), 0.0), 0.0 if self._hold[j] is None else self._hold[j](x))

    def _roll(self, t: float, x: np.ndarray, j: int, best=None) -> np.ndarray:
        D = self.times[j] - t
        B = (1.0 - math.exp(-self.a * D)) / self.a
        mean = x * math.exp(-self.a * D) - 0.5 * self.sigma ** 2 * B * B
        nodes = mean[:, None] + self._sd(D) * self._z[None, :]
        return state_bond(self.p0, self.a, self.sigma, t, self.times[j], x) * ((best or self._best)(j, nodes) @ self._w)

    def value(self, t: float, x, j: int) -> np.ndarray:
        """The option's value at t in state x when the next date it may be exercised on is T_j > t."""
        x = np.atleast_1d(np.asarray(x, dtype=float))
        if x.size <= NX:
            return self._roll(t, x, j)
        lo, hi = float(x.min()), float(x.max())
        g = np.linspace(lo, hi if hi > lo else lo + 1e-9, NX)
        return np.maximum(CubicSpline(g, self._roll(t, g, j))(x), 0.0)

    def npv(self) -> float:
        return float(self._roll(0.0, np.zeros(1), 0)[0])

    def european(self, j: int = 0) -> float:
        """Today's value of the right to exercise on T_j alone."""
        take = self._take[j]
        one = lambda _j, x: np.maximum(take(np.clip(x, self._x[j][0], self._x[j][-1])), 0.0)      # noqa: E731
        return float(self._roll(0.0, np.zeros(1), j, best=one)[0])


# ── the model's volatility, from the market's ────────────────────────────────
def coterminal_sigma(a: float, start: date, end: date, dates: Sequence[date], vols_bp: Sequence[float], curve, asof: date,
                     pay_freq_y: float = 1.0) -> dict:
    """The one Hull-White σ (decimal) that comes nearest, in least squares, to the market's at-the-money normal vols
    of the Europeans this option is made of: one per exercise date, into what is left of the swap then. The model's
    normal vol for each is its σ times a number that hardly depends on σ (the closed form at the money, over the
    annuity and √(T/2π)), so the fit is a ratio, taken twice. `fit`: the vol the model gives each, beside the market's."""
    from pricing.bermudan_swaption import price_european_swaption_hw1f_terms
    from pricing.swaption import swap_pay_dates
    a = max(float(a), 1e-4)
    pays = swap_pay_dates(start, end, pay_freq_y)
    p = lambda t: float(curve.df(asof + timedelta(days=int(round(t * YEAR))))) if t > 0 else 1.0      # noqa: E731
    points = []
    for d, v in zip(dates, vols_bp):
        T = (d - asof).days / YEAR
        one = payer_terms(start, pays, 1.0, d, asof)
        floating = sum(w * p(b[0][0]) for w, b in one[:2])
        annuity = -sum(w * p(b[0][0]) for w, b in one[2:])
        points.append((T, one[:2] + [(w * floating / annuity, b) for w, b in one[2:]], annuity, float(v) / 1e4))
    sigma = max(sum(v for *_x, v in points) / len(points), 1e-6)
    for _ in range(2):
        k = [price_european_swaption_hw1f_terms(terms, True, T, a, sigma, p)["npv"] / (A * math.sqrt(T / (2 * math.pi))) / sigma for T, terms, A, _v in points]
        sigma = max(sum(ki * v for ki, (*_x, v) in zip(k, points)) / sum(ki * ki for ki in k), 1e-6)
    return {"sigma": sigma, "fit": [{"exercise": d.isoformat(), "market_bp": v * 1e4, "model_bp": ki * sigma * 1e4} for d, ki, (*_x, v) in zip(dates, k, points)]}


# ── a ticket's or a booked option's, on the schedule the European is priced on ──
def payer_terms(start: date, pay_dates: Sequence[date], strike: float, ex: date, asof: date, year: float = YEAR) -> list:
    """The payer swap left on exercise date `ex` of a swap with fixed coupons (ACT/360) on `pay_dates` against the
    overnight rate on the same curve: the periods that start on or after it, P(first start) − P(end) − K Σ τ P."""
    starts = [start] + list(pay_dates[:-1])
    left = [(s, e) for s, e in zip(starts, pay_dates) if s >= ex - timedelta(days=ROLL_DAYS)]
    if not left:
        raise ValueError(f"no period of the swap is left to deliver on {ex}")
    y = lambda d: (d - asof).days / year          # noqa: E731
    out = [(1.0, [(max(y(left[0][0]), y(ex)), 1)]), (-1.0, [(y(left[-1][1]), 1)])]
    return out + [(-strike * (e - s).days / 360.0, [(y(e), 1)]) for s, e in left]


def remaining_tenors(dates: Sequence[date], start: date, end: date, asof: date) -> list[tuple[float, float]]:
    """(expiry, tenor) in years of the European on each date, as the desk reads its swaption surface."""
    return [((d - asof).days / YEAR, max((end - max(start, d)).days / 365.25, 0.25)) for d in dates]


def price_bermudan(notional: float, strike: float, is_payer: bool, expiry: date, start: date, end: date, dates: Sequence[date],
                   a: float, curve, asof: date, pay_freq_y: float = 1.0, *, vols_bp: Optional[Sequence[float]] = None,
                   sigma: Optional[float] = None, greeks: bool = True) -> dict:
    """The holder's value and risk. The model's σ is fitted to `vols_bp`, the market's normal vol at each date still
    to come (coterminal_sigma), or given as `sigma`. vega: one basis point of every one of those vols with the model
    fitted again (of σ itself where σ was given), half of ±1bp. The curve's risk and theta hold σ. ir01: every zero rate up a
    basis point, as a swap's and a European's. theta: a day passes and the curve's forwards come true. European: the
    right to exercise on the expiry alone (on the first date still to come, once the expiry has passed)."""
    from pricing.swaption import swap_pay_dates
    pays = swap_pay_dates(start, end, pay_freq_y)
    ahead = [d for d in sorted(set(dates)) if d > asof]
    left = that_count(ahead, start, ([start] + list(pays))[-2])
    if not left:
        raise ValueError("every exercise date has passed")

    def solve(c, s, day=0):
        p = lambda t: float(c.df(asof + timedelta(days=int(round(t * YEAR))))) if t > 0 else 1.0          # noqa: E731
        shift = day / YEAR
        q = (lambda t: p(t + shift) / p(shift)) if day else p
        ex = [((d - asof).days / YEAR - shift, [(w, [(T - shift, sg) for T, sg in b]) for w, b in payer_terms(start, pays, strike, d, asof)]) for d in left]
        return Bermudan([e for e in ex if e[0] > 0], is_payer, a, s, q)
    fit = None
    sigma_at = lambda bump: sigma + bump / 1e4                                                       # noqa: E731
    if sigma is None:
        if vols_bp is None or len(vols_bp) != len(ahead):
            raise ValueError("a vol for each exercise date still to come")
        vols_bp = [v for d, v in zip(ahead, vols_bp) if d in left]
        sigma_at = lambda bump: coterminal_sigma(a, start, end, left, [max(x + bump, 0.01) for x in vols_bp], curve, asof, pay_freq_y)["sigma"]      # noqa: E731
        fit = coterminal_sigma(a, start, end, left, vols_bp, curve, asof, pay_freq_y)
        sigma = fit["sigma"]
    base = solve(curve, sigma)
    v = base.npv()
    out = {"npv": notional * v, "european_npv": notional * base.european(left.index(expiry) if expiry in left else 0), "exercise_dates": left, "pay_dates": pays,
           "sigma": sigma, "fit": fit["fit"] if fit else None}
    out["early_exercise_premium"] = out["npv"] - out["european_npv"]
    if greeks:
        out["vega"] = notional * (solve(curve, sigma_at(1.0)).npv() - solve(curve, max(sigma_at(-1.0), 1e-6)).npv()) / 2.0
        out["ir01"] = notional * (solve(curve.shifted(1.0), sigma).npv() - v)
        out["theta"] = notional * (solve(curve, sigma, 1).npv() - v) if (left[-1] - asof).days > 1 else -out["npv"]
    return out
