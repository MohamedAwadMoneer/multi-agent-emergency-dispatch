"""Static and Dynamic Dijkstra baselines & DynamicDijkstraRouter.

Provides three clean components for fair scientific evaluation:

1. ``StaticDijkstraBaseline`` — original naive baseline: computes a fixed
   free-flow shortest path once at ``t=0`` and never replans.  If a road on
   the fixed route closes, it gets stuck.
2. ``DynamicDijkstraBaseline`` (aliased as ``DynamicDijkstra``) — fair dynamic
   routing baseline without Contract Net: selects the nearest hospital and
   recomputes the shortest path on current road weights/closures at each step.
3. ``DynamicDijkstraRouter`` — drop-in replacement for ``ACORouter`` so the
   full BDI + Contract Net ``AmbulanceAgent`` can be evaluated with Dynamic
   Dijkstra routing (ablation configuration C: Contract Net + Dynamic Dijkstra).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import networkx as nx

from .aco import ACOResult
from .environment import CityEnvironment


@dataclass
class BaselineRun:
    """Live state of a shadow or standalone Dijkstra ambulance run."""

    hospital_id: Optional[str] = None
    hospital_node: Optional[str] = None
    emergency_node: Optional[str] = None
    phase: str = "to_emergency"
    current_node: Optional[str] = None
    route: List[str] = field(default_factory=list)
    position: int = 0
    elapsed_min: float = 0.0
    steps: int = 0
    arrived: bool = False
    stuck: bool = False
    blocked_by: Optional[Tuple[str, str]] = None
    reroutes: int = 0
    compute_calls: int = 0
    total_compute_ms: float = 0.0

    @property
    def avg_compute_ms(self) -> float:
        if self.compute_calls <= 0:
            return 0.0
        return self.total_compute_ms / self.compute_calls


class StaticDijkstraBaseline:
    """Plans once on free-flow weights, then never re-plans."""

    def __init__(self, environment: CityEnvironment) -> None:
        self.env = environment
        self.last_compute_ms = 0.0
        self.total_compute_ms = 0.0
        self.compute_calls = 0

    @property
    def avg_compute_ms(self) -> float:
        if self.compute_calls <= 0:
            return 0.0
        return self.total_compute_ms / self.compute_calls

    def free_flow_route(self, start: str, goal: str) -> Tuple[List[str], float]:
        """Shortest path using base times only (traffic 1.0, nothing closed)."""
        t0 = time.perf_counter()

        def weight(u: str, v: str, _data: Dict) -> float:
            return self.env.graph[u][v]["base_time"]

        try:
            path = nx.shortest_path(self.env.graph, start, goal, weight=weight)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            elapsed = (time.perf_counter() - t0) * 1000.0
            self.last_compute_ms = elapsed
            self.total_compute_ms += elapsed
            self.compute_calls += 1
            return [], math.inf
        cost = sum(self.env.graph[u][v]["base_time"] for u, v in zip(path, path[1:]))
        elapsed = (time.perf_counter() - t0) * 1000.0
        self.last_compute_ms = elapsed
        self.total_compute_ms += elapsed
        self.compute_calls += 1
        return path, cost

    def nearest_hospital(self, from_node: str) -> Tuple[str, List[str], float]:
        """The static policy: whichever hospital is cheapest on free-flow times."""
        best_id, best_path, best_cost = "", [], math.inf
        for hospital in self.env.hospitals.values():
            path, cost = self.free_flow_route(from_node, hospital.node)
            if path and cost < best_cost:
                best_id, best_path, best_cost = hospital.id, path, cost
        return best_id, best_path, best_cost

    def plan(self, start: str, emergency_node: str, hospital_id: Optional[str] = None) -> BaselineRun:
        """One fixed route: station -> emergency -> hospital, computed at t=0."""
        calls_before = self.compute_calls
        ms_before = self.total_compute_ms
        t0 = time.perf_counter()
        if hospital_id is None:
            hospital_id, _, _ = self.nearest_hospital(emergency_node)
        hospital = self.env.hospitals.get(hospital_id)
        if hospital is None:
            return BaselineRun()

        leg1, _ = self.free_flow_route(start, emergency_node)
        leg2, _ = self.free_flow_route(emergency_node, hospital.node)
        route = leg1 + leg2[1:] if leg1 and leg2 else []
        self.last_compute_ms = (time.perf_counter() - t0) * 1000.0
        return BaselineRun(
            hospital_id=hospital_id,
            hospital_node=hospital.node,
            emergency_node=emergency_node,
            phase="to_emergency" if start != emergency_node else "to_hospital",
            current_node=start,
            route=route,
            compute_calls=self.compute_calls - calls_before,
            total_compute_ms=self.total_compute_ms - ms_before,
        )

    def step(self, run: BaselineRun) -> None:
        """Advance one node along the fixed route and charge the real cost."""
        if run.arrived or run.stuck or not run.route:
            return
        if run.position >= len(run.route) - 1:
            run.arrived = True
            return

        u = run.route[run.position]
        v = run.route[run.position + 1]
        if not self.env.graph.has_edge(u, v) or self.env.is_closed(u, v):
            run.stuck = True
            run.blocked_by = (u, v)
            return

        run.elapsed_min += self.env.edge_cost(u, v)
        run.position += 1
        run.current_node = v
        run.steps += 1
        if run.phase == "to_emergency" and v == run.emergency_node:
            run.phase = "to_hospital"
        if run.position >= len(run.route) - 1:
            run.arrived = True


class DynamicDijkstraBaseline:
    """Recomputes shortest path on live road weights & closures at every step.

    Uses nearest-hospital selection (no Contract Net), isolating dynamic
    routing from multi-agent hospital bidding/re-assignment.
    """

    def __init__(self, environment: CityEnvironment) -> None:
        self.env = environment
        self.last_compute_ms = 0.0
        self.total_compute_ms = 0.0
        self.compute_calls = 0

    @property
    def avg_compute_ms(self) -> float:
        if self.compute_calls <= 0:
            return 0.0
        return self.total_compute_ms / self.compute_calls

    def shortest_path(self, start: str, goal: str) -> Tuple[List[str], float]:
        """Compute current shortest path on live traffic & road closures."""
        t0 = time.perf_counter()
        path, cost = self.env.dijkstra(start, goal)
        elapsed = (time.perf_counter() - t0) * 1000.0
        self.last_compute_ms = elapsed
        self.total_compute_ms += elapsed
        self.compute_calls += 1
        return path, cost

    def nearest_hospital(self, from_node: str) -> Tuple[str, List[str], float]:
        """Nearest hospital on current road weights (ignores hospital beds)."""
        best_id, best_path, best_cost = "", [], math.inf
        for hospital in self.env.hospitals.values():
            path, cost = self.shortest_path(from_node, hospital.node)
            if path and cost < best_cost:
                best_id, best_path, best_cost = hospital.id, path, cost
        return best_id, best_path, best_cost

    def plan(self, start: str, emergency_node: str, hospital_id: Optional[str] = None) -> BaselineRun:
        """Initialise a dynamic run: station -> emergency -> nearest hospital."""
        calls_before = self.compute_calls
        ms_before = self.total_compute_ms
        if hospital_id is None:
            hospital_id, _, _ = self.nearest_hospital(emergency_node)
        hospital = self.env.hospitals.get(hospital_id)
        if hospital is None:
            return BaselineRun(stuck=True)

        phase = "to_emergency" if start != emergency_node else "to_hospital"
        target = emergency_node if phase == "to_emergency" else hospital.node
        route, cost = self.shortest_path(start, target)
        stuck = not route or not math.isfinite(cost)
        return BaselineRun(
            hospital_id=hospital_id,
            hospital_node=hospital.node,
            emergency_node=emergency_node,
            phase=phase,
            current_node=start,
            route=route,
            position=0,
            stuck=stuck,
            compute_calls=self.compute_calls - calls_before,
            total_compute_ms=self.total_compute_ms - ms_before,
        )

    def _target(self, run: BaselineRun) -> Optional[str]:
        if run.phase == "to_emergency":
            return run.emergency_node
        return run.hospital_node

    def replan(self, run: BaselineRun) -> bool:
        """Recompute shortest path from ``run.current_node`` on live road state.

        Returns True if the planned remaining path changed.
        """
        if run.arrived or run.stuck or not run.current_node:
            return False
        target = self._target(run)
        if not target:
            run.stuck = True
            return False
        if run.current_node == target:
            if run.phase == "to_emergency":
                run.phase = "to_hospital"
                target = run.hospital_node
                if not target or run.current_node == target:
                    run.arrived = True
                    return False
            else:
                run.arrived = True
                return False

        old_remaining = run.route[run.position:] if run.route else []
        calls_before = self.compute_calls
        ms_before = self.total_compute_ms
        new_route, cost = self.shortest_path(run.current_node, target)
        run.compute_calls += self.compute_calls - calls_before
        run.total_compute_ms += self.total_compute_ms - ms_before

        if not new_route or not math.isfinite(cost):
            run.stuck = True
            if len(old_remaining) >= 2:
                run.blocked_by = (old_remaining[0], old_remaining[1])
            return False

        changed = bool(old_remaining) and new_route != old_remaining
        if changed:
            run.reroutes += 1
        run.route = new_route
        run.position = 0
        return changed

    def step(self, run: BaselineRun) -> None:
        """Replan on live road state, then advance one node."""
        if run.arrived or run.stuck:
            return

        self.replan(run)
        if run.arrived or run.stuck or len(run.route) < 2:
            if not run.stuck and run.current_node == run.hospital_node and run.phase == "to_hospital":
                run.arrived = True
            return

        u = run.route[0]
        v = run.route[1]
        if not self.env.graph.has_edge(u, v) or self.env.is_closed(u, v):
            run.stuck = True
            run.blocked_by = (u, v)
            return

        run.elapsed_min += self.env.edge_cost(u, v)
        run.current_node = v
        run.position = 1
        run.steps += 1

        if run.phase == "to_emergency" and v == run.emergency_node:
            run.phase = "to_hospital"
            if v == run.hospital_node:
                run.arrived = True
            else:
                # Immediately plan the hospital leg so active_route is ready.
                calls_before = self.compute_calls
                ms_before = self.total_compute_ms
                leg2, cost = self.shortest_path(v, run.hospital_node or v)
                run.compute_calls += self.compute_calls - calls_before
                run.total_compute_ms += self.total_compute_ms - ms_before
                if leg2 and math.isfinite(cost):
                    run.route = leg2
                    run.position = 0
                else:
                    run.stuck = True
        elif run.phase == "to_hospital" and v == run.hospital_node:
            run.arrived = True


# Public alias matching the requested name.
DynamicDijkstra = DynamicDijkstraBaseline


class DynamicDijkstraRouter:
    """Drop-in ``ACORouter``-compatible router powered by live Dijkstra.

    Used by ablation configuration (C): ``Contract Net + Dynamic Dijkstra`` so
    the exact same BDI ``AmbulanceAgent`` and Contract Net hospital bidding
    protocol run with deterministic shortest-path routing instead of ACO.
    """

    def __init__(self, environment: CityEnvironment) -> None:
        self.env = environment
        self.last_compute_ms = 0.0
        self.total_compute_ms = 0.0
        self.compute_calls = 0

    @property
    def avg_compute_ms(self) -> float:
        if self.compute_calls <= 0:
            return 0.0
        return self.total_compute_ms / self.compute_calls

    def decay_edges(self, edges: Sequence[Tuple[str, str]], factor: float = 0.15) -> None:
        """No-op: Dijkstra always reads live edge weights directly."""
        return None

    def find_route(self, start: str, goal: str) -> ACOResult:
        t0 = time.perf_counter()
        path, cost = self.env.dijkstra(start, goal)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.last_compute_ms = elapsed_ms
        self.total_compute_ms += elapsed_ms
        self.compute_calls += 1
        reached = bool(path) and math.isfinite(cost)
        return ACOResult(
            path=path if reached else [],
            cost=cost if reached else math.inf,
            pheromone_map={},
            iterations=1,
            ants=0,
            elapsed_ms=elapsed_ms,
            reached=reached,
            fallback=False,
        )
