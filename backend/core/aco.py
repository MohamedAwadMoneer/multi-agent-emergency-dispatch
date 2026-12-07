"""Dynamic Ant Colony Optimization router.

Implements the equations in PROJECT_SPEC.md section 5 with the tuned
parameters fixed there:

    alpha = 1.0, beta = 2.5, rho = 0.4, Q = 100.0, 25 ants, 30 iterations

    P(i -> j) = tau(i,j)^alpha * eta(i,j)^beta  /  sum over allowed k
    tau(i,j) <- (1 - rho) * tau(i,j)                       (evaporation)
    tau(i,j) <- tau(i,j) + sum_m (Q / L_m)                 (deposit)

The pheromone lives on the graph edges (``environment``), not in the router,
so every agent sees the same trails: that shared, indirect communication is
the stigmergy the project is built around.  ``decay_edges`` lets a road change
wipe the trail that led ants into it, which is what makes the colony adapt
after a closure instead of repeating yesterday's route.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .environment import CityEnvironment

# Tuned parameters (PROJECT_SPEC.md section 5) - do not tune per call.
ALPHA = 1.0
BETA = 2.5
RHO = 0.4
Q = 100.0
NUM_ANTS = 25
ITERATIONS = 30

# A road change leaves only this fraction of the old trail behind.
DECAY_FACTOR = 0.15

# Max-Min bounds (PROJECT_SPEC_v2.md section 4.1).  Plain Ant System with Q=100
# locks onto the first iteration's tour on a small graph, because every edge
# costs roughly the same and eta = 1/cost therefore carries almost no
# direction.  Clamping the trail keeps the colony exploring.
TAU_MIN = 0.05
TAU_MAX = 5.0

# Safety guards: an ant never walks more than this many roads, so one unlucky
# ant cannot stall the run on a 50-node network.
ANT_MAX_STEPS = 25


@dataclass
class ACOResult:
    path: List[str]
    cost: float
    pheromone_map: Dict[str, float]
    iterations: int = ITERATIONS
    ants: int = NUM_ANTS
    elapsed_ms: float = 0.0
    reached: bool = True
    fallback: bool = False


class ACORouter:
    """Ant Colony Optimization over the shared city graph."""

    def __init__(
        self,
        environment: CityEnvironment,
        alpha: float = ALPHA,
        beta: float = BETA,
        rho: float = RHO,
        q: float = Q,
        num_ants: int = NUM_ANTS,
        iterations: int = ITERATIONS,
        seed: int = 7,
    ) -> None:
        self.env = environment
        self.alpha = alpha
        self.beta = beta
        self.rho = rho
        self.q = q
        self.num_ants = num_ants
        self.iterations = iterations
        self.rng = random.Random(seed)
        self.last_compute_ms = 0.0
        # An ant must be able to reach a hospital across the whole map; the cap
        # only stops a lost ant from wandering forever on a sparse graph.
        self.max_steps = max(ANT_MAX_STEPS, 2 * len(self.env.nodes))

    # ------------------------------------------------------------ pheromone
    def _tau(self, u: str, v: str) -> float:
        return float(self.env.graph[u][v]["pheromone"])

    def _deposit(self, u: str, v: str, amount: float) -> None:
        self.env.graph[u][v]["pheromone"] = self._tau(u, v) + amount

    def evaporate(self) -> None:
        for u, v in self.env.graph.edges():
            self.env.graph[u][v]["pheromone"] = self._tau(u, v) * (1.0 - self.rho)

    def decay_edges(self, edges: Sequence[Tuple[str, str]], factor: float = DECAY_FACTOR) -> None:
        """Wipe most of the trail on roads whose state just changed."""
        for u, v in edges:
            if self.env.graph.has_edge(u, v):
                self.env.graph[u][v]["pheromone"] = self._tau(u, v) * factor

    def reset_pheromone(self, value: float = 1.0) -> None:
        for u, v in self.env.graph.edges():
            self.env.graph[u][v]["pheromone"] = value

    # ----------------------------------------------------------------- walk
    def _walk(self, start: str, goal: str) -> Optional[List[str]]:
        path = [start]
        visited = {start}
        current = start
        while current != goal:
            if len(path) > self.max_steps:
                return None      # the ant lost the trail: discard the tour
            candidates: List[Tuple[str, float]] = []
            for nxt in self.env.neighbours(current):
                if nxt in visited:
                    continue
                cost = self.env.edge_cost(current, nxt)
                if not math.isfinite(cost) or cost <= 0:
                    continue
                tau = self._tau(current, nxt) ** self.alpha
                eta = (1.0 / cost) ** self.beta
                candidates.append((nxt, tau * eta))
            if not candidates:
                return None
            total = sum(w for _, w in candidates)
            if total <= 0.0 or not math.isfinite(total):
                chosen = self.rng.choice([c[0] for c in candidates])
            else:
                pick = self.rng.random() * total
                acc = 0.0
                chosen = candidates[-1][0]
                for cand, weight in candidates:
                    acc += weight
                    if pick <= acc:
                        chosen = cand
                        break
            path.append(chosen)
            visited.add(chosen)
            current = chosen
        return path

    def _clamp(self, best_cost: float) -> None:
        """Max-Min bounds: every trail is kept inside [TAU_MIN, TAU_MAX]."""
        if not math.isfinite(best_cost) or best_cost <= 0:
            return
        for u, v in self.env.graph.edges():
            value = self._tau(u, v)
            if value < TAU_MIN:
                self.env.graph[u][v]["pheromone"] = TAU_MIN
            elif value > TAU_MAX:
                self.env.graph[u][v]["pheromone"] = TAU_MAX

    # ---------------------------------------------------------------- solve
    def find_route(self, start: str, goal: str) -> ACOResult:
        """Run the colony and return the best route, its cost and the trails."""
        t0 = time.perf_counter()
        if start == goal:
            return ACOResult([start], 0.0, self.env.pheromone_map(),
                             elapsed_ms=(time.perf_counter() - t0) * 1000.0)

        best_path: List[str] = []
        best_cost = math.inf

        for _ in range(self.iterations):
            tours: List[Tuple[List[str], float]] = []
            for _ant in range(self.num_ants):
                path = self._walk(start, goal)
                # A tour only counts if it actually ends at the goal.
                if not path or path[-1] != goal:
                    continue
                cost = self.env.path_cost(path)
                if not math.isfinite(cost):
                    continue
                tours.append((path, cost))
                if cost < best_cost:
                    best_path, best_cost = path, cost

            self.evaporate()
            # Deposit the best tour of the run so far.  Letting every wandering
            # ant deposit equally floods the graph with trail and flattens the
            # differences the colony is supposed to learn from.
            if best_path and math.isfinite(best_cost) and best_cost > 0:
                deposit = self.q / best_cost
                for u, v in zip(best_path, best_path[1:]):
                    self._deposit(u, v, deposit)
                self._clamp(best_cost)

        elapsed = (time.perf_counter() - t0) * 1000.0
        self.last_compute_ms = elapsed
        if not best_path:
            # Fallback: if the colony found no tour at all (sparse or blocked
            # graph), fall back to Dijkstra so the ambulance is never stranded.
            # The result is flagged so the metrics can show it happened.
            fallback, cost = self.env.dijkstra(start, goal)
            return ACOResult(fallback, cost, self.env.pheromone_map(),
                             elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                             reached=bool(fallback), fallback=True)
        return ACOResult(best_path, best_cost, self.env.pheromone_map(), elapsed_ms=elapsed)

    # ------------------------------------------------------------- analysis
    def trail_share(self, path: Sequence[str]) -> float:
        """Average normalized pheromone along a route (0-1), for the UI."""
        values = [self.env.graph[u][v]["pheromone"] for u, v in zip(path, path[1:])]
        if not values:
            return 0.0
        peak = max(d["pheromone"] for _, _, d in self.env.graph.edges(data=True)) or 1.0
        return round(sum(values) / len(values) / peak, 3)
