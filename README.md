# Weather-Aware Truck Routing

A React + Django app that helps a truck driver choose the safest route. It weighs forecast **wind, rain and snow at the truck's ETA** at each checkpoint, the **load weight**, and **travel time**.

- **Live app:** _see "Hosted app" below_
- **Stack:** Django 6 + Django REST Framework · React 19 + Vite + TypeScript · MapLibre GL
- **APIs (all free, no keys):** OSRM (routing), Nominatim (geocoding), Open-Meteo (hourly forecast)

![Routes, checkpoints and recommendation](docs/screenshots/routes-10mi.png)
![Corridor heatmap at +30 h](docs/screenshots/heatmap-30h.png)

## What it does

1. You enter an origin, a destination, a departure time, the load (lb) and a checkpoint interval (10 / 25 / 50 mi).
2. The backend gets **3 route options** from OSRM. When OSRM returns fewer than 3, it adds detours through via points.
3. Each route gets a **checkpoint every N miles**, plus one at the destination. Each checkpoint has an **ETA** = departure + cumulative drive time (speed capped at 65 mph for a truck).
4. The app reads the **Open-Meteo hourly forecast for the hour nearest each ETA** and applies the **risk table and the load rules**. The worst condition wins.
5. Routes are ranked **lexicographically**: fewest No Travel miles → fewest Severe miles → fewest High miles → lowest average risk → shortest time. The winner is highlighted, with a sentence explaining why.
6. The map shows every route, the checkpoints coloured by risk (click one for its ETA and weather), and a **corridor heatmap with a 0–48 h slider**. A Play button animates the slider. A truck marker shows where the selected route's truck is at the slider's hour.

## Risk rules

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (sustained) | < 25 mph | 25–34 | 35–44 | 45–54 | ≥ 55 |
| Rain (rain + showers) | < 0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow (snowfall) | < 0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

Load rules: ≥ 55 mph → No Travel for any load; 45–54 mph with > 30,000 lb → No Travel; 35–44 mph with > 40,000 lb → Severe. Load rules can only raise a level.

**Boundaries:** where two ranges share an edge (for example rain 0.25), the value goes to the **higher** band. Severe's top edge is inclusive for rain and snow (1.00 in/hr is Severe; No Travel is strictly above it). **Miles per level:** each checkpoint represents the stretch half-way back to the previous checkpoint and half-way forward to the next, so the miles add up exactly to the route length. **Average risk** is the distance-weighted mean of Low = 0 … No Travel = 4.

Every interpretation choice, with its reason, is in **[docs/DECISIONS.md](docs/DECISIONS.md)**.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React UI<br/>form · route cards · checkpoint table]
    MAP[MapLibre GL<br/>routes · checkpoints · heatmap]
    SL[0–48 h slider<br/>client-side only]
  end
  subgraph Django["Django + DRF (gunicorn, WhiteNoise serves the React build)"]
    V[POST /api/plan/]
    P[planner.py<br/>routes → checkpoints → weather → risk → rank]
    R[risk.py · recommend.py · geo.py<br/>pure, unit-tested]
    C[clients.py<br/>cache + 1 req/s throttle]
  end
  UI -->|trip| V --> P --> R
  P --> C
  C --> N[Nominatim]
  C --> O[OSRM]
  C --> M[Open-Meteo]
  V -->|routes + checkpoints + heatmap grid| MAP
  SL -->|setPaintProperty only| MAP
```

- **One request per plan.** The response holds the routes, every checkpoint, the ranking, and a forecast grid along the corridor (≤ 200 points × 49 hours). Moving the slider only swaps a MapLibre paint expression (`h0`…`h48` feature properties). There are no network calls and no data re-uploads, so the slider stays smooth.
- **Weather lookups share a 0.25° lattice.** Checkpoints and heatmap cells share one lattice, and the backend fetches each location once in batched multi-location requests. This keeps a plan at about 200–300 Open-Meteo locations.
- **Stateless backend.** It has no database. API responses are cached in process (Nominatim 7 days, OSRM 24 h, Open-Meteo 30 min).

```
backend/
  config/            settings (env-driven), urls
  routing/
    risk.py          band classification, load rules, heatmap index
    geo.py           polyline decode, cumulative distance/time, checkpoint sampling, spur removal
    recommend.py     route summaries, lexicographic ranking, explanation
    clients.py       Nominatim / OSRM / Open-Meteo clients (cache, throttle, errors)
    planner.py       the pipeline + via-point detours + corridor grid
    views.py         POST /api/plan/, GET /api/health/, SPA index
    tests/           unit + API tests (all external APIs mocked)
