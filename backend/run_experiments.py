"""Run the three demo scenarios over several seeds and write the comparison.

    cd backend && python run_experiments.py

Writes ../results/comparison.csv and ../results/comparison.md.  Each run is
deterministic for a given seed, and both the ACO agent and the static Dijkstra
baseline face exactly the same road events inside that run.
"""

from __future__ import annotations

import csv
import os
import statistics
from typing import Dict, List

from core.simulation import MAX_STEPS, SCENARIOS, SimulationEngine

SEEDS = (42, 43, 44, 45, 46)
RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
COLUMNS = [
    "scenario", "seed", "aco_total_min", "dijkstra_total_min", "time_saved_pct",
    "aco_reroutes", "aco_hospital", "dijkstra_hospital", "dijkstra_arrived",
    "dijkstra_stuck", "dijkstra_valid", "aco_valid", "aco_steps", "status",
]


def run_one(scenario_id: str, seed: int) -> Dict:
    engine = SimulationEngine(scenario_id=scenario_id, seed=seed)
    for _ in range(MAX_STEPS):
        if engine.status != "running":
            break
        engine.step()
    metrics = engine.metrics()
    return {
        "scenario": scenario_id,
        "seed": seed,
        "aco_total_min": metrics["aco_total_min"],
        "dijkstra_total_min": metrics["dijkstra_total_min"],
        "time_saved_pct": metrics["time_saved_pct"],
        "aco_reroutes": metrics["aco_reroutes"],
        "aco_hospital": metrics["aco_hospital"],
        "dijkstra_hospital": metrics["dijkstra_hospital"],
        "dijkstra_arrived": metrics["dijkstra_arrived"],
        "dijkstra_stuck": metrics["dijkstra_stuck"],
        "dijkstra_valid": metrics["dijkstra_valid"],
        "aco_valid": metrics["aco_valid"],
        "aco_steps": metrics["aco_steps"],
        "status": engine.status,
    }


def main() -> None:
    os.makedirs(RESULTS_DIR, exist_ok=True)
    rows: List[Dict] = []
    for scenario_id in SCENARIOS:
        for seed in SEEDS:
            rows.append(run_one(scenario_id, seed))

    csv_path = os.path.join(RESULTS_DIR, "comparison.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    # Per-scenario means.
    summary = []
    for scenario_id in SCENARIOS:
        subset = [r for r in rows if r["scenario"] == scenario_id]
        aco = [r["aco_total_min"] for r in subset if r["aco_total_min"] is not None]
        dij = [r["dijkstra_total_min"] for r in subset if r["dijkstra_total_min"] is not None]
        saved = [r["time_saved_pct"] for r in subset if r["time_saved_pct"] is not None]
        summary.append({
            "scenario": scenario_id,
            "runs": len(subset),
            "aco_min": round(statistics.mean(aco), 2) if aco else None,
            "dijkstra_min": round(statistics.mean(dij), 2) if dij else None,
            "saved_pct": round(statistics.mean(saved), 1) if saved else None,
            "aco_arrived": sum(1 for r in subset if r["status"] == "arrived"),
            "dijkstra_arrived": sum(1 for r in subset if r["dijkstra_arrived"]),
            "dijkstra_valid": sum(1 for r in subset if r["dijkstra_valid"]),
            "aco_reroutes": round(statistics.mean([r["aco_reroutes"] for r in subset]), 1),
        })

    md_path = os.path.join(RESULTS_DIR, "comparison.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("# Dynamic ACO agent vs Static Dijkstra baseline\n\n")
        fh.write(f"Seeds: {', '.join(str(s) for s in SEEDS)}. "
                 "Times are minutes from dispatch to hospital arrival.\n\n")
        fh.write("| Scenario | Runs | ACO (min) | Dijkstra (min) | Time saved | "
                 "ACO arrived | Dijkstra arrived | Dijkstra valid | ACO re-routes |\n")
        fh.write("| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n")
        for row in summary:
            fh.write(
                f"| {row['scenario']} | {row['runs']} | {row['aco_min']} | {row['dijkstra_min']} | "
                f"{row['saved_pct'] if row['saved_pct'] is not None else 'n/a'} | "
                f"{row['aco_arrived']}/{row['runs']} | {row['dijkstra_arrived']}/{row['runs']} | "
                f"{row['dijkstra_valid']}/{row['runs']} | {row['aco_reroutes']} |\n"
            )
        fh.write("\n`Dijkstra valid` counts arrivals at a hospital that still had a bed.\n")

    print(f"wrote {csv_path}")
    print(f"wrote {md_path}\n")
    print(open(md_path, encoding="utf-8").read())
    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
