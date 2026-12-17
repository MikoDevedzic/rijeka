"""Options on the exposure paths: caplets and floorlets embedded in a swap leg, and
European swaptions, valued on every path at every grid point.

Model, stated plainly. The paths carry a Hull-White state per currency, so at grid point
t_i every bond P(t_i, T) is known on every path and so are the forward rates and forward
swap rates. An option that has not fixed yet is valued with Bachelier (normal) on the
path's own forward, with today's ATM normal vol held flat for its remaining life: the
vol does not move along the path, which is the usual simplification in exposure engines
and is said on the page. A caplet that has fixed pays max(f_fix − K, 0)·τ·N on its payment
date, f_fix read from the path at its fixing; a swaption past expiry is the underlying
swap on the paths where it was in the money at expiry (physical settlement) and nothing
elsewhere. Sign: we are long an option we bought (a cap on a leg we pay), short one we
sold. Vols: caplets use the cap vol table's ATM flat vol by cap tenor (85bp desk default when
there is none), and the item says which. A swaption before expiry is valued at the normal vol
the paths' own Hull-White model implies for it (hw_implied_vol), so the value before expiry and
the exercise at expiry are one model; the market {CCY}_SWVOL_ATM quote is reported beside it."""
from __future__ import annotations

import logging
import math
from datetime import date
from typing import Any, Optional

import numpy as np

from ccr.calibration import CURVE_OF
from ccr.simulate import Paths, bond, bond_at, growth

log = logging.getLogger("rijeka.ccr")
DEFAULT_VOL_BP = 85.0
ON_POINT_DAYS = 5         # swaption_vol_point: how near a quoted expiry or tenor is on it (a calendar year is 365 to 368 days)
SWAPTIONS = ("IR_SWAPTION", "SWAPTION")
# a cap, a floor and a collar: one floating leg with no participation in the rate and the options on it (valued as
# that leg is: its caplets and floorlets, value_caplets)
CAPS = ("IR_CAP", "IR_FLOOR", "IR_COLLAR", "INTEREST_RATE_CAP", "INTEREST_RATE_FLOOR", "INTEREST_RATE_COLLAR")


def _years(asof: date, d: date) -> float:
    return (d - asof).days / 365.0


def bachelier(F: np.ndarray, K: float, T: float, sigma: float, call: bool) -> np.ndarray:
    """Normal option value per unit of annuity, vectorised over paths. T years, sigma decimal/yr."""
    F = np.asarray(F, dtype=float)
    if T <= 0 or sigma * math.sqrt(max(T, 0.0)) < 1e-12:
        return np.maximum(F - K, 0.0) if call else np.maximum(K - F, 0.0)
    sT = sigma * math.sqrt(T)
    d = (F - K) / sT
    from scipy.stats import norm
    c = sT * (d * norm.cdf(d) + norm.pdf(d))
    return c if call else c - (F - K)


# ── vols from the desk's market ──────────────────────────────────────────────
def _parse_axb(t: str) -> Optional[tuple[float, float]]:
    try:
        a, b = str(t).upper().replace(" ", "").split("X")
        return float(a.rstrip("Y")), float(b.rstrip("Y"))
    except Exception:              # noqa: BLE001
        return None


def swaption_vol_point(mkt, ccy: str, expiry_y: float, tenor_y: float) -> dict:
    """The ATM normal vol the desk's market gives a swaption of this expiry and tenor, and where it came from:
    {vol_bp, tier, point, held, source, asof}.

    Read off the {CCY}_SWVOL_ATM grid between its points (since 17 December 2026): along the swap's tenor on the
    straight line of the vols, then along the expiry on the straight line of the total variance, vol^2 x expiry, which
    is the vol that keeps the rate's variance growing evenly between two quoted expiries. Outside the grid the edge is
    held flat. Until then the nearest point was read whole: an option of a year and five months took the one-year vol
    and one of a year and a half the two-year, so a booked option jumped by the step between two points (4.6 bp on
    the demo's surface) on the day it aged past the middle.

    `tier`: QUOTED on a grid point, whose vol it then is exactly; INTERP between points or beyond them; DEFAULT when the
    currency has no surface and the desk's default stands in (85 bp). "On a point" is within ON_POINT_DAYS of it on both
    axes: a one-year expiry by the calendar is 365 to 368 days over 365 and is the one-year quote on every trade date.
    `point` names it: "1Yx5Y", or the points either side, "1Y-2Yx5Y"; `held` is true beyond an edge. One rule for the
    ticket's default, the booked option's revaluation (pnl/valuation.py), the Bermudan's fit and the reported market vol
    of the exposure run (ccr/valuation.py)."""
    cid = f"{ccy}_SWVOL_ATM"
    q = mkt.quotes(cid) if mkt is not None else None
    grid: dict[float, dict[float, float]] = {}                  # expiry: {tenor: vol}; a row may miss a tenor
    for x in q or []:
        p = _parse_axb(x.get("tenor")); r = x.get("rate")
        if p is not None and r is not None:
            grid.setdefault(p[0], {})[p[1]] = float(r)
    if not grid:
        return {"vol_bp": DEFAULT_VOL_BP, "tier": "DEFAULT", "point": None, "held": False, "asof": None,
                "source": "desk default (no ATM swaption surface)"}
    asof = None
    try:
        asof = mkt.snapshot_date(cid)
    except Exception:              # noqa: BLE001
        asof = None
    (e0, e1, we, held_e) = _between(sorted(grid), expiry_y)
    ends, tenors, held = [], [], held_e
    for e in (e0, e1):
        t0, t1, wt, held_t = _between(sorted(grid[e]), tenor_y)
        ends.append(grid[e][t0] + wt * (grid[e][t1] - grid[e][t0]))
        tenors += [t0, t1]
        held = held or held_t
    if e0 == e1:
        vol = ends[0]
    else:                                                       # in expiry: the total variance on the line
        T = e0 + we * (e1 - e0)
        vol = math.sqrt(((1.0 - we) * ends[0] ** 2 * e0 + we * ends[1] ** 2 * e1) / T)
    g = lambda lo, hi: f"{lo:g}Y" if lo == hi else f"{lo:g}Y-{hi:g}Y"         # noqa: E731
    on = e0 == e1 and len(set(tenors)) == 1 and not held
    return {"vol_bp": vol, "tier": "QUOTED" if on else "INTERP", "point": f"{g(e0, e1)}x{g(min(tenors), max(tenors))}", "held": held,
            "asof": asof.isoformat() if asof is not None else None, "source": f"{ccy}_SWVOL_ATM" + ("" if on else " interpolated")}


