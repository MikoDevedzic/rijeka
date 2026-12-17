// trade-window/product-defaults.js
// ─────────────────────────────────────────────────────────────────────────────
// The one place the option products' field defaults and tenor tables live.
// The TERMS bodies (product-terms.jsx) display these when the trader has not
// touched a field, the preview pricers (products/rates.js) send them, and the
// booking (booking.js) stores them — so what is on screen is what is priced
// and what is booked. No React in here: booking.js and its tests import it.
// ─────────────────────────────────────────────────────────────────────────────

// Option-expiry tenor string → years, in the order the swaption's OPTION EXPIRY select lists them.
export const EXPIRY_Y = {
  '1M': 1 / 12, '3M': 0.25, '6M': 0.5, '9M': 0.75, '1Y': 1, '2Y': 2, '3Y': 3, '4Y': 4, '5Y': 5, '7Y': 7, '10Y': 10,
}
export const EXPIRY_TENORS = Object.keys(EXPIRY_Y)
// The select's value when the expiry was typed as a date and is no tenor's.
export const EXPIRY_DATE = 'DATE'

// Swap / cap tenor string → years. The PRIMARY ECONOMICS tenor select.
export const TENOR_Y = {
  'ON': 1 / 365, '1W': 7 / 365, '1M': 1 / 12, '2M': 2 / 12, '3M': 3 / 12, '6M': 6 / 12, '9M': 9 / 12,
  '1Y': 1, '18M': 1.5, '2Y': 2, '3Y': 3, '4Y': 4, '5Y': 5, '6Y': 6, '7Y': 7, '8Y': 8,
  '9Y': 9, '10Y': 10, '12Y': 12, '15Y': 15, '20Y': 20, '25Y': 25, '30Y': 30, '40Y': 40, '50Y': 50,
}

// Pay-frequency string → accruals per year (the cap pricers' freq_per_year).
export const FREQ_PER_YEAR = { MONTHLY: 12, QUARTERLY: 4, SEMI_ANNUAL: 2, ANNUAL: 1 }

// ── The schedule's own terms on a swap (0.68.0) ─────────────────────────────────────────────────────────────
// ROLL DAY: the day of the month the regular period dates fall on ('' = the dates' own day, as before; a day 1 to
// 30; EOM the last day of the month; IMM the third Wednesday: FpML's roll conventions). STUB: where an odd period
// goes and whether it is short or long. ACCRUAL BDC: the convention the period dates themselves take (UNADJUSTED,
// as before: the accrual runs to the calendar date and only the payment moves). The API reads the same spellings
// (pricing/schedule.py); one choice for the swap, carried by both legs, each on its own calendar.
// no roll day: the regular dates fall on the day of the date they are counted from (the maturity's, or the
// effective date's with a back stub). Named, as the two fields beside it name their defaults.
export const ROLL_CHOICES = [{ value: '', label: "DATES' DAY" },
  ...Array.from({ length: 30 }, (_, i) => ({ value: String(i + 1), label: String(i + 1) })),
  { value: 'EOM', label: 'EOM' }, { value: 'IMM', label: 'IMM' }]
export const STUB_CHOICES = ['SHORT_FRONT', 'LONG_FRONT', 'SHORT_BACK', 'LONG_BACK']
export const ACCRUAL_BDCS = ['UNADJUSTED', 'MOD_FOLLOWING', 'FOLLOWING', 'PRECEDING']
const ROLL_VALUES = new Set(ROLL_CHOICES.map(c => c.value))

/** The schedule's terms as a swap's leg carries them to the pricer. Only a swap's ticket opens them: on any other
 *  product they are the defaults, whatever the state holds. */
export function scheduleTerms(state = {}) {
  const open = (state.productKey || 'IR_SWAP') === 'IR_SWAP'
  const roll = open && ROLL_VALUES.has(String(state.rollConv ?? '')) ? String(state.rollConv ?? '') : ''
  const stub = open && STUB_CHOICES.includes(state.stubType) ? state.stubType : 'SHORT_FRONT'
  const accr = open && ACCRUAL_BDCS.includes(state.accrualBdc) ? state.accrualBdc : 'UNADJUSTED'
  return { stub_type: stub, accrual_bdc: accr === 'UNADJUSTED' ? null : accr, roll_convention: roll || null }
}

/** What a booked leg holds of them in its `terms`: nothing where they are the defaults, so a leg that states none
 *  is the leg it was (the API drops a default the same way: api/routes/_leg_defaults.py). */
