"""Core domain entities: GeoPoint, Shelter, Citizen, RiskAssessment, and RiskZone."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from app.domain.enums import RiskLevel
from app.domain.sensors import Sensor
from app.domain.telemetry import ITelemetry

if TYPE_CHECKING:
    from app.domain.zone_states import StateTransitionContext, ZoneState


@dataclass(frozen=True, slots=True)
class GeoPoint:
    """WGS-84 latitude/longitude coordinate pair with Haversine distance calculation."""

    lat: float
    lon: float

    def distance_km_to(self, other: GeoPoint) -> float:
        """Compute great-circle distance in kilometers using the Haversine formula."""
        earth_radius_km = 6371.0
        lat1, lon1 = math.radians(self.lat), math.radians(self.lon)
        lat2, lon2 = math.radians(other.lat), math.radians(other.lon)
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = (
            math.sin(dlat / 2) ** 2
            + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        )
        return round(2 * earth_radius_km * math.asin(math.sqrt(a)), 3)


@dataclass(slots=True)
class ZoneThresholds:
    """Configurable trigger and hysteresis recovery thresholds for a RiskZone."""

    rainfall_watch: float = 80.0
    rainfall_normal: float = 50.0
    soil_moisture_warning: float = 75.0
    soil_moisture_drop: float = 60.0
    soil_moisture_normal: float = 55.0
    slope_tilt_critical: float = 25.0
    slope_tilt_normal: float = 15.0
    secondary_slide_abort: float = 38.0


@dataclass(frozen=True, slots=True)
class Shelter:
    """Designated safe shelter location outside the active landslide path."""

    shelter_id: str
    name: str
    location: GeoPoint
    capacity: int


@dataclass(frozen=True, slots=True)
class Citizen:
    """Resident registered within a monitored RiskZone (aggregation 0..*)."""

    citizen_id: str
    name: str
    phone: str
    location: GeoPoint


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    """Immutable risk scoring record composed inside a RiskZone (composition 1..*)."""

    assessment_id: str
    zone_id: str
    risk_score: float
    level: RiskLevel
    telemetry: ITelemetry
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))

    def is_critical(self) -> bool:
        """Return True when the assessment reaches CRITICAL severity."""
        return self.level == RiskLevel.CRITICAL


@dataclass(frozen=True, slots=True)
class PatternTraceEvent:
    """Structured audit log showing which GoF design pattern fired (useful for live demo UI)."""

    pattern: str
    component: str
    action: str
    details: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class RiskZone:
    """Aggregate root for a monitored landslide zone.

    UML Relationships:
    - Aggregation (1..*): attached Sensor instances
    - Aggregation (0..*): covered Citizen instances
    - Composition (1..*): owned RiskAssessment history
    - State Pattern: delegates lifecycle transitions to current_state (ZoneState)
    """

    zone_id: str
    name: str
    coordinates: GeoPoint
    current_state: ZoneState
    sensors: list[Sensor] = field(default_factory=list)
    citizens: list[Citizen] = field(default_factory=list)
    shelters: list[Shelter] = field(default_factory=list)
    polygon: list[GeoPoint] = field(default_factory=list)
    thresholds: ZoneThresholds = field(default_factory=ZoneThresholds)
    assessments: list[RiskAssessment] = field(default_factory=list)
    region: str = "Uttarakhand, India"
    all_clear_granted: bool = False
    active_rescue_in_progress: bool = False

    def __post_init__(self) -> None:
        if not self.sensors:
            raise ValueError(
                f"RiskZone '{self.zone_id}' requires at least one attached Sensor (aggregation 1..*)"
            )

    @property
    def risk_level(self) -> RiskLevel:
        return self.current_state.level

    def attach_sensor(self, sensor: Sensor) -> None:
        self.sensors.append(sensor)

    def register_citizen(self, citizen: Citizen) -> None:
        self.citizens.append(citizen)

    def nearest_shelter(self) -> Shelter | None:
        if not self.shelters:
            return None
        return min(
            self.shelters,
            key=lambda shelter: self.coordinates.distance_km_to(shelter.location),
        )

    def record_assessment(
        self,
        *,
        risk_score: float,
        level: RiskLevel,
        telemetry: ITelemetry,
    ) -> RiskAssessment:
        """Create and own a new RiskAssessment entry (composition lifecycle)."""
        assessment = RiskAssessment(
            assessment_id=f"asm-{uuid4().hex[:8]}",
            zone_id=self.zone_id,
            risk_score=round(risk_score, 2),
            level=level,
            telemetry=telemetry,
        )
        self.assessments.append(assessment)
        return assessment

    def grant_all_clear(self) -> None:
        """Admin confirmation allowing Critical -> Safe once sensors stabilize."""
        self.all_clear_granted = True

    def transition_to(
        self,
        new_state: ZoneState,
        context: StateTransitionContext,
    ) -> None:
        """Perform a State Pattern transition with exit/entry hooks and trace logging."""
        if type(self.current_state) is type(new_state):
            return
        previous_name = self.current_state.name
        self.current_state.on_exit(self, context)
        self.current_state = new_state
        context.traces.append(
            PatternTraceEvent(
                pattern="State",
                component="RiskZone.current_state",
                action=f"{previous_name} -> {new_state.name}",
                details=f"Zone '{self.zone_id}' transitioned to {new_state.level.value}",
            )
        )
        self.current_state.on_enter(self, context)
