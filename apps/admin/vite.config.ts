import tailwindcss from "@tailwindcss/vite"
import { tanstackRouter } from "@tanstack/router-plugin/vite"
import react from "@vitejs/plugin-react"
import process from "node:process"
import { defineConfig } from "vite"

// Django, in development: the browser talks to /api on this origin and the dev
// server forwards it, so the session and CSRF cookies are the admin's own
// (docs/architecture/auth.md). In production Django serves the build itself,
// on the same origin, and nothing forwards anything.
const apiUrl = process.env.API_URL ?? "http://localhost:8000"

export default defineConfig({
  plugins: [
    // Before react: it writes src/routeTree.gen.ts and splits each route's
    // component into its own chunk.
    tanstackRouter({ target: "react", autoCodeSplitting: true }),
    react(),
    tailwindcss(),
  ],
  // tsconfig.json's paths: @/ and the workspace packages' sources (some of
  // them, like @workspace/data-table/lib/*, outside their exports).
  // nuqs, React and TanStack Query once, the admin's: pnpm gives the
  // workspace packages (data-table) their own copies, whose contexts would be
  // empty (nuqs' adapter, the QueryClient).
  resolve: {
    tsconfigPaths: true,
    dedupe: ["nuqs", "react", "react-dom", "@tanstack/react-query"],
  },
  server: {
    port: 3001,
    strictPort: true,
    // Every interface, as Next does: "localhost" alone may be just ::1, and
    // the devcontainer's port forwarding comes in through 127.0.0.1.
    host: true,
    proxy: {
      // Django serves the API under /api/ too: forwarded as is, trailing
      // slashes included. xfwd sends X-Forwarded-Host, the admin's host, which
      // passkeys are tied to (accounts.adapter.frontend_host).
      "/api": { target: apiUrl, xfwd: true },
    },
  },
  build: { outDir: "dist" },
})
