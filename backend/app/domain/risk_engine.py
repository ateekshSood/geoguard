"""IRiskEvaluator contract & RiskAssessmentEngine scoring + ZoneState evaluation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.domain.entities import PatternTraceEvent, RiskAssessment, RiskZone, ZoneThresholds
from app.domain.enums import RiskLevel
from app.domain.telemetry import ITelemetry
from app.domain.zone_states import StateTransitionContext


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    """Output returned by RiskAssessmentEngine.evaluate(zone, telemetry)."""

    assessment: RiskAssessment
    previous_state: str
    current_state: str
    state_changed: bool
    evacuation_triggered: bool
    tracking_rescue_ops: bool
    secondary_slide_detected: bool
    traces: tuple[PatternTraceEvent, ...]


class IRiskEvaluator(ABC):
    """Interface for landslide risk scoring and zone evaluation."""

    @abstractmethod
    def compute_risk_score(
        self,
        telemetry: ITelemetry,
        thresholds: ZoneThresholds,
    ) -> float:
        """Compute a normalized risk score in [0.0, 100.0]."""

    @abstractmethod
    def evaluate(self, zone: RiskZone, telemetry: ITelemetry) -> EvaluationResult:
        """Evaluate incoming telemetry against a RiskZone and record a RiskAssessment."""


class RiskAssessmentEngine(IRiskEvaluator):
    """Concrete risk evaluator aligning weighted telemetry scoring with ZoneState transitions."""

    RAINFALL_WEIGHT = 0.30
    MOISTURE_WEIGHT = 0.35
    TILT_WEIGHT = 0.35

    def compute_risk_score(
        self,
        telemetry: ITelemetry,
        thresholds: ZoneThresholds,
    ) -> float:
        """Weighted normalized risk index (0–100) relative to zone trigger thresholds.

        Each sensor contributes proportionally relative to its critical ceiling so that:
        - Safe readings stay ~0–40
        - Watch (heavy rainfall) rises to ~40–60
        - Warning (saturated soil) rises to ~60–80
        - Critical (slope tilt breach) reaches ~80–100
        """
        rain_ratio = min(1.0, telemetry.rainfall_mm_hr / max(thresholds.rainfall_watch * 1.5, 1.0))
        moisture_ratio = min(
            1.0, telemetry.soil_moisture_pct / max(thresholds.soil_moisture_warning * 1.2, 1.0)
        )
        tilt_ratio = min(
            1.0, telemetry.slope_tilt_deg / max(thresholds.slope_tilt_critical * 1.2, 1.0)
        )
        raw_score = (
            rain_ratio * self.RAINFALL_WEIGHT
            + moisture_ratio * self.MOISTURE_WEIGHT
            + tilt_ratio * self.TILT_WEIGHT
        ) * 100.0
        return round(max(0.0, min(100.0, raw_score)), 2)

    def evaluate(self, zone: RiskZone, telemetry: ITelemetry) -> EvaluationResult:
        """Run ZoneState evaluation, execute ongoing state activity, and compose RiskAssessment."""
        previous_state_name = zone.current_state.name
        context = StateTransitionContext()

        # 1. Delegate transition decision to the RiskZone State Machine
        zone.current_state.evaluate(zone, telemetry, context)

        # 2. Execute do-activity for the active state (e.g., CriticalState.trackRescueOps())
        zone.current_state.do_activity(zone, telemetry, context)

        # 3. Compute normalized risk score aligned with current severity
        score = self.compute_risk_score(telemetry, zone.thresholds)
        if zone.risk_level == RiskLevel.CRITICAL and score < 80.0:
            score = max(score, 85.0)

        # 4. Compose RiskAssessment inside RiskZone (1..* composition)
        assessment = zone.record_assessment(
            risk_score=score,
            level=zone.risk_level,
            telemetry=telemetry,
        )

        return EvaluationResult(
            assessment=assessment,
            previous_state=previous_state_name,
            current_state=zone.current_state.name,
            state_changed=previous_state_name != zone.current_state.name,
            evacuation_triggered=context.evacuation_triggered,
            tracking_rescue_ops=context.tracking_rescue_ops,
            secondary_slide_detected=context.secondary_slide_detected,
            traces=tuple(context.traces),
        )
