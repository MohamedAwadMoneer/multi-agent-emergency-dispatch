"""CityEnvironment: the real Mansoura road network the agents live in (v2).

The graph is loaded from the offline snapshot ``backend/data/mansoura_map.json``
(built once by ``scripts/build_mansoura_map.py`` from OpenStreetMap data), so the
whole application runs without a network connection.

Every road carries

    base_time      free-flow travel time in minutes, from its real length and class
    traffic_level  congestion multiplier (1.0 - 4.0)
    is_closed      closed roads have infinite cost
    pheromone      the ACO trail on that road (stigmergy lives in the world)
    geometry       the real polyline of the street, in canvas coordinates

The environment is the only module allowed to mutate road state.  Agents ask it
to change things (the TrafficAgent) or read from it (everybody else).
"""

from __future__ import annotations

import json
import math
import os
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import networkx as nx

from .models import HospitalModel, LandmarkModel, NodeModel

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
MAP_PATH = os.path.join(DATA_DIR, "mansoura_map.json")

TRAFFIC_MIN = 1.0
TRAFFIC_MAX = 4.0
PHEROMONE_INIT = 1.0
DEFAULT_SEED = 42

_MAP_CACHE: Optional[Dict] = None


def load_map(path: Optional[str] = None) -> Dict:
    """Read the offline map snapshot once and cache it."""
    global _MAP_CACHE
    if _MAP_CACHE is not None and path is None:
        return _MAP_CACHE
    with open(path or MAP_PATH, encoding="utf-8") as handle:
        payload = json.load(handle)
    if path is None:
        _MAP_CACHE = payload
    return payload


@dataclass
class HospitalState:
    """Mutable hospital state, owned by the matching HospitalAgent."""

    id: str
    name: str
    node: str
    specialties: List[str]
    max_beds: int
    available_beds: int
    wait_time_min: float
    name_ar: str = ""
    is_pediatric: bool = False
    lat: Optional[float] = None
    lon: Optional[float] = None

    @property
    def is_full(self) -> bool:
        return self.available_beds <= 0

    def model(self) -> HospitalModel:
        return HospitalModel(
            id=self.id,
            name=self.name,
            name_ar=self.name_ar,
            node=self.node,
            specialties=list(self.specialties),
            max_beds=self.max_beds,
            available_beds=self.available_beds,
            wait_time_min=self.wait_time_min,
            is_pediatric=self.is_pediatric,
            lat=self.lat,
            lon=self.lon,
        )


