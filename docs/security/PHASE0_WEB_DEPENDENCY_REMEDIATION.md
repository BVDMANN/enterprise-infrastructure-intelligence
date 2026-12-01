# Phase 0 — Web dependency remediation

**Status:** proposed in the main-bound Phase 0/P1-A0 convergence stack; CI on this branch is the acceptance authority.  
**Parent:** PR #108, exact base HEAD `cb8570f9ee53cedbeda3829ea516872463677d30`.  
**Source dependency validation:** PR #42 HEAD `048d44db14520f9c5c8c97e75b29f3533cd1c919`, run [#210](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/45939726719).  
**Config contract:** PR #105 HEAD `f31605fb647c4bc571f070f5e1c76d4f4aabf553`, run [#46477400062](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46477400062).

## Why this backport exists

The main-bound candidate PR #107 still reported seven npm findings on run [#46518398523](https://github.com/BVDMANN/enterprise-infrastructure-intelligence/actions/runs/46518398523): one critical, five high and one moderate. The logged package groups were Next.js, its ESLint plugin/config, glob, postcss, zod and minimatch. They were explicitly FINDINGS/report-only, not a clean audit.

The separate Web remediation branch #42 already validated a newer dependency graph with `npm audit` exit code 0 and no known vulnerabilities. This PR backports only that dependency/configuration work onto the main-bound P1-A0 stack. It does not port the P1-A1 application pages or change API/backend behavior.

## Dependency and tooling baseline

- Next.js / eslint-config-next: 16.4.6.
- React / React DOM: 19.3.1.
- Zod: 4.6.7.
- ESLint: 10.15.0.
- Node runtime in CI and the Web image: 22.
- ESLint flat config: `eslint.config.mjs`, using Next Core Web Vitals.
- The obsolete `next lint` command is replaced by `eslint .`; Next.js 16 removed `next lint`.
- `npm run test:api` executes the ESLint config contract test in CI before lint/typecheck/build.

The Next.js 16 upgrade guide sets Node.js 20.9 as the minimum; the existing Node 22 CI/container runtime satisfies it: https://nextjs.org/docs/app/guides/upgrading/version-16

## Lint coverage contract

The backported contract test requires the Next flat config to retain React, React Hooks, import, JSX a11y and Next plugin namespaces, plus the repository's existing accessibility, React/import overrides and Core Web Vitals error promotions.

The test was previously executed successfully on PR #105. This PR adds it to the main-bound Web CI job so the check is not merely present in a sibling branch.

## Warnings intentionally not hidden

The tested #42 dependency graph still emitted three npm ERESOLVE peer-range warnings for:

- `eslint-plugin-import@2.32.0`;
- `eslint-plugin-jsx-a11y@6.10.2`;
- `eslint-plugin-react@7.37.5`.

Their published peer ranges do not include ESLint 10. The warnings are distinct from npm audit findings and must remain visible. Recharts 2.15.4 also remains deprecated. This PR does not use `--force`, `--legacy-peer-deps`, peer overrides, or an unsupported ESLint 9 downgrade.

ESLint 9 reached end of life on 6 August 2026 under the vendor's support policy: https://eslint.org/version-support/

A later plugin migration requires a rule-by-rule compatibility review and negative fixtures; it is not silently bundled into this dependency backport.

## Acceptance

1. Fresh `npm ci` on this branch completes; all peer warnings remain visible in logs if still emitted.
2. `npm run test:api` passes the ESLint configuration contract.
3. ESLint, TypeScript and Next.js production build pass.
4. Fresh npm audit reports CLEAN, with no findings represented as fixed unless the exact run confirms zero.
5. The existing P1-A0 migration smoke, loopback-only ports, Docker non-root checks, Gitleaks and full CI remain green.
6. No P1-A1 pages, backend features, secrets, migrations or deployment configuration are changed.
