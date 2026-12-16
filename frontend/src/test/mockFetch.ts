import { vi, type Mock } from "vitest";

import type { LivenessResponse, ReadinessResponse, SystemInfo } from "@/types/health";

export function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
    return new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json", ...headers },
    });
}

export function textResponse(body: string, status = 200, headers: Record<string, string> = {}): Response {
    return new Response(body, { status, headers: { "Content-Type": "text/plain", ...headers } });
}

export function errorEnvelope(code: string, message: string, requestId: string) {
    return { error: { code, message, request_id: requestId } };
}

/** Resolves to the rejection reason; fails the test if the promise resolves. */
export async function rejectionOf(promise: Promise<unknown>): Promise<unknown> {
    try {
        await promise;
    } catch (error) {
        return error;
    }
    throw new Error("Expected the promise to reject, but it resolved.");
}

export function installFetchMock(): Mock {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
}

export function requestedUrls(fetchMock: Mock): string[] {
    return fetchMock.mock.calls.map((call) => String(call[0]));
}

export const livenessFixture: LivenessResponse = { status: "ok", app: "FoodLoop AI", version: "0.1.0" };

export const readyFixture: ReadinessResponse = {
    status: "ready",
    components: [
        {
            name: "postgres",
            status: "ok",
            latency_ms: 12.4,
            detail: { server_version: "16.test", pgvector: "1.0.0" },
            error: null,
        },
        { name: "redis", status: "ok", latency_ms: 3.2, detail: { redis_version: "7.test" }, error: null },
    ],
};

export const notReadyFixture: ReadinessResponse = {
    status: "not_ready",
    components: [
        readyFixture.components[0]!,
        { name: "redis", status: "error", latency_ms: null, detail: {}, error: "ConnectionError" },
    ],
};

export const systemInfoFixture: SystemInfo = {
    app_name: "FoodLoop AI",
    version: "0.1.0",
    environment: "development",
    transport_mode: "simulation",
    allow_demo_data: true,
    llm_mode: "deterministic_only",
    routing_provider: "osrm",
};

type Handler = () => Response | Promise<Response>;

export interface BackendScenario {
    health?: Handler;
    ready?: Handler;
    info?: Handler;
}

/** Fake backend: answers the three real endpoints by URL. Anything else is a 404. */
export function installBackendMock(scenario: BackendScenario = {}): Mock {
    const fetchMock = installFetchMock();
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/v1/health/ready")) return (scenario.ready ?? (() => jsonResponse(readyFixture)))();
        if (url.endsWith("/api/v1/health")) return (scenario.health ?? (() => jsonResponse(livenessFixture)))();
        if (url.endsWith("/api/v1/system/info")) return (scenario.info ?? (() => jsonResponse(systemInfoFixture)))();
        return jsonResponse(errorEnvelope("http_404", "Not Found", "test-404"), 404);
    });
    return fetchMock;
}