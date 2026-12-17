"""One trade, one market, one date, through the production pricers: the swap and option
pricers behind POST /price for rates trades, the currency forward pricer for FX and digital
assets. The market is handed over explicitly (as-of quotes), never read as 'latest' here."""
from __future__ import annotations

import logging
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any, Optional

from sqlalchemy.orm import Session

from pnl.market import Market

log = logging.getLogger("rijeka.pnl")

# the curves a trade is valued on, in the order the explain moves them
def trade_curves(trade) -> list[str]:
    from api.routes.currencies import CURRENCY_INSTRUMENTS, CURVE_FOR, is_crypto, split_pair
    itype = str(trade.instrument_type or "").upper()
    if itype in CURRENCY_INSTRUMENTS:
        pair, _ = _currency_terms(trade)
        base, quote = split_pair(pair)
        out = [CURVE_FOR.get(quote) or "USD_SOFR"]
        if is_crypto(base):
            out.append(f"{base}_FUNDING")
        else:
            bc = CURVE_FOR.get(base)
            out += [c for c in (bc, f"{base}_FLAT") if c]
        if itype in ("FX_OPTION", "CRYPTO_OPTION"):
            out.append(f"{pair}_VOL")              # the option's vol surface: a curve of its own in the explain and the ladder
        return out
    ids = [c for c in dict.fromkeys([trade.discount_curve_id, trade.forecast_curve_id]) if c]
    ids = ids or ["USD_SOFR"]
    if itype in SWAPTIONS:                        # the option's ATM surface: a vol factor in the explain, the ladder and VaR
        ids.append(f"{str(trade.notional_ccy or 'USD').upper()}_SWVOL_ATM")
    return ids


def points_curve(trade) -> Optional[str]:
    from api.routes.currencies import CURRENCY_INSTRUMENTS
    if str(trade.instrument_type or "").upper() in CURRENCY_INSTRUMENTS:
        pair, t = _currency_terms(trade)
        return None if t["shape"] == "SPOT" else f"{pair}_FWD"
    return None


def spot_curve(trade) -> Optional[str]:
    from api.routes.currencies import CURRENCY_INSTRUMENTS
    if str(trade.instrument_type or "").upper() in CURRENCY_INSTRUMENTS:
        pair, _ = _currency_terms(trade)
        return f"{pair}_SPOT"
    return None


def _currency_terms(trade) -> tuple[str, dict]:
    t = dict(trade.terms or {})
    itype = str(trade.instrument_type or "").upper()
    from settlement import rule
    if itype in rule.INSTRUMENTS:
        # a digital asset's terms are read in one place, the one the settlement rule reads them in
        k = rule.parse(trade)
        pair = k["pair"]
        if k["shape"] == "FORWARD":
            terms = {"notional": k["notional"], "K": k["strike"], "settle": k["settle"], "shape": "NDF", "fixing_date": k["fixing_date"]}
        else:
            terms = {"notional": k["notional"], "K": k["strike"], "shape": "OPTION", "option_type": k["option_type"], "expiry": k["expiry"],
                     "settle": k["settle"], "settlement_type": "NON_DELIVERABLE", "style_fields": k["style_fields"]}
    elif itype == "FX_OPTION":
        pair = str(t.get("currency_pair") or f"{t.get('base_currency', '')}{t.get('quote_currency', '')}").upper()
        terms = {"notional": float(t.get("base_notional") or trade.notional), "K": float(t["strike"]) if t.get("strike") not in (None, "") else None,
                 "shape": "OPTION", "option_type": str(t.get("option_type") or "CALL").upper(), "expiry": date.fromisoformat(str(t["expiry_date"])),
                 "settle": date.fromisoformat(str(t.get("settlement_date") or trade.maturity_date)),
                 "settlement_type": str(t.get("settlement_type") or "DELIVERABLE").upper(), "style_fields": dict(t)}
    else:
        pair = str(t.get("currency_pair") or f"{t.get('base_currency', '')}{t.get('quote_currency', '')}").upper()
        terms = {"notional": float(t.get("base_notional") or trade.notional), "K": float(t["forward_rate"]) if t.get("forward_rate") not in (None, "") else None,
                 "settle": date.fromisoformat(str(t.get("value_date") or trade.maturity_date)),
                 "shape": "SPOT" if itype == "FX_SPOT" else "NDF" if itype == "NDF" else "FORWARD"}
        k = rule.terms_of(trade) if itype == rule.CURRENCY_NDF else None
        if k is not None:
            # a currency NDF's fixing date and the currency it settles in, as the settlement rule reads them
            terms["fixing_date"], terms["settle_in_base"] = k["fixing_date"], k["settle_in_base"]
    terms["direction"] = str(t.get("direction") or "BUY")
    return pair, terms


