// What the EVIDENCE page reads from its data, apart from the drawing.
import data from './evidence.json'

export const KIND_LABEL = { BENCHMARKED: 'BENCHMARKED', REPLICATED: 'REPLICATED', BY_HAND: 'BY HAND', NOT_COVERED: 'NOT YET CHECKED' }
export const KIND_ORDER = ['BENCHMARKED', 'REPLICATED', 'BY_HAND', 'NOT_COVERED']
export const LEVEL_LABEL = { PROVEN: 'PROVEN', CLOSED_FORM_CHECK: 'CLOSED-FORM CHECK', BENCHMARKED: 'BENCHMARKED', MODEL_ASSUMPTION: 'MODEL ASSUMPTION' }

// a measure's name where a cell is too narrow for a word (a phone's matrix)
export const MEASURE_SHORT = { npv: 'NPV', risk: 'RISK', exposure: 'EXP', 'cva-dva': 'CVA', funding: 'FCA', kva: 'KVA', mva: 'MVA', colva: 'COLVA' }
export const REPO = 'https://github.com/MikoDevedzic/rijeka'
export const fileUrl = (path) => `${REPO}/blob/main/${path}`
export const fileName = (path) => path.split('/').pop()
export const METHODOLOGY_PDF = '/methodology/rijeka_methodology.pdf'

export const cellOf = (product, measure) => data.cells.find(c => c.product === product && c.measure === measure)
// the kinds the legend shows: a kind no figure has is left out (there is none with nothing since 16 December 2026)
export const kindsShown = (counts) => KIND_ORDER.filter(k => counts[k] > 0)
export const countByKind = () => Object.fromEntries(KIND_ORDER.map(k => [k, data.cells.filter(c => c.kind === k).length]))
// A figure as the run gave it: small differences in exponent form, the rest with separators.
export const figure = (x) => {
  if (typeof x !== 'number' || !Number.isFinite(x)) return '—'
  if (x === 0) return '0'
  const a = Math.abs(x)
  const s = a < 1e-3 || a >= 1e9 ? a.toExponential(2) : a.toLocaleString('en-US', { maximumSignificantDigits: 6 })
  return x < 0 ? `\u2212${s}` : s      // a minus sign, not a hyphen (docs/design.md)
}

// How much of its tolerance a measurement uses. A tolerance of nothing is used wholly by any difference at all.
export const used = (m) => (m.tolerance > 0 ? Math.abs(m.difference) / m.tolerance : (m.difference === 0 ? 0 : Infinity))
// The measurement a card names: one outside its tolerance if there is one, otherwise the one nearest its tolerance.
export const named = (ms) => (ms || []).reduce((w, m) => {
  if (w === null) return m
  if (m.passed !== w.passed) return m.passed ? w : m
  return used(m) > used(w) ? m : w
}, null)
