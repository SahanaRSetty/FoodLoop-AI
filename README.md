# FoodLoop AI

FoodLoop AI is a surplus food redistribution platform connecting food donors (restaurants, hotels, supermarkets, bakeries, and event organisers) with verified NGOs, volunteers, and transport partners. It coordinates donation intake, food-safety review, NGO matching, logistics, delivery verification, and impact analytics with mandatory human-in-the-loop approval gates.

## Project Highlights

- Seven specialised AI agents coordinated using LangGraph.
- Human-in-the-loop food-safety and distribution verification.
- Neural RAG with semantic and lexical search.
- End-to-end donation redistribution with logistics and impact analytics.

## Key Features

- **End-to-End Redistribution Workflow**: Manages donor onboarding, surplus donation lifecycle, NGO verification and capacity/service-area management, human match decisions, pickup planning, delivery confirmation, and distribution verification.
- **Human-in-the-Loop Safety & Verification**: Enforces role-based access control (Argon2id + JWT), organisation isolation, and database integrity triggers so automated agents can never self-approve food safety or verify deliveries.
- **Seven Specialised AI Agents** (coordinated via LangGraph `StateGraph`):
  1. **Surplus Food Analysis** (`surplus_food_analysis`) – Parses donation items, quantities, and missing metadata.
  2. **Food Safety Compliance** (`food_safety_compliance`) – Evaluates sourced safety rules and flags missing evidence; never emits `"safe"`.
  3. **NGO Matching** (`ngo_matching`) – Ranks eligible NGOs by service area, accepted categories, capacity, and availability.
  4. **Logistics Optimization** (`logistics_optimization`) – Generates ordered pickup/drop-off routes using OSRM or deterministic Haversine estimates.
  5. **Transportation Coordination** (`transportation_coordination`) – Coordinates simulated vehicle assignments and tracking events.
  6. **Distribution Verification** (`distribution_verification`) – Reviews delivery metadata and routes cases for mandatory human verification.
  7. **Impact Analytics** (`impact_analytics`) – Summarises food rescue metrics while strictly separating verified, estimated, and `SIMULATION` data.
- **Email Verification**: Confirms user email addresses during sign-up using secure, expiring links with resend support.
- **Notification System**: Sends in-app alerts for key donation and delivery updates, with unread counts, read controls, and user preferences.
- **Secure File Attachments**: Stores food-safety evidence and proof-of-delivery files privately with file validation and role-based access control.
- **Neural RAG & Semantic Search**: Searches food-safety guidance by meaning as well as keywords, with reliable fallback search.
- **Platform Administration**: Lets platform administrators manage users, organisations, roles, account status, and audit history.
- **GPS Tracking**: Supports GPS-based delivery tracking, route progress, and arrival estimates, with clearly labelled simulation mode.
- **Transport Booking Management**: Coordinates pickup booking, confirmation, cancellation, and retry workflows in local simulation mode (no real vehicles are booked).

## Tech Stack

- **Backend**: Python 3.14, FastAPI, SQLAlchemy 2.x (async), Alembic, Pydantic v2, Argon2id, PyJWT.
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query, Recharts, Leaflet (`react-leaflet`).
- **Database**: PostgreSQL 16 with `pgvector` (52 ORM tables and audit/integrity triggers), Redis 7.
- **AI / LLM**: LangGraph (`StateGraph`), Anthropic SDK with deterministic fallback, pgvector RAG pipeline, and MCP (`mcp` SDK) tool registry.
- **Infrastructure**: Docker Compose (PostgreSQL, Redis, Mailpit).

## Application Screenshots

### Overview Dashboard
Platform health, workflow status, seven-agent summary, and recent redistribution activity.

![FoodLoop AI Overview Dashboard showing platform status, agent overview, and workflow metrics](screenshots/overview.png)

### Donations Management
Surplus food donation listing, status lifecycle, safety evidence, and human-reviewed safety assessments.

![FoodLoop AI Donations Management page showing surplus donation records, filters, and lifecycle status](screenshots/donations.png)

### NGO Network
Verified NGO directory, service areas, accepted food categories, storage capacity, and availability windows.

