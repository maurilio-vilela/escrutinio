import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Gera um servidor autocontido em .next/standalone (usado no Docker).
  output: "standalone",
};

export default nextConfig;
