"""What evidence there is for each figure, by product and by measure: the coverage matrix.

`coverage.json` is written by hand and reviewed like code. A cell lists the comparisons against an independent
implementation (`reference`: QuantLib, a closed form, or a calculation written apart from the engine), the workbooks that recompute the figure in spreadsheet formulas (`replication`), the
tests against a hand calculation (`by_hand`), what the evidence does not cover (`limits`) and the cards that speak
of it. `said` is the same in two sentences for a reader who will open no test: what was checked, and what was not. A cell with none of these is not covered, and says so: the empty cells are the point of the matrix. A cell
whose strongest evidence reaches only part of the figure says which part in `in_part`, and the page marks it.

The kind of a cell is derived here and never written: the strongest kind of evidence it lists. It is a statement
of what exists, not a grade: a benchmarked cell may be benchmarked on one case in one currency, and its limits say so.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

BENCHMARKED, REPLICATED, BY_HAND, NOT_COVERED = "BENCHMARKED", "REPLICATED", "BY_HAND", "NOT_COVERED"
KINDS = {
    BENCHMARKED: "Compared with an independent implementation on the same inputs (QuantLib, or a closed form, a lattice or a simulation written apart from the engine).",
    REPLICATED: "Recomputed in the formulas of a workbook anyone can open. The suite checks that the workbook builds; its cells are evaluated only where the spreadsheet library is installed, which is not in CI today.",
    BY_HAND: "Held to a hand calculation in the engine's own tests; nothing outside the engine has computed it.",
    NOT_COVERED: "Nothing independent of the engine has checked this figure for this product.",
}
_NAMED_TEST = re.compile(r"([\w/]*test_\w+\.py)::(\w+)")


@lru_cache(maxsize=1)
def matrix() -> dict:
    return json.loads((Path(__file__).with_name("coverage.json")).read_text())


def kind(cell: dict) -> str:
    return BENCHMARKED if cell["reference"] else REPLICATED if cell["replication"] else BY_HAND if cell["by_hand"] else NOT_COVERED


def named_tests(cell: dict) -> list[tuple[str, str]]:
    """(file, function) of every test a cell names, for the check that each exists."""
    return [hit for k in ("reference", "replication", "by_hand") for s in cell[k] for hit in _NAMED_TEST.findall(s)]


_TESTS = Path(__file__).resolve().parents[1] / "tests"


def files(cell: dict) -> list[str]:
    """The test files a cell names, as paths in the repository, for the page's links. Where two files share a name
    the one that defines the named test is meant; every named test has a file (tests/test_evidence_coverage.py)."""
    by_name: dict[str, list[Path]] = {}
    for p in _TESTS.rglob("test_*.py"):
        by_name.setdefault(p.name, []).append(p)
    out = []
    for f, fn in named_tests(cell):
        hit = by_name.get(Path(f).name, [])
        if len(hit) > 1:
            hit = [p for p in hit if re.search(rf"^\s*def {fn}\b", p.read_text(), re.M)]
        if len(hit) == 1:
            where = "backend/" + hit[0].relative_to(_TESTS.parent).as_posix()
            if where not in out:
                out.append(where)
    return out


def problems() -> list[str]:
    """Every way the matrix breaks its own shape; empty when it stands."""
    from evidence.cards import CARDS
    m, bad = matrix(), []
    products, measures, ids = [p["id"] for p in m["products"]], [x["id"] for x in m["measures"]], {c.id for c in CARDS}
    seen = [(c["product"], c["measure"]) for c in m["cells"]]
    if sorted(seen) != sorted((p, x) for p in products for x in measures):
        bad.append("the cells are not exactly one for each product and measure")
    for c in m["cells"]:
        where = f"{c['product']}/{c['measure']}"
        if not c["limits"].strip():
            bad.append(f"{where}: no limits stated")
        said = c.get("said") or {}
        if sorted(said) != ["checked", "not_checked"] or any(not v.strip().endswith(".") or "::" in v or ".py" in v or len(v) > 260 for v in said.values()):
            bad.append(f"{where}: what was checked and what was not, each in plain words")
        if kind(c) == NOT_COVERED and c["cards"]:
            bad.append(f"{where}: a card on a cell with no evidence")
        bad += [f"{where}: no card {i}" for i in c["cards"] if i not in ids]
        if any(s.strip().lower().startswith("none") for k in ("reference", "replication", "by_hand") for s in c[k]):
            bad.append(f"{where}: 'none' written as if it were evidence")
    for c in m["cells"]:
        if "in_part" in c and (not str(c["in_part"]).strip() or kind(c) == NOT_COVERED):
            bad.append(f"{c['product']}/{c['measure']}: 'in part' is empty, or is said of a cell with no evidence")
    return bad
