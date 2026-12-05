import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { formatTime } from '../risk'
import type { Plan, Route } from '../types'
import CheckpointTable from './CheckpointTable'
import RouteList from './RouteList'

afterEach(cleanup)

const departure = '2026-12-05T12:00:00Z'
const arrival = '2026-12-05T13:00:00Z'
const route: Route = {
  id: 0,
  rank: 2,
  distance_mi: 50,
  duration_s: 3600,
  arrival,
  geometry: [[-100, 40], [-99, 40]],
  checkpoints: [{
    lon: -99,
    lat: 40,
    mile: 50,
    elapsed_s: 3600,
    eta: arrival,
    forecast_hour: arrival,
    wind_mph: 38,
    gust_mph: 50,
    rain_in_hr: 0.12,
    snow_in_hr: 0.4,
    risk: 'HIGH',
    risk_score: 2,
    reasons: ['Wind 38 mph'],
    segment_mi: 25,
  }],
  miles_by_risk: { LOW: 25, MODERATE: 0, HIGH: 25, SEVERE: 0, NO_TRAVEL: 0 },
  avg_risk: 1,
  max_risk: 'HIGH',
}
const plan: Plan = {
  origin: { name: 'Origin', lon: -100, lat: 40 },
  destination: { name: 'Destination', lon: -99, lat: 40 },
  departure,
  load_lb: 35000,
  interval_mi: 25,
  routes: [route, { ...route, id: 1, rank: 1 }, { ...route, id: 2, rank: 3 }],
  recommended_route_id: 1,
  recommendation_reason: 'Fewest High miles.',
  has_no_travel: false,
  heatmap: { start: departure, hours: 49, spacing_deg: 0.25, points: [] },
}

it('orders route cards by rank and distinguishes the recommended and selected routes', () => {
  const onSelect = vi.fn()
  render(<RouteList plan={plan} selectedId={0} onSelect={onSelect} />)
  const [recommended, selected, third] = screen.getAllByRole('button')
  expect(within(recommended).getByText('Route B')).toBeVisible()
  expect(within(recommended).getByText('Recommended')).toBeVisible()
  expect(recommended).toHaveTextContent(plan.recommendation_reason)
  expect(recommended).toHaveAttribute('aria-pressed', 'false')
  expect(within(selected).getByText('Route A')).toBeVisible()
  expect(within(selected).getByText('#2')).toBeVisible()
  expect(selected).toHaveAttribute('aria-pressed', 'true')
  expect(within(third).getByText('Route C')).toBeVisible()
  expect(within(third).getByText('#3')).toBeVisible()
  fireEvent.click(third)
  expect(onSelect).toHaveBeenCalledExactlyOnceWith(2)
})

it('shows the warning when the recommendation still crosses No Travel conditions', () => {
  render(<RouteList plan={{ ...plan, has_no_travel: true }} selectedId={1} onSelect={vi.fn()} />)
  expect(screen.getByRole('alert')).toHaveTextContent('Every route crosses No Travel conditions')
})

it('shows checkpoint ETA, risk, weather units, and the risk reason', () => {
  const onFocus = vi.fn()
  render(<CheckpointTable route={route} intervalMi={25} onFocus={onFocus} />)
  expect(screen.getByRole('heading')).toHaveTextContent('Route A checkpoints every 25 mi · 1 total')
  const table = screen.getByRole('table')
  expect(within(table).getByRole('columnheader', { name: 'ETA' })).toBeVisible()
  const [, checkpoint] = within(table).getAllByRole('row')
  expect(checkpoint).toHaveAttribute('title', 'Wind 38 mph')
  expect(within(checkpoint).getAllByRole('cell').map((cell) => cell.textContent)).toEqual([
    '50', formatTime(arrival), 'High', '38 mph', '0.12″', '0.40″',
  ])
  fireEvent.click(checkpoint)
  expect(onFocus).toHaveBeenCalledExactlyOnceWith(0)
})
