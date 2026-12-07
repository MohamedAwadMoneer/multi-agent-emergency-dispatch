# Ambulance MAS v2 - implementation spec (as built)

This document describes the system that is actually in this repository. It
follows the structure of the approved v2 document and names every place where
the code had to decide something the document left open. Every number in the
benchmark section comes from `scripts/run_benchmarks.py`; nothing is estimated.

## 1. City and map

* `backend/data/mansoura_map.json` is the single source of truth: **50 nodes,
  84 roads, 5 hospitals, 6 landmarks**, one connected component.
* Built once from OpenStreetMap extracts by `scripts/build_mansoura_map.py`
  (raw tiles are cached in `backend/data/osm_cache/`). Licence: **ODbL 1.0**,
  credit "© OpenStreetMap contributors".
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
| TriageAgent | simple reflex | Arabic case text + age + flags -> specialty, priority, reason |
| AmbulanceAgent | BDI + Contract Net | route to the scene, call for hospital bids, award, transport |
| HospitalAgent (x5) | contract-net bidder | bid with beds, specialty match, wait time; reserve a bed on `agree` |
| TrafficAgent | reactive | closes roads and raises congestion on request, informs the ambulance |
| Operator | human | overrides the priority; the override is a logged FIPA message |

## 3. Triage rules

1. `normalize_arabic`: unify أ/إ/آ -> ا, ى -> ي, ة -> ه, strip diacritics,
   tatweel and punctuation.
2. Keyword match is phrase-aware and looks through the glued Egyptian prefixes
   و/ف/ب/ال, so "ومش بيتنفس" still matches the phrase "مش بيتنفس".
3. Specialty = the specialty with most keyword hits. Ties are broken first by
   **how critical the matched words are**, then by the order
   **Cardio > ICU > Trauma > General**.
4. Priority:
   * bleeding, unconscious, or a critical phrase -> CRITICAL
   * otherwise a HIGH phrase -> HIGH
   * otherwise MEDIUM

### Age escalation - explicit two-step table

| From | To | Condition |
| --- | --- | --- |
| MEDIUM | HIGH | age >= 65 **or** age <= 12 |
| HIGH | CRITICAL | age >= 65 (elderly only) |

Nothing else changes with age: a MEDIUM case never becomes CRITICAL because of
age, and CRITICAL is never invented from age alone. `age_effect` records which
row fired, and the UI shows it next to the priority.

## 4. Hospital selection - utility function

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

A pediatric hospital **refuses** an adult case (`refuse` with
`reason = pediatric_facility_adult_case`), so a 72-year-old is never sent to the
children's hospital. A full hospital refuses with `reason = capacity_full`.

## 5. Routing - ACO

Parameters (as approved): alpha 1.0, beta 2.5, rho 0.4, Q 100, 25 ants,
30 iterations, on the graph the ambulance actually drives.

**Documented deviation:** plain ACO has no lower bound on pheromone, so early
iterations can lock the colony onto one road. v2 keeps every trail inside
`[0.05, 5.0]` (Max-Min Ant System bounds) and caps an ant's walk at
`2 x nodes` steps; a tour only counts if it ends at the goal. If no ant finds a
tour, the router falls back to Dijkstra and flags `fallback = true` so the
metrics show it happened instead of hiding it.

## 6. Obstacles

`SeededRandomObstacleGenerator` draws 1-2 events between steps 3 and 8:
road closure (55%), traffic spike (12%), hospital runs out of beds (12%).
Two guards keep the demo honest and solvable: a road is only closed when the
ambulance still has a detour from where it is, and a hospital only loses its
beds when another hospital still has one. If a closure has no detour on the
active route, the event degrades to a traffic spike and the alert strip says so.

## 7. Protocols

FIPA ACL messages carry the seven fields plus `timestamp` and `step`, and every
message is logged. The chain is:

