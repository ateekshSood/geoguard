"""GeoGuard FastAPI application entrypoint and lifespan manager."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import AppContainer
from app.api.routes_rescue import router as rescue_router
from app.api.routes_simulator import router as simulator_router
from app.api.routes_telemetry import router as telemetry_router
from app.api.routes_ws import router as ws_router
from app.api.routes_zones import router as zones_router
from app.config import Settings
from app.persistence.database import (
    create_db_engine,
    create_session_factory,
    detect_db_backend,
    init_db,
)
from app.persistence.repository import GeoGuardRepository
from app.services.monitoring import MonitoringService
from app.services.orchestrator import GeoGuardOrchestrator
from app.services.simulator_controller import SimulatorController
from app.services.ws_manager import WebSocketManager


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.from_env()
    engine = create_db_engine(cfg.database_url)
    init_db(engine)
    db_backend = detect_db_backend(engine)
    session_factory = create_session_factory(engine)
    repository = GeoGuardRepository(session_factory)
    repository.seed_from_json(cfg.data_dir / "himalayan_zones_seed.json")

    ws_manager = WebSocketManager()
    orchestrator = GeoGuardOrchestrator(repository=repository, ws_manager=ws_manager)
    monitoring = MonitoringService(orchestrator=orchestrator)
    simulator = SimulatorController(
        data_dir=cfg.data_dir,
        monitoring=monitoring,
        ws_manager=ws_manager,
    )

    container = AppContainer(
        settings=cfg,
        db_backend=db_backend,
        repository=repository,
        ws_manager=ws_manager,
        orchestrator=orchestrator,
        monitoring=monitoring,
        simulator=simulator,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await orchestrator.start_worker()
        try:
            yield
        finally:
            await simulator.stop()
            await orchestrator.stop_worker()
            engine.dispose()

    app = FastAPI(
        title="GeoGuard Early Warning & Rescue API",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", tags=["System"])
    def health():
        return {
            "status": "ok",
            "db_backend": container.db_backend,
            "ws_connections": container.ws_manager.connection_counts(),
        }

    app.include_router(telemetry_router)
    app.include_router(zones_router)
    app.include_router(rescue_router)
    app.include_router(simulator_router)
    app.include_router(ws_router)

    return app


app = create_app()
