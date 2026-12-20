"""Run the 4-way ablation study over 30 deterministic seeds and export JSON/CSV/Markdown.

    python scripts/run_benchmarks.py
    # or:
    cd backend && python run_experiments.py

Compares four configurations fairly on identical scenarios, seeds (0..29), and
router-independent obstacle schedules:
  (A) Static Dijkstra + Nearest Hospital       (naive baseline)
  (B) Dynamic Dijkstra + Nearest Hospital      (dynamic routing, no Contract Net)
  (C) Contract Net + Dynamic Dijkstra          (isolates Contract Net gain)
  (D) Contract Net + ACO                       (full Ambulance-MAS v2 system)

Writes ``benchmark_results.json``, ``results/comparison.csv``, and ``results/comparison.md``.
"""

from __future__ import annotations

import csv
import json
import math
import os
import statistics
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from core.simulation import ABLATION_CONFIGS, SCENARIOS, run_ablation_config

SEEDS: Tuple[int, ...] = tuple(range(30))  # 30 deterministic seeds: 0..29
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(ROOT_DIR, "results")
DEFAULT_JSON_PATH = os.path.join(ROOT_DIR, "benchmark_results.json")

# Two-tailed Student's t-critical values for 95% confidence (alpha = 0.05).
# Explicitly uses 2.045 for df = 29 (n = 30 seeds).
_T_CRITICAL_95: Dict[int, float] = {
    1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
    6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
    11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131,
    16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
    21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060,
    26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045,
}

COLUMNS = [
    "scenario",
    "random_obstacles",
    "config",
    "seed",
    "status",
    "arrived",
    "stuck",
    "valid",
    "total_min",
    "reroutes",
    "steps",
    "hospital_id",
    "hospital_beds",
    "avg_compute_ms",
    "compute_calls",
]


def t_critical_95(n: int) -> float:
    """Two-tailed 95% t-critical value for sample size ``n`` (df = n - 1)."""
    df = n - 1
    if df <= 0:
        return 0.0
    if df in _T_CRITICAL_95:
        return _T_CRITICAL_95[df]
    return 1.960


def summarize_metric(values: Sequence[float], decimals: int = 2) -> Dict[str, Any]:
    """Compute mean, std, min, max, and 95% CI using standard library math."""
    n = len(values)
    if n == 0:
        return {
            "n": 0,
            "mean": None,
            "std": None,
            "min": None,
            "max": None,
            "ci95_half": None,
            "ci95_low": None,
            "ci95_high": None,
            "deterministic": False,
        }
    mean_val = statistics.mean(values)
    std_val = statistics.stdev(values) if n >= 2 else 0.0
    is_det = std_val == 0.0
    half = 0.0 if (n < 2 or is_det) else t_critical_95(n) * std_val / math.sqrt(n)
    return {
        "n": n,
        "mean": round(mean_val, decimals),
        "std": round(std_val, decimals),
        "min": round(min(values), decimals),
        "max": round(max(values), decimals),
        "ci95_half": round(half, decimals),
        "ci95_low": round(mean_val - half, decimals),
        "ci95_high": round(mean_val + half, decimals),
        "deterministic": is_det,
    }


def run_ablation_suite(
    scenarios: Iterable[str] = tuple(SCENARIOS.keys()),
    seeds: Sequence[int] = SEEDS,
    obstacle_modes: Sequence[bool] = (False, True),
    configs: Sequence[Tuple[str, str]] = ABLATION_CONFIGS,
) -> List[Dict[str, Any]]:
    """Execute all requested (scenario, mode, config, seed) combinations."""
    rows: List[Dict[str, Any]] = []
    for scenario_id in scenarios:
        for random_obstacles in obstacle_modes:
            for config_id, _label in configs:
                for seed in seeds:
                    rows.append(
                        run_ablation_config(
                            config_id=config_id,
                            scenario_id=scenario_id,
                            seed=seed,
                            enable_random_obstacles=random_obstacles,
                        )
                    )
    return rows


