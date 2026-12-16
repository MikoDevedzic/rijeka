// trade-window/xva-shared.test.js
// The pure helpers the rates and FX / digital-asset XVA tabs share (xva-shared.js): the money
// format, the spread-curve payload from the tenor grid, the VA strip rows (bp on rate for rates,
// bp of notional for FX), the on-chain comparison rows, the FX CSA body, the quote-currency
// notional and the vol badge. Run: npm test.
import { describe, it, expect, vi } from 'vitest'

// As the other trade-window tests: the panels import the session helper, whose supabase
// client needs env vars at import time; the helpers under test never call it.
vi.mock('../../lib/session', () => ({ getSessionMaybe: async () => null, getSessionSafe: async () => null }))

import {
  VA_KEYS, SPREAD_DEFAULTS, defaultSpreads, fmtMoney, fmtDollar, toCurve, flatSpread, spreadCurvePayload, imUsdValue, imUsdProblem, CRYPTO_GROUPS, IM_NOTE, RATES_MVA_NOTE, FX_MVA_NOTE, numOrNull,
  buildVaRows, withFunding, onChainCompareRows, fxCsaBody, quoteNotional, volBadge, collateralBody, collateralLabel, onChainSaving, rateBp01, allInRate, recordTerms,
  XVA_VIEW_KEY, defaultXvaView, storedXvaView, HIDDEN_INPUT_DEFAULTS, spreadsAreDefault, assumptionsAreDefault, fundingBasis,
  ratesModelWords, fxModelWords, runAssumesLine, NO_CALIBRATION_LINE, wrongWayLine, CREDIT_LINKS, regimesWords, regimesParts,
  stepWord, stepUnit, stepsShown,
} from './xva-shared'

const xva = { npv: 12500.4, cva: -3200.6, dva: 900.2, fca: -1100, fba: 300, kva: -2400, mva: -800, all_in: 6199 }

describe('fmtMoney', () => {
  it('is the rates tab\'s fmtDollar for USD: signed, rounded, thousands', () => {
    expect(fmtDollar(1234.6)).toBe('+$1,235')
    expect(fmtDollar(-1234.4)).toBe('-$1,234')
    expect(fmtDollar(0)).toBe('+$0')
    expect(fmtDollar(-0.4)).toBe('+$0')          // a figure that rounds to nothing has no minus sign
    expect(fmtDollar(-0.5)).toBe('+$0')
    expect(fmtDollar(-0.6)).toBe('-$1')
    expect(fmtDollar(null)).toBe('—')
  })
  it('switches the symbol with the quote currency and prefixes an unknown code', () => {
    expect(fmtMoney(-89, 'EUR')).toBe('-€89')
    expect(fmtMoney(12345.6, 'CHF')).toBe('+CHF 12,346')
    expect(fmtMoney(NaN, 'JPY')).toBe('—')
  })
})

describe('spread curves', () => {
  it('turns the tenor grid into [{t, spread_bp}] on 1Y…10Y, blanks as 0', () => {
    expect(toCurve(SPREAD_DEFAULTS.cp)).toEqual([
      { t: 1, spread_bp: 72 }, { t: 2, spread_bp: 78 }, { t: 3, spread_bp: 83 }, { t: 5, spread_bp: 91 }, { t: 7, spread_bp: 97 }, { t: 10, spread_bp: 105 },
    ])
    expect(toCurve({ '1Y': '10', '5Y': '' })[3]).toEqual({ t: 5, spread_bp: 0 })
  })
  it('the flat value is the 5Y pillar, else the first filled cell', () => {
    expect(flatSpread(SPREAD_DEFAULTS.ftp)).toBe(55)
    expect(flatSpread({ '1Y': '20', '2Y': '30' })).toBe(20)
    expect(flatSpread({})).toBe(0)
  })
  it('the payload carries the three curves and their flats, the same on every route', () => {
    const d = defaultSpreads()
    expect(d).toEqual({ cp: SPREAD_DEFAULTS.cp, own: SPREAD_DEFAULTS.own, ftp: SPREAD_DEFAULTS.ftp })
    expect(d.cp).not.toBe(SPREAD_DEFAULTS.cp)            // a copy per tab
    const p = spreadCurvePayload(d.cp, d.own, d.ftp)
    expect(Object.keys(p).sort()).toEqual(['cp_cds_bp', 'cp_cds_curve', 'ftp_bp', 'ftp_curve', 'own_cds_bp', 'own_cds_curve'])
    expect(p.own_cds_curve.map(x => x.spread_bp)).toEqual([38, 41, 44, 48, 51, 55])
    expect(p.cp_cds_bp).toBe(91); expect(p.own_cds_bp).toBe(48); expect(p.ftp_bp).toBe(55)
  })
  it('initial margin: blank or junk is no amount (the engine estimates it), a dollar amount pins it', () => {
    for (const none of ['', '  ', 'x', '-5', '1e6', '1,2.5x', null, undefined]) expect(imUsdValue(none)).toBeNull()
    expect(imUsdValue('250000')).toBe(250000)
    expect(imUsdValue('250,000')).toBe(250000)
    expect(imUsdValue('250k')).toBe(250000)
    expect(imUsdValue('0.25m')).toBe(250000)
    expect(imUsdValue(' 2 M ')).toBe(2000000)
    expect(imUsdValue('0')).toBe(0)
    expect(numOrNull('1,250.5')).toBe(1250.5); expect(numOrNull('')).toBeNull()
  })
  it('an entry that is not an amount is said to be that, and a decimal comma is never read as ten times the figure', () => {
    // found by review: these were silently taken as blank (the estimate) or, for the last, as 15,000,000
    for (const bad of ['1e6', '1.000.000', '250 000', '$250k', '1,5m', '1,50', '12,3456', 'abc', '-5']) {
      expect(imUsdValue(bad), bad).toBeNull()
      expect(imUsdProblem(bad), bad).toMatch(/type an amount/)
    }
    for (const ok of ['', '   ', null, undefined, '250000', '250,000', '1,250,000.50', '250k', '0.25m', '.5m']) expect(imUsdProblem(ok), String(ok)).toBeNull()
    expect(imUsdValue('1,250,000.50')).toBe(1250000.5)
    expect(imUsdValue('.5m')).toBe(500000)
  })
  it('nothing the tabs say about margin claims a licensed methodology: the note says the estimate is not an industry margin model', () => {
    expect(RATES_MVA_NOTE).toBe(IM_NOTE)
    expect(FX_MVA_NOTE).toBe(IM_NOTE)
    expect(IM_NOTE).toMatch(/not an industry margin model/)
    expect(IM_NOTE).not.toMatch(/SIMM/)
    expect(CRYPTO_GROUPS.map(([k]) => k)).toEqual(['', '2a', '2b'])
  })
})

