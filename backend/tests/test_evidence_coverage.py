"""The coverage matrix (evidence/coverage.py): what evidence there is for each figure, by product and measure."""
import json
import re
from datetime import date
from collections import Counter
from pathlib import Path

import pytest

from evidence import coverage as C

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent


def test_the_matrix_stands():
    assert C.problems() == []
    m = C.matrix()
    assert len(m["products"]) == 9 and len(m["measures"]) == 8 and len(m["cells"]) == 72


def test_every_test_a_cell_names_is_in_the_repository():
    """A cell cannot cite a test that is not there: the function is looked up in the file it is said to be in (a test,
    or the function that builds a reference table's rows), and a file named without a function must exist. This
    says the test is there; it does not say the test ran: one that skips where a library is missing is still found."""
    cited = {f for c in C.matrix()["cells"] for k in ("reference", "replication", "by_hand") for s in c[k]
             for f in re.findall(r"([\w/]*test_\w+\.py)", s)}
    names = {p.name for p in (BACKEND / "tests").rglob("test_*.py")}
    assert sorted(f for f in cited if Path(f).name not in names) == []
    by_name = {}
    for p in (BACKEND / "tests").rglob("test_*.py"):
        by_name.setdefault(p.name, []).append(p.read_text())
    named = [(c["product"], c["measure"], f, fn) for c in C.matrix()["cells"] for f, fn in C.named_tests(c)]
    assert len(named) > 100
    missing = [n for n in named if not any(re.search(rf"^\s*def {n[3]}\b", src, re.M) for src in by_name.get(Path(n[2]).name, []))]
    assert missing == []


def test_the_kind_is_the_strongest_evidence_listed_and_an_empty_cell_is_not_covered():
    cell = {"reference": [], "replication": [], "by_hand": [], "limits": "x", "cards": []}
    assert C.kind(cell) == C.NOT_COVERED
    assert C.kind({**cell, "by_hand": ["a"]}) == C.BY_HAND
    assert C.kind({**cell, "by_hand": ["a"], "replication": ["b"]}) == C.REPLICATED
    assert C.kind({**cell, "replication": ["b"], "reference": ["c"]}) == C.BENCHMARKED
    assert set(C.KINDS) == {C.BENCHMARKED, C.REPLICATED, C.BY_HAND, C.NOT_COVERED}


def test_the_matrix_as_it_stands_on_17_december_2026():
    """Pinned so that a cell cannot change kind without the change being read. Every figure has been checked by
    something: the eleven that had nothing on 15 December (a Bermudan's risk, exposure and adjustments; the risk,
    funding, margin and collateral adjustments of the option styles) have comparisons of their own.
    Seven went from a workbook to an outside comparison on 17 December: six to ORE 1.8.17, a swap's margin to a
    simulation in continuous time."""
    cells = C.matrix()["cells"]
    assert Counter(C.kind(c) for c in cells) == {C.BENCHMARKED: 42, C.REPLICATED: 28, C.BY_HAND: 2}
    assert all(C.kind(c) == C.BENCHMARKED for c in cells if c["measure"] == "npv" or c["product"] == "bermudan")


def test_every_cell_says_in_plain_words_what_was_checked_and_what_was_not(monkeypatch):
    for c in C.matrix()["cells"]:
        assert set(c["said"]) == {"checked", "not_checked"}, (c["product"], c["measure"])
    m = json.loads(json.dumps(C.matrix()))
    m["cells"][0]["said"]["checked"] = "tests/test_x.py::test_y holds it."
    del m["cells"][1]["said"]
    monkeypatch.setattr(C, "matrix", lambda: m)
    assert len([p for p in C.problems() if "in plain words" in p]) == 2


def test_rules_catch_what_slips_past(monkeypatch):
    m = json.loads(json.dumps(C.matrix()))
    m["cells"][0]["cards"] = ["no-such-card"]
    m["cells"][1]["limits"] = " "
    m["cells"][2]["reference"] = ["none found"]
    gone = m["cells"].pop()
    monkeypatch.setattr(C, "matrix", lambda: m)
    bad = " | ".join(C.problems())
    assert "no card no-such-card" in bad and "no limits stated" in bad and "'none' written as if it were evidence" in bad
    assert "not exactly one for each product and measure" in bad
    m["cells"].append({**gone, "reference": [], "replication": [], "by_hand": [], "cards": ["floating-leg-telescopes"]})
    assert "a card on a cell with no evidence" in " | ".join(C.problems())


def test_no_cell_names_what_the_project_does_not_compare_itself_with():
    text = json.dumps(C.matrix())
    assert not re.search(r"\b(bloomberg|swpm|refinitiv|simm|murex|numerix|calypso)\b", text, re.I)
    assert not re.search(r"\b(dv[\s-]?01|pv[\s-]?01|pvbp)\b", text, re.I)


