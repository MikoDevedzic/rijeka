import { describe, it, expect } from 'vitest'
import { EXPIRY_DATE, EXPIRY_TENORS, EXPIRY_Y, CAPFLOOR_DEFAULTS, capStrike, capVol, daysBetween, offWeekend, swaptionExpiry, swaptionUnderlying, swaptionExerciseDates, exerciseYears, swaptionVol, volSourceWords,
         TENOR_CHOICES, TENOR_CUSTOM, TENOR_Y, CALENDARS, calendarParts, calendarWords, calendarShort, calendarChoices, dateSpan, tenorOfDates, spanWords, tenorWords, tenorYears, swaptionDatesProblem,
         ROLL_CHOICES, scheduleTerms, scheduleLegTerms, scheduleTradeTerms, scheduleState, scheduleWords } from './product-defaults'

// 18 November 2026 is a Wednesday.
const NEW = { valDate: '2026-11-18', tradeDate: '2026-11-18', structure: 'EUROPEAN' }

describe('a swaption\'s expiry on the ticket', () => {
  it('lists tenors to ten years', () => {
    expect(EXPIRY_TENORS).toEqual(['1M', '3M', '6M', '9M', '1Y', '2Y', '3Y', '4Y', '5Y', '7Y', '10Y'])
    expect(EXPIRY_TENORS.map(t => EXPIRY_Y[t])).toEqual([1 / 12, 0.25, 0.5, 0.75, 1, 2, 3, 4, 5, 7, 10])
  })

  it('a tenor is that many calendar months from the valuation date, not a count of days', () => {
    const three = swaptionExpiry({ ...NEW, expiry: '3M' })
    expect(three).toMatchObject({ tenor: '3M', date: '2027-02-18', custom: false, rolledFrom: null, shiftDays: 92 })   // 91 days on was the 17th
    expect(three.years).toBeCloseTo(92 / 365, 12)
    expect(swaptionExpiry({ ...NEW, expiry: '6M' }).date).toBe('2027-05-18')
    expect(swaptionExpiry({ ...NEW, expiry: '10Y' })).toMatchObject({ date: '2036-11-18', shiftDays: 3653 })
    expect(swaptionExpiry({ ...NEW }), 'untouched: the default, a year of 365 days').toMatchObject({ tenor: '1Y', date: '2027-11-18', years: 1 })
  })

  it('a tenor that lands on a weekend is rolled, and says from where; the month is not left', () => {
    // 18 December 2027 is a Saturday: the Monday after
    expect(swaptionExpiry({ ...NEW, valDate: '2026-12-18', expiry: '1Y' })).toMatchObject({ date: '2027-12-20', rolledFrom: '2027-12-18', rolledWhy: 'Saturday' })
    // 31 July 2027 is a Saturday and the Monday after is in August: the Friday before
    expect(offWeekend('2027-07-31')).toBe('2027-07-30')
    expect(offWeekend('2027-08-01')).toBe('2027-08-02')                // a Sunday
    expect(offWeekend('2027-08-04')).toBe('2027-08-04')                // a Wednesday is left alone
  })

  it('a typed date is the expiry as typed: no tenor, the option\'s time and the underlying\'s shift from the days', () => {
    const ex = swaptionExpiry({ ...NEW, expiry: EXPIRY_DATE, expiryDate: '2027-03-15' })
    expect(ex).toMatchObject({ tenor: null, date: '2027-03-15', custom: true, rolledFrom: null, shiftDays: 117 })
    expect(ex.years).toBeCloseTo(117 / 365, 12)
    // the same date reached by its tenor prices on the same time: one rule for both ways in
    const byTenor = swaptionExpiry({ ...NEW, expiry: '3M' }), byDate = swaptionExpiry({ ...NEW, expiry: EXPIRY_DATE, expiryDate: '2027-02-18' })
    expect(byDate.years).toBe(byTenor.years)
    expect(byDate.shiftDays).toBe(byTenor.shiftDays)
  })

  it('a Bermudan takes any expiry and any dates, on the time a European of the same date has', () => {
    const eu = swaptionExpiry({ ...NEW, expiry: EXPIRY_DATE, expiryDate: '2028-10-30' }), berm = swaptionExpiry({ ...NEW, structure: 'BERMUDAN', expiry: EXPIRY_DATE, expiryDate: '2028-10-30' })
    expect(berm).toEqual(eu)
  })

  it('a Bermudan\'s dates are the expiry and each anniversary that leaves a year: the engine\'s rule', () => {
    // the cases of backend/tests/test_bermudan_paths.py
    const t = { structure: 'BERMUDAN', valDate: '2026-12-14', tradeDate: '2026-12-14', effDate: '2026-12-16', matDate: '2031-12-16', expiry: EXPIRY_DATE, expiryDate: '2027-12-14' }
    expect(swaptionUnderlying(t)).toEqual({ start: '2027-12-16', end: '2032-12-16' })
    const dates = swaptionExerciseDates(t)
    expect(dates).toEqual(['2027-12-14', '2028-12-14', '2029-12-14', '2030-12-13', '2031-12-12'])
    expect(swaptionExerciseDates({ ...t, matDate: '2027-12-16' })).toEqual(['2027-12-14'])                // one year of swap: one date
    expect(swaptionExerciseDates({ ...t, structure: 'EUROPEAN' })).toEqual([])
    // booked as years from the trade date, and read back to the day; booked with none, the expiry alone
    const booked = { ...t, readOnly: true, expiryDate: '2027-12-14', exerciseScheduleY: exerciseYears(dates, '2026-12-14') }
    expect(swaptionExerciseDates(booked)).toEqual(dates)
    expect(swaptionExerciseDates({ ...booked, exerciseScheduleY: undefined })).toEqual(['2027-12-14'])
    // past its first date it is an option still, until the last
    expect(swaptionExpiry({ ...booked, valDate: '2029-01-10' }).expired).toBe(false)
    expect(swaptionExpiry({ ...booked, valDate: '2031-12-12' }).expired).toBe(true)
  })

  it('a booked trade keeps the date it was booked with and shows the time it has left', () => {
    // booked on 2 November 2026 under the earlier rule (365 days on), opened on 18 May 2027
    const seen = swaptionExpiry({ readOnly: true, tradeDate: '2026-11-02', valDate: '2027-05-18', expiry: '1Y', expiryDate: '2027-11-02', structure: 'EUROPEAN' })
    expect(seen).toMatchObject({ tenor: '1Y', date: '2027-11-02', custom: false, shiftDays: 365 })                // the legs stay where they were booked
    expect(seen.years).toBeCloseTo(daysBetween('2027-05-18', '2027-11-02') / 365, 12)                          // 168 days, not a year
    expect(seen).toMatchObject({ expired: false, problem: null })
    // past its expiry it is the swap it delivered: flagged, so the ticket prices no option; not a problem to refuse
    expect(swaptionExpiry({ readOnly: true, tradeDate: '2026-11-02', valDate: '2028-01-10', expiry: '1Y', expiryDate: '2027-11-02' })).toMatchObject({ expired: true, problem: null })
    // booked on a typed date
    expect(swaptionExpiry({ readOnly: true, tradeDate: '2026-11-18', valDate: '2026-11-18', expiry: EXPIRY_DATE, expiryDate: '2027-03-15' })).toMatchObject({ tenor: null, custom: true, date: '2027-03-15', shiftDays: 117 })
  })

  it('a new ticket refuses an expiry that is not after the valuation date, in words', () => {
    for (const d of ['2026-10-01', '2026-11-18']) {
      const ex = swaptionExpiry({ ...NEW, expiry: EXPIRY_DATE, expiryDate: d })
      expect(ex.expired).toBe(true)
      expect(ex.problem).toBe(`The expiry ${d} is not after the valuation date 2026-11-18: type a later date or choose a tenor.`)
    }
    expect(swaptionExpiry({ ...NEW, expiry: EXPIRY_DATE, expiryDate: '2026-11-19' })).toMatchObject({ expired: false, problem: null })
    expect(swaptionExpiry({ ...NEW, expiry: '1M' }).problem).toBeNull()
  })

  it('with no valuation date yet it answers the tenor\'s own figures and no date', () => {
    expect(swaptionExpiry({ expiry: '2Y' })).toMatchObject({ tenor: '2Y', date: null, years: 2, shiftDays: 731 })
  })

  it('the swap it delivers into starts after the expiry and runs its whole tenor by the calendar', () => {
    const spot = { effDate: '2026-11-20', matDate: '2031-11-20' }
    // 1Y on 18 November 2026: 365 days on. Both dates moved by 365 days gave an end of 19 November 2032 (a leap day inside)
    expect(swaptionUnderlying({ ...NEW, ...spot, expiry: '1Y' })).toEqual({ start: '2027-11-20', end: '2032-11-20' })
    expect(swaptionUnderlying({ ...NEW, ...spot, expiry: EXPIRY_DATE, expiryDate: '2027-03-15' })).toEqual({ start: '2027-03-17', end: '2032-03-17' })
    // a booked trade shows the dates its own legs carry, whichever rule booked them
    const bookedTrade = { readOnly: true, tradeDate: '2026-11-18', valDate: '2027-01-05', ...spot, expiry: '1Y', expiryDate: '2027-11-18' }
    expect(swaptionUnderlying({ ...bookedTrade, underStart: '2027-11-20', underEnd: '2032-11-20' })).toEqual({ start: '2027-11-20', end: '2032-11-20' })   // booked since 0.56.0
    expect(swaptionUnderlying({ ...bookedTrade, underStart: '2027-11-20', underEnd: '2032-11-19' })).toEqual({ start: '2027-11-20', end: '2032-11-19' })   // booked before it
    // its legs not at hand: the older rule, which every earlier booking followed
    expect(swaptionUnderlying(bookedTrade)).toEqual({ start: '2027-11-20', end: '2032-11-19' })
    expect(swaptionUnderlying({ ...NEW, expiry: '1Y' })).toEqual({ start: null, end: null })          // the schedule dates have not arrived
  })
})

