# Ambulance MAS v2 - implementation spec (as built)

This document describes the system implemented in this repository. It documents
every engineering, clinical-safety, and evaluation decision in the codebase.
Every benchmark figure comes directly from `python scripts/run_benchmarks.py`
(`benchmark_results.json` and `results/comparison.md`) and
`backend/tests/test_triage.py`; nothing is estimated by hand.

## 1. City and map

* `backend/data/mansoura_map.json` is the single source of truth: **50 nodes,
  84 roads, 5 hospitals, 6 landmarks**, one connected component.
* Built once from OpenStreetMap extracts by `scripts/build_mansoura_map.py`.
  Licence: **ODbL 1.0**, credit "© OpenStreetMap contributors".
* Roads carry their real length, class and OSM polyline. Travel time is
  `length / speed`, with primary 50, secondary 40, tertiary 30, residential and
  unclassified 25 km/h. Base times on the snapshot run 0.4 - 3.94 minutes.
* Hospitals: H1 University Hospital (Trauma/ICU/General, 12 beds), H2 Emergency
  Hospital (Trauma/ICU, 8), H3 Cardiothoracic Center (Cardio/ICU/General, 10),
  H4 International Hospital (General/Cardio/Trauma, 12), H5 University
  Children's Hospital (General/ICU/Pediatric, 7, `is_pediatric = true`).
* The ambulance station snaps to node N27 (89 m from the real station point).
* **Data disclaimer, repeated in the UI footer:** bed counts, specialties and
  wait times are curated simulation data, not live hospital feeds.

## 2. Agents

| Agent | Type | Job |
| --- | --- | --- |
| TriageAgent | simple reflex (fail-safe) | Arabic case text + age + flags -> specialty, priority, review flag, rationale |
| AmbulanceAgent | Hybrid BDI + Contract Net | route to the scene, call for hospital bids (Round 1 & Round 2 re-bid), award, pick up patient, transport, replan |
| HospitalAgent (x5) | contract-net bidder | bid with beds, specialty match, wait time; reserve a bed on `agree` |
| TrafficAgent | reactive | closes roads and raises congestion on request, informs the ambulance |
| Operator | human-in-the-loop | reviews flagged cases and confirms/overrides priority via logged FIPA messages |

## 3. Medical triage engine (`backend/core/triage.py`)

1. **Arabic normalisation (`normalize_arabic`):** unifies `أ/إ/آ/ٱ -> ا`,
   `ى/ئ -> ي`, `ؤ -> و`, `ة -> ه`, strips diacritics (including shadda),
   tatweel, punctuation, and leading definite articles (`ال` on words > 3 chars).
2. **Egyptian Arabic & clinical synonym coverage:** phrase- and prefix-aware
   matching (looking through glued prefixes `و/ف/ب/ال`) across:
   * *Unconsciousness / unresponsiveness:* `مش واعي`, `غير واعي`, `فاقد الوعي`, `أغمى عليه`, `مغمى عليه`, `مبيردش`, `ما بيردش`, `لا يستجيب` (`ICU`, `CRITICAL`)
   * *Obstetric & severe bleeding:* `حامل بتنزف`, `نزيف حمل`, `نزيف مهبلي`, `نزيف شديد`, `بتنزف`, `بيرجع دم`, `ترجيع دم`, `قيء دموي` (`Trauma`, `CRITICAL`)
   * *Choking, airway, drowning & electrocution:* `بيتخنق`, `شرقان`, `مش قادر ياخد نفسه`, `مش بيتنفس`, `مبيتنفسش`, `ما بيتنفسش`, `غرق`, `اتكهرب`, `وشه أزرق` (`ICU`, `CRITICAL`)
   * *Cardiac & stroke red flags:* `قلبه واقف`, `مش حاسس بدراعي الشمال`, `عرق بارد`, `تنميل في الدراع الشمال`, `مش بيتكلم`, `مبيتكلمش`, `ما بيتكلمش`, `شلل نصفي`, `لسانه تقيل` (`Cardio`, `CRITICAL`); `وجع في الصدر`, `تنميل`, `ضغط عالي` (`Cardio`, `HIGH`)
   * *Major trauma & seizures:* `ضرب نار`, `مضروب بالنار`, `طعنة`, `دهس` (`Trauma`, `CRITICAL`); `تشنجات`, `بيتشنّج`, `تشنج حراري`, `نوبة صرع` (`ICU`, `CRITICAL`)
   * *Routine complaints:* `كدمة`, `صداع خفيف`, `برد`, `رشح`, `مغص بسيط`, `التواء`, `خدش`, `التهاب حلق`, `سخونية خفيفة` (`MEDIUM`)
