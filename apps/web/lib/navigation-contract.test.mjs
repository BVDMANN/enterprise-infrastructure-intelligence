import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const navigationSource = readFileSync(
  path.join(webRoot, "components", "sidebar-nav.tsx"),
  "utf8",
);
const shellSource = readFileSync(
  path.join(webRoot, "components", "app-shell.tsx"),
  "utf8",
);

const destinations = [
  {
    href: "/",
    label: "Vue d'ensemble",
    route: "app/page.tsx",
  },
  {
    href: "/organisations",
    label: "Organisations",
    route: "app/organisations/page.tsx",
  },
  {
    href: "/users",
    label: "Utilisateurs & rôles",
    route: "app/users/page.tsx",
  },
  {
    href: "/infrastructure",
    label: "Infrastructure",
    route: "app/infrastructure/page.tsx",
  },
  {
    href: "/infrastructure/metrics",
    label: "Métriques",
    route: "app/infrastructure/metrics/page.tsx",
  },
  {
    href: "/audit",
    label: "Événements & audit",
    route: "app/audit/page.tsx",
  },
];

test("sidebar exposes every core control-plane destination", () => {
  assert.match(navigationSource, /aria-label="Navigation principale"/);

  for (const { href, label } of destinations) {
    assert.ok(
      navigationSource.includes(`href: "${href}", label: "${label}"`),
      `missing sidebar destination: ${label} (${href})`,
    );
  }
});

test("every sidebar destination resolves to an App Router page", () => {
  for (const { href, label, route } of destinations) {
    const routePath = path.join(webRoot, route);
    assert.ok(existsSync(routePath), `missing route for ${label}: ${href}`);

    const pageSource = readFileSync(routePath, "utf8");
    assert.match(
      pageSource,
      /<AppShell>/,
      `route ${href} must use the shared application shell`,
    );
  }
});

test("the shared shell keeps demo and integration boundaries visible", () => {
  assert.match(shellSource, /Environnement de démo/);
  assert.match(
    shellSource,
    /Organisations, membres, inventaire et métriques : API authentifiée/,
  );
  assert.match(shellSource, /Journal d’audit : API, couverture partielle/);
  assert.match(shellSource, /Collecte automatique,/);
  assert.match(shellSource, /alertes et incidents : non intégrés/);
});

test("the shared navigation remains available in desktop and mobile layouts", () => {
  const sidebarInstances = shellSource.match(/<SidebarNav \/>/g) ?? [];
  assert.equal(sidebarInstances.length, 2);
  assert.match(shellSource, /lg:flex/);
  assert.match(shellSource, /lg:hidden/);
});