def _between(axis: list[float], y: float) -> tuple[float, float, float, bool]:
    """The two quoted values either side of `y`, how far between them it lies, and whether it is beyond the axis's end
    (then both are the end). Within ON_POINT_DAYS of a quote it is the quote."""
    near = min(axis, key=lambda a: abs(a - y))
    if abs(near - y) * 365.0 <= ON_POINT_DAYS + 1e-6:
        return near, near, 0.0, False
    if y <= axis[0] or y >= axis[-1]:
        end = axis[0] if y <= axis[0] else axis[-1]
        return end, end, 0.0, True
    lo, hi = max(a for a in axis if a < y), min(a for a in axis if a > y)
    return lo, hi, (y - lo) / (hi - lo), False


def swaption_vol_bp(mkt, ccy: str, expiry_y: float, tenor_y: float) -> tuple[float, str]:
    """The ATM normal vol of {CCY}_SWVOL_ATM at this expiry and tenor, in bp, and its source (swaption_vol_point's)."""
    p = swaption_vol_point(mkt, ccy, expiry_y, tenor_y)
    return p["vol_bp"], p["source"]


def cap_vol_bp(db, uid: str, tenor_y: float) -> tuple[float, str]:
    """The at-the-money flat vol of a cap of this length from the cap vol table, in bp: on the straight line between two
    quoted maturities and flat beyond them, as the pricer reads it (pricing.cap_floor.lookup_cap_vol)."""
    try:
        from sqlalchemy import text
        rows = db.execute(text("SELECT cap_tenor_y, flat_vol_bp FROM cap_vol_surface WHERE user_id = :u AND is_atm "
                               "AND valuation_date = (SELECT max(valuation_date) FROM cap_vol_surface WHERE user_id = :u AND is_atm)"), {"u": str(uid)}).all()
    except Exception as e:            # noqa: BLE001
        log.debug("cap vol lookup failed: %s", e)
        try:
            db.rollback()
        except Exception:
            pass
        rows = []
    if not rows:
        return DEFAULT_VOL_BP, "desk default (no cap vol surface)"
    quoted = {float(r.cap_tenor_y): float(r.flat_vol_bp) for r in rows}
    lo, hi, w, _ = _between(sorted(quoted), tenor_y)
    return quoted[lo] + w * (quoted[hi] - quoted[lo]), f"cap vol surface {lo:g}Y" + (f" to {hi:g}Y" if hi != lo else "") + " ATM"


# ── embedded caps and floors on a swap leg ──────────────────────────────────
def caplets_of(leg: dict, sched: list, trade_direction_sign: float, vol_bp: float, vol_source: str) -> list[dict]:
    """The caplets/floorlets a float leg carries, from embedded_options (or the legacy cap_rate /
    floor_rate columns). Each: {type, K, sign, N, periods: [(start, end, pay, τ)]}."""
    out = []
    N = float(leg.get("notional") or 0.0)
    pays = str(leg.get("direction", "")).upper().startswith("PAY")
    entries = list(leg.get("embedded_options") or [])
    if not entries:
        if leg.get("cap_rate") is not None:
            entries.append({"type": "CAP", "default_strike": leg["cap_rate"]})
        if leg.get("floor_rate") is not None:
            entries.append({"type": "FLOOR", "default_strike": leg["floor_rate"]})
    for e in entries:
        kind = str(e.get("type", "")).upper()
        if kind not in ("CAP", "FLOOR"):
            continue
        K = e.get("default_strike")
        if K is None and e.get("strike_schedule"):
            K = (e["strike_schedule"][0] or {}).get("strike")
        if K is None:
            continue
        K = float(K)
        if K > 1.0:                      # percent on the wire
            K /= 100.0
        d = str(e.get("direction", "")).upper()
        # a cap on a leg we pay protects us (long); on a leg we receive it caps what we get (short)
        sign = 1.0 if d == "BUY" else -1.0 if d == "SELL" else (1.0 if pays else -1.0)
        out.append({"type": kind, "K": K, "sign": sign, "N": N, "periods": list(sched), "vol": vol_bp / 1e4, "vol_source": vol_source})
    return out


# A caplet on a compounded overnight rate pays N·max(G − 1 − τK, 0) after its period, G being what one unit placed at
# the period's start has grown to by its end. On the paths that growth is a product of the grid's own bonds
# (ccr.simulate.growth), each an exponential of the factor at its grid date, so the logarithm of G is a sum of the
# factor's values at grid dates and, seen from an earlier grid date, is normal. Its mean under the measure of the
# period's end is fixed by the bonds on the path; its variance is known in closed form. The caplet is therefore the
# Black formula on the growth factor, exact in the paths' own model: the value before a period, during it and at its
# end are one calculation, the value discounted along the path is a martingale, and expected exposure does not step
# when a period fixes. (Until 0.60.0 a caplet was Bachelier on the path's forward at the market's at-the-money cap vol
# until the period's START, and from then the payoff of that forward: a rate fixed in advance, where the product
# fixes in arrears, and a vol that was not the paths' own, so the value stepped at each fixing by the ratio of the two
# vols. A cap, a floor and a collar were not valued on the paths at all.)

def _growth_weights(paths: Paths, key: str, a_t: float, b_t: float) -> dict[int, float]:
    """ln G(a, b) = constant + Σ_k w_k·x_k over grid dates k: the weights, as ccr.simulate.growth builds the growth
    (from a to the next grid date and from the last grid date to b at the bond seen on the grid date before; whole
    steps on the account)."""
    f = paths.calib.factors[key]
    a = max(f.a, 1e-4)
    B = lambda tau: (1.0 - math.exp(-a * max(tau, 0.0))) / a
    t = paths.t
    last = len(t) - 1
    ja = min(int(np.searchsorted(t, a_t + 1e-12, side="right") - 1), last)
    jb = min(int(np.searchsorted(t, b_t + 1e-12, side="right") - 1), last)
    if ja == jb:
        return {ja: B(b_t - float(t[ja])) - B(a_t - float(t[ja]))}
    w = {ja: B(float(t[ja + 1]) - float(t[ja])) - B(a_t - float(t[ja]))}
    for k in range(ja + 1, jb):
        w[k] = B(float(t[k + 1]) - float(t[k]))
    if b_t > float(t[jb]) + 1e-12:
        w[jb] = w.get(jb, 0.0) + B(b_t - float(t[jb]))
    return w


def growth_variance(paths: Paths, key: str, i: int, a_t: float, b_t: float, at: Optional[float] = None) -> float:
    """The variance of ln G(a, b), seen from grid date i (a ≥ t_i): Σ_j Σ_k w_j·w_k·Cov(x_j, x_k | x_i) over the grid
    dates after i, with Cov(x_j, x_k | x_i) = σ²/(2a)·e^(−a(t_k − t_j))·(1 − e^(−2a(t_j − t_i))) for i < j ≤ k: the factor
    is stepped exactly (ccr.simulate), so this is the model's own figure, not an approximation of it. With `at` it is
    seen from that time inside the step that ends at grid date i: the dates still to come are i and those after it."""
    f = paths.calib.factors[key]
    a, sig = max(f.a, 1e-4), max(f.sigma, 1e-6)
    t = paths.t
    t_i = float(t[i]) if at is None else float(at)
    w = {k: v for k, v in _growth_weights(paths, key, a_t, b_t).items() if (k > i if at is None else float(t[k]) > t_i + 1e-12)}
    ks = sorted(w)
    var = 0.0
    for j in ks:
        vj = sig * sig / (2.0 * a) * (1.0 - math.exp(-2.0 * a * (float(t[j]) - t_i)))
        tail = sum(w[k] * math.exp(-a * (float(t[k]) - float(t[j]))) for k in ks if k > j)
        var += vj * w[j] * (w[j] + 2.0 * tail)
    return max(var, 0.0)


