"""End-to-end v2 behaviour: agents, contract net, obstacles, API."""

from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient

import main
from core.aco import ACORouter
from core.agents import AmbulanceAgent, HospitalAgent, TrafficAgent
from core.baseline import StaticDijkstraBaseline
from core.environment import CityEnvironment
from core.fipa_acl import MessageBus
from core.models import (AMBULANCE_ID, FIPA_FIELDS, EmergencyModel, PatientInput,
                         Performative, Priority, Specialty, TRIAGE_AGENT_ID)
from core.obstacles import SeededRandomObstacleGenerator
from core.simulation import SCENARIOS, SimulationEngine
from core.triage import TriageAgent, triage_patient


@pytest.fixture()
def env():
    return CityEnvironment(seed=42)


def test_utility_prefers_the_pediatric_hospital_for_a_child(env):
    bus = MessageBus()
    hospitals = [HospitalAgent(h, bus) for h in env.hospitals.values()]
    ambulance = AmbulanceAgent(bus, env, ACORouter(env), start_node=env.station_node,
                              hospital_agents=hospitals)
    patient = PatientInput(node_id="N13", case_text="مش بيتنفس", age=6)
    result = triage_patient(patient)
    emergency = EmergencyModel(node="N13", specialty=result.specialty,
                              priority=result.priority, age=patient.age,
                              triage=result)
    ambulance.dispatch(emergency, 0, "c-1")
    assert ambulance.utility_table
    row = next(r for r in ambulance.utility_table if r["is_pediatric"])
    assert row["pediatric_bonus"] > 0
    assert ambulance.intentions["selected_hospital_id"] == row["hospital_id"]


def test_pediatric_hospital_refuses_an_adult_case(env):
    bus = MessageBus()
    hospital = next(h for h in env.hospitals.values() if h.is_pediatric)
    agent = HospitalAgent(hospital, bus)
    agent._handle_cfp(type("M", (), {
        "content": {"specialty": "ICU", "age": 72},
        "sender": AMBULANCE_ID, "conversation_id": "c", "step": 0,
    })())
    assert agent.refusals == 1
    assert bus.log[-1].performative == Performative.REFUSE
    assert bus.log[-1].content["reason"] == "pediatric_facility_adult_case"


def test_contract_net_reserves_a_bed(env):
    engine = SimulationEngine(scenario_id="rush_hour", seed=42)
    chosen = engine.ambulance.intentions["selected_hospital_id"]
    assert chosen in engine.env.hospitals
    assert engine.env.hospitals[chosen].available_beds < engine.env.hospitals[chosen].max_beds


def test_triage_request_flows_through_the_bus():
    engine = SimulationEngine(scenario_id="road_closure", seed=42)
    senders = [m.sender for m in engine.bus.log]
    assert TRIAGE_AGENT_ID in senders
    request = next(m for m in engine.bus.log if m.sender == TRIAGE_AGENT_ID)
    assert request.performative == Performative.REQUEST
    assert request.content["case"]["age"] == 24
    accepted = [m for m in engine.bus.log
                if m.performative == Performative.INFORM and m.content.get("accepted")]
    assert accepted and accepted[0].receiver == TRIAGE_AGENT_ID


def test_every_fipa_message_has_the_seven_fields():
    engine = SimulationEngine(scenario_id="rush_hour", seed=42)
    for message in engine.bus.log:
        for field in FIPA_FIELDS:
            assert getattr(message, field) not in (None, "")


def test_operator_override_is_written_to_the_fipa_log():
    engine = SimulationEngine(scenario_id="rush_hour", seed=42,
                              priority_override="MEDIUM", override_reason="operator judgement")
    overrides = [m for m in engine.bus.log
                 if m.content.get("event") == "priority_override"]
    assert len(overrides) == 1
    assert overrides[0].sender == "Operator"
    assert overrides[0].content["previous"] == "CRITICAL"
    assert overrides[0].content["updated"] == "MEDIUM"
    assert engine.ambulance.emergency.priority == Priority.MEDIUM
    assert engine.ambulance.emergency.operator_override


