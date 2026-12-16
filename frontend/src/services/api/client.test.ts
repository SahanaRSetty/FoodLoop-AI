import { beforeEach, describe, expect, it, type Mock } from "vitest";

import { env } from "@/config/env";
import { apiClient, buildUrl } from "@/services/api/client";
import { ApiError, NetworkError, ParseError } from "@/services/api/errors";
import { errorEnvelope, installFetchMock, jsonResponse, rejectionOf, textResponse } from "@/test/mockFetch";

let fetchMock: Mock;

beforeEach(() => {
    fetchMock = installFetchMock();
});

function hangUntilAborted() {
    fetchMock.mockImplementation(
        (_url: string, init: RequestInit) =>
            new Promise<Response>((_resolve, reject) => {
                init.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
            }),
    );
}

describe("buildUrl", () => {
    it("joins the configured base URL and the path", () => {
        expect(buildUrl("/api/v1/health")).toBe(`${env.apiBaseUrl}/api/v1/health`);
    });

    it("adds query parameters and skips null and undefined", () => {
        const url = new URL(buildUrl("/search", { q: "food", page: 2, empty: null, missing: undefined, flag: false }));
        expect(url.pathname).toBe("/search");
        expect(url.searchParams.get("q")).toBe("food");
        expect(url.searchParams.get("page")).toBe("2");
        expect(url.searchParams.get("flag")).toBe("false");
        expect(url.searchParams.has("empty")).toBe(false);
        expect(url.searchParams.has("missing")).toBe(false);
    });

    it("rejects paths that do not start with a slash", () => {
        expect(() => buildUrl("api/v1/health")).toThrow(/must start with/);
    });
});

describe("successful requests", () => {
    it("returns parsed JSON and sends only an Accept header on GET", async () => {
        fetchMock.mockImplementation(async () => jsonResponse({ hello: "world" }));
        await expect(apiClient.get<{ hello: string }>("/thing")).resolves.toEqual({ hello: "world" });

        const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
        expect(url).toBe(`${env.apiBaseUrl}/thing`);
        expect(init.method).toBe("GET");
        expect(init.headers).toEqual({ Accept: "application/json" });
        expect(init.body).toBeUndefined();
    });

    it("sends JSON on POST with a Content-Type header", async () => {
        fetchMock.mockImplementation(async () => jsonResponse({ ok: true }, 201));
        await apiClient.post("/things", { name: "bread" });

        const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
        expect(init.method).toBe("POST");
        expect(init.headers).toEqual({ Accept: "application/json", "Content-Type": "application/json" });
        expect(init.body).toBe(JSON.stringify({ name: "bread" }));
    });

    it("returns undefined for an empty 2xx body", async () => {
        fetchMock.mockImplementation(async () => textResponse("", 200));
        await expect(apiClient.get("/empty")).resolves.toBeUndefined();
    });
});

describe("HTTP errors", () => {
    it("converts the backend envelope into an ApiError with the request id", async () => {
        fetchMock.mockImplementation(async () =>
            jsonResponse(errorEnvelope("not_found", "Donation not found", "req-42"), 404),
        );
        const error = await rejectionOf(apiClient.get("/x"));
        expect(error).toBeInstanceOf(ApiError);
        expect(error).toMatchObject({ status: 404, code: "not_found", message: "Donation not found", requestId: "req-42" });
    });

    it("falls back to a generic error and the header request id for non-envelope bodies", async () => {
        fetchMock.mockImplementation(async () => textResponse("<html>Bad gateway</html>", 502, { "X-Request-ID": "hdr-5" }));
        const error = await rejectionOf(apiClient.get("/x"));
        expect(error).toBeInstanceOf(ApiError);
        expect(error).toMatchObject({ status: 502, code: "http_502", requestId: "hdr-5", retryable: true });
    });
});

describe("transport failures", () => {
    it("converts a rejected fetch into a NetworkError and keeps the cause", async () => {
        const cause = new TypeError("Failed to fetch");
        fetchMock.mockRejectedValue(cause);
        const error = await rejectionOf(apiClient.get("/x"));
        expect(error).toBeInstanceOf(NetworkError);
        expect((error as NetworkError).cause).toBe(cause);
    });

    it("converts a timeout into a TimeoutError", async () => {
        hangUntilAborted();
        const error = await rejectionOf(apiClient.get("/slow", { timeoutMs: 20 }));
        expect(error).toMatchObject({ name: "TimeoutError", timeoutMs: 20, retryable: true });
    });

    it("converts an invalid JSON success body into a ParseError with the request id", async () => {
        fetchMock.mockImplementation(async () => textResponse("not json {", 200, { "X-Request-ID": "req-parse" }));
        const error = await rejectionOf(apiClient.get("/x"));
        expect(error).toBeInstanceOf(ParseError);
        expect((error as ParseError).requestId).toBe("req-parse");
    });
});

describe("caller cancellation", () => {
    it("rethrows an abort that happens mid-flight without wrapping it", async () => {
        hangUntilAborted();
        const controller = new AbortController();
        const pending = rejectionOf(apiClient.get("/x", { signal: controller.signal }));
        controller.abort();
        const error = await pending;
        expect(error).not.toBeInstanceOf(NetworkError);
        expect((error as Error).name).toBe("AbortError");
    });

    it("rejects immediately without calling fetch when already aborted", async () => {
        const controller = new AbortController();
        controller.abort();
        const error = await rejectionOf(apiClient.get("/x", { signal: controller.signal }));
        expect((error as Error).name).toBe("AbortError");
        expect(fetchMock).not.toHaveBeenCalled();
    });
});

describe("acceptStatuses", () => {
    const readiness = { status: "not_ready", components: [] };

    it("returns a JSON object body for an accepted non-2xx status", async () => {
        fetchMock.mockImplementation(async () => jsonResponse(readiness, 503));
        await expect(apiClient.get("/ready", { acceptStatuses: [503] })).resolves.toEqual(readiness);
    });

    const unacceptable: Array<[string, string]> = [
        ["an empty body", ""],
        ["JSON null", "null"],
        ["a JSON string", '"unavailable"'],
        ["a JSON number", "42"],
        ["a JSON boolean", "true"],
        ["a JSON array", "[1]"],
        ["invalid JSON", "<html>Service Unavailable</html>"],
    ];

    it.each(unacceptable)("still throws ApiError for an accepted status with %s", async (_label, body) => {
        fetchMock.mockImplementation(async () => textResponse(body, 503));
        const error = await rejectionOf(apiClient.get("/ready", { acceptStatuses: [503] }));
        expect(error).toBeInstanceOf(ApiError);
        expect((error as ApiError).status).toBe(503);
    });

    it("does not accept other statuses", async () => {
        fetchMock.mockImplementation(async () => jsonResponse(readiness, 500));
        await expect(apiClient.get("/ready", { acceptStatuses: [503] })).rejects.toBeInstanceOf(ApiError);
    });

    it("does not accept 503 unless asked", async () => {
        fetchMock.mockImplementation(async () => jsonResponse(readiness, 503));
        await expect(apiClient.get("/ready")).rejects.toBeInstanceOf(ApiError);
    });
});