describe('buildVaRows', () => {
  it('has the nine cells in the strip\'s order', () => {
    expect(buildVaRows(null).map(r => r.key)).toEqual(VA_KEYS)
    expect(VA_KEYS).toEqual(['npv', 'cva', 'dva', 'fca', 'fba', 'kva', 'mva', 'colva', 'all_in'])
  })
  it('one bp on the rate is notional × the run\'s annuity × 1 bp, and nothing when the run carries no annuity', () => {
    expect(rateBp01(10_000_000, 4.53)).toBeCloseTo(4530, 9)
    expect(rateBp01('10000000', '4.53')).toBeCloseTo(4530, 9)
    for (const [n, a] of [[10_000_000, null], [10_000_000, 0], [0, 4.5], [NaN, 4.5], [10_000_000, undefined]]) expect(rateBp01(n, a)).toBeNull()
  })
  it('the all-in rate is par plus the adjustments as a running rate; a dash when either is unknown', () => {
    const run = { cva: -8357, dva: 1200, fca: -900, fba: 300, kva: -373, mva: -1630, colva: 55 }
    const bp01 = rateBp01(10_000_000, 4.53)
    // (−8357 + 1200 − 900 + 300 − 373 − 1630 + 55) / 4530 = −2.14238 bp, ColVA in it as in the ALL-IN in money
    const bp = (-8357 + 1200 - 900 + 300 - 373 - 1630 + 55) / 4530
    // a desk that pays fixed is paid for a cost by paying less; one that receives fixed, by receiving more
    expect(allInRate(3.48, run, bp01)).toBeCloseTo(3.48 + bp / 100, 9)
    expect(allInRate(3.48, run, bp01, 'PAY')).toBeLessThan(3.48)
    expect(allInRate(3.48, run, bp01, 'RECEIVE')).toBeCloseTo(3.48 - bp / 100, 9)
    expect(allInRate(3.48, run, bp01, 'receive')).toBeGreaterThan(3.48)
    // a net benefit moves each the other way
    expect(allInRate(3.48, { dva: 4530 }, bp01, 'PAY')).toBeCloseTo(3.49, 9)
    expect(allInRate(3.48, { dva: 4530 }, bp01, 'RECEIVE')).toBeCloseTo(3.47, 9)
    expect(allInRate(3.48, run, null)).toBeNaN()
    expect(allInRate(NaN, run, bp01)).toBeNaN()
    expect(allInRate(3.48, null, bp01)).toBeNaN()
    const rows = Object.fromEntries(buildVaRows({ npv: 0, ...run, all_in: -9705 }, { kind: 'rate', dv01: null, parRate: 3.48, allInRate: NaN }).map(r => [r.key, r]))
    expect(rows.cva.sub).toBeNull()
    expect(rows.all_in.sub.text).toBe('—')
    expect(rows.npv.sub.text).toBe('3.480%')
  })
  it('rates: bp on rate = VA over one bp on the rate, NPV shows the par rate, ALL-IN the all-in rate', () => {
    const rows = buildVaRows(xva, { kind: 'rate', dv01: 5000, parRate: 3.665, allInRate: 3.5389 })
    const by = Object.fromEntries(rows.map(r => [r.key, r]))
    expect(by.cva.sub).toMatchObject({ text: '-0.6bp', caption: 'bp on rate', weight: 600 })
    expect(by.dva.sub.text).toBe('+0.2bp')
    expect(by.npv.sub).toMatchObject({ text: '3.665%', caption: 'par rate' })
    expect(by.all_in.sub).toMatchObject({ text: '3.539%', caption: 'all-in rate', color: 'var(--text-hi)', weight: 500 })
    expect(by.cva.value).toBe(-3200.6)
  })
  it('rates before a run: no bp lines, the rate lines show a dash when the par rate is unknown', () => {
    const rows = buildVaRows(null, { kind: 'rate', dv01: 0, parRate: NaN, allInRate: NaN })
    const by = Object.fromEntries(rows.map(r => [r.key, r]))
    expect(by.cva.sub).toBeNull(); expect(by.cva.value).toBeNull()
    expect(by.npv.sub.text).toBe('—'); expect(by.all_in.sub.text).toBe('—')
  })
  it('FX: bp of notional = VA / (quote notional × 1bp) on every cell, ALL-IN as the all-in in bp', () => {
    const rows = buildVaRows(xva, { kind: 'notional', notional: 10_000_000 })
    const by = Object.fromEntries(rows.map(r => [r.key, r]))
    expect(by.cva.sub).toMatchObject({ text: '-3.2bp', caption: 'bp of notional' })
    expect(by.npv.sub).toMatchObject({ text: '+12.5bp', caption: 'bp of notional', color: 'var(--text-dim)' })
    expect(by.all_in.sub).toMatchObject({ text: '+6.2bp', caption: 'all-in bp of notional', color: 'var(--text-hi)', weight: 500 })
    expect(buildVaRows(xva, { kind: 'notional', notional: null }).every(r => r.sub === null)).toBe(true)
  })
})

