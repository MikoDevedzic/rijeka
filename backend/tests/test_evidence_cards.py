"""The evidence card's contract (docs/evidence_cards.md): the rules that keep a card from claiming more than its
evidence, each shown to bite, and every card run on its own check.
"""
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from evidence import CARDS, Card, Check, Level, Measurement, Proof, Run, Signoff, by_id, run, state
from evidence.run import from_reference_row

ROOT = Path(__file__).resolve().parents[2]
GOOD = by_id("par-swap-reprices-its-quote")
NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)


def _run(card, measurements, reference="QuantLib 1.44"):
    return Run(card.id, NOW, "0.0.0", None, reference, "inputs", tuple(measurements))


def _m(**over):
    return replace(Measurement("case", "metric", 1.0, 1.0, 0.0, "bp", 0.1), **over)


# ── the definitions ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_card_stands_and_ids_are_unique():
    assert {c.id: c.problems() for c in CARDS if c.problems()} == {}
    assert len({c.id for c in CARDS}) == len(CARDS)


def test_every_level_has_a_card_and_the_proven_ones_are_the_two_with_a_proof_in_the_repository():
    assert {c.level for c in CARDS} == {Level.PROVEN, Level.BENCHMARKED, Level.CLOSED_FORM_CHECK, Level.MODEL_ASSUMPTION}
    assert [c.id for c in CARDS if c.level is Level.PROVEN] == ["floating-leg-telescopes", "netting-never-increases-exposure"]


def test_every_card_points_at_a_methodology_section_and_an_inventory_row_that_exist():
    import json
    sections = {str(s["n"]) for s in json.loads((ROOT / "frontend/src/components/docs/methodology/methodology.json").read_text())["sections"]}
    models = [line.split("|")[1].strip() for line in (ROOT / "docs/model_inventory.md").read_text().splitlines() if line.startswith("| ")]
    for c in CARDS:
        assert c.methodology in sections, c.id
        assert sum(m.startswith(c.inventory) for m in models) == 1, c.id
        for path in c.module.split(", "):
            assert (ROOT / "backend" / path).is_file(), (c.id, path)


def test_a_card_holds_no_number_of_its_own():
    """Tolerances and figures live with the check. The definition has nowhere to type one."""
    numeric = {"tolerance", "tolerances", "result", "value", "measurements", "difference"}
    assert not numeric & set(Card.__dataclass_fields__) and not numeric & set(Check.__dataclass_fields__)


# ── the rules, each shown to bite ────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("claim", [
    "This proves the swap is priced correctly.", "The price is proven against QuantLib.", "A theorem says the curve reprices.",
    "The engine is guaranteed to match.", "The schedule is certified by QuantLib.",
])
def test_a_test_is_never_called_a_proof(claim):
    for level in (Level.BENCHMARKED, Level.CLOSED_FORM_CHECK, Level.MODEL_ASSUMPTION):
        assert any("not a proof" in p for p in replace(GOOD, level=level, claim=claim, rationale="why").problems())


def test_the_same_word_is_caught_in_a_limit_an_input_and_a_measurement():
    assert any("not a proof" in p for p in replace(GOOD, does_not_show=("It is proven for every other curve.",)).problems())
    assert any("not a proof" in p for p in replace(GOOD, check=replace(GOOD.check, inputs="Proved on the reference curve.")).problems())
    assert any("not a proof" in p for p in _run(GOOD, [_m(note="proves the convention")]).problems(GOOD))


@pytest.mark.parametrize("claim", ["The identity is provable.", "The price is formally verified.", "Guaranteeing agreement with QuantLib.",
                                   "A certification of the schedule.", "The curve reprices, Q.E.D."])
def test_the_words_for_a_proof_in_their_other_forms(claim):
    assert any("not a proof" in p for p in replace(GOOD, claim=claim).problems())


@pytest.mark.parametrize("limit", ["This is not a proof.", "Nothing here is proven; it is a comparison.", "It does not guarantee the quotes are right.",
                                   "No theorem stands behind it."])