def black_on_growth(M: np.ndarray, X: float, v: float, call: bool) -> np.ndarray:
    """E[max(G − X, 0)] (a call) or E[max(X − G, 0)] for a lognormal G of mean M and log-variance v², per unit, on
    every path. With no variance left it is the payoff of M."""
    M = np.maximum(np.asarray(M, dtype=float), 1e-12)
    if v < 1e-10:
        return np.maximum(M - X, 0.0) if call else np.maximum(X - M, 0.0)
    from scipy.stats import norm
    d1 = (np.log(M / X) + 0.5 * v * v) / v
    d2 = d1 - v
    return M * norm.cdf(d1) - X * norm.cdf(d2) if call else X * norm.cdf(-d2) - M * norm.cdf(-d1)


def period_growth(paths: Paths, key: str, Ts: float, Te: float) -> np.ndarray:
    """What a unit grows to over a whole period, on every path: asked at every date after the period's end and again
    for what it pays, so it is worked out once for a path set and kept on it."""
    kept = paths.__dict__.setdefault("_period_growth", {})
    k = (key, round(Ts, 9), round(Te, 9))
    if k not in kept:
        kept[k] = growth(paths, key, Ts, Te)
    return kept[k]


def _caplet_periods(item: dict, paths: Paths, i: int, at: Optional[float] = None):
    """Each period of each caplet strip still to be paid at grid date i (or at the time `at`): (strip, start, end, pay in years, τ, state),
    state 'ENDED' (its amount is known on the path, waiting for its payment date) or 'OPEN'."""
    asof = paths.grid[0]; t_i = float(paths.t[i]) if at is None else float(at)
    for c in item.get("caplets") or []:
        for (ps, pe, pay, tau) in c["periods"]:
            Tp = _years(asof, pay)
            if Tp <= t_i + 1e-9 or tau <= 0:
                continue
            Ts, Te = _years(asof, ps), _years(asof, pe)
            yield c, Ts, Te, Tp, tau, ("ENDED" if Te <= t_i + 1e-9 else "OPEN")


def value_caplets(item: dict, paths: Paths, i: int, fx_to_usd: dict[str, float], at: Optional[float] = None, x: Optional[np.ndarray] = None) -> np.ndarray:
    """The item's caps and floors at grid date i, from our side, in USD: every period not yet paid.
      ended, waiting for its payment date   N·max(G(s, e) − X, 0)·P(t, p), the growth the path has realised
      running                               N·P(t, p)·Black(G(s, t)/P(t, e), X, v), v² the variance of ln G(t, e)
      not begun                             N·P(t, p)·Black(P(t, s)/P(t, e), X, v), v² the variance of ln G(s, e)
    with X = 1 + τK, and a floor the put. A payment after the period's end is discounted to its date as a swap's
    floating coupon is (value_swap): the two days' convexity is not in it. With `at` (years from as-of) and the rate's
    state `x` there, the value is at that time inside the step that ends at i: a margin period back (valuation.lagged_set)."""
    key = f"RATES:{CURVE_OF.get(item['ccy'], item['ccy'] + '_OIS')}"
    t_i = float(paths.t[i]) if at is None else float(at)
    P = (lambda T: bond(paths, key, i, T)) if at is None else (lambda T: bond_at(paths, key, t_i, x, T))       # noqa: E731
    v = np.zeros(paths.n_paths)
    # kept on the path set itself, which owns the model's parameters and the grid: it goes when the paths go (kept
    # on the item under the paths' id, another path set given that id later would have read this one's figure)
    seen = paths.__dict__.setdefault("_growth_var", {})
    for c, Ts, Te, Tp, tau, state in _caplet_periods(item, paths, i, at):
        call = c["type"] == "CAP"
        X = 1.0 + tau * c["K"]
        dfp = P(Tp)
        if state == "ENDED":
            G = period_growth(paths, key, Ts, Te)
            unit = np.maximum(G - X, 0.0) if call else np.maximum(X - G, 0.0)
        else:
            begun = Ts <= t_i + 1e-9
            M = (growth(paths, key, Ts, t_i) if begun else P(Ts)) / P(Te)
            k = (key, round(t_i, 9), round(Ts, 9), round(Te, 9))
            if k not in seen:
                seen[k] = math.sqrt(growth_variance(paths, key, i, max(Ts, t_i), Te, at))
            unit = black_on_growth(M, X, seen[k], call)
        v = v + c["sign"] * c["N"] * dfp * unit
    return v * fx_to_usd.get(item["ccy"], 1.0)


def caplet_flows(item: dict, paths: Paths, fx_to_usd: dict[str, float], lag_y: Optional[float] = None) -> np.ndarray:
    """What the item's caps and floors pay us in (t_{i−1}, t_i] on each path, shape (paths, T+1), with the sign
    ccr.valuation.flows_per_step keeps: the jump the payment makes in our value, so a caplet we hold that pays us
    is negative. The amount is the path's own, N·max(G − X, 0). Until 0.60.0 a caplet's payment was in no flow, and a
    margined run read it as a market move. `lag_y` as in flows_per_step."""
    asof = paths.grid[0]
    key = f"RATES:{CURVE_OF.get(item['ccy'], item['ccy'] + '_OIS')}"
    out = np.zeros((paths.n_paths, len(paths.grid)))
    k = fx_to_usd.get(item["ccy"], 1.0)
    for c in item.get("caplets") or []:
        call = c["type"] == "CAP"
        for (ps, pe, pay, tau) in c["periods"]:
            tp = _years(asof, pay)
            if tp <= 0 or tau <= 0:
                continue
            step = next((i for i in range(1, len(paths.t)) if tp + (lag_y or 0.0) <= float(paths.t[i]) + 1e-9), None)
            if step is None:
                continue
            G = period_growth(paths, key, _years(asof, ps), _years(asof, pe))
            X = 1.0 + tau * c["K"]
            out[:, step] -= c["sign"] * c["N"] * (np.maximum(G - X, 0.0) if call else np.maximum(X - G, 0.0)) * k
    return out


