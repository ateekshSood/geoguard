"""Unit tests for Phase 1 GeoGuard pure domain patterns and UML state machines."""

from __future__ import annotations

import asyncio
import csv
import json
from pathlib import Path

import pytest

from app.domain import (
    AdminDashboardNotifier,
    AdvisoryStrategy,
    AlertFactory,
    Citizen,
    CitizenNotifier,
    CriticalAlert,
    CriticalState,
    EvacuationPlanner,
    EvacuationProgress,
    FullEvacuationStrategy,
    GeoPoint,
    InvalidStateTransitionError,
    ITelemetry,
    NotificationEvent,
    PartialEvacuationStrategy,
    RainfallSensor,
    RescueDispatcher,
    RescueOperation,
    RescueStatus,
    RiskAssessmentEngine,
    RiskLevel,
    RiskSubject,
    RiskZone,
    SafeState,
    SensorStatus,
    SensorType,
    Shelter,
    SlopeTiltSensor,
    SoilMoistureSensor,
    TelemetryValidationError,
    WarningAlert,
    WatchAlert,
    normalize_telemetry,
)
    
DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def _make_sample_zone() -> RiskZone:
    sensors = [
        RainfallSensor(sensor_id="rain-01", zone_id="zone-dehradun-mussoorie"),
        SoilMoistureSensor(sensor_id="soil-01", zone_id="zone-dehradun-mussoorie"),
        SlopeTiltSensor(sensor_id="tilt-01", zone_id="zone-dehradun-mussoorie"),
    ]
    shelters = [
        Shelter(
            shelter_id="shelter-rajpur",
            name="Rajpur Community Relief Hall",
            location=GeoPoint(30.3885, 78.0920),
            capacity=350,
        ),
        Shelter(
            shelter_id="shelter-mussoorie",
            name="Mussoorie Library Assembly Ground",
            location=GeoPoint(30.4598, 78.0644),
            capacity=500,
        ),
    ]
    citizens = [
        Citizen("cit-01", "Aarav Rawat", "+91-98100-11001", GeoPoint(30.4030, 78.0875)),
        Citizen("cit-02", "Meera Bisht", "+91-98100-11002", GeoPoint(30.4012, 78.0891)),
    ]
    return RiskZone(
        zone_id="zone-dehradun-mussoorie",
        name="Dehradun–Mussoorie Road (NH-707A)",
        coordinates=GeoPoint(30.4021, 78.0880),
        current_state=SafeState(),
        sensors=sensors,
        citizens=citizens,
        shelters=shelters,
    )


# ---------------------------------------------------------------------------
# 1. Abstract Sensor Hierarchy & ITelemetry
# ---------------------------------------------------------------------------


def test_sensor_hierarchy_polymorphism_and_normalization() -> None:
    rain = RainfallSensor(sensor_id="r1", zone_id="z1")
    soil = SoilMoistureSensor(sensor_id="s1", zone_id="z1")
    tilt = SlopeTiltSensor(sensor_id="t1", zone_id="z1")

    assert rain.get_type() == SensorType.RAINFALL
    assert soil.get_type() == SensorType.SOIL_MOISTURE
    assert tilt.get_type() == SensorType.SLOPE_TILT

    assert rain.update_reading(88.456) == 88.46
    # Kaggle Soil_Saturation (0..1) automatically converts to percentage (0..100%)
    assert soil.update_reading(0.82) == 82.0
    assert tilt.update_reading(26.5) == 26.5

    rain.status = SensorStatus.OFFLINE
    with pytest.raises(RuntimeError, match="OFFLINE"):
        rain.update_reading(10.0)


def test_risk_zone_requires_at_least_one_sensor() -> None:
    with pytest.raises(ValueError, match="at least one attached Sensor"):
        RiskZone(
            zone_id="z-empty",
            name="Empty Zone",
            coordinates=GeoPoint(30.0, 78.0),
            current_state=SafeState(),
            sensors=[],
        )