def test_aco_never_routes_through_a_closed_road(env):
    start, goal = env.station_node, "N20"
    path, _ = env.dijkstra(start, goal)
    u, v = path[0], path[1]
    env.close_road(u, v)
    result = ACORouter(env, seed=3).find_route(start, goal)
    if result.path:
        assert math.isfinite(result.cost)
        for a, b in zip(result.path, result.path[1:]):
            assert not env.is_closed(a, b)


def test_seeded_obstacles_are_reproducible():
    first = SeededRandomObstacleGenerator(CityEnvironment(seed=5), 5)
    second = SeededRandomObstacleGenerator(CityEnvironment(seed=5), 5)
    assert first.plan == second.plan


def test_obstacle_generator_never_strands_the_ambulance(env):
    for seed in range(1, 25):
        generator = SeededRandomObstacleGenerator(env, seed)
        route, _ = env.dijkstra(env.station_node, "N31")
        target = "N31"
        event = generator.event_for_step(generator.steps[0], route, target, "H1",
                                         source=env.station_node)
        if event and event.kind == "road_closed":
            env.close_road(*event.edge)
            path, cost = env.dijkstra(env.station_node, target)
            assert math.isfinite(cost)
            env.open_road(*event.edge)


@pytest.mark.parametrize("scenario_id", list(SCENARIOS))
def test_each_scenario_reaches_a_hospital_with_a_bed(scenario_id):
    engine = SimulationEngine(scenario_id=scenario_id, seed=42)
    result = engine.run_to_end()
    metrics = result["metrics"]
    assert result["status"] == "arrived"
    assert metrics["aco_valid"]
    assert metrics["aco_total_min"] > 0
    assert engine.env.hospitals[metrics["aco_hospital"]].available_beds >= 0


def test_the_baseline_is_measured_even_after_the_ambulance_arrives():
    engine = SimulationEngine(scenario_id="hospital_full", seed=42)
    engine.run_to_end()
    metrics = engine.metrics()
    assert metrics["dijkstra_total_min"] is not None
    assert metrics["dijkstra_total_min"] > 0


def test_state_snapshot_has_everything_the_dashboard_needs():
    engine = SimulationEngine(scenario_id="rush_hour", seed=11,
                              enable_random_obstacles=True)
    state = engine.snapshot()
    for key in ("graph", "triage", "patient", "bdi", "utility_table", "metrics",
                "fipa_log", "obstacles", "routes"):
        assert key in state
    assert state["graph"]["meta"]["license"] == "ODbL 1.0"
    assert state["obstacles"]["plan"]


def test_api_map_triage_and_init():
    client = TestClient(main.app)
    map_payload = client.get("/api/map").json()
    assert len(map_payload["nodes"]) >= 45
    assert len(map_payload["hospitals"]) == 5
    triage = client.post("/api/sim/triage",
                         json={"case_text": "مش بيتنفس", "age": 72}).json()
    assert triage["triage"]["specialty"] == "ICU"
    init = client.post("/api/sim/init",
                       json={"scenario_id": "road_closure", "seed": 9,
                             "enable_random_obstacles": True}).json()
    assert init["state"]["seed"] == 9
    assert client.post("/api/sim/step").json()["state"]["step"] == 1


def test_triage_preview_matches_the_dispatched_state():
    """The patient card and the BDI panel must render one triage result."""
    client = TestClient(main.app)
    payload = {"case_text": "مش بيتنفس", "age": 72, "bleeding": False,
               "unconscious": False, "node_id": "N13"}
    preview = client.post("/api/sim/triage", json=payload).json()["triage"]
    init = client.post("/api/sim/init", json={
        "seed": 5,
        "patient": {"node_id": "N13", "case_text": "مش بيتنفس", "age": 72},
    }).json()
    state = init["state"]["triage"]
    for key in ("specialty", "priority", "rationale", "age_effect", "matched_keywords"):
        assert preview[key] == state[key]