export function scheduleLegTerms(state = {}) {
  const t = scheduleTerms(state), out = {}
  if (t.accrual_bdc) out.accrual_bdc = t.accrual_bdc
  if (t.roll_convention) out.roll_convention = t.roll_convention
  return out
}

/** What the trade's own terms hold of them: the same, with the stub where it is not the short first period every
 *  ticket booked before. A trade that sets none books the terms it booked before. */
export function scheduleTradeTerms(state = {}) {
  const t = scheduleTerms(state)
  return { ...(t.stub_type !== 'SHORT_FRONT' ? { stub_type: t.stub_type } : {}), ...scheduleLegTerms(state) }
}

/** The three in words, for the DETAILS tab's banner. */
export function scheduleWords(state = {}) {
  const t = scheduleTerms(state)
  const roll = !t.roll_convention ? "ROLLS ON THE DATES' DAY" : t.roll_convention === 'EOM' ? 'ROLLS AT MONTH END'
    : t.roll_convention === 'IMM' ? 'ROLLS ON IMM DATES' : `ROLLS ON THE ${t.roll_convention}${ordinal(+t.roll_convention)}`
  return `${roll} \u00B7 ${t.stub_type.replace('_', ' ')} STUB \u00B7 ACCRUALS ${(t.accrual_bdc || 'UNADJUSTED').replace('_', ' ')}`
}
const ordinal = (n) => (n % 10 === 1 && n !== 11 ? 'ST' : n % 10 === 2 && n !== 12 ? 'ND' : n % 10 === 3 && n !== 13 ? 'RD' : 'TH')

/** The same terms read back from a stored swap: the trade's own terms first, then its legs. */
export function scheduleState(tradeTerms = {}, legs = []) {
  const leg = legs.find(l => l && (l.stub_type || l.terms)) || {}
  const lt = legs.map(l => l?.terms || {}).find(t => t.accrual_bdc || t.roll_convention) || {}
  return {
    stubType: tradeTerms.stub_type || leg.stub_type || 'SHORT_FRONT',
    accrualBdc: tradeTerms.accrual_bdc || lt.accrual_bdc || 'UNADJUSTED',
    rollConv: String(tradeTerms.roll_convention || lt.roll_convention || ''),
  }
}

// A leg's business-day calendar: one financial centre, or several joined by a plus ('NEW_YORK+LONDON': a day is a
// business day only where it is one in every centre). The API reads the same spelling (pricing/calendars.py).
export const CALENDARS = ['NEW_YORK', 'LONDON', 'TARGET', 'TOKYO', 'ZURICH', 'SYDNEY', 'TORONTO']
export const MAX_CENTRES = 3
export const calendarParts = (v) => String(v || '').toUpperCase().split('+').map(s => s.trim().replace(/\s+/g, '_')).filter(Boolean)
export const calendarWords = (v) => calendarParts(v).join(' + ')
// A calendar by its centres' short names: 'NY', 'NY + LON + TGT'. The field and its list read this way for one centre
// as for three (three full names are cut off in a field as narrow as a leg's, and one field does not spell a centre
// two ways); the full names are in the field's title.
const CENTRE_SHORT = { NEW_YORK: 'NY', LONDON: 'LON', TARGET: 'TGT', TOKYO: 'TYO', ZURICH: 'ZRH', SYDNEY: 'SYD', TORONTO: 'TOR' }
export const calendarShort = (v) => calendarParts(v).map(c => CENTRE_SHORT[c] || c).join(' + ')
// What the calendar field offers for the value it holds: each centre alone, the joined value itself, and that value
// with one more centre (up to MAX_CENTRES). [{ value, label, group }], group 'ADD' for the additions.
export function calendarChoices(value) {
  const parts = calendarParts(value)
  const out = CALENDARS.map(c => ({ value: c, label: calendarShort(c) }))
  if (parts.length > 1 || (parts.length === 1 && !CALENDARS.includes(parts[0]))) out.push({ value: parts.join('+'), label: calendarShort(value) })
  if (parts.length >= 1 && parts.length < MAX_CENTRES)
    for (const c of CALENDARS) if (!parts.includes(c)) out.push({ value: [...parts, c].join('+'), label: calendarShort([...parts, c].join('+')), group: 'ADD' })
  return out
}

// The tenors PRIMARY ECONOMICS offers, and the select's value when the ticket's dates are no tenor's.
export const TENOR_CHOICES = ['1M', '3M', '6M', '1Y', '2Y', '3Y', '5Y', '7Y', '10Y', '15Y', '20Y', '30Y']
export const TENOR_CUSTOM = 'CUSTOM'
// every tenor that is whole months, by its months: the twelve the field lists and the others the API knows (18M, 4Y)
const TENOR_BY_MONTHS = Object.fromEntries(Object.entries(TENOR_Y)
  .filter(([, y]) => y * 12 >= 1 - 1e-9 && Math.abs(y * 12 - Math.round(y * 12)) < 1e-9).map(([t, y]) => [Math.round(y * 12), t]))

// From the effective date to the maturity: whole calendar months, then the days left over. null unless both are
// dates and the maturity is the later. A standard tenor is whole months and no days: the API makes a tenor's
// maturity as the effective date plus the tenor by the calendar, unadjusted (schedules.py), on the same day of the
// month or the month's last, which is what addMonthsIso does.
export function dateSpan(eff, mat) {
  if (!isIso(eff) || !isIso(mat) || mat <= eff) return null
  const [y1, m1] = eff.split('-').map(Number), [y2, m2] = mat.split('-').map(Number)
  let months = (y2 - y1) * 12 + (m2 - m1)
  while (months > 0 && addMonthsIso(eff, months) > mat) months -= 1
  return { months, days: daysBetween(addMonthsIso(eff, months), mat) }
}
// The tenor the ticket's two dates make: a tenor (one the field lists, or another whole one: four years typed is 4Y)
// when the maturity is exactly that tenor after the effective date, TENOR_CUSTOM when it is no tenor's, null when
// the dates cannot say (one missing, or not in order).
export function tenorOfDates(eff, mat) {
  const span = dateSpan(eff, mat)
  if (!span) return null
  if (span.days === 0 && TENOR_BY_MONTHS[span.months]) return TENOR_BY_MONTHS[span.months]
  return TENOR_CUSTOM
}
// A span in words: '4Y 7M', '18M' as '1Y 6M', '4Y 7M 12D', '45D'.
export function spanWords(span) {
  if (!span) return ''
  const y = Math.floor(span.months / 12), m = span.months % 12
  return [y ? `${y}Y` : '', m ? `${m}M` : '', span.days ? `${span.days}D` : ''].filter(Boolean).join(' ')
}
// What the tenor field reads: the tenor, or CUSTOM with the length of the ticket's own dates.
export function tenorWords(state = {}) {
  if (TENOR_Y[state.tenor]) return state.tenor
  const words = spanWords(dateSpan(state.effDate, state.matDate))
  return words ? `${TENOR_CUSTOM} \u00B7 ${words}` : TENOR_CUSTOM
}
// The swap's (or the cap's) length in years, for the point of a vol surface it is read at: the tenor's own, or,
// when the dates are no tenor's, the length of the dates (whole months as twelfths, the days over 365). Until
// 0.68.0 the tenor field did not follow a typed maturity, so the vol was read at the tenor the field still showed.
export function tenorYears(state = {}) {
  if (TENOR_Y[state.tenor]) return TENOR_Y[state.tenor]
  const span = dateSpan(state.effDate, state.matDate)
  return span ? span.months / 12 + span.days / 365 : 5
}

// IR_SWAPTION: SwaptionTermsBody. Strike blank = ATM forward.
// optionSide BUY: we hold the right (we pay the premium); SELL: we wrote it.
export const SWAPTION_DEFAULTS = {
  expiry: '1Y', volBp: '', strike: '', optionSide: 'BUY',
}

// The overnight curve a rates ticket prices a currency on (the ids the API knows: pricer.py CURVE_CCY).
export const CCY_CURVE = {
  USD: 'USD_SOFR', EUR: 'EUR_ESTR', GBP: 'GBP_SONIA',
  JPY: 'JPY_TONAR', CHF: 'CHF_SARON', AUD: 'AUD_AONIA',
  CAD: 'CAD_CORRA',
}

