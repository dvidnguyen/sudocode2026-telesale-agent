import type { NextConfig } from "next";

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
