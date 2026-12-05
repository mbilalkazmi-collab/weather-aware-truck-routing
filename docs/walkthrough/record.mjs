// Records the walkthrough video of a running app with Playwright, timing each scene to its narration.
// Usage (from frontend/, which has @playwright/test installed):
//   node ../docs/walkthrough/record.mjs <app-url> <audio-dir-with-durations.json> <out-dir>
// Then docs/walkthrough/build.sh merges the narration onto the video.
import fs from 'node:fs'
import { createRequire } from 'node:module'
import path from 'node:path'

// Resolve Playwright from the current directory (frontend/), not from this file's folder.
const { chromium } = createRequire(path.join(process.cwd(), 'package.json'))('@playwright/test')

const [appUrl, audioDir, outDir] = process.argv.slice(2)
const durations = Object.fromEntries(
  JSON.parse(fs.readFileSync(path.join(audioDir, 'durations.json'), 'utf8')).map((d) => [d.id, d.duration]),
)
const REPO = 'https://github.com/mbilalkazmi-collab/weather-aware-truck-routing'
const W = 1440
const H = 900

const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const context = await browser.newContext({
  viewport: { width: W, height: H },
  recordVideo: { dir: outDir, size: { width: W, height: H } },
})
const page = await context.newPage()
const t0 = Date.now()
const timeline = []
const sleep = (ms) => page.waitForTimeout(ms)

/** Run `actions`, then hold until narration (+extra seconds of visuals) has played. */
async function scene(id, extraS, actions) {
  const start = (Date.now() - t0) / 1000
  timeline.push({ id, start })
  await actions()
  const end = start + durations[id] + extraS
  const left = end - (Date.now() - t0) / 1000
  if (left > 0) await sleep(left * 1000)
}

async function scroll(y) {
  await page.mouse.wheel(0, y)
  await sleep(900)
}

await page.goto(appUrl)
await page.getByRole('button', { name: 'Plan routes' }).waitFor()
await sleep(1500)

await scene('intro', 3, async () => {})

await scene('inputs', 12, async () => {
  const origin = page.getByLabel('Origin')
  await origin.fill('')
  await origin.pressSequentially('Chicago, IL', { delay: 70 })
  const dest = page.getByLabel('Destination')
  await dest.fill('')
  await dest.pressSequentially('Denver, CO', { delay: 70 })
  await page.getByLabel('Load (lb)').fill('42000')
  await sleep(1500)
  await page.getByRole('button', { name: 'Plan routes' }).click()
  await page.locator('[data-testid^="route-card-"]').first().waitFor({ timeout: 120_000 })
})

await scene('routes', 8, async () => {
  const cards = page.locator('[data-testid^="route-card-"]')
  const count = await cards.count() // usually 3; fewer if the router found fewer distinct routes
  for (let i = 0; i < count; i++) {
    await cards.nth(i).hover()
    await sleep(2500)
  }
  await cards.first().click()
})

await scene('checkpoints', 10, async () => {
  // Clicking a table row centres the map on that checkpoint and opens its popup.
  const rows = page.locator('.checkpoints tbody tr')
  await rows.first().scrollIntoViewIfNeeded()
  const n = await rows.count()
  await rows.nth(Math.floor(n / 2)).click()
  await sleep(7000)
  await rows.nth(Math.floor(n / 3)).click()
  await sleep(5000)
  await page.locator('.table-wrap').hover()
  await scroll(400)
  await scroll(400)
})

await scene('interval', 10, async () => {
  await page.keyboard.press('Escape')
  await page.locator('.sidebar').evaluate((el) => el.scrollTo({ top: 0, behavior: 'smooth' }))
  await sleep(1000)
  await page.getByRole('button', { name: '10 mi' }).click()
  await page.getByText('every 10 mi').waitFor({ timeout: 120_000 }) // rendered only once the re-plan is done
  await sleep(3000)
})

await scene('heatmap', 16, async () => {
  const slider = page.getByLabel('Forecast hour after departure')
  const box = await slider.boundingBox()
  await page.mouse.move(box.x + 4, box.y + box.height / 2)
  await page.mouse.down()
  for (let i = 0; i <= 60; i++) {
    await page.mouse.move(box.x + 4 + ((box.width - 8) * i) / 60, box.y + box.height / 2)
    await sleep(120)
  }
  await page.mouse.up()
  await sleep(1500)
  await page.getByRole('button', { name: 'Play' }).click()
  await sleep(14000)
  await page.getByRole('button', { name: 'Pause' }).click()
})

await scene('logic', 8, async () => {
  await page.goto(`${REPO}/blob/main/docs/DECISIONS.md`)
  await sleep(3000)
  for (let i = 0; i < 6; i++) await scroll(450)
})

await scene('code', 12, async () => {
  await page.goto(`${REPO}/blob/main/backend/routing/risk.py`)
  await sleep(4000)
  await scroll(600)
  await scroll(600)
  await page.goto(`${REPO}/blob/main/backend/routing/recommend.py`)
  await sleep(4000)
  await scroll(500)
  await page.goto(`${REPO}#architecture`)
  await sleep(3000)
})

await scene('tests', 6, async () => {
  await page.goto(`${REPO}/actions`)
  await sleep(4000)
})

const video = page.video()
await context.close()
await browser.close()
fs.writeFileSync(path.join(outDir, 'timeline.json'), JSON.stringify(timeline, null, 1))
console.log('video', await video.path())
console.log(JSON.stringify(timeline))
