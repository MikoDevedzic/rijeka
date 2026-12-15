"""Write the evidence page's data: the coverage matrix, the cards and each card's last run.

    cd backend && python -m scripts.build_evidence            # runs every card's check (needs the dev requirements)
    cd backend && python -m scripts.build_evidence --check    # exits 1 when the page's file is not the code's

The hosted API has no QuantLib, so a card's check is run here, on a developer's machine or in CI, and its figures
are committed with the page (frontend/src/components/docs/evidence/evidence.json), as the methodology's pages are.
`definitions()` is everything in the file that does not come from a run; the unit suite holds the committed file
to it (tests/test_evidence_coverage.py), so a card or a cell cannot change without the page's file changing.
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from evidence import coverage, findings
from evidence.cards import CARDS
from evidence.model import state

OUT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "docs" / "evidence" / "evidence.json"
LEVELS = {
    "PROVEN": "A machine-checked proof of a stated theorem about the formula. The code is tied to it by a test.",
    "CLOSED_FORM_CHECK": "The engine against an identity or closed form it must satisfy.",
    "BENCHMARKED": "The engine against an independent implementation on the same inputs.",
    "MODEL_ASSUMPTION": "A choice no test settles: stated, with where it stops holding.",
}


def _card(card) -> dict:
    d = asdict(card)
    d["level"] = card.level.value
    signed = card.check.tolerances_signed if card.check else None
    if signed is not None:
        d["check"]["tolerances_signed"] = {"by": signed.by, "on": signed.on.isoformat(), "note": signed.note}
    # where a reader can open what the card names: the engine's modules and the files its check lives in
    d["files"] = ["backend/" + m.strip() for m in card.module.split(",")]
    if card.check:
        d["files"] += [f for f in dict.fromkeys("backend/" + s.split(":")[0].replace(".", "/") + ".py" for s in card.check.sources) if f not in d["files"]]
    return d


def definitions() -> dict:
    m = coverage.matrix()
    return {"levels": LEVELS, "kinds": coverage.KINDS, "products": m["products"], "measures": m["measures"],
            "cells": [{**c, "kind": coverage.kind(c), "files": coverage.files(c)} for c in m["cells"]], "cards": [_card(c) for c in CARDS],
            "findings": findings.definitions()}


def _figure(x):
    return float(f"{x:.6g}") if isinstance(x, float) else x


def build(now: datetime) -> dict:
    from evidence.run import run
    out = definitions()
    runs = {}
    for card in CARDS:
        got = run(card, now) if card.check is not None else None
        where, why = state(card, got)
        entry = {"state": where, "held_for": why}
        if got is not None:
            ms = got.measurements
            entry.update(ran_at=got.ran_at.date().isoformat(), version=got.version, reference=got.reference, passed=got.passed,
                         measured=len(ms), within=sum(m.passed for m in ms),
                         measurements=[{"case": m.case, "metric": m.metric, "ours": _figure(m.ours), "against": _figure(m.against),
                                        "difference": _figure(m.difference), "unit": m.unit, "tolerance": _figure(m.tolerance),
                                        "kind": m.kind, "passed": m.passed, "note": m.note,
                                        "standard_error": _figure(m.standard_error) if m.standard_error is not None else None} for m in ms])
        runs[card.id] = entry
    out["runs"] = runs
    out["found"] = findings.measured()
    return out


def main(argv: list[str]) -> int:
    if "--check" in argv:
        held = json.loads(OUT.read_text()) if OUT.exists() else {}
        same = all(held.get(k) == v for k, v in json.loads(json.dumps(definitions())).items())
        print("the evidence page's file is the code's" if same else "the evidence page's file is stale: python -m scripts.build_evidence")
        return 0 if same else 1
    data = build(datetime.now(timezone.utc))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False, allow_nan=False) + "\n")      # a figure that is not a number stops the build
    print(f"{OUT.relative_to(OUT.parents[5])}: {len(data['cells'])} cells, {len(data['cards'])} cards, "
          f"{sum(r.get('measured', 0) for r in data['runs'].values())} measurements")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
