import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

function read(relativePath) {
  return readFileSync(new URL(relativePath, import.meta.url), "utf8");
}

function queryFnIdentifiers(source) {
  const sourceFile = ts.createSourceFile(
    "page.tsx",
    source,
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const identifiers = new Set();

  function collectIdentifiers(node) {
    if (ts.isIdentifier(node)) identifiers.add(node.text);
    ts.forEachChild(node, collectIdentifiers);
  }

  function visit(node) {
    if (
      ts.isPropertyAssignment(node) &&
      ts.isIdentifier(node.name) &&
      node.name.text === "queryFn"
    ) {
      collectIdentifiers(node.initializer);
    }
    ts.forEachChild(node, visit);
  }

  visit(sourceFile);
  return identifiers;
}

const apiBackedPages = [
  {
    name: "dashboard",
    path: "../app/page.tsx",
    symbols: [
      "getOrganizations",
      "getOrganizationMembers",
      "getOrganizationAuditEvents",
      "getOrganizationInfrastructureAssets",
    ],
  },
  {
    name: "organisations",
    path: "../app/organisations/page.tsx",
    symbols: ["getOrganizations"],
  },
  {
    name: "users and roles",
    path: "../app/users/page.tsx",
    symbols: [
      "getOrganizations",
      "getOrganizationMembers",
      "getOrganizationRoles",
    ],
  },
  {
    name: "infrastructure inventory",
    path: "../app/infrastructure/page.tsx",
    symbols: ["getOrganizationInfrastructureAssets"],
  },
  {
    name: "infrastructure metrics",
    path: "../app/infrastructure/metrics/page.tsx",
    symbols: ["getInfrastructureAssetMetrics"],
  },
  {
    name: "audit events",
    path: "../app/audit/page.tsx",
    symbols: ["getOrganizationAuditEvents"],
  },
];

for (const page of apiBackedPages) {
  test(page.name + " uses authenticated API data, not demo fixtures", () => {
    const source = read(page.path);

    assert.match(source, /from\s+["']@\/lib\/api["']/);
    const queryIdentifiers = queryFnIdentifiers(source);
    for (const symbol of page.symbols) {
      assert.ok(
        queryIdentifiers.has(symbol),
        symbol + " must be referenced by a queryFn, not merely imported",
      );
    }
    assert.doesNotMatch(
      source,
      /(?:from\s*|import\s*\()\s*["'][^"']*demo-data(?:\.ts)?["']/,
    );
  });
}

test("API client propagates HTTP errors instead of falling back to demo fixtures", () => {
  const client = read("./api.ts");

  assert.doesNotMatch(
    client,
    /(?:from\s*|import\s*\()\s*["'][^"']*demo-data(?:\.ts)?["']/,
  );
  assert.match(client, /if\s*\(!response\.ok\)/);
  assert.match(client, /throw\s+new\s+ApiError\(response\.status,\s*detail\)/);
});

test("remaining demo fixtures carry an explicit simulated-data notice", () => {
  const fixtures = read("./demo-data.ts");

  assert.match(fixtures, /export const demoNotice/);
  assert.match(fixtures, /Données de démonstration/);
  assert.match(fixtures, /valeurs fictives/);
  assert.match(fixtures, /aucune infrastructure client connectée/);

  const emails = [...fixtures.matchAll(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi)]
    .map(([email]) => email.toLowerCase());

  assert.ok(emails.length > 0, "expected demo-only email fixtures");
  assert.ok(
    emails.every((email) => email.endsWith("@example.test")),
    "fixture email addresses must use the reserved example.test domain",
  );
});

test("frontend integration documentation preserves the demo/API boundary", () => {
  const docs = read("../../../docs/frontend/API_INTEGRATION.md");

  assert.match(docs, /apps\/web\/lib\/demo-data\.ts/);
  assert.match(docs, /valeurs fictives explicitement signalées/);
  assert.match(docs, /ne doivent jamais remplacer silencieusement une erreur API/);
});


test("dashboard labels persisted inventory as API-backed and keeps real-time limits explicit", () => {
  const dashboard = read("../app/page.tsx");

  assert.ok(dashboard.includes("getOrganizationInfrastructureAssets"));
  assert.ok(!dashboard.includes("Ressources : démonstration"));
  assert.ok(
    dashboard.includes("inventaire et audit : API réelle (couverture partielle)"),
  );
  assert.ok(
    dashboard.includes(
      "Le collecteur Linux et l’historique des métriques sont disponibles dans l’application",
    ),
  );
  assert.ok(dashboard.includes("Supervision temps réel : non disponible"));
});