def test_a_limit_may_say_that_the_card_is_not_a_proof(limit):
    assert replace(GOOD, does_not_show=(limit,)).problems() == []
    assert any("not a proof" in p for p in replace(GOOD, claim=limit).problems())           # but the claim may not speak of one at all


@pytest.mark.parametrize("limit", ["The rest is proven elsewhere.", "Not on this card. The identity is guaranteed."])
def test_a_limit_may_not_claim_one(limit):
    assert any("not a proof" in p for p in replace(GOOD, does_not_show=(limit,)).problems())


def test_proven_needs_the_proof_and_only_proven_may_carry_one():
    proof = Proof("par_swap_npv_zero", "A swap at its par rate has no value on any curve.", "Lean 4, Mathlib", "proofs/ParSwap.lean", "abc1234",
                  "the engine is tested against the proved formula to 1e-9 of notional")
    proven = replace(GOOD, level=Level.PROVEN, claim="A swap at its par rate is proven to have no value on any curve.", proof=proof)
    assert proven.problems() == []
    assert any("PROVEN needs a proof" in p for p in replace(proven, proof=None).problems())
    assert any("PROVEN needs a proof" in p for p in replace(proven, proof=replace(proof, bridge="")).problems())
    assert any("not PROVEN" in p for p in replace(GOOD, proof=proof).problems())


def test_a_benchmark_names_what_it_was_compared_with_and_its_run_the_version():
    assert any("does not name" in p for p in replace(GOOD, check=replace(GOOD.check, reference=None)).problems())
    assert any("reference's version" in p for p in _run(GOOD, [_m()], reference="QuantLib").problems(GOOD))
    assert any("reference's version" in p for p in _run(GOOD, [_m()], reference=None).problems(GOOD))
    for no_version in ("a1b", "None 2024 date", "QuantLib 1", "1.44"):
        assert any("reference's version" in p for p in _run(GOOD, [_m()], reference=no_version).problems(GOOD)), no_version
    assert _run(GOOD, [_m()]).problems(GOOD) == []


def test_a_check_is_required_where_the_level_rests_on_numbers_and_a_reason_where_it_rests_on_a_choice():
    for level in (Level.BENCHMARKED, Level.CLOSED_FORM_CHECK):
        assert any("needs a check" in p for p in replace(GOOD, level=level, check=None).problems())
    assert any("does not say why" in p for p in replace(GOOD, level=Level.MODEL_ASSUMPTION, check=None).problems())
    assert replace(GOOD, level=Level.MODEL_ASSUMPTION, check=None, rationale="Because it can be checked by hand.").problems() == []


def test_every_card_says_what_it_does_not_show():
    assert any("does not show" in p for p in replace(GOOD, does_not_show=()).problems())
    assert any("does not show" in p for p in replace(GOOD, does_not_show=(" ",)).problems())


@pytest.mark.parametrize("claim", ["Prices agree. And so do risks.", "No full stop", "", "Two\nlines."])
def test_the_claim_is_one_plain_sentence(claim):
    assert any("one plain sentence" in p for p in replace(GOOD, claim=claim).problems())


@pytest.mark.parametrize("text, said", [("as Bloomberg shows", "names"), ("an estimate of SIMM", "names"), ("the swap's DV01", "IR01"),
                                         ("PV01 of the leg", "IR01"), ("the DV-01", "IR01"), ("DV 01 in dollars", "IR01")])
def test_public_wording(text, said):
    assert any(said in p for p in replace(GOOD, does_not_show=(text,)).problems())
    assert any(said in p for p in _run(GOOD, [_m(metric=text)]).problems(GOOD))


def test_a_simulated_figure_carries_its_standard_error():
    sim = replace(GOOD, check=replace(GOOD.check, simulated=True))
    assert any("2 simulated figures without a standard error" in p for p in _run(sim, [_m(), _m(standard_error=0.0), _m(standard_error=0.2)]).problems(sim))
    assert _run(sim, [_m(standard_error=0.2)]).problems(sim) == []
    for useless in (None, 0.0, -0.2, float("nan"), float("inf")):
        assert any("without a standard error" in p for p in _run(sim, [_m(standard_error=useless)]).problems(sim)), useless
    assert _run(GOOD, [_m()]).problems(GOOD) == []          # and is not asked of a figure that is not simulated


