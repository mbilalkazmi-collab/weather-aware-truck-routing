import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { formatTime } from '../risk'
import TimeSlider from './TimeSlider'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

const start = '2026-12-05T12:00:00Z'

it('shows the forecast time and reports slider and heatmap changes', () => {
  const onChange = vi.fn()
  const onToggleHeatmap = vi.fn()
  render(<TimeSlider {...{ start, onChange, onToggleHeatmap }} maxHour={48} hour={2} showHeatmap />)
  const slider = screen.getByRole('slider', { name: 'Forecast hour after departure' })
  expect(slider).toHaveAttribute('min', '0')
  expect(slider).toHaveAttribute('max', '48')
  expect(slider).toHaveValue('2')
  expect(screen.getByText('+2 h')).toBeVisible()
  expect(screen.getByTestId('slider-time')).toHaveTextContent(formatTime('2026-12-05T14:00:00Z'))
  fireEvent.change(slider, { target: { value: '48' } })
  expect(onChange).toHaveBeenCalledExactlyOnceWith(48)
  fireEvent.click(screen.getByRole('checkbox', { name: 'Heatmap' }))
  expect(onToggleHeatmap).toHaveBeenCalledExactlyOnceWith(false)
})

it('advances while playing, wraps at hour 48, and stops when paused', () => {
  vi.useFakeTimers()
  let hour = 47
  // The slider passes a functional updater so ticks never use a stale hour.
  const onChange = vi.fn((update: number | ((h: number) => number)) => {
    hour = typeof update === 'function' ? update(hour) : update
  })
  const props = { start, maxHour: 48, onChange, onToggleHeatmap: vi.fn(), showHeatmap: true }
  render(<TimeSlider {...props} hour={hour} />)
  fireEvent.click(screen.getByRole('button', { name: 'Play' }))
  act(() => vi.advanceTimersByTime(250))
  expect(hour).toBe(48)
  act(() => vi.advanceTimersByTime(250))
  expect(hour).toBe(0)
  fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
  act(() => vi.advanceTimersByTime(1000))
  expect(onChange).toHaveBeenCalledTimes(2)
})
