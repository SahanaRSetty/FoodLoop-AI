"""Provider-based transport booking abstraction (Phase 22).

All Phase 22 operations use the local `SimulationTransportProvider` sandbox.
`ExternalTransportProvider` is an explicit adapter interface only and rejects all
live booking calls in private DEMO mode.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal, Protocol

from app.core.errors import ForbiddenError


class TransportProviderError(Exception):
    """Normalized provider failure (timeout, rejection, unavailable)."""

    def __init__(self, message: str, *, code: str = "provider_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class ProviderBookingResult:
    provider_id: str
    provider_mode: Literal["simulation", "live"]
    simulation_label: str
    provider_booking_reference: str
    status: str
    normalized_payload: dict[str, Any]


@dataclass(frozen=True)
class ProviderInfo:
    provider_id: str
    name: str
    provider_mode: Literal["simulation", "live"]
    is_available: bool
    is_default: bool
    description: str


class TransportProvider(Protocol):
    provider_id: str
    name: str
    provider_mode: Literal["simulation", "live"]
    is_available: bool

    async def create_booking(
        self,
        *,
        internal_reference: str,
        assignment_id: uuid.UUID,
        partner_name: str,
        vehicle_id: uuid.UUID | None,
        simulate_outcome: str = "ok",
    ) -> ProviderBookingResult: ...

    async def confirm_booking(self, *, provider_booking_reference: str) -> ProviderBookingResult: ...

    async def cancel_booking(
        self, *, provider_booking_reference: str, reason: str
    ) -> ProviderBookingResult: ...

    async def get_booking_status(self, *, provider_booking_reference: str) -> ProviderBookingResult: ...


class SimulationTransportProvider:
    """Fully functional local sandbox transport provider (no external APIs or real vehicles)."""

    provider_id = "simulation_sandbox"
    name = "FoodLoop Local Simulation Sandbox"
    provider_mode: Literal["simulation", "live"] = "simulation"
    is_available = True

    async def create_booking(
        self,
        *,
        internal_reference: str,
        assignment_id: uuid.UUID,
        partner_name: str,
        vehicle_id: uuid.UUID | None,
        simulate_outcome: str = "ok",
    ) -> ProviderBookingResult:
        if simulate_outcome == "timeout":
            raise TransportProviderError(
                "Simulated sandbox timeout while requesting transport booking",
                code="provider_timeout",
            )
        if simulate_outcome == "reject":
            raise TransportProviderError(
                "Simulated sandbox rejected the booking request",
                code="provider_rejected",
            )
        if simulate_outcome == "error":
            raise TransportProviderError(
                "Simulated sandbox internal error",
                code="provider_error",
            )

        demo_ref = f"DEMO-SIM-{uuid.uuid4().hex[:10].upper()}"
        return ProviderBookingResult(
            provider_id=self.provider_id,
            provider_mode="simulation",
            simulation_label="SIMULATION",
            provider_booking_reference=demo_ref,
            status="requested",
            normalized_payload={
                "demo_reference": demo_ref,
                "internal_reference": internal_reference,
                "assignment_id": str(assignment_id),
                "partner_name": partner_name,
                "vehicle_id": str(vehicle_id) if vehicle_id else None,
                "simulation": True,
                "notice": "SIMULATION — NO REAL TRANSPORT BOOKED",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def confirm_booking(self, *, provider_booking_reference: str) -> ProviderBookingResult:
        return ProviderBookingResult(
            provider_id=self.provider_id,
            provider_mode="simulation",
            simulation_label="SIMULATION",
            provider_booking_reference=provider_booking_reference,
            status="confirmed",
            normalized_payload={
                "demo_reference": provider_booking_reference,
                "confirmed": True,
                "simulation": True,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def cancel_booking(
        self, *, provider_booking_reference: str, reason: str
    ) -> ProviderBookingResult:
        return ProviderBookingResult(
            provider_id=self.provider_id,
            provider_mode="simulation",
            simulation_label="SIMULATION",
            provider_booking_reference=provider_booking_reference,
            status="cancelled",
            normalized_payload={
                "demo_reference": provider_booking_reference,
                "cancelled": True,
                "reason": reason,
                "simulation": True,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def get_booking_status(self, *, provider_booking_reference: str) -> ProviderBookingResult:
        return ProviderBookingResult(
            provider_id=self.provider_id,
            provider_mode="simulation",
            simulation_label="SIMULATION",
            provider_booking_reference=provider_booking_reference,
            status="confirmed",
            normalized_payload={
                "demo_reference": provider_booking_reference,
                "simulation": True,
                "synced_at": datetime.now(timezone.utc).isoformat(),
            },
        )


class ExternalTransportProvider:
    """Adapter interface for future external carrier integration (disabled in DEMO mode)."""

    provider_id = "external_adapter"
    name = "External Carrier Adapter (Disabled in DEMO)"
    provider_mode: Literal["simulation", "live"] = "live"
    is_available = False

    def _reject_live(self) -> None:
        raise ForbiddenError(
            "Live external transport booking is disabled in DEMO mode. No real vehicles can be booked.",
            code="live_transport_disabled",
        )

    async def create_booking(self, **_kwargs: Any) -> ProviderBookingResult:
        self._reject_live()
        raise AssertionError("unreachable")

    async def confirm_booking(self, **_kwargs: Any) -> ProviderBookingResult:
        self._reject_live()
        raise AssertionError("unreachable")

    async def cancel_booking(self, **_kwargs: Any) -> ProviderBookingResult:
        self._reject_live()
        raise AssertionError("unreachable")

    async def get_booking_status(self, **_kwargs: Any) -> ProviderBookingResult:
        self._reject_live()
        raise AssertionError("unreachable")


_SIMULATION_PROVIDER = SimulationTransportProvider()
_EXTERNAL_PROVIDER = ExternalTransportProvider()


def list_transport_providers() -> list[ProviderInfo]:
    return [
        ProviderInfo(
            provider_id=_SIMULATION_PROVIDER.provider_id,
            name=_SIMULATION_PROVIDER.name,
            provider_mode="simulation",
            is_available=True,
            is_default=True,
            description="Local deterministic sandbox provider. Generates DEMO-SIM references without real bookings.",
        ),
        ProviderInfo(
            provider_id=_EXTERNAL_PROVIDER.provider_id,
            name=_EXTERNAL_PROVIDER.name,
            provider_mode="live",
            is_available=False,
            is_default=False,
            description="Future external carrier adapter interface. Intentionally disabled in private DEMO mode.",
        ),
    ]


def get_transport_provider(provider_id: str | None = None) -> TransportProvider:
    selected = (provider_id or "simulation_sandbox").strip()
    if selected == "simulation_sandbox":
        return _SIMULATION_PROVIDER
    if selected in ("external_adapter", "live"):
        return _EXTERNAL_PROVIDER
    raise ForbiddenError(
        f"Unsupported or disabled transport provider '{selected}'. Only simulation_sandbox is enabled.",
        code="unsupported_transport_provider",
    )