def test_itelemetry_contract_and_bounds_validation() -> None:
    packet = normalize_telemetry(
        zone_id="zone-dehradun-mussoorie",
        rainfall_mm_hr=92.5,
        soil_moisture=0.79,
        slope_tilt_deg=18.2,
    )
    assert isinstance(packet, ITelemetry)
    assert packet.soil_moisture_pct == 79.0

    with pytest.raises(TelemetryValidationError):
        normalize_telemetry(
            zone_id="z1",
            rainfall_mm_hr=-5.0,
            soil_moisture=50.0,
            slope_tilt_deg=10.0,
        )

    with pytest.raises(TelemetryValidationError):
        normalize_telemetry(
            zone_id="z1",
            rainfall_mm_hr=20.0,
            soil_moisture=120.0,
            slope_tilt_deg=10.0,
        )


# ---------------------------------------------------------------------------
# 2. RiskZone State Machine (State Pattern) & RiskAssessmentEngine
# ---------------------------------------------------------------------------


def test_zone_state_machine_full_escalation_and_guarded_recovery() -> None:
    zone = _make_sample_zone()
    engine = RiskAssessmentEngine()

    # Safe stays Safe under normal readings
    r0 = engine.evaluate(
        zone,
        normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=25.0, soil_moisture=0.35, slope_tilt_deg=7.0),
    )
    assert zone.risk_level == RiskLevel.SAFE
    assert not r0.state_changed

    # Safe -> Watch when rainfall > 80 mm/hr
    r1 = engine.evaluate(
        zone,
        normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=85.0, soil_moisture=0.60, slope_tilt_deg=12.0),
    )
    assert zone.risk_level == RiskLevel.WATCH
    assert r1.state_changed

    # Watch -> Warning when soilMoisture > 75%
    r2 = engine.evaluate(
        zone,
        normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=105.0, soil_moisture=0.80, slope_tilt_deg=18.0),
    )
    assert zone.risk_level == RiskLevel.WARNING
    assert r2.state_changed

    # Warning -> Critical when slopeTilt > 25 deg (entry: triggerEvacuation, do: trackRescueOps)
    r3 = engine.evaluate(
        zone,
        normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=135.0, soil_moisture=0.90, slope_tilt_deg=28.0),
    )
    assert isinstance(zone.current_state, CriticalState)
    assert r3.assessment.is_critical()
    assert r3.evacuation_triggered
    assert r3.tracking_rescue_ops

    # Stabilized telemetry ALONE must NOT clear Critical without admin allClear
    zone.active_rescue_in_progress = True
    calm = normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=15.0, soil_moisture=0.35, slope_tilt_deg=8.0)
    engine.evaluate(zone, calm)
    assert zone.risk_level == RiskLevel.CRITICAL

    # Grant allClear while rescue is still active -> still Critical
    zone.grant_all_clear()
    engine.evaluate(zone, calm)
    assert zone.risk_level == RiskLevel.CRITICAL

    # Rescue finishes + allClear + stabilized -> Critical -> Safe
    zone.active_rescue_in_progress = False
    r_clear = engine.evaluate(zone, calm)
    assert zone.risk_level == RiskLevel.SAFE
    assert r_clear.state_changed
    assert len(zone.assessments) == 7


def test_zone_state_deescalation_and_secondary_slide_detection() -> None:
    zone = _make_sample_zone()
    engine = RiskAssessmentEngine()

    # Escalate to Warning
    engine.evaluate(
        zone,
        normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=90.0, soil_moisture=0.82, slope_tilt_deg=15.0),
    )
    assert zone.risk_level == RiskLevel.WARNING

    # Warning -> Watch when moistureDrops (< 60%)
    engine.evaluate(
        zone,
        normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=65.0, soil_moisture=0.52, slope_tilt_deg=12.0),
    )
    assert zone.risk_level == RiskLevel.WATCH

    # Watch -> Safe when conditionsNormal
    engine.evaluate(
        zone,
        normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=20.0, soil_moisture=0.40, slope_tilt_deg=8.0),
    )
    assert zone.risk_level == RiskLevel.SAFE

    # Sudden extreme spike jumps Safe -> Critical and detects severeSecondarySlide (>= 38 deg)
    r_spike = engine.evaluate(
        zone,
        normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=160.0, soil_moisture=0.95, slope_tilt_deg=42.0),
    )
    assert zone.risk_level == RiskLevel.CRITICAL
    assert r_spike.evacuation_triggered
    assert r_spike.secondary_slide_detected


