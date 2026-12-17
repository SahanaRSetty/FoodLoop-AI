# Phase 22 — Transport Provider Integration & Booking Management

## 1. Provider Architecture & Live Booking Restriction
- `TransportProvider` protocol (`backend/app/services/transport_providers.py`):
  - `SimulationTransportProvider` (`provider_id="simulation_sandbox"`, `provider_mode="simulation"`): local deterministic sandbox generating `DEMO-SIM-*` references with zero external network calls or real vehicle dispatches.
  - `ExternalTransportProvider` (`provider_id="external_adapter"`, `provider_mode="live"`): documented adapter interface intentionally disabled in private DEMO mode (`403 Forbidden`, `live_transport_disabled`).
- **Why live booking is disabled**: FoodLoop AI operates in private local DEMO mode (`TRANSPORT_MODE=simulation`). No live carrier APIs, payments, or external driver communications are enabled, and no UI control can activate a live provider.

## 2. Booking Lifecycle & Idempotency
- Tables added in Alembic migration `0015_transport_bookings`: `transport_bookings` and `transport_booking_status_history` with partial unique index `uq_transport_bookings_active_assignment` preventing duplicate active bookings per assignment.
- Validated state machine (`BOOKING_TRANSITIONS`): `draft -> requested -> confirmed -> ... -> completed`, plus `cancel_requested`, `cancelled`, and `failed -> requested` (retry).
- `POST /api/v1/transport-bookings` supports `Idempotency-Key` headers for safe retries without creating duplicate bookings.

## 3. API Endpoints
- `GET /api/v1/transport-providers` & `GET /api/v1/transport-providers/status`
- `POST /api/v1/transport-bookings`, `GET /api/v1/transport-bookings`, `GET /api/v1/transport-bookings/stats`
- `GET /api/v1/transport-bookings/{booking_id}`, `GET /api/v1/transport-bookings/{booking_id}/history`
- `POST /api/v1/transport-bookings/{booking_id}/confirm`, `/cancel`, `/retry`

## 4. GPS & Verification Separation
- Booking details display the assignment's latest GPS location and `LIVE GPS` / `MANUAL TEST` / `SIMULATION` badge, while preserving GPS history on cancellation/failure and requiring human delivery confirmation and distribution verification.