describe('onChainCompareRows', () => {
  it('each VA on-chain against the current run, with the delta, the % and whether it is better', () => {
    const cmp = { ...xva, cva: -2000, dva: 900.2, all_in: 7399.6 }
    const rows = onChainCompareRows(xva, cmp)
    const by = Object.fromEntries(rows.map(r => [r.key, r]))
    expect(by.cva.delta).toBeCloseTo(1200.6); expect(by.cva.pct).toBeCloseTo(37.5, 0); expect(by.cva.better).toBe(true)
    expect(by.npv.pct).toBeNull()
    expect(by.all_in.better).toBe(true); expect(by.all_in.delta).toBeCloseTo(1200.6)
    expect(onChainCompareRows(xva, null)).toEqual([])
  })
})

describe('fxCsaBody', () => {
  it('is the shape the FX routes have always received', () => {
    expect(fxCsaBody('UNCOLLATERALISED', false)).toBeNull()
    expect(fxCsaBody('UNCOLLATERALISED', true)).toEqual({ preset: 'UNCOLLATERALISED', im_exchanged: true })
    expect(fxCsaBody('BILATERAL', true)).toEqual({ preset: 'BILATERAL', threshold_cp: 500000, mta: 100000, mpor_days: 10, im_exchanged: true })
    expect(fxCsaBody('ON_CHAIN', false)).toEqual({ preset: 'ON_CHAIN', im_exchanged: false })
  })
  it('a bilateral run is on the record\'s own terms where there are any, a zero threshold too', () => {
    expect(fxCsaBody('BILATERAL', true, { threshold: 0, mta: 500000, mpor: 14 })).toEqual({ preset: 'BILATERAL', threshold_cp: 0, mta: 500000, mpor_days: 14, im_exchanged: true })
    expect(fxCsaBody('BILATERAL', false, { threshold: 2e6, mta: 0, mpor: null })).toEqual({ preset: 'BILATERAL', threshold_cp: 2e6, mta: 0, mpor_days: 10, im_exchanged: false })
    expect(fxCsaBody('BILATERAL', false, null)).toEqual({ preset: 'BILATERAL', threshold_cp: 500000, mta: 100000, mpor_days: 10, im_exchanged: false })
    expect(fxCsaBody('ON_CHAIN', false, { threshold: 0, mta: 0, mpor: 14 })).toEqual({ preset: 'ON_CHAIN', im_exchanged: false })
  })
})

describe('quoteNotional', () => {
  it('the ticket\'s quote notional, else base × contract rate, else nothing', () => {
    expect(quoteNotional({ quote_notional: 10_850_000 })).toBe(10_850_000)
    expect(quoteNotional({ base_notional: 10_000_000, forward_rate: 1.085 })).toBeCloseTo(10_850_000)
    expect(quoteNotional({ base_notional: 2, strike: 65000 })).toBe(130000)
    expect(quoteNotional({ base_notional: 1 })).toBeNull()
    expect(quoteNotional(null)).toBeNull()
  })
})

