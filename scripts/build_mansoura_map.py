#!/usr/bin/env python3
"""Build the offline Mansoura road-graph snapshot used by the simulator (v2).

One-off tool.  It reads OpenStreetMap data for the box around the Mansoura
university-hospital district, runs the five-step simplification pipeline in
PROJECT_SPEC_v2.md section 2, and writes ``backend/data/mansoura_map.json``.
After that file exists the whole application runs offline; nothing here is
needed at runtime.

The data is (c) OpenStreetMap contributors, ODbL 1.0.

Usage
-----
    python scripts/build_mansoura_map.py              # uses backend/data/osm_cache/*.osm
    python scripts/build_mansoura_map.py --download   # re-download the tiles first
    python scripts/build_mansoura_map.py --target 50  # aim for N junctions

The raw .osm tiles are only needed to rebuild the snapshot.  They are read
from ``backend/data/osm_cache``; ``--download`` fetches them from the public
OSM API (about 26 MB in total) with a one-second gap between requests.
"""

from __future__ import annotations

import argparse
import glob
import heapq
import json
import math
import os
import time
import urllib.request
import xml.etree.ElementTree as ET

import networkx as nx

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BACKEND = os.path.join(ROOT, "backend")
DATA = os.path.join(BACKEND, "data")
CACHE = os.path.join(DATA, "osm_cache")
OUT = os.path.join(DATA, "mansoura_map.json")

# The demo box from PROJECT_SPEC_v2.md section 2.1: south, west, north, east.
BBOX = (31.0280, 31.3540, 31.0490, 31.3960)
TILE_HEIGHT = 0.0125
TILE_WIDTH = 0.0225

# Speed per road class, km/h (PROJECT_SPEC_v2.md section 2.1).
ROAD_SPEEDS = {
    "motorway": 70.0,
    "trunk": 60.0,
    "primary": 50.0,
    "secondary": 40.0,
    "tertiary": 30.0,
    "unclassified": 25.0,
    "residential": 25.0,
    "living_street": 20.0,
}
LINK_CLASSES = {"motorway_link", "trunk_link", "primary_link",
                "secondary_link", "tertiary_link"}

# The five real Mansoura hospitals.  Coordinates come from OpenStreetMap;
# bed counts, specialties and wait times are curated for the scenario and are
# NOT live hospital data (see the data_disclaimer in the output file).
HOSPITALS = [
    {
        "id": "H1",
        "name_en": "Mansoura University Hospital",
        "name_ar": "مستشفى المنصورة الجامعي",
        "lat": 31.04372, "lon": 31.36354,
        "specialties": ["Trauma", "ICU", "General"],
        "max_beds": 12, "available_beds": 6, "wait_time_min": 6.0,
        "is_pediatric": False,
    },
    {
        "id": "H2",
        "name_en": "Mansoura Emergency Hospital",
        "name_ar": "مستشفى الطوارئ الجامعي",
        "lat": 31.04302, "lon": 31.36456,
        "specialties": ["Trauma", "ICU"],
        "max_beds": 8, "available_beds": 4, "wait_time_min": 3.0,
        "is_pediatric": False,
    },
    {
        "id": "H3",
        "name_en": "Cardiothoracic Center",
        "name_ar": "مركز القلب والصدر الجامعي",
        "lat": 31.04275, "lon": 31.36366,
        "specialties": ["Cardio", "ICU", "General"],
        "max_beds": 10, "available_beds": 5, "wait_time_min": 4.0,
        "is_pediatric": False,
    },
    {
        "id": "H4",
        "name_en": "Mansoura International Hospital",
        "name_ar": "مستشفى المنصورة الدولي",
        "lat": 31.03191, "lon": 31.39069,
        "specialties": ["General", "Cardio", "Trauma"],
        "max_beds": 12, "available_beds": 7, "wait_time_min": 4.0,
        "is_pediatric": False,
    },
    {
        "id": "H5",
        "name_en": "University Children's Hospital",
        "name_ar": "مستشفى الأطفال الجامعي",
        "lat": 31.04448, "lon": 31.35965,
        "specialties": ["General", "ICU", "Pediatric"],
        "max_beds": 7, "available_beds": 3, "wait_time_min": 5.0,
        "is_pediatric": True,
    },
]

