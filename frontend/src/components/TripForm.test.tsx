import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import TripForm from './TripForm'

afterEach(cleanup)

it('submits trimmed places, a UTC departure, a numeric load, and the selected interval', () => {
  const onSubmit = vi.fn()
  render(<TripForm hasPlan={false} loading={false} onSubmit={onSubmit} />)
  const localDeparture = '2026-12-05T14:30'
  fireEvent.change(screen.getByLabelText('Origin'), { target: { value: ' Dallas, TX ' } })
  fireEvent.change(screen.getByLabelText('Destination'), { target: { value: ' Denver, CO ' } })
  fireEvent.change(screen.getByLabelText('Departure'), { target: { value: localDeparture } })
  fireEvent.change(screen.getByLabelText('Load (lb)'), { target: { value: '45000' } })
  fireEvent.click(screen.getByRole('button', { name: '10 mi' }))
  expect(screen.getByRole('button', { name: '10 mi' })).toHaveAttribute('aria-pressed', 'true')
  expect(onSubmit).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Plan routes' }))
  expect(onSubmit).toHaveBeenCalledExactlyOnceWith({
    origin: 'Dallas, TX',
    destination: 'Denver, CO',
    departure: new Date(localDeparture).toISOString(),
    load_lb: 45000,
    interval_mi: 10,
  })
})

it('immediately resubmits with the newly selected interval when a plan exists', () => {
  const onSubmit = vi.fn()
  render(<TripForm hasPlan loading={false} onSubmit={onSubmit} />)
  fireEvent.click(screen.getByRole('button', { name: '50 mi' }))
  expect(onSubmit).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ interval_mi: 50 }))
  expect(screen.getByRole('button', { name: '25 mi' })).toHaveAttribute('aria-pressed', 'false')
  expect(screen.getByRole('button', { name: '50 mi' })).toHaveAttribute('aria-pressed', 'true')
})

it('disables submission and all interval buttons while planning', () => {
  render(<TripForm hasPlan loading onSubmit={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Planning…' })).toBeDisabled()
  for (const interval of [10, 25, 50]) {
    expect(screen.getByRole('button', { name: `${interval} mi` })).toBeDisabled()
  }
})
