"""Static Dijkstra baseline.

The comparison model required by PROJECT_SPEC.md section 6: the route is
computed **once**, at step 0, from free-flow costs, and never revised.  The
baseline then drives that fixed route through the same dynamic events as the
ACO agent and pays whatever the road conditions actually charge.

If a road on the fixed route closes, the baseline cannot proceed: it is stuck
and never arrives.  That is exactly the weakness the project is demonstrating,
and it is measured, not assumed.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import networkx as nx

from .environment import CityEnvironment


@dataclass
class BaselineRun:
    """Live state of the shadow Dijkstra ambulance."""

    hospital_id: Optional[str] = None
    hospital_node: Optional[str] = None
    route: List[str] = field(default_factory=list)
    position: int = 0
    elapsed_min: float = 0.0
    steps: int = 0
    arrived: bool = False
    stuck: bool = False
    blocked_by: Optional[Tuple[str, str]] = None
    reroutes: int = 0


class StaticDijkstraBaseline:
    """Plans once, then never re-plans."""

    def __init__(self, environment: CityEnvironment) -> None:
        self.env = environment
        self.last_compute_ms = 0.0

    def free_flow_route(self, start: str, goal: str) -> Tuple[List[str], float]:
        """Shortest path using base times only (traffic 1.0, nothing closed)."""
        def weight(u: str, v: str, _data: Dict) -> float:
            return self.env.graph[u][v]["base_time"]

        try:
            path = nx.shortest_path(self.env.graph, start, goal, weight=weight)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return [], math.inf
        cost = sum(self.env.graph[u][v]["base_time"] for u, v in zip(path, path[1:]))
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
            route=route,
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
        run.steps += 1
        if run.position >= len(run.route) - 1:
            run.arrived = True
