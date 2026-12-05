import type { Checkpoint, RiskLevel, Route } from './types'

export const RISK_LEVELS: RiskLevel[] = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL']

export const RISK_COLORS: Record<RiskLevel, string> = {
  LOW: '#16a34a',
  MODERATE: '#eab308', // yellow: pair with dark text (see RISK_TEXT)
  HIGH: '#f97316',
  SEVERE: '#dc2626',
  NO_TRAVEL: '#7e22ce',
}

/** Readable text colour on each risk colour (yellow needs dark text for contrast). */
export const RISK_TEXT: Record<RiskLevel, string> = {
  LOW: '#fff',
  MODERATE: '#422006',
  HIGH: '#fff',
  SEVERE: '#fff',
  NO_TRAVEL: '#fff',
}

export function formatRiskMiles(mi: number): string {
  if (mi > 0 && mi < 0.1) return '<0.1'
  return mi < 10 ? mi.toFixed(1) : mi.toFixed(0)
}

export const RISK_LABELS: Record<RiskLevel, string> = {
  LOW: 'Low',
  MODERATE: 'Moderate',
  HIGH: 'High',
  SEVERE: 'Severe',
  NO_TRAVEL: 'No Travel',
}

/** Heatmap colour stops for the continuous 0-4 index (integer stops = level colours). */
export const HEAT_STOPS: [number, string][] = [
  [0, 'rgba(22,163,74,0.15)'],
  [1, RISK_COLORS.MODERATE],
  [2, RISK_COLORS.HIGH],
  [3, RISK_COLORS.SEVERE],
  [4, RISK_COLORS.NO_TRAVEL],
]

export function formatDuration(seconds: number): string {
  const totalMin = Math.round(seconds / 60)
  const h = Math.floor(totalMin / 60)
  const m = totalMin % 60
  return h ? `${h} h ${m.toString().padStart(2, '0')} m` : `${m} m`
}

export function formatTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' })
}

export function formatMiles(mi: number): string {
  return `${Math.round(mi).toLocaleString()} mi`
}

/** Route label used everywhere in the UI (routes are numbered in router order). */
export const routeName = (route: Route) => `Route ${String.fromCharCode(65 + route.id)}`

function haversineMi([lon1, lat1]: [number, number], [lon2, lat2]: [number, number]): number {
  const rad = Math.PI / 180
  const h =
    Math.sin(((lat2 - lat1) * rad) / 2) ** 2 +
    Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(((lon2 - lon1) * rad) / 2) ** 2
  return 2 * 3958.7613 * Math.asin(Math.sqrt(h))
}

/** Linear interpolation of y at x over ascending xs (clamped to the ends). */
export function interpolate(xs: number[], ys: number[], x: number): number {
  if (x <= xs[0]) return ys[0]
  if (x >= xs[xs.length - 1]) return ys[ys.length - 1]
  let i = 1
  while (xs[i] < x) i++
  const f = (x - xs[i - 1]) / (xs[i] - xs[i - 1] || 1)
  return ys[i - 1] + f * (ys[i] - ys[i - 1])
}

const cumCache = new WeakMap<Route, number[]>()

/** Cumulative miles at each geometry vertex, computed once per route (the slider calls this per tick). */
function cumulativeMiles(route: Route): number[] {
  let cum = cumCache.get(route)
  if (!cum) {
    const g = route.geometry
    cum = [0]
    for (let i = 1; i < g.length; i++) cum.push(cum[i - 1] + haversineMi(g[i - 1], g[i]))
    cumCache.set(route, cum)
  }
  return cum
}

/**
 * Where the truck is `elapsedS` seconds after departure: the elapsed time is
 * converted to a mile via the checkpoints' (mile, elapsed) pairs, then that
 * mile is located on the route geometry. Returns null before departure or
 * after arrival.
 */
export function positionAt(route: Route, elapsedS: number): [number, number] | null {
  if (elapsedS < 0 || elapsedS > route.duration_s) return null
  const cps: Checkpoint[] = route.checkpoints
  const mile = interpolate(
    cps.map((c) => c.elapsed_s),
    cps.map((c) => c.mile),
    elapsedS,
  )
  const geom = route.geometry
  const cum = cumulativeMiles(route)
  // Geometry is thinned, so rescale its length to the route distance before locating the mile.
  const target = (mile / route.distance_mi) * cum[cum.length - 1]
  return [interpolate(cum, geom.map((p) => p[0]), target), interpolate(cum, geom.map((p) => p[1]), target)]
}
