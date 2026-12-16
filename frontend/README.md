# FoodLoop AI: Frontend

React single-page application for FoodLoop AI, an intelligent surplus food redistribution platform.
This package is the **foundation only**: design system, API layer, application shell, and a status
Overview. Most product features are planned, not built (see Implemented vs planned).

## Tech stack

React 19 · TypeScript (strict) · Vite · Tailwind CSS 4 · React Router 8 · TanStack Query 5 ·
Radix UI (single `radix-ui` package) · Lucide icons · Recharts and React Leaflet (installed, not used yet) ·
Vitest, React Testing Library, user-event, jest-dom, jsdom.

Exact versions are in `package.json` and `package-lock.json`.

## Requirements

Node 20.19+ or 22.12+. The backend runs separately (FastAPI).

## Ports and environment

| Service | Port | Where it is set |
|---|---|---|
| This frontend (Vite dev server) | **5174** (strict: it fails rather than choosing another port) | `vite.config.ts` |
| FoodLoop backend | **8001** | the backend start command, and `VITE_API_BASE_URL` here |

The backend allows browser requests only from origins listed in its `CORS_ORIGINS`, so that must include `http://localhost:5174`.

Configuration is read in exactly one place, `src/config/env.ts`, which validates values at start-up. Only `VITE_*`
variables reach the browser, so never put secrets in them.

| Variable | Built-in fallback (`env.ts`) | Meaning |
|---|---|---|
| `VITE_API_BASE_URL` | `http://localhost:8000` | Backend base URL. All API URLs are built from it in one place. |
| `VITE_API_TIMEOUT_MS` | `10000` | Request timeout in milliseconds. |

For this project the local, git-ignored `frontend/.env` sets `VITE_API_BASE_URL=http://localhost:8001`, because
port 8000 is used by another local project. `frontend/.env.example` documents the variables and shows the generic
default of 8000, so copy it to `.env` and change the URL to match your backend. Restart the dev server after editing `.env`.

## Commands

Run from the `frontend` folder.

```powershell
npm run dev            # dev server on http://localhost:5174
npm run build          # type-check (tsc -b), then production build
npm run preview        # serve the production build
npm run typecheck      # tsc -b
npm run test           # Vitest in watch mode
npm run test:run       # a single test run
npm run test:coverage  # a single run with coverage (text, plus HTML in coverage/)
```

Test files live in `src/`, so `tsc -b` (and therefore `npm run build`) type-checks them too.

## Structure

```
src/
  config/        env.ts (validated env), navigation.ts (single source for sidebar, routes, breadcrumbs)
  services/      api/client.ts, api/errors.ts, health.ts, queryClient.ts
  hooks/         api/ (useHealth, useReadiness, useSystemInfo, queryKeys), useSidebarState.ts
  types/         api.ts, health.ts (mirror the backend schemas)
  components/    ui/ (shadcn-style primitives), layout/ (shell), shared/ (EmptyState)
  layouts/       AppLayout.tsx
  pages/         overview/ (dashboard), shared/ (placeholders, 404, developer previews)
  routes/        appRoutes.tsx (route tree), index.tsx (browser router)
  test/          setup.ts, mockFetch.ts, render.tsx (test support)
vitest.config.ts   test configuration (separate from vite.config.ts)
```

## API integration

`apiClient` (`src/services/api/client.ts`) is the only code that calls `fetch`. It adds the base URL and timeout, parses
JSON safely, and throws typed errors: `ApiError` (carries status, code and request id from the backend's
`{"error": {...}}` envelope), `NetworkError`, `TimeoutError` and `ParseError`. Each error says whether it is retryable.
The shared `QueryClient` retries only retryable errors, at most twice, with capped exponential backoff, and never retries mutations.

The backend currently exposes these data endpoints, and these are the only ones the frontend uses:

| Endpoint | Hook |
|---|---|
| `GET /api/v1/health` | `useHealth` |
| `GET /api/v1/health/ready` | `useReadiness` (an HTTP 503 with a JSON object body is returned as data: `status: "not_ready"`) |
| `GET /api/v1/system/info` | `useSystemInfo` |

## Routing

`src/config/navigation.ts` defines every nav item once. Routes for all items except Overview are generated from it,
so the sidebar, breadcrumbs and routes cannot disagree. Routes: `/` (Overview), 14 placeholder pages (including `/agents`
and seven `/agents/<slug>` pages), the temporary `/dev/components` and `/dev/api-status`, and a 404 for everything else.

## Testing

Tests sit beside the code (`*.test.ts` and `*.test.tsx`). They never need a running backend: `fetch` is mocked and
`src/test/setup.ts` makes any unmocked network call fail. Tests use isolated `QueryClient` instances. The production
client is only read, never mounted.

- `config/`, `services/`: environment validation, API client, errors, health service, query client policy.
- `hooks/`: query hooks (including cancellation and retry behaviour) and sidebar persistence.
- `components/`: UI primitives, dialog and sheet, empty state, shell components.
- `routes/`: route registration, navigation, collapse and persistence, mobile slide-over, 404, accessibility.
- `pages/overview/`: each dashboard section, including failure and not-ready states.

jsdom has no layout engine, so **responsive layout and horizontal overflow are checked manually in a browser**, not by tests.

## Safety and honesty rules in the UI

- No language model certifies food as safe. Safety is rule-based with human review.
- Transport is labelled SIMULATION whenever the backend reports `transport_mode: "simulation"`.
- Verified impact and estimated impact are shown separately and never summed.
- Sections with no backend yet show "not available" states and no numbers.

## Implemented vs planned

| Implemented | Planned |
|---|---|
| Design system and UI primitives | Authentication and roles |
| API client, error handling, query hooks | Donations, NGOs, matching, logistics, transport |
| Application shell, routing, 404 | The seven agents and the Agent Control Center |
| Overview with live backend status | Verified metrics, impact estimates, charts, maps |
| Automated tests for the above | Search, notifications, activity feed |

## Known limitations

- The production bundle is over 500 kB (not code-split yet).
- `/dev/components` and `/dev/api-status` are temporary developer pages.
- A production host needs an SPA fallback for deep links (planned for the Docker and deployment phase).
- The AI Agents parent link is not highlighted on child routes (only the child is).
- `frontend/.env.example` shows the generic default port 8000, not this project's 8001.