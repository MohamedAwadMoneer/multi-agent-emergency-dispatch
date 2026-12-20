# Dynamic Emergency Ambulance & Hospital Routing - Multi-Agent System (v2)

A control-room prototype for emergency dispatch in Mansoura, Egypt. A
negation-aware, fail-safe Arabic triage agent structures the emergency call, a
Hybrid BDI + Utility ambulance agent runs a FIPA Contract Net with five
hospitals (including Round 2 re-bidding when a hospital fills up or becomes
unreachable due to road closures), and modular dynamic routing (`Dynamic
Dijkstra` and bio-inspired `Ant Colony Optimization`) continuously replans under
live obstacles.

Everything runs offline on a real OpenStreetMap road graph of the Mansoura
university-hospital district (50 nodes, 84 roads, 5 hospitals, 6 landmarks).

## Quick start

```bash
# 1. Backend (from repository root)
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# 2. Frontend (second terminal, from repository root)
cd frontend
npm install
npm run dev            # http://localhost:5173
```

Tests and 30-seed 4-way ablation benchmark (from repository root):

```bash
cd backend && python -m pytest tests/ -v    # 119/119 tests passing
cd .. && python scripts/run_benchmarks.py   # writes benchmark_results.json + results/comparison.{csv,md}
```

## What the operator does

1. **Patient intake** - pick the location (landmarks and hospitals by Arabic
   name), type the case in Egyptian or Modern Standard Arabic, set age, tick
   bleeding / unconscious.
2. **Run TriageAgent** - the card displays specialty, priority, matched
   keywords, suppressed negated keywords (if any), age-escalation rationale, and
   an explicit `needs_operator_review` gate whenever input is empty, ambiguous,
   or contains only negated symptoms.
3. **Confirm or override** - the operator can confirm flagged cases or override
   the priority; the decision and its reason are recorded in the FIPA ACL audit
   log.
4. **Dispatch** - the ambulance routes to the scene, broadcasts a Contract Net
   Call for Proposals (`query`), awards the highest-utility hospital (`agree`),
   reserves a bed, picks up the patient, and drives to the hospital while
   reacting to live obstacles (including Round 2 Contract Net re-bidding if the
   assigned hospital fills up or is cut off by road closures).

## Control room

Screenshots below are from this build running locally (`npm run dev` on
`http://localhost:5173`, FastAPI on `:8000`), 1440x900, seed 42. The call is
Egyptian Arabic - `ألم شديد في الصدر وضيق في النفس، مش بيعرق ومش عنده كحة` - age 72,
dispatched from كورنيش النيل (Nile corniche, `N10`).

**1. Intake and triage.** The operator picks the scene, types the call in
Arabic and runs the TriageAgent. The card shows the specialty, the priority, the
matched keyword, the age escalation (`HIGH -> CRITICAL` at 72) and the symptom it
dropped as negated (`كحه`, inside the scope of `مش`).

![Patient intake filled with an Arabic case](docs/screenshots/v2_01_intake_triage.png)

![Triage card: Cardio, CRITICAL, age escalation, suppressed negated keyword](docs/screenshots/v2_02_triage_card.png)

**2. Contract Net and live routing.** On dispatch the ambulance broadcasts a CFP
to all five hospitals, collects four `propose` messages and one pediatric
`refuse`, awards the highest-utility hospital (`agree`), and drives the awarded
route while the router replans around live obstacles.

![FIPA ACL Contract Net: CFP, five proposals, pediatric refusal, award to H3](docs/screenshots/v2_04_contract_net.png)

![Control room mid-run: ambulance on scene, active ACO route to the awarded hospital](docs/screenshots/v2_03_routing_map.png)

![Routing map close-up: active route, hospital bed counters, closed-road markers](docs/screenshots/v2_07_map_detail.png)

