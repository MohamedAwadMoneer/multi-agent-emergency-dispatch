"""Measure ACO against the static Dijkstra baseline on the real Mansoura map.

    python3 scripts/run_benchmarks.py

Five fixed seeds x three scenarios x two obstacle modes.  The seeds make the run
reproducible: the same seed replays the same traffic, the same closures and the
same colony randomness, so a number in the report can be checked.

Nothing here is written by hand.  Every figure in README.md and in the defence
comes from this file's output (``benchmark_results.json``).
"""

from __future__ import annotations

import json
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from core.simulation import SCENARIOS, SimulationEngine  # noqa: E402

SEEDS = (11, 22, 33, 42, 99)
OUT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "benchmark_results.json")


def run_one(scenario_id: str, seed: int, random_obstacles: bool) -> dict:
    engine = SimulationEngine(scenario_id=scenario_id, seed=seed,
                              enable_random_obstacles=random_obstacles)
    result = engine.run_to_end()
    metrics = engine.metrics()
    return {
        "scenario": scenario_id,
        "seed": seed,
        "random_obstacles": random_obstacles,
        "status": result["status"],
        "triage": {
            "specialty": engine.triage_result.specialty.value,
            "priority": engine.triage_result.priority.value,
        },
        "obstacles_fired": [event["kind"] for event in engine.fired_obstacles],
        "aco_min": metrics["aco_total_min"],
        "dijkstra_min": metrics["dijkstra_total_min"],
        "time_saved_pct": metrics["time_saved_pct"],
        "aco_valid": metrics["aco_valid"],
        "dijkstra_valid": metrics["dijkstra_valid"],
        "aco_reroutes": metrics["aco_reroutes"],
        "aco_compute_ms": metrics["aco_compute_ms"],
        "dijkstra_compute_ms": metrics["dijkstra_compute_ms"],
        "aco_hospital": metrics["aco_hospital"],
        "dijkstra_hospital": metrics["dijkstra_hospital"],
    }


def summarise(rows: list) -> dict:
    out = {}
    for scenario_id in SCENARIOS:
        for mode in (False, True):
            group = [r for r in rows
                     if r["scenario"] == scenario_id and r["random_obstacles"] == mode]
            if not group:
                continue
            saved = [r["time_saved_pct"] for r in group if r["time_saved_pct"] is not None]
            out[f"{scenario_id}{' + random obstacles' if mode else ''}"] = {
                "runs": len(group),
                "aco_arrived_valid": sum(1 for r in group if r["aco_valid"]),
                "dijkstra_arrived_valid": sum(1 for r in group if r["dijkstra_valid"]),
                "aco_mean_min": round(statistics.mean(
                    [r["aco_min"] for r in group if r["aco_min"] is not None]), 2)
                if any(r["aco_min"] is not None for r in group) else None,
                "dijkstra_mean_min": round(statistics.mean(
                    [r["dijkstra_min"] for r in group if r["dijkstra_min"] is not None]), 2)
                if any(r["dijkstra_min"] is not None for r in group) else None,
                "mean_time_saved_pct": round(statistics.mean(saved), 1) if saved else None,
                "worst_time_saved_pct": min(saved) if saved else None,
                "best_time_saved_pct": max(saved) if saved else None,
                "aco_mean_compute_ms": round(statistics.mean(
                    [r["aco_compute_ms"] for r in group]), 2),
                "dijkstra_mean_compute_ms": round(statistics.mean(
                    [r["dijkstra_compute_ms"] for r in group]), 3),
            }
    return out


def main() -> None:
    rows = []
    for scenario_id in SCENARIOS:
        for seed in SEEDS:
            for random_obstacles in (False, True):
                rows.append(run_one(scenario_id, seed, random_obstacles))
                last = rows[-1]
                print(f"{scenario_id:14s} seed {seed:3d} "
                      f"{'random' if random_obstacles else 'scripted':8s} "
                      f"aco {str(last['aco_min']):>6s} dij {str(last['dijkstra_min']):>6s} "
                      f"saved {str(last['time_saved_pct']):>6s} "
                      f"valid {last['aco_valid']}/{last['dijkstra_valid']}")
    payload = {"seeds": list(SEEDS), "rows": rows, "summary": summarise(rows)}
    with open(OUT_PATH, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    print(f"\nwrote {OUT_PATH}")
    for name, stats in payload["summary"].items():
        print(f"{name:38s} saved {stats['mean_time_saved_pct']}% "
              f"({stats['worst_time_saved_pct']}..{stats['best_time_saved_pct']}) "
              f"valid {stats['aco_arrived_valid']}/{stats['dijkstra_arrived_valid']} of {stats['runs']}")


if __name__ == "__main__":
    main()