describe('volBadge', () => {
  it('reads the surface, the desk override or the demo default from the last response', () => {
    expect(volBadge(null)).toBeNull()
    expect(volBadge({ vol_pct: 7.52, vol_source: 'EURUSD_VOL surface, ATM at 0.50y (pillar; 2026-11-02)',
      vol_mode: 'ATM term structure of the surface (step vols)', step_vols_pct: [7.4, 7.5, 7.6, 7.7, 7.8, 7.9] }))
      .toEqual({ kind: 'ok', text: '✔ EURUSD_VOL · 7.52 % · 6 step vols · term structure' })
    expect(volBadge({ vol_pct: 11.1, vol_source: "USDJPY_VOL surface at the option's expiry and strike",
      vol_mode: 'ATM term structure for the paths, the smile at each path\'s moneyness (sticky-delta)' }))
      .toEqual({ kind: 'ok', text: '✔ USDJPY_VOL · 11.10 % · term + smile' })
    expect(volBadge({ vol_pct: 7.5, vol_source: 'demo default (no surface for this pair)', vol_mode: 'flat' }, 'GBPNOK'))
      .toEqual({ kind: 'warn', text: 'DEMO DEFAULT 7.50 % · no surface' })
    expect(volBadge({ vol_pct: 9, vol_source: 'desk input', vol_mode: 'flat' }).kind).toBe('info')
  })
})

describe('collateral on the ticket', () => {
  it('a code becomes weight 1, a composition passes through, blanks mean cash', () => {
    expect(collateralBody(null)).toBeNull()
    expect(collateralBody({ posted: '', received: '' })).toBeNull()
    expect(collateralBody({ posted: 'USDC', received: null })).toEqual({ posted: { USDC: 1 }, received: {} })
    expect(collateralBody({ posted: { UST_BILL: 0.6, USDC: 0.4 }, received: { USD_CASH: 1 }, rail: 'on_chain', source: 'SCHEDULE' }))
      .toEqual({ posted: { UST_BILL: 0.6, USDC: 0.4 }, received: { USD_CASH: 1 }, rail: 'on_chain' })
    expect(collateralLabel(null)).toBe('CASH')
    expect(collateralLabel('USDC')).toBe('USDC')
    expect(collateralLabel({ UST_BILL: 0.6, USDC: 0.4 })).toBe('UST_BILL 60 · USDC 40')
  })
  it('the saving on chain: the all-in difference, in bp of notional upfront and running over the annuity', () => {
    const cur = { all_in: 6199, annuity: 4.5 }, oc = { all_in: 8199, annuity: 4.5 }
    const s = onChainSaving(cur, oc, 10_000_000)
    expect(s.money).toBe(2000)
    expect(s.bpUpfront).toBeCloseTo(2.0, 9)
    expect(s.bpRunning).toBeCloseTo(2.0 / 4.5, 9)
    expect(onChainSaving(cur, oc, null).bpUpfront).toBeNull()
    expect(onChainSaving(cur, null, 1)).toBeNull()
  })
})

describe('bp lines', () => {
  it('a figure that rounds to zero is unsigned, whichever side of zero it came from', () => {
    const rows = buildVaRows({ npv: 0, cva: -2, dva: 1, fca: 0, fba: 0, kva: -373, mva: -2986, colva: 0, all_in: -3360 }, { kind: 'rate', dv01: 4668, parRate: 3.48, allInRate: 3.47 })
    const sub = Object.fromEntries(rows.filter(r => r.sub).map(r => [r.key, r.sub.text]))
    expect(sub.cva).toBe('0.0bp')            // −2 / 4668 rounds to −0.0: no sign, never "+-0.0bp"
    expect(sub.dva).toBe('0.0bp')
    expect(sub.kva).toBe('-0.1bp')
    expect(sub.mva).toBe('-0.6bp')
    for (const t of Object.values(sub)) expect(t).not.toMatch(/\+-|\+−|--/)
  })
})

