"""Render the demo animation straight from the simulation.

    cd backend && python render_demo.py

Writes ../demo/ambulance_mas_demo.gif (all three scenarios in sequence) and one
GIF per scenario.  Frames come from the same SimulationEngine the API uses, so
the animation shows exactly the numbers in results/comparison.csv.
"""

from __future__ import annotations

import copy
import os
from typing import Any, Dict, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter

from core.simulation import MAX_STEPS, SimulationEngine

DEMO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "demo")
SCENARIO_ORDER = ("road_closure", "hospital_full", "rush_hour")
HOLD_FRAMES = 3
FPS = 6

BG = "#0b1016"
PANEL = "#121a24"
TEXT = "#e6edf3"
MUTED = "#64748b"
EDGE_OPEN = "#2b3b4b"
EDGE_LIGHT = "#a3e635"
EDGE_MED = "#eab308"
EDGE_HEAVY = "#f97316"
EDGE_CLOSED = "#ef4444"
ROUTE = "#38bdf8"
GHOST = "#64748b"
DIJKSTRA = "#f472b6"
HOSP = "#22c55e"
EMERG = "#f43f5e"


def edge_colour(level: float, closed: bool) -> Tuple[str, float, str]:
    if closed:
        return EDGE_CLOSED, 2.6, (0, (3, 2))
    if level >= 3.0:
        return EDGE_HEAVY, 4.0, "solid"
    if level >= 2.0:
        return EDGE_MED, 3.2, "solid"
    if level > 1.05:
        return EDGE_LIGHT, 2.6, "solid"
    return EDGE_OPEN, 2.0, "solid"


def _lerp(a, b, t):
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]


def collect(scenario_id: str) -> List[Dict[str, Any]]:
    """Snapshots with the ambulance interpolated between nodes.

    GIF writers drop identical consecutive frames, so each step is expanded
    into sub-steps with the ambulance part-way along its edge.  That keeps the
    file small without the animation jumping a whole block at a time.
    """
    engine = SimulationEngine(scenario_id=scenario_id)
    frames: List[Dict[str, Any]] = []
    previous = None
    for _ in range(MAX_STEPS):
        snapshot = engine.snapshot()
        position = snapshot["ambulance"]["position"]
        if previous is not None and list(position) != list(previous):
            for k in range(1, HOLD_FRAMES + 1):
                frame = copy.deepcopy(snapshot)
                frame["ambulance"]["position"] = _lerp(previous, position, k / HOLD_FRAMES)
                frames.append(frame)
        else:
            frames.append(copy.deepcopy(snapshot))
        previous = position
        if engine.status != "running":
            break
        engine.step()
    final = copy.deepcopy(engine.snapshot())
    frames.extend([final] * 2)
    return frames


def draw(ax, snap: Dict[str, Any], title: str) -> None:
    ax.clear()
    ax.set_facecolor(PANEL)
    graph = snap["graph"]
    coords = {n["id"]: (n["x"], n["y"]) for n in graph["nodes"]}

    for edge in graph["edges"]:
        a, b = coords[edge["u"]], coords[edge["v"]]
        colour, width, dash = edge_colour(edge["traffic_level"], edge["is_closed"])
        ax.plot([a[0], b[0]], [a[1], b[1]], color=colour, lw=width,
                ls=dash, solid_capstyle="round", zorder=1, alpha=0.9)

    routes = snap["routes"]
    if len(routes.get("aco_old") or []) > 1:
        pts = [coords[n] for n in routes["aco_old"] if n in coords]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=GHOST, lw=2,
                ls=(0, (4, 4)), zorder=3, label="previous route")
    if len(routes.get("dijkstra") or []) > 1:
        pts = [coords[n] for n in routes["dijkstra"] if n in coords]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=DIJKSTRA, lw=1.8,
                ls=(0, (2, 3)), zorder=4, alpha=0.9, label="static Dijkstra")
    if len(routes.get("aco") or []) > 1:
        pts = [coords[n] for n in routes["aco"] if n in coords]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=ROUTE, lw=3.6,
                zorder=5, solid_capstyle="round", label="ACO route")

    for hospital in graph["hospitals"]:
        x, y = coords[hospital["node"]]
        ax.scatter([x], [y], marker="s", s=170, facecolor="#0f2a1d",
                   edgecolor=HOSP, linewidth=2.2, zorder=6)
        ax.text(x, y - 22, f"{hospital['id']} {hospital['available_beds']}/{hospital['max_beds']}",
                color=HOSP, fontsize=7.5, ha="center", zorder=7)

    for node in graph["nodes"]:
        x, y = coords[node["id"]]
        if not node["is_hospital"]:
            ax.scatter([x], [y], s=16, color="#33465a", zorder=4)
            ax.text(x, y + 16, node["id"], color=MUTED, fontsize=6, ha="center", zorder=7)

    ex, ey = coords[snap["emergency"]["node"]]
    ax.scatter([ex], [ey], marker="*", s=320, color=EMERG, zorder=8, edgecolor="white", linewidth=0.6)
    ax.scatter([snap["ambulance"]["position"][0]], [snap["ambulance"]["position"][1]],
               marker="o", s=150, color=ROUTE, edgecolor="white", linewidth=1.4, zorder=9)

    metrics = snap["metrics"]
    ax.set_xlim(10, 790)
    ax.set_ylim(510, 10)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"{title}   |   step {snap['step']}   |   {snap['status']}",
                 color=TEXT, fontsize=10.5, loc="left")
    aco_text = (f"{metrics['aco_total_min']} min" if metrics["aco_total_min"] is not None
                else "en route")
    if metrics["dijkstra_arrived"]:
        dij_text = f"{metrics['dijkstra_total_min']} min"
    elif metrics["dijkstra_stuck"]:
        dij_text = "stuck on a closed road"
    else:
        dij_text = "en route"
    info = (f"ACO {aco_text}   ·   Static Dijkstra {dij_text}"
            f"   ·   re-routes {metrics['aco_reroutes']}")
    ax.text(0.005, 0.02, info, transform=ax.transAxes, color=MUTED, fontsize=8)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=3, fontsize=7,
              facecolor=PANEL, edgecolor="#1f2b38", labelcolor=TEXT, framealpha=0.9)


def render(frames: List[Dict[str, Any]], titles: List[str], path: str) -> str:
    fig, ax = plt.subplots(figsize=(7.6, 5.2), facecolor=BG)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.92, bottom=0.10)

    def update(i):
        draw(ax, frames[i], titles[i])
        return []

    anim = FuncAnimation(fig, update, frames=len(frames), interval=1000 // FPS, blit=False)
    anim.save(path, writer=PillowWriter(fps=FPS), dpi=110)
    plt.close(fig)
    return path


def main() -> None:
    os.makedirs(DEMO_DIR, exist_ok=True)
    combined_frames: List[Dict[str, Any]] = []
    combined_titles: List[str] = []

    for scenario_id in SCENARIO_ORDER:
        frames = collect(scenario_id)
        titles = [f"Scenario: {scenario_id}"] * len(frames)
        path = os.path.join(DEMO_DIR, f"{scenario_id}.gif")
        render(frames, titles, path)
        print(f"wrote {path} ({len(frames)} frames)")
        combined_frames.extend(frames)
        combined_titles.extend(titles)

    combined = os.path.join(DEMO_DIR, "ambulance_mas_demo.gif")
    render(combined_frames, combined_titles, combined)
    size_mb = os.path.getsize(combined) / 1024 / 1024
    print(f"wrote {combined} ({len(combined_frames)} frames, {size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
