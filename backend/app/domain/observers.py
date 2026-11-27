"""Observer Pattern (INotifier / RiskObserver) with asyncio parallel broadcast."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.domain.alerts import Alert
from app.domain.entities import PatternTraceEvent, RiskZone
from app.domain.evacuation import EvacuationPlan


@dataclass(frozen=True, slots=True)
class NotificationEvent:
    """Immutable event payload fanned out to all subscribed RiskObservers."""

    zone: RiskZone
    alert: Alert
    evacuation_plan: EvacuationPlan | None = None
    traces: tuple[PatternTraceEvent, ...] = field(default_factory=tuple)
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


AsyncDeliveryHook = Callable[[dict[str, Any]], Awaitable[None]]


class RiskObserver(ABC):
    """Observer / INotifier interface receiving parallel risk alert broadcasts."""

    name: str

    @abstractmethod
    async def update(self, event: NotificationEvent) -> dict[str, Any]:
        """Handle a broadcast NotificationEvent and return a delivery receipt."""


# Alias matching template UML naming (INotifier / RiskObserver)
INotifier = RiskObserver


class RiskSubject:
    """Observable publisher managing observer subscriptions and parallel asyncio fan-out."""

    def __init__(self) -> None:
        self._observers: list[RiskObserver] = []

    @property
    def observers(self) -> tuple[RiskObserver, ...]:
        return tuple(self._observers)

    def subscribe(self, observer: RiskObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def unsubscribe(self, observer: RiskObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    async def notify_observers(self, event: NotificationEvent) -> list[dict[str, Any]]:
        """Trigger parallel updates across all subscribed observers using asyncio.gather."""
        if not self._observers:
            return []
        results = await asyncio.gather(*(obs.update(event) for obs in self._observers))
        return list(results)


class CitizenNotifier(RiskObserver):
    """Simulated SMS / Push gateway delivering alerts and shelter routes to citizens in the zone."""

    name = "CitizenNotifier"

    def __init__(self, delivery_hook: AsyncDeliveryHook | None = None) -> None:
        self._delivery_hook = delivery_hook
        self.delivered_messages: list[dict[str, Any]] = []

    async def update(self, event: NotificationEvent) -> dict[str, Any]:
        receipt = {
            "observer": self.name,
            "channel": "sms_push_gateway",
            "zone_id": event.zone.zone_id,
            "alert_id": event.alert.alert_id,
            "level": event.alert.level.value,
            "recipients": [c.citizen_id for c in event.zone.citizens],
            "recipient_count": len(event.zone.citizens),
            "shelter": (
                event.evacuation_plan.target_shelter.name
                if event.evacuation_plan and event.evacuation_plan.target_shelter
                else None
            ),
            "message": event.alert.recommended_action,
        }
        self.delivered_messages.append(receipt)
        if self._delivery_hook:
            await self._delivery_hook(receipt)
        return receipt


class RescueDispatcher(RiskObserver):
    """Notifies rescue operations teams when standby or active dispatch is required."""

    name = "RescueDispatcher"

    def __init__(self, delivery_hook: AsyncDeliveryHook | None = None) -> None:
        self._delivery_hook = delivery_hook
        self.dispatches: list[dict[str, Any]] = []

    async def update(self, event: NotificationEvent) -> dict[str, Any]:
        requires_dispatch = bool(
            event.evacuation_plan and event.evacuation_plan.requires_rescue_dispatch
        )
        mode = "DISPATCH" if requires_dispatch else (
            "STANDBY" if event.alert.level.value == "WARNING" else "LOG_ONLY"
        )
        receipt = {
            "observer": self.name,
            "mode": mode,
            "zone_id": event.zone.zone_id,
            "alert_id": event.alert.alert_id,
            "level": event.alert.level.value,
            "strategy": event.evacuation_plan.strategy_name if event.evacuation_plan else None,
            "estimated_evacuees": (
                event.evacuation_plan.estimated_evacuees if event.evacuation_plan else 0
            ),
        }
        self.dispatches.append(receipt)
        if self._delivery_hook:
            await self._delivery_hook(receipt)
        return receipt


class AdminDashboardNotifier(RiskObserver):
    """Streams live state changes, risk alerts, and advisory logs to the Admin Dashboard."""

    name = "AdminDashboardNotifier"

    def __init__(self, delivery_hook: AsyncDeliveryHook | None = None) -> None:
        self._delivery_hook = delivery_hook
        self.dashboard_events: list[dict[str, Any]] = []

    async def update(self, event: NotificationEvent) -> dict[str, Any]:
        receipt = {
            "observer": self.name,
            "zone_id": event.zone.zone_id,
            "state": event.zone.current_state.name,
            "level": event.alert.level.value,
            "alert_title": event.alert.title,
            "risk_score": event.alert.risk_score,
            "channels": list(event.alert.channels),
        }
        self.dashboard_events.append(receipt)
        if self._delivery_hook:
            await self._delivery_hook(receipt)
        return receipt
