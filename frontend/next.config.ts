import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  reactStrictMode: true,
  poweredByHeader: false,
  async redirects() {
    return [
      { source: "/favicon.ico", destination: "/favicon.svg", permanent: false },
      { source: "/scanner", destination: "/market/scanner", permanent: false },
      { source: "/launches", destination: "/market/launches", permanent: false },
      { source: "/security", destination: "/market/security", permanent: false },
      { source: "/smart-money", destination: "/wallets", permanent: false },
      { source: "/traders", destination: "/wallets", permanent: false },
      { source: "/graph", destination: "/wallets/clusters", permanent: false },
      { source: "/trading", destination: "/execution", permanent: false },
      { source: "/positions", destination: "/execution", permanent: false },
      { source: "/history", destination: "/execution", permanent: false },
      { source: "/analytics", destination: "/portfolio", permanent: false },
      { source: "/paper", destination: "/paper-trading", permanent: false },
      { source: "/chains", destination: "/infrastructure/chains", permanent: false },
      { source: "/audit", destination: "/governance/audit", permanent: false },
      { source: "/monitoring", destination: "/infrastructure/health", permanent: false },
    ];
  },
};

export default nextConfig;
