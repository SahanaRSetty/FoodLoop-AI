import { describe, expect, it } from "vitest";

import {
    ApiClientError,
    ApiError,
    NetworkError,
    ParseError,
    TimeoutError,
    isApiClientError,
} from "@/services/api/errors";

function makeResponse(status: number, init: { statusText?: string; headers?: Record<string, string> } = {}) {
    return new Response(null, { status, statusText: init.statusText, headers: init.headers });
}

describe("ApiError.fromResponse", () => {
    it("reads the backend error envelope", () => {
        const error = ApiError.fromResponse(makeResponse(404), {
            error: { code: "not_found", message: "Donation not found", request_id: "req-1", details: [{ loc: ["path"] }] },
        });
        expect(error).toBeInstanceOf(ApiError);
        expect(error.status).toBe(404);
        expect(error.code).toBe("not_found");
        expect(error.message).toBe("Donation not found");
        expect(error.requestId).toBe("req-1");
        expect(error.details).toEqual([{ loc: ["path"] }]);
        expect(error.retryable).toBe(false);
    });

    it("falls back to the X-Request-ID header when the envelope has no request id", () => {
        const error = ApiError.fromResponse(makeResponse(500, { headers: { "X-Request-ID": "hdr-9" } }), {
            error: { code: "internal_error", message: "boom", request_id: "" },
        });
        expect(error.requestId).toBe("hdr-9");
    });

    const notEnvelopes: Array<[string, unknown]> = [
        ["undefined", undefined],
        ["a string", "oops"],
        ["null", null],
        ["error as a string", { error: "boom" }],
        ["wrong field types", { error: { code: 1, message: 2 } }],
    ];

    it.each(notEnvelopes)("falls back to a generic error when the body is %s", (_label, body) => {
        const error = ApiError.fromResponse(
            makeResponse(500, { statusText: "Server Error", headers: { "X-Request-ID": "hdr-1" } }),
            body,
        );
        expect(error.code).toBe("http_500");
        expect(error.message).toBe("Server Error");
        expect(error.requestId).toBe("hdr-1");
    });

    it("builds a message from the status when there is no status text", () => {
        expect(ApiError.fromResponse(makeResponse(500), undefined).message).toBe("Request failed with status 500");
    });

    it("has a null request id when none is available", () => {
        expect(ApiError.fromResponse(makeResponse(500), undefined).requestId).toBeNull();
    });

    const retryCases: Array<[number, boolean]> = [
        [502, true],
        [503, true],
        [504, true],
        [500, false],
        [404, false],
        [429, false],
    ];

    it.each(retryCases)("marks status %i as retryable=%s", (status, retryable) => {
        expect(ApiError.fromResponse(makeResponse(status), undefined).retryable).toBe(retryable);
    });
});

describe("other API errors", () => {
    it("NetworkError is retryable and keeps its cause", () => {
        const cause = new TypeError("Failed to fetch");
        const error = new NetworkError({ cause });
        expect(error.retryable).toBe(true);
        expect(error.cause).toBe(cause);
        expect(error.message).toMatch(/backend/i);
        expect(error.name).toBe("NetworkError");
    });

    it("TimeoutError is retryable and reports the timeout", () => {
        const error = new TimeoutError(10_000);
        expect(error.retryable).toBe(true);
        expect(error.timeoutMs).toBe(10_000);
        expect(error.message).toContain("10 seconds");
    });

    it("ParseError is not retryable and keeps the request id", () => {
        const error = new ParseError("req-7");
        expect(error.retryable).toBe(false);
        expect(error.requestId).toBe("req-7");
    });

    it("all client errors share a base class", () => {
        const errors = [
            new NetworkError(),
            new TimeoutError(1000),
            new ParseError(null),
            ApiError.fromResponse(makeResponse(500), undefined),
        ];
        for (const error of errors) {
            expect(error).toBeInstanceOf(ApiClientError);
            expect(isApiClientError(error)).toBe(true);
        }
    });

    it("isApiClientError rejects everything else", () => {
        expect(isApiClientError(new Error("x"))).toBe(false);
        expect(isApiClientError(null)).toBe(false);
        expect(isApiClientError("x")).toBe(false);
        expect(isApiClientError(new DOMException("a", "AbortError"))).toBe(false);
    });
});