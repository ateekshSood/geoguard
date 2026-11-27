"""State Pattern for RiskZone lifecycle (Safe -> Watch -> Warning -> Critical -> Safe)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from app.domain.enums import RiskLevel
from app.domain.telemetry import ITelemetry

if TYPE_CHECKING:
    from app.domain.entities import PatternTraceEvent, RiskZone


@dataclass
class StateTransitionContext:
    """Mutable side-effect collector populated during a single ZoneState evaluation cycle."""

    evacuation_triggered: bool = False
    tracking_rescue_ops: bool = False
    secondary_slide_detected: bool = False
    traces: list[PatternTraceEvent] = field(default_factory=list)


class ZoneState(ABC):
    """Abstract base state for the RiskZone State Machine."""

    level: RiskLevel
    name: str

    def on_enter(self, zone: RiskZone, context: StateTransitionContext) -> None:
        """Hook executed once when entering this state."""

    def on_exit(self, zone: RiskZone, context: StateTransitionContext) -> None:
        """Hook executed once when leaving this state."""

    def do_activity(
        self,
        zone: RiskZone,
        telemetry: ITelemetry,
        context: StateTransitionContext,
    ) -> None:
        """Ongoing activity executed while remaining in this state."""

    @abstractmethod
    def evaluate(
        self,
        zone: RiskZone,
        telemetry: ITelemetry,
        context: StateTransitionContext,
    ) -> None:
        """Evaluate guard conditions and call zone.transition_to(...) when triggered."""


def _conditions_normal(zone: RiskZone, telemetry: ITelemetry) -> bool:
    t = zone.thresholds
    return (
        telemetry.rainfall_mm_hr < t.rainfall_normal
        and telemetry.soil_moisture_pct < t.soil_moisture_normal
        and telemetry.slope_tilt_deg < t.slope_tilt_normal
    )


class SafeState(ZoneState):
    """Routine monitoring state. Escalates to Watch when rainfall > threshold (80 mm/hr)."""

    level = RiskLevel.SAFE
    name = "SafeState"

    def on_enter(self, zone: RiskZone, context: StateTransitionContext) -> None:
        zone.all_clear_granted = False

    def evaluate(
        self,
        zone: RiskZone,
        telemetry: ITelemetry,
        context: StateTransitionContext,
    ) -> None:
        t = zone.thresholds
        if (
            telemetry.rainfall_mm_hr > t.rainfall_watch
            or telemetry.soil_moisture_pct > t.soil_moisture_warning
            or telemetry.slope_tilt_deg > t.slope_tilt_critical
        ):
            zone.transition_to(WatchState(), context)
            # Allow multi-step escalation in a single spike while firing every entry/ hook
            zone.current_state.evaluate(zone, telemetry, context)


class WatchState(ZoneState):
    """Elevated rainfall watch. Escalates to Warning on high soil moisture, or recovers to Safe."""

    level = RiskLevel.WATCH
    name = "WatchState"

    def evaluate(
        self,
        zone: RiskZone,
        telemetry: ITelemetry,
        context: StateTransitionContext,
    ) -> None:
        t = zone.thresholds
        if (
            telemetry.soil_moisture_pct > t.soil_moisture_warning
            or telemetry.slope_tilt_deg > t.slope_tilt_critical
        ):
            zone.transition_to(WarningState(), context)
            zone.current_state.evaluate(zone, telemetry, context)
        elif _conditions_normal(zone, telemetry):
            zone.transition_to(SafeState(), context)


class WarningState(ZoneState):
    """Saturated soil warning. Escalates to Critical on slope tilt breach, or de-escalates to Watch."""

    level = RiskLevel.WARNING
    name = "WarningState"

    def evaluate(
        self,
        zone: RiskZone,
        telemetry: ITelemetry,
        context: StateTransitionContext,
    ) -> None:
        t = zone.thresholds
        if telemetry.slope_tilt_deg > t.slope_tilt_critical:
            zone.transition_to(CriticalState(), context)
        elif telemetry.soil_moisture_pct < t.soil_moisture_drop:
            zone.transition_to(WatchState(), context)


class CriticalState(ZoneState):
    """Active landslide emergency.

    - entry / triggerEvacuation()
    - do / trackRescueOps()
    - exit -> SafeState only when [zoneStabilized & allClear]
    """

    level = RiskLevel.CRITICAL
    name = "CriticalState"

    def on_enter(self, zone: RiskZone, context: StateTransitionContext) -> None:
        from app.domain.entities import PatternTraceEvent

        zone.all_clear_granted = False
        context.evacuation_triggered = True
        context.traces.append(
            PatternTraceEvent(
                pattern="State",
                component="CriticalState.on_enter",
                action="triggerEvacuation()",
                details=f"Full evacuation triggered for zone '{zone.zone_id}'",
            )
        )

    def do_activity(
        self,
        zone: RiskZone,
        telemetry: ITelemetry,
        context: StateTransitionContext,
    ) -> None:
        from app.domain.entities import PatternTraceEvent

        context.tracking_rescue_ops = True
        context.traces.append(
            PatternTraceEvent(
                pattern="State",
                component="CriticalState.do_activity",
                action="trackRescueOps()",
                details=f"Tracking rescue ops in '{zone.zone_id}' (tilt={telemetry.slope_tilt_deg} deg)",
            )
        )
        if telemetry.slope_tilt_deg >= zone.thresholds.secondary_slide_abort:
            context.secondary_slide_detected = True
            context.traces.append(
                PatternTraceEvent(
                    pattern="State",
                    component="CriticalState.do_activity",
                    action="severeSecondarySlide",
                    details=(
                        f"Secondary slide threshold breached: {telemetry.slope_tilt_deg} deg "
                        f">= {zone.thresholds.secondary_slide_abort} deg"
                    ),
                )
            )

    def evaluate(
        self,
        zone: RiskZone,
        telemetry: ITelemetry,
        context: StateTransitionContext,
    ) -> None:
        zone_stabilized = _conditions_normal(zone, telemetry)
        all_clear = zone.all_clear_granted and not zone.active_rescue_in_progress
        if zone_stabilized and all_clear:
            zone.transition_to(SafeState(), context)


def state_from_level(level: RiskLevel) -> ZoneState:
    """Rehydrate a ZoneState instance from a persisted RiskLevel."""
    mapping: dict[RiskLevel, type[ZoneState]] = {
        RiskLevel.SAFE: SafeState,
        RiskLevel.WATCH: WatchState,
        RiskLevel.WARNING: WarningState,
        RiskLevel.CRITICAL: CriticalState,
    }
    return mapping[level]()
