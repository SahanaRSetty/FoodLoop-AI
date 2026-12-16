import { beforeEach, describe, expect, it, type Mock } from "vitest";

import { env } from "@/config/env";
import { ApiError, NetworkError } from "@/services/api/errors";
import { getHealth, getReadiness, getSystemInfo } from "@/services/health";
import {
    errorEnvelope,
    installFetchMock,
    jsonResponse,
    livenessFixture,
    notReadyFixture,
    readyFixture,
    rejectionOf,
    systemInfoFixture,
    textResponse,
} from "@/test/mockFetch";

let fetchMock: Mock;

beforeEach(() => {
    fetchMock = installFetchMock();
});

describe("getHealth", () => {
    it("requests /api/v1/health and returns the response", async () => {
        fetchMock.mockImplementation(async () => jsonResponse(livenessFixture));
        await expect(getHealth()).resolves.toEqual(livenessFixture);
        expect(fetchMock.mock.calls[0]![0]).toBe(`${env.apiBaseUrl}/api/v1/health`);
    });

    it("surfaces backend errors with the request id", async () => {
        fetchMock.mockImplementation(async () =>
            jsonResponse(errorEnvelope("internal_error", "An unexpected error occurred", "req-h"), 500),
        );
        const error = await rejectionOf(getHealth());
        expect(error).toBeInstanceOf(ApiError);
        expect((error as ApiError).requestId).toBe("req-h");
    });

    it("passes the abort signal through", async () => {
        const controller = new AbortController();
        controller.abort();
        const error = await rejectionOf(getHealth({ signal: controller.signal }));
        expect((error as Error).name).toBe("AbortError");
        expect(fetchMock).not.toHaveBeenCalled();
    });
});

describe("getSystemInfo", () => {
    it("requests /api/v1/system/info and returns the response", async () => {
        fetchMock.mockImplementation(async () => jsonResponse(systemInfoFixture));
        await expect(getSystemInfo()).resolves.toEqual(systemInfoFixture);
        expect(fetchMock.mock.calls[0]![0]).toBe(`${env.apiBaseUrl}/api/v1/system/info`);
    });
});

describe("getReadiness", () => {
    it("requests /api/v1/health/ready and returns a ready response", async () => {
        fetchMock.mockImplementation(async () => jsonResponse(readyFixture));
        await expect(getReadiness()).resolves.toEqual(readyFixture);
        expect(fetchMock.mock.calls[0]![0]).toBe(`${env.apiBaseUrl}/api/v1/health/ready`);
    });

    it("returns a 503 with a valid body as data", async () => {
        fetchMock.mockImplementation(async () => jsonResponse(notReadyFixture, 503));
        const result = await getReadiness();
        expect(result.status).toBe("not_ready");
        expect(result.components.find((c) => c.name === "redis")?.error).toBe("ConnectionError");
    });

    it("throws for a 503 with an empty body", async () => {
        fetchMock.mockImplementation(async () => textResponse("", 503));
        await expect(getReadiness()).rejects.toBeInstanceOf(ApiError);
    });

    it("throws for a 503 with a non-JSON body", async () => {
        fetchMock.mockImplementation(async () => textResponse("<html></html>", 503));
        await expect(getReadiness()).rejects.toBeInstanceOf(ApiError);
    });

    it("throws for a 500", async () => {
        fetchMock.mockImplementation(async () => jsonResponse(notReadyFixture, 500));
        await expect(getReadiness()).rejects.toBeInstanceOf(ApiError);
    });

    it("does not swallow network failures", async () => {
        fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
        await expect(getReadiness()).rejects.toBeInstanceOf(NetworkError);
    });
});