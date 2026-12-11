import type { NextConfig } from "next";

// The browser only talks to Next.js; /api/* is proxied to the FastAPI backend.
const API = process.env.RECRUITSHIELD_API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API}/api/:path*` }];
  },
};

export default nextConfig;
