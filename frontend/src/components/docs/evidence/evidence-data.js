// What the EVIDENCE page reads from its data, apart from the drawing.
import data from './evidence.json'

export const KIND_LABEL = { BENCHMARKED: 'BENCHMARKED', REPLICATED: 'REPLICATED', BY_HAND: 'BY HAND', NOT_COVERED: 'NOT COVERED' }
export const KIND_ORDER = ['BENCHMARKED', 'REPLICATED', 'BY_HAND', 'NOT_COVERED']
export const LEVEL_LABEL = { PROVEN: 'PROVEN', CLOSED_FORM_CHECK: 'CLOSED-FORM CHECK', BENCHMARKED: 'BENCHMARKED', MODEL_ASSUMPTION: 'MODEL ASSUMPTION' }

export const cellOf = (product, measure) => data.cells.find(c => c.product === product && c.measure === measure)
export const countByKind = () => Object.fromEntries(KIND_ORDER.map(k => [k, data.cells.filter(c => c.kind === k).length]))
// A figure as the run gave it: small differences in exponent form, the rest with separators.
export const figure = (x) => {
  if (typeof x !== 'number' || !Number.isFinite(x)) return '—'
  if (x === 0) return '0'
  const a = Math.abs(x)
  return a < 1e-3 || a >= 1e9 ? x.toExponential(2) : x.toLocaleString('en-US', { maximumSignificantDigits: 6 })
}