describe('a swaption\'s vol on the ticket', () => {
  const surface = { vol_bp: 94.9, tier: 'QUOTED', point: '1Yx5Y', asof: '2026-11-18', currency: 'USD' }
  it('untouched, the ticket shows the surface\'s and sends none: the engine reads the market for the option on the ticket', () => {
    expect(swaptionVol({ volDefault: surface })).toEqual({ bp: null, typed: false, shown: 94.9, problem: null })
    expect(swaptionVol({ volBp: '', volDefault: surface })).toMatchObject({ bp: null, shown: 94.9 })
    expect(swaptionVol({})).toEqual({ bp: null, typed: false, shown: null, problem: null })          // the surface has not answered yet
  })
  it('a typed vol is the vol', () => {
    expect(swaptionVol({ volBp: '80', volDefault: surface })).toEqual({ bp: 80, typed: true, shown: null, problem: null })
    expect(swaptionVol({ volBp: ' 1,250.5 ' }).bp).toBe(1250.5)
    expect(swaptionVol({ volBp: '5000' }).typed).toBe(true)
  })
  it('what is not a vol is refused in words, never quietly replaced by the surface\'s', () => {
    for (const bad of ['abc', '0', '-5', '5000.01', '1e9']) {
      const v = swaptionVol({ volBp: bad, volDefault: surface })
      expect(v, bad).toMatchObject({ bp: null, typed: false })
      expect(v.problem, bad).toContain('is not a normal vol in basis points (above zero, at most 5,000)')
    }
  })
  it('says in a few words where an untouched vol comes from', () => {
    expect(volSourceWords(surface)).toBe('surface 1Y×5Y · 2026-11-18')
    expect(volSourceWords({ ...surface, tier: 'INTERP', point: '1Y-2Yx5Y' })).toBe('between 1Y–2Y×5Y · 2026-11-18')
    expect(volSourceWords({ ...surface, tier: 'INTERP', point: '1Yx5Y', held: true })).toBe('held at the edge, 1Y×5Y · 2026-11-18')
    expect(volSourceWords({ vol_bp: 85, tier: 'DEFAULT', point: null, asof: null, currency: 'EUR' })).toBe('desk default · no EUR swaption surface')
    expect(volSourceWords(null)).toBe('from the swaption surface')
  })
})

