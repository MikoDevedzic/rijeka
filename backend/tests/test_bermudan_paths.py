"""A Bermudan swaption on the exposure paths: exercised date by date, and charged as what it is (0.69.0).

Every figure of the engine here is set beside one it did not make. The exposures and the seven charges stand beside a
trinomial lattice that rolls the swap's cash flows back with no bond formula and carries the chance of having
exercised forward (tests/reference/lattice.py), with the charges recomputed from their definitions."""
import math
from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from ccr import options as O
from ccr.simulate import account, deflator
from ccr.valuation import NettingSet, flows_per_step, lagged_set, leg_schedule
from pricing.bermudan import booked_dates, exercise_dates, price_bermudan, schedule_years, that_count
from pricing.csa import CSA
from pricing.curve import Curve
from pricing.xva_engine import WaterfallParams, lagged_values, model_im, run_waterfall
from tests.reference.lattice import Lattice, charges
from tests.test_ccr_swaption_expiry import A_, ASOF, FX, KEY, SIG, paths, swap_at, swaption

FIRST, TENOR, N, K = 1, 5, 10e6, 0.0382
LAST = FIRST + TENOR


def bermudan(payer: bool) -> dict:
    """One year into five, exercisable each year, on dates that fall on no calendar's adjustment."""
    start = ASOF.replace(year=ASOF.year + FIRST)
    it = swaption(start, start, TENOR, K=K, N=N, is_payer=payer)
    legs = [{**lg, "bdc": "UNADJUSTED"} for lg, _ in it["legs"]]
    it["legs"] = [(lg, leg_schedule(lg, ASOF)) for lg in legs]
    it["fixed_sched"] = it["legs"][0][1]
    it["exercises"] = [start.replace(year=start.year + k) for k in range(TENOR)]
    return it


@pytest.fixture(scope="module", params=[True, False], ids=["payer", "receiver"])
def run(request):
    payer = request.param
    p, it = paths(12 * LAST + 1), bermudan(payer)
    V = np.column_stack([O.value_swaption(it, p, i, FX, swap_at) for i in range(len(p.t))])
    ref = Lattice(A_, SIG, p.p0[KEY], LAST, 100, year=365.25 / 365).bermudan(K, [x[3] for x in it["fixed_sched"]], FIRST, LAST, payer, range(FIRST, LAST))
    ref = {k: (v * N if k == "npv" else {y: x * (1.0 if k == "exercised" else N) for y, x in v.items()}) for k, v in ref.items()}
    return SimpleNamespace(payer=payer, p=p, it=it, V=V, A=account(p, KEY), w=deflator(p, KEY), ref=ref, ann=range(1, LAST + 1))


def noise(x) -> float:
    """Four standard errors of a mean over the paths."""
    return 4.0 * float(np.std(x)) / math.sqrt(len(x))


def test_the_value_today_is_the_lattices(run):
    assert run.V[:, 0].std() < 1e-6
    assert run.V[0, 0] == pytest.approx(run.ref["npv"], abs=0.5e-4 * N)                     # half a basis point of notional


def test_the_exposure_and_the_exercises_are_the_lattices_each_year(run):
    taken = O.bermudan_exercised(run.it, run.p)
    for y in run.ann:
        v = run.V[:, 12 * y] / run.A[:, 12 * y]
        for got, want in ((np.maximum(v, 0.0), run.ref["epe"][y]), (np.minimum(v, 0.0), run.ref["ene"][y])):
            assert got.mean() == pytest.approx(want, abs=noise(got) + 0.2e-4 * N), y
        if y in run.ref["exercised"]:
            used = (taken == y - FIRST) / run.A[:, 12 * y]
            assert used.mean() == pytest.approx(run.ref["exercised"][y], abs=noise(used) + 0.005), y


def test_what_is_held_and_what_has_been_paid_is_worth_the_price_at_every_month(run):
    """The discounted value with the payments received is a martingale, through every exercise and every coupon."""
    paid = np.cumsum(flows_per_step(_set(run.it), run.p, FX) / run.A, axis=1)           # the flows as the jumps they make in V
    whole = run.V / run.A - paid
    for i in range(len(run.p.t)):
        assert whole[:, i].mean() == pytest.approx(run.V[0, 0], abs=noise(whole[:, i]) + 1.0), i