def _curve_input(curve_id: str, quotes: Optional[list[dict]]):
    from api.routes.pricer import CurveInput, CurveQuote, _map_qt
    if not quotes:
        return CurveInput(curve_id=curve_id)                  # the pricer falls back to its latest snapshot; flagged by the caller
    # snapshots store percent (3.94); the pricer's explicit quotes are decimals (0.0394)
    return CurveInput(curve_id=curve_id, quotes=[CurveQuote(tenor=q["tenor"], quote_type=_map_qt(q.get("quote_type", "OIS")), rate=float(q["rate"]) / 100.0,
                                                            day_count=q.get("day_count")) for q in quotes if q.get("rate") is not None])


_LEG_ATTRS = ("id", "leg_ref", "leg_seq", "leg_type", "direction", "currency", "notional", "notional_type", "notional_schedule", "effective_date",
              "maturity_date", "first_period_start", "last_period_end", "day_count", "payment_frequency", "reset_frequency", "bdc", "stub_type",
              "payment_lag", "fixed_rate", "fixed_rate_schedule", "spread", "spread_schedule", "forecast_curve_id", "discount_curve_id", "cap_rate",
              "floor_rate", "embedded_options", "leverage", "ois_compounding", "terms")


def legs_for_pricer(trade) -> list[dict]:
    """Projection-shaped leg dicts (the event stream's) → the dicts the pricer builds from ORM legs,
    completed from the trade the way booking completes them."""
    from api.routes._leg_defaults import complete_leg
    from api.routes.pricer import _leg_to_dict
    out = []
    for raw in trade._legs:
        ns = SimpleNamespace(**{**{a: None for a in _LEG_ATTRS}, **{k: v for k, v in dict(raw).items() if k in _LEG_ATTRS}})
        d = _leg_to_dict(ns)
        d = complete_leg(d, effective_date=str(trade.effective_date) if trade.effective_date else None,
                         maturity_date=str(trade.maturity_date) if trade.maturity_date else None,
                         discount_curve_id=trade.discount_curve_id, forecast_curve_id=trade.forecast_curve_id, currency=trade.notional_ccy)
        out.append(d)
    return out


def value(db: Session, user: dict, trade, val_date: date, mkt: Market) -> dict[str, Any]:
    """{npv, ccy, ir01, ir01_disc, spot01, theta, asof: {curve_id: snapshot date}, fallback: [curve ids valued on 'latest']}"""
    from api.routes.currencies import CURRENCY_INSTRUMENTS
    itype = str(trade.instrument_type or "").upper()
    if itype in CURRENCY_INSTRUMENTS:
        return _value_currency(db, user, trade, val_date, mkt)
    if itype in SWAPTIONS:
        v = _value_swaption(db, user, trade, val_date, mkt)
        if v is not None:
            return v
    from api.routes.pricer import PriceRequest, price_trade
    ids = trade_curves(trade)
    fallback = [c for c in ids if mkt.quotes(c) is None]
    if getattr(trade, "_legs", None) is not None:
        # a trade as it stood before an amendment (pnl.explain.shadow_trade): its legs are not in the
        # database under this id, so they are handed to the pricer through its snapshot cache
        from api.routes.pricer import _remember_trade
        _remember_trade(str(trade.id), str(user["sub"]), trade, legs_for_pricer(trade))
    req = PriceRequest(trade_id=str(trade.id), valuation_date=val_date, curves=[_curve_input(c, mkt.quotes(c)) for c in ids])
    p = price_trade(req, db, user)
    return {"npv": float(p.get("npv") or 0.0), "ccy": (p.get("npv_ccy") or p.get("currency") or trade.notional_ccy or "USD").upper(),
            "ir01": p.get("ir01"), "ir01_disc": p.get("ir01_disc"), "spot01": None, "theta": p.get("theta"),
            "asof": {c: mkt.snapshot_date(c) for c in ids}, "fallback": fallback}


