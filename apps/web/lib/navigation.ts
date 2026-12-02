/**
 * Return whether a sidebar destination represents the current route.
 *
 * Child routes activate their parent destination, but only on a path-segment
 * boundary so similarly prefixed sibling routes cannot appear active.
 * Infrastructure is intentionally exact because metrics has its own entry.
 */
export function isNavigationItemActive(pathname: string, href: string): boolean {
  if (href === "/") {
    return pathname === "/";
  }

  if (href === "/infrastructure") {
    return pathname === href;
  }

  return pathname === href || pathname.startsWith(`${href}/`);
}
