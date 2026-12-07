# Antigravity Pro — phase-gated implementation prompts

> **v2 note (read first).** The prompts below were written for v1 (20-node grid,
> 4 hospitals, no triage agent). They are kept as the historical build order.
> For the current version use `PROJECT_SPEC_v2.md` as the source of truth and
> the v2 delta prompt at the bottom of this file; where the two disagree,
> PROJECT_SPEC_v2.md wins.

Use these in order. Each prompt starts by pointing Antigravity at
`PROJECT_SPEC.md`, so field names, constants and API shapes stay stable.

**Rule:** do not start a phase until the previous phase's checks pass.
Backend before frontend; tests before UI.

---

## PROMPT 1 — Backend core: environment, FIPA ACL, ACO, baseline

```
Read PROJECT_SPEC.md in the repository root and treat it as the single source of
truth. Do not rename fields or change any constant listed there.

Implement Phase 1 and Phase 2 inside backend/:

1. backend/requirements.txt with fastapi, uvicorn, pydantic>=2, networkx, numpy,
   pytest, httpx.
2. backend/core/models.py — Pydantic v2 schemas: Performative, Specialty,
   Priority enums, FIPAMessage (7 protocol fields + timestamp + step, with
   validators rejecting any other ontology or language), NodeModel, EdgeModel,
   HospitalModel, EmergencyModel, UtilityRow, BDIModel, MetricsModel.
3. backend/core/environment.py — CityEnvironment over NetworkX: exactly 20 nodes
   on the fixed coordinates from PROJECT_SPEC.md section 2, 34 bidirectional
   edges, 4 hospitals on distinct corner nodes. Edge attributes base_time,
   traffic_level, is_closed, pheromone. Methods: edge_cost, path_cost, dijkstra,
   close_road, open_road, set_traffic, update_hospital_beds, pheromone_map,
   snapshot. No magic numbers outside named constants.
4. backend/core/fipa_acl.py — FIPAMessage factory and MessageBus with a full
   audit log, broadcast to ALL_HOSPITALS, per-agent mailboxes and history().
5. backend/core/aco.py — ACORouter with alpha=1.0, beta=2.5, rho=0.4, Q=100.0,
   25 ants, 30 iterations. Returns path, cost and a normalized pheromone map.
   Add decay_edges() so a road change wipes the trail into it.
6. backend/core/baseline.py — StaticDijkstraBaseline: plan once on free-flow
   times, then step() the fixed route through real dynamic costs; if a road on
   the route closes, mark the run stuck and stop.

Verify before finishing: the graph has 20 nodes and 34 edges and is connected;
ACO returns a path whose cost equals the sum of its edge costs and is within 15%
of Dijkstra on 20 random node pairs.
```

---

## PROMPT 2 — MAS, simulation engine and pytest suite

```
Read PROJECT_SPEC.md. Implement Phase 3 and Phase 4 inside backend/.

1. backend/core/agents.py
   - TrafficAgent: close_road / open_road / set_traffic, each applying the change,
     decaying pheromone on that edge, and sending a FIPA ACL `inform` to
     Ambulance_1.
   - HospitalAgent: handles `query` (CNP call for proposals) with `propose` or
     `refuse`, reserves a bed on `agree`, and emits `inform` capacity_full.
   - AmbulanceAgent: Hybrid BDI + Utility. Beliefs/Desires/Intentions as in
     section 3. dispatch() runs the Contract Net: query -> collect proposals ->
     ACO route per proposal -> utility score with the priority weight table ->
     agree to the winner. Reactive layer: on inform road_closed / traffic_update
     affecting the active route, or capacity_full for the chosen hospital,
     immediately re-route with ACO or re-open the Contract Net.

2. backend/core/simulation.py
   - SimulationEngine with reset(), step(), apply_road_event(),
     apply_hospital_event(), snapshot(), load_scenario().
   - Three preset scenarios exactly as in section 6: road_closure, hospital_full,
     rush_hour. Each step advances the ambulance one node and the shadow
     Dijkstra baseline one node.
   - Metrics: ACO total minutes, Dijkstra total minutes, time saved %, re-route
     counts, arrival flags, and whether each arrival was to a hospital that still
     had a bed.
   - Hard cap MAX_STEPS = 200 so no run can loop forever.

3. backend/tests/test_mas.py — tests for: graph layout and connectivity, edge
   cost formula and closure, ACO path validity and near-optimality, ACO never
   crossing a closed road, pheromone map normalization, static baseline getting
   stuck, FIPA field validation and performative/ontology rejection, bus
   broadcast, hospital propose/refuse, bed reservation on agree, utility weights
   per priority, all three scenarios end to end, no infinite loop, and every
   message in the log respecting the protocol.

Run `cd backend && python -m pytest -q` and fix issues until every test passes.
```

