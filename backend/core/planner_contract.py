"""Typed inputs and results for the route planner."""
from dataclasses import dataclass
from typing import Any, Literal

@dataclass(frozen=True)
class PlannerInput:
    campaign_id: str
    revision: int
    input_hash: str
    snapshot: dict[str, Any]

@dataclass(frozen=True)
class PlannedWaypoint:
    sequence: int
    coordinate: tuple[float, float]  # longitude, latitude; EPSG:4326
    altitude_m: float | None = None
    altitude_reference: str | None = None
    speed_mps: float | None = None
    heading_deg: float | None = None  # true north, clockwise
    actions: tuple[dict[str, Any], ...] = ()
    duration_s: float = 0
    distance_m: float = 0
    segment_kind: str = ''
    sortie: int = 1
    elapsed_s: float = 0

@dataclass(frozen=True)
class PlannedRoute:
    area_id: str  # draft-local UUID, scoped by campaign/revision
    takeoff_id: str
    sequence: int
    waypoints: tuple[PlannedWaypoint, ...]
    distance_m: float
    duration_s: float | None = None
    battery_estimate: float | None = None
    nominal_agl_m: float | None = None
    window_id: str | None = None
    id: str = ''
    name: str = ''
    starts_at: str = ''
    coverage_fraction: float | None = None
    strip_spacing_m: float | None = None
    trigger_distance_m: float | None = None
    gsd_m_per_px: float | None = None
    sortie_durations_s: tuple[float, ...] = ()

@dataclass(frozen=True)
class PlannedWindow:
    id: str
    local_date: str  # YYYY-MM-DD
    starts_at: str  # ISO 8601 with offset
    ends_at: str
    timezone: str  # IANA plant timezone
    source: str

@dataclass(frozen=True)
class PlannerResult:
    campaign_id: str
    revision: int
    input_hash: str
    status: Literal['BLOCKED', 'FAILED', 'SUCCEEDED']
    routes: tuple[PlannedRoute, ...] = ()
    windows: tuple[PlannedWindow, ...] = ()
    error_code: str = ''
    error_message: str = ''
    planner_version: str = 'pv-stop-hover-1.0'
    gross_area_m2: float | None = None
    effective_area_m2: float | None = None
    coverage_fraction: float | None = None
    assumptions: tuple[str, ...] = ()
    unresolved_parameters: tuple[str, ...] = ()
    execution_readiness: Literal['preview_only', 'exportable'] = 'preview_only'
    supported_export_formats: tuple[str, ...] = ()
