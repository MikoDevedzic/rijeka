"""Runs a card's check. Nothing is imported until a card is run: the reference suite and QuantLib are development
dependencies, and reading the cards must not need them."""
from __future__ import annotations

import importlib
import os
from datetime import datetime, timezone
from typing import Iterable, Optional

from evidence.model import Card, Measurement, Run


def from_reference_row(row) -> Measurement:
    """A row of the reference suite (tests/reference/refmarket.py, Row) as a measurement.

    A row whose difference is counted in standard errors divides by the standard error in `scale`, so the standard
    error of the engine's figure, in the figure's own units, is 1 / scale."""
    se = row.extra.get("standard_error")
    if se is None and row.unit == "standard errors" and row.scale:
        se = abs(1.0 / row.scale)
    return Measurement(case=row.case, metric=row.metric, ours=float(row.rijeka), against=float(row.quantlib), difference=float(row.diff),
                       unit=row.unit, tolerance=float(row.tol), kind=row.kind, standard_error=se, note=row.cause, detail=dict(row.extra))


def _call(source: str) -> Iterable:
    module, _, function = source.partition(":")
    try:
        check = getattr(importlib.import_module(module), function)
    except (ImportError, AttributeError) as exc:
        raise LookupError(f"the check {source!r} is not there to run: {exc}") from exc
    return check()


def _reference_version(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    if name == "QuantLib":
        import QuantLib as ql
        return f"QuantLib {ql.__version__}"
    raise ValueError(f"no version is known for the reference {name!r}")


def run(card: Card, now: Optional[datetime] = None) -> Run:
    """Run the card's check now. A card without a check (a model assumption) has nothing to run."""
    if card.check is None:
        raise ValueError(f"{card.id} has no check to run")
    from version import VERSION

    measured: list[Measurement] = []
    for source in card.check.sources:
        for item in _call(source):
            m = item if isinstance(item, Measurement) else from_reference_row(item)
            if not card.check.metrics or m.metric in card.check.metrics:
                measured.append(m)
    # a metric a source has renamed or dropped would leave the card measuring less than it says, and passing
    unmatched = tuple(name for name in card.check.metrics if not any(m.metric == name for m in measured))
    return Run(card_id=card.id, ran_at=now or datetime.now(timezone.utc), version=VERSION,
               commit=os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("GIT_COMMIT") or None,
               reference=_reference_version(card.check.reference), inputs=card.check.inputs, measurements=tuple(measured), unmatched=unmatched)
