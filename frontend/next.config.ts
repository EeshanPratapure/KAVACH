import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // Keep the dev-only Next.js badge away from the sidebar footer.
  devIndicators: { position: "bottom-right" },
  // The Phase 1 "System Status" page now lives under Settings.
  async redirects() {
    return [{ source: "/system", destination: "/settings", permanent: false }];
  },
  // Phase 12 (Vercel): with NEXT_PUBLIC_API_URL=same-origin the browser calls this site's /api/*, and Next.js
  // forwards it to the FastAPI backend on Render. Server-side only: KAVACH_API_ORIGIN is never sent to the browser.
  async rewrites() {
    const api = process.env.KAVACH_API_ORIGIN?.replace(/\/$/, "");
    if (!api) return [];
    return [
      { source: "/api/:path*", destination: `${api}/api/:path*` },
      { source: "/docs", destination: `${api}/docs` },
      { source: "/openapi.json", destination: `${api}/openapi.json` },
    ];
  },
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
