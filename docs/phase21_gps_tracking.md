# Phase 21 — Live GPS Tracking & Real-Time Location Updates

## 1. GPS Provider Architecture & Modes
- `GpsTrackingProvider` protocol supports three explicit modes configured via `GPS_TRACKING_MODE`:
  - `simulation` (default): `SimulationGpsProvider` — retains existing deterministic simulation behaviour (`SIMULATION`).
  - `device`: `DeviceGpsProvider` — accepts authenticated external GPS device / mobile client coordinates (`LIVE GPS`).
  - `manual_test`: `ManualTestGpsProvider` — explicitly labelled local test coordinate submission (`MANUAL TEST`).
- Every location record stores its `provider_source` (`simulation`, `device`, `manual_test`). Simulated or manual test points are never labelled as real GPS.

## 2. Device Registration & Credential Security
- Authorised `platform_admin`, `admin`, or `logistics_coordinator` users register devices via `POST /api/v1/gps/devices` associated with a `partner_id` and `vehicle_id`.
- Generated secrets (`flgps_<token>`) are hashed with SHA-256 (`credential_hash`), and the plaintext secret is returned **once** on registration or `POST /api/v1/gps/devices/{device_id}/rotate-credential`.
- Ingestion endpoints authenticate devices via `X-GPS-Device-ID` and `X-GPS-Device-Token` using constant-time `hmac.compare_digest` verification, enforcing `is_active`, `not is_revoked`, and vehicle/partner ownership.

## 3. Location Ingestion, Validation & History
- `POST /api/v1/gps/ingest` and `POST /api/v1/gps/ingest/batch` validate:
  - Latitude `[-90, 90]`, Longitude `[-180, 180]`, timezone-aware `recorded_at`.
  - Future skew (`<= GPS_MAX_FUTURE_SKEW_SECONDS`, default `60s`) and age (`<= GPS_MAX_AGE_SECONDS`, default `86400s`).
  - Duplicate protection (`event_key`), per-device rate limiting (`GPS_INGEST_RATE_LIMIT_PER_MINUTE=120`), batch limit (`GPS_MAX_BATCH_SIZE=50`), and impossible coordinate jumps (`> GPS_MAX_SPEED_KMH`, default `180 km/h`).
- Records are stored append-only in `gps_location_records` with composite index `ix_gps_loc_assignment_recorded`.

## 4. Real-Time SSE Stream, Progress & ETA
- `GET /api/v1/gps/assignments/{assignment_id}/stream` provides an authenticated Server-Sent Events (`text/event-stream`) feed backed by `gps_stream_hub` with 15-second heartbeats and clean disconnect cleanup; frontend `useAssignmentGpsProgress` pairs SSE with 15-second polling fallback.
- `GET /api/v1/gps/assignments/{assignment_id}/progress` computes stop progress and remaining distance/ETA using the existing `OSRM` / `HaversineFallbackProvider`. GPS proximity **never** marks a delivery as confirmed; human confirmation remains mandatory.

## 5. Privacy, Retention & Hardware Status
- Location queries (`latest`, `history`, `progress`, `stream`) enforce RBAC and assignment/organisation ownership.
- **Hardware Status**: No physical GPS hardware was connected during this local DEMO implementation; testing used authenticated API ingestion and local test coordinates against `foodloop_test`.
