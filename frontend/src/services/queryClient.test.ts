import { describe, expect, it } from "vitest";

import { ApiError, NetworkError, ParseError, TimeoutError } from "@/services/api/errors";
import { queryClient } from "@/services/queryClient";

type RetryFn = (failureCount: number, error: Error) => boolean;
type DelayFn = (attempt: number, error: Error) => number;

// Read-only: the production client is inspected, never modified or mounted.
const defaults = queryClient.getDefaultOptions();
const retry = defaults.queries?.retry as RetryFn;
const retryDelay = defaults.queries?.retryDelay as DelayFn;

function apiError(status: number): ApiError {
    return ApiError.fromResponse(new Response(null, { status }), undefined);
}

describe("queryClient defaults", () => {
    it("uses a 30 second stale time and a 5 minute cache time", () => {
        expect(defaults.queries?.staleTime).toBe(30_000);
        expect(defaults.queries?.gcTime).toBe(300_000);
    });

    it("does not refetch on window focus", () => {
        expect(defaults.queries?.refetchOnWindowFocus).toBe(false);
    });

    it("never retries mutations", () => {
        expect(defaults.mutations?.retry).toBe(false);
    });
});

describe("query retry policy", () => {
    it("retries retryable errors up to two times", () => {
        const error = new NetworkError();
        expect(retry(0, error)).toBe(true);
        expect(retry(1, error)).toBe(true);
        expect(retry(2, error)).toBe(false);
        expect(retry(3, error)).toBe(false);
    });

    const retried: Array<[string, Error]> = [
        ["network error", new NetworkError()],
        ["timeout", new TimeoutError(1000)],
        ["HTTP 503", apiError(503)],
    ];
    it.each(retried)("retries a %s", (_label, error) => {
        expect(retry(1, error)).toBe(true);
    });

    const notRetried: Array<[string, Error]> = [
        ["HTTP 404", apiError(404)],
        ["HTTP 500", apiError(500)],
        ["parse error", new ParseError(null)],
        ["an abort", new DOMException("Aborted", "AbortError")],
        ["a plain error", new Error("x")],
    ];
    it.each(notRetried)("does not retry %s", (_label, error) => {
        expect(retry(1, error)).toBe(false);
    });
});

describe("retry delay", () => {
    it("backs off exponentially and caps at 10 seconds", () => {
        const error = new NetworkError();
        expect(retryDelay(0, error)).toBe(1000);
        expect(retryDelay(1, error)).toBe(2000);
        expect(retryDelay(2, error)).toBe(4000);
        expect(retryDelay(4, error)).toBe(10_000);
        expect(retryDelay(10, error)).toBe(10_000);
    });
});