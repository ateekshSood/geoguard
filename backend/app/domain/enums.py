"""Core domain enumerations shared across GeoGuard."""

from enum import StrEnum


class RiskLevel(StrEnum):
    """Standardized severity tiers aligned across RiskEngine, ZoneState, Alerts, and UI."""

    SAFE = "SAFE"
    WATCH = "WATCH"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class SensorType(StrEnum):
    """Supported physical/simulated field sensor categories."""

    RAINFALL = "RAINFALL"
    SOIL_MOISTURE = "SOIL_MOISTURE"
    SLOPE_TILT = "SLOPE_TILT"


class SensorStatus(StrEnum):
    """Operational health status of an individual field sensor."""

    ONLINE = "ONLINE"
    DEGRADED = "DEGRADED"
    OFFLINE = "OFFLINE"


class RescueStatus(StrEnum):
    """Legal states in the RescueOperation finite state machine."""

    CREATED = "CREATED"
    ASSIGNED = "ASSIGNED"
    EN_ROUTE = "EN_ROUTE"
    ACTIVE_RESCUE = "ACTIVE_RESCUE"
    COMPLETED = "COMPLETED"
    ABORTED = "ABORTED"