# Six real landmarks used as the click-free fallback in the UI.
LANDMARKS = [
    {"id": "L1", "name_en": "Mansoura University main gate",
     "name_ar": "بوابة جامعة المنصورة الرئيسية", "lat": 31.04507, "lon": 31.35357},
    {"id": "L2", "name_en": "Mansoura Stadium", "name_ar": "ستاد المنصورة الرياضي",
     "lat": 31.04110, "lon": 31.35660},
    {"id": "L3", "name_en": "Lower El Mashaya", "name_ar": "المشاية السفلية",
     "lat": 31.04030, "lon": 31.37200},
    {"id": "L4", "name_en": "Nile corniche", "name_ar": "كورنيش النيل",
     "lat": 31.04550, "lon": 31.38100},
    {"id": "L5", "name_en": "Sandoub bridge", "name_ar": "كوبري سندوب",
     "lat": 31.02650, "lon": 31.38700},
    {"id": "L6", "name_en": "El Gomhoria street, town centre",
     "name_ar": "شارع الجمهورية — وسط البلد", "lat": 31.03800, "lon": 31.38050},
]

AMBULANCE_STATION = {"name_en": "Mansoura ambulance station",
                     "name_ar": "نقطة إسعاف المنصورة",
                     "lat": 31.03920, "lon": 31.36900}

MIN_SEPARATION_M = 300.0
DATA_DISCLAIMER = (
    "Road network, hospital locations and landmark coordinates come from "
    "OpenStreetMap (ODbL). Bed counts, specialties and wait times are curated "
    "simulation data for the academic scenario, not live hospital feeds."
)


# ---------------------------------------------------------------- geometry
def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


# ------------------------------------------------------------------ tiles
def tile_boxes():
    south, west, north, east = BBOX
    lat = south
    while lat < north - 1e-9:
        lon = west
        while lon < east - 1e-9:
            yield (lat, lon, min(lat + TILE_HEIGHT, north), min(lon + TILE_WIDTH, east))
            lon += TILE_WIDTH
        lat += TILE_HEIGHT


def download_tiles() -> None:
    os.makedirs(CACHE, exist_ok=True)
    for index, (south, west, north, east) in enumerate(tile_boxes()):
        name = os.path.join(CACHE, f"tile_{index:02d}.osm")
        if os.path.exists(name) and os.path.getsize(name) > 1000:
            continue
        url = (f"https://api.openstreetmap.org/api/0.6/map?bbox="
               f"{west},{south},{east},{north}")
        print(f"downloading {name} ...")
        request = urllib.request.Request(url, headers={"User-Agent": "ambulance-mas-demo/2.0"})
        with urllib.request.urlopen(request, timeout=180) as response:
            payload = response.read()
        with open(name, "wb") as handle:
            handle.write(payload)
        time.sleep(1.0)


def read_tiles():
    nodes, ways = {}, []
    for path in sorted(glob.glob(os.path.join(CACHE, "*.osm"))):
        for element in ET.parse(path).getroot():
            if element.tag == "node":
                nodes[element.get("id")] = (float(element.get("lat")), float(element.get("lon")))
            elif element.tag == "way":
                tags = {c.get("k"): c.get("v") for c in element if c.tag == "tag"}
                refs = [c.get("ref") for c in element if c.tag == "nd"]
                ways.append((tags, refs))
    return nodes, ways


# ------------------------------------------------------------- road graph
def raw_road_graph(nodes, ways):
    """Step 1 + 2: keep drivable roads, build a metric graph with Haversine lengths."""
    graph = nx.Graph()
    for tags, refs in ways:
        road_class = tags.get("highway")
        if road_class is None:
            continue
        if road_class in LINK_CLASSES:
            road_class = road_class.replace("_link", "")
        if road_class not in ROAD_SPEEDS:
            continue
        points = [nodes[r] for r in refs if r in nodes]
        if len(points) < 2:
            continue
        for a, b in zip(points, points[1:]):
            if a == b:
                continue
            length = haversine(*a, *b)
            if length <= 0:
                continue
            if graph.has_edge(a, b):
                if length < graph[a][b]["length"]:
                    graph[a][b].update(length=length, road_class=road_class)
                continue
            graph.add_edge(a, b, length=length, road_class=road_class,
                           geometry=[a, b])
    return graph


def largest_component(graph):
    if graph.number_of_nodes() == 0:
        return graph
    component = max(nx.connected_components(graph), key=len)
    return graph.subgraph(component).copy()


def contract_degree_two(graph):
    """Step 3: merge chains of degree-2 nodes, keeping the real geometry."""
    graph = graph.copy()
    changed = True
    while changed:
        changed = False
        for node in list(graph.nodes()):
            if node not in graph or graph.degree(node) != 2:
                continue
            (n1, d1), (n2, d2) = list(graph[node].items())
            if n1 == n2:
                graph.remove_node(node)
                changed = True
                continue
            first = list(d1["geometry"])
            if first[0] != n1 and first[-1] != n1:
                first = first[::-1]
            second = list(d2["geometry"])
            if second[0] != node and second[-1] != node:
                second = second[::-1]
            merged = first + (second[1:] if second and second[0] == node else second)
            length = d1["length"] + d2["length"]
            road_class = d1["road_class"]
            if ROAD_SPEEDS.get(d2["road_class"], 0) > ROAD_SPEEDS.get(road_class, 0):
                road_class = d2["road_class"]
            graph.remove_node(node)
            if graph.has_edge(n1, n2) and graph[n1][n2]["length"] <= length:
                changed = True
                continue
            graph.add_edge(n1, n2, length=length, road_class=road_class, geometry=merged)
            changed = True
    return graph


