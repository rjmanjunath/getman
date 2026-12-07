/**
 * GETMAN V1 - Vite Configuration
 * Development and preview must remain loopback-only.
 */
import { defineConfig } from "vite";

export default defineConfig({
    plugins: [{
        name: "getman-local-browser-origin",
        configureServer(server) {
            server.middlewares.use((request, response, next) => {
                if (request.method !== "GET" ||
                    request.headers.host !== "127.0.0.1:5173" ||
                    !request.headers.accept?.includes("text/html") ||
                    !request.url?.startsWith("/") ||
                    /^\/api(?:[/?]|$)/.test(request.url)) {
                    next();
                    return;
                }

                response.writeHead(307, {
                    Location: "http://localhost:5173" + request.url,
                    "Cache-Control": "no-store",
                });
                response.end();
            });
        },
    }],
    server: {
        host: "127.0.0.1",
        port: 5173,
        strictPort: true,
        cors: false,
        proxy: {
            "/api": {
                target: "http://127.0.0.1:8000",
                changeOrigin: false,
            },
        },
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
