"""End-to-end integration tests for Phase 2: FastAPI REST, SQLAlchemy DB, asyncio.Queue, and WebSockets."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_geoguard.db"
    settings = Settings(
        database_url=f"sqlite:///{db_file}",
        data_dir=DATA_DIR,
        cors_origins=("http://localhost:5173",),
    )
    app = create_app(settings=settings)
    with TestClient(app) as tc:
        yield tc


def test_health_and_seeded_himalayan_data(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert res.json()["db_backend"] == "sqlite"

    zones = client.get("/api/zones").json()["zones"]
    assert len(zones) == 3
    zone_ids = {z["zone_id"] for z in zones}
    assert "zone-dehradun-mussoorie" in zone_ids
    assert "zone-joshimath" in zone_ids
    assert len(zones[0]["sensors"]) == 3

    teams = client.get("/api/rescue-teams").json()["teams"]
    assert len(teams) == 2


def test_full_escalation_fork_join_and_all_clear_workflow(client: TestClient) -> None:
    zone_id = "zone-dehradun-mussoorie"

    # 1. Safe -> Watch (rainfall > 80)
    r_watch = client.post(
        "/api/telemetry",
        json={
            "zone_id": zone_id,
            "rainfall_mm_hr": 88.0,
            "soil_moisture_pct": 0.62,  # Kaggle 0..1 normalized -> 62%
            "slope_tilt_deg": 12.5,
        },
    )
    assert r_watch.status_code == 200
    body = r_watch.json()
    assert body["current_state"] == "WatchState"
    assert body["alert"]["level"] == "WATCH"
    assert body["evacuation_plan"]["strategy_name"] == "AdvisoryStrategy"

    # 2. Watch -> Warning (soil moisture > 75%)
    r_warn = client.post(
        "/api/telemetry",
        json={
            "zone_id": zone_id,
            "rainfall_mm_hr": 110.0,
            "soil_moisture_pct": 81.0,
            "slope_tilt_deg": 19.0,
        },
    )
    assert r_warn.status_code == 200
    assert r_warn.json()["current_state"] == "WarningState"
    assert r_warn.json()["evacuation_plan"]["strategy_name"] == "PartialEvacuationStrategy"

    # 3. Warning -> Critical (slope tilt > 25 deg) -> triggers evacuation & creates RescueOperation
    r_crit = client.post(
        "/api/telemetry",
        json={
            "zone_id": zone_id,
            "rainfall_mm_hr": 138.0,
            "soil_moisture_pct": 91.0,
            "slope_tilt_deg": 29.4,
        },
    )
    assert r_crit.status_code == 200
    crit = r_crit.json()
    assert crit["current_state"] == "CriticalState"
    assert crit["evacuation_triggered"] is True
    assert crit["evacuation_plan"]["strategy_name"] == "FullEvacuationStrategy"
    assert crit["rescue_created"] is True
    op_id = crit["rescue_operation"]["operation_id"]
    assert crit["rescue_operation"]["status"] == "CREATED"

    # Verify Citizen View returns shelter route + active alert + active rescue
    citizen_view = client.get(f"/api/zones/{zone_id}/citizen-view").json()
    assert citizen_view["latest_alert"]["level"] == "CRITICAL"
    assert citizen_view["evacuation_plan"]["target_shelter"]["shelter_id"] == "shelter-rajpur-hall"
    assert citizen_view["active_rescue"]["operation_id"] == op_id

    # 4. Rescue FSM: illegal jump must return 409 Conflict
    illegal = client.post(
        f"/api/rescue-operations/{op_id}/transition",
        json={"action": "arrived_at_zone"},
    )
    assert illegal.status_code == 409

    # Assign -> EnRoute -> ActiveRescue
    assert client.post(
        f"/api/rescue-operations/{op_id}/assign",
        json={"team_id": "team-sdrf-alpha"},
    ).json()["status"] == "ASSIGNED"

    assert client.post(
        f"/api/rescue-operations/{op_id}/transition",
        json={"action": "team_departed"},
    ).json()["status"] == "EN_ROUTE"

    assert client.post(
        f"/api/rescue-operations/{op_id}/transition",
        json={"action": "arrived_at_zone"},
    ).json()["status"] == "ACTIVE_RESCUE"

    # Fork/Join check: cannot complete before citizens confirm
    premature = client.post(
        f"/api/rescue-operations/{op_id}/transition",
        json={"action": "all_citizens_evacuated"},
    )
    assert premature.status_code == 409

    # Citizens confirm evacuation on Citizen Portal track
    for cid in ("cit-ddn-01", "cit-ddn-02", "cit-ddn-03"):
        conf = client.post(
            f"/api/rescue-operations/{op_id}/confirm-evacuation",
            json={"citizen_id": cid},
        )
        assert conf.status_code == 200

    # Join closes -> Completed + metrics logged + team released
    done = client.post(
        f"/api/rescue-operations/{op_id}/transition",
        json={"action": "all_citizens_evacuated"},
    )
    assert done.status_code == 200
    assert done.json()["status"] == "COMPLETED"
    assert done.json()["metrics"]["citizens_confirmed"] == 3

    teams = {t["team_id"]: t for t in client.get("/api/rescue-teams").json()["teams"]}
    assert teams["team-sdrf-alpha"]["status"] == "AVAILABLE"

    # 5. Stabilized sensors + Admin All-Clear -> Critical -> Safe
    calm = client.post(
        "/api/telemetry",
        json={
            "zone_id": zone_id,
            "rainfall_mm_hr": 18.0,
            "soil_moisture_pct": 38.0,
            "slope_tilt_deg": 9.0,
        },
    )
    assert calm.json()["current_state"] == "CriticalState"  # Still awaits All Clear

    cleared = client.post(f"/api/zones/{zone_id}/all-clear")
    assert cleared.status_code == 200
    assert cleared.json()["current_state"] == "SafeState"

    # History persisted
    hist = client.get(f"/api/zones/{zone_id}/history").json()
    assert len(hist["telemetry"]) >= 4
    assert len(hist["pattern_traces"]) >= 5


def test_secondary_slide_abort_workflow(client: TestClient) -> None:
    zone_id = "zone-joshimath"

    crit = client.post(
        "/api/telemetry",
        json={
            "zone_id": zone_id,
            "rainfall_mm_hr": 150.0,
            "soil_moisture_pct": 94.0,
            "slope_tilt_deg": 32.0,
        },
    ).json()
    op_id = crit["rescue_operation"]["operation_id"]

    client.post(f"/api/rescue-operations/{op_id}/assign", json={"team_id": "team-ndrf-bravo"})
    client.post(f"/api/rescue-operations/{op_id}/transition", json={"action": "team_departed"})
    client.post(f"/api/rescue-operations/{op_id}/transition", json={"action": "arrived_at_zone"})

    # Severe secondary slide spike (>= 38 deg)
    spike = client.post(
        "/api/telemetry",
        json={
            "zone_id": zone_id,
            "rainfall_mm_hr": 175.0,
            "soil_moisture_pct": 98.0,
            "slope_tilt_deg": 42.5,
        },
    ).json()
    assert spike["secondary_slide_detected"] is True

    aborted = client.post(
        f"/api/rescue-operations/{op_id}/transition",
        json={"action": "abort_secondary_slide", "abort_reason": "Slope angle hit 42.5 deg"},
    )
    assert aborted.status_code == 200
    assert aborted.json()["status"] == "ABORTED"
    assert aborted.json()["metrics"]["outcome"] == "ABORTED"


def test_websocket_real_time_broadcasts(client: TestClient) -> None:
    zone_id = "zone-nainital"
    with (
        client.websocket_connect("/ws/admin") as ws_admin,
        client.websocket_connect(f"/ws/citizen/{zone_id}") as ws_citizen,
        client.websocket_connect("/ws/demo") as ws_demo,
    ):
        assert ws_admin.receive_json()["event"] == "connected"
        assert ws_citizen.receive_json()["event"] == "connected"
        assert ws_demo.receive_json()["event"] == "connected"

        client.post(
            "/api/telemetry",
            json={
                "zone_id": zone_id,
                "rainfall_mm_hr": 92.0,
                "soil_moisture_pct": 65.0,
                "slope_tilt_deg": 14.0,
            },
        )

        # Observer events (admin_alert, rescue_dispatch_notice) + telemetry_update arrive on /ws/admin
        admin_events = {ws_admin.receive_json()["event"] for _ in range(3)}
        assert "admin_alert" in admin_events
        assert "rescue_dispatch_notice" in admin_events
        assert "telemetry_update" in admin_events

        citizen_events = {ws_citizen.receive_json()["event"] for _ in range(2)}
        assert "citizen_alert" in citizen_events
        assert "telemetry_update" in citizen_events

        demo_events = {ws_demo.receive_json()["event"] for _ in range(4)}
        assert {"admin_alert", "citizen_alert", "rescue_dispatch_notice", "telemetry_update"} == demo_events


def test_async_queue_ingestion_and_admin_zone_crud(client: TestClient) -> None:
    # Create a new RiskZone via Admin API
    created = client.post(
        "/api/zones",
        json={
            "zone_id": "zone-chamoli-test",
            "name": "Chamoli Test Ridge",
            "lat": 30.40,
            "lon": 79.32,
            "thresholds": {"rainfall_watch": 65.0},
        },
    )
    assert created.status_code == 201
    assert created.json()["thresholds"]["rainfall_watch"] == 65.0

    # Patch thresholds
    patched = client.patch(
        "/api/zones/zone-chamoli-test/thresholds",
        json={"rainfall_watch": 70.0, "slope_tilt_critical": 22.0},
    )
    assert patched.status_code == 200
    assert patched.json()["thresholds"]["rainfall_watch"] == 70.0
    assert patched.json()["thresholds"]["slope_tilt_critical"] == 22.0

    # Queue telemetry asynchronously (202 Accepted) and confirm asyncio.Queue worker processes it
    queued = client.post(
        "/api/telemetry?async_queue=true",
        json={
            "zone_id": "zone-chamoli-test",
            "rainfall_mm_hr": 75.0,
            "soil_moisture_pct": 55.0,
            "slope_tilt_deg": 10.0,
        },
    )
    assert queued.status_code == 202
    assert queued.json()["status"] == "queued"

    # Wait briefly for in-process asyncio.Queue worker to persist WATCH state
    for _ in range(20):
        z = client.get("/api/zones/zone-chamoli-test").json()
        if z["risk_level"] == "WATCH":
            break
        time.sleep(0.05)
    assert client.get("/api/zones/zone-chamoli-test").json()["risk_level"] == "WATCH"
