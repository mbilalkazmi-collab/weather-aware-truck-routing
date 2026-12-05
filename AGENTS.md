# AGENTS.md

Weather-Aware Truck Routing: a React + Django take-home assessment. The brief is in `docs/private/assessment.pdf` (git-ignored, never commit or publish it). Its requirements are copied under **Assessment brief** below.

## Coding guidelines (andrej-karpathy-skills)

Source: https://github.com/multica-ai/andrej-karpathy-skills (`CLAUDE.md` / `skills/karpathy-guidelines`), installed here. A copy of the skill is in `.claude/skills/karpathy-guidelines/SKILL.md`.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

### 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly.
- If multiple interpretations exist, list them and pick one on purpose.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, name what's confusing.

**Local override (no human available):** the applicant is asleep and this run must finish with no human input. Never stop to ask. Record each assumption and interpretation choice in `docs/DECISIONS.md` with a one-line reason, pick the most defensible option, and continue.

### 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style.
- Remove imports/variables/functions that YOUR changes made unused.

The test: every changed line should trace directly to the request.

### 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
```

## Assessment brief

Build a **React + Django** web app that helps a truck driver choose the safest route based on **weather, load weight, and travel time**.

User inputs: origin & destination, departure date/time, load weight.

The app must:
- Generate **3 route options** using a routing API.
- Sample weather every **10 / 25 / 50 miles** (user-selectable interval), using the truck's **estimated arrival time** at each checkpoint.
- Calculate weather risk using the risk/load rules below.
- Recommend the best route, balancing **weather risk and travel time**.
- Show all routes, checkpoints, risk levels, ETAs, and route summaries on a map.
- Show a **weather heatmap along the trip corridor** with a **0–48 hour forecast slider**.

Third-party APIs are allowed for routing, geocoding, and weather. No routing engine needed.

### Risk rules (per checkpoint; the worst condition wins)

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind | <25 mph | 25–34 | 35–44 | 45–54 | ≥55 mph |
| Rain | <0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow | <0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

Load rules:
- ≥55 mph → No Travel for any load
- 45–54 mph + >30,000 lb → No Travel
- 35–44 mph + >40,000 lb → Severe

### Route recommendation (lexicographic preference)

1. Fewest Severe miles
2. Fewest High miles
3. Lowest average risk
4. Shortest travel time

Decide and document how "No Travel" segments rank (they must rank worse than Severe).

### Deliverables and grading

- Public GitHub repository, hosted application, 5–10 min walkthrough video.
- 40% routes, weather, risk & recommendation logic · 40% UI, map & heatmap smoothness and performance · 15% code quality · 5% docs & walkthrough.
- Prioritize correctness and clarity over extra features.

## Project rules

- No paid services and no API keys that a human must create. Prefer keyless APIs (e.g. Open-Meteo for weather, OSRM / OpenRouteService-free alternatives for routing, Nominatim/Photon for geocoding) and respect their usage policies (User-Agent, caching, rate limits).
- Never commit secrets, `.env` files, or `docs/private/`.
- Every risk/recommendation rule needs unit tests, including the boundary values in the tables.
- Keep README.md current: setup, architecture, API choices, assumptions, and how to run tests.
