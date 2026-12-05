import test from "node:test";
import assert from "node:assert/strict";
import { classifyNpmAudit, parseAndClassifyNpmAudit } from "./npm-audit-classifier.mjs";

const report = (counts) => ({ metadata: { vulnerabilities: counts }, vulnerabilities: {} });
const counts = (overrides = {}) => ({ total: 0, critical: 0, high: 0, moderate: 0, low: 0, info: 0, ...overrides });

test("CLEAN: zero findings and exit 0", () => {
  assert.equal(classifyNpmAudit(report(counts()), 0).status, "CLEAN");
});
test("FINDINGS below threshold: moderate/low remain visible but report-only", () => {
  const result = classifyNpmAudit(report(counts({ total: 2, moderate: 1, low: 1 })), 0);
  assert.equal(result.status, "FINDINGS (report-only / below threshold)");
  assert.equal(result.exitCode, 0);
});
test("FINDINGS at threshold: high/critical and exit 1 block", () => {
  const result = classifyNpmAudit(report(counts({ total: 2, high: 1, critical: 1 })), 1);
  assert.equal(result.status, "FINDINGS (blocking)");
  assert.equal(result.exitCode, 1);
});
test("ERROR: exit 1 without findings is inconsistent", () => {
  assert.equal(classifyNpmAudit(report(counts()), 1).status, "ERROR");
});
test("ERROR: malformed JSON exercises the production parser path", () => {
  const result = parseAndClassifyNpmAudit('{"metadata":', 0);
  assert.equal(result.status, "ERROR");
  assert.equal(result.exitCode, 2);
  assert.match(result.message, /parse npm audit JSON/i);
});
test("ERROR: null parsed input is rejected independently of JSON parsing", () => {
  assert.equal(classifyNpmAudit(null, 0).status, "ERROR");
});
test("ERROR: missing severity metadata is rejected", () => {
  assert.equal(classifyNpmAudit({ metadata: { vulnerabilities: { total: 1 } } }, 0).status, "ERROR");
});
