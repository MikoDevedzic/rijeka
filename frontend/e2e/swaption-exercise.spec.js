// A swaption past its expiry, from the ticket: until the desk says what happened it is read on the market of the
// expiry and the CONFIRM tab says so; EXERCISED makes it the swap delivered from our side, LAPSED nothing, and the
// record can be taken off. A sold payer, deep in the money: until December 2026 it was valued with the buyer's sign.
import { test, expect, expectClean, expectNoHorizontalOverflow, API } from './fixtures.js'

const iso = (d) => d.toISOString().slice(0, 10)
const plus = (s, n) => iso(new Date(Date.parse(s) + n * 86400000))

test('a sold swaption past its expiry: read as exercised, recorded lapsed, recorded exercised, and the record taken off', async ({ app, problems }) => {
  await app.goto('/blotter')
  await app.getByText('+ NEW TRADE').first().click()
  let win = app.locator('.tbw-window')
  await win.waitFor()
  await win.getByRole('button', { name: 'RATES', exact: true }).click()
  await win.getByRole('button', { name: /^IR SWAPTION$/i }).click()
  await win.locator('select').filter({ has: app.locator('option', { hasText: 'RIJEKA DEMO BANK AG' }) }).first().selectOption({ label: 'RIJEKA DEMO BANK AG' })
  const priced = app.waitForResponse(r => /\/api\/price\/swaption/.test(r.url()) && r.request().method() === 'POST' && r.ok(), { timeout: 90_000 })
  await win.getByRole('button', { name: '▶ PRICE' }).click()
  await priced
  // the ticket books no option that has expired, so the booking it sends is dated a year back on its way out
  const expiry = plus(iso(new Date()), -3)
  await app.route('**/api/book/trade', async route => {
    const b = route.request().postDataJSON()
    b.trade_date = plus(expiry, -365)
    b.terms = { ...b.terms, side: 'SELL', is_payer: true, strike: 0.01, fixed_rate: 0.01, expiry_date: expiry, expiry_tenor: null }
    b.effective_date = plus(expiry, 2); b.maturity_date = plus(expiry, 2 + 1826)
    b.legs = b.legs.map(l => ({ ...l, effective_date: b.effective_date, maturity_date: b.maturity_date, ...(l.leg_type === 'FIXED' ? { fixed_rate: 0.01 } : {}) }))
    await route.continue({ postData: JSON.stringify(b) })
  })
  const booked = app.waitForResponse(r => r.url().includes('/api/book/trade') && r.request().method() === 'POST', { timeout: 90_000 })
  await win.getByRole('button', { name: /BOOK TRADE/ }).click()
  const res = await booked
  expect(res.ok(), 'the swaption is booked').toBe(true)
  const id = (await res.json()).trade.id

  const value = () => app.waitForResponse(r => r.url() === `${API}/price` && r.request().method() === 'POST' && r.request().postDataJSON()?.states === true, { timeout: 60_000 }).then(r => r.json())
  let seen = value()
  await app.goto(`/blotter?trade=${id}`)
  win = app.locator('.tbw-window')
  let v = await seen
  expect(v.exercise).toMatchObject({ outcome: 'EXERCISED', recorded: false, on: expiry })
  expect(v.npv, 'the buyer exercised against us').toBeLessThan(0)
  const owed = v.npv
  await win.getByRole('button', { name: '◆ CONFIRM' }).click()
  const block = win.getByTestId('exercise-record')
  await expect(win.getByTestId('exercise-line')).toContainText('Exercise not recorded. On ' + expiry)
  await expect(win.getByTestId('exercise-line')).toContainText('until you say what the buyer did')
  await expect(win.getByTestId('exercise-clear')).toHaveCount(0)
  await expectNoHorizontalOverflow(block, 'the exercise block')
  await app.screenshot({ path: 'e2e/.out/shots/swaption-exercise-open.png' })

  seen = value()
  await win.getByTestId('exercise-lapsed').click()
  v = await seen
  expect([v.npv, v.exercise.outcome, v.exercise.recorded]).toEqual([0, 'LAPSED', true])
  win = app.locator('.tbw-window')
  await expect(win, 'one ticket, not two').toHaveCount(1)
  await expect(win.getByTestId('exercise-line')).toHaveText(`Lapsed on ${expiry}: nothing is outstanding`)
  await app.screenshot({ path: 'e2e/.out/shots/swaption-exercise-lapsed.png' })
  await win.getByRole('button', { name: 'CASHFLOWS', exact: true }).click()
  await expect(win).toContainText('nothing is left to pay')
  await expect(win, 'it is an option no longer').not.toContainText('OPTION NPV')
  expect(await win.innerText()).not.toMatch(/NaN|undefined|Infinity/)
  await app.screenshot({ path: 'e2e/.out/shots/swaption-exercise-cashflows.png' })
  await win.getByRole('button', { name: '◆ CONFIRM' }).click()

  seen = value()
  await win.getByTestId('exercise-exercised').click()
  v = await seen
  expect(v.npv).toBeCloseTo(owed, 0)
  await expect(app.locator('.tbw-window').getByTestId('exercise-line')).toHaveText(`Exercised by the buyer on ${expiry}: valued as the swap delivered`)
  await app.screenshot({ path: 'e2e/.out/shots/swaption-exercise-done.png' })
  await expect(app.locator('.tbw-window').getByTestId('exercise-exercised'), 'what the record says cannot be said again').toBeDisabled()
  await expect(app.locator('.tbw-window').getByTestId('exercise-lapsed')).toBeEnabled()

  seen = value()
  await app.locator('.tbw-window').getByTestId('exercise-clear').click()
  expect((await seen).exercise.recorded).toBe(false)
  await expect(app.locator('.tbw-window').getByTestId('exercise-line')).toContainText('Exercise not recorded')
  expectClean(problems)
})