def select_junctions(graph, target, forced):
    """Step 4: most important junctions first, kept at least 300 m apart."""
    if graph.number_of_nodes() <= target:
        return set(graph.nodes())
    betweenness = nx.betweenness_centrality(graph, weight="length",
                                            k=min(300, graph.number_of_nodes()))
    score = {node: betweenness.get(node, 0.0) + 0.02 * graph.degree(node)
             for node in graph}
    ordered = sorted(graph.nodes(), key=lambda n: score[n], reverse=True)
    chosen = [node for node in forced if node in graph]
    for node in ordered:
        if len(chosen) >= target:
            break
        if node in chosen:
            continue
        if all(haversine(*node, *other) >= MIN_SEPARATION_M for other in chosen):
            chosen.append(node)
    if len(chosen) < target:
        for node in ordered:
            if len(chosen) >= target:
                break
            if node not in chosen:
                chosen.append(node)
    return set(chosen)


def build_simplified(graph, keep, directness=1.25):
    """Step 5: connect kept junctions only along roads that actually run between them.

    A pair of kept junctions becomes one road when the shortest path between
    them in the full junction graph is close to the straight-line distance
    (the ``directness`` factor).  That keeps the real street geometry and drops
    the "go around the block" connections, which would otherwise turn 50
    junctions into a near-complete graph.
    """
    keep = set(keep)
    simple = nx.Graph()
    for node in keep:
        simple.add_node(node)

    for source in keep:
        distances = {source: 0.0}
        parents = {source: None}
        queue = [(0.0, source)]
        while queue:
            dist, node = heapq.heappop(queue)
            if dist > distances.get(node, math.inf) + 1e-9:
                continue
            if node in keep and node != source:
                continue  # the first kept junction ends this road
            for neighbour, data in graph[node].items():
                candidate = dist + data["length"]
                if candidate < distances.get(neighbour, math.inf) - 1e-9:
                    distances[neighbour] = candidate
                    parents[neighbour] = node
                    heapq.heappush(queue, (candidate, neighbour))
        for target_node, dist in distances.items():
            if target_node == source or target_node not in keep:
                continue
            straight = haversine(*source, *target_node)
            if straight <= 0 or dist > straight * directness:
                continue
            path = [target_node]
            while parents[path[-1]] is not None:
                path.append(parents[path[-1]])
            path.reverse()
            geometry = []
            for a, b in zip(path, path[1:]):
                segment = graph[a][b]["geometry"]
                if segment[0] != a and segment[-1] != a:
                    segment = segment[::-1]
                geometry.extend(segment if not geometry else segment[1:])
            road_class = max((graph[a][b]["road_class"] for a, b in zip(path, path[1:])),
                             key=lambda c: ROAD_SPEEDS.get(c, 0))
            if simple.has_edge(source, target_node) and simple[source][target_node]["length"] <= dist:
                continue
            simple.add_edge(source, target_node, length=dist, geometry=geometry,
                            road_class=road_class)
    return simple


def break_cycles(simple, edge_max):
    """Drop the longest road on each cycle until the edge budget is met.

    The graph stays connected (only non-bridge edges are removed) and keeps a
    few loops, which the detour scenarios need.
    """
    simple = simple.copy()
    while simple.number_of_edges() > edge_max:
        bridges = {frozenset((u, v)) for u, v in nx.bridges(simple)}
        candidates = [(data["length"], u, v) for u, v, data in simple.edges(data=True)
                      if frozenset((u, v)) not in bridges]
        if not candidates:
            break
        _, u, v = max(candidates)
        simple.remove_edge(u, v)
    return simple


def prune(simple, target_max, edge_max):
    simple = largest_component(simple)
    while True:
        leaves = [n for n in simple.nodes() if simple.degree(n) == 1]
        if not leaves:
            break
        if simple.number_of_nodes() <= target_max and simple.number_of_edges() <= edge_max:
            break
        simple.remove_node(leaves[0])
        simple = largest_component(simple)
    return simple


