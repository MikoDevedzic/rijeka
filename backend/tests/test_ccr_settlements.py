"""What leaves a netting set when a currency or digital-asset trade pays: a forward's and an option's settlement and the
payout of a one-touch paid at the hit are payments, not falls of the market (ccr.valuation.flows_per_step); and the
desk's record that a barrier was touched is read by the exposure engine."""
import json
from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest

from ccr import calibration as C
from ccr import options as O
from ccr.exposure import CSA, exposures
from ccr.simulate import deflator, simulate
from ccr.valuation import NettingSet, flows_per_step, netted_paths
from pricing.curve import Curve
from pricing.fx_exotic import ExoticSpec

ASOF = date(2026, 10, 29)
FX, FLAT = {"USD": 1.0}, {"BTCUSD": 0.0}


@pytest.fixture(scope="module")
def p():
    f = {"RATES:USD_SOFR": C.Factor("RATES:USD_SOFR", "RATES", a=0.05, sigma=0.008), "SPOT:BTCUSD": C.Factor("SPOT:BTCUSD", "SPOT", sigma=0.5)}
    calib = C.Calibration("RISK_NEUTRAL", f, np.eye(2), list(f))
    return simulate(calib, {"RATES:USD_SOFR": Curve(valuation_date=ASOF, flat_rate=0.04)}, {"SPOT:BTCUSD": 100_000.0}, {"SPOT:BTCUSD": (0.04, 0.0)}, ASOF, 14, n_paths=20_000, seed=3)


def _opt(spec, sign=1.0, **kw):
    return {"trade": SimpleNamespace(trade_ref="O", instrument_type="CRYPTO_OPTION"), "kind": "FX_OPTION", "ccy": "USD", "quote": "USD", "base": "BTC", "pair": "BTCUSD",
            "K": spec.strike, "spec": spec, "option_type": spec.option_type, "expiry": date(2027, 4, 14), "settle": date(2027, 4, 15), "maturity": date(2027, 4, 15),
            "N": 10.0, "vol": 0.5, "sign": sign, "pillars": None, **kw}


def _fwd():
    return {"trade": SimpleNamespace(trade_ref="F", instrument_type="CRYPTO_NDF"), "kind": "FORWARD", "ccy": "USD", "quote": "USD", "base": "BTC", "pair": "BTCUSD",
            "terms": {"notional": 10.0, "K": 98_000.0, "direction": "BUY"}, "maturity": date(2027, 4, 15)}


TOUCH = dict(payout=1e6, touch_type="ONE_TOUCH", barrier=130_000.0, pay_at_hit=True)


def _run(p, *items):
    ns = SimpleNamespace(items=list(items))
    V, _ = netted_paths(ns, p, FX, FLAT)
    return V, flows_per_step(ns, p, FX, flat_base=FLAT)


@pytest.mark.parametrize("item", [_fwd(), _opt(ExoticSpec("EUROPEAN", "CALL", strike=100_000.0)), _opt(ExoticSpec("DIGITAL", "PUT", strike=95_000.0, payout=1e6), -1.0)],
                         ids=["forward", "option", "a sold digital"])
def test_the_value_with_what_it_has_paid_is_a_martingale_through_the_settlement(p, item):
    """Discounted on its path, the value and the cash that has left it are together worth today's value at every date. Without
    the payment they fall to nothing at the settlement."""
    V, fl = _run(p, item)
    A = np.column_stack([np.ones(len(V)), deflator(p, "RATES:USD_SOFR")]) * np.array([p.p0["RATES:USD_SOFR"](t) for t in p.t])
    whole = V * A - np.cumsum(fl * A, axis=1)
    err = whole.std(axis=0) / np.sqrt(len(V))
    for i in range(1, V.shape[1]):
        assert abs(whole[:, i].mean() - V[0, 0]) < 4.0 * err[i] + 1e-6 * abs(V[0, 0]), i
    assert np.all(V[:, -1] == 0.0) and abs((V * A)[:, -1].mean() - V[0, 0]) > 10 * err[-1]


def test_a_one_touch_paid_at_the_hit_pays_once_on_the_paths_it_touches(p):
    it = _opt(ExoticSpec("TOUCH", **TOUCH))
    V, fl = _run(p, it)
    hit = O.fx_option_knocked(it, p, len(p.t) - 1)
    assert 0.1 < hit.mean() < 0.9
    assert np.allclose(fl.sum(axis=1), np.where(hit, -1e6, 0.0))
    i = 3
    new = O.fx_option_knocked(it, p, i) & ~O.fx_option_knocked(it, p, i - 1)
    assert np.all(V[new, i] == 0.0) and np.all(fl[new, i] == -1e6)
    # paid at expiry instead: nothing moves at the hit, and the touched paths are paid at the settlement
    late = _opt(ExoticSpec("TOUCH", **{**TOUCH, "pay_at_hit": False}))
    _, fe = _run(p, late)
    assert np.count_nonzero(fe.sum(axis=0)) == 1 and np.allclose(fe.sum(axis=1), np.where(hit, -1e6, 0.0))


