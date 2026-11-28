import test, { after } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

const originalFetch = globalThis.fetch;
after(() => {
  globalThis.fetch = originalFetch;
});

const source = await readFile(new URL("./api.ts", import.meta.url), "utf8");
const transpiled = ts.transpileModule(source, {
  compilerOptions: {
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.ES2022,
  },
  reportDiagnostics: true,
});
const errors = (transpiled.diagnostics ?? []).filter(
  (diagnostic) => diagnostic.category === ts.DiagnosticCategory.Error,
);
assert.deepEqual(errors, [], "API client TypeScript transpilation must succeed");

const apiUrl = `data:text/javascript;base64,${Buffer.from(transpiled.outputText).toString("base64")}`;
const { ApiError, getInfrastructureAssetMetrics } = await import(apiUrl);

test("metric reads encode tenant and asset IDs and preserve bounded filters", async () => {
  const sample = {
    id: "metric-1",
    organization_id: "org/a b",
    asset_id: "asset/1",
    metric_name: "cpu.utilization",
    metric_value: "42.125000",
    unit: "%",
    ingestion_source: "agent_api",
    recorded_at: "2026-11-28T10:00:00Z",
    received_at: "2026-11-28T10:00:02Z",
  };
  globalThis.fetch = async (url, init) => {
    const parsed = new URL(url);
    assert.equal(
      parsed.pathname,
      "/api/v1/organizations/org%2Fa%20b/infrastructure/assets/asset%2F1/metrics",
    );
    assert.equal(parsed.searchParams.get("metric_name"), "cpu.utilization");
    assert.equal(parsed.searchParams.get("since"), "2026-11-28T09:00:00+01:00");
    assert.equal(parsed.searchParams.get("until"), "2026-11-28T11:00:00+01:00");
    assert.equal(parsed.searchParams.get("limit"), "500");
    assert.equal(init.credentials, "include");
    assert.equal(init.cache, "no-store");
    return new Response(JSON.stringify([sample]), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  };

  const result = await getInfrastructureAssetMetrics("org/a b", "asset/1", {
    metric_name: " CPU.Utilization ",
    since: "2026-11-28T09:00:00+01:00",
    until: "2026-11-28T11:00:00+01:00",
    limit: 900,
  });
  assert.deepEqual(result, [sample]);
});

test("non-finite metric limits fall back to the safe default", async () => {
  globalThis.fetch = async (url) => {
    assert.equal(new URL(url).searchParams.get("limit"), "100");
    return new Response("[]", {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  };

  assert.deepEqual(
    await getInfrastructureAssetMetrics("org-1", "asset-1", {
      limit: Number.NaN,
    }),
    [],
  );
});

test("metric reads preserve authorization errors from the API", async () => {
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ detail: "permission denied" }), {
      status: 403,
      headers: { "content-type": "application/json" },
    });

  await assert.rejects(
    getInfrastructureAssetMetrics("org-1", "asset-1"),
    (error) =>
      error instanceof ApiError &&
      error.status === 403 &&
      error.message === "permission denied",
  );
});
