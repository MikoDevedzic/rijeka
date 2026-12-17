// trade-window/product-terms.jsx
// ─────────────────────────────────────────────────────────────────────────────
// Product-specific TERMS bodies. Each component renders the unique field set
// for its product (coupon + leg details for swaps, strike + vol for options,
// cap rate + index for caps, etc).
//
// Contract: each Component receives { state, update } and renders input rows.
// State shape is product-specific — the parent TradeWindow holds it in
// productState and passes it to the Component via props.
//
// These stubs are intentionally minimal. They show the pattern. Migration
// fills them in by lifting the existing per-product JSX out of the legacy
// TradeBookingWindow.jsx, one product at a time.
//
// Sprint 13 Patch 4 changes:
//   - SwapTermsBody now mounts <LegEmbeddedOptions> per FLOAT leg for ANY
//     IR_SWAP structure (PRODUCT_TAXONOMY §1.11). Structure-coupled cap/floor
//     panel is removed.
//   - capRate / floorRate / capFloorDirection state keys retained only for
//     BACKWARD compat on CapTermsBody / FloorTermsBody / CollarTermsBody —
//     those standalone-product bodies are unchanged.
//   - New state key: `floatLegEmbeddedOptions` — array of entries, owned by
//     the SwapTermsBody's state and read by rates.js::buildPayload.
//
// Sprint 13 Patch 5 changes:
//   - Removed the structure-sync effect. Per PRODUCT_TAXONOMY §1.11,
//     trade-level structure is topology only; embedded optionality does
//     not drive it. Adding a cap/floor no longer switches structure.
// ─────────────────────────────────────────────────────────────────────────────

import React, { Fragment, useEffect, useRef } from 'react'
import LegEmbeddedOptions from './LegEmbeddedOptions'
import { useFieldLabel } from '../../lib/a11y'
import { getSessionMaybe } from '../../lib/session'
import { ROLL_CHOICES, STUB_CHOICES, ACCRUAL_BDCS, scheduleTerms, SWAPTION_DEFAULTS, CAPFLOOR_DEFAULTS, EXPIRY_TENORS, EXPIRY_DATE, TENOR_Y, TENOR_CUSTOM, tenorYears, calendarParts, calendarChoices, CCY_CURVE, addDays, swaptionExpiry, swaptionUnderlying, swaptionExerciseDates, swaptionVol, volSourceWords, capStrike, capVol } from './product-defaults'
import DefaultedInput from './DefaultedInput'
import { INDEX_CURVE } from './booking'

const API = import.meta.env?.VITE_API_URL || 'http://localhost:8000'

// Constants mirror legacy TradeBookingWindow.jsx. Intentionally duplicated
// from rates.js during Sprint 10 migration; future cleanup patch will
// consolidate these into a shared constants file.
// (CCY_CURVE is the shared one of product-defaults.js since 0.57.0.)

const CCY_INDICES = {
  USD: ['SOFR','TERM SOFR 1M','TERM SOFR 3M','TERM SOFR 6M','EFFR'],
  EUR: ['\u20acSTR','EURIBOR 1M','EURIBOR 3M','EURIBOR 6M'],
  GBP: ['SONIA','TERM SONIA 3M','TERM SONIA 6M'],
  JPY: ['TONAR','TIBOR 3M','TIBOR 6M'],
  CHF: ['SARON','TERM SARON 3M'],
  AUD: ['AONIA','BBSW 3M','BBSW 6M'],
  CAD: ['CORRA'],
}

const CCY_CAL = {
  USD: 'NEW_YORK', EUR: 'TARGET', GBP: 'LONDON', JPY: 'TOKYO',
  CHF: 'ZURICH', AUD: 'SYDNEY', CAD: 'TORONTO',
}

const CCY_FLOAT_DC = {
  USD: 'ACT/360', EUR: 'ACT/360', GBP: 'ACT/365F', JPY: 'ACT/365F',
  CHF: 'ACT/360', AUD: 'ACT/365F', CAD: 'ACT/365F',
}

const INDEX_DEFAULTS = {
  'SOFR':          ['DAILY',      'ANNUAL',      'ACT/360'],
  'TERM SOFR 1M':  ['MONTHLY',    'QUARTERLY',   'ACT/360'],
  'TERM SOFR 3M':  ['QUARTERLY',  'QUARTERLY',   'ACT/360'],
  'TERM SOFR 6M':  ['SEMI_ANNUAL','SEMI_ANNUAL', 'ACT/360'],
  'EFFR':          ['DAILY',      'ANNUAL',      'ACT/360'],
  '\u20acSTR':     ['DAILY',      'ANNUAL',      'ACT/360'],
  'EURIBOR 1M':    ['MONTHLY',    'QUARTERLY',   'ACT/360'],
  'EURIBOR 3M':    ['QUARTERLY',  'SEMI_ANNUAL', 'ACT/360'],
  'EURIBOR 6M':    ['SEMI_ANNUAL','ANNUAL',      'ACT/360'],
  'SONIA':         ['DAILY',      'ANNUAL',      'ACT/365F'],
  'TERM SONIA 3M': ['QUARTERLY',  'SEMI_ANNUAL', 'ACT/365F'],
  'TERM SONIA 6M': ['SEMI_ANNUAL','ANNUAL',      'ACT/365F'],
  'TONAR':         ['DAILY',      'ANNUAL',      'ACT/365F'],
  'TIBOR 3M':      ['QUARTERLY',  'SEMI_ANNUAL', 'ACT/365F'],
  'TIBOR 6M':      ['SEMI_ANNUAL','ANNUAL',      'ACT/365F'],
  'SARON':         ['DAILY',      'ANNUAL',      'ACT/360'],
  'TERM SARON 3M': ['QUARTERLY',  'QUARTERLY',   'ACT/360'],
  'AONIA':         ['DAILY',      'ANNUAL',      'ACT/365F'],
  'BBSW 3M':       ['QUARTERLY',  'QUARTERLY',   'ACT/365F'],
  'BBSW 6M':       ['SEMI_ANNUAL','SEMI_ANNUAL', 'ACT/365F'],
  'CORRA':         ['DAILY',      'ANNUAL',      'ACT/365F'],
}

