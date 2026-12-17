# Phase 20 — Platform-Wide Administration (`platform_admin`)

## 1. Platform-Admin RBAC Model
- Dedicated system role: `platform_admin` (seeded in Alembic migration `0013_platform_admin_governance`).
- Explicit permissions attached to `platform_admin`:
  - `platform_admin:overview:read`
  - `platform_admin:users:read`
  - `platform_admin:users:suspend`
  - `platform_admin:organisations:read`
  - `platform_admin:organisations:suspend`
  - `platform_admin:roles:read`
  - `platform_admin:roles:manage`
  - `platform_admin:memberships:manage`
  - `platform_admin:audit:read`
- `operator`, legacy `admin`, `human_reviewer`, `verifier`, `logistics_coordinator`, `ngo_user`, and `donor` accounts do **not** receive `platform_admin` privileges implicitly.
- Organisation-level membership roles (`owner`, `admin`, `manager`, `staff`, `viewer`) remain strictly isolated from platform-level roles.

## 2. Controlled One-Time Admin Bootstrap
- No user is auto-promoted on registration, and there is no public HTTP bootstrap endpoint.
- Use the CLI script `backend/scripts/bootstrap_platform_admin.py` against `foodloop_test`:
  ```powershell
  cd D:\foodloop-ai\backend
  $env:POSTGRES_DB = "foodloop_test"
  $env:ADMIN_BOOTSTRAP_EMAIL = "platform-admin@example.org"
  $env:ADMIN_BOOTSTRAP_NAME = "Demo Platform Admin"
  .\.venv\Scripts\python.exe -m scripts.bootstrap_platform_admin --prompt-password
  ```
- Repeated execution is blocked once an active `platform_admin` exists (`409 Conflict`).
- Every bootstrap action is recorded in `audit_events` (`action="platform_admin_bootstrapped"`).

## 3. Admin API Endpoints (`/api/v1/admin/*`)
- `GET /api/v1/admin/overview` — user, organisation, NGO verification, and recent governance summaries.
- `GET /api/v1/admin/users`, `GET /api/v1/admin/users/{user_id}` — paginated search/filter without secret fields (`password_hash` and tokens are never returned).
- `PATCH /api/v1/admin/users/{user_id}/suspend` and `PATCH /api/v1/admin/users/{user_id}/reactivate`.
- `GET /api/v1/admin/organisations`, `GET /api/v1/admin/organisations/{organisation_id}`.
- `PATCH /api/v1/admin/organisations/{organisation_id}/suspend` and `PATCH /api/v1/admin/organisations/{organisation_id}/reactivate`.
- `PATCH /api/v1/admin/organisations/{organisation_id}/memberships/{membership_id}`.
- `GET /api/v1/admin/roles`, `GET /api/v1/admin/users/{user_id}/roles`, `POST /api/v1/admin/users/{user_id}/roles`, `DELETE /api/v1/admin/users/{user_id}/roles/{role_id}`.
- `GET /api/v1/admin/audit` — filterable, append-only governance audit history.

## 4. Suspension, Reactivation & Safety Guarantees
- Suspending a user sets `is_active=False`, records `suspended_at` / `suspended_reason` / `suspended_by_user_id`, revokes all active JWT sessions via `revoke_user_sessions` (Redis + local fallback), blocks future logins, logs an `AuditEvent`, and dispatches an in-app security notification.
- Self-suspension, self-role modification, and suspending/revoking the **last active `platform_admin`** are blocked on the backend.
- Reactivating a user preserves `email_verified` as-is and does not automatically restore revoked roles.
- Organisation suspension does not bypass or alter NGO verification gates.

## 5. Private Demo Limitations
- Intended for private local demonstration (`foodloop_test` only). No unsolicited external emails are sent on suspension or role changes.
