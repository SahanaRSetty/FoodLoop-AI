"""Unit tests for Phase 22 transport provider abstraction and sandbox outcomes."""

from __future__ import annotations

import uuid

import pytest

from app.core.errors import ForbiddenError
from app.services.transport_providers import (
    ExternalTransportProvider,
    SimulationTransportProvider,
    TransportProviderError,
    get_transport_provider,
    list_transport_providers,
)


def test_provider_registry_defaults_to_simulation() -> None:
    providers = list_transport_providers()
    by_id = {p.provider_id: p for p in providers}
    assert by_id["simulation_sandbox"].is_default is True
    assert by_id["simulation_sandbox"].is_available is True
    assert by_id["external_adapter"].is_available is False
    assert isinstance(get_transport_provider(), SimulationTransportProvider)
    assert isinstance(get_transport_provider("external_adapter"), ExternalTransportProvider)
    with pytest.raises(ForbiddenError):
        get_transport_provider("unknown_carrier")


@pytest.mark.asyncio
async def test_simulation_provider_outcomes_and_external_rejection() -> None:
    sim = SimulationTransportProvider()
    res = await sim.create_booking(
        internal_reference="BK-DEMO-1234",
        assignment_id=uuid.uuid4(),
        partner_name="Demo Fleet",
        vehicle_id=None,
    )
    assert res.provider_booking_reference.startswith("DEMO-SIM-")
    assert res.simulation_label == "SIMULATION"

    for outcome in ("timeout", "reject", "error"):
        with pytest.raises(TransportProviderError):
            await sim.create_booking(
                internal_reference="BK-DEMO-FAIL",
                assignment_id=uuid.uuid4(),
                partner_name="Demo Fleet",
                vehicle_id=None,
                simulate_outcome=outcome,
            )

    ext = ExternalTransportProvider()
    with pytest.raises(ForbiddenError):
        await ext.create_booking(internal_reference="X", assignment_id=uuid.uuid4(), partner_name="X", vehicle_id=None)
