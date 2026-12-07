"""SimulationEngine: the step-by-step control room loop (v2).

One ``step()`` advances the world by one tick: seeded random obstacles fire, the
ambulance moves one node, and the shadow Static Dijkstra baseline moves one node
along its frozen route.  Every metric is recomputed from those two runs, so the
ACO vs Dijkstra comparison is measured on identical road conditions.

What changed in v2
------------------
* The city is the real Mansoura snapshot (``backend/data/mansoura_map.json``),
  not a hand-drawn grid.
* Every run starts with a patient: Arabic case text, age and the two flags.
  ``TriageAgent`` turns that into specialty and priority, and the whole chain
  (triage -> contract net -> route) is visible in the FIPA log.
* Obstacles can be drawn from a seed instead of a script: the same seed always
  replays the same run, which is what makes the benchmark honest.
* The operator's manual priority override is written into the FIPA log as an
  ``inform`` from ``Operator`` to the ambulance, so the human decision is part
  of the audit trail.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from .aco import ACORouter
from .agents import AmbulanceAgent, HospitalAgent, TrafficAgent
from .baseline import BaselineRun, StaticDijkstraBaseline
from .environment import CityEnvironment
from .fipa_acl import MessageBus
from .models import (
    AMBULANCE_ID,
    EmergencyModel,
    PatientInput,
    Priority,
    Specialty,
    TRIAGE_AGENT_ID,
)
from .obstacles import (
    HOSPITAL_FULL,
    ROAD_CLOSED,
    TRAFFIC_SPIKE,
    SeededRandomObstacleGenerator,
    detour_exists,
    describe as describe_obstacle,
)
from .triage import TriageAgent, operator_override_message, triage_patient

MAX_STEPS = 200
DEFAULT_SEED = 42
RUSH_HOUR_LEVEL = 3.5


# --------------------------------------------------------------------------
# The three demo scenarios, on the real Mansoura map.
# Nodes are landmarks so the description means something to a reader:
#   N22 = Mansoura Stadium, N31 = El Gomhoria street (town centre),
#   N13 = Mansoura University main gate.
# --------------------------------------------------------------------------
SCENARIOS: Dict[str, Dict[str, Any]] = {
    "road_closure": {
        "id": "road_closure",
        "name": "Scenario 1: Sudden Road Closure",
        "description": "A road on the ambulance's active route closes at step 2.",
        "patient": {
            "node_id": "N22",
            "case_text": "حادث دراجة نارية، نزيف شديد ومش قادر يتحرك",
            "age": 24,
            "bleeding": True,
            "unconscious": False,
        },
        "events": [{"step": 1, "type": "close_route_edge", "reason": "Major Accident"}],
    },
    "hospital_full": {
        "id": "hospital_full",
        "name": "Scenario 2: Hospital Full Mid-Route",
        "description": "The chosen hospital drops to 0 beds while the ambulance is en route.",
        "patient": {
            "node_id": "N31",
            "case_text": "ألم شديد في الصدر وضيق في التنفس",
            "age": 58,
            "bleeding": False,
            "unconscious": False,
        },
        "events": [{"step": 2, "type": "hospital_full", "reason": "All beds occupied"}],
    },
    "rush_hour": {
        "id": "rush_hour",
        "name": "Scenario 3: Rush Hour Traffic Spike",
        "description": "The roads the ambulance is using jump to 3.5x congestion at step 1.",
        "patient": {
            "node_id": "N13",
            "case_text": "مش بيتنفس وكحة شديدة",
            "age": 72,
            "bleeding": False,
            "unconscious": False,
        },
        "events": [{"step": 1, "type": "traffic_spike", "level": RUSH_HOUR_LEVEL,
                    "reason": "Rush hour"}],
    },
}

DEFAULT_PATIENT = {
    "node_id": "N22",
    "case_text": "",
    "age": 30,
    "bleeding": False,
    "unconscious": False,
}


class SimulationEngine:
    """One simulation session: environment, agents, baseline and metrics."""

    def __init__(
        self,
        scenario_id: Optional[str] = None,
        emergency_node: Optional[str] = None,
        specialty: Optional[str] = None,
        priority: Optional[str] = None,
        seed: int = DEFAULT_SEED,
        enable_random_obstacles: bool = False,
        patient: Optional[PatientInput] = None,
        priority_override: Optional[str] = None,
        override_reason: str = "",
    ) -> None:
        self.seed = seed
        self.reset(
            scenario_id=scenario_id,
            emergency_node=emergency_node,
            specialty=specialty,
            priority=priority,
            seed=seed,
            enable_random_obstacles=enable_random_obstacles,
            patient=patient,
            priority_override=priority_override,
            override_reason=override_reason,
        )

    # ------------------------------------------------------------------ setup
    def reset(
        self,
        scenario_id: Optional[str] = None,
        emergency_node: Optional[str] = None,
        specialty: Optional[str] = None,
        priority: Optional[str] = None,
        seed: Optional[int] = None,
        enable_random_obstacles: bool = False,
        patient: Optional[PatientInput] = None,
        priority_override: Optional[str] = None,
        override_reason: str = "",
    ) -> None:
        if seed is not None:
            self.seed = int(seed)
        scenario = SCENARIOS.get(scenario_id) if scenario_id else None
        self.scenario_id = scenario["id"] if scenario else None
        self.scenario_info = (
            {"id": scenario["id"], "name": scenario["name"],
             "description": scenario["description"]}
            if scenario else {"id": "custom", "name": "Custom emergency",
                              "description": "Operator-defined emergency"}
        )

        # ---- the patient (triage input)
        base = dict(scenario["patient"]) if scenario else dict(DEFAULT_PATIENT)
        if patient is not None:
            base = patient.model_dump()
        if emergency_node:
            base["node_id"] = emergency_node
        self.patient = PatientInput(**base)

        # ---- the world
        self.env = CityEnvironment(seed=self.seed)
        self.bus = MessageBus()
        self.router = ACORouter(self.env, seed=self.seed + 1)
        self.baseline = StaticDijkstraBaseline(self.env)

        self.traffic = TrafficAgent(self.bus, self.env, self.router)
        self.triage_agent = TriageAgent(self.bus)
        self.hospital_agents: List[HospitalAgent] = [
            HospitalAgent(hospital, self.bus) for hospital in self.env.hospitals.values()
        ]
        self.ambulance = AmbulanceAgent(
            self.bus, self.env, self.router, start_node=self.env.station_node,
            hospital_agents=self.hospital_agents,
        )

        self.conversation_id = "emerg-101"
        self.step_index = 0
        self.status = "running"
        self._events: List[Dict[str, Any]] = list(scenario["events"]) if scenario else []
        self._log_cursor = 0
        self._alert_cursor = 0

        # ---- triage -> ambulance -> contract net, all through the message bus
        triage_result = triage_patient(self.patient)
        if specialty:
            triage_result.specialty = Specialty(specialty)
        if priority:
            triage_result.priority = Priority(priority)
        emergency = EmergencyModel(
            node=self.patient.node_id,
            specialty=triage_result.specialty,
            priority=triage_result.priority,
            age=self.patient.age,
            bleeding=self.patient.bleeding,
            unconscious=self.patient.unconscious,
            triage=triage_result,
        )
        self.emergency = emergency
        self.triage_result = triage_result

        self.triage_agent.dispatch_case(
            self.patient, self.step_index, self.conversation_id, emergency
        )
        for message in self.bus.deliver(AMBULANCE_ID):
            self.ambulance.on_message(message)
        for message in self.bus.deliver(TRIAGE_AGENT_ID):
            self.triage_agent.on_message(message)

        # ---- the operator's manual override is an auditable FIPA event
        self.override = None
        if priority_override and Priority(priority_override) != triage_result.priority:
            override_msg = operator_override_message(
                triage_result.priority, Priority(priority_override),
                self.step_index, self.conversation_id, reason=override_reason,
            )
            self.bus.send(override_msg)
            self.override = {
                "previous": triage_result.priority.value,
                "updated": Priority(priority_override).value,
                "reason": override_reason,
            }
            for message in self.bus.deliver(AMBULANCE_ID):
                self.ambulance.on_message(message)

        # ---- seeded obstacles (drawn up front so the plan is reproducible)
        self.obstacles: Optional[SeededRandomObstacleGenerator] = (
            SeededRandomObstacleGenerator(self.env, self.seed)
            if enable_random_obstacles else None
        )
        self.fired_obstacles: List[Dict[str, Any]] = []

        # ---- the static baseline plans once, right now, and never again
        self.baseline_run: BaselineRun = self.baseline.plan(
            self.env.station_node, self.emergency.node,
            hospital_id=self.ambulance.intentions.get("selected_hospital_id"),
        )
        self._log_cursor = len(self.bus.log)

    # ----------------------------------------------------------------- events
    def _target_node(self) -> Optional[str]:
        if self.ambulance.phase == "to_emergency":
            return self.emergency.node
        return self.ambulance.intentions.get("selected_hospital_node")

    def _fire_events(self, step: int) -> None:
        # Scripted events of the named scenario.
        for event in [e for e in self._events if e["step"] == step]:
            kind = event["type"]
            if kind == "close_route_edge":
                self._close_active_route_edge(step, event.get("reason", "Major Accident"))
            elif kind == "hospital_full":
                self._empty_selected_hospital(step, event.get("reason", "All beds occupied"))
            elif kind == "traffic_spike":
                self._spike_active_route(step, float(event.get("level", RUSH_HOUR_LEVEL)),
                                         event.get("reason", "Rush hour"))
        self._events = [e for e in self._events if e["step"] != step]

        # Seeded random obstacles.
        if self.obstacles is None:
            return
        event = self.obstacles.event_for_step(
            step,
            route=self.ambulance.active_route,
            target=self._target_node(),
            selected_hospital=self.ambulance.intentions.get("selected_hospital_id"),
            source=self.ambulance.current_node,
        )
        if event is None:
            return
        if event.kind == ROAD_CLOSED and event.edge:
            self.traffic.close_road(event.edge[0], event.edge[1], step,
                                    self.conversation_id, reason=event.reason)
            self._deliver_to_ambulance()
        elif event.kind == TRAFFIC_SPIKE:
            for u, v in event.edges:
                self.traffic.set_traffic(u, v, float(event.level or RUSH_HOUR_LEVEL),
                                         step, self.conversation_id, reason=event.reason)
            self._deliver_to_ambulance()
        elif event.kind == HOSPITAL_FULL and event.hospital_id:
            self._empty_hospital(event.hospital_id, step, event.reason)
        self.fired_obstacles.append({**event.as_dict(),
                                     "text": describe_obstacle(event)})

    def _close_active_route_edge(self, step: int, reason: str) -> None:
        """Close a road ahead of the ambulance - but only one with a way round.

        The demo has to show a reroute, not a dead end, so candidate roads are
        tried in order and the first one that leaves the ambulance a detour is
        closed.  If every road ahead is a bridge with no alternative, the
        scenario degrades to a traffic spike and says so in the alert strip.
        """
        route = self.ambulance.active_route
        if len(route) < 2:
            return
        target = self._target_node() or route[-1]
        candidates = list(zip(route, route[1:]))
        # Never close the road under the wheels, and prefer a road further ahead.
        ordered = candidates[1:] + candidates[:1]
        for u, v in ordered:
            if self.env.is_closed(u, v):
                continue
            if detour_exists(self.env, u, v, self.ambulance.current_node, target):
                self.traffic.close_road(u, v, step, self.conversation_id, reason=reason)
                self._deliver_to_ambulance()
                return
        self._spike_active_route(step, RUSH_HOUR_LEVEL,
                                 "no detour on the active route")

    def _empty_hospital(self, hospital_id: str, step: int, reason: str) -> None:
        if hospital_id not in self.env.hospitals:
            return
        self.env.update_hospital_beds(hospital_id, 0)
        for agent in self.hospital_agents:
            if agent.hospital.id == hospital_id:
                agent.capacity_full_inform(step, self.conversation_id)
        self._deliver_to_ambulance()

    def _empty_selected_hospital(self, step: int, reason: str) -> None:
        hospital_id = self.ambulance.intentions.get("selected_hospital_id")
        if hospital_id:
            self._empty_hospital(hospital_id, step, reason)

    def _spike_active_route(self, step: int, level: float, reason: str) -> None:
        edges = list(zip(self.ambulance.active_route, self.ambulance.active_route[1:]))
        for u, v in edges:
            if self.env.has_edge(u, v) and not self.env.is_closed(u, v):
                self.traffic.set_traffic(u, v, level, step, self.conversation_id,
                                         reason=reason)
        self._deliver_to_ambulance()

    def _deliver_to_ambulance(self) -> None:
        for message in self.bus.deliver(AMBULANCE_ID):
            self.ambulance.on_message(message)

    # ------------------------------------------------------------- manual API
    def apply_road_event(self, u: str, v: str, is_closed: Optional[bool] = None,
                         traffic_level: Optional[float] = None) -> Dict[str, Any]:
        if not self.env.graph.has_edge(u, v):
            raise ValueError(f"no road between {u} and {v}")
        before = len(self.bus.log)
        if is_closed is not None:
            if is_closed:
                self.traffic.close_road(u, v, self.step_index, self.conversation_id)
            else:
                self.traffic.open_road(u, v, self.step_index, self.conversation_id)
        if traffic_level is not None:
            self.traffic.set_traffic(u, v, float(traffic_level), self.step_index,
                                     self.conversation_id)
        self._deliver_to_ambulance()
        return {
            "updated_edge": {"u": u, "v": v,
                             "is_closed": self.env.is_closed(u, v),
                             "traffic_level": self.env.traffic_level(u, v)},
            "re_routed": self.ambulance.route_changed,
            "alerts": self.ambulance.alerts[self._alert_cursor:],
            "new_messages": self.bus.log_rows(before),
            "state": self.snapshot(),
        }

    def apply_hospital_event(self, hospital_id: str, available_beds: int) -> Dict[str, Any]:
        if hospital_id not in self.env.hospitals:
            raise ValueError(f"unknown hospital {hospital_id}")
        before = len(self.bus.log)
        self.env.update_hospital_beds(hospital_id, available_beds)
        for agent in self.hospital_agents:
            if agent.hospital.id == hospital_id:
                agent.capacity_full_inform(self.step_index, self.conversation_id)
        self._deliver_to_ambulance()
        return {
            "updated_hospital": self.env.hospitals[hospital_id].model().model_dump(),
            "re_assigned": self.ambulance.intentions.get("selected_hospital_id"),
            "alerts": self.ambulance.alerts[self._alert_cursor:],
            "new_messages": self.bus.log_rows(before),
            "state": self.snapshot(),
        }

    # ------------------------------------------------------------------- step
    def step(self) -> Dict[str, Any]:
        if self.status != "running":
            return {"state": self.snapshot(), "alerts": [], "new_messages": [],
                    "route_changed": False}

        log_before = len(self.bus.log)
        alert_before = len(self.ambulance.alerts)
        self.ambulance.route_changed = False

        self._fire_events(self.step_index)
        self.ambulance.step(self.step_index)
        self.baseline.step(self.baseline_run)
        self.step_index += 1

        if self.ambulance.arrived:
            self.status = "arrived"
            # Let the shadow baseline finish under the same frozen road state,
            # so "did Dijkstra arrive?" is measured, not cut short by the ACO
            # ambulance getting there first.
            self._settle_baseline()
        elif self.ambulance.stuck:
            self.status = "stuck"
        elif self.step_index >= MAX_STEPS:
            self.status = "timeout"

        self._log_cursor = len(self.bus.log)
        self._alert_cursor = len(self.ambulance.alerts)
        return {
            "state": self.snapshot(),
            "alerts": self.ambulance.alerts[alert_before:],
            "new_messages": self.bus.log_rows(log_before),
            "route_changed": self.ambulance.route_changed,
        }

    def _settle_baseline(self, max_ticks: int = 400) -> None:
        for _ in range(max_ticks):
            if self.baseline_run.arrived or self.baseline_run.stuck:
                return
            self.baseline.step(self.baseline_run)

    def run_to_end(self) -> Dict[str, Any]:
        """Step until arrival or timeout - used by the benchmark script."""
        while self.status == "running":
            self.step()
        return {"status": self.status, "metrics": self.metrics()}

    # --------------------------------------------------------------- snapshot
    def _beds(self, hospital_id: Optional[str]) -> Optional[int]:
        if hospital_id in self.env.hospitals:
            return self.env.hospitals[hospital_id].available_beds
        return None

    def metrics(self) -> Dict[str, Any]:
        aco_min = self.ambulance.elapsed_min if self.ambulance.arrived else None
        dij_min = self.baseline_run.elapsed_min if self.baseline_run.arrived else None
        saved = None
        if aco_min is not None and dij_min is not None and dij_min > 0:
            saved = round((dij_min - aco_min) / dij_min * 100.0, 1)
        aco_hospital = self.ambulance.intentions.get("selected_hospital_id")
        dij_hospital = self.baseline_run.hospital_id
        return {
            "aco_total_min": round(aco_min, 2) if aco_min is not None else None,
            "dijkstra_total_min": round(dij_min, 2) if dij_min is not None else None,
            "aco_reroutes": self.ambulance.reroutes,
            "dijkstra_reroutes": self.baseline_run.reroutes,
            "time_saved_pct": saved,
            "aco_arrived": self.ambulance.arrived,
            "dijkstra_arrived": self.baseline_run.arrived,
            "aco_hospital": aco_hospital,
            "dijkstra_hospital": dij_hospital,
            "aco_steps": self.ambulance.steps,
            "dijkstra_steps": self.baseline_run.steps,
            "dijkstra_stuck": self.baseline_run.stuck,
            "aco_compute_ms": round(self.router.last_compute_ms, 2),
            "dijkstra_compute_ms": round(self.baseline.last_compute_ms, 2),
            # A "valid" arrival means the patient reached a hospital that still
            # had a bed.  The static baseline cannot know, so this is where the
            # capacity part of the utility function shows up in the numbers.
            "aco_hospital_beds": self._beds(aco_hospital),
            "dijkstra_hospital_beds": self._beds(dij_hospital),
            "dijkstra_valid": bool(self.baseline_run.arrived
                                   and (self._beds(dij_hospital) or 0) > 0),
            "aco_valid": bool(self.ambulance.arrived and (self._beds(aco_hospital) or 0) > 0),
        }

    def snapshot(self) -> Dict[str, Any]:
        remaining = self.ambulance.active_route
        # The leg to the chosen hospital, as planned when the contract net
        # awarded it.  Shown on the map while the ambulance is still driving to
        # the patient, so the committed hospital is visible before pickup.
        planned_hospital: List[str] = []
        if self.ambulance.phase == "to_emergency":
            chosen = self.ambulance.intentions.get("selected_hospital_id")
            for row in self.ambulance.utility_table:
                if row["hospital_id"] == chosen:
                    planned_hospital = list(row.get("route") or [])
                    break
        baseline_remaining = self.baseline_run.route[self.baseline_run.position:]
        return {
            "step": self.step_index,
            "elapsed_min": round(self.ambulance.elapsed_min, 2),
            "status": self.status,
            "scenario_id": self.scenario_id,
            "scenario_info": self.scenario_info,
            "seed": self.seed,
            "conversation_id": self.conversation_id,
            "graph": self.env.snapshot(),
            "patient": self.patient.model_dump(),
            "ambulance": {
                "id": AMBULANCE_ID,
                "current_node": self.ambulance.current_node,
                "position": list(self.env.coords[self.ambulance.current_node]),
                "phase": self.ambulance.phase,
                "active_route": list(remaining),
                "old_route": list(self.ambulance.old_route),
                "route_cost_min": round(self.env.path_cost(remaining), 2)
                if len(remaining) > 1 else 0.0,
                "arrived": self.ambulance.arrived,
                "reroutes": self.ambulance.reroutes,
                "selected_hospital": self.ambulance.intentions.get("selected_hospital_id"),
            },
            "routes": {
                "aco": list(remaining),
                "aco_old": list(self.ambulance.old_route),
                "planned_hospital": planned_hospital,
                "dijkstra": list(baseline_remaining),
            },
            "emergency": self.emergency.model_dump(),
            "triage": self.triage_result.model_dump(),
            "override": self.override,
            "obstacles": {
                "enabled": self.obstacles is not None,
                "plan": self.obstacles.plan if self.obstacles else [],
                "fired": self.fired_obstacles,
            },
            "bdi": self.ambulance.bdi_snapshot(),
            "utility_table": self.ambulance.utility_table,
            "metrics": self.metrics(),
            "alerts": self.ambulance.alerts[-12:],
            "fipa_log": [m.to_log_row() for m in self.bus.log],
        }

    # --------------------------------------------------------------- scenario
    def load_scenario(self, scenario_id: str) -> Dict[str, Any]:
        if scenario_id not in SCENARIOS:
            raise ValueError(f"unknown scenario {scenario_id!r}")
        self.reset(scenario_id=scenario_id)
        return {"scenario_info": self.scenario_info, "initial_state": self.snapshot()}


def scenario_list() -> List[Dict[str, str]]:
    return [{"id": s["id"], "name": s["name"], "description": s["description"],
             "patient": dict(s["patient"])}
            for s in SCENARIOS.values()]
