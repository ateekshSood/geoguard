"""Repository bridging SQLAlchemy ORM records with pure Phase 1 domain objects."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.domain import (
    Alert,
    Citizen,
    EvacuationPlan,
    EvacuationProgress,
    GeoPoint,
    PatternTraceEvent,
    RainfallSensor,
    RescueOperation,
    RescueStatus,
    RiskAssessment,
    RiskLevel,
    RiskZone,
    Sensor,
    SensorStatus,
    SensorType,
    Shelter,
    SlopeTiltSensor,
    SoilMoistureSensor,
    TelemetryPacket,
    ZoneThresholds,
    state_from_level,
)
from app.persistence.models import (
    AlertRecord,
    CitizenRecord,
    PatternTraceRecord,
    RescueOperationRecord,
    RescueTeamRecord,
    RiskAssessmentRecord,
    SensorRecord,
    ShelterRecord,
    TelemetryLogRecord,
    ZoneRecord,
)

ACTIVE_RESCUE_STATUSES = {
    RescueStatus.CREATED.value,
    RescueStatus.ASSIGNED.value,
    RescueStatus.EN_ROUTE.value,
    RescueStatus.ACTIVE_RESCUE.value,
}


def serialize_plan(plan: EvacuationPlan | None) -> dict[str, Any] | None:
    if plan is None:
        return None
    return {
        "plan_id": plan.plan_id,
        "zone_id": plan.zone_id,
        "strategy_name": plan.strategy_name,
        "level": plan.level.value,
        "summary": plan.summary,
        "instructions": list(plan.instructions),
        "target_shelter": (
            {
                "shelter_id": plan.target_shelter.shelter_id,
                "name": plan.target_shelter.name,
                "location": {
                    "lat": plan.target_shelter.location.lat,
                    "lon": plan.target_shelter.location.lon,
                },
                "capacity": plan.target_shelter.capacity,
            }
            if plan.target_shelter
            else None
        ),
        "route_waypoints": [{"lat": p.lat, "lon": p.lon} for p in plan.route_waypoints],
        "distance_km": plan.distance_km,
        "estimated_evacuees": plan.estimated_evacuees,
        "requires_rescue_dispatch": plan.requires_rescue_dispatch,
    }


def deserialize_plan(raw: dict[str, Any]) -> EvacuationPlan:
    shelter_data = raw.get("target_shelter")
    shelter = (
        Shelter(
            shelter_id=shelter_data["shelter_id"],
            name=shelter_data["name"],
            location=GeoPoint(
                lat=shelter_data["location"]["lat"],
                lon=shelter_data["location"]["lon"],
            ),
            capacity=int(shelter_data["capacity"]),
        )
        if shelter_data
        else None
    )
    waypoints = tuple(GeoPoint(lat=p["lat"], lon=p["lon"]) for p in raw.get("route_waypoints", []))
    return EvacuationPlan(
        plan_id=raw["plan_id"],
        zone_id=raw["zone_id"],
        strategy_name=raw["strategy_name"],
        level=RiskLevel(raw["level"]),
        summary=raw["summary"],
        instructions=tuple(raw.get("instructions", [])),
        target_shelter=shelter,
        route_waypoints=waypoints,
        distance_km=float(raw.get("distance_km", 0.0)),
        estimated_evacuees=int(raw.get("estimated_evacuees", 0)),
        requires_rescue_dispatch=bool(raw.get("requires_rescue_dispatch", False)),
    )


def _sensor_record_to_domain(rec: SensorRecord) -> Sensor:
    s_type = SensorType(rec.sensor_type)
    status = SensorStatus(rec.status)
    cls_map: dict[SensorType, type[Sensor]] = {
        SensorType.RAINFALL: RainfallSensor,
        SensorType.SOIL_MOISTURE: SoilMoistureSensor,
        SensorType.SLOPE_TILT: SlopeTiltSensor,
    }
    sensor = cls_map[s_type](sensor_id=rec.sensor_id, zone_id=rec.zone_id, status=status)
    sensor._last_reading = rec.last_reading
    return sensor


def _zone_record_to_domain(rec: ZoneRecord) -> RiskZone:
    thresholds = ZoneThresholds(**json.loads(rec.thresholds_json))
    polygon = [GeoPoint(lat=p["lat"], lon=p["lon"]) for p in json.loads(rec.polygon_json)]
    sensors = [_sensor_record_to_domain(s) for s in rec.sensors]
    shelters = [
        Shelter(
            shelter_id=sh.shelter_id,
            name=sh.name,
            location=GeoPoint(lat=sh.lat, lon=sh.lon),
            capacity=sh.capacity,
        )
        for sh in rec.shelters
    ]
    citizens = [
        Citizen(
            citizen_id=c.citizen_id,
            name=c.name,
            phone=c.phone,
            location=GeoPoint(lat=c.lat, lon=c.lon),
        )
        for c in rec.citizens
    ]
    return RiskZone(
        zone_id=rec.zone_id,
        name=rec.name,
        region=rec.region,
        coordinates=GeoPoint(lat=rec.lat, lon=rec.lon),
        polygon=polygon,
        thresholds=thresholds,
        current_state=state_from_level(RiskLevel(rec.current_level)),
        sensors=sensors,
        shelters=shelters,
        citizens=citizens,
        all_clear_granted=rec.all_clear_granted,
        active_rescue_in_progress=rec.active_rescue_in_progress,
    )


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _rescue_record_to_domain(rec: RescueOperationRecord) -> RescueOperation:
    plan = deserialize_plan(json.loads(rec.evacuation_plan_json))
    expected = tuple(json.loads(rec.expected_citizens_json))
    confirmed = set(json.loads(rec.confirmed_citizens_json))
    created_at = _ensure_utc(rec.created_at) or datetime.now(UTC)
    return RescueOperation(
        operation_id=rec.operation_id,
        zone_id=rec.zone_id,
        alert_id=rec.alert_id,
        evacuation_plan=plan,
        assigned_team_id=rec.assigned_team_id,
        status=RescueStatus(rec.status),
        evacuation_progress=EvacuationProgress(
            expected_citizen_ids=expected,
            confirmed_citizen_ids=confirmed,
        ),
        created_at=created_at,
        completed_at=_ensure_utc(rec.completed_at),
        abort_reason=rec.abort_reason,
        status_log=json.loads(rec.status_log_json),
        metrics=json.loads(rec.metrics_json) if rec.metrics_json else None,
    )


def serialize_zone(
    zone: RiskZone,
    *,
    latest_telemetry: dict[str, Any] | None = None,
    latest_score: float = 0.0,
) -> dict[str, Any]:
    return {
        "zone_id": zone.zone_id,
        "name": zone.name,
        "region": zone.region,
        "coordinates": {"lat": zone.coordinates.lat, "lon": zone.coordinates.lon},
        "polygon": [{"lat": p.lat, "lon": p.lon} for p in zone.polygon],
        "current_state": zone.current_state.name,
        "risk_level": zone.risk_level.value,
        "risk_score": latest_score,
        "all_clear_granted": zone.all_clear_granted,
        "active_rescue_in_progress": zone.active_rescue_in_progress,
        "thresholds": asdict(zone.thresholds),
        "sensors": [
            {
                "sensor_id": s.sensor_id,
                "type": s.get_type().value,
                "unit": s.unit,
                "status": s.status.value,
                "last_reading": s.read_data(),
            }
            for s in zone.sensors
        ],
        "shelters": [
            {
                "shelter_id": sh.shelter_id,
                "name": sh.name,
                "location": {"lat": sh.location.lat, "lon": sh.location.lon},
                "capacity": sh.capacity,
            }
            for sh in zone.shelters
        ],
        "citizens": [
            {
                "citizen_id": c.citizen_id,
                "name": c.name,
                "phone": c.phone,
                "location": {"lat": c.location.lat, "lon": c.location.lon},
            }
            for c in zone.citizens
        ],
        "latest_telemetry": latest_telemetry,
    }


def serialize_rescue_op(op: RescueOperation) -> dict[str, Any]:
    return {
        "operation_id": op.operation_id,
        "zone_id": op.zone_id,
        "alert_id": op.alert_id,
        "assigned_team_id": op.assigned_team_id,
        "status": op.status.value,
        "evacuation_plan": serialize_plan(op.evacuation_plan),
        "evacuation_progress": {
            "expected_citizen_ids": list(op.evacuation_progress.expected_citizen_ids),
            "confirmed_citizen_ids": sorted(op.evacuation_progress.confirmed_citizen_ids),
            "confirmed_count": op.evacuation_progress.confirmed_count,
            "total_citizens": op.evacuation_progress.total_citizens,
            "is_all_confirmed": op.evacuation_progress.is_all_confirmed,
        },
        "created_at": op.created_at.isoformat(),
        "completed_at": op.completed_at.isoformat() if op.completed_at else None,
        "abort_reason": op.abort_reason,
        "status_log": op.status_log,
        "metrics": op.metrics,
    }


class GeoGuardRepository:
    """Data-access layer persisting RiskZones, telemetry, alerts, traces, and RescueOperations."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def seed_from_json(self, seed_path: Path) -> None:
        """Idempotently load Himalayan risk zones, shelters, citizens, sensors, and rescue teams."""
        if not seed_path.exists():
            return
        data = json.loads(seed_path.read_text(encoding="utf-8"))

        with self._session_factory() as session:
            for z in data.get("zones", []):
                if session.get(ZoneRecord, z["zone_id"]) is not None:
                    continue
                zone_rec = ZoneRecord(
                    zone_id=z["zone_id"],
                    name=z["name"],
                    region=z.get("region", "Uttarakhand, India"),
                    lat=z["coordinates"]["lat"],
                    lon=z["coordinates"]["lon"],
                    polygon_json=json.dumps(z.get("polygon", [])),
                    thresholds_json=json.dumps(z.get("thresholds", asdict(ZoneThresholds()))),
                    current_level=RiskLevel.SAFE.value,
                )
                session.add(zone_rec)

                # Attach 3 polymorphic field sensors (1..* aggregation)
                for s_type, suffix in (
                    (SensorType.RAINFALL, "rain"),
                    (SensorType.SOIL_MOISTURE, "soil"),
                    (SensorType.SLOPE_TILT, "tilt"),
                ):
                    session.add(
                        SensorRecord(
                            sensor_id=f"sns-{z['zone_id']}-{suffix}",
                            zone_id=z["zone_id"],
                            sensor_type=s_type.value,
                            status=SensorStatus.ONLINE.value,
                            last_reading=0.0,
                        )
                    )

                for sh in z.get("shelters", []):
                    session.add(
                        ShelterRecord(
                            shelter_id=sh["shelter_id"],
                            zone_id=z["zone_id"],
                            name=sh["name"],
                            lat=sh["location"]["lat"],
                            lon=sh["location"]["lon"],
                            capacity=int(sh.get("capacity", 250)),
                        )
                    )

                for c in z.get("citizens", []):
                    session.add(
                        CitizenRecord(
                            citizen_id=c["citizen_id"],
                            zone_id=z["zone_id"],
                            name=c["name"],
                            phone=c["phone"],
                            lat=c["location"]["lat"],
                            lon=c["location"]["lon"],
                        )
                    )

            for team in data.get("rescue_teams", []):
                if session.get(RescueTeamRecord, team["team_id"]) is not None:
                    continue
                session.add(
                    RescueTeamRecord(
                        team_id=team["team_id"],
                        name=team["name"],
                        base_lat=team["base_location"]["lat"],
                        base_lon=team["base_location"]["lon"],
                        members_count=int(team.get("members_count", 12)),
                        status="AVAILABLE",
                    )
                )

            session.commit()

    def _load_zone_stmt(self, zone_id: str | None = None):
        stmt = select(ZoneRecord).options(
            selectinload(ZoneRecord.sensors),
            selectinload(ZoneRecord.shelters),
            selectinload(ZoneRecord.citizens),
        )
        if zone_id is not None:
            stmt = stmt.where(ZoneRecord.zone_id == zone_id)
        return stmt

    def get_zone(self, zone_id: str) -> RiskZone | None:
        with self._session_factory() as session:
            rec = session.execute(self._load_zone_stmt(zone_id)).scalar_one_or_none()
            return _zone_record_to_domain(rec) if rec else None

    def list_zones_serialized(self) -> list[dict[str, Any]]:
        with self._session_factory() as session:
            recs = session.execute(self._load_zone_stmt()).scalars().all()
            result: list[dict[str, Any]] = []
            for rec in recs:
                zone = _zone_record_to_domain(rec)
                latest_tel = session.execute(
                    select(TelemetryLogRecord)
                    .where(TelemetryLogRecord.zone_id == rec.zone_id)
                    .order_by(desc(TelemetryLogRecord.id))
                    .limit(1)
                ).scalar_one_or_none()
                latest_asm = session.execute(
                    select(RiskAssessmentRecord)
                    .where(RiskAssessmentRecord.zone_id == rec.zone_id)
                    .order_by(desc(RiskAssessmentRecord.timestamp))
                    .limit(1)
                ).scalar_one_or_none()
                tel_dict = (
                    {
                        "rainfall_mm_hr": latest_tel.rainfall_mm_hr,
                        "soil_moisture_pct": latest_tel.soil_moisture_pct,
                        "slope_tilt_deg": latest_tel.slope_tilt_deg,
                        "timestamp": latest_tel.timestamp.isoformat(),
                    }
                    if latest_tel
                    else None
                )
                result.append(
                    serialize_zone(
                        zone,
                        latest_telemetry=tel_dict,
                        latest_score=latest_asm.risk_score if latest_asm else 0.0,
                    )
                )
            return result

    def create_zone(
        self,
        *,
        zone_id: str,
        name: str,
        region: str,
        lat: float,
        lon: float,
        polygon: list[dict[str, float]],
        thresholds: ZoneThresholds,
        shelters: list[dict[str, Any]],
        citizens: list[dict[str, Any]],
    ) -> RiskZone:
        with self._session_factory() as session:
            if session.get(ZoneRecord, zone_id) is not None:
                raise ValueError(f"Zone '{zone_id}' already exists")

            if not polygon:
                d = 0.006
                polygon = [
                    {"lat": lat + d, "lon": lon - d},
                    {"lat": lat + d, "lon": lon + d},
                    {"lat": lat - d, "lon": lon + d},
                    {"lat": lat - d, "lon": lon - d},
                ]

            rec = ZoneRecord(
                zone_id=zone_id,
                name=name,
                region=region,
                lat=lat,
                lon=lon,
                polygon_json=json.dumps(polygon),
                thresholds_json=json.dumps(asdict(thresholds)),
                current_level=RiskLevel.SAFE.value,
            )
            session.add(rec)

            for s_type, suffix in (
                (SensorType.RAINFALL, "rain"),
                (SensorType.SOIL_MOISTURE, "soil"),
                (SensorType.SLOPE_TILT, "tilt"),
            ):
                session.add(
                    SensorRecord(
                        sensor_id=f"sns-{zone_id}-{suffix}",
                        zone_id=zone_id,
                        sensor_type=s_type.value,
                        status=SensorStatus.ONLINE.value,
                    )
                )

            for sh in shelters:
                session.add(
                    ShelterRecord(
                        shelter_id=sh["shelter_id"],
                        zone_id=zone_id,
                        name=sh["name"],
                        lat=sh["lat"],
                        lon=sh["lon"],
                        capacity=int(sh.get("capacity", 250)),
                    )
                )

            for c in citizens:
                session.add(
                    CitizenRecord(
                        citizen_id=c["citizen_id"],
                        zone_id=zone_id,
                        name=c["name"],
                        phone=c["phone"],
                        lat=c["lat"],
                        lon=c["lon"],
                    )
                )

            session.commit()
        zone = self.get_zone(zone_id)
        assert zone is not None
        return zone

    def update_thresholds(self, zone_id: str, updates: dict[str, float]) -> RiskZone | None:
        with self._session_factory() as session:
            rec = session.execute(self._load_zone_stmt(zone_id)).scalar_one_or_none()
            if rec is None:
                return None
            current = json.loads(rec.thresholds_json)
            for key, val in updates.items():
                if key in current and val is not None:
                    current[key] = float(val)
            rec.thresholds_json = json.dumps(current)
            session.commit()
        return self.get_zone(zone_id)

    def save_zone_state(self, zone: RiskZone) -> None:
        with self._session_factory() as session:
            rec = session.get(ZoneRecord, zone.zone_id)
            if rec is None:
                return
            rec.current_level = zone.risk_level.value
            rec.all_clear_granted = zone.all_clear_granted
            rec.active_rescue_in_progress = zone.active_rescue_in_progress
            session.commit()

    def update_sensor_readings(self, zone_id: str, packet: TelemetryPacket) -> None:
        now = datetime.now(UTC)
        value_map = {
            SensorType.RAINFALL.value: packet.rainfall_mm_hr,
            SensorType.SOIL_MOISTURE.value: packet.soil_moisture_pct,
            SensorType.SLOPE_TILT.value: packet.slope_tilt_deg,
        }
        with self._session_factory() as session:
            sensors = (
                session.execute(select(SensorRecord).where(SensorRecord.zone_id == zone_id))
                .scalars()
                .all()
            )
            for s in sensors:
                if s.sensor_type in value_map:
                    s.last_reading = value_map[s.sensor_type]
                    s.updated_at = now
            session.commit()

    def record_telemetry_and_assessment(
        self,
        *,
        packet: TelemetryPacket,
        assessment: RiskAssessment,
        alert: Alert | None,
        evacuation_plan: EvacuationPlan | None,
        traces: list[PatternTraceEvent],
    ) -> None:
        with self._session_factory() as session:
            session.add(
                TelemetryLogRecord(
                    zone_id=packet.zone_id,
                    rainfall_mm_hr=packet.rainfall_mm_hr,
                    soil_moisture_pct=packet.soil_moisture_pct,
                    slope_tilt_deg=packet.slope_tilt_deg,
                    timestamp=packet.timestamp,
                )
            )
            session.add(
                RiskAssessmentRecord(
                    assessment_id=assessment.assessment_id,
                    zone_id=assessment.zone_id,
                    risk_score=assessment.risk_score,
                    level=assessment.level.value,
                    rainfall_mm_hr=packet.rainfall_mm_hr,
                    soil_moisture_pct=packet.soil_moisture_pct,
                    slope_tilt_deg=packet.slope_tilt_deg,
                    timestamp=assessment.timestamp,
                )
            )
            if alert is not None:
                session.add(
                    AlertRecord(
                        alert_id=alert.alert_id,
                        zone_id=alert.zone_id,
                        level=alert.level.value,
                        title=alert.title,
                        message=alert.message,
                        recommended_action=alert.recommended_action,
                        risk_score=alert.risk_score,
                        channels_json=json.dumps(list(alert.channels)),
                        evacuation_plan_json=(
                            json.dumps(serialize_plan(evacuation_plan))
                            if evacuation_plan
                            else None
                        ),
                        timestamp=alert.timestamp,
                    )
                )
            for tr in traces:
                session.add(
                    PatternTraceRecord(
                        zone_id=packet.zone_id,
                        pattern=tr.pattern,
                        component=tr.component,
                        action=tr.action,
                        details=tr.details,
                        timestamp=tr.timestamp,
                    )
                )
            session.commit()

    def get_latest_alert(self, zone_id: str) -> dict[str, Any] | None:
        with self._session_factory() as session:
            rec = session.execute(
                select(AlertRecord)
                .where(AlertRecord.zone_id == zone_id)
                .order_by(desc(AlertRecord.timestamp))
                .limit(1)
            ).scalar_one_or_none()
            if rec is None:
                return None
            return {
                "alert_id": rec.alert_id,
                "zone_id": rec.zone_id,
                "level": rec.level,
                "title": rec.title,
                "message": rec.message,
                "recommended_action": rec.recommended_action,
                "risk_score": rec.risk_score,
                "channels": json.loads(rec.channels_json),
                "evacuation_plan": (
                    json.loads(rec.evacuation_plan_json) if rec.evacuation_plan_json else None
                ),
                "timestamp": rec.timestamp.isoformat(),
            }

    def get_zone_history(self, zone_id: str, limit: int = 30) -> dict[str, Any]:
        with self._session_factory() as session:
            readings = (
                session.execute(
                    select(TelemetryLogRecord)
                    .where(TelemetryLogRecord.zone_id == zone_id)
                    .order_by(desc(TelemetryLogRecord.id))
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            assessments = (
                session.execute(
                    select(RiskAssessmentRecord)
                    .where(RiskAssessmentRecord.zone_id == zone_id)
                    .order_by(desc(RiskAssessmentRecord.timestamp))
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            alerts = (
                session.execute(
                    select(AlertRecord)
                    .where(AlertRecord.zone_id == zone_id)
                    .order_by(desc(AlertRecord.timestamp))
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            traces = (
                session.execute(
                    select(PatternTraceRecord)
                    .where(PatternTraceRecord.zone_id == zone_id)
                    .order_by(desc(PatternTraceRecord.id))
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            return {
                "zone_id": zone_id,
                "telemetry": [
                    {
                        "rainfall_mm_hr": r.rainfall_mm_hr,
                        "soil_moisture_pct": r.soil_moisture_pct,
                        "slope_tilt_deg": r.slope_tilt_deg,
                        "timestamp": r.timestamp.isoformat(),
                    }
                    for r in reversed(readings)
                ],
                "assessments": [
                    {
                        "assessment_id": a.assessment_id,
                        "risk_score": a.risk_score,
                        "level": a.level,
                        "timestamp": a.timestamp.isoformat(),
                    }
                    for a in assessments
                ],
                "alerts": [
                    {
                        "alert_id": al.alert_id,
                        "level": al.level,
                        "title": al.title,
                        "message": al.message,
                        "recommended_action": al.recommended_action,
                        "risk_score": al.risk_score,
                        "channels": json.loads(al.channels_json),
                        "timestamp": al.timestamp.isoformat(),
                    }
                    for al in alerts
                ],
                "pattern_traces": [
                    {
                        "pattern": tr.pattern,
                        "component": tr.component,
                        "action": tr.action,
                        "details": tr.details,
                        "timestamp": tr.timestamp.isoformat(),
                    }
                    for tr in traces
                ],
            }

    def list_rescue_teams(self) -> list[dict[str, Any]]:
        with self._session_factory() as session:
            teams = session.execute(select(RescueTeamRecord)).scalars().all()
            return [
                {
                    "team_id": t.team_id,
                    "name": t.name,
                    "base_location": {"lat": t.base_lat, "lon": t.base_lon},
                    "members_count": t.members_count,
                    "status": t.status,
                }
                for t in teams
            ]

    def set_team_status(self, team_id: str, status: str) -> None:
        with self._session_factory() as session:
            team = session.get(RescueTeamRecord, team_id)
            if team is not None:
                team.status = status
                session.commit()

    def save_rescue_operation(self, op: RescueOperation) -> None:
        with self._session_factory() as session:
            rec = session.get(RescueOperationRecord, op.operation_id)
            if rec is None:
                rec = RescueOperationRecord(
                    operation_id=op.operation_id,
                    zone_id=op.zone_id,
                    alert_id=op.alert_id,
                    evacuation_plan_json=json.dumps(serialize_plan(op.evacuation_plan)),
                    created_at=op.created_at,
                )
                session.add(rec)
            rec.assigned_team_id = op.assigned_team_id
            rec.status = op.status.value
            rec.evacuation_plan_json = json.dumps(serialize_plan(op.evacuation_plan))
            rec.expected_citizens_json = json.dumps(list(op.evacuation_progress.expected_citizen_ids))
            rec.confirmed_citizens_json = json.dumps(sorted(op.evacuation_progress.confirmed_citizen_ids))
            rec.status_log_json = json.dumps(op.status_log)
            rec.metrics_json = json.dumps(op.metrics) if op.metrics is not None else None
            rec.abort_reason = op.abort_reason
            rec.completed_at = op.completed_at
            session.commit()

    def get_rescue_operation(self, op_id: str) -> RescueOperation | None:
        with self._session_factory() as session:
            rec = session.get(RescueOperationRecord, op_id)
            return _rescue_record_to_domain(rec) if rec else None

    def get_active_rescue_for_zone(self, zone_id: str) -> RescueOperation | None:
        with self._session_factory() as session:
            rec = session.execute(
                select(RescueOperationRecord)
                .where(
                    RescueOperationRecord.zone_id == zone_id,
                    RescueOperationRecord.status.in_(ACTIVE_RESCUE_STATUSES),
                )
                .order_by(desc(RescueOperationRecord.created_at))
                .limit(1)
            ).scalar_one_or_none()
            return _rescue_record_to_domain(rec) if rec else None

    def list_rescue_operations(
        self,
        *,
        zone_id: str | None = None,
        team_id: str | None = None,
    ) -> list[RescueOperation]:
        with self._session_factory() as session:
            stmt = select(RescueOperationRecord).order_by(desc(RescueOperationRecord.created_at))
            if zone_id:
                stmt = stmt.where(RescueOperationRecord.zone_id == zone_id)
            if team_id:
                stmt = stmt.where(RescueOperationRecord.assigned_team_id == team_id)
            recs = session.execute(stmt).scalars().all()
            return [_rescue_record_to_domain(r) for r in recs]

    def reset_zone_for_demo(self, zone_id: str) -> RiskZone | None:
        """Reset a zone back to SafeState and mark active rescues aborted (for clean demo reruns)."""
        with self._session_factory() as session:
            rec = session.get(ZoneRecord, zone_id)
            if rec is None:
                return None
            rec.current_level = RiskLevel.SAFE.value
            rec.all_clear_granted = False
            rec.active_rescue_in_progress = False
            active_ops = (
                session.execute(
                    select(RescueOperationRecord).where(
                        RescueOperationRecord.zone_id == zone_id,
                        RescueOperationRecord.status.in_(ACTIVE_RESCUE_STATUSES),
                    )
                )
                .scalars()
                .all()
            )
            for op in active_ops:
                op.status = RescueStatus.ABORTED.value
                op.abort_reason = "Reset for demo scenario"
                op.completed_at = datetime.now(UTC)
                if op.assigned_team_id:
                    team = session.get(RescueTeamRecord, op.assigned_team_id)
                    if team:
                        team.status = "AVAILABLE"
            session.commit()
        return self.get_zone(zone_id)
