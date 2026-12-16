import { useQuery, type UseQueryOptions } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/api/queryKeys";
import type { ApiClientError } from "@/services/api/errors";
import { getHealth } from "@/services/health";
import type { LivenessResponse } from "@/types/health";

type UseHealthOptions = Omit<
    UseQueryOptions<LivenessResponse, ApiClientError, LivenessResponse>,
    "queryKey" | "queryFn"
>;

/** Backend liveness (GET /api/v1/health). Touches no dependencies. */
export function useHealth(options?: UseHealthOptions) {
    return useQuery<LivenessResponse, ApiClientError>({
        ...options,
        queryKey: queryKeys.health.liveness(),
        queryFn: ({ signal }) => getHealth({ signal }),
    });
}