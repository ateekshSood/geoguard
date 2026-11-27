"""RescueOperation State Machine & Citizen Fork/Join confirmation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import AppContainer, get_container
from app.api.schemas import CitizenConfirmIn, RescueAssignIn, RescueTransitionIn
from app.domain import InvalidStateTransitionError
from app.persistence.repository import serialize_rescue_op

router = APIRouter(prefix="/api", tags=["Rescue"])


@router.get("/rescue-teams")
def list_rescue_teams(container: AppContainer = Depends(get_container)):
    return {"teams": container.repository.list_rescue_teams()}


@router.get("/rescue-operations")
def list_rescue_operations(
    zone_id: str | None = Query(default=None),
    team_id: str | None = Query(default=None),
    container: AppContainer = Depends(get_container),
):
    ops = container.repository.list_rescue_operations(zone_id=zone_id, team_id=team_id)
    return {"operations": [serialize_rescue_op(op) for op in ops]}


@router.post("/rescue-operations/{op_id}/assign")
async def assign_rescue_team(
    op_id: str,
    payload: RescueAssignIn,
    container: AppContainer = Depends(get_container),
):
    try:
        return await container.orchestrator.assign_rescue_team(op_id, payload.team_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/rescue-operations/{op_id}/transition")
async def transition_rescue_operation(
    op_id: str,
    payload: RescueTransitionIn,
    container: AppContainer = Depends(get_container),
):
    try:
        return await container.orchestrator.transition_rescue(
            op_id,
            payload.action,
            on_site_override=payload.on_site_override,
            abort_reason=payload.abort_reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/rescue-operations/{op_id}/confirm-evacuation")
async def confirm_citizen_evacuation(
    op_id: str,
    payload: CitizenConfirmIn,
    container: AppContainer = Depends(get_container),
):
    try:
        return await container.orchestrator.confirm_citizen_evacuation(op_id, payload.citizen_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
