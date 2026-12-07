# PROJECT_SPEC.md — Dynamic Emergency Ambulance & Hospital Routing MAS

Single source of truth for the team and for Antigravity Pro. Every module in
`backend/` and `frontend/` is built against this file. If a number changes here,
it must change in exactly one place in the code (the constant named beside it).

## 1. Project Overview

An academic Multi-Agent System (MAS) simulation for dynamic emergency ambulance
routing and hospital selection.

- Core concepts: PEAS, ODESDA (Partially Observable, Stochastic, Sequential,
  Dynamic, Discrete, Multi-Agent), Utility-Based decision making, Hybrid BDI
  architecture, FIPA ACL messaging, Contract Net Protocol (CNP), and Ant Colony
  Optimization (ACO) with dynamic pheromone evaporation (stigmergy).
- ACO alone is **not** a MAS. The MAS is the three interacting agents; ACO is the
  swarm engine *inside* the ambulance agent.

## 2. City Graph Specification (20 nodes, 34 edges, 4 hospitals)

Fixed 2D coordinates, `x in [60, 740]`, `y in [60, 460]`, laid out as a 5 x 4
grid-like city with three diagonal ring-road shortcuts.

| Attribute | Type | Range / value |
| --- | --- | --- |
| `base_time` | float | 2.0 – 8.0 min |
| `traffic_level` | float | 1.0 – 4.0 |
| `is_closed` | bool | false |
| `pheromone` | float | initial 1.0 |

Effective cost: `inf` if `is_closed`, else `base_time * traffic_level`.

Hospitals (one agent each, distinct corner nodes):

| ID | Name | Node | Specialties | Max beds | Available | Wait |
| --- | --- | --- | --- | --- | --- | --- |
| H1 | City Trauma Center | N0 | Trauma, General | 5 | 3 | 3 |
| H2 | Heart & Cardio Institute | N4 | Cardio, ICU | 4 | 2 | 4 |
| H3 | Central ICU & Emergency | N15 | ICU, Trauma, General | 6 | 4 | 5 |
| H4 | Al-Amal General Hospital | N19 | General, Cardio | 5 | 4 | 2 |

Ambulance station: **N7**. Constants live in `backend/core/environment.py`.

## 3. Multi-Agent Architecture

1. `TrafficAgent` — owns all road mutations; sends FIPA ACL `inform` to
   `Ambulance_1` on every change and decays the pheromone on the affected edge.
2. `HospitalAgent` — answers CNP `query` with `propose` (beds > 0) or `refuse`
   (beds == 0), reserves a bed on `agree`, and emits `inform` `capacity_full`
   when it runs out while an ambulance is en route.
3. `AmbulanceAgent` (Hybrid BDI + Utility) —
   - **Beliefs**: current node, known graph changes, hospital proposals,
     emergency info.
   - **Desires**: `minimize_eta`, `avoid_closed_or_congested_roads`,
     `match_specialty_and_capacity`.
   - **Intentions**: selected hospital, active route, reserved bed confirmed.
   - **Reactive layer**: on an `inform` that affects the active route or the
     target hospital, it stops, revises beliefs, and immediately re-routes with
     ACO or re-opens the Contract Net.

## 4. FIPA ACL Message Schema (mandatory fields)

`{performative, sender, receiver, content, language, ontology, conversation_id, timestamp, step}`

Allowed performatives: `query`, `request`, `propose`, `refuse`, `agree`, `inform`.
`language = "JSON"`, `ontology = "emergency-dispatch"`. Validated by the Pydantic
model in `backend/core/models.py`.

Contract Net sequence for one emergency:

```
Ambulance_1 --query-->   ALL_HOSPITALS   (call for proposals)
Hospital_Hx --propose--> Ambulance_1     (beds, specialty_match, wait_time)
Hospital_Hx --refuse-->  Ambulance_1     (capacity_full)
Ambulance_1 --agree-->   Hospital_Hx     (reserve_bed, eta_min, utility_score)
TrafficAgent --inform--> Ambulance_1     (road_closed / traffic_update)
Hospital_Hx --inform-->  Ambulance_1     (capacity_full mid-route)
```

