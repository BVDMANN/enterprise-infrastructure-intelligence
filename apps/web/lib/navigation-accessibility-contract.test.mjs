import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const sidebarSource = readFileSync(
  path.join(webRoot, "components", "sidebar-nav.tsx"),
  "utf8",
);

test("the active sidebar destination exposes the current page to assistive technology", () => {
  assert.match(
    sidebarSource,
    /aria-current=\{active \? "page" : undefined\}/,
    "only the active destination should expose aria-current=page",
  );
});

test("decorative sidebar icons are hidden from the accessibility tree", () => {
  assert.match(
    sidebarSource,
    /<Icon[\s\S]*?aria-hidden="true"/,
    "the icon is decorative because the adjacent link text supplies its name",
  );
});
