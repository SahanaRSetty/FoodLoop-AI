# FoodLoop AI

FoodLoop AI is a surplus food redistribution platform connecting food donors (restaurants, hotels, supermarkets, bakeries, and event organisers) with verified NGOs, volunteers, and transport partners. It coordinates donation intake, food-safety review, NGO matching, logistics, delivery verification, and impact analytics with mandatory human-in-the-loop approval gates.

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
- **Database**: PostgreSQL 16 with `pgvector` (41+ relational tables and audit/integrity triggers), Redis 7.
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

**Prerequisites**: Docker, Python 3.14+, and Node.js 20+.

1. **Start infrastructure and configure environment** (from repository root):
   ```powershell
   docker compose up -d
   Copy-Item .env.example .env
   ```
   Update `.env` with a strong `SECRET_KEY` and `POSTGRES_PASSWORD`.

2. **Run the backend** (from `backend/`):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8001 --reload
   ```
   Local development connects to the `foodloop` database configured in `.env`.

3. **Run the frontend** (from `frontend/`):
   ```powershell
   npm ci
   npm run dev
   ```
   Open `http://127.0.0.1:5174` in your browser (API docs at `http://127.0.0.1:8001/docs`).

## Testing

- **Backend** (from `backend/` — always target the isolated `foodloop_test` database, never `foodloop`):
  ```powershell
  $env:POSTGRES_DB='foodloop_test'
  .\.venv\Scripts\python.exe -m compileall -q app tests
  .\.venv\Scripts\python.exe -m pytest -q
  ```
- **Frontend** (from `frontend/`):
  ```powershell
  npm run typecheck
  npm run test:run
  npm run build
  ```

## Important Notes

- **Simulated Transport**: `TRANSPORT_MODE=simulation` is enabled by default. Transport assignments and tracking events are simulated (`SIMULATION`) and never count toward verified impact metrics.
- **No Live GPS or Carrier Booking**: Live GPS telemetry, third-party carrier dispatch, and binary file storage for proof-of-delivery/safety evidence (currently metadata-only references) are not implemented.
- **Lexical RAG & Deterministic Fallback**: When external embedding or LLM providers are unavailable or disabled, the RAG pipeline falls back to lexical/deterministic retrieval and agents run in deterministic mode.
- **Deployment Guide**: See [docs/deployment.md](docs/deployment.md) for configuration and production-readiness checklists.
