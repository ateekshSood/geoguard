"""SQLAlchemy 2.0 ORM models for GeoGuard GIS & Ops persistence."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.persistence.database import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class ZoneRecord(Base):
    __tablename__ = "risk_zones"

    zone_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    region: Mapped[str] = mapped_column(String(120), default="Uttarakhand, India")
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    polygon_json: Mapped[str] = mapped_column(Text, default="[]")
    thresholds_json: Mapped[str] = mapped_column(Text, nullable=False)
    current_level: Mapped[str] = mapped_column(String(16), default="SAFE")
    all_clear_granted: Mapped[bool] = mapped_column(Boolean, default=False)
    active_rescue_in_progress: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    sensors: Mapped[list[SensorRecord]] = relationship(
        back_populates="zone", cascade="all, delete-orphan"
    )
    shelters: Mapped[list[ShelterRecord]] = relationship(
        back_populates="zone", cascade="all, delete-orphan"
    )
    citizens: Mapped[list[CitizenRecord]] = relationship(
        back_populates="zone", cascade="all, delete-orphan"
    )


class ShelterRecord(Base):
    __tablename__ = "shelters"

    shelter_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    zone_id: Mapped[str] = mapped_column(ForeignKey("risk_zones.zone_id"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=250)

    zone: Mapped[ZoneRecord] = relationship(back_populates="shelters")


class SensorRecord(Base):
    __tablename__ = "sensors"

    sensor_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    zone_id: Mapped[str] = mapped_column(ForeignKey("risk_zones.zone_id"), index=True)
    sensor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="ONLINE")
    last_reading: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    zone: Mapped[ZoneRecord] = relationship(back_populates="sensors")


class CitizenRecord(Base):
    __tablename__ = "citizens"

    citizen_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    zone_id: Mapped[str] = mapped_column(ForeignKey("risk_zones.zone_id"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)

    zone: Mapped[ZoneRecord] = relationship(back_populates="citizens")


class RescueTeamRecord(Base):
    __tablename__ = "rescue_teams"

    team_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    base_lat: Mapped[float] = mapped_column(Float, nullable=False)
    base_lon: Mapped[float] = mapped_column(Float, nullable=False)
    members_count: Mapped[int] = mapped_column(Integer, default=12)
    status: Mapped[str] = mapped_column(String(24), default="AVAILABLE")


class TelemetryLogRecord(Base):
    __tablename__ = "telemetry_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_id: Mapped[str] = mapped_column(ForeignKey("risk_zones.zone_id"), index=True)
    rainfall_mm_hr: Mapped[float] = mapped_column(Float, nullable=False)
    soil_moisture_pct: Mapped[float] = mapped_column(Float, nullable=False)
    slope_tilt_deg: Mapped[float] = mapped_column(Float, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class RiskAssessmentRecord(Base):
    __tablename__ = "risk_assessments"

    assessment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    zone_id: Mapped[str] = mapped_column(ForeignKey("risk_zones.zone_id"), index=True)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    rainfall_mm_hr: Mapped[float] = mapped_column(Float, nullable=False)
    soil_moisture_pct: Mapped[float] = mapped_column(Float, nullable=False)
    slope_tilt_deg: Mapped[float] = mapped_column(Float, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class AlertRecord(Base):
    __tablename__ = "alerts"

    alert_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    zone_id: Mapped[str] = mapped_column(ForeignKey("risk_zones.zone_id"), index=True)
    level: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    channels_json: Mapped[str] = mapped_column(Text, default="[]")
    evacuation_plan_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)


class RescueOperationRecord(Base):
    __tablename__ = "rescue_operations"

    operation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    zone_id: Mapped[str] = mapped_column(ForeignKey("risk_zones.zone_id"), index=True)
    alert_id: Mapped[str] = mapped_column(String(64), nullable=False)
    assigned_team_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(24), default="CREATED", index=True)
    evacuation_plan_json: Mapped[str] = mapped_column(Text, nullable=False)
    expected_citizens_json: Mapped[str] = mapped_column(Text, default="[]")
    confirmed_citizens_json: Mapped[str] = mapped_column(Text, default="[]")
    status_log_json: Mapped[str] = mapped_column(Text, default="[]")
    metrics_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    abort_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PatternTraceRecord(Base):
    __tablename__ = "pattern_traces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    zone_id: Mapped[str] = mapped_column(String(64), index=True)
    pattern: Mapped[str] = mapped_column(String(32), nullable=False)
    component: Mapped[str] = mapped_column(String(80), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, index=True)
