import { QueryClient } from "@tanstack/react-query";

import { isApiClientError } from "@/services/api/errors";

const MAX_QUERY_RETRIES = 2;
const BASE_RETRY_DELAY_MS = 1_000;
const MAX_RETRY_DELAY_MS = 10_000;

/**
 * Retry a failed query only when our API client marked the error as retryable
 * (network failure, timeout, or HTTP 502/503/504). Everything else fails immediately:
 * 4xx responses, unparseable bodies, and errors outside the API client hierarchy such
 * as an AbortError from a cancelled request.
 *
 * `failureCount` is the number of failures so far (1 after the first failure), so
 * `< MAX_QUERY_RETRIES + 1` allows the initial attempt plus MAX_QUERY_RETRIES retries.
 */
function shouldRetryQuery(failureCount: number, error: unknown): boolean {
    if (failureCount >= MAX_QUERY_RETRIES) return false;
    return isApiClientError(error) && error.retryable;
}

/** Exponential backoff: 1 s, 2 s, 4 s, ... capped at 10 s. `attemptIndex` starts at 0. */
function retryDelayMs(attemptIndex: number): number {
    return Math.min(BASE_RETRY_DELAY_MS * 2 ** attemptIndex, MAX_RETRY_DELAY_MS);
}

export const queryClient = new QueryClient({
    defaultOptions: {
        queries: {
            staleTime: 30 * 1_000, // 30 seconds
            gcTime: 5 * 60 * 1_000, // 5 minutes
            refetchOnWindowFocus: false,
            retry: shouldRetryQuery,
            retryDelay: retryDelayMs,
        },
        mutations: {
            // Mutations may not be safe to repeat (for example, creating a donation twice).
            retry: false,
        },
    },
});