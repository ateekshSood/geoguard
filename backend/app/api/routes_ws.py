"""Real-time WebSocket channels for Admin, Citizen, Rescue, and Unified Demo portals."""

from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.deps import get_ws_container

router = APIRouter(tags=["WebSockets"])


async def _serve_room(websocket: WebSocket, room: str) -> None:
    container = get_ws_container(websocket)
    await container.ws_manager.connect(room, websocket)
    await websocket.send_json({"event": "connected", "room": room})
    try:
        while True:
            # Keep connection alive and reply to optional client pings
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"event": "pong", "room": room})
    except WebSocketDisconnect:
        container.ws_manager.disconnect(room, websocket)


@router.websocket("/ws/admin")
async def ws_admin(websocket: WebSocket) -> None:
    await _serve_room(websocket, "admin")


@router.websocket("/ws/citizen/{zone_id}")
async def ws_citizen(websocket: WebSocket, zone_id: str) -> None:
    await _serve_room(websocket, f"citizen:{zone_id}")


@router.websocket("/ws/rescue/{team_id}")
async def ws_rescue(websocket: WebSocket, team_id: str) -> None:
    await _serve_room(websocket, f"rescue:{team_id}")


@router.websocket("/ws/demo")
async def ws_demo(websocket: WebSocket) -> None:
    await _serve_room(websocket, "demo")
