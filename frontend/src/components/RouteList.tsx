import { RISK_COLORS, RISK_LABELS, RISK_LEVELS, formatDuration, formatMiles, formatRiskMiles, formatTime, routeName } from '../risk'
import type { Plan, Route } from '../types'

function RiskBar({ route }: { route: Route }) {
  return (
    <div className="risk-bar" role="img" aria-label="Miles by risk level">
      {RISK_LEVELS.map((lvl) => {
        const mi = route.miles_by_risk[lvl]
        if (!mi) return null
        return (
          <span
            key={lvl}
            style={{ flexGrow: mi, background: RISK_COLORS[lvl] }}
            title={`${RISK_LABELS[lvl]}: ${mi.toFixed(1)} mi`}
          />
        )
      })}
    </div>
  )
}

interface Props {
  plan: Plan
  selectedId: number
  onSelect: (id: number) => void
}

export default function RouteList({ plan, selectedId, onSelect }: Props) {
  const ordered = [...plan.routes].sort((a, b) => a.rank - b.rank)
  return (
    <section className="routes" aria-label="Route options">
      {plan.has_no_travel && (
        <div className="alert" role="alert">
          Every route crosses No Travel conditions. Consider delaying departure.
        </div>
      )}
      {ordered.map((r) => {
        const recommended = r.id === plan.recommended_route_id
        const notable = RISK_LEVELS.filter((l) => l !== 'LOW' && r.miles_by_risk[l] > 0)
        return (
          <button
            key={r.id}
            className={`route-card${r.id === selectedId ? ' selected' : ''}${recommended ? ' recommended' : ''}`}
            onClick={() => onSelect(r.id)}
            aria-pressed={r.id === selectedId}
            data-testid={`route-card-${r.id}`}
          >
            <div className="route-head">
              <strong>{routeName(r)}</strong>
              {recommended ? <span className="badge">Recommended</span> : <span className="rank">#{r.rank}</span>}
            </div>
            <div className="route-stats">
              <span>{formatMiles(r.distance_mi)}</span>
              <span>{formatDuration(r.duration_s)}</span>
              <span>arrive {formatTime(r.arrival)}</span>
            </div>
            <RiskBar route={r} />
            <div className="route-risk">
              <span>
                Worst: <b style={{ color: r.max_risk === 'MODERATE' ? '#a16207' : RISK_COLORS[r.max_risk] }}>{RISK_LABELS[r.max_risk]}</b>
              </span>
              <span>Avg risk {r.avg_risk.toFixed(2)} / 4</span>
            </div>
            {notable.length > 0 && (
              <div className="route-miles">
                {notable.map((l) => (
                  <span key={l}>
                    <i style={{ background: RISK_COLORS[l] }} />
                    {formatRiskMiles(r.miles_by_risk[l])} mi {RISK_LABELS[l]}
                  </span>
                ))}
              </div>
            )}
            {recommended && <p className="reason">{plan.recommendation_reason}</p>}
          </button>
        )
      })}
    </section>
  )
}
