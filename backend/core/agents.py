"""The three agent types: TrafficAgent, HospitalAgent and AmbulanceAgent.

AmbulanceAgent is the interesting one.  It is a Hybrid BDI + Utility agent:

* **Beliefs**   - what it currently thinks the world looks like (current node,
  the roads it has been told about, the proposals it received, the emergency).
* **Desires**   - the goals it is trying to satisfy, in the words the report
  uses: minimise ETA, avoid closed or congested roads, match specialty and
  capacity.
* **Intentions**- the commitments it has actually made: the chosen hospital,
  the active route, whether a bed is reserved.

Utility decides which desire wins; the reactive layer is what makes it hybrid.
When an ``inform`` message says the next road closed or the target hospital
filled up, the agent does not wait for the next planning cycle: it stops,
revises its beliefs, and either re-routes with ACO or re-opens the Contract Net.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .aco import ACORouter
from .environment import CityEnvironment, HospitalState
from .fipa_acl import MessageBus, make_message
from .models import (
    AMBULANCE_ID,
    HOSPITAL_BROADCAST,
    EmergencyModel,
    FIPAMessage,
    Performative,
    Priority,
    Specialty,
    TRAFFIC_AGENT_ID,
    TriageResult,
)

# --------------------------------------------------------------------------
# Priority-adaptive utility weights (PROJECT_SPEC.md section 5)
# --------------------------------------------------------------------------
PRIORITY_WEIGHTS: Dict[str, Tuple[float, float, float, float]] = {
    Priority.CRITICAL.value: (0.50, 0.10, 0.35, 0.20),
    Priority.HIGH.value: (0.40, 0.20, 0.30, 0.20),
    Priority.MEDIUM.value: (0.30, 0.35, 0.20, 0.15),
}
TIME_NORM_MIN = 10.0
CONGESTION_NORM = 3.0
SPECIALTY_MISMATCH_SCORE = 0.25

# Pediatric bonus (PROJECT_SPEC_v2.md section 4.2): a child case gets a fixed
# utility bonus for the children's hospital, so the child goes where the
# pediatric team is when the hospital has a bed.
PEDIATRIC_AGE = 14
PEDIATRIC_BONUS = 0.15


def utility_score(
    eta_min: float,
    available_beds: int,
    max_beds: int,
    specialty_match: bool,
    avg_traffic: float,
    priority: str,
    age: int = 30,
    is_pediatric: bool = False,
) -> Dict[str, float]:
    """U(h, r) = w1*TimeScore + w2*CapacityScore + w3*SpecialtyMatch
                 - w4*CongestionPenalty + PediatricBonus

    Each component is returned alongside the total so the dashboard can show
    the comparison table and the defence can point at one number at a time.
    """
    w1, w2, w3, w4 = PRIORITY_WEIGHTS.get(priority, PRIORITY_WEIGHTS[Priority.HIGH.value])
    time_score = 1.0 / (1.0 + eta_min / TIME_NORM_MIN)
    capacity_score = available_beds / max(1, max_beds)
    specialty_score = 1.0 if specialty_match else SPECIALTY_MISMATCH_SCORE
    congestion_penalty = max(0.0, avg_traffic - 1.0) / CONGESTION_NORM
    pediatric_bonus = 0.0
    if age <= PEDIATRIC_AGE and is_pediatric and available_beds > 0:
        pediatric_bonus = PEDIATRIC_BONUS
    total = (w1 * time_score + w2 * capacity_score + w3 * specialty_score
             - w4 * congestion_penalty + pediatric_bonus)
    return {
        "time_score": round(time_score, 4),
        "capacity_score": round(capacity_score, 4),
        "specialty_score": round(specialty_score, 4),
        "congestion_penalty": round(congestion_penalty, 4),
        "pediatric_bonus": round(pediatric_bonus, 4),
        "utility": round(total, 4),
        "weights": (w1, w2, w3, w4),
    }


class BaseAgent:
    """Minimal agent interface: an id, a mailbox and a message handler."""

    kind = "agent"

    def __init__(self, agent_id: str, bus: MessageBus) -> None:
        self.agent_id = agent_id
        self.bus = bus
        bus.register(agent_id)

    def on_message(self, message: FIPAMessage) -> None:  # pragma: no cover - overridden
        raise NotImplementedError


# --------------------------------------------------------------------------
# TrafficAgent
# --------------------------------------------------------------------------
class TrafficAgent(BaseAgent):
    """Owns every road mutation and tells the ambulance about it."""

    kind = "traffic"

    def __init__(self, bus: MessageBus, env: CityEnvironment, router: ACORouter,
                 ambulance_id: str = AMBULANCE_ID) -> None:
        super().__init__(TRAFFIC_AGENT_ID, bus)
        self.env = env
        self.router = router
        self.ambulance_id = ambulance_id
        self.events: List[Dict[str, Any]] = []

    def on_message(self, message: FIPAMessage) -> None:
        return None

    # ------------------------------------------------------------- mutations
    def close_road(self, u: str, v: str, step: int, conversation_id: str,
                   reason: str = "Major Accident") -> FIPAMessage:
        self.env.close_road(u, v)
        self.router.decay_edges([(u, v)])
        self.events.append({"step": step, "event": "road_closed", "edge": [u, v], "reason": reason})
        return self._inform(step, conversation_id, {
            "event": "road_closed", "edge": [u, v], "reason": reason,
        })

    def open_road(self, u: str, v: str, step: int, conversation_id: str,
                  reason: str = "Road cleared") -> FIPAMessage:
        self.env.open_road(u, v)
        self.events.append({"step": step, "event": "road_opened", "edge": [u, v], "reason": reason})
        return self._inform(step, conversation_id, {
            "event": "road_opened", "edge": [u, v], "reason": reason,
        })

    def set_traffic(self, u: str, v: str, level: float, step: int, conversation_id: str,
                    reason: str = "Rush hour") -> FIPAMessage:
        self.env.set_traffic(u, v, level)
        self.router.decay_edges([(u, v)])
        self.events.append({"step": step, "event": "traffic_update", "edge": [u, v],
                            "traffic_level": level, "reason": reason})
        return self._inform(step, conversation_id, {
            "event": "traffic_update", "edge": [u, v], "traffic_level": level, "reason": reason,
        })

    def _inform(self, step: int, conversation_id: str, content: Dict[str, Any]) -> FIPAMessage:
        message = make_message(Performative.INFORM, self.agent_id, self.ambulance_id,
                               content, conversation_id, step)
        self.bus.send(message)
        return message


# --------------------------------------------------------------------------
# HospitalAgent
# --------------------------------------------------------------------------
class HospitalAgent(BaseAgent):
    """Bids in the Contract Net and owns its bed count."""

    kind = "hospital"

    def __init__(self, hospital: HospitalState, bus: MessageBus,
                 ambulance_id: str = AMBULANCE_ID) -> None:
        super().__init__(f"Hospital_{hospital.id}", bus)
        self.hospital = hospital
        self.ambulance_id = ambulance_id
        self.reserved_for: Optional[str] = None
        self.bids = 0
        self.refusals = 0

    # -------------------------------------------------------------- contract
    def on_message(self, message: FIPAMessage) -> None:
        if message.performative == Performative.QUERY:
            self._handle_cfp(message)
        elif message.performative == Performative.AGREE:
            self._reserve(message)

    def _handle_cfp(self, message: FIPAMessage) -> None:
        content = message.content
        specialty = content.get("specialty")
        age = int(content.get("age", 30) or 30)
        if self.hospital.is_pediatric and age > PEDIATRIC_AGE:
            # A children's hospital does not admit adults: refuse the call for
            # tender openly instead of bidding low and hoping to lose.
            self.refusals += 1
            self.bus.send(make_message(
                Performative.REFUSE, self.agent_id, message.sender,
                {
                    "hospital_id": self.hospital.id,
                    "hospital_node": self.hospital.node,
                    "available_beds": self.hospital.available_beds,
                    "reason": "pediatric_facility_adult_case",
                    "age": age,
                },
                message.conversation_id, message.step,
            ))
            return
        if self.hospital.is_full:
            self.refusals += 1
            self.bus.send(make_message(
                Performative.REFUSE, self.agent_id, message.sender,
                {
                    "hospital_id": self.hospital.id,
                    "hospital_node": self.hospital.node,
                    "available_beds": 0,
                    "reason": "capacity_full",
                },
                message.conversation_id, message.step,
            ))
            return

        self.bids += 1
        self.bus.send(make_message(
            Performative.PROPOSE, self.agent_id, message.sender,
            {
                "hospital_id": self.hospital.id,
                "hospital_node": self.hospital.node,
                "hospital_name": self.hospital.name,
                "hospital_name_ar": self.hospital.name_ar,
                "available_beds": self.hospital.available_beds,
                "max_beds": self.hospital.max_beds,
                "specialty_match": specialty in self.hospital.specialties,
                "specialties": list(self.hospital.specialties),
                "wait_time_min": self.hospital.wait_time_min,
                "is_pediatric": self.hospital.is_pediatric,
            },
            message.conversation_id, message.step,
        ))

    def _reserve(self, message: FIPAMessage) -> None:
        """``agree`` means the ambulance committed: hold the bed for it."""
        self.reserved_for = message.sender
        self.hospital.available_beds = max(0, self.hospital.available_beds - 1)

    # ---------------------------------------------------------------- alerts
    def capacity_full_inform(self, step: int, conversation_id: str) -> Optional[FIPAMessage]:
        """Warn the ambulance when the hospital runs out of beds mid-route."""
        if not self.hospital.is_full:
            return None
        message = make_message(
            Performative.INFORM, self.agent_id, self.ambulance_id,
            {
                "event": "capacity_full",
                "hospital_id": self.hospital.id,
                "available_beds": 0,
                "reason": "All beds occupied",
            },
            conversation_id, step,
        )
        self.bus.send(message)
        return message


# --------------------------------------------------------------------------
# AmbulanceAgent (Hybrid BDI + Utility)
# --------------------------------------------------------------------------
class AmbulanceAgent(BaseAgent):
    """Routes to the emergency, then runs a Contract Net to pick a hospital."""

    kind = "ambulance"

    def __init__(self, bus: MessageBus, env: CityEnvironment, router: ACORouter,
                 start_node: str, hospital_agents: Optional[Sequence[HospitalAgent]] = None,
                 agent_id: str = AMBULANCE_ID) -> None:
        super().__init__(agent_id, bus)
        self.env = env
        self.router = router
        self.start_node = start_node
        self.hospital_agents: List[HospitalAgent] = list(hospital_agents or [])

        # --- BDI -----------------------------------------------------------
        self.beliefs: Dict[str, Any] = {
            "current_node": start_node,
            "known_graph_state": {},
            "hospital_proposals": [],
            "emergency_info": None,
            "traffic_alerts": [],
        }
        self.desires: List[str] = [
            "minimize_eta",
            "avoid_closed_or_congested_roads",
            "match_specialty_and_capacity",
        ]
        self.intentions: Dict[str, Any] = {
            "selected_hospital_id": None,
            "selected_hospital_node": None,
            "active_route": [],
            "reserved_bed_confirmed": False,
            "phase": "idle",
        }

        # --- runtime -------------------------------------------------------
        self.current_node = start_node
        self.phase = "idle"                 # idle | to_emergency | to_hospital | arrived
        self.active_route: List[str] = []
        self.old_route: List[str] = []
        self.emergency: Optional[EmergencyModel] = None
        self.conversation_id = "emerg-0"
        self.elapsed_min = 0.0
        self.steps = 0
        self.reroutes = 0
        self.stuck = False
        self.arrived = False
        self.status = "idle"
        self.utility_table: List[Dict[str, Any]] = []
        self.alerts: List[Dict[str, Any]] = []
        self.proposals: List[Dict[str, Any]] = []
        self.route_changed = False

    # ------------------------------------------------------------ utilities
    @property
    def target_node(self) -> Optional[str]:
        if self.phase == "to_emergency" and self.emergency:
            return self.emergency.node
        if self.phase == "to_hospital":
            return self.intentions.get("selected_hospital_node")
        return None

    def bdi_snapshot(self) -> Dict[str, Any]:
        beliefs = dict(self.beliefs)
        beliefs["current_node"] = self.current_node
        beliefs["active_route"] = list(self.active_route)
        return {
            "beliefs": beliefs,
            "desires": list(self.desires),
            "intentions": dict(self.intentions, active_route=list(self.active_route),
                               phase=self.phase),
        }

    def _alert(self, step: int, kind: str, message: str, **extra: Any) -> None:
        alert = {"step": step, "type": kind, "message": message}
        alert.update(extra)
        self.alerts.append(alert)

    # ------------------------------------------------------------- dispatch
    def dispatch(self, emergency: EmergencyModel, step: int, conversation_id: str) -> None:
        self.emergency = emergency
        self.conversation_id = conversation_id
        self._unreachable_hospitals: set[str] = set()
        self.beliefs["emergency_info"] = emergency.model_dump()
        if emergency.triage is not None:
            self.beliefs["triage"] = {
                "specialty": emergency.triage.specialty.value,
                "priority": emergency.triage.priority.value,
                "rationale": emergency.triage.rationale,
                "matched_keywords": list(emergency.triage.matched_keywords),
            }
        self.phase = "to_emergency"
        self.status = "to_emergency"
        self.intentions["phase"] = "to_emergency"
        self._run_cnp(step)
        self._route_to(emergency.node, step, reason="dispatch")

    @property
    def _router_label(self) -> str:
        """Human-readable name of the active routing algorithm."""
        if getattr(self.router, "name", None):
            return str(self.router.name)
        cls_name = type(self.router).__name__
        if "Dijkstra" in cls_name:
            return "Dynamic Dijkstra"
        return "ACO"

    # ------------------------------------------------------------ contract net
    def _run_cnp(
        self,
        step: int,
        exclude: Iterable[str] = (),
        origin: Optional[str] = None,
        cnp_round: int = 1,
        cnp_reason: str = "initial_dispatch",
    ) -> None:
        """Call for proposals, collect bids, score them, award the contract."""
        exclude_set = set(exclude)
        cfp = make_message(
            Performative.QUERY, self.agent_id, HOSPITAL_BROADCAST,
            {
                "cfp": True,
                "round": cnp_round,
                "reason": cnp_reason,
                "emergency_node": self.emergency.node,
                "origin_node": origin or self.emergency.node,
                "specialty": self.emergency.specialty.value
                if isinstance(self.emergency.specialty, Specialty) else self.emergency.specialty,
                "priority": self.emergency.priority.value
                if isinstance(self.emergency.priority, Priority) else self.emergency.priority,
                "age": self.emergency.age,
                "excluded_hospitals": sorted(exclude_set),
            },
            self.conversation_id, step,
        )
        self.bus.send(cfp)
        self.proposals = []
        self.beliefs["hospital_proposals"] = []

        for agent in self.hospital_agents:
            if agent.hospital.id in exclude_set:
                # Drain the broadcast CFP from excluded hospitals without bidding.
                self.bus.deliver(agent.agent_id)
                continue
            for message in self.bus.deliver(agent.agent_id):
                agent.on_message(message)
        for message in self.bus.deliver(self.agent_id):
            self.on_message(message)

        self._score_and_award(step, origin=origin, cnp_round=cnp_round)

    def _score_and_award(
        self,
        step: int,
        origin: Optional[str] = None,
        cnp_round: int = 1,
    ) -> None:
        priority = self.emergency.priority.value if isinstance(self.emergency.priority, Priority) else self.emergency.priority
        route_origin = origin or self.emergency.node
        rows: List[Dict[str, Any]] = []
        best: Optional[Dict[str, Any]] = None

        for proposal in self.proposals:
            route = self.router.find_route(route_origin, proposal["hospital_node"])
            if not route.path or not math.isfinite(route.cost):
                continue
            avg_traffic = self.env.avg_traffic(route.path)
            score = utility_score(
                eta_min=route.cost,
                available_beds=proposal["available_beds"],
                max_beds=proposal.get("max_beds", proposal["available_beds"]),
                specialty_match=bool(proposal["specialty_match"]),
                avg_traffic=avg_traffic,
                priority=priority,
                age=self.emergency.age,
                is_pediatric=bool(proposal.get("is_pediatric", False)),
            )
            row = {
                "hospital_id": proposal["hospital_id"],
                "hospital_name": proposal.get("hospital_name", proposal["hospital_id"]),
                "hospital_name_ar": proposal.get("hospital_name_ar", ""),
                "hospital_node": proposal["hospital_node"],
                "eta_min": round(route.cost, 2),
                "available_beds": proposal["available_beds"],
                "specialty_match": bool(proposal["specialty_match"]),
                "is_pediatric": bool(proposal.get("is_pediatric", False)),
                "avg_traffic": round(avg_traffic, 2),
                "route": route.path,
                "time_score": score["time_score"],
                "capacity_score": score["capacity_score"],
                "specialty_score": score["specialty_score"],
                "congestion_penalty": score["congestion_penalty"],
                "pediatric_bonus": score["pediatric_bonus"],
                "utility": score["utility"],
                "weights": score["weights"],
            }
            rows.append(row)
            if best is None or row["utility"] > best["utility"]:
                best = row

        rows.sort(key=lambda r: r["utility"], reverse=True)
        self.utility_table = rows
        self.beliefs["hospital_proposals"] = [
            {"hospital_id": r["hospital_id"], "utility": r["utility"]} for r in rows
        ]

        if best is None:
            self.intentions["selected_hospital_id"] = None
            self.intentions["selected_hospital_node"] = None
            self.intentions["reserved_bed_confirmed"] = False
            self.status = "no_hospital"
            self._alert(step, "no_proposal", "No reachable hospital offered a bed")
            return

        self.intentions["selected_hospital_id"] = best["hospital_id"]
        self.intentions["selected_hospital_node"] = best["hospital_node"]
        self.intentions["reserved_bed_confirmed"] = True
        self.bus.send(make_message(
            Performative.AGREE, self.agent_id, f"Hospital_{best['hospital_id']}",
            {
                "action": "reserve_bed",
                "round": cnp_round,
                "eta_min": best["eta_min"],
                "utility_score": best["utility"],
            },
            self.conversation_id, step,
        ))
        for agent in self.hospital_agents:
            if agent.hospital.id == best["hospital_id"]:
                for message in self.bus.deliver(agent.agent_id):
                    agent.on_message(message)

    # ---------------------------------------------------------------- routing
    def _route_to(self, target: str, step: int, reason: str = "route") -> None:
        result = self.router.find_route(self.current_node, target)
        if not result.path or not math.isfinite(result.cost):
            # If a road closure isolated the currently assigned hospital, run a
            # Round 2 Contract Net CFP across remaining reachable hospitals
            # before declaring the ambulance stuck.
            assigned_id = self.intentions.get("selected_hospital_id")
            assigned_node = self.intentions.get("selected_hospital_node")
            if (
                self.phase == "to_hospital"
                and assigned_id
                and target == assigned_node
                and assigned_id not in getattr(self, "_unreachable_hospitals", set())
            ):
                if not hasattr(self, "_unreachable_hospitals"):
                    self._unreachable_hospitals = set()
                self._unreachable_hospitals.add(assigned_id)
                self.intentions["reserved_bed_confirmed"] = False
                self._alert(
                    step,
                    "hospital_unreachable",
                    f"{assigned_id} is unreachable due to road closure, "
                    f"re-opening Contract Net (Round 2)",
                )
                self._run_cnp(
                    step,
                    exclude=self._unreachable_hospitals,
                    origin=self.current_node,
                    cnp_round=2,
                    cnp_reason="hospital_unreachable",
                )
                new_node = self.intentions.get("selected_hospital_node")
                if new_node and new_node != target:
                    retry = self.router.find_route(self.current_node, new_node)
                    if retry.path and math.isfinite(retry.cost):
                        if self.active_route:
                            self.old_route = list(self.active_route)
                        self.active_route = list(retry.path)
                        self.intentions["active_route"] = list(self.active_route)
                        self.route_changed = True
                        self.status = "to_hospital"
                        self._last_route_reason = "reroute_unreachable_hospital"
                        return

            # No way through to any hospital (or to the emergency scene): stop
            # here honestly and mark stuck.
            self.status = "stuck"
            self.stuck = True
            self.active_route = [self.current_node]
            self.intentions["active_route"] = [self.current_node]
            self._alert(step, "no_route",
                        f"No route from {self.current_node} to {target}")
            return
        if self.active_route:
            self.old_route = list(self.active_route)
        self.active_route = list(result.path)
        self.intentions["active_route"] = list(self.active_route)
        self.route_changed = True
        self.status = "to_hospital" if self.phase == "to_hospital" else "to_emergency"
        self._last_route_reason = reason

    # -------------------------------------------------------------- messages
    def on_message(self, message: FIPAMessage) -> None:
        if message.performative == Performative.REQUEST:
            self._handle_triage_request(message)
        elif message.performative == Performative.PROPOSE:
            self.proposals.append(dict(message.content))
        elif message.performative == Performative.REFUSE:
            self.beliefs.setdefault("refusals", []).append(dict(message.content))
        elif message.performative == Performative.INFORM:
            self._handle_inform(message)

    def _handle_triage_request(self, message: FIPAMessage) -> None:
        """The TriageAgent hands over the structured case; we acknowledge and go."""
        case = message.content.get("case", {})
        patient = message.content.get("patient", {})
        triage = None
        if case.get("rationale"):
            # The triage explanation travels in the message, so the ambulance
            # never has to guess what the TriageAgent decided or why.
            triage = TriageResult(
                specialty=Specialty(case.get("specialty", Specialty.GENERAL.value)),
                priority=Priority(case.get("priority", Priority.MEDIUM.value)),
                rationale=str(case.get("rationale", "")),
                matched_keywords=list(case.get("matched_keywords") or []),
                age_effect=str(case.get("age_effect", "")),
            )
        emergency = EmergencyModel(
            node=case.get("node_id", self.current_node),
            specialty=Specialty(case.get("specialty", Specialty.GENERAL.value)),
            priority=Priority(case.get("priority", Priority.MEDIUM.value)),
            age=int(case.get("age", patient.get("age", 30))),
            bleeding=bool(case.get("bleeding", False)),
            unconscious=bool(case.get("unconscious", False)),
            operator_override=bool(case.get("operator_override", False)),
            triage=triage,
        )
        self.bus.send(make_message(
            Performative.INFORM, self.agent_id, message.sender,
            {"accepted": True, "status": "initiating_cnp"},
            message.conversation_id, message.step,
        ))
        self.dispatch(emergency, message.step, message.conversation_id)

    def _handle_inform(self, message: FIPAMessage) -> None:
        """The reactive layer: revise beliefs, then act immediately."""
        content = message.content
        event = content.get("event")
        step = message.step

        if event == "road_closed":
            edge = tuple(content.get("edge", []))
            self.beliefs["known_graph_state"][f"{edge[0]}|{edge[1]}"] = "closed"
            self.beliefs["traffic_alerts"].append(content)
            if self._edge_on_active_route(edge):
                self.reroutes += 1
                self._route_to(self.target_node, step, reason="reroute_closure")
                if not self.stuck:
                    self._alert(step, "reroute",
                                f"Road {edge[0]}-{edge[1]} closed ({content.get('reason', 'incident')}), "
                                f"re-routed with {self._router_label}", edge=list(edge))

        elif event == "traffic_update":
            edge = tuple(content.get("edge", []))
            self.beliefs["known_graph_state"][f"{edge[0]}|{edge[1]}"] = content.get("traffic_level")
            if self._edge_on_active_route(edge):
                self.reroutes += 1
                self._route_to(self.target_node, step, reason="reroute_traffic")
                if not self.stuck:
                    self._alert(step, "reroute",
                                f"Traffic x{content.get('traffic_level')} on {edge[0]}-{edge[1]}, "
                                f"re-routed with {self._router_label}", edge=list(edge))

        elif event == "capacity_full":
            hospital_id = content.get("hospital_id")
            if hospital_id and hospital_id == self.intentions.get("selected_hospital_id"):
                self.intentions["reserved_bed_confirmed"] = False
                self._alert(step, "capacity_full",
                            f"{hospital_id} is full, re-opening the contract net")
                excluded = set(getattr(self, "_unreachable_hospitals", set())) | {hospital_id}
                origin = self.current_node if self.phase == "to_hospital" else self.emergency.node
                self._run_cnp(step, exclude=excluded, origin=origin,
                              cnp_round=2, cnp_reason="capacity_full")
                # Only re-route to the new hospital once the patient is on board;
                # before pickup the ambulance must continue to the emergency scene.
                if self.phase == "to_hospital" and self.intentions.get("selected_hospital_node"):
                    self._route_to(self.intentions["selected_hospital_node"], step,
                                   reason="reroute_hospital_switch")
                self.reroutes += 1

        elif event == "priority_override":
            # The operator changed the priority by hand: keep it in beliefs and
            # re-score the bids, so the utility table matches the final case.
            previous = content.get("previous")
            updated = content.get("updated")
            self.beliefs["priority_override"] = dict(content)
            if self.emergency is not None and updated:
                self.emergency.priority = Priority(updated)
                self.emergency.operator_override = True
                if self.proposals:
                    self._score_and_award(step)
            self._alert(step, "priority_override",
                        f"Operator changed priority {previous} -> {updated}")

    def _edge_on_active_route(self, edge: Tuple[str, str]) -> bool:
        edges = list(zip(self.active_route, self.active_route[1:]))
        return edge in edges or (edge[1], edge[0]) in edges

    # ------------------------------------------------------------------ step
    def step(self, step: int) -> None:
        """Move one node towards the current target."""
        if self.phase in ("idle", "arrived") or self.stuck:
            return
        target = self.target_node
        if target is None:
            return

        if len(self.active_route) < 2:
            self._arrive(step)
            return

        nxt = self.active_route[1]
        if self.env.is_closed(self.current_node, nxt):
            self.reroutes += 1
            self._route_to(target, step, reason="blocked_ahead")
            if not self.stuck:
                self._alert(step, "reroute",
                            f"Next road {self.current_node}-{nxt} is closed, "
                            f"re-routed with {self._router_label}")
            if len(self.active_route) < 2:
                return
            nxt = self.active_route[1]

        cost = self.env.edge_cost(self.current_node, nxt)
        if not math.isfinite(cost):
            self.status = "stuck"
            return

        self.elapsed_min += cost
        self.steps += 1
        self.current_node = nxt
        self.beliefs["current_node"] = nxt
        self.active_route = self.active_route[1:]
        self.intentions["active_route"] = list(self.active_route)

        if self.current_node == target:
            self._arrive(step)

    def _arrive(self, step: int) -> None:
        if self.phase == "to_emergency":
            self.phase = "to_hospital"
            self.status = "to_hospital"
            self.intentions["phase"] = "to_hospital"
            self._alert(step, "on_scene", "Ambulance reached the emergency, loading patient")
            if self.intentions.get("selected_hospital_node"):
                self._route_to(self.intentions["selected_hospital_node"], step,
                               reason="transport")
        elif self.phase == "to_hospital":
            self.phase = "arrived"
            self.status = "arrived"
            self.arrived = True
            self.intentions["phase"] = "arrived"
            self.active_route = []
            self.intentions["active_route"] = []
            self._alert(step, "arrived",
                        f"Patient delivered to {self.intentions.get('selected_hospital_id')}")
