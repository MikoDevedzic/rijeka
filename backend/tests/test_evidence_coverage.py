"""The coverage matrix (evidence/coverage.py): what evidence there is for each figure, by product and measure."""
import json
import re
from collections import Counter
from pathlib import Path

from evidence import coverage as C

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent


def test_the_matrix_stands():
    assert C.problems() == []
    m = C.matrix()
    assert len(m["products"]) == 9 and len(m["measures"]) == 8 and len(m["cells"]) == 72


def test_every_test_a_cell_names_is_in_the_repository():
    """A cell cannot cite a test that is not there: the function is looked up in the file it is said to be in."""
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


def test_the_matrix_as_it_stands_on_15_december_2026():
    """Pinned so that a cell cannot change kind without the change being read. The eleven cells with nothing: a
    Bermudan's risk, exposure and every adjustment, and the risk, funding, margin and collateral adjustments of the
    option styles other than European."""
    cells = C.matrix()["cells"]
    assert Counter(C.kind(c) for c in cells) == {C.BENCHMARKED: 22, C.REPLICATED: 37, C.BY_HAND: 2, C.NOT_COVERED: 11}
    assert sorted((c["product"], c["measure"]) for c in cells if C.kind(c) == C.NOT_COVERED) == sorted(
        [("bermudan", m) for m in ("risk", "exposure", "cva-dva", "funding", "kva", "mva", "colva")]
        + [("fx-option-styles", m) for m in ("risk", "funding", "mva", "colva")])
    assert all(C.kind(c) == C.BENCHMARKED for c in cells if c["measure"] == "npv")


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