class CityEnvironment:
    """NetworkX-backed Mansoura road graph plus the hospital register."""

    def __init__(self, seed: int = DEFAULT_SEED, map_path: Optional[str] = None) -> None:
        self.seed = seed
        self.rng = random.Random(seed)
        payload = load_map(map_path)
        self.meta: Dict = payload["meta"]

        hospital_nodes = {h["node_id"] for h in payload["hospitals"]}
        self.nodes: List[NodeModel] = [
            NodeModel(
                id=node["id"], x=node["x"], y=node["y"],
                lat=node.get("lat"), lon=node.get("lon"),
                is_hospital=node["id"] in hospital_nodes,
                nearest_landmark=node.get("nearest_landmark"),
            )
            for node in payload["nodes"]
        ]
        self.nodes_by_id: Dict[str, NodeModel] = {n.id: n for n in self.nodes}
        self.coords: Dict[str, Tuple[float, float]] = {n.id: (n.x, n.y) for n in self.nodes}

        self.graph = nx.Graph()
        for node in self.nodes:
            self.graph.add_node(node.id, x=node.x, y=node.y, is_hospital=node.is_hospital)
        for edge in payload["edges"]:
            self.graph.add_edge(
                edge["u"], edge["v"],
                base_time=edge["base_time"],
                traffic_level=TRAFFIC_MIN,
                is_closed=False,
                pheromone=PHEROMONE_INIT,
                length_m=edge.get("length_m"),
                road_class=edge.get("road_class"),
                geometry=edge.get("geometry"),
            )

        self.hospitals: Dict[str, HospitalState] = {
            h["id"]: HospitalState(
                id=h["id"],
                name=h["name_en"],
                name_ar=h.get("name_ar", ""),
                node=h["node_id"],
                specialties=list(h["specialties"]),
                max_beds=h["max_beds"],
                available_beds=h["available_beds"],
                wait_time_min=h["wait_time_min"],
                is_pediatric=bool(h.get("is_pediatric", False)),
                lat=h.get("lat"),
                lon=h.get("lon"),
            )
            for h in payload["hospitals"]
        }
        self.landmarks: List[LandmarkModel] = [
            LandmarkModel(
                id=l["id"], name=l["name_en"], name_ar=l.get("name_ar", ""),
                node=l["node_id"], lat=l.get("lat"), lon=l.get("lon"),
            )
            for l in payload["landmarks"]
        ]
        station = payload["ambulance_station"]
        self.station: Dict = station
        self.station_node: str = station["node_id"]

    # ------------------------------------------------------------- geometry
    def distance(self, u: str, v: str) -> float:
        (x1, y1), (x2, y2) = self.coords[u], self.coords[v]
        return math.hypot(x2 - x1, y2 - y1)

    def road_length(self, u: str, v: str) -> float:
        """Real length of the road in metres."""
        return float(self.graph[u][v].get("length_m") or self.distance(u, v))

    def has_edge(self, u: str, v: str) -> bool:
        return self.graph.has_edge(u, v)

    def hospital_at(self, node: str) -> Optional[HospitalState]:
        for hospital in self.hospitals.values():
            if hospital.node == node:
                return hospital
        return None

    # ------------------------------------------------------------- read side
    def edge_cost(self, u: str, v: str) -> float:
        data = self.graph[u][v]
        if data["is_closed"]:
            return math.inf
        return data["base_time"] * data["traffic_level"]

    def is_closed(self, u: str, v: str) -> bool:
        return bool(self.graph[u][v]["is_closed"])

    def traffic_level(self, u: str, v: str) -> float:
        return float(self.graph[u][v]["traffic_level"])

    def path_cost(self, path: Sequence[str]) -> float:
        total = 0.0
        for u, v in zip(path, path[1:]):
            if not self.graph.has_edge(u, v):
                return math.inf
            total += self.edge_cost(u, v)
        return total

    def avg_traffic(self, path: Sequence[str]) -> float:
        levels = [self.traffic_level(u, v) for u, v in zip(path, path[1:])
                  if self.graph.has_edge(u, v)]
        return sum(levels) / len(levels) if levels else TRAFFIC_MIN

    def neighbours(self, node: str) -> List[str]:
        return list(self.graph.neighbors(node))

    def dijkstra(self, source: str, target: str) -> Tuple[List[str], float]:
        """Shortest path by current effective cost.  Returns ([], inf) if none."""
        try:
            path = nx.shortest_path(self.graph, source, target, weight=self._weight)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return [], math.inf
        return path, self.path_cost(path)

    def _weight(self, u: str, v: str, _data: Dict) -> float:
        return self.edge_cost(u, v)

    def pheromone_map(self, normalized: bool = True) -> Dict[str, float]:
        values = {f"{u}|{v}": self.graph[u][v]["pheromone"] for u, v in self.graph.edges()}
        if not normalized:
            return values
        peak = max(values.values()) if values else 1.0
        return {k: (v / peak if peak > 0 else 0.0) for k, v in values.items()}

    # ------------------------------------------------------------ write side
    def set_traffic(self, u: str, v: str, level: float) -> None:
        self.graph[u][v]["traffic_level"] = max(TRAFFIC_MIN, min(TRAFFIC_MAX, float(level)))

    def close_road(self, u: str, v: str) -> None:
        self.graph[u][v]["is_closed"] = True

    def open_road(self, u: str, v: str) -> None:
        self.graph[u][v]["is_closed"] = False

    def set_pheromone(self, u: str, v: str, value: float) -> None:
        self.graph[u][v]["pheromone"] = max(0.0, float(value))

    def update_hospital_beds(self, hospital_id: str, available_beds: int) -> None:
        hospital = self.hospitals[hospital_id]
        hospital.available_beds = max(0, min(hospital.max_beds, int(available_beds)))

    # ------------------------------------------------------------- snapshots
    def edge_models(self) -> List[Dict]:
        out = []
        for u, v, data in self.graph.edges(data=True):
            out.append(
                {
                    "u": u,
                    "v": v,
                    "base_time": data["base_time"],
                    "traffic_level": data["traffic_level"],
                    "is_closed": data["is_closed"],
                    "pheromone": round(data["pheromone"], 4),
                    "cost": None if data["is_closed"] else round(self.edge_cost(u, v), 3),
                    "length_m": data.get("length_m"),
                    "road_class": data.get("road_class"),
                    "geometry": data.get("geometry"),
                }
            )
        return out

    def snapshot(self) -> Dict:
        return {
            "meta": self.meta,
            "nodes": [n.model_dump() for n in self.nodes],
            "edges": self.edge_models(),
            "hospitals": [h.model().model_dump() for h in self.hospitals.values()],
            "landmarks": [l.model_dump() for l in self.landmarks],
            "ambulance_station": {"node_id": self.station_node,
                                  "name": self.station.get("name_en", ""),
                                  "name_ar": self.station.get("name_ar", "")},
            "pheromone_map": self.pheromone_map(),
        }

    def reset(self, seed: Optional[int] = None) -> None:
        self.__init__(self.seed if seed is None else seed)
