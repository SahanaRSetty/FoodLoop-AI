# FoodLoop AI — Phase 12 (Impact Analytics & Reporting)

## 1. Calculation Methodology & Integrity Rules
- **Verified Impact**: Derived exclusively from `verified_distributions` joined with `distribution_verifications` (`counts_toward_verified_metrics=true`) and `donations` (`is_demo=false`). `verified_meals_supported` is computed only when an active `impact_assumption_sets` record exists (`verified_weight_kg / kg_per_meal`), otherwise returned as `null` (`Unavailable` in UI) with an explicit `data_limitations` entry.
- **Estimated Impact**: Computed from `impact_estimates` using cited `impact_assumption_sets`, strictly separated into `real_estimated_*` (`is_simulated=false`) and `simulated_estimated_*` (`is_simulated=true`). Duplicate estimates for the same `(donation_id, assumption_set_id)` are prevented.
- **Simulated Activity**: Counts `is_demo=true` donations, `execution_mode='simulation'` assignments/deliveries, and `transport_simulation_records`, always labelled `SIMULATION`.

## 2. Backend APIs (`/api/v1/impact`)
- `GET /api/v1/impact/summary?start_date=&end_date=` — Date-filtered verified, estimated, and simulated summaries, category breakdown, daily time-series, and limitations.
- `GET /api/v1/impact/ngos` — Organisation-scoped NGO verified distribution totals.
- `GET /api/v1/impact/assumption-sets` / `POST /api/v1/impact/assumption-sets`
- `GET /api/v1/impact/estimates` / `POST /api/v1/impact/estimates`
- `GET /api/v1/impact/report.csv?start_date=&end_date=` — Downloadable CSV report with separated Verified, Estimated, and Simulated rows.

## 3. Frontend Dashboard (`/impact`)
- [ImpactAnalyticsPage.tsx](file:///d:/foodloop-ai/frontend/src/pages/impact/ImpactAnalyticsPage.tsx) using forest-green/warm-ivory design system, date-range filters, skeleton loading, honest empty/error states, Recharts visualizations, CSV export, and methodology/assumptions panel.
