import { isIP } from "node:net";

/** @type {import('next').NextConfig} */

const isVercelBuild = process.env.VERCEL === "1";
const apiOrigin = process.env.EII_API_ORIGIN;

function expandIpv6Words(address) {
  const compressionIndex = address.indexOf("::");
  if (compressionIndex === -1) {
    return address.split(":").map((part) => Number.parseInt(part, 16));
  }

  const left = address.slice(0, compressionIndex).split(":").filter(Boolean);
  const right = address.slice(compressionIndex + 2).split(":").filter(Boolean);
  const missingWords = 8 - left.length - right.length;
  if (missingWords < 1) return [];

  return [...left, ...Array(missingWords).fill("0"), ...right].map((part) =>
    Number.parseInt(part, 16),
  );
}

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
    // URL.hostname retains brackets for IPv6. Reject ::/96 (unspecified,
    // loopback and deprecated IPv4-compatible forms) and IPv4-mapped forms.
    // Expanding the words avoids relying on one textual spelling of the IP.
    const words = expandIpv6Words(normalizedHostname);
    if (words.length !== 8 || words.some((word) => !Number.isInteger(word))) {
      return true;
    }

    const ipv4CompatibleOrUnspecified = words
      .slice(0, 6)
      .every((word) => word === 0);
    const ipv4Mapped =
      words.slice(0, 5).every((word) => word === 0) && words[5] === 0xffff;

    return ipv4CompatibleOrUnspecified || ipv4Mapped;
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
