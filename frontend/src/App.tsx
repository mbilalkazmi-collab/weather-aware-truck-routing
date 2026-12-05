import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchPlan } from './api'
import CheckpointTable from './components/CheckpointTable'
import MapView from './components/MapView'
import RouteList from './components/RouteList'
import TimeSlider from './components/TimeSlider'
import TripForm from './components/TripForm'
import { RISK_COLORS, RISK_LABELS, RISK_LEVELS } from './risk'
import type { Plan, PlanRequest } from './types'

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [planVersion, setPlanVersion] = useState(0) // remounts the slider (stops Play) on each new plan
  const [selectedId, setSelectedId] = useState(0)
  const [hour, setHour] = useState(0)
  const [focusIndex, setFocusIndex] = useState<number | null>(null) // checkpoint row clicked in the table
  const [showHeatmap, setShowHeatmap] = useState(true)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const inFlight = useRef<AbortController | null>(null)

  const submit = useCallback(async (req: PlanRequest) => {
    inFlight.current?.abort()
    const ctrl = new AbortController()
    inFlight.current = ctrl
    setLoading(true)
    setError('')
    try {
      const result = await fetchPlan(req, ctrl.signal)
      if (ctrl.signal.aborted) return
      setPlan(result)
      setPlanVersion((v) => v + 1)
      setSelectedId(result.recommended_route_id)
      setFocusIndex(null)
      setHour(0)
    } catch (e) {
      if (!ctrl.signal.aborted) setError((e as Error).message)
    } finally {
      if (inFlight.current === ctrl) setLoading(false)
    }
  }, [])

  useEffect(() => () => inFlight.current?.abort(), [])

  const selected = plan?.routes[selectedId]

  return (
    <div className="app">
      <aside className="sidebar">
        <header>
          <h1>Weather-Aware Truck Routing</h1>
          <p>Three routes, forecast at each checkpoint's ETA, ranked by Severe → High miles → average risk → time.</p>
        </header>
        <TripForm loading={loading} hasPlan={plan !== null} onSubmit={submit} />
        {loading && <p className="status">Fetching routes and forecasts… (≈10 s)</p>}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {plan && <RouteList plan={plan} selectedId={selectedId} onSelect={setSelectedId} />}
        {plan && selected && <CheckpointTable route={selected} intervalMi={plan.interval_mi} onFocus={setFocusIndex} />}
        <footer>
          Routing © OSRM / OpenStreetMap · Geocoding Nominatim · Weather Open-Meteo
        </footer>
      </aside>
      <main className="map-pane">
        <MapView
          plan={plan}
          selectedId={selectedId}
          focusIndex={focusIndex}
          hour={hour}
          showHeatmap={showHeatmap}
          onSelect={(id) => {
            setSelectedId(id)
            setFocusIndex(null)
          }}
        />
        <div className="map-legend" aria-label="Risk levels">
          {RISK_LEVELS.map((l) => (
            <span key={l}>
              <i style={{ background: RISK_COLORS[l] }} />
              {RISK_LABELS[l]}
            </span>
          ))}
        </div>
        {plan && (
          <TimeSlider
            key={planVersion}
            start={plan.heatmap.start}
            maxHour={plan.heatmap.hours - 1}
            hour={hour}
            onChange={setHour}
            showHeatmap={showHeatmap}
            onToggleHeatmap={setShowHeatmap}
          />
        )}
      </main>
    </div>
  )
}
