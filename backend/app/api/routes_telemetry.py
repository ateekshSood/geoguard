"""Telemetry ingestion endpoint (ITelemetry contract -> MonitoringService)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.deps import AppContainer, get_container
from app.api.schemas import TelemetryIn
from app.domain import TelemetryValidationError

router = APIRouter(prefix="/api/telemetry", tags=["Telemetry"])


@router.post("")
async def ingest_telemetry(
    payload: TelemetryIn,
    response: Response,
    async_queue: bool = Query(
        default=False,
        description="If true, enqueue onto the in-process asyncio.Queue and return 202 Accepted.",
    ),
    container: AppContainer = Depends(get_container),
):
    """Ingest a field sensor telemetry packet via MonitoringService."""
    try:
        result = await container.monitoring.ingest(
            zone_id=payload.zone_id,
            rainfall_mm_hr=payload.rainfall_mm_hr,
            soil_moisture=payload.soil_moisture_pct,
            slope_tilt_deg=payload.slope_tilt_deg,
            timestamp=payload.timestamp,
            async_queue=async_queue,
        )
    except TelemetryValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if async_queue:
        response.status_code = status.HTTP_202_ACCEPTED
    return result
