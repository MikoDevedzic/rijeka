"""The evidence card's data model (docs/evidence_cards.md is the contract in words).

A card is one claim about a calculation and the kind of evidence that stands behind it. A run is one execution of
the card's check: the numbers, when, on which version of the code and against which version of the reference.

Two things are kept apart on purpose. The definition (Card) is written by hand and reviewed; it holds no number.
The run (Run) is computed; nobody types it. A figure on a card therefore always comes from running the check.

The rules live here, as `problems()`, so that a card which claims more than its evidence cannot be built by
accident: a test is never called a proof, a benchmark names what it was compared with, a simulated figure carries
its standard error, and every card says what it does not show.
"""
from __future__ import annotations

import enum
import math
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Optional


class Level(enum.StrEnum):
    """What kind of evidence a card rests on. The four are different in kind, not steps of one ladder."""
    PROVEN = "PROVEN"                        # a machine-checked proof of a stated theorem about the formula
    CLOSED_FORM_CHECK = "CLOSED_FORM_CHECK"  # the engine against an identity or closed form it must satisfy
    BENCHMARKED = "BENCHMARKED"              # the engine against an independent implementation, same inputs
    MODEL_ASSUMPTION = "MODEL_ASSUMPTION"    # a choice no test settles: stated, with where it stops holding


@dataclass(frozen=True)
class Signoff:
    """Who accepted a check's tolerances, and when. Absent until the owner has accepted them."""
    by: str
    on: date
    note: str = ""


@dataclass(frozen=True)
class Basis:
    """Where a tolerance comes from: the rule that sets it, what was measured to apply the rule, and a source a
    reader can look up. A tolerance is not signed without one."""
    rule: str                                 # how the figure is set, in a sentence
    measured: str                             # what was measured to apply the rule, with the date
    source: str                               # a published reference, or the file in this repository that fixes it
    metrics: tuple[str, ...] = ()             # the metrics it covers; empty covers every metric of the check


@dataclass(frozen=True)
class Proof:
    """A machine-checked proof. It is about the mathematics; `bridge` says how the code is tied to what was proved."""
    theorem: str      # the theorem's name in the source
    statement: str    # the statement in plain words
    checker: str      # the proof checker and library, with versions
    source: str       # path of the proof in the repository
    commit: str       # the commit the proof was checked at
    bridge: str       # how the shipped code is tied to the proved formula, and within what bound


@dataclass(frozen=True)
class Check:
    """How a card's numbers are produced.

    `sources` are functions, named 'package.module:function', that return the comparisons: either rows of the
    reference suite (tests/reference) or Measurements. `metrics` picks which of a source's rows belong on the card;
    empty takes them all.
    """
    sources: tuple[str, ...]
    inputs: str                               # the market and the cases, in a sentence
    metrics: tuple[str, ...] = ()
    reference: Optional[str] = None           # the independent implementation, by name; None for an identity
    simulated: bool = False                   # the engine's figure comes from Monte Carlo
    tolerances_signed: Optional[Signoff] = None
    basis: tuple[Basis, ...] = ()             # where each tolerance comes from; required before a sign-off

    def basis_of(self, metric: str) -> Optional[Basis]:
        return next((b for b in self.basis if metric in b.metrics), None) or next((b for b in self.basis if not b.metrics), None)


