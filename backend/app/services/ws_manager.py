"""Async WebSocket room manager pushing real-time updates to Admin, Citizen, Rescue, and Demo UIs."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class WebSocketManager:
    """Manages active WebSocket connections grouped by logical channel/room."""

    def __init__(self) -> None:
        self._rooms: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, room: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._rooms[room].add(websocket)

    def disconnect(self, room: str, websocket: WebSocket) -> None:
        sockets = self._rooms.get(room)
        if sockets is not None:
            sockets.discard(websocket)
            if not sockets:
                self._rooms.pop(room, None)

    def connection_counts(self) -> dict[str, int]:
        return {room: len(sockets) for room, sockets in self._rooms.items()}

    async def broadcast(self, rooms: list[str], payload: dict[str, Any]) -> None:
        """Broadcast JSON payload concurrently to all unique sockets across target rooms."""
        targets: list[tuple[str, WebSocket]] = []
        seen: set[int] = set()
        for room in rooms:
            for ws in list(self._rooms.get(room, ())):
                ws_id = id(ws)
                if ws_id not in seen:
                    seen.add(ws_id)
                    targets.append((room, ws))

        if not targets:
            return

        async def _send(room: str, ws: WebSocket) -> None:
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(room, ws)

        await asyncio.gather(*(_send(room, ws) for room, ws in targets), return_exceptions=True)