def test_a_run_must_measure_something_in_a_unit_and_belong_to_its_card():
    assert any("measured nothing" in p for p in _run(GOOD, []).problems(GOOD))
    assert not _run(GOOD, []).passed
    assert any("no unit" in p for p in _run(GOOD, [_m(unit="")]).problems(GOOD))


@pytest.mark.parametrize("over", [{"tolerance": -1.0}, {"tolerance": float("inf")}, {"tolerance": float("nan")}, {"difference": float("nan")},
                                  {"difference": float("inf")}, {"ours": float("nan")}, {"against": float("inf")}])
def test_a_figure_that_is_not_a_number_or_a_tolerance_that_cannot_be_failed_does_not_pass(over):
    r = _run(GOOD, [_m(), _m(**over)])
    assert not r.passed and any("not a number" in p for p in r.problems(GOOD))


def test_a_tolerance_of_nothing_is_a_tolerance():
    assert _run(GOOD, [_m(tolerance=0.0)]).passed and not _run(GOOD, [_m(tolerance=0.0, difference=1e-12)]).passed


def test_a_metric_the_card_asks_for_and_no_source_returns_is_not_passed_over():
    card = replace(GOOD, check=replace(GOOD.check, metrics=("par rate on Rijeka DFs", "a metric that was renamed")))
    r = run(card, NOW)
    assert len(r.measurements) == 32 and r.unmatched == ("a metric that was renamed",)
    assert r.problems(card) == ["no source returned the metric 'a metric that was renamed'"] and state(card, r)[0] == "HELD"


def test_a_check_that_is_not_there_says_so():
    for source in ("tests.reference.no_such_module:rows", "tests.reference.test_ref_curve:no_such_function"):
        with pytest.raises(LookupError, match="is not there to run"):
            run(replace(GOOD, check=replace(GOOD.check, sources=(source,))), NOW)
    assert any("another card" in p for p in replace(_run(GOOD, [_m()]), card_id="other").problems(GOOD))


def test_a_card_is_held_until_it_is_run_passes_and_its_tolerances_are_signed():
    signed = replace(GOOD, check=replace(GOOD.check, tolerances_signed=Signoff("the owner", date(2026, 12, 15))))
    unsigned = replace(GOOD, check=replace(GOOD.check, tolerances_signed=None))
    ok, fail = _run(GOOD, [_m()]), _run(GOOD, [_m(difference=0.2)])
    assert state(unsigned, ok) == ("HELD", ["the tolerances are not signed"])
    assert state(signed) == ("HELD", ["the check has not been run"])
    assert state(signed, fail) == ("HELD", ["the check fails"])
    assert state(signed, ok) == ("READY", [])
    assumption = by_id("rates-follow-one-factor")
    assert state(assumption) == ("READY", [])               # nothing to run, nothing to sign


def test_worst_is_the_measurement_that_uses_most_of_its_tolerance():
    r = _run(GOOD, [_m(case="a", difference=0.05), _m(case="b", difference=-0.09), _m(case="c", difference=0.5, tolerance=10.0)])
    assert r.worst.case == "b" and r.passed
    assert _run(GOOD, [_m(case="a"), _m(case="z", difference=1e-9, tolerance=0.0)]).worst.case == "z"
    d = r.as_dict()
    assert d["passed"] is True and d["ran_at"] == NOW.isoformat() and d["measurements"][1]["passed"] is True


