/**
 * Validated frontend configuration.
 *
 * This is the ONLY module that reads import.meta.env. Components and services
 * import `env` from here, so no API URL is ever hardcoded elsewhere.
 */

const DEFAULT_API_BASE_URL = "http://localhost:8000";
const DEFAULT_API_TIMEOUT_MS = 10_000;

function parseApiBaseUrl(raw: string | undefined): string {
    const value = (raw ?? "").trim() || DEFAULT_API_BASE_URL;
    let url: URL;
    try {
        url = new URL(value);
    } catch {
        throw new Error(
            `VITE_API_BASE_URL is not a valid URL: "${value}". Example: http://localhost:8000`,
        );
    }
    if (url.protocol !== "http:" && url.protocol !== "https:") {
        throw new Error(`VITE_API_BASE_URL must start with http:// or https:// (got "${value}").`);
    }
    // Normalise: no trailing slash, so callers can always write `${base}/api/v1/...`.
    return value.replace(/\/+$/, "");
}

function parseTimeoutMs(raw: string | undefined): number {
    if (raw === undefined || raw.trim() === "") return DEFAULT_API_TIMEOUT_MS;
    const parsed = Number(raw);
    if (!Number.isFinite(parsed) || parsed <= 0) {
        throw new Error(`VITE_API_TIMEOUT_MS must be a positive number (got "${raw}").`);
    }
    return Math.round(parsed);
}

export const env = {
    apiBaseUrl: parseApiBaseUrl(import.meta.env.VITE_API_BASE_URL),
    apiTimeoutMs: parseTimeoutMs(import.meta.env.VITE_API_TIMEOUT_MS),
    isDev: import.meta.env.DEV,
} as const;