def priced_legs(db: Session, user: dict, trade, val_date: date, mkt: Market) -> list[dict]:
    """A rates trade's legs as the pricer values them on this market, with every cashflow (the fixing ladder reads
    their periods: risk/fixings.py). One pricing, asked for where it is needed: the legs are not kept in `value`'s
    result, which is memoised for every date and bumped market a VaR or a ladder reprices on."""
    from api.routes.pricer import PriceRequest, price_trade
    ids = trade_curves(trade)
    if getattr(trade, "_legs", None) is not None:
        from api.routes.pricer import _remember_trade
        _remember_trade(str(trade.id), str(user["sub"]), trade, legs_for_pricer(trade))
    req = PriceRequest(trade_id=str(trade.id), valuation_date=val_date, curves=[_curve_input(c, mkt.quotes(c)) for c in ids])
    return price_trade(req, db, user).get("legs") or []


SWAPTIONS = ("IR_SWAPTION",)


def _trade_legs(db: Session, user: dict, trade) -> list[dict]:
    if getattr(trade, "_legs", None) is not None:
        return legs_for_pricer(trade)
    from api.routes.pricer import _leg_to_dict
    from db.models import TradeLeg
    from db.reading import read_once

    def read() -> list[dict]:
        rows = (db.query(TradeLeg).filter(TradeLeg.trade_id == trade.id, TradeLeg.user_id == trade.user_id)
                .order_by(TradeLeg.leg_seq).all())
        return [_leg_to_dict(r) for r in rows]
    # inside a report a trade's legs are read once (db/reading.py); each caller gets legs of its own to complete
    return [dict(l) for l in read_once(("legs", str(trade.id), str(trade.user_id)), read)]