3. **Negation & Egyptian suffix-`ش` handling:**
   * Self-negated vital-sign red flags (phrases beginning with a negation cue
     *or* Egyptian `مـ...ـش` circumfix verbs like `مبيتنفسش`, `مبيتكلمش`,
     `مبيردش`) are matched first and their token spans are consumed.
   * Remaining symptom occurrences are checked against single-token (`مفيش`,
     `مافيش`, `مش`, `موش`, `لا`, `ولا`, `بدون`, `بلا`, `لم`, `لن`, `ليس`, `غير`,
     `معندوش`, ...) and two-token (`ما فيش`, `لا يوجد`, `ما عندوش`, `من غير`,
     ...) negators within a **4-token lookback window** (`NEGATION_WINDOW = 4`),
     stopping at punctuation clause splits and contrast markers (`لكن`, `ولكن`,
     `بس`, `إنما`, `إلا`, `غير أن`).
4. **Specialty tie-break:** affirmed keyword count per specialty, breaking ties
   first by **number of critical keywords matched**, then by
   **Cardio > ICU > Trauma > General**.
5. **Priority & fail-safe escalation policy (`TriageDecision`):**
   * `bleeding`, `unconscious`, or any affirmed `CRITICAL` phrase -> `CRITICAL`
     (with `needs_operator_review = true` if `case_text` is empty).
   * Affirmed `HIGH` phrase -> `HIGH`.
   * **Empty/whitespace text** (without critical flags) -> `HIGH` fail-safe
     with `needs_operator_review = true` (`review_reason = "empty_input"`).
   * Affirmed `ROUTINE` phrase -> `MEDIUM` (`needs_operator_review = false`).
   * **Only negated symptoms** -> `MEDIUM` with `needs_operator_review = true`
     (`review_reason = "only_negated_symptoms"`).
   * **Unrecognized / ambiguous symptom text** -> `HIGH` fail-safe with
     `needs_operator_review = true` (`review_reason = "unrecognized_symptoms"`).

### Age escalation - explicit two-step table

| From | To | Condition |
| --- | --- | --- |
| MEDIUM | HIGH | age >= 65 **or** age <= 12 |
| HIGH | CRITICAL | age >= 65 (elderly only) |

### Triage evaluation (`backend/tests/test_triage.py`)

* **Primary development set (55 labeled Egyptian Arabic cases):** `55/55` (`100.0%`), `24` critical cases, **`0` critical under-triage**.
* **Second developer-authored test set (24 Egyptian Arabic cases, including suffix-`ش` and new critical triggers):** `24/24` (`100.0%`), `14` critical cases, **`0` critical under-triage** *(developer-authored verification suite, not a blind external generalization benchmark)*.

## 4. Hospital selection & Round 2 Contract Net re-bidding

```
U(h, r) = w1 * TimeScore + w2 * CapacityScore + w3 * SpecialtyMatch
          - w4 * CongestionPenalty + PediatricBonus

TimeScore        = 1 / (1 + eta / 10)
CapacityScore    = available_beds / max_beds
SpecialtyMatch   = 1.0 if the specialty is offered, else 0.25
CongestionPenalty= max(0, avg_traffic - 1) / 3
PediatricBonus   = +0.15 when age <= 14, the hospital is pediatric and it has a bed
```

Weights by priority: CRITICAL (0.50, 0.10, 0.35, 0.20), HIGH (0.40, 0.20, 0.30,
0.20), MEDIUM (0.30, 0.35, 0.20, 0.15).

* A pediatric hospital refuses adult cases (`pediatric_facility_adult_case`); a
  full hospital refuses with `capacity_full`.
* **Patient-pickup invariant:** when `capacity_full` triggers Round 2 re-bidding
  while `phase == "to_emergency"`, the ambulance updates its awarded hospital
  intention but continues to the emergency scene to pick up the patient before
  routing to the new hospital (verified across 48 cases in
  `test_pickup_invariant.py`).
* **Round 2 re-bidding on unreachable hospital:** if a road closure isolates the
  assigned hospital (`find_route` returns no path / `inf`), `AmbulanceAgent`
  excludes that hospital, broadcasts a Round 2 CFP (`round = 2`,
  `reason = "hospital_unreachable"`) from its current node across remaining
  reachable hospitals, logs all Round 2 FIPA ACL messages, and only marks
  `stuck = true` if no reachable hospital remains.

## 5. Modular dynamic routing (`DynamicDijkstraRouter` & `ACORouter`)

`SimulationEngine` supports two interchangeable dynamic routers sharing the same
`find_route(start, goal)` interface, with alerts dynamically reporting the
active router name (`Dynamic Dijkstra` vs `ACO`):

1. **`DynamicDijkstraRouter` (`backend/core/baseline.py`):** exact shortest-path
   replanning over live edge weights (`base_time * traffic_level`) and closures.
