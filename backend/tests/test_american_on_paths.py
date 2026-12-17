"""An American option on the exposure paths: valued with its right to exercise at every date, exercised when it is worth
it, and what is paid then leaves the value as a payment. Until 17 December 2026 both engines ran it as its European."""
from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest

from ccr import calibration as C
from ccr import options as O
from ccr.simulate import deflator, simulate
from ccr.valuation import flows_per_step, netted_paths
from pricing import fx_xva
from pricing.curve import Curve
from pricing.fx_exotic import ExoticSpec, american_on_paths, american_tree, value

CASES = [("a put on a digital asset", 100.0, 0.04, 0.0, 0.50, 1.0, False), ("a call on the higher-yielding currency", 100.0, 0.02, 0.06, 0.08, 1.0, True),
         ("a short put", 100.0, 0.04, 0.0, 0.50, 0.05, False), ("ten years", 100.0, 0.04, 0.02, 0.10, 10.0, False)]


@pytest.mark.parametrize("name, K, r, rb, vol, T, call", CASES, ids=[c[0] for c in CASES])
def test_one_lattice_gives_the_tickets_tree_at_every_spot(name, K, r, rb, vol, T, call):
    S = K * np.exp(np.linspace(-3.0, 3.0, 41) * vol * np.sqrt(T))
    v, star = american_on_paths(K, r, rb, vol, T, call, S)
    now = S >= star if call else S <= star
    tree = np.array([american_tree(float(s), K, r, r - rb, vol, T, call) for s in S])
    assert np.abs(v - tree).max() < 2e-4 * K
    exercise = np.maximum((S - K) if call else (K - S), 0.0)
    differ = now != ((exercise > 0) & (tree <= exercise + 1e-9 * K))
    # the two lattices place the critical spot a little apart: where they differ, waiting is worth next to nothing
    assert differ.sum() <= 1 and np.all((tree - exercise)[differ] < 1e-4 * K), "the holder exercises where the tree does"


def test_where_waiting_always_pays_it_is_the_european():
    S = np.linspace(40.0, 250.0, 43)
    v, star = american_on_paths(100.0, 0.04, 0.0, 0.5, 1.0, True, S)             # a call on an asset that yields nothing
    eur = np.array([value(ExoticSpec("EUROPEAN", "CALL", strike=100.0), float(s), 0.04, 0.0, 0.5, 1.0) for s in S])
    assert star == np.inf and np.abs(v - eur).max() < 1e-5


def _ticket(kind="PUT", r=0.04, rb=0.0, vol=0.5, T=1.0, side="BUY", style="AMERICAN", **kw):
    ts = T + 2 / 365
    return fx_xva.OptionXvaInput(pair="BTCUSD", base_notional=10.0, spot=100.0, forward=100.0 * np.exp((r - rb) * ts), t_expiry=T, t_settle=ts,
                                 df_quote_t=np.exp(-r * ts), quote_zero=r, vol=vol, spec=ExoticSpec(style, kind, strike=100.0), direction=side, regimes=False, **kw)


@pytest.mark.parametrize("kw", [dict(), dict(kind="CALL", r=0.02, rb=0.06, vol=0.08), dict(T=0.25, vol=0.6)], ids=["put", "call", "three months"])
def test_exercising_on_the_ticket_runs_paths_pays_the_tickets_price(kw):
    """What the paths pay, discounted to today, is worth what the ticket says the option is: the exercise the run takes is
    the one the price supposes. The European's is below it by the right to exercise."""
    n = 60_000
    nz = {}
    V, p0, v0 = fx_xva.simulate_option_paths(_ticket(**kw), n_paths=n, seed=9, noise_out=nz)
    inp = _ticket(**kw)
    _, _, x = fx_xva._option_values(inp, nz["steps"], nz["dt"], nz["f_t"] / inp.forward, nz["step_vols"], nz["clock"], 9)
    steps, seen, last = nz["steps"], x["knocked"], int(x["i_exp"]) + 1
    when = np.argmax(seen, axis=1)
    early = seen.any(axis=1)
    paid = np.where(early, x["hit_amount"] * np.exp(-inp.quote_zero * when * nz["dt"]), 0.0)
    sign = 1.0 if inp.spec.option_type == "CALL" else -1.0
    late = np.where(early, 0.0, np.maximum(sign * (x["f_exp"] - 100.0), 0.0)) * inp.df_quote_t
    european = fx_xva.simulate_option_paths(_ticket(style="EUROPEAN", **kw), n_paths=2)[2]
    # the right to exercise alone, against the European paid on the same paths, whose price is known: far less noise
    right = 10.0 * (paid + late - np.maximum(sign * (x["f_exp"] - 100.0), 0.0) * inp.df_quote_t)
    got, err = right.mean(), right.std() / np.sqrt(n)
    assert 0.02 < early.mean() < 0.98 and last <= steps
    print(f"right to exercise: paths {got:.4f} +- {err:.4f}, ticket {v0 - european:.4f}, option {v0:.3f}")
    assert got == pytest.approx(v0 - european, abs=4 * err + 0.001 * v0)
    assert got > 3 * err, "and it is there"
    # and what is left at each date, with what has been paid, is worth the same all the way
    for k in range(0, last - 1, 7):
        gone = seen[:, k + 1]
        total = V[:, k] * p0[k + 1] + np.where(gone, 10.0 * paid, 0.0)
        assert total.mean() == pytest.approx(v0, abs=4 * total.std() / np.sqrt(n) + 0.003 * v0), k
        assert np.all(V[gone, k] == 0.0)


