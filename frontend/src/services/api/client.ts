import { env } from "@/config/env";

import { ApiError, NetworkError, ParseError, TimeoutError } from "./errors";

type HttpMethod = "GET" | "POST" | "PATCH" | "PUT" | "DELETE";

export const AUTH_TOKEN_STORAGE_KEY = "foodloop.access_token";

type QueryValue = string | number | boolean | null | undefined;

export interface RequestOptions {
    /** Query-string parameters. Values that are null or undefined are omitted. */
    query?: Record<string, QueryValue>;
    /** Request body, sent as JSON. */
    body?: unknown;
    /** Caller cancellation (TanStack Query passes one). Aborting is not treated as a failure. */
    signal?: AbortSignal;
    /** Overrides the configured timeout (VITE_API_TIMEOUT_MS) for this request. */
    timeoutMs?: number;
    /**
     * Non-2xx statuses whose JSON body should be returned as data instead of thrown.
     * Example: /health/ready answers 503 with a body that names the failing component.
     */
    acceptStatuses?: readonly number[];
}

type GetOptions = Omit<RequestOptions, "body">;

/** Build a full URL from the configured base URL. The only place URLs are assembled. */
export function buildUrl(path: string, query?: Record<string, QueryValue>): string {
    if (!path.startsWith("/")) {
        throw new Error(`API paths must start with "/" (got "${path}").`);
    }
    const url = new URL(`${env.apiBaseUrl}${path}`);
    if (query) {
        for (const [key, value] of Object.entries(query)) {
            if (value !== null && value !== undefined) {
                url.searchParams.set(key, String(value));
            }
        }
    }
    return url.toString();
}

type ParsedBody = { ok: true; value: unknown } | { ok: false };

/** Parse a response body without throwing. An empty body is valid and yields undefined. */
function parseJsonSafely(text: string): ParsedBody {
    if (text.trim() === "") return { ok: true, value: undefined };
    try {
        return { ok: true, value: JSON.parse(text) as unknown };
    } catch {
        return { ok: false };
    }
}


/** True for a plain JSON object. Excludes null, arrays and primitives. */
function isJsonObject(value: unknown): value is Record<string, unknown> {
    return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Map a failure of fetch() or of reading the body to the right error type. */
function translateTransportError(
    error: unknown,
    context: { timedOut: boolean; callerSignal: AbortSignal | undefined; timeoutMs: number },
): unknown {
    if (context.timedOut) return new TimeoutError(context.timeoutMs, { cause: error });
    // The caller cancelled on purpose (for example a component unmounted): pass it through.
    if (context.callerSignal?.aborted) return error;
    return new NetworkError({ cause: error });
}

async function request<T>(method: HttpMethod, path: string, options: RequestOptions = {}): Promise<T> {
    const url = buildUrl(path, options.query);
    const timeoutMs = options.timeoutMs ?? env.apiTimeoutMs;
    const callerSignal = options.signal;

    if (callerSignal?.aborted) {
        throw callerSignal.reason ?? new DOMException("The request was aborted.", "AbortError");
    }

    const headers: Record<string, string> = { Accept: "application/json" };
    if (typeof window !== "undefined") {
        const token = window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
        if (token) {
            headers.Authorization = `Bearer ${token}`;
        }
    }
    let body: BodyInit | undefined;
    if (options.body instanceof FormData) {
        body = options.body;
    } else if (options.body !== undefined) {
        headers["Content-Type"] = "application/json";
        body = JSON.stringify(options.body);
    }

    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
        timedOut = true;
        controller.abort();
    }, timeoutMs);
    const onCallerAbort = () => controller.abort(callerSignal?.reason);
    callerSignal?.addEventListener("abort", onCallerAbort, { once: true });

    try {
        let response: Response;
        let text: string;
        try {
            response = await fetch(url, { method, headers, body, signal: controller.signal });
            // Reading the body is inside the same timeout and error handling as the request.
            text = await response.text();
        } catch (error) {
            throw translateTransportError(error, { timedOut, callerSignal, timeoutMs });
        }

        const parsed = parseJsonSafely(text);
        const accepted = options.acceptStatuses?.includes(response.status) ?? false;

        const acceptedAsData = accepted && parsed.ok && isJsonObject(parsed.value);

        if (!response.ok && !acceptedAsData) {
            throw ApiError.fromResponse(response, parsed.ok ? parsed.value : undefined);
        }

        if (!parsed.ok) {
            throw new ParseError(response.headers.get("X-Request-ID"));
        }

        // Trust boundary: the body is not validated at runtime. T must match the backend schema.
        return parsed.value as T;
    } finally {
        clearTimeout(timer);
        callerSignal?.removeEventListener("abort", onCallerAbort);
    }
}

export const apiClient = {
    get<T>(path: string, options?: GetOptions): Promise<T> {
        return request<T>("GET", path, options);
    },

    post<T>(path: string, body?: unknown, options?: GetOptions): Promise<T> {
        return request<T>("POST", path, { ...options, body });
    },

    postForm<T>(path: string, formData: FormData, options?: GetOptions): Promise<T> {
        return request<T>("POST", path, { ...options, body: formData });
    },

    patch<T>(path: string, body?: unknown, options?: GetOptions): Promise<T> {
        return request<T>("PATCH", path, { ...options, body });
    },

    put<T>(path: string, body?: unknown, options?: GetOptions): Promise<T> {
        return request<T>("PUT", path, { ...options, body });
    },

    delete<T>(path: string, options?: GetOptions): Promise<T> {
        return request<T>("DELETE", path, options);
    },
};