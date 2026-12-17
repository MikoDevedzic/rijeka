import { describe, it, expect } from 'vitest'
import { canRecordExercise, exerciseParts } from './exercise'

const line = (s) => exerciseParts(s).map(([t]) => t).join('')
const x = (o) => ({ outcome: 'EXERCISED', on: '2026-12-14', recorded: false, worth_to_holder: 120000.4, ...o })

describe('a swaption’s exercise on the ticket', () => {
  it('is offered on an open swaption and nothing else', () => {
    expect(canRecordExercise({ instrument_type: 'IR_SWAPTION', status: 'CONFIRMED' })).toBe(true)
    expect(canRecordExercise({ instrument_type: 'IR_SWAPTION', status: 'CANCELLED' })).toBe(false)
    expect(canRecordExercise({ instrument_type: 'IR_SWAP', status: 'CONFIRMED' })).toBe(false)
    expect(canRecordExercise(null)).toBe(false)
  })
  it('says what it is read as, on whose word, and who decides', () => {
    expect(line({ exercise: x(), side: 'SOLD' })).toBe('Exercise not recorded. On 2026-12-14 the swap was worth USD 120,000 to the holder, so it is read as exercised until you say what the buyer did')
    expect(line({ exercise: x({ outcome: 'LAPSED', worth_to_holder: -5000 }), side: 'BOUGHT', ccy: 'EUR' })).toContain('worth minus EUR 5,000 to the holder, so it is read as lapsed until you say what we did')
    expect(line({ exercise: x({ outcome: 'LAPSED', worth_to_holder: null }) })).toContain('No market is saved for 2026-12-14')
    expect(line({ exercise: x({ recorded: true }), side: 'SOLD' })).toBe('Exercised by the buyer on 2026-12-14: valued as the swap delivered')
    expect(line({ exercise: x({ recorded: true, outcome: 'LAPSED' }) })).toBe('Lapsed on 2026-12-14: nothing is outstanding')
    expect(line({ exercise: null, come: ['2026-06-14', '2026-12-14'] })).toContain('the last 2026-12-14: still an option')
  })
})
