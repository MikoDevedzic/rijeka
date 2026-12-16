// What the rates ticket does with dates and calendars a desk sets by hand (0.68.0, from a practitioner's reading of
// the ticket). The tenor follows the two dates: a maturity typed off a tenor reads CUSTOM with its length, one typed
// onto a tenor reads that tenor, and typed dates stand until a tenor is chosen again (a forward start typed as dates
// that happen to be a tenor's used to be moved back to the spot date). A swaption's vol is read at the length of the
// dates, not at the tenor the field happened to show (a cap's always was). A leg can be on two financial centres.
import { test, expect, expectClean, API } from './fixtures.js'

const selectDemoBank = (app, win) => win.locator('select').filter({ has: app.locator('option', { hasText: 'RIJEKA DEMO BANK AG' }) }).first().selectOption({ label: 'RIJEKA DEMO BANK AG' })
const SHOTS = 'e2e/.out/shots'
// `months` calendar months after an ISO date, on the same day of the month or the month's last; then `days` more
const after = (iso, months, days = 0) => {
  const [y, m, d] = iso.split('-').map(Number)
  const first = new Date(Date.UTC(y, m - 1 + months, 1))
  const last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate()
  const out = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth(), Math.min(d, last)))
  out.setUTCDate(out.getUTCDate() + days)
  return out.toISOString().slice(0, 10)
}

async function ticket(app, chip) {
  await app.goto('/blotter')
  await app.getByText('+ NEW TRADE').first().click()
  const win = app.locator('.tbw-window')
  await win.waitFor()
  await win.getByRole('button', { name: 'RATES', exact: true }).click()
  if (chip) await win.getByRole('button', { name: chip, exact: true }).click()
  await expect(win.getByTestId('rates-mat-date'), 'the schedule dates have arrived').not.toHaveValue('')
  return win
}
const post = (app, route) => app.waitForResponse(r => r.url().startsWith(API) && r.url().endsWith(route) && r.request().method() === 'POST' && r.status() === 200, { timeout: 90_000 })

test('the tenor follows the dates, and typed dates stand until a tenor is chosen', async ({ app, problems }) => {
  const win = await ticket(app, null)
  const tenor = win.getByTestId('rates-tenor'), eff = win.getByTestId('rates-eff-date'), mat = win.getByTestId('rates-mat-date')
  await expect(tenor).toHaveValue('5Y')
  const spot = await eff.inputValue()
  expect(await mat.inputValue(), 'a tenor\'s maturity is the tenor after the effective date, by the calendar').toBe(after(spot, 60))

  // a maturity that is no tenor's: the field says so, with the length of the dates
  await mat.fill(after(spot, 55, 12))
  await expect(tenor).toHaveValue('CUSTOM')
  await expect(tenor.locator('option:checked')).toHaveText('CUSTOM · 4Y 7M 12D')
  await win.screenshot({ path: `${SHOTS}/conventions-custom-tenor.png` })

  // a maturity that is a tenor's: the field becomes that tenor, and the typed date is not made again
  await mat.fill(after(spot, 84))
  await expect(tenor).toHaveValue('7Y')
  await expect(tenor.locator('option[value="CUSTOM"]')).toHaveCount(0)
  // a whole tenor the list does not offer reads as itself, not as CUSTOM
  await mat.fill(after(spot, 48))
  await expect(tenor).toHaveValue('4Y')
  await mat.fill(after(spot, 84))

  // a forward start typed as dates that are a tenor's: both dates stand
  const forward = after(spot, 1)
  await eff.fill(forward)
  await expect(tenor).toHaveValue('CUSTOM')
  await mat.fill(after(forward, 60))
  await expect(tenor).toHaveValue('5Y')
  await selectDemoBank(app, win)
  const priced = post(app, '/price/preview')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  const sent = (await priced).request().postDataJSON()
  expect([...new Set(sent.legs.map(l => l.effective_date))], 'the forward start is what is priced').toEqual([forward])
  expect([...new Set(sent.legs.map(l => l.maturity_date))]).toEqual([after(forward, 60)])
  await expect(eff, 'and it is still on the ticket').toHaveValue(forward)

  // a tenor chosen: the dates are made again from the trade date
  await tenor.selectOption('2Y')
  await expect(eff).toHaveValue(spot)
  await expect(mat).toHaveValue(after(spot, 24))
  expectClean(problems)
})