CSA_VM = CSA(preset="t", collateralised=True, threshold_cp=0.0, threshold_own=0.0, mta=0.0, mpor_days=10, im_exchanged=False)


@pytest.mark.parametrize("item, month", [(_fwd(), 6), (_opt(ExoticSpec("EUROPEAN", "CALL", strike=100_000.0), -1.0), 6)], ids=["forward", "sold call"])
def test_a_margined_trade_is_no_riskier_in_the_month_it_settles(p, item, month):
    """The exposure left under daily margin is ten days of the market. In the month of the settlement the payment itself was
    read as such a move: 82,000 against 40,000 the months before on this forward, 100,000 against 31,000 on the call."""
    V, fl = _run(p, item)
    was, now = exposures(V, p.t, CSA_VM)["ee"], exposures(V, p.t, CSA_VM, flows=fl)["ee"]
    usual = now[month - 2]
    assert np.allclose(was[:month - 1], now[:month - 1]), "nothing else moves"
    assert 0.5 * usual < now[month - 1] < 1.1 * usual
    assert was[month - 1] > 1.8 * usual


def test_a_one_touchs_two_sides_run_the_same_margined_risk(p):
    """The ten-day exposure of a one-touch is about the same bought and sold. With the payout read as a fall of the market
    the seller's stood well above the buyer's."""
    ee = {}
    for side in (1.0, -1.0):
        V, fl = _run(p, _opt(ExoticSpec("TOUCH", **TOUCH), side))
        ee[side] = [np.array(exposures(V, p.t, CSA_VM, flows=f)["ee"][:5]) for f in (None, fl)]
    was, now = (ee[-1.0][k] / ee[1.0][k] for k in (0, 1))
    assert np.all(was[1:] > 1.7) and np.all(np.abs(now - 1.0) < 0.3)


def _trade(**sf):
    terms = {"pair": "BTCUSD", "digital_asset": "BTC", "reference_currency": "USD", "base": "BTC", "quote": "USD", "base_notional": "10", "notional": "10", "strike": "100000", "strike_price": "100000", "option_type": "CALL", "direction": "BUY",
             "expiration_date": "2027-04-14", "expiry": "2027-04-14", "settlement_date": "2027-04-15", "style": "BARRIER", "barrier_type": "UP_AND_OUT", "barrier": "130000", **sf}
    return SimpleNamespace(id="t", trade_ref="T", instrument_type="CRYPTO_OPTION", status="CONFIRMED", structure="VANILLA", notional=10.0, notional_ccy="BTC", user_id="u",
                           trade_date=ASOF, effective_date=ASOF, maturity_date=date(2027, 4, 15), counterparty_id=None, terms=json.loads(json.dumps(terms)), discount_curve_id=None, forecast_curve_id=None)


def test_the_desks_record_of_a_touch_is_read():
    """Recorded as knocked out it has nothing left and is named as left out; knocked in it is the plain option; a one-touch
    paid at expiry is its payout on every path. Until 17 December 2026 all three were simulated as if never touched."""
    ns = lambda **sf: NettingSet(None, {"sub": "u"}, [_trade(**sf)], ASOF)                         # noqa: E731
    alive = ns()
    assert [i["kind"] for i in alive.items] == ["FX_OPTION"] and alive.items[0]["spec"].style == "BARRIER", alive.skipped
    touched = dict(knocked=True, knock_date="2026-10-20")
    out = ns(**touched)
    assert not out.items and "knocked out on 2026-10-20" in out.skipped[0]["reason"]
    into = ns(barrier_type="UP_AND_IN", **touched)
    assert into.items[0]["spec"].style == "EUROPEAN" and into.items[0]["knocked"] is None
    paid = ns(style="TOUCH", touch_type="ONE_TOUCH", payout="1000000", payout_currency="QUOTE", pay_at_hit=True, **touched)
    assert not paid.items and "paid at the hit" in paid.skipped[0]["reason"]
    owed = ns(style="TOUCH", touch_type="ONE_TOUCH", payout="1000000", payout_currency="QUOTE", pay_at_hit=False, **touched)
    assert owed.items[0]["knocked"] is True
