"""Core asyncio orchestrator wiring RiskEngine, Factory, Strategy, Observers, Rescue FSM & WebSockets."""

from __future__ import annotations

import asyncio
import contextlib
from datetime import UTC, datetime
from typing import Any

from app.domain import (
    AdminDashboardNotifier,
    AlertFactory,
    CitizenNotifier,
    EvacuationPlan,
    EvacuationPlanner,
    EvacuationProgress,
    NotificationEvent,
    PatternTraceEvent,
    RescueDispatcher,
    RescueOperation,
    RescueStatus,
    RiskAssessmentEngine,
    RiskLevel,
    RiskSubject,
    SensorType,
    TelemetryPacket,
)
from app.persistence.repository import (
    GeoGuardRepository,
    serialize_plan,
    serialize_rescue_op,
    serialize_zone,
)
from app.services.ws_manager import WebSocketManager


class GeoGuardOrchestrator:
    """Coordinates domain GoF patterns, DB persistence, asyncio.Queue worker, and WebSocket pushes."""

    def __init__(
        self,
        repository: GeoGuardRepository,
        ws_manager: WebSocketManager,
    ) -> None:
        self.repository = repository
        self.ws_manager = ws_manager
        self.engine = RiskAssessmentEngine()
        self.planner = EvacuationPlanner()
        self.subject = RiskSubject()

        # Wire Observer Pattern delivery hooks directly into the async WebSocket hub
        self.citizen_notifier = CitizenNotifier(delivery_hook=self._push_citizen_notification)
        self.rescue_dispatcher = RescueDispatcher(delivery_hook=self._push_rescue_notification)
        self.admin_notifier = AdminDashboardNotifier(delivery_hook=self._push_admin_notification)
        self.subject.subscribe(self.citizen_notifier)
        self.subject.subscribe(self.rescue_dispatcher)
        self.subject.subscribe(self.admin_notifier)

        # In-process asyncio.Queue for decoupled background telemetry ingestion
        self._queue: asyncio.Queue[TelemetryPacket] = asyncio.Queue()
        self._worker_task: asyncio.Task[None] | None = None

    async def start_worker(self) -> None:
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._queue_loop(), name="geoguard-telemetry-worker")

    async def stop_worker(self) -> None:
        if self._worker_task is not None and not self._worker_task.done():
            self._worker_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._worker_task
        self._worker_task = None

    async def enqueue_telemetry(self, packet: TelemetryPacket) -> int:
        """Enqueue telemetry onto the in-process asyncio.Queue for non-blocking processing."""
        await self._queue.put(packet)
        return self._queue.qsize()

    async def _queue_loop(self) -> None:
        while True:
            packet = await self._queue.get()
            try:
                await self.evaluate(packet.zone_id, packet)
            except Exception:
                pass
            finally:
                self._queue.task_done()

    # ------------------------------------------------------------------
    # Observer delivery hooks -> WebSocket channels
    # ------------------------------------------------------------------

    async def _push_citizen_notification(self, receipt: dict[str, Any]) -> None:
        zone_id = receipt["zone_id"]
        await self.ws_manager.broadcast(
            [f"citizen:{zone_id}", "demo"],
            {"event": "citizen_alert", "data": receipt},
        )

    async def _push_rescue_notification(self, receipt: dict[str, Any]) -> None:
        await self.ws_manager.broadcast(
            ["rescue:all", "admin", "demo"],
            {"event": "rescue_dispatch_notice", "data": receipt},
        )

    async def _push_admin_notification(self, receipt: dict[str, Any]) -> None:
        await self.ws_manager.broadcast(
            ["admin", "demo"],
            {"event": "admin_alert", "data": receipt},
        )

    # ------------------------------------------------------------------
    # Core evaluation pipeline: evaluate(zoneId, data)
    # ------------------------------------------------------------------

    async def evaluate(self, zone_id: str, packet: TelemetryPacket) -> dict[str, Any]:
        """Execute full GeoGuard risk assessment, GoF orchestration, persistence, and live broadcast."""
        zone = self.repository.get_zone(zone_id)
        if zone is None:
            raise KeyError(f"RiskZone '{zone_id}' not found")

        # 1. Update polymorphic Sensor instances attached to the RiskZone
        for sensor in zone.sensors:
            if sensor.get_type() == SensorType.RAINFALL:
                sensor.update_reading(packet.rainfall_mm_hr)
            elif sensor.get_type() == SensorType.SOIL_MOISTURE:
                sensor.update_reading(packet.soil_moisture_pct)
            elif sensor.get_type() == SensorType.SLOPE_TILT:
                sensor.update_reading(packet.slope_tilt_deg)
        self.repository.update_sensor_readings(zone_id, packet)

        # 2. Evaluate RiskZone State Machine & compute RiskScore
        eval_result = self.engine.evaluate(zone, packet)
        traces: list[PatternTraceEvent] = list(eval_result.traces)

        # 3. Alert Factory Pattern + Evacuation Strategy Pattern
        alert = AlertFactory.create_alert(zone.risk_level, zone, eval_result.assessment)
        evacuation_plan: EvacuationPlan | None = None
        if alert is not None:
            traces.append(
                PatternTraceEvent(
                    pattern="Factory",
                    component="AlertFactory.create_alert",
                    action=f"created {type(alert).__name__}",
                    details=f"{alert.title} (score={alert.risk_score})",
                )
            )
            strategy = self.planner.select_strategy_for_level(zone.risk_level)
            evacuation_plan = self.planner.build_plan(zone)
            traces.append(
                PatternTraceEvent(
                    pattern="Strategy",
                    component="EvacuationPlanner.set_strategy",
                    action=f"executed {strategy.name}",
                    details=evacuation_plan.summary,
                )
            )

        # 4. Trigger RescueOperation on entering CriticalState (if none currently active)
        rescue_op = self.repository.get_active_rescue_for_zone(zone_id)
        created_rescue = False
        if (
            eval_result.evacuation_triggered
            and alert is not None
            and evacuation_plan is not None
            and rescue_op is None
        ):
            rescue_op = RescueOperation(
                zone_id=zone.zone_id,
                alert_id=alert.alert_id,
                evacuation_plan=evacuation_plan,
                evacuation_progress=EvacuationProgress(
                    expected_citizen_ids=tuple(c.citizen_id for c in zone.citizens)
                ),
            )
            zone.active_rescue_in_progress = True
            self.repository.save_rescue_operation(rescue_op)
            created_rescue = True
            traces.append(
                PatternTraceEvent(
                    pattern="State",
                    component="RescueOperation",
                    action=f"created {rescue_op.operation_id} (CREATED)",
                    details=f"Awaiting team assignment for {len(zone.citizens)} citizens",
                )
            )

        # 5. Persist updated zone state, telemetry log, assessment, alert, and traces
        self.repository.save_zone_state(zone)
        self.repository.record_telemetry_and_assessment(
            packet=packet,
            assessment=eval_result.assessment,
            alert=alert,
            evacuation_plan=evacuation_plan,
            traces=traces,
        )

        # 6. Observer Pattern parallel asyncio.gather fan-out
        observer_receipts: list[dict[str, Any]] = []
        if alert is not None:
            traces.append(
                PatternTraceEvent(
                    pattern="Observer",
                    component="RiskSubject.notify_observers",
                    action="asyncio.gather(Citizen, Rescue, Admin)",
                    details=f"Parallel broadcast for {alert.level.value} alert {alert.alert_id}",
                )
            )
            observer_receipts = await self.subject.notify_observers(
                NotificationEvent(
                    zone=zone,
                    alert=alert,
                    evacuation_plan=evacuation_plan,
                    traces=tuple(traces),
                )
            )

        # 7. Build response & push live telemetry_update to connected portals
        telemetry_dict = {
            "rainfall_mm_hr": packet.rainfall_mm_hr,
            "soil_moisture_pct": packet.soil_moisture_pct,
            "slope_tilt_deg": packet.slope_tilt_deg,
            "timestamp": packet.timestamp.isoformat(),
        }
        zone_payload = serialize_zone(
            zone,
            latest_telemetry=telemetry_dict,
            latest_score=eval_result.assessment.risk_score,
        )
        alert_payload = (
            {
                "alert_id": alert.alert_id,
                "zone_id": alert.zone_id,
                "level": alert.level.value,
                "title": alert.title,
                "message": alert.message,
                "recommended_action": alert.recommended_action,
                "risk_score": alert.risk_score,
                "channels": list(alert.channels),
                "timestamp": alert.timestamp.isoformat(),
            }
            if alert
            else None
        )
        traces_payload = [
            {
                "pattern": tr.pattern,
                "component": tr.component,
                "action": tr.action,
                "details": tr.details,
                "timestamp": tr.timestamp.isoformat(),
            }
            for tr in traces
        ]

        result_payload = {
            "zone": zone_payload,
            "assessment": {
                "assessment_id": eval_result.assessment.assessment_id,
                "risk_score": eval_result.assessment.risk_score,
                "level": eval_result.assessment.level.value,
                "is_critical": eval_result.assessment.is_critical(),
                "timestamp": eval_result.assessment.timestamp.isoformat(),
            },
            "previous_state": eval_result.previous_state,
            "current_state": eval_result.current_state,
            "state_changed": eval_result.state_changed,
            "evacuation_triggered": eval_result.evacuation_triggered,
            "secondary_slide_detected": eval_result.secondary_slide_detected,
            "alert": alert_payload,
            "evacuation_plan": serialize_plan(evacuation_plan),
            "rescue_operation": serialize_rescue_op(rescue_op) if rescue_op else None,
            "rescue_created": created_rescue,
            "observer_receipts": observer_receipts,
            "pattern_traces": traces_payload,
        }

        await self.ws_manager.broadcast(
            ["admin", f"citizen:{zone_id}", "rescue:all", "demo"],
            {"event": "telemetry_update", "data": result_payload},
        )

        if eval_result.secondary_slide_detected:
            await self.ws_manager.broadcast(
                ["admin", "rescue:all", "demo"],
                {
                    "event": "secondary_slide_warning",
                    "data": {
                        "zone_id": zone_id,
                        "slope_tilt_deg": packet.slope_tilt_deg,
                        "threshold_deg": zone.thresholds.secondary_slide_abort,
                        "active_operation_id": rescue_op.operation_id if rescue_op else None,
                        "timestamp": datetime.now(UTC).isoformat(),
                    },
                },
            )

        return result_payload

    # ------------------------------------------------------------------
    # Rescue FSM & Citizen Fork/Join Operations
    # ------------------------------------------------------------------

    async def assign_rescue_team(self, op_id: str, team_id: str) -> dict[str, Any]:
        op = self.repository.get_rescue_operation(op_id)
        if op is None:
            raise KeyError(f"RescueOperation '{op_id}' not found")
        teams = {t["team_id"]: t for t in self.repository.list_rescue_teams()}
        if team_id not in teams:
            raise KeyError(f"RescueTeam '{team_id}' not found")

        op.assign_team(team_id)
        self.repository.save_rescue_operation(op)
        self.repository.set_team_status(team_id, "DISPATCHED")

        serialized = serialize_rescue_op(op)
        await self.ws_manager.broadcast(
            ["admin", f"rescue:{team_id}", "rescue:all", f"citizen:{op.zone_id}", "demo"],
            {"event": "rescue_update", "data": serialized},
        )
        return serialized

    async def transition_rescue(
        self,
        op_id: str,
        action: str,
        *,
        on_site_override: bool = False,
        abort_reason: str | None = None,
    ) -> dict[str, Any]:
        op = self.repository.get_rescue_operation(op_id)
        if op is None:
            raise KeyError(f"RescueOperation '{op_id}' not found")

        if action == "team_departed":
            op.team_departed()
        elif action == "arrived_at_zone":
            op.arrived_at_zone()
        elif action == "all_citizens_evacuated":
            op.all_citizens_evacuated(on_site_override=on_site_override)
        elif action == "abort_secondary_slide":
            op.abort_secondary_slide(abort_reason or "Severe secondary landslide detected")
        else:
            raise ValueError(
                f"Unknown rescue action '{action}'. Expected one of: "
                "team_departed, arrived_at_zone, all_citizens_evacuated, abort_secondary_slide"
            )

        self.repository.save_rescue_operation(op)

        # If terminal state reached, release team and update RiskZone.active_rescue_in_progress
        if op.status in (RescueStatus.COMPLETED, RescueStatus.ABORTED):
            if op.assigned_team_id:
                self.repository.set_team_status(op.assigned_team_id, "AVAILABLE")
            zone = self.repository.get_zone(op.zone_id)
            if zone is not None:
                zone.active_rescue_in_progress = False
                self.repository.save_zone_state(zone)

        serialized = serialize_rescue_op(op)
        rooms = ["admin", "rescue:all", f"citizen:{op.zone_id}", "demo"]
        if op.assigned_team_id:
            rooms.append(f"rescue:{op.assigned_team_id}")
        await self.ws_manager.broadcast(rooms, {"event": "rescue_update", "data": serialized})
        return serialized

    async def confirm_citizen_evacuation(self, op_id: str, citizen_id: str) -> dict[str, Any]:
        op = self.repository.get_rescue_operation(op_id)
        if op is None:
            raise KeyError(f"RescueOperation '{op_id}' not found")
        op.confirm_citizen_evacuated(citizen_id)
        self.repository.save_rescue_operation(op)

        serialized = serialize_rescue_op(op)
        rooms = ["admin", "rescue:all", f"citizen:{op.zone_id}", "demo"]
        if op.assigned_team_id:
            rooms.append(f"rescue:{op.assigned_team_id}")
        await self.ws_manager.broadcast(rooms, {"event": "evacuation_progress", "data": serialized})
        return serialized

    async def grant_all_clear(self, zone_id: str) -> dict[str, Any]:
        zone = self.repository.get_zone(zone_id)
        if zone is None:
            raise KeyError(f"RiskZone '{zone_id}' not found")

        zone.grant_all_clear()
        self.repository.save_zone_state(zone)

        # If latest telemetry already shows stabilized sensors and no rescue is running,
        # immediately re-evaluate so Critical -> Safe updates live on Admin's click!
        history = self.repository.get_zone_history(zone_id, limit=1)
        if history["telemetry"]:
            last = history["telemetry"][-1]
            packet = TelemetryPacket(
                zone_id=zone_id,
                rainfall_mm_hr=last["rainfall_mm_hr"],
                soil_moisture_pct=last["soil_moisture_pct"],
                slope_tilt_deg=last["slope_tilt_deg"],
            )
            return await self.evaluate(zone_id, packet)

        payload = serialize_zone(zone)
        await self.ws_manager.broadcast(
            ["admin", f"citizen:{zone_id}", "demo"],
            {"event": "zone_update", "data": payload},
        )
        return {"zone": payload, "state_changed": False}