# ── from the reference suite's rows ──────────────────────────────────────────────────────────────────────────────────
def test_a_reference_row_becomes_a_measurement_with_nothing_changed():
    from tests.reference.refmarket import Row
    row = Row("IRS", "5Y", "par rate, replica", 3.4810001, 3.481, "bp", 1e-3, scale=100, cause="a stated convention", kind="convention")
    m = from_reference_row(row)
    assert (m.case, m.metric, m.ours, m.against, m.unit, m.tolerance, m.kind, m.note) == ("5Y", "par rate, replica", 3.4810001, 3.481, "bp", 1e-3,
                                                                                         "convention", "a stated convention")
    assert m.difference == pytest.approx(1e-5) and m.passed == row.ok and m.standard_error is None


def test_a_row_counted_in_standard_errors_gives_the_standard_error_back():
    from tests.reference.refmarket import Row
    se = 0.25
    m = from_reference_row(Row("CCR paths", "t=1 T=2", "martingale", 100.5, 100.0, "standard errors", 4.0, scale=1.0 / se))
    assert m.standard_error == pytest.approx(se) and m.difference == pytest.approx(2.0)


# ── the cards, run ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_curve_reprices_every_quote_from_one_week_to_fifty_years():
    card = by_id("par-swap-reprices-its-quote")
    r = run(card, NOW)
    assert r.problems(card) == [] and r.passed and r.reference.startswith("QuantLib 1.")
    tenors = [m.case.split()[1] for m in r.measurements if m.metric == "par rate on Rijeka DFs"]
    assert len(tenors) == 32 and tenors[0] == "1W" and tenors[-1] == "50Y"
    assert sum(m.metric == "par rate, replica" for m in r.measurements) == 4 and len(r.measurements) == 37
    assert abs(r.worst.difference) < 1e-6 and r.worst.unit == "bp"


def test_the_calibration_gives_back_the_parameters_it_was_made_from():
    card = by_id("hull-white-calibration-round-trip")
    r = run(card, NOW)
    assert r.problems(card) == [] and r.passed and r.reference is None and len(r.measurements) == 3
    assert {m.metric: m.unit for m in r.measurements} == {"mean reversion recovered": "per year", "volatility recovered": "bp",
                                                         "root mean square error of the fit": "bp of vol"}


def test_caps_and_floors_against_quantlibs_formula_and_its_own_pricer():
    """Since 15 December 2026 the engine's option time is the published one for a compounding rate, the start plus a
    third of the period. The card holds the engine to QuantLib's formula at that time, and to QuantLib's own pricer
    of a cap on the period's rate: that pricer ends the period at its last fixing, a day earlier, which is worth
    0.02% to 0.07% of premium, and with that day allowed for the two agree to a thousandth of a percent."""
    card = by_id("cap-floor-against-bachelier")
    r = run(card, NOW)
    assert r.problems(card) == [] and r.passed and len(r.measurements) == 21 and all(m.kind == "replica" for m in r.measurements)
    rec = [m for m in r.measurements if m.metric.startswith("NPV less the option-time difference")]
    assert len(rec) == 4 and all(m.passed and m.tolerance == 0.001 for m in rec)
    gaps = sorted(m.detail["engine_vs_quantlib_pct"] for m in rec)
    assert 0.01 < gaps[0] and gaps[-1] < 0.08                                   # was 0.75 to 3.21 with the half of the period
    assert all(abs(m.detail["engine_vs_quantlib_pct"] - m.detail["option_time_difference_pct"]) < 1e-4 for m in rec)
    assert any("0.02% to 0.07%" in t for t in card.does_not_show)


def test_a_caplets_option_time_is_the_start_plus_a_third_of_the_period():
    """The engine's function against the integral it stands for: the square of a line that is one until the period
    starts and falls to nothing at its end, integrated from the valuation date, by the midpoint rule on a fine grid."""
    from pricing.cap_floor import option_time
    val = date(2026, 10, 30)
    def integral(s, e, n=200_000):
        ts, te = (s - val).days, (e - val).days
        if te <= 0:
            return 0.0
        h = te / n
        return sum(min(1.0, max(0.0, (te - (i + 0.5) * h) / (te - ts))) ** 2 for i in range(n)) * h / 365.0
    for s, e in ((date(2027, 1, 30), date(2027, 4, 30)), (val, date(2027, 1, 30)), (date(2026, 9, 30), date(2026, 12, 30)),
                 (date(2031, 5, 3), date(2032, 5, 3)), (date(2026, 10, 29), date(2026, 10, 31))):
        assert option_time(val, s, e) == pytest.approx(integral(s, e), rel=1e-6), (s, e)
    assert option_time(val, date(2027, 1, 30), date(2027, 4, 30)) * 365 == pytest.approx(92 + 90 / 3)
    assert option_time(val, date(2026, 7, 1), val) == 0.0 and option_time(val, date(2026, 7, 1), date(2026, 10, 1)) == 0.0


