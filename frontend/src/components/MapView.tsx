import type { FeatureCollection, Point } from 'geojson'
import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  type ExpressionSpecification,
  type GeoJSONSource,
  setWorkerUrl,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
// MapLibre v6 ships its worker as a separate ES module; let Vite bundle it and pass the URL.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useRef, useState } from 'react'
import { HEAT_STOPS, RISK_COLORS, RISK_LABELS, RISK_TEXT, formatTime, positionAt, routeName } from '../risk'
import type { Plan } from '../types'

setWorkerUrl(workerUrl)

const STYLE_URL = 'https://tiles.openfreemap.org/styles/positron'
const EMPTY: FeatureCollection = { type: 'FeatureCollection', features: [] }

interface Props {
  plan: Plan | null
  selectedId: number
  focusIndex: number | null // checkpoint of the selected route to open a popup for
  hour: number
  showHeatmap: boolean
  onSelect: (routeId: number) => void
}

/** Colour expression for the heatmap at a given forecast hour (reads property h{hour}). */
function heatColor(hour: number): ExpressionSpecification {
  return ['interpolate', ['linear'], ['get', `h${hour}`], ...HEAT_STOPS.flat()] as ExpressionSpecification
}

function routesGeoJSON(plan: Plan): FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: plan.routes.map((r) => ({
      type: 'Feature',
      properties: { id: r.id },
      geometry: { type: 'LineString', coordinates: r.geometry },
    })),
  }
}

function checkpointsGeoJSON(plan: Plan): FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: plan.routes.flatMap((r) =>
      r.checkpoints.map((c, i) => ({
        type: 'Feature' as const,
        properties: { route: r.id, index: i, color: RISK_COLORS[c.risk] },
        geometry: { type: 'Point' as const, coordinates: [c.lon, c.lat] },
      })),
    ),
  }
}

/** One point per grid cell with properties h0..h48 so the slider only swaps a paint expression. */
function heatGeoJSON(plan: Plan): FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: plan.heatmap.points.map((p) => ({
      type: 'Feature',
      properties: Object.fromEntries(p.index.map((v, h) => [`h${h}`, v])),
      geometry: { type: 'Point', coordinates: [p.lon, p.lat] },
    })),
  }
}

function popupHtml(plan: Plan, routeId: number, index: number): string {
  const route = plan.routes[routeId]
  const c = route.checkpoints[index]
  const reasons = c.reasons.length ? `<div class="pop-reasons">${c.reasons.join('<br>')}</div>` : ''
  return `
    <div class="pop">
      <div class="pop-title">${routeName(route)} · mile ${c.mile.toFixed(0)}</div>
      <div class="pop-risk" style="background:${RISK_COLORS[c.risk]};color:${RISK_TEXT[c.risk]}">${RISK_LABELS[c.risk]}</div>
      ${reasons}
      <table>
        <tr><th>ETA</th><td>${formatTime(c.eta)}</td></tr>
        <tr><th>Forecast for</th><td>${formatTime(c.forecast_hour)}</td></tr>
        <tr><th>Wind</th><td>${c.wind_mph.toFixed(0)} mph (gusts ${c.gust_mph.toFixed(0)})</td></tr>
        <tr><th>Rain</th><td>${c.rain_in_hr.toFixed(2)} in/hr</td></tr>
        <tr><th>Snow</th><td>${c.snow_in_hr.toFixed(2)} in/hr</td></tr>
      </table>
    </div>`
}