@dataclass(frozen=True)
class Card:
    id: str
    claim: str                                # one plain sentence
    level: Level
    product: str
    module: str                               # where the calculation lives in the code
    methodology: str                          # the methodology section that describes it, e.g. '8'
    inventory: str                            # the start of the model's row in docs/model_inventory.md
    does_not_show: tuple[str, ...]            # what a reader must not conclude from this card
    check: Optional[Check] = None
    proof: Optional[Proof] = None
    rationale: str = ""                       # for a model assumption: why this choice

    def texts(self) -> list[str]:
        out = [self.claim, self.rationale, *self.does_not_show]
        if self.check:
            out.append(self.check.inputs)
        return [t for t in out if t]

    def problems(self) -> list[str]:
        """Every way this definition breaks the contract; empty when it stands."""
        bad: list[str] = []
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", self.id):
            bad.append("id is not lower-case words joined by hyphens")
        claim = self.claim.strip()
        if not claim or "\n" in claim or not claim.endswith(".") or claim.count(". ") > 0 or len(claim) > 220:
            bad.append("claim is not one plain sentence")
        if not self.does_not_show or any(not t.strip() for t in self.does_not_show):
            bad.append("does not say what it does not show")
        if not (self.product and self.module and self.methodology and self.inventory):
            bad.append("product, module, methodology section and inventory row are all required")
        for text in self.texts():
            bad.extend(wording_problems(text, self.level, limit=text in self.does_not_show))

        if self.level is Level.PROVEN:
            p = self.proof
            if p is None or not all((p.theorem, p.statement, p.checker, p.source, p.commit, p.bridge)):
                bad.append("PROVEN needs a proof: theorem, statement, checker, source, commit and the bridge to the code")
        elif self.proof is not None:
            bad.append("a proof is attached to a card that is not PROVEN")

        if self.check is not None:
            if self.check.tolerances_signed is not None and not self.check.basis:
                bad.append("the tolerances are signed without saying where they come from")
            if any(not (b.rule.strip() and b.measured.strip() and b.source.strip()) for b in self.check.basis):
                bad.append("a tolerance's basis needs its rule, what was measured and a source")

        if self.level in (Level.CLOSED_FORM_CHECK, Level.BENCHMARKED) and self.check is None:
            bad.append(f"{self.level.value} needs a check that produces its numbers")
        if self.level is Level.BENCHMARKED and self.check is not None and not self.check.reference:
            bad.append("BENCHMARKED does not name what it was compared with")
        if self.level is Level.MODEL_ASSUMPTION and not self.rationale.strip():
            bad.append("MODEL_ASSUMPTION does not say why the choice was made")
        if self.check is not None:
            if not self.check.sources or any(":" not in s for s in self.check.sources):
                bad.append("a check's sources are named 'package.module:function'")
            if not self.check.inputs.strip():
                bad.append("a check does not say what it was run on")
        return bad


# Words that claim more than a test gives. A card below PROVEN may not use them of itself.
_PROOF_WORDS = re.compile(r"\b(proofs?|prov(?:en|ed|es?|ing|abl[ey])|theorems?|guarantee\w*|certif\w*|formally\s+verified|verified\s+formally|"
                          r"q\.?\s?e\.?\s?d\b)", re.I)
# A limit may say what the card is not ('this is not a proof'): the word is allowed there after a negation in its sentence.
_NEGATED = re.compile(r"\b(not|no|never|nothing|neither|nor|without)\b[^.;:]*$", re.I)
# Names that do not belong on a public card: licensed products and vendors the project does not compare itself with.
_BARRED_NAMES = re.compile(r"\b(bloomberg|swpm|refinitiv|simm|murex|numerix|calypso)\b", re.I)
# One name for the sensitivity to rates on every public surface.
_OTHER_RATE_SENSITIVITY = re.compile(r"\b(dv[\s-]?01|pv[\s-]?01|pvbp)\b", re.I)


def wording_problems(text: str, level: Level, limit: bool = False) -> list[str]:
    """`limit` is a sentence of what the card does not show, where a proof may be named to say there is none."""
    bad = []
    if level is not Level.PROVEN:
        for m in _PROOF_WORDS.finditer(text):
            if not (limit and _NEGATED.search(text[:m.start()])):
                bad.append(f"'{m.group(0)}' is said of evidence that is not a proof")
                break
    if m := _BARRED_NAMES.search(text):
        bad.append(f"names '{m.group(0)}'")
    if m := _OTHER_RATE_SENSITIVITY.search(text):
        bad.append(f"'{m.group(0)}' where the public name is IR01")
    return bad


