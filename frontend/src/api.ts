import type { Plan, PlanRequest } from './types'

/** POST /api/plan/. Throws an Error with a readable message on failure. */
export async function fetchPlan(req: PlanRequest, signal?: AbortSignal): Promise<Plan> {
  const resp = await fetch('/api/plan/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
    signal,
  })
  const body = await resp.json().catch(() => ({}))
  if (!resp.ok) throw new Error(errorMessage(body) || `Request failed (${resp.status})`)
  return body as Plan
}

/** Flatten DRF error bodies ({detail} or {field: [msgs]}) into one line. */
export function errorMessage(body: unknown): string {
  if (!body || typeof body !== 'object') return ''
  return Object.entries(body as Record<string, unknown>)
    .map(([field, msg]) => {
      const text = Array.isArray(msg) ? msg.join(' ') : String(msg)
      return field === 'detail' || field === 'non_field_errors' ? text : `${field.replace('_', ' ')}: ${text}`
    })
    .join(' · ')
}