2. **`ACORouter` (`backend/core/aco.py`):** Max-Min Ant Colony Optimization
   (`alpha = 1.0`, `beta = 2.5`, `rho = 0.4`, `Q = 100`, `25` ants, `30`
   iterations, pheromone bounds `[0.05, 5.0]`, trail decay `0.15` on road
   mutations, Dijkstra fallback flagged with `fallback = true`).

## 6. Router-independent obstacle schedule (`backend/core/obstacles.py`)

`SeededRandomObstacleGenerator(..., emergency_node=...)` pre-generates the full
obstacle schedule at `t = 0` from `(env_initial, seed, emergency_node)` alone —
independent of the ambulance's router or live position — drawing 1–2 events
between steps 3 and 8 (`road_closed` 55%, `traffic_spike` 33%, `hospital_full`
12%) with graph-connectivity and capacity guards. All four ablation
configurations therefore face the exact same obstacle stream at the exact same
ticks.

## 7. Protocols & API

FIPA ACL messages carry the seven protocol fields plus `timestamp` and `step`:
`TriageAgent --request--> Ambulance_1 --query (CFP)--> ALL_HOSPITALS`,
`Hospital_x --propose/refuse--> Ambulance_1 --agree--> Hospital_chosen`,
`TrafficAgent/Hospital_x/Operator --inform--> Ambulance_1`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | health check |
| GET | `/api/map` | 50-node map snapshot, geometry, hospitals, landmarks |
| GET | `/api/scenarios` | three demo scenarios |
| GET | `/api/benchmarks` | 30-seed 4-way ablation methodology, summary, and paired diffs |
| POST | `/api/sim/triage` | run TriageAgent alone (includes review flags & negated keywords) |
| POST | `/api/sim/init` | start a run: patient, seed, obstacles, router_type, override/confirmation |
| POST | `/api/sim/step` | advance one tick |
| GET | `/api/sim/state` | full snapshot |
| POST | `/api/sim/event/road` | close/open a road or set congestion |
| POST | `/api/sim/event/hospital` | set a hospital's bed count |

## 8. Scientific evaluation: 4-way ablation study

Executed by `python scripts/run_benchmarks.py` (calling
`backend/run_experiments.py`) across **3 hand-crafted scenarios × 2 obstacle
modes × 4 configurations × 30 deterministic seeds (`0..29`) = 720 runs** (95% CI
with Student's $t_{0.025, 29} = 2.045$; zero-variance deterministic cells repeat
the same run across 30 seeds and are labeled `deterministic`).

### Ablation results (`results/comparison.md`)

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

### Honest interpretation

1. **Dynamic replanning (`A` vs `B`):** resolves `road_closure` (`0/30` -> `30/30`)
   and lowers `rush_hour` travel time (`10.65` -> `8.77 min`).
2. **Capacity-aware hospital selection + re-bidding via Contract Net (`B` vs `C`):**
   drives valid hospital allocation (`0/30` -> `30/30` in both `hospital_full`
   modes; `26/30` -> `30/30` in `road_closure + random`), achieving **180/180
   valid arrivals (0 failures)** across all six scenario modes. A centralized
   capacity-aware baseline was not tested; the comparison isolates
   capacity-aware Contract Net re-bidding against capacity-blind nearest-hospital
   baselines.
3. **Specialty/capacity tradeoff in `rush_hour` (`B` vs `C`):** `(C)` averages
   `10.20 min` vs `(B)`'s `8.77 min` (~`1.4 min` tradeoff) because Contract Net
   utility balances specialty match and capacity rather than selecting the
   closest facility unconditionally.
4. **Dynamic Dijkstra vs ACO (`C` vs `D`):** on this 50-node single-ambulance
   graph, `Contract Net + Dynamic Dijkstra` achieves lower mean travel time in
   `road_closure` (`+0.99` / `+1.55 min`) and `hospital_full` (`+2.02` /
   `+3.04 min`), while the `rush_hour` paired difference (`+0.12 min`, 95% CI
   `[-0.02, +0.27]`) crosses zero. Compute latency is `0.04–0.13 ms/call`
   (`0.04–0.10 ms/call` in the table above) for Dynamic Dijkstra vs `26–45
   ms/call` (`24–50 ms/call` in the table above) for ACO. ACO is retained as a
   modular bio-inspired swarm alternative for demonstration and future work on
   larger networks and multi-ambulance fleets.

## 9. Verification & known limits

* **Test suite (`cd backend && python -m pytest tests/ -v`):** **119/119 passing**
  (`test_map_integrity.py`, `test_triage.py`, `test_mas_v2.py`,
  `test_ablation.py`, `test_pickup_invariant.py`).
* **Known limits:** bed counts and wait times are curated simulation data; a
  centralized capacity-aware baseline was not tested; the 50-node
  single-ambulance graph does not exhibit multi-ambulance fleet congestion
  contention where ACO's stigmergic load spreading would apply; unusual Arabic
  phrasing outside the rule lexicon triggers `needs_operator_review = true`
  rather than guessing silently.
