import { RISK_COLORS, RISK_LABELS, RISK_TEXT, formatTime, routeName } from '../risk'
import type { Route } from '../types'

interface Props {
  route: Route
  intervalMi: number
  onFocus: (index: number) => void // show this checkpoint on the map
}

export default function CheckpointTable({ route, intervalMi, onFocus }: Props) {
  return (
    <section className="checkpoints" aria-label="Checkpoints">
      <h2>
        {routeName(route)} checkpoints <small>every {intervalMi} mi · {route.checkpoints.length} total</small>
      </h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Mile</th>
              <th>ETA</th>
              <th>Risk</th>
              <th>Wind</th>
              <th>Rain</th>
              <th>Snow</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((c, i) => (
              <tr key={i} title={c.reasons.join('; ') || 'Show on map'} onClick={() => onFocus(i)}>
                <td>{c.mile.toFixed(0)}</td>
                <td>{formatTime(c.eta)}</td>
                <td>
                  <span className="pill" style={{ background: RISK_COLORS[c.risk], color: RISK_TEXT[c.risk] }}>
                    {RISK_LABELS[c.risk]}
                  </span>
                </td>
                <td>{c.wind_mph.toFixed(0)} mph</td>
                <td>{c.rain_in_hr.toFixed(2)}″</td>
                <td>{c.snow_in_hr.toFixed(2)}″</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