describe('the simple view', () => {
  it('is the default for a launch workspace (the store\'s launch flag) and for no other, whatever the preset is called', () => {
    expect(defaultXvaView(true)).toBe('simple')
    for (const v of [false, null, undefined, '', 'LAUNCH', 'CUSTOM', 1]) expect(defaultXvaView(v)).toBe('advanced')
  })
  it('reads the user\'s own choice from storage, and nothing it does not know or cannot read', () => {
    const stub = (get) => vi.stubGlobal('localStorage', { getItem: get })
    try {
      stub(k => (k === XVA_VIEW_KEY ? 'simple' : null)); expect(storedXvaView()).toBe('simple')
      stub(() => 'advanced'); expect(storedXvaView()).toBe('advanced')
      stub(() => 'expert'); expect(storedXvaView()).toBeNull()
      stub(() => null); expect(storedXvaView()).toBeNull()
      stub(() => { throw new Error('blocked') }); expect(storedXvaView()).toBeNull()
    } finally { vi.unstubAllGlobals() }
    expect(XVA_VIEW_KEY).toBe('rijeka.xva.view')
  })
  it('knows the desk default spreads from an edited grid, a blank cell being 0', () => {
    expect(spreadsAreDefault(defaultSpreads())).toBe(true)
    const s = defaultSpreads(); s.own['3Y'] = '44.0'
    expect(spreadsAreDefault(s)).toBe(true)
    s.cp['5Y'] = '120'; expect(spreadsAreDefault(s)).toBe(false)
    const blank = defaultSpreads(); blank.ftp['10Y'] = ''
    expect(spreadsAreDefault(blank)).toBe(false)
    expect(spreadsAreDefault(null)).toBe(false)
  })
  it('the funding basis is the funding spread less the desk\'s own credit spread at five years, never below zero', () => {
    expect(fundingBasis(defaultSpreads())).toEqual({ ftp: 55, own: 48, basis: 7 })
    expect(fundingBasis({ ftp: { '5Y': '40' }, own: { '5Y': '48' } })).toEqual({ ftp: 40, own: 48, basis: 0 })
    expect(fundingBasis(null)).toEqual({ ftp: 0, own: 0, basis: 0 })
  })
  it('knows the hidden assumptions as the tab opened from a changed one', () => {
    // the values both tabs open with (their state is initialised from this), pinned: a change here changes what a run sends
    expect(HIDDEN_INPUT_DEFAULTS).toEqual({ wwr: 1.0, lgd: '40', hurdle: '12', imUsd: '', capModel: 'sa_ccr' })
    expect(Object.isFrozen(HIDDEN_INPUT_DEFAULTS)).toBe(true)
    expect(assumptionsAreDefault(HIDDEN_INPUT_DEFAULTS)).toBe(true)
    expect(assumptionsAreDefault({ ...HIDDEN_INPUT_DEFAULTS, lgd: '40.0' })).toBe(true)
    for (const changed of [{ wwr: 1.5 }, { lgd: '60' }, { hurdle: '' }, { imUsd: '250k' }, { capModel: 'cem' }, { cryptoGroup: '2b' }]) {
      expect(assumptionsAreDefault({ ...HIDDEN_INPUT_DEFAULTS, ...changed })).toBe(false)
    }
  })
  it('names where the model comes from', () => {
    expect(ratesModelWords({ aOverride: '', sigOverride: '', hasCalibration: true })).toBe('the stored model calibration')
    expect(ratesModelWords({ aOverride: '0.03', sigOverride: '85', hasCalibration: true })).toBe('your own model parameters')
    expect(fxModelWords({ volPct: '', volMode: 'SURFACE' })).toBe("the pair's vol surface")
    expect(fxModelWords({ volPct: '', volMode: 'FLAT' })).toBe("one flat vol from the pair's surface")
    expect(fxModelWords({ volPct: '12.5', volMode: 'SURFACE' })).toBe('your own vol of 12.5%')
  })
  it('says what a digital asset\'s vol regimes are, in the run\'s own figures, and nothing when there are none', () => {
    const r = { lowest_vol_pct: 22.03, highest_vol_pct: 103.81, fast: { stressed_spell_days: 2.05 }, slow: { high_spell_days: 54, low_spell_days: 71 }, as_of: '2026-11-11', days: 1826 }
    expect(regimesWords(r)).toBe('the vol runs from 22.03 % to 103.81 % day by day · a stress lasts about 2.1 days · the level under it holds about 54 days high, 71 low · fitted to 1,826 daily closes to 2026-11-11')
    // every figure is its own part, for the panel to set in mono; the words between them are plain strings
    const parts = regimesParts(r)
    expect(parts.filter(x => typeof x !== 'string').map(x => x.fig)).toEqual(['22.03 %', '103.81 %', '2.1', '54', '71', '1,826', '2026-11-11'])
    expect(parts.filter(x => typeof x === 'string').join('')).not.toMatch(/\d/)
    expect(regimesParts({ ...r, lowest_vol_pct: 22, highest_vol_pct: 1000 }).filter(x => x.fig).slice(0, 2).map(x => x.fig)).toEqual(['22.00 %', '1,000.00 %'])
    for (const none of [null, undefined, { lowest_vol_pct: 1 }]) { expect(regimesParts(none)).toBe(null); expect(regimesWords(none)).toBe(null) }
  })
  it('rates with no stored calibration: says there is none, unless both parameters are typed', () => {
    expect(ratesModelWords({ aOverride: '', sigOverride: '', hasCalibration: false })).toBeNull()
    expect(ratesModelWords({ aOverride: '0.03', sigOverride: '', hasCalibration: false })).toBeNull()
    expect(ratesModelWords({ aOverride: '0.03', sigOverride: '85', hasCalibration: false })).toBe('your own model parameters')
    const line = runAssumesLine({ paths: 2000, model: null, spreads: defaultSpreads(), assumptions: HIDDEN_INPUT_DEFAULTS })
    expect(line).toBe(NO_CALIBRATION_LINE)
    expect(line).toBe('No stored model calibration: calibrate under Configurations, or show the model inputs and type both parameters')
    expect(line).not.toMatch(/the stored model calibration|SIMULATE|—/)
  })
  it('rates with only one of a and σ typed: the stored calibration is what runs, as the server discards a lone value', () => {
    const one = 'the stored model calibration, since only one model parameter is typed'
    expect(ratesModelWords({ aOverride: '0.03', sigOverride: '', hasCalibration: true })).toBe(one)
    expect(ratesModelWords({ aOverride: '', sigOverride: '85', hasCalibration: true })).toBe(one)
    // a box holding something that is not a number is sent as nothing
    expect(ratesModelWords({ aOverride: '0.03', sigOverride: 'abc', hasCalibration: true })).toBe(one)
    expect(ratesModelWords({ aOverride: '—', sigOverride: '', hasCalibration: true })).toBe('the stored model calibration')
  })
  it('FX pair with no saved surface: the desk default vol, from the last run\'s params as the badge reads them', () => {
    const none = { vol_pct: 10, vol_source: 'demo default (no surface for this pair)', vol_mode: 'flat' }
    expect(volBadge(none, 'USDTRY').kind).toBe('warn')
    expect(fxModelWords({ volPct: '', volMode: 'SURFACE', params: none })).toBe('the desk default vol (no surface saved for this pair)')
    expect(fxModelWords({ volPct: '', volMode: 'FLAT', params: none })).toBe('the desk default vol (no surface saved for this pair)')
    // a typed vol wins; a pair with a surface, or no run yet, reads as before
    expect(fxModelWords({ volPct: '14', volMode: 'SURFACE', params: none })).toBe('your own vol of 14%')
    expect(fxModelWords({ volPct: '', volMode: 'SURFACE', params: { vol_pct: 7.4, vol_source: 'EURUSD_VOL surface', vol_mode: 'term structure' } })).toBe("the pair's vol surface")
    expect(fxModelWords({ volPct: '', volMode: 'SURFACE', params: null })).toBe("the pair's vol surface")
    expect(runAssumesLine({ paths: 2000, model: fxModelWords({ volPct: '', volMode: 'SURFACE', params: none }), spreads: defaultSpreads(), assumptions: HIDDEN_INPUT_DEFAULTS }))
      .toBe('2,000 paths on the desk default vol (no surface saved for this pair) and default credit and funding spreads')
  })
  it('says what a run assumes from the current values', () => {
    const base = { paths: 2000, model: 'the stored model calibration', spreads: defaultSpreads(), assumptions: HIDDEN_INPUT_DEFAULTS }
    expect(runAssumesLine(base)).toBe('2,000 paths on the stored model calibration and default credit and funding spreads')
    const own = defaultSpreads(); own.cp['5Y'] = '150'
    expect(runAssumesLine({ ...base, paths: 500, spreads: own })).toBe('500 paths on the stored model calibration and your own credit and funding spreads')
    expect(runAssumesLine({ ...base, paths: 5000, model: "the pair's vol surface", assumptions: { ...HIDDEN_INPUT_DEFAULTS, wwr: 1.3 } }))
      .toBe("5,000 paths on the pair's vol surface, default credit and funding spreads and your own assumptions")
    expect(runAssumesLine(base)).not.toMatch(/SIMULATE|—/)
  })
})

