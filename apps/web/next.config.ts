import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // Small self-contained server for the Docker image (apps/web/Dockerfile).
  output: "standalone",
};

export default nextConfig;
