import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { parseEnv } from "node:util";
import type { NextConfig } from "next";

// The UI has no env file of its own: take these from the repo root .env. Exported variables win.
const rootEnv = join(__dirname, "..", ".env");
if (existsSync(rootEnv)) {
  const values = parseEnv(readFileSync(rootEnv, "utf8"));
  for (const key of ["API_URL", "AGENT_RUNTIME_URL", "AUTH_JWT_SECRET", "AUTH_REQUIRED"]) {
    if (values[key] && process.env[key] === undefined) process.env[key] = values[key];
  }
}

const nextConfig: NextConfig = {
  // Browser → same-origin /api/gw/* → gateway (cookies travel along, SSE streams through).
  rewrites: async () => {
    const api = process.env.API_URL ?? "http://localhost:8000";
    const runtime = process.env.AGENT_RUNTIME_URL ?? api;
    return [
      ...["auth/:path*", "customers", "callbacks", "health"].map((path) => ({
        source: `/api/gw/${path}`,
        destination: `${api}/${path}`,
      })),
      { source: "/api/gw/:path*", destination: `${runtime}/:path*` },
    ];
  },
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