describe('a cap\'s, a floor\'s and a collar\'s strike and vol on the ticket', () => {
  it('opens with no strike and no vol of its own: no rate is typed into the ticket for the trader', () => {
    expect(CAPFLOOR_DEFAULTS).toMatchObject({ capRate: '', floorRate: '', volOverride: '' })
  })
  it('a blank strike is none (at the money, the engine\'s to strike); a typed one is that rate as a decimal', () => {
    expect(capStrike('')).toEqual({ dec: null, blank: true, problem: null })
    expect(capStrike(undefined).blank).toBe(true)
    expect(capStrike('4.5').dec).toBeCloseTo(0.045, 12)
    expect(capStrike(' 3.75% ').dec).toBeCloseTo(0.0375, 12)
    expect(capStrike('0')).toEqual({ dec: 0, blank: false, problem: null })                 // a 0 % floor is a strike
    expect(capStrike('-0.25').dec).toBeCloseTo(-0.0025, 12)
  })
  it('text that is not a rate is a problem said in words, never 0 %', () => {
    for (const bad of ['abc', '4,5x', '450', '1e9']) {
      const k = capStrike(bad, 'cap rate')
      expect(k, bad).toMatchObject({ dec: null, blank: false })
      expect(k.problem, bad).toContain('is not a rate in percent')
      expect(k.problem, bad).toContain('The cap rate')
    }
  })
  it('a typed vol is the vol; blank is the surface\'s; anything else is refused in words', () => {
    expect(capVol({})).toEqual({ bp: null, problem: null })
    expect(capVol({ volOverride: ' 1,250.5 ' })).toEqual({ bp: 1250.5, problem: null })
    for (const bad of ['abc', '0', '-5', '5000.01']) expect(capVol({ volOverride: bad }).problem, bad).toContain('is not a normal vol in basis points')
  })
})