const INDEX_PAY_LAG = {
  'SOFR':2,'EFFR':2,'\u20acSTR':2,'SONIA':0,'TONAR':2,'SARON':2,'AONIA':0,'CORRA':2,
  'TERM SOFR 1M':0,'TERM SOFR 3M':0,'TERM SOFR 6M':0,
  'EURIBOR 1M':0,'EURIBOR 3M':0,'EURIBOR 6M':0,
  'TERM SONIA 3M':0,'TERM SONIA 6M':0,'TIBOR 3M':0,'TIBOR 6M':0,
  'TERM SARON 3M':0,'BBSW 3M':0,'BBSW 6M':0,
}

const PAY_FREQS      = ['MONTHLY','QUARTERLY','SEMI_ANNUAL','ANNUAL','ZERO_COUPON']
const RESET_FREQS    = ['DAILY','WEEKLY','MONTHLY','QUARTERLY','SEMI_ANNUAL','ANNUAL']
const DAY_COUNTS     = ['ACT/360','ACT/365F','30/360','ACT/ACT ISDA']
const BDCS           = ['MOD_FOLLOWING','FOLLOWING','PRECEDING','UNADJUSTED']

async function getSession() {
  const session = await getSessionMaybe()
  return session
}

// ── Shared helpers ─────────────────────────────────────────────────────────

// A floating leg's eight fields: a leverage is a few digits, a business-day convention is the longest word in the
// row ("MOD_FOLLOWING" was cut in an eighth of the row), so the leverage gives it its spare width. The columns
// still add to eight, so the row ends where the others end.
const FLOAT_LEG_COLS = '1fr 1fr 0.7fr 1fr 1fr 1fr 1.3fr 1fr'

// A leg's calendar: a financial centre, or centres joined (a pay date must be a business day in each). The same
// field as before; under its centres it offers the value it holds with one more centre added.
function CalendarField({ value, onChange, testId }) {
  const choices = calendarChoices(value)
  const add = choices.filter(c => c.group === 'ADD')
  return (
    <Field label="CALENDAR">
      <select style={{ width: '100%' }} value={calendarParts(value).join('+')} data-testid={testId}
              title={calendarParts(value).length > 1 ? `${calendarParts(value).join(' + ')}: a business day in every one` : calendarParts(value)[0]}
              onChange={e => onChange(e.target.value)}>
        {choices.filter(c => !c.group).map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
        {add.length > 0 && <optgroup label="ADD A CENTRE">{add.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}</optgroup>}
      </select>
    </Field>
  )
}

function Row({ cols = 6, template, children }) {
  return (
    <div className="tbw-grid" style={{
      display: 'grid',
      gridTemplateColumns: template || `repeat(${cols}, 1fr)`,
      gap: 10,
      marginBottom: 12,
    }}>{children}</div>
  )
}

function Field({ label, children }) {
  const [ref, id] = useFieldLabel()                      // the caption names the controls under it (lib/a11y.jsx)
  return <div ref={ref}><div className="tbw-lbl" id={id}>{label}</div>{children}</div>
}

function LegHeader({ label, dirLabel, dirColor }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 8, margin: '4px 0 8px',
    }}>
      <span className="tbw-lbl">{label}</span>
      <span className="tbw-helper-badge"
            style={{ borderColor: dirColor, color: dirColor }}>
        {dirLabel}
      </span>
    </div>
  )
}

// BUY / SELL of an option: BUY, we hold the right (and pay the premium);
// SELL, we wrote it. Same chips as the PAY / RECEIVE direction, SELL in red.
function SideField({ state, update }) {
  const side = state.optionSide || 'BUY'
  return (
    <Field label="SIDE">
      <div className="tbw-chip-row" style={{ gap: 4 }}>
        <button type="button" className={`tbw-chip tbw-chip-dir-rec ${side === 'BUY' ? 'is-on' : ''}`}
                title="BUY: we hold the right and pay the premium"
                onClick={() => update({ optionSide: 'BUY' })}>BUY</button>
        <button type="button" className={`tbw-chip tbw-chip-dir-pay ${side === 'SELL' ? 'is-on' : ''}`}
                title="SELL: we wrote the option and receive the premium"
                onClick={() => update({ optionSide: 'SELL' })}>SELL</button>
      </div>
    </Field>
  )
}

