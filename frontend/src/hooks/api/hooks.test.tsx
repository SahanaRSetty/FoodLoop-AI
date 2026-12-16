import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, type Mock } from "vitest";

import { queryKeys } from "@/hooks/api/queryKeys";
import { useHealth } from "@/hooks/api/useHealth";
import { useReadiness } from "@/hooks/api/useReadiness";
import { useSystemInfo } from "@/hooks/api/useSystemInfo";
import { ApiError, NetworkError } from "@/services/api/errors";
import { queryClient as productionClient } from "@/services/queryClient";
import {
    errorEnvelope,
    installBackendMock,
    jsonResponse,
    livenessFixture,
    notReadyFixture,
    readyFixture,
    systemInfoFixture,
} from "@/test/mockFetch";
import { createTestQueryClient } from "@/test/render";

function wrapperFor(client: QueryClient) {
    return function Wrapper({ children }: { children: ReactNode }) {
        return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    };
}

let fetchMock: Mock;

beforeEach(() => {
    fetchMock = installBackendMock();
});

describe("queryKeys", () => {
    it("defines distinct, hierarchical keys", () => {
        expect(queryKeys.health.liveness()).toEqual(["health", "liveness"]);
        expect(queryKeys.health.readiness()).toEqual(["health", "readiness"]);
        expect(queryKeys.system.info()).toEqual(["system", "info"]);
        expect(queryKeys.health.liveness()[0]).toBe(queryKeys.health.all[0]);
        expect(queryKeys.health.liveness()).not.toEqual(queryKeys.health.readiness());
    });
});

describe("useHealth", () => {
    it("is pending, then returns data and caches it under the health key", async () => {
        const client = createTestQueryClient();
        const { result } = renderHook(() => useHealth(), { wrapper: wrapperFor(client) });
        expect(result.current.isPending).toBe(true);
        await waitFor(() => expect(result.current.isSuccess).toBe(true));
        expect(result.current.data).toEqual(livenessFixture);
        expect(client.getQueryData(queryKeys.health.liveness())).toEqual(livenessFixture);
    });

    it("exposes backend errors as ApiError", async () => {
        installBackendMock({
            health: () => jsonResponse(errorEnvelope("internal_error", "An unexpected error occurred", "req-1"), 500),
        });
        const { result } = renderHook(() => useHealth(), { wrapper: wrapperFor(createTestQueryClient()) });
        await waitFor(() => expect(result.current.isError).toBe(true));
        expect(result.current.error).toBeInstanceOf(ApiError);
        expect(result.current.data).toBeUndefined();
    });

    it("exposes network failures as NetworkError", async () => {
        fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
        const { result } = renderHook(() => useHealth(), { wrapper: wrapperFor(createTestQueryClient()) });
        await waitFor(() => expect(result.current.isError).toBe(true));
        expect(result.current.error).toBeInstanceOf(NetworkError);
    });

    it("refetches on demand", async () => {
        const { result } = renderHook(() => useHealth(), { wrapper: wrapperFor(createTestQueryClient()) });
        await waitFor(() => expect(result.current.isSuccess).toBe(true));
        await act(async () => {
            await result.current.refetch();
        });
        expect(fetchMock.mock.calls).toHaveLength(2);
    });

    it("cancels the in-flight request when the component unmounts", async () => {
        const seen: { signal?: AbortSignal } = {};
        fetchMock.mockImplementation((_url: string, init: RequestInit) => {
            seen.signal = init.signal ?? undefined;
            return new Promise<Response>((_resolve, reject) => {
                init.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
            });
        });
        const { unmount } = renderHook(() => useHealth(), { wrapper: wrapperFor(createTestQueryClient()) });
        await waitFor(() => expect(seen.signal).toBeDefined());
        expect(seen.signal?.aborted).toBe(false);
        unmount();
        await waitFor(() => expect(seen.signal?.aborted).toBe(true));
    });
});

describe("useReadiness", () => {
    it("returns a ready response", async () => {
        const { result } = renderHook(() => useReadiness(), { wrapper: wrapperFor(createTestQueryClient()) });
        await waitFor(() => expect(result.current.isSuccess).toBe(true));
        expect(result.current.data).toEqual(readyFixture);
    });

    it("treats a not-ready 503 as data, not as an error", async () => {
        installBackendMock({ ready: () => jsonResponse(notReadyFixture, 503) });
        const { result } = renderHook(() => useReadiness(), { wrapper: wrapperFor(createTestQueryClient()) });
        await waitFor(() => expect(result.current.isSuccess).toBe(true));
        expect(result.current.isError).toBe(false);
        expect(result.current.data?.status).toBe("not_ready");
    });

    it("reports a failed request as an error", async () => {
        fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
        const { result } = renderHook(() => useReadiness(), { wrapper: wrapperFor(createTestQueryClient()) });
        await waitFor(() => expect(result.current.isError).toBe(true));
    });
});

describe("useSystemInfo", () => {
    it("returns system info", async () => {
        const client = createTestQueryClient();
        const { result } = renderHook(() => useSystemInfo(), { wrapper: wrapperFor(client) });
        await waitFor(() => expect(result.current.isSuccess).toBe(true));
        expect(result.current.data).toEqual(systemInfoFixture);
        expect(client.getQueryData(queryKeys.system.info())).toEqual(systemInfoFixture);
    });

    it("stays fresh, so a second consumer reuses the cache without refetching", async () => {
        const client = createTestQueryClient();
        const first = renderHook(() => useSystemInfo(), { wrapper: wrapperFor(client) });
        await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
        const second = renderHook(() => useSystemInfo(), { wrapper: wrapperFor(client) });
        expect(second.result.current.isSuccess).toBe(true);
        expect(second.result.current.fetchStatus).toBe("idle");
        expect(fetchMock.mock.calls).toHaveLength(1);
    });
});

describe("retry policy through the hooks", () => {
    /** Production retry rules copied into a separate client, with a 1 ms delay so the test is fast. */
    function policyClient() {
        const defaults = productionClient.getDefaultOptions().queries ?? {};
        return new QueryClient({ defaultOptions: { queries: { ...defaults, retryDelay: 1, gcTime: Infinity } } });
    }

    it("retries a network failure and succeeds", async () => {
        let calls = 0;
        fetchMock.mockImplementation(async () => {
            calls += 1;
            if (calls < 3) throw new TypeError("Failed to fetch");
            return jsonResponse(livenessFixture);
        });
        const { result } = renderHook(() => useHealth(), { wrapper: wrapperFor(policyClient()) });
        await waitFor(() => expect(result.current.isSuccess).toBe(true));
        expect(calls).toBe(3);
    });

    it("gives up after two retries", async () => {
        fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
        const { result } = renderHook(() => useHealth(), { wrapper: wrapperFor(policyClient()) });
        await waitFor(() => expect(result.current.isError).toBe(true));
        expect(fetchMock.mock.calls).toHaveLength(3);
    });

    it("does not retry a 404", async () => {
        fetchMock.mockImplementation(async () => jsonResponse(errorEnvelope("not_found", "Not found", "r"), 404));
        const { result } = renderHook(() => useHealth(), { wrapper: wrapperFor(policyClient()) });
        await waitFor(() => expect(result.current.isError).toBe(true));
        expect(fetchMock.mock.calls).toHaveLength(1);
    });
});