def _set(item):
    ns = NettingSet.__new__(NettingSet)
    ns.items, ns.asof = [item], ASOF
    return ns


def test_the_exposure_charges_capital_and_collateral_carry_are_their_definitions_on_the_lattices_exposure(run):
    """CVA, DVA, FCA, FBA, KVA and ColVA on yearly steps, beside the definitions on the lattice's exposures."""
    y = list(run.ann)
    at = [12 * k for k in y]
    disc = [float(run.p.p0[KEY](float(run.p.t[i]))) for i in [0] + at]
    par = WaterfallParams(notional=N, maturity_y=float(LAST), dt=1.0, theta=0.0375, cp_cds_bp=85.0, own_cds_bp=42.0, ftp_bp=65.0, lgd=0.6, own_lgd=0.6)
    wf = run_waterfall(run.V[:, at], run.V[0, 0], disc, par, CSA.uncollateralised(), deflator=run.w[:, [i - 1 for i in at]])
    epe, ene = [run.ref["epe"][k] for k in y], [run.ref["ene"][k] for k in y]
    want = charges(epe, ene, 1.0, cp=0.0085, own=0.0042, ftp=0.0065, rate=-math.log(disc[-1]) / LAST)
    for k in ("cva", "dva", "fca", "fba"):
        assert getattr(wf, k) == pytest.approx(want[k], rel=0.02 if k in ("cva", "fca") else 0.05), k
    # capital: 8 % of 1.4 (replacement cost + multiplier x add-on), the add-on 0.5 % of notional on the supervisory duration
    kva = 0.0
    for i, k in enumerate(y):
        m = LAST - k + 0.5
        add = 0.005 * N * (1 - math.exp(-0.05 * m)) / 0.05 * math.sqrt(min(m, 1.0))
        v = run.ref["mean"][k]
        kva -= par.hurdle_rate * 0.08 * par.counterparty_rw * 1.4 * (max(v, 0.0) + min(1.0, 0.05 + 0.95 * math.exp(v / (1.9 * add))) * add) * disc[i + 1]
    assert wf.kva == pytest.approx(kva, rel=0.01)
    # margined with no lag, the collateral is the value: the carry is the two spreads on the two sides of it
    csa = CSA(preset="VM", collateralised=True, mpor_days=0.0, vm_post_carry_bp=20.0, vm_recv_carry_bp=-15.0)
    wf = run_waterfall(run.V[:, at], run.V[0, 0], disc, par, csa, deflator=run.w[:, [i - 1 for i in at]])
    assert wf.colva == pytest.approx(-0.0015 * sum(epe) - 0.0020 * sum(ene), rel=0.02)


def test_the_initial_margin_is_the_lattices_ninety_ninth_percentile_fall_over_ten_days(run):
    csa = CSA(preset="VM_IM", collateralised=True, mpor_days=10.0, im_exchanged=True)
    dt = float(run.p.t[-1]) / (len(run.p.t) - 1)
    paid = np.cumsum(flows_per_step(_set(run.it), run.p, FX), axis=1)[:, 1:]
    par = WaterfallParams(notional=N, maturity_y=float(LAST), dt=dt, theta=0.0375, cp_cds_bp=85.0, ftp_bp=65.0)
    p0 = run.p.p0[KEY]
    disc = [float(p0(k * dt)) for k in range(len(run.p.t) + 1)]
    wf = run_waterfall(run.V[:, 1:], run.V[0, 0], disc, par, csa, settled=-paid, deflator=run.w, lag_values=lagged_set(_set(run.it), run.p, FX))
    called = model_im(run.V[:, 1:], lagged_set(_set(run.it), run.p, FX)(csa.mpor_days / 250.0, np.random.default_rng(43)) + paid)[0]
    for k in range(FIRST, LAST):
        assert wf.im_profile[12 * k - 1] == pytest.approx(run.ref["im_post"][k], rel=0.03), k
        assert called[12 * k - 1] == pytest.approx(run.ref["im_call"][k], rel=0.03), ("called", k)
    # the bridge between two values, with one variance for every path, misses that the paths where the option moves most
    # fill the tail: 5 to 15 % under the lattice, which is what stood here until the option was valued a margin period back
    old = run_waterfall(run.V[:, 1:], run.V[0, 0], disc, par, csa, settled=-paid, deflator=run.w)
    assert all(0.84 < old.im_profile[12 * k - 1] / run.ref["im_post"][k] < 0.97 for k in range(FIRST, LAST))
    # and the charge is that margin funded at the spread to the end
    assert wf.mva == pytest.approx(-sum(x * 0.0065 * dt * disc[i + 1] for i, x in enumerate(wf.im_profile)), rel=1e-9)