// The schedule dates for the tenor from the trade date (the backend applies
// the currency's spot lag and calendar). Every rates product needs them for
// pricing and booking; a booked trade (state.readOnly) keeps its own. So do dates the desk typed
// (state.datesTyped): the tenor field then follows them, and they stand until a tenor is chosen again. Without that,
// a forward-starting swap typed as dates that happen to be a tenor's was moved back to the spot date.
function useScheduleDates(state, update) {
  const { tradeDate, tenor, ccy, readOnly, datesTyped } = state
  useEffect(() => {
    if (readOnly || datesTyped || !tradeDate || !tenor || tenor === TENOR_CUSTOM || !ccy) return
    let cancelled = false
    ;(async () => {
      try {
        const session = await getSession()
        if (!session || cancelled) return
        const res = await fetch(API + '/api/schedules/preview', {
          method: 'POST',
          headers: {
            'Authorization': 'Bearer ' + session.access_token,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({ trade_date: tradeDate, tenor, currency: ccy }),
        })
        if (!res.ok || cancelled) return
        const data = await res.json()
        if (cancelled) return
        update({ effDate: data.effective_date, matDate: data.maturity_date })
      } catch { /* silent */ }
    })()
    return () => { cancelled = true }
  }, [tenor, ccy, tradeDate, readOnly, datesTyped])
}

// ── IR_SWAP body ───────────────────────────────────────────────────────────

// `underlying`: the body is the swap a swaption delivers (SwaptionTermsBody). The option's price reads that swap's
// dates and nothing else of it: the fixed leg is taken as paid annually on ACT/360 against the index flat
// (pricing/swaption.py). So its conventions are shown as they are priced and booked, and are not open; the coupon is
// the option's strike and has no field here; a cap or a floor on the leg, which no swaption pricer reads, is not offered.
export function SwapTermsBody({ state, update, underlying = false }) {
  const {
    ccy = 'USD', effDate, matDate, valDate,
    direction = 'PAY', structure = 'VANILLA',
  } = state
  const isBasis = structure === 'BASIS'

  // ── Convention defaults (read from state, fall back to legacy defaults) ──
  const fixedPayFreq   = state.fixedPayFreq   ?? 'ANNUAL'
  const fixedDc        = state.fixedDc        ?? 'ACT/360'
  const fixedBdc       = state.fixedBdc       ?? 'MOD_FOLLOWING'
  const fixedCal       = state.fixedCal       ?? (CCY_CAL[ccy] || 'NEW_YORK')
  const index          = state.index          ?? (CCY_INDICES[ccy]?.[0] || 'SOFR')
  const floatResetFreq = state.floatResetFreq ?? 'DAILY'
  const floatPayFreq   = state.floatPayFreq   ?? 'ANNUAL'
  const floatDc        = state.floatDc        ?? (CCY_FLOAT_DC[ccy] || 'ACT/360')
  const floatBdc       = state.floatBdc       ?? 'MOD_FOLLOWING'
  const floatCal       = state.floatCal       ?? (CCY_CAL[ccy] || 'NEW_YORK')
  const spread         = state.spread         ?? '0'
  const leverage       = state.leverage       ?? '1.0'
  const coupon         = state.coupon         ?? ''
  const index2          = state.index2          ?? 'EFFR'
  const floatResetFreq2 = state.floatResetFreq2 ?? 'DAILY'
  const floatPayFreq2   = state.floatPayFreq2   ?? 'ANNUAL'
  const floatDc2        = state.floatDc2        ?? 'ACT/360'

  // ── Effect: CCY change cascade (skip first render) ───────────────────────
  // A booked trade (state.readOnly) keeps its conventions: the cascade would
  // reset the index and day counts when the trade's currency is loaded.
  const firstCcyRender = useRef(true)
  useEffect(() => {
    if (firstCcyRender.current) { firstCcyRender.current = false; return }
    if (state.readOnly) return
    const newIdx = (CCY_INDICES[ccy] || ['SOFR'])[0]
    const def = INDEX_DEFAULTS[newIdx] || ['DAILY','ANNUAL','ACT/360']
    update({
      index: newIdx,
      floatResetFreq: def[0], floatPayFreq: def[1], floatDc: def[2],
      fixedCal: CCY_CAL[ccy] || 'NEW_YORK',
      floatCal: CCY_CAL[ccy] || 'NEW_YORK',
      fixedDc:  'ACT/360',
      rateUserEdited: false,
    })
  }, [ccy, state.readOnly])

  // ── Effect: schedule-dates auto-fetch ────────────────────────────────────
  useScheduleDates(state, update)

  // ── Effect: par-rate auto-fetch ──────────────────────────────────────────
  // Not on a booked trade: its coupon is struck.
  useEffect(() => {
    if (state.readOnly || underlying) return           // a swaption's coupon is its strike: nothing to solve
    if (!effDate || !matDate || !ccy) return
    if (state.rateUserEdited) return
    let cancelled = false
    ;(async () => {
      try {
        const session = await getSession()
        if (!session || cancelled) return
        const payLag = INDEX_PAY_LAG[index] != null ? INDEX_PAY_LAG[index] : 2
        const payload = {
          curve_id: CCY_CURVE[ccy] || 'USD_SOFR',
          valuation_date: valDate,
          effective_date: effDate,
          maturity_date: matDate,
          currency: ccy,
          notional: Number(state.notional) || 10000000,
          direction,
          fixed_pay_freq: fixedPayFreq,
          fixed_day_count: fixedDc,
          fixed_bdc: fixedBdc,
          fixed_calendar: state.fixedCal || null,
          fixed_payment_lag: payLag,
          float_index: index,
          float_reset_freq: floatResetFreq,
          float_pay_freq: floatPayFreq,
          float_day_count: floatDc,
          float_bdc: floatBdc,
          float_calendar: state.floatCal || null,
          float_payment_lag: payLag,
          spread: (parseFloat(spread) || 0) / 10000,
          leverage: parseFloat(leverage) || 1.0,
          ...scheduleTerms(state),                       // the par rate is solved on the schedule the ticket prices
        }
        const res = await fetch(API + '/api/price/par-rate', {
          method: 'POST',
          headers: {
            'Authorization': 'Bearer ' + session.access_token,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify(payload),
        })
        if (cancelled) return
        if (!res.ok) {
          // Do NOT fail silently. A swallowed error here leaves a stale coupon
          // on screen while the PAR chip still claims the trade is at par —
          // which is how a 46bp-off-market trade gets booked as "par".
          const e = await res.json().catch(() => ({ detail: res.statusText }))
          update({ parError: 'Par solve failed: ' + (e.detail || res.statusText), parRate: null })
          return
        }
        const data = await res.json()
        if (cancelled || state.rateUserEdited) return
        if (typeof data.par_rate === 'number') {
          update({ coupon: String(+data.par_rate.toFixed(8)), parRate: data.par_rate, parError: null })          // to eight decimals, without the zeros that end them: 3.480009, not 3.48000900
        }
      } catch (err) {
        if (!cancelled) update({ parError: 'Par solve failed: ' + err.message, parRate: null })
      }
    })()
    return () => { cancelled = true }
    // Every input the payload reads must be a dependency. valDate, the leg
    // conventions, spread and leverage were previously missing, so changing
    // the valuation date or a day count left the old par rate on screen.
  }, [effDate, matDate, ccy, structure, direction, valDate, index,
      fixedPayFreq, fixedDc, fixedBdc, floatResetFreq, floatPayFreq,
      floatDc, floatBdc, state.fixedCal, state.floatCal, spread, leverage, state.notional, state.rateUserEdited, state.readOnly, state.parNonce, underlying,
      state.rollConv, state.stubType, state.accrualBdc])

  // ── Sprint 13 Patch 5 ─ structure-sync effect removed ──
  // Per PRODUCT_TAXONOMY §1.11, embedded optionality is a leg-level feature
  // and does not drive `structure`. The Patch 4 derivation effect
  // (which set structure=CAPPED_FLOATER when a single CAP was present, etc.)
  // was a transitional compromise for the Sprint 12 CHECK constraint.
  // Migration 008b dropped CAPPED_FLOATER / FLOORED_FLOATER from the
  // allowlist, so structure now stays at whatever the user picked
  // (default VANILLA) regardless of embedded_options content.
  // ── Handlers ─────────────────────────────────────────────────────────────
  const onCouponChange = (val) => update({ coupon: val, rateUserEdited: true })
  // parNonce: pressing PAR always starts a fresh solve, also when nothing else changed (after a failed one)
  const onParClick     = () => update({ coupon: '', rateUserEdited: false, parError: null, parNonce: (state.parNonce || 0) + 1 })

  // Is the coupon actually at par? Compared against the solved par rate,
  // not assumed. 0.01bp tolerance absorbs display rounding only.
  const couponNum = parseFloat(String(coupon).replace(/[^0-9.-]/g, ''))
  const isAtPar   = state.parRate != null && isFinite(couponNum)
                    && Math.abs(couponNum - Number(state.parRate)) < 1e-4
  const onIndexChange  = (v) => {
    const def = INDEX_DEFAULTS[v] || ['DAILY','ANNUAL','ACT/360']
    update({
      index: v,
      floatResetFreq: def[0], floatPayFreq: def[1], floatDc: def[2],
      rateUserEdited: false,
    })
  }

  // Direction labels for the inner leg badges (structure-aware)
  const fixedDirLabel = direction === 'PAY' ? '\u2192 PAY FIXED' : '\u2190 RECEIVE FIXED'
  const fixedDirColor = direction === 'PAY' ? 'var(--down)' : 'var(--up)'
  const floatDirLabel = direction === 'PAY' ? '\u2190 RECEIVE FLOAT' : '\u2192 PAY FLOAT'
  const floatDirColor = direction === 'PAY' ? 'var(--up)' : 'var(--down)'

  const selStyle = { width: '100%' }
  const sched = scheduleTerms(state)

  // an index whose curve is not the currency's overnight curve: the ticket prices on one curve a currency
  const offCurve = (ix) => INDEX_CURVE[ix] && INDEX_CURVE[ix] !== (CCY_CURVE[ccy] || 'USD_SOFR')
  const indexNote = (ix, testId) => offCurve(ix) && !underlying && (
    <div className="tbw-terms-note" data-testid={testId}>
      {ix} is forecast off the {ccy} overnight curve (<span className="tbw-mono">{CCY_CURVE[ccy] || 'USD_SOFR'}</span>): a ticket prices on one curve a currency, so a basis between two indices of one currency is not valued.
    </div>
  )
  const Legs = underlying ? 'fieldset' : Fragment
  // the fieldset a stored ticket's terms sit in (styles.css .tbw-fieldset): shut, it reads as that ticket does
  const legsProps = underlying ? { disabled: true, className: 'tbw-fieldset', 'data-testid': 'swaption-underlying-legs' } : {}

  return (
    <>
      {underlying && (
        <div className="tbw-terms-note" data-testid="swaption-underlying-note">
          The swap delivered, as the option is priced and booked: its fixed leg at the strike, paid annually on ACT/360, against the index flat. These terms are not open on a swaption.
        </div>
      )}
      {!underlying && (
        <Row cols={7}>
          <Field label="ROLL DAY">
            <select style={selStyle} value={sched.roll_convention || ''} data-testid="rates-roll"
                    title="The day of the month the regular period dates fall on. DATES' DAY: the day of the maturity (of the effective date with a back stub). EOM: the last day of the month. IMM: the third Wednesday of the month."
                    onChange={e => update({ rollConv: e.target.value })}>
              {ROLL_CHOICES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
            </select>
          </Field>
          <Field label="STUB">
            <select style={selStyle} value={sched.stub_type} data-testid="rates-stub"
                    title="Where an odd period goes, and whether it is a short one or joined to its neighbour."
                    onChange={e => update({ stubType: e.target.value })}>
              {STUB_CHOICES.map(v => <option key={v}>{v}</option>)}
            </select>
          </Field>
          <Field label="ACCRUAL BDC">
            <select style={selStyle} value={sched.accrual_bdc || 'UNADJUSTED'} data-testid="rates-accrual-bdc"
                    title="The convention the period dates themselves take, on each leg's calendar. UNADJUSTED: interest accrues to the calendar date and only the payment moves."
                    onChange={e => update({ accrualBdc: e.target.value })}>
              {ACCRUAL_BDCS.map(v => <option key={v}>{v}</option>)}
            </select>
          </Field>
        </Row>
      )}
      <Legs {...legsProps}>
      {!isBasis && (
        <>
          <LegHeader label="FIXED LEG" dirLabel={fixedDirLabel} dirColor={fixedDirColor} />
          <Row cols={7}>
            {!underlying && <Field label="COUPON (%)">
              <input className="tbw-mono tbw-amber" value={coupon} placeholder="auto"
                     onChange={e => onCouponChange(e.target.value)} />
            </Field>}
            {!underlying && <Field label={'\u00A0'}>
              {/* The chip must reflect reality: lit only when the coupon
                  actually matches the solved par rate (within 0.01bp). It was
                  hardcoded is-on, so it stayed lit on an off-market coupon. */}
              <button type="button"
                      className={'tbw-chip' + (isAtPar ? ' is-on' : '')}
                      title={state.parError
                        ? state.parError
                        : (state.parRate != null
                            ? 'Solved par ' + Number(state.parRate).toFixed(4) + '%'
                            : 'Par rate not solved yet')}
                      onClick={onParClick}>
                {isAtPar ? '\u25CF' : '\u25CB'} PAR
              </button>
            </Field>}
            <Field label="PAY FREQ">
              <select style={selStyle} value={fixedPayFreq}
                      onChange={e => update({ fixedPayFreq: e.target.value })}>
                {PAY_FREQS.map(f => <option key={f}>{f}</option>)}
              </select>
            </Field>
            <Field label="DAY COUNT">
              <select style={selStyle} value={fixedDc}
                      onChange={e => update({ fixedDc: e.target.value })}>
                {DAY_COUNTS.map(d => <option key={d}>{d}</option>)}
              </select>
            </Field>
            <Field label="BDC">
              <select style={selStyle} value={fixedBdc}
                      onChange={e => update({ fixedBdc: e.target.value })}>
                {BDCS.map(b => <option key={b}>{b}</option>)}
              </select>
            </Field>
            <CalendarField value={fixedCal} testId="fixedCal" onChange={v => update({ fixedCal: v })} />
          </Row>
        </>
      )}

      <LegHeader
        label={isBasis ? 'FLOAT LEG 1' : 'FLOATING LEG'}
        dirLabel={isBasis ? (direction === 'PAY' ? '\u2192 PAY FLOAT 1' : '\u2190 RECEIVE FLOAT 1') : floatDirLabel}
        dirColor={isBasis ? fixedDirColor : floatDirColor}
      />
      <Row cols={8} template={FLOAT_LEG_COLS}>
        <Field label="INDEX">
          <select style={selStyle} value={index}
                  onChange={e => onIndexChange(e.target.value)}>
            {(CCY_INDICES[ccy] || ['SOFR']).map(i => <option key={i}>{i}</option>)}
          </select>
        </Field>
        <Field label="SPREAD (bp)">
          <input className="tbw-mono" value={spread}
                 onChange={e => update({ spread: e.target.value })} />
        </Field>
        <Field label="LEVERAGE">
          <input className="tbw-mono" value={leverage}
                 onChange={e => update({ leverage: e.target.value })} />
        </Field>
        <Field label="RESET FREQ">
          <select style={selStyle} value={floatResetFreq}
                  onChange={e => update({ floatResetFreq: e.target.value })}>
            {RESET_FREQS.map(f => <option key={f}>{f}</option>)}
          </select>
        </Field>
        <Field label="PAY FREQ">
          <select style={selStyle} value={floatPayFreq}
                  onChange={e => update({ floatPayFreq: e.target.value })}>
            {PAY_FREQS.map(f => <option key={f}>{f}</option>)}
          </select>
        </Field>
        <Field label="DAY COUNT">
          <select style={selStyle} value={floatDc}
                  onChange={e => update({ floatDc: e.target.value })}>
            {DAY_COUNTS.map(d => <option key={d}>{d}</option>)}
          </select>
        </Field>
        <Field label="BDC">
          <select style={selStyle} value={floatBdc}
                  onChange={e => update({ floatBdc: e.target.value })}>
            {BDCS.map(b => <option key={b}>{b}</option>)}
          </select>
        </Field>
        <CalendarField value={floatCal} testId="floatCal" onChange={v => update({ floatCal: v })} />
      </Row>

      {/* Sprint 13 Patch 4 — leg-level embedded optionality (PRODUCT_TAXONOMY §1.11).
          Replaces the Sprint 12 structure-conditional CAPPED_FLOATER / FLOORED_FLOATER
          panel. Mount is always visible on the FLOAT leg; zero entries = vanilla. */}
      {indexNote(index, 'index-note')}
      {!isBasis && !underlying && (
        <LegEmbeddedOptions
          legLabel="FLOATING LEG"
          entries={state.floatLegEmbeddedOptions || []}
          onChange={entries => update({ floatLegEmbeddedOptions: entries })}
        />
      )}

      {isBasis && (
        <>
          <LegHeader label="FLOAT LEG 2" dirLabel={floatDirLabel + ' 2'} dirColor={floatDirColor} />
          <Row cols={8} template={FLOAT_LEG_COLS}>
            <Field label="INDEX">
              <select style={selStyle} value={index2}
                      onChange={e => update({ index2: e.target.value })}>
                {(CCY_INDICES[ccy] || ['EFFR']).map(i => <option key={i}>{i}</option>)}
              </select>
            </Field>
            <Field label="BASIS SPREAD (bp)">
              <input className="tbw-mono" value={spread}
                     onChange={e => update({ spread: e.target.value })} />
            </Field>
            <Field label="LEVERAGE">
              <input className="tbw-mono" value="1.0" readOnly />
            </Field>
            <Field label="RESET FREQ">
              <select style={selStyle} value={floatResetFreq2}
                      onChange={e => update({ floatResetFreq2: e.target.value })}>
                {RESET_FREQS.map(f => <option key={f}>{f}</option>)}
              </select>
            </Field>
            <Field label="PAY FREQ">
              <select style={selStyle} value={floatPayFreq2}
                      onChange={e => update({ floatPayFreq2: e.target.value })}>
                {PAY_FREQS.map(f => <option key={f}>{f}</option>)}
              </select>
            </Field>
            <Field label="DAY COUNT">
              <select style={selStyle} value={floatDc2}
                      onChange={e => update({ floatDc2: e.target.value })}>
                {DAY_COUNTS.map(d => <option key={d}>{d}</option>)}
              </select>
            </Field>
            <Field label="BDC">
              <select style={selStyle} value={floatBdc}
                      onChange={e => update({ floatBdc: e.target.value })}>
                {BDCS.map(b => <option key={b}>{b}</option>)}
              </select>
            </Field>
            <CalendarField value={floatCal} testId="floatCal" onChange={v => update({ floatCal: v })} />
          </Row>
          {indexNote(index2, 'index-note-2')}
        </>
      )}
      </Legs>
    </>
  )
}

// ── IR_SWAPTION body ───────────────────────────────────────────────────────

// State keys: expiry (a tenor, or EXPIRY_DATE with expiryDate when the date was typed), volBp, strike (% or blank =
// ATM forward), optionSide; the underlying swap's conventions are SwapTermsBody's keys. The defaults shown are
// SWAPTION_DEFAULTS, which the pricer and the booking apply to an untouched field too. The expiry's date, the
// option's time and the underlying's dates all come from product-defaults.swaptionExpiry, as the request and the
// booking read them.
// The vol the desk's market gives the option on the ticket, asked for whenever its currency, expiry, tenor or
// valuation date changes (GET /api/price/swaption/vol). It is the field's default, not a typed vol: the request sends
// it as the ticket shows it. A booked trade keeps the vol it was booked at; a Bermudan is priced at the model's own.
function useSwaptionVolDefault(state, update, years) {
  const { ccy = 'USD', valDate, readOnly } = state
  const tenorY = tenorYears(state)          // the tenor's, or the length of the dates when they are no tenor's
  const y = Math.round(years * 1e6) / 1e6
  useEffect(() => {
    // the answer on screen was for the ticket as it stood: gone the moment the question changes, so the field never
    // shows one option's vol under another option's terms
    update({ volDefault: null })
    if (readOnly || !valDate || !(y > 0)) return
    let cancelled = false
    ;(async () => {
      try {
        const session = await getSession()
        if (!session || cancelled) return
        const q = new URLSearchParams({ curve_id: CCY_CURVE[ccy] || 'USD_SOFR', expiry_y: String(y), tenor_y: String(tenorY), valuation_date: valDate })
        const res = await fetch(`${API}/api/price/swaption/vol?${q}`, { headers: { Authorization: 'Bearer ' + session.access_token } })
        if (cancelled) return
        update({ volDefault: res.ok ? await res.json() : null })
      } catch { if (!cancelled) update({ volDefault: null }) }
    })()
    return () => { cancelled = true }
  }, [ccy, tenorY, y, valDate, readOnly])     // eslint-disable-line react-hooks/exhaustive-deps
}

export function SwaptionTermsBody({ state, update, priced = null }) {
  const strike = state.strike ?? SWAPTION_DEFAULTS.strike
  // what the price on screen struck, while it is the price of the terms on screen (sections.jsx ProductTerms)
  const mine = priced?.instrument === 'IR_SWAPTION' && Number.isFinite(Number(priced.strike_pct)) ? priced : null
  const ex = swaptionExpiry(state)
  const bermudan = state.structure === 'BERMUDAN'
  useSwaptionVolDefault(state, update, ex.problem ? 0 : ex.years)        // nothing is asked for an expiry the ticket refuses
  const vol = swaptionVol(state)
  const locked = !!state.readOnly
  const { start: starts, end: ends } = swaptionUnderlying(state)
  const exercises = swaptionExerciseDates(state)
  return (
    <>
      <Row cols={5}>
        <SideField state={state} update={update} />
        <Field label="OPTION EXPIRY">
          <select value={ex.custom ? EXPIRY_DATE : ex.tenor} disabled={locked} data-testid="swaption-expiry-tenor"
                  onChange={e => update({ expiry: e.target.value, expiryDate: undefined })}>
            {EXPIRY_TENORS.map(t => <option key={t}>{t}</option>)}
            {ex.custom && <option value={EXPIRY_DATE}>DATE</option>}
          </select>
        </Field>
        <Field label="EXPIRY DATE">
          {/* a date typed here is the expiry, whatever tenor it is nearest */}
          <input type="date" value={ex.date || ''} disabled={locked} data-testid="swaption-expiry-date"
                 min={state.valDate ? addDays(state.valDate, 1) : undefined}
                 onChange={e => { if (e.target.value) update({ expiry: EXPIRY_DATE, expiryDate: e.target.value }) }} />
          {ex.rolledFrom && <div className="tbw-fx-limit" data-testid="swaption-expiry-rolled">rolled from {ex.rolledFrom} ({ex.rolledWhy})</div>}
          {ex.problem && <div className="tbw-fx-limit is-problem" data-testid="swaption-expiry-problem">not after the valuation date</div>}
        </Field>
        <Field label="NORMAL VOL (bp)">
          {/* the surface's vol for this expiry and tenor until one is typed; the words under it say which point and day.
              A Bermudan has a vol for each of its dates, read off the surface: nothing to type */}
          {bermudan
            ? <><input className="tbw-mono" disabled value="" placeholder="surface" data-testid="swaption-vol" /><div className="tbw-fx-limit">the surface at each exercise date</div></>
            : <DefaultedInput testId="swaption-vol" value={state.volBp ?? ''} onChange={v => update({ volBp: v })}
                              fallback={vol.shown} format={x => String(+Number(x).toFixed(2))} tag={volSourceWords(state.volDefault)} />}
          {vol.problem && !bermudan && <div className="tbw-fx-limit is-problem" data-testid="swaption-vol-problem">not a vol: above zero, at most 5,000 bp</div>}
        </Field>
        <Field label="STRIKE (%) blank=ATM">
          <input className="tbw-mono" value={strike} placeholder="ATM" data-testid="swaption-strike"
                 onChange={e => update({ strike: e.target.value })} />
          {/* where a blank strike's rate comes from, as a cap's says it; a typed one is shown against the money */}
          <div className="tbw-fx-limit" data-testid="swaption-strike-note">
            {String(strike).trim() === ''
              ? (mine ? <>at the money · <span className="tbw-mono">{pct4(mine.strike_pct)}</span></> : 'at the money · PRICE strikes it')
              : (mine && Number.isFinite(Number(mine.forward_pct)) ? <>ATM <span className="tbw-mono">{pct4(mine.forward_pct)}</span></> : 'typed')}
          </div>
        </Field>
      </Row>
      {/* what the dates above come to: the swap the option delivers into is not the spot-starting one of PRIMARY ECONOMICS */}
      {starts && ends && !ex.problem && (
        <div className="tbw-terms-note" data-testid="swaption-underlying">
          Exercise into the swap from <span className="tbw-mono">{starts}</span> to <span className="tbw-mono">{ends}</span>
        </div>
      )}
      {bermudan && !ex.problem && exercises.length > 0 && (
        <div className="tbw-terms-note" data-testid="swaption-exercise-dates">
          {exercises.length > 1
            ? <>Exercise on any one of <span className="tbw-mono">{exercises.length}</span> dates, each into what is then left of that swap: <span className="tbw-mono">{exercises.join(' · ')}</span></>
            : <>One exercise date, <span className="tbw-mono">{exercises[0]}</span>: {locked ? 'booked with no other' : 'no later anniversary leaves a year of the swap'}</>}
        </div>
      )}
      {/* Legs inherited from SwapTermsBody — swaption has same underlying swap legs */}
      <SwapTermsBody state={{ ...state, structure: 'VANILLA' }} update={update} underlying />
    </>
  )
}

// ── RATES_CAP / RATES_FLOOR / RATES_COLLAR bodies ───────────────────────────
// State keys (shared by the three): capRate / floorRate (%, blank = at the money on a cap or a floor), index,
// capResetFreq, capPayFreq, capDayCount, volOverride (bp, blank = the cap surface's), optionSide.
// Defaults are CAPFLOOR_DEFAULTS, applied by the pricer and the booking too.
// `priced`: the answer of the price on screen, when it is for the terms as they stand (sections.jsx ProductTerms);
// it fills the line under the fields with what the price struck, read and ran over.

// the engine's label for where on the surface the vol was read (pricing/cap_floor.py lookup_cap_vol): INTERP is
// between its quotes, in strike or in maturity, and also an end held flat beyond them
const TIER_WORDS = { QUOTED: 'at a quote', INTERP: 'read off its quotes', FALLBACK: 'desk default · no cap surface for this day', OVERRIDE: 'typed' }
const tierWords = (t) => TIER_WORDS[t] || String(t || '').toLowerCase()
const pct4 = (x) => (Number.isFinite(Number(x)) ? `${(+Number(x).toFixed(4))} %` : null)

// The words under a strike or a vol field: a problem with what is typed, or where the blank field's number comes from.
function FieldNote({ problem, children, testId }) {
  if (problem) return <div className="tbw-fx-limit is-problem" data-testid={testId}>{problem}</div>
  return children ? <div className="tbw-fx-limit" data-testid={testId}>{children}</div> : null
}

function StrikeField({ label, value, onChange, atm, priced, struck, testId }) {
  const k = capStrike(value, 'rate')
  const note = k.problem ? null
    : k.blank && atm ? (priced && struck != null ? <>at the money · <span className="tbw-mono">{pct4(struck * 100)}</span></> : 'at the money · PRICE strikes it')
    : !k.blank && priced && priced.atm_forward_pct != null ? <>ATM <span className="tbw-mono">{pct4(priced.atm_forward_pct)}</span></> : null
  return (
    <Field label={label}>
      <input className="tbw-mono" value={value} placeholder={atm ? 'ATM' : 'type a rate'} data-testid={testId} aria-invalid={k.problem ? true : undefined}
             onChange={e => onChange(e.target.value)} />
      <FieldNote problem={k.problem ? 'not a rate in percent' : null} testId={`${testId}-note`}>{note}</FieldNote>
    </Field>
  )
}

function CapVolField({ state, update, priced }) {
  const v = capVol(state)
  const typed = String(state.volOverride ?? '').trim() !== ''
  const note = v.problem ? null
    : typed ? 'typed · clear the field for the surface\'s'
    : priced && priced.vol_bp != null ? <><span className="tbw-mono">{(+Number(priced.vol_bp).toFixed(2))} bp</span> · cap surface, {tierWords(priced.vol_tier)}</> : 'cap surface at the strike · PRICE reads it'
  return (
    <Field label="NORMAL VOL (bp)">
      <input className="tbw-mono" placeholder="surface" data-testid="cap-vol" aria-invalid={v.problem ? true : undefined}
             value={state.volOverride ?? CAPFLOOR_DEFAULTS.volOverride}
             onChange={e => update({ volOverride: e.target.value })} />
      <FieldNote problem={v.problem ? 'not a vol: above zero, at most 5,000 bp' : null} testId="cap-vol-note">{note}</FieldNote>
    </Field>
  )
}

// What the price ran over, once there is one for the terms as they stand: the periods are the leg's own, so the
// dates of PRIMARY ECONOMICS and the conventions above are the ones priced and booked.
function CapPricedNote({ priced }) {
  if (!priced?.effective_date) return null
  return (
    <div className="tbw-terms-note" data-testid="cap-priced-note">
      Priced as it is booked: {priced.n_caplets} periods from <span className="tbw-mono">{priced.effective_date}</span> to <span className="tbw-mono">{priced.maturity_date}</span>
      {' · '}{String(priced.payment_frequency || '').toLowerCase().replace('_', '-')}, {priced.day_count}
      {priced.index_note ? <> · <span data-testid="cap-index-note">{priced.index_note}</span></> : null}
    </div>
  )
}

function CapConventions({ state, update }) {
  const ccy         = state.ccy         || 'USD'
  const index       = state.index       ?? (CCY_INDICES[ccy]?.[0] || 'SOFR')
  const resetFreq   = state.capResetFreq ?? CAPFLOOR_DEFAULTS.capResetFreq
  const payFreq     = state.capPayFreq   ?? CAPFLOOR_DEFAULTS.capPayFreq
  const dayCount    = state.capDayCount  ?? CAPFLOOR_DEFAULTS.capDayCount
  return (
    <>
      <Field label="INDEX">
        <select value={index} onChange={e => update({ index: e.target.value })}>
          {(CCY_INDICES[ccy] || ['SOFR']).map(i => <option key={i}>{i}</option>)}
        </select>
      </Field>
      <Field label="RESET FREQ">
        <select value={resetFreq} onChange={e => update({ capResetFreq: e.target.value })}>
          {RESET_FREQS.map(f => <option key={f}>{f}</option>)}
        </select>
      </Field>
      <Field label="PAY FREQ">
        <select value={payFreq} onChange={e => update({ capPayFreq: e.target.value })}>
          {PAY_FREQS.filter(f => f !== 'ZERO_COUPON').map(f => <option key={f}>{f}</option>)}
        </select>
      </Field>
      <Field label="DAY COUNT">
        <select value={dayCount} onChange={e => update({ capDayCount: e.target.value })}>
          {DAY_COUNTS.map(d => <option key={d}>{d}</option>)}
        </select>
      </Field>
    </>
  )
}

export function CapTermsBody({ state, update, priced = null }) {
  useScheduleDates(state, update)
  const mine = priced?.instrument === 'IR_CAP' ? priced : null
  return (
    <>
      <Row cols={7}>
        <SideField state={state} update={update} />
        <StrikeField label="CAP RATE (%) blank=ATM" atm testId="cap-rate" priced={mine} struck={mine?.cap_rate}
                     value={state.capRate ?? CAPFLOOR_DEFAULTS.capRate} onChange={v => update({ capRate: v })} />
        <CapConventions state={state} update={update} />
        <CapVolField state={state} update={update} priced={mine} />
      </Row>
      <CapPricedNote priced={mine} />
    </>
  )
}

export function FloorTermsBody({ state, update, priced = null }) {
  useScheduleDates(state, update)
  const mine = priced?.instrument === 'IR_FLOOR' ? priced : null
  return (
    <>
      <Row cols={7}>
        <SideField state={state} update={update} />
        <StrikeField label="FLOOR RATE (%) blank=ATM" atm testId="floor-rate" priced={mine} struck={mine?.floor_rate}
                     value={state.floorRate ?? CAPFLOOR_DEFAULTS.floorRate} onChange={v => update({ floorRate: v })} />
        <CapConventions state={state} update={update} />
        <CapVolField state={state} update={update} priced={mine} />
      </Row>
      <CapPricedNote priced={mine} />
    </>
  )
}

export function CollarTermsBody({ state, update, priced = null }) {
  useScheduleDates(state, update)
  const mine = priced?.instrument === 'IR_COLLAR' ? priced : null
  return (
    <>
      <Row cols={7}>
        <SideField state={state} update={update} />
        <StrikeField label="CAP RATE (%)" testId="cap-rate" priced={mine}
                     value={state.capRate ?? CAPFLOOR_DEFAULTS.capRate} onChange={v => update({ capRate: v })} />
        <StrikeField label="FLOOR RATE (%)" testId="floor-rate" priced={mine}
                     value={state.floorRate ?? CAPFLOOR_DEFAULTS.floorRate} onChange={v => update({ floorRate: v })} />
        <CapConventions state={state} update={update} />
      </Row>
      <CapPricedNote priced={mine} />
    </>
  )
}