frontend/
  src/components/    MapView, TripForm, RouteList, CheckpointTable, TimeSlider
  src/risk.ts        colours, formatting, truck position interpolation
  e2e/               Playwright tests
Dockerfile           multi-stage: build React, then Django + gunicorn
```

## Run locally

Requires Python 3.12+ with [uv](https://docs.astral.sh/uv/) and Node 20+.

```bash
# Backend (http://127.0.0.1:8000)
cd backend
uv sync
uv run python manage.py runserver

# Frontend dev server (http://localhost:5173, proxies /api to :8000)
cd frontend
npm install
npm run dev
```

You can also build the frontend once (`npm run build`). Django then serves the whole app at http://127.0.0.1:8000.

With Docker:

```bash
docker build -t truck-routing .
docker run -p 8000:8000 -e DJANGO_SECRET_KEY=change-me truck-routing
```

Environment variables (all optional): `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` (default `1` locally, `0` in Docker), `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, and `NOMINATIM_URL` / `OSRM_URL` / `OPEN_METEO_URL` to point at self-hosted instances.

## Tests

```bash
cd backend && uv run python manage.py test           # unit + API tests (external APIs mocked)
cd backend && LIVE_SMOKE=1 uv run python manage.py test routing.tests.test_live_smoke  # one live call
cd frontend && npm test                               # Vitest
cd frontend && npx playwright install chromium && npm run e2e   # Playwright end-to-end
```

The tests cover every band edge (just below, at and above), both load-rule weights (exactly 30,000 / 40,000 lb do not trigger), the ranking order (including No Travel vs Severe, and a 0.03 mi No Travel tail), checkpoint sampling at 10/25/50 mi, ETA interpolation, the parsing of upstream responses, and the API's error paths. See [docs/REPORT.md](docs/REPORT.md) for counts and the browser QA runs.

## API

`POST /api/plan/`

```json
{ "origin": "Chicago, IL", "destination": "Denver, CO",
  "departure": "2026-12-06T14:00:00Z", "load_lb": 42000, "interval_mi": 25 }
```

The response holds `routes[]` (distance, duration, arrival, geometry, `checkpoints[]` with ETA, forecast hour, wind/gust/rain/snow, risk, reasons, `miles_by_risk`, `avg_risk`, `rank`), plus `recommended_route_id`, `recommendation_reason` and `heatmap` (`start`, `hours`, `spacing_deg`, `points[]` with a 0–4 index per hour). Errors: 400 for validation and unknown places, 422 when no route is possible, 502 when an upstream API fails or rate-limits.

## Assumptions & limitations

- **US only** (Nominatim `countrycodes=us`), in US units.
- **Car routing:** OSRM's public server only has a car profile, so there are no truck restrictions (height, weight or hazmat). ETAs cap speed at 65 mph. Hours-of-service breaks are not modelled.
- **Forecast resolution:** checkpoints read the nearest 0.25° (~28 km) forecast node at the nearest hour.
- **Departure** must be within 7 days, so the forecast covers the trip plus the 48 h heatmap.
- **Free-API quotas.** Open-Meteo allows about 10,000 location-calls per day per IP, and one plan uses about 200–300. On a shared host, heavy use can hit HTTP 429; the UI then asks you to retry in a minute. The public OSRM and Nominatim servers are best-effort and throttled to 1 request per second.
- **Detour alternatives** come from via points. They are real drivable routes but can be less natural than true alternatives.

## Hosted app

See [docs/REPORT.md](docs/REPORT.md) for the live URL and how it was deployed.