test('a leg on two financial centres is priced on both', async ({ app, problems }) => {
  const win = await ticket(app, null)
  const cal = win.getByTestId('fixedCal')
  await expect(cal).toHaveValue('NEW_YORK')
  await expect(cal.locator('option:checked'), 'one centre reads by its short name, as joined ones do').toHaveText('NY')
  await expect(cal).toHaveAttribute('title', 'NEW_YORK')
  await cal.selectOption('NEW_YORK+LONDON')
  await expect(cal.locator('option:checked'), 'joined centres by their short names: the full ones would be cut off in the field').toHaveText('NY + LON')
  await expect(cal).toHaveAttribute('title', /NEW_YORK \+ LONDON/)
  // the joined value can take a third centre, and never the same one twice
  await expect(cal.locator('option[value="NEW_YORK+LONDON+TARGET"]')).toHaveCount(1)
  await expect(cal.locator('option[value="NEW_YORK+LONDON+LONDON"]')).toHaveCount(0)
  await selectDemoBank(app, win)
  const priced = post(app, '/price/preview')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  const sent = (await priced).request().postDataJSON()
  expect(sent.legs.map(l => l.payment_calendar), 'the fixed leg is sent on both centres, the floating leg on its own').toContain('NEW_YORK+LONDON')
  await win.screenshot({ path: `${SHOTS}/conventions-joined-calendar.png` })
  expectClean(problems)
})

test('a cap ticket\'s tenor follows its dates, and the dates are what is priced', async ({ app, problems }) => {
  const win = await ticket(app, 'INTEREST RATE CAP')
  const tenor = win.getByTestId('rates-tenor'), eff = win.getByTestId('rates-eff-date'), mat = win.getByTestId('rates-mat-date')
  const spot = await eff.inputValue()
  await mat.fill(after(spot, 42))                       // three and a half years: between two tenors of the surface
  await expect(tenor).toHaveValue('CUSTOM')
  await expect(tenor.locator('option:checked')).toHaveText('CUSTOM · 3Y 6M')
  await selectDemoBank(app, win)
  const priced = post(app, '/api/price/cap')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  const res = await priced, sent = res.request().postDataJSON(), quote = await res.json()
  expect(sent.tenor_y, 'the length sent is the dates\', not the tenor the field showed before').toBeCloseTo(3.5, 10)
  expect(sent.leg.maturity_date).toBe(after(spot, 42))
  expect(quote.maturity_date).toBe(after(spot, 42))
  expectClean(problems)
})

test('a swaption reads its vol at the length of its dates, and a Bermudan is priced on them', async ({ app, problems }) => {
  const win = await ticket(app, 'IR SWAPTION')
  const tenor = win.getByTestId('rates-tenor'), eff = win.getByTestId('rates-eff-date'), mat = win.getByTestId('rates-mat-date')
  const spot = await eff.inputValue()
  await mat.fill(after(spot, 30))                       // two and a half years, where the field said five
  await expect(tenor.locator('option:checked')).toHaveText('CUSTOM · 2Y 6M')
  await selectDemoBank(app, win)
  const priced = post(app, '/api/price/swaption')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  const sent = (await priced).request().postDataJSON()
  expect(sent.tenor_y, 'the surface is asked at the dates\' length, not at the five years the field showed before').toBeCloseTo(2.5, 10)
  expect(sent.maturity_date, 'and the swap delivered runs as long as the dates').toBe(after(sent.effective_date, 30))
  await win.screenshot({ path: `${SHOTS}/conventions-swaption-custom.png` })

  // a Bermudan on the same dates: two and a half years leave one anniversary with a year to run, so two exercise dates
  await win.getByRole('button', { name: 'BERMUDAN', exact: true }).click()
  await expect(win.getByTestId('swaption-exercise-dates')).toContainText('any one of 2 dates')
  const berm = post(app, '/api/price/swaption')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  const answer = await berm, held = answer.request().postDataJSON(), quote = await answer.json()
  expect(held.maturity_date, 'the swap of the dates, not of a tenor').toBe(after(held.effective_date, 30))
  expect(held.exercise_dates).toHaveLength(2)
  expect(quote.exercise_dates, 'priced on the dates the ticket shows').toEqual(held.exercise_dates)
  expect(quote.npv).toBeGreaterThan(quote.european_npv)
  await win.screenshot({ path: `${SHOTS}/conventions-bermudan-custom.png` })
  let asked = 0
  app.on('request', r => { if (r.url().endsWith('/api/price/swaption') && r.method() === 'POST') asked += 1 })

  // a maturity that is not after the effective date: no swap to deliver, so nothing is priced (it went as five years)
  await win.getByRole('button', { name: 'EUROPEAN', exact: true }).click()
  await mat.fill(after(spot, -1))
  await expect(tenor.locator('option:checked'), 'and the field no longer names a tenor').toHaveText('CUSTOM')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  await expect(win.getByText(new RegExp(`The maturity date ${after(spot, -1)} is not after the effective date ${spot}`)).first()).toBeVisible()
  expect(asked, 'no request is sent').toBe(0)
  expectClean(problems)
})

