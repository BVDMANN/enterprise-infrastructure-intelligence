import { isIP } from "node:net";

/** @type {import('next').NextConfig} */

const isVercelBuild = process.env.VERCEL === "1";
const apiOrigin = process.env.EII_API_ORIGIN;

function isLoopbackHostname(hostname) {
  const normalizedHostname = hostname
    .replace(/^\[|\]$/g, "")
    .replace(/\.$/, "")
    .toLowerCase();

  if (
    normalizedHostname === "localhost" ||
    normalizedHostname.endsWith(".localhost")
  ) {
    return true;
  }

  const ipVersion = isIP(normalizedHostname);
  if (ipVersion === 4) {
    // The entire 127.0.0.0/8 range is loopback, not only 127.0.0.1.
    return Number(normalizedHostname.split(".")[0]) === 127;
  }

  if (ipVersion === 6) {
    // URL.hostname retains brackets for IPv6; mapped IPv4 forms are rejected
    // as well so alternate spellings cannot bypass the local-host guard.
    return (
      normalizedHostname === "::1" ||
      normalizedHostname.startsWith("::ffff:")
    );
  }

  return false;
}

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

  if (
    parsedApiOrigin.protocol !== "https:" ||
    parsedApiOrigin.origin !== apiOrigin ||
    isLoopbackHostname(parsedApiOrigin.hostname) ||
    parsedApiOrigin.username ||
    parsedApiOrigin.password
  ) {
    throw new Error(
      "EII_API_ORIGIN must be an HTTPS origin on a non-local host without credentials, path, query or fragment.",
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
