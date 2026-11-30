import test from "node:test";
import assert from "node:assert/strict";
import nextVitals from "eslint-config-next/core-web-vitals";

/*
 * Contract guard for the EII Next.js flat config.
 *
 * Keep these assertions while evaluating ESLint 10 plugin replacements:
 * a migration must preserve the registered plugin namespaces and the
 * repository's explicit rule overrides, or document and test each intentional
 * behavior change. In particular, preserve the custom img -> Image mapping
 * and the aria-proptypes rule unless a reviewed replacement is supplied.
 */
const configs = Array.isArray(nextVitals) ? nextVitals : [nextVitals];
const nextConfig = configs.find((config) => config?.name === "next");
const coreWebVitalsConfig = configs.find(
  (config) => config?.name === "next/core-web-vitals",
);

test("Next config registers every plugin namespace used by the app", () => {
  assert.ok(nextConfig, "eslint-config-next must expose its named base config");
  for (const pluginName of [
    "react",
    "react-hooks",
    "import",
    "jsx-a11y",
    "@next/next",
  ]) {
    assert.ok(
      nextConfig.plugins?.[pluginName],
      `missing ESLint plugin namespace: ${pluginName}`,
    );
  }
});

test("project JSX accessibility overrides remain active", () => {
  assert.deepEqual(nextConfig.rules?.["jsx-a11y/alt-text"], [
    "warn",
    { elements: ["img"], img: ["Image"] },
  ]);
  assert.equal(nextConfig.rules?.["jsx-a11y/aria-props"], "warn");
  assert.equal(nextConfig.rules?.["jsx-a11y/aria-proptypes"], "warn");
  assert.equal(
    nextConfig.rules?.["jsx-a11y/aria-unsupported-elements"],
    "warn",
  );
  assert.equal(
    nextConfig.rules?.["jsx-a11y/role-has-required-aria-props"],
    "warn",
  );
  assert.equal(
    nextConfig.rules?.["jsx-a11y/role-supports-aria-props"],
    "warn",
  );
});

test("project React and import overrides remain unchanged", () => {
  assert.equal(
    nextConfig.rules?.["import/no-anonymous-default-export"],
    "warn",
  );
  assert.equal(nextConfig.rules?.["react/no-unknown-property"], "off");
  assert.equal(nextConfig.rules?.["react/react-in-jsx-scope"], "off");
  assert.equal(nextConfig.rules?.["react/prop-types"], "off");
  assert.equal(nextConfig.rules?.["react/jsx-no-target-blank"], "off");
});

test("Core Web Vitals keeps its two error-level promotions", () => {
  assert.ok(
    coreWebVitalsConfig,
    "eslint-config-next must expose its core-web-vitals config",
  );
  assert.equal(
    coreWebVitalsConfig.rules?.["@next/next/no-html-link-for-pages"],
    "error",
  );
  assert.equal(
    coreWebVitalsConfig.rules?.["@next/next/no-sync-scripts"],
    "error",
  );
});