def test_kaggle_escalation_csv_replays_through_all_four_states() -> None:
    zone = _make_sample_zone()
    engine = RiskAssessmentEngine()
    visited_levels: list[RiskLevel] = [zone.risk_level]

    with (DATA_DIR / "scenario_escalation.csv").open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            packet = normalize_telemetry(
                zone_id=zone.zone_id,
                rainfall_mm_hr=float(row["Rainfall_mm"]),
                soil_moisture=float(row["Soil_Saturation"]),
                slope_tilt_deg=float(row["Slope_Angle"]),
            )
            engine.evaluate(zone, packet)
            if visited_levels[-1] != zone.risk_level:
                visited_levels.append(zone.risk_level)

    assert visited_levels == [
        RiskLevel.SAFE,
        RiskLevel.WATCH,
        RiskLevel.WARNING,
        RiskLevel.CRITICAL,
    ]


# ---------------------------------------------------------------------------
# 3. Alert Factory & Evacuation Strategy Patterns
# ---------------------------------------------------------------------------


def test_alert_factory_creates_concrete_subclasses() -> None:
    zone = _make_sample_zone()
    engine = RiskAssessmentEngine()

    safe_res = engine.evaluate(
        zone,
        normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=15.0, soil_moisture=0.30, slope_tilt_deg=6.0),
    )
    assert AlertFactory.create_alert(RiskLevel.SAFE, zone, safe_res.assessment) is None

    watch_alert = AlertFactory.create_alert(RiskLevel.WATCH, zone, safe_res.assessment)
    warning_alert = AlertFactory.create_alert(RiskLevel.WARNING, zone, safe_res.assessment)
    critical_alert = AlertFactory.create_alert(RiskLevel.CRITICAL, zone, safe_res.assessment)

    assert isinstance(watch_alert, WatchAlert)
    assert isinstance(warning_alert, WarningAlert)
    assert isinstance(critical_alert, CriticalAlert)
    assert "sms" in critical_alert.channels
    assert "rescue_dispatch" in critical_alert.channels


def test_evacuation_strategy_dynamic_swapping_and_nearest_shelter() -> None:
    zone = _make_sample_zone()
    planner = EvacuationPlanner()

    planner.set_strategy(AdvisoryStrategy())
    adv_plan = planner.build_plan(zone)
    assert adv_plan.strategy_name == "AdvisoryStrategy"
    assert not adv_plan.requires_rescue_dispatch
    assert adv_plan.estimated_evacuees == 0

    planner.set_strategy(PartialEvacuationStrategy())
    partial_plan = planner.build_plan(zone)
    assert partial_plan.strategy_name == "PartialEvacuationStrategy"
    assert partial_plan.target_shelter is not None
    assert partial_plan.target_shelter.shelter_id == "shelter-rajpur"
    assert len(partial_plan.route_waypoints) == 3

    planner.set_strategy(FullEvacuationStrategy())
    full_plan = planner.build_plan(zone)
    assert full_plan.strategy_name == "FullEvacuationStrategy"
    assert full_plan.requires_rescue_dispatch
    assert full_plan.estimated_evacuees == len(zone.citizens)
    assert full_plan.distance_km > 0.0


# ---------------------------------------------------------------------------
# 4. Observer Pattern (asyncio parallel fan-out)
# ---------------------------------------------------------------------------


