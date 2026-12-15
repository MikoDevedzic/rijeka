// The evidence page: what stands behind each figure by product and measure, the cells with nothing shown as such,
// and the cards with their level, their run and what they do not show. The owner's page until the cards are signed.
import { test, expect, expectClean, expectNoHorizontalOverflow } from './fixtures.js'
import { asAdmin } from './admin.js'

test('evidence: the matrix names every cell\'s kind, a cell lists its evidence and its limits, and a card shows its run and is held', async ({ app, problems }) => {
  await asAdmin(app)
  await app.goto('/evidence')
  await expect(app.getByRole('heading', { level: 1, name: 'EVIDENCE' })).toBeVisible()
  const cells = app.locator('.ev-matrix .ev-cell')
  await expect(cells).toHaveCount(72)
  // the four counts add up to the matrix, and the cells with nothing are on the page
  const counts = await app.locator('.ev-legend .ev-count').allTextContents()
  expect(counts.map(Number).reduce((a, b) => a + b, 0)).toBe(72)
  expect(await app.locator('.ev-matrix .ev-cell.not-covered').count()).toBe(Number(counts[3]))
  expect(Number(counts[3])).toBeGreaterThan(0)

  // it opens on a swap's NPV: benchmarked, with its comparisons, its limits and its cards
  const detail = app.locator('.ev-detail')
  await expect(detail.getByRole('heading', { level: 2 })).toContainText('Interest-rate swap · NPV')
  await expect(detail).toContainText('WHAT THE EVIDENCE DOES NOT COVER')
  const proven = detail.locator('[data-card="floating-leg-telescopes"]')
  await expect(proven.locator('.ev-level')).toHaveText('PROVEN')
  await expect(proven).toContainText('standard dollar SOFR swap is outside it')
  await expect(proven.locator('.ev-state')).toHaveText('HELD')
  await expect(proven).toContainText('8 of 8 measurements within tolerance')
  await proven.getByRole('button', { name: /SHOW THE 8 MEASUREMENTS/ }).click()
  await expect(proven.locator('.ev-table tbody tr')).toHaveCount(8)
  await expect(proven.locator('.ev-table tbody tr').first()).toContainText('WITHIN')
  await app.screenshot({ path: 'e2e/.out/shots/evidence-swap-npv.png', fullPage: true })

  // a cell with nothing says so, and says why
  await app.getByRole('button', { name: 'Bermudan swaption, CVA, DVA: not covered' }).click()
  await expect(detail.getByRole('heading', { level: 2 })).toContainText('Bermudan swaption · CVA, DVA')
  await expect(detail.locator('.ev-list .ev-none')).toHaveCount(3)
  await expect(detail).toContainText('computed as its European swaption\'s')
  await app.screenshot({ path: 'e2e/.out/shots/evidence-not-covered.png' })

  await expectNoHorizontalOverflow(app.locator('.ev'), 'the evidence page')
  expectClean(problems)
})

test('evidence: a user who is not the owner is sent away while the cards are unsigned', async ({ app, problems }) => {
  await app.goto('/evidence')
  await expect(app).toHaveURL(/\/configurations/)
  await expect(app.getByRole('heading', { level: 1, name: 'EVIDENCE' })).toHaveCount(0)
  expectClean(problems)
})
