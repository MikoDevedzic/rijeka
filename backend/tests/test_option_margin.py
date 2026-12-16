"""The initial margin of a cap, a floor and a collar against a simulation in continuous time that shares none of the
engine's pricing code (tests/reference/cap_simulation.py); a swaption's stands on the lattice in test_bermudan_paths.py."""
from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest

from ccr import options as O
from ccr.valuation import flows_per_step, lagged_set, leg_schedule, rate_goes_back, value_swap, years
from pricing.xva_engine import lagged_values, model_im
from tests.reference.cap_simulation import CapSimulation
from tests.test_ccr_swaption_expiry import A_, ASOF, FX, KEY, SIG, paths

N, K, LAG = 10e6, 0.0382, 0.04                          # ten business days
START, END = date(2026, 11, 25), date(2031, 11, 25)     # five years, quarterly, paid two business days after a period ends
MONTHS = (1, 3, 6, 12, 24, 36, 48)
POSITIONS = {"cap": [(1, "CAP", K)], "cap out of the money": [(1, "CAP", 0.05)], "floor": [(1, "FLOOR", K)],
             "collar": [(1, "CAP", 0.045), (-1, "FLOOR", 0.032)]}


def _leg(**over):
    return {"leg_type": "FLOAT", "direction": "RECEIVE", "notional": N, "payment_frequency": "QUARTERLY", "day_count": "ACT/360", "payment_lag": 2,
            "effective_date": str(START), "maturity_date": str(END), "currency": "USD", **over}


def option(position) -> dict:
    leg = _leg(leverage=0)
    periods = leg_schedule(leg, ASOF)
    return {"trade": SimpleNamespace(trade_ref="C", instrument_type="IR_CAP"), "kind": "SWAP", "ccy": "USD", "legs": [(leg, periods)], "maturity": END,
            "caplets": [{"type": k, "sign": q, "N": N, "K": s, "vol": 0.0085, "periods": periods} for q, k, s in position]}


def swap() -> dict:
    fixed, floating = _leg(leg_type="FIXED", direction="PAY", fixed_rate=K), _leg()
    return {"trade": SimpleNamespace(trade_ref="S"), "kind": "SWAP", "ccy": "USD", "legs": [(fixed, leg_schedule(fixed, ASOF)), (floating, leg_schedule(floating, ASOF))], "maturity": END}


def _set(*items):
    return SimpleNamespace(items=list(items))


@pytest.fixture(scope="module")
def p():
    return paths(61, 60_000)


def margins(it, p):
    """{how: (what we post, what we call)} at every grid date: the bridge between values, and the rate taken back."""
    ns = _set(it)
    V = np.column_stack([value_swap(it, p, i, FX) + (O.value_caplets(it, p, i, FX) if it.get("caplets") else 0.0) for i in range(len(p.t))])
    paid = np.cumsum(flows_per_step(ns, p, FX), axis=1)[:, 1:]
    dt = float(p.t[-1]) / (len(p.t) - 1)
    rng = lambda: np.random.default_rng(43)          # noqa: E731
    both = {"bridge": lagged_values(V[:, 1:] - paid, V[0, 0], dt, LAG, rng()), "rate": lagged_set(ns, p, FX, exact=True)(LAG, rng())}
    return {how: model_im(V[:, 1:], lag + paid)[::-1] for how, lag in both.items()}


def reference(p, position, months):
    periods = [(years(ASOF, s), years(ASOF, e), years(ASOF, d), tau) for s, e, d, tau in leg_schedule(_leg(), ASOF)]
    out, _ = CapSimulation(A_, SIG, p.p0[KEY], periods).margin([float(p.t[k]) for k in months], LAG, position)
    return [(N * out[float(p.t[k])][0], N * out[float(p.t[k])][1]) for k in months]


@pytest.mark.parametrize("name", POSITIONS)
def test_the_margin_posted_and_called_is_the_simulations(p, name):
    got = margins(option(POSITIONS[name]), p)
    for (post, call), k in zip(reference(p, POSITIONS[name], MONTHS), MONTHS):
        assert got["rate"][0][k - 1] == pytest.approx(post, rel=0.05), ("posted", k)
        assert got["rate"][1][k - 1] == pytest.approx(call, rel=0.05), ("called", k)
    # one variance for every path, as these were margined until then: under the simulation from the half year on
    late = [k for k in MONTHS if 6 <= k <= 36]
    for (post, _), k in zip(reference(p, POSITIONS[name], late), late):
        assert got["bridge"][0][k - 1] < 0.97 * post, k


def test_the_bridge_between_values_is_right_for_a_swap_and_both_miss_half_a_margin_period_of_the_running_coupon(p):
    """Why a swap keeps it. And the limit both share: inside a step the rate being earned is fixed at the step's start,
    so half a margin period of rate sensitivity is not in the margin: 2 % with a year to run, 6 to 8 % with a quarter."""
    got, months = margins(swap(), p), (6, 12, 24, 36, 48, 57)
    for (post, call), k in zip(reference(p, [(1, "SWAP", K)], months), months):
        for how in ("bridge", "rate"):
            low, high = (0.90, 0.97) if k == 57 else (0.96, 1.03)
            assert low < got[how][0][k - 1] / post < high and low < got[how][1][k - 1] / call < high, (how, k)


def test_a_bought_and_a_sold_cap_net_to_nothing_a_margin_period_back_and_a_cap_less_a_floor_is_the_swap(p):
    back = lambda *items: lagged_set(_set(*items), p, FX, exact=True)(LAG, np.random.default_rng(5))          # noqa: E731
    assert np.abs(back(option([(1, "CAP", K), (-1, "CAP", K)]))).max() < 1e-6
    assert np.allclose(back(option([(1, "CAP", K), (-1, "FLOOR", K)])), back(swap()), atol=0.01)             # parity, path by path, inside a step


def test_which_sets_go_back_by_the_rate(p):
    cap = option(POSITIONS["cap"])
    assert rate_goes_back(_set(cap)) and rate_goes_back(_set(cap, swap())) and not rate_goes_back(_set(swap()))
    assert not rate_goes_back(_set(cap, {"kind": "FX_FORWARD", "ccy": "USD"}))
    assert lagged_set(_set(swap()), p, FX) is None and lagged_set(_set(cap), p, FX) is not None
