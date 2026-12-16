import { describe, expect, it, vi } from "vitest";

async function loadEnv() {
    vi.resetModules();
    return (await import("@/config/env")).env;
}

describe("env configuration", () => {
    it("uses the configured API base URL and strips trailing slashes", async () => {
        vi.stubEnv("VITE_API_BASE_URL", "http://example.test:9000//");
        expect((await loadEnv()).apiBaseUrl).toBe("http://example.test:9000");
    });

    it("falls back to the built-in default base URL when empty", async () => {
        vi.stubEnv("VITE_API_BASE_URL", "");
        expect((await loadEnv()).apiBaseUrl).toBe("http://localhost:8000");
    });

    it.each(["not a url", "ftp://files.test"])("rejects an invalid base URL: %s", async (value) => {
        vi.stubEnv("VITE_API_BASE_URL", value);
        await expect(loadEnv()).rejects.toThrow(/VITE_API_BASE_URL/);
    });

    it("reads and rounds the timeout", async () => {
        vi.stubEnv("VITE_API_TIMEOUT_MS", "1500.6");
        expect((await loadEnv()).apiTimeoutMs).toBe(1501);
    });

    it("defaults the timeout to 10 seconds when empty", async () => {
        vi.stubEnv("VITE_API_TIMEOUT_MS", "");
        expect((await loadEnv()).apiTimeoutMs).toBe(10_000);
    });

    it.each(["abc", "0", "-5"])("rejects an invalid timeout: %s", async (value) => {
        vi.stubEnv("VITE_API_TIMEOUT_MS", value);
        await expect(loadEnv()).rejects.toThrow(/positive number/);
    });
});