def test_ten_thousand_schedules_on_the_card():
    card = by_id("schedule-dates-against-quantlib")
    r = run(card, NOW)
    assert r.problems(card) == [] and r.passed and len(r.measurements) == 17
    assert all(m.difference == 0 and m.tolerance == 0 and m.unit == "schedules" for m in r.measurements)


def test_what_a_reference_row_kept_beside_its_figure_comes_with_it():
    from tests.reference.refmarket import Row
    m = from_reference_row(Row("IRS", "a leg", "accrual periods that differ", 1, 0, "periods", 0.0, extra={"rijeka": ["2027-01-29..2027-02-26"]}))
    assert m.detail == {"rijeka": ["2027-01-29..2027-02-26"]} and not m.passed


def test_the_cva_card_carries_the_standard_error_its_tolerance_is_counted_in():
    """A simulated figure is judged in standard errors. The card's check runs 160,000 paths in sixteen batches, gives
    the standard error from their spread, and its tolerance is three of them."""
    from evidence.checks_simulated import CVA_TOLERANCE
    card = by_id("cva-against-a-strip-of-swaptions")
    r = run(card, NOW)
    assert r.passed and len(r.measurements) == 2 and [m.case.split(", ")[1] for m in r.measurements] == ["unilateral CVA", "unilateral DVA"]
    assert r.problems(card) == [] and state(card, r) == ("READY", [])
    for m in r.measurements:
        se = m.detail["standard_error_pct"]
        assert 0.25 < se < 0.45 and m.detail["paths"] == 160_000              # 0.64% on 40,000 paths, halved by four times the paths
        assert 2.4 * se < CVA_TOLERANCE < 3.6 * se                            # the tolerance is about three standard errors
        assert abs(m.standard_error / m.against) * 100 == pytest.approx(se)
    bare = replace(card, check=replace(card.check, sources=("tests.reference.test_ref_ccr:cva_rows",)))
    assert "2 simulated figures without a standard error" in run(bare, NOW).problems(bare)      # the suite's own rows carry none


def test_every_tolerance_says_where_it_comes_from_and_who_accepted_it():
    """As accepted on 15 December 2026: each card with a check is signed, and every metric it measures has a basis
    with its rule, what was measured and a source."""
    assert [c.id for c in CARDS if c.check and c.check.tolerances_signed is None] == []
    for c in (c for c in CARDS if c.check):
        signed = c.check.tolerances_signed
        assert signed.by == "Miko Devedzic" and signed.on == date(2026, 12, 15)
        r = run(c, NOW)
        assert state(c, r) == ("READY", []), c.id
        for m in r.measurements:
            b = c.check.basis_of(m.metric)
            assert b is not None and len(b.rule) > 40 and len(b.measured) > 40 and len(b.source) > 20, (c.id, m.metric)
        assert all(m.kind != "convention" for m in r.measurements) or c.id != "cap-floor-against-bachelier"
    hw = {m.metric: m.tolerance for m in run(by_id("hull-white-calibration-round-trip"), NOW).measurements}
    assert hw == {"mean reversion recovered": 1e-5, "volatility recovered": 0.01, "root mean square error of the fit": 0.001}


