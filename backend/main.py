"""FastAPI server for the ambulance MAS control room.

Run locally:

    uvicorn main:app --reload --port 8000

Endpoints (PROJECT_SPEC.md section 7.2) are all under ``/api/sim``.  The server
keeps one live session in memory: a control-room demo, not a multi-user
service.  A lock keeps overlapping requests from stepping the same simulation
twice.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from core.models import PatientInput, Priority, Specialty
from core.simulation import SimulationEngine, scenario_list

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

BENCHMARK_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "benchmark_results.json"
)

app = FastAPI(
    title="Dynamic Emergency Ambulance & Hospital Routing MAS",
    version="2.0.0",
    description="Hybrid BDI + Utility agents, FIPA ACL / Contract Net, dynamic ACO routing.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_lock = threading.Lock()
_engine: SimulationEngine = SimulationEngine(scenario_id="road_closure")


# ---------------------------------------------------------------- schemas
class InitRequest(BaseModel):
    """Everything the control room sends when the operator starts a run."""

    scenario_id: Optional[str] = None
    emergency_node: Optional[str] = None
    specialty: Optional[Specialty] = None
    priority: Optional[Priority] = None
    seed: int = 42
    enable_random_obstacles: bool = False
    patient: Optional[PatientInput] = None
    # The manual override is sent as the final priority plus its reason, so the
    # FIPA log can record who changed what and why.
    priority_override: Optional[Priority] = None
    override_reason: str = ""
    router_type: str = "aco"
    operator_confirmed: bool = False


class TriageRequest(BaseModel):
    """The patient form: triage without starting the simulation yet."""

    case_text: str = ""
    age: int = Field(default=30, ge=0, le=120)
    bleeding: bool = False
    unconscious: bool = False
    node_id: Optional[str] = None


class RoadEventRequest(BaseModel):
    u: str
    v: str
    is_closed: Optional[bool] = None
    traffic_level: Optional[float] = Field(default=None, ge=1.0, le=4.0)


class HospitalEventRequest(BaseModel):
    hospital_id: str
    available_beds: int = Field(ge=0)


# --------------------------------------------------------------- endpoints
@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/map")
def get_map() -> Dict[str, Any]:
    """The real Mansoura snapshot: nodes, road geometry, hospitals, landmarks."""
    with _lock:
        graph = _engine.env.snapshot()
    return {
        "meta": graph["meta"],
        "nodes": graph["nodes"],
        "edges": graph["edges"],
        "hospitals": graph["hospitals"],
        "landmarks": graph["landmarks"],
        "ambulance_station": graph["ambulance_station"],
        "pheromone_map": graph["pheromone_map"],
    }


@app.post("/api/sim/triage")
def sim_triage(request: TriageRequest) -> Dict[str, Any]:
    """TriageAgent alone: the patient form calls this before dispatching."""
    from core.triage import triage_patient

    patient = PatientInput(
        node_id=request.node_id or "N22",
        case_text=request.case_text,
        age=request.age,
        bleeding=request.bleeding,
        unconscious=request.unconscious,
    )
    result = triage_patient(patient)
    return {"patient": patient.model_dump(), "triage": result.model_dump()}


@app.get("/api/benchmarks")
def get_benchmarks() -> Dict[str, Any]:
    """The 30-seed 4-way ablation summary (methodology + per-scenario stats).

    The per-run rows stay in ``benchmark_results.json``; only the summary is
    served so the dashboard payload stays small.
    """
    if not os.path.isfile(BENCHMARK_PATH):
        raise HTTPException(status_code=404, detail="benchmark_results.json not found")
    with open(BENCHMARK_PATH, encoding="utf-8") as handle:
        payload = json.load(handle)
    return {
        "methodology": payload.get("methodology", {}),
        "summary": payload.get("summary", {}),
        "paired_aco_vs_dynamic_dijkstra": payload.get("paired_aco_vs_dynamic_dijkstra", {}),
    }


@app.get("/api/scenarios")
def get_scenarios() -> Dict[str, Any]:
    return {"scenarios": scenario_list()}


@app.post("/api/sim/init")
def sim_init(request: InitRequest) -> Dict[str, Any]:
    global _engine
    with _lock:
        _engine = SimulationEngine(
            scenario_id=request.scenario_id,
            emergency_node=request.emergency_node,
            specialty=request.specialty.value if request.specialty else None,
            priority=request.priority.value if request.priority else None,
            seed=request.seed,
            enable_random_obstacles=request.enable_random_obstacles,
            patient=request.patient,
            priority_override=request.priority_override.value if request.priority_override else None,
            override_reason=request.override_reason,
            router_type=request.router_type,
            operator_confirmed=request.operator_confirmed,
        )
        state = _engine.snapshot()
        return {
            "state": state,
            "graph": state["graph"],
            "hospitals": state["graph"]["hospitals"],
            "bdi": state["bdi"],
            "fipa_log": state["fipa_log"],
            "metrics": state["metrics"],
        }


@app.post("/api/sim/step")
def sim_step() -> Dict[str, Any]:
    with _lock:
        return _engine.step()


@app.post("/api/sim/event/road")
def sim_road_event(request: RoadEventRequest) -> Dict[str, Any]:
    with _lock:
        try:
            return _engine.apply_road_event(
                request.u, request.v,
                is_closed=request.is_closed,
                traffic_level=request.traffic_level,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/sim/event/hospital")
def sim_hospital_event(request: HospitalEventRequest) -> Dict[str, Any]:
    with _lock:
        try:
            return _engine.apply_hospital_event(request.hospital_id, request.available_beds)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/sim/scenario/{scenario_id}")
def sim_scenario(scenario_id: str, router_type: str = "aco") -> Dict[str, Any]:
    global _engine
    with _lock:
        try:
            _engine = SimulationEngine(scenario_id=scenario_id, router_type=router_type)
            return _engine.load_scenario(scenario_id, router_type=router_type)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/sim/state")
def sim_state() -> Dict[str, Any]:
    with _lock:
        return _engine.snapshot()


# ------------------------------------------------------- static frontend
# Single-origin deploy: the built Vite bundle is served at "/" by this same
# app, so one URL carries both the UI and the API (no CORS, no second host).
# The bundle comes from `npm run build` in frontend/ (the Dockerfile does it
# in a node stage); FRONTEND_DIST overrides the default location.
from pathlib import Path

from fastapi.staticfiles import StaticFiles

_DEFAULT_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
_dist_dir = Path(os.environ.get("FRONTEND_DIST") or _DEFAULT_DIST).resolve()

if (_dist_dir / "index.html").is_file():
    # Mounted last, so every route above keeps priority over the static files.
    app.mount("/", StaticFiles(directory=str(_dist_dir), html=True), name="frontend")
else:
    import logging

    logging.getLogger(__name__).warning(
        "frontend bundle not found at %s; serving API only "
        "(run `npm run build` in frontend/ or set FRONTEND_DIST)",
        _dist_dir,
    )
