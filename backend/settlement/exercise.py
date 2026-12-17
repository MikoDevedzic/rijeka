"""Whether a swaption was exercised: what the desk records, and what the trade is once it has expired.

Until 17 December 2026 nothing recorded it. P&L, risk and the ticket read an expired swaption as the swap in its booked
legs, which are the holder's whichever side we are on, so a sold one carried the wrong sign and one nobody would have
exercised was still a swap; the exposure engine asked again every day whether the swap was worth having that day.

One rule now, read by all of them (`outcome`):

  EXERCISED   the swap delivered, from our side: the booked legs for a bought option, the legs turned round for a sold one
  LAPSED      nothing is left: the value and every sensitivity are zero
  recorded    the desk says which (POST /api/trade-events/exercise/{id}) and the record stands
  presumed    nothing is recorded: exercised if the swap was worth having to the holder on the market of the last
              exercise date, else lapsed. Read on that day's market, so it does not change from one day to the next.

The record is `exercise` in the trade's terms: {"outcome", "on", "recorded": {"at", "by"}}, and `exercise_log` every
statement made, in order, the taking off of a record included (settlement/desk_record.py). Like a barrier's touch
(settlement/knock.py) it is not a term both parties signed: the signed record does not cover it and does not change.

The first half of this module touches no database."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from typing import Any, Callable, Optional

from settlement.desk_record import logged

OPEN_STATUSES = ("PENDING", "CONFIRMED")
OUTCOMES = ("EXERCISED", "LAPSED")


def exercise_dates(trade, legs: list[dict], asof: date) -> list[date]:
    """The days the holder may exercise on, in order: the expiry, or a Bermudan's dates. Empty when the booking holds
    no expiry."""
    from ccr.options import swaption_terms
    from pricing.bermudan import booked_dates
    expiry = swaption_terms(trade, legs, asof)["expiry"]
    if expiry is None:
        return []
    held = booked_dates(dict(getattr(trade, "terms", None) or {}), getattr(trade, "trade_date", None), expiry)
    return sorted(set(held)) if held else [expiry]


def record(terms: dict, *, instrument_type: str, status: str, outcome: Optional[str], on: Optional[date], dates: list[date],
           today: date, by: str, now: datetime) -> dict:
    """The terms with the record on them, or ValueError saying why not. `outcome` None takes the record off.
    Said again as it stands, it is returned as it is: no new stamp, nothing added to the log."""
    if str(instrument_type or "").upper() != "IR_SWAPTION":
        raise ValueError("an exercise is recorded on a swaption")
    if str(status or "").upper() not in OPEN_STATUSES:
        raise ValueError(f"the trade is {status}: only a pending or confirmed trade takes a record")
    t = dict(terms or {})
    held = t.pop("exercise", None)
    stamp = {"at": now.isoformat(timespec="seconds"), "by": str(by)}

    def said(what: Optional[str], when: Optional[date]) -> dict:
        day = when.isoformat() if when else None
        if (held or {}).get("outcome") == what and (held or {}).get("on") == day:
            return dict(terms or {})
        out = logged(t, "exercise_log", {"outcome": what, "on": day, **stamp})
        return out if what is None else {**out, "exercise": {"outcome": what, "on": day, "recorded": stamp}}
    if outcome is None:
        return said(None, None)
    if outcome not in OUTCOMES:
        raise ValueError("a swaption is exercised or it lapses")
    if not dates:
        raise ValueError("the booking holds no expiry date")
    if outcome == "LAPSED":
        if today < dates[-1]:
            raise ValueError(f"it lapses on its last exercise date ({dates[-1]}); until then it can still be exercised")
        return said("LAPSED", dates[-1])
    if on is None and len(dates) == 1:
        on = dates[0]
    if on is None:
        raise ValueError("say on which of its exercise dates it was exercised")
    if on not in dates:
        raise ValueError(f"{on} is not one of its exercise dates ({', '.join(str(d) for d in dates)})")
    if on > today:
        raise ValueError(f"{on} has not come yet")
    return said("EXERCISED", on)


def recorded(terms: dict, dates: list[date], asof: date) -> Optional[dict]:
    """The record, where it speaks of this option as it stands on `asof`: a valuation of an earlier day reads the
    option as it was then, and a record on a date the trade no longer has (its expiry was amended) says nothing."""
    r = (terms or {}).get("exercise")
    if not isinstance(r, dict) or r.get("outcome") not in OUTCOMES:
        return None
    try:
        on = date.fromisoformat(str(r.get("on"))[:10])
    except ValueError:
        return None
    if on > asof or on not in dates or (r["outcome"] == "LAPSED" and on != dates[-1]):
        return None
    return {"outcome": r["outcome"], "on": on, "recorded": True, "worth": None}


def outcome(terms: dict, dates: list[date], asof: date, worth: Callable[[date], Optional[float]]) -> Optional[dict]:
    """What has become of the option by `asof`: None while it can still be exercised, else {outcome, on, recorded,
    worth}. `worth(d)` is the delivered swap's value to the holder on day d's market, asked only when nothing is
    recorded; None when that day has no market, which is read as lapsed and said (`worth` None)."""
    if not dates:
        return None
    said = recorded(terms, dates, asof)
    if said is not None:
        return said
    if dates[-1] > asof:
        return None
    w = worth(dates[-1])
    return {"outcome": "EXERCISED" if w is not None and w > 0.0 else "LAPSED", "on": dates[-1], "recorded": False, "worth": w}


def _turned(direction) -> str:
    return "RECEIVE" if str(direction or "").upper().startswith("PAY") else "PAY"


def delivered_legs(trade, legs: list[dict], on: date, asof: date, side: str = "OURS") -> list[dict]:
    """The swap an exercise on `on` delivers, as legs: the booked ones, struck at the option's strike and in the
    directions of its right, from the first period that starts on or after the exercise (a Bermudan exercised late
    delivers what is left), and turned round when we sold the option (`side` HOLDER: never turned)."""
    from ccr.options import swaption_terms
    from ccr.valuation import leg_schedule
    from pricing.bermudan import ROLL_DAYS
    terms = swaption_terms(trade, legs, asof)
    ours = side != "HOLDER" and terms["sign"] < 0
    out = []
    for lg in legs:
        d = dict(lg)
        for f in ("effective_date", "maturity_date"):
            d[f] = str(d.get(f) or getattr(trade, f, None) or "")[:10]
        if str(d.get("leg_type", "")).upper() == "FIXED":
            d["fixed_rate"], d["direction"] = terms["K"], "PAY" if terms["is_payer"] else "RECEIVE"
        else:
            d["direction"] = "RECEIVE" if terms["is_payer"] else "PAY"
        if ours:
            d["direction"] = _turned(d["direction"])
        left = [p for p in leg_schedule(d, asof) if (p[0] - on).days >= -ROLL_DAYS]
        if not left:
            return []
        if left[0][0] > date.fromisoformat(d["effective_date"]) + timedelta(days=ROLL_DAYS):
            d["effective_date"], d["first_period_start"] = left[0][0].isoformat(), None
        out.append(d)
    return out


def delivered_trade(trade, legs: list[dict], on: date, asof: date, side: str = "OURS") -> SimpleNamespace:
    """That swap as a trade the pricer and the exposure engine read as any other: its legs travel with it, under an id of
    its own so neither keeps it as the option's."""
    under = delivered_legs(trade, legs, on, asof, side)
    f = lambda k: getattr(trade, k, None)              # noqa: E731
    return SimpleNamespace(
        id=f"{trade.id}#{'exercised' if side != 'HOLDER' else 'holder'}", trade_ref=f("trade_ref"), user_id=f("user_id"), instrument_type="IR_SWAP",
        structure="VANILLA", status=f("status"), terms={}, notional=f("notional"), notional_ccy=f("notional_ccy"), trade_date=f("trade_date"),
        effective_date=min((date.fromisoformat(lg["effective_date"]) for lg in under), default=f("effective_date")), maturity_date=f("maturity_date"),
        discount_curve_id=f("discount_curve_id"), forecast_curve_id=f("forecast_curve_id"), counterparty_id=f("counterparty_id"), _legs=under)