def test_the_value_a_margin_period_back_is_the_price_and_moves_with_the_swap_beside_it(run):
    """With what had been paid by then, it is worth today's price at every date, as the value on the grid is; the swap an
    option is hedged with is read at the same state; and a set the function cannot value whole keeps the bridge."""
    sign = {**run.it, "sign": -1.0}
    lag = lagged_set(_set(run.it), run.p, FX)(0.04, np.random.default_rng(1))
    paid = np.cumsum(flows_per_step(_set(run.it), run.p, FX, 0.04), axis=1)[:, 1:]
    for i in (3, 12, 13, 30, 48, 71):
        when = float(run.p.t[i]) - 0.04
        # rolled to the date on the curve's own forward: the discounting of a fortnight moves with nothing that matters here
        v = (lag[:, i - 1] + paid[:, i - 1]) / (run.A[:, i - 1] * (run.A[:, i] / run.A[:, i - 1]) ** ((when - run.p.t[i - 1]) / (run.p.t[i] - run.p.t[i - 1])))
        cash = np.zeros(len(v)) if i == 3 else (np.cumsum(flows_per_step(_set(run.it), run.p, FX) / run.A, axis=1)[:, i - 1])
        assert (v - cash).mean() == pytest.approx(run.V[0, 0], abs=noise(v - cash) + 60.0), i
    two = _set(run.it)
    two.items = [run.it, sign]
    assert np.abs(lagged_set(two, run.p, FX)(0.04, np.random.default_rng(1))).max() < 1e-6            # bought and sold: nothing
    two.items = [run.it, {"kind": "FX_FORWARD", "ccy": "USD"}]
    assert lagged_set(two, run.p, FX) is None
    two.items = [{**run.it, "kind": "SWAP"}]
    assert lagged_set(two, run.p, FX) is not None            # swaps alone too (test_option_margin)


def test_a_european_swaptions_margin_is_the_lattices_too(run):
    """The bridge between values, which stood here until the rate was taken back, is 8 to 14 % under."""
    eu = {**run.it, "exercises": None}
    V = np.column_stack([O.value_swaption(eu, run.p, i, FX, swap_at) for i in range(len(run.p.t))])
    ref = Lattice(A_, SIG, run.p.p0[KEY], LAST, 100, year=365.25 / 365).bermudan(K, [x[3] for x in eu["fixed_sched"]], FIRST, LAST, run.payer, [FIRST])
    paid = np.cumsum(flows_per_step(_set(eu), run.p, FX), axis=1)[:, 1:]
    dt = float(run.p.t[-1]) / (len(run.p.t) - 1)
    bridged = model_im(V[:, 1:], lagged_values(V[:, 1:] - paid, V[0, 0], dt, 0.04, np.random.default_rng(43)) + paid)[1]
    exact = model_im(V[:, 1:], lagged_set(_set(eu), run.p, FX)(0.04, np.random.default_rng(43)) + paid)
    for k in range(FIRST, LAST):
        assert 0.84 < bridged[12 * k - 1] / (N * ref["im_post"][k]) < 0.93, k
        assert exact[1][12 * k - 1] == pytest.approx(N * ref["im_post"][k], rel=0.03), ("posted", k)
        assert exact[0][12 * k - 1] == pytest.approx(N * ref["im_call"][k], rel=0.03), ("called", k)


def test_a_bermudan_and_the_swap_beside_it_go_back_together(run):
    swap = {**run.it, "kind": "SWAP"}
    both, one, other = _set(run.it), _set(run.it), _set(swap)
    both.items = [run.it, swap]
    back = lambda ns: lagged_set(ns, run.p, FX, exact=True)(0.04, np.random.default_rng(5))      # noqa: E731
    assert np.allclose(lagged_set(both, run.p, FX)(0.04, np.random.default_rng(5)), back(one) + back(other), atol=1e-6)


