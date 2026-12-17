"""The Bermudan swaption ticket in cells, by another route than the engine's.

The engine (pricing/bermudan.py) carries the short rate's deviation and takes each expectation under the bond that
matures at the next exercise date. The sheet takes the same Hull-White model in its linear Gaussian form: one normal
state x with variance zeta(t) = s^2 (e^{2at} - 1) / 2a, and every value divided by the numeraire, in which a bond is
P(0,T) exp(-H(T) x - H(T)^2 zeta / 2), H(T) = (1 - e^{-aT}) / a. A value between two exercise dates is then a plain
average of the next date's values, with no discounting left to do, and it is taken on a grid in cells. Nothing but the
curve, the market's vols, a and the engine's answers comes from the engine: the sheet's price, its European and the
vol the model gives each exercise date are formulas."""
from __future__ import annotations

from datetime import timedelta

from openpyxl import Workbook
from openpyxl.utils import get_column_letter as L

from methodology import workbook as W
from methodology.replicate import DF, IN, RJ, Market, _curve_sheet, _hdr, _readme, _spot, _widths, _years_on

HALF, STEP = 130, 0.05           # nodes either side of nought, and their spacing in standard deviations: 6.5 each way
N_, YEARS_TO, TENOR = 10_000_000, 1, 5


class _Quotes:
    """The workbook market's swaption grid, in the shape the vol's lookup reads."""
    def __init__(self, mkt: Market):
        self._m = mkt

    def quotes(self, cid):
        return self._m.vol_quotes if cid == "USD_SWVOL_ATM" else []

    def snapshot_date(self, _cid):
        return self._m.vol_date


def the_option(mkt: Market) -> dict:
    """A payer, one year into five, struck at the swap's forward rate, on the yearly list the ticket writes."""
    from ccr.options import swaption_vol_bp
    from ccr.calibration import RN_DEFAULT_A
    from pricing.bermudan import exercise_dates, payer_terms, price_bermudan, remaining_tenors
    from pricing.swaption import swap_pay_dates
    val = mkt.valuation_date
    expiry = _years_on(val, YEARS_TO)
    expiry += timedelta(days=7 - expiry.weekday() if expiry.weekday() > 4 else 0)          # off a weekend, as the ticket does
    start = _spot(expiry)
    end = _years_on(start, TENOR)
    dates = exercise_dates(expiry, start, end)
    pays = swap_pay_dates(start, end, 1.0)
    a = float((mkt.hw1f or {}).get("a") or RN_DEFAULT_A)
    vols = [swaption_vol_bp(_Quotes(mkt), "USD", e, t)[0] for e, t in remaining_tenors(dates, start, end, val)]
    unit = payer_terms(start, pays, 1.0, dates[0], val)
    df = lambda y: mkt.curve.df(val + timedelta(days=int(round(y * 365))))                 # noqa: E731
    strike = sum(w * df(b[0][0]) for w, b in unit[:2]) / -sum(w * df(b[0][0]) for w, b in unit[2:])
    res = price_bermudan(N_, strike, True, expiry, start, end, dates, a, mkt.curve, val, vols_bp=vols)
    return {"expiry": expiry, "start": start, "end": end, "dates": dates, "pays": pays, "a": a, "vols": vols, "strike": strike, "res": res}