def _value_swaption(db: Session, user: dict, trade, val_date: date, mkt: Market) -> Optional[dict[str, Any]]:
    """A booked European swaption, valued as the option (pricing/swaption.py, Bachelier on the OIS annuity).

    The booking carries the underlying swap's legs; expiry, strike and payer/receiver are read the way
    the exposure engine reads them (ccr/options.swaption_terms: trade.terms first, else the forward start
    of the fixed leg, its rate and its direction; terms.side BUY/SELL, long when absent), and the vol is
    the day's {CCY}_SWVOL_ATM surface, read between its points. Until 2026-11 P&L, VaR, stress and the ladder
    valued a booked swaption as its underlying swap: no option value, a full swap delta, no vega. Once exercised it
    is the swap delivered, from our side, and once lapsed nothing (settlement/exercise.py). None only where the
    booking cannot be read as an option: the swap pricer then says why."""
    from ccr.options import swaption_terms, swaption_vol_bp
    from api.routes.pricer import _build_curve
    from pricing.swaption import price_swaption
    legs = _trade_legs(db, user, trade)
    fixed = next((l for l in legs if str(l.get("leg_type", "")).upper() == "FIXED"), None)
    if fixed is None or not fixed.get("effective_date") or not fixed.get("maturity_date"):
        return None
    terms = swaption_terms(trade, legs, val_date)
    expiry = terms["expiry"]
    from settlement import exercise as EX
    o = EX.of_trade(db, user, trade, legs, val_date, mkt)
    if o is not None:
        ccy = str(fixed.get("currency") or trade.notional_ccy or "USD").upper()
        swap = EX.delivered_trade(trade, legs, o["on"], val_date) if o["outcome"] == "EXERCISED" else None
        if swap is None or not swap._legs:
            return {"npv": 0.0, "ccy": ccy, "ir01": 0.0, "ir01_disc": None, "spot01": None, "theta": 0.0, "asof": {}, "fallback": [], "model": EX.words(o), "exercise": EX.view(o)}
        return {**value(db, user, swap, val_date, mkt), "model": EX.words(o), "exercise": EX.view(o)}
    from pricing.bermudan import booked_dates
    dates = booked_dates(dict(getattr(trade, "terms", None) or {}), getattr(trade, "trade_date", None), expiry)
    ahead = [d for d in dates or [] if d > val_date]
    if len(dates or []) < 2 or not ahead:
        ahead = []
    if expiry is None or (expiry <= val_date and not ahead):
        return None
    start = date.fromisoformat(str(fixed["effective_date"])[:10])
    mat = date.fromisoformat(str(fixed["maturity_date"])[:10])
    freq = str(fixed.get("payment_frequency") or "ANNUAL").upper()
    period_y = {"ANNUAL": 1.0, "SEMI_ANNUAL": 0.5, "SEMIANNUAL": 0.5, "QUARTERLY": 0.25, "MONTHLY": 1 / 12}.get(freq, 1.0)
    if ahead:
        from pricing.bermudan import that_count
        from pricing.swaption import swap_pay_dates
        ahead = that_count(ahead, start, ([start] + swap_pay_dates(start, mat, period_y))[-2])
        if ahead == [expiry]:                       # no date adds anything to the expiry: the European
            ahead = []
        if not ahead and expiry <= val_date:
            return None
    ccy = str(fixed.get("currency") or trade.notional_ccy or "USD").upper()
    cid = fixed.get("discount_curve_id") or trade.discount_curve_id or "USD_SOFR"
    fallback = [] if mkt.quotes(cid) else [cid]
    curve = _build_curve(_curve_input(cid, mkt.quotes(cid)), val_date, db, user["sub"])
    expiry_y = (expiry - val_date).days / 365.0
    tenor_y = max((mat - start).days / 365.25, 0.25)
    vol_bp, vol_src = swaption_vol_bp(mkt, ccy, expiry_y, tenor_y)
    notional = float(fixed.get("notional") or trade.notional or 0.0)
    if ahead:
        # A Bermudan, on the function its ticket is priced by (pricing/bermudan.py): the desk's mean reversion, and σ
        # fitted to this market's vols at its own exercise dates, so a move of the surface moves it. A date that has
        # passed with no exercise recorded on it is read as not exercised (settlement/exercise.py).
        from ccr.calibration import mean_reversion
        from pricing.bermudan import price_bermudan, remaining_tenors
        vols = [swaption_vol_bp(mkt, ccy, e, t)[0] for e, t in remaining_tenors(ahead, start, mat, val_date)]
        a = mean_reversion(db, user["sub"])
        # a moved market (a ladder's bump, one of VaR's days, a stress) is asked for its value only: its own sensitivities
        # would be read by nobody and are four fifths of the work
        risk = not getattr(mkt, "moved", False)
        b = price_bermudan(notional, terms["K"], terms["is_payer"], expiry, start, mat, ahead, a, curve, val_date, period_y, vols_bp=vols, greeks=risk)
        s = terms["sign"]
        own = {k: s * b[k] if risk else None for k in ("ir01", "theta", "vega")}
        return {"npv": s * b["npv"], "ccy": ccy, "ir01_disc": None, "spot01": None, **own, "asof": {cid: mkt.snapshot_date(cid)} if hasattr(mkt, "snapshot_date") else {}, "fallback": fallback,
                "model": f"Hull-White a={a:.4f} σ={b['sigma'] * 1e4:.1f}bp fitted to {len(ahead)} Europeans, {'bought' if s > 0 else 'sold'} Bermudan, next exercise {ahead[0]}"}

    def npv(c):
        r = price_swaption(notional, expiry_y, tenor_y, terms["K"], vol_bp, terms["is_payer"], c, period_y, val_date,
                           swap_effective_date=start, swap_maturity_date=mat)
        if r.error:
            raise ValueError(f"swaption: {r.error}")
        return r
    base = npv(curve)
    sign = terms["sign"]                                     # −1 when we sold the option
    ir01 = sign * (npv(curve.shifted(1.0)).npv - base.npv)   # +1bp zero, the swaps' IR01 definition
    return {"npv": sign * float(base.npv), "ccy": ccy, "ir01": ir01, "ir01_disc": None, "spot01": None, "theta": sign * float(base.theta),
            "vega": sign * float(base.vega), "asof": {cid: mkt.snapshot_date(cid)} if hasattr(mkt, "snapshot_date") else {},
            "fallback": fallback,
            "model": f"Bachelier {vol_bp:.1f}bp ({vol_src}), {'bought' if sign > 0 else 'sold'}, expiry {expiry}"}


