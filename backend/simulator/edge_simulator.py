"""Standalone Field Edge Simulator (Sensor Firmware) streaming Kaggle 3-col CSV over HTTP.

Usage examples (from backend/):
  uv run python simulator/edge_simulator.py --scenario escalation --interval 2
  uv run python simulator/edge_simulator.py --scenario secondary_slide --zone zone-joshimath
  uv run python simulator/edge_simulator.py --csv ../data/scenario_normal.csv --dry-run
"""

from __future__ import annotations

import argparse
import sys
import time
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.domain.sensors import RainfallSensor, SlopeTiltSensor, SoilMoistureSensor  # noqa: E402
from app.services.simulator_controller import (  # noqa: E402
    SCENARIO_FILES,
    CsvRowReading,
    load_kaggle_csv,
)


class ITelemetryTransport(ABC):
    """Pluggable edge transport boundary (HTTP default; swappable to MQTT for field hardware)."""

    @abstractmethod
    def send(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Transmit an ITelemetry payload and return the server acknowledgment."""


class HttpTelemetryTransport(ITelemetryTransport):
    """Posts normalized ITelemetry JSON packets to FastAPI POST /api/telemetry."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        *,
        async_queue: bool = False,
        client: httpx.Client | None = None,
    ) -> None:
        self._endpoint = f"{base_url.rstrip('/')}/api/telemetry"
        self._params = {"async_queue": "true"} if async_queue else {}
        self._client = client or httpx.Client(timeout=10.0)
        self._owns_client = client is None

    def send(self, payload: dict[str, Any]) -> dict[str, Any]:
        resp = self._client.post(self._endpoint, params=self._params, json=payload)
        resp.raise_for_status()
        return resp.json()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()


class ConsoleDryRunTransport(ITelemetryTransport):
    """Offline transport printing packets locally without requiring a running server."""

    def __init__(self) -> None:
        self.sent_packets: list[dict[str, Any]] = []

    def send(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.sent_packets.append(payload)
        return {"status": "dry_run", "current_state": "DRY_RUN", "assessment": {"risk_score": 0.0}}


class EdgeSensorNode:
    """Simulated hillside IoT node owning Rainfall, SoilMoisture, and SlopeTilt sensors."""

    def __init__(self, zone_id: str, transport: ITelemetryTransport) -> None:
        self.zone_id = zone_id
        self.transport = transport
        self.rain_sensor = RainfallSensor(sensor_id=f"edge-{zone_id}-rain", zone_id=zone_id)
        self.soil_sensor = SoilMoistureSensor(sensor_id=f"edge-{zone_id}-soil", zone_id=zone_id)
        self.tilt_sensor = SlopeTiltSensor(sensor_id=f"edge-{zone_id}-tilt", zone_id=zone_id)

    def sample_row(self, row: CsvRowReading) -> dict[str, Any]:
        """Feed raw CSV values through the polymorphic Sensor hierarchy to produce ITelemetry."""
        return {
            "zone_id": self.zone_id,
            "rainfall_mm_hr": self.rain_sensor.update_reading(row.rainfall_mm_hr),
            "soil_moisture_pct": self.soil_sensor.update_reading(row.soil_saturation),
            "slope_tilt_deg": self.tilt_sensor.update_reading(row.slope_tilt_deg),
            "timestamp": datetime.now(UTC).isoformat(),
        }

    def replay(
        self,
        rows: list[CsvRowReading],
        *,
        interval_sec: float = 2.0,
        loop: bool = False,
        quiet: bool = False,
    ) -> list[dict[str, Any]]:
        responses: list[dict[str, Any]] = []
        while True:
            for row in rows:
                payload = self.sample_row(row)
                ack = self.transport.send(payload)
                responses.append(ack)
                if not quiet:
                    state = ack.get("current_state") or ack.get("status", "OK")
                    score = ack.get("assessment", {}).get("risk_score", "-")
                    print(
                        f"[Row {row.row_number:02d}/{len(rows):02d}] "
                        f"zone={self.zone_id} | "
                        f"rain={payload['rainfall_mm_hr']:5.1f} mm/hr | "
                        f"soil={payload['soil_moisture_pct']:5.1f}% | "
                        f"tilt={payload['slope_tilt_deg']:4.1f}°  ==>  "
                        f"{state} (score={score})"
                    )
                if interval_sec > 0:
                    time.sleep(interval_sec)
            if not loop:
                break
        return responses


def _resolve_csv(scenario: str, csv_override: str | None) -> Path:
    if csv_override:
        return Path(csv_override)
    data_dir = REPO_ROOT / "data"
    if scenario in SCENARIO_FILES:
        return data_dir / SCENARIO_FILES[scenario]
    return data_dir / (scenario if scenario.endswith(".csv") else f"{scenario}.csv")


def main() -> None:
    parser = argparse.ArgumentParser(description="GeoGuard Field Edge Sensor Simulator")
    parser.add_argument("--zone", default="zone-dehradun-mussoorie", help="Target RiskZone ID")
    parser.add_argument(
        "--scenario",
        default="escalation",
        choices=list(SCENARIO_FILES.keys()),
        help="Bundled scenario CSV to replay",
    )
    parser.add_argument("--csv", default=None, help="Optional path to any Kaggle 3-column CSV file")
    parser.add_argument("--interval", type=float, default=2.0, help="Seconds between telemetry ticks")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="GeoGuard FastAPI base URL")
    parser.add_argument("--async-queue", action="store_true", help="Use async_queue=true ingestion")
    parser.add_argument("--loop", action="store_true", help="Loop CSV continuously")
    parser.add_argument("--dry-run", action="store_true", help="Print packets locally without HTTP")
    args = parser.parse_args()

    csv_path = _resolve_csv(args.scenario, args.csv)
    rows = load_kaggle_csv(csv_path)

    transport: ITelemetryTransport
    if args.dry_run:
        transport = ConsoleDryRunTransport()
    else:
        transport = HttpTelemetryTransport(base_url=args.url, async_queue=args.async_queue)

    node = EdgeSensorNode(zone_id=args.zone, transport=transport)
    print(f"GeoGuard Edge Simulator streaming {len(rows)} rows from '{csv_path.name}' -> {args.zone}")
    try:
        node.replay(rows, interval_sec=args.interval, loop=args.loop)
    except KeyboardInterrupt:
        print("\nSimulator stopped by user.")
    finally:
        if isinstance(transport, HttpTelemetryTransport):
            transport.close()


if __name__ == "__main__":
    main()
