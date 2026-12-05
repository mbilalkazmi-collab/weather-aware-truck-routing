import { useRef, useState, type FormEvent } from 'react'
import type { PlanRequest } from '../types'

const INTERVALS = [10, 25, 50] as const

/** Local "YYYY-MM-DDTHH:mm" for a datetime-local input, one hour from now, on the hour. */
function defaultDeparture(): string {
  const d = new Date(Date.now() + 3600_000)
  d.setMinutes(0, 0, 0)
  const pad = (n: number) => n.toString().padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

interface Props {
  loading: boolean
  hasPlan: boolean
  onSubmit: (req: PlanRequest) => void
}

export default function TripForm({ loading, hasPlan, onSubmit }: Props) {
  const [origin, setOrigin] = useState('Chicago, IL')
  const [destination, setDestination] = useState('Denver, CO')
  const [departure, setDeparture] = useState(defaultDeparture)
  const [load, setLoad] = useState('42000')
  const [interval, setIntervalMi] = useState<PlanRequest['interval_mi']>(25)
  const formRef = useRef<HTMLFormElement>(null)

  const build = (intervalMi = interval): PlanRequest => ({
    origin: origin.trim(),
    destination: destination.trim(),
    departure: new Date(departure).toISOString(),
    load_lb: Number(load),
    interval_mi: intervalMi,
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit(build())
  }

  return (
    <form ref={formRef} className="trip-form" onSubmit={submit} aria-label="Trip details">
      <label>
        Origin
        <input value={origin} onChange={(e) => setOrigin(e.target.value)} required placeholder="City, state or address" />
      </label>
      <label>
        Destination
        <input value={destination} onChange={(e) => setDestination(e.target.value)} required placeholder="City, state or address" />
      </label>
      <div className="row">
        <label>
          Departure
          <input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
        </label>
        <label>
          Load (lb)
          <input type="number" min={0} max={200000} step={1} value={load} onChange={(e) => setLoad(e.target.value)} required />
        </label>
      </div>
      <fieldset className="interval">
        <legend>Weather checkpoint every</legend>
        <div className="segmented">
          {INTERVALS.map((mi) => (
            <button
              key={mi}
              type="button"
              aria-pressed={interval === mi}
              onClick={() => {
                if (mi === interval) return
                setIntervalMi(mi)
                // Re-sample the current trip, but only if the form is still valid.
                if (hasPlan && formRef.current?.reportValidity()) onSubmit(build(mi))
              }}
              disabled={loading}
            >
              {mi} mi
            </button>
          ))}
        </div>
      </fieldset>
      <button className="primary" type="submit" disabled={loading}>
        {loading ? 'Planning…' : 'Plan routes'}
      </button>
    </form>
  )
}
