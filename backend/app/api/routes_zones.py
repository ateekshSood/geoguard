"""Admin & Citizen RiskZone REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import AppContainer, get_container
from app.api.schemas import ThresholdsPatchIn, ZoneCreateIn
from app.domain import EvacuationPlanner, ZoneThresholds
from app.persistence.repository import serialize_plan, serialize_rescue_op, serialize_zone

router = APIRouter(prefix="/api/zones", tags=["Zones"])


@router.get("")
def list_zones(container: AppContainer = Depends(get_container)):
    return {"zones": container.repository.list_zones_serialized()}


@router.get("/{zone_id}")
def get_zone(zone_id: str, container: AppContainer = Depends(get_container)):
    zones = {z["zone_id"]: z for z in container.repository.list_zones_serialized()}
    if zone_id not in zones:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Zone '{zone_id}' not found")
    return zones[zone_id]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_zone(payload: ZoneCreateIn, container: AppContainer = Depends(get_container)):
    thresholds = ZoneThresholds()
    if payload.thresholds is not None:
        for k, v in payload.thresholds.model_dump(exclude_none=True).items():
            setattr(thresholds, k, v)
    try:
        zone = container.repository.create_zone(
            zone_id=payload.zone_id,
            name=payload.name,
            region=payload.region,
            lat=payload.lat,
            lon=payload.lon,
            polygon=[p.model_dump() for p in payload.polygon],
            thresholds=thresholds,
            shelters=[s.model_dump() for s in payload.shelters],
            citizens=[c.model_dump() for c in payload.citizens],
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    serialized = serialize_zone(zone)
    await container.ws_manager.broadcast(
        ["admin", "demo"],
        {"event": "zone_created", "data": serialized},
    )
    return serialized


@router.patch("/{zone_id}/thresholds")
async def update_zone_thresholds(
    zone_id: str,
    patch: ThresholdsPatchIn,
    container: AppContainer = Depends(get_container),
):
    updates = patch.model_dump(exclude_none=True)
    zone = container.repository.update_thresholds(zone_id, updates)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Zone '{zone_id}' not found")

    serialized = serialize_zone(zone)
    await container.ws_manager.broadcast(
        ["admin", f"citizen:{zone_id}", "demo"],
        {"event": "zone_thresholds_updated", "data": serialized},
    )
    return serialized


@router.post("/{zone_id}/all-clear")
async def grant_zone_all_clear(zone_id: str, container: AppContainer = Depends(get_container)):
    try:
        return await container.orchestrator.grant_all_clear(zone_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{zone_id}/reset")
async def reset_zone_demo(zone_id: str, container: AppContainer = Depends(get_container)):
    zone = container.repository.reset_zone_for_demo(zone_id)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Zone '{zone_id}' not found")
    serialized = serialize_zone(zone)
    await container.ws_manager.broadcast(
        ["admin", f"citizen:{zone_id}", "rescue:all", "demo"],
        {"event": "zone_reset", "data": serialized},
    )
    return serialized


@router.get("/{zone_id}/history")
def get_zone_history(
    zone_id: str,
    limit: int = Query(default=30, ge=1, le=200),
    container: AppContainer = Depends(get_container),
):
    if container.repository.get_zone(zone_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Zone '{zone_id}' not found")
    return container.repository.get_zone_history(zone_id, limit=limit)


@router.get("/{zone_id}/citizen-view")
def get_citizen_view(zone_id: str, container: AppContainer = Depends(get_container)):
    zone = container.repository.get_zone(zone_id)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Zone '{zone_id}' not found")

    planner = EvacuationPlanner()
    planner.select_strategy_for_level(zone.risk_level)
    plan = planner.build_plan(zone)
    latest_alert = container.repository.get_latest_alert(zone_id)
    active_rescue = container.repository.get_active_rescue_for_zone(zone_id)

    zones_map = {z["zone_id"]: z for z in container.repository.list_zones_serialized()}
    return {
        "zone": zones_map[zone_id],
        "latest_alert": latest_alert,
        "evacuation_plan": serialize_plan(plan),
        "active_rescue": serialize_rescue_op(active_rescue) if active_rescue else None,
    }