describe('the size the results table sets its money at', () => {
  it('steps down so the longest figure fits its column, and never below 11px', async () => {
    const { moneySize } = await import('./xva-shared')
    expect(moneySize(['+$260', '-$78', '$0'])).toBe(13.5)
    expect(moneySize(['-$123,456'])).toBe(13.5)
    expect(moneySize(['-$1,234,567'])).toBe(11.5)          // eleven characters: about 76px at 11.5px
    expect(moneySize(['+$260', '+€12,345,678'])).toBe(11)  // one long figure sizes every figure in the table
    expect(moneySize([])).toBe(13.5)
    expect(moneySize([null, undefined])).toBe(13.5)
  })
})

// Wrong-way risk: the lines under the results say what a link did, and only when a link was run.
describe('wrong-way risk on the XVA tab', () => {
  it('has a line only for a run with the counterparty linked', () => {
    expect(wrongWayLine(null)).toBe(null)
    expect(wrongWayLine({ xva: { cva: -100 }, wwr: null })).toBe(null)
    expect(wrongWayLine({ xva: { cva: -100, dva: 50 }, wwr: { cp_hazard_if_halves: 1, own_hazard_if_halves: 1, cva_independent: -100, dva_independent: 50 } })).toBe(null)
    expect(wrongWayLine({ xva: { cva: -250 }, wwr: { cp_hazard_if_halves: 3, cva_independent: -100 } })).toEqual({ cp: { cva: -250, independent: -100, k: 3, wrong: true, change: -150 }, own: null })
    expect(wrongWayLine({ xva: { cva: -40 }, wwr: { cp_hazard_if_halves: 3, cva_independent: -100 } }).cp.wrong).toBe(false)
    // found by review: our own link moved DVA and the tab said nothing
    expect(wrongWayLine({ xva: { cva: -100, dva: 80 }, wwr: { cp_hazard_if_halves: 1, own_hazard_if_halves: 2, cva_independent: -100, dva_independent: 50 } }))
      .toEqual({ cp: null, own: { dva: 80, independent: 50, k: 2, change: 30 } })
  })
  it('a link is one of the assumptions the simple view names as the desk\'s own', () => {
    const D = HIDDEN_INPUT_DEFAULTS
    expect(assumptionsAreDefault({ ...D })).toBe(true)
    expect(assumptionsAreDefault({ ...D, cpLink: '1', ownLink: '1' })).toBe(true)
    expect(assumptionsAreDefault({ ...D, cpLink: '3' })).toBe(false)
    expect(assumptionsAreDefault({ ...D, ownLink: '0.5' })).toBe(false)
    expect(CREDIT_LINKS[0][0]).toBe('1')
    expect(CREDIT_LINKS.every(([k]) => Number(k) >= 0.1 && Number(k) <= 20)).toBe(true)
  })
})

