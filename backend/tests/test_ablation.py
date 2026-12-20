"""Tests for DynamicDijkstra, DynamicDijkstraRouter, 4-way ablation, and statistics."""

from __future__ import annotations

import pytest

from core.baseline import DynamicDijkstra, DynamicDijkstraRouter, StaticDijkstraBaseline
from core.environment import CityEnvironment
from core.obstacles import detour_exists
from core.simulation import ABLATION_CONFIGS, SimulationEngine, run_ablation_config
from run_experiments import run_ablation_suite, summarize_ablation, summarize_metric, t_critical_95


def test_dynamic_dijkstra_replans_around_road_closure():
    env_dyn = CityEnvironment(seed=42)
    env_stat = CityEnvironment(seed=42)

    dyn = DynamicDijkstra(env_dyn)
    stat = StaticDijkstraBaseline(env_stat)

    dyn_run = dyn.plan(env_dyn.station_node, "N22")
    stat_run = stat.plan(env_stat.station_node, "N22")

    # Find an edge on the initial route that has a valid detour and close it.
    closed_edge = None
    for u, v in zip(dyn_run.route[1:], dyn_run.route[2:]):
        if detour_exists(env_dyn, u, v, env_dyn.station_node, "N22"):
            closed_edge = (u, v)
            break
    assert closed_edge is not None

    env_dyn.close_road(*closed_edge)
    env_stat.close_road(*closed_edge)

    for _ in range(100):
        if dyn_run.arrived or dyn_run.stuck:
            break
        dyn.step(dyn_run)

    for _ in range(100):
        if stat_run.arrived or stat_run.stuck:
            break
        stat.step(stat_run)

    assert dyn_run.arrived is True
    assert dyn_run.stuck is False
    assert dyn_run.reroutes >= 1
    assert dyn_run.compute_calls > 0
    assert dyn_run.avg_compute_ms >= 0.0

    # Static Dijkstra cannot replan around the closed road.
    assert stat_run.stuck is True
    assert stat_run.arrived is False


def test_dynamic_dijkstra_router_works_with_contract_net():
    engine = SimulationEngine(
        scenario_id="hospital_full",
        seed=42,
        router_type="dynamic_dijkstra",
    )
    assert isinstance(engine.router, DynamicDijkstraRouter)
    result = engine.run_to_end()
    assert result["status"] == "arrived"
    assert result["metrics"]["aco_valid"] is True
    assert engine.router.compute_calls > 0
    assert engine.router.avg_compute_ms >= 0.0


def test_ablation_road_closure_isolates_dynamic_routing():
    results = {
        cid: run_ablation_config(cid, "road_closure", seed=0, enable_random_obstacles=False)
        for cid, _ in ABLATION_CONFIGS
    }
    assert results["static_dijkstra_nearest"]["stuck"] is True
    assert results["static_dijkstra_nearest"]["arrived"] is False

    for cid in ("dynamic_dijkstra_nearest", "contract_net_dynamic_dijkstra", "contract_net_aco"):
        assert results[cid]["arrived"] is True, f"{cid} failed to arrive: {results[cid]}"
        assert results[cid]["valid"] is True, f"{cid} invalid arrival: {results[cid]}"


def test_ablation_hospital_full_isolates_contract_net_gain():
    results = {
        cid: run_ablation_config(cid, "hospital_full", seed=0, enable_random_obstacles=False)
        for cid, _ in ABLATION_CONFIGS
    }
    # Without Contract Net, both static and dynamic Dijkstra drive to the full hospital.
    assert results["static_dijkstra_nearest"]["valid"] is False
    assert results["dynamic_dijkstra_nearest"]["valid"] is False

    # With Contract Net, both Dynamic Dijkstra and ACO switch to a hospital with beds.
    assert results["contract_net_dynamic_dijkstra"]["valid"] is True
    assert results["contract_net_aco"]["valid"] is True


