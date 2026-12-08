"""A leg's schedule conventions over the API, on the stack (0.68.0): booked in one spelling and priced; an edit of
a leg writes only what the pricer and the signed record read; terms that make no schedule are refused with 422,
at booking, on an edit and on a price request, and never answered as a fault."""
import uuid

import pytest

from tests.integration import bodies as B

pytestmark = pytest.mark.integration

ASOF = "2026-11-02"                    # the stack's market (backend/stack/seed.py)
CURVES = [{"curve_id": "USD_SOFR", "quotes": []}]


def _swap(ids, **leg_terms) -> dict:
    body = B.swap(ids["a"], f"IT-SCH-{uuid.uuid4().hex[:6].upper()}")
    for leg in body["legs"]:
        leg["terms"] = {**leg["terms"], **leg_terms}
    return body


def _price(client, auth, tid):
    return client.post("/price", json={"trade_id": tid, "valuation_date": ASOF, "curves": [{"curve_id": "USD_SOFR"}]}, headers=auth)


def test_a_leg_is_booked_in_one_spelling_priced_and_edited_only_to_what_the_pricer_reads(client, auth_a, ids):
    plain = client.post("/api/book/trade", json=_swap(ids), headers=auth_a)
    assert plain.status_code == 201, plain.text[:300]
    npv0 = _price(client, auth_a, plain.json()["trade"]["id"]).json()["npv"]

    r = client.post("/api/book/trade", json=_swap(ids, roll_convention=31, accrual_bdc="mod following"), headers=auth_a)
    assert r.status_code == 201, r.text[:300]
    j = r.json()
    tid, leg = j["trade"]["id"], j["legs"][0]
    assert all(lg["terms"]["roll_convention"] == "EOM" and lg["terms"]["accrual_bdc"] == "MOD_FOLLOWING" for lg in j["legs"])
    priced = _price(client, auth_a, tid)
    assert priced.status_code == 200 and priced.json()["npv"] != pytest.approx(npv0, abs=1e-6), "the stored terms are priced"

    url = f"/api/trade-legs/leg/{leg['id']}"
    bad = client.put(url, json={"terms": {**leg["terms"], "accrual_bdc": "FOO"}}, headers=auth_a)
    assert bad.status_code == 422 and "accrual_bdc" in bad.text, bad.text[:200]
    stubbed = client.put(url, json={"terms": {**leg["terms"], "roll_convention": "45"}}, headers=auth_a)
    assert stubbed.status_code == 422 and "roll_convention" in stubbed.text, stubbed.text[:200]
    assert _price(client, auth_a, tid).json()["npv"] == pytest.approx(priced.json()["npv"]), "a refused edit left the leg as it was"

    good = client.put(url, json={"terms": {**leg["terms"], "roll_convention": 15, "accrual_bdc": "unadjusted"}}, headers=auth_a)
    assert good.status_code == 200, good.text[:300]
    assert good.json()["terms"] == {**{k: v for k, v in leg["terms"].items() if k != "accrual_bdc"}, "roll_convention": "15"}
    assert _price(client, auth_a, tid).status_code == 200

    # an edit of another field leaves a leg that states neither exactly as it was
    other = plain.json()["legs"][0]
    kept = client.put(f"/api/trade-legs/leg/{other['id']}", json={"payment_calendar": "LONDON"}, headers=auth_a)
    assert kept.status_code == 200 and kept.json()["terms"] == other["terms"]


def test_terms_that_make_no_schedule_are_refused_in_words_and_not_as_a_fault(client, auth_a, ids):
    # a zero-coupon leg has one period: it is booked without the roll day its swap's other leg keeps
    body = _swap(ids, roll_convention="15")
    body["legs"][0]["payment_frequency"] = "ZERO_COUPON"
    r = client.post("/api/book/trade", json=body, headers=auth_a)
    assert r.status_code == 201, r.text[:300]
    assert ["roll_convention" in lg["terms"] for lg in r.json()["legs"]] == [False, True]
    r = client.post("/api/book/trade", json=_swap(ids, accrual_bdc="NEAREST"), headers=auth_a)
    assert r.status_code == 422 and "accrual_bdc" in r.text, r.text[:300]

    legs = [{**lg, "roll_convention": "15"} for lg in B.swap(ids["a"], "IT-SCH-PREVIEW")["legs"]]
    ok = client.post("/price/preview", json={"legs": legs, "valuation_date": ASOF, "curves": CURVES}, headers=auth_a)
    assert ok.status_code == 200, ok.text[:300]
    stubbed = [{**lg, "first_period_start": lg["effective_date"]} for lg in legs]
    r = client.post("/price/preview", json={"legs": stubbed, "valuation_date": ASOF, "curves": CURVES}, headers=auth_a)
    assert r.status_code == 422 and "not combined" in r.text, f"{r.status_code} {r.text[:300]}"
    weekend = [{**lg, "roll_convention": None, "accrual_bdc": "PRECEDING", "effective_date": "2027-01-02", "maturity_date": "2027-01-03"}
               for lg in legs]
    r = client.post("/price/preview", json={"legs": weekend, "valuation_date": ASOF, "curves": CURVES}, headers=auth_a)
    assert r.status_code == 422 and "leaves no period" in r.text, f"{r.status_code} {r.text[:300]}"