def test_the_run_charges_the_american_more_than_the_european_until_it_is_exercised():
    from ccr.exposure import CSA
    none = CSA(preset="none", collateralised=False, threshold_cp=0.0, threshold_own=0.0, mta=0.0, mpor_days=0, im_exchanged=False)
    out = {s: fx_xva.simulate_option_paths(_ticket(style=s), n_paths=20_000, seed=4)[0] for s in ("AMERICAN", "EUROPEAN")}
    ee = {s: np.maximum(v, 0.0).mean(axis=0) for s, v in out.items()}
    assert ee["AMERICAN"][0] > ee["EUROPEAN"][0]
    assert ee["AMERICAN"][-3] < ee["EUROPEAN"][-3], "late in its life the exercised paths owe nothing more"
    sold, _ = fx_xva.option_xva(_ticket(side="SELL"), none, n_paths=2000)
    assert sold.cva == pytest.approx(0.0, abs=1e-9)


ASOF = date(2026, 10, 29)


def test_the_netting_sets_paths_exercise_it_too():
    f = {"RATES:USD_SOFR": C.Factor("RATES:USD_SOFR", "RATES", a=0.05, sigma=0.0001), "SPOT:BTCUSD": C.Factor("SPOT:BTCUSD", "SPOT", sigma=0.5)}
    p = simulate(C.Calibration("RISK_NEUTRAL", f, np.eye(2), list(f)), {"RATES:USD_SOFR": Curve(valuation_date=ASOF, flat_rate=0.04)},
                 {"SPOT:BTCUSD": 100.0}, {"SPOT:BTCUSD": (0.04, 0.0)}, ASOF, 13, n_paths=40_000, seed=3)
    it = {"trade": SimpleNamespace(trade_ref="O", instrument_type="CRYPTO_OPTION"), "kind": "FX_OPTION", "ccy": "USD", "quote": "USD", "base": "BTC", "pair": "BTCUSD",
          "K": 100.0, "spec": ExoticSpec("AMERICAN", "PUT", strike=100.0), "option_type": "PUT", "expiry": date(2027, 10, 27), "settle": date(2027, 10, 29),
          "maturity": date(2027, 10, 29), "N": 10.0, "vol": 0.5, "sign": 1.0, "pillars": None}
    ns, fx = SimpleNamespace(items=[it]), {"USD": 1.0}
    V, _ = netted_paths(ns, p, fx, {})
    fl = flows_per_step(ns, p, fx, flat_base={})
    A = np.column_stack([np.ones(len(V)), deflator(p, "RATES:USD_SOFR")]) * np.array([p.p0["RATES:USD_SOFR"](t) for t in p.t])
    whole = V * A - np.cumsum(fl * A, axis=1)
    v0, err = V[0, 0], whole.std(axis=0) / np.sqrt(len(V))
    european = netted_paths(SimpleNamespace(items=[{**it, "spec": ExoticSpec("EUROPEAN", "PUT", strike=100.0)}]), p, fx, {})[0][0, 0]
    assert v0 > 1.02 * european
    for i in range(1, V.shape[1]):                                # a monthly grid exercises a little late: worth under half a per cent
        assert whole[:, i].mean() == pytest.approx(v0, abs=4 * err[i] + 0.005 * v0), i
    when, _ = O.american_exercise(it, p, {})
    assert np.count_nonzero(fl, axis=1).max() == 1 and 0.1 < (when < len(p.t)).mean() < 0.9
    sold = flows_per_step(SimpleNamespace(items=[{**it, "sign": -1.0, "_exercised": {}}]), p, fx, flat_base={})
    assert np.allclose(sold, -fl)
