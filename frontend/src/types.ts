export type RiskLevel = 'LOW' | 'MODERATE' | 'HIGH' | 'SEVERE' | 'NO_TRAVEL'

export interface Place {
  name: string
  lat: number
  lon: number
}

export interface Checkpoint {
  lon: number
  lat: number
  mile: number
  elapsed_s: number
  eta: string
  forecast_hour: string
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
  risk: RiskLevel
  risk_score: number
  reasons: string[]
  segment_mi: number
}

export interface Route {
  id: number
  rank: number
  distance_mi: number
  duration_s: number
  arrival: string
  geometry: [number, number][]
  checkpoints: Checkpoint[]
  miles_by_risk: Record<RiskLevel, number>
  avg_risk: number
  max_risk: RiskLevel
}

export interface HeatPoint {
  lon: number
  lat: number
  index: number[] // continuous 0-4 risk index for each hour after `start`
}

export interface Plan {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
  interval_mi: number
  routes: Route[]
  recommended_route_id: number
  recommendation_reason: string
  has_no_travel: boolean
  heatmap: { start: string; hours: number; spacing_deg: number; points: HeatPoint[] }
}

export interface PlanRequest {
  origin: string
  destination: string
  departure: string // ISO 8601 with offset
  load_lb: number
  interval_mi: 10 | 25 | 50
}
