"""A swaption past its expiry, through the API and the database: read on its expiry date's market until the desk says
what happened, the same on the ticket, in P&L's valuation and in the credit engine."""
import uuid

import pytest

from tests.integration import bodies as B


def _book(client, auth, ids, side, strike):
    body = B.swaption(ids["a"], f"IT-EX-{side}-{uuid.uuid4().hex[:8]}")
    body["trade_date"] = "2025-11-03"
    body["terms"].update(side=side, expiry_date="2026-11-02", strike=strike, fixed_rate=strike, premium_amount=None)
    for leg in body["legs"]:
        leg.update(effective_date="2026-11-04", maturity_date="2031-11-04")
    body["legs"][0]["fixed_rate"] = strike
    r = client.post("/api/book/trade", json=body, headers=auth)
    assert r.status_code in (200, 201), r.text
    return r.json()["trade"]


def _price(client, auth, tid, when="2026-11-02"):
    r = client.post("/price", headers=auth, json={"trade_id": tid, "valuation_date": when, "curves": [{"curve_id": "USD_SOFR", "quotes": []}]})
    assert r.status_code == 200, r.text
    return r.json()


def test_the_sign_the_presumption_and_the_record(client, auth_a, auth_b, ids):
    sold, bought, out = (_book(client, auth_a, ids, s, k) for s, k in (("SELL", 0.02), ("BUY", 0.02), ("BUY", 0.09)))
    s, b, o = (_price(client, auth_a, t["id"]) for t in (sold, bought, out))
    # a payer struck at 2 % was worth having: read as exercised, the writer's value the holder's turned round
    assert b["npv"] > 100_000 and s["npv"] == pytest.approx(-b["npv"], abs=0.01) and s["ir01"] == pytest.approx(-b["ir01"], abs=0.01)
    assert b["exercise"]["outcome"] == "EXERCISED" and b["exercise"]["recorded"] is False
    assert b["exercise"]["worth_to_holder"] == pytest.approx(b["npv"], abs=0.01)
    assert {lg["direction"] for lg in s["legs"] if lg["leg_type"] == "FIXED"} == {"RECEIVE"}
    # one struck at 9 % was not
    assert o["npv"] == 0.0 and o["legs"] == [] and o["exercise"]["outcome"] == "LAPSED"

    url = f"/api/trade-events/exercise/{sold['id']}"
    seen = client.get(url, headers=auth_a).json()
    assert seen["dates"] == seen["come"] == ["2026-11-02"] and seen["side"] == "SOLD" and seen["exercise"]["recorded"] is False
    assert client.get(url, headers=auth_b).status_code == 404 and client.post(url, json={"outcome": "LAPSED"}, headers=auth_b).status_code == 404
    assert client.post(url, json={"outcome": "MAYBE"}, headers=auth_a).status_code == 422
    # the holder let it go, whatever it was worth
    r = client.post(url, json={"outcome": "LAPSED"}, headers=auth_a)
    assert r.status_code == 200 and r.json()["trade"]["terms"]["exercise"]["outcome"] == "LAPSED", r.text
    v = _price(client, auth_a, sold["id"])
    assert v["npv"] == 0.0 and v["exercise"]["recorded"] is True
    assert _price(client, auth_a, sold["id"], "2026-11-01").get("exercise") is None, "the day before, it was an option"
    # an edit of the terms neither writes a record nor loses one; a booking carries none
    terms = r.json()["trade"]["terms"]
    forged = {**terms, "exercise": {"outcome": "EXERCISED", "on": "2026-11-02", "recorded": {"at": "x", "by": "another"}}, "exercise_log": []}
    assert client.put(f"/api/trades/{sold['id']}", json={"terms": forged}, headers=auth_a).status_code == 200
    seq = client.post(url, json={"outcome": "LAPSED"}, headers=auth_a).json()["trade"]
    assert seq["terms"]["exercise"] == terms["exercise"] and len(seq["terms"]["exercise_log"]) == 1
    r = client.post(url, json={"outcome": None}, headers=auth_a)
    assert [x["outcome"] for x in r.json()["trade"]["terms"]["exercise_log"]] == ["LAPSED", None]
    assert "exercise" not in r.json()["trade"]["terms"]
    assert _price(client, auth_a, sold["id"])["npv"] == pytest.approx(s["npv"], abs=0.01)
    swap = client.post(f"/api/trade-events/exercise/{ids['a'].get('trade') or uuid.uuid4()}", json={"outcome": "LAPSED"}, headers=auth_a)
    assert swap.status_code in (404, 422)
    for t in (sold, bought, out):
        assert client.post(f"/api/trade-events/cancel/{t['id']}", json={"reason": "test"}, headers=auth_a).status_code in (200, 201)
