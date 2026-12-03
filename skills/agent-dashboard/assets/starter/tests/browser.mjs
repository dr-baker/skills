import assert from 'node:assert/strict'
import { copyFile, mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { chromium } from 'playwright-core'

// Replace these two fixture-specific journeys when adapting the examples.
// Keep an independent expected result and exercise both the user and SDK paths.
const browser = await chromium.launch({
  channel: process.env.PW_CHANNEL || 'chrome',
  ...(process.env.CHROME_BIN && { executablePath: process.env.CHROME_BIN }),
})
const viewports = [{ width: 1280, height: 840 }, { width: 320, height: 740 }]

async function checkReport(filename, component, check) {
  const dir = await mkdtemp(join(tmpdir(), 'report-offline-'))
  try {
    const file = join(dir, filename)
    await copyFile(new URL('../dist/' + filename, import.meta.url), file)
    const url = pathToFileURL(file).href
    for (const viewport of viewports) {
      const context = await browser.newContext({ offline: true, viewport, reducedMotion: 'reduce' })
      try {
        const page = await context.newPage()
        const problems = []
        page.on('pageerror', error => problems.push(error.message))
        page.on('requestfailed', request => problems.push(request.url() + ': ' + request.failure()?.errorText))
        page.on('request', request => {
          if (request.url() !== url && !/^(data|blob):/.test(request.url())) problems.push(request.url())
        })
        await page.goto(url)
        await page.waitForFunction(name => window.agent?.snapshot().some(item => item.component === name), component)
        await page.locator('.recharts-surface').first().waitFor({ state: 'visible' })
        await check(page, component)
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'page overflows horizontally')
        assert.deepEqual(problems, [], 'standalone file needed an asset or raised an exception')
        console.log(filename, viewport.width + 'px', 'OK')
      } finally {
        await context.close()
      }
    }
  } finally {
    await rm(dir, { recursive: true, force: true })
  }
}

async function snapshot(page, name) {
  return page.evaluate(name => window.agent.snapshot().find(item => item.component === name), name)
}

async function act(page, name, action, value) {
  return page.evaluate(async ({ name, action, value }) => {
    const item = window.agent.snapshot().find(item => item.component === name)
    if (!item.actions.includes(action)) throw Error('Unadvertised action ' + action)
    return window.agent.act({ steps: [{ ref: item.ref, action, args: [value] }] })
  }, { name, action, value })
}

const week1 = { Desk: -6, Dispatch: 9, Bay: 0, Returns: null }
const week2 = { Desk: 5, Dispatch: -8, Bay: 0, Returns: -2 }
async function checkGaps(page, item, expected) {
  const asPairs = item.readings.map(row => [row.team, row.gap])
  assert.deepEqual(Object.fromEntries(asPairs), expected)
  const rows = page.getByRole('table').locator('tbody tr')
  const visible = await rows.evaluateAll(rows => rows.map(row => Array.from(row.cells, cell => cell.innerText.trim())))
  assert.equal(visible.length, asPairs.length)
  for (const [i, [team, gap]] of asPairs.entries()) {
    const cells = visible[i]
    assert(cells.includes(team), 'table and SDK row orders differ for ' + team)
    const display = cells.at(-1).replaceAll('−', '-')
    if (gap === null) assert.doesNotMatch(display, /\d/, 'missing hours rendered numerically')
    else {
      assert.match(display, /\d/, 'a measured zero must remain visible')
      assert.equal(Number(display.match(/[-+]?\d+/)[0]), gap, 'visible gap for ' + team)
    }
  }
}