describe('the tenor the ticket\'s two dates make', () => {
  it('is a tenor only when the maturity is exactly that tenor after the effective date', () => {
    expect(tenorOfDates('2026-11-20', '2031-11-20')).toBe('5Y')
    expect(tenorOfDates('2026-11-20', '2026-12-20')).toBe('1M')
    expect(tenorOfDates('2026-11-20', '2056-11-20')).toBe('30Y')
    expect(tenorOfDates('2026-11-20', '2031-11-21')).toBe(TENOR_CUSTOM)   // a day over
    expect(tenorOfDates('2026-11-20', '2031-11-19')).toBe(TENOR_CUSTOM)   // a day short
    expect(tenorOfDates('2026-11-20', '2031-06-20')).toBe(TENOR_CUSTOM)   // four years and seven months
    expect(tenorOfDates('2026-11-20', '2030-11-20')).toBe('4Y')           // a whole tenor the list does not offer is still that tenor
    expect(tenorOfDates('2026-11-20', '2028-05-20')).toBe('18M')
    expect(tenorOfDates('2026-11-20', '2026-11-27')).toBe(TENOR_CUSTOM)   // a week is days, not a tenor of months
  })
  it('follows the month\'s last day the way the API makes a tenor\'s maturity', () => {
    expect(tenorOfDates('2027-01-31', '2027-02-28')).toBe('1M')           // 31 January plus a month
    expect(tenorOfDates('2028-02-29', '2029-02-28')).toBe('1Y')           // a leap day plus a year
    expect(tenorOfDates('2027-01-31', '2027-03-01')).toBe(TENOR_CUSTOM)
  })
  it('cannot say without two dates in order', () => {
    for (const [a, b] of [[null, '2031-11-20'], ['2026-11-20', ''], ['2026-11-20', '2026-11-20'], ['2031-11-20', '2026-11-20'], ['20 Nov', '2031-11-20']])
      expect(tenorOfDates(a, b), `${a} ${b}`).toBeNull()
  })
  it('every offered tenor is whole months', () => {
    for (const t of TENOR_CHOICES) expect(Number.isInteger(Math.round(TENOR_Y[t] * 12 * 1e9) / 1e9), t).toBe(true)
  })
  it('measures the dates as whole months and the days over', () => {
    expect(dateSpan('2026-11-20', '2031-06-20')).toEqual({ months: 55, days: 0 })
    expect(dateSpan('2026-11-20', '2031-07-02')).toEqual({ months: 55, days: 12 })
    expect(dateSpan('2026-11-20', '2026-12-05')).toEqual({ months: 0, days: 15 })
    expect(dateSpan('2027-01-31', '2027-03-01')).toEqual({ months: 1, days: 1 })
    expect(spanWords({ months: 55, days: 12 })).toBe('4Y 7M 12D')
    expect(spanWords({ months: 18, days: 0 })).toBe('1Y 6M')
    expect(spanWords({ months: 0, days: 45 })).toBe('45D')
  })
  it('reads as the tenor, or CUSTOM with the length of the dates', () => {
    expect(tenorWords({ tenor: '5Y', effDate: '2026-11-20', matDate: '2031-11-20' })).toBe('5Y')
    expect(tenorWords({ tenor: TENOR_CUSTOM, effDate: '2026-11-20', matDate: '2031-07-02' })).toBe('CUSTOM \u00B7 4Y 7M 12D')
    expect(tenorWords({ tenor: TENOR_CUSTOM })).toBe('CUSTOM')
  })
  it('gives the vol surface the tenor\'s years, or the length of the dates', () => {
    expect(tenorYears({ tenor: '7Y', effDate: '2026-11-20', matDate: '2031-07-02' })).toBe(7)          // a tenor is its own years
    expect(tenorYears({ tenor: TENOR_CUSTOM, effDate: '2026-11-20', matDate: '2031-06-20' })).toBeCloseTo(55 / 12, 12)
    expect(tenorYears({ tenor: TENOR_CUSTOM, effDate: '2026-11-20', matDate: '2031-07-02' })).toBeCloseTo(55 / 12 + 12 / 365, 12)
    expect(tenorYears({ tenor: TENOR_CUSTOM })).toBe(5)
  })
  it('a swaption delivers a swap as long as the dates, days included', () => {
    const typed = { ...NEW, effDate: '2026-11-20', matDate: '2031-07-02', tenor: TENOR_CUSTOM, expiry: '1Y' }
    expect(swaptionUnderlying(typed)).toEqual({ start: '2027-11-20', end: '2032-07-02' })
    expect(swaptionUnderlying({ ...typed, matDate: '2026-11-20' })).toEqual({ start: '2027-11-20', end: null })
  })
})

