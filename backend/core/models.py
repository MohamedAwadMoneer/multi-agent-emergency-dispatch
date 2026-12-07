"""Pydantic schemas and shared constants for the ambulance MAS (v2).

Every value the rest of the backend treats as tunable lives here as a named
constant, so no module carries a bare magic number.  The FIPA ACL message
model is the contract between agents and the audit log, and it is also what
the tests validate against.

v2 additions: the patient input and triage result schemas, the hospital
``is_pediatric`` flag, landmark records and real map geometry on the edges.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

# --------------------------------------------------------------------------
# Protocol constants (PROJECT_SPEC_v2.md section 3)
# --------------------------------------------------------------------------
ONTOLOGY = "emergency-dispatch"
LANGUAGE = "JSON"
HOSPITAL_BROADCAST = "ALL_HOSPITALS"
AMBULANCE_ID = "Ambulance_1"
TRAFFIC_AGENT_ID = "TrafficAgent"
TRIAGE_AGENT_ID = "TriageAgent"
OPERATOR_ID = "Operator"
CONTROL_ROOM = "ControlRoom"
FIPA_FIELDS = (
    "performative",
    "sender",
    "receiver",
    "content",
    "language",
    "ontology",
    "conversation_id",
    "timestamp",
    "step",
)


class Performative(str, Enum):
    """The seven performatives allowed in this system."""

    QUERY = "query"
    REQUEST = "request"
    PROPOSE = "propose"
    REFUSE = "refuse"
    AGREE = "agree"
    INFORM = "inform"


class Specialty(str, Enum):
    TRAUMA = "Trauma"
    CARDIO = "Cardio"
    ICU = "ICU"
    GENERAL = "General"


class Priority(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"


class AgentState(str, Enum):
    IDLE = "idle"
    TO_EMERGENCY = "to_emergency"
    TO_HOSPITAL = "to_hospital"
    ARRIVED = "arrived"
    STUCK = "stuck"


# --------------------------------------------------------------------------
# FIPA ACL
# --------------------------------------------------------------------------
class FIPAMessage(BaseModel):
    """One FIPA ACL message.

    The seven protocol fields are ``performative, sender, receiver, content,
    language, ontology, conversation_id``; ``timestamp`` and ``step`` are the
    audit fields the dashboard uses to order the stream.
    """

    performative: Performative
    sender: str
    receiver: str
    content: Dict[str, Any] = Field(default_factory=dict)
    language: str = LANGUAGE
    ontology: str = ONTOLOGY
    conversation_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    step: int = 0

    @field_validator("ontology")
    @classmethod
    def _ontology_fixed(cls, value: str) -> str:
        if value != ONTOLOGY:
            raise ValueError(f"ontology must be {ONTOLOGY!r}")
        return value

    @field_validator("language")
    @classmethod
    def _language_fixed(cls, value: str) -> str:
        if value != LANGUAGE:
            raise ValueError(f"language must be {LANGUAGE!r}")
        return value

    def to_log_row(self) -> Dict[str, Any]:
        return {
            "performative": self.performative.value,
            "sender": self.sender,
            "receiver": self.receiver,
            "content": self.content,
            "language": self.language,
            "ontology": self.ontology,
            "conversation_id": self.conversation_id,
            "timestamp": self.timestamp,
            "step": self.step,
        }


# --------------------------------------------------------------------------
# Map and domain schemas
# --------------------------------------------------------------------------
class NodeModel(BaseModel):
    id: str
    x: float
    y: float
    lat: Optional[float] = None
    lon: Optional[float] = None
    is_hospital: bool = False
    nearest_landmark: Optional[str] = None


class EdgeModel(BaseModel):
    u: str
    v: str
    base_time: float
    traffic_level: float = 1.0
    is_closed: bool = False
    pheromone: float = 1.0
    cost: Optional[float] = None
    length_m: Optional[float] = None
    road_class: Optional[str] = None
    geometry: Optional[List[List[float]]] = None


class HospitalModel(BaseModel):
    id: str
    name: str
    name_ar: str = ""
    node: str
    specialties: List[str]
    max_beds: int
    available_beds: int
    wait_time_min: float
    is_pediatric: bool = False
    lat: Optional[float] = None
    lon: Optional[float] = None


class LandmarkModel(BaseModel):
    id: str
    name: str
    name_ar: str = ""
    node: str
    lat: Optional[float] = None
    lon: Optional[float] = None


class PatientInput(BaseModel):
    """What the operator types in the control room."""

    node_id: str
    case_text: str = ""
    age: int = Field(default=30, ge=0, le=120)
    bleeding: bool = False
    unconscious: bool = False


class TriageResult(BaseModel):
    """What TriageAgent decided, and why (full explainability)."""

    specialty: Specialty
    priority: Priority
    rationale: str
    matched_keywords: List[str] = Field(default_factory=list)
    age_effect: str = ""
    normalized_text: str = ""
    specialty_scores: Dict[str, int] = Field(default_factory=dict)


class EmergencyModel(BaseModel):
    node: str
    specialty: Specialty
    priority: Priority
    age: int = 30
    bleeding: bool = False
    unconscious: bool = False
    operator_override: bool = False
    triage: Optional[TriageResult] = None


class UtilityRow(BaseModel):
    """One row of the hospital comparison table in the BDI inspector."""

    hospital_id: str
    hospital_name: str
    hospital_name_ar: str = ""
    hospital_node: Optional[str] = None
    eta_min: float
    available_beds: int
    specialty_match: bool
    is_pediatric: bool = False
    avg_traffic: float = 1.0
    time_score: float
    capacity_score: float
    specialty_score: float
    congestion_penalty: float
    pediatric_bonus: float = 0.0
    utility: float
    route: List[str] = Field(default_factory=list)
    weights: List[float] = Field(default_factory=list)


class BDIModel(BaseModel):
    beliefs: Dict[str, Any] = Field(default_factory=dict)
    desires: List[str] = Field(default_factory=list)
    intentions: Dict[str, Any] = Field(default_factory=dict)


class MetricsModel(BaseModel):
    aco_total_min: Optional[float] = None
    dijkstra_total_min: Optional[float] = None
    aco_reroutes: int = 0
    dijkstra_reroutes: int = 0
    time_saved_pct: Optional[float] = None
    aco_arrived: bool = False
    dijkstra_arrived: bool = False
    aco_hospital: Optional[str] = None
    dijkstra_hospital: Optional[str] = None
    aco_steps: int = 0
    dijkstra_steps: int = 0
    aco_compute_ms: float = 0.0
    dijkstra_compute_ms: float = 0.0


class SimulationState(BaseModel):
    step: int
    elapsed_min: float
    status: str
    scenario_id: Optional[str] = None
    ambulance: Dict[str, Any]
    emergency: Optional[EmergencyModel] = None
    triage: Optional[TriageResult] = None
    bdi: BDIModel
    utility_table: List[UtilityRow] = Field(default_factory=list)
    metrics: MetricsModel
    alerts: List[Dict[str, Any]] = Field(default_factory=list)


class StepResponse(BaseModel):
    state: Dict[str, Any]
    alerts: List[Dict[str, Any]]
    new_messages: List[Dict[str, Any]]
    route_changed: bool
