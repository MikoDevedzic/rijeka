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

test('a swaption reads its vol at the length of its dates, and a Bermudan asks for a tenor', async ({ app, problems }) => {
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

  // a tree steps in whole periods: dates that are no tenor's are refused in words, and nothing is priced
  await win.getByRole('button', { name: 'BERMUDAN', exact: true }).click()
  let asked = 0
  app.on('request', r => { if (r.url().endsWith('/api/price/swaption') && r.method() === 'POST') asked += 1 })
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  await expect(win.getByText(/A Bermudan is priced on a tree that takes a whole tenor: the dates make CUSTOM · 2Y 6M/).first()).toBeVisible()
  expect(asked, 'no request is sent').toBe(0)
  await win.screenshot({ path: `${SHOTS}/conventions-bermudan-asks.png` })

  // a maturity that is not after the effective date: no swap to deliver, so nothing is priced (it went as five years)
  await win.getByRole('button', { name: 'EUROPEAN', exact: true }).click()
  await mat.fill(after(spot, -1))
  await expect(tenor.locator('option:checked'), 'and the field no longer names a tenor').toHaveText('CUSTOM')
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  await expect(win.getByText(new RegExp(`The maturity date ${after(spot, -1)} is not after the effective date ${spot}`)).first()).toBeVisible()
  expect(asked, 'no request is sent').toBe(0)
  expectClean(problems)
})