def model_cap_vol_bp(c: dict, paths: Paths, ccy: str) -> Optional[float]:
    """The one normal vol, in bp, at which the ticket's pricer (Bachelier on each period's forward, at the ticket's
    option time, discounted from the payment date: pricing/cap_floor.py) gives the value the paths' own
    model gives this strip today. It is what the market's quote is set beside: the strip is valued on the paths at
    the model's variance, not at this number. None when it cannot be found (a strip with no time value)."""
    from scipy.optimize import brentq

    from pricing.cap_floor import option_time
    asof = paths.grid[0]
    key = f"RATES:{CURVE_OF.get(ccy, ccy + '_OIS')}"
    p0 = paths.p0[key]
    call = c["type"] == "CAP"
    rows, model = [], 0.0
    for (ps, pe, pay, tau) in c["periods"]:
        Ts, Te, Tp = _years(asof, ps), _years(asof, pe), _years(asof, pay)
        if Ts < -1e-9 or tau <= 0 or Tp <= 0:
            continue                                             # a period under way has no forward on today's curve alone
        F = (p0(Ts) / p0(Te) - 1.0) / tau
        rows.append((F, tau, p0(Tp), option_time(asof, ps, pe)))      # the ticket's own option time, by its own function
        v = math.sqrt(growth_variance(paths, key, 0, Ts, Te))
        model += float(black_on_growth(np.array([p0(Ts) / p0(Te)]), 1.0 + tau * c["K"], v, call)[0]) * p0(Tp)
    if not rows:
        return None
    strip = lambda s: sum(tau * df * float(bachelier(np.array([F]), c["K"], T, s, call)[0]) for (F, tau, df, T) in rows)
    try:
        if model <= strip(1e-7) + 1e-14:
            return None
        return float(brentq(lambda s: strip(s) - model, 1e-7, 0.10, xtol=1e-10)) * 1e4
    except Exception as e:              # noqa: BLE001
        log.debug("ccr: model cap vol: %s", e)
        return None


def cap_market_vol_bp(db, uid: str, asof: date, c: dict, p0, tenor_y: float) -> tuple[float, str]:
    """The vol the cap ticket prices this strip at: the cap surface at the strike's distance from the strip's own
    at-the-money forward and at its remaining life (pricing.cap_floor.lookup_cap_vol, as POST /api/price/cap reads
    it). Reported beside the model's; the paths do not use it."""
    from pricing.cap_floor import lookup_cap_vol
    try:
        # the read itself, not the cached one that swallows a failure: a statement that fails leaves the session's
        # transaction aborted, and the run goes on to use that session, so it is rolled back here as cap_vol_bp does
        from api.routes.pricer import _read_cap_surface
        rows = [dict(r) for r in _read_cap_surface(db, asof.isoformat(), str(uid))]
    except Exception as e:              # noqa: BLE001
        log.debug("cap surface: %s", e)
        try:
            db.rollback()
        except Exception:
            pass
        rows = []
    num = den = 0.0
    for (ps, pe, pay, tau) in c["periods"]:
        Ts, Te, Tp = _years(asof, ps), _years(asof, pe), _years(asof, pay)
        if Tp <= 0 or tau <= 0 or Ts < 0:
            continue
        F = (p0(Ts) / p0(Te) - 1.0) / tau
        num += F * tau * p0(Tp); den += tau * p0(Tp)
    atm = num / den if den > 1e-12 else c["K"]
    vol, tier = lookup_cap_vol(strike_rate=c["K"], atm_forward=atm, cap_tenor_y=tenor_y, surface_rows=rows, is_floor=c["type"] == "FLOOR")
    words = {"QUOTED": "cap surface, at a quote", "INTERP": "cap surface, read off its quotes", "FALLBACK": "desk default (no cap vol surface)"}
    return float(vol), words.get(tier, f"cap surface ({tier})")


# ── European swaptions ───────────────────────────────────────────────────────
def swaption_terms(trade, legs: list[dict], asof: date) -> dict[str, Any]:
    """expiry (date), strike (decimal), is_payer, from trade.terms with the legs as fallback."""
    t = dict(getattr(trade, "terms", None) or {})
    fixed = next((l for l in legs if str(l.get("leg_type", "")).upper() == "FIXED"), None)
    expiry = None
    for k in ("expiry_date", "option_expiry", "exercise_date"):
        if t.get(k):
            expiry = date.fromisoformat(str(t[k])[:10]); break
    if expiry is None and t.get("expiry_y") is not None:
        base = getattr(trade, "trade_date", None) or asof
        expiry = date.fromordinal(base.toordinal() + int(round(float(t["expiry_y"]) * 365.25)))
    if expiry is None and fixed and fixed.get("effective_date"):
        expiry = date.fromisoformat(str(fixed["effective_date"])[:10])          # forward start is the expiry
    K = t.get("strike")
    if K is None and fixed is not None:
        K = fixed.get("fixed_rate")
    K = float(K or 0.0)
    if K > 1.0:
        K /= 100.0
    if "is_payer" in t:
        is_payer = bool(t["is_payer"])
    elif t.get("direction"):
        is_payer = str(t["direction"]).upper().startswith("PAY")
    else:
        is_payer = bool(fixed and str(fixed.get("direction", "")).upper().startswith("PAY"))
    # bought (we hold the right) or sold; the ticket books terms.side since 2026-11, earlier bookings are long
    sign = -1.0 if str(t.get("side", "BUY")).upper() in ("SELL", "SHORT", "WRITE") else 1.0
    return {"expiry": expiry, "K": K, "is_payer": is_payer, "sign": sign}


def value_swaption(item: dict, paths: Paths, i: int, fx_to_usd: dict[str, float], swap_value, at: Optional[float] = None, x: Optional[np.ndarray] = None) -> np.ndarray:
    """swap_value(item, paths, j) values the underlying swap (struck at K) on the paths at grid j; the result
    is from our side: negative when we sold the option and the holder exercises against us. With `at` (years from
    as-of) and the rate's state `x` there, the value is at that time and not on the grid date, and swap_value too
    values the swap there (ccr.valuation.lagged_set)."""
    return float(item.get("sign", 1.0)) * _value_swaption_long(item, paths, i, fx_to_usd, swap_value, at, x)


