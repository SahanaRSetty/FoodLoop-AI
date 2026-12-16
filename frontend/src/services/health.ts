import { apiClient } from "@/services/api/client";
import type { LivenessResponse, ReadinessResponse, SystemInfo } from "@/types/health";

const API_PREFIX = "/api/v1";

/** Optional cancellation, passed through by TanStack Query. */
interface RequestParams {
    signal?: AbortSignal;
}

/** GET /api/v1/health: the backend process is up. Touches no dependencies. */
export function getHealth({ signal }: RequestParams = {}): Promise<LivenessResponse> {
    return apiClient.get<LivenessResponse>(`${API_PREFIX}/health`, { signal });
}

/**
 * GET /api/v1/health/ready: Postgres (with pgvector) and Redis are reachable.
 *
 * The backend answers HTTP 503 with a valid ReadinessResponse body when a dependency is
 * down, naming the failing component. That body is returned as data (status "not_ready").
 * Only 503 is accepted; network errors, timeouts, parse errors and other HTTP errors still throw.
 */
export function getReadiness({ signal }: RequestParams = {}): Promise<ReadinessResponse> {
    return apiClient.get<ReadinessResponse>(`${API_PREFIX}/health/ready`, {
        signal,
        acceptStatuses: [503],
    });
}

/** GET /api/v1/system/info: non-secret runtime mode flags (transport, LLM, routing). */
export function getSystemInfo({ signal }: RequestParams = {}): Promise<SystemInfo> {
    return apiClient.get<SystemInfo>(`${API_PREFIX}/system/info`, { signal });
}