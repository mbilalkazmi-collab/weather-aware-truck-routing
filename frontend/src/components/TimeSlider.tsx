import { useEffect, useState, type Dispatch, type SetStateAction } from 'react'
import { HEAT_STOPS, formatTime } from '../risk'

const PLAY_MS_PER_HOUR = 250

interface Props {
  start: string // ISO time of hour 0
  maxHour: number
  hour: number
  onChange: Dispatch<SetStateAction<number>>
  showHeatmap: boolean
  onToggleHeatmap: (show: boolean) => void
}

export default function TimeSlider({ start, maxHour, hour, onChange, showHeatmap, onToggleHeatmap }: Props) {
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    if (!playing) return
    const id = window.setInterval(() => onChange((h) => (h >= maxHour ? 0 : h + 1)), PLAY_MS_PER_HOUR)
    return () => window.clearInterval(id)
  }, [playing, maxHour, onChange])

  const at = new Date(new Date(start).getTime() + hour * 3600_000).toISOString()
  const gradient = `linear-gradient(to right, ${HEAT_STOPS.map(([v, c]) => `${c} ${(v / 4) * 100}%`).join(', ')})`

  return (
    <div className="time-slider" aria-label="Forecast time">
      <div className="slider-top">
        <button className="play" onClick={() => setPlaying(!playing)} aria-label={playing ? 'Pause' : 'Play'}>
          {playing ? '❚❚' : '▶'}
        </button>
        <div className="slider-label">
          <strong>+{hour} h</strong> <span data-testid="slider-time">{formatTime(at)}</span>
        </div>
        <label className="toggle">
          <input type="checkbox" checked={showHeatmap} onChange={(e) => onToggleHeatmap(e.target.checked)} /> Heatmap
        </label>
      </div>
      <input
        type="range"
        min={0}
        max={maxHour}
        step={1}
        value={hour}
        onChange={(e) => onChange(Number(e.target.value))}
        aria-label="Forecast hour after departure"
      />
      <div className="legend">
        <span className="legend-bar" style={{ background: gradient }} />
        <div className="legend-labels">
          <span>Calm</span>
          <span>Moderate</span>
          <span>High</span>
          <span>Severe</span>
          <span>No Travel</span>
        </div>
      </div>
    </div>
  )
}
