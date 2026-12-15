// The evidence page: what stands behind each figure by product and measure, the cells with nothing shown as such,
// and the cards with their level, their run and what they do not show. For the admin role until the cards are signed; the gate hides the page, the data is not secret.
import { test, expect, expectClean, expectNoHorizontalOverflow } from './fixtures.js'
import { asAdmin } from './admin.js'

test('evidence: the matrix names every cell\'s kind, a cell lists its evidence and its limits, and a card shows its run, where its tolerances come from and who accepted them', async ({ app, problems }) => {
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
  await expect(proven.locator('.ev-state')).toHaveText('READY')
  // a tolerance says where it comes from, and who accepted it and when
  await expect(proven.locator('.ev-basis')).toContainText('IEEE Std 754-2019')
  await expect(proven.locator('.ev-signed')).toHaveText('Accepted by Miko Devedzic on 2026-12-15.')
  await expect(proven).toContainText('8 of 8 measurements within tolerance')
  await proven.getByRole('button', { name: /SHOW THE 8 MEASUREMENTS/ }).click()
  await expect(proven.locator('.ev-table tbody tr')).toHaveCount(8)
  await expect(proven.locator('.ev-table tbody tr').first()).toContainText('WITHIN')
  // the button is a button: a box with an edge, in the labels' face
  const more = proven.getByRole('button', { name: /HIDE THE 8 MEASUREMENTS/ })
  expect(await more.evaluate(e => getComputedStyle(e).borderTopWidth)).toBe('1px')
  await app.screenshot({ path: 'e2e/.out/shots/evidence-swap-npv.png', fullPage: true })
  await proven.screenshot({ path: 'e2e/.out/shots/evidence-card-proven.png' })
  await app.locator('.ev-all [data-card="cva-against-a-strip-of-swaptions"]').screenshot({ path: 'e2e/.out/shots/evidence-card-cva.png' })

  // a cell with nothing says so, and says why
  await app.getByRole('button', { name: 'Bermudan swaption, CVA, DVA: not covered' }).click()
  await expect(detail.getByRole('heading', { level: 2 })).toContainText('Bermudan swaption · CVA, DVA')
  await expect(detail.locator('.ev-list .ev-none')).toHaveCount(3)
  await expect(app.getByRole('button', { name: 'Bermudan swaption, CVA, DVA: not covered' })).toHaveAttribute('aria-pressed', 'true')
  // a cell whose evidence reaches part of the figure says so, on the cell and when opened
  await app.getByRole('button', { name: 'Digital-asset forward, CVA, DVA: benchmarked, in part' }).click()
  await expect(detail.locator('.ev-partly')).toContainText('In part:')
  await app.getByRole('button', { name: 'Bermudan swaption, CVA, DVA: not covered' }).click()
  await expect(detail).toContainText('computed as its European swaption\'s')
  await app.screenshot({ path: 'e2e/.out/shots/evidence-not-covered.png' })

  await expectNoHorizontalOverflow(app.locator('.ev'), 'the evidence page')
  expectClean(problems)
})

test('evidence: a user who is not an admin is sent away while the page is the admin role\'s', async ({ app, problems }) => {
  await app.goto('/evidence')
  await expect(app).toHaveURL(/\/configurations/)
  await expect(app.getByRole('heading', { level: 1, name: 'EVIDENCE' })).toHaveCount(0)
  expectClean(problems)
})
