"""Dependency container wired onto FastAPI app.state."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request, WebSocket

from app.config import Settings
from app.persistence.repository import GeoGuardRepository
from app.services.monitoring import MonitoringService
from app.services.orchestrator import GeoGuardOrchestrator
from app.services.simulator_controller import SimulatorController
from app.services.ws_manager import WebSocketManager


@dataclass
class AppContainer:
    settings: Settings
    db_backend: str
    repository: GeoGuardRepository
    ws_manager: WebSocketManager
    orchestrator: GeoGuardOrchestrator
    monitoring: MonitoringService
    simulator: SimulatorController


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def get_ws_container(websocket: WebSocket) -> AppContainer:
    return websocket.app.state.container
