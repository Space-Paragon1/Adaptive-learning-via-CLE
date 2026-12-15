import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// Hosted (docs/DEPLOYMENT.md): API_PROXY_TARGET is the API's URL, and the app calls it
// at /api on its own domain (NEXT_PUBLIC_API_BASE=/api). The auth cookie is then
// first-party, which browsers that block third-party cookies require.
const apiProxyTarget = (process.env.API_PROXY_TARGET || "").replace(/\/+$/, "");
if (apiProxyTarget && !/^https?:\/\//.test(apiProxyTarget)) {
  throw new Error("API_PROXY_TARGET must be an http(s) URL");
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: "standalone",
  turbopack: {},
  allowedDevOrigins: ["11.26.7.53"],
  async rewrites() {
    return apiProxyTarget ? [{ source: "/api/:path*", destination: `${apiProxyTarget}/:path*` }] : [];
  },
  webpack: (config) => {
    config.resolve.alias["@"] = path.resolve(__dirname, "src");
    return config;
  },
};

export default nextConfig;
