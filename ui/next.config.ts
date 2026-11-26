import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { parseEnv } from "node:util";
import type { NextConfig } from "next";

// The UI has no env file of its own: take these from the repo root .env. Exported variables win.
const rootEnv = join(__dirname, "..", ".env");
if (existsSync(rootEnv)) {
  const values = parseEnv(readFileSync(rootEnv, "utf8"));
  for (const key of ["API_URL", "AUTH_JWT_SECRET", "AUTH_REQUIRED"]) {
    if (values[key] && process.env[key] === undefined) process.env[key] = values[key];
  }
}

const nextConfig: NextConfig = {
  // The app opens on the inbox; "/" has no page of its own.
  redirects: async () => [{ source: "/", destination: "/conversations", permanent: false }],
  // Browser → same-origin /api/gw/* → gateway (cookies travel along, SSE streams through).
  rewrites: async () => [{ source: "/api/gw/:path*", destination: `${process.env.API_URL ?? "http://localhost:8000"}/:path*` }],
  devIndicators: false, // no "N" button over the sidebar; build errors still show
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