def _value_currency(db: Session, user: dict, trade, val_date: date, mkt: Market) -> dict[str, Any]:
    from api.routes.currencies import CURVE_FOR, PIP, POLICY_RATE_PCT, is_crypto, spot_date, split_pair
    from pricing.forward_points import points_at
    from api.routes.pricer import _build_curve
    from pricing.currency_forward import price_currency_forward
    pair, t = _currency_terms(trade)
    base, quote = split_pair(pair)
    crypto = is_crypto(base)
    S = mkt.spot(pair)
    if S is None:
        raise ValueError(f"no {pair} spot on or before {mkt.as_of}")
    qid = CURVE_FOR.get(quote) or "USD_SOFR"
    fallback = [] if mkt.quotes(qid) else [qid]
    q_curve = _build_curve(_curve_input(qid, mkt.quotes(qid)), val_date, db, user["sub"])
    kw: dict[str, Any] = {}
    if crypto:
        kw["base_rate"] = (mkt.single(f"{base}_FUNDING", "FLAT") or 0.0) / 100.0
    else:
        bc = CURVE_FOR.get(base)
        bq = mkt.quotes(bc) if bc else None
        if bq and len(bq) >= 2:
            kw["base_curve"] = _build_curve(_curve_input(bc, bq), val_date, db, user["sub"])
        else:
            flat = mkt.single(f"{base}_FLAT", "FLAT")
            kw["base_rate"] = float(flat if flat is not None else POLICY_RATE_PCT.get(base, 0.0)) / 100.0
    settle = t["settle"] if t["shape"] != "SPOT" else spot_date(val_date, crypto, base, quote)
    # A cash-settled trade (a digital asset's, a currency NDF) from its fixing date on: the stored fixing of the source
    # its terms name, or the stored spot flagged provisional (settlement/rule.py, the one rule; None before the fixing
    # date, and nothing changes).
    fix, fixed_model = None, None
    if crypto or t["shape"] == "NDF":
        from settlement import rule
        fix = rule.settlement(db, user["sub"], trade, val_date, spot=S, cache=getattr(mkt, "_cache", None))
    if settle <= val_date or (t["shape"] == "OPTION" and t["expiry"] <= val_date and settle <= val_date):
        out = {"npv": 0.0, "ccy": quote, "ir01": 0.0, "ir01_disc": 0.0, "spot01": 0.0, "theta": 0.0, "asof": {}, "fallback": fallback, "settled": True}
        if fix is not None:
            # the mark is zero once the settlement date is reached (the cash has left it, which is what P&L means by
            # the mark); the amount that settled is reported beside it, undiscounted
            fix = _with_amount(t, fix)
            out.update(rule.report(fix))
            if fix.get("paid_at_hit"):
                out["model"] = f"settled; {rule.PAID_AT_HIT}"
        return out
    pip = PIP.get(pair, 1.0 if crypto else 1e-4)
    if fix is not None and t["shape"] != "OPTION" and fix["settlement_amount"] is not None:
        # From the fixing date on the trade is one amount in the quote currency on the settlement date (rule.fixed_cash):
        # the fixing against the contract price, or, while no fixing is stored, the stored spot of the fixing date
        # against it, flagged provisional. Never a forward on today's spot: the amount reported and the value are the
        # same cash flow (until 2026-11-10 a provisional forward kept the live value beside an amount on another spot).
        on = (f"fixed {fix['fixing_date']} at {fix['fixing']['value']:g} ({fix['source']})" if fix["fixing"] else
              f"fixing date {fix['fixing_date']} reached, no {fix['source'] or 'named source'} fixing stored: provisional on the {fix['provisional_basis']}")
        in_base = bool(fix.get("settle_in_base")) and abs(float(fix["settlement_amount"])) > 1e-9
        if not in_base:
            return _taxonomy({**rule.fixed_cash(fix["settlement_amount"], val_date, settle, q_curve.df), "ccy": quote,
                              "asof": {qid: mkt.snapshot_date(qid)}, "fallback": fallback, "settled": False,
                              "model": f"{on}: the settlement amount, paid {settle}", **rule.report(fix)}, crypto)
        # An NDF that settles in its base currency: from the fixing date it is that many units of the base currency on
        # the settlement date, which is a forward on them at a contract rate of zero. Valued below as one, so its
        # value in the quote currency still moves with spot and with both curves until it is paid.
        amount = float(fix["settlement_amount"])
        fixed_model = f"{on}: {amount:,.2f} {base} paid {settle}, valued as that amount of {base} delivered on that date"
        t = {**t, "notional": abs(amount), "K": 0.0, "direction": "BUY" if amount > 0 else "SELL", "fixing_date": None, "settle_in_base": False}
    fx_spot = None if crypto else spot_date(val_date, False, base, quote)   # an FX spot quote settles T+2; the forward carries from there
    # a forward that fixes before it settles is read at its fixing date and paid on its settlement date, as the ticket
    # prices it (api/routes/currencies._price)
    fixing = t.get("fixing_date")
    from api.routes.currencies import fixing_read_date
    early = fixing is not None and t["shape"] not in ("OPTION", "SPOT") and val_date < fixing < settle
    read_at = fixing_read_date(fixing, settle, crypto, base, quote) if early else settle      # the date the fixed rate delivers on
    # an NDF settled in its base currency carries the amount from the fixing date to the settlement date on the base curve
    paid = {"payment_date": settle, "settle_in_base": bool(t.get("settle_in_base"))} if read_at != settle else {}
    r = price_currency_forward(base_currency=base, quote_currency=quote, base_notional=t["notional"], forward_rate=t["K"], spot=S,
                               valuation_date=val_date, settlement_date=read_at, quote_curve=q_curve, direction=t["direction"], pip=pip, **paid,
                               spot_date=fx_spot, **kw)
    # The desk's forward mode: on MARKET, quoted forward points ({PAIR}_FWD, as of the market date)
    # replace parity, exactly as the ticket prices (currencies._price). Points are a curve in
    # their own right and get their own attribution step.
    pts = forward_points(mkt, pair)
    if pts and t["shape"] != "SPOT" and market_mode(mkt):
        sd0 = fx_spot or val_date
        days = (read_at - sd0).days                            # points are quoted from the spot date, to the date the forward is read at
        parity_at_settle = r.forward

        def parity_forward(d: int) -> float:
            # the two curves' forward d days from spot (pricing/forward_points.py asks for it only beyond the last quote)
            if d == days:
                return parity_at_settle
            return price_currency_forward(base_currency=base, quote_currency=quote, base_notional=t["notional"], forward_rate=t["K"], spot=S,
                                          valuation_date=val_date, settlement_date=sd0 + timedelta(days=d), quote_curve=q_curve,
                                          direction=t["direction"], pip=pip, spot_date=fx_spot, **kw).forward
        # the same rule as the ticket (currencies._price): quoted points inside the tenors, parity plus the last
        # quoted basis held as a rate beyond them
        f_mkt = S + points_at(pts, days, spot=S, pip=pip, parity_forward=parity_forward).points * pip
        if f_mkt > 0 and r.t > 0:
            from pricing.currency_forward import implied_base_rate, year_fraction
            sd = fx_spot or val_date
            rate_b = implied_base_rate(f_mkt, S, r.df_quote, float(q_curve.df(sd)), r.t, year_fraction(val_date, sd))
            r = price_currency_forward(base_currency=base, quote_currency=quote, base_notional=t["notional"], forward_rate=t["K"], spot=S,
                                       valuation_date=val_date, settlement_date=read_at, quote_curve=q_curve, direction=t["direction"], pip=pip,
                                       spot_date=fx_spot, base_rate=rate_b, **paid)
    if t["shape"] == "OPTION":
        return _taxonomy(_value_fx_option(t, pair, base, quote, S, r, val_date, mkt, qid, fallback, q_curve, kw, fix), crypto)
    out = {"npv": float(r.npv), "ccy": quote, "ir01": getattr(r, "ir01", None), "ir01_disc": getattr(r, "ir01_disc", None),
           "ir01_base": getattr(r, "ir01_base", None), "spot01": getattr(r, "spot01", None), "theta": getattr(r, "theta", None),
           "asof": {qid: mkt.snapshot_date(qid), f"{pair}_SPOT": mkt.snapshot_date(f"{pair}_SPOT")}, "fallback": fallback}
    if fix is not None:               # the fixing date is reached: no contract price to fix against (the value above, flagged), or an amount in the base currency
        from settlement import rule
        out.update(settled=False, **rule.report(fix))
        if fixed_model:
            out["model"] = fixed_model
    return _taxonomy(out, crypto)