def compute_paired_aco_vs_dijkstra(
    rows: List[Dict[str, Any]],
    scenarios: Iterable[str] = tuple(SCENARIOS.keys()),
    obstacle_modes: Sequence[bool] = (False, True),
) -> Dict[str, Dict[str, Any]]:
    """Compute per-seed paired difference ``(Contract Net + ACO) - (Contract Net + Dyn. Dijkstra)``."""
    paired: Dict[str, Dict[str, Any]] = {}
    for scenario_id in scenarios:
        for mode in obstacle_modes:
            group_key = f"{scenario_id}{' + random obstacles' if mode else ''}"
            group_rows = [
                r for r in rows
                if r["scenario"] == scenario_id and r["random_obstacles"] == mode
            ]
            if not group_rows:
                continue
            aco_by_seed = {
                r["seed"]: r for r in group_rows if r["config"] == "contract_net_aco"
            }
            dij_by_seed = {
                r["seed"]: r for r in group_rows if r["config"] == "contract_net_dynamic_dijkstra"
            }
            common_seeds = sorted(set(aco_by_seed) & set(dij_by_seed))
            diffs: List[float] = []
            aco_failures = 0
            dij_failures = 0
            for s in common_seeds:
                ra = aco_by_seed[s]
                rd = dij_by_seed[s]
                if not ra["valid"]:
                    aco_failures += 1
                if not rd["valid"]:
                    dij_failures += 1
                if ra["valid"] and rd["valid"] and ra["total_min"] is not None and rd["total_min"] is not None:
                    diffs.append(ra["total_min"] - rd["total_min"])
            paired[group_key] = {
                "paired_seeds": len(diffs),
                "total_seeds": len(common_seeds),
                "aco_failures": aco_failures,
                "dynamic_dijkstra_failures": dij_failures,
                "diff_min": summarize_metric(diffs, decimals=2),
            }
    return paired