async function checkSignedMarks(page, expected) {
  const plot = page.locator('[data-chart]').first()
  const axis = await plot.locator('.recharts-reference-line-line').boundingBox()
  assert(axis && axis.width > 50, 'zero reference is missing')
  const zeroY = axis.y + axis.height / 2
  const centers = {}
  for (const team of Object.keys(expected)) {
    const tick = await plot.getByText(team, { exact: true }).boundingBox()
    assert(tick, 'missing tick for ' + team)
    centers[team] = tick.x + tick.width / 2
  }
  const seen = []
  for (const mark of await plot.locator('.recharts-bar-rectangle path').all()) {
    const rect = await mark.boundingBox()
    if (!rect || rect.height < 1) continue
    const center = rect.x + rect.width / 2
    const team = Object.keys(centers).sort((a, b) => Math.abs(centers[a] - center) - Math.abs(centers[b] - center))[0]
    const value = expected[team]
    assert(Number.isFinite(value) && value !== 0, 'unexpected nonzero bar for ' + team)
    const nearZero = value < 0 ? rect.y : rect.y + rect.height
    assert(Math.abs(nearZero - zeroY) < 2, team + ' bar points the wrong way or misses zero')
    seen.push(team)
    if (value < 0) {
      await mark.hover()
      const tip = plot.locator('.recharts-tooltip-wrapper')
      await tip.waitFor({ state: 'visible' })
      const text = (await tip.innerText()).replaceAll('−', '-')
      assert(text.includes(String(value)), 'tooltip did not report signed value for ' + team)
    }
  }
  assert.deepEqual(seen.sort(), Object.keys(expected).filter(team => expected[team]).sort())
  await page.mouse.move(0, 0)
}

async function staffing(page, name) {
  let item = await snapshot(page, name)
  assert.equal(item.selection.period, 'Week 1')
  await checkGaps(page, item, week1)
  await checkSignedMarks(page, week1)
  assert.deepEqual((await snapshot(page, name)).selection, item.selection, 'hover changed committed selection')

  const first = page.getByRole('radio', {name: 'Week 1', exact: true})
  assert(await first.isChecked())
  await first.focus()
  await first.press('ArrowRight')
  assert(await page.getByRole('radio', {name: 'Week 2', exact: true}).isChecked())
  item = await snapshot(page, name)
  assert.equal(item.selection.period, 'Week 2')
  await checkGaps(page, item, week2)

  const sortButton = page.getByRole('button', { name: 'Gap', exact: true })
  await sortButton.focus()
  await sortButton.press('Enter')
  assert.equal((await snapshot(page, name)).selection.sort, 'gap-desc')
  assert((await act(page, name, 'sortRows', 'gap-asc')).ok)
  item = await snapshot(page, name)
  assert.deepEqual(item.readings.map(row => row.gap), [-8, -2, 0, 5])
  await checkGaps(page, item, week2)
  assert((await act(page, name, 'selectPeriod', 'Week 1')).ok)
  assert(await first.isChecked())
  item = await snapshot(page, name)
  await checkGaps(page, item, week1)
  assert.deepEqual(item.readings.map(row => row.gap), [-6, 0, 9, null], 'missing values must sort after actual measurements')
  assert.equal((await act(page, name, 'selectPeriod', 'Week 99')).ok, false)
  assert.deepEqual((await snapshot(page, name)).selection, item.selection, 'rejected action changed state')
}

async function distribution(page, name) {
  assert(await page.locator('path.recharts-line-curve').isVisible(), 'cumulative distribution curve is missing')
  const item = await snapshot(page, name)
  assert.deepEqual([item.readings.within, item.readings.closed, item.readings.pending], [4, 6, 1])
  const target = await snapshot(page, 'radio')
  assert.equal(target.label, 'Time target')
  assert.deepEqual(target.items.map(item => item.label), ['4 h', '8 h', '24 h'])
  assert(await page.getByRole('radio', {name: '8 h', exact: true}).isChecked())
  assert((await act(page, 'radio', 'setValue', '4')).ok)
  assert.equal((await snapshot(page, name)).selection.target, 4)
  assert(await page.getByRole('radio', {name: '4 h', exact: true}).isChecked())
  assert.match(await page.getByRole('region', {name: 'Time to resolution'}).innerText(), /3 of 6/)
  await page.getByLabel('Ticket queue').selectOption('Expedited')
  assert.equal((await snapshot(page, name)).selection.queue, 'Expedited')
  assert((await act(page, name, 'setTarget', 24)).ok)
  const after = await snapshot(page, name)
  assert.equal((await snapshot(page, 'radio')).value, '24')
  assert.deepEqual([after.readings.within, after.readings.closed, after.readings.pending], [5, 5, 0])
  assert(await page.getByRole('radio', { name: '24 h', exact: true }).isChecked())
  assert.match(await page.getByRole('region', { name: 'Time to resolution' }).innerText(), /5 of 5/)
}

try {
  await checkReport('index.html', 'staffing-coverage', staffing)
  await checkReport('distribution.html', 'resolution-times', distribution)
} finally {
  await browser.close()
}
