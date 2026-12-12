/** @type {import('next').NextConfig} */
const rawBackendUrl = (process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8000").trim().replace(/\/+$/, "");
const backendBaseUrl = /^https?:\/\//i.test(rawBackendUrl) ? rawBackendUrl : "http://127.0.0.1:8000";

const nextConfig = {
  poweredByHeader: false,
  images: {
    unoptimized: true,
  },
  async headers() {
    return [
      {
        source: "/workspace/:path*",
        headers: [
          {
            key: "Cache-Control",
            value: "no-store, must-revalidate",
          },
        ],
      },
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendBaseUrl}/api/:path*`,
      },
      {
        source: "/health",
        destination: `${backendBaseUrl}/health`,
      },
      {
        source: "/health/:path*",
        destination: `${backendBaseUrl}/health/:path*`,
      },
    ];
  },
};

export default nextConfig;
