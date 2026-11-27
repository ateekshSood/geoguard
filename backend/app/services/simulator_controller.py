"""Async CSV Replay Producer & Scenario Switcher (Kaggle 3-column schema)."""

from __future__ import annotations

import asyncio
import contextlib
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.domain import RainfallSensor, SlopeTiltSensor, SoilMoistureSensor
from app.services.monitoring import MonitoringService
from app.services.ws_manager import WebSocketManager

SCENARIO_FILES: dict[str, str] = {
    "normal": "scenario_normal.csv",
    "escalation": "scenario_escalation.csv",
    "secondary_slide": "scenario_secondary_slide.csv",
}


@dataclass(frozen=True, slots=True)
class CsvRowReading:
    row_number: int
    rainfall_mm_hr: float
    soil_saturation: float
    slope_tilt_deg: float


def load_kaggle_csv(csv_path: Path) -> list[CsvRowReading]:
    """Load a Kaggle 3-column CSV (Rainfall_mm, Soil_Saturation, Slope_Angle) into readings."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Scenario CSV not found: {csv_path}")

    readings: list[CsvRowReading] = []
    with csv_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for idx, row in enumerate(reader, start=1):
            rain = float(row.get("Rainfall_mm") or row.get("rainfall_mm_hr") or 0.0)
            soil = float(
                row.get("Soil_Saturation")
                or row.get("soil_moisture_pct")
                or row.get("soil_moisture")
                or 0.0
            )
            tilt = float(row.get("Slope_Angle") or row.get("slope_tilt_deg") or 0.0)
            readings.append(
                CsvRowReading(
                    row_number=idx,
                    rainfall_mm_hr=rain,
                    soil_saturation=soil,
                    slope_tilt_deg=tilt,
                )
            )
    if not readings:
        raise ValueError(f"CSV file '{csv_path.name}' contains no data rows")
    return readings


class SimulatorController:
    """In-app async CSV replay producer controllable from the Demo UI or REST API."""

    def __init__(
        self,
        *,
        data_dir: Path,
        monitoring: MonitoringService,
        ws_manager: WebSocketManager,
    ) -> None:
        self._data_dir = data_dir
        self._monitoring = monitoring
        self._ws_manager = ws_manager

        self._task: asyncio.Task[None] | None = None
        self._running: bool = False
        self._zone_id: str | None = None
        self._scenario: str | None = None
        self._interval_sec: float = 2.0
        self._loop: bool = False
        self._async_queue: bool = False
        self._rows: list[CsvRowReading] = []
        self._row_index: int = 0

    def available_scenarios(self) -> list[dict[str, Any]]:
        scenarios: list[dict[str, Any]] = []
        seen_files: set[str] = set()

        for name, filename in SCENARIO_FILES.items():
            path = self._data_dir / filename
            if path.exists():
                seen_files.add(filename)
                rows = load_kaggle_csv(path)
                scenarios.append(
                    {
                        "name": name,
                        "filename": filename,
                        "rows": len(rows),
                    }
                )

        # Also auto-discover any extra Kaggle/HF CSVs dropped into data/
        if self._data_dir.exists():
            for csv_file in sorted(self._data_dir.glob("*.csv")):
                if csv_file.name in seen_files:
                    continue
                try:
                    rows = load_kaggle_csv(csv_file)
                    scenarios.append(
                        {
                            "name": csv_file.stem,
                            "filename": csv_file.name,
                            "rows": len(rows),
                        }
                    )
                except Exception:
                    continue

        return scenarios

    def _resolve_csv_path(self, scenario: str) -> Path:
        if scenario in SCENARIO_FILES:
            return self._data_dir / SCENARIO_FILES[scenario]
        candidate = self._data_dir / (scenario if scenario.endswith(".csv") else f"{scenario}.csv")
        if candidate.exists():
            return candidate
        raise FileNotFoundError(
            f"Unknown scenario '{scenario}'. Available: {list(SCENARIO_FILES.keys())}"
        )

    def status(self) -> dict[str, Any]:
        return {
            "running": self._running,
            "zone_id": self._zone_id,
            "scenario": self._scenario,
            "row_index": self._row_index,
            "total_rows": len(self._rows),
            "interval_sec": self._interval_sec,
            "loop": self._loop,
            "available_scenarios": self.available_scenarios(),
        }

    async def _broadcast_status(self) -> None:
        await self._ws_manager.broadcast(
            ["admin", "demo"],
            {"event": "simulator_status", "data": self.status()},
        )

    async def _emit_row(self, zone_id: str, reading: CsvRowReading) -> dict[str, Any]:
        """Run raw CSV values through the polymorphic Sensor hierarchy before ingesting."""
        rain_sensor = RainfallSensor(sensor_id=f"sim-{zone_id}-rain", zone_id=zone_id)
        soil_sensor = SoilMoistureSensor(sensor_id=f"sim-{zone_id}-soil", zone_id=zone_id)
        tilt_sensor = SlopeTiltSensor(sensor_id=f"sim-{zone_id}-tilt", zone_id=zone_id)

        return await self._monitoring.ingest(
            zone_id=zone_id,
            rainfall_mm_hr=rain_sensor.update_reading(reading.rainfall_mm_hr),
            soil_moisture=soil_sensor.update_reading(reading.soil_saturation),
            slope_tilt_deg=tilt_sensor.update_reading(reading.slope_tilt_deg),
            async_queue=self._async_queue,
        )

    async def start(
        self,
        *,
        zone_id: str,
        scenario: str,
        interval_sec: float = 2.0,
        loop: bool = False,
        async_queue: bool = False,
    ) -> dict[str, Any]:
        await self.stop()

        csv_path = self._resolve_csv_path(scenario)
        self._rows = load_kaggle_csv(csv_path)
        self._zone_id = zone_id
        self._scenario = scenario
        self._interval_sec = max(0.05, float(interval_sec))
        self._loop = loop
        self._async_queue = async_queue
        self._row_index = 0
        self._running = True

        self._task = asyncio.create_task(
            self._replay_loop(),
            name=f"geoguard-sim-{scenario}",
        )
        await self._broadcast_status()
        return self.status()

    async def stop(self) -> dict[str, Any]:
        self._running = False
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        self._task = None
        await self._broadcast_status()
        return self.status()

    async def step_once(self, *, zone_id: str, scenario: str) -> dict[str, Any]:
        """Emit exactly one next row from the scenario (for slide-by-slide manual stepping)."""
        if self._running:
            await self.stop()

        if self._scenario != scenario or self._zone_id != zone_id or not self._rows:
            csv_path = self._resolve_csv_path(scenario)
            self._rows = load_kaggle_csv(csv_path)
            self._zone_id = zone_id
            self._scenario = scenario
            self._row_index = 0

        if self._row_index >= len(self._rows):
            self._row_index = 0

        reading = self._rows[self._row_index]
        self._row_index += 1
        evaluation = await self._emit_row(zone_id, reading)
        await self._broadcast_status()
        return {
            "simulator": self.status(),
            "evaluation": evaluation,
        }

    async def _replay_loop(self) -> None:
        assert self._zone_id is not None
        try:
            while self._running:
                if self._row_index >= len(self._rows):
                    if self._loop:
                        self._row_index = 0
                    else:
                        break
                reading = self._rows[self._row_index]
                self._row_index += 1
                await self._emit_row(self._zone_id, reading)
                await self._broadcast_status()
                await asyncio.sleep(self._interval_sec)
        finally:
            self._running = False
            await self._broadcast_status()