def _with_amount(t: dict, fix: dict) -> dict:
    """The rule's answer with the amount of a trade whose settlement date is reached: a forward's is there already;
    an option's is its expired payoff on the rule's price (None when the terms carry no strike to measure it against)."""
    if t["shape"] != "OPTION":
        return fix
    from api.routes.currencies import spec_from
    from settlement import rule
    try:
        spec = spec_from(t.get("style_fields") or {}, t["option_type"], t["K"])
        return rule.with_option_amount(fix, t, spec, spec.strike)
    except (TypeError, ValueError, AttributeError):
        return fix


def _taxonomy(v: dict[str, Any], crypto: bool) -> dict[str, Any]:
    """The desk's names: on a digital asset IR01 is the discounting curve's sensitivity alone and the forward
    basis's is CRYBASIS01 (the negative of the asset-rate bump, which is kept as fund01); on a currency pair both legs are rate curves and IR01 is their sum."""
    if crypto and v.get("ir01_disc") is not None:
        v["fund01"] = v.get("ir01_base") if v.get("ir01_base") is not None else (v["ir01"] - v["ir01_disc"] if v.get("ir01") is not None else None)
        # CRYBASIS01: +1 bp a year on the forward basis (forward over spot, annualised) at a fixed spot and USD curve,
        # which is −1 bp on the funding rate: the negative of fund01 (a long forward is positive)
        v["crybasis01"] = None if v["fund01"] is None else 0.0 - float(v["fund01"])
        v["ir01"] = v["ir01_disc"]
    return v


