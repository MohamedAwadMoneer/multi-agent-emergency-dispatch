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

from typing import Any, Dict, List, Optional, Tuple

from .aco import ACOResult, ACORouter
from .agents import AmbulanceAgent, HospitalAgent, TrafficAgent
from .baseline import (
    BaselineRun,
    DynamicDijkstraBaseline,
    DynamicDijkstraRouter,
    StaticDijkstraBaseline,
)
from .environment import CityEnvironment
from .fipa_acl import MessageBus, make_message
from .models import (
    AMBULANCE_ID,
    EmergencyModel,
    OPERATOR_ID,
    PatientInput,
    Performative,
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

ABLATION_CONFIGS: Tuple[Tuple[str, str], ...] = (
    ("static_dijkstra_nearest", "Static Dijkstra + Nearest Hospital"),
    ("dynamic_dijkstra_nearest", "Dynamic Dijkstra + Nearest Hospital"),
    ("contract_net_dynamic_dijkstra", "Contract Net + Dynamic Dijkstra"),
    ("contract_net_aco", "Contract Net + ACO"),
)


class _TimedACORouter(ACORouter):
    """ACORouter subclass that tracks total compute time and call count."""

    def __init__(self, environment: CityEnvironment, seed: int = 7) -> None:
        super().__init__(environment, seed=seed)
        self.total_compute_ms = 0.0
        self.compute_calls = 0

    @property
    def avg_compute_ms(self) -> float:
        if self.compute_calls <= 0:
            return 0.0
        return self.total_compute_ms / self.compute_calls

    def find_route(self, start: str, goal: str) -> ACOResult:
        result = super().find_route(start, goal)
        self.total_compute_ms += result.elapsed_ms
        self.compute_calls += 1
        return result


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
        router_type: str = "aco",
        operator_confirmed: bool = False,
    ) -> None:
        self.seed = seed
        self.router_type = router_type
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
            router_type=router_type,
            operator_confirmed=operator_confirmed,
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
        router_type: Optional[str] = None,
        operator_confirmed: bool = False,
    ) -> None:
        if seed is not None:
            self.seed = int(seed)
        if router_type is not None:
            self.router_type = router_type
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
        if self.router_type == "dynamic_dijkstra":
            self.router = DynamicDijkstraRouter(self.env)
        else:
            self.router = _TimedACORouter(self.env, seed=self.seed + 1)
        self.baseline = StaticDijkstraBaseline(self.env)
        self.dynamic_baseline = DynamicDijkstraBaseline(self.env)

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
        elif operator_confirmed:
            confirm_msg = make_message(
                Performative.INFORM,
                OPERATOR_ID,
                AMBULANCE_ID,
                {
                    "event": "operator_confirmation",
                    "priority": triage_result.priority.value,
                    "reason": "operator confirmed triage",
                },
                self.conversation_id,
                self.step_index,
            )
            self.bus.send(confirm_msg)
            for message in self.bus.deliver(AMBULANCE_ID):
                self.ambulance.on_message(message)

        # ---- seeded obstacles (router-independent schedule pre-generated at t=0)
        self.obstacles: Optional[SeededRandomObstacleGenerator] = (
            SeededRandomObstacleGenerator(
                self.env, self.seed, emergency_node=self.emergency.node
            )
            if enable_random_obstacles else None
        )
        self.fired_obstacles: List[Dict[str, Any]] = []

        # ---- the static baseline plans once, right now, and never again
        self.baseline_run: BaselineRun = self.baseline.plan(
            self.env.station_node, self.emergency.node,
            hospital_id=self.ambulance.intentions.get("selected_hospital_id"),
        )
        self.dynamic_baseline_run: BaselineRun = self.dynamic_baseline.plan(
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
        self.dynamic_baseline.step(self.dynamic_baseline_run)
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
            static_done = self.baseline_run.arrived or self.baseline_run.stuck
            dynamic_done = self.dynamic_baseline_run.arrived or self.dynamic_baseline_run.stuck
            if static_done and dynamic_done:
                return
            if not static_done:
                self.baseline.step(self.baseline_run)
            if not dynamic_done:
                self.dynamic_baseline.step(self.dynamic_baseline_run)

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
        dyn_min = self.dynamic_baseline_run.elapsed_min if self.dynamic_baseline_run.arrived else None
        dyn_hospital = self.dynamic_baseline_run.hospital_id
        return {
            "aco_total_min": round(aco_min, 2) if aco_min is not None else None,
            "dijkstra_total_min": round(dij_min, 2) if dij_min is not None else None,
            "dynamic_dijkstra_total_min": round(dyn_min, 2) if dyn_min is not None else None,
            "aco_reroutes": self.ambulance.reroutes,
            "dijkstra_reroutes": self.baseline_run.reroutes,
            "dynamic_dijkstra_reroutes": self.dynamic_baseline_run.reroutes,
            "time_saved_pct": saved,
            "aco_arrived": self.ambulance.arrived,
            "dijkstra_arrived": self.baseline_run.arrived,
            "dynamic_dijkstra_arrived": self.dynamic_baseline_run.arrived,
            "aco_hospital": aco_hospital,
            "dijkstra_hospital": dij_hospital,
            "dynamic_dijkstra_hospital": dyn_hospital,
            "aco_steps": self.ambulance.steps,
            "dijkstra_steps": self.baseline_run.steps,
            "dynamic_dijkstra_steps": self.dynamic_baseline_run.steps,
            "dijkstra_stuck": self.baseline_run.stuck,
            "dynamic_dijkstra_stuck": self.dynamic_baseline_run.stuck,
            "aco_compute_ms": round(self.router.last_compute_ms, 2),
            "aco_avg_compute_ms": round(self.router.avg_compute_ms, 4),
            "aco_compute_calls": self.router.compute_calls,
            "dijkstra_compute_ms": round(self.baseline.last_compute_ms, 2),
            "dijkstra_avg_compute_ms": round(self.baseline_run.avg_compute_ms, 4),
            "dynamic_dijkstra_avg_compute_ms": round(self.dynamic_baseline_run.avg_compute_ms, 4),
            # A "valid" arrival means the patient reached a hospital that still
            # had a bed.  The static baseline cannot know, so this is where the
            # capacity part of the utility function shows up in the numbers.
            "aco_hospital_beds": self._beds(aco_hospital),
            "dijkstra_hospital_beds": self._beds(dij_hospital),
            "dijkstra_valid": bool(self.baseline_run.arrived
                                   and (self._beds(dij_hospital) or 0) > 0),
            "dynamic_dijkstra_valid": bool(self.dynamic_baseline_run.arrived
                                           and (self._beds(dyn_hospital) or 0) > 0),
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
            "router_type": self.router_type,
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
    def load_scenario(self, scenario_id: str, router_type: Optional[str] = None) -> Dict[str, Any]:
        if scenario_id not in SCENARIOS:
            raise ValueError(f"unknown scenario {scenario_id!r}")
        self.reset(scenario_id=scenario_id, router_type=router_type)
        return {"scenario_info": self.scenario_info, "initial_state": self.snapshot()}


def scenario_list() -> List[Dict[str, str]]:
    return [{"id": s["id"], "name": s["name"], "description": s["description"],
             "patient": dict(s["patient"])}
            for s in SCENARIOS.values()]


# --------------------------------------------------------------------------
# 4-way Ablation Study runner
# --------------------------------------------------------------------------
def _run_nearest_baseline_ablation(
    config_id: str,
    scenario_id: str,
    seed: int,
    enable_random_obstacles: bool = False,
) -> Dict[str, Any]:
    """Run (A) Static Dijkstra or (B) Dynamic Dijkstra with Nearest Hospital.

    Executes the exact same scenario events and seeded random obstacles against
    the baseline's own active route and nearest hospital, with no Contract Net.
    """
    scenario = SCENARIOS[scenario_id]
    patient_cfg = scenario["patient"]
    emergency_node = patient_cfg["node_id"]

    env = CityEnvironment(seed=seed)
    dynamic = config_id == "dynamic_dijkstra_nearest"
    runner = DynamicDijkstraBaseline(env) if dynamic else StaticDijkstraBaseline(env)
    run: BaselineRun = runner.plan(env.station_node, emergency_node, hospital_id=None)

    events: List[Dict[str, Any]] = list(scenario["events"])
    obstacles = (
        SeededRandomObstacleGenerator(env, seed, emergency_node=emergency_node)
        if enable_random_obstacles else None
    )
    fired_obstacles: List[str] = []

    def _remaining_route() -> List[str]:
        if not run.route:
            return []
        return run.route[run.position:]

    def _current_target() -> str:
        if run.phase == "to_emergency":
            return emergency_node
        return run.hospital_node or emergency_node

    def _close_route_edge() -> None:
        rem = _remaining_route()
        if len(rem) < 2:
            return
        source = run.current_node or rem[0]
        target = _current_target()
        candidates = list(zip(rem, rem[1:]))
        ordered = candidates[1:] + candidates[:1]
        for u, v in ordered:
            if env.is_closed(u, v):
                continue
            if detour_exists(env, u, v, source, target):
                env.close_road(u, v)
                return
        for u, v in candidates:
            if env.has_edge(u, v) and not env.is_closed(u, v):
                env.set_traffic(u, v, RUSH_HOUR_LEVEL)

    def _spike_route(level: float) -> None:
        rem = _remaining_route()
        for u, v in zip(rem, rem[1:]):
            if env.has_edge(u, v) and not env.is_closed(u, v):
                env.set_traffic(u, v, level)

    for step in range(MAX_STEPS):
        if run.arrived or run.stuck:
            break

        # 1. Scripted scenario events (identical timing & rules to SimulationEngine).
        for event in [e for e in events if e["step"] == step]:
            kind = event["type"]
            if kind == "close_route_edge":
                _close_route_edge()
            elif kind == "hospital_full":
                if run.hospital_id and run.hospital_id in env.hospitals:
                    env.update_hospital_beds(run.hospital_id, 0)
            elif kind == "traffic_spike":
                _spike_route(float(event.get("level", RUSH_HOUR_LEVEL)))
        events = [e for e in events if e["step"] != step]

        # 2. Seeded random obstacles (same generator & seed).
        if obstacles is not None:
            obs = obstacles.event_for_step(
                step,
                route=_remaining_route(),
                target=_current_target(),
                selected_hospital=run.hospital_id,
                source=run.current_node or env.station_node,
            )
            if obs is not None:
                if obs.kind == ROAD_CLOSED and obs.edge:
                    env.close_road(obs.edge[0], obs.edge[1])
                elif obs.kind == TRAFFIC_SPIKE:
                    for u, v in obs.edges:
                        env.set_traffic(u, v, float(obs.level or RUSH_HOUR_LEVEL))
                elif obs.kind == HOSPITAL_FULL and obs.hospital_id:
                    if obs.hospital_id in env.hospitals:
                        env.update_hospital_beds(obs.hospital_id, 0)
                fired_obstacles.append(obs.kind)

        # 3. Advance the baseline one node.
        runner.step(run)

    beds = env.hospitals[run.hospital_id].available_beds if run.hospital_id in env.hospitals else 0
    valid = bool(run.arrived and beds > 0)
    status = "arrived" if run.arrived else ("stuck" if run.stuck else "timeout")
    return {
        "config": config_id,
        "scenario": scenario_id,
        "seed": seed,
        "random_obstacles": enable_random_obstacles,
        "status": status,
        "arrived": run.arrived,
        "stuck": run.stuck,
        "valid": valid,
        "total_min": round(run.elapsed_min, 2) if run.arrived else None,
        "reroutes": run.reroutes,
        "steps": run.steps,
        "hospital_id": run.hospital_id,
        "hospital_beds": beds,
        "avg_compute_ms": round(run.avg_compute_ms, 4),
        "compute_calls": run.compute_calls,
        "total_compute_ms": round(run.total_compute_ms, 4),
        "obstacles_fired": fired_obstacles,
    }


def run_ablation_config(
    config_id: str,
    scenario_id: str,
    seed: int,
    enable_random_obstacles: bool = False,
) -> Dict[str, Any]:
    """Run one of the four ablation configurations on ``(scenario_id, seed)``.

    Configurations:
      - ``static_dijkstra_nearest``        (A)
      - ``dynamic_dijkstra_nearest``       (B)
      - ``contract_net_dynamic_dijkstra``  (C)
      - ``contract_net_aco``               (D)
    """
    if config_id in ("static_dijkstra_nearest", "dynamic_dijkstra_nearest"):
        return _run_nearest_baseline_ablation(
            config_id, scenario_id, seed, enable_random_obstacles=enable_random_obstacles
        )
    if config_id == "contract_net_dynamic_dijkstra":
        router_type = "dynamic_dijkstra"
    elif config_id == "contract_net_aco":
        router_type = "aco"
    else:
        raise ValueError(f"unknown ablation config: {config_id!r}")

    engine = SimulationEngine(
        scenario_id=scenario_id,
        seed=seed,
        enable_random_obstacles=enable_random_obstacles,
        router_type=router_type,
    )
    engine.run_to_end()
    metrics = engine.metrics()
    return {
        "config": config_id,
        "scenario": scenario_id,
        "seed": seed,
        "random_obstacles": enable_random_obstacles,
        "status": engine.status,
        "arrived": metrics["aco_arrived"],
        "stuck": engine.ambulance.stuck,
        "valid": metrics["aco_valid"],
        "total_min": metrics["aco_total_min"],
        "reroutes": metrics["aco_reroutes"],
        "steps": metrics["aco_steps"],
        "hospital_id": metrics["aco_hospital"],
        "hospital_beds": metrics["aco_hospital_beds"],
        "avg_compute_ms": metrics["aco_avg_compute_ms"],
        "compute_calls": metrics["aco_compute_calls"],
        "total_compute_ms": round(engine.router.total_compute_ms, 4),
        "obstacles_fired": [event["kind"] for event in engine.fired_obstacles],
    }
