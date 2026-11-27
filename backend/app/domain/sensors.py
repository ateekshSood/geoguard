"""Abstract Sensor hierarchy (Template Section 1 — Polymorphic Field Sensors)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.domain.enums import SensorStatus, SensorType


@dataclass
class Sensor(ABC):
    """Abstract base class for all GeoGuard field sensors."""

    sensor_id: str
    zone_id: str
    status: SensorStatus = SensorStatus.ONLINE
    _last_reading: float = field(default=0.0, repr=False)

    @property
    @abstractmethod
    def unit(self) -> str:
        """Engineering unit reported by this sensor."""

    @abstractmethod
    def get_type(self) -> SensorType:
        """Return the concrete SensorType enum."""

    @abstractmethod
    def read_data(self) -> float:
        """Return the current normalized reading from the sensor."""

    def update_reading(self, raw_value: float) -> float:
        """Ingest a new hardware/simulated reading and return the normalized value."""
        if self.status == SensorStatus.OFFLINE:
            raise RuntimeError(f"Sensor {self.sensor_id} is OFFLINE and cannot report data")
        self._last_reading = float(raw_value)
        return self.read_data()


@dataclass
class RainfallSensor(Sensor):
    """Measures precipitation intensity in mm/hr."""

    @property
    def unit(self) -> str:
        return "mm/hr"

    def get_type(self) -> SensorType:
        return SensorType.RAINFALL

    def read_data(self) -> float:
        if self._last_reading < 0.0:
            raise ValueError(f"Invalid rainfall reading: {self._last_reading}")
        return round(self._last_reading, 2)


@dataclass
class SoilMoistureSensor(Sensor):
    """Measures soil volumetric water content as a percentage (0–100%).

    Accepts either 0..1 saturation ratios (Kaggle schema) or direct 0..100 percentages.
    """

    @property
    def unit(self) -> str:
        return "%"

    def get_type(self) -> SensorType:
        return SensorType.SOIL_MOISTURE

    def read_data(self) -> float:
        value = self._last_reading
        if 0.0 <= value <= 1.0:
            value *= 100.0
        if not (0.0 <= value <= 100.0):
            raise ValueError(f"Invalid soil moisture reading: {self._last_reading}")
        return round(value, 2)


@dataclass
class SlopeTiltSensor(Sensor):
    """Measures hillside inclination / ground displacement angle in degrees (0–90°)."""

    @property
    def unit(self) -> str:
        return "deg"

    def get_type(self) -> SensorType:
        return SensorType.SLOPE_TILT

    def read_data(self) -> float:
        if not (0.0 <= self._last_reading <= 90.0):
            raise ValueError(f"Invalid slope tilt reading: {self._last_reading}")
        return round(self._last_reading, 2)
