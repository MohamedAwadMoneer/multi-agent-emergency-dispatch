# Dynamic Emergency Ambulance & Hospital Routing - Multi-Agent System (v2)

A control-room prototype for emergency dispatch in Mansoura, Egypt. A
rule-based triage agent reads the Arabic case, a BDI ambulance agent runs a
Contract Net with five hospitals over a utility function, and an Ant Colony
Optimization router keeps re-planning while roads close and hospitals fill up.

Everything runs offline on a real OpenStreetMap road graph of the
university-hospital district.

![Control room](docs/screenshots_v2/02_patient_form_triage.png)

## Quick start

```bash
# backend
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev            # http://localhost:5173
```

Tests and benchmark:

```bash
cd backend && python3 -m pytest -q          # 29 tests
python3 scripts/run_benchmarks.py           # writes benchmark_results.json
```

## What the operator does

1. **Patient intake** - pick the location (landmarks and hospitals by Arabic
   name), type the case in Arabic, set age, tick bleeding / unconscious.
2. **Run TriageAgent** - the card shows the specialty, the priority, the matched
   keywords, the rationale, and the age-escalation row that fired, if any.
3. **Override if needed** - the operator can change the priority; the change and
   its reason are written into the FIPA log.
4. **Dispatch** - the ambulance routes to the scene, calls for hospital bids,
   awards the contract, and drives. Obstacles can be seeded (reproducible) or
   injected by hand by clicking a road.

## What changed from v1

| | v1 | v2 |
| --- | --- | --- |
| Map | hand-drawn 20-node grid | real OSM snapshot, 50 nodes / 84 roads, 5 hospitals, 6 landmarks |
| Input | specialty and priority typed by hand | Arabic patient form -> TriageAgent -> structured case |
| Agents | 3 | 4 (TriageAgent added) |
| Hospital choice | specialty + beds + ETA | + pediatric bonus, pediatric refusal for adults, per-priority weights |
| Obstacles | three scripted scenarios | seeded random obstacles with solvability guards, plus the scenarios |
| Audit | FIPA log | FIPA log + operator override events |
| Benchmarks | 34.3% time saved (grid) | 12.5% mean on rush hour; see below |

## Measured results

From `scripts/run_benchmarks.py`, 5 seeds x 3 scenarios x 2 obstacle modes:

| Scenario | ACO valid arrivals | Dijkstra valid arrivals | Mean time saved |
| --- | --- | --- | --- |
| Road closure | 5/5 | 0/5 | not comparable (baseline never arrives) |
| Hospital full | 5/5 | 0/5 | 23.9% (16.9 .. 36.3) |
| Rush hour | 5/5 | 5/5 | 12.5% (0.0 .. 15.6) |
| Hospital full + random obstacles | 4/5 | 0/5 | 6.8% (-45.8 .. 35.1) |

Honest reading:

* On a real road graph the gain is **smaller than v1's 34%**: there are fewer
  alternative routes, and in one seed ACO saves nothing.
* `hospital_full` is a **correctness** win: the baseline reaches a hospital that
  has no bed, so its arrivals are not valid.
* ACO can be slower: one random-obstacle run came out 45.8% worse, and one run
  left both vehicles cut off. Both are in the results file.
* Planning cost: ACO 15-75 ms per route vs Dijkstra 0.1-0.4 ms on this graph.

## The five fixes in this version

1. The FIPA example uses a HIGH case escalated by age, because bleeding alone is
   already CRITICAL.
2. Specialty ties break on keyword criticality first, ICU above Trauma, so
   "مش بيتنفس" lands on ICU, not Trauma.
3. Age escalation is an explicit two-step table (MEDIUM->HIGH at >=65 or <=12;
   HIGH->CRITICAL at >=65 only).
4. No v1 number is promised; section "Measured results" reports the new ones.
5. The manual priority override is a logged FIPA `inform` from `Operator`, with
   previous value, new value and reason.

## Repository layout

```
backend/
  core/         models, environment, triage, agents, aco, obstacles, simulation, fipa_acl, baseline
  data/         mansoura_map.json (ODbL) + osm_cache/ (raw tiles, not needed at runtime)
  tests/        test_map_integrity.py, test_triage.py, test_mas_v2.py
  main.py       FastAPI app
frontend/
  src/components/  MansouraMap, PatientForm, ControlBar, BDIInspector, FipaLog, MetricsChart
scripts/
  build_mansoura_map.py   rebuilds the snapshot from OSM
  run_benchmarks.py       produces benchmark_results.json
docs/
  screenshots_v2/         control room captures
PROJECT_SPEC_v2.md        the implementation spec (rules, formulas, results, fixes)
```

## Data and licence

* Map data © OpenStreetMap contributors, licensed under **ODbL 1.0**
  (https://www.openstreetmap.org/copyright). The derived graph in
  `backend/data/mansoura_map.json` is distributed under the same licence.
* Bed counts, hospital specialties, wait times and the ambulance station are
  **curated simulation data** for the academic scenario. They are not live
  hospital feeds and must not be used for real dispatch.
* Git: `master` holds v1, branch `v2-mansoura` holds this version.
