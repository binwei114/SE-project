/*
 * Browser-level page timing for SE-project page-load checks.
 *
 * This measures public pages through the same local SSH tunnel used for the
 * project demo. It creates a fresh browser context per sample and disables the
 * HTTP cache so each sample is a cold page load.
 *
 * Usage:
 *   NODE_PATH=frontend/node_modules node scripts/perf/page_timing.cjs \
 *     --base-url http://127.0.0.1:8000 \
 *     --output /tmp/page-timing.json
 */

const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright')

function parseArgs() {
  const args = process.argv.slice(2)
  const result = {
    baseUrl: 'http://127.0.0.1:8000',
    output: '',
    samples: 5,
    paths: ['/mentors', '/mentors/23', '/login'],
  }
  for (let i = 0; i < args.length; i += 1) {
    if (args[i] === '--base-url') result.baseUrl = args[++i]
    else if (args[i] === '--output') result.output = args[++i]
    else if (args[i] === '--samples') result.samples = Number(args[++i])
    else if (args[i] === '--paths') result.paths = args[++i].split(',')
  }
  if (!Number.isInteger(result.samples) || result.samples < 1) {
    throw new Error('--samples must be a positive integer')
  }
  return result
}

function percentile(values, pct) {
  const ordered = [...values].sort((a, b) => a - b)
  const rank = Math.max(1, Math.ceil((pct / 100) * ordered.length))
  return ordered[Math.min(rank - 1, ordered.length - 1)]
}

function summarize(samples) {
  const values = samples.map((item) => item.loadMs).filter((value) => Number.isFinite(value))
  if (values.length === 0) {
    return { count: samples.length, loadMeanMs: null, loadP50Ms: null, loadP95Ms: null, loadMaxMs: null }
  }
  return {
    count: samples.length,
    loadMeanMs: Number((values.reduce((sum, value) => sum + value, 0) / values.length).toFixed(3)),
    loadP50Ms: Number(percentile(values, 50).toFixed(3)),
    loadP95Ms: Number(percentile(values, 95).toFixed(3)),
    loadMaxMs: Number(Math.max(...values).toFixed(3)),
  }
}

(async () => {
  const args = parseArgs()
  const browser = await chromium.launch({
    headless: true,
    channel: process.env.PW_CHANNEL || 'chrome',
  })
  const browserVersion = browser.version()
  const results = []
  try {
    for (const route of args.paths) {
      const samples = []
      for (let i = 0; i < args.samples; i += 1) {
        const context = await browser.newContext({ viewport: { width: 1280, height: 900 } })
        const page = await context.newPage()
        const session = await context.newCDPSession(page)
        await session.send('Network.setCacheDisabled', { cacheDisabled: true })
        await page.goto(`${args.baseUrl}${route}`, {
          waitUntil: 'networkidle',
          timeout: 30000,
        })
        const metrics = await page.evaluate(() => {
          const navigation = performance.getEntriesByType('navigation')[0]
          const resources = performance.getEntriesByType('resource')
          return {
            loadMs: navigation.loadEventEnd - navigation.startTime,
            domContentLoadedMs: navigation.domContentLoadedEventEnd - navigation.startTime,
            responseStartMs: navigation.responseStart - navigation.startTime,
            transferBytes:
              (navigation.transferSize || 0) +
              resources.reduce((sum, item) => sum + (item.transferSize || 0), 0),
            resourceCount: resources.length,
            title: document.title,
            url: location.href,
          }
        })
        samples.push({ ...metrics, sample: i + 1 })
        await context.close()
      }
      results.push({ route, samples, summary: summarize(samples) })
    }
  } finally {
    await browser.close()
  }

  const payload = {
    started_at_utc: new Date().toISOString(),
    base_url: args.baseUrl,
    tool: `Playwright ${require('playwright/package.json').version} / Chrome channel`,
    browser_version: browserVersion,
    viewport: '1280x900',
    cache: 'disabled (fresh browser context per sample)',
    environment: {
      platform: process.platform,
      arch: process.arch,
      node: process.version,
    },
    results,
  }
  if (args.output) {
    fs.mkdirSync(path.dirname(args.output), { recursive: true })
    fs.writeFileSync(args.output, `${JSON.stringify(payload, null, 2)}\n`)
  }
  console.log(JSON.stringify({ base_url: payload.base_url, results }, null, 2))
})().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
