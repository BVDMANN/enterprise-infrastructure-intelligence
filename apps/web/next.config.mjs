/** @type {import('next').NextConfig} */

const isVercelBuild = process.env.VERCEL === "1";
const apiOrigin = process.env.EII_API_ORIGIN;

if (isVercelBuild) {
  if (!apiOrigin) {
    throw new Error(
      "EII_API_ORIGIN is required for a Vercel build; configure an HTTPS EII API origin for Preview.",
    );
  }

  let parsedApiOrigin;
  try {
    parsedApiOrigin = new URL(apiOrigin);
  } catch {
    throw new Error("EII_API_ORIGIN must be a valid HTTPS origin.");
  }

  const isLoopback = ["localhost", "127.0.0.1", "::1"].includes(
    parsedApiOrigin.hostname,
  );
  if (
    parsedApiOrigin.protocol !== "https:" ||
    parsedApiOrigin.origin !== apiOrigin ||
    isLoopback ||
    parsedApiOrigin.username ||
    parsedApiOrigin.password
  ) {
    throw new Error(
      "EII_API_ORIGIN must be an HTTPS origin without credentials, path, query, fragment or localhost.",
    );
  }
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Browser requests stay same-origin in Vercel Preview. Local Docker keeps
  // its existing localhost API default.
  env: {
    NEXT_PUBLIC_API_URL: isVercelBuild
      ? ""
      : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"),
  },
  async rewrites() {
    if (!isVercelBuild) {
      return [];
    }

    return [
      {
        source: "/api/:path*",
        destination: `${apiOrigin}/api/:path*`,
      },
      {
        source: "/health",
        destination: `${apiOrigin}/health`,
      },
    ];
  },
};

export default nextConfig;