---

## PROMPT 3 — FastAPI server and REST API

```
Read PROJECT_SPEC.md section 8. Implement backend/main.py with FastAPI:

- CORS allowing http://localhost:5173 and http://127.0.0.1:5173.
- One in-memory SimulationEngine session guarded by a threading lock.
- POST /api/sim/init, POST /api/sim/step, POST /api/sim/event/road,
  POST /api/sim/event/hospital, POST /api/sim/scenario/{id}, GET /api/sim/state,
  GET /api/scenarios, GET /health.
- Pydantic request models with validation (traffic_level between 1.0 and 4.0,
  available_beds >= 0); 400 for a bad edge, 404 for an unknown scenario.

Verify with a TestClient that every endpoint returns 200 and JSON containing the
keys listed in section 8.
```

---

## PROMPT 4 — Interactive control-room frontend

```
Read PROJECT_SPEC.md and inspect backend/main.py response shapes. Scaffold the
React + Vite + Tailwind app in frontend/ (React 18, Tailwind 3, Recharts 2).

1. src/App.jsx — dark 3-column control room: ControlPanel (left), CityMap
   (centre) with an alerts bar, right panel with three tabs.
2. src/components/CityMap.jsx — SVG map of the 20 nodes and 4 hospitals with bed
   badges, edges coloured by traffic_level, dashed red closed roads, a glowing
   ACO route, a dashed ghost of the previous route after a re-route, the static
   Dijkstra route in pink, the ambulance marker, a toggleable pheromone heatmap,
   and click-on-edge to close/open or spike traffic.
3. src/components/ControlPanel.jsx — emergency node/specialty/priority, Dispatch,
   Play/Pause/Step/Reset, the three preset scenario buttons, heatmap and ghost
   toggles.
4. src/components/BDIInspector.jsx — live beliefs, desires, intentions and the
   hospital utility comparison table.
5. src/components/FipaLog.jsx — colour-coded FIPA ACL stream, click to expand the
   full JSON.
6. src/components/MetricsChart.jsx — Recharts comparison of Dynamic ACO vs
   Static Dijkstra.
7. src/api/client.js — thin fetch wrapper over the endpoints in section 8.
8. vite.config.js proxying /api and /health to http://localhost:8000.

Verify with `npm run build` and then against a running backend.
```


---

## PROMPT 0 — v2 delta (apply on top of the v1 build)

```
Read PROJECT_SPEC_v2.md in the repository root and treat it as the single source
of truth. Keep every field name and constant it lists.

1. Replace the hand-drawn grid with backend/data/mansoura_map.json (50 nodes,
   84 roads, 5 hospitals, 6 landmarks, ODbL 1.0). Load it in CityEnvironment;
   keep the ODbL credit and the curated-data disclaimer in the UI and README.
2. Add backend/core/triage.py: Arabic normalisation (alef/ya/ta-marbuta,
   diacritics, tatweel, punctuation), phrase-aware keyword matching that looks
   through the glued و/ف/ب/ال prefixes, tie-break by keyword criticality then
   Cardio > ICU > Trauma > General, and the explicit two-step age table
   (MEDIUM->HIGH at >=65 or <=12; HIGH->CRITICAL at >=65 only). No other age
   rule anywhere in the code.
3. Add the TriageAgent to the message flow: patient form -> TriageAgent
   --request--> Ambulance_1 (case + rationale) -> --inform accepted--> back.
4. Utility function: add the +0.15 pediatric bonus (age <= 14, pediatric
   hospital, bed available) and make a pediatric hospital refuse an adult case
   with reason pediatric_facility_adult_case.
5. Add backend/core/obstacles.py: 1-2 seeded events between steps 3 and 8
   (road closure / traffic spike / hospital full) with two guards - never close
   a road the ambulance cannot detour around, never empty a hospital that is the
   last one with a bed. A closure with no detour degrades to congestion.
6. Log the operator's manual priority override as a FIPA inform from Operator
   with previous, updated and reason; re-score the utility table on receipt.
7. Add scripts/run_benchmarks.py (5 seeds x 3 scenarios x 2 obstacle modes) and
   put its measured output in README.md. Do not reuse v1 numbers.
```
