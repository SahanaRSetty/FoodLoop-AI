import { useQuery, type UseQueryOptions } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/api/queryKeys";
import type { ApiClientError } from "@/services/api/errors";
import { getReadiness } from "@/services/health";
import type { ReadinessResponse } from "@/types/health";

type UseReadinessOptions = Omit<
    UseQueryOptions<ReadinessResponse, ApiClientError, ReadinessResponse>,
    "queryKey" | "queryFn"
>;

/**
 * Dependency readiness (GET /api/v1/health/ready).
 *
 * A "not_ready" result arrives as DATA (data.status === "not_ready" with per-component detail),
 * not as an error. `isError` means the request itself failed (network, timeout, other HTTP errors).
 */
export function useReadiness(options?: UseReadinessOptions) {
    return useQuery<ReadinessResponse, ApiClientError>({
        ...options,
        queryKey: queryKeys.health.readiness(),
        queryFn: ({ signal }) => getReadiness({ signal }),
    });
}