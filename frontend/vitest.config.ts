import { fileURLToPath, URL } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Vitest uses this file INSTEAD of vite.config.ts (it does not merge them),
// so the "@" alias is repeated here. The Tailwind plugin is not needed: CSS is not processed in tests.
export default defineConfig({
    plugins: [react()],
    resolve: {
        alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
    },
    test: {
        environment: "jsdom",
        setupFiles: ["./src/test/setup.ts"],
        include: ["src/**/*.test.{ts,tsx}"],
        css: false,
        // In-memory values for tests; no file is read or written. Tests also avoid depending on them
        // by comparing against `env` from src/config/env.ts instead of literals.
        env: { VITE_API_BASE_URL: "http://api.test", VITE_API_TIMEOUT_MS: "5000" },
        coverage: {
            provider: "v8",
            reporter: ["text", "html"],
            include: ["src/**/*.{ts,tsx}"],
            exclude: ["src/**/*.test.{ts,tsx}", "src/test/**", "src/main.tsx", "src/**/*.d.ts"],
        },
    },
});