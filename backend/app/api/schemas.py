"""Pydantic v2 request schemas for GeoGuard REST endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class GeoPointIn(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)


class TelemetryIn(BaseModel):
    """ITelemetry HTTP ingestion schema (accepts 0..100% or 0..1 Kaggle saturation)."""

    zone_id: str = Field(..., min_length=1)
    rainfall_mm_hr: float = Field(..., ge=0.0, le=500.0)
    soil_moisture_pct: float = Field(..., ge=0.0, le=100.0)
    slope_tilt_deg: float = Field(..., ge=0.0, le=90.0)
    timestamp: datetime | None = None


class ShelterIn(BaseModel):
    shelter_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    capacity: int = Field(default=250, ge=1)


class CitizenIn(BaseModel):
    citizen_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    phone: str = Field(..., min_length=4)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)


class ThresholdsPatchIn(BaseModel):
    rainfall_watch: float | None = Field(default=None, gt=0.0, le=500.0)
    rainfall_normal: float | None = Field(default=None, ge=0.0, le=500.0)
    soil_moisture_warning: float | None = Field(default=None, gt=0.0, le=100.0)
    soil_moisture_drop: float | None = Field(default=None, ge=0.0, le=100.0)
    soil_moisture_normal: float | None = Field(default=None, ge=0.0, le=100.0)
    slope_tilt_critical: float | None = Field(default=None, gt=0.0, le=90.0)
    slope_tilt_normal: float | None = Field(default=None, ge=0.0, le=90.0)
    secondary_slide_abort: float | None = Field(default=None, gt=0.0, le=90.0)


class ZoneCreateIn(BaseModel):
    zone_id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=160)
    region: str = Field(default="Uttarakhand, India", max_length=120)
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    polygon: list[GeoPointIn] = Field(default_factory=list)
    thresholds: ThresholdsPatchIn | None = None
    shelters: list[ShelterIn] = Field(default_factory=list)
    citizens: list[CitizenIn] = Field(default_factory=list)


class RescueAssignIn(BaseModel):
    team_id: str = Field(..., min_length=1)


class RescueTransitionIn(BaseModel):
    action: Literal[
        "team_departed",
        "arrived_at_zone",
        "all_citizens_evacuated",
        "abort_secondary_slide",
    ]
    on_site_override: bool = False
    abort_reason: str | None = None


class CitizenConfirmIn(BaseModel):
    citizen_id: str = Field(..., min_length=1)