export default function MapView({ plan, selectedId, focusIndex, hour, showHeatmap, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibreMap | null>(null)
  const truckRef = useRef<Marker | null>(null)
  const popupRef = useRef<Popup | null>(null)
  const planRef = useRef<Plan | null>(plan)
  const onSelectRef = useRef(onSelect)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    planRef.current = plan
    onSelectRef.current = onSelect
  })

  // Create the map and its (empty) layers once.
  useEffect(() => {
    const map = new MapLibreMap({
      container: container.current!,
      style: STYLE_URL,
      center: [-96, 38.5],
      zoom: 3.6,
      attributionControl: { compact: true },
    })
    mapRef.current = map
    map.addControl(new NavigationControl({ showCompass: false }), 'top-right')

    map.on('load', () => {
      map.addSource('heat', { type: 'geojson', data: EMPTY })
      map.addSource('routes', { type: 'geojson', data: EMPTY })
      map.addSource('checkpoints', { type: 'geojson', data: EMPTY })

      // Blurred circles sized to the grid spacing (set when a plan loads) read as a continuous field.
      // Inserted below the first label layer so place names stay readable.
      const firstLabel = map.getStyle().layers.find((l) => l.type === 'symbol')?.id
      map.addLayer({
        id: 'heat',
        type: 'circle',
        source: 'heat',
        paint: { 'circle-color': heatColor(0), 'circle-blur': 1, 'circle-opacity': 0.5, 'circle-radius': 0 },
      }, firstLabel)
      map.addLayer({
        id: 'routes-casing',
        type: 'line',
        source: 'routes',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#ffffff', 'line-width': 7 },
      })
      map.addLayer({
        id: 'routes',
        type: 'line',
        source: 'routes',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#64748b', 'line-width': 4 },
      })
      map.addLayer({
        id: 'checkpoints',
        type: 'circle',
        source: 'checkpoints',
        paint: {
          'circle-color': ['get', 'color'],
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': 1.5,
          'circle-radius': 5,
        },
      })

      for (const layer of ['routes', 'checkpoints']) {
        map.on('mouseenter', layer, () => (map.getCanvas().style.cursor = 'pointer'))
        map.on('mouseleave', layer, () => (map.getCanvas().style.cursor = ''))
      }
      // One handler so a checkpoint click is not overridden by the route line underneath it.
      map.on('click', (e) => {
        const current = planRef.current
        if (!current) return
        const [f] = map.queryRenderedFeatures(e.point, { layers: ['checkpoints', 'routes'] })
        if (!f) return
        if (f.layer.id === 'routes') return onSelectRef.current(Number(f.properties.id))
        const { route, index } = f.properties as { route: number; index: number }
        onSelectRef.current(route)
        popupRef.current?.remove()
        popupRef.current = new Popup({ maxWidth: '280px' })
          .setLngLat((f.geometry as Point).coordinates as [number, number])
          .setHTML(popupHtml(current, route, index))
          .addTo(map)
      })
      setReady(true)
    })

    const truckEl = document.createElement('div')
    truckEl.className = 'truck-marker'
    truckEl.title = 'Truck position at the selected forecast hour'
    truckRef.current = new Marker({ element: truckEl })

    return () => {
      map.remove()
      mapRef.current = null
      setReady(false)
    }
  }, [])

  // New plan: replace data and fit the view.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return
    ;(map.getSource('routes') as GeoJSONSource).setData(plan ? routesGeoJSON(plan) : EMPTY)
    ;(map.getSource('checkpoints') as GeoJSONSource).setData(plan ? checkpointsGeoJSON(plan) : EMPTY)
    ;(map.getSource('heat') as GeoJSONSource).setData(plan ? heatGeoJSON(plan) : EMPTY)
    popupRef.current?.remove()
    if (!plan) return

    // Radius in pixels covering one grid cell at every zoom (pixels per degree doubles per zoom level).
    // Mercator stretches a degree of latitude by 1/cos(lat), so size by the taller dimension.
    const midLat = (plan.origin.lat + plan.destination.lat) / 2
    const r0 = (plan.heatmap.spacing_deg * 512) / 360 / Math.cos((midLat * Math.PI) / 180)
    map.setPaintProperty('heat', 'circle-radius', ['interpolate', ['exponential', 2], ['zoom'], 0, r0, 14, r0 * 2 ** 14])

    const bounds = new LngLatBounds()
    plan.routes.forEach((r) => r.geometry.forEach((p) => bounds.extend(p)))
    map.fitBounds(bounds, { padding: { top: 60, bottom: 140, left: 60, right: 60 }, duration: 800 })
  }, [plan, ready])

  // Selection: highlight the selected route and its checkpoints.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return
    const isSel = ['==', ['get', 'id'], selectedId] as ExpressionSpecification
    const cpSel = ['==', ['get', 'route'], selectedId] as ExpressionSpecification
    map.setPaintProperty('routes', 'line-color', ['case', isSel, '#1d4ed8', '#94a3b8'])
    map.setPaintProperty('routes', 'line-width', ['case', isSel, 6, 4])
    map.setPaintProperty('checkpoints', 'circle-radius', ['case', cpSel, 6, 3.5])
    map.setPaintProperty('checkpoints', 'circle-opacity', ['case', cpSel, 1, 0.6])
    map.setPaintProperty('checkpoints', 'circle-stroke-opacity', ['case', cpSel, 1, 0.6])
    map.setLayoutProperty('checkpoints', 'circle-sort-key', ['case', cpSel, 1, 0])
    // Draw the selected route on top of the others.
    map.setLayoutProperty('routes', 'line-sort-key', ['case', isSel, 1, 0])
    map.setLayoutProperty('routes-casing', 'line-sort-key', ['case', isSel, 1, 0])
  }, [selectedId, ready])

  // Checkpoint picked in the table: centre on it and open its popup.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready || !plan || focusIndex === null) return
    const c = plan.routes[selectedId].checkpoints[focusIndex]
    popupRef.current?.remove()
    popupRef.current = new Popup({ maxWidth: '280px' })
      .setLngLat([c.lon, c.lat])
      .setHTML(popupHtml(plan, selectedId, focusIndex))
      .addTo(map)
    map.easeTo({ center: [c.lon, c.lat], duration: 600 })
  }, [focusIndex, plan, selectedId, ready])

  // Slider: swap the heatmap colour expression (no data upload) and move the truck.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !ready) return
    map.setPaintProperty('heat', 'circle-color', heatColor(hour))
    map.setLayoutProperty('heat', 'visibility', showHeatmap ? 'visible' : 'none')

    const truck = truckRef.current!
    const route = plan?.routes[selectedId]
    if (!plan || !route) return void truck.remove()
    // Slider hours are whole hours from the departure hour; before departure the truck waits at
    // the origin and after arrival it is parked at the destination.
    const at = new Date(plan.heatmap.start).getTime() + hour * 3600_000
    const elapsed = Math.min(Math.max((at - new Date(plan.departure).getTime()) / 1000, 0), route.duration_s)
    truck.setLngLat(positionAt(route, elapsed)!)
    if (!truck.getElement().isConnected) truck.addTo(map)
  }, [hour, showHeatmap, plan, selectedId, ready])

  return <div ref={container} className="map" data-testid="map" />
}
