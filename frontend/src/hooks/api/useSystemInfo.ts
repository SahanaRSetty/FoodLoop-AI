import { useQuery, type UseQueryOptions } from "@tanstack/react-query";

import { queryKeys } from "@/hooks/api/queryKeys";
import type { ApiClientError } from "@/services/api/errors";
import { getSystemInfo } from "@/services/health";
import type { SystemInfo } from "@/types/health";

type UseSystemInfoOptions = Omit<
    UseQueryOptions<SystemInfo, ApiClientError, SystemInfo>,
    "queryKey" | "queryFn"
>;

/** System info changes only when the backend restarts, so it stays fresh for 5 minutes. */
const SYSTEM_INFO_STALE_TIME_MS = 5 * 60 * 1_000;

/** Non-secret runtime mode flags (GET /api/v1/system/info), for example transport_mode. */
export function useSystemInfo(options?: UseSystemInfoOptions) {
    return useQuery<SystemInfo, ApiClientError>({
        staleTime: SYSTEM_INFO_STALE_TIME_MS,
        ...options,
        queryKey: queryKeys.system.info(),
        queryFn: ({ signal }) => getSystemInfo({ signal }),
    });
}