```
Operator -> TriageAgent (patient form)
TriageAgent --request--> Ambulance_1          (structured case + rationale)
Ambulance_1 --inform--> TriageAgent           (accepted)
Ambulance_1 --query--> ALL_HOSPITALS          (cfp)
Hospital_x  --propose/refuse--> Ambulance_1
Ambulance_1 --agree--> Hospital_chosen        (reserve_bed)
TrafficAgent --inform--> Ambulance_1          (road_closed / traffic_change)
Hospital_x  --inform--> Ambulance_1           (capacity_full)
Operator    --inform--> Ambulance_1           (priority_override: previous, updated, reason)
```

The manual priority override is therefore an event in the FIPA log, with the old
value, the new value and the operator's reason - auditable after the fact.

## 8. API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/map` | the map snapshot: nodes, geometry, hospitals, landmarks |
| GET | `/api/scenarios` | the three demo scenarios |
| POST | `/api/sim/triage` | run TriageAgent alone (the patient form calls this) |
| POST | `/api/sim/init` | start a run: patient, seed, obstacles, override |
| POST | `/api/sim/step` | advance one tick |
| GET | `/api/sim/state` | full snapshot |
| POST | `/api/sim/event/road` | close/open a road or set congestion by hand |
| POST | `/api/sim/event/hospital` | set a hospital's bed count by hand |

## 9. Measured results (5 seeds x 3 scenarios x 2 modes)

From `benchmark_results.json` (seeds 11, 22, 33, 42, 99):

| Scenario | ACO valid arrivals | Dijkstra valid arrivals | Mean time saved | Range |
| --- | --- | --- | --- | --- |
| Road closure | 5/5 | 0/5 | not comparable (Dijkstra never arrives) | ACO mean 9.84 min |
| Road closure + random obstacles | 5/5 | 0/5 | not comparable | ACO mean 12.48 min |
| Hospital full | 5/5 | 0/5 | 23.9% | 16.9% .. 36.3% |
| Hospital full + random obstacles | 4/5 | 0/5 | 6.8% | -45.8% .. 35.1% |
| Rush hour | 5/5 | 5/5 | 12.5% | 0.0% .. 15.6% |
| Rush hour + random obstacles | 5/5 | 5/5 | 12.5% | 0.0% .. 15.6% |

Read this honestly:

* The large v1 figure (34%) does **not** survive on a real road graph. Here ACO
  saves 12.5% on average in the rush-hour scenario, and in one seed it saves
  nothing at all.
* `hospital_full` is a **correctness** win, not a speed win: Dijkstra reaches a
  hospital, but the hospital it reaches has no bed. That is why its "valid
  arrivals" are 0/5.
* In one random-obstacle run ACO was **45.8% slower** than the frozen baseline
  (two closures forced a long detour), and in one run both vehicles were cut off
  (ACO 4/5 valid). Both are reported, not hidden.
* ACO costs 15-75 ms per route on this 50-node graph; Dijkstra costs 0.1-0.4 ms.
  The price of adaptivity is roughly two orders of magnitude in planning time,
  which is irrelevant at ambulance scale but must be said out loud.

## 10. The five fixes requested for v2

1. **FIPA example rationale matches the rules.** The example in this document
   uses a HIGH case that age escalated (age 70, MEDIUM -> HIGH), not a bleeding
   case, because bleeding alone is already CRITICAL and age would do nothing.
2. **Specialty tie-break by criticality.** ICU sits above Trauma, and critical
   words are compared before the fixed order, so "مش بيتنفس" lands on ICU.
   Cardio is first among equals because chest pain is treated as cardiac.
3. **Two-step age table.** Written as the table in section 3 and implemented as
   two explicit `if` branches; there is no other age rule in the code.
4. **No promise of the v1 numbers.** Section 9 reports what was measured on the
   Mansoura graph, including the runs where ACO loses.
5. **Manual override is auditable.** The operator's priority change is a FIPA
   `inform` from `Operator` to the ambulance, recorded in the log with previous
   value, new value and reason, and re-scores the utility table.

## 11. Known limits

* Bed counts and wait times are curated, not live.
* The road graph is a 50-node simplification of the district; closures that
  would strand the ambulance are downgraded to congestion, so the demo cannot
  show a genuinely unreachable patient.
* The baseline is frozen by design (that is the comparison), so "Dijkstra
  arrived" is not a claim about a real Dijkstra ambulance that would replan.
