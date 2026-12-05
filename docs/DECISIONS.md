# Decisions & assumptions

Each entry: the choice, then a one-line reason. The applicant was unavailable during the build, so ambiguous points were decided here instead of asked.

## Risk rules
- **Touching band edges go to the higher band** (rain 0.25 in/hr = High, wind 35 mph = High). Reason: the table lists each lower edge as the start of its band; erring high is the safe choice.
- **Severe's top edge is inclusive for rain and snow** (rain 1.00 = Severe, snow 3.0 = Severe; No Travel is strictly > 1.00 / > 3.0). Reason: the table writes No Travel as ">1.00" / ">3.0" but as "≥55" for wind, so the wording differs on purpose.
- **Wind uses the sustained 10 m wind speed**, not gusts; gusts are shown in the UI. Reason: the thresholds (25/35/45/55 mph) match sustained-wind advisory levels; gust thresholds would be higher.
- **Rain = Open-Meteo `rain` + `showers`** (inches in the preceding hour). Reason: `rain` alone excludes convective showers; `precipitation` would double-count snow.
- **Snow = Open-Meteo `snowfall` with `precipitation_unit=inch`** (API converts cm → in). Reason: avoids a hand-rolled conversion; verified via `hourly_units` in the response.
- **Load weights are compared strictly** (> 30,000 lb, > 40,000 lb), so exactly 30,000 / 40,000 lb do not trigger. Reason: the brief writes ">".
- **Load rules only escalate** — the final level is max(weather level, load level). Reason: a load rule must never make a stormy checkpoint look safer.

## Recommendation
- **Sort key: (No Travel miles, Severe miles, High miles, average risk, travel time)**, lexicographic, lower is better. Reason: brief's order, with No Travel prepended so any No Travel mile ranks worse than any number of Severe miles (brief requires No Travel to rank worse than Severe).
- **Average risk is distance-weighted** over the 0–4 scores (Low=0 … No Travel=4). Reason: checkpoint counts differ by route length; miles are the unit of the other criteria.
- **Miles are rounded *up* to 0.1 mi (with 1e-6 tolerance) and average risk to 0.01 before comparing.** Reason: float noise must not override the next criterion, yet any real exposure (even a 0.03 mi No Travel tail) still counts — rounding to nearest would hide it (reviewer finding).
- **A route with No Travel miles can still be "recommended" if every route has them**; the UI then shows a "do not travel" warning. Reason: the user still needs to see the least-bad option.

## Checkpoints & ETAs
- **Checkpoints at mile 0, interval, 2×interval, … plus the destination.** Reason: covers both trip ends; the brief's "every N miles".
- **Each checkpoint represents the half-way stretch on each side** (first and last get half segments). Reason: miles per risk level then sum exactly to route length.
- **ETA = departure + cumulative OSRM segment durations**, linear inside a segment, with each segment's speed **capped at 65 mph** for a truck. Reason: OSRM's public server only has a car profile; 65 mph is a common truck speed limit. No HOS breaks are modelled (limitation).
- **Forecast hour = nearest hour to the ETA.** Reason: Open-Meteo is hourly; nearest is unbiased.
- **Checkpoints read the forecast of the nearest node of a 0.25° (~28 km) lattice, shared with the heatmap.** Reason: Open-Meteo meters every location as one call (600/min, 10,000/day per IP); a first version at 0.1° plus a separate heatmap grid hit HTTP 429 after two plans. 0.25° is the GFS grid; a 10-mile-interval Chicago→Denver plan now needs ~300 locations instead of ~650.

## Routes
- **Public OSRM demo server with `alternatives=3`; if it returns fewer than 3, detours via points perpendicular to the origin–destination midline (±20 %, ±35 % of straight distance).** Candidates longer than 1.6× the fastest route or overlapping an existing route by ≥ 85 % are rejected. Reason: OSRM usually returns only 1–2 alternatives on long trips.
- **Via-point detours have out-and-back spurs removed** (any stretch returning to an already visited vertex is cut, with its time). Reason: a via point snapped to a side road makes the router drive in and back out; that spur is not part of a real alternative.
- **US-only geocoding (Nominatim `countrycodes=us`).** Reason: US trucking context (mph, lb).
- **OSRM and Nominatim calls throttled to 1 req/s per process and cached.** Reason: their usage policies.

## Heatmap
- **Weather is fetched once for a corridor grid** (the 3×3 block of cells around every route cell, ≤ 200 points, spacing = smallest multiple of 0.25° that fits) for departure → +48 h; the slider only changes a MapLibre paint property. Reason: no refetch per tick, smooth slider, bounded API quota.
- **Heatmap drawn as blurred circles sized to one grid cell** (radius scaled by 1/cos(latitude) for Mercator) rather than MapLibre's density `heatmap` layer. Reason: a density heatmap sums neighbouring points, so its colour would not equal the forecast value; a circle's colour is the value itself.
- **Heatmap shows a continuous 0–4 risk index** (piecewise-linear between the table's band edges, worst of wind/rain/snow, load rules excluded). Reason: discrete levels would show nothing in calm weather; the floor of the index equals the checkpoint level, so colours line up.
- **Slider hour 0 = departure hour.** Reason: the heatmap supports the trip decision, so it is anchored to the trip.

## Validation
- **Departure must be within [now − 1 h, now + 7 days].** Reason: Open-Meteo's forecast must cover the trip plus 48 h.
- **Load 0–200,000 lb; interval ∈ {10, 25, 50}.**

## Stack
- **Stateless backend (no database), Django LocMem cache.** Reason: nothing to persist; one fewer service to host.
- **Single deploy unit: Django + WhiteNoise serve the built React app.** Reason: one free-tier service, same origin (no CORS).

## Review log
Reviewer: Antigravity `gemini-4-neon` (thought level high). Findings and handling:

### Backend milestone (commit 105f79f)
1. No Travel tail < 0.05 mi rounded away in ranking — **fixed** (round up; test `test_tiny_no_travel_tail_still_ranks_worse`).
2. Heatmap index returned 4 at rain 1.00 / snow 3.0 — **fixed** (inclusive Severe top edge; boundary tests).
3. Non-JSON / Nominatim error bodies caused 500s — **fixed** (`UpstreamError` → 502; tests).
4. Same origin/destination crashed — **fixed** (422 "less than a mile apart"; test).
5. Truncated Open-Meteo series could index out of range — **fixed** (length check; test).
6. A failing detour request aborted the whole plan — **fixed** (detours are best-effort; `NoSegment` → no route; test).
7. "0 min faster" wording — **fixed** ("under a minute").
8. Overlap test missed long straight segments — **fixed** (resample every 0.5/2 km).
9. Dead code / duplicate ≥ 55 mph reason — **fixed**; *rejected* inlining `Path._interpolate`: one private helper keeps `at_distance` readable.
10. Missing tests — **added** (time-varying forecast at ETA, non-UTC offsets, > 7 days, index edges, load-rule precedence, detour dedup).

### Frontend milestone (commit b731c6c)
1. Map clicks on overlapping layers fired several handlers — **fixed** (one click handler using `queryRenderedFeatures`, checkpoints first).
2. Changing the interval re-planned with an invalid form — **fixed** (`reportValidity()` before re-planning; same interval is a no-op).
3. Tiny risk miles showed as "0.0" — **fixed** (`<0.1` label).
4. Truck marker re-created each tick / off-route after arrival — **fixed** (one marker, hidden outside the trip; cached cumulative miles).
5. Mobile layout overflowed — **fixed** (stacked layout under 800 px).
6. Slider play used a stale hour and kept running after a new plan — **fixed** (functional updater; slider remounts per plan).
7. Low contrast of white text on yellow — **fixed** (`RISK_TEXT` dark text on Moderate).
8. Load input allowed decimals — **fixed** (`step=1`).
9. Dockerfile ran gunicorn under a shell (no SIGTERM) — **fixed** (`exec`).

Tester (Codex `gpt-6.2-sol`) bugs from browser QA: a rate-limited detour aborted the remaining detours (**fixed**: stop detours on 429, keep found routes), a route with < 2 coordinates crashed the planner (**fixed**: skipped), and checkpoint rows used unstable keys (**fixed**).

### Deploy milestone (commit c9af091)
1. `DEBUG` defaulted to on — **fixed** (defaults to off; `DJANGO_DEBUG=1` for development; README updated).
2. Browsers opening `/api/health/` got a 500 (DRF's browsable renderer has no templates) — **fixed** (JSON renderer only; test).
3. Slow router could push `/api/plan/` past a serverless time limit — **fixed** (detours stop after a 15 s budget and keep the routes found; test). *Rejected* concurrent Open-Meteo batches: a plan needs 2–3 batches, so it adds complexity for little gain.
4. `.dockerignore` only excluded root `.env` files — **fixed** (`**/.env*`).
5. Security settings — **fixed**: per-process random `SECRET_KEY` when none is set in production (nothing signed is persisted), trimmed `ALLOWED_HOSTS`, `X-Frame-Options`, `SECURE_PROXY_SSL_HEADER`, removed the unused `DJANGO_CSRF_TRUSTED_ORIGINS`. *Rejected* CSRF middleware (a cookieless JSON API has no session to forge) and HSTS / SSL redirect (the hosting proxy terminates TLS and redirects).
6. GHCR tag breaks for uppercase owners — **fixed** (lowercased image name).
7. Walkthrough recorder could race the 10 mi re-plan and assumed 3 routes — **fixed** (waits for "every 10 mi"; loops over the actual cards).
8. `build.sh` swallowed `timeline.json` errors — **fixed** (explicit check, paths passed as arguments).
9. `.vercel/` not ignored — **fixed**.