## 5. ACO and Utility Formulas

ACO parameters (fixed, `backend/core/aco.py`): `num_ants = 25`,
`iterations = 30`, `alpha = 1.0`, `beta = 2.5`, `rho = 0.4`, `Q = 100.0`.

```
P(i -> j) = tau(i,j)^alpha * eta(i,j)^beta / sum_k tau(i,k)^alpha * eta(i,k)^beta
eta(i,j)  = 1 / cost(i,j)
tau(i,j) <- (1 - rho) * tau(i,j)
tau(i,j) <- tau(i,j) + Q / L_best
```

Implementation note: the trail is deposited by the best tour of the run and
clamped to `[Q/(rho*L_best)/20, Q/(rho*L_best)]` (Max-Min Ant System). With
`Q = 100` and near-uniform edge costs, a plain Ant System locks onto the first
iteration's tour within two cycles; the clamp is what keeps the colony
exploring. Parameters are unchanged.

Utility function:

```
U(h, r) = w1 * (1 / (1 + eta/10)) + w2 * (beds/max_beds) + w3 * spec_match
          - w4 * max(0, avg_traffic - 1) / 3
spec_match = 1.0 if required_specialty in h.specialties else 0.25
```

| Priority | w1 | w2 | w3 | w4 |
| --- | --- | --- | --- | --- |
| CRITICAL | 0.50 | 0.10 | 0.35 | 0.20 |
| HIGH | 0.40 | 0.20 | 0.30 | 0.20 |
| MEDIUM | 0.30 | 0.35 | 0.20 | 0.15 |

## 6. Preset Demo Scenarios and Baseline

Baseline: **Static Dijkstra** — the route is computed once at step 0 on free-flow
times and never re-planned; it is charged the real dynamic cost of the roads it
drives over. If a road on its route closes, it is stuck and never arrives.

| Scenario | Emergency | Dynamic event | Expected behaviour |
| --- | --- | --- | --- |
| `road_closure` | N12, Trauma, CRITICAL | step 2: close a key edge on the active ACO route | reactive layer re-routes, ambulance still arrives |
| `hospital_full` | N3, Cardio, HIGH | step 2: target hospital drops to 0 beds | CNP re-bid, hospital switch, new bed reserved |
| `rush_hour` | N8, ICU, CRITICAL | step 1: central roads to 3.5x | ACO re-routes around the spike, beats the static route |

## 7. Tech Stack and UI

- Backend: Python 3.10+ (3.11 recommended), FastAPI, Pydantic v2, NetworkX,
  NumPy, pytest, CORS for `http://localhost:5173`.
- Frontend: React 18 + Vite + Tailwind CSS + Recharts + custom interactive SVG
  city map, dark control-room theme.
- Three-column dashboard: Controls and scenarios (left), SVG map with pheromone
  heatmap toggle, ghost route and alerts (centre), and three tabs — BDI and
  utility table, FIPA ACL log, performance chart (right).

## 8. REST API Contract

| Endpoint | Purpose | Response |
| --- | --- | --- |
| `POST /api/sim/init` | reset with emergency node / specialty / priority | `{state, graph, hospitals, bdi, fipa_log, metrics}` |
| `POST /api/sim/step` | advance one tick | `{state, alerts, new_messages, route_changed}` |
| `POST /api/sim/event/road` | close/open or set traffic on an edge | `{updated_edge, re_routed, alerts, new_messages, state}` |
| `POST /api/sim/event/hospital` | set available beds | `{updated_hospital, re_assigned, alerts, new_messages, state}` |
| `POST /api/sim/scenario/{id}` | load a preset scenario | `{scenario_info, initial_state}` |
| `GET /api/sim/state` | full snapshot | simulation snapshot |
| `GET /api/scenarios` | list presets | `{scenarios: [...]}` |

## 9. Acceptance Criteria

1. `cd backend && python -m pytest -q` passes.
2. All three scenarios run end to end and produce the numbers in
   `results/comparison.csv`.
3. `cd frontend && npm run build` succeeds.
4. No agent can loop forever: the engine caps a run at `MAX_STEPS = 200`.
