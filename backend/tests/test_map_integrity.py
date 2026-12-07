"""The map snapshot is the foundation: check it before anything else."""

from __future__ import annotations

import json
import os

import networkx as nx

from core.environment import MAP_PATH, CityEnvironment

SPEC_NODE_RANGE = (45, 55)
SPEC_EDGE_RANGE = (65, 85)


def load_raw():
    with open(MAP_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def test_snapshot_has_the_expected_size_and_licence():
    raw = load_raw()
    assert SPEC_NODE_RANGE[0] <= len(raw["nodes"]) <= SPEC_NODE_RANGE[1]
    assert SPEC_EDGE_RANGE[0] <= len(raw["edges"]) <= SPEC_EDGE_RANGE[1]
    assert raw["meta"]["license"] == "ODbL 1.0"
    assert "OpenStreetMap" in raw["meta"]["source"]
    assert raw["meta"]["data_disclaimer"]


def test_graph_is_connected_and_edges_carry_real_geometry():
    env = CityEnvironment()
    assert nx.is_connected(env.graph)
    for u, v, data in env.graph.edges(data=True):
        assert data["base_time"] > 0
        assert data["length_m"] and data["length_m"] > 0
        assert data["geometry"] and len(data["geometry"]) >= 2
        assert data["road_class"]


def test_five_hospitals_and_one_pediatric_site_sit_on_nodes():
    env = CityEnvironment()
    assert len(env.hospitals) == 5
    pediatric = [h for h in env.hospitals.values() if h.is_pediatric]
    assert len(pediatric) == 1
    for hospital in env.hospitals.values():
        assert hospital.node in env.nodes_by_id
        assert env.nodes_by_id[hospital.node].is_hospital
        assert hospital.available_beds <= hospital.max_beds
        assert hospital.name_ar


def test_six_landmarks_and_the_station_are_on_the_graph():
    env = CityEnvironment()
    assert len(env.landmarks) == 6
    assert env.station_node in env.nodes_by_id
    for landmark in env.landmarks:
        assert landmark.node in env.nodes_by_id


def test_every_hospital_is_reachable_from_the_station():
    env = CityEnvironment()
    for hospital in env.hospitals.values():
        path, cost = env.dijkstra(env.station_node, hospital.node)
        assert path and cost > 0
        assert path[-1] == hospital.node
