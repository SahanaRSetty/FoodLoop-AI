# FoodLoop AI — Production Deployment Preparation Guide

> **Note:** This document prepares FoodLoop AI for controlled production deployment. It does **not** activate live transport carriers, live GPS tracking, or binary file storage—those integrations remain in `SIMULATION` / metadata-only mode until configured.

---

## 1. Architecture & Prerequisites

- **Frontend:** Static SPA built with React 19 + TypeScript + Vite (`frontend/dist/` via `npm run build`), served behind Nginx, CDN, or a reverse proxy with SPA history fallback (`try_files $uri /index.html`).
- **Backend:** FastAPI + Uvicorn/Gunicorn ASGI workers (`uvicorn app.main:app --host 0.0.0.0 --port 8001 --workers 2`), connecting to PostgreSQL 16 + `pgvector` and Redis 7.
- **PostgreSQL 16 (`pgvector/pgvector:pg16`):** Relational store (45 tables across migrations `0001`–`0008`) with database-level integrity triggers and vector storage.
- **Redis 7 (`redis:7-alpine`):** JWT JTI revocation blocklist, idempotency cache, LangGraph orchestration state, and route cache.

### Prerequisites
- Python 3.14+, Node.js 22+, Docker & Docker Compose (for local/staging backing services), PostgreSQL 16 with `pgvector`, Redis 7.

---

## 2. Environment Variable Reference (No Real Secrets)

Set these in your production secrets manager or `.env` (never commit `.env`):

| Variable | Production Requirement | Description |
|---|---|---|
| `APP_ENV` | `production` | Disables `/docs`, `/redoc`, `/openapi.json`, enables JSON logs, enforces strict startup validation. |
| `SECRET_KEY` | Strong random `>= 32` chars | Signs JWTs (`HS256`). Startup aborts in production if placeholder or `< 32` chars. |
| `CORS_ORIGINS` | Explicit `https://...` origins | Comma-separated allowed origins. `*` is rejected by `Settings`. |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT` | Dedicated DB credentials | PostgreSQL connection parameters. |
| `REDIS_HOST`, `REDIS_PORT` | Internal Redis host/port | Used for token revocation, idempotency, and orchestration state. |
| `ALLOW_DEMO_DATA` | `false` | Startup aborts in production if `true`. |
| `TRANSPORT_MODE` | `simulation` (default) | Keeps transport in `SIMULATION` mode. |
| `LLM_ENABLED`, `LLM_PROVIDER`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | Optional | Leave `ANTHROPIC_API_KEY` empty for deterministic-only mode. |
| `EMBEDDING_PROVIDER` | `unavailable` (default) | Uses lexical RAG fallback unless an embedding provider is configured. |
| `ROUTING_PROVIDER`, `OSRM_BASE_URL` | `haversine` or self-hosted OSRM | Do not rely on `router.project-osrm.org` for production traffic. |
| `VITE_API_BASE_URL` | `https://api.yourdomain.com` | Frontend build-time API origin (validated at runtime in `src/config/env.ts`). |

---

## 3. Safe Database Creation & Migration Procedure

1. **Create dedicated database & extension** (never mix test `foodloop_test` and production databases):
   ```sql
   CREATE DATABASE foodloop;
   \c foodloop
   CREATE EXTENSION IF NOT EXISTS vector;
   ```
2. **Back up before any migration:**
   ```bash
   pg_dump -Fc -U "$POSTGRES_USER" -h "$POSTGRES_HOST" "$POSTGRES_DB" > backup_pre_migrate.dump
   ```
3. **Verify target database & Alembic head** from `backend/`:
   ```bash
   python -m alembic heads
   python -m alembic current
   ```
4. **Apply migrations** (note: `env.py` includes a Phase 2b safety guard defaulting to `foodloop_test` unless explicitly configured for your controlled migration run—verify target DB name before executing):
   ```bash
   python -m alembic upgrade head
   ```
5. **Production does NOT auto-seed demo data:** `app/main.py` never seeds demo accounts or demo donations on startup. Only reference tables (`roles`, `status_transitions`, `food_categories`, `safety_rule_sources`, `safety_rules`) are seeded via migrations `0002`–`0005` and `0008`.