describe('a leg\'s calendar of one centre or several', () => {
  it('reads the centres a value names, however it is spaced', () => {
    expect(calendarParts('NEW_YORK')).toEqual(['NEW_YORK'])
    expect(calendarParts('NEW_YORK+LONDON')).toEqual(['NEW_YORK', 'LONDON'])
    expect(calendarParts(' new york + london ')).toEqual(['NEW_YORK', 'LONDON'])
    expect(calendarParts(null)).toEqual([])
    expect(calendarWords('NEW_YORK+LONDON')).toBe('NEW_YORK + LONDON')
  })
  it('offers each centre, and the held value with one more', () => {
    const one = calendarChoices('NEW_YORK')
    expect(one.filter(c => !c.group).map(c => c.value)).toEqual(CALENDARS)
    expect(one.filter(c => c.group === 'ADD').map(c => c.value)).toEqual(CALENDARS.filter(c => c !== 'NEW_YORK').map(c => `NEW_YORK+${c}`))
    expect(one.map(c => c.label).slice(0, 3)).toEqual(['NY', 'LON', 'TGT'])                           // one spelling in the field: short
    expect(one.find(c => c.value === 'NEW_YORK+LONDON').label).toBe('NY + LON')
    const two = calendarChoices('NEW_YORK+LONDON')
    expect(two.filter(c => !c.group).map(c => c.value)).toEqual([...CALENDARS, 'NEW_YORK+LONDON'])   // the value it holds is among them
    expect(two.find(c => c.value === 'NEW_YORK+LONDON').label).toBe('NY + LON')                      // short, so the field does not cut it off
    expect(calendarShort('NEW_YORK+LONDON+TARGET')).toBe('NY + LON + TGT')
    expect(calendarShort('NEW_YORK')).toBe('NY')
    expect(calendarShort('OSLO')).toBe('OSLO')
    expect(two.find(c => c.value === 'NEW_YORK+LONDON+TARGET').label).toBe('NY + LON + TGT')
    expect(two.some(c => c.value.split('+').filter(x => x === 'LONDON').length > 1)).toBe(false)     // no centre twice
  })
  it('stops at three centres', () => {
    expect(calendarChoices('NEW_YORK+LONDON+TARGET').filter(c => c.group === 'ADD')).toEqual([])
  })
  it('keeps a booked value the list does not know', () => {
    expect(calendarChoices('OSLO').filter(c => !c.group).map(c => c.value)).toContain('OSLO')
  })
})

describe('what stops a swaption being priced on the ticket\'s dates', () => {
  const ok = { ...NEW, effDate: '2026-11-20', matDate: '2031-11-20', tenor: '5Y', expiry: '1Y' }
  it('nothing, on a tenor or on dates of any length', () => {
    expect(swaptionDatesProblem(ok)).toBeNull()
    expect(swaptionDatesProblem({ ...ok, matDate: '2031-07-02', tenor: TENOR_CUSTOM })).toBeNull()
  })
  it('dates that are not in order, or not there yet', () => {
    expect(swaptionDatesProblem({ ...ok, matDate: '2026-11-01', tenor: TENOR_CUSTOM })).toContain('The maturity date 2026-11-01 is not after the effective date 2026-11-20')
    expect(swaptionDatesProblem({ ...ok, effDate: null, matDate: null })).toContain('still loading')
  })
  it('nothing for a Bermudan on dates that are no tenor\'s', () => {
    expect(swaptionDatesProblem({ ...ok, structure: 'BERMUDAN', matDate: '2031-07-02', tenor: TENOR_CUSTOM })).toBeNull()
  })
})

