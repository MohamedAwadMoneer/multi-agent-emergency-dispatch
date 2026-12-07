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
from typing import List, Optional, Sequence, Tuple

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
    """Draws the run's obstacles up front, then applies them step by step."""

    def __init__(self, env: CityEnvironment, seed: int,
                 step_range: Tuple[int, int] = DEFAULT_STEP_RANGE,
                 max_events: int = 2) -> None:
        self.env = env
        self.seed = seed
        self.rng = random.Random(seed * 7919 + 13)
        low, high = step_range
        count = self.rng.randint(1, max_events)
        self.steps: List[int] = sorted(self.rng.sample(range(low, high + 1), count))
        # One kind per planned step, drawn now so the plan is deterministic.
        self.kinds: List[str] = [self._draw_kind() for _ in self.steps]
        self.fired: List[ObstacleEvent] = []

    def _draw_kind(self) -> str:
        roll = self.rng.random()
        if roll < 0.55:
            return ROAD_CLOSED
        if roll < 0.88:
            return TRAFFIC_SPIKE
        return HOSPITAL_FULL

    @property
    def plan(self) -> List[dict]:
        return [{"step": step, "kind": kind} for step, kind in zip(self.steps, self.kinds)]

    # ------------------------------------------------------------------ fire
    def event_for_step(self, step: int, route: Sequence[str],
                       target: Optional[str],
                       selected_hospital: Optional[str],
                       source: Optional[str] = None) -> Optional[ObstacleEvent]:
        """Return the event to apply at this step, or None."""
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
