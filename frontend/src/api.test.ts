import { describe, expect, it } from 'vitest'
import { errorMessage } from './api'

describe('errorMessage', () => {
  it('flattens DRF field errors', () => {
    expect(errorMessage({ origin: ['Place not found in the US.'] })).toBe('origin: Place not found in the US.')
    expect(errorMessage({ detail: 'Upstream down' })).toBe('Upstream down')
    expect(errorMessage({ load_lb: ['Too big.'], interval_mi: ['Bad.'] })).toBe('load lb: Too big. · interval mi: Bad.')
  })

  it('handles non-object bodies', () => {
    expect(errorMessage(null)).toBe('')
  })
})
