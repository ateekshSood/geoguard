"""Pure OOAD domain layer for GeoGuard (GoF patterns + UML state machines)."""

from app.domain.alerts import Alert, AlertFactory, CriticalAlert, WarningAlert, WatchAlert
from app.domain.entities import (
    Citizen,
    GeoPoint,
    PatternTraceEvent,
    RiskAssessment,
    RiskZone,
    Shelter,
    ZoneThresholds,
)
from app.domain.enums import RescueStatus, RiskLevel, SensorStatus, SensorType
from app.domain.evacuation import (
    AdvisoryStrategy,
    EvacuationPlan,
    EvacuationPlanner,
    EvacuationStrategy,
    FullEvacuationStrategy,
    PartialEvacuationStrategy,
)
from app.domain.observers import (
    AdminDashboardNotifier,
    CitizenNotifier,
    INotifier,
    NotificationEvent,
    RescueDispatcher,
    RiskObserver,
    RiskSubject,
)
from app.domain.rescue import (
    EvacuationProgress,
    InvalidStateTransitionError,
    RescueOperation,
)
from app.domain.risk_engine import EvaluationResult, IRiskEvaluator, RiskAssessmentEngine
from app.domain.sensors import RainfallSensor, Sensor, SlopeTiltSensor, SoilMoistureSensor
from app.domain.telemetry import (
    ITelemetry,
    TelemetryPacket,
    TelemetryValidationError,
    normalize_telemetry,
)
from app.domain.zone_states import (
    CriticalState,
    SafeState,
    StateTransitionContext,
    WarningState,
    WatchState,
    ZoneState,
    state_from_level,
)

__all__ = [
    "AdminDashboardNotifier",
    "AdvisoryStrategy",
    "Alert",
    "AlertFactory",
    "Citizen",
    "CitizenNotifier",
    "CriticalAlert",
    "CriticalState",
    "EvaluationResult",
    "EvacuationPlan",
    "EvacuationPlanner",
    "EvacuationProgress",
    "EvacuationStrategy",
    "FullEvacuationStrategy",
    "GeoPoint",
    "INotifier",
    "IRiskEvaluator",
    "ITelemetry",
    "InvalidStateTransitionError",
    "NotificationEvent",
    "PartialEvacuationStrategy",
    "PatternTraceEvent",
    "RainfallSensor",
    "RescueDispatcher",
    "RescueOperation",
    "RescueStatus",
    "RiskAssessment",
    "RiskAssessmentEngine",
    "RiskLevel",
    "RiskObserver",
    "RiskSubject",
    "RiskZone",
    "SafeState",
    "Sensor",
    "SensorStatus",
    "SensorType",
    "Shelter",
    "SlopeTiltSensor",
    "SoilMoistureSensor",
    "StateTransitionContext",
    "TelemetryPacket",
    "TelemetryValidationError",
    "WarningAlert",
    "WarningState",
    "WatchAlert",
    "WatchState",
    "ZoneState",
    "ZoneThresholds",
    "normalize_telemetry",
    "state_from_level",
]
