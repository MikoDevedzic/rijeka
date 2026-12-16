"""A cap, a floor and a swap under Hull-White in continuous time: written apart from the engine, to stand beside its
paths (ccr/options.py, ccr/valuation.py) and the margin it reads from them.

The engine keeps a rate on monthly dates and lets a period's growth run at the bond seen at the start of each step.
Here the short rate r = α(t) + x is never put on a grid: x and its integral I are drawn together, exactly, from one
date that matters to the next, so what a unit grows to is exp(∫r) itself. A period's caplet is the Black formula on
that growth with the variance of ∫r, in closed form. Nothing is taken from the engine but today's curve.

  x' = x e^(−ad) + e₁,  I' = I + x B(d) + e₂,  B(d) = (1 − e^(−ad))/a
  Var e₁ = σ²(1 − e^(−2ad))/2a,  Var e₂ = V(d) = σ²/a² (d − 2B + (1 − e^(−2ad))/2a),  Cov = σ²B²/2
  ∫α over (0, t) = −ln P(0,t) + V(t)/2,  P(t,T) = P(0,T)/P(0,t) · exp(−B x + ½(V(T−t) − V(T) + V(t)))"""
from __future__ import annotations

import math

import numpy as np
from scipy.special import ndtr


class CapSimulation:
    """`periods` is [(start, end, payment, accrual)] in years, the starts in order; `p0` today's curve."""

    def __init__(self, a: float, sigma: float, p0, periods: list, n: int = 200_000, seed: int = 11):
        self.a, self.s, self.p0, self.periods, self.n = a, sigma, p0, periods, n
        self.rng = np.random.default_rng(seed)

    def B(self, d):
        return (1.0 - math.exp(-self.a * d)) / self.a

    def V(self, d):
        return self.s ** 2 / self.a ** 2 * (d - 2.0 * self.B(d) + (1.0 - math.exp(-2.0 * self.a * d)) / (2.0 * self.a))

    def bond(self, t, x, T):
        return self.p0(T) / self.p0(t) * np.exp(-self.B(T - t) * x + 0.5 * (self.V(T - t) - self.V(T) + self.V(t)))

    def walk(self, times):
        """{t: (x, ln of what a unit has grown to since today)} at each of `times`."""
        x, i, at, out = np.zeros(self.n), np.zeros(self.n), 0.0, {0.0: (np.zeros(self.n), np.zeros(self.n))}
        for t in sorted(set(times)):
            d = t - at
            if d > 0:
                z, w = self.rng.standard_normal((2, self.n))
                s1 = self.s * math.sqrt((1.0 - math.exp(-2.0 * self.a * d)) / (2.0 * self.a))
                c = self.s ** 2 * self.B(d) ** 2 / 2.0 / s1
                i = i + x * self.B(d) + c * z + math.sqrt(max(self.V(d) - c * c, 0.0)) * w
                x = x * math.exp(-self.a * d) + s1 * z
            at = t
            out[t] = (x, i - math.log(self.p0(t)) + 0.5 * self.V(t))
        return out

    def _black(self, m, strike, v, call):
        s = 1.0 if call else -1.0
        d = (np.log(m / strike) + 0.5 * v * v) / v
        return s * (m * ndtr(s * d) - strike * ndtr(s * (d - v)))

    def worth(self, states, t, kind: str, K: float):
        """(value at t of the periods not yet paid, cash the paid ones have paid by t), per unit: a bought 'CAP' or
        'FLOOR', or a 'SWAP' paying K and receiving the growth."""
        x, g = states[t]
        value, cash = np.zeros(self.n), np.zeros(self.n)
        for s, e, p, tau in self.periods:
            X = 1.0 + K * tau
            payoff = (lambda G: G - X) if kind == "SWAP" else (lambda G: np.maximum(G - X, 0.0)) if kind == "CAP" else (lambda G: np.maximum(X - G, 0.0))     # noqa: E731, B023
            if e <= t:
                paid = payoff(np.exp(states[e][1] - states[s][1]))
                if p <= t:
                    cash += paid
                else:
                    value += paid * self.bond(t, x, p)
                continue
            begun = s <= t
            m = (np.exp(g - states[s][1]) if begun else self.bond(t, x, s)) / self.bond(t, x, e)
            if kind == "SWAP":
                unit = m - X
            else:
                var = self.V(e - t) if begun else self.V(e - s) + self.B(e - s) ** 2 * self.s ** 2 * (1.0 - math.exp(-2.0 * self.a * (s - t))) / (2.0 * self.a)
                unit = self._black(m, X, math.sqrt(var), kind == "CAP")
            value += unit * self.bond(t, x, p)
        return value, cash

    def margin(self, dates, lag: float, position: list):
        """{date: (99th percentile fall, 99th percentile rise)} of value with its payments over `lag`, about the
        mean, for `position` = [(sign, kind, strike)]; and today's value."""
        ends = [x for s, e, _, _ in self.periods for x in (s, e)]
        times = [x for d in dates for x in (d - lag, d)]
        states = self.walk([x for x in ends + times if x <= max(times)])

        def whole(t):
            return sum(q * sum(self.worth(states, t, kind, K)) for q, kind, K in position)
        out = {}
        for d in dates:
            move = whole(d) - whole(d - lag)
            move = move - move.mean()
            out[d] = (-float(np.percentile(move, 1.0)), float(np.percentile(move, 99.0)))
        today = sum(q * float(self.worth({0.0: (np.zeros(self.n), np.zeros(self.n))}, 0.0, kind, K)[0][0]) for q, kind, K in position)
        return out, today