def bermudan_workbook(mkt: Market):
    o = the_option(mkt)
    res, n = o["res"], len(o["dates"])
    wb = Workbook()
    _readme(wb, "Bermudan swaption", [
        f"Default trade: USD 10m payer Bermudan, one year into five, strike = forward {o['strike']:.4%}, exercisable on {n} dates: the expiry and each "
        "anniversary of the swap's start while a year or more is left. Each date delivers what is then left of the one swap.",
        "The model is Hull-White one-factor. The sheet writes it in its linear Gaussian form (one normal state, values divided by the numeraire) and "
        "works back from the last exercise date on a grid: at each node the larger of exercising and waiting. The engine uses another measure and another "
        "quadrature, so the agreement is between two calculations, not one typed twice.",
        "sigma is the one number that comes nearest, in least squares, to the market's normal vols of the Europeans the option is made of. The Fit sheet "
        "computes the vol the model gives each and checks that the engine's sigma is the least-squares one.",
        "To see a sensitivity, type 1 in the cell 'Zero rates shifted by (bp)' and compare the price with the engine's IR01: sigma is held, as it is there.",
        f"Rijeka NPV: {res['npv']:,.2f}; European on the expiry alone: {res['european_npv']:,.2f}; the right to wait is worth {res['early_exercise_premium']:,.2f}.",
    ], mkt)
    _curve_sheet(wb, mkt)
    ws = wb.create_sheet("Bermudan", 1)
    for r, (label, v, fmt, fill) in enumerate([
            ("Notional", N_, "#,##0", IN), ("Strike", o["strike"], "0.0000%", IN), ("Payer (1) / Receiver (-1)", 1, "0", IN),
            ("Mean reversion a", o["a"], "0.0000", IN), ("sigma (bp), fitted by the engine", res["sigma"] * 1e4, "0.000000", RJ),
            ("Zero rates shifted by (bp)", 0, "0.00", IN), ("Swap start", o["start"], "yyyy-mm-dd", IN)], 1):
        ws.cell(row=r, column=1, value=label)
        c = ws.cell(row=r, column=2, value=v); c.number_format = fmt; c.fill = fill
    # the swap's dates: the start, then each payment date; what each exercise date delivers, in cash at those dates
    c0, c1 = 12, 12 + len(o["pays"])
    _hdr(ws, 11, ["Date", "t (years of 365)", "DF, shifted", "H(t)", "Accrual (ACT/360)"] + [f"Cash if exercised on date {j + 1}" for j in range(n)])
    for i, d in enumerate([o["start"]] + list(o["pays"])):
        r = c0 + i
        ws.cell(row=r, column=1, value="=B7" if i == 0 else d).number_format = "yyyy-mm-dd"
        ws.cell(row=r, column=2, value=f"=(A{r}-ValDate)/365").number_format = "0.000000"
        ws.cell(row=r, column=3, value=f"={DF(f'A{r}')}*EXP(-$B$6/10000*B{r})").number_format = "0.000000000"
        ws.cell(row=r, column=4, value=f"=(1-EXP(-$B$4*B{r}))/$B$4").number_format = "0.000000"
        if i:
            ws.cell(row=r, column=5, value=f"=(A{r}-A{r - 1})/360").number_format = "0.000000"
    # the exercise dates and the model's variance to each
    e0, e1 = c1 + 4, c1 + 3 + n
    _hdr(ws, e0 - 1, ["Exercise date", "t", "zeta(t) = s^2 (e^(2at) - 1)/2a", "sqrt(zeta)", "Step's deviation from the date before", "First period starts on row"])
    for j, d in enumerate(o["dates"]):
        r = e0 + j
        ws.cell(row=r, column=1, value=d).number_format = "yyyy-mm-dd"
        ws.cell(row=r, column=2, value=f"=(A{r}-ValDate)/365").number_format = "0.000000"
        ws.cell(row=r, column=3, value=f"=($B$5/10000)^2*(EXP(2*$B$4*B{r})-1)/(2*$B$4)").number_format = "0.000000000"
        ws.cell(row=r, column=4, value=f"=SQRT(C{r})").number_format = "0.000000000"
        ws.cell(row=r, column=5, value=f"=SQRT(C{r}-C{r - 1})" if j else f"=D{r}").number_format = "0.000000000"
        # the first period that starts on or within a week before the exercise date
        ws.cell(row=r, column=6, value=f"={c0}+COUNTIF($A${c0}:$A${c1},\"<\"&(A{r}-7))")
        for i in range(c1 - c0 + 1):
            q, col = c0 + i, 6 + j
            coupon = f"-IF(ROW()>$F${r},$B$2*E{q},0)" if i else ""
            ws.cell(row=q, column=col, value=f"=IF(ROW()=$F${r},1,0){coupon}{'-1' if q == c1 else ''}").number_format = "0.000000"
    # the grid: per exercise date its nodes, the value of exercising, of waiting, and the larger
    g = wb.create_sheet("Grid")
    g0, g1 = 4, 4 + 2 * HALF
    g["A1"] = "Per unit of notional, divided by the numeraire. Node k stands k x 0.05 standard deviations from nought at each date. Waiting is the average of the next date's larger value over the step's normal density."
    g.cell(row=2, column=1, value="k"); g.cell(row=3, column=1, value="k")
    flows = lambda q: f"Bermudan!${q}${c0}:${q}${c1}"                                     # noqa: E731
    for i in range(2 * HALF + 1):
        g.cell(row=g0 + i, column=1, value=i - HALF)
    for j in range(n):
        x, ex, hold, best = (L(2 + 4 * j + k) for k in range(4))
        nx, nbest = L(2 + 4 * (j + 1)), L(5 + 4 * (j + 1))
        e = e0 + j
        for k, t in enumerate([f"x, date {j + 1}", "Exercise", "Wait", "Larger"]):
            g.cell(row=3, column=2 + 4 * j + k, value=t).font = W.F_H
            g.cell(row=3, column=2 + 4 * j + k).fill = W.FILL_H
        for r in range(g0, g1 + 1):
            g[f"{x}{r}"] = f"=$A{r}*{STEP}*Bermudan!$D${e}"
            g[f"{ex}{r}"] = f"=Bermudan!$B$3*SUMPRODUCT({flows(L(6 + j))}*{flows('C')}*EXP(-{flows('D')}*{x}{r}-0.5*{flows('D')}^2*Bermudan!$C${e}))"
            g[f"{hold}{r}"] = 0 if j == n - 1 else (f"=SUMPRODUCT(EXP(-0.5*((${nx}${g0}:${nx}${g1}-{x}{r})/Bermudan!$E${e + 1})^2)*${nbest}${g0}:${nbest}${g1})"
                                                   f"*{STEP}*Bermudan!$D${e + 1}/(Bermudan!$E${e + 1}*SQRT(2*PI()))")
            g[f"{best}{r}"] = f"=MAX({ex}{r},{hold}{r},0)"
    at0 = lambda rng: f"SUMPRODUCT(EXP(-0.5*(Grid!$A${g0}:$A${g1}*{STEP})^2)*{rng})*{STEP}/SQRT(2*PI())"      # noqa: E731
    col = lambda c: f"Grid!${c}${g0}:${c}${g1}"                                           # noqa: E731
    p0 = e1 + 3
    put = lambda r, label, f, fill=None, fmt="#,##0.00": (ws.cell(row=r, column=1, value=label), setattr(ws.cell(row=r, column=2, value=f), "number_format", fmt),      # noqa: E731
                                                          fill and setattr(ws.cell(row=r, column=2), "fill", fill))
    put(p0, "Bermudan (formulas)", f"=B1*{at0(col('E'))}")
    put(p0 + 1, "Bermudan (Rijeka)", res["npv"], RJ)
    put(p0 + 2, "European, the expiry alone (formulas)", f"=B1*{at0('(' + col('C') + '>0)*' + col('C'))}")
    put(p0 + 3, "European, the expiry alone (Rijeka)", res["european_npv"], RJ)
    put(p0 + 4, "The right to wait (formulas)", f"=B{p0}-B{p0 + 2}")
    put(p0 + 5, "The right to wait (Rijeka)", res["early_exercise_premium"], RJ)
    put(p0 + 6, "IR01 (Rijeka): the change for 1 in B6", res["ir01"], RJ)
    put(p0 + 7, "Vega (Rijeka): 1bp on every market vol, sigma fitted again", res["vega"], RJ)
    put(p0 + 8, "Theta (Rijeka): one day", res["theta"], RJ)
    _widths(ws, [52, 18, 30, 16, 34] + [24] * n)
    _widths(g, [6] + [13] * (4 * n))
    g.freeze_panes = "B4"
    # the fit: the model's vol for the at-the-money European on each date, and the least-squares condition
    f = wb.create_sheet("Fit")
    _hdr(f, 1, ["Exercise date", "Market normal vol (bp)", "Annuity", "Floating leg", "Forward", "At-the-money price", "Model vol (bp), formulas", "Model vol (bp), Rijeka", "k = model vol / sigma", "k x (market - model)"])
    h0, h1 = n + 6, n + 6 + 2 * HALF
    f.cell(row=h0 - 2, column=1, value="The at-the-money European on each date, at the grid's nodes (exercise value only, per unit)")
    for j in range(n):
        r, e, A_ = 2 + j, e0 + j, flows("C")
        f.cell(row=r, column=1, value=f"=Bermudan!A{e}").number_format = "yyyy-mm-dd"
        c = f.cell(row=r, column=2, value=o["vols"][j]); c.fill = RJ
        after = f"(ROW({A_})>Bermudan!$F${e})"
        f.cell(row=r, column=3, value=f"=SUMPRODUCT({after}*Bermudan!$E${c0}:$E${c1}*{A_})")
        f.cell(row=r, column=4, value=f"=SUMPRODUCT((ROW({A_})=Bermudan!$F${e})*{A_})-Bermudan!$C${c1}")
        f.cell(row=r, column=5, value=f"=D{r}/C{r}").number_format = "0.0000%"
        nodes = f"${L(1 + j)}${h0}:${L(1 + j)}${h1}"
        f.cell(row=r, column=6, value=f"=SUMPRODUCT(EXP(-0.5*(Grid!$A${g0}:$A${g1}*{STEP})^2)*{nodes})*{STEP}/SQRT(2*PI())").number_format = "0.000000000"
        f.cell(row=r, column=7, value=f"=F{r}/(C{r}*SQRT(Bermudan!B{e}/(2*PI())))*10000").number_format = "0.0000"
        c = f.cell(row=r, column=8, value=res["fit"][j]["model_bp"]); c.fill = RJ; c.number_format = "0.0000"
        f.cell(row=r, column=9, value=f"=G{r}/Bermudan!$B$5").number_format = "0.000000"
        f.cell(row=r, column=10, value=f"=I{r}*(B{r}-G{r})").number_format = "0.000000"
        # the swap struck at its own forward: the cash of the Bermudan's column with the strike moved to the forward
        for i in range(2 * HALF + 1):
            x = f"Grid!${L(2 + 4 * j)}{g0 + i}"
            f.cell(row=h0 + i, column=1 + j, value=f"=MAX(SUMPRODUCT(({flows(L(6 + j))}+{after}*(Bermudan!$B$2-$E${r})*Bermudan!$E${c0}:$E${c1})*{A_}"
                                                    f"*EXP(-{flows('D')}*{x}-0.5*{flows('D')}^2*Bermudan!$C${e})),0)")
    last = 1 + n
    f.cell(row=n + 3, column=1, value="Least squares: the sum of k x (market - model) over the sum of k^2, in bp of sigma (nought at the best sigma)")
    f.cell(row=n + 3, column=9, value=f"=SUM(J2:J{last})/SUMPRODUCT(I2:I{last}*I2:I{last})").number_format = "0.000000"
    f.cell(row=n + 3, column=10, value=f"=Bermudan!B5+I{n + 3}").number_format = "0.000000"
    _widths(f, [24] * 10)
    W.check(wb, "Bermudan", "Bermudan price: the linear Gaussian grid in cells vs the engine", f"B{p0}", f"B{p0 + 1}", 2e-4)
    W.check(wb, "Bermudan", "European on the expiry alone", f"B{p0 + 2}", f"B{p0 + 3}", 2e-4)
    for j in range(n):
        W.check(wb, "Fit", f"The model's normal vol on exercise date {j + 1}", f"G{2 + j}", f"H{2 + j}", 5e-4)
    W.check(wb, "Fit", "sigma is the least-squares one: sigma plus the correction vs the engine's sigma", f"J{n + 3}", "Bermudan!B5", 5e-4)
    W.ticket(wb, "ANALYTICS", [("PRICE", f"Bermudan!B{p0}", "#,##0.00", "USD, bought"), ("EUROPEAN", f"Bermudan!B{p0 + 2}", "#,##0.00", "the expiry date alone"),
                               ("RIGHT TO WAIT", f"Bermudan!B{p0 + 4}", "#,##0.00", "Bermudan less European")])
    W.ticket(wb, "TERMS", [("NOTIONAL", "Bermudan!B1", "#,##0", "USD"), ("STRIKE", "Bermudan!B2", "0.0000%", "at the forward"),
                           ("EXERCISE DATES", f"Bermudan!A{e0}", "yyyy-mm-dd", f"the first of {n}"), ("SIGMA", "Bermudan!B5", "0.00", "bp, fitted to the market's vols")])
    for sym, notn, ref, note, fmt in [
            ("H(T)", "(1 - e^(-aT)) / a", f"Bermudan!D{c1}", "how far a bond moves with the state", "0.000000"),
            ("zeta(t)", "sigma^2 (e^(2at) - 1) / 2a", f"Bermudan!C{e0}", "the state's variance at the date", "0.000000000"),
            ("P~(T)", "P(0,T) exp(-H(T) x - H(T)^2 zeta / 2)", None, "a bond over the numeraire, at state x", ""),
            ("Exercise", "sum of cash x P~ over what is left of the swap", f"Grid!C{g0 + HALF}", "date 1, at x = 0", "0.000000000"),
            ("Wait", "average of the next date's larger value", f"Grid!D{g0 + HALF}", "date 1, at x = 0", "0.000000000"),
            ("V", "N x average of the first date's larger value", f"Bermudan!B{p0}", "the Bermudan", "#,##0.00")]:
        W.derive(wb, sym, notn, ref, note, fmt or "General")
    return wb, float(res["npv"])