describe("the schedule's own terms on a swap (0.68.0)", () => {
  it('a ticket that sets none sends and books what it did before', () => {
    expect(scheduleTerms({})).toEqual({ stub_type: 'SHORT_FRONT', accrual_bdc: null, roll_convention: null })
    expect(scheduleLegTerms({})).toEqual({})
    expect(scheduleTradeTerms({ productKey: 'IR_SWAP' })).toEqual({})
  })
  it('carries the roll day, the stub and the accrual convention in the spellings the API reads', () => {
    const state = { productKey: 'IR_SWAP', rollConv: '15', stubType: 'LONG_FRONT', accrualBdc: 'MOD_FOLLOWING' }
    expect(scheduleTerms(state)).toEqual({ stub_type: 'LONG_FRONT', accrual_bdc: 'MOD_FOLLOWING', roll_convention: '15' })
    expect(scheduleLegTerms(state)).toEqual({ accrual_bdc: 'MOD_FOLLOWING', roll_convention: '15' })
    expect(scheduleTradeTerms(state)).toEqual({ stub_type: 'LONG_FRONT', accrual_bdc: 'MOD_FOLLOWING', roll_convention: '15' })
    expect(scheduleTerms({ rollConv: 'EOM' }).roll_convention).toBe('EOM')
    expect(scheduleTerms({ rollConv: 'IMM' }).roll_convention).toBe('IMM')
  })
  it('a value the fields do not offer is the default, not sent as typed', () => {
    expect(scheduleTerms({ rollConv: '31', stubType: 'BOTH', accrualBdc: 'NEAREST' })).toEqual({ stub_type: 'SHORT_FRONT', accrual_bdc: null, roll_convention: null })
  })
  it('only a swap opens them: another product is on the defaults whatever its state holds', () => {
    const left = { rollConv: '15', stubType: 'LONG_FRONT', accrualBdc: 'FOLLOWING' }
    for (const productKey of ['IR_SWAPTION', 'RATES_CAP', 'RATES_FLOOR', 'RATES_COLLAR']) {
      expect(scheduleTerms({ ...left, productKey })).toEqual({ stub_type: 'SHORT_FRONT', accrual_bdc: null, roll_convention: null })
      expect(scheduleTradeTerms({ ...left, productKey })).toEqual({})
    }
  })
  it('lists the days 1 to 30, the month end and IMM after the dates\' own day', () => {
    expect(ROLL_CHOICES.map(c => c.value)).toEqual(['', ...Array.from({ length: 30 }, (_, i) => String(i + 1)), 'EOM', 'IMM'])
  })
  it('reads them back from a stored swap: the trade\'s terms first, then its legs', () => {
    expect(scheduleState({}, [])).toEqual({ stubType: 'SHORT_FRONT', accrualBdc: 'UNADJUSTED', rollConv: '' })
    expect(scheduleState({ stub_type: 'LONG_BACK', accrual_bdc: 'FOLLOWING', roll_convention: 'EOM' }, []))
      .toEqual({ stubType: 'LONG_BACK', accrualBdc: 'FOLLOWING', rollConv: 'EOM' })
    expect(scheduleState({}, [{ stub_type: 'LONG_FRONT', terms: {} }, { stub_type: 'LONG_FRONT', terms: { accrual_bdc: 'MOD_FOLLOWING', roll_convention: '15' } }]))
      .toEqual({ stubType: 'LONG_FRONT', accrualBdc: 'MOD_FOLLOWING', rollConv: '15' })
  })
  it('says them in words for the DETAILS tab', () => {
    expect(scheduleWords({})).toBe("ROLLS ON THE DATES' DAY · SHORT FRONT STUB · ACCRUALS UNADJUSTED")
    expect(scheduleWords({ rollConv: '15', stubType: 'LONG_FRONT', accrualBdc: 'MOD_FOLLOWING' })).toBe('ROLLS ON THE 15TH · LONG FRONT STUB · ACCRUALS MOD FOLLOWING')
    expect(scheduleWords({ rollConv: '1' })).toMatch(/^ROLLS ON THE 1ST/)
    expect(scheduleWords({ rollConv: '22' })).toMatch(/^ROLLS ON THE 22ND/)
    expect(scheduleWords({ rollConv: '11' })).toMatch(/^ROLLS ON THE 11TH/)
    expect(scheduleWords({ rollConv: 'EOM' })).toMatch(/^ROLLS AT MONTH END/)
  })
})