def swaption_flows(item: dict, asof: date) -> dict:
    """The swap a swaption delivers, as its cash flows per unit of the option's notional, from the payer's side
    (floating received, fixed paid), in years from as-of:
      fixed     [(pay, tau·n)]                      a coupon of K·tau·n at `pay`
      floating  [(w, [(T, s), ...])]                products of bonds: a period [start, end] paid at `pay` is worth
                                                    P(start)·P(pay)/P(end) − P(pay), its spread s·tau·P(pay)
    n is the leg's notional over the option's. With the item's legs these are the swap ccr.valuation.value_swap
    delivers at the expiry: its own start date, each period's end, each payment date. An item without legs (a
    schedule of fixed coupons alone) has the floating leg of a par swap from its start to its last payment date,
    P(start) − P(last payment). A floating period that began before the expiry is read as beginning at it (the
    swaption's own legs are dated from the expiry on, so this is not reached by a ticket; value_swap would carry
    such a period's accrual). Kept on the item: an item is one trade on one valuation date."""
    got = item.get("_flows")
    if got is not None:
        return got
    T_exp = _years(asof, item["expiry"])
    N = float(item.get("N") or 1.0) or 1.0
    fixed, floating = [], []
    for lg, sched in item.get("legs") or []:
        n = float(lg.get("notional") or N) / N
        future = [(ps, pe, pay, tau) for (ps, pe, pay, tau) in sched if _years(asof, pay) > T_exp - 1e-9]
        if str(lg.get("leg_type", "")).upper() == "FIXED":
            fixed += [(_years(asof, pay), tau * n) for (_, _, pay, tau) in future]
            continue
        lev = (1.0 if lg.get("leverage") is None else float(lg.get("leverage"))) * n
        spread = float(lg.get("spread") or 0.0) * n
        for (ps, pe, pay, tau) in future:
            ts, te, tp = max(_years(asof, ps), T_exp), _years(asof, pe), _years(asof, pay)
            if abs(tp - te) <= 1e-12:
                floating += [(lev, [(ts, 1)]), (-lev, [(te, 1)])]
            else:
                floating += [(lev, [(ts, 1), (tp, 1), (te, -1)]), (-lev, [(tp, 1)])]
            if spread:
                floating.append((spread * tau, [(tp, 1)]))
    if not fixed:
        fixed = [(_years(asof, pay), tau) for (_, _, pay, tau) in item["fixed_sched"] if _years(asof, pay) > T_exp - 1e-9]
    if not floating and fixed:
        floating = [(1.0, [(_years(asof, item["start"]), 1)]), (-1.0, [(fixed[-1][0], 1)])]
    item["_flows"] = {"fixed": fixed, "floating": floating}
    return item["_flows"]


def _sum_of_bond_products(terms: list, P) -> Any:
    """Σ w·Π P(T)^s over (w, [(T, s), ...]); P(T) a number (today's curve) or a column of the paths."""
    total = 0.0
    for w, bonds in terms:
        v = w
        for T, sgn in bonds:
            v = v * P(T) if sgn > 0 else v / P(T)
        total = total + v
    return total


def hw_price(item: dict, paths: Paths) -> Optional[dict]:
    """The exact Hull-White price of the swaption on the paths' own model, per unit of notional, on the cash
    flows of the swap it delivers (pricing.bermudan_swaption.price_european_swaption_hw1f_terms with the factor's
    a, sigma and the curve the paths reproduce), with today's annuity A0 and forward F0 = floating leg / A0 on the
    same flows. None when there is nothing to price. Cached on the item per path set."""
    cache = item.setdefault("_hw_price", {})
    if id(paths) in cache:
        return cache[id(paths)]
    from pricing.bermudan_swaption import price_european_swaption_hw1f_terms
    asof = paths.grid[0]
    key = f"RATES:{CURVE_OF.get(item['ccy'], item['ccy'] + '_OIS')}"
    f = paths.calib.factors[key]
    a, sig = max(f.a, 1e-4), max(f.sigma, 1e-6)
    T_exp = _years(asof, item["expiry"])
    fl = swaption_flows(item, asof)
    out = None
    if fl["fixed"] and T_exp > 1e-6:
        p0 = paths.p0[key]
        A0 = sum(tau * p0(ty) for ty, tau in fl["fixed"])
        F0 = float(_sum_of_bond_products(fl["floating"], p0)) / max(A0, 1e-12)
        terms = [(-item["K"] * tau, [(ty, 1)]) for ty, tau in fl["fixed"]] + list(fl["floating"])
        try:
            out = {**price_european_swaption_hw1f_terms(terms, item["is_payer"], T_exp, a, sig, p0), "A0": A0, "F0": F0, "a": a, "sigma": sig, "T_exp": T_exp,
                   "n_fixed": len(fl["fixed"])}
            # the root as a level of the deviation x the paths carry (P(T_e, T) = exp(ln A − B·x), ccr.simulate.bond_at):
            # the level at which the longest bond has the price it has at the pricer's root
            from pricing.bermudan_swaption import hw1f_bond_price
            T_ref = max(T for _, bonds in terms for T, _ in bonds)
            Bx = (1 - math.exp(-a * (T_ref - T_exp))) / a
            lnA = (math.log(p0(T_ref) / p0(T_exp)) - Bx * (sig ** 2) / (2 * a * a) * (1 - math.exp(-a * T_exp)) ** 2
                   - (sig ** 2) / (4 * a) * Bx * Bx * (1 - math.exp(-2 * a * T_exp)))
            out["x_star"] = (lnA - math.log(hw1f_bond_price(a, sig, T_exp, T_ref, out["r_star"], p0))) / Bx
        except Exception as e:              # noqa: BLE001 — the caller keeps the market vol and says nothing new
            log.debug("ccr: HW price for %s: %s", item.get("trade", ""), e)
    cache[id(paths)] = out
    return out


def hw_implied_vol(item: dict, paths: Paths) -> float:
    """The normal vol (decimal) at which Bachelier on today's forward swap rate equals the exact Hull-White
    price of the swaption on the paths' own model (hw_price: the factor's a, sigma and the curve the paths
    reproduce, on the cash flows of the swap delivered). Valuing with it before expiry is consistent with
    exercising on the paths at expiry; with today's market vol instead, expected exposure stepped at expiry by the
    ratio of the two vols (13–25 % in the reference test) until 2026-11. Until 0.66.0 the price was of a par swap
    that starts at the expiry and ends on the last payment date, while the forward and the swap delivered on the
    paths start two business days later and end on the last period's end: the value before the expiry stood 1.2
    to 1.5 % above what the exercise on the paths gives (the model validator, 23 November 2026). Cached on the item
    per path set."""
    cache = item.setdefault("_hw_vol", {})
    if id(paths) in cache:
        return cache[id(paths)]
    from scipy.optimize import brentq
    vol = item["vol"]
    g = hw_price(item, paths)
    if g is not None:
        try:
            F0, T_exp = g["F0"], g["T_exp"]
            target = float(g["npv"]) / max(g["A0"], 1e-12)                 # per unit of annuity
            intrinsic = max(F0 - item["K"], 0.0) if item["is_payer"] else max(item["K"] - F0, 0.0)
            if target > intrinsic + 1e-12:
                vol = brentq(lambda s: float(bachelier(np.array([F0]), item["K"], T_exp, s, item["is_payer"])[0]) - target, 1e-6, 0.05, xtol=1e-9)
        except Exception as e:              # noqa: BLE001 — keep the market vol and say nothing new
            log.debug("ccr: HW implied vol for %s: %s", item.get("trade", ""), e)
    item["hw_vol_bp"] = vol * 1e4
    cache[id(paths)] = vol
    return vol


