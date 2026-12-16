/**
 * Types for the health and system endpoints.
 *
 * Mirrors backend/app/schemas/health.py:
 *   GET /api/v1/health        -> LivenessResponse
 *   GET /api/v1/health/ready  -> ReadinessResponse (HTTP 200 when ready, HTTP 503 when not;
 *                                the 503 body has this same shape and carries per-component detail)
 *   GET /api/v1/system/info   -> SystemInfo
 *
 * FastAPI serializes Python `None` as JSON `null`, so optional backend fields are
 * typed `T | null` here, not `T | undefined`.
 */

export type ComponentStatus = "ok" | "error";

export interface ComponentHealth {
    name: string;
    status: ComponentStatus;
    latency_ms: number | null;
    /** Always present; an empty object when there is no detail. */
    detail: Record<string, string>;
    /** An error class name or code such as "pgvector_extension_missing", never connection details. */
    error: string | null;
}

export interface LivenessResponse {
    status: "ok";
    app: string;
    version: string;
}

export type ReadinessStatus = "ready" | "not_ready";

export interface ReadinessResponse {
    status: ReadinessStatus;
    components: ComponentHealth[];
}

export type AppEnvironment = "development" | "test" | "production";
export type TransportMode = "simulation" | "live";
export type LlmMode = "llm" | "deterministic_only";
export type RoutingProviderName = "osrm" | "haversine";

/** Non-secret runtime flags. Used for mode banners such as SIMULATION. */
export interface SystemInfo {
    app_name: string;
    version: string;
    environment: AppEnvironment;
    transport_mode: TransportMode;
    allow_demo_data: boolean;
    llm_mode: LlmMode;
    routing_provider: RoutingProviderName;
}