---

## 4. Docker Setup & Startup Instructions

`docker-compose.yml` provides local/staging infrastructure services (`postgres`, `redis`, `mailpit`):
```bash
docker compose up -d
docker compose ps
```
For production, use managed PostgreSQL 16 (`pgvector`) and managed Redis 7 with TLS and private networking, and run the backend/frontend behind a TLS-terminating reverse proxy.

---

## 5. Backend & Frontend Deployment Steps

### Backend
1. Install dependencies in a virtual environment (`pip install -r backend/requirements.txt`).
2. Set production environment variables (`APP_ENV=production`, strong `SECRET_KEY`, `ALLOW_DEMO_DATA=false`, explicit `CORS_ORIGINS`).
3. Run database migrations and verify `alembic current` == `0008`.
4. Start the ASGI server:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8001 --workers 2
   ```

### Frontend
1. Set `VITE_API_BASE_URL=https://api.yourdomain.com` (and optional `VITE_API_TIMEOUT_MS=10000`).
2. Build static assets from `frontend/`:
   ```bash
   npm ci
   npm run typecheck
   npm run build
   ```
3. Deploy `frontend/dist/` to your CDN or static web server configured with SPA fallback to `index.html`. Production builds automatically exclude `/dev/components` and `/dev/api-status` (`import.meta.env.DEV === false`).

---

## 6. Health Checks & Troubleshooting

- **Liveness:** `GET /api/v1/health` → `200 OK`
- **Readiness (PostgreSQL + `pgvector` + Redis):** `GET /api/v1/health/ready` → `200 OK` (`503` if a dependency is unreachable)
- **Runtime Flags (non-sensitive):** `GET /api/v1/system/info`
- **Troubleshooting:**
  - Every response includes `X-Request-ID` for log correlation.
  - Startup aborts immediately in `APP_ENV=production` if `SECRET_KEY` is weak/placeholder or `ALLOW_DEMO_DATA=true`.
  - `401` on `/auth/login` or protected routes: check `SECRET_KEY` consistency across workers and Redis connectivity for token revocation.

---

## 7. Backup & Recovery Recommendations

- **PostgreSQL:** Automated daily `pg_dump` snapshots + WAL archiving for Point-in-Time Recovery (PITR). Test restores regularly into an isolated staging DB.
- **Redis:** Enable AOF persistence (`--appendonly yes`, already enabled in `docker-compose.yml`) for JTI revocation continuity across restarts.

---

## 8. Production Security Checklist

- [ ] `APP_ENV=production` (disables `/docs`, `/redoc`, `/openapi.json`, enables JSON logging)
- [ ] `SECRET_KEY` is a unique cryptographic random string (`>= 32` chars)
- [ ] `ALLOW_DEMO_DATA=false`
- [ ] `CORS_ORIGINS` lists only explicit HTTPS frontend origin(s)
- [ ] HTTPS/TLS terminated at reverse proxy with HSTS enabled
- [ ] Security headers verified (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` on `/api/v1/auth/*`)
- [ ] No `.env` files, API keys, or DB passwords committed to git
- [ ] Separate non-donor accounts provisioned for `human_reviewer` and `verifier` roles (self-review is blocked at API and DB levels)

---

## 9. Simulation vs. Live Integrations

- **Transport & Tracking:** `TRANSPORT_MODE=simulation` is the default and only implemented carrier mode. Simulated assignments are always labelled `SIMULATION`, use event-based tracking (no live GPS), and **never** count toward verified real-world impact metrics (enforced by service logic and PostgreSQL triggers).
- **Proof-of-Delivery & Safety Evidence Attachments:** Currently metadata-only references (with `..` traversal blocked). Binary object storage (S3/GCS) must be integrated before accepting file uploads in production.
- **Food Safety & Human Gates:** Automated AI/LLM assessments can never emit `"safe"` or approve donations; human `human_reviewer` and `verifier` approvals remain mandatory.
