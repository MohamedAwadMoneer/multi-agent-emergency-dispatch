"""Seeded random obstacles (v2).

Every run draws one or two dynamic events between steps 3 and 8 from three
kinds: a road closure on the ambulance's active route, a traffic spike on the
roads it is using, or a hospital that runs out of beds mid-route.

Two rules make the demo both honest and safe:

* **Reproducible** - all randomness comes from one ``random.Random(seed)``, so
  the same seed always produces the same events in the same order.
* **Dijkstra-safe** - a road is only closed when a detour still exists, and a
  hospital is only emptied when another hospital still has a bed.  The system
  is meant to be challenged, not cornered.

The generator is asked for an event at the step that fires, because the
guarantees depend on the live route, not on the route at t=0.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

import networkx as nx

from .environment import CityEnvironment

ROAD_CLOSED = "road_closed"
TRAFFIC_SPIKE = "traffic_spike"
HOSPITAL_FULL = "hospital_full"
EVENT_KINDS = (ROAD_CLOSED, TRAFFIC_SPIKE, HOSPITAL_FULL)

SPIKE_LEVEL = 3.5
DEFAULT_STEP_RANGE = (3, 8)


@dataclass
class ObstacleEvent:
    step: int
    kind: str
    reason: str
    edge: Optional[Tuple[str, str]] = None
    edges: List[Tuple[str, str]] = field(default_factory=list)
    level: Optional[float] = None
    hospital_id: Optional[str] = None

    def as_dict(self) -> dict:
        return {
            "step": self.step,
            "kind": self.kind,
            "reason": self.reason,
            "edge": list(self.edge) if self.edge else None,
            "edges": [list(e) for e in self.edges],
            "level": self.level,
            "hospital_id": self.hospital_id,
        }


def detour_exists(env: CityEnvironment, u: str, v: str, source: str,
                  target: str) -> bool:
    """Would ``source`` still reach ``target`` if the road u-v closed?

    Closing a road only flags it: NetworkX still sees the edge and returns it
    with an infinite weight, which looks like a detour unless the cost of the
    returned path is checked.
    """
    if not env.has_edge(u, v):
        return False
    env.close_road(u, v)
    try:
        path = nx.shortest_path(env.graph, source, target, weight=env._weight)
        if not path:
            return False
        return math.isfinite(env.path_cost(path))
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return False
    finally:
        env.open_road(u, v)


class SeededRandomObstacleGenerator:
    """Draws the run's obstacles up front, then applies them step by step.

    When ``emergency_node`` is supplied, the complete obstacle schedule
    (exact edges, traffic spikes, and hospitals) is pre-generated at ``t = 0``
    from ``(env, seed, emergency_node)`` alone — completely independent of any
    router or ambulance position — so all ablation configurations face the
    exact same obstacle stream at the exact same ticks.
    """

    def __init__(self, env: CityEnvironment, seed: int,
                 step_range: Tuple[int, int] = DEFAULT_STEP_RANGE,
                 max_events: int = 2,
                 emergency_node: Optional[str] = None) -> None:
        self.env = env
        self.seed = seed
        self.emergency_node = emergency_node
        self.rng = random.Random(seed * 7919 + 13)
        low, high = step_range
        count = self.rng.randint(1, max_events)
        self.steps: List[int] = sorted(self.rng.sample(range(low, high + 1), count))
        # One kind per planned step, drawn now so the plan is deterministic.
        self.kinds: List[str] = [self._draw_kind() for _ in self.steps]
        self.fired: List[ObstacleEvent] = []
        self.schedule: Dict[int, ObstacleEvent] = {}
        if emergency_node is not None:
            self._precompute_schedule(emergency_node)

    def _free_flow_shortest(self, start: str, goal: str,
                            closed: Set[Tuple[str, str]]) -> Tuple[List[str], float]:
        def weight(u: str, v: str, _data: dict) -> float:
            if (u, v) in closed or (v, u) in closed or self.env.is_closed(u, v):
                return math.inf
            return float(self.env.graph[u][v]["base_time"])

        try:
            path = nx.shortest_path(self.env.graph, start, goal, weight=weight)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return [], math.inf
        cost = sum(weight(u, v, {}) for u, v in zip(path, path[1:]))
        if not math.isfinite(cost):
            return [], math.inf
        return path, cost

    def _precompute_schedule(self, emergency_node: str) -> None:
        """Build a router-independent obstacle schedule from the initial graph."""
        station = self.env.station_node
        planned_closed: Set[Tuple[str, str]] = set()
        planned_empty: Set[str] = set()

        # Rank hospitals by free-flow distance from emergency_node (deterministic).
        ranked_hospitals: List[Tuple[float, str, List[str]]] = []
        for h in sorted(self.env.hospitals.values(), key=lambda item: item.id):
            path, cost = self._free_flow_shortest(emergency_node, h.node, planned_closed)
            if path and math.isfinite(cost):
                ranked_hospitals.append((cost, h.id, path))
        ranked_hospitals.sort(key=lambda item: (item[0], item[1]))

        leg1, _ = self._free_flow_shortest(station, emergency_node, planned_closed)
        leg2 = ranked_hospitals[0][2] if ranked_hospitals else []
        corridor_edges: List[Tuple[str, str]] = []
        for edge in list(zip(leg1, leg1[1:])) + list(zip(leg2, leg2[1:])):
            if edge not in corridor_edges and (edge[1], edge[0]) not in corridor_edges:
                corridor_edges.append(edge)

        for step, kind in zip(self.steps, self.kinds):
            event: Optional[ObstacleEvent] = None

            if kind == ROAD_CLOSED and corridor_edges:
                candidates = list(corridor_edges[1:] or corridor_edges)
                self.rng.shuffle(candidates)
                for u, v in candidates:
                    if (u, v) in planned_closed or (v, u) in planned_closed:
                        continue
                    trial_closed = planned_closed | {(u, v), (v, u)}
                    # Guard: keep station -> emergency connected and >= 1 non-empty hospital reachable.
                    p_em, c_em = self._free_flow_shortest(station, emergency_node, trial_closed)
                    if not p_em or not math.isfinite(c_em):
                        continue
                    reachable_hosp = any(
                        math.isfinite(self._free_flow_shortest(emergency_node, h.node, trial_closed)[1])
                        for h in self.env.hospitals.values()
                        if h.id not in planned_empty and h.available_beds > 0
                    )
                    if reachable_hosp:
                        planned_closed.add((u, v))
                        planned_closed.add((v, u))
                        event = ObstacleEvent(
                            step=step, kind=ROAD_CLOSED, edge=(u, v),
                            reason="Seeded accident",
                        )
                        break

            elif kind == HOSPITAL_FULL:
                candidates_h = [
                    hid for _c, hid, _p in ranked_hospitals
                    if hid not in planned_empty and self.env.hospitals[hid].available_beds > 0
                ]
                # Keep at least 2 hospitals with beds so Contract Net always has alternatives.
                if len(candidates_h) >= 3:
                    chosen_h = candidates_h[0]
                    planned_empty.add(chosen_h)
                    event = ObstacleEvent(
                        step=step, kind=HOSPITAL_FULL, hospital_id=chosen_h,
                        reason="Seeded capacity loss",
                    )

            elif kind == TRAFFIC_SPIKE and corridor_edges:
                chosen = corridor_edges[:4]
                event = ObstacleEvent(
                    step=step, kind=TRAFFIC_SPIKE, edges=chosen,
                    level=SPIKE_LEVEL, reason="Seeded rush-hour spike",
                )

            if event is None and corridor_edges:
                event = ObstacleEvent(
                    step=step, kind=TRAFFIC_SPIKE, edges=corridor_edges[:4],
                    level=SPIKE_LEVEL, reason="Seeded rush-hour spike",
                )

            if event is not None:
                self.schedule[step] = event

    def _draw_kind(self) -> str:
        roll = self.rng.random()
        if roll < 0.55:
            return ROAD_CLOSED
        if roll < 0.88:
            return TRAFFIC_SPIKE
        return HOSPITAL_FULL

    @property
    def plan(self) -> List[dict]:
        if self.schedule:
            return [self.schedule[step].as_dict() for step in self.steps if step in self.schedule]
        return [{"step": step, "kind": kind} for step, kind in zip(self.steps, self.kinds)]

    # ------------------------------------------------------------------ fire
    def event_for_step(self, step: int, route: Sequence[str],
                       target: Optional[str],
                       selected_hospital: Optional[str],
                       source: Optional[str] = None) -> Optional[ObstacleEvent]:
        """Return the event to apply at this step, or None."""
        if self.emergency_node is not None:
            event = self.schedule.get(step)
            if event is not None:
                self.fired.append(event)
            return event

        if step not in self.steps:
            return None
        index = self.steps.index(step)
        if index >= len(self.kinds):
            return None
        kind = self.kinds[index]
        if kind == ROAD_CLOSED:
            event = self._close_route_edge(step, route, target, source)
        elif kind == TRAFFIC_SPIKE:
            event = self._spike_route(step, route)
        else:
            event = self._empty_hospital(step, selected_hospital)
        if event is None:
            # The guard rejected this kind for this state: fall back to a spike,
            # which can never make the situation unsolvable.
            event = self._spike_route(step, route)
        if event is not None:
            self.fired.append(event)
        return event

    # --------------------------------------------------------------- kinds
    def _close_route_edge(self, step: int, route: Sequence[str],
                          target: Optional[str],
                          source: Optional[str] = None) -> Optional[ObstacleEvent]:
        edges = list(zip(route, route[1:]))
        if not edges or not target:
            return None
        candidates = edges[1:] or edges          # never close the road under the wheels
        self.rng.shuffle(candidates)
        for u, v in candidates:
            if not self.env.has_edge(u, v) or self.env.is_closed(u, v):
                continue
            if self._detour_exists(u, v, target, source):
                return ObstacleEvent(step=step, kind=ROAD_CLOSED, edge=(u, v),
                                     reason="Seeded accident")
        return None

    def _detour_exists(self, u: str, v: str, target: str,
                       source: Optional[str] = None) -> bool:
        """Would the ambulance still reach its target with this road closed?"""
        return detour_exists(self.env, u, v, source or u, target)

    def _spike_route(self, step: int, route: Sequence[str]) -> Optional[ObstacleEvent]:
        edges = list(zip(route, route[1:]))
        if not edges:
            return None
        chosen = edges[:4]
        return ObstacleEvent(step=step, kind=TRAFFIC_SPIKE, edges=chosen,
                             level=SPIKE_LEVEL, reason="Seeded rush-hour spike")

    def _empty_hospital(self, step: int, selected_hospital: Optional[str]) -> Optional[ObstacleEvent]:
        if not selected_hospital:
            return None
        alternatives = [h for h in self.env.hospitals.values()
                        if h.id != selected_hospital and h.available_beds > 0]
        if not alternatives:
            return None
        return ObstacleEvent(step=step, kind=HOSPITAL_FULL, hospital_id=selected_hospital,
                             reason="Seeded capacity loss")


def describe(event: ObstacleEvent) -> str:
    """One-line human description for the alert strip."""
    if event.kind == ROAD_CLOSED and event.edge:
        return f"Road {event.edge[0]}-{event.edge[1]} closed ({event.reason})"
    if event.kind == TRAFFIC_SPIKE and event.edges:
        return (f"Traffic x{event.level} on {len(event.edges)} road(s) "
                f"({event.reason})")
    if event.kind == HOSPITAL_FULL:
        return f"{event.hospital_id} reports 0 beds ({event.reason})"
    return event.kind
