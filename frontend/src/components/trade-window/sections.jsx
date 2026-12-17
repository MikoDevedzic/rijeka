// trade-window/sections.jsx
// ─────────────────────────────────────────────────────────────────────────────
// Section primitives. Each is a small, presentation-only component. The
// TradeWindow shell composes them in a fixed vertical sequence. Product
// descriptors feed data in via props — never via context or registry reach-in.
//
// Styling uses Rijeka's Pure Black theme with CSS variables so the old and new
// systems can coexist during the strangler-fig migration.
//
// File is consolidated (9 components in one file) to reduce import surface
// during Sprint 10. If any section grows beyond ~80 lines, extract it to
// sections/<name>.jsx at that point.
// ─────────────────────────────────────────────────────────────────────────────

import React, { useContext, useState } from 'react'
import { TicketCcy, inCcy } from './ticket-ccy'
import { useModulesStore } from '../../store/useModulesStore'
import { Keycap } from '../common/Shortcuts'
import { useFieldLabel } from '../../lib/a11y'
import { Note, NotesToggle } from '../common/Note'

const isNoteColumn = (c) => /^NOTES?$/i.test(String(c || ''))
import Roll, { RiskMark } from '../common/Roll'
import { ASSET_FACTOR, RISK_FACTORS, labelText } from '../../lib/risk-factors'
import { ariaKey } from '../../lib/shortcuts'
import { swaptionExpiry, TENOR_CHOICES, TENOR_CUSTOM, tenorOfDates, tenorWords } from './product-defaults'

// A swaption's expiry in words: its tenor, or the date when one was typed.
const expiryWord = (state) => { const ex = swaptionExpiry(state); return ex.tenor || ex.date || '1Y' }

// No CAPITAL tab since 0.39.1: the cost of capital on a trade is the KVA of its XVA tab, and regulatory capital is
// a calculation over the book, under Risk → CAPITAL (the owner, 15 November 2026)
const TABS = ['TRADE','DETAILS','CASHFLOWS','XVA','CURVE SCENARIO','◆ CONFIRM']
const TAB_MODULE = { 'XVA': 'XVA', '◆ CONFIRM': 'CHAIN_CONFIRM' }
const TAB_KEY = { 'XVA': 'xva', '◆ CONFIRM': 'confirm' }      // the function key that opens a tab (lib/shortcuts.js)

// ── TabBar ─────────────────────────────────────────────────────────────────

export function TabBar({ active = 'TRADE', onTab = () => {}, onPopOut = null, popOutTitle = '', popOutBlocked = false }) {
  const modules = useModulesStore(s => s.modules)
  const tabs = TABS.filter(t => !TAB_MODULE[t] || modules[TAB_MODULE[t]] !== false)
  // The switches can arrive (or be read again) while a ticket is open: a tab that has just gone is not left showing
  const gone = !tabs.includes(active)
  React.useEffect(() => { if (gone) onTab('TRADE') }, [gone, onTab])
  return (
    <div className="tbw-tabbar">
      <div className="tbw-tabs">
        {tabs.map(t => (
          <button key={t} data-tab={t} aria-current={t === active ? 'page' : undefined} className={`tbw-tab ${t === active ? 'is-active' : ''}`}
                  aria-keyshortcuts={ariaKey(TAB_KEY[t])}
                  onClick={() => onTab(t)}>{t}{TAB_KEY[t] && <Keycap id={TAB_KEY[t]} />}</button>
        ))}
      </div>
      <div className="tbw-tabbar-tools">
        {/* the ticket in a browser window of its own (the title bar's green light does the same) */}
        {onPopOut && (
          <button type="button" className="tbw-notes-toggle" data-testid="tbw-popout-btn" title={popOutBlocked
              ? 'The browser did not open the window. Allow pop-ups for this site and press again.' : popOutTitle}
            onClick={onPopOut}>
            <span aria-hidden="true">⧉</span>{popOutBlocked ? 'POP-UPS ARE BLOCKED' : 'OWN WINDOW'}
          </button>
        )}
        <NotesToggle />
      </div>
    </div>
  )
}

// ── InstrumentSelector (asset class + product + optional structure chips) ──

