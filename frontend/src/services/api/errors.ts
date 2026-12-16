import type { ApiErrorBody, ApiErrorEnvelope } from "@/types/api";

/** Base class for every error the API client can throw. */
export class ApiClientError extends Error {
    /** True when retrying the same request might succeed. */
    readonly retryable: boolean;

    constructor(message: string, retryable: boolean, options?: ErrorOptions) {
        super(message, options);
        this.name = new.target.name;
        this.retryable = retryable;
    }
}

/** The backend responded with an error status (4xx or 5xx). */
export class ApiError extends ApiClientError {
    readonly status: number;
    /** Backend error code, for example "not_found" or "http_404". */
    readonly code: string;
    /** Backend request ID, for correlating with server logs. Null if unavailable. */
    readonly requestId: string | null;
    readonly details: unknown;

    constructor(params: {
        status: number;
        code: string;
        message: string;
        requestId: string | null;
        details?: unknown;
    }) {
        super(params.message, params.status === 502 || params.status === 503 || params.status === 504);
        this.status = params.status;
        this.code = params.code;
        this.requestId = params.requestId;
        this.details = params.details;
    }

    /**
     * Build an ApiError from a non-OK response and its already-parsed body.
     * Falls back to a generic error when the body is not the backend's error envelope.
     */
    static fromResponse(response: Response, body: unknown): ApiError {
        const headerRequestId = response.headers.get("X-Request-ID");
        const envelope = extractErrorBody(body);

        if (envelope) {
            return new ApiError({
                status: response.status,
                code: envelope.code,
                message: envelope.message,
                requestId: envelope.request_id || headerRequestId,
                details: envelope.details,
            });
        }

        return new ApiError({
            status: response.status,
            code: `http_${response.status}`,
            message: response.statusText || `Request failed with status ${response.status}`,
            requestId: headerRequestId,
        });
    }
}

/** The request never received a response: backend down, wrong address, CORS block or offline. */
export class NetworkError extends ApiClientError {
    constructor(options?: ErrorOptions) {
        super(
            "Could not reach the FoodLoop AI backend. Check that it is running and the API address is correct.",
            true,
            options,
        );
    }
}

/** The configured request timeout elapsed before a response arrived. */
export class TimeoutError extends ApiClientError {
    readonly timeoutMs: number;

    constructor(timeoutMs: number, options?: ErrorOptions) {
        super(`The backend did not respond within ${Math.round(timeoutMs / 1000)} seconds.`, true, options);
        this.timeoutMs = timeoutMs;
    }
}

/** The backend returned a success status but the body was not valid JSON. */
export class ParseError extends ApiClientError {
    /** Backend request ID from the response header, when present. */
    readonly requestId: string | null;

    constructor(requestId: string | null, options?: ErrorOptions) {
        super("The backend returned a response that could not be read.", false, options);
        this.requestId = requestId;
    }
}

export function isApiClientError(error: unknown): error is ApiClientError {
    return error instanceof ApiClientError;
}

/** Narrow an unknown parsed body to the backend's error envelope, or return null. */
function extractErrorBody(body: unknown): ApiErrorBody | null {
    if (typeof body !== "object" || body === null || !("error" in body)) return null;
    const error = (body as ApiErrorEnvelope).error;
    if (typeof error !== "object" || error === null) return null;
    if (typeof error.code !== "string" || typeof error.message !== "string") return null;
    return {
        code: error.code,
        message: error.message,
        request_id: typeof error.request_id === "string" ? error.request_id : "",
        details: error.details,
    };
}