// A swaption ticket's normal vol in bp: { bp, typed, shown, problem }.
// - `typed`: a number was typed in the field; `bp` is then that number, and it is what the request sends.
// - Untouched, `bp` is null: the request sends no vol and the engine reads the desk's market for the option on the
//   ticket (the currency's ATM swaption surface, read between its points, or the desk default with no surface),
//   naming the points in its answer. The ticket never sends the number it shows: a field that still held the vol of the
//   expiry chosen a moment ago would have priced the new option at it, as if typed (the independent reviewer and
//   the model validator, 18 November 2026).
// - `shown`: what the field shows while untouched: state.volDefault, the answer of GET /api/price/swaption/vol for
//   the ticket as it stands (the same lookup), null until it has arrived.
// - `problem`: the field holds something that is not a vol (not a number, zero or less, above 5,000 bp, the
//   API's bound). The request and the booking refuse it in these words; it is not quietly replaced.
// Until 0.57.0 an untouched field was 86.5 bp whatever the expiry, the tenor or the day.
export const MAX_VOL_BP = 5000
export function swaptionVol(state = {}) {
  const raw = String(state.volBp ?? '').replace(/,/g, '').trim()
  const d = state.volDefault
  const shown = d && Number.isFinite(Number(d.vol_bp)) ? Number(d.vol_bp) : null
  if (raw === '') return { bp: null, typed: false, shown, problem: null }
  const v = Number(raw)
  if (!Number.isFinite(v) || v <= 0 || v > MAX_VOL_BP) {
    return { bp: null, typed: false, shown, problem: `The vol "${raw.slice(0, 20)}" is not a normal vol in basis points (above zero, at most ${MAX_VOL_BP.toLocaleString('en-US')}): type one, or clear the field for the surface's.` }
  }
  return { bp: v, typed: true, shown: null, problem: null }
}
// The few words under the field that say where an untouched vol comes from.
export function volSourceWords(d) {
  if (!d) return 'from the swaption surface'
  if (d.tier === 'DEFAULT') return `desk default · no ${d.currency || ''} swaption surface`.replace('  ', ' ')
  const point = String(d.point || '').replace('x', '×').replaceAll('-', '–')
  return `${d.tier === 'QUOTED' ? 'surface' : d.held ? 'held at the edge,' : 'between'} ${point}${d.asof ? ' · ' + d.asof : ''}`
}

// RATES_CAP / RATES_FLOOR / RATES_COLLAR: the cap-like bodies. Strikes in %.
// A cap's or a floor's strike left blank is at the money: the forward of the option's own periods, which the price
// answers and the booking takes from it. (Until 0.59.0 an untouched cap was struck at 4.5 % and a floor at 3.0 %
// whatever the currency and the curve: on a 2 % curve, a cap 250 bp out of the money.) A collar has no strike it
// could take from the market: both are typed.
export const CAPFLOOR_DEFAULTS = {
  capRate: '', floorRate: '',
  capResetFreq: 'DAILY', capPayFreq: 'QUARTERLY', capDayCount: 'ACT/360',
  volOverride: '', optionSide: 'BUY',
}
// A strike field of a cap-like ticket, in percent: { dec, blank, problem }. `dec` is the decimal the request sends
// (null when blank). Text that is not a rate between -100 and 100 % is a `problem`, said in words and refused by
// the request and the booking: it was read as 0 % and priced.
export function capStrike(raw, name = 'strike') {
  const t = String(raw ?? '').replace(/,/g, '').trim().replace(/\s*%$/, '')
  if (t === '') return { dec: null, blank: true, problem: null }
  const v = Number(t)
  if (!Number.isFinite(v) || Math.abs(v) > 100) return { dec: null, blank: false, problem: `The ${name} "${t.slice(0, 20)}" is not a rate in percent: type one, such as 3.75.` }
  return { dec: v / 100, blank: false, problem: null }
}
// The vol typed on a cap or a floor, in bp of normal vol: { bp, problem }. Blank is none: the engine reads the cap
// surface at the strike. Text that is not a vol is refused in words (it was sent as nothing and the surface's vol
// priced the ticket, as if the field had been left alone).
export function capVol(state = {}) {
  const t = String(state.volOverride ?? '').replace(/,/g, '').trim()
  if (t === '') return { bp: null, problem: null }
  const v = Number(t)
  if (!Number.isFinite(v) || v <= 0 || v > MAX_VOL_BP) return { bp: null, problem: `The vol "${t.slice(0, 20)}" is not a normal vol in basis points (above zero, at most ${MAX_VOL_BP.toLocaleString('en-US')}): type one, or clear the field for the surface's.` }
  return { bp: v, problem: null }
}

