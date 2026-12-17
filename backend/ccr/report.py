"""The book by counterparty: netting set, both measures, CSA, exposure, CVA, limits; storage and the batch."""
from __future__ import annotations

import json
import logging
import math
import time
import uuid
from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from ccr import calibration as C
from ccr.exposure import csa_from_counterparty, cva as cva_of, exposures
from ccr.simulate import deflator as deflator_of, simulate
from ccr.valuation import NettingSet, flows_per_step, lagged_set, netted_paths, rate_goes_back
from db.models import Counterparty, Trade
from pnl.explain import LIVE
from pnl.market import Market
from pnl.report import fx_to_usd
from pnl.valuation import _curve_input

log = logging.getLogger("rijeka.ccr")
DEFAULTS = {"n_paths": 2000, "drift_mode": "zero", "window_days": 730, "cp_cds_bp": 85.0, "lgd": 0.40, "sampling": "HISTORICAL"}


def tables_present(db: Session) -> bool:
    try:
        return int(db.execute(text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'ccr_daily'")).scalar() or 0) == 1
    except Exception:
        db.rollback(); return False


def settings(db: Session, firm_id) -> dict:
    out = dict(DEFAULTS)
    if firm_id is None:
        return out
    r = None
    for cols in ("ccr_paths, ccr_drift, window_days, ccr_sampling", "ccr_paths, ccr_drift, window_days"):   # ccr_sampling: 2026-10-31_risk_methods.sql
        try:
            r = db.execute(text(f"SELECT {cols} FROM risk_settings WHERE firm_id = :f"), {"f": str(firm_id)}).first()
            break
        except Exception:
            db.rollback()
    if r:
        if r.ccr_paths: out["n_paths"] = int(r.ccr_paths)
        if r.ccr_drift: out["drift_mode"] = str(r.ccr_drift)
        if r.window_days: out["window_days"] = int(r.window_days)
        if getattr(r, "ccr_sampling", None): out["sampling"] = str(r.ccr_sampling)
    return out


def _curves(db: Session, uid: str, mkt: Market, keys: list[str], asof: date) -> dict[str, Any]:
    from api.routes.pricer import _build_curve
    out = {}
    for key in keys:
        cid = key.split(":", 1)[1]
        out[key] = _build_curve(_curve_input(cid, mkt.quotes(cid)), asof, db, uid)
    return out


def _zero_1y(curve, asof: date) -> float:
    from ccr.simulate import add_months
    try:
        return -math.log(max(float(curve.df(add_months(asof, 12))), 1e-9))
    except Exception:
        return 0.03


def netting_set_paths(db: Session, user: dict, cp, trades: list, asof: date, mkt: Market, st: dict, tpl, exposure: bool = True) -> dict[str, Any]:
    """The netting set on the credit engine's risk-neutral paths: the set, the calibrations, the curves and spots, the
    counterparty's CSA and IM, the netted paths V_rn, the USD discount grid p0 and the gross notional. counterparty_report
    builds its report from this; the capital route re-runs its waterfall on the same V_rn under other CSAs."""
    uid = user["sub"]
    ns = NettingSet(db, user, trades, asof, mkt=mkt)
    base = {"counterparty_id": str(cp.id) if cp else None, "counterparty": cp.name if cp else "UNASSIGNED",
            "csa": {"type": getattr(cp, "csa_type", None), "threshold_m": float(getattr(cp, "csa_threshold_m", 0) or 0), "mta_k": float(getattr(cp, "csa_mta_k", 0) or 0)} if cp else None,
            "trades": len(trades), "simulated": len(ns.items), "skipped": ns.skipped, "options": ns.options}
    out: dict[str, Any] = {"base": base, "ns": ns, "empty": True}
    if not ns.items:
        return out
    currencies, pairs = sorted(ns.currencies), sorted(ns.pairs)
    rn = C.risk_neutral(db, uid, currencies, pairs)
    rw = (C.real_world(db, tpl, currencies, pairs, asof, int(st["window_days"]), st["drift_mode"]) if tpl else rn) if exposure else rn
    if exposure and rw is not rn:
        # the firm's choice for the exposure run: blocks of observed changes (default) or Gaussian shocks
        rw.sampling = str(st.get("sampling", "HISTORICAL")).upper() if rw.panel is not None else "GAUSSIAN"
    rate_keys = [k for k in rn.order if k.startswith("RATES:")]
    curves = _curves(db, uid, mkt, rate_keys, asof)
    spots = {f"SPOT:{p}": mkt.spot(p) for p in pairs}
    missing = [p for p, s in zip(pairs, spots.values()) if not s]
    if missing:
        out["missing"] = missing
        return out
    from api.routes.currencies import POLICY_RATE_PCT
    spot_rates, flat_base = {}, {}
    for p in pairs:
        quote, b = p[3:], p[:3]
        rq = _zero_1y(curves[f"RATES:{C.CURVE_OF.get(quote, quote + '_OIS')}"], asof)
        bkey = f"RATES:{C.CURVE_OF.get(b)}" if b in C.CURVE_OF else None
        if bkey and bkey in curves:
            rb = _zero_1y(curves[bkey], asof)
        else:
            flat = mkt.single(f"{b}_FUNDING", "FLAT") if b not in C.CURVE_OF and mkt.single(f"{b}_FUNDING", "FLAT") is not None else mkt.single(f"{b}_FLAT", "FLAT")
            rb = float(flat if flat is not None else POLICY_RATE_PCT.get(b, 0.0)) / 100.0
            flat_base[p] = rb
        spot_rates[f"SPOT:{p}"] = (rq, rb)
    fx = {c: (fx_to_usd(mkt, c) or 0.0) for c in set(currencies) | {"USD"}}
    months, n_paths = ns.months, int(st["n_paths"])
    csa = csa_from_counterparty(cp) if cp else csa_from_counterparty(None)
    if cp is not None:
        # the schedule when one is recorded (instruments, rail, carries): its economic CSA; else the record's own terms
        from collateral.regimes import regime_for
        csa = regime_for(db, user["sub"], cp, csa, mkt, asof).economic_csa()
    # IM for a CSA that exchanges it is the engine's own estimate from these paths (pricing/xva_engine.model_im):
    # no sensitivity ladder and no weights are read for it
    # risk neutral: the XVA reserve levels (the P&L's), always
    p_rn = simulate(rn, curves, spots, spot_rates, asof, months, n_paths, seed=7)
    V_rn, today = netted_paths(ns, p_rn, fx, flat_base)
    usd_key = next((k for k in rate_keys if k.endswith("USD_SOFR")), rate_keys[0])
    p0 = [float(p_rn.p0[usd_key](tt)) for tt in p_rn.t] + [float(p_rn.p0[usd_key](float(p_rn.t[-1]) + 1 / 12))]
    gross = sum(abs(float(it["trade"].notional or 0)) * fx.get((it["trade"].notional_ccy or "USD").upper(), 1.0) for it in ns.items)
    out.update(empty=False, rn=rn, rw=rw, rate_keys=rate_keys, curves=curves, spots=spots, spot_rates=spot_rates, flat_base=flat_base, fx=fx,
               months=months, n_paths=n_paths, csa=csa, p_rn=p_rn, V_rn=V_rn, today=today, p0=p0, gross=gross,
               # each path's own discounting on the curve p0 is read from, over that curve's (0.53.0): the charges
               # are on the exposure discounted on its path
               deflator=deflator_of(p_rn, usd_key),
               usd_key=usd_key, pairs=pairs, currencies=currencies)
    return out


def counterparty_report(db: Session, user: dict, cp, trades: list, asof: date, mkt: Market, st: dict, tpl, exposure: bool = True) -> dict[str, Any]:
    """exposure=False computes only the risk-neutral XVA levels (the P&L's reserve), skipping the real-world run."""
    t0 = time.time()
    P = netting_set_paths(db, user, cp, trades, asof, mkt, st, tpl, exposure)
    base, ns = P["base"], P["ns"]
    if P["empty"]:
        if P.get("missing"):
            return {**base, "empty": True, "skipped": ns.skipped + [{"trade_ref": "*", "reason": f"no spot for {', '.join(P['missing'])}"}]}
        return {**base, "empty": True}
    rn, rw, curves, spots, spot_rates, flat_base, fx = P["rn"], P["rw"], P["curves"], P["spots"], P["spot_rates"], P["flat_base"], P["fx"]
    months, n_paths, csa, p_rn, V_rn, today, p0, gross = P["months"], P["n_paths"], P["csa"], P["p_rn"], P["V_rn"], P["today"], P["p0"], P["gross"]
    # how the value a margin period back is read; a caller that sets two runs side by side gives both the same answer
    exact = rate_goes_back(ns) if st.get("exact_lag") is None else bool(st["exact_lag"])
    # real world: exposure (the credit page's)
    if exposure:
        p_rw = simulate(rw, curves, spots, spot_rates, asof, months, n_paths, seed=7)
        V_rw, today = netted_paths(ns, p_rw, fx, flat_base)
        flows = flows_per_step(ns, p_rw, fx, flat_base=flat_base) if csa.collateralised else None
        ex = exposures(V_rw, p_rw.t, csa, flows=flows, lag_values=lagged_set(ns, p_rw, fx, exact) if csa.collateralised else None)
    else:
        p_rw, ex = p_rn, None
    # KVA on each trade's own asset class (the rows the capital report charges on): without them every set took
    # the interest-rate add-on on its gross notional
    from ccr.saccr_map import rows_of_paths
    try:
        saccr_rows, saccr_notes = rows_of_paths(P, mkt, asof)
    except Exception as e:      # noqa: BLE001  a set that could be valued is still reported: the old charge, and a word
        log.warning("SA-CCR rows of the set could not be built: %s", type(e).__name__)
        saccr_rows, saccr_notes = [], ["the set's SA-CCR rows could not be built: its capital charge is the interest-rate add-on on the gross notional"]
    if not saccr_rows and not saccr_notes:
        saccr_notes = ["no trade of the set maps to an SA-CCR row: its capital charge is the interest-rate add-on on the gross notional"]
    cv = cva_of(V_rn, p_rn.t, p0, csa, gross, cp_cds_bp=float(st["cp_cds_bp"]), lgd=float(st["lgd"]),
                flows=flows_per_step(ns, p_rn, fx, flat_base=flat_base) if csa.collateralised else None,
                maturity_y=max((ns.max_maturity - asof).days / 365.0, 1 / 12), deflator=P.get("deflator"), saccr=saccr_rows, lag_values=lagged_set(ns, p_rn, fx, exact) if csa.collateralised else None)
    grid = [d.isoformat() for d in p_rw.grid[1:]]
    out = {**base, "empty": False, "exact_lag": exact, "asof": asof.isoformat(), "grid": grid, "t": [float(x) for x in p_rw.t[1:]], "n_paths": n_paths, "months": months,
           "csa_model": {"preset": csa.preset, "collateralised": csa.collateralised, "threshold_usd": csa.threshold_cp, "mta_usd": csa.mta, "mpor_days": csa.mpor_days, "im_exchanged": csa.im_exchanged},
           "trades_today": today, "gross_notional_usd": gross,
           "xva": {k: v for k, v in cv.items() if k not in ("ee_rn", "pfe95_rn")}, "ee_rn": cv["ee_rn"], "pfe95_rn": cv["pfe95_rn"],
           # what the mapping to SA-CCR rows said (a cryptoasset run in a class its ticket does not default to, a
           # stand-in rate, a trade it could not map): the capital report shows these, and so does this one
           "capital_basis": "SA-CCR on the set's own rows, each trade in its asset class and hedging set" if saccr_rows else "the interest-rate add-on on the gross notional",
           "capital_notes": list(saccr_notes),
           "calibration": {"risk_neutral": rn.as_dict()}, "measures": {"xva": "RISK_NEUTRAL"}, "seconds": round(time.time() - t0, 1)}
    if ex is not None:
        out.update(exposure={k: v for k, v in ex.items() if k not in ("mean_collateral",)}, mean_collateral=ex["mean_collateral"])
        out["calibration"]["real_world"] = rw.as_dict(); out["measures"]["exposure"] = "REAL_WORLD"; out["sampling"] = rw.sampling
    # the vol a swaption was valued at on the paths (ccr/options.hw_implied_vol), beside the market quote
    for it in ns.items:
        if it.get("kind") == "SWAPTION" and it.get("hw_vol_bp") is not None:
            for o in ns.options:
                if o.get("trade_ref") == it["trade"].trade_ref and "SWAPTION" in str(o.get("kind", "")):
                    o["vol_bp_on_paths"] = round(float(it["hw_vol_bp"]), 2)
                    o["vol_source"] = f"{o.get('vol_source', '')}; valued on the paths at the Hull-White implied vol"

    return out


def report(db: Session, user: dict, asof: Optional[date] = None, only_counterparty: Optional[str] = None, progress: Optional[dict] = None, exposure: bool = True) -> dict[str, Any]:
    """The counterparty credit report for a book, made with one reading of what its valuations read unchanged
    (db/reading.py)."""
    from db.reading import one_reading
    with one_reading():
        return _report(db, user, asof, only_counterparty, progress, exposure)


def _report(db: Session, user: dict, asof: Optional[date] = None, only_counterparty: Optional[str] = None, progress: Optional[dict] = None, exposure: bool = True) -> dict[str, Any]:
    uid = user["sub"]
    from risk.report import firm_of, template_uid
    dates = Market.dates(db, uid, upto=asof or date.today())
    if not dates:
        return {"date": None, "counterparties": [], "note": "No market dates: save or snap a curve first."}
    asof = asof if asof and asof in dates else dates[-1]
    mkt = Market(db, uid, asof)
    st = settings(db, firm_of(db, uid))
    tpl = template_uid(db)
    trades = [t for t in db.query(Trade).filter(Trade.user_id == uid).all() if t.status in LIVE]
    cps = {c.id: c for c in db.query(Counterparty).filter(Counterparty.user_id == uid).all()}
    groups: dict = {}
    for t in trades:
        groups.setdefault(t.counterparty_id, []).append(t)
    out = []
    items = [(cid, ts) for cid, ts in groups.items() if not only_counterparty or str(cid) == only_counterparty]
    for n, (cid, ts) in enumerate(items):
        if progress is not None:
            progress.update(current=cps.get(cid).name if cps.get(cid) else "UNASSIGNED", done=n, total=len(items))
        try:
            out.append(counterparty_report(db, user, cps.get(cid), ts, asof, mkt, st, tpl, exposure=exposure))
        except Exception as e:          # noqa: BLE001
            db.rollback()
            log.warning("ccr: %s failed: %s", cid, e)
            out.append({"counterparty_id": str(cid) if cid else None, "counterparty": cps.get(cid).name if cps.get(cid) else "UNASSIGNED", "trades": len(ts), "error": str(e)[:200], "empty": True})
    rep = {"date": asof.isoformat(), "dates": [d.isoformat() for d in dates[-40:]], "settings": st, "counterparties": out, "quantiles": ["95", "97.5", "99"],
           "totals": {"peak_pfe95_usd": sum(c["exposure"]["peak_pfe95_usd"] for c in out if not c.get("empty") and c.get("exposure")),
                      "epe_1y_usd": sum(c["exposure"]["epe_1y_usd"] for c in out if not c.get("empty") and c.get("exposure")),
                      "current_exposure_usd": sum(c["exposure"]["current_exposure_usd"] for c in out if not c.get("empty") and c.get("exposure")),
                      "cva_usd": sum(c["xva"]["cva_usd"] for c in out if not c.get("empty")), "counterparties": len(out)},
           "generated_at": datetime.now(timezone.utc).isoformat(), "tables": tables_present(db)}
    rep["limits"] = _limits(db, uid, rep)
    rep["breaches"] = sum(1 for x in rep["limits"] if x["status"] == "BREACH")
    return rep


def _limits(db: Session, uid: str, rep: dict) -> list[dict]:
    from risk import limits as L
    from risk.report import firm_of
    lims = [l for l in L.list_limits(db, firm_of(db, uid)) if l["metric"].upper().split(":")[0] in ("PFE_PEAK", "PFE", "EPE", "CVA", "CE")]
    return L.evaluate(lims, {"ladder_rows": [], "var": {}, "stress": [], "ccr": {c["counterparty"]: c for c in rep["counterparties"] if not c.get("empty")}})


def _num(x):
    """Plain float for a database parameter (numpy scalars are not understood by the driver)."""
    return None if x is None else float(x)


def store(db: Session, user: dict, rep: dict) -> dict:
    if not tables_present(db) or not rep.get("date"):
        return {"stored": False}
    n = 0
    for c in rep["counterparties"]:
        slim = {k: v for k, v in c.items() if k not in ("mean_collateral", "ee_rn", "pfe95_rn")}
        db.execute(text("INSERT INTO ccr_daily (id, user_id, run_date, counterparty_id, counterparty, report, peak_pfe95, epe_1y, cva, current_exposure) "
                        "VALUES (:id, :u, :d, :c, :n, CAST(:r AS jsonb), :p, :e, :v, :ce) ON CONFLICT (user_id, run_date, counterparty) DO UPDATE SET report = EXCLUDED.report, "
                        "peak_pfe95 = EXCLUDED.peak_pfe95, epe_1y = EXCLUDED.epe_1y, cva = EXCLUDED.cva, current_exposure = EXCLUDED.current_exposure, counterparty_id = EXCLUDED.counterparty_id, created_at = now()"),
                   {"id": str(uuid.uuid4()), "u": user["sub"], "d": rep["date"], "c": c.get("counterparty_id"), "n": c["counterparty"], "r": json.dumps(slim, default=str),
                    "p": _num((c.get("exposure") or {}).get("peak_pfe95_usd")), "e": _num((c.get("exposure") or {}).get("epe_1y_usd")), "v": _num((c.get("xva") or {}).get("cva_usd")),
                    "ce": _num((c.get("exposure") or {}).get("current_exposure_usd"))})
        n += 1
    db.commit()
    return {"stored": True, "rows": n, "date": rep["date"]}


def latest_stored(db: Session, uid: str) -> Optional[dict]:
    if not tables_present(db):
        return None
    try:
        rows = db.execute(text("SELECT run_date, counterparty, report, created_at FROM ccr_daily WHERE user_id = :u AND run_date = "
                               "(SELECT max(run_date) FROM ccr_daily WHERE user_id = :u) ORDER BY counterparty"), {"u": uid}).all()
    except Exception:
        db.rollback(); return None
    if not rows:
        return None
    cps = [r.report for r in rows]
    rep = {"date": rows[0].run_date.isoformat(), "stored_at": max(r.created_at for r in rows).isoformat(), "counterparties": cps, "quantiles": ["95", "97.5", "99"],
           "totals": {"peak_pfe95_usd": sum(c["exposure"]["peak_pfe95_usd"] for c in cps if not c.get("empty")),
                      "epe_1y_usd": sum(c["exposure"]["epe_1y_usd"] for c in cps if not c.get("empty")),
                      "current_exposure_usd": sum(c["exposure"]["current_exposure_usd"] for c in cps if not c.get("empty")),
                      "cva_usd": sum((c.get("xva") or {}).get("cva_usd", 0.0) for c in cps if not c.get("empty")), "counterparties": len(cps)}, "from_store": True, "tables": True}
    rep["limits"] = _limits(db, uid, rep)
    rep["breaches"] = sum(1 for x in rep["limits"] if x["status"] == "BREACH")
    return rep