describe('what the steps of a run are called', () => {
  it('reads the word from the step length of the run itself: weekly to a year, monthly beyond', () => {
    expect(stepWord(0.25 / 13)).toBe('weekly')
    expect(stepWord(1 / 52)).toBe('weekly')
    expect(stepWord(183 / 365 / 27)).toBe('weekly')
    expect(stepWord(1 / 12)).toBe('monthly')
    expect(stepWord(2 / 24)).toBe('monthly')
    expect(stepWord(1 / 365)).toBe('daily')
    expect([stepUnit(1 / 52), stepUnit(1 / 12), stepUnit(1 / 365)]).toEqual(['w', 'm', 'd'])
    for (const none of [undefined, null, 0, NaN, -1]) { expect(stepWord(none)).toBe(''); expect(stepUnit(none)).toBe('') }
    // the steps of real tickets: one month is five steps of six days, 29 days five of 5.8, 372 days 53 of seven
    for (const [days, steps] of [[30.4, 5], [29, 5], [91, 13], [183, 27], [365, 52], [372, 53], [14, 2], [22, 4]]) expect(stepWord(days / steps / 365)).toBe('weekly')
    for (const [days, steps] of [[395, 13], [730, 24], [3650, 120]]) expect(stepWord(days / steps / 365)).toBe('monthly')
    // a ten-day ticket has two five-day steps and a five-day one two of two and a half: said as they are, with no unit on the strip
    expect(stepWord(10 / 2 / 365)).toBe('5-day')
    expect(stepWord(5 / 2 / 365)).toBe('3-day')
    expect(stepUnit(10 / 2 / 365)).toBe('')
  })
  it('shows every step vol up to thirteen, and every fourth and the last beyond', () => {
    const vols = (n) => Array.from({ length: n }, (_, i) => 50 + i)
    expect(stepsShown(vols(6)).map(([n]) => n)).toEqual([1, 2, 3, 4, 5, 6])
    expect(stepsShown(vols(13))).toHaveLength(13)
    expect(stepsShown(vols(26)).map(([n]) => n)).toEqual([4, 8, 12, 16, 20, 24, 26])
    expect(stepsShown(vols(52)).map(([n]) => n)).toEqual([4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52])
    expect(stepsShown(vols(26))[0]).toEqual([4, 53])
    expect(stepsShown(null)).toEqual([])
  })
})

describe('the funding adjustments under their names (0.41.0)', () => {
  it('FVA is FCA and FBA together, whichever name the API used for the cost', () => {
    expect(withFunding({ fca: -1100, fba: 300, fva: -800 })).toMatchObject({ fca: -1100, fba: 300, fva: -800 })
    expect(withFunding({ fva: -1100, fba: 300 })).toMatchObject({ fca: -1100, fba: 300, fva: -800 })      // before the rename: `fva` was the cost
    expect(withFunding({ cva: -5 })).toMatchObject({ fca: null, fva: null })
    expect(withFunding(null)).toBeNull()
  })
  it('the tiles are the components: FCA and FBA each, and no FVA tile to be added twice into ALL-IN', () => {
    const rows = buildVaRows({ npv: 0, cva: -2, dva: 1, fva: -9, fba: 3, kva: 0, mva: 0, colva: 0, all_in: -7 }, { kind: 'notional', notional: 1e6 })
    expect(rows.map(r => r.label)).toEqual(['NPV', 'CVA', 'DVA', 'FCA', 'FBA', 'KVA', 'MVA', 'ColVA', 'ALL-IN'])
    expect(rows.find(r => r.key === 'fca').value).toBe(-9)
  })
})

describe('the XVA tab starts on the counterparty\'s own margin terms', () => {
  it('variation and initial margin on the record: bilateral with IM, and the line says whose terms', () => {
    const t = recordTerms({ type: 'VM_IM', collateralised: true, im_exchanged: true, threshold: 0, mta: 500000, mpor_days: 10 }, 'RIJEKA DEMO BANK AG')
    expect(t).toMatchObject({ preset: 'BILATERAL', im: true, threshold: 0, mta: 500000, mpor: 10 })
    expect(t.words).toBe("Starts on RIJEKA DEMO BANK AG's own terms, from its record: variation margin and initial margin (threshold 0, minimum transfer 500,000, margin period 10 business days). Press another to see the trade under it.")
  })
  it('variation margin alone, and no CSA', () => {
    expect(recordTerms({ collateralised: true, im_exchanged: false }, 'X')).toMatchObject({ preset: 'BILATERAL', im: false })
    expect(recordTerms({ collateralised: false }, 'X')).toMatchObject({ preset: 'UNCOLLATERALISED', im: false, words: "Starts on X's own terms: no CSA on its record." })
  })
  it('an answer that carries no terms sets nothing', () => {
    expect(recordTerms(null, 'X')).toBe(null)
    expect(recordTerms(undefined)).toBe(null)
  })
})