def test_a_sign_off_needs_a_basis_and_a_basis_covers_what_is_measured():
    from evidence.model import Basis
    signed = replace(GOOD, check=replace(GOOD.check, tolerances_signed=Signoff("the owner", date(2026, 12, 15)), basis=()))
    assert "the tolerances are signed without saying where they come from" in signed.problems()
    thin = replace(GOOD, check=replace(GOOD.check, basis=(Basis(rule="a rule", measured=" ", source="a source"),)))
    assert "a tolerance's basis needs its rule, what was measured and a source" in thin.problems()
    one = replace(GOOD, check=replace(GOOD.check, basis=(Basis("a rule", "a measurement", "a source", metrics=("another metric",)),)))
    r = _run(one, [_m()])
    assert any(p.startswith("a tolerance without its basis: ") for p in r.problems(one))
    every = replace(GOOD, check=replace(GOOD.check, basis=(Basis("a rule", "a measurement", "a source"),)))
    assert not any("basis" in p for p in _run(every, [_m()]).problems(every))


def test_reading_the_cards_needs_neither_the_reference_suite_nor_quantlib():
    import subprocess
    import sys
    code = ("import sys, evidence; from evidence import CARDS; [c.problems() for c in CARDS]; "
            "bad = [m for m in sys.modules if m.startswith(('QuantLib', 'tests.reference', 'numpy'))]; print(bad); sys.exit(1 if bad else 0)")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "backend", capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


def test_a_model_assumption_has_nothing_to_run():
    with pytest.raises(ValueError):
        run(by_id("rates-follow-one-factor"))


# ── The proved cards: the proof is there, it is whole, and the engine is held to it ─────────────────────────────
import pathlib                                                                             # noqa: E402
import re as _re                                                                           # noqa: E402

_REPO = pathlib.Path(__file__).resolve().parents[2]
PROVEN = [c for c in CARDS if c.level is Level.PROVEN]


def _lean_code(path) -> str:
    """A Lean file without its comments: block comments, then what follows `--` on a line."""
    code = _re.sub(r"/-.*?-/", "", path.read_text(), flags=_re.S)
    return "\n".join(line.split("--")[0] for line in code.splitlines())


# How a Lean file states something without proving it, or steps outside the kernel.
_HOLE = _re.compile(r"\b(sorry\w*|admit|axiom|opaque|native_decide|unsafe|implemented_by|extern)\b")


def test_a_proved_card_names_theorems_that_are_in_the_source_and_no_source_has_a_hole():
    """A card cannot name a theorem the file does not prove, and no file of the project can leave a proof open or
    declare an axiom. The kernel's own check is `lake build` in proofs/ (the proofs workflow), which alone says a
    proof is a proof and the statement is the one written; this is what the unit suite can see without Lean."""
    sources = [f for f in (_REPO / "proofs").rglob("*.lean") if ".lake" not in f.parts]
    assert sources
    for f in sources:
        code = _lean_code(f)
        assert not _HOLE.search(code), f.name
        # nothing imported but the library and the project's own files
        assert all(_re.fullmatch(r"(Mathlib|Rijeka)(\.\w+)*", m) for m in _re.findall(r"^import\s+(\S+)", code, _re.M)), f.name
    pinned = (_REPO / "proofs" / "lean-toolchain").read_text().strip().split(":v")[-1]
    assert f'rev = "v{pinned}"' in (_REPO / "proofs" / "lakefile.toml").read_text()
    for card in PROVEN:
        code = _lean_code(_REPO / card.proof.source)
        for name in card.proof.theorem.split(","):
            short = name.strip().removeprefix("Rijeka.")
            assert _re.search(rf"^theorem {short}\b", code, _re.M), (card.id, name)
            assert _re.search(rf"^#print axioms Rijeka\.{short}$", code, _re.M), (card.id, name)
        assert f"Lean {pinned}" in card.proof.checker and f"Mathlib v{pinned}" in card.proof.checker