// The schedule's own terms on a swap (0.68.0): the day the periods roll on, where the odd period goes, and whether
// the period dates themselves move to business days. The dates below are fixed so the days can be read off a
// calendar: 15 January 2028 is a Saturday and the Monday after is Martin Luther King Day, so a period ending on the
// 15th, adjusted modified following, ends on Tuesday 18 January 2028.
test('a swap rolls on a chosen day with a long first period and adjusted accrual dates: priced, on DETAILS, booked, read back and on the paper', async ({ app, problems }) => {
  test.setTimeout(240_000)
  const win = await ticket(app, null)
  const eff = win.getByTestId('rates-eff-date'), mat = win.getByTestId('rates-mat-date')
  const roll = win.getByTestId('rates-roll'), stub = win.getByTestId('rates-stub'), accrual = win.getByTestId('rates-accrual-bdc')
  // as every ticket was before: the dates' own day, a short first period, unadjusted accrual dates
  await expect(roll).toHaveValue('')
  await expect(roll.locator('option:checked'), 'the default is named, as the stub and the accrual convention beside it are').toHaveText("DATES' DAY")
  await expect(stub).toHaveValue('SHORT_FRONT')
  await expect(accrual).toHaveValue('UNADJUSTED')
  await eff.fill('2027-01-11')
  await mat.fill('2032-01-15')
  await expect(win.getByTestId('rates-tenor').locator('option:checked')).toHaveText('CUSTOM · 5Y 4D')
  await selectDemoBank(app, win)

  // untouched, the request carries no convention: the legs are the legs a ticket sent before
  let priced = post(app, '/price/preview')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  let res = await priced, sent = res.request().postDataJSON()
  expect(sent.legs.map(l => [l.stub_type, l.accrual_bdc, l.roll_convention])).toEqual([['SHORT_FRONT', null, null], ['SHORT_FRONT', null, null]])
  const plain = await res.json()
  const first = (quote, type) => quote.legs.find(l => l.leg_type === type).cashflows[0]
  expect([first(plain, 'FIXED').period_start, first(plain, 'FIXED').period_end], 'rolling back from the 15th, the first period is the four days to it').toEqual(['2027-01-11', '2027-01-15'])

  await roll.selectOption('15')
  await stub.selectOption('LONG_FRONT')
  // the par rate is solved on the schedule the ticket prices: the request that follows the last choice carries all three
  // (the requests the first two choices started may still be on their way: wait for the one the third started)
  const par = app.waitForRequest(r => r.url().endsWith('/api/price/par-rate') && r.postDataJSON()?.accrual_bdc === 'MOD_FOLLOWING')
  await accrual.selectOption('MOD_FOLLOWING')
  const solved = (await par).postDataJSON()
  expect([solved.stub_type, solved.accrual_bdc, solved.roll_convention]).toEqual(['LONG_FRONT', 'MOD_FOLLOWING', '15'])

  priced = post(app, '/price/preview')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  res = await priced; sent = res.request().postDataJSON()
  expect(sent.legs.map(l => [l.stub_type, l.accrual_bdc, l.roll_convention]), 'both legs carry the three').toEqual([['LONG_FRONT', 'MOD_FOLLOWING', '15'], ['LONG_FRONT', 'MOD_FOLLOWING', '15']])
  const quote = await res.json()
  for (const type of ['FIXED', 'FLOAT']) {
    expect([first(quote, type).period_start, first(quote, type).period_end], `${type}: one long first period, ending on the business day after Saturday the 15th and the holiday`).toEqual(['2027-01-11', '2028-01-18'])
  }
  expect(quote.legs.find(l => l.leg_type === 'FIXED').cashflows.map(c => c.period_end)).toEqual(['2028-01-18', '2029-01-16', '2030-01-15', '2031-01-15', '2032-01-15'])
  await win.screenshot({ path: `${SHOTS}/conventions-schedule-terms.png` })

  // DETAILS says the three and lists the periods the ticket priced
  const listed = app.waitForRequest(r => r.url().endsWith('/price/preview') && r.method() === 'POST')
  await win.getByRole('button', { name: 'DETAILS', exact: true }).click()
  expect((await listed).postDataJSON().legs.map(l => l.payment_calendar), 'DETAILS lists the dates on the calendar the ticket priced each leg on, and names none the leg does not have').toEqual(sent.legs.map(l => l.payment_calendar))
  await expect(win.getByTestId('details-schedule-terms')).toHaveText('ROLLS ON THE 15TH · LONG FRONT STUB · ACCRUALS MOD FOLLOWING')
  await expect(win.locator('.ldt-legs'), 'the long first period, as priced').toContainText('2028-01-18')
  await expect(win.locator('.ldt-legs')).not.toContainText('2027-01-15')
  await app.screenshot({ path: `${SHOTS}/conventions-schedule-details.png` })

  // booked: the stub on each leg, the other two in each leg's terms; the booked ticket shows them, locked
  await win.getByRole('button', { name: 'TRADE', exact: true }).click()
  const booked = app.waitForResponse(r => r.url().includes('/api/book/trade'))
  await win.getByRole('button', { name: /BOOK TRADE/ }).click()
  const bookedRes = await booked
  expect(bookedRes.status()).toBe(201)
  const body = bookedRes.request().postDataJSON()
  expect(body.legs.map(l => [l.stub_type, l.terms.accrual_bdc, l.terms.roll_convention])).toEqual([['LONG_FRONT', 'MOD_FOLLOWING', '15'], ['LONG_FRONT', 'MOD_FOLLOWING', '15']])
  await expect(win.getByTestId('tbw-terms')).toHaveJSProperty('disabled', true)
  await expect(roll).toHaveValue('15')
  await expect(stub).toHaveValue('LONG_FRONT')
  await expect(accrual).toHaveValue('MOD_FOLLOWING')

  // confirmed: the record both sides sign states the two conventions, and the paper prints them
  await win.getByRole('button', { name: '◆ CONFIRM' }).click()
  await expect(win).toContainText('PENDING')
  const confirmed = app.waitForResponse(r => r.url().includes('/api/chain/confirm/'), { timeout: 60_000 })
  await win.getByRole('button', { name: /CONFIRM ON-CHAIN/ }).click()
  expect([201, 202]).toContain((await confirmed).status())
  await expect(win).toContainText('CONFIRMED', { timeout: 60_000 })
  await win.getByTestId('paper-open').click()
  const sheet = app.getByTestId('paper-confirmation')
  await expect(sheet).toBeVisible()
  await expect(sheet).toContainText('Roll convention')
  await expect(sheet).toContainText('Day 15 of the month')
  await expect(sheet).toContainText('Accrual period dates')
  await expect(sheet).toContainText('Long front')
  await app.screenshot({ path: `${SHOTS}/conventions-schedule-paper.png`, fullPage: true })
  expectClean(problems)
})

test('the roll day lists the days, the month end and IMM; a month-end roll is priced on month ends', async ({ app, problems }) => {
  const win = await ticket(app, null)
  const roll = win.getByTestId('rates-roll')
  expect(await roll.locator('option').evaluateAll(os => os.map(o => o.value))).toEqual(['', ...Array.from({ length: 30 }, (_, i) => String(i + 1)), 'EOM', 'IMM'])
  await win.getByTestId('rates-eff-date').fill('2027-01-11')
  await win.getByTestId('rates-mat-date').fill('2029-01-31')
  await roll.selectOption('EOM')
  await selectDemoBank(app, win)
  const priced = post(app, '/price/preview')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  const quote = await (await priced).json()
  // annual on the fixed leg, rolling back from 31 January 2029 at month ends
  expect(quote.legs.find(l => l.leg_type === 'FIXED').cashflows.map(c => [c.period_start, c.period_end]))
    .toEqual([['2027-01-11', '2027-01-31'], ['2027-01-31', '2028-01-31'], ['2028-01-31', '2029-01-31']])
  expectClean(problems)
})