def test_ablation_suite_and_statistics_summary():
    assert t_critical_95(30) == pytest.approx(2.045, abs=1e-6)

    stats = summarize_metric([10.0, 12.0, 14.0])
    assert stats["mean"] == 12.0
    assert stats["min"] == 10.0
    assert stats["max"] == 14.0
    assert stats["std"] == 2.0
    assert stats["ci95_low"] < stats["mean"] < stats["ci95_high"]

    rows = run_ablation_suite(
        scenarios=("rush_hour",),
        seeds=(0, 1, 2),
        obstacle_modes=(False,),
    )
    assert len(rows) == 3 * len(ABLATION_CONFIGS)

    summary = summarize_ablation(
        rows,
        scenarios=("rush_hour",),
        obstacle_modes=(False,),
    )
    assert "rush_hour" in summary
    for cid, _ in ABLATION_CONFIGS:
        entry = summary["rush_hour"][cid]
        assert entry["runs"] == 3
        assert entry["avg_compute_ms"] is not None
        assert entry["travel_time_min"]["mean"] is not None


def test_contract_net_round2_rebid_on_unreachable_hospital():
    """Closing all roads to the assigned hospital triggers Round 2 CFP instead of stuck."""
    engine = SimulationEngine(
        scenario_id="road_closure",
        seed=42,
        router_type="dynamic_dijkstra",
    )
    # Drive until the ambulance reaches the emergency and switches to to_hospital.
    for _ in range(20):
        if engine.ambulance.phase == "to_hospital":
            break
        engine.step()
    assert engine.ambulance.phase == "to_hospital"

    original_hosp = engine.ambulance.intentions["selected_hospital_id"]
    original_node = engine.ambulance.intentions["selected_hospital_node"]
    assert original_hosp and original_node

    # Isolate the assigned hospital completely by closing every incident edge.
    for neighbor in list(engine.env.graph.neighbors(original_node)):
        engine.traffic.close_road(
            original_node, neighbor, engine.step_index, engine.conversation_id,
            reason="Hospital access cut off",
        )
    engine._deliver_to_ambulance()

    # Step to completion: Round 2 CFP should select another reachable hospital.
    result = engine.run_to_end()
    assert result["status"] == "arrived"
    assert engine.ambulance.stuck is False
    assert engine.ambulance.intentions["selected_hospital_id"] != original_hosp

    round2_cfps = [
        m for m in engine.bus.log
        if m.performative.value == "query" and m.content.get("round") == 2
        and m.content.get("reason") == "hospital_unreachable"
    ]
    assert len(round2_cfps) >= 1


def test_dynamic_dijkstra_alert_reports_actual_router_name():
    """Reroute alerts must report 'Dynamic Dijkstra', never hardcoded 'ACO'."""
    engine = SimulationEngine(
        scenario_id="road_closure",
        seed=42,
        router_type="dynamic_dijkstra",
    )
    engine.run_to_end()
    reroute_alerts = [a["message"] for a in engine.ambulance.alerts if a["type"] == "reroute"]
    assert reroute_alerts
    assert any("Dynamic Dijkstra" in msg for msg in reroute_alerts)
    assert all("ACO" not in msg for msg in reroute_alerts)


def test_router_independent_obstacle_schedule_matches_across_configs():
    """Pre-generated obstacle schedule is identical regardless of router/ambulance state."""
    from core.obstacles import SeededRandomObstacleGenerator

    env1 = CityEnvironment(seed=7)
    env2 = CityEnvironment(seed=7)
    gen1 = SeededRandomObstacleGenerator(env1, seed=7, emergency_node="N31")
    gen2 = SeededRandomObstacleGenerator(env2, seed=7, emergency_node="N31")
    assert gen1.plan == gen2.plan
    for step in gen1.steps:
        e1 = gen1.event_for_step(step, route=["N27", "N31"], target="N31", selected_hospital="H1")
        e2 = gen2.event_for_step(step, route=["N13", "N22"], target="N22", selected_hospital="H4")
        assert e1.as_dict() == e2.as_dict()

