# FoodLoop AI

**Intelligent Food Redistribution Through Autonomous AI Agents.**

FoodLoop AI connects restaurants, hotels, supermarkets, bakeries, and event organisers with verified NGOs, volunteers, and transport partners.

## Technology Stack
- **Backend**: Python 3.14, FastAPI, SQLAlchemy 2.x (async), Alembic, PostgreSQL 16 + `pgvector`, Redis, Argon2id + PyJWT.
- **AI / Orchestration**: Seven specialised agents, LangGraph `StateGraph` orchestration, Anthropic LLM gateway with deterministic fallback, pgvector RAG pipeline, and MCP (`mcp` SDK) tool registry.
- **Frontend**: React 19, TypeScript, Vite (route-level lazy loading + vendor chunk splitting), Tailwind CSS 4, React Router, TanStack Query, Recharts, Leaflet / `react-leaflet`.

## Seven-Agent Architecture
1. **Surplus Food Analysis** (`surplus_food_analysis`)
2. **Food Safety Compliance** (`food_safety_compliance`) — *never emits `"safe"`; human review mandatory*
3. **NGO Matching** (`ngo_matching`)
4. **Logistics Optimization** (`logistics_optimization`)
5. **Transportation Coordination** (`transportation_coordination`)
6. **Distribution Verification** (`distribution_verification`) — *human verifier mandatory*
7. **Impact Analytics** (`impact_analytics`) — *separates verified, estimated, and `SIMULATION` metrics*

## Local Setup & Commands
1. **Infrastructure**: `docker compose up -d` (PostgreSQL on `5432`/`5433`, Redis on `6379`, Mailpit on `1025`/`8025`).
2. **Environment**: Copy `.env.example` to `.env` and set a strong `SECRET_KEY`.
3. **Backend** (`D:\foodloop-ai\backend`):
   - `.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8001 --reload`
   - Tests (against `foodloop_test`): `$env:POSTGRES_DB='foodloop_test'; .\.venv\Scripts\python.exe -m pytest -q`
4. **Frontend** (`D:\foodloop-ai\frontend`):
   - `npm run dev` (port `5174`)
   - Checks: `npm run typecheck`, `npm run test:run`, `npm run build`

## Simulation & Safety Boundaries
- `TRANSPORT_MODE=simulation` is active by default: no real vehicles are booked, tracking is event-based (no live GPS), and simulated deliveries never count toward verified impact metrics.
- Proof-of-delivery and safety evidence attachments are metadata-only references (binary file storage is deferred).
- Production builds exclude development routes (`/dev/components`, `/dev/api-status`) and enforce strict `Settings` validation (`SECRET_KEY`, `ALLOW_DEMO_DATA=false`, explicit `CORS_ORIGINS`).
- See [docs/deployment.md](docs/deployment.md) for the complete production deployment preparation guide.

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
