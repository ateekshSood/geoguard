"""Demo Scenario Switcher & Edge Simulator Control REST endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import AppContainer, get_container

router = APIRouter(prefix="/api/simulator", tags=["Simulator"])


class SimulatorStartIn(BaseModel):
    zone_id: str = Field(default="zone-dehradun-mussoorie", min_length=1)
    scenario: str = Field(default="escalation", min_length=1)
    interval_sec: float = Field(default=2.0, ge=0.05, le=30.0)
    loop: bool = False
    reset_zone: bool = True
    async_queue: bool = False


class SimulatorStepIn(BaseModel):
    zone_id: str = Field(default="zone-dehradun-mussoorie", min_length=1)
    scenario: str = Field(default="escalation", min_length=1)


@router.get("/status")
def get_simulator_status(container: AppContainer = Depends(get_container)):
    return container.simulator.status()


@router.post("/start")
async def start_simulator(
    payload: SimulatorStartIn,
    container: AppContainer = Depends(get_container),
):
    if container.repository.get_zone(payload.zone_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Zone '{payload.zone_id}' not found",
        )
    if payload.reset_zone:
        container.repository.reset_zone_for_demo(payload.zone_id)
    try:
        return await container.simulator.start(
            zone_id=payload.zone_id,
            scenario=payload.scenario,
            interval_sec=payload.interval_sec,
            loop=payload.loop,
            async_queue=payload.async_queue,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/stop")
async def stop_simulator(container: AppContainer = Depends(get_container)):
    return await container.simulator.stop()


@router.post("/step")
async def step_simulator(
    payload: SimulatorStepIn,
    container: AppContainer = Depends(get_container),
):
    if container.repository.get_zone(payload.zone_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Zone '{payload.zone_id}' not found",
        )
    try:
        return await container.simulator.step_once(
            zone_id=payload.zone_id,
            scenario=payload.scenario,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
