import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes("node_modules")) return undefined;
          if (id.includes("recharts") || id.includes("d3-")) return "charts-vendor";
          if (id.includes("leaflet") || id.includes("react-leaflet")) return "map-vendor";
          if (id.includes("lucide-react")) return "icons-vendor";
          if (
            id.includes("react-dom") ||
            id.includes("react-router") ||
            id.includes("@tanstack/react-query")
          ) {
            return "app-vendor";
          }
          return undefined;
        },
      },
    },
  },
  server: {
    port: 5174,
    // The backend only allows http://localhost:5173 (CORS_ORIGINS).
    // Fail loudly instead of silently moving to another port.
    strictPort: true,
  },
  preview: {
    port: 5174,
    strictPort: true,
  },
});
