"""Phase 3 tests: SimulatorController REST/WS replay + standalone EdgeSensorNode CLI."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.simulator_controller import load_kaggle_csv
from simulator.edge_simulator import (
    ConsoleDryRunTransport,
    EdgeSensorNode,
    HttpTelemetryTransport,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_sim.db"
    settings = Settings(
        database_url=f"sqlite:///{db_file}",
        data_dir=DATA_DIR,
        cors_origins=("http://localhost:5173",),
    )
    app = create_app(settings=settings)
    with TestClient(app) as tc:
        yield tc


def test_simulator_status_lists_three_kaggle_scenarios(client: TestClient) -> None:
    res = client.get("/api/simulator/status")
    assert res.status_code == 200
    body = res.json()
    assert body["running"] is False
    names = {s["name"] for s in body["available_scenarios"]}
    assert {"normal", "escalation", "secondary_slide"}.issubset(names)


def test_simulator_manual_step_walks_escalation_states(client: TestClient) -> None:
    zone_id = "zone-dehradun-mussoorie"
    visited: list[str] = []

    for _ in range(9):
        res = client.post(
            "/api/simulator/step",
            json={"zone_id": zone_id, "scenario": "escalation"},
        )
        assert res.status_code == 200
        state = res.json()["evaluation"]["current_state"]
        if not visited or visited[-1] != state:
            visited.append(state)

    assert visited == ["SafeState", "WatchState", "WarningState", "CriticalState"]


def test_simulator_async_start_and_stop_replays_live(client: TestClient) -> None:
    zone_id = "zone-joshimath"

    started = client.post(
        "/api/simulator/start",
        json={
            "zone_id": zone_id,
            "scenario": "secondary_slide",
            "interval_sec": 0.05,
            "loop": False,
            "reset_zone": True,
        },
    )
    assert started.status_code == 200
    assert started.json()["running"] is True

    # Wait briefly for fast replay to reach CriticalState
    for _ in range(40):
        zone = client.get(f"/api/zones/{zone_id}").json()
        if zone["current_state"] == "CriticalState":
            break
        time.sleep(0.05)

    assert client.get(f"/api/zones/{zone_id}").json()["current_state"] == "CriticalState"

    stopped = client.post("/api/simulator/stop")
    assert stopped.status_code == 200
    assert stopped.json()["running"] is False


def test_standalone_edge_simulator_node_dry_run_and_http_transport(client: TestClient) -> None:
    rows = load_kaggle_csv(DATA_DIR / "scenario_normal.csv")[:3]

    # 1. Offline dry-run transport verifies Sensor hierarchy normalization (0.28 -> 28.0%)
    dry = ConsoleDryRunTransport()
    node = EdgeSensorNode(zone_id="zone-nainital", transport=dry)
    node.replay(rows, interval_sec=0.0, quiet=True)
    assert len(dry.sent_packets) == 3
    assert dry.sent_packets[0]["soil_moisture_pct"] == 28.0

    # 2. HTTP transport wired to live FastAPI TestClient
    http_transport = HttpTelemetryTransport(base_url="http://testserver", client=client)
    http_node = EdgeSensorNode(zone_id="zone-nainital", transport=http_transport)
    acks = http_node.replay(rows, interval_sec=0.0, quiet=True)
    assert len(acks) == 3
    assert all(a["current_state"] == "SafeState" for a in acks)
