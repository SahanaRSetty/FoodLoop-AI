# FoodLoop AI — Phase 11 (Logistics, Route Optimization, Tracking & Verification)

## 1. Route Optimization & Multi-Stop Planning
- **Service**: `backend/app/services/routing.py` (`optimize_route`, `get_route_recommendation`).
- **Providers**: `OSRMProvider` (when `use_external_routing=true` and `ROUTING_PROVIDER=osrm`) with automatic `HaversineFallbackProvider` on timeout/error.
- **Safety & Honesty**: Straight-line Haversine estimates are explicitly marked `is_road_distance=false` and `SIMULATION`; route recommendations never auto-create transport assignments.
- **Multi-Stop**: Supports multiple donation pickups and NGO drop-offs with nearest-neighbor ordering, alternative sequence, payload capacity, refrigeration compatibility, and active assignment conflict checks.

## 2. Event-Based Tracking & Proof of Delivery
- **Tracking**: `backend/app/services/tracking.py` (`record_tracking_event`, `get_assignment_tracking`) maps lifecycle events onto `assignment_status_history`, `transport_simulation_records` (`SIMULATION`), and `audit_events`. Explicitly reports `tracking_mode="event_based"` (no fake GPS).
- **Proof of Pickup/Delivery**: `services/verification.py` prevents duplicate `pickup`/`delivery` confirmations per `(donation_id, assignment_id)` and stores metadata references (binary attachment storage deferred).

## 3. Distribution Verification & Exception Management
- **Verification**: Calculates `discrepancy_pct`, enforces human verifier roles (`admin`, `verifier`, `human_reviewer`), and excludes simulated/demo deliveries from `counts_toward_verified_metrics` and `verified_distributions`.
- **Exceptions**: `operational_exceptions` table (Migration `0007` on `foodloop_test`) + `services/exceptions.py` + `/api/v1/exceptions*` with `AuditEvent` logging and role-gated resolution.

## 4. Frontend Integration
- `/logistics` (`LogisticsDashboardPage.tsx` + `RouteMap.tsx` using `react-leaflet`) displays pickup plans, assignments with `SIMULATION` badge, route optimization map, event-based tracking timeline, verification status, and exception resolution controls.
