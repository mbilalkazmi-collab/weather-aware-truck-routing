import { expect, test, type Page } from '@playwright/test'
// Captured from one live /api/plan/ request for Chicago to Denver at 25 mi.
import chicagoDenver from './fixtures/chicago-denver.json' with { type: 'json' }

test.beforeEach(async ({ page }) => {
  // Exercise the real MapLibre layers and WebGL without fetching live basemap tiles.
  await page.route('https://tiles.openfreemap.org/**', (route) => route.fulfill({
    json: {
      version: 8,
      sources: {},
      layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#eceff2' } }],
    },
  }))
})

async function planTrip(page: Page) {
  await page.goto('/')
  await page.getByRole('button', { name: 'Plan routes' }).click()
}

const routeName = (id: number) => `Route ${String.fromCharCode(65 + id)}`
const recommendedId = chicagoDenver.recommended_route_id

test.describe('successful plan', () => {
  test.beforeEach(async ({ page }) => {
    await page.route('**/api/plan/', (route) => {
      expect(route.request().method()).toBe('POST')
      // Echo the interval so the UI can show the result of the new request.
      const { interval_mi } = route.request().postDataJSON()
      return route.fulfill({ json: { ...chicagoDenver, interval_mi } })
    })
    await planTrip(page)
  })

  test('renders three route cards and selects the recommendation on the map', async ({ page }) => {
    const options = page.getByRole('region', { name: 'Route options' })
    await expect(options.getByRole('button')).toHaveCount(3)
    const recommended = options.getByTestId(`route-card-${recommendedId}`)
    await expect(recommended.getByText('Recommended', { exact: true })).toBeVisible()
    await expect(recommended).toHaveAttribute('aria-pressed', 'true')
    await expect(page.getByTestId('map').locator('canvas')).toBeVisible()
    await expect(page.getByTitle('Truck position at the selected forecast hour')).toBeVisible()
  })

  test('updates the checkpoint table when a different route is selected', async ({ page }) => {
    const checkpoints = page.getByRole('region', { name: 'Checkpoints' })
    const alternate = chicagoDenver.routes.find((route) => route.id !== recommendedId)!
    await expect(checkpoints.getByRole('heading')).toContainText(`${routeName(recommendedId)} checkpoints`)
    const card = page.getByTestId(`route-card-${alternate.id}`)
    await card.click()
    await expect(card).toHaveAttribute('aria-pressed', 'true')
    await expect(checkpoints.getByRole('heading')).toContainText(`${routeName(alternate.id)} checkpoints`)
    await expect(checkpoints.getByRole('row')).toHaveCount(alternate.checkpoints.length + 1)
  })

  test('updates the forecast time label from hour 0 to hour 48', async ({ page }) => {
    const slider = page.getByRole('slider', { name: 'Forecast hour after departure' })
    await expect(slider).toHaveValue('0')
    const time = page.getByTestId('slider-time')
    const departureLabel = await time.innerText()
    await slider.press('End')
    await expect(slider).toHaveValue('48')
    await expect(page.getByText('+48 h', { exact: true })).toBeVisible()
    await expect(time).not.toHaveText(departureLabel)
  })

  test('re-plans the same trip when the checkpoint interval changes', async ({ page }) => {
    const checkpoints = page.getByRole('region', { name: 'Checkpoints' }).getByRole('heading')
    await expect(checkpoints).toContainText('every 25 mi')
    for (const interval of [50, 10]) {
      const request = page.waitForRequest((req) => req.url().endsWith('/api/plan/') && req.method() === 'POST')
      const button = page.getByRole('button', { name: `${interval} mi` })
      await button.click()
      expect((await request).postDataJSON()).toMatchObject({
        origin: 'Chicago, IL',
        destination: 'Denver, CO',
        load_lb: 42000,
        interval_mi: interval,
      })
      await expect(button).toHaveAttribute('aria-pressed', 'true')
      await expect(checkpoints).toContainText(`every ${interval} mi`)
    }
  })
})

test('shows the API validation message for HTTP 400', async ({ page }) => {
  await page.route('**/api/plan/', (route) => route.fulfill({
    status: 400,
    json: { origin: ['Place not found in the US.'] },
  }))
  await planTrip(page)
  await expect(page.getByRole('alert')).toHaveText('origin: Place not found in the US.')
  await expect(page.getByRole('button', { name: 'Plan routes' })).toBeEnabled()
  await expect(page.getByRole('region', { name: 'Route options' })).toHaveCount(0)
})
