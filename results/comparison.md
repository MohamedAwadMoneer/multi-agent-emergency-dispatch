# Ambulance-MAS v2: 4-Way Ablation Study & Statistical Evaluation

- **Seeds:** 30 deterministic seeds (`0..29`), Student's t-critical (95% CI, df=29) = `2.045`.
- **Obstacle schedule:** pre-generated per `(scenario, seed)` independently of router/ambulance position.
- **Configurations:**
  - **(A) Static Dijkstra + Nearest Hospital** (`static_dijkstra_nearest`)
  - **(B) Dynamic Dijkstra + Nearest Hospital** (`dynamic_dijkstra_nearest`)
  - **(C) Contract Net + Dynamic Dijkstra** (`contract_net_dynamic_dijkstra`)
  - **(D) Contract Net + ACO** (`contract_net_aco`)
- **Valid arrival:** ambulance reaches a hospital that still has `available_beds > 0`.
- **Zero-variance cells:** marked `deterministic` rather than printing a degenerate `[x, x]` CI.
- **Compute (ms/call):** mean wall-clock routing time per `find_route` / Dijkstra call.

## road_closure

| Config | Valid Arrivals | Failures | Mean ± SD (min) | 95% CI (min) | Min..Max (min) | Reroutes | Compute (ms/call) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| (A) Static Dijkstra + Nearest Hospital | 0/30 | 30 | n/a | n/a | n/a | 0.00 | 0.0564 |
| (B) Dynamic Dijkstra + Nearest Hospital | 30/30 | 0 | 8.81 (det.) | deterministic | 8.81..8.81 | 1.00 | 0.0630 |
| (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 8.88 (det.) | deterministic | 8.88..8.88 | 1.00 | 0.0773 |
| (D) Contract Net + ACO | 30/30 | 0 | 9.87 ± 0.92 | [9.53, 10.21] | 8.88..12.78 | 1.00 | 40.2787 |

> **Paired `(ACO − Dynamic Dijkstra)` (Contract Net, n=30/30):** mean `+0.99 min` (SD `0.92`, 95% CI `[+0.65, +1.33]`) · failures: ACO `0`, Dynamic Dijkstra `0`.

## road_closure + random obstacles

| Config | Valid Arrivals | Failures | Mean ± SD (min) | 95% CI (min) | Min..Max (min) | Reroutes | Compute (ms/call) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| (A) Static Dijkstra + Nearest Hospital | 0/30 | 30 | n/a | n/a | n/a | 0.00 | 0.0870 |
| (B) Dynamic Dijkstra + Nearest Hospital | 26/30 | 4 | 10.84 ± 3.23 | [9.63, 12.05] | 8.81..19.20 | 1.23 | 0.0578 |
| (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 10.52 ± 3.13 | [9.35, 11.69] | 8.88..17.63 | 1.30 | 0.0753 |
| (D) Contract Net + ACO | 30/30 | 0 | 12.08 ± 3.81 | [10.65, 13.50] | 8.88..20.26 | 1.43 | 38.2825 |

> **Paired `(ACO − Dynamic Dijkstra)` (Contract Net, n=30/30):** mean `+1.55 min` (SD `2.03`, 95% CI `[+0.80, +2.31]`) · failures: ACO `0`, Dynamic Dijkstra `0`.

## hospital_full

| Config | Valid Arrivals | Failures | Mean ± SD (min) | 95% CI (min) | Min..Max (min) | Reroutes | Compute (ms/call) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| (A) Static Dijkstra + Nearest Hospital | 0/30 | 30 | 11.21 (det.) | deterministic | 11.21..11.21 | 0.00 | 0.0894 |
| (B) Dynamic Dijkstra + Nearest Hospital | 0/30 | 30 | 11.21 (det.) | deterministic | 11.21..11.21 | 0.00 | 0.0750 |
| (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 15.26 (det.) | deterministic | 15.26..15.26 | 1.00 | 0.1034 |
| (D) Contract Net + ACO | 30/30 | 0 | 17.28 ± 1.07 | [16.88, 17.68] | 15.26..19.55 | 1.00 | 49.6224 |

> **Paired `(ACO − Dynamic Dijkstra)` (Contract Net, n=30/30):** mean `+2.02 min` (SD `1.07`, 95% CI `[+1.62, +2.42]`) · failures: ACO `0`, Dynamic Dijkstra `0`.

## hospital_full + random obstacles

| Config | Valid Arrivals | Failures | Mean ± SD (min) | 95% CI (min) | Min..Max (min) | Reroutes | Compute (ms/call) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| (A) Static Dijkstra + Nearest Hospital | 0/30 | 30 | 16.89 ± 4.15 | [14.10, 19.67] | 11.21..22.51 | 0.00 | 0.0847 |
| (B) Dynamic Dijkstra + Nearest Hospital | 0/30 | 30 | 13.13 ± 2.27 | [12.29, 13.98] | 11.21..18.78 | 0.57 | 0.0599 |
| (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 16.72 ± 2.01 | [15.97, 17.47] | 15.26..21.89 | 1.77 | 0.1038 |
| (D) Contract Net + ACO | 30/30 | 0 | 19.77 ± 3.35 | [18.52, 21.01] | 15.84..28.67 | 2.00 | 48.9337 |

> **Paired `(ACO − Dynamic Dijkstra)` (Contract Net, n=30/30):** mean `+3.04 min` (SD `2.32`, 95% CI `[+2.17, +3.91]`) · failures: ACO `0`, Dynamic Dijkstra `0`.

## rush_hour

| Config | Valid Arrivals | Failures | Mean ± SD (min) | 95% CI (min) | Min..Max (min) | Reroutes | Compute (ms/call) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| (A) Static Dijkstra + Nearest Hospital | 30/30 | 0 | 10.65 (det.) | deterministic | 10.65..10.65 | 0.00 | 0.0271 |
| (B) Dynamic Dijkstra + Nearest Hospital | 30/30 | 0 | 8.77 (det.) | deterministic | 8.77..8.77 | 1.00 | 0.0282 |
| (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 10.20 (det.) | deterministic | 10.20..10.20 | 3.00 | 0.0383 |
| (D) Contract Net + ACO | 30/30 | 0 | 10.32 ± 0.39 | [10.18, 10.47] | 10.06..11.16 | 3.03 | 25.3038 |

> **Paired `(ACO − Dynamic Dijkstra)` (Contract Net, n=30/30):** mean `+0.12 min` (SD `0.39`, 95% CI `[-0.02, +0.27]`) · failures: ACO `0`, Dynamic Dijkstra `0`.

## rush_hour + random obstacles

| Config | Valid Arrivals | Failures | Mean ± SD (min) | 95% CI (min) | Min..Max (min) | Reroutes | Compute (ms/call) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| (A) Static Dijkstra + Nearest Hospital | 30/30 | 0 | 10.65 (det.) | deterministic | 10.65..10.65 | 0.00 | 0.0244 |
| (B) Dynamic Dijkstra + Nearest Hospital | 29/30 | 1 | 8.77 (det.) | deterministic | 8.77..8.77 | 1.00 | 0.0250 |
| (C) Contract Net + Dynamic Dijkstra | 30/30 | 0 | 10.20 (det.) | deterministic | 10.20..10.20 | 3.67 | 0.0355 |
| (D) Contract Net + ACO | 30/30 | 0 | 10.32 ± 0.39 | [10.18, 10.47] | 10.06..11.16 | 3.70 | 23.7459 |

> **Paired `(ACO − Dynamic Dijkstra)` (Contract Net, n=30/30):** mean `+0.12 min` (SD `0.39`, 95% CI `[-0.02, +0.27]`) · failures: ACO `0`, Dynamic Dijkstra `0`.