def summarize_ablation(
    rows: List[Dict[str, Any]],
    scenarios: Iterable[str] = tuple(SCENARIOS.keys()),
    obstacle_modes: Sequence[bool] = (False, True),
    configs: Sequence[Tuple[str, str]] = ABLATION_CONFIGS,
) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Group ablation rows by scenario+mode and configuration with full stats."""
    summary: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for scenario_id in scenarios:
        for mode in obstacle_modes:
            group_key = f"{scenario_id}{' + random obstacles' if mode else ''}"
            group_rows = [
                r for r in rows
                if r["scenario"] == scenario_id and r["random_obstacles"] == mode
            ]
            if not group_rows:
                continue
            summary[group_key] = {}
            for config_id, label in configs:
                sub = [r for r in group_rows if r["config"] == config_id]
                if not sub:
                    continue
                arrived_times = [r["total_min"] for r in sub if r["total_min"] is not None]
                valid_times = [
                    r["total_min"] for r in sub
                    if r["valid"] and r["total_min"] is not None
                ]
                compute_vals = [r["avg_compute_ms"] for r in sub]
                reroute_vals = [float(r["reroutes"]) for r in sub]

                time_stats = summarize_metric(arrived_times, decimals=2)
                valid_time_stats = summarize_metric(valid_times, decimals=2)
                compute_stats = summarize_metric(compute_vals, decimals=4)
                valid_count = sum(1 for r in sub if r["valid"])

                summary[group_key][config_id] = {
                    "label": label,
                    "runs": len(sub),
                    "arrived": sum(1 for r in sub if r["arrived"]),
                    "valid_arrivals": valid_count,
                    "failures": len(sub) - valid_count,
                    "stuck": sum(1 for r in sub if r["stuck"]),
                    "travel_time_min": time_stats,
                    "valid_travel_time_min": valid_time_stats,
                    "avg_compute_ms": compute_stats["mean"],
                    "compute_ms_stats": compute_stats,
                    "mean_reroutes": round(statistics.mean(reroute_vals), 2),
                }
    return summary


def format_markdown_report(
    summary: Dict[str, Dict[str, Dict[str, Any]]],
    seeds: Sequence[int],
    paired: Optional[Dict[str, Dict[str, Any]]] = None,
) -> str:
    """Render an honest, publication-grade Markdown ablation report."""
    lines: List[str] = []
    lines.append("# Ambulance-MAS v2: 4-Way Ablation Study & Statistical Evaluation")
    lines.append("")
    lines.append(
        f"- **Seeds:** {len(seeds)} deterministic seeds (`{seeds[0]}..{seeds[-1]}`), "
        f"Student's t-critical (95% CI, df={len(seeds) - 1}) = `{t_critical_95(len(seeds)):.3f}`."
    )
    lines.append("- **Obstacle schedule:** pre-generated per `(scenario, seed)` independently of router/ambulance position.")
    lines.append("- **Configurations:**")
    for idx, (cid, label) in enumerate(ABLATION_CONFIGS):
        letter = chr(ord("A") + idx)
        lines.append(f"  - **({letter}) {label}** (`{cid}`)")
    lines.append("- **Valid arrival:** ambulance reaches a hospital that still has `available_beds > 0`.")
    lines.append("- **Zero-variance cells:** marked `deterministic` rather than printing a degenerate `[x, x]` CI.")
    lines.append("- **Compute (ms/call):** mean wall-clock routing time per `find_route` / Dijkstra call.")
    lines.append("")

    for scenario_key, cfg_map in summary.items():
        lines.append(f"## {scenario_key}")
        lines.append("")
        lines.append(
            "| Config | Valid Arrivals | Failures | Mean ± SD (min) | 95% CI (min) | "
            "Min..Max (min) | Reroutes | Compute (ms/call) |"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for idx, (cid, _label) in enumerate(ABLATION_CONFIGS):
            stats = cfg_map.get(cid)
            if not stats:
                continue
            letter = chr(ord("A") + idx)
            t = stats["travel_time_min"]
            if t["mean"] is not None:
                if t.get("deterministic"):
                    mean_sd = f"{t['mean']:.2f} (det.)"
                    ci = "deterministic"
                else:
                    mean_sd = f"{t['mean']:.2f} ± {t['std']:.2f}"
                    ci = f"[{t['ci95_low']:.2f}, {t['ci95_high']:.2f}]"
                minmax = f"{t['min']:.2f}..{t['max']:.2f}"
            else:
                mean_sd = "n/a"
                ci = "n/a"
                minmax = "n/a"
            comp = f"{stats['avg_compute_ms']:.4f}" if stats["avg_compute_ms"] is not None else "n/a"
            lines.append(
                f"| ({letter}) {stats['label']} | "
                f"{stats['valid_arrivals']}/{stats['runs']} | "
                f"{stats['failures']} | "
                f"{mean_sd} | {ci} | {minmax} | "
                f"{stats['mean_reroutes']:.2f} | {comp} |"
            )
        if paired and scenario_key in paired:
            p = paired[scenario_key]
            d = p["diff_min"]
            if d["mean"] is not None:
                ci_str = "deterministic" if d.get("deterministic") else f"[{d['ci95_low']:+.2f}, {d['ci95_high']:+.2f}]"
                lines.append("")
                lines.append(
                    f"> **Paired `(ACO − Dynamic Dijkstra)` (Contract Net, n={p['paired_seeds']}/{p['total_seeds']}):** "
                    f"mean `{d['mean']:+.2f} min` (SD `{d['std']:.2f}`, 95% CI `{ci_str}`) · "
                    f"failures: ACO `{p['aco_failures']}`, Dynamic Dijkstra `{p['dynamic_dijkstra_failures']}`."
                )
        lines.append("")

    return "\n".join(lines)


def write_results_files(
    rows: List[Dict[str, Any]],
    summary: Dict[str, Dict[str, Dict[str, Any]]],
    seeds: Sequence[int] = SEEDS,
    results_dir: str = RESULTS_DIR,
    paired: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[str, str]:
    """Write ``comparison.csv`` and ``comparison.md`` into ``results_dir``."""
    os.makedirs(results_dir, exist_ok=True)
    csv_path = os.path.join(results_dir, "comparison.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k) for k in COLUMNS})

    md_path = os.path.join(results_dir, "comparison.md")
    md_text = format_markdown_report(summary, seeds, paired=paired)
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(md_text)

    return csv_path, md_path


def run_all_and_export(
    out_json_path: str = DEFAULT_JSON_PATH,
    results_dir: str = RESULTS_DIR,
    seeds: Sequence[int] = SEEDS,
) -> Dict[str, Any]:
    """Single canonical entry point for both ``run_experiments.py`` and ``scripts/run_benchmarks.py``."""
    print(
        f"Running 4-way ablation benchmark: {len(seeds)} seeds x "
        f"{len(SCENARIOS)} scenarios x 2 obstacle modes x {len(ABLATION_CONFIGS)} configs..."
    )
    rows = run_ablation_suite(
        scenarios=tuple(SCENARIOS.keys()),
        seeds=seeds,
        obstacle_modes=(False, True),
        configs=ABLATION_CONFIGS,
    )
    summary = summarize_ablation(
        rows,
        scenarios=tuple(SCENARIOS.keys()),
        obstacle_modes=(False, True),
        configs=ABLATION_CONFIGS,
    )
    paired = compute_paired_aco_vs_dijkstra(
        rows,
        scenarios=tuple(SCENARIOS.keys()),
        obstacle_modes=(False, True),
    )

    payload = {
        "methodology": {
            "seeds_count": len(seeds),
            "seeds": list(seeds),
            "confidence_level": 0.95,
            "t_critical": t_critical_95(len(seeds)),
            "router_independent_obstacles": True,
            "configs": [
                {"id": cid, "label": label} for cid, label in ABLATION_CONFIGS
            ],
        },
        "summary": summary,
        "paired_aco_vs_dynamic_dijkstra": paired,
        "rows": rows,
    }

    with open(out_json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)

    csv_path, md_path = write_results_files(
        rows, summary, seeds=seeds, results_dir=results_dir, paired=paired
    )
    print(f"wrote {out_json_path}")
    print(f"wrote {csv_path}")
    print(f"wrote {md_path}\n")
    print(format_markdown_report(summary, seeds, paired=paired))
    return payload


def main() -> None:
    run_all_and_export()


if __name__ == "__main__":
    main()