**3. Utility ranking and ablation results.** The BDI panel ranks the five
hospitals by time / capacity / specialty utility for the current run; the
Metrics tab renders the 30-seed 4-way ablation from `benchmark_results.json`.

![Hospital utility ranking with the awarded hospital highlighted](docs/screenshots/v2_05_bdi_utility.png)

![Metrics tab: 720-run 4-way ablation and paired differences](docs/screenshots/v2_06_ablation.png)

## Medical Triage Engine (Safety & Dialect Coverage)

`backend/core/triage.py` implements an explainable, offline clinical rule engine
for Egyptian Arabic dispatch:

* **Egyptian Arabic & clinical synonyms:** covers unconsciousness (`مش واعي`,
  `فاقد الوعي`, `أغمى عليه`), obstetric/severe bleeding (`حامل بتنزف`,
  `نزيف حمل`, `بيرجع دم`), airway/choking (`بيتخنق`, `مش قادر ياخد نفسه`,
  `غرق`), cardiac/stroke red flags (`قلبه واقف`, `مش حاسس بدراعي الشمال`,
  `عرق بارد`, `تنميل`, `وجع في الصدر`), trauma/electrocution (`ضرب نار`,
  `اتكهرب`), and pediatric seizures (`تشنجات`, `بيتشنّج`).
* **Negation & suffix-`ش` handling:** detects single- and two-word negators
  (`مفيش`, `ما فيش`, `مش`, `لا يوجد`, `بدون`, `بلا`, `لم`, `غير`, `ولا`, ...)
  within a **4-token lookback window** bounded by punctuation and contrast
  markers (`لكن`, `ولكن`, `بس`, `إنما`, `إلا`), while preserving self-negated
  vital-sign red flags including Egyptian `مـ...ـش` circumfixes (`مبيتنفسش`,
  `ما بيتنفسش`, `مش بيتكلم`, `مبيتكلمش`, `مبيردش`, `ما بيردش`, `مش واعي`).
* **Fail-safe escalation policy:** never silently downgrades uncertain inputs.
  Empty/whitespace and unrecognized/ambiguous texts escalate to `HIGH` with
  `needs_operator_review = true`; negated-only inputs avoid false-positive
  escalation while flagging `needs_operator_review = true` for confirmation.
* **Two-step age escalation:** `MEDIUM -> HIGH` for `age <= 12` or `age >= 65`;
  `HIGH -> CRITICAL` for `age >= 65` only.
* **Evaluation (`backend/tests/test_triage.py`):**
  * **Primary development set (55 labeled cases):** `55/55` (`100.0%`), `24` critical cases, **`0` critical under-triage**.
  * **Second developer-authored test set (24 Egyptian Arabic cases):** `24/24` (`100.0%`), `14` critical cases, **`0` critical under-triage** *(authored by the same developer, not a blind clinical generalization benchmark)*.

## Scientific Evaluation: 4-Way Ablation Study

Generated reproducibly by `python scripts/run_benchmarks.py` (thin CLI wrapper
calling `backend/run_experiments.py`) across **3 hand-crafted scenarios × 2
obstacle modes × 4 configurations × 30 deterministic seeds (`0..29`) = 720
runs** (95% CI using Student's $t_{0.025, 29} = 2.045$; full data in
`benchmark_results.json`, `results/comparison.csv`, and `results/comparison.md`).
Note that deterministic cells (zero-variance configurations on scripted
scenarios) repeat the identical deterministic run across all 30 seeds and are
labeled `deterministic` rather than printing degenerate `[x, x]` CIs.

All four configurations face the **exact same pre-generated, router-independent
obstacle schedule** per `(scenario, seed)`:
* **(A) `Static Dijkstra + Nearest Hospital`** — plans once on free-flow costs, no replanning, no capacity awareness.
* **(B) `Dynamic Dijkstra + Nearest Hospital`** — recomputes shortest paths on live road weights/closures at every step, no capacity awareness.
* **(C) `Contract Net + Dynamic Dijkstra`** — capacity-aware hospital selection & Round 2 re-bidding via Contract Net paired with exact dynamic shortest-path routing.
* **(D) `Contract Net + ACO`** — capacity-aware hospital selection & Round 2 re-bidding via Contract Net paired with Max-Min Ant Colony Optimization (25 ants, 30 iterations).

