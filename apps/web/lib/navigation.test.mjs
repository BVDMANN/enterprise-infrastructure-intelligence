import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import ts from "typescript";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const source = readFileSync(path.join(webRoot, "lib", "navigation.ts"), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ES2022,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText;
const moduleUrl = `data:text/javascript;base64,${Buffer.from(compiled, "utf8").toString("base64")}`;
const { isNavigationItemActive } = await import(moduleUrl);

test("only the exact root route activates the overview entry", () => {
  assert.equal(isNavigationItemActive("/", "/"), true);
  assert.equal(isNavigationItemActive("/organisations", "/"), false);
});

test("child routes activate their parent entry on a path-segment boundary", () => {
  assert.equal(isNavigationItemActive("/organisations/new", "/organisations"), true);
  assert.equal(isNavigationItemActive("/users/42", "/users"), true);
  assert.equal(isNavigationItemActive("/audit/events/42", "/audit"), true);
});

test("similarly prefixed sibling routes do not activate an unrelated entry", () => {
  assert.equal(isNavigationItemActive("/organisations-archive", "/organisations"), false);
  assert.equal(isNavigationItemActive("/users-admin", "/users"), false);
  assert.equal(isNavigationItemActive("/audit-log", "/audit"), false);
});

test("infrastructure and metrics entries remain mutually exclusive", () => {
  assert.equal(isNavigationItemActive("/infrastructure", "/infrastructure"), true);
  assert.equal(isNavigationItemActive("/infrastructure/metrics", "/infrastructure"), false);
  assert.equal(
    isNavigationItemActive("/infrastructure/metrics", "/infrastructure/metrics"),
    true,
  );
  assert.equal(
    isNavigationItemActive("/infrastructure/metrics/history", "/infrastructure/metrics"),
    true,
  );
});

test("a metrics sibling does not activate the metrics entry", () => {
  assert.equal(
    isNavigationItemActive("/infrastructure/metrics-old", "/infrastructure/metrics"),
    false,
  );
});