# ── on the desk's market ─────────────────────────────────────────────────────
def of_trade(db, user: dict, trade, legs: list[dict], asof: date, mkt=None) -> Optional[dict]:
    """`outcome` for a booked swaption, with the swap's worth read on the market of the last exercise date. The
    presumption is kept in the market's cache, which a report's bumped markets share, so it is priced once."""
    dates = exercise_dates(trade, legs, asof)
    cache = getattr(mkt, "_cache", None)

    def worth(d: date) -> Optional[float]:
        key = f"exercise:{trade.id}:{d}"
        if cache is not None and key in cache:
            return cache[key]
        w = _worth(db, user, trade, legs, d)
        if cache is not None:
            cache[key] = w
        return w
    return outcome(dict(getattr(trade, "terms", None) or {}), dates, asof, worth)


def _worth(db, user: dict, trade, legs: list[dict], d: date) -> Optional[float]:
    if db is None:
        return None
    from pnl.market import Market
    from pnl.valuation import trade_curves, value
    swap = delivered_trade(trade, legs, d, d, side="HOLDER")
    m = Market(db, user["sub"], d)
    if not swap._legs or any(m.quotes(c) is None for c in trade_curves(swap)):
        return None
    return float(value(db, user, swap, d, m)["npv"])


def words(o: dict) -> str:
    """One line for a report: what is taken to have happened, and on whose word."""
    did = "exercised" if o["outcome"] == "EXERCISED" else "lapsed"
    if o["recorded"]:
        return f"{did} on {o['on']}, as the desk recorded"
    if o["worth"] is None:
        return f"no exercise recorded and no market saved for {o['on']}: read as lapsed"
    return f"no exercise recorded: read as {did} on {o['on']}, when the swap was {'worth having' if o['outcome'] == 'EXERCISED' else 'not worth having'}"


def view(o: dict) -> dict[str, Any]:
    return {"outcome": o["outcome"], "on": o["on"].isoformat(), "recorded": o["recorded"], "worth_to_holder": o["worth"], "words": words(o)}