// Calendar-day shift of an ISO date, in UTC so no DST day is lost.
export function addDays(iso, n) {
  const d = new Date(iso + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/
const isIso = (d) => typeof d === 'string' && ISO_DAY.test(d) && !Number.isNaN(Date.parse(d + 'T00:00:00Z'))
export const daysBetween = (a, b) => Math.round((Date.parse(b + 'T00:00:00Z') - Date.parse(a + 'T00:00:00Z')) / 86400000)
// A date that falls on a weekend moved to the Monday after, or, where that is in the next month, the Friday before
// (modified following). The ticket holds no holiday calendar: a date on a holiday is the desk's to type.
export function offWeekend(iso) {
  const dow = new Date(iso + 'T00:00:00Z').getUTCDay()
  if (dow !== 0 && dow !== 6) return iso
  const fwd = addDays(iso, dow === 6 ? 2 : 1)
  return fwd.slice(0, 7) === iso.slice(0, 7) ? fwd : addDays(iso, dow === 6 ? -1 : -2)
}
const nearestTenor = (years) => EXPIRY_TENORS.reduce((best, t) => (Math.abs(EXPIRY_Y[t] - years) < Math.abs(EXPIRY_Y[best] - years) ? t : best), SWAPTION_DEFAULTS.expiry)

// A swaption ticket's expiry, for the field, the pricing request and the booking alike:
//   { tenor, date, custom, rolledFrom, rolledWhy, years, shiftDays, expired, problem }
// - A tenor is that many calendar months from the valuation date, off a weekend (a 3M expiry on 18 November is
//   18 February, not 91 days on). A typed date (state.expiry === EXPIRY_DATE) is taken as typed.
// - A booked trade (state.readOnly) keeps the expiry date it was booked with, whatever the rule was that day.
// - `years` is the option's time: the days from the valuation date to the expiry over 365 (ACT/365), as the booked
//   option is revalued for P&L, VaR and the ladder (backend pnl/valuation._value_swaption), so a ticket and its
//   booking agree and a booked option shows the time it has left.
// - `shiftDays`: the days from the valuation date to the expiry (from the trade's own date on a booked trade),
//   which is how far after the spot-starting swap of PRIMARY ECONOMICS the delivered swap starts.
// - `expired`: the expiry (a booked Bermudan's last exercise date) is not after the valuation date. On a new ticket that is a `problem`, said in words: the
//   request and the booking refuse it (a date typed in the past priced a one-day option and booked it). A booked
//   option past its expiry is the swap it delivered: the ticket shows the booked legs' value, not an option's.
export function swaptionExpiry(state = {}) {
  const val = isIso(state.valDate) ? state.valDate : null
  const anchor = state.readOnly && isIso(state.tradeDate) ? state.tradeDate : val
  const booked = !!state.readOnly && isIso(state.expiryDate)
  const typed = state.expiry === EXPIRY_DATE && isIso(state.expiryDate)
  let tenor = EXPIRY_Y[state.expiry] ? state.expiry : null
  if (!tenor && !typed) tenor = isIso(state.expiryDate) && anchor ? nearestTenor(daysBetween(anchor, state.expiryDate) / 365.25) : SWAPTION_DEFAULTS.expiry
  let date = null, rolledFrom = null
  if (booked || typed) date = state.expiryDate
  else if (anchor) { const raw = addMonthsIso(anchor, Math.round(EXPIRY_Y[tenor] * 12)); date = offWeekend(raw); if (date !== raw) rolledFrom = raw }
  const rolledWhy = rolledFrom ? (new Date(rolledFrom + 'T00:00:00Z').getUTCDay() === 6 ? 'Saturday' : 'Sunday') : null
  const shiftDays = date && anchor ? Math.max(daysBetween(anchor, date), 0) : Math.round(EXPIRY_Y[tenor || SWAPTION_DEFAULTS.expiry] * 365.25)
  // a booked Bermudan is an option until its last exercise date, not its first
  const held = state.readOnly && state.structure === 'BERMUDAN' && Array.isArray(state.exerciseScheduleY) && state.exerciseScheduleY.length > 1 && anchor
    ? addDays(anchor, Math.round(Math.max(...state.exerciseScheduleY.map(Number).filter(Number.isFinite)) * 365)) : null
  const ends = held && date && held > date ? held : date
  const expired = !!(ends && val && daysBetween(val, ends) <= 0)
  const left = date && val ? daysBetween(val, date) / 365 : EXPIRY_Y[tenor || SWAPTION_DEFAULTS.expiry]
  const years = Math.max(left, 1 / 365)
  const problem = expired && !state.readOnly ? `The expiry ${date} is not after the valuation date ${val}: type a later date or choose a tenor.` : null
  return { tenor: typed ? null : tenor, date, custom: typed, rolledFrom, rolledWhy, years, shiftDays, expired, problem }
}
// The swap a swaption delivers into: { start, end }. It starts `shiftDays` after the spot-starting swap of PRIMARY
// ECONOMICS and runs that swap's tenor by the calendar. (Both dates used to be moved by the same count of days, which
// made a five-year swap a day short whenever a leap day fell inside it: a 1Y5Y struck on 18 November 2026 ended on
// 19 November 2032.) A booked trade (state.readOnly) shows the dates its own legs carry (state.underStart and
// underEnd, read from the fixed leg: TradeWindow.viewProductState), whichever rule booked them; without its legs,
// the older rule, which every trade booked before 0.56.0 followed.
export function swaptionUnderlying(state = {}) {
  if (state.readOnly && isIso(state.underStart) && isIso(state.underEnd)) return { start: state.underStart, end: state.underEnd }
  if (!isIso(state.effDate) || !isIso(state.matDate)) return { start: null, end: null }
  const { shiftDays } = swaptionExpiry(state)
  const start = addDays(state.effDate, shiftDays)
  if (state.readOnly) return { start, end: addDays(state.matDate, shiftDays) }
  // the same length as the swap of PRIMARY ECONOMICS: whole months by the calendar, and the days over when its
  // maturity was typed off a tenor (none for a tenor)
  const span = dateSpan(state.effDate, state.matDate)
  if (!span) return { start, end: null }
  return { start, end: addDays(addMonthsIso(start, span.months), span.days) }
}
// What stops a new swaption being priced on the ticket's dates, in words, or null. No swap to deliver (the dates
// not yet made, or not in order): the request would go with no dates and be priced as five years from the expiry.
// A booked trade (state.readOnly) is shown as it was booked.
export function swaptionDatesProblem(state = {}) {
  if (state.readOnly) return null
  const under = swaptionUnderlying(state)
  if (!under.start || !under.end) return isIso(state.effDate) && isIso(state.matDate)
    ? `The maturity date ${state.matDate} is not after the effective date ${state.effDate}: type the dates again or choose a tenor.`
    : 'The effective and maturity dates are still loading: price again in a moment.'
  return null
}
// The dates a Bermudan may be exercised on, each into what is then left of the swap: the expiry, and each anniversary
// of the swap's start after it that leaves a year or more, the days of notice (from the expiry to the start) before the
// anniversary, on the weekday before when that is a weekend. The engine's rule (backend/pricing/bermudan.py
// exercise_dates). A booked trade has the dates it was booked with, in years of 365 days from its trade date; one booked
// with none is exercised on its expiry only, as its signed record says. [] for a European.
export function swaptionExerciseDates(state = {}) {
  if (state.structure !== 'BERMUDAN') return []
  const { date: expiry } = swaptionExpiry(state)
  if (!expiry) return []
  if (state.readOnly) {
    const held = Array.isArray(state.exerciseScheduleY) && isIso(state.tradeDate) ? state.exerciseScheduleY.map(Number).filter(y => Number.isFinite(y) && y > 0) : []
    const dates = held.map(y => addDays(state.tradeDate, Math.round(y * 365))).map(d => (Math.abs(daysBetween(d, expiry)) <= 7 ? expiry : d))
    return dates.length > 1 ? [...new Set(dates)].sort() : [expiry]
  }
  const { start, end } = swaptionUnderlying(state)
  if (!start || !end) return [expiry]
  const notice = Math.max(daysBetween(expiry, start), 0), last = addDays(end, 7), out = [expiry]
  for (let k = 1; addMonthsIso(start, 12 * (k + 1)) <= last; k += 1) {
    const d = addDays(addMonthsIso(start, 12 * k), -notice), dow = new Date(d + 'T00:00:00Z').getUTCDay()
    out.push(addDays(d, dow === 6 ? -1 : dow === 0 ? -2 : 0))
  }
  return out
}
// The same dates as a booking and its signed record hold them: years of 365 days from the trade date.
export const exerciseYears = (dates, tradeDate) => dates.map(d => Number((daysBetween(tradeDate, d) / 365).toFixed(6)))
// `months` calendar months after an ISO date, on the same day of the month or the month's last (fx-legs.addMonths).
function addMonthsIso(iso, months) {
  const [y, m, d] = iso.split('-').map(Number)
  const first = new Date(Date.UTC(y, m - 1 + months, 1))
  const last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate()
  return new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth(), Math.min(d, last))).toISOString().slice(0, 10)
}