export function InstrumentSelector({
  assetClasses, activeAssetClass, onAssetClassChange,
  products, activeProductKey, onProductChange,
  structures, activeStructure, onStructureChange,
}) {
  return (
    <div className="tbw-sec">
      <div className="tbw-lbl">INSTRUMENT</div>

      <div className="tbw-chip-row">
        {assetClasses.map(c => (
          <button key={c}
                  className={`tbw-chip ${c === activeAssetClass ? 'is-on' : ''}`}
                  onClick={() => onAssetClassChange?.(c)}>
            {ASSET_FACTOR[c] && <span className="ac-dot" aria-hidden="true" style={{ background: `var(${RISK_FACTORS[ASSET_FACTOR[c]].token})` }} />}{c}
          </button>
        ))}
      </div>

      <div className="tbw-chip-row">
        {products.map(p => (
          <button key={p.key}
                  className={`tbw-chip ${p.key === activeProductKey ? 'is-on' : ''}`}
                  disabled={p.live === false}
                  onClick={() => onProductChange(p.key)}>
            {p.label.toUpperCase()}{p.live === false ? ' SOON' : ''}
          </button>
        ))}
      </div>

      {structures.length > 0 && (
        <div className="tbw-chip-row">
          {structures.map(s => (
            <button key={s.key}
                    className={`tbw-chip ${s.key === activeStructure ? 'is-on' : ''}`}
                    disabled={s.live === false}
                    onClick={() => onStructureChange(s.key)}>
              {s.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

// ── CounterpartyBlock (identical across every product) ─────────────────────

export function CounterpartyBlock({ state = {}, onChange = () => {}, refData = {} }) {
  const { entities = [], counterparties = [], desks = [], books = [], loading, error } = refData
  return (
    <div className="tbw-sec">
      <div className="tbw-lbl">
        COUNTERPARTY + BOOK
        {error && <span style={{ color: 'var(--red)', marginLeft: 10, fontWeight: 400, letterSpacing: 0 }}>{error}</span>}
      </div>
      <div className="tbw-grid-6">
        <Field label="OWN ENTITY">
          <select value={state.ownEntityId || ''} onChange={e => onChange({ ownEntityId: e.target.value })}>
            <option value="">{loading ? '— loading —' : '— select —'}</option>
            {entities.map(e => <option key={e.id} value={e.id}>{e.short_name || e.name}</option>)}
          </select>
        </Field>
        <Field label="COUNTERPARTY">
          <select value={state.counterpartyId || ''} onChange={e => onChange({ counterpartyId: e.target.value })}>
            <option value="">{loading ? '— loading —' : '— select —'}</option>
            {counterparties.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </Field>
        <Field label="TRADE DATE">
          <input type="date" value={state.tradeDate || ''} onChange={e => onChange({ tradeDate: e.target.value })} />
        </Field>
        <Field label="DESK">
          <select value={state.desk || ''} onChange={e => onChange({ desk: e.target.value })}>
            <option value="">—</option>
            {desks.map(d => <option key={d.id} value={d.name}>{d.name}</option>)}
          </select>
        </Field>
        <Field label="BOOK">
          <select value={state.book || ''} onChange={e => onChange({ book: e.target.value })}>
            <option value="">—</option>
            {books.map(b => <option key={b.id} value={b.name}>{b.name}</option>)}
          </select>
        </Field>
      </div>
    </div>
  )
}

// ── PrimaryEconomics (universal: notional/ccy/direction/tenor/dates) ───────

export function PrimaryEconomics({
  state, direction, directionLabels,
  onDirectionChange, onChange,
}) {
  const custom = state.tenor === TENOR_CUSTOM
  // a date typed by the desk: it stands (datesTyped), and the tenor becomes what the two dates now are
  const typedDate = (key, value) => {
    const next = { ...state, [key]: value }
    // two dates that are not in order make no tenor: the field does not go on naming the one it had
    return { [key]: value, datesTyped: true, tenor: tenorOfDates(next.effDate, next.matDate) || (next.effDate && next.matDate ? TENOR_CUSTOM : state.tenor) }
  }
  return (
    <div className="tbw-sec">
      <div className="tbw-lbl">PRIMARY ECONOMICS</div>
      {/* the direction takes the currency's spare width only where there is a direction: a cap, a floor and a
          collar have none, and their five fields keep the row's even columns */}
      <div className={`tbw-grid-6${directionLabels ? ' tbw-grid-econ' : ''}`}>
        <Field label="NOTIONAL">
          <input className="tbw-mono" value={state.notional?.toLocaleString() ?? ''}
                 onChange={e => onChange({ notional: parseNum(e.target.value) })} />
        </Field>
        <Field label="CCY">
          <select value={state.ccy} onChange={e => onChange({ ccy: e.target.value })}>
            {['USD','EUR','GBP','JPY','CHF','AUD','CAD'].map(c => <option key={c}>{c}</option>)}
          </select>
        </Field>
        {/* a product with no pay or receive of its own (a cap, a floor, a collar: it has a SIDE) shows no DIRECTION */}
        {directionLabels && <Field label="DIRECTION">
          <div className="tbw-chip-row" style={{ gap: 4 }}>
            <button className={`tbw-chip tbw-chip-dir-pay ${direction === 'PAY' ? 'is-on' : ''}`}
                    onClick={() => onDirectionChange('PAY')}>
              {directionLabels.pay}
            </button>
            <button className={`tbw-chip tbw-chip-dir-rec ${direction === 'RECEIVE' ? 'is-on' : ''}`}
                    onClick={() => onDirectionChange('RECEIVE')}>
              {directionLabels.receive}
            </button>
          </div>
        </Field>}
        {/* The tenor follows the two dates: a date typed here makes the tenor the one the dates are, or CUSTOM with
            their length. A tenor chosen here makes the dates again, from the trade date (useScheduleDates). */}
        <Field label="TENOR">
          <select value={custom ? TENOR_CUSTOM : state.tenor} data-testid="rates-tenor"
                  onChange={e => { if (e.target.value !== TENOR_CUSTOM) onChange({ tenor: e.target.value, datesTyped: false }) }}>
            {TENOR_CHOICES.map(t => <option key={t}>{t}</option>)}
            {/* a whole tenor the dates make that the list does not offer (four years typed): it reads as itself */}
            {!custom && state.tenor && !TENOR_CHOICES.includes(state.tenor) && <option>{state.tenor}</option>}
            {custom && <option value={TENOR_CUSTOM}>{tenorWords(state)}</option>}
          </select>
        </Field>
        <Field label="EFF DATE">
          <input type="date" value={state.effDate || ''} data-testid="rates-eff-date"
                 onChange={e => onChange(typedDate('effDate', e.target.value))} />
        </Field>
        <Field label="MAT DATE">
          <input type="date" value={state.matDate || ''} data-testid="rates-mat-date"
                 onChange={e => onChange(typedDate('matDate', e.target.value))} />
        </Field>
      </div>
    </div>
  )
}

// ── ProductTerms (dispatches to descriptor.terms.Component) ─────────────────

// `priced`: the answer of the price on screen when it was asked for the terms as they stand (TradeWindow), otherwise
// null. A body that says what the price struck or read (a cap's at-the-money strike, its vol) says it from here,
// and says nothing once a term has changed.
export function ProductTerms({ descriptor, state, update, priced = null }) {
  if (!descriptor?.terms?.Component) return null
  const helper = descriptor.terms.helper ? descriptor.terms.helper(state) : null
  const Body   = descriptor.terms.Component
  return (
    <div className="tbw-sec">
      <div className="tbw-terms-header">
        <span className="tbw-lbl">{descriptor.terms.title}</span>
        {helper && (
          <span className="tbw-helper-badge"
                style={{ borderColor: helper.color, color: helper.color }}>
            {helper.text}
          </span>
        )}
      </div>
      <Body state={state} update={update} priced={priced} />
      {descriptor.terms.footerText && (
        <div className="tbw-terms-footer">{descriptor.terms.footerText}</div>
      )}
    </div>
  )
}

// ── OptionFeeBlock (shown only when descriptor.optionFee !== null) ──────────

export function OptionFeeBlock({ spec, state, update }) {
  // The unit lives in state (premiumMode) because the booking converts the
  // premium to currency with it: bp of notional, or the currency amount.
  const mode = state.premiumMode || 'BP'
  const entered = parseFloat(String(state.premium ?? '').replace(/[^0-9.-]/g, ''))
  return (
    <div className="tbw-sec">
      <div className="tbw-sec-header">
        <span className="tbw-lbl">OPTION FEE</span>
        <span className="tbw-helper-text">
          {isFinite(entered) && entered !== 0
            ? (mode === 'BP' ? `${entered} bp of notional` : `${entered.toLocaleString()} ${state.ccy || 'USD'}`)
            : 'no premium entered · the priced NPV is booked as the premium'}
        </span>
      </div>
      <div className="tbw-grid" style={{ gridTemplateColumns: '1fr 1fr 2fr', gap: 12 }}>
        <Field label="PREMIUM AMOUNT">
          <div style={{ display: 'flex', gap: 4 }}>
            <input className="tbw-mono tbw-amber" value={state.premium ?? ''} placeholder="0.00"
                   onChange={e => update({ premium: e.target.value })} style={{ flex: 1 }} />
            {spec.premiumInBpOrDollar && (
              <>
                <button className={`tbw-chip ${mode === 'BP' ? 'is-on-amber' : ''}`}
                        onClick={() => update({ premiumMode: 'BP' })}>BP</button>
                <button className={`tbw-chip ${mode === 'DOLLAR' ? 'is-on-amber' : ''}`}
                        onClick={() => update({ premiumMode: 'DOLLAR' })}>$</button>
              </>
            )}
          </div>
        </Field>
        <Field label="SETTLE DATE">
          <input type="date" value={state.settleDate ?? ''}
                 onChange={e => update({ settleDate: e.target.value })} />
        </Field>
        <div className="tbw-helper-text" style={{ alignSelf: 'center' }}>
          {spec.multiPaymentAllowed
            ? 'Multi-payment schedule available in DETAILS tab'
            : 'Single premium payment'}
        </div>
      </div>
    </div>
  )
}

// ── AnalyticsBlock (metrics grid + collapsible breakdown table) ─────────────

export function AnalyticsBlock({ descriptor, result, pricing, error }) {
  const ccy = useContext(TicketCcy)                      // the figures are the trade's own currency's, and say so
  const [open, setOpen] = useState(true)
  const [math, setMath] = useState(false)      // SHOW MATH: each card annotated with the formula it came from

  if (error) {
    return (
      <div className="tbw-sec">
        <div className="tbw-lbl">ANALYTICS</div>
        <div className="tbw-error">{error}</div>
      </div>
    )
  }

  if (!result) {
    return (
      <div className="tbw-sec">
        <div className="tbw-lbl">ANALYTICS <span className="tbw-mut">
          · {pricing ? 'pricing…' : 'price to load'}
        </span></div>
      </div>
    )
  }

  const metrics   = (descriptor.analytics.metrics(result) || []).map(m => ({ ...m, value: inCcy(m.value, ccy) }))
  const breakdown = descriptor.analytics.breakdown(result)

  return (
    <div className="tbw-sec">
      <div className="tbw-sec-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span className="tbw-lbl" style={{ whiteSpace: 'nowrap' }}>
          ANALYTICS <span className="tbw-mut" style={{ marginLeft: 6 }}>
            {result.curve_id || ''} · {result.valuation_date || ''}
          </span>
        </span>
        {metrics.some(m => m.math) && (
          <button className="tbw-breakdown-toggle" style={{ width: 'auto', border: '1px solid var(--border)', borderRadius: 'var(--r-2)', padding: '5px 10px' }} onClick={() => setMath(x => !x)} title="Annotate each number with the formula that produced it">
            {math ? '▾' : '▸'} Σ MATH
          </button>
        )}
      </div>

      <div className="tbw-metrics-grid">
        {metrics.map((m, i) => (
          <MetricCard key={labelText(m.label) || i} {...m} showMath={math} />
        ))}
      </div>

      {breakdown && (
        <div className="tbw-breakdown-wrap">
          <button className="tbw-breakdown-toggle" onClick={() => setOpen(o => !o)}>
            {open ? '▾' : '▸'} BREAKDOWN ({breakdown.kind.toUpperCase()})
          </button>
          {open && (
            <table className="tbw-breakdown-table">
              <thead>
                <tr>{breakdown.columns.filter(c => !isNoteColumn(c)).map(c => <th key={c}>{c}</th>)}</tr>
              </thead>
              <tbody>
                {breakdown.rows.map((row, ri) => (
                  <tr key={ri}>
                    {row.map((cell, ci) => {
                      // a NOTE column is the note of the value before it: behind its mark, or written out with NOTES on
                      if (isNoteColumn(breakdown.columns[ci])) return null
                      const note = isNoteColumn(breakdown.columns[ci + 1]) ? row[ci + 1] : null
                      return <td key={ci} className={ci > 0 && /\d/.test(labelText(cell)) ? 'tbw-mono' : undefined}>{inCcy(cell, ccy)}<Note inline>{note}</Note></td>
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  )
}

// ── XVASummary (universal, simple link to XVA tab) ──────────────────────────

export function XVASummary() {
  return (
    <div className="tbw-sec">
      <div className="tbw-sec-header">
        <div>
          <div className="tbw-lbl">XVA</div>
          <div className="tbw-mut">CVA · DVA · FVA (FCA + FBA) · KVA · MVA · All-In rate</div>
        </div>
        <div className="tbw-mut">→ SIMULATE in XVA tab</div>
      </div>
    </div>
  )
}

// ── TradeFooter (sticky: metric chips + STRUCTURE + PRICE + BOOK) ───────────

export function TradeFooter({
  descriptor, result, state, pricing, onPrice, onBook, onCancel,
  booking, booked, bookErr,
  bookDisabled = false, bookTitle = undefined,         // the window's own reason BOOK cannot be pressed yet (no counterparty chosen)
  stale = false,                                       // a price is owed: these figures are for the terms before the last change
  bookWord = 'BOOK TRADE',                             // a package of legs says how many it books
  priceErr = '',                                       // why PRICE gave no figures: said here, where it is always in view
  fees = null,                                         // [PV OF FEES, NET OF FEES] when the ticket carries fees: set after the value, on every instrument
}) {
  const ccy = useContext(TicketCcy)
  const own = result ? (descriptor.footer.metrics(result, state) || []) : []
  // The value first, then what its fees are worth and the value net of them, then the sensitivities: the same three
  // places whatever the instrument. (The net stood only at the right of the FEES block, where the owner did not
  // see it: an option with its premium entered showed OPTION NPV here and nothing else, 18 November 2026.)
  // The strip is one line. With the fees' two figures a split of the value (a swap's legs, marked `secondary`;
  // CASHFLOWS has them) gives way: the fees stand where the split stood, straight after the value.
  const kept = fees?.length ? own.filter(m => !m.secondary) : own
  const metrics = (kept.length && fees?.length ? [kept[0], ...fees, ...kept.slice(1)] : kept).map(m => ({ ...m, value: inCcy(m.value, ccy) }))
  const full = !!fees?.length && metrics.length > 6                 // seven or eight figures: STRUCTURE gives way (styles.css)
  const structLabel = descriptor.footer.structureLabel(state)

  return (
    <div className={`tbw-footer${full ? ' is-full' : ''}`}>
      <div className="tbw-footer-metrics">
        {/* PRICE answered with a reason and no figures (no curve stored for the currency, a rate that did not solve):
            the reason stood only under ANALYTICS, below the fold of a ticket whose footer was simply empty */}
        {!result && priceErr && <div data-testid="tbw-footer-error" role="status" style={{ fontSize: 12.5, color: 'var(--amber)', lineHeight: 1.4, maxWidth: 620 }}>Not priced: {priceErr}</div>}
        {metrics.map((m, i) => (
          <div key={labelText(m.label) || i} className="tbw-footer-metric" data-testid={m.testid}>
            <div className="tbw-lbl" style={{ fontSize: 12, marginBottom: 2 }}><RiskMark label={m.label} />{m.label}</div>
            <div className={`tbw-mono tbw-${m.colorBy || 'default'}`}
                 style={{ fontSize: 13, fontWeight: 500 }}>
              {/* one element whether the figure is current or stale, so the figure rolls from what it was to what it becomes */}
              <span className={stale ? 'tbw-fx-stale' : undefined} data-testid={stale ? 'fx-footer-stale' : undefined}
                    title={stale ? 'Repricing: these figures are for the terms before the last change' : undefined}>
                {typeof m.value === 'string' ? <Roll>{m.value}</Roll> : (m.value ?? '—')}
              </span>
            </div>
          </div>
        ))}
      </div>

      <div className="tbw-footer-actions">
        <div className="tbw-struct-label">
          STRUCTURE <span className="tbw-struct-value">{structLabel}</span>
        </div>
        {/* it closes the window and changes nothing: on a trade already booked it says so, CANCEL TRADE on the CONFIRM tab being another thing */}
        <button className="tbw-btn tbw-btn-cancel" data-testid="tbw-close" onClick={onCancel}>{booked ? 'CLOSE' : 'CANCEL'}</button>
        {/* the brass follows the next step: PRICE until a price is held, then BOOK TRADE (styles.css) */}
        <button className={`tbw-btn tbw-btn-price${!result && !booked ? ' is-next' : ''}`} data-action="price" aria-keyshortcuts={ariaKey('price')} title="Price: F4" disabled={pricing || booking} onClick={onPrice}>
          {pricing ? '⏳ PRICING…' : '▶ PRICE'}{!pricing && <Keycap id="price" />}
        </button>
        <button
          className={`tbw-btn tbw-btn-book${result && !booked && !pricing && !booking && bookDisabled ? ' is-waiting' : ''}`}
          data-action="book"
          aria-keyshortcuts={ariaKey('book')}
          disabled={pricing || booking || booked || !result || bookDisabled}
          title={booked ? undefined : bookDisabled ? bookTitle : 'Book trade: Ctrl+Enter (⌘+Enter on a Mac), with the focus in this ticket'}
          onClick={onBook}
          style={booked ? { opacity: 0.6, cursor: "default" } : undefined}
        >
          {booking
            ? "⏳ BOOKING..."
            : booked
              ? "✓ BOOKED"
              : bookErr
                ? "▶ RETRY BOOK"
                : `▶ ${bookWord}`}
          {!booked && !booking && !(pricing || !result || bookDisabled) && <Keycap id="book" />}
        </button>
      </div>
    </div>
  )
}

// ── Shared primitives ───────────────────────────────────────────────────────

function Field({ label, children }) {
  const [ref, id] = useFieldLabel()                      // the caption names the controls under it (lib/a11y.jsx)
  return (
    <div ref={ref}>
      <div className="tbw-lbl" id={id}>{label}</div>
      {children}
    </div>
  )
}

function MetricCard({ label, value, colorBy, math, showMath }) {
  return (
    <div className="tbw-metric-card">
      <div className="tbw-lbl" style={{ marginBottom: 6 }}><RiskMark label={label} />{label}</div>
      <div className={`tbw-mono tbw-${colorBy || 'default'}`}
           style={{ fontSize: 16, fontWeight: 500 }}>
        {typeof value === 'string' ? <Roll>{value}</Roll> : (value ?? '—')}
      </div>
      {showMath && math && (
        <div className="tbw-mono tbw-mut" style={{ fontSize: 10.5, lineHeight: 1.45, marginTop: 6, whiteSpace: 'pre-line' }}>{math}</div>
      )}
    </div>
  )
}

function parseNum(s) {
  const n = Number(String(s).replace(/[^0-9.-]/g, ''))
  return Number.isFinite(n) ? n : 0
}

// ─────────────────────────────────────────────────────────────────────────────
// CashflowsPanel (Patch 18)
// Full-tab content for the CASHFLOWS view. Reads from `result` (priced
// analytics). No backend calls. Handles swap/swaption (per-leg tables) and
// cap/floor/collar (caplet table).
// ─────────────────────────────────────────────────────────────────────────────

const CCY_CURVE_MAP = {
  USD: 'USD_SOFR', EUR: 'EUR_ESTR', GBP: 'GBP_SONIA',
  JPY: 'JPY_TONAR', CHF: 'CHF_SARON', AUD: 'AUD_AONIA', CAD: 'CAD_CORRA',
}

function fmtDate(d) {
  if (!d) return '\u2014'
  // Input is 'YYYY-MM-DD' from backend — render as-is, compact
  return String(d)
}

function fmtN(v) {
  if (v == null) return '\u2014'
  return Math.round(Number(v)).toLocaleString('en-US')
}

function fmtPnlUsd(v) {
  if (v == null) return '\u2014'
  const n = Math.round(Number(v))
  // a figure that rounds to nothing is nothing: no sign in front of the zero
  const sign = n > 0 ? '+' : n < 0 ? '\u2212' : ''
  return sign + '$' + Math.abs(n).toLocaleString('en-US')
}

// The colour of a money figure: its sign once rounded to the dollar it is printed in; none for a zero.
const signKey = (v) => { const n = Math.round(Number(v)); return !Number.isFinite(n) || n === 0 ? undefined : n > 0 ? 'accent' : 'negative' }
const signColor = (v) => { const k = signKey(v); return k === 'accent' ? 'var(--up)' : k === 'negative' ? 'var(--down)' : 'var(--text-hi)' }

function CashflowSummaryCard({ label, value, colorKey }) {
  return (
    <div style={{
      background: 'var(--panel)',
      border: '1px solid var(--border)',
      borderRadius: 2,
      padding: '6px 10px',
    }}>
      <div style={{
        fontSize: 12,
        color: 'var(--text-dim)',
        letterSpacing: '0.08em',
        fontWeight: 600,
        marginBottom: 3,
      }}>{label}</div>
      <div style={{
        fontSize: 14,
        fontWeight: 700,
        fontFamily: 'var(--mono)',
        color: colorKey === 'accent'  ? 'var(--up)'          // 'accent' here has always meant a positive figure
             : colorKey === 'negative'? 'var(--down)'
             : colorKey === 'blue'    ? 'var(--blue)'
             : colorKey === 'amber'   ? 'var(--amber)'
             : 'var(--text-hi)',
      }}>{value}</div>
    </div>
  )
}

function CapletTable({ result, ccy }) {
  const ticketCcy = useContext(TicketCcy); const fmtPnl = (v) => inCcy(fmtPnlUsd(v), ticketCcy)
  const caplets = result.caplets || result.cap?.caplets || []
  // a collar is two options on one leg: the cap's periods, then the floor's, each signed as it is held
  const pct2 = (x) => (Number.isFinite(Number(x)) ? Number(x).toFixed(2) : '\u2014')
  const groups = Array.isArray(result.floorlets)
    ? [{ name: `CAP @ ${pct2(result.cap_rate_pct)}% \u00B7 ${result.side === 'SELL' ? 'written' : 'held'} \u00B7 vol ${Number(result.cap_vol_bp).toFixed(1)}bp`, rows: caplets },
       { name: `FLOOR @ ${pct2(result.floor_rate_pct)}% \u00B7 ${result.side === 'SELL' ? 'held' : 'written'} \u00B7 vol ${Number(result.floor_vol_bp).toFixed(1)}bp`, rows: result.floorlets }]
    : [{ name: null, rows: caplets }]
  const collar  = groups.length > 1
  const npv     = result.npv != null ? result.npv : result.net_npv
  const premiumPct = result.premium_pct != null ? result.premium_pct : result.net_pct
  const nCaps   = result.n_caplets || result.cap?.n_caplets || caplets.length
  const volBp   = result.vol_bp || result.cap_vol_bp || 0
  const volTier = result.vol_tier || result.cap_vol_tier || ''
  const atmFwd  = result.atm_forward_pct || 0

  return (
    <>
      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(4, 1fr)',
        gap: 6,
        marginBottom: 10,
      }}>
        <CashflowSummaryCard label={collar ? 'NET NPV' : 'OPTION NPV'}
          value={fmtPnl(npv)}
          colorKey={signKey(npv)} />
        <CashflowSummaryCard label="PREMIUM %"
          value={premiumPct != null ? premiumPct.toFixed(4) + '%' : '\u2014'}
          colorKey="accent" />
        <CashflowSummaryCard label="CAPLETS"
          value={nCaps + (volTier ? '' : '')}
          colorKey="blue" />
        <CashflowSummaryCard label="VOL (bp)"
          value={collar ? `${Number(result.cap_vol_bp).toFixed(1)} / ${Number(result.floor_vol_bp).toFixed(1)}bp` : volBp.toFixed(1) + 'bp' + (volTier ? ' (' + volTier + ')' : '')}
          colorKey="amber" />
      </div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{
          width: '100%',
          borderCollapse: 'collapse',
          fontSize: 12,
          fontFamily: 'var(--mono)',
        }}>
          <thead>
            <tr style={{ background: 'var(--bg)', borderBottom: '1px solid var(--border)' }}>
              {['#','PERIOD START','PERIOD END','FWD RATE','DF','\u03C4','VOL (bp)','PV'].map((h, i) => (
                <th key={h} style={{
                  padding: '5px 8px',
                  textAlign: i < 3 ? 'left' : 'right',
                  color: 'var(--text-dim)',
                  fontSize: 12,
                  fontWeight: 600,
                  letterSpacing: '0.06em',
                  whiteSpace: 'nowrap',
                }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody data-testid="caplet-rows">
            {groups.flatMap((g, gi) => [
              g.name ? (
                <tr key={`g${gi}`} data-testid="caplet-group" style={{ borderTop: gi ? '2px solid var(--border)' : undefined, background: 'var(--bg)' }}>
                  <td colSpan={7} style={{ padding: '5px 8px', fontWeight: 600, color: 'var(--text-dim)', letterSpacing: '0.08em' }}>{g.name}</td>
                  <td style={{ padding: '5px 8px', textAlign: 'right', fontWeight: 600, color: signColor(g.rows.reduce((a, c) => a + Number(c.pv || 0), 0)) }}>{fmtPnl(g.rows.reduce((a, c) => a + Number(c.pv || 0), 0))}</td>
                </tr>
              ) : null,
              ...g.rows.map((cl, i) => (
              <tr key={`${gi}-${i}`} style={{
                borderBottom: '1px solid rgba(255,255,255,0.04)',
                background: i % 2 === 0 ? 'transparent' : 'rgba(255,255,255,0.015)',
              }}>
                <td style={{ padding: '4px 8px', color: 'var(--text-dim)' }}>{cl.period != null ? cl.period : i + 1}</td>
                <td style={{ padding: '4px 8px', color: 'var(--text-dim)' }}>
                  {cl.start_date ? fmtDate(cl.start_date) : (cl.expiry_y || 0).toFixed(4) + 'Y'}
                </td>
                <td style={{ padding: '4px 8px', color: 'var(--text-dim)' }}>
                  {cl.end_date ? fmtDate(cl.end_date) : '\u2014'}
                </td>
                <td style={{ padding: '4px 8px', textAlign: 'right', color: 'var(--blue)' }}>
                  {(cl.forward || 0).toFixed(4)}%
                </td>
                <td style={{ padding: '4px 8px', textAlign: 'right', color: 'var(--text-dim)' }}>
                  {(cl.df || 0).toFixed(5)}
                </td>
                <td style={{ padding: '4px 8px', textAlign: 'right', color: 'var(--text-dim)' }}>
                  {(cl.tau || 0).toFixed(5)}
                </td>
                <td style={{ padding: '4px 8px', textAlign: 'right', color: 'var(--amber)', fontWeight: 600 }}>
                  {(cl.vol_bp || volBp || 0).toFixed(1)}
                </td>
                <td style={{
                  padding: '4px 8px',
                  textAlign: 'right',
                  color: signColor(cl.pv),
                  fontWeight: 600,
                }}>{fmtPnl(cl.pv)}</td>
              </tr>
              )),
            ])}
            <tr style={{
              borderTop: '2px solid var(--border)',
              background: 'rgba(255,255,255,0.02)',
            }}>
              <td colSpan={7} style={{
                padding: '5px 8px',
                fontWeight: 700,
                color: 'var(--text-dim)',
                letterSpacing: '0.08em',
              }}>TOTAL</td>
              <td style={{
                padding: '5px 8px',
                textAlign: 'right',
                fontWeight: 700,
                color: signColor(npv),
              }}>{fmtPnl(npv)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div style={{
        fontSize: 12,
        color: 'var(--text-dim)',
        fontFamily: 'var(--mono)',
        padding: '4px 0',
      }}>
        {CCY_CURVE_MAP[ccy] || 'USD_SOFR'} \u00B7 Bachelier Normal \u00B7 ATM fwd = {atmFwd.toFixed(4)}%
      </div>
    </>
  )
}

function SwapCashflowTables({ result, productKey, state }) {
  const ticketCcy = useContext(TicketCcy); const fmtPnl = (v) => inCcy(fmtPnlUsd(v), ticketCcy)
  const legs   = result.legs || []
  const npv    = result.npv
  const ccy    = state.ccy || 'USD'
  const isSwpn = productKey === 'IR_SWAPTION'

  const fixedLeg = legs.find(l => l.leg_type === 'FIXED')
  const floatLeg = legs.find(l => l.leg_type === 'FLOAT')
  const fixedPeriods = fixedLeg ? (fixedLeg.cashflows || []).length : 0
  const floatPeriods = floatLeg ? (floatLeg.cashflows || []).length : 0

  return (
    <>
      {isSwpn && (
        <div style={{
          background: 'rgba(143,193,230,0.05)',
          border: '1px solid rgba(143,193,230,0.2)',
          borderRadius: 2,
          padding: '8px 12px',
          marginBottom: 10,
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 3 }}>
            <span style={{
              fontSize: 12, fontWeight: 700,
              letterSpacing: '0.12em', color: 'var(--blue)',
            }}>{result.exercise ? (result.exercise.outcome === 'EXERCISED' ? 'CASHFLOWS OF THE SWAP DELIVERED' : 'LAPSED') : 'UNDERLYING FORWARD SWAP CASHFLOWS'}</span>
            <span style={{
              fontSize: 12,
              padding: '1px 6px',
              borderRadius: 2,
              background: 'rgba(143,193,230,0.1)',
              border: '1px solid rgba(143,193,230,0.3)',
              color: 'var(--blue)',
            }}>
              {expiryWord(state)}{'\u00D7'}{tenorWords(state) || '5Y'}{' \u00B7 Physical Settlement'}
            </span>
          </div>
          <div style={{ fontSize: 12, color: 'var(--text-dim)' }}>
            {result.exercise
              ? (result.exercise.outcome === 'EXERCISED' ? 'The swaption has been exercised, or is read as exercised (CONFIRM tab): its swap, from our side. ' : 'The swaption has lapsed, or is read as lapsed (CONFIRM tab): nothing is left to pay. ')
              : 'On exercise the swaption delivers the swap below: the legs the ticket books, each valued on its own dates. '}
            {result.underlying_error ? <span data-testid="swaption-underlying-error">{`It could not be valued: ${result.underlying_error}. `}</span> : null}
            {!result.exercise && fixedLeg && floatLeg && Number.isFinite(Number(fixedLeg.pv) + Number(floatLeg.pv))
              ? <span data-testid="swaption-underlying-npv">{'The two legs add to '}<span className="tbw-mono">{fmtPnl(Number(fixedLeg.pv) + Number(floatLeg.pv))}</span>{' today, the value of that swap at the strike: near nothing when the strike is at the money (the option is struck on yearly unadjusted dates, the swap pays after each).'}</span>
              : null}
          </div>
        </div>
      )}

      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(4, 1fr)',
        gap: 6,
        marginBottom: 10,
      }}>
        <CashflowSummaryCard label={isSwpn && !result.exercise ? 'OPTION NPV' : 'NET NPV'}
          value={fmtPnl(npv)}
          colorKey={signKey(npv)} />
        <CashflowSummaryCard label={isSwpn && !result.exercise ? 'FWD FIXED LEG PV' : 'FIXED LEG PV'}
          value={fixedLeg ? fmtPnl(fixedLeg.pv) : '\u2014'}
          colorKey={signKey(fixedLeg?.pv)} />
        <CashflowSummaryCard label={isSwpn && !result.exercise ? 'FWD FLOAT LEG PV' : 'FLOAT LEG PV'}
          value={floatLeg ? fmtPnl(floatLeg.pv) : '\u2014'}
          colorKey={signKey(floatLeg?.pv)} />
        <CashflowSummaryCard label="PERIODS"
          value={fixedPeriods + ' + ' + floatPeriods}
          colorKey="blue" />
      </div>

      {legs.map((leg, li) => (
        <div key={li} style={{ marginBottom: 14 }}>
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: 8,
            padding: '6px 0 4px',
            borderBottom: '1px solid var(--border)',
          }}>
            <span style={{
              fontSize: 12, fontWeight: 700,
              letterSpacing: '0.12em', color: 'var(--text-dim)',
            }}>{leg.leg_type} LEG</span>
            <span style={{
              fontSize: 12, fontWeight: 700,
              padding: '1px 6px',
              borderRadius: 2,
              background: leg.direction === 'PAY' ? 'rgb(var(--down-rgb) / 0.10)' : 'rgb(var(--up-rgb) / 0.10)',
              border: '1px solid ' + (leg.direction === 'PAY' ? 'var(--down)' : 'var(--up)'),
              color: leg.direction === 'PAY' ? 'var(--down)' : 'var(--up)',
            }}>{leg.direction === 'PAY' ? '\u2192 PAY' : '\u2190 RECEIVE'}</span>
          </div>
          <div style={{ overflowX: 'auto' }}>
            <table style={{
              width: '100%',
              borderCollapse: 'collapse',
              minWidth: 680,
              fontFamily: 'var(--mono)',
            }}>
              <thead>
                <tr style={{ background: 'var(--bg)', borderBottom: '1px solid var(--border)' }}>
                  {['PERIOD START','PERIOD END','PAY DATE','DCF','NOTIONAL',
                    leg.leg_type === 'FIXED' ? 'RATE' : 'FWD RATE',
                    'AMOUNT','DF','PV','ZR%'].map((h, i) => (
                    <th key={h} style={{
                      fontSize: 12,
                      color: 'var(--text-dim)',
                      padding: '4px 6px',
                      textAlign: i < 3 ? 'left' : 'right',
                      fontWeight: 600,
                      letterSpacing: '0.07em',
                    }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(leg.cashflows || []).map((cf, ci) => {
                  const pv = cf.pv != null
                    ? cf.pv
                    : (cf.amount * (cf.df || 1) * (leg.direction === 'PAY' ? -1 : 1))
                  const payShifted = cf.payment_date !== cf.period_end
                  return (
                    <tr key={ci} style={{ borderBottom: '1px solid var(--panel)' }}>
                      <td style={{ fontSize: 12, padding: '5px 6px', color: 'var(--text-dim)' }}>{fmtDate(cf.period_start)}</td>
                      <td style={{ fontSize: 12, padding: '5px 6px', color: 'var(--text-dim)' }}>{fmtDate(cf.period_end)}</td>
                      <td style={{
                        fontSize: 12, padding: '5px 6px',
                        color: payShifted ? 'var(--amber)' : 'var(--text-dim)',
                      }}>{fmtDate(cf.payment_date)}</td>
                      <td style={{ fontSize: 12, padding: '5px 6px', textAlign: 'right', color: 'var(--blue)' }}>
                        {cf.dcf != null ? cf.dcf.toFixed(5) : '\u2014'}
                      </td>
                      <td style={{ fontSize: 12, padding: '5px 6px', textAlign: 'right', color: 'var(--text-dim)' }}>
                        {fmtN(cf.notional)}
                      </td>
                      <td style={{ fontSize: 12, padding: '5px 6px', textAlign: 'right', color: 'var(--blue)' }}>
                        {cf.rate != null ? (cf.rate * 100).toFixed(4) + '%' : '\u2014'}
                      </td>
                      <td style={{ fontSize: 12, padding: '5px 6px', textAlign: 'right', color: 'var(--text-hi)' }}>
                        {fmtN(cf.amount)}
                      </td>
                      <td style={{ fontSize: 12, padding: '5px 6px', textAlign: 'right', color: 'var(--text-dim)' }}>
                        {cf.df != null ? cf.df.toFixed(5) : '\u2014'}
                      </td>
                      <td style={{
                        fontSize: 12, padding: '5px 6px', textAlign: 'right',
                        fontWeight: 600,
                        color: signColor(pv),
                      }}>{fmtPnl(pv)}</td>
                      <td style={{ fontSize: 12, padding: '5px 6px', textAlign: 'right', color: 'var(--text-dim)' }}>
                        {cf.zero_rate != null ? (cf.zero_rate * 100).toFixed(3) : '\u2014'}
                      </td>
                    </tr>
                  )
                })}
                <tr style={{
                  borderTop: '2px solid var(--border)',
                  background: 'rgba(255,255,255,0.02)',
                }}>
                  <td colSpan={6} style={{
                    fontSize: 12, fontWeight: 700,
                    color: 'var(--text-dim)',
                    padding: '5px 6px',
                    letterSpacing: '0.08em',
                  }}>TOTAL</td>
                  <td style={{
                    fontSize: 12, fontWeight: 700,
                    padding: '5px 6px',
                    textAlign: 'right',
                    color: 'var(--text-hi)',
                  }}>
                    {fmtN((leg.cashflows || []).reduce((s, cf) => s + (cf.amount || 0), 0))}
                  </td>
                  <td />
                  <td style={{
                    fontSize: 12, fontWeight: 700,
                    padding: '5px 6px',
                    textAlign: 'right',
                    color: signColor(leg.pv),
                  }}>{fmtPnl(leg.pv)}</td>
                  <td />
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      ))}

      <div style={{
        fontSize: 12,
        color: 'var(--text-dim)',
        fontFamily: 'var(--mono)',
        padding: '4px 0',
      }}>
        {/* which curve, where it came from and of what day, then the day the trade is valued on: the line read
            "USD_SOFR · db-snapshot · <today>", today being the valuation date, beside a scenario tab that said the
            curve was saved two weeks before */}
        <span data-testid="cf-curve-line">
        {CCY_CURVE_MAP[ccy] || 'USD_SOFR'}
        {result.curve_mode ? ' \u00B7 ' + (result.curve_mode === 'db-snapshot' ? 'stored curve' : result.curve_mode === 'bootstrapped' ? 'the quotes on this ticket' : result.curve_mode) : ''}
        {(() => { const c = (result.staleness?.curves || []).find(x => x.curve_id === (CCY_CURVE_MAP[ccy] || 'USD_SOFR')) || (result.staleness?.curves || [])[0]; return c?.snapshot_date ? ' saved ' + c.snapshot_date : '' })()}
        {result.valuation_date ? ' \u00B7 valued on ' + result.valuation_date : ''}
        </span>
        {' \u00B7 amber = pay date shifted by calendar'}
      </div>
    </>
  )
}

// Synthesize forward-swap cashflow rows from the /api/price/swaption response
// (Patch 19d). The backend already returns forward_rate, payment_dates, and
// coupon_dfs — we build the displayed legs directly from that.

export function CashflowsPanel({ result, productKey, state }) {
  if (!result) {
    return (
      <div style={{
        padding: '80px 40px',
        textAlign: 'center',
        color: 'var(--text-mute)',
        fontSize: 12,
        letterSpacing: '0.08em',
        fontStyle: 'italic',
      }}>
        {'\u2014 price the trade first to view cashflow schedule \u2014'}
      </div>
    )
  }

  // The caplet table needs the preview pricers' caplet strip. A booked cap
  // repriced through /price comes back as its OPT-1 leg with CAPLET /
  // FLOORLET cashflows, which the leg tables show.
  const hasCaplets = !!(result.caplets || result.cap?.caplets)
  const isCapLike = hasCaplets || (
    (productKey === 'RATES_CAP' || productKey === 'RATES_FLOOR' || productKey === 'RATES_COLLAR')
    && !(result.legs && result.legs.length))

  // A swaption's legs are the swap it delivers, valued by the leg pricer (TradeWindow handlePrice; a stored one's
  // from its record). With none there is nothing to show: no table is made up here.
  const effectiveResult = result

  return (
    <div style={{ padding: '12px 16px' }}>
      {isCapLike
        ? <CapletTable result={effectiveResult} ccy={state.ccy || 'USD'} />
        : <SwapCashflowTables result={effectiveResult} productKey={productKey} state={state} />
      }
    </div>
  )
}