![FoodLoop AI NGO Network page displaying registered NGOs, verification status, and service coverage](screenshots/ngo-network.png)

### AI Agents Control Center
Execution and monitoring interface for all seven specialised AI agents with human-in-the-loop approval gates.

![FoodLoop AI Agents Control Center showing all seven specialised AI agents and execution controls](screenshots/agents.png)

### Logistics & Transportation Coordination
Pickup plans, route optimization, `SIMULATION`-labelled transport tracking, and distribution verification.

![FoodLoop AI Logistics Dashboard displaying pickup plans, simulated transport tracking, and route map](screenshots/logistics.png)

### Impact Analytics
Verified, estimated, and simulated impact metrics separated by source and methodology, with NGO and category breakdowns.

![FoodLoop AI Impact Analytics page showing verified, estimated, and simulated food redistribution metrics](screenshots/impact.png)

### Platform Administration
Platform-wide user, email verification, organisation, and governance overview.

![FoodLoop AI Platform Administration dashboard showing user, organisation, verification, and governance statistics](screenshots/admin.png)

### Notifications
In-app notification panel with workflow category filters (`All`, `Donations`, `Food Safety`, `NGO Matching`, `Logistics`, `Verification`, `AI Agents`, and `Account`).

![FoodLoop AI Notifications panel showing category filters and notification status](screenshots/notifications-attachments.png)

### GPS Tracking & Route Progress
Delivery tracking status, stop-by-stop route progress, and route map in `SIMULATION` mode.

![FoodLoop AI GPS Tracking and Route Progress view with simulation labels, stops, and route map](screenshots/gps-tracking.png)

### Transport Bookings & GPS Device Registry
Local sandbox transport booking controls (`SIMULATION — NO REAL TRANSPORT BOOKED`) and GPS device registration.

![FoodLoop AI Transport Provider and Sandbox Bookings interface alongside GPS Device Registry](screenshots/gps-bookings.png)

## Getting Started

**Prerequisites**: Docker, Python 3.14+, Node.js 20+.

**Infrastructure** (from repository root):
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```
Configure your local `.env` file with secure, environment-specific credentials. Never commit `.env` or any secrets, passwords, API keys, email credentials, or personal information to GitHub.
```powershell
docker compose up -d
```

**Create the isolated `foodloop_test` database** (from repository root; run once for a fresh setup — leaves `foodloop` untouched):
```powershell
docker compose exec -T postgres psql -U foodloop -d foodloop -c "CREATE DATABASE foodloop_test;"
```

**Backend** (from repository root; targets `foodloop_test`):
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:POSTGRES_DB = "foodloop_test"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8001 --reload
```

**Frontend** (from repository root):
```powershell
cd frontend
npm ci
npm run dev
```
Open `http://127.0.0.1:5174` (API docs at `http://127.0.0.1:8001/docs`).

## Testing

**Backend tests** (from `backend/` — targets `foodloop_test`, never `foodloop`):
```powershell
$env:POSTGRES_DB = "foodloop_test"
.\.venv\Scripts\python.exe -m compileall -q app tests
.\.venv\Scripts\python.exe -m pytest -q
```

**Frontend tests** (from `frontend/`):
```powershell
npm run typecheck
npm run test:run
npm run build
```

## Important Notes

- **Secure File Attachments**: Private local filesystem storage with upload, download, validation, SHA-256 checksums, and access control is implemented; cloud object storage and malware scanning are not implemented yet.
- **GPS Tracking**: Authenticated GPS device registration, location ingestion, SSE updates, and route tracking are implemented with simulation as the default; physical GPS hardware has not been connected or tested.
- **Neural RAG**: FastEmbed CPU-based neural embeddings and `pgvector` semantic retrieval are implemented, supporting hybrid semantic and lexical retrieval with lexical fallback when neural embeddings are unavailable.
- **Transport**: Transport booking lifecycle and provider abstraction are implemented with simulation mode enabled by default (`SIMULATION`); real carrier booking and dispatch are disabled.
- **Deployment Guide**: See [docs/deployment.md](docs/deployment.md) for configuration and production-readiness checklists.