describe('what a rates run valued (basisLine)', () => {
  it('names the trade\'s own schedule, an option and its swap, and says nothing for an answer without it', async () => {
    const { basisLine } = await import('./xva-shared.js')
    expect(basisLine(null)).toBe('')
    expect(basisLine({ kind: 'GENERIC_SWAP', note: 'x' })).toBe('')            // the generic run has its own amber line
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAP', last_date: '2031-12-17', options: [] })).toBe("the trade's own schedule")
    // the vol the option was valued at is the paths' own; the market's quote beside it
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAPTION', options: [{ kind: 'PAYER SWAPTION', expiry: '2027-11-02', vol_bp: 94.94, vol_used_bp: 78.31, vol_source: 'USD_SWVOL_ATM nearest point' }] }))
      .toBe("the option to 2027-11-02, then its swap · σ 78.3bp, the paths' own (market 94.9bp)")
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAPTION', options: [{ expiry: '2027-11-02', vol_bp: 94.94 }] })).toBe('the option to 2027-11-02, then its swap · market σ 94.9bp')
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAP', options: [{ kind: 'CAP' }] })).toBe("the trade's own schedule, its caps on the paths")
    // what the run did that the figures do not say (0.60.1)
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAPTION', run_as: 'EUROPEAN', options: [{ expiry: '2027-11-19', vol_bp: 94.9, vol_used_bp: 71.46 }] }))
      .toBe("the option to 2027-11-19, then its swap · σ 71.5bp, the paths' own (market 94.9bp) · a Bermudan booked with no list of dates: exercised at the expiry only")
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAPTION', run_as: null, options: [{ expiry: '2027-11-19', vol_bp: 94.9, vol_used_bp: 71.5, exercise_dates: ['2027-11-19', '2028-11-17', '2029-11-19'] }] }))
      .toBe("the option, exercised on the paths at 3 dates, 2027-11-19 to 2029-11-19, then what is left of its swap · σ 71.5bp, the paths' own (market 94.9bp)")
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAP', one_curve: true, options: [] })).toBe("the trade's own schedule · both legs off one curve: no exposure on the paths, capital only")
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAP', one_curve: false, run_as: null, options: [] })).toBe("the trade's own schedule")
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAP', one_curve: 'yes', options: [] })).toBe("the trade's own schedule")      // only the answer's own true
    // a cap, a floor and a collar on the paths (0.60.0): the model's vol through the ticket's formula, and the ticket's own
    expect(basisLine({ kind: 'TRADE', instrument: 'IR_CAP', valued_as: 'SWAP', options: [{ kind: 'CAP', side: 'LONG', strike: 0.045, vol_bp: 81.48, vol_used_bp: 71.03 }] }))
      .toBe("each period valued on the paths at the model's own variance · cap σ 71.0bp, the paths' own (the ticket prices at 81.5bp)")
    expect(basisLine({ kind: 'TRADE', instrument: 'IR_COLLAR', valued_as: 'SWAP', options: [{ kind: 'CAP', vol_bp: 81.48, vol_used_bp: 71.03 }, { kind: 'FLOOR', vol_bp: 81.28, vol_used_bp: 71.04 }] }))
      .toBe("each period valued on the paths at the model's own variance · cap σ 71.0bp, the paths' own (the ticket prices at 81.5bp) · floor σ 71.0bp, the paths' own (the ticket prices at 81.3bp)")
    expect(basisLine({ kind: 'TRADE', instrument: 'IR_SWAP', valued_as: 'SWAP', options: [{ kind: 'CAP', vol_bp: 85, vol_used_bp: 70 }] }))
      .toBe("the trade's own schedule, its caps on the paths · cap σ 70.0bp, the paths' own (the ticket prices at 85.0bp)")
    expect(basisLine({ kind: 'TRADE', instrument: 'IR_CAP', valued_as: 'SWAP', options: [{ kind: 'CAP', vol_bp: 85 }] })).toBe("each period valued on the paths at the model's own variance · cap market σ 85.0bp")
    expect(basisLine({ kind: 'TRADE', valued_as: 'SWAP', options: [{ kind: 'IR_<b>' }] })).toBe("the trade's own schedule")     // a kind it does not know is not echoed
  })

  it('says a run was a generic swap, also when the answer does not say what it valued', async () => {
    const { genericNote, GENERIC_SWAP_NOTE } = await import('./xva-shared.js')
    expect(genericNote(null)).toBe('')
    expect(genericNote({ basis: { kind: 'TRADE' } })).toBe('')
    expect(genericNote({ basis: { kind: 'GENERIC_SWAP', note: 'the server\'s sentence' } })).toBe("the server's sentence")
    expect(genericNote({ xva: {} })).toBe(GENERIC_SWAP_NOTE)            // an API from before 0.52.0: no `basis` at all
  })
})