def test_the_page_s_file_is_the_code_s():
    """The evidence page reads a file written by scripts/build_evidence.py and committed with it. Everything in it
    that is not a run's figure must equal the cards and the matrix as they stand: a card or a cell cannot change
    without the page changing. Rebuild with `python -m scripts.build_evidence`."""
    from scripts.build_evidence import OUT, definitions
    held = json.loads(OUT.read_text())
    want = json.loads(json.dumps(definitions()))
    assert {k: held.get(k) == v for k, v in want.items()} == {k: True for k in want}
    from evidence.cards import CARDS
    assert set(held["runs"]) == {c.id for c in CARDS}
    for c in CARDS:
        run = held["runs"][c.id]
        assert (run["state"] == "HELD") == bool(run["held_for"])
        if c.check is not None:
            assert run["measured"] == len(run["measurements"]) > 0 and run["within"] == run["measured"], c.id
            assert c.check.tolerances_signed is not None or "the tolerances are not signed" in run["held_for"]


def test_the_cells_marked_in_part():
    """A cell whose strongest evidence reaches only part of its figure says which part, and the page marks it."""
    part = {(c["product"], c["measure"]) for c in C.matrix()["cells"] if c.get("in_part")}
    assert part == {("irs", "risk"), ("crypto-forward", "npv"), ("crypto-forward", "exposure"), ("crypto-forward", "cva-dva"),
                    ("crypto-forward", "mva"), ("fx-option-styles", "exposure")}
    m = json.loads(json.dumps(C.matrix()))
    m["cells"][0].update(reference=[], replication=[], by_hand=[], in_part="x")
    import pytest
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(C, "matrix", lambda: m)
        assert any("'in part'" in p for p in C.problems())


def test_the_page_s_runs_are_what_the_checks_give_now():
    """The definitions test above does not see a run that has gone stale: a check whose code or sources changed, or
    tolerances since signed. So every check is run again here and the page's file must say the same: the same state,
    the same reasons it is held, the same cases and tolerances, each difference within a hundredth of its tolerance
    of the one committed. Only the date and the version may differ."""
    import pytest
    pytest.importorskip("QuantLib")
    from datetime import datetime, timezone

    from scripts.build_evidence import OUT, build
    held, now = json.loads(OUT.read_text())["runs"], build(datetime.now(timezone.utc))["runs"]
    assert set(held) == set(now)
    for cid, new in now.items():
        old = held[cid]
        for k in ("state", "held_for", "reference", "passed", "measured", "within"):
            assert old.get(k) == new.get(k), (cid, k)
        for a, b in zip(old.get("measurements", []), new.get("measurements", []), strict=True):
            assert (a["case"], a["metric"], a["unit"], a["tolerance"], a["kind"], a["passed"]) == \
                   (b["case"], b["metric"], b["unit"], b["tolerance"], b["kind"], b["passed"]), cid
            assert abs(a["difference"] - b["difference"]) <= 0.01 * a["tolerance"] + 1e-15, (cid, a["case"], a["metric"])


def test_what_the_work_found_is_measured_and_the_page_holds_what_is_measured_now():
    """The finding on the page: its figures come from pricing the four reference cases with the option time as it
    was and as it is, and the committed file holds what that gives today. Every file it and the cells name exists."""
    from evidence import findings
    from scripts.build_evidence import OUT
    held = json.loads(OUT.read_text())
    now = findings.measured()
    assert held["found"] == json.loads(json.dumps(now))
    was_is = [(r["was"], r["is"]) for r in now["bermudan-was-its-european"]]
    assert was_is == [(140380, 212339), (140380, 195922), (372990, 549014), (372990, 480296)]      # at the money a payer's European is the receiver's
    assert [r["was"] for r in now["one-touch-payout-read-as-a-loss"]] > [r["is"] for r in now["one-touch-payout-read-as-a-loss"]]
    cells = {(c["product"], c["measure"]) for c in C.matrix()["cells"]}
    assert all((f["product"], f["measure"]) in cells and now[f["id"]] for f in held["findings"])
    rows = now["cap-option-time"]
    assert [r["was"] for r in rows] == [53459, 125983, 139519, 257967] and [r["is"] for r in rows] == [51831, 123555, 137677, 256091]
    assert all(r["is"] < r["was"] and -3.1 < r["change_pct"] < -0.7 for r in rows)
    import pricing.cap_floor as cf
    assert cf.option_time(date(2026, 10, 30), date(2027, 1, 30), date(2027, 4, 30)) * 365 == pytest.approx(122.0)      # left as it is
    root = BACKEND.parent
    named = [f for group in (held["cells"], held["cards"], held["findings"]) for x in group for f in x["files"]]
    assert len(named) > 100 and [f for f in named if not (root / f).is_file()] == []
    # every test a cell names has its file among the cell's links
    for cell in C.matrix()["cells"]:
        linked = {Path(f).name for f in C.files(cell)}
        assert {Path(f).name for f, _ in C.named_tests(cell)} <= linked, (cell["product"], cell["measure"])
    assert "Devedzic" not in OUT.read_text()                           # the page is public: the role, not a name
