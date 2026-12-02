import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { test } from "node:test";

const configUrl = new URL("../next.config.mjs", import.meta.url).href;

function loadConfig(overrides = {}) {
  const script = `
    import config from ${JSON.stringify(configUrl)};
    console.log(JSON.stringify({
      env: config.env,
      rewrites: await config.rewrites(),
    }));
  `;
  const env = { ...process.env };
  for (const [key, value] of Object.entries(overrides)) {
    if (value === null) delete env[key];
    else env[key] = value;
  }
  if (!("VERCEL" in overrides)) env.VERCEL = "0";
  return spawnSync(process.execPath, ["--input-type=module", "-e", script], {
    encoding: "utf8",
    env,
  });
}

test("Vercel build fails closed when the API origin is missing", () => {
  const result = loadConfig({ VERCEL: "1", EII_API_ORIGIN: "" });
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /EII_API_ORIGIN is required/);
});

test("Vercel build rejects non-HTTPS and loopback API origins", () => {
  const origins = [
    "http://api.example.test",
    "https://localhost:8000",
    "https://localhost.",
    "https://preview.localhost",
    "https://127.0.0.2",
    "https://[::]",
    "https://[::1]",
    "https://[0:0:0:0:0:0:0:1]",
    "https://[::127.0.0.1]",
    "https://[::ffff:127.0.0.1]",
    "https://[::ffff:7f00:1]",
  ];

  for (const origin of origins) {
    const result = loadConfig({ VERCEL: "1", EII_API_ORIGIN: origin });
    assert.notEqual(result.status, 0, origin);
    assert.match(result.stderr, /EII_API_ORIGIN must be an HTTPS origin/);
  }
});

test("Vercel preview proxies API requests same-origin to the HTTPS API", () => {
  const result = loadConfig({
    VERCEL: "1",
    EII_API_ORIGIN: "https://api.example.test",
  });
  assert.equal(result.status, 0, result.stderr);
  const config = JSON.parse(result.stdout);
  assert.equal(config.env.NEXT_PUBLIC_API_URL, "");
  assert.deepEqual(config.rewrites, [
    {
      source: "/api/:path*",
      destination: "https://api.example.test/api/:path*",
    },
    {
      source: "/health",
      destination: "https://api.example.test/health",
    },
  ]);
});

test("Vercel build accepts a non-local IPv6 API origin", () => {
  const result = loadConfig({
    VERCEL: "1",
    EII_API_ORIGIN: "https://[2606:4700:4700::1111]",
  });
  assert.equal(result.status, 0, result.stderr);
  const config = JSON.parse(result.stdout);
  assert.deepEqual(config.rewrites, [
    {
      source: "/api/:path*",
      destination: "https://[2606:4700:4700::1111]/api/:path*",
    },
    {
      source: "/health",
      destination: "https://[2606:4700:4700::1111]/health",
    },
  ]);
});

test("local development retains the Docker API default without rewrites", () => {
  const result = loadConfig({
    VERCEL: "0",
    EII_API_ORIGIN: "",
    NEXT_PUBLIC_API_URL: null,
  });
  assert.equal(result.status, 0, result.stderr);
  const config = JSON.parse(result.stdout);
  assert.equal(config.env.NEXT_PUBLIC_API_URL, "http://localhost:8000");
  assert.deepEqual(config.rewrites, []);
});
