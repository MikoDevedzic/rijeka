import { describe, expect, it } from 'vitest'
import data from './evidence.json'
import { KIND_LABEL, KIND_ORDER, cellOf, countByKind, figure } from './evidence-data'

describe('the evidence page\'s data', () => {
  it('has one cell for each product and measure, each with a kind the page can name and its limits', () => {
    expect(data.cells).toHaveLength(data.products.length * data.measures.length)
    for (const p of data.products) for (const m of data.measures) {
      const c = cellOf(p.id, m.id)
      expect(c, `${p.id}/${m.id}`).toBeTruthy()
      expect(KIND_LABEL[c.kind]).toBeTruthy()
      expect(c.limits.trim().length).toBeGreaterThan(0)
    }
  })
  it('counts every cell once, and a cell with no evidence is not covered', () => {
    const n = countByKind()
    expect(KIND_ORDER.reduce((s, k) => s + n[k], 0)).toBe(data.cells.length)
    for (const c of data.cells) {
      const empty = !c.reference.length && !c.replication.length && !c.by_hand.length
      expect(c.kind === 'NOT_COVERED').toBe(empty)
    }
  })
  it('names a card on a cell only when the card exists, and every card has a run entry', () => {
    const ids = new Set(data.cards.map(c => c.id))
    for (const c of data.cells) for (const id of c.cards) expect(ids.has(id)).toBe(true)
    for (const c of data.cards) expect(data.runs[c.id]?.state).toMatch(/^(READY|HELD)$/)
  })
  it('sets a figure so that a tiny difference is not shown as nothing', () => {
    expect(figure(0)).toBe('0')
    expect(figure(2.79e-12)).toBe('2.79e-12')
    expect(figure(1234.5678)).toBe('1,234.57')
    expect(figure(NaN)).toBe('—')
    expect(figure(undefined)).toBe('—')
  })
})