def test_one_valuation_serves_the_regimes_of_one_margin_period_and_seed(run, monkeypatch):
    """The capital report runs one set under several regimes; each value handed out is the caller's own to change."""
    calls = []
    real = O.value_swaption
    monkeypatch.setattr(O, "value_swaption", lambda *a, **k: calls.append(1) or real(*a, **k))
    f = lagged_set(_set(run.it), run.p, FX)
    first = f(0.041, np.random.default_rng(1))
    once = len(calls)
    keep = first.copy()
    first[:] = 0.0
    assert np.array_equal(f(0.041, np.random.default_rng(1)), keep) and len(calls) == once
    other = f(0.041, np.random.default_rng(2))
    assert len(calls) == 2 * once and not np.array_equal(other, keep)


# ── the dates, and what a booking holds ──────────────────────────────────────

def test_the_dates_are_the_expiry_and_each_anniversary_that_leaves_a_year():
    d = exercise_dates(date(2027, 12, 14), date(2027, 12, 16), date(2032, 12, 16))
    assert d == [date(2027, 12, 14), date(2028, 12, 14), date(2029, 12, 14), date(2030, 12, 13), date(2031, 12, 12)]      # the 14ths of 2030 and 2031 fall on a weekend
    assert exercise_dates(date(2027, 12, 14), date(2027, 12, 16), date(2028, 12, 16)) == [date(2027, 12, 14)]             # one year of swap: one date
    terms = {"exercise_type": "BERMUDAN", "exercise_schedule_y": schedule_years(d, date(2026, 12, 14))}
    assert booked_dates(terms, date(2026, 12, 14), d[0]) == d                                                             # read back to the day
    assert booked_dates({**terms, "exercise_type": "EUROPEAN"}, date(2026, 12, 14), d[0]) is None
    assert booked_dates({"exercise_type": "BERMUDAN"}, date(2026, 12, 14), d[0]) is None


def test_dates_into_one_swap_are_worth_the_european_and_dates_into_what_is_left_are_worth_more():
    """The fault this module mends: every date delivered the same forward swap, and that right is worth its European."""
    curve = Curve(valuation_date=ASOF, flat_rate=0.0375)
    start, end = ASOF + timedelta(days=1098), ASOF + timedelta(days=1098 + 3653)
    expiry = start - timedelta(days=2)
    early = [ASOF + timedelta(days=365), ASOF + timedelta(days=730), expiry]
    args = (N, 0.0382, True, expiry, start, end)
    old = price_bermudan(*args, early, A_, curve, ASOF, sigma=SIG, greeks=False)
    new = price_bermudan(*args, exercise_dates(expiry, start, end), A_, curve, ASOF, sigma=SIG, greeks=False)
    assert old["npv"] == pytest.approx(old["european_npv"], rel=1e-4)
    assert new["european_npv"] == pytest.approx(old["european_npv"], rel=1e-9)
    assert new["npv"] > 1.3 * new["european_npv"]
    # a surface that slopes does not move it: the dates that add nothing are not in the fit
    vols = [60.0, 75.0, 90.0]
    sloped = price_bermudan(*args, early, A_, curve, ASOF, vols_bp=vols, greeks=False)
    assert sloped["npv"] == price_bermudan(*args, [expiry], A_, curve, ASOF, vols_bp=vols[2:], greeks=False)["npv"] and sloped["exercise_dates"] == [expiry]


def test_a_date_that_delivers_nothing_new_or_nothing_at_all_is_left_out():
    first, last = date(2027, 12, 16), date(2031, 12, 16)
    d = exercise_dates(date(2027, 12, 14), first, date(2032, 12, 16))
    assert that_count(d, first, last) == d
    assert that_count([date(2026, 12, 14), date(2027, 6, 14)] + d, first, last) == d                    # before the swap starts, all into one swap
    assert that_count(d + [date(2032, 6, 1)], first, last) == d                                         # after its last period has begun
    assert that_count([date(2032, 6, 1)], first, last) == []


# ── P&L: the booked option on the function its ticket is priced by ───────────