# ── Bermudan swaptions ───────────────────────────────────────────────────────
def delivered_legs(item: dict, ex: date) -> list:
    """The legs of the swap exercise on `ex` delivers: the periods that start on or after it (a start rolled up to a
    week before it counts as on it)."""
    from pricing.bermudan import ROLL_DAYS
    return [(lg, [p for p in sched if (p[0] - ex).days >= -ROLL_DAYS]) for lg, sched in item["legs"]]


def bermudan(item: dict, paths: Paths):
    """The option on the paths' own model (pricing.bermudan.Bermudan with the factor's a, sigma and the curve the
    paths reproduce), on the cash flows each exercise delivers. Kept on the item for the path set last asked about."""
    if item.get("_bermudan", (None, None))[0] is not paths:
        from pricing.bermudan import Bermudan
        asof = paths.grid[0]
        key = f"RATES:{CURVE_OF.get(item['ccy'], item['ccy'] + '_OIS')}"
        f = paths.calib.factors[key]
        ex = []
        for d in item["exercises"]:
            legs = delivered_legs(item, d)
            fixed = next((s for lg, s in legs if str(lg.get("leg_type", "")).upper() == "FIXED"), [])
            fl = swaption_flows({"expiry": d, "legs": legs, "N": item["N"], "K": item["K"], "fixed_sched": fixed, "start": fixed[0][0]}, asof)
            ex.append((_years(asof, d), [(-item["K"] * tau, [(ty, 1)]) for ty, tau in fl["fixed"]] + list(fl["floating"])))
        if item["expiry"] > asof:
            hw_implied_vol(item, paths)                        # the vol the paths' model gives the first date's European: reported
        item["_bermudan"] = (paths, Bermudan(ex, item["is_payer"], f.a, f.sigma, paths.p0[key]))
    return item["_bermudan"][1]


def bermudan_exercised(item: dict, paths: Paths) -> np.ndarray:
    """On every path, which exercise date the holder takes the swap on (an index into item["exercises"]), or -1. The
    holder compares the swap delivered with the value of holding on, at the state the path passes through on the
    exercise date itself, also when it falls inside a step (ccr.simulate.rate_between)."""
    if item.get("_taken", (None, None))[0] is not paths:
        from ccr.simulate import rate_between
        b = bermudan(item, paths)
        key = f"RATES:{CURVE_OF.get(item['ccy'], item['ccy'] + '_OIS')}"
        taken = np.full(paths.n_paths, -1)
        for j, t in enumerate(b.times):
            x = rate_between(paths, key, t)
            take = b.delivered(j, x)
            taken[(taken < 0) & (take > 0.0) & (take > b.hold(j, x))] = j
        item["_taken"] = (paths, taken)
    return item["_taken"][1]


def _value_bermudan_long(item: dict, paths: Paths, i: int, fx_to_usd: dict[str, float], swap_value, at: Optional[float] = None, x: Optional[np.ndarray] = None) -> np.ndarray:
    """The option while it is held, the swap it delivered from the exercise on. A path that has exercised more than
    once ago and one that exercised last hold the same swap as soon as the periods the later one left out are paid,
    so the swaps are valued together from there."""
    asof = paths.grid[0]; t_i = float(paths.t[i]) if at is None else float(at)
    b = bermudan(item, paths)
    taken = bermudan_exercised(item, paths)
    key = f"RATES:{CURVE_OF.get(item['ccy'], item['ccy'] + '_OIS')}"
    gone = [j for j, t in enumerate(b.times) if t <= t_i + 1e-9]
    ahead = len(gone)
    v = np.zeros(paths.n_paths)
    if ahead < len(b.times):
        held = (taken < 0) | (taken >= ahead)
        v = np.where(held, item["N"] * b.value(t_i, paths.x[key][:, i] if x is None else x, ahead) * fx_to_usd.get(item["ccy"], 1.0), 0.0)
    groups: dict[tuple, list] = {}
    for j in gone:
        legs = delivered_legs(item, item["exercises"][j])
        left = tuple(sum(1 for p in sched if _years(asof, p[2]) > t_i + 1e-9) for _lg, sched in legs)
        groups.setdefault(left, [legs, []])[1].append(j)
    for legs, js in groups.values():
        mask = np.isin(taken, js)
        if mask.any():
            v = np.where(mask, swap_value({**item, "legs": legs}, paths, i), v)
    return v


def _value_swaption_long(item: dict, paths: Paths, i: int, fx_to_usd: dict[str, float], swap_value, at: Optional[float] = None, x: Optional[np.ndarray] = None) -> np.ndarray:
    if item.get("exercises"):
        return _value_bermudan_long(item, paths, i, fx_to_usd, swap_value, at, x)
    asof = paths.grid[0]; t_i = float(paths.t[i]) if at is None else float(at)
    T_exp = _years(asof, item["expiry"])
    key = f"RATES:{CURVE_OF.get(item['ccy'], item['ccy'] + '_OIS')}"
    k = fx_to_usd.get(item["ccy"], 1.0)
    if t_i < T_exp - 1e-9:
        fl = swaption_flows(item, asof)
        if not fl["fixed"]:
            return np.zeros(paths.n_paths)
        seen: dict[float, np.ndarray] = {}
        P = lambda T: seen[T] if T in seen else seen.setdefault(T, bond(paths, key, i, T) if x is None else bond_at(paths, key, t_i, x, T))    # noqa: E731
        A = sum(tau * P(ty) for ty, tau in fl["fixed"])
        # the forward of the swap delivered: its floating leg over its annuity, on the path's bonds, so
        # N·A·(F − K) is that swap's value on the path and the option meets its own exercise at the expiry
        F = _sum_of_bond_products(fl["floating"], P) / np.maximum(A, 1e-12)
        return item["N"] * A * bachelier(F, item["K"], T_exp - t_i, hw_implied_vol(item, paths), item["is_payer"]) * k
    # at or after expiry: physical settlement on the paths that were in the money at expiry
    if at is not None:
        from ccr.valuation import value_swap                # the exercise is decided where it always is, at the expiry
        return np.where(exercised(item, paths, lambda it, p, j: value_swap(it, p, j, {})), swap_value(item, paths, i), 0.0)
    return np.where(exercised(item, paths, swap_value), swap_value(item, paths, i), 0.0)


