import { chromium } from '@playwright/test'
const out = process.argv[2]
const browser = await chromium.launch({ args: ['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'] })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
page.on('console', m => { if (m.type() === 'error') console.log('console:', m.text()) })
await page.goto('http://127.0.0.1:8000/')
await page.getByRole('button', { name: 'Plan routes' }).click()
await page.getByTestId('route-card-0').waitFor({ timeout: 60000 })
await page.waitForTimeout(2500)
await page.screenshot({ path: out + '/s1.png' })
await page.getByLabel('Forecast hour after departure').fill('30')
await page.waitForTimeout(800)
await page.screenshot({ path: out + '/s2.png' })
await browser.close()
