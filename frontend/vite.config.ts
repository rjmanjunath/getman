/**
 * GETMAN V1 - Vite Configuration
 * Development and preview must remain loopback-only.
 */
import { defineConfig } from "vite";

export default defineConfig({
    server: {
        host: "127.0.0.1",
        port: 5173,
        strictPort: true,
        cors: false,
    },
    preview: {
        host: "127.0.0.1",
        port: 4173,
        strictPort: true,
        cors: false,
    },
    build: {
        outDir: "dist",
        sourcemap: false,
    },
});
