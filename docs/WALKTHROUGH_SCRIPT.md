# Walkthrough script

Narration for the walkthrough video (macOS `say`, voice Samantha). Each section is one scene; `docs/walkthrough/record.mjs` drives the hosted app with Playwright and holds each scene until its narration ends, then `docs/walkthrough/build.sh` lays the narration onto the recording with ffmpeg.

```bash
# 1. narration clips (segments.json -> <audio>/<id>.aiff + durations.json)
# 2. cd frontend && node ../docs/walkthrough/record.mjs <app-url> <audio> <rec-dir>
# 3. docs/walkthrough/build.sh <audio> <rec-dir> docs/walkthrough.mp4
```

## 1. What it does

This is Weather-Aware Truck Routing, a React and Django app that helps a truck driver pick the safest route. It weighs the forecast wind, rain and snow at the time the truck will actually reach each part of the trip, together with the load weight and the travel time.

## 2. Inputs

The driver enters an origin and a destination, a departure time and the load in pounds, here forty two thousand pounds, and chooses how often to sample the weather: every ten, twenty five or fifty miles. Planning makes one request to the Django API. It geocodes both places with Nominatim, asks OSRM for routes, and fetches hourly forecasts from Open-Meteo. All three services are free and need no API keys.

## 3. Three routes and the recommendation

We get three route options. OSRM returns its own alternatives, and when it gives fewer than three the backend adds detours through via points. Each card shows the distance, the drive time, the arrival time, and a bar with the miles in each risk level. The recommended route is highlighted, with a sentence that says which rule decided it. Routes are ranked strictly in order: fewest No Travel miles first, then fewest Severe miles, then fewest High miles, then the lowest average risk, and finally the shortest travel time.

## 4. Checkpoints, ETAs and risk

Every dot on the map is a checkpoint, coloured by its risk level. Clicking one shows the estimated arrival time, the forecast hour that was used, and the wind, gusts, rain and snow, along with the condition that set the level. The ETA is the departure time plus the cumulative OSRM drive time along the polyline, with speed capped at sixty five miles per hour for a truck. The table in the sidebar lists every checkpoint on the selected route.

## 5. Sampling interval

Switching the interval re-plans the same trip. At ten miles there are many more checkpoints. Weather lookups share a quarter-degree grid, so the extra checkpoints cost very few extra forecast calls, and repeated requests come from the cache.

## 6. Corridor heatmap and the 0 to 48 hour slider

The heatmap covers the corridor around all three routes for the next forty eight hours. The forecast grid arrives with the plan, so moving the slider makes no network request. It only swaps a MapLibre paint expression, which is why dragging stays smooth, at about sixteen milliseconds per frame in our browser test. Press play to animate the weather. The dark marker shows where the truck on the selected route will be at that hour, so you can see whether it will be driving into a storm.

## 7. Risk rules and decisions

The rules follow the assessment table. Each checkpoint takes the worst of wind, rain and snow. Load rules can only raise a level: fifty five miles per hour is No Travel for any load, forty five to fifty four with more than thirty thousand pounds is No Travel, and thirty five to forty four with more than forty thousand pounds is Severe. Where two bands share an edge, the value goes to the higher band. No Travel miles rank worse than any number of Severe miles. Each checkpoint represents the half way stretch on either side, so the miles add up exactly to the route length. Every interpretation is written down, with its reason, in the decisions file.

## 8. Architecture and code

The backend keeps the rules in small pure modules: risk dot py for the bands and load rules, geo dot py for checkpoint sampling and ETA interpolation, and recommend dot py for the ranking. The clients module caches and throttles the external APIs, and the planner ties it all together. The frontend is React with TypeScript and MapLibre. Django serves the built React app, and the whole thing ships as one Docker image.

## 9. Tests and limitations

There are Django unit and API tests for every band edge, both load weights and the ranking order, plus Vitest component tests, Playwright end to end tests, and a live smoke test. Continuous integration runs them on every push. The known limitations: OSRM's public server uses a car profile, hours of service breaks are not modelled, and the free weather quota limits heavy use. Thanks for watching.