### Summary Table (30 seeds per cell; zero-variance cells marked `deterministic`)

| Scenario | Config | Valid Arrivals | Failures | Mean ± SD (min) | 95% CI (min) | Compute (ms/call) | Paired `ACO − Dyn. Dijkstra` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **road_closure** | (A) Static Dijkstra + Nearest | 0/30 | 30 | n/a | n/a | 0.0564 | — |
| | (B) Dynamic Dijkstra + Nearest | 30/30 | 0 | 8.81 (det.) | deterministic | 0.0630 | — |
| | (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 8.88 (det.) | deterministic | 0.0773 | — |
| | (D) Contract Net + ACO | 30/30 | 0 | 9.87 ± 0.92 | [9.53, 10.21] | 40.2787 | `+0.99 min` `[+0.65, +1.33]` |
| **road_closure + random** | (A) Static Dijkstra + Nearest | 0/30 | 30 | n/a | n/a | 0.0870 | — |
| | (B) Dynamic Dijkstra + Nearest | 26/30 | 4 | 10.84 ± 3.23 | [9.63, 12.05] | 0.0578 | — |
| | (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 10.52 ± 3.13 | [9.35, 11.69] | 0.0753 | — |
| | (D) Contract Net + ACO | 30/30 | 0 | 12.08 ± 3.81 | [10.65, 13.50] | 38.2825 | `+1.55 min` `[+0.80, +2.31]` |
| **hospital_full** | (A) Static Dijkstra + Nearest | 0/30 | 30 | 11.21 (det.) | deterministic | 0.0894 | — |
| | (B) Dynamic Dijkstra + Nearest | 0/30 | 30 | 11.21 (det.) | deterministic | 0.0750 | — |
| | (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 15.26 (det.) | deterministic | 0.1034 | — |
| | (D) Contract Net + ACO | 30/30 | 0 | 17.28 ± 1.07 | [16.88, 17.68] | 49.6224 | `+2.02 min` `[+1.62, +2.42]` |
| **hospital_full + random** | (A) Static Dijkstra + Nearest | 0/30 | 30 | 16.89 ± 4.15 | [14.10, 19.67] | 0.0847 | — |
| | (B) Dynamic Dijkstra + Nearest | 0/30 | 30 | 13.13 ± 2.27 | [12.29, 13.98] | 0.0599 | — |
| | (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 16.72 ± 2.01 | [15.97, 17.47] | 0.1038 | — |
| | (D) Contract Net + ACO | 30/30 | 0 | 19.77 ± 3.35 | [18.52, 21.01] | 48.9337 | `+3.04 min` `[+2.17, +3.91]` |
| **rush_hour** | (A) Static Dijkstra + Nearest | 30/30 | 0 | 10.65 (det.) | deterministic | 0.0271 | — |
| | (B) Dynamic Dijkstra + Nearest | 30/30 | 0 | 8.77 (det.) | deterministic | 0.0282 | — |
| | (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 10.20 (det.) | deterministic | 0.0383 | — |
| | (D) Contract Net + ACO | 30/30 | 0 | 10.32 ± 0.39 | [10.18, 10.47] | 25.3038 | `+0.12 min` `[-0.02, +0.27]` |
| **rush_hour + random** | (A) Static Dijkstra + Nearest | 30/30 | 0 | 10.65 (det.) | deterministic | 0.0244 | — |
| | (B) Dynamic Dijkstra + Nearest | 29/30 | 1 | 8.77 (det.) | deterministic | 0.0250 | — |
| | (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 10.20 (det.) | deterministic | 0.0355 | — |
| | (D) Contract Net + ACO | 30/30 | 0 | 10.32 ± 0.39 | [10.18, 10.47] | 23.7459 | `+0.12 min` `[-0.02, +0.27]` |

### Key Scientific Findings

1. **Dynamic replanning solves road closures (`A` vs `B`):** Static routing fails
   on every closure (`0/30`), whereas live replanning succeeds in `30/30` runs
   (`8.81 min`) and lowers `rush_hour` travel time from `10.65` to `8.77 min`.
2. **Capacity-aware hospital selection + re-bidding via Contract Net (`B` vs `C`):**
   Without capacity awareness, both Static and Dynamic Dijkstra arrive at
   zero-bed hospitals in `hospital_full` (`0/30` valid) and lose runs to random
   bed drops in `road_closure + random` (`26/30`). Capacity-aware hospital
   selection + Round 2 re-bidding implemented via Contract Net achieves
   **`30/30` valid arrivals (0 failures) across all six scenario modes**
   (`180/180` for both `(C)` and `(D)`). *(Note: a centralized capacity-aware
   baseline was not tested; this ablation isolates capacity-aware Contract Net
   re-bidding against capacity-blind nearest-hospital baselines.)*
3. **Specialty/capacity tradeoff in `rush_hour` (`B` vs `C`):** In `rush_hour`,
   `(C)` averages `10.20 min` compared to `(B)`'s `8.77 min` (~`1.4 min`
   tradeoff) because the utility function prioritizes specialty match and
   available capacity over strictly choosing the geographically nearest
   hospital.
4. **Honest routing comparison on 50 nodes (`C` vs `D`):** On this 50-node
   single-ambulance graph, `Contract Net + Dynamic Dijkstra` achieves lower mean
   travel time than `Contract Net + ACO` in `road_closure` (`+0.99` / `+1.55
   min`) and `hospital_full` (`+2.02` / `+3.04 min`), while the `rush_hour`
   paired difference (`+0.12 min`, 95% CI `[-0.02, +0.27]`) crosses zero.
   Compute latency is `0.04–0.10 ms/call` for Dynamic Dijkstra vs
   `23.75–49.62 ms/call` for ACO. ACO is included as a modular, bio-inspired swarm routing
   alternative for demonstration and future work on larger road networks and
   multi-ambulance fleets.

## Repository layout

```
backend/
  core/              models, environment, triage, agents, aco, obstacles, simulation, fipa_acl, baseline
  data/              mansoura_map.json (ODbL)
  tests/             test_map_integrity.py, test_triage.py, test_mas_v2.py,
                     test_ablation.py, test_pickup_invariant.py (119 tests)
  main.py            FastAPI app
  run_experiments.py 30-seed 4-way ablation runner & JSON/CSV/Markdown exporter
frontend/
  src/components/    MansouraMap, PatientForm, ControlBar, BDIInspector, FipaLog, MetricsChart
scripts/
  build_mansoura_map.py   rebuilds the snapshot from OSM
  run_benchmarks.py       thin CLI wrapper calling backend/run_experiments.py
results/
  comparison.csv     720-row per-run ablation dataset
  comparison.md      30-seed statistical summary tables (Mean ± SD, 95% CI, paired diffs, ms/call)
docs/screenshots/    control-room screenshots from this build (see "Control room")
LICENSE              MIT License (code)
PROJECT_SPEC_v2.md   implementation spec (rules, formulas, ablation results, limits)
```

## Data and licence

* Code is licensed under the **MIT License** (`LICENSE`).
* Map data © OpenStreetMap contributors, licensed under **ODbL 1.0**
  (https://www.openstreetmap.org/copyright). The derived graph in
  `backend/data/mansoura_map.json` is distributed under the same licence.
* Bed counts, hospital specialties, wait times and the ambulance station are
  **curated simulation data** for the academic scenario. They are not live
  hospital feeds and must not be used for real dispatch.