def test_a_hole_in_a_proof_is_seen_in_every_spelling_and_a_comment_is_not_a_theorem():
    for hole in ("theorem t : 1 = 2 := by sorry", "theorem t : 1 = 2 := sorryAx _", "axiom t : 1 = 2", "theorem t : 1 = 2 := by admit",
                 "opaque t : 1 = 2", "theorem t : 2 = 2 := by native_decide"):
        assert _HOLE.search(hole), hole
    assert not _HOLE.search("theorem t : 1 = 1 := rfl")
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".lean") as f:
        f.write("/- theorem ghost : 1 = 1 := rfl -/\n-- theorem ghost2 : 1 = 1 := rfl\n-- #print axioms Rijeka.ghost\ntheorem real : 1 = 1 := rfl -- sorry\n")
        f.flush()
        code = _lean_code(Path(f.name))
    assert "ghost" not in code and "theorem real" in code and "sorry" not in code


def test_a_proved_card_s_commit_holds_the_proof_as_it_is_now():
    """Where the repository's history is at hand (not in a shallow checkout), the commit a card names exists and the
    proof there is the proof here: a card cannot point at a commit of nothing, or at an older proof."""
    import subprocess
    for card in PROVEN:
        assert _re.fullmatch(r"[0-9a-f]{40}", card.proof.commit)
        there = subprocess.run(["git", "-C", str(_REPO), "show", f"{card.proof.commit}:{card.proof.source}"], capture_output=True, text=True)
        if there.returncode != 0:
            pytest.skip("the commit is not in this checkout's history")
        assert there.stdout == (_REPO / card.proof.source).read_text(), card.id


def test_a_proved_card_says_the_proof_is_not_of_the_code_and_carries_the_test_that_ties_them():
    for card in PROVEN:
        assert card.check is not None and "test" in card.proof.bridge.lower()
        assert any("not of the code" in limit for limit in card.does_not_show), card.id
    limits = " ".join(by_id("floating-leg-telescopes").does_not_show)
    assert "standard dollar SOFR swap is outside" in limits and "another schedule" in limits
    assert "PFE" in " ".join(by_id("netting-never-increases-exposure").does_not_show)


def test_the_engine_is_held_to_what_is_proved():
    from evidence.run import run
    for card in PROVEN:
        got = run(card, datetime(2026, 12, 15, tzinfo=timezone.utc))
        assert got.problems(card) == [] and got.passed, (card.id, got.problems(card))
        assert all(abs(m.difference) <= m.tolerance for m in got.measurements)
    legs = run(by_id("floating-leg-telescopes"), datetime(2026, 12, 15, tzinfo=timezone.utc))
    assert len(legs.measurements) == 8 and max(abs(m.difference) for m in legs.measurements) < 1e-9      # bp of notional


def test_the_floating_leg_check_fails_when_the_leg_is_outside_the_theorem(monkeypatch):
    """With a payment lag a coupon is discounted from another day than its period's end, and the identity does not
    hold: the check must refuse the leg and not report it as agreeing."""
    from evidence import checks
    lagged = checks._float_leg
    for outside in ({"payment_lag": 2}, {"spread": 0.001}, {"leverage": 2.0}, {"discount_curve_id": "USD_OTHER"}, {"effective_date": "2026-09-15"}):
        monkeypatch.setattr(checks, "_float_leg", lambda *a, o=outside: {**lagged(*a), **o})
        with pytest.raises((RuntimeError, KeyError), match="not the one the theorem is about|USD_OTHER"):
            checks.floating_leg_telescopes()


def test_the_netting_check_fails_when_the_netted_exposure_is_the_larger(monkeypatch):
    """The check must be one that can fail: an engine that kept the absolute value where it should keep the positive
    part gives a netted exposure above the sum for these sets, and the measurement is then outside its tolerance."""
    import numpy as np

    import ccr.exposure as E
    from evidence import checks
    real = E.exposures
    def broken(v, t, csa, **kw):
        out = dict(real(v, t, csa, **kw))
        if v[:, 1:].std() > 2.2e5 * np.sqrt(30):               # the summed set alone: its paths are the widest
            out["ee"] = (np.array(out["ee"]) * 3).tolist()
        return out
    monkeypatch.setattr(E, "exposures", broken)
    m = checks.netting_never_increases_exposure()[0]
    assert m.difference > m.tolerance and not m.passed