@dataclass(frozen=True)
class Measurement:
    """One comparison of a run: the engine's figure, what it is held against, and whether it is within tolerance."""
    case: str
    metric: str
    ours: float
    against: float
    difference: float                         # in `unit`
    unit: str
    tolerance: float                          # in `unit`
    kind: str = "replica"                     # 'replica': same conventions, must agree | 'convention': a stated difference, bounded
    standard_error: Optional[float] = None    # of the engine's figure, in the figure's own units; required when simulated
    note: str = ""                            # the convention or finding that explains a difference
    detail: dict = field(default_factory=dict)  # what the check kept beside the figure, e.g. the first case that differs

    @property
    def sound(self) -> bool:
        """Every figure is a number, and the tolerance one that can be failed."""
        return all(math.isfinite(x) for x in (self.ours, self.against, self.difference, self.tolerance)) and self.tolerance >= 0

    @property
    def passed(self) -> bool:
        return self.sound and abs(self.difference) <= self.tolerance


@dataclass(frozen=True)
class Run:
    card_id: str
    ran_at: datetime
    version: str                              # the engine's version (backend/version.py)
    commit: Optional[str]                     # the commit the process runs, where the host gives it
    reference: Optional[str]                  # the independent implementation with its version, e.g. 'QuantLib 1.44'
    inputs: str
    measurements: tuple[Measurement, ...]
    unmatched: tuple[str, ...] = ()           # metrics the card asks for that no source returned

    @property
    def passed(self) -> bool:
        return bool(self.measurements) and all(m.passed for m in self.measurements)

    @property
    def worst(self) -> Optional[Measurement]:
        """The measurement that uses most of its tolerance."""
        if not self.measurements:
            return None
        return max(self.measurements, key=lambda m: abs(m.difference) / m.tolerance if m.tolerance else float(abs(m.difference) > 0))

    def problems(self, card: Card) -> list[str]:
        """Every way this run falls short of what its card's level requires; empty when it stands."""
        bad: list[str] = []
        if self.card_id != card.id:
            bad.append("the run belongs to another card")
        if not self.version:
            bad.append("the run does not state the engine's version")
        if not self.measurements:
            bad.append("the run measured nothing")
        if self.unmatched:
            bad.append("no source returned the metric" + ("s " if len(self.unmatched) > 1 else " ") + ", ".join(repr(u) for u in self.unmatched))
        if any(not m.unit for m in self.measurements):
            bad.append("a measurement has no unit")
        if any(not m.sound for m in self.measurements):
            bad.append("a measurement has a figure that is not a number, or a tolerance that is negative or without bound")
        if card.level is Level.BENCHMARKED and not (self.reference and re.fullmatch(r"\S.* v?\d+(\.\d+)+\S*", self.reference)):
            bad.append("a benchmark's run does not state the reference's version")
        if card.check is not None and card.check.basis:
            bare = sorted({m.metric for m in self.measurements if card.check.basis_of(m.metric) is None})
            if bare:
                bad.append("a tolerance without its basis: " + ", ".join(repr(x) for x in bare))
        if card.check is not None and card.check.simulated:
            n = sum(1 for m in self.measurements if not (m.standard_error is not None and math.isfinite(m.standard_error) and m.standard_error > 0))
            if n:
                bad.append(f"{n} simulated figure{'s' if n > 1 else ''} without a standard error")
        for m in self.measurements:
            for text in (m.case, m.metric, m.note):
                bad.extend(wording_problems(text, card.level))
        return list(dict.fromkeys(bad))

    def as_dict(self) -> dict:
        d = asdict(self)
        d["ran_at"] = self.ran_at.isoformat()
        d["passed"] = self.passed
        for m, src in zip(d["measurements"], self.measurements):
            m["passed"] = src.passed
        return d


def state(card: Card, run: Optional[Run] = None) -> tuple[str, list[str]]:
    """Where a card stands, and why: 'READY' may be shown; 'HELD' may not, for the reasons given.

    A card is held when its definition or its run breaks a rule, when its check fails, or when the tolerances its
    check is judged by have not been signed. A model assumption has no check to pass and is ready when it is
    well formed."""
    why = list(card.problems())
    if card.check is not None:
        if card.check.tolerances_signed is None:
            why.append("the tolerances are not signed")
        if run is None:
            why.append("the check has not been run")
        else:
            why.extend(run.problems(card))
            if run.measurements and not run.passed:
                why.append("the check fails")
    return ("READY" if not why else "HELD"), why
