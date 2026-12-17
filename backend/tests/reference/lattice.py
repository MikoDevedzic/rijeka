"""A Hull-White lattice and the XVA charges from their definitions, written for the checks and used by nothing else.

The engine values a Bermudan by quadrature on closed-form bonds and simulates its exposure. This is another route to
the same figures: a trinomial tree on which the curve is fitted by forward induction, a swap is the roll-back of its
own cash flows (no bond formula anywhere), the holder decides node by node, and the probability of having exercised
on each date is carried forward through the tree, so an expected exposure is a sum and not a simulation."""
from __future__ import annotations

import math

import numpy as np

from tests.cds_by_hand import hazard


class Lattice:
    def __init__(self, a: float, sigma: float, p0, years: int, per_year: int = 48, year: float = 1.0):
        """`year`: how long one of the lattice's years is on the clock `p0` is read on (365.25/365 on an ACT/365 clock)."""
        self.a, self.sigma = a, sigma
        self.n, self.dt, self.per_year = years * per_year, year / per_year, per_year
        dx = sigma * math.sqrt(3 * self.dt)
        J = min(int(math.ceil(0.184 / (a * self.dt))), self.n)
        self.J, j = J, np.arange(-J, J + 1)
        m = -a * j * self.dt                                       # the drift in nodes over one step
        k = np.clip(j, -J + 1, J - 1)                              # the middle branch: pulled in at the edges
        e = j + m - k
        self.k, self.p = k + J, (1 / 6 + (e * e + e) / 2, 2 / 3 - e * e, 1 / 6 + (e * e - e) / 2)
        q = np.zeros(2 * J + 1); q[J] = 1.0
        self.q, self.df = [q], []
        for i in range(self.n):
            alpha = math.log(float(q @ np.exp(-j * dx * self.dt)) / p0((i + 1) * self.dt)) / self.dt
            self.df.append(np.exp(-(alpha + j * dx) * self.dt))
            q = self.forward(i, q); self.q.append(q)

    def back(self, i: int, v):
        up, mid, dn = self.p
        return self.df[i] * (up * v[self.k + 1] + mid * v[self.k] + dn * v[self.k - 1])

    def forward(self, i: int, q, discount: bool = True):
        """State prices one step on (what a payment at the next step in each node is worth today), or, undiscounted,
        the probabilities."""
        out, w = np.zeros_like(q), q * self.df[i] if discount else q
        for p, s in zip(self.p, (1, 0, -1)):
            np.add.at(out, self.k + s, w * p)
        return out

    def bermudan(self, K: float, taus, first: int, last: int, payer: bool, exercise_years, margin_period: float = 0.04) -> dict:
        """Yearly swap from year `first` to year `last` (`taus`, the accrual of each year), exercisable on
        `exercise_years`. Returns today's value (`npv`) and, for each whole year just after its payment and exercise:
        the discounted expected positive and negative exposure (`epe`, `ene`), the expected value undiscounted
        (`mean`), the state price of exercising then (`exercised`), and the 99th percentile fall of the value over the
        margin period that ends there, about its mean (`im_post`), and the 99th percentile rise (`im_call`)."""
        s, py, nodes = (1.0 if payer else -1.0), self.per_year, 2 * self.J + 1
        cb, swap = np.full(nodes, 1.0 + K * taus[-1]), {last: np.zeros(nodes)}     # after its last payment: nothing
        for i in range(last * py - 1, first * py - 1, -1):
            cb = self.back(i, cb)
            if i % py == 0:
                swap[i // py] = s * (1.0 - cb)                     # floating worth par on a reset date
                if i // py > first:
                    cb = cb + K * taus[i // py - first - 1]
        end = max(exercise_years)
        v, held, take = np.zeros(nodes), {}, {}
        for i in range(end * py, -1, -1):
            v = self.back(i, v) if i < end * py else v
            if i % py == 0:
                y = i // py
                held[y] = v                                        # the value to one who did not exercise
                if y in exercise_years:
                    gain = swap[y] - np.maximum(v, 0.0)
                    # the share of the node's width on the exercise side, so the boundary does not jump by a node
                    take[y] = np.clip(0.5 + gain / np.maximum(np.abs(np.gradient(gain)), 1e-12), 0.0, 1.0)
                    v = np.maximum(v, np.maximum(swap[y], 0.0))
        out = {"npv": float(v[self.J]), "epe": {}, "ene": {}, "mean": {}, "exercised": {}, "im_post": {}, "im_call": {}}
        # [state prices, probabilities] of the option still held and of the swap taken
        alive, gone = [self.q[0].copy(), self.q[0].copy()], [np.zeros(nodes), np.zeros(nodes)]
        x = np.arange(-self.J, self.J + 1) * self.sigma * math.sqrt(3 * self.dt)
        back_by = max(int(round(margin_period * py)), 1)
        before = None
        for i in range(1, last * py + 1):
            if i % py == py - back_by:
                before = (alive[1].copy(), gone[1].copy())
            alive = [self.forward(i - 1, alive[0]), self.forward(i - 1, alive[1], discount=False)]
            gone = [self.forward(i - 1, gone[0]), self.forward(i - 1, gone[1], discount=False)]
            if i % py:
                continue
            y = i // py
            d, h = swap.get(y, np.zeros(nodes)), held.get(y, np.zeros(nodes))
            out["im_post"][y], out["im_call"][y] = self._moves(x, before, np.maximum(h, np.maximum(d, 0.0)) if y in take else h, d, i, back_by)
            if y in take:
                out["exercised"][y] = float((alive[0] * take[y]).sum())
                gone = [g + a * take[y] for g, a in zip(gone, alive)]
                alive = [a * (1.0 - take[y]) for a in alive]
            out["epe"][y] = float(gone[0] @ np.maximum(d, 0.0) + alive[0] @ np.maximum(h, 0.0))
            out["ene"][y] = float(gone[0] @ np.minimum(d, 0.0) + alive[0] @ np.minimum(h, 0.0))
            out["mean"][y] = float(gone[1] @ d + alive[1] @ h)
        return out

    def _moves(self, x, before, v_held, v_taken, i: int, back_by: int) -> tuple[float, float]:
        """The 99th percentile fall and rise over the margin period to step i, the period's own payments left out of both
        ends. From each node a period back the state moves to a normal with the model's own mean and variance."""
        d = back_by * self.dt
        z = np.linspace(-6.0, 6.0, 1201)             # an even, fine grid: a percentile is read off the points themselves,
        w = np.exp(-0.5 * z * z)                     # and a quadrature's 81 stood a third of a deviation apart in the tail
        w = w / w.sum()
        move, prob = [], []
        for p, v in zip(before, (v_held, v_taken)):
            then = v
            for k in range(i - 1, i - back_by - 1, -1):
                then = self.back(k, then)
            live = p > 1e-9
            to = x[live, None] * math.exp(-self.a * d) + self.sigma * math.sqrt(-math.expm1(-2 * self.a * d) / (2 * self.a)) * z[None, :]
            move.append((np.interp(to, x, v) - then[live, None]).ravel())
            prob.append((p[live, None] * w[None, :]).ravel())
        m, p = np.concatenate(move), np.concatenate(prob)
        p = p / p.sum()
        move = m - p @ m
        order = np.argsort(move)
        sums = np.cumsum(p[order])
        return -float(move[order][np.searchsorted(sums, 0.01)]), float(move[order][np.searchsorted(sums, 0.99)])


def charges(epe, ene, dt: float, *, cp: float, own: float, ftp: float, lgd: float = 0.6, own_lgd: float = 0.6, rate: float = 0.0) -> dict:
    """CVA, DVA, FCA and FBA from DISCOUNTED expected exposures at the end of each step, flat spreads (decimals):
    each default probability times the other party's survival at the step's middle; funding while both are alive."""
    t = np.arange(len(epe) + 1) * dt
    qc, qo = np.exp(-hazard(cp * 1e4, lgd, rate=rate) * t), np.exp(-hazard(own * 1e4, own_lgd, rate=rate) * t)
    epe, ene = np.asarray(epe), -np.asarray(ene)
    alive = (qc[:-1] * qo[:-1] + qc[1:] * qo[1:]) / 2
    return {"cva": -lgd * float(np.sum(epe * -np.diff(qc) * (qo[:-1] + qo[1:]) / 2)), "dva": own_lgd * float(np.sum(ene * -np.diff(qo) * (qc[:-1] + qc[1:]) / 2)),
            "fca": -ftp * dt * float(np.sum(epe * alive)), "fba": max(ftp - own_lgd * hazard(own * 1e4, own_lgd, rate=rate), 0.0) * dt * float(np.sum(ene * alive))}