def test_observer_parallel_broadcast_and_unsubscribe() -> None:
    async def _run() -> None:
        zone = _make_sample_zone()
        engine = RiskAssessmentEngine()
        res = engine.evaluate(
            zone,
            normalize_telemetry(zone_id=zone.zone_id, rainfall_mm_hr=140.0, soil_moisture=0.92, slope_tilt_deg=30.0),
        )
        alert = AlertFactory.create_alert(RiskLevel.CRITICAL, zone, res.assessment)
        assert alert is not None

        planner = EvacuationPlanner()
        planner.select_strategy_for_level(RiskLevel.CRITICAL)
        plan = planner.build_plan(zone)

        subject = RiskSubject()
        citizen_obs = CitizenNotifier()
        rescue_obs = RescueDispatcher()
        admin_obs = AdminDashboardNotifier()

        subject.subscribe(citizen_obs)
        subject.subscribe(rescue_obs)
        subject.subscribe(admin_obs)

        receipts = await subject.notify_observers(
            NotificationEvent(zone=zone, alert=alert, evacuation_plan=plan, traces=res.traces)
        )
        assert len(receipts) == 3
        assert citizen_obs.delivered_messages[0]["recipient_count"] == 2
        assert rescue_obs.dispatches[0]["mode"] == "DISPATCH"
        assert admin_obs.dashboard_events[0]["state"] == "CriticalState"

        # Unsubscribe rescue_obs and confirm only 2 observers receive subsequent broadcast
        subject.unsubscribe(rescue_obs)
        receipts_after = await subject.notify_observers(
            NotificationEvent(zone=zone, alert=alert, evacuation_plan=plan)
        )
        assert len(receipts_after) == 2
        assert len(rescue_obs.dispatches) == 1

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# 5. RescueOperation State Machine & Fork/Join Closed Loop
# ---------------------------------------------------------------------------


def test_rescue_operation_legal_lifecycle_and_fork_join() -> None:
    zone = _make_sample_zone()
    planner = EvacuationPlanner(FullEvacuationStrategy())
    plan = planner.build_plan(zone)

    op = RescueOperation(
        zone_id=zone.zone_id,
        alert_id="alt-crit-01",
        evacuation_plan=plan,
        evacuation_progress=EvacuationProgress(
            expected_citizen_ids=tuple(c.citizen_id for c in zone.citizens)
        ),
    )
    assert op.status == RescueStatus.CREATED

    # Illegal jump: Created -> ActiveRescue must fail
    with pytest.raises(InvalidStateTransitionError):
        op.arrived_at_zone()

    assert op.assign_team("team-sdrf-alpha") == RescueStatus.ASSIGNED
    assert op.team_departed() == RescueStatus.EN_ROUTE
    assert op.arrived_at_zone() == RescueStatus.ACTIVE_RESCUE

    # Fork/Join enforcement: cannot complete until citizens confirm (unless on_site_override=True)
    op.confirm_citizen_evacuated("cit-01")
    with pytest.raises(InvalidStateTransitionError, match="Fork/Join incomplete"):
        op.all_citizens_evacuated()

    # Second citizen confirms -> Join satisfied -> Completed with logged metrics
    op.confirm_citizen_evacuated("cit-02")
    assert op.all_citizens_evacuated() == RescueStatus.COMPLETED
    assert op.metrics is not None
    assert op.metrics["outcome"] == "COMPLETED"
    assert op.metrics["citizens_confirmed"] == 2

    # Terminal state cannot abort
    with pytest.raises(InvalidStateTransitionError):
        op.abort_secondary_slide()


def test_rescue_operation_secondary_slide_abort_path() -> None:
    zone = _make_sample_zone()
    plan = EvacuationPlanner(FullEvacuationStrategy()).build_plan(zone)
    op = RescueOperation(zone_id=zone.zone_id, alert_id="alt-crit-02", evacuation_plan=plan)

    op.assign_team("team-ndrf-bravo")
    op.team_departed()
    op.arrived_at_zone()

    assert op.abort_secondary_slide("Tilt exceeded 38 deg") == RescueStatus.ABORTED
    assert op.metrics is not None
    assert op.metrics["outcome"] == "ABORTED"


def test_himalayan_seed_json_integrity() -> None:
    seed = json.loads((DATA_DIR / "himalayan_zones_seed.json").read_text(encoding="utf-8"))
    assert len(seed["zones"]) == 3
    assert len(seed["rescue_teams"]) == 2
