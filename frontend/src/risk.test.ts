import { describe, expect, it } from 'vitest'
import { formatDuration, interpolate, positionAt } from './risk'
import type { Route } from './types'

describe('formatDuration', () => {
  it('formats hours and minutes', () => {
    expect(formatDuration(0)).toBe('0 m')
    expect(formatDuration(59 * 60)).toBe('59 m')
    expect(formatDuration(3600 + 5 * 60)).toBe('1 h 05 m')
  })
})

describe('interpolate', () => {
  it('is linear inside and clamped outside', () => {
    expect(interpolate([0, 10], [0, 100], 2.5)).toBe(25)
    expect(interpolate([0, 10], [0, 100], -1)).toBe(0)
    expect(interpolate([0, 10], [0, 100], 11)).toBe(100)
  })
})

describe('positionAt', () => {
  // Straight north-south route of ~69.1 mi (1 degree of latitude), 2 hours.
  const route = {
    id: 0,
    distance_mi: 69.1,
    duration_s: 7200,
    geometry: [
      [-100, 40],
      [-100, 41],
    ],
    checkpoints: [
      { mile: 0, elapsed_s: 0 },
      { mile: 69.1, elapsed_s: 7200 },
    ],
  } as unknown as Route

  it('places the truck by elapsed time', () => {
    const [lon, lat] = positionAt(route, 3600)!
    expect(lon).toBeCloseTo(-100)
    expect(lat).toBeCloseTo(40.5, 2)
  })

  it('is null before departure and after arrival', () => {
    expect(positionAt(route, -1)).toBeNull()
    expect(positionAt(route, 7201)).toBeNull()
  })
})
