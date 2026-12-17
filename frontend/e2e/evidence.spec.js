// The evidence page: what stands behind each figure by product and measure, in plain words first and the tests behind them,
// and the cards with their level, their run and what they do not show. Open to everyone: no account, no API.
import { test, expect, expectClean, expectNoHorizontalOverflow } from './fixtures.js'

test('evidence: the matrix names every cell\'s kind, a cell lists its evidence and its limits, and a card shows its run, where its tolerances come from and who accepted them', async ({ app, problems }) => {
  await app.goto('/evidence')
  await expect(app.getByRole('heading', { level: 1, name: 'EVIDENCE' })).toBeVisible()
  // what the work found is on the page, with what it was worth: seven faults, the first one open, one open at a time
  const found = app.locator('.ev-finding')
  await expect(found).toHaveCount(7)
  await expect(found.first()).toContainText('A Bermudan swaption was worth no more than its European')
  await expect(found.first().locator('.ev-was tbody tr')).toHaveCount(4)
  await expect(found.first().locator('.ev-was tbody tr').first()).toContainText('140,380')
  await expect(found.first().locator('.ev-was tbody tr').first()).toContainText('212,339')
  await app.getByRole('button', { name: /A cap was priced/ }).click()
  const cap = app.locator('[data-finding="cap-option-time"]')
  await expect(cap.locator('.ev-was tbody tr').first()).toContainText('53,459')
  await expect(cap.locator('.ev-was tbody tr').first()).toContainText('\u22123.05%')
  await expect(app.locator('.ev-was')).toHaveCount(1)
  await expect(cap.locator('.ev-files a').first()).toHaveAttribute('href', /github\.com\/MikoDevedzic\/rijeka\/blob\/main\/backend\//)
  const cells = app.locator('.ev-matrix .ev-cell')
  await expect(cells).toHaveCount(72)
  // the counts add up to the matrix, and no figure is unchecked
  const counts = await app.locator('.ev-legend .ev-count').allTextContents()
  expect(counts.map(Number).reduce((a, b) => a + b, 0)).toBe(72)
  await expect(app.locator('.ev-matrix .ev-cell.not-covered')).toHaveCount(0)
  await expect(app.locator('.ev')).not.toContainText('NOT YET CHECKED')

  // it opens on a swap's NPV: benchmarked, with its comparisons, its limits and its cards
  const detail = app.locator('.ev-detail')
  await expect(detail.getByRole('heading', { level: 2 })).toContainText('Interest-rate swap · NPV')
  // plain words first; the tests are one press away
  await expect(detail.locator('.ev-said')).toContainText('match QuantLib')
  await expect(detail.locator('.ev-said')).toContainText('WHAT WAS NOT')
  await expect(detail.locator('.ev-said')).not.toContainText('test_')
  await expect(detail.locator('.ev-tests')).toHaveCount(0)
  await detail.getByRole('button', { name: 'SHOW THE TESTS' }).click()
  await expect(detail.locator('.ev-tests')).toContainText('THE LIMITS IN FULL')
  const proven = detail.locator('[data-card="floating-leg-telescopes"]')
  await expect(proven.locator('.ev-level')).toHaveText('PROVEN')
  await expect(proven).toContainText('standard dollar SOFR swap is outside it')
  await expect(proven.locator('.ev-state')).toHaveText('READY')
  // a tolerance says where it comes from, and who accepted it and when
  await expect(proven.locator('.ev-basis')).toContainText('IEEE Std 754-2019')
  await expect(proven.locator('.ev-signed')).toHaveText('Accepted by the maintainer on 2026-12-15.')
  await expect(app.locator('.ev')).not.toContainText('Devedzic')
  // a card and a cell lead to the files they name
  await expect(proven.locator('.ev-files a').first()).toHaveAttribute('href', /blob\/main\/backend\/pricing\/ir_swap\.py$/)
  await expect(detail.locator('.ev-tests > .ev-files a').first()).toHaveAttribute('href', /blob\/main\/backend\/tests\//)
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

  // another figure: its own words, its tests closed again, the cell marked as chosen
  await app.getByRole('button', { name: 'Bermudan swaption, CVA, DVA: benchmarked' }).click()
  await expect(detail.getByRole('heading', { level: 2 })).toContainText('Bermudan swaption · CVA, DVA')
  await expect(detail.locator('.ev-said')).toContainText('a separate lattice')
  await expect(detail.locator('.ev-tests')).toHaveCount(0)
  await expect(app.getByRole('button', { name: 'Bermudan swaption, CVA, DVA: benchmarked' })).toHaveAttribute('aria-pressed', 'true')
  await app.screenshot({ path: 'e2e/.out/shots/evidence-bermudan.png' })
  // a figure a check found low says so in its words
  await app.getByRole('button', { name: 'Cap, floor, collar, MVA, margin: benchmarked' }).click()
  await expect(detail.locator('.ev-said')).toContainText('found ours up to 25% low, and it has been rebuilt')
  await app.getByRole('button', { name: 'Digital-asset forward, CVA, DVA: benchmarked, in part' }).click()
  await detail.getByRole('button', { name: 'SHOW THE TESTS' }).click()
  await expect(detail.locator('.ev-partly')).toContainText('In part:')
  // one card fills the panel
  await app.getByRole('button', { name: 'Interest-rate swap, CVA, DVA: benchmarked' }).click()
  const [panel, only] = [await detail.boundingBox(), await detail.locator('.ev-card').boundingBox()]
  expect(only.width).toBeGreaterThan(panel.width * 0.9)

  await expectNoHorizontalOverflow(app.locator('.ev'), 'the evidence page')
  // signed in on a phone: the page keeps its own bar, the app's bottom bar is not laid over it, and the bar fits a narrow phone
  await app.setViewportSize({ width: 320, height: 700 })
  await expect(app.getByRole('link', { name: 'THE DESK', exact: true })).toHaveAttribute('href', '/command-center')
  await expect(app.locator('.ph-nav')).toHaveCount(0)
  expect(await app.locator('.legal-head').evaluate(e => e.scrollWidth - e.clientWidth), 'the bar fits 320').toBeLessThanOrEqual(1)
  await expect(app.locator('.ev .doc-foot')).toBeVisible()
  expectClean(problems)
})

test('evidence: a visitor with no account reads the page, on a phone nothing is pushed sideways, and the finding leads to the cap', async ({ browser, baseURL }) => {
  const ctx = await browser.newContext({ baseURL, viewport: { width: 375, height: 812 }, storageState: { cookies: [], origins: [] } })
  const page = await ctx.newPage()
  const errors = []
  page.on('pageerror', e => errors.push(String(e)))
  await page.goto('/evidence')
  await expect(page).toHaveURL(/\/evidence$/)                          // not sent to sign in
  await expect(page.getByRole('heading', { level: 1, name: 'EVIDENCE' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'TRY THE DESK' })).toHaveAttribute('href', '/login')
  await expect(page.locator('.ev-matrix .ev-cell')).toHaveCount(72)
  // the whole page is as wide as the phone, the matrix and an open table of measurements included
  const wide = () => page.evaluate(() => Math.max(document.documentElement.scrollWidth, ...[...document.querySelectorAll('.ev *')].map(e => e.getBoundingClientRect().right)) - window.innerWidth)
  expect(await wide(), 'nothing wider than the phone').toBeLessThanOrEqual(1)
  const cell = page.getByRole('button', { name: 'Interest-rate swap, NPV: benchmarked', exact: true })
  const box = await cell.boundingBox()
  expect(box.height).toBeGreaterThanOrEqual(44)                        // a finger's target
  await expect(cell.locator('.ev-m')).toHaveText('NPV')
  await page.screenshot({ path: 'e2e/.out/shots/evidence-phone-top.png' })
  await page.locator('.ev-matrix').screenshot({ path: 'e2e/.out/shots/evidence-phone-matrix.png' })
  // the finding's button opens the cap's value and brings its evidence into view
  await page.getByRole('button', { name: /A cap was priced/ }).click()
  expect(await wide(), 'nothing wider than the phone with a finding open').toBeLessThanOrEqual(1)
  await page.getByRole('button', { name: 'SEE WHAT CHECKS IT NOW' }).click()
  const detail = page.locator('.ev-detail')
  await expect(detail.getByRole('heading', { level: 2 })).toContainText('Cap, floor, collar · NPV')
  await expect(detail).toBeInViewport()
  const card = detail.locator('[data-card="cap-floor-against-bachelier"]')
  await card.getByRole('button', { name: /SHOW THE 21 MEASUREMENTS/ }).click()
  await expect(card.locator('.ev-table tbody tr')).toHaveCount(21)
  expect(await wide(), 'nothing wider than the phone with a table open').toBeLessThanOrEqual(1)
  await card.screenshot({ path: 'e2e/.out/shots/evidence-phone-card.png' })
  expect(errors).toEqual([])
  await ctx.close()
})
