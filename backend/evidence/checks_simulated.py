"""A check of a simulated figure against an exact one, with the standard error of the simulated figure.

It uses the reference suite and QuantLib (development requirements), so nothing here is imported until it is run.
"""
from __future__ import annotations

import math

from evidence.model import Measurement

CVA_BATCHES, CVA_BATCH_PATHS, CVA_FIRST_SEED = 16, 10_000, 101      # 160,000 paths in sixteen independent batches
CVA_TOLERANCE = 1.1                                                  # % of the QuantLib figure; its basis is on the card


def cva_against_a_strip_of_swaptions() -> list[Measurement]:
    """The comparison of tests/reference/test_ref_ccr.py (cva_rows), run on sixteen independent batches of paths.

    The figure is the mean of the batches; its standard error is the batches' standard deviation over the square
    root of their number. CVA is an expectation, so a batch's figure is unbiased and the mean of sixteen batches of
    10,000 paths has the error of one run of 160,000."""
    from tests.reference import test_ref_ccr as T

    def paths(seed: int):
        T.set_eval(T.VAL)
        cal = T.C.Calibration("RISK_NEUTRAL", {T.KEY: T.C.Factor(T.KEY, "RATES", a=T.A, sigma=T.SIGMA)}, T.np.eye(1), [T.KEY], drift_mode="forward")
        return T.simulate(cal, {T.KEY: T.rijeka_curve()}, {}, {}, T.VAL, 72, n_paths=CVA_BATCH_PATHS, seed=seed)

    batches = [T.cva_rows(paths(CVA_FIRST_SEED + i)) for i in range(CVA_BATCHES)]
    out = []
    for k, first in enumerate(batches[0]):
        ours = [b[k].rijeka for b in batches]
        mean = sum(ours) / len(ours)
        se = math.sqrt(sum((x - mean) ** 2 for x in ours) / (len(ours) - 1) / len(ours))
        theirs = first.quantlib
        pct, se_pct = 100.0 * (mean / theirs - 1.0), 100.0 * se / abs(theirs)
        out.append(Measurement(
            case=first.case, metric=first.metric, ours=mean, against=theirs, difference=pct, unit="% of the QuantLib figure",
            tolerance=CVA_TOLERANCE, standard_error=se,
            note=f"{CVA_BATCHES} batches of {CVA_BATCH_PATHS:,} paths; the standard error is {se_pct:.2f}% of the QuantLib figure, "
                 f"so the difference is {abs(pct) / se_pct:.1f} standard errors",
            detail={"standard_error_pct": se_pct, "batches": CVA_BATCHES, "paths": CVA_BATCHES * CVA_BATCH_PATHS}))
    return out