def exercised(item: dict, paths: Paths, swap_value) -> np.ndarray:
    """The paths on which the swaption's holder takes the swap: those where the swap is worth having at the
    expiry. On a grid date that is swap_value(item, paths, that date). An expiry is seldom a grid date (the grid is
    monthly from the valuation date; a ticket's expiry rolls off a weekend two days in seven, and a booked trade's
    falls anywhere in a step): the swap is then valued at the expiry itself, from the rate's state inside the step
    (ccr.simulate.rate_between, ccr.valuation.value_swap with `at`). Until 0.66.0 the holder decided on the first
    grid date at or after the expiry, up to a month late, with a month more of the rate's variance: an option with
    a later expiry, worth more (2.5 % for one year, 14 % for three months, three days into a step). Kept on the
    item per path set; the cash flows of the exercised swap (valuation.flows_per_step) read the same answer."""
    cache = item.setdefault("_exercised", {})
    mask = cache.get(id(paths))
    if mask is None:
        T_exp = _years(paths.grid[0], item["expiry"])
        i_exp = min(j for j in range(len(paths.t)) if float(paths.t[j]) >= T_exp - 1e-9)
        if abs(float(paths.t[i_exp]) - T_exp) <= 1e-9 or T_exp <= 0.0:
            mask = swap_value(item, paths, i_exp) > 0.0
        else:
            from ccr.valuation import value_swap
            mask = value_swap(item, paths, i_exp, {}, at=T_exp) > 0.0
        cache[id(paths)] = mask
    return mask


# ── FX options ───────────────────────────────────────────────────────────────
KNOCKABLE = ("BARRIER", "DOUBLE_BARRIER", "TOUCH")


def _fx_option_state(item: dict, paths: Paths, i: int, flat_base: dict[str, float]) -> tuple:
    """(spot, r, r_base, vol, time left) the option is valued at on grid date i, before its expiry. As the pricer: the
    forward and the discount factor to settlement, spread over the time to expiry; the style formulas take scalar rates,
    the path mean of the implied continuous rates (rates are a small effect on an option next to spot and vol; the
    forward itself is per path through the spot). The vol: one, or per path off the surface."""
    asof = paths.grid[0]; t_i = float(paths.t[i])
    T_e, T_s = _years(asof, item["expiry"]), _years(asof, item["settle"])
    S = paths.s[f"SPOT:{item['pair']}"][:, i]
    dfq = bond(paths, f"RATES:{CURVE_OF.get(item['quote'], item['quote'] + '_OIS')}", i, T_s)
    bkey = f"RATES:{CURVE_OF.get(item['base'])}" if item["base"] in CURVE_OF else None
    dfb = bond(paths, bkey, i, T_s) if bkey and bkey in paths.x else np.full(paths.n_paths, math.exp(-flat_base.get(item["pair"], 0.0) * (T_s - t_i)))
    tau = T_e - t_i
    rq, rb = (float(np.mean(-np.log(np.maximum(df, 1e-12)) / tau)) for df in (dfq, dfb))
    if not item.get("pillars"):
        return S, rq, rb, item["vol"], tau
    # the surface's forward vol for the remaining life, the smile at each path's moneyness (sticky-delta);
    # until 2 November 2026 today's vol at the strike was held along the whole path
    from pricing.fx_vol import path_vols
    spec = item.get("spec")
    strike = item["K"] if spec is None else (spec.strike if spec.style != "TOUCH" else None)
    return S, rq, rb, path_vols(item["pillars"], t_i, T_e, S * np.exp((rq - rb) * tau), strike), tau


def american_exercise(item: dict, paths: Paths, flat_base: dict[str, float]) -> tuple[np.ndarray, np.ndarray]:
    """(the grid date each path's holder has exercised an American by, or the grid's length where never; the exercise value,
    per unit of base). The holder exercises where the path reaches the critical spot, on a grid date or between two
    (pricing.fx_exotic.exercise_in_step). Worked out once per item and path set."""
    cache = item.setdefault("_exercised", {})
    if id(paths) not in cache:
        from ccr.simulate import step_vol
        from pricing.fx_exotic import critical_on_paths, exercise_in_step
        T1 = len(paths.t)
        when, amount = np.full(paths.n_paths, T1), np.zeros(paths.n_paths)
        rng = np.random.default_rng([int(paths.seed), 0x616D6572])
        before = None
        for i in range(T1):
            if float(paths.t[i]) >= _years(paths.grid[0], item["expiry"]) - 1e-9:
                break
            S, rq, rb, sig, tau = _fx_option_state(item, paths, i, flat_base)
            crit = critical_on_paths(item["spec"], S, rq, rb, sig, tau)
            if before is not None:
                var = step_vol(paths, f"SPOT:{item['pair']}", i) ** 2 * float(paths.t[i] - paths.t[i - 1])
                done, paid = exercise_in_step(item["spec"], *before, S, crit, var, rng.random(paths.n_paths))
                now = (when == T1) & done
                when[now], amount[now] = i, paid[now]
            before = (S, crit)
        cache[id(paths)] = (when, amount)
    return cache[id(paths)]


def fx_option_knocked(item: dict, paths: Paths, i: int, flat_base: Optional[dict[str, float]] = None) -> np.ndarray:
    """Which paths have touched the option's barrier by grid date i: the grid dates before the expiry and the expiry
    itself, no further. The desk's record decides where there is one (`knocked` on the item: ccr.valuation). An
    American's: the paths on which it has been exercised by then."""
    from ccr.simulate import spot_between
    from pricing.fx_exotic import knocked_so_far
    spec = item.get("spec")
    if spec is not None and spec.style == "AMERICAN":
        return american_exercise(item, paths, flat_base or {})[0] <= i
    if spec is None or spec.style not in KNOCKABLE:
        return np.zeros(paths.n_paths, dtype=bool)
    if item.get("knocked") is not None:
        return np.full(paths.n_paths, bool(item["knocked"]))
    skey = f"SPOT:{item['pair']}"
    S = paths.s[skey]
    T_e = _years(paths.grid[0], item["expiry"])
    i_exp = min(j for j in range(len(paths.t)) if float(paths.t[j]) >= T_e - 1e-9)
    if float(paths.t[i]) < T_e - 1e-9 or abs(float(paths.t[i_exp]) - T_e) <= 1e-9:
        return knocked_so_far(spec, S[:, :min(i, i_exp) + 1])
    return knocked_so_far(spec, np.concatenate([S[:, :i_exp], spot_between(paths, skey, T_e)[:, None]], axis=1))


def pays_at_hit(item: dict) -> bool:
    """A one-touch, single or double, whose payout is paid the day the level trades."""
    spec = item.get("spec")
    return spec is not None and spec.style == "TOUCH" and spec.touch_type in ("ONE_TOUCH", "DOUBLE_ONE_TOUCH") and bool(spec.pay_at_hit)


