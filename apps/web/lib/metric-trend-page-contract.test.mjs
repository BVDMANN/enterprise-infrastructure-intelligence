import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

const page = readFileSync(
  new URL("../app/infrastructure/metrics/page.tsx", import.meta.url),
  "utf8",
);
const sourceFile = ts.createSourceFile(
  "page.tsx",
  page,
  ts.ScriptTarget.Latest,
  true,
  ts.ScriptKind.TSX,
);

function jsxElements(root, tagName) {
  const found = [];

  function visit(node) {
    if (
      (ts.isJsxElement(node) && node.openingElement.tagName.getText(sourceFile) === tagName) ||
      (ts.isJsxSelfClosingElement(node) && node.tagName.getText(sourceFile) === tagName)
    ) {
      found.push(node);
    }
    ts.forEachChild(node, visit);
  }

  visit(root);
  return found;
}

function jsxAttribute(element, name) {
  const opening = ts.isJsxElement(element)
    ? element.openingElement
    : element;
  return opening.attributes.properties.find(
    (attribute) =>
      ts.isJsxAttribute(attribute) &&
      attribute.name.getText(sourceFile) === name,
  );
}

function sourceOf(node) {
  return sourceFile.text.slice(node.pos, node.end);
}

test("trend is computed only from a successful metrics API query", () => {
  assert.match(page, /queryFn:\s*\(\)\s*=>\s*getInfrastructureAssetMetrics\(/);
  assert.match(
    page,
    /metrics\.isSuccess\s*\?\s*buildMetricTrend\(metrics\.data\)\s*:\s*null/,
  );
  assert.match(page, /metrics\.isSuccess\s*&&\s*metrics\.data\.length\s*>\s*0/);
  assert.doesNotMatch(page, /from\s+["'][^"']*demo-data/);
});

test("ready trend renders an accessible SVG image with title and description", () => {
  const svg = jsxElements(sourceFile, "svg").find((element) => {
    const role = jsxAttribute(element, "role");
    return role?.initializer && ts.isStringLiteral(role.initializer) &&
      role.initializer.text === "img";
  });

  assert.ok(svg, "expected the trend SVG to expose role=img");
  const label = jsxAttribute(svg, "aria-label");
  assert.ok(label?.initializer && ts.isJsxExpression(label.initializer));
  assert.match(sourceOf(svg), /<title>/);
  assert.match(sourceOf(svg), /<desc>/);
});

test("insufficient or mixed series are announced through a status region", () => {
  const statusParagraphs = jsxElements(sourceFile, "p").filter((element) => {
    const role = jsxAttribute(element, "role");
    return role?.initializer && ts.isStringLiteral(role.initializer) &&
      role.initializer.text === "status";
  });

  assert.ok(
    statusParagraphs.some((element) => sourceOf(element).includes("metricTrendMessage")),
    "the non-ready chart state must be exposed as a live status message",
  );
  assert.match(page, /mixed-metric/);
  assert.match(page, /mixed-unit/);
  assert.match(page, /Au moins deux échantillons numériques avec un horodatage valide/);
});

test("API failures remain visible through an alert region", () => {
  const alerts = jsxElements(sourceFile, "p").filter((element) => {
    const role = jsxAttribute(element, "role");
    return role?.initializer && ts.isStringLiteral(role.initializer) &&
      role.initializer.text === "alert";
  });

  assert.ok(alerts.some((element) => sourceOf(element).includes("errorMessage(error)")));
  assert.match(page, /metrics\.isError/);
  assert.match(page, /organizations\.isError/);
});

test("the source-level sample table remains available beside the chart", () => {
  assert.match(page, /metrics\.data\.map\(\(metric\)/);
  assert.match(page, /metric\.recorded_at/);
  assert.match(page, /metric\.received_at/);
  assert.match(page, /metric\.ingestion_source/);
  assert.ok(
    jsxElements(sourceFile, "th").filter((element) =>
      jsxAttribute(element, "scope")?.initializer &&
      ts.isStringLiteral(jsxAttribute(element, "scope").initializer) &&
      jsxAttribute(element, "scope").initializer.text === "col",
    ).length >= 5,
    "the read-only table must retain its five column headers",
  );
});