# ------------------------------------------------------------------- output
def to_canvas(graph):
    lats = [n[0] for n in graph.nodes()]
    lons = [n[1] for n in graph.nodes()]
    lat0, lon0 = (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2
    width_m = haversine(lat0, min(lons), lat0, max(lons))
    height_m = haversine(min(lats), lon0, max(lats), lon0)
    canvas_w, canvas_h, margin = 800.0, 520.0, 34.0
    scale = min((canvas_w - 2 * margin) / width_m, (canvas_h - 2 * margin) / height_m)

    def project(lat, lon):
        east = haversine(lat0, lon0, lat0, lon) * (1 if lon >= lon0 else -1)
        north = haversine(lat0, lon0, lat, lon0) * (1 if lat >= lat0 else -1)
        return (round(canvas_w / 2 + east * scale, 1),
                round(canvas_h / 2 - north * scale, 1))

    ordered = sorted(graph.nodes(), key=lambda n: (round(-n[0], 4), round(n[1], 4)))
    node_ids = {node: f"N{index}" for index, node in enumerate(ordered)}
    return project, ordered, node_ids


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--target", type=int, default=50)
    args = parser.parse_args()

    if args.download:
        download_tiles()
    nodes, ways = read_tiles()
    print(f"read {len(nodes)} nodes and {len(ways)} ways from {CACHE}")

    raw = largest_component(raw_road_graph(nodes, ways))
    print(f"road graph: {raw.number_of_nodes()} nodes / {raw.number_of_edges()} edges")
    junctions = largest_component(contract_degree_two(raw))
    print(f"junctions: {junctions.number_of_nodes()} nodes / {junctions.number_of_edges()} edges")

    forced = []
    for spec in HOSPITALS + LANDMARKS + [AMBULANCE_STATION]:
        nearest = min(junctions.nodes(), key=lambda n: haversine(spec["lat"], spec["lon"], *n))
        forced.append(nearest)
    forced = list(dict.fromkeys(forced))

    keep = select_junctions(junctions, args.target, forced)
    print(f"selected {len(keep)} junctions")
    simple = build_simplified(junctions, keep)
    simple = break_cycles(simple, edge_max=84)
    simple = prune(simple, target_max=60, edge_max=84)
    print(f"simplified: {simple.number_of_nodes()} nodes / {simple.number_of_edges()} edges")

    project, ordered, node_ids = to_canvas(simple)

    def snap(lat, lon):
        node = min(simple.nodes(), key=lambda n: haversine(lat, lon, *n))
        return node_ids[node], round(haversine(lat, lon, *node))

    landmarks_out = []
    for spec in LANDMARKS:
        node_id, offset = snap(spec["lat"], spec["lon"])
        landmarks_out.append({**spec, "node_id": node_id, "snap_offset_m": offset})

    nodes_out = []
    for node in ordered:
        x, y = project(*node)
        nearest_landmark = min(landmarks_out,
                               key=lambda lm: haversine(node[0], node[1], lm["lat"], lm["lon"]))
        nodes_out.append({
            "id": node_ids[node],
            "lat": round(node[0], 6),
            "lon": round(node[1], 6),
            "x": x, "y": y,
            "nearest_landmark": nearest_landmark["name_en"],
        })

    edges_out = []
    for a, b, data in simple.edges(data=True):
        geometry = [project(*pt) for pt in data["geometry"]]
        speed = ROAD_SPEEDS.get(data["road_class"], 25.0)
        base_time = max(0.4, round(data["length"] / 1000.0 / speed * 60.0, 2))
        edges_out.append({
            "u": node_ids[a], "v": node_ids[b],
            "length_m": round(data["length"]),
            "road_class": data["road_class"],
            "base_time": base_time,
            "geometry": [[round(x, 1), round(y, 1)] for x, y in geometry],
        })

    hospitals_out = []
    for spec in HOSPITALS:
        node_id, offset = snap(spec["lat"], spec["lon"])
        hospitals_out.append({**spec, "node_id": node_id, "snap_offset_m": offset})

    station_node, station_offset = snap(AMBULANCE_STATION["lat"], AMBULANCE_STATION["lon"])

    payload = {
        "meta": {
            "name": "Mansoura university-hospital district",
            "city_ar": "المنصورة",
            "source": "OpenStreetMap contributors",
            "license": "ODbL 1.0",
            "source_url": "https://www.openstreetmap.org/copyright",
            "bbox": {"south": BBOX[0], "west": BBOX[1], "north": BBOX[2], "east": BBOX[3]},
            "built_at": time.strftime("%Y-%m-%d"),
            "node_count": len(nodes_out),
            "edge_count": len(edges_out),
            "data_disclaimer": DATA_DISCLAIMER,
        },
        "ambulance_station": {"node_id": station_node, "snap_offset_m": station_offset,
                              **AMBULANCE_STATION},
        "nodes": nodes_out,
        "edges": edges_out,
        "hospitals": hospitals_out,
        "landmarks": landmarks_out,
    }
    os.makedirs(DATA, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
    print(f"wrote {OUT}: {len(nodes_out)} nodes, {len(edges_out)} edges, "
          f"{len(hospitals_out)} hospitals, {len(landmarks_out)} landmarks")


if __name__ == "__main__":
    main()