def fx_option_payoff(item: dict, paths: Paths, fx_to_usd: dict[str, float], flat_base: dict[str, float]) -> np.ndarray:
    """What the option settles at on each path, from our side in USD and not discounted: the payoff fixed on the level at
    the expiry. A one-touch paid at the hit settles at nothing: it has paid (`fx_option_flows`)."""
    from ccr.simulate import spot_between
    from pricing.fx_exotic import ExoticSpec, _expired
    asof = paths.grid[0]
    T_e, T_s = _years(asof, item["expiry"]), _years(asof, item["settle"])
    spec = item.get("spec") or ExoticSpec("EUROPEAN", item["option_type"], strike=item["K"])
    scale = item["N"] if spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER") else 1.0
    i_exp = min(j for j in range(len(paths.t)) if float(paths.t[j]) >= T_e - 1e-9)
    knocked = fx_option_knocked(item, paths, i_exp, flat_base)
    bkey = f"RATES:{CURVE_OF.get(item['base'])}" if item["base"] in CURVE_OF else None
    pq = paths.p0[f"RATES:{CURVE_OF.get(item['quote'], item['quote'] + '_OIS')}"]
    carry_q = pq(T_s) / max(pq(T_e), 1e-12)
    carry_b = (paths.p0[bkey](T_s) / max(paths.p0[bkey](T_e), 1e-12)) if bkey and bkey in paths.p0 else math.exp(-flat_base.get(item["pair"], 0.0) * (T_s - T_e))
    S_T = spot_between(paths, f"SPOT:{item['pair']}", T_e) * carry_b / carry_q       # the rate for delivery at settlement, as the expiry leaves it
    v = np.zeros(paths.n_paths)
    if spec.style in ("EUROPEAN", "AMERICAN", "DIGITAL"):
        v = np.array([_expired(spec, float(s), 1.0) for s in S_T])
        if spec.style == "AMERICAN":
            v = np.where(knocked, 0.0, v)        # exercised before its expiry, it has paid
    elif spec.style in ("BARRIER", "DOUBLE_BARRIER"):
        van = np.array([_expired(ExoticSpec("EUROPEAN", spec.option_type, strike=spec.strike), float(s), 1.0) for s in S_T])
        alive_pays = spec.barrier_type.endswith("OUT")
        v = np.where(knocked != alive_pays, van, spec.rebate if spec.style == "BARRIER" else 0.0)
    else:                                       # TOUCH
        hit_pays = spec.touch_type in ("ONE_TOUCH", "DOUBLE_ONE_TOUCH")
        v = np.where(knocked == hit_pays, spec.payout, 0.0)
        if spec.pay_at_hit:
            v = np.where(knocked, 0.0, v)        # paid at the hit, already settled
    return fx_to_usd.get(item["quote"], 1.0) * float(item.get("sign", 1.0)) * scale * v


def fx_option_flows(item: dict, paths: Paths, fx_to_usd: dict[str, float], flat_base: dict[str, float], lag_y: Optional[float] = None) -> np.ndarray:
    """The jumps an option's payments make in our value, per path and step (ccr.valuation.flows_per_step): its settlement,
    for a one-touch paid at the hit the payout, on the grid date its touch is seen, and for an American the exercise
    value, on the grid date it is taken."""
    out = np.zeros((paths.n_paths, len(paths.t)))
    asof, lag = paths.grid[0], lag_y or 0.0
    first = lambda t: next((j for j in range(1, len(paths.t)) if t + lag <= float(paths.t[j]) + 1e-9), None)      # noqa: E731
    T_s = _years(asof, item["settle"])
    if T_s <= 0:
        return out
    j = first(T_s)
    if j is not None:
        out[:, j] -= fx_option_payoff(item, paths, fx_to_usd, flat_base)
    if item.get("spec") is not None and item["spec"].style == "AMERICAN":
        when, value = american_exercise(item, paths, flat_base)
        side = fx_to_usd.get(item["quote"], 1.0) * float(item.get("sign", 1.0)) * item["N"]
        for i in range(1, len(paths.t)):
            j, now = first(float(paths.t[i])), when == i
            if j is not None and now.any():
                out[now, j] -= side * value[now]
    if pays_at_hit(item) and item.get("knocked") is None:
        amount = fx_to_usd.get(item["quote"], 1.0) * float(item.get("sign", 1.0)) * float(item["spec"].payout)
        seen = np.zeros(paths.n_paths, dtype=bool)
        for i in range(len(paths.t)):
            now = fx_option_knocked(item, paths, i)
            j = first(float(paths.t[i])) if i else None
            if j is not None:
                out[now & ~seen, j] -= amount
            seen = now
            if float(paths.t[i]) >= _years(asof, item["expiry"]):
                break
    return out


def value_fx_option(item: dict, paths: Paths, i: int, fx_to_usd: dict[str, float], flat_base: dict[str, float]) -> np.ndarray:
    """An FX option on the paths, any style (pricing/fx_exotic.py's model). Before expiry: the style's closed form
    on the path's spot with the continuous rates the path's bonds imply to settlement, at the vol the option was
    valued with today, held flat; barriers and touches carry which paths have already knocked, monitored at the
    grid points seen so far (discrete, where the pricer is continuous: a stated simplification); an American
    option is valued with its right to exercise, taken where the path reaches the critical spot (`american_exercise`), and
    is nothing after. At and after expiry: the payoff fixed on the level at the expiry and discounted to settlement
    until paid. An expiry is seldom a grid date (a trade booked today expires a day or more before the grid date its tenor lands on): the
    level at the expiry is then the one the path passed through inside that step (ccr.simulate.spot_between), and
    a barrier is watched at the grid dates before the expiry and at the expiry, no further. The payoff is on the
    rate for delivery at settlement as it stands at the expiry (the spot then, carried over the days to settlement
    on today's curves), which is the rate the price is of; a barrier is a level of the spot and is watched on it.
    An option already expired and not yet settled reads today's level, carried from today. (Until 0.65.0 the
    payoff was fixed, and a barrier last watched, on the spot at the grid date at or after the
    expiry: the level had diffused for the days between, which the price does not count, and the carry to
    settlement was left out.) Sign: from our side (sold options negative)."""
    from pricing.fx_exotic import ExoticSpec, value_on_paths, value_on_paths_vols
    asof = paths.grid[0]; t_i = float(paths.t[i])
    T_e, T_s = _years(asof, item["expiry"]), _years(asof, item["settle"])
    if T_s <= t_i + 1e-9:
        return np.zeros(paths.n_paths)
    qkey = f"RATES:{CURVE_OF.get(item['quote'], item['quote'] + '_OIS')}"
    dfq = bond(paths, qkey, i, T_s)
    spec = item.get("spec") or ExoticSpec("EUROPEAN", item["option_type"], strike=item["K"])
    k = fx_to_usd.get(item["quote"], 1.0) * float(item.get("sign", 1.0))
    N = item["N"]
    scale = N if spec.style in ("EUROPEAN", "AMERICAN", "BARRIER", "DOUBLE_BARRIER") else 1.0
    if t_i < T_e - 1e-9:
        knocked = fx_option_knocked(item, paths, i, flat_base)
        S_i, rq, rb, sig, tau = _fx_option_state(item, paths, i, flat_base)
        price = value_on_paths_vols if item.get("pillars") else value_on_paths
        return k * scale * price(spec, S_i, rq, rb, sig, tau, knocked, 1.0)
    # at or after expiry: the payoff fixed on the level at the expiry, with the knock status then
    return fx_option_payoff(item, paths, fx_to_usd, flat_base) * dfq
