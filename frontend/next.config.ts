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
