"""ITelemetry contract, validation, and normalization for incoming sensor packets."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol, runtime_checkable


@runtime_checkable
class ITelemetry(Protocol):
    """Standardized telemetry payload contract between edge sensors and the backend."""

    zone_id: str
    rainfall_mm_hr: float
    soil_moisture_pct: float
    slope_tilt_deg: float
    timestamp: datetime


class TelemetryValidationError(ValueError):
    """Raised when an incoming telemetry packet violates physical sensor bounds."""


@dataclass(frozen=True, slots=True)
class TelemetryPacket:
    """Validated, normalized telemetry snapshot implementing ITelemetry."""

    zone_id: str
    rainfall_mm_hr: float
    soil_moisture_pct: float
    slope_tilt_deg: float
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not self.zone_id or not self.zone_id.strip():
            raise TelemetryValidationError("zone_id must be a non-empty string")
        if self.rainfall_mm_hr < 0.0 or self.rainfall_mm_hr > 500.0:
            raise TelemetryValidationError(
                f"rainfall_mm_hr={self.rainfall_mm_hr} out of valid range [0, 500]"
            )
        if self.soil_moisture_pct < 0.0 or self.soil_moisture_pct > 100.0:
            raise TelemetryValidationError(
                f"soil_moisture_pct={self.soil_moisture_pct} out of valid range [0, 100]"
            )
        if self.slope_tilt_deg < 0.0 or self.slope_tilt_deg > 90.0:
            raise TelemetryValidationError(
                f"slope_tilt_deg={self.slope_tilt_deg} out of valid range [0, 90]"
            )


def normalize_telemetry(
    *,
    zone_id: str,
    rainfall_mm_hr: float,
    soil_moisture: float,
    slope_tilt_deg: float,
    timestamp: datetime | None = None,
) -> TelemetryPacket:
    """Normalize raw readings (e.g., Kaggle Soil_Saturation 0..1 -> 0..100%) into a TelemetryPacket."""
    moisture_pct = soil_moisture * 100.0 if 0.0 <= soil_moisture <= 1.0 else soil_moisture
    return TelemetryPacket(
        zone_id=zone_id.strip(),
        rainfall_mm_hr=round(float(rainfall_mm_hr), 2),
        soil_moisture_pct=round(float(moisture_pct), 2),
        slope_tilt_deg=round(float(slope_tilt_deg), 2),
        timestamp=timestamp or datetime.now(UTC),
    )
