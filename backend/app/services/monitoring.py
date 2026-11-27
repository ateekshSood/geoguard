"""MonitoringService (Template Section 1): validates, normalizes, and forwards telemetry."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.domain import TelemetryPacket, normalize_telemetry
from app.services.orchestrator import GeoGuardOrchestrator


class MonitoringService:
    """Data normalization boundary sitting between raw edge packets and the Risk Engine."""

    def __init__(self, orchestrator: GeoGuardOrchestrator) -> None:
        self._orchestrator = orchestrator

    def normalize(
        self,
        *,
        zone_id: str,
        rainfall_mm_hr: float,
        soil_moisture: float,
        slope_tilt_deg: float,
        timestamp: datetime | None = None,
    ) -> TelemetryPacket:
        """Validate physical bounds and normalize units (e.g., 0..1 saturation -> 0..100%)."""
        return normalize_telemetry(
            zone_id=zone_id,
            rainfall_mm_hr=rainfall_mm_hr,
            soil_moisture=soil_moisture,
            slope_tilt_deg=slope_tilt_deg,
            timestamp=timestamp,
        )

    async def ingest(
        self,
        *,
        zone_id: str,
        rainfall_mm_hr: float,
        soil_moisture: float,
        slope_tilt_deg: float,
        timestamp: datetime | None = None,
        async_queue: bool = False,
    ) -> dict[str, Any]:
        """Normalize incoming packet and forward to RiskAssessmentEngine via evaluate(zoneId, data)."""
        packet = self.normalize(
            zone_id=zone_id,
            rainfall_mm_hr=rainfall_mm_hr,
            soil_moisture=soil_moisture,
            slope_tilt_deg=slope_tilt_deg,
            timestamp=timestamp,
        )
        if async_queue:
            qsize = await self._orchestrator.enqueue_telemetry(packet)
            return {
                "status": "queued",
                "zone_id": packet.zone_id,
                "queue_depth": qsize,
                "normalized_telemetry": {
                    "rainfall_mm_hr": packet.rainfall_mm_hr,
                    "soil_moisture_pct": packet.soil_moisture_pct,
                    "slope_tilt_deg": packet.slope_tilt_deg,
                    "timestamp": packet.timestamp.isoformat(),
                },
            }

        return await self._orchestrator.evaluate(packet.zone_id, packet)
