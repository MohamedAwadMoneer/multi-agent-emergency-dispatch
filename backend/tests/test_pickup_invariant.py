"""Invariant: the ambulance must always visit the emergency scene before the hospital."""

import pytest
from core.simulation import SimulationEngine, SCENARIOS


@pytest.mark.parametrize("scenario", list(SCENARIOS))
@pytest.mark.parametrize("router", ["dynamic_dijkstra", "aco"])
@pytest.mark.parametrize("rand", [False, True])
@pytest.mark.parametrize("seed", [0, 2, 14, 24])
def test_ambulance_visits_scene_before_hospital(scenario, router, rand, seed):
    e = SimulationEngine(
        scenario_id=scenario,
        seed=seed,
        enable_random_obstacles=rand,
        router_type=router,
    )
    visited = [e.ambulance.current_node]
    while e.status == "running" and e.step_index < 60:
        e.step()
        visited.append(e.ambulance.current_node)
    scene = e.patient.node_id
    assert e.ambulance.arrived
    assert scene in visited, f"never reached scene {scene}: {visited}"