def _market(on, bump=0.0):
    from tests.test_fx_option import FakeMarket
    grid = [{"tenor": f"{e}x{t}", "rate": v + bump} for e, v in (("1Y", 92.0), ("2Y", 90.0), ("3Y", 88.0), ("5Y", 84.0)) for t in ("1Y", "2Y", "5Y")]
    return FakeMarket(on, {"USD_SOFR": [{"tenor": "1Y", "rate": 3.75}], "USD_SWVOL_ATM": grid})


def _booked_value(on, terms=None, bump=0.0, moved=False):
    from unittest.mock import patch

    from pnl.valuation import _value_swaption
    it = {"exercise_type": "BERMUDAN", "strike": K, "is_payer": True, "side": "BUY", "expiry_date": "2027-12-14"}
    legs = [{"leg_type": "FIXED", "direction": "PAY", "notional": N, "fixed_rate": K, "payment_frequency": "ANNUAL", "currency": "USD", "discount_curve_id": "USD_SOFR",
             "effective_date": "2027-12-16", "maturity_date": "2032-12-16"}, {"leg_type": "FLOAT", "direction": "RECEIVE", "notional": N, "effective_date": "2027-12-16", "maturity_date": "2032-12-16"}]
    trade = SimpleNamespace(id="b", user_id="u", terms={**it, **(terms or {})}, trade_date=date(2026, 12, 14), notional=N, notional_ccy="USD", discount_curve_id="USD_SOFR", structure="BERMUDAN")
    with patch("pnl.valuation._trade_legs", return_value=legs), patch("api.routes.pricer._build_curve", side_effect=lambda ci, vd, db, uid: Curve(vd, flat_rate=0.0375)), \
         patch("ccr.calibration.mean_reversion", return_value=A_):
        mkt = _market(on, bump)
        if moved:
            mkt.moved = True                                        # as pnl.market.Market marks a market a ladder or VaR has moved
        return _value_swaption(None, {"sub": "u"}, trade, on, mkt)


def test_a_booked_bermudan_is_revalued_as_one_and_reads_the_surface():
    day, start, end = date(2026, 12, 14), date(2027, 12, 16), date(2032, 12, 16)
    dates = exercise_dates(date(2027, 12, 14), start, end)
    held = {"exercise_schedule_y": schedule_years(dates, day)}
    v, up = _booked_value(day, held), _booked_value(day, held, bump=1.0)
    assert "Bermudan" in v["model"] and up["npv"] - v["npv"] == pytest.approx(v["vega"], rel=0.02)
    # booked with no list, it is the option its record states: exercised on the expiry date alone
    eu = _booked_value(day)
    assert "Bermudan" not in str(eu.get("model")) and v["npv"] > 1.05 * eu["npv"] > 0
    # booked before 0.69.0, with dates up to the expiry that all deliver the one swap: the European, to the cent
    assert _booked_value(day, {"exercise_schedule_y": [0.25, 0.5, 1.0]})["npv"] == eu["npv"]
    # a date with nothing left to deliver does not stop the trade being valued
    assert _booked_value(day, {"exercise_schedule_y": held["exercise_schedule_y"] + [5.8]})["npv"] == pytest.approx(v["npv"], rel=1e-9)
    # past its first date it is an option still, on the dates left; past its last, with no exercise
    # recorded and no market saved to read one from, nothing is left and it says so (settlement/exercise.py)
    later = _booked_value(date(2029, 6, 1), held)
    assert later["npv"] > 0 and "3 Europeans" in later["model"]
    gone = _booked_value(date(2032, 1, 5), held)
    assert gone["npv"] == gone["ir01"] == 0.0 and gone["exercise"]["outcome"] == "LAPSED" and "no exercise recorded" in gone["model"]
    # a day's theta is the next day's value less today's
    assert _booked_value(day + timedelta(days=1), held)["npv"] - v["npv"] == pytest.approx(v["theta"], abs=0.02 * abs(v["theta"]) + 25.0)
    # on a market a ladder or VaR has moved the value is the same, and its own sensitivities are not worked out
    from pnl.market import Market
    saved = Market(None, "u", day)
    assert not saved.moved and saved.override("USD_SOFR", []).moved
    asked = _booked_value(day, held, bump=1.0, moved=True)
    assert asked["npv"] == up["npv"] and asked["vega"] is asked["ir01"] is asked["theta"] is None
