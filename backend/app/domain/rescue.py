"""RescueOperation State Machine + Fork/Join Evacuation Progress tracker."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.domain.enums import RescueStatus
from app.domain.evacuation import EvacuationPlan


class InvalidStateTransitionError(ValueError):
    """Raised when a RescueOperation attempts an illegal state machine transition."""


@dataclass
class EvacuationProgress:
    """Tracks the Citizen fork branch ('confirm evacuation') for the Fork/Join closed loop."""

    expected_citizen_ids: tuple[str, ...]
    confirmed_citizen_ids: set[str] = field(default_factory=set)

    @property
    def total_citizens(self) -> int:
        return len(self.expected_citizen_ids)

    @property
    def confirmed_count(self) -> int:
        return len(self.confirmed_citizen_ids)

    @property
    def is_all_confirmed(self) -> bool:
        if self.total_citizens == 0:
            return True
        return set(self.expected_citizen_ids).issubset(self.confirmed_citizen_ids)

    def confirm_citizen(self, citizen_id: str) -> None:
        if self.expected_citizen_ids and citizen_id not in self.expected_citizen_ids:
            raise ValueError(f"Citizen '{citizen_id}' is not registered in this evacuation zone")
        self.confirmed_citizen_ids.add(citizen_id)


@dataclass
class RescueOperation:
    """Finite State Machine governing a rescue mission from dispatch to completion/abort.

    Legal Transitions:
    - Created       --assign_team()-->             Assigned
    - Assigned      --team_departed()-->           EnRoute
    - EnRoute       --arrived_at_zone()-->         ActiveRescue
    - ActiveRescue  --all_citizens_evacuated()-->  Completed
    - ActiveRescue  --abort_secondary_slide()-->   Aborted
    """

    zone_id: str
    alert_id: str
    evacuation_plan: EvacuationPlan
    operation_id: str = field(default_factory=lambda: f"rop-{uuid4().hex[:8]}")
    assigned_team_id: str | None = None
    status: RescueStatus = RescueStatus.CREATED
    evacuation_progress: EvacuationProgress = field(
        default_factory=lambda: EvacuationProgress(expected_citizen_ids=())
    )
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    abort_reason: str | None = None
    status_log: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if not self.status_log:
            self._log_transition(None, self.status, "Rescue operation created")

    def _require_status(self, expected: RescueStatus, action: str) -> None:
        if self.status != expected:
            raise InvalidStateTransitionError(
                f"Cannot execute '{action}' while RescueOperation '{self.operation_id}' "
                f"is in state {self.status.value} (expected {expected.value})"
            )

    def _log_transition(
        self,
        from_status: RescueStatus | None,
        to_status: RescueStatus,
        note: str,
    ) -> None:
        self.status_log.append(
            {
                "from": from_status.value if from_status else None,
                "to": to_status.value,
                "note": note,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )

    def assign_team(self, team_id: str) -> RescueStatus:
        self._require_status(RescueStatus.CREATED, "assignTeam()")
        if not team_id or not team_id.strip():
            raise ValueError("team_id must be non-empty")
        prev = self.status
        self.assigned_team_id = team_id.strip()
        self.status = RescueStatus.ASSIGNED
        self._log_transition(prev, self.status, f"Assigned team {self.assigned_team_id}")
        return self.status

    def team_departed(self) -> RescueStatus:
        self._require_status(RescueStatus.ASSIGNED, "teamDeparted()")
        prev = self.status
        self.status = RescueStatus.EN_ROUTE
        self._log_transition(prev, self.status, f"Team {self.assigned_team_id} departed to zone")
        return self.status

    def arrived_at_zone(self) -> RescueStatus:
        self._require_status(RescueStatus.EN_ROUTE, "arrivedAtZone()")
        prev = self.status
        self.status = RescueStatus.ACTIVE_RESCUE
        self._log_transition(prev, self.status, f"Team {self.assigned_team_id} arrived at zone")
        return self.status

    def confirm_citizen_evacuated(self, citizen_id: str) -> EvacuationProgress:
        """Record citizen-side confirmation along the parallel Citizen fork track."""
        self.evacuation_progress.confirm_citizen(citizen_id)
        return self.evacuation_progress

    def _elapsed_seconds(self, end_time: datetime) -> float:
        start = self.created_at if self.created_at.tzinfo else self.created_at.replace(tzinfo=UTC)
        return round((end_time - start).total_seconds(), 2)

    def all_citizens_evacuated(self, *, on_site_override: bool = False) -> RescueStatus:
        """Close the Fork/Join loop and transition ActiveRescue -> Completed.

        By default enforces that every registered citizen has confirmed evacuation
        (or allows rescue team on-site verification override if a citizen lost signal).
        """
        self._require_status(RescueStatus.ACTIVE_RESCUE, "allCitizensEvacuated()")
        if not self.evacuation_progress.is_all_confirmed and not on_site_override:
            remaining = (
                self.evacuation_progress.total_citizens
                - self.evacuation_progress.confirmed_count
            )
            raise InvalidStateTransitionError(
                f"Fork/Join incomplete: {remaining} citizen(s) have not confirmed evacuation yet "
                f"(pass on_site_override=True for manual rescue verification)"
            )
        prev = self.status
        self.status = RescueStatus.COMPLETED
        self.completed_at = datetime.now(UTC)
        duration_sec = self._elapsed_seconds(self.completed_at)
        self.metrics = {
            "duration_seconds": duration_sec,
            "citizens_confirmed": self.evacuation_progress.confirmed_count,
            "total_citizens": self.evacuation_progress.total_citizens,
            "on_site_override_used": on_site_override,
            "outcome": "COMPLETED",
        }
        self._log_transition(prev, self.status, "All citizens evacuated; Fork/Join closed")
        return self.status

    def abort_secondary_slide(self, reason: str = "Severe secondary landslide detected") -> RescueStatus:
        """Emergency abort transition ActiveRescue -> Aborted on [severeSecondarySlide]."""
        self._require_status(RescueStatus.ACTIVE_RESCUE, "abortSecondarySlide()")
        prev = self.status
        self.status = RescueStatus.ABORTED
        self.abort_reason = reason
        self.completed_at = datetime.now(UTC)
        duration_sec = self._elapsed_seconds(self.completed_at)
        self.metrics = {
            "duration_seconds": duration_sec,
            "citizens_confirmed": self.evacuation_progress.confirmed_count,
            "total_citizens": self.evacuation_progress.total_citizens,
            "outcome": "ABORTED",
            "reason": reason,
        }
        self._log_transition(prev, self.status, f"ABORTED: {reason}")
        return self.status