def _value_fx_option(t: dict, pair: str, base: str, quote: str, S: float, fwd, val_date: date, mkt: Market, qid: str, fallback: list,
                     q_curve=None, base_kw: Optional[dict] = None, fix: Optional[dict] = None) -> dict[str, Any]:
    """A booked FX option on the day's market: the forward engine's forward and discount factor to settlement
    (quoted points or parity, as the account prices), the vol from the day's {PAIR}_VOL snapshot (a desk default
    when there is none, and the result says so), Garman–Kohlhagen on top (pricing/fx_option.py). After expiry and
    before settlement the payoff is fixed: the spot on the expiry date against the strike, discounted. A digital
    asset's is fixed on the stored fixing of the source its terms name (`fix`, settlement/rule.py), and on the
    stored spot, flagged provisional, while none is stored."""
    from api.routes.currencies import spec_from, spot_date
    from pricing.fx_exotic import price_exotic
    from pricing.fx_option import price_fx_option
    from pricing.fx_vol import lookup_vol
    expiry, settle = t["expiry"], t["settle"]
    spec = spec_from(t.get("style_fields") or {}, t["option_type"], t["K"])
    # the desk's record that the barrier was touched, before expiry (settlement/knock.py): knocked in, it is the plain
    # option from here; anything else is an amount that is known
    from settlement import knock as _knock
    touched = _knock.after_touch(t.get("style_fields") or {}, spec, t["direction"]) if expiry > val_date else None
    if touched and touched[0] == "vanilla":
        spec = spec_from({**(t.get("style_fields") or {}), "style": "EUROPEAN"}, t["option_type"], t["K"])
    if spec.strike is None and spec.style != "TOUCH":
        spec.strike = float(fwd.forward)
    K = spec.strike if spec.strike is not None else float(fwd.forward)
    vol_cid = f"{pair}_VOL"
    asof = {qid: mkt.snapshot_date(qid), f"{pair}_SPOT": mkt.snapshot_date(f"{pair}_SPOT"), vol_cid: mkt.snapshot_date(vol_cid)}
    if touched and touched[0] == "fixed":
        from settlement import rule as _rule
        amount = float(touched[1])
        figures = (_rule.fixed_cash(amount, val_date, settle, q_curve.df) if q_curve is not None
                   else {"npv": amount * float(fwd.df_quote) + 0.0, "ir01": 0.0, "ir01_disc": 0.0, "ir01_base": 0.0, "spot01": 0.0, "theta": 0.0})
        return {**figures, "ccy": quote, "vega": 0.0, "asof": asof, "fallback": fallback, "settled": False, "model": touched[2],
                "knock": "recorded", "settlement_amount": amount, "provisional": False}
    if expiry <= val_date:
        from settlement import rule
        if fix is not None and fix["price"] is not None:
            # a digital asset, expired and not yet settled: the payoff on the rule's price (the stored fixing of the
            # source its terms name, else the stored spot of the expiry date, provisional), a barrier's or a touch's
            # final only when its knock state is known. Either way it is one cash flow on the settlement date, valued
            # as a fixed forward's is (rule.fixed_cash)
            fix = rule.with_option_amount(fix, t, spec, K)
            amount = float(fix["settlement_amount"])
            if q_curve is not None:
                figures = rule.fixed_cash(amount, val_date, settle, q_curve.df)
            else:
                figures = {"npv": amount * float(fwd.df_quote) + 0.0, "ir01": 0.0, "ir01_disc": 0.0, "spot01": 0.0, "theta": 0.0}
            on = f" on the {fix['source']} fixing" if fix["fixing"] else f" on the {fix['provisional_basis']}, provisional" if fix.get("provisional_basis") else ""
            knock = {"price": "; the price at expiry is at or beyond the barrier", "unknown": "; knock state not recorded: the amount if the barrier was never touched"}.get(fix["knock"], "")
            if fix.get("paid_at_hit"):
                knock = f"; {rule.PAID_AT_HIT}"
            return {**figures, "ccy": quote, "vega": 0.0, "asof": asof, "fallback": fallback, "settled": False,
                    "model": f"expired {expiry}: fixed payoff{on}, paid {settle}{knock}", **rule.report(fix)}
        # expired, not yet settled: the fixing is the spot of the expiry date (the market as of expiry). A barrier
        # or touch option's knock status is the desk's record (terms.knocked); without one it is read from the
        # expiry spot alone, which the valuation says
        s_exp = Market(mkt.db, mkt.user_id, expiry).spot(pair) if hasattr(mkt, "db") else S
        s_exp = s_exp or S
        npv = rule.option_amount(t, spec, K, s_exp) * float(fwd.df_quote)
        return {"npv": npv, "ccy": quote, "ir01": 0.0, "ir01_disc": 0.0, "spot01": 0.0, "theta": 0.0, "vega": 0.0, "asof": asof,
                "fallback": fallback, "model": f"expired {expiry}: fixed payoff, paid {settle}" + ("" if spec.style in ("EUROPEAN", "AMERICAN", "DIGITAL") or (t.get("style_fields") or {}).get("knocked") is not None else "; knock status not recorded, read from the expiry spot")}
    T_e = (expiry - val_date).days / 365.0
    vol, tier, note = lookup_vol(mkt.quotes(vol_cid), pair, T_e, float(fwd.forward), K, None)
    if tier == "DEFAULT":
        fallback = fallback + [vol_cid]
    if spec.style == "EUROPEAN":
        from api.routes.currencies import is_crypto
        r = price_fx_option(base_currency=base, quote_currency=quote, base_notional=t["notional"], option_type=spec.option_type, strike=K, spot=S,
                            forward=float(fwd.forward), df_quote=float(fwd.df_quote), valuation_date=val_date, expiry_date=expiry, settlement_date=settle,
                            vol=vol, direction=t["direction"], spot_date=spot_date(val_date, is_crypto(base), base, quote))
        return {"npv": float(r.npv), "ccy": quote, "ir01": r.ir01, "ir01_disc": r.ir01_disc, "ir01_base": r.ir01_base, "spot01": r.spot01, "theta": r.theta,
                "vega": r.vega, "asof": asof, "fallback": fallback,
                "model": f"{'Black-76' if is_crypto(base) else 'Garman–Kohlhagen'} {vol * 100:.2f}% ({note})"}
    x = price_exotic(spec, base_notional=t["notional"], spot=S, forward=float(fwd.forward), df_quote=float(fwd.df_quote), t_expiry=T_e, vol=vol,
                     direction=t["direction"])
    return {"npv": float(x.npv), "ccy": quote, "ir01": x.ir01, "ir01_disc": x.ir01_disc, "ir01_base": x.ir01_base, "spot01": x.spot01, "theta": x.theta,
            "vega": x.vega, "asof": asof, "fallback": fallback, "model": f"{x.method}, {vol * 100:.2f}% ({note})"}


def forward_points(mkt: Market, pair: str) -> Optional[dict]:
    from api.routes.currencies import TENOR_DAYS
    q = mkt.quotes(f"{pair}_FWD")
    if not q:
        return None
    # a pillar is a tenor that is switched on (currencies.forward_curve): one the desk switched off is priced like
    # any unquoted date
    pts = {x["tenor"]: float(x["rate"]) for x in q if x.get("tenor") in TENOR_DAYS and x.get("rate") is not None
           and x.get("enabled", True)}
    return pts if len(pts) >= 2 else None


def market_mode(mkt: Market) -> bool:
    v = mkt.single("FX_FORWARD_MODE", "MODE")
    return not (v is not None and int(